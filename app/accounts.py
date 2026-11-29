"""Kivy accounts: wallet sign-in, Terms agreements, and the chats the server kept before 2026-11-22.

Since 2026-11-22 saved chats live in the user's browser; the server stores none. The files below are what it kept
from 2026-10-15 (chat history under the signed-in wallet) until then: the page moves them into the browser on sign-in and
deletes them here (delete_chat 'all').

Sign-in: the server hands out a one-time message, the user's wallet signs it (a free
personal-message signature, not a transaction), and we check the signature belongs to
the claimed address before handing out a signed cookie. Each address's chats live in
their own file, named by a hash of the address; the server only ever opens the file
for the address inside a valid cookie, so nobody can read anyone else's chats.
(Google/zkLogin sign-in was removed the same day.)
"""
# How it runs: imported by site/server.py inside the kivy-site service (:8772); nothing here runs on its own.
# Routes in server.py that use it: /api/auth/challenge (challenge), /api/auth/wallet (sign_in_wallet, record_sign_in,
# make_cookie), /api/auth/logout (log_out_everywhere), /api/me (email_from_cookie), /api/chats (list_chats),
# /api/chats/delete (delete_chat; /api/chats/save answers 410 since 2026-11-22), /api/terms (terms_on, agreed), the Terms gate before
# building any transaction (agreed), and /internal/customers for the kivystats dashboard (reads customers.db read-only).
# The "email" names below are historical: since wallet sign-in it holds the lower-case wallet address.
# Files (all in the service's data folder): one encrypted chat file per account under chats/, the logout times file,
# customers.db (sign-ins + signed Terms), the terms_on switch file, and two private keys (cookie signing, chat encryption)
# created on first use. walrus/export_records.py reads customers.db to save each signed agreement to Walrus.
import base64
import contextlib
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import urllib.request
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, utils as ec_utils

HOME = Path(__file__).resolve().parent
from kivy.settings import DATA                      # noqa: E402  KIVY_DATA (2026-11-14)
from kivy import limitstore as STORE                # noqa: E402  open sign-in challenges in limits.db when the service turned it on
CHATS = DATA / 'chats'
# __Host- names (2026-11-15, "go B"): the browser takes these cookies only from kivy.kivelabs.xyz itself (Secure, Path=/, no
# Domain), so another *.kivelabs.xyz site can't plant a Kivy sign-in. The old names (kivy_user / kivy_login) are no longer read: a
# browser signed in before the switch signs in again once.
USER_COOKIE, USER_TTL = '__Host-kivy_user', 7 * 24 * 3600
LOGIN_COOKIE = '__Host-kivy_login'                   # the browser that asked for a sign-in challenge (review W2-1)
MAX_CHATS, MAX_TURNS, MAX_CHAT_BYTES = 40, 200, 150_000
ID_RE = re.compile(r'^[A-Za-z0-9_-]{1,40}$')
_lock = threading.Lock()
LOGOUTS = DATA / 'logouts.json'   # email -> time of the last Log out: every login pass issued before it stops working (red-team low #2)
_logouts = None


def _key():
    p = DATA / '.user_key'
    if not p.exists():
        p.write_bytes(secrets.token_bytes(32)); os.chmod(p, 0o600)
    return p.read_bytes()


# base64url decode that tolerates missing '=' padding (cookies, JWT parts).
def _b64d(s):
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))


# The sign-in cookie: base64(account) . expiry . HMAC-SHA256 with the server's private cookie key. Set by /api/auth/wallet.
def make_cookie(email):
    body = base64.urlsafe_b64encode(email.encode()).decode().rstrip('=') + '.' + str(int(time.time()) + USER_TTL)
    sig = hmac.new(_key(), body.encode(), hashlib.sha256).hexdigest()
    return body + '.' + sig


def _logout_at(email):
    global _logouts
    with _lock:
        if _logouts is None:
            try:
                _logouts = json.loads(LOGOUTS.read_text())
            except Exception:
                _logouts = {}
        return _logouts.get(email, 0)


