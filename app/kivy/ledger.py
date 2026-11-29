"""Kivy's ledger (architecture programme change 8, 2026-11-14): one SQLite file, DATA/ledger.db, for what is today spread over
intents.db, checks.jsonl and diary.md — plans, landed transactions with their label and verdict, check records — plus a `jobs`
table: work that must survive a restart (check 2 first; the Walrus save, the diary line and alerts later).

Phase 3 is DUAL-WRITE: the old files keep being written, the ledger beside them. What Kivy READS from the ledger:
- jobs (2026-11-14): a check 2 that was running when the service restarted is started again at start-up.
- transaction names and ⚠️ (2026-11-25, the owner "5"): labels() answers the Activity tab, "my last transactions" and the AI's memory
  by digest; before, every call read the whole diary.md. A row says what the diary LINE says: tx_line() reads it out of the line
  with the reader's own pattern, under the diary's lock, so the two cannot drift. sync_labels() compares every line with the
  ledger every 10 minutes (the first time at a start: every line the ledger lacks is copied, said but not counted as a difference),
  mends what differs from the diary and says it. A failed write turns reads off at once — the diary is read as before — until the
  next comparison has mended it. KIVY_LEDGER_READS=0: compared, never read.
- plans (2026-11-25): only as a backup, when intents.db answered and has no such plan (plan_get; same 24 hours). Every change of a plan
  is written to both and compared; intents.db goes once enough of them agreed (the tracker's counts), on the owner's OK.
Check records stay in checks.jsonl for the root tools on purpose: root never reads a database the service writes to.
Each comparison is one journal line, "kivy ledger: compare …, differences N": the watchdog alerts on N > 0.
To take one transaction's name out (a privacy request): python3 tools/diary_remove.py <digest> — it replaces the diary line with
"- removed <digest>" in place, and the next comparison blanks the row. Never sed -i, an editor or a restore by rename: the service
has diary.md bound as ONE file, and a replaced file is read-only or unreadable for it. A line that is simply gone stays here: a
lost diary must not take the names with it.

Request ids (kivy/reqid.py, 2026-11-14): a plan keeps the id of the build request that saved it (plans.rid), a check 2 job and
its record the id of the /api/tx/log request that started it (jobs.rid, checks.rid) — so a digest or plan id leads to the
journal lines of both requests, and a request id to its plan.

Visitor IPs (2026-11-15, a reviewer scan S5): a plan carries the internet address that built it ('ip': only that visitor may
report on it, and the unreported-transaction scan matches it). forget_ips() blanks it — and any other per-visitor network field
in NET_KEYS — in plans older than 30 days, rows stored before this rule included: a minute after start-up and every 6 hours.
Everything else in the plan is kept. The intents.db copy (3 days on disk) is gone long before; backups keep a copy up to 14 days more.

Plans themselves (2026-11-18, QA fix package 5): never signed — deleted after 5 days; signed — after 30 (prune_plans, same
schedule as the IPs).
"""
# How it runs: imported by site/server.py inside kivy-site; start() opens the database; the functions below are called next to
# the old writes (IntentStore.save, verify_later, scan_once, the checks.jsonl and diary writes).
import fcntl
import io
import json
import os
import re
import sqlite3
import threading
import time

from . import reqid
from . import settings

ON = False                                           # set True by server.py's start-up block (the service only)
_LOCK, _OPEN = threading.Lock(), threading.Lock()
RETRY = 60                                           # seconds until a ledger that could not be opened is tried again
BUSY = 1.0                                           # seconds a write waits for a lock (only the service writes; every call fails soft)
_DB = {'c': None, 'failed': False, 'damaged': False}
READS = {'labels': False,                            # names are read here only after a clean comparison with the diary
         'missed': False,                            # a write or a read failed since the last clean comparison
         'allowed': os.environ.get('KIVY_LEDGER_READS') != '0'}
