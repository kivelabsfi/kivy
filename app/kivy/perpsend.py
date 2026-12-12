"""USDC sent to someone from the perps account (2026-11-26 "Yes go"; found in the 2026-11-25 review: "send 5 usdc from perps to
bob.sui" sent WALLET usdc, the "from perps" dropped without a word).

The chain reader already builds it in one approval when it is said as two steps, "withdraw 5 usdc from perps and send it to bob.sui"
(perps_out -> send: the name as typed, under both name locks, the free margin checked). This module adds no plan of its own:

1. wording — a whole message that is one of the one-line wordings becomes that sentence: "send 5 usdc from perps to bob.sui",
   "send 5 usdc to bob.sui from my perps account", "pay bob.sui 5 usdc from perps", "send all my perps usdc to @rita",
   "withdraw 5 usdc from perps to bob.sui" (it opened the withdrawal to the WALLET). The amount as typed: a number, all, half, a third,
   a quarter of — never none (the chain reader reads no amount as ALL). The name as typed: it runs inside keep_names (hygiene.tidy_wording),
   so no text step reads a name as words. The answer to one of Kivy's two questions below is read the same way.
2. guard — the last look at a code answer:
   - the chain reader's answer to a sentence wording made stands only when it is exactly that plan (from perps, the amount said, all of it
     to the address of the name typed) or says why not in money words; else the name is asked as an address (_checked);
   - an answer that sends WALLET money, for a message that ties the send to the perps account (says: "… from perps", "my perps usdc" as
     what is sent, a closing "…, from my perps account") or that answers Kivy's own perps question, becomes the choice (from perps or from
     the wallet — the wallet send of before stays one tap away), Kivy's perps question, or how to say it.
   A message that only mentions perps ("send 5 usdc to bob.sui, my perps usdc is locked", "transfer 5 usdc to my perps balance", "the usdc
   I got from perps") answers as before.
3. ai_error — the model's plan_send for such a message is refused, with what to tell them.
Not after a withdrawal from perps the person just signed (followup.signed): that money is in the wallet now, so a send "from perps" is
asked (perps or wallet), never rewritten. Not when one of their own account names is in the message (perpslend.named).
"""
# How it runs: imported by kivy/hygiene.py (wording), kivy/aiguard.py (ai_error) and site/server.py (guard); nothing here runs on its
# own. Pure text work: no chain reads (free and resolve are handed in). Test: tests/test_perpsend_20261126.py.
import re
import threading
from . import amounts as AM
from . import perpacct as PERPACCT
from . import perpslend as PL
from .config import disp
from .patterns import NAME_SPAN_RE, held
from .perpwords import PERP_WORD

_N = r'(?:\d+(?:\.\d+)?|\.\d+)(?![\d.,]*\d)'
_UNIT = r'(?:\s*(?:usdc|usd|dollars?|bucks))?'
_AMT = (r'(?:\$\s?(?P<n1>%s)%s|(?P<n2>%s)%s|(?P<rel>all|everything|max|half|a\s+third|a\s+quarter(?=\s+of\b))(?:\s+of)?(?:\s+(?:my|the))?(?:\s+usdc)?)'
        % (_N, _UNIT, _N, _UNIT))                     # "a quarter" alone may be 25 cents: asked
_PERPS = r'(?:perps?|aftermath(?:\s+perps?)?|futures)'
_OF_MY = (r'(?:(?:(?P<n1>%s)(?:\s*usdc)?\s+of|(?P<rel>all|half|a\s+third|a\s+quarter(?=\s+of\b))(?:\s+of)?)\s+my\s+%s(?:\s+(?:usdc|margin|money|balance|funds))?'
          r'|(?:\$\s?(?P<n2>%s)|(?P<n3>%s))\s+%s\s+(?:usdc|money|margin))' % (_N, _PERPS, _N, _N, _PERPS))   # "half my perps usdc", "5 perps usdc"