# /api/auth/logout: remember "now" for this account, so every cookie issued before it is refused by email_from_cookie.
def log_out_everywhere(email):
    global _logouts
    _logout_at(email)
    with _lock:
        _logouts[email] = now = int(time.time())
        _logouts = {k: v for k, v in _logouts.items() if v > now - USER_TTL}   # older than any live pass: nothing left to cancel
        tmp = LOGOUTS.with_suffix('.tmp')
        tmp.write_text(json.dumps(_logouts)); os.chmod(tmp, 0o600); tmp.replace(LOGOUTS)


# The signed-in account for a request's Cookie header, or None (bad signature, expired, or issued before a logout).
# Called by server.py on every /api/me, /api/chats*, /api/terms and logout request.
def login_from_cookie(header):
    """The sign-in binding token /api/auth/challenge set in this browser, or None."""
    for part in (header or '').split(';'):
        k, _, v = part.strip().partition('=')
        if k == LOGIN_COOKIE and re.fullmatch(r'[A-Za-z0-9_-]{16,64}', v):
            return v
    return None


def email_from_cookie(header):
    for part in (header or '').split(';'):
        k, _, v = part.strip().partition('=')
        if k != USER_COOKIE:
            continue
        try:
            b, exp, sig = v.rsplit('.', 2)
            if not hmac.compare_digest(sig, hmac.new(_key(), (b + '.' + exp).encode(), hashlib.sha256).hexdigest()):
                return None
            if int(exp) < time.time():
                return None
            email = _b64d(b).decode()
            if int(exp) - USER_TTL < _logout_at(email):    # issued before this account's last Log out
                return None
            return email
        except Exception:
            return None
    return None


# The account's chat file: named by a hash of the account, so file names never show the address.
def _file(email):
    return CHATS / (hashlib.sha256(('kivy:' + email).encode()).hexdigest() + '.json')


# Chats are encrypted at rest (launch audit item 5, 2026-10-26): AES-256-GCM with a key used only for chats
# (data/.chat_key, 0600, never leaves the box). The file's own name is bound in (associated data), so one wallet's file copied
# over another's won't open. Files written before this are plain JSON: still read, and encrypted on their next save.
CHAT_MAGIC = b'KVC1'


def _chat_key():
    p = DATA / '.chat_key'
    if not p.exists():
        DATA.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix('.tmp')
        tmp.write_bytes(secrets.token_bytes(32)); os.chmod(tmp, 0o600)
        try:
            os.link(tmp, p)                            # first writer wins; never replace a key that already encrypted files
        except FileExistsError:
            pass
        tmp.unlink(missing_ok=True)
    return p.read_bytes()


def _seal(f, data):
    nonce = secrets.token_bytes(12)
    return CHAT_MAGIC + nonce + AESGCM(_chat_key()).encrypt(nonce, data, f.name.encode())


def _open(f, blob):
    if not blob.startswith(CHAT_MAGIC):
        return blob                                    # written before encryption: plain JSON
    return AESGCM(_chat_key()).decrypt(blob[4:16], blob[16:], f.name.encode())


# /api/chats: every saved chat of the signed-in account ([] when none or unreadable).
def list_chats(email):
    try:
        f = _file(email)
        return json.loads(_open(f, f.read_bytes()))
    except Exception:
        return []


def _write(email, chats):
    CHATS.mkdir(parents=True, exist_ok=True)
    f = _file(email); tmp = f.with_suffix('.tmp')
    tmp.write_bytes(_seal(f, json.dumps(chats[:MAX_CHATS]).encode())); os.chmod(tmp, 0o600); tmp.replace(f)


# Validate and cap one chat the page sent (id format, turn count and sizes) before it is stored.
def _clean(chat):
    cid = str(chat.get('id') or '')
    if not ID_RE.match(cid):
        raise ValueError('bad id')
    turns = []
    for t in (chat.get('turns') or [])[-MAX_TURNS:]:
        turns.append({'u': str(t.get('u') or '')[:4000], 't': str(t.get('t') or '')[:8000],
                      'ts': int(t.get('ts') or 0) if str(t.get('ts') or '0').isdigit() else 0,
                      'p': t.get('p') if isinstance(t.get('p'), dict) else None, **({'a': 1} if t.get('a') else {})})   # a: Kivy's own next step (2026-11-13)
    out = {'id': cid, 'title': str(chat.get('title') or '')[:80], 'turns': turns,
           'ts': int(chat.get('ts') or time.time() * 1000)}
    if len(json.dumps(out)) > MAX_CHAT_BYTES:
        raise ValueError('chat too large')
    return out