_SAID = {'diary': 0.0, 'write': 0.0, 'removed': []}
_LAST = {'lines': None, 'names': None, 'plans': None, 'checks': None, 'writable': None, 'first': True}   # the last comparisons' counts, for /health
SCHEMA = """
CREATE TABLE IF NOT EXISTS plans (iid TEXT PRIMARY KEY, at REAL, kind TEXT, address TEXT, policy TEXT, plan TEXT, rid TEXT);
CREATE TABLE IF NOT EXISTS txs (digest TEXT PRIMARY KEY, iid TEXT, address TEXT, label TEXT, verdict TEXT, at REAL);
CREATE TABLE IF NOT EXISTS checks (id INTEGER PRIMARY KEY AUTOINCREMENT, digest TEXT, iid TEXT, at TEXT, ok INTEGER, policy TEXT, rec TEXT,
                                   rid TEXT);
CREATE TABLE IF NOT EXISTS jobs (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, key TEXT, payload TEXT, state TEXT DEFAULT 'open',
                                 tries INTEGER DEFAULT 0, created REAL, done REAL, rid TEXT, UNIQUE(kind, key));
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE INDEX IF NOT EXISTS checks_digest ON checks(digest);
CREATE INDEX IF NOT EXISTS plans_at ON plans(at);
CREATE INDEX IF NOT EXISTS jobs_open ON jobs(kind, state);
"""


def _db():
    if not ON or _DB['failed']:
        return None                                  # the housekeeping thread tries again (_retry): a request never waits for it
    return _DB['c'] or _open()


def _open():
    with _OPEN:                                      # one thread opens it (two at once: one failed on a half-made table, and the ledger stayed off)
        if _DB['c'] is not None:
            return _DB['c']
        try:
            c = sqlite3.connect(str(settings.DATA / 'ledger.db'), timeout=BUSY, check_same_thread=False, isolation_level=None)
            c.execute('PRAGMA journal_mode=WAL')
            c.executescript(SCHEMA)
            for t in ('plans', 'checks', 'jobs'):     # a ledger made before request ids (2026-11-14): add the column
                if 'rid' not in [r[1] for r in c.execute('PRAGMA table_info(%s)' % t)]:
                    c.execute('ALTER TABLE %s ADD COLUMN rid TEXT' % t)
            have = [r[1] for r in c.execute('PRAGMA table_info(txs)')]
            for col, kind in (('shown', 'TEXT'), ('who', 'TEXT'), ('warn', 'INTEGER')):   # what the diary line says (2026-11-25)
                if col not in have:
                    c.execute('ALTER TABLE txs ADD COLUMN %s %s' % (col, kind))
            _DB['c'], _DB['failed'] = c, False
        except Exception as exc:
            _DB['failed'] = True
            print('kivy ledger: off (%s)' % type(exc).__name__, flush=True)
            return None
    return _DB['c']


def _retry():
    """The housekeeping thread: a ledger that could not be opened is tried again (a minute later, then every minute)."""
    if ON and _DB['failed']:
        _open()                                      # 'failed' stays set meanwhile: a request answers from the diary, it does not wait here


def _run(sql, args=()):
    c = _db()
    if c is None:
        return None
    try:
        with _LOCK:
            return c.execute(sql, args).fetchall()
    except Exception as exc:
        print('kivy ledger: write failed (%s)' % type(exc).__name__, flush=True)
        return None


def _batch(steps):
    """Several statements as one transaction on the shared connection — (sql, list of rows) each; all or nothing. True = written."""
    c = _db()
    if c is None:
        return False
    try:
        with _LOCK:
            c.execute('BEGIN IMMEDIATE')
            try:
                for sql, rows in steps:
                    c.executemany(sql, rows)
                c.execute('COMMIT')
            except BaseException:
                c.execute('ROLLBACK')
                raise
        return True
    except Exception as exc:
        print('kivy ledger: write failed (%s)' % type(exc).__name__, flush=True)
        return False


def start(log=print, diary=None, plan_rows=None):
    """Open the database (service start-up); returns the open check 2 jobs to run again. diary: the file whose lines the names are
    compared with; plan_rows(): intents.db's plans of the last day, or None when it could not be read."""
    threading.Thread(target=_daily, args=(diary, plan_rows), daemon=True, name='kivy-ledger').start()   # also when it can't be opened now
    if _db() is None:
        return []
    rows = _run("SELECT payload FROM jobs WHERE kind = 'check2' AND state = 'open' AND created > ?", (time.time() - 86400,)) or []
    if rows:
        log('kivy ledger: %d check(s) open at the last stop — running them again' % len(rows), flush=True)
    out = []
    for (p,) in rows:
        try:
            out.append(json.loads(p))
        except ValueError:
            pass
    return out