# a recipient as one whole token: @name, name.sui, sub.name.sui, a full address ("bob@mysten" is none of them: never a part of it)
_NAME = r"(?P<name>@[A-Za-z][\w-]*(?:\.[\w-]+)*|[A-Za-z0-9][\w-]*(?:\.[\w-]+)*\.sui|0x[0-9a-fA-F]{64})(?![\w@/:-]|\.\w|['’]s\b)"
# the perps account's money said as margin: "from margin", "from my margin", "from my margin balance" sent WALLET usdc (the send reader gaps,
# 2026-11-30, B1) — the same as "from perps". ("margin account" was one of _PLACE's names already.)
_MARGIN = r'(?:(?:my|the|our)\s+)?(?:free\s+|spare\s+|idle\s+)?margin(?:\s+(?:account|acct|acc|balance))?'
_FROM = r'(?:from|out\s+of)\s+(?:' + PL._PLACE + r'(?:\s+margin)?|' + _MARGIN + r')'
_T = [re.compile(PL._LEAD + p + PL._TAIL, re.I) for p in (
    r'(?:send|transfer|move|pay|give|withdraw)\s+(?:over\s+|out\s+)?' + _AMT + r'\s+' + _FROM + r'\s+(?:over\s+)?to\s+' + _NAME,   # send 5 usdc from perps to bob.sui
    r'(?:send|transfer|move|pay|give)\s+(?:over\s+)?' + _AMT + r'\s+to\s+' + _NAME + r'\s+' + _FROM,                               # send 5 usdc to bob.sui from perps
    r'(?:send|pay|give)\s+' + _NAME + r'\s+' + _AMT + r'\s+' + _FROM,                                                              # pay bob.sui 5 usdc from perps
    r'(?:send|transfer|move|pay|give)\s+' + _OF_MY + r'\s+to\s+' + _NAME,                                                          # send half my perps usdc to bob.sui
)]
# a name the chain reader reads as typed (tested name by name, 2026-11-26): plain letters, digits and dashes, each part starting with a letter;
# not all capitals ("BOB.SUI", "@ETHAN" read as a coin), not "long" / "short" (a trade), "@" and two or more. Any other: no rewrite. The
# chain reader's answer is checked against the name all the same (_checked): this only spares it the names it is known to misread.
_SAFE = re.compile(r'@[a-z][a-z0-9-]+|[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)*\.sui|0x[0-9a-f]{64}', re.I)


def chain_safe(n):
    n = str(n or '')
    if not _SAFE.fullmatch(n):
        return False
    return n.lower().startswith('0x') or n != n.upper() and not {'long', 'short'} & set(re.split(r'[@.]', n.lower()))


_REL = {'all': 'all', 'everything': 'all', 'max': 'all', 'all of it': 'all', 'half': 'half my', 'a quarter': 'a quarter of my', 'a third': 'a third of my'}
_SHARE = {'half my': 0.5, 'a quarter of my': 0.25, 'a third of my': 1 / 3}

# Kivy's two questions (guard) and the short answers to them (wording)
_WHO_P = re.compile(r'^Who should receive (\d+(?:\.\d+)?) USDC from your perps account\?')
_HOW_P = re.compile(r'^How much of your perps USDC should I send to (\S+?)\?')
_POL = r'(?:[\s,]*(?:please|pls|plz|thanks|thank\s+you|thx|ty|now|ok|okay))*'
_LONE_NAME = re.compile(r"(?i)^\s*(?:(?:send\s+(?:it\s+)?|pay\s+|give\s+it\s+)?to\s+|it'?s\s+(?:for\s+)?|for\s+|here\s*:?\s*)?" + _NAME + _POL + r'[\s.!]*$')
_LONE_AMT = re.compile(r'(?i)^\s*(?:\$\s?(?P<n1>%s)|(?P<n2>%s))(?:\s*(?:usdc|usd|dollars?|bucks))?%s[\s.!]*$|^\s*(?P<rel>all|everything|max|half|all\s+of\s+it)%s[\s.!]*$'
                       % (_N, _N, _POL, _POL))


def _amount(g):
    """The amount of a wording as the chain reader's words: '5', 'all', 'half my' …; None when it is not a clean one."""
    n = g.get('n1') or g.get('n2') or g.get('n3')
    if n:
        c = PL.clean(n)
        return c if c and re.fullmatch(r'\d+(?:\.\d{1,6})?', c) and not re.search(r'\.\d{7}', n) else None   # never rounded to another amount
    return _REL.get(re.sub(r'\s+', ' ', (g.get('rel') or '').lower()))


def _say(a, name):
    return 'withdraw %s usdc from perps and send it to %s' % (a, name)


_LAST = threading.local()                             # .said: (amount, name as typed) of the sentence wording made for this request (guard checks it)


def forget():
    _LAST.said = None


def _said(a, name):
    _LAST.said = (a, held(name))
    return _say(a, name)


def _asked(history):
    """Kivy's own latest words in this chat."""
    return next((str(h.get('text') or '') for h in reversed(history or []) if isinstance(h, dict) and h.get('role') == 'model'), '')