_ROOM = {'t': 0, 'ok': True}


def _room_for_new():
    """All saved chats together stay under a budget (audit V13): a NEW wallet's first save is refused when it's full;
    existing histories keep saving. Measured at most once a minute."""
    if time.time() - _ROOM['t'] > 60:
        try:
            files = list(CHATS.glob('*.json')) if CHATS.exists() else []
            _ROOM['ok'] = len(files) < 20000 and sum(f.stat().st_size for f in files) < 1_000_000_000
        except Exception:
            _ROOM['ok'] = True
        _ROOM['t'] = time.time()
    return _ROOM['ok']


# Insert or replace one chat (newest first unless index is given). No route calls it since 2026-11-22 (chats live in the
# browser); kept for tests/test_chat_encryption.py until the last server copies are purged.
def save_chat(email, chat, index=None):
    c = _clean(chat)
    if not _file(email).exists() and not _room_for_new():
        raise ValueError('chat storage is full right now')
    with _lock:
        old = list_chats(email)
        chats = [x for x in old if x.get('id') != c['id']]
        chats.insert(max(0, min(len(chats), index)) if isinstance(index, int) else 0, c)
        while len(chats) > 1 and len(json.dumps(chats)) > 2_000_000:   # one account keeps at most ~2 MB: the oldest chats go first (review F-10)
            chats.pop()
        if not _room_for_new() and len(json.dumps(chats)) > len(json.dumps(old)):   # full: a history may shrink, never grow (review W2-7)
            raise ValueError('chat storage is full right now')
        _write(email, chats)


# /api/chats/delete: one chat, or id 'all' once the page has moved them into the browser (2026-11-22); nothing left = no file
def delete_chat(email, cid):
    with _lock:
        left = [] if str(cid) == 'all' else [x for x in list_chats(email) if x.get('id') != str(cid)]
        if left:
            _write(email, left)
        else:
            _file(email).unlink(missing_ok=True)


# ── wallet sign-in ──
ADDR = re.compile(r'^0x[0-9a-f]{64}$')
GRAPHQL = 'https://graphql.mainnet.sui.io/graphql'
SHADOW_HOOK = None                                    # server.py's start-up block sets it (chain gateway shadow mode, 2026-11-12)
_pending = {}            # nonce -> (address, message, expires, visitor ip or None, browser binding hash) — store off/failing only
_plock = threading.Lock()  # guards _pending: concurrent sign-ins crashed iterating it (review 2026-11-04 S-2)
PENDING_PER_IP = 20      # open sign-ins one visitor address may hold at once (W-6)

# Terms of Service (2026-10-24): the sign-in message doubles as the agreement, so the user signs once. Switched on by
# the file data/terms_on (after the owner approves the text); each signed agreement is kept in data/customers.db with the
# wallet address, time, exact message and signature, and saved to the wallet's Walrus space by projects/kivy/walrus.
TERMS_VERSION = 'v1'
TERMS_URL = 'https://kivy.kivelabs.xyz/terms'
SITE_HOST = 'kivy.kivelabs.xyz'                     # named in every sign-in message, so a signature asked for on another site reads wrong (review W3-8)
CUSTOMERS = DATA / 'customers.db'


# True when the Terms step is switched on (a flag file in the data folder).
def terms_on():
    return (DATA / 'terms_on').exists()


# customers.db, created on first use: customers (one row per wallet that signed in) and agreements (each signed Terms).
_CDB_READY = []


# The customers database: tables made once per process (not 3 statements per call), committed and CLOSED after each use
# (a bare `with sqlite3.connect()` commits but leaves the connection open — W-2, 2026-11-07).
@contextlib.contextmanager
def _cdb():
    c = sqlite3.connect(CUSTOMERS, timeout=10)
    try:
        if not _CDB_READY:
            c.executescript('CREATE TABLE IF NOT EXISTS customers (address TEXT PRIMARY KEY, first_seen REAL, last_seen REAL, sign_ins INTEGER);'
                            'CREATE TABLE IF NOT EXISTS agreements (id INTEGER PRIMARY KEY, address TEXT, version TEXT, ts REAL, message TEXT, signature TEXT);'
                            'CREATE INDEX IF NOT EXISTS agreements_addr ON agreements(address);')
            _CDB_READY.append(True)
        with c:
            yield c
    finally:
        c.close()


