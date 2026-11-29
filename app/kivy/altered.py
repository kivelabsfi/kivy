"""A transaction the wallet changed before signing: the warning in that wallet's own Activity (2026-11-27, item 2).

What lands sometimes starts with every input Kivy built and Kivy's first command, then does more: commands past the fee the page
adds, or one put in between (kivy/proof.py altered) — a wallet, an extension or a page that adds steps. Until 2026-11-27 only the
operator heard of it (its own 🚨, tools/watchdog.py). Now that wallet sees it too: ⚠️ and one sentence (TEXT; TEXT_FAILED when the
transaction failed on chain and moved nothing but its network fee) on that transaction's row in its Activity; the AI's activity tool,
its memory of the wallet and the chat's "my last transactions" carry the same sentence. The operator hears of every warning at once
(🚨, tools/watchdog.py operator_alerts), whatever check 2 found.

A stranger must never put this warning on someone else's wallet. Anyone can build a plan for any address and report that wallet's
next transaction against it (item 14), and a wallet's own app can build the same start as Kivy (a claim, a close) and add to it, so
"it starts like Kivy's plan" is no proof the plan was the wallet's. The warning goes on only with proof (decide):
  · the plan is the wallet's own: its sign-in came with the build or the report, or the plan carries Kivy's flat fee and what landed
    paid it to Kivy's fee address (only Kivy's page adds that payment; a wallet's own app never pays Kivy);
  · it landed after its plan, within half an hour (the page builds at Approve), signed by the plan's wallet;
  · what landed carries an expiry (Kivy builds every transaction to expire after the next epoch, 24-48 h), so the plan it really came
    from was built at most two days before it landed;
  · no other plan of that wallet from those days — the plan store keeps three (check2.IntentStore.DISK_KEEP) — can be this
    transaction unchanged: one that is exactly what landed, or one Kivy kept no fingerprint of (a send the page builds counts only
    beside a sign-in, and only from that half hour: a send never pays Kivy's fee) — and no other plan holds it with proof.
Without that proof — a one-step card (it carries no Kivy fee) from a wallet that is not signed in — the warning stays off the wallet;
the operator still gets the 🚨. No check record, no numbers, no Walrus record: the warning lives only in its own file (FILE), read
back by digest. A privacy removal takes it out (tools/diary_remove.py, under the file's lock).
"""
# How it runs: imported by kivy/check2.py (verify_later: warn), kivy/memory.py (activity_labels for GET /api/tx/labels, wallet_memory)
# and kivy/journeys.py (recent_activity). FILE: DATA/wallet_warnings.jsonl, one JSON line per warned transaction, appended by the
# service under an exclusive lock on the file (tools/diary_remove.py rewrites it in place under the same lock).
# Tests: tests/test_upgradewarn_20261127.py.
import fcntl
import json
import threading
import time

from .settings import DATA

FILE = DATA / 'wallet_warnings.jsonl'
TEXT = ('Your wallet changed this transaction before signing: it did more than the plan Kivy built. Check your wallet app and the sites '
        'connected to it.')
# the same for a transaction that failed on chain: it tried to do more, and only its network fee moved (review 2026-11-27)
TEXT_FAILED = ('Your wallet changed this transaction before signing: it tried to do more than the plan Kivy built. It failed, so only the '
               'network fee was spent. Check your wallet app and the sites connected to it.')
_LOCK = threading.Lock()
_READ = {'key': None, 'rows': {}}                     # the file's rows, kept while its name, size and time stay the same


def _rows():
    """{digest: (the wallet that signed it, failed on chain)} from FILE — None for a digest a privacy removal took out (its "removed"
    row wins wherever it stands); {} when the file is missing or can't be read."""
    try:
        st = FILE.stat()
    except OSError:
        return {}
    key = (str(FILE), st.st_size, st.st_mtime_ns)
    if _READ['key'] != key:
        rows = {}
        try:
            for line in FILE.read_text(encoding='utf-8', errors='replace').splitlines():
                try:
                    r = json.loads(line)
                except ValueError:
                    continue                          # a line still being written: the next read has it whole
                if not isinstance(r, dict) or not r.get('digest'):
                    continue
                if r.get('removed'):                  # tools/diary_remove.py: never shown again, never written again
                    rows[str(r['digest'])] = None
                elif r.get('address') and rows.get(str(r['digest']), ()) is not None:
                    rows.setdefault(str(r['digest']), (str(r['address']).lower(), r.get('failed') is True))
        except OSError:
            return {}
        _READ.update(key=key, rows=rows)
    return _READ['rows']


def get(digests, owner=None):
    """{digest: its sentence} for those of `digests` that carry the warning; owner: only the ones that wallet signed."""
    rows, me = _rows(), str(owner or '').lower()
    return {d: TEXT_FAILED if rows[d][1] else TEXT for d in digests or () if rows.get(d) and (not me or rows[d][0] == me)}