def wording(t, history=None, names=(), signed=False):
    """A message that is, as a whole, a send from perps in the chain reader's sentence; anything else comes back as typed. Called for every
    message (it forgets the last one first). After a withdrawal from perps the person just signed (signed) the sentence is made all the
    same: guard asks perps or wallet first, since that money may be what they mean."""
    _LAST.said = None
    if not t or len(t) > 200 or PL.named(t, names):
        return t
    q = _asked(history)
    who, how = _WHO_P.match(q), _HOW_P.match(q)
    one = who and _LONE_NAME.match(t)
    if one and float(who.group(1)) > 0 and chain_safe(held(one.group('name'))):   # "bob.sui" after "Who should receive 5 USDC from your perps account?"
        return _said(who.group(1), one.group('name'))
    amt = how and _LONE_AMT.match(t)
    if amt and _amount(amt.groupdict()) and chain_safe(how.group(1)) and _theirs(how.group(1), history):   # "10" after "How much of your perps USDC …?"
        return _said(_amount(amt.groupdict()), how.group(1))
    s = AM.uncap(PL._ONE_GO.sub('', t))              # "send max 5 usdc from perps to bob.sui": a cap is the amount (amounts.uncap, the one reading; this
    if s.rstrip().endswith('?') and not PL._POLITE.match(t):   # runs before tidy_amounts, 2026-11-30). "send 5 usdc from perps to bob.sui?" is a question, "can you …?" an order
        return t
    for p in _T:
        m = p.match(s)
        if m:
            a = _amount(m.groupdict())
            return _said(a, m.group('name')) if a and chain_safe(held(m.group('name'))) else t
    return t


# ── The send is tied to the perps account (guard, ai_error) ──
_SENDV = r'(?:send(?:ing)?|sned|snd|transfer(?:ring)?|trasnfer|tranfer|pay(?:ing)?|giv(?:e|ing)|tip(?:ping)?|wir(?:e|ing)|gift(?:ing)?|mov(?:e|ing)|forward(?:ing)?)'
_NAMEISH = r'(?:@[\w.-]+|[\w-]+(?:\.[\w-]+)*\.sui|0x[0-9a-f]{6,})'
# "from perps" as the money's source: then the end, the recipient, a step or a polite word — never another noun ("from the perps discord",
# "from perps losses", "from the perps close", "from aftermath finance pool" say where something else comes from)
_AFTER_SRC = (r"(?=\s*(?:$|[,;:.!?)#]|\b(?:to|and|then|please|pls|plz|thanks|thx|ty|now|asap|today|instead|into|for|so|as|because|cause|coz|cuz|bc|since|in\s+one|account\s*\d)\b"
              r"|@|0x|[\w-]+(?:\.[\w-]+)*\.sui\b))")
_SRC_PLACE = (r"(?:from|out\s+of)\s+(?:%s(?:\s+margin)?|%s|af)\b(?![.'’-]\w)" % (PL._PLACE, _MARGIN)) + _AFTER_SRC   # (bare "margin" and "margin balance" too: B1)
# one clause: "send 5 sui to bob.sui so he can withdraw from perps", "… who i know from perps" do not take the send from perps
_BREAK = re.compile(r"(?i)[,;:!?]|(?<=[a-z])\.(?=\s|$)|\s[-–—]\s|\b(?:so|because|cause|coz|cuz|bc|since|as|while|when|whenever|if|unless|once|after|before|then|who|whom|whose|which"
                    r"|and\s+(?:then\s+)?(?:i|he|she|they|we|you)|i'?ll|i\s+will|i'?m|i\s+am)\b")
