"""The site's door to the chain gateway (kivy-chain): balances ask it first, the send check and transaction details have it as backup; one fixed check every 10 minutes.

2026-11-25 "A": stop comparing every read with the gateway (site/shadow.py, 2026-11-12..25: 1,276 reads, none wrong), use it.
What asks whom, and why (design check 2026-11-25, reports/2026-11-25-gateway-switch.md):
  balances         gateway first, then Sui GraphQL, then the builder. The busiest read; a card's amounts are checked again by the
                   build's own simulation and by check 1 on another source (a dust sweep checks each coin's size after the build).
  object kind      (send check): Sui GraphQL first; when it FAILED the gateway may add a "program / object" warning, never remove one.
  transaction      details shown to the user: Sui GraphQL first; when it FAILED, the gateway's settled SUCCESS. Never a failure (it
                   would unlock Approve again) and never check 2's reads: its value is a second source beside the builder's facts.
  .sui names       not here: nothing later catches a wrong address, so no single provider may decide one (GraphQL, then grpc-name).
  sign-in          not here: it decides who you are; no paid provider offers the check.
Rules: never raises and never invents — every answer is checked for shape and is complete, or it is None and the caller runs the
path it had before. One total deadline per call, headers included, no retry. A timeout, or three slow or broken answers in a row,
opens the breaker: user requests skip the gateway and one background probe (the same kind of read) closes it again, so a hung or
slow gateway costs a few short waits in all, not one per request. Only the live service on
mainnet uses it (off at import: tests, tools and the staging twin run the old path). Nothing printed or kept holds an address, a
name, a digest or an amount.
"""
# How it runs: imported by kivy/chainreads.py, fallback.py, txreads.py, release.py; server.py's start-up block calls start().
# Lines: 'kivy chaindoor:' at start and when the breaker opens or closes; 'kivy canary:' one per check (tools/watchdog.py alerts).
# Tests: tests/test_chaindoor_20261125.py.
import http.client
import json
import os
import re
import secrets
import socket
import threading
import time
from urllib.parse import urlencode, urlsplit

from . import settings

ON = False                                            # set by start(): the live service only
TOKEN_FILE = settings.DATA / 'chain.token'            # the gateway's password: made once by the service, handed to kivy-chain by systemd
BAL_SECS, KIND_SECS, TX_SECS = 1.5, 1.5, 1.5          # a call's whole time, connecting included
SLOW_ANS = 0.5                                        # a balance answer slower than this counts as a failure (Sui GraphQL takes ~0.6 s)
SLOW_WALLET, SLOW_MAX = 600, 2000                     # a wallet the gateway could not list in time (or in full) skips it 10 minutes
PROBE_EVERY, PROBE_GOOD = 10, 2                       # breaker open: probe at once, then every 10 s; two quick good answers close it
PROBE_WAIT, PROBE_CALM = (0, 60, 300), 600            # opened again within 10 minutes of closing: wait longer before the first probe
FAILS_OPEN = 3                                        # server errors / broken answers in a row that open the breaker
MAX_BYTES = 2_000_000
CANARY_EVERY, CANARY_AGAIN = 600, 6                   # one fixed check every 10 minutes; a difference is read again after 6 s
_LOCK = threading.Lock()                              # guards the state below; never held during a call
_TOKEN = {'v': '', 'bad_until': 0.0}
_S = {'ok': 0, 'fallback': 0, 'open': False, 'fails': 0, 'kinds': {}, 'again': 0, 'closed_at': 0.0}
_SLOW = {}                                            # wallet -> skip the gateway until
_ADDR = re.compile(r'0x[0-9a-fA-F]{64}')
_INT = re.compile(r'\d{1,40}')
_SINT = re.compile(r'-?\d{1,40}')
_NET = {'fn': lambda: '', 'fee': lambda: ''}             # the network; Kivy's public fee address (the canary's wallet)


class _No(Exception):
    """No usable answer; the word says why (a fixed list, never data)."""


# ── one call ──
class _Sock(socket.socket):
    """Every read shares one deadline (`end`): a reply that trickles in, headers or body, ends on time."""
    end = 0.0

    def recv_into(self, *a, **k):
        left = self.end - time.monotonic()
        if left <= 0:
            raise TimeoutError
        self.settimeout(left)
        return super().recv_into(*a, **k)