def record_sign_in(address, message, signature):
    """A verified sign-in: the customer row, and the agreement when the message carried the Terms."""
    now = time.time()
    with _cdb() as c:
        c.execute('INSERT INTO customers VALUES(?,?,?,1) ON CONFLICT(address) DO UPDATE SET last_seen = excluded.last_seen, '
                  'sign_ins = sign_ins + 1', (address, now, now))
        v = re.search(r"Kivy's Terms of Service \((v\d+)\)", message or '')
        if v:
            c.execute('INSERT INTO agreements(address, version, ts, message, signature) VALUES(?,?,?,?,?)',
                      (address, v.group(1), now, message, signature))


def agreed(address):
    """When the wallet agreed to the current Terms (unix time), or None."""
    address = str(address or '').lower()
    if not ADDR.match(address) or not CUSTOMERS.exists():
        return None
    with _cdb() as c:
        r = c.execute('SELECT max(ts) FROM agreements WHERE address = ? AND version = ?', (address, TERMS_VERSION)).fetchone()
    return r[0] if r and r[0] else None


# /api/auth/challenge: a one-time message for the wallet to sign (valid 10 minutes, used once, only in the browser that asked).
# Kept in limits.db by the running service (kivy/limitstore.py, 2026-11-14), so a restart no longer cancels open sign-ins; in
# memory when the store is off (tests, tools) or failing. It includes the Terms when they are switched on.
def challenge(address, ip=None, bind=None):
    address = str(address or '').lower()
    if not ADDR.match(address):
        raise ValueError('bad address')
    now = time.time()
    nonce = secrets.token_hex(12)
    msg = _challenge_text(address, nonce, now)
    bh = hashlib.sha256(bind.encode()).hexdigest() if bind else None
    put = STORE.challenge_put(nonce, address, msg, now + 600, ip, bh, now, 4, PENDING_PER_IP, 5000) if STORE.ON else None
    if put == 'busy':
        raise ValueError('busy, try again in a minute')
    if put is None:                                         # store off or failing: in memory, as before
        _challenge_mem(address, ip, now)
        with _plock:
            _pending[nonce] = (address, msg, now + 600, ip, bh)
    return msg


def _challenge_mem(address, ip, now):
    """The in-memory caps before a new challenge (the same ones limitstore.challenge_put applies)."""
    with _plock:
        for k in [k for k, v in _pending.items() if v[2] < now]:
            _pending.pop(k, None)
        src = lambda v: v[3] if len(v) > 3 else None
        mine = sorted((v[2], k) for k, v in _pending.items() if v[0] == address and src(v) == ip)
        for _, k in mine[:max(0, len(mine) - 4)]:          # at most 5 open sign-ins per address FROM THIS VISITOR: the newest win (audit V12);
            _pending.pop(k, None)                           # another IP can no longer push out the owner's open sign-in (W-6)
        if ip and sum(1 for v in _pending.values() if src(v) == ip) >= PENDING_PER_IP:
            raise ValueError('busy, try again in a minute')   # one visitor can't fill the shared list (W-6)
        if len(_pending) >= 5000:                           # full: the visitor holding the most open sign-ins loses their oldest one — refusing
            held = {}                                       # let ~250 networks lock everyone out of signing in (review K-13, 2026-10-30)
            for v in _pending.values():
                held[src(v)] = held.get(src(v), 0) + 1
            top = max(held, key=held.get)
            _pending.pop(min((v[2], k) for k, v in _pending.items() if src(v) == top)[1], None)


def _challenge_text(address, nonce, now):
    if terms_on():
        msg = ("Sign in to Kivy\n\nI agree to Kivy's Terms of Service (%s) and Privacy Policy: %s\n\n"
               'This proves you own this wallet. It is not a transaction and costs nothing.\n\nSite: %s (do not sign this anywhere else)\nAddress: %s\nNonce: %s\nIssued: %s UTC'
               % (TERMS_VERSION, TERMS_URL, SITE_HOST, address, nonce, time.strftime('%Y-%m-%d %H:%M', time.gmtime(now))))
    else:
        msg = ('Sign in to Kivy\n\nThis only proves you own this wallet so your chats stay private. '
               'It is not a transaction and costs nothing.\n\nSite: %s (do not sign this anywhere else)\nAddress: %s\nNonce: %s\nIssued: %s UTC'
               % (SITE_HOST, address, nonce, time.strftime('%Y-%m-%d %H:%M', time.gmtime(now))))
    return msg