_SHARE_W = r"(?:all|half|some|most|part|a\s+bit|a\s+third|a\s+quarter|two\s+thirds|three\s+quarters|the\s+rest|what(?:'s|\s+is)\s+left)"
_TIED = [re.compile(p, re.I) for p in (
    r'\b%s\b.*\b%s' % (_SENDV, _SRC_PLACE),                                                          # "send 5 usdc … from perps"
    r"\b%s\s+(?:%s\s+)?(?:%s\s+(?:of\s+)?|\$?\d[\d.,]*(?:k|%%|\s*percent)?\s+(?:usdc\s+)?of\s+)?(?:my|the)\s+(?:remaining\s+|free\s+|spare\s+|idle\s+)?%s\s+(?:usdc|money|margin|balance|funds|collateral|cash)\b"
    % (_SENDV, _NAMEISH, _SHARE_W, PERP_WORD),                                                      # "send half my perps usdc", "5 of my perps usdc" (never "5 usdc my perps usdc is locked")
    r"\b%s\s+(?:%s\s+)?(?:%s\s+(?:of\s+)?)?my\s+(?:free\s+|spare\s+|idle\s+)?margin\b(?!\s+of\b)" % (_SENDV, _NAMEISH, _SHARE_W),   # "send my free margin to bob.sui"
    r'\b%s\s+(?:\S+\s+)?\$?\d[\d.,]*k?\s+%s\s+(?:usdc|money|margin)\b' % (_SENDV, _PERPS),           # "send 5 perps usdc to bob.sui"
    r"\b%s\s+(?:\$?\d[\d.,]*\s+)?(?:of\s+)?(?:the\s+|my\s+)?usdc\s+(?:that\s+is\s+|that's\s+|which\s+is\s+|sitting\s+)?(?:in|on)\s+(?:my\s+|the\s+)?%s(?:\s+account)?\b" % (_SENDV, _PERPS),
    r"\b%s\s+(?:%s\s+)?(?:the\s+)?(?:rest|remaining)\s+(?:of\s+)?(?:my\s+|the\s+)?%s\s+(?:usdc|money|margin|balance)\b|\b%s\s+(?:%s\s+)?what(?:'s|\s+is)\s+left\s+(?:in|of)\s+(?:my\s+|the\s+)?%s\b"
    % (_SENDV, _NAMEISH, _PERPS, _SENDV, _NAMEISH, _PERPS),
)]
_CLOSING = re.compile(r"(?i)(?:[,;:.!]|\s[-–—])\s*(?:(?:take|pay|use)\s+(?:it\s+|that\s+|them\s+)?)?%s\s*[.!]*\s*$|(?:[,;:.!]|\s[-–—])\s*use\s+my\s+%s\s+(?:usdc|money|margin|balance|funds)\s*[.!]*\s*$|^\s*%s\s*[,:]" % (_SRC_PLACE, PERP_WORD, _SRC_PLACE))
# in the clause that ties the send to perps: lending (perpslend's: "lend my perps usdc on navi and send 5 to bob.sui"), or the wallet as its source
_LEND_ACT = re.compile(r'(?i)\b(?:lend\w*|lent|suppl(?:y|ied)|earn(?:ing)?|stak(?:e|ing)|navi|suilend|ember|matrix\s*dock|prime|high\s*yield)\b')
_WALLET_SRC = re.compile(r'(?i)\bfrom\s+(?:my\s+|the\s+)?wallet\b|\b(?:my\s+)?wallet\s+usdc\b|\bin\s+my\s+wallet\b')
_NOT_SRC = re.compile(r"(?i)\b(?:not|don't|do\s+not|never|instead\s+of|rather\s+than|without)\s+(?:\w+\s+){0,3}?(?:from|out\s+of|off|using|my)\s+(?:my\s+|the\s+)?(?:%s|af|margin)\b" % PERP_WORD)
# the money is out of perps already: "the usdc I got from perps", "the 5 usdc that came from perps", "my perps withdrawal"
_ALREADY = re.compile(r"(?i)\b(?:i|we)(?:'ve|\s+have|\s+had)?\s+(?:already\s+|just\s+)?(?:withdrew|withdrawn|took|taken|pulled|moved|transferred|cashed|got|made|earned|won|received)\b[^.!?]{0,40}?\b(?:from|out\s+of|off)\s+(?:my\s+|the\s+)?%s\b"
                      r"|\b(?:received|came|left\s+over|leftover)\s+(?:from|out\s+of)\s+(?:my\s+|the\s+)?%s\b"
                      r"|\b(?:profits?|gains?|winnings?|pnl|withdrawal)\s+(?:from|out\s+of|off)\s+(?:my\s+|the\s+)?%s\b|\b%s\s+(?:withdrawal|profits?|gains?|winnings?|earnings|close)\b" % (_PERPS, _PERPS, _PERPS, _PERPS))


def _ties(c):
    """This clause ties a send to the perps account, and says nothing of lending or of the wallet as its source."""
    return any(p.search(c) for p in _TIED) and not _LEND_ACT.search(NAME_SPAN_RE.sub(' ', c)) and not _WALLET_SRC.search(c)


def says(t):
    """The message ties the send to the perps account: "… from perps" in the send's own clause, "my perps usdc" as what is sent, or a closing
    "…, from my perps account". Not a "not from perps", not money already out of perps, not lending or the wallet in that clause. A message
    that only mentions perps ("…, my perps usdc is locked", "… from the perps discord") is not one."""
    t = t or ''
    if len(t) > 300 or _NOT_SRC.search(t) or _ALREADY.search(t):
        return False
    if _CLOSING.search(t) and not _LEND_ACT.search(NAME_SPAN_RE.sub(' ', t)) and not _WALLET_SRC.search(t):
        return True
    return any(_ties(c) for c in _BREAK.split(t) if c)