PLAN_MAX = 200000


def plan_put(iid, it, data=None):
    """A plan as it is now: written when it is built and again at every change (IntentStore.save), so its copy never stays behind
    intents.db. The request id is the build's. data: the same JSON text intents.db gets."""
    if not iid or not isinstance(it, dict):
        return
    g = it.get('guard') or {}
    _run('INSERT INTO plans (iid, at, kind, address, policy, plan, rid) VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(iid) DO UPDATE SET '
         'at = excluded.at, kind = excluded.kind, address = excluded.address, policy = excluded.policy, plan = excluded.plan, '
         'rid = coalesce(plans.rid, excluded.rid)',
         (iid, float(it.get('at') or time.time()), it.get('kind'), it.get('address'), g.get('policy') if isinstance(g, dict) else None,
          (data or json.dumps(it, default=str))[:PLAN_MAX], reqid.current()))


def plan_get(iid, max_age=86400):
    """A plan intents.db has no row for (same 24 hours), or None. "One plan, one transaction" (K-7) also holds for a copy that
    missed an update: a transaction that landed under this plan is in txs."""
    rows = _run('SELECT plan FROM plans WHERE iid = ? AND at > ?', (iid, time.time() - max_age))
    try:
        it = json.loads(rows[0][0]) if rows else None
    except (ValueError, TypeError):
        return None
    if not isinstance(it, dict):
        return None
    if not it.get('logged'):
        mine = _run('SELECT digest FROM txs WHERE iid = ? ORDER BY at LIMIT 1', (iid,))
        if mine is None:
            return None
        if mine:
            it['logged'] = mine[0][0]
    return it


def compare_plans(rows, log=print, copy=False, now=None):
    """Dual-write check: intents.db's plans of the last day — rows() gives (iid, at, data), None = not read — against the ledger's
    copies. Not compared: under 5 minutes old (still being written), over 23 hours (about to go), cut at 200 kB here. copy (a start):
    what differs is copied from intents.db, said but not counted — the run before may have been another release. Returns the
    differences (None = could not compare)."""
    now = now or time.time()

    def differing():
        got = rows()
        if got is None or _db() is None:
            return None, 0
        bad, n = {}, 0
        for iid, at, data in got:
            if not (now - 82800 < float(at or 0) < now - 300) or len(data or '') >= PLAN_MAX:
                continue
            n += 1
            mine = _run('SELECT plan FROM plans WHERE iid = ?', (iid,))
            if mine is None:
                return None, 0
            try:
                if not mine or json.loads(mine[0][0]) != json.loads(data):
                    bad[iid] = (data, mine[0][0] if mine else None)
            except (ValueError, TypeError):
                bad[iid] = (data, mine[0][0] if mine else None)
        return bad, n
    bad, n = differing()
    if bad and not copy:                             # one being changed right now is the same in both a moment later
        time.sleep(3)
        again = differing()[0]
        bad = None if again is None else {k: v for k, v in bad.items() if k in again}
    if bad is None:
        log('kivy ledger: plans not compared', flush=True)
        return None
    if copy and bad:
        log('kivy ledger: plans copied from intents.db at the start — %d of %d' % (len(bad), n), flush=True)
        for iid, (data, seen) in bad.items():
            try:
                it = json.loads(data)
            except ValueError:
                continue
            if seen is None:
                plan_put(iid, it, data)
            else:                                    # only over the text that was compared: a save in between is newer
                _run('UPDATE plans SET plan = ? WHERE iid = ? AND plan IS ?', (data, iid, seen))
    _LAST['plans'] = diff = 0 if copy else len(bad)
    log('kivy ledger: compare plans — intents.db %d, differences %d' % (n, diff), flush=True)
    return len(bad)