def _near(address, t0, t1):
    """{plan id: plan} of every plan for this wallet built between t0 and t1, from the disk store and memory; None when the disk store
    could not be read (no warning is decided on a half-read). The address narrows the rows in the store first (a plan holds it in its
    text), the plan's own address field decides."""
    rows = _INTENTS._db('SELECT iid, data FROM intents WHERE at BETWEEN ? AND ? AND instr(lower(data), ?) > 0', (t0, t1, address), none=True)
    if rows is None:
        return None
    out = {}
    for i, d in rows:
        try:
            v = json.loads(d)
        except ValueError:
            continue
        if str(v.get('address') or '').lower() == address:
            out[i] = v
    for i, v in list(_INTENTS.items()):
        if str(v.get('address') or '').lower() == address and t0 <= float(v.get('at') or 0) <= t1:
            out[i] = v
    return out


def decide(it, iid, digest, shape, t_landed, sender, fee_paid, expires):
    """('sign-in' or 'fee', '') when the warning may go on the wallet of plan `it` for what landed (shape, t_landed in seconds, sender:
    the chain's; fee_paid: Kivy's fee reached Kivy's fee address in it, check2.check_tx; expires: the last epoch it could run in, from
    its own expiry, None = none); else (None, the reason in a few words)."""
    if not PROOF.altered((it or {}).get('fp'), shape, (it or {}).get('fee_sui')):
        return None, "not Kivy's transaction with more added"
    me = str(it.get('address') or '').lower()
    if not sender or str(sender).lower() != me:
        return None, "not signed by the plan's wallet" if sender else 'its signer was not read'
    at = float(it.get('at') or 0)
    if t_landed is None or not at - PROOF.LANDED_MARGIN <= t_landed <= at + PROOF.PAGE_SEND_MAX:
        return None, 'it did not land within half an hour after its plan'
    if it.get('signed_in') or it.get('signed_in_report'):
        ev = 'sign-in'
    elif float(it.get('fee_sui') or 0) > 0 and fee_paid:
        ev = 'fee'
    else:
        return None, "no proof the plan was the wallet's own (no sign-in, and no Kivy fee paid)"
    # no expiry: Kivy's bytes could have been signed any time after their plan, and that plan may be gone from the store (the builder
    # builds without one only when it could not read the epoch for 12 hours)
    if not isinstance(expires, int) or isinstance(expires, bool) or expires <= 0:
        return None, 'it carries no expiry, so the plan it came from may be older than the plan store'
    held = _INTENTS.holder(digest)
    if held and held != iid:
        return None, 'another plan holds this transaction'
    # every plan of the wallet the store keeps: Kivy's bytes stay valid until the next epoch ends, so a wallet may sign them up to two
    # days after Approve — the plan it really signed can be older than this one's half hour, and a stranger's plan built meanwhile with
    # the same start must not warn then (review 2026-11-27: the owner's card built 25 h earlier was out of a one-day look-back)
    near = _near(me, t_landed - _INTENTS.DISK_KEEP, t_landed + PROOF.LANDED_MARGIN)
    if near is None:
        return None, 'the plan store could not be read'
    half = t_landed - PROOF.PAGE_SEND_MAX - PROOF.LANDED_MARGIN
    for i, q in near.items():
        if i == iid:
            continue
        if q.get('fp'):
            if PROOF.fp_match(q['fp'], shape, q.get('fee_sui')):
                return None, 'another plan of this wallet is exactly what landed'
        elif q.get('kind') != 'check-send' or (ev == 'sign-in' and float(q.get('at') or 0) >= half):
            return None, 'another plan of this wallet has no fingerprint to compare'   # a page send: only beside a sign-in, that half hour
    return ev, ''


def warn(digest, iid, it, shape, t_landed, sender, fee_paid, expires=None, failed=False):
    """check2.verify_later: put the warning on the wallet when decide() allows it (once per transaction); failed: it failed on chain
    (TEXT_FAILED). True when it is there. Never raises: the operator's note that check 2 writes next must not depend on it."""
    try:
        ev, _why = decide(it, iid, digest, shape, t_landed, sender, fee_paid, expires)
        if not ev:
            return False
        with _LOCK:
            rows = _rows()
            if digest in rows:
                return rows[digest] is not None       # there already, or taken out by a privacy removal (never again)
            with open(FILE, 'a', encoding='utf-8') as fh:
                fcntl.flock(fh, fcntl.LOCK_EX)        # tools/diary_remove.py rewrites the file under the same lock
                fh.write(json.dumps({'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'digest': digest,
                                     'address': str(it.get('address') or '').lower(), 'iid': iid, 'proof': ev,
                                     **({'failed': True} if failed else {})}) + '\n')
        return True
    except Exception as exc:
        print('kivy check: wallet warning not written for %s… (%s)' % (str(digest)[:10], type(exc).__name__), flush=True)
        return False


# ── Names from the plan modules. check2 imports this module back at its end, so these imports come last (proof.py does the same). ──
from . import proof as PROOF  # noqa: E402
from .check2 import _INTENTS  # noqa: E402