def _bare(t):
    """A short answer to Kivy's own question, not a new request of its own ("send usdc to bob.sui", "5 from my wallet")."""
    t = t or ''
    return not re.match(r'(?i)^\s*(?:(?:please|pls|ok|okay|yes|yeah|no|nah|just|then|so|now)[\s,]+)*%s\b' % _SENDV, t) and not re.search(r'(?i)\bwallet\b', t)


def _theirs(name, history):
    """The name is in one of the person's own turns (a name only Kivy's words carry is never used)."""
    n = str(name or '').lower().rstrip('.')
    return bool(n) and any(re.search(r'(?<![\w@.-])%s(?![\w-]|\.\w)' % re.escape(n), str(h.get('text') or '').lower())
                           for h in history or [] if isinstance(h, dict) and h.get('role') == 'user')


_WHO = re.compile(r'Who should receive (\d+(?:\.\d+)?) ([A-Za-z][\w.]*)\?')                    # the send reader's questions and its no
_HOW = re.compile(r'How much ([A-Za-z][\w.]*) should I send to (\S+?)\?')
_POOR = re.compile(r"(?:Your wallet has|You have) [\d.,]+ (?P<coin>[A-Za-z][\w.]*)(?: \([^)]*\))?(?:,| —) (?:not enough for|less than) (?P<amt>\d[\d,]*(?:\.\d+)?)\."
                   r"|You don't have any (?P<none>[A-Za-z][\w.]*) in this wallet to send\.")
_SEND_ASK = re.compile(r'(?i)^\s*(?:send|pay|transfer|give)\b')
_LEFT = re.compile(r'(?i)\b(?:aftermath\s+)?perps?\s+(?:account|acct)\s+(\d{1,20}(?:\.\d+)?)(?!\w|\.\d)')   # a number right after the account words
_REF = re.compile(r'(?:#\s*|\b(?:invoice|inv|ref|reference|order|ticket|bill|receipt|case|id)\s*(?:no\.?\s*|number\s+|#\s*|:\s*)?)\d+\b(?![.,]\d)', re.I)
_RELATIVE = re.compile(r'(?i)%|\b(?:all|half|halves|quarters?|thirds?|percent|rest|everything|max|each|more|another|some|most|part|remaining|double|twice)\b')
_OWN = r'(?:(?<![^\s])|(?<=\s["\'“‘(\[<])|(?<=^["\'“‘(\[<]))'   # its own word, or quoted: "o'neil.sui" is not neil.sui


def _one_name(t):
    """The one recipient typed in the message, as typed (its own word), or None: none, several, or only a part of one ("bob@mysten",
    "o'neil.sui"). A name the chain reader can't read ("@420") comes back too: then its address is asked (chain_safe)."""
    t = t or ''
    found = {m.group('name').lower(): m.group('name') for m in re.finditer(_OWN + _NAME, t, re.I)}
    whole = {m.group(0).rstrip('.').lower(): m.group(0).rstrip('.') for m in re.finditer(_OWN + r'(?:@[\w.-]+|[\w-]+(?:\.[\w-]+)*\.sui\b)(?![\w@/:-]|\.\w|[\'’]s\b)', t, re.I)}
    parts = [x for x in (y.rstrip('.') for y in NAME_SPAN_RE.findall(t)) if x.lower() not in found and x.lower() not in whole and not x.lower().startswith('0x')]
    if parts or len(set(found) | set(whole)) != 1:
        return None
    return next(iter(found.values())) if found else next(iter(whole.values()))


def _typed(t):
    """The one amount typed ('5', '0.5'), when it is the only number and nothing relative ("half", "all", "50%") is said; else None."""
    s = _REF.sub(' ', NAME_SPAN_RE.sub(' ', t or ''))
    nums = re.findall(r'(?<![\w.])\d+(?:\.\d+)?(?!\w|\.\d)', s)
    return nums[0] if len(nums) == 1 and not _RELATIVE.search(s) else None


def _same(a, b):
    try:
        return abs(float(a) - float(b)) < 1e-9
    except (TypeError, ValueError):
        return False


def _how_to(amt, name):
    return {'text': 'To send USDC from your perps account, say one amount and who gets it in one line, e.g. "send %s usdc from perps to %s". '
                    'Kivy takes it out and sends it in one approval.' % (amt or '<amount>', name or '<their name or address>')}


def _no_name(name, amt, wallet=None):
    return dict({'text': 'Kivy can\'t send from your perps account to "%s" by name: use their full 0x address, e.g. "send %s usdc from perps to 0x…".' % (name, amt or '<amount>')},
                **({'widget': {'type': 'choose', 'options': [wallet]}} if wallet else {}))