def _meta(k, v=None):
    if v is None:
        row = _run('SELECT v FROM meta WHERE k = ?', (k,))
        return row[0][0] if row else None
    return _run('INSERT INTO meta (k, v) VALUES (?, ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v', (k, str(v))) is not None


def job_add(kind, key, payload):
    _run("INSERT INTO jobs (kind, key, payload, created, rid) VALUES (?, ?, ?, ?, ?) ON CONFLICT(kind, key) DO UPDATE SET "
         "state = 'open', tries = tries + 1, payload = excluded.payload, rid = coalesce(excluded.rid, jobs.rid)",   # a re-run at start-up keeps it
         (kind, key, json.dumps(payload), time.time(), reqid.current()))


def job_done(kind, key):
    _run("UPDATE jobs SET state = 'done', done = ? WHERE kind = ? AND key = ?", (time.time(), kind, key))


def check_put(rec, iid=None):
    if not isinstance(rec, dict):
        return
    rid = reqid.current()                            # check 2 runs in its own thread: the id comes from its job (verify_later's key)
    if not rid:
        rid = ((_run("SELECT rid FROM jobs WHERE kind = 'check2' AND key = ?", ('%s|%s' % (rec.get('digest'), iid or ''),)) or [(None,)])[0][0])
    _run('INSERT INTO checks (digest, iid, at, ok, policy, rec, rid) VALUES (?, ?, ?, ?, ?, ?, ?)',
         (rec.get('digest'), iid, rec.get('at'), None if rec.get('ok') is None else int(bool(rec.get('ok'))), rec.get('policy'),
          json.dumps(rec, default=str)[:100000], rid))


NO_PLAN = 'check ? (no Kivy plan to compare)'        # a mark that says nothing about the transaction: its plan's own check replaces it
_HAS_CHECK = re.compile(r'(?:^| · )check ')


def merge_mark(old, mark, plan=False):
    """A transaction's check mark after one more check — the diary line's rule: the first check mark stays, except NO_PLAN once
    the plan's own check is there; "failed on chain …" stands beside it."""
    old, mark = (old or '').strip(' ·'), (mark or '').strip(' ·')
    if plan and NO_PLAN in old:
        old = ' · '.join(x for x in old.split(' · ') if x != NO_PLAN)
    return old if not mark or _HAS_CHECK.search(old) else (old + ' · ' + mark if old else mark)


def tx_put(digest, iid=None, address=None, label=None, verdict=None, plan=False):
    """A landed transaction: the plan it came from, its wallet, the label Kivy gave it and check 2's mark. The first one given stays
    (2026-11-25; the last one won before, so a stranger's later plan took over a transaction's row: QA SRV-A1), the mark
    by the diary's rule (merge_mark; plan = the check had its own plan). What people SEE is the diary line's copy (tx_line)."""
    if not digest:
        return
    _run('INSERT INTO txs (digest, at) VALUES (?, ?) ON CONFLICT(digest) DO NOTHING', (digest, time.time()))
    for col, v in (('iid', iid), ('address', address), ('label', label)):
        if v:
            _run("UPDATE txs SET %s = ? WHERE digest = ? AND coalesce(%s, '') = ''" % (col, col), (v, digest))
    if verdict:
        row = _run('SELECT verdict FROM txs WHERE digest = ?', (digest,))
        _run('UPDATE txs SET verdict = ? WHERE digest = ?', (merge_mark(row[0][0] if row else '', verdict, plan), digest))


# ── A transaction's name and ⚠️: what its diary line says (2026-11-25) ──
DIARY_LINE = re.compile(r'^- \*\*[^*]+\*\* — (\S+) · ([^·\n]+?) · .*?/txblock/([1-9A-HJ-NP-Za-km-z]{32,44})\)', re.M)
REMOVED = re.compile(r'^- removed ([1-9A-HJ-NP-Za-km-z]{32,44})\s*$', re.M)
WARN = 'check ⚠️'


def short(a):
    return '%s…%s' % (a[:6], a[-4:]) if a else ''


def _clean(s):
    return s.encode('utf-8', 'replace').decode()     # a byte lost in a half-written diary never stops a write here