# _uleb + _personal_digest: Sui's personal-message digest (intent bytes 3,0,0 + length + message, BLAKE2b-256),
# the bytes a wallet actually signs.
def _uleb(n):
    out = bytearray()
    while True:
        b = n & 0x7f; n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _personal_digest(msg_bytes):
    return hashlib.blake2b(bytes([3, 0, 0]) + _uleb(len(msg_bytes)) + msg_bytes, digest_size=32).digest()


def verify_personal(address, msg_bytes, sig_b64):
    """True when sig_b64 is `address`'s Sui signature over the personal message."""
    raw = base64.b64decode(sig_b64)
    flag = raw[0]
    if flag in (0, 1, 2):
        sig, pk = raw[1:65], raw[65:]
        if '0x' + hashlib.blake2b(bytes([flag]) + pk, digest_size=32).hexdigest() != address:
            return False
        digest = _personal_digest(msg_bytes)
        try:
            if flag == 0:
                ed25519.Ed25519PublicKey.from_public_bytes(pk).verify(sig, digest)
            else:
                curve = ec.SECP256K1() if flag == 1 else ec.SECP256R1()
                key = ec.EllipticCurvePublicKey.from_encoded_point(curve, pk)
                der = ec_utils.encode_dss_signature(int.from_bytes(sig[:32], 'big'), int.from_bytes(sig[32:], 'big'))
                key.verify(der, digest, ec.ECDSA(hashes.SHA256()))
            return True
        except Exception:
            return False
    # zkLogin (e.g. Slush with Google), passkey, multisig: ask the Sui network to check it
    q = ('query($m: Base64!, $s: Base64!, $a: SuiAddress!) { verifySignature(message: $m, signature: $s, '
         'intentScope: PERSONAL_MESSAGE, author: $a) { success } }')
    body = json.dumps({'query': q, 'variables': {'m': base64.b64encode(msg_bytes).decode(), 's': sig_b64, 'a': address}}).encode()
    req = urllib.request.Request(GRAPHQL, data=body, headers={'Content-Type': 'application/json', 'User-Agent': 'kivy/1'})
    out = json.load(urllib.request.urlopen(req, timeout=20))
    ok = bool(((out.get('data') or {}).get('verifySignature') or {}).get('success'))
    if SHADOW_HOOK:                                    # chain gateway shadow mode (server.py sets it): compares, never decides
        try:
            SHADOW_HOOK(address, base64.b64encode(msg_bytes).decode(), sig_b64, ok)
        except Exception:
            pass
    return ok


# /api/auth/wallet: the nonce must be one challenge() issued for this address, unused and unexpired; then the signature
# must verify. server.py then sets the cookie and (Terms on) calls record_sign_in.
def sign_in_wallet(address, message, sig_b64, bind=None):
    """Return the address when the one-time message was signed by it, else raise ValueError."""
    address = str(address or '').lower()
    m = re.search(r'Nonce: ([0-9a-f]{24})', str(message or ''))
    with _plock:
        hit = _pending.pop(m.group(1), None) if m else None   # used up by the first try, right or wrong
    if hit:
        same, exp, want = hit[0] == address and hit[1] == message, hit[2], (hit[4] if len(hit) > 4 else None)
    else:                                               # limits.db: read and deleted in one statement (single use across workers)
        row = STORE.challenge_take(m.group(1), address, message) if m and STORE.ON else None
        same, exp, want = row if row else (False, 0, None)
    if not same or exp < time.time():
        raise ValueError('sign-in expired, try again')
    # a reviewer W2-1: a challenge bound to a browser only signs in that browser (want = the binding hash)
    if want and not hmac.compare_digest(want, hashlib.sha256(str(bind or '').encode()).hexdigest()):
        raise ValueError('start the sign-in again in this browser')
    if not verify_personal(address, message.encode(), str(sig_b64 or '')):
        raise ValueError('signature does not match this wallet')
    return address