def _free(free):
    """Margin free in perps: its USDC, or None when it can't be said (no callable, unreadable, or several accounts: the perps option asks which)."""
    try:
        v = free() if free else None
    except PERPACCT.Choose:
        return None
    except Exception:
        return None
    return None if v is None or v is True else float(v or 0)


# Kivy's own perps question or choice, as the last thing it said: the answer to it is built, never asked again
_OURS = re.compile(r'^(?:Who should receive [\d.]+ USDC from your perps account\?|How much of your perps USDC should I send to \S+\?|Which USDC should I send to \S+?(?:\?| —)'
                   r'|Your wallet has too little USDC for that\. Send it from your perps account\?)')
_NOTE = re.compile(r'\s*Then say "[^"]+" for the order\.')                # the send reader's word about an order said after the send
_ORDER_TAIL = re.compile(r'(?i)\s*(?:,\s*|\s+)(?:and\s+then|then|and)\s+(?:open\s+)?(?:a\s+)?(?:\d+(?:\.\d+)?x\s+)?(?:\w+\s+)?(?:long|short|close|buy|sell)\b.*$')


def guard(t, out, names=(), free=None, signed=False, resolve=None, address=None, history=None):
    """The last look at a code answer (code_answer). free(): the USDC free in perps (or True/None: unknown); resolve(name): its address;
    address: the connected wallet; history: this chat (a short answer to Kivy's own perps question counts as said from perps); signed: a
    withdrawal from perps was just signed — a send "from perps" is then asked (perps or wallet) before it is built."""
    said, _LAST.said = getattr(_LAST, 'said', None), None
    ours = bool(_OURS.match(_asked(history)))
    if said and re.sub(r'\s+', ' ', str(t or '')).strip().lower() == _say(*said).lower():
        return _which(said) if signed and not ours else _checked(out, said, resolve, address, free)
    if not isinstance(out, dict):
        return out
    q = _asked(history)
    who_q, how_q = (_WHO_P.match(q), _HOW_P.match(q)) if _bare(t) else (None, None)
    text = str(out.get('text') or '')
    note = _NOTE.search(text)
    core = _ORDER_TAIL.sub('', t or '') if note else (t or '')
    if not (says(core) or who_q or how_q) or PL.named(NAME_SPAN_RE.sub(' ', core), names):
        return out
    ans = _instead(core, out, text, free, resolve, address, who_q, how_q)
    if ans is not out and note and isinstance(ans, dict):        # "… then long btc 2x": the word about the order stays
        ans = dict(ans, text=str(ans.get('text') or '') + ' ' + note.group(0).strip())
    return ans


def _which(said):
    """After a withdrawal from perps just signed: the USDC now in the wallet, or more from perps? One tap each; the perps one is then built."""
    a, name = said
    if re.fullmatch(r'\d+(?:\.\d+)?', a):
        opts = [{'label': 'Send %s USDC to %s from my perps account' % (a, name), 'ask': 'send %s usdc from perps to %s' % (a, name)},
                {'label': 'Send %s USDC to %s from my wallet' % (a, name), 'ask': 'send %s usdc to %s' % (a, name)}]
    else:
        ask = {'all': 'send all usdc from perps to %s', 'half my': 'send half my perps usdc to %s', 'a quarter of my': 'send a quarter of my perps usdc to %s',
               'a third of my': 'send a third of my perps usdc to %s'}.get(a, 'send %s usdc from perps to %%s' % a) % name
        opts = [{'label': 'Send %s from my perps account to %s' % (re.sub(r' my$| of my$', '', a), name), 'ask': ask}]
    return {'text': 'Which USDC should I send to %s — what is in your wallet, or more from your perps account? (You just moved USDC out of perps.)' % name,
            'widget': {'type': 'choose', 'options': opts}}