def _get(path, params, secs):
    """One GET to the gateway, `secs` seconds in all -> its JSON object. Raises _No(word)."""
    u = urlsplit(settings.GATEWAY)
    c = http.client.HTTPConnection(u.hostname, u.port)  # no proxy, no redirects
    s = _Sock(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.end = time.monotonic() + secs
        s.settimeout(secs)
        s.connect((u.hostname, u.port))
        c.sock = s
        c.request('GET', path + '?' + urlencode(params), headers={'x-kivy-chain-token': _TOKEN['v']})
        r = c.getresponse()
        body = r.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise _No('too_big')
        if r.status != 200:
            raise _No('http_%d' % r.status if r.status in (400, 401, 404, 502, 503, 504) else 'http_other')
        d = json.loads(body)
        if not isinstance(d, dict) or d.get('ok') is not True:
            raise _No('shape')
        return d
    except _No:
        raise
    except TimeoutError:
        raise _No('timeout')
    except ConnectionRefusedError:
        raise _No('refused')
    except (OSError, http.client.HTTPException):
        raise _No('reset')
    except (ValueError, RecursionError):
        raise _No('shape')
    finally:
        c.close()
        s.close()


def usable():
    """May this process ask the gateway right now?"""
    return ON and not _S['open'] and bool(_TOKEN['v']) and time.time() >= _TOKEN['bad_until'] and _NET['fn']() == 'mainnet'


def _ask(path, params, secs, check, live=True):
    """check(answer) -> the value, or None when the answer has the wrong shape. Returns the value or None; counts; trips the breaker
    (live reads only: the index behind /tx can be slow without the gateway being in trouble)."""
    if not usable():
        return None, 'off'
    t0 = time.monotonic()
    try:
        v = check(_get(path, params, secs))
        if v is None:
            raise _No('shape')
    except _No as exc:
        why = str(exc)
        _failed(why, live)
        return None, why
    except Exception:
        _failed('shape', live)
        return None, 'shape'
    slow = live and time.monotonic() - t0 > SLOW_ANS
    with _LOCK:
        _S['ok'] += 1
        if live and not slow:
            _S['fails'] = 0
    if slow:                                          # used, but a third slow one in a row goes back to Sui GraphQL
        _failed('slow', live, count=False)
        return v, 'slow'
    return v, ''


def _failed(why, live, count=True):
    opened, wait = False, 0
    with _LOCK:
        _S['fallback'] += 1 if count else 0
        _S['kinds'][why] = _S['kinds'].get(why, 0) + 1
        if why == 'http_401':                         # the password was refused: 60 s without the gateway, then the file is read again
            _TOKEN['bad_until'] = time.time() + 60
        elif live and why in ('timeout', 'slow', 'http_503', 'http_504', 'http_502', 'reset', 'shape', 'too_big', 'http_other'):
            _S['fails'] += 1
            if not _S['open'] and (why == 'timeout' or _S['fails'] >= FAILS_OPEN):
                _S['open'] = opened = True
                _S['again'] = min(_S['again'] + 1, len(PROBE_WAIT) - 1) if time.time() - _S['closed_at'] < PROBE_CALM else 0
                wait = PROBE_WAIT[_S['again']]
    if why == 'http_401':
        print('kivy chaindoor: the gateway refused the password; not asked for 60 s', flush=True)
        _load_token()
    if opened:
        print('kivy chaindoor: skipped (%s), reads use Sui GraphQL until a probe answers' % why, flush=True)
        threading.Thread(target=_probe, args=(wait,), daemon=True, name='kivy-chaindoor-probe').start()


def _probe(wait=0):
    """While the breaker is open: read a new, unused address's balances (the read that is protected; nobody can fill that address with
    coins) until two quick, complete answers in a row, then close. Never on a user's request. The first try is at once — one wallet's own slow list closes again in milliseconds —
    unless it opened again soon after closing."""
    time.sleep(wait)
    good = 0
    while good < PROBE_GOOD:
        try:
            good = good + 1 if _rows(_get('/balances', {'a': '0x' + secrets.token_hex(32), 'fresh': '1'}, SLOW_ANS)) is not None else 0
        except Exception:
            good = 0
        if not good:
            time.sleep(PROBE_EVERY)
    with _LOCK:
        _S['open'], _S['fails'], _S['closed_at'] = False, 0, time.time()
    print('kivy chaindoor: back, balances ask the gateway first again', flush=True)


# ── the three reads ──
def _nt(t):
    """0x000…02::sui::SUI == 0x2::sui::SUI; only the package part ignores capitals (::aa::AA and ::aA::AA are two coins)."""
    p, sep, rest = re.sub(r'0x0+(?=[0-9a-fA-F])', '0x', str(t or '')).partition('::')
    return p.lower() + sep + rest


def _rows(d, only=None):
    """The answer's [(type, amount)] when it is complete and every row is sound, else None. only: look at these types alone."""
    rows, seen = [], set()
    if d.get('complete') is not True or not isinstance(d.get('balances'), list):
        return None
    for x in d['balances']:
        t, n = (x.get('coinType'), x.get('totalBalance')) if isinstance(x, dict) else (None, None)
        if only is not None and _nt(t) not in only:
            continue
        if not isinstance(t, str) or '::' not in t or not isinstance(n, str) or not _INT.fullmatch(n) or _nt(t) in seen:
            return None
        seen.add(_nt(t))
        if int(n):                                    # the node also lists coins the wallet once held, at zero; GraphQL leaves them out
            rows.append((t, n))
    return rows


def balances(address):
    """[(coin type, amount as text)] — every coin of the wallet, read now (fresh=1: never the gateway's own copy, so a balance after
    signing is as new as it was). None = ask the old way."""
    a = str(address or '').lower()
    if not _ADDR.fullmatch(a) or _SLOW.get(a, 0) > time.time():
        return None
    d, why = _ask('/balances', {'a': a, 'fresh': '1'}, BAL_SECS, lambda x: x if isinstance(x.get('balances'), list) else None)
    rows = _rows(d) if d else None
    if (d and rows is None) or why in ('timeout', 'slow'):   # a wallet with too many coins: its own slowness must not repeat
        with _LOCK:
            if len(_SLOW) >= SLOW_MAX:
                _SLOW.clear()
            _SLOW[a] = time.time() + SLOW_WALLET
    return rows


def kind(address):
    """'package' | 'object' when the gateway says so, else None. Backup of the send check when Sui GraphQL failed: it can only make the
    answer worse — "nothing there" from one paid provider never turns the warning off."""
    a = str(address or '').lower()
    if not _ADDR.fullmatch(a):
        return None
    k = _ask('/object-kind', {'a': a, 'fresh': '1'}, KIND_SECS,
             lambda d: d.get('kind') if d.get('kind') in ('package', 'object', 'account') else None, live=False)[0]
    return k if k in ('package', 'object') else None


def tx(digest):
    """A settled, SUCCESSFUL transaction in the shape Sui GraphQL gives it. None = not known (also: failed, not in a checkpoint yet, or
    its balance changes are not there yet). Backup of what the user is shown, when Sui GraphQL failed."""
    if not re.fullmatch(r'[1-9A-HJ-NP-Za-km-z]{32,44}', str(digest or '')):
        return None
    return _ask('/tx', {'d': digest, 'fresh': '1'}, TX_SECS, lambda d: _tx_shape(d, digest), live=False)[0]


def _tx_shape(d, digest):
    t = d.get('tx')
    if d.get('found') is not True or not isinstance(t, dict) or t.get('digest') != digest or not _ADDR.fullmatch(str(t.get('sender') or '')):
        return None
    when = str(t.get('timestamp') or '')
    if t.get('status') != 'SUCCESS' or not re.match(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d', when) or not t.get('checkpoint'):
        return None
    g = t.get('gas') if isinstance(t.get('gas'), dict) else {}
    gas = {k: g.get(k) for k in ('computationCost', 'storageCost', 'storageRebate')}
    if not all(_INT.fullmatch(str(v)) for v in gas.values()) or not isinstance(t.get('balanceChanges'), list):
        return None
    nodes = []
    for b in t['balanceChanges']:
        if 'owner' not in b or not isinstance(b.get('coinType'), str) or '::' not in b['coinType'] or not _SINT.fullmatch(str(b.get('amount'))):
            return None
        nodes.append({'owner': {'address': b['owner']} if b['owner'] else None, 'coinType': {'repr': b['coinType']}, 'amount': str(b['amount'])})
    if not nodes:                                     # every real success at least pays its network fee
        return None
    return {'digest': digest, 'sender': {'address': str(t['sender']).lower()},
            'effects': {'status': 'SUCCESS', 'timestamp': when, 'executionError': None, 'balanceChanges': {'nodes': nodes},
                        'gasEffects': {'gasSummary': gas}}}


# ── the canary: one fixed question both ways, however many users there are ──
def canary_once(gql_rows, address, types):
    """Compare the fee address's balances of Kivy's own coins (anyone can send a public address junk coins): the gateway directly (not
    through the door: no fallback, no breaker) and Sui GraphQL. -> the words of one 'kivy canary:' line."""
    ours = {_nt(t) for t in types}
    def both():
        g = s = None
        try:
            g = _rows(_get('/balances', {'a': address, 'fresh': '1'}, 5), ours)
            gw = None if g is not None else 'shape'
        except _No as exc:
            gw = str(exc)
        except Exception:
            gw = 'shape'
        try:
            s = gql_rows(address)
        except Exception:
            s = None
        return g, gw, s
    num = lambda rows: {_nt(t): int(n) for t, n in rows if int(n) and _nt(t) in ours}
    for again in (False, True):
        g, gw, s = both()
        if g is None and s is None:
            return 'no answer from both'
        if g is None:
            return 'no answer from the gateway (%s)' % gw
        if s is None:
            return 'no answer from Sui GraphQL'
        if len(s) >= 500:                             # its reader stops at 500 coins: a cut list compares nothing, and that is said
            return 'not run (too many coins at the fee address)'
        a, b = num(s), num(g)
        if a == b:
            return 'same'
        if not again:
            time.sleep(CANARY_AGAIN)                  # the two sides may be a few seconds apart
    return 'differs: %d amounts, %d only on the gateway, %d only on GraphQL' % (
        sum(1 for t in a.keys() & b.keys() if a[t] != b[t]), len(b.keys() - a.keys()), len(a.keys() - b.keys()))


def _canary(gql_rows, types):
    time.sleep(60)                                    # after a release the gateway restarts too
    while True:
        try:
            if _NET['fn']() == 'mainnet':
                print('kivy canary: ' + canary_once(gql_rows, _NET['fee'](), types()), flush=True)
        except Exception as exc:
            print('kivy canary: not run (%s)' % type(exc).__name__, flush=True)
        time.sleep(CANARY_EVERY)


# ── start (server.py's start-up block, the live service only) ──
def _load_token():
    try:
        _TOKEN['v'] = TOKEN_FILE.read_text().strip()
    except OSError:
        _TOKEN['v'] = ''
    if len(_TOKEN['v']) < 32:
        _TOKEN['v'] = ''


def _make_token():
    """The service makes the password file once; an existing one is never touched."""
    try:
        fd = os.open(str(TOKEN_FILE), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o640)
    except OSError:
        return
    with os.fdopen(fd, 'w') as f:
        f.write(secrets.token_hex(32))


def start(net, gql_rows, fee, types):
    """Switch the door on: net() -> the network; gql_rows(address) -> [(type, amount)] from Sui GraphQL; fee() -> Kivy's public fee
    address (the canary asks about it); types() -> Kivy's coin types. Returns True when on. KIVY_CHAINDOOR=0 keeps it
    off (exactly the old path)."""
    global ON
    if settings.STAGE != 'live' or os.environ.get('KIVY_CHAINDOOR') == '0' or urlsplit(settings.GATEWAY).hostname != '127.0.0.1':
        print('kivy chaindoor: off', flush=True)
        return False
    _make_token()
    _load_token()
    _NET.update(fn=net, fee=fee)
    ON = bool(_TOKEN['v'])
    print('kivy chaindoor: %s' % ('on (balances first; backup for the send check and shown transactions)' if ON else 'off (no password file)'), flush=True)
    if ON:
        threading.Thread(target=_canary, args=(gql_rows, types), daemon=True, name='kivy-canary').start()
    return ON


def state():
    """For /health: words and counts only."""
    with _LOCK:
        return {'on': ON, 'switch': os.environ.get('KIVY_CHAINDOOR') != '0', 'ok': _S['ok'], 'fallback': _S['fallback'], 'skipped': _S['open']}