def diary_rows(text):
    """{digest: (short sender, label, warned)} as the diary says it; warned is None on a line with no check mark at all (its check is not
    over, or its mark could not be written: then the ledger's own ⚠️ stays, 2026-11-25). A digest on two lines: the last named one
    ('transaction' = no name). A digest with a "- removed" line has no row, wherever else it stands."""
    out, gone = {}, set(REMOVED.findall(text or ''))
    for m in DIARY_LINE.finditer(text or ''):
        d, label = m.group(3), _clean(m.group(2).strip())
        if d not in gone and (d not in out or label != 'transaction'):
            out[d] = (_clean(m.group(1)), label, WARN in m.group(0) or (False if ' · check ' in m.group(0) else None))
    return out


def removed(text, digest):
    return digest in REMOVED.findall(text or '')


def line_row(text, digest):
    """One digest's row out of the diary's text (or out of its line alone), or None."""
    part, i = [], (text or '').find(digest)
    while i >= 0:
        a, b = text.rfind('\n', 0, i) + 1, text.find('\n', i)
        part.append(text[a:] if b < 0 else text[a:b])
        i = text.find(digest, b) if b >= 0 else -1
    return diary_rows('\n'.join(part)).get(digest)


_PUT_LINE = ('INSERT INTO txs (digest, at, shown, who, warn, address) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(digest) DO UPDATE SET '
             'shown = excluded.shown, who = excluded.who, warn = coalesce(excluded.warn, txs.warn), address = coalesce(excluded.address, txs.address)')


def tx_line(digest, text, sender=None):
    """The ledger's row says what the diary line says now. Called with the diary's lock held, right after its text was written (or
    with the line alone when the file could not be written). A failed write: the diary is read until the next clean comparison."""
    r = line_row(text, digest)
    if r is None or _db() is None:
        return
    if _run(_PUT_LINE, (digest, time.time(), r[1], r[0], r[2], (sender or '').lower() or None)) is None:
        reads_off('a name was not written')


def state():
    """For /health: is the ledger on, where names are read from (switch: KIVY_LEDGER_READS), and the last comparisons (counts only)."""
    return {'on': ON and not _DB['failed'], 'switch': READS['allowed'], 'names': 'ledger' if READS['labels'] else 'diary', 'lines': _LAST['lines'],
            'diary_writable': _LAST['writable'], 'differences': {k: _LAST[k] for k in ('names', 'plans', 'checks')}}


def tx_warn(digest):
    """Its check is over and the diary has no line to mark (or could not be written): the ⚠️ goes on the ledger's own row."""
    if WARN in verdict(digest) and _run("UPDATE txs SET warn = 1 WHERE digest = ? AND coalesce(shown, '') != ''", (digest,)) is None:
        reads_off('a mark was not written')


def reads_off(why):
    READS['missed'] = True                           # until a comparison has mended it
    if READS['labels']:
        READS['labels'] = False
        print('kivy ledger: names are read from the diary again (%s)' % why, flush=True)


def verdict(digest):
    """Check 2's own mark on a transaction that has no diary line yet ('' = none): the line gets it when it lands."""
    row = _run('SELECT verdict FROM txs WHERE digest = ?', (digest,))
    return (row[0][0] or '') if row else ''


def labels(digests, owner=None, anyway=False):
    """{digest: name} as the diary says it (nothing for 'transaction'; ' ⚠️' after a failed check), or None when the diary must be read:
    the ledger is off or failed, or the two differed. owner: only that sender's (the full address where it is known). anyway: also while
    reads are off — for the digests the diary has no line for (memory.tx_labels): a replaced or lost diary does not take the names along."""
    if not (READS['labels'] or anyway and READS['allowed'] and not _DB['damaged']) or _db() is None:
        return None
    ds, out, me = list(dict.fromkeys(digests)), {}, (owner or '').lower()
    for i in range(0, len(ds), 400):
        part = ds[i:i + 400]
        rows = _run('SELECT digest, shown, who, warn, address FROM txs WHERE digest IN (%s)' % ','.join('?' * len(part)), part)
        if rows is None:
            reads_off('a read failed')
            return None
        for d, name, who, warn, addr in rows:
            if not name or name == 'transaction':
                continue
            full = (addr or '').lower()
            if me and not (full == me if full and short(full) == (who or '').lower() else (who or '').lower() == short(me)):
                continue
            out[d] = name + (' ⚠️' if warn else '')
    return out