def _instead(t, out, text, free, resolve, address, who_q, how_q):
    """What to answer instead of an answer that sends WALLET money for a send tied to perps — or that answer itself, when no wallet money moves."""
    w, act = out.get('widget') or {}, (out.get('plan') or {}).get('action') or {}
    spec = w.get('spec') or {}
    chain = w.get('type') == 'chain' and (spec.get('source') or {}).get('op') != 'perps_out' and any(k.get('op') == 'send' for k in spec.get('sinks') or [])
    picks = w.get('type') == 'choose' and any(_SEND_ASK.match(str(o.get('ask') or '')) and not says(str(o.get('ask'))) for o in w.get('options') or [])
    who, how, poor = _WHO.match(text), (_HOW.match(text) if picks or not w else None), (_POOR.match(text) if not w and not act else None)
    if not (act.get('kind') == 'send' or chain or picks or who or poor):
        return out
    name = _one_name(t) or (how_q.group(1) if how_q else None)
    amt = _typed(t) or (who_q.group(1) if who_q else None)
    shown = str(act.get('coin') or (who and who.group(2)) or (how and how.group(1)) or (poor and (poor.group('coin') or poor.group('none'))) or 'USDC')
    coin = shown.upper()
    mine = False
    if act.get('kind') == 'send' and not act.get('items') and not act.get('sends') and name and amt and _same(act.get('amount'), amt):
        try:
            mine = bool(resolve) and str(resolve(name) or '').lower() == str(act.get('to') or '').lower() != ''
        except Exception:
            mine = False
    wallet = {'label': 'Send %s %s to %s from my wallet' % (amt, disp(shown), name), 'ask': 'send %s %s to %s' % (amt, shown.lower(), name)}
    if coin != 'USDC' or any(str(x.get('coin') or '').upper() not in ('', 'USDC') for x in act.get('items') or [] if isinstance(x, dict)):
        if not re.search(r'(?i)\b%s\s+(?:to\s+\S+\s+)?%s|\bmy\s+%s\s+%s' % (re.escape(shown), _SRC_PLACE, re.escape(shown), _SRC_PLACE), t or ''):
            return out                                   # "send 5 sui to bob.sui …" with perps said about something else: as before
        return dict({'text': 'Your perps account holds USDC only, so %s can only come from your wallet.' % disp(shown)},
                    **({'widget': {'type': 'choose', 'options': [wallet]}} if mine else {}))
    # perpacct.take reads a perps account anywhere and cuts its words ("send 5 usdc from perps account #2 to bob.sui"). A number still next
    # to them is one it did not take, because a coin or a unit follows it ("from my perps account 5 usdc"): the amount readers take that
    # for an account number and drop it (the plan asked how much with WALLET buttons), so it is asked, never guessed (2026-11-26)
    left = _LEFT.search(t)
    if left:
        return {'text': 'Is %s the amount? Say it like "send %s usdc from perps to %s".' % (left.group(1), left.group(1), name or '<their name or address>')}
    if name and not chain_safe(name):                # "2x.sui", "john_doe.sui", "@420": the chain reader can't read it — its address can
        return _no_name(name, amt, wallet if mine else None)
    if address and name and name.lower() == str(address).lower() or not name and (re.search(r'(?i)\bto\s+(?:my\s+|the\s+)?(?:own\s+)?wallet\b', t)
                                                                                  or not re.search(r'(?i)\bto\b', t) and re.match(r'(?i)^\s*(?:please\s+|pls\s+|can\s+you\s+)?(?:transfer|move|take|pull|get)\b', t)):
        return {'text': 'To take USDC out of your perps account into your own wallet, say "withdraw %s usdc from perps".' % (amt or '<amount>')}
    if amt and re.search(r'\.\d{7}', amt):           # USDC has 6 decimal places: never rounded into another amount
        return dict({'text': 'USDC has 6 decimal places, so Kivy can\'t send %s USDC exactly. Say it with 6 decimals or fewer.' % amt},
                    **({'widget': {'type': 'choose', 'options': [wallet]}} if mine else {}))
    left = _free(free)
    has = left is None or left >= 0.01
    perps = {'label': 'Send %s USDC to %s from my perps account' % (amt, name), 'ask': 'send %s usdc from perps to %s' % (amt, name)}
    if mine:                                         # the wallet send of before, and the perps send: one tap each
        return {'text': 'Which USDC should I send to %s?' % name if has else 'There is no free USDC in perps, so this can only come from your wallet.',
                'widget': {'type': 'choose', 'options': ([perps] if has else []) + [wallet]}}
    if poor and name and amt and (poor.group('none') or _same(poor.group('amt').replace(',', ''), amt)):
        return {'text': 'Your wallet has too little USDC for that. Send it from your perps account?', 'widget': {'type': 'choose', 'options': [perps]}} if has else \
            {'text': 'There is no free USDC in perps or enough in your wallet for that.'}
    if amt and not name and (who or poor or act.get('kind') == 'send'):
        return {'text': 'Who should receive %s USDC from your perps account? Paste their Sui address (0x followed by 64 characters) or a name.sui.' % amt} if has else \
            {'text': 'There is no free USDC in perps to send. To send from your wallet, say it without "from perps".'}
    if name and not amt and (how or poor or picks or act.get('kind') == 'send') and not re.search(r'(?i)%|\bpercent\b|\d', _REF.sub(' ', NAME_SPAN_RE.sub(' ', t or ''))) \
            and (not how or how.group(2).lower() == name.lower()):
        from_wallet = {'label': 'Send USDC to %s from my wallet' % name, 'ask': 'send usdc to %s' % name}
        if not has:
            return {'text': 'There is no free USDC in perps, so this can only come from your wallet.', 'widget': {'type': 'choose', 'options': [from_wallet]}}
        return {'text': 'How much of your perps USDC should I send to %s?' % name,
                'widget': {'type': 'choose', 'options': [{'label': 'All of it', 'ask': 'send all usdc from perps to %s' % name},
                                                         {'label': 'Half', 'ask': 'send half my perps usdc to %s' % name}, from_wallet]}}
    return _how_to(amt, name) if act.get('kind') == 'send' or chain else out   # wallet money about to move: how to say it; a question: as before


