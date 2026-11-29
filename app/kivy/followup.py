"""A follow-up that leans on the chat (to-fix 2026-11-14): "lend it on suilend", "put that on navi", "lend it all" — "it" is
the one coin of the USER's own last turn (never Kivy's replies, never a bracketed page memo — the source said_recipient()
trusts), so the lend card opens with its slider. The AI had asked "how much?" with choices instead of showing the card.
Pure text work: the caller passes a coin finder, a market finder and a "does the wallet hold it" check; no chain reads.
"""
# How it runs: imported by site/server.py — wallet_wording calls lend_it; the rewrite is read by the usual readers.
import re
from . import perpslend as PERPSLEND

_C = r'[A-Za-z][A-Za-z0-9]{1,9}'
_TAIL = r'(?:[\s,]*(?:please|pls|thanks|too|as\s+well|instead|this\s+time))*\s*[.!]*\s*$'
_PERPS = re.compile(r'\b(?:perps?|long|short|position|margin|leverage|close|aftermath|futures|\d+\s*x)\b', re.I)
# the last turn was about the perps USDC itself: its balance, or taking it out (2026-11-25: "lend it on suilend" after it lent WALLET usdc).
# Whole sentences only: "how much usdc did i lose in perps", "what is the usdc fee on perps" are other questions.
_P = PERPSLEND._PLACE
_M = r'(?:free\s+|idle\s+)?(?:usdc|margin|money|balance|funds|cash)'
_PERPS_BAL = re.compile(r"(?i)^\s*(?:(?:so|and|ok|hey|kivy)[\s,]+)*(?:how\s+much\s+%(m)s\s+(?:is|do\s+i\s+have|have\s+i\s+got)\s+(?:free\s+|left\s+|still\s+)?(?:in|on)\s+%(p)s(?:\s+(?:now|right\s+now))?"
                        r"|how\s+much\s+(?:free\s+)?margin\s+(?:do\s+i\s+have|is\s+free)|(?:what(?:'s|\s+is)|show(?:\s+me)?|check|see)\s+(?:my|the)\s+(?:%(m)s\s+(?:in|on)\s+%(p)s|(?:perps?|aftermath|futures)\s+%(m)s)"
                        r"|do\s+i\s+have\s+(?:any\s+)?%(m)s\s+(?:in|on)\s+%(p)s|my\s+(?:perps?|aftermath|futures)\s+%(m)s)\s*[?.!]*\s*$" % {'m': _M, 'p': _P})
_PERPS_OUT = re.compile(r"(?i)^\s*(?:(?:please|pls|can\s+you|could\s+you)\s+)*(?:(?:withdraw|take|pull|get|move|cash)\s+(?:out\s+)?(?:(?P<a>%(a)s)\s+)?(?:(?:of\s+)?(?:my|the)\s+)?(?:%(m)s\s+)?(?:out\s+)?(?:from|out\s+of|of)\s+%(p)s(?:\s+to\s+(?:my\s+)?wallet)?"
                        r"|withdraw\s+(?:(?P<b>%(a)s)\s+(?:of\s+)?)?(?:my\s+)?(?:(?:perps?|aftermath)\s+)?margin)\s*[.!]*\s*$" % {'a': PERPSLEND._AMT, 'm': _M, 'p': _P})
_SIGNED = re.compile(r'(?i)^\[transaction\b.*\b(?:confirmed|sent)\b')


def _perps_turn(history):
    """('balance' | 'out' | 'signed', amount as Kivy writes it) when the user's own last turn was about the perps USDC itself; 'signed' when a
    transaction was signed after it (then "it" is in the wallet). None otherwise, or when its amount is not a clean one."""
    signed = False
    for h in reversed(history or []):
        if not isinstance(h, dict):
            continue
        t = str(h.get('text') or h.get('content') or '').strip()
        if h.get('role') == 'user' and t and not t.startswith('['):
            if len(t) > 160:
                return None
            m = _PERPS_OUT.match(t)
            amt = PERPSLEND.clean(m.group('a') or m.group('b')) if m else ''
            if m and amt is not None:
                return ('signed' if signed else 'out'), amt
            return ('balance', '') if not m and _PERPS_BAL.match(t) else None
        signed = signed or bool(_SIGNED.match(t))
    return None