def _lock_shared(fh, tries=25):
    for i in range(tries):                           # never waits for ever: pruning runs in the same thread
        try:
            fcntl.flock(fh, fcntl.LOCK_SH | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            time.sleep(0.2)
    return False


def sync_labels(diary_file, log=print, always=True, first=None):
    """Compare every diary line with the ledger while the diary cannot change (its lock), copy what differs from the diary, and turn
    reads on once nothing differs any more. The first comparison of a process (first) only says what it copied: lines from before the
    ledger, or from a release that did not write it. Later a difference is a missed write: it is counted, said (the watchdog alerts)
    and mended. Said too: a diary with fewer lines than last time, one the service can't write, a "- removed" digest nothing knows.
    always=False: no line while all is well. Returns the differences found (None = could not compare)."""
    if _db() is None:
        READS['labels'] = False
        return None
    first = _LAST['first'] if first is None else first
    try:
        with open(diary_file, encoding='utf-8', errors='surrogateescape') if os.path.exists(diary_file) else io.StringIO() as fh:   # none yet = empty
            real = not isinstance(fh, io.StringIO)
            if real and not _lock_shared(fh):
                log('kivy ledger: names not compared (the diary is busy)', flush=True)
                return None                          # reads stay as they are
            text = fh.read()
            rows = _run('SELECT digest, shown, who, warn FROM txs WHERE shown IS NOT NULL')
            if rows is None:
                reads_off('a read failed')
                return None
            led = {d: (who, name, bool(warn)) for d, name, who, warn in rows}
            old, gone = diary_rows(text), set(REMOVED.findall(text))
            bad = [d for d, r in old.items() if d not in led or led[d][:2] != r[:2] or r[2] not in (None, led[d][2])]
            only, was, now = len([d for d in led if d not in old and d not in gone]), _meta('lines'), time.time()
            lost = max(0, int(was) - len(old) - len(gone)) if was else 0
            known = dict(_run('SELECT digest, coalesce(shown, label, address, verdict) FROM txs WHERE digest IN (%s)' % ','.join('?' * len(gone)), tuple(gone)) or []) if gone else {}
            hide = [d for d, kept in known.items() if kept is not None]   # also what a later report or check wrote again
            done = True
            if bad or hide:
                done = _batch([(_PUT_LINE, [(d, now, old[d][1], old[d][0], old[d][2], None) for d in bad]),
                               ('UPDATE txs SET shown = NULL, who = NULL, warn = NULL, label = NULL, address = NULL, verdict = NULL WHERE digest = ?', [(d,) for d in hide])])
            done = done and _meta('lines', len(old) + len(gone))
            # still under the lock: no write can fail between this and the switch
            if done:
                READS['labels'], READS['missed'] = READS['allowed'] and not _DB['damaged'], False
            else:
                reads_off('a name was not written')
            _LAST['writable'] = os.access(diary_file, os.W_OK) if real else None
    except (OSError, ValueError) as exc:             # the diary can't be read: what the ledger has is all there is
        _LAST['writable'] = False
        if time.time() - _SAID['diary'] >= 3600:
            _SAID['diary'] = time.time()
            log('kivy ledger: compare labels — the diary could not be read (%s), differences 1' % type(exc).__name__, flush=True)
        if not READS['missed']:                      # after a missed write: the diary as soon as it reads again (until then memory.py asks the ledger anyway)
            READS['labels'] = _meta('lines') is not None and READS['allowed'] and not _DB['damaged']
        return None
    if first and bad:
        log('kivy ledger: names copied from the diary at the start — %d of %d lines' % (len(bad), len(old)), flush=True)
    if _LAST['writable'] is False and time.time() - _SAID['write'] >= 3600:
        _SAID['write'] = time.time()
        log('kivy ledger: diary not writable for the service (was the file replaced? restart kivy-site binds it again)', flush=True)
    odd = sorted(gone - set(known))
    if odd and odd != _SAID['removed']:
        _SAID['removed'] = odd
        log('kivy ledger: diary removes %d digest(s) the ledger does not know (mistyped?)' % len(odd), flush=True)
    diff = (0 if first else len(bad)) + lost
    _LAST.update(lines=len(old), names=diff)
    if done:
        _LAST['first'] = False
    if always or diff:
        log('kivy ledger: compare labels — diary %d%s, only in the ledger %d, differences %d'
            % (len(old), ' (was %s)' % was if lost else '', only, diff), flush=True)
    return diff


def sound(log=print):
    """SQLite's own check of the file (every 6 hours; 17 ms for 10,000 rows): a damaged index gives wrong or missing names while a comparison,
    which reads the table, finds nothing (39 of 400 damaged files, 2026-11-25). Damaged: the diary is read until the file is sound again."""
    rows = _run('PRAGMA integrity_check')
    if rows is None:
        return None
    _DB['damaged'] = rows != [('ok',)]
    if _DB['damaged']:
        READS['labels'] = False
        log('kivy ledger: compare file — damaged (names are read from the diary), differences 1', flush=True)
    return not _DB['damaged']


CHECKS_FRESH = 300                                   # a record this young may be in the file and not here yet


def compare(checks_file, log=print):
    """Dual-write check: the last day's check records in checks.jsonl against the ledger's, the whole record (2026-11-25; before, only
    their digests)."""
    since, till = (time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() - x)) for x in (86400, CHECKS_FRESH))
    old, new = {}, {}
    try:
        with open(checks_file) as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if since <= str(r.get('at') or '') <= till and r.get('digest'):
                    k = json.dumps(r, sort_keys=True)
                    old[k] = old.get(k, 0) + 1
    except OSError:
        return None
    rows = _run('SELECT rec FROM checks WHERE at >= ? AND at <= ?', (since, till))
    if rows is None:
        return None
    for (rec,) in rows:
        try:
            k = json.dumps(json.loads(rec), sort_keys=True)
        except (ValueError, TypeError):
            k = 'unreadable'
        new[k] = new.get(k, 0) + 1
    diff = sum(abs(old.get(k, 0) - new.get(k, 0)) for k in set(old) | set(new))
    log('kivy ledger: compare last 24 h — checks.jsonl %d, ledger %d, differences %d' % (sum(old.values()), sum(new.values()), diff), flush=True)
    _LAST['checks'] = diff
    return diff