# what the chain reader says when it could not read the NAME (the rest of its no's are about money and stand)
_MISREAD = re.compile(r"(?i)isn't a coin|never uses leverage|deposit part|Which address or \.sui name|You asked to send|that step starts with|isn't a market|which market")


def _checked(out, said, resolve, address=None, free=None):
    """The chain reader's answer to the sentence wording made. It stands when it is exactly that plan — from perps, the amount said, ALL of it
    sent to the address of the name typed, nothing kept — or a no in money words ("50 USDC free — less than 60", "no perps account", "over
    the limit", "I couldn't find bob.sui"). Anything else means it could not read the name ("ada.sui" read as a coin, "half.sui" as half of
    it): its address is asked for, and the wallet send of before stays a choice."""
    a, name = said
    if address and name.lower() == str(address).lower():
        return {'text': 'That is your own wallet: to take USDC out of your perps account into it, say "withdraw %s usdc from perps".' % {'half my': 'half my', 'all': 'all'}.get(a, a)}
    sp = ((out or {}).get('widget') or {}).get('spec') or {}
    src, sinks = sp.get('source') or {}, sp.get('sinks') or []
    try:
        addr = str(resolve(name) or '').lower() if resolve else ''
    except Exception:
        addr = ''
    if src.get('op') == 'perps_out' and len(sinks) == 1 and sinks[0].get('op') == 'send' and (sinks[0].get('amount') or {}).get('rest') \
            and addr and str(sinks[0].get('to') or '').lower() == addr and _amount_is(src.get('amount'), a, free):
        return out
    text = str((out or {}).get('text') or '')
    other = [n for n in NAME_SPAN_RE.findall(text) if n.rstrip('.').lower() != name.lower() and not n.lower().startswith('0x')]
    if out and not sp and not (out.get('widget') or out.get('plan')) and text and not _MISREAD.search(text) and not other:
        return out
    wallet = {'label': 'Send %s USDC to %s from my wallet' % (a, name), 'ask': 'send %s usdc to %s' % (a, name)} if re.fullmatch(r'\d+(?:\.\d+)?', a) else None
    return _no_name(name, {'half my': 'half my', 'a quarter of my': 'a quarter of my', 'a third of my': 'a third of my'}.get(a, a), wallet)


def _amount_is(got, a, free):
    """The plan takes out the amount said: that number; "all" for all; for a share, that share of the free margin (when it can be read)."""
    if a == 'all':
        return got == 'all'
    if a in _SHARE:
        left = _free(free)
        return isinstance(got, (int, float)) and got > 0 and (left is None or abs(got - _SHARE[a] * left) <= max(1e-6, 1e-6 * left))
    return isinstance(got, (int, float)) and _same(got, a)


# ── The model's plan_send (aiguard.plan_error) ──
PERPS_SEND = '(private: the instruction Kivy gives its AI here is not published)'
PERPS_COIN = '(private: the instruction Kivy gives its AI here is not published)'
PERPS_SIGNED = '(private: the instruction Kivy gives its AI here is not published)'


def ai_error(name, coin, msg, signed=False, history=None):
    """Why the model may not build this send (its error text), or None: a send tied to the perps account, or an answer to Kivy's own perps question."""
    if name != 'plan_send':
        return None
    q = _asked(history)
    asked = bool(_WHO_P.match(q) or _HOW_P.match(q)) and _bare(msg)
    if not (says(msg) or asked):
        return None
    c = str(coin or '').upper()
    if c not in ('', 'USDC'):
        tied = re.search(r'(?i)\b%s\s+(?:to\s+\S+\s+)?%s|\bmy\s+%s\s+%s' % (re.escape(c), _SRC_PLACE, re.escape(c), _SRC_PLACE), msg or '')
        return PERPS_COIN if tied else None          # "send 1 sui to bob.sui and 5 usdc from perps to alice.sui": the SUI is wallet money
    return PERPS_SIGNED if signed and not asked else PERPS_SEND
