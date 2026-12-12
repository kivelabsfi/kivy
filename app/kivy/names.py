""".sui names: a short cache for the chat, never for a build (fix package 4, 2026-11-15; a reviewer readers scan W2).

One chat message asked the chain for the same name 2-18 times ("send 5 usdc to bob.sui" = 2 lookups; "sned half my funds to
: bob.sui pls" = 18), because several readers each resolve it. Inside a chat answer (chat_scope, around code_answer) a
name's address is now kept NAME_TTL seconds (a name that resolves to nothing: NONE_TTL). Everywhere else — every
/api/tx/* build, the Send card's check, a send's re-check — the name is asked fresh, so a name that just changed owner can
never be built into a transaction to its old address; that fresh answer also replaces the chat's copy. The scope is per
thread: a build on another thread never sees it, and a thread a chat reader starts resolves fresh.

A name nobody typed is never resolved inside a chat answer (2026-11-25): the readers rewrite the message many times, and a rewriting that
touched a name sent the money to somebody else ("ravi.sui" read as navi.sui). chat_scope keeps the names of the person's own words — this
message and their earlier turns — and cached() answers "no such name" to any other.
"""
# How it runs: imported by kivy/fallback.py (cached wraps resolve_recipient) and site/server.py (chat_scope wraps
# code_answer). State: _NAMES, at most NAMES_MAX entries. Tests: tests/test_waste_20261115.py.
import functools
import re
import threading
import time
import unicodedata

NAME_TTL, NONE_TTL, NAMES_MAX = 60, 10, 2000
_NAMES = {}
_LOCK = threading.Lock()
_SCOPE = threading.local()
# a name as typed, WHOLE: "pay@me" (pay.me.sui) is not @me, "@pay.me" not @pay. Each part starts only where its run of name characters
# starts (or at the "@"): a start inside the run finds nothing its run's start did not, and the history's 20 turns of 1,200 glued
# characters were re-walked from every character (~0.7 s of CPU per message, 2026-12-04). The names found are the same.
_TYPED_RE = re.compile(r'(?:(?<![\w.-])[\w.-]++)?@[\w.-]+|(?<![\w-])(?<![\w-]\.)[\w-]++(?:\.[\w-]++)*\.sui\b', re.I)


def _core(name):
    n = str(name or '').strip().lower().lstrip('@').strip('.-')
    return n[:-4] if n.endswith('.sui') else n


def said_names(msg, history=None):
    """The names in the person's own words: this message and their earlier turns (Kivy's words and the page's [memos] do not count)."""
    texts = [msg] + [h.get('text') or h.get('content') for h in history or [] if isinstance(h, dict) and h.get('role') == 'user']
    plain = lambda t: ''.join(c for c in str(t or '') if unicodedata.category(c) != 'Cf')
    return {_core(m.group(0)) for t in texts for m in _TYPED_RE.finditer(plain(t))}


def chat_scope(fn):
    """Marks a chat answer fn(msg, history, …): name lookups made inside it (this thread only) may use the cache, and only for names the
    person typed. Nests (code_answer recurses)."""
    @functools.wraps(fn)
    def inner(*a, **k):
        depth, said = getattr(_SCOPE, 'depth', 0), getattr(_SCOPE, 'said', None)
        _SCOPE.depth = depth + 1
        if not depth:
            _SCOPE.said = said_names(a[0], a[1] if len(a) > 1 else k.get('history')) if a else None
        try:
            return fn(*a, **k)
        finally:
            _SCOPE.depth, _SCOPE.said = depth, said
    return inner


def in_chat():
    return getattr(_SCOPE, 'depth', 0) > 0


def _key(r):
    k = str(r or '').strip().lower()
    return k if k and not k.startswith('0x') and len(k) <= 120 else None   # an address needs no lookup; nothing huge is kept


def cached(fn):
    """Wraps the resolver: fresh outside a chat answer (and the fresh answer is remembered); inside one, a copy under
    NAME_TTL (NONE_TTL for 'no such name') is reused."""
    @functools.wraps(fn)
    def inner(r):
        k = _key(r)
        if k is None:
            return fn(r)
        now = time.time()
        if in_chat():
            if getattr(_SCOPE, 'said', None) is not None and _core(k) not in _SCOPE.said:
                print('kivy names: a name nobody typed was not looked up', flush=True)
                return None
            hit = _NAMES.get(k)
            if hit and now < hit[0]:
                return hit[1]
        out = fn(r)
        with _LOCK:
            if len(_NAMES) >= NAMES_MAX:            # full: drop what expired, then the oldest half
                for x in [x for x, v in _NAMES.items() if v[0] <= now]:
                    _NAMES.pop(x, None)
                for x in list(_NAMES)[:len(_NAMES) // 2] if len(_NAMES) >= NAMES_MAX else []:
                    _NAMES.pop(x, None)
            _NAMES.pop(k, None)
            _NAMES[k] = (now + (NAME_TTL if out else NONE_TTL), out)
        return out
    return inner