IP_KEEP_DAYS = 30                                    # 2026-11-15: visitor IPs kept 30 days for abuse protection, then deleted
NET_KEYS = ('ip',)                                   # per-visitor network data in a stored plan (only the IP today)
_NET_RE = re.compile(r'"(%s)": "(?:[^"\\]|\\.)*"' % '|'.join(NET_KEYS))


def _blank(o):
    """Set every NET_KEYS field anywhere in a plan to None; True when something changed."""
    hit = False
    if isinstance(o, dict):
        for k in list(o):
            if k in NET_KEYS and o[k] is not None:
                o[k] = None
                hit = True
            else:
                hit = _blank(o[k]) or hit
    elif isinstance(o, list):
        for x in o:
            hit = _blank(x) or hit
    return hit


def forget_ips(now=None, batch=200):
    """Blank the visitor IP (NET_KEYS) in every plan older than IP_KEEP_DAYS, rows already stored included; nothing else in the
    plan changes. A plan cut at 200 kB (not valid JSON) is cleaned as text. Batches, so ledger writes never wait long. Returns
    the number of plans changed (None when the ledger is off)."""
    if _db() is None:
        return None
    cut = (now or time.time()) - IP_KEEP_DAYS * 86400
    lo = _DB.get('ip_done', -1e18) - 86400               # this process already cleaned everything before its last cut (+ a day)
    like = ' OR '.join('plan LIKE ?' for _ in NET_KEYS)
    pats = ['%%"%s": "%%' % k for k in NET_KEYS]
    changed, last = 0, -1
    while True:
        rows = _run('SELECT rowid, iid, plan FROM plans WHERE at >= ? AND at < ? AND rowid > ? AND (%s) ORDER BY rowid LIMIT ?' % like,
                    (lo, cut, last, *pats, batch))
        if rows is None:
            return changed                                # a failed read: try again next time (ip_done not moved)
        if not rows:
            _DB['ip_done'] = cut
            return changed
        for rowid, iid, text in rows:
            last = rowid
            try:
                o = json.loads(text)
                new = json.dumps(o, default=str) if _blank(o) else text
            except (ValueError, TypeError):
                new = _NET_RE.sub(lambda m: '"%s": null' % m.group(1), text or '')
            if new != text:
                _run('UPDATE plans SET plan = ? WHERE iid = ?', (new, iid))
                changed += 1