_TOOK_OUT = re.compile(r"(?i)\b(?:withdraw|take|pull|get|cash|move|bring|transfer|remove|unlock|empty|drain|free)\b.*\b(?:perps?|aftermath|af|futures|margin|trading\s+account)\b")
_PUT_IN = re.compile(r"(?i)\b(?:to|into|onto|in)\s+(?:my\s+|the\s+)?(?:%s)" % _P)


def signed(history):
    """The last transaction signed in this chat took USDC out of perps: that money is in the wallet now. Read widely on purpose — all it
    does is leave the next message as it is."""
    hs = [h for h in history or [] if isinstance(h, dict)]
    text = lambda h: str(h.get('text') or h.get('content') or '').strip()
    last = next((i for i in range(len(hs) - 1, -1, -1) if _SIGNED.match(text(hs[i]))), None)
    turn = next((text(h) for h in reversed(hs[:last]) if h.get('role') == 'user' and text(h) and not text(h).startswith('[')), '') if last is not None else ''
    return bool(len(turn) <= 300 and _TOOK_OUT.search(turn) and not _PUT_IN.search(turn))


def _user_turns(history):
    return [str(h.get('text') or h.get('content') or '') for h in history or []
            if isinstance(h, dict) and h.get('role') == 'user' and str(h.get('text') or h.get('content') or '').strip()
            and not str(h.get('text') or h.get('content') or '').lstrip().startswith('[')]


LEND_IT_RE = re.compile(r'^\s*(?:please\s+)?(?:(?:can|could)\s+you\s+)?(?:lend|deposit|supply|put|park)\s+(?P<what>it\s+all|all\s+of\s+(?:it|them|that)|it|that|them|those|this)'
                        r'(?:\s+(?P<where>(?:on|in|at|into|onto|to|with)\s+(?:the\s+)?[a-z][a-z0-9 ]{1,40}?))?' + _TAIL, re.I)


def lend_it(msg, history, coin_of, market_of, held, free=None):
    """"lend it on suilend" -> "lend USDC on suilend" when the user's own last turn named exactly one coin they hold; None
    otherwise (no coin, two coins, a perps turn — "close my sui long" then "lend it" means the USDC margin, not SUI).
    held(coin) -> True when the wallet holds some of it; free() -> True when the perps account has margin to take out."""
    m = LEND_IT_RE.match(msg or '')
    if not m:
        return None
    where = m.group('where') or ''
    if where and not (market_of(where) or re.search(r'\b(?:best|highest)\b', where, re.I)):
        return None                                   # "put it in perps", "put it somewhere": other readers / the AI
    pt = _perps_turn(history)
    if pt:                                            # about the perps USDC: its balance, or taking it out
        mk = re.sub(r'(?i)^(?:on|in|at|into|onto|to|with)\s+(?:the\s+)?', '', where)
        if mk and not re.fullmatch('(?i)' + PERPSLEND._MK1 + r'(?:\s+(?:lending\s+)?(?:market|vault|pool))?', mk) or PERPSLEND._NO_SUCH.search(where):
            return None                               # a market said by its name, or none: "the best navi market", "my best friend" are the AI's, as before
        if pt[0] == 'signed':
            return 'lend USDC%s' % ((' ' + where) if where else '')   # taken out and signed: it is in the wallet now
        tail, amt = ' on ' + mk if mk else '', pt[1]  # not signed yet: perps or wallet? — asked, never guessed
        num = re.fullmatch(r'\d+(?:\.\d+)?', amt)
        wal = [{'label': 'Lend USDC from my wallet%s' % tail, 'ask': 'lend usdc%s' % tail}] if held('USDC') else []
        per = [{'label': 'Lend %s from my perps account%s' % (amt + ' USDC' if num else 'my free USDC' if not amt else amt if '$' in amt else amt + ' of my free USDC', tail), 'ask': PERPSLEND.say(amt, mk)}] if free is None or free() else []
        return {'text': 'Which USDC should I lend?' if wal else 'Your wallet has no USDC, so this would come from your perps account.',
                'widget': {'type': 'choose', 'options': per + wal}} if per else None   # nothing free in perps: the AI says so
    turns = _user_turns(history)
    if not turns or _PERPS.search(turns[-1]):
        return None
    coins = [c for c in dict.fromkeys(coin_of(w) for w in re.findall(_C, turns[-1]) if not market_of(w)) if c]
    if len(coins) != 1 or not held(coins[0]):
        return None
    allw = re.match(r'(?i)it\s+all|all\s+of', m.group('what'))
    return 'lend %s%s%s' % ('all my ' if allw else '', coins[0], (' ' + where) if where else '')