# Plan keep times (2026-11-18, QA SRV-V2 fix package 5): a plan nobody signed is kept 5 days (enough to debug "why didn't they
# sign?"), every other plan 30 days. Check 2 needs a plan for about a day; kivystats keeps its own table, the chain keeps the rest.
# Signed = a landed transaction or a check record names the plan.
PLAN_KEEP_UNSIGNED_DAYS, PLAN_KEEP_DAYS = 5, 30


def prune_plans(now=None):
    """Delete plans past their keep time; returns the number deleted (None when the ledger is off or the delete failed)."""
    if _db() is None:
        return None
    now = now or time.time()
    a = _run('DELETE FROM plans WHERE at < ? AND iid NOT IN (SELECT iid FROM txs WHERE iid IS NOT NULL) '
             'AND iid NOT IN (SELECT iid FROM checks WHERE iid IS NOT NULL) RETURNING iid', (now - PLAN_KEEP_UNSIGNED_DAYS * 86400,))
    b = _run('DELETE FROM plans WHERE at < ? RETURNING iid', (now - PLAN_KEEP_DAYS * 86400,))
    if a is None or b is None:
        return None
    return len(a) + len(b)


def _prune_plans_logged():
    try:
        n = prune_plans()
        if n:
            print('kivy ledger: %d plan(s) past their keep time deleted (unsigned %d days, signed %d days)'
                  % (n, PLAN_KEEP_UNSIGNED_DAYS, PLAN_KEEP_DAYS), flush=True)
    except Exception as exc:
        print('kivy ledger: plan pruning failed (%s)' % type(exc).__name__, flush=True)


def _forget_ips_logged():
    try:
        n = forget_ips()
        if n:
            print('kivy ledger: visitor IPs blanked in %d plan(s) older than %d days' % (n, IP_KEEP_DAYS), flush=True)
    except Exception as exc:
        print('kivy ledger: IP pruning failed (%s)' % type(exc).__name__, flush=True)


def _sync(diary, plan_rows=None, copy=False, always=True):
    """The names (every 10 minutes) and the plans (at a start and every 6 hours) against the old files."""
    for what, fn in (('names', lambda: sync_labels(diary, always=always) if diary else None),
                     ('plans', lambda: compare_plans(plan_rows, copy=copy) if plan_rows else None)):
        try:
            fn()
        except Exception as exc:
            if what == 'names':
                reads_off('not compared')
            print('kivy ledger: %s not compared (%s)' % (what, type(exc).__name__), flush=True)


SYNC_EVERY = 600


def _daily(diary=None, plan_rows=None):
    from . import settings as _s
    time.sleep(2)                                    # the first requests come first; until then names are read from the diary
    _sync(diary, plan_rows, copy=True)
    time.sleep(60)                                   # IPs: also soon after a start — promotes restart the service more often than 6 h
    _forget_ips_logged()
    _prune_plans_logged()
    n = 0
    while True:
        if _DB['failed']:                            # it could not be opened: tried again every minute, compared when it opens
            time.sleep(RETRY)
            _retry()
            if not _DB['failed']:
                _sync(diary, plan_rows, copy=True)
            continue
        time.sleep(SYNC_EVERY)
        n += 1
        if n % (3600 * 6 // SYNC_EVERY):
            _sync(diary, always=False)
            continue
        _forget_ips_logged()
        _prune_plans_logged()
        try:
            compare(_s.DATA / 'checks.jsonl')
            sound()
            _run("DELETE FROM jobs WHERE state = 'done' AND done < ?", (time.time() - 7 * 86400,))
        except Exception:
            pass
        _sync(diary, plan_rows)
