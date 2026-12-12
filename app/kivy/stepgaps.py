"""Steps the readers can't join or read: said, never dropped (the send reader gaps, part C, 2026-11-30).

Top lesson (2026-10-24): never drop part of a request silently — build it all, or say what is left and how to do it. On main 3789413 the
send reader built the send and dropped the step after it, the chain reader dropped a step it couldn't read, and a date or an "or" was read
past. Each answer here builds nothing it can't build whole:
- after(t)     a step after a send. One no reader joins to the send — "send 1 sui to bob.sui and stake the rest" (staking swaps SUI into
               sSUI, vSUI or haSUI, and a swap can't come after a send in one approval), "… and claim my rewards" — or one no reader reads
               ("… and invest the rest"): said how, nothing built. Only a clause that names money (the rest, it, a coin, an amount, rewards):
               a remark ("… and enjoy the rest of your day", "…, stake for the poker game", "… and buy him a coffee") keeps the send as before.
               Any other step keeps main's answer: handing them to the chain reader built lends nobody asked for ("… and put the rest in my
               wallet" lent it at the best rate) and dropped recipient-first sends (review 2026-11-30).
- either(t)    one request OR another ("send 0.1 usdc to bob.sui or lend it on navi"): which one — each button is one of them as typed,
               "it" said as the first one's amount, so it builds what it names ("… or move it to navi" is the lend there); two swaps or two
               lends are this choice too; a request of several steps before the "or" is said how.
- dated(t)     a date on a money step ("send 0.1 usdc to bob.sui on the third of december", "withdraw 100 usdc from navi on friday and send
               it …"): a move runs when it is approved — the read guard says what it says for "tomorrow". A date in a reason ("for his
               birthday on the 3rd"), in a remark of its own ("…, it was due on monday") or a deadline ("by friday") stays as before.
- it_steps(t)  "<coin> it" / "<market> it" right after a step ("withdraw my navi usdc 0.2, sui it, suilend it"): swap it to that coin,
               lend it there — the readers' words, put in at the door (kivy/hygiene.py tidy_wording), so every reader reads the same request.
- unread(t)    a step of a multi-step request no reader reads — a money verb before "the rest" ("… and invest the rest", "…, lent the rest"):
               the chain reader's plain no (it dropped the step and read "the rest" as the send's amount: "send half my sui to example.sui
               and lent the rest" sent ALL the SUI behind the old blanket no). Any other word there is a remark ("… and handle the rest").
"""
# How it runs: imported by kivy/readguard.py (step 9b and the time rules), kivy/sends.py (send_reply's backstop for callers that skip the
# read guard), kivy/chains.py (_chain_parse) and kivy/hygiene.py (tidy_wording: it_steps). Pure text work (coin and market words through the reader modules), no state, no network.
# Every pattern is bounded (no \s* beside .*? or another \s*: the 2026-11-29 lesson). Test: tests/test_readgaps_20261130.py.
import datetime
import re
from .closest import close_matches
from .intentwords import QUESTION_RE
from .patterns import NAME_SPAN_RE

# a step's verb as the readers take it, the polite ways in before it, and the send verbs (the send reader's and the read guard's)
_LEAD = (r"^\s{0,3}(?:(?:please|pls|plz|kindly|just|ok|okay|hey|kivy|so|now)\b[\s,!.]{0,3})*(?:(?:can|could|would|will)\s{1,3}you\s{1,3}(?:please\s{1,3})?"
         r"|i\s{1,3}(?:want|wanna|need|would\s{1,3}like)\s{1,3}(?:to\s{1,3})?|i'?d\s{1,3}like\s{1,3}to\s{1,3})?")
_SEND = r"(?:send|sned|snd|transfer|trasnfer|tranfer|trnasfer|pay|give|tip|forward|wire)"
_SEND_RE = re.compile(_LEAD + _SEND + r"\b", re.I)
_MOVE_RE = re.compile(_LEAD + r"(?:move|shift)\b", re.I)
# the verbs the chain reader reads: known words, never "a step no reader reads"
_CHAIN_V = r"(?:lend|deposit|supply|put|park|stick|swap|convert|exchange|trade|sell|buy|withdraw|redeem|move|shift)"
# a later step no reader joins to a send in one approval: each is its own transaction (a perps order has its own reader, kivy/ordersteps.py;
# a close the close reader, which reads it from its own words and names the send: the send reader steps aside for it)
_OWN_V = r"(?:claim|harvest|unstake)"
_NOOP_V = r"(?:keep|hold|leave|save|keeping|holding|leaving|saving|kept|held|left|hodl|hodling|stash|stashing)"   # "… and keep the rest": nothing to
                                                      # do, the send alone is right (as before); "…, leaving the rest untouched", "… and hodl the rest" too
_ANY_V = (r"(?:%s|%s|%s|%s|stake|move|shift|use|take|grab|spend|get|turn|change|add|long|short|open|ape|top|fund|cash|rebalance|split|divide|spread"
          r"|tell|show|ask|explain|say|let|make|have|do|thank|thanks|is|are|was|were|be|he|she|they|we|i|you|it|that|this"
          r"|enjoy|relax|chill|celebrate|hope|wish|see|rest|owe|need|want|bank"
          r"|cancel|stop|forget|skip|ignore|drop|scrap|undo|never|don't|dont)" % (_SEND, _CHAIN_V, _OWN_V, _NOOP_V))   # (no step: "… then cancel the rest" is the AI's)
_REST = r"(?:the\s{1,3})?(?:rest|remainder|remaining|leftover|left\s{1,3}over)\b|what'?s\s{1,3}left\b|everything\s{1,3}else\b"
# where one step ends and the next starts (names are masked first, so a dot in a name never ends one)
_JOIN = re.compile(r"\s{0,3}(?:[,;&+]|(?<=[a-z0-9%)])\.(?=\s)|\band\s{1,3}then\b|\band\b|\bthen\b|\bplus\b|\balso\b|\bn\b)\s{0,3}", re.I)
_JOIN_NODOT = re.compile(r"\s{0,3}(?:[,;&+]|\band\s{1,3}then\b|\band\b|\bthen\b|\bplus\b|\balso\b|\bn\b)\s{0,3}", re.I)
_MKT = r"(?:navi|suilend|ember|matrix\w{0,4}|prime|high\s{0,2}yield)\b"
_ORDER = re.compile(r"(?:(?:go|open|a|an)\s{1,3})?(?:long|short|ape)\b", re.I)   # a perps order starts a clause: kivy/ordersteps.py keeps every part


def _mask(t):
    """Names as '#' (a recipient is never words: "send 1 sui to stake.sui" stakes nothing)."""
    return NAME_SPAN_RE.sub(lambda m: '#' * len(m.group(0)), str(t or ''))


def _clauses(m0, dot=True):
    """The request's clauses, as typed (masked): [(start, end, words)] — split where one step may end and the next begin (dot: a stop too;
    never for a date, "on dec. 3")."""
    out, i = [], 0
    for j in (_JOIN if dot else _JOIN_NODOT).finditer(m0):
        if j.start() > i:
            out.append((i, j.start(), m0[i:j.start()].strip()))
        i = j.end()
    if i < len(m0):
        out.append((i, len(m0), m0[i:].strip()))
    return [c for c in out if c[2]]


def _first_word(cl):
    m = re.match(r"(?:(?:then|please|pls|just|also|and)\s{1,3}){0,3}([a-z][a-z'’]*)", cl, re.I)
    return (m.group(1).lower() if m else ''), (m.end() if m else 0)


# ── after(t): a step after a send ──
STAKE_AFTER = ('Staking swaps SUI into sSUI, vSUI or haSUI, and a swap can\'t come after a send in one approval, so I won\'t join them. '
               'Say them one at a time — first "%s", then "%s".')
OWN_AFTER = '%s is its own transaction, so I won\'t join it to the send. Say them one at a time — first "%s", then "%s".'
_OWN_NAME = {'claim': 'A claim', 'harvest': 'A claim', 'unstake': 'An unstake'}
UNREAD = 'I can\'t read "%s", so nothing is built. Say that step with send, swap, lend or keep — e.g. "lend the rest on NAVI".'


def _plain(cl):
    """A clause as an example to say again: no "and / then / please" in front, no "please / thanks", emoji or stops at its end."""
    cl = re.sub(r"(?i)^\s{0,3}(?:(?:and|then|also|plus|please|pls|just)\s{1,3}){0,3}", '', str(cl or ''))
    cl = re.sub(r"(?i)(?:[\s,]{0,3}\b(?:please|pls|plz|thanks|thank\s+you|thx|ty)\b)+[\W_]{0,12}$|[\W_]{1,12}$", '', cl.strip())
    return cl.strip()


def _coin(t):
    """The first coin said in t, as Kivy writes it ("SUI", "USDC"), or ''."""
    return next((disp(_gcoin(w)) for w in re.findall(r'[A-Za-z][A-Za-z0-9]{1,9}', _mask(t)) if _gcoin(w)), '')


def _known(w):
    """w is a verb a reader knows or a word that is no step — or the -ing form of one ("lending the rest on suilend", "staking")."""
    if re.fullmatch(_ANY_V, w, re.I):
        return True
    if len(w) > 5 and w.endswith('ing'):
        stem = w[:-3]
        return any(re.fullmatch(_ANY_V, x, re.I) for x in (stem, stem + 'e', stem[:-1]) if x)
    return False


def _rest_money(cl):
    """cl says "the rest" (or what's left, the remainder…) of the money: never "the rest of your day / the show / the week" — a rest of
    something that is no coin and no money is a remark (review 2026-11-30: "… and enjoy the rest of your day" was refused)."""
    for m in re.finditer(_REST, cl, re.I):
        of = re.match(r"\s{1,3}of\s{1,3}(?:(?:the|your|this|that|my|our|his|her|their)\s{1,3})?([A-Za-z][A-Za-z0-9']{0,15})", cl[m.end():], re.I)
        if not of or _gcoin(of.group(1)) or of.group(1).lower() in ('it', 'them', 'that', 'those', 'this', 'what', 'money', 'funds', 'cash', 'balance',
                                                                 'coins', 'tokens', 'usd', 'dollars', 'stack', 'bag', 'bags', 'position', 'stake'):
            return True
    return False


def _money_named(cl):
    """The clause names money: the rest of it, rewards, a coin, an amount or a market, or "it / them" with nothing after ("stake the rest",
    "claim my rewards", "stake my sui", "stake it"); "stake for the poker game", "stake it on the game", "claim it fast", "claim your prize"
    name none (remarks: review 2026-11-30)."""
    return bool(_rest_money(cl) or re.search(r"\b(?:rewards?|yield|interest|airdrops?|positions?)\b|\d", cl, re.I)
                or re.search(r"\b(?:it|them|those)(?=[\s,.!]{0,3}(?:(?:please|pls|now|too|all|thanks|thx)\b[\s,.!]{0,3}){0,2}$)", cl, re.I)
                or _coin(cl) or re.search(_MKT, cl, re.I))


# money verbs no reader reads: right before "the rest" they are a step said plainly, never dropped ("… and invest the rest"). Any other word
# there is a remark that keeps the send as before ("… and handle the rest", "…, cover the rest", "… and watch the rest": review 2026-11-30)
_UNREAD_V = (r"(?:invest|invests|investing|earn|earning|grow|growing|compound|compounding|farm|farming|deploy|deploying|allocate|allocating|bridge|bridging"
             r"|burn|burning|donate|donating|bet|betting|gamble|gambling|lent|loan|loaned|loaning|yield|stack|stacking|dca)")


def _unread_typo(w):
    """w is one slip off a money verb no reader reads ("invst", "grw"), and no English word or known verb."""
    lw = w.lower()
    return len(lw) >= 3 and lw not in ENGLISH and not _known(lw) and bool(close_matches(lw, _UNREAD_WORDS, n=1, cutoff=0.8))


_UNREAD_WORDS = [x for x in re.findall(r'[a-z]+', _UNREAD_V)]


def _unread_step(cl):
    """A clause no reader reads as a step: a money verb no reader knows, right before "the rest" of the money ("invest the rest", "earn on
    the rest", "lent the rest") — never a remark ("tell him the rest of the story" names no money: a word between; "enjoy the rest of your
    day": a rest of no money; "handle the rest": no money verb; "lending the rest on suilend": a verb the readers know)."""
    w, e = _first_word(cl)
    if not w or not (re.fullmatch(_UNREAD_V, w, re.I) or _unread_typo(w)) or re.fullmatch(r"(?:the|my|your|our|a|an|all|of|on|in|with|to|from|for|half|rest|it|its)", w) \
            or not re.match(r"\s{1,3}(?:(?:on|with|of|in|into)\s{1,3})?(?:all\s{1,3})?(?:%s)" % _REST, cl[e:], re.I) or not _rest_money(cl[e:]):
        return ''
    return '' if _known(fix_chain_typos(w).lower()) else cl   # (a typo of a step: "ledn the rest" gets what "lend the rest" gets)


# "… and park the rest" (on a market): only these words — "park the rest in my wallet / aside" is a keep, never a lend (review 2026-11-30)
_PARK_REST = re.compile(r"(?:(?:then|please|pls|just|also|and)\s{1,3}){0,3}park\s{1,3}(?:the\s{1,3})?(?:rest|remainder)(?:\s{1,3}(?:on|in|at)\s{1,3}%s)?" % _MKT, re.I)


def after(t):
    """For a send with a step after its own clause that names money: an answer (a step no reader joins to the send — a stake, a claim — or
    reads: said how), 'chain' (a close of a position, or "… park the rest": another reader's whole answer — send_reply steps aside), or None
    (nothing after it, a no-op like "keep the rest", another send, a remark, or a step the readers answer as before)."""
    m0 = _mask(t)
    cls = _clauses(m0)
    if not cls or not (_SEND_RE.match(m0) or _MOVE_RE.match(m0) and '#' in cls[0][2]) or QUESTION_RE.search(m0) \
            or any(_ORDER.match(re.sub(r"(?i)^(?:(?:then|please|pls|just|also|and)\s{1,3}){0,3}", '', c)) for _, _, c in cls[1:]):
        return None                                   # (a move is a send only to a person: "move 1 sui to bob.sui and stake the rest")
    for i, (a, b, cl) in enumerate(cls[1:], 1):
        w, e = _first_word(cl)
        if re.fullmatch(_NOOP_V, w) or re.fullmatch(_SEND, w) or w in ('move', 'shift') and '#' in cl:
            continue                                  # "… and keep the rest"; "… and give 3 usdc to alice.sui" (the send reader's several sends)
        first, step = _plain(str(t)[cls[0][0]:cls[i - 1][1]]), _plain(str(t)[a:b])
        if w == 'stake' and not re.search(_MKT, cl, re.I) and _money_named(cl[e:]):   # ("… and stake the rest on navi" lends it there: the
            if re.search(r"(?i)%s|\b(?:it|them|that)\b" % _REST, step):   # chain reader's, as before); the rest of a send is that coin of the
                step = 'stake my %s' % (_coin(first) or 'SUI')            # wallet: "stake my SUI"
            return {'text': STAKE_AFTER % (first, step)}
        if re.fullmatch(_OWN_V, w) and _money_named(cl[e:]):
            return {'text': OWN_AFTER % (_OWN_NAME[w], first, step)}
        if w == 'close' and re.search(r"\b(?:long|short|positions?|perps?|trades?)\b", cl, re.I):
            return 'chain'                            # "… and close my sui long": the close reader reads it whole and names the send (never "close enough")
        if w == 'park' and _PARK_REST.fullmatch(cl) and re.search(r"\bto\s{1,3}#", cls[0][2]):
            return 'chain'                            # "send 5 usdc to bob.sui and park the rest": the chain reader's lend, when it keeps the send (send_reply checks)
        if _unread_step(cl):
            return {'text': UNREAD % str(t)[a:b].strip()}
    return None


def unread(t):
    """A step after the first of a multi-step request that no reader reads ("…, invest the rest", "… and lnd the rest"), as typed, or ''."""
    m0 = _mask(t)
    cls = _clauses(m0)
    for a, b, cl in cls[1:]:
        if _unread_step(cl):
            return str(t)[a:b].strip()
    return ''


# ── either(t): one request OR another ──
_ALT_V = (r"(?:send|transfer|pay|give|tip|move|shift|lend|deposit|supply|put|park|stake|swap|convert|exchange|trade|sell|buy|withdraw|redeem"
          r"|keep|hold|leave|save|stash)")
_OR_RE = re.compile(r"\s{0,3},?\s{1,3}(?:or(?:\s{1,3}else)?|otherwise),?\s{1,3}(?:(?:just|maybe|perhaps)\s{1,3})?(?=%s\b)" % _ALT_V, re.I)   # (", " after
                                                      # "or": the door says "… or convert it to deep" as "… or, swap it to deep" — review 2)
# "…, or rather withdraw 20", "… or instead lend 20", "…, or actually swap 2": a correction, never a choice of two (the readers' own answers)
_OR_FIX = re.compile(r"\bor\s{1,3}(?:rather|instead|actually|better|i\s{1,3}mean)\b", re.I)
# what kind of request a verb makes: two sends ("pay bob.sui 5 usdc or give him 5 sui") keep the send reader's own choice, which fills in the
# recipient and the coin ("One send — which one?"); two swaps or two lends are this choice too — the readers joined them ("swap 1 sui to usdc or
# convert it to deep" swapped twice) or asked a total that never builds (review 2, 2026-11-30). A deposit into perps is its own kind.
_KIND = (('send', r"(?:send|transfer|pay|give|tip|forward|wire|move)"),
         ('perps', r"(?:deposit|put|add|fund|top\s{0,2}up)(?=\b[^,;]{0,40}?\b(?:in|into|to|onto)\s{1,3}(?:my\s{1,3}|the\s{1,3})?(?:perps?|perpetuals?|futures|margin)\b)"),
         ('lend', r"(?:lend|deposit|supply|put|park)"), ('stake', r"stake"),
         ('swap', r"(?:swap|convert|exchange|trade|sell|buy)"), ('withdraw', r"(?:withdraw|redeem)"), ('keep', r"(?:keep|hold|leave|save|stash)"))
# "… or move / transfer it to navi": a move to a market is a lend there, never a send ("send 0.1 usdc to bob.sui or move it to navi" sent it and
# dropped the "or": review 2) — its button says it the lend reader's way ("lend 0.1 usdc on navi": "transfer 0.1 usdc to navi" asks who gets it)
_MOVE_MKT = re.compile(r"(?:move|shift|transfer)\b(?P<mid>[^,;#]{0,40}?)\s{1,3}(?:over\s{1,3})?(?:to|into|onto)\s{1,3}(?:my\s{1,3}|the\s{1,3})?(?=%s)" % _MKT, re.I)
_MOVE_PERPS = re.compile(r"(?:move|shift|transfer)\b(?P<mid>[^,;#]{0,40}?)\s{1,3}(?:over\s{1,3})?(?:to|into|onto)\s{1,3}(?:my\s{1,3}|the\s{1,3})?"
                         r"(?:perps?|perpetuals?|futures|margin)(?:\s{1,3}account)?\b", re.I)   # ("… or move it to perps": a deposit there)
# a source that is not the wallet in the first request ("withdraw 5 usdc from suilend or lend it on navi", "send 0.1 usdc from perps to …"):
# a button of the second request can't carry it, so the two are said how, never offered (review 2026-11-30: "lend 5 usdc on navi", tapped
# after the withdraw, opened a NAVI withdraw card)
_NOT_WALLET = re.compile(r"\b(?:from|out\s{1,3}of)\b", re.I)
_STEP_START = re.compile(_LEAD + r"(?:%s|%s|pull|take)\b" % (_SEND, _ALT_V), re.I)   # ("pull 5 usdc from navi or lend it …": said how)
# the money of a step: "0.1 usdc", "half my usdc", "all my sui", "$5 of sui", "25% of my usdc"
_MONEY_RE = re.compile(r"(?<![\w.$])((?:\$\s?\d+(?:\.\d+)?|\d+(?:\.\d+)?\s?%?|all|half|max|everything|a\s{1,3}(?:third|quarter|fifth|tenth))(?:\s{1,3}of)?"
                       r"(?:\s{1,3}(?:my|the))?\s{1,3}([A-Za-z][A-Za-z0-9]{1,9}))\b", re.I)
_TAIL_PICK = re.compile(r"\s{0,3}[,;]\s{0,3}(?:whichever|whatever|either|you\s{1,3}(?:choose|pick|decide)|your\s{1,3}call|up\s{1,3}to\s{1,3}you)\b.{0,80}$", re.I)
EITHER = 'You asked for one or the other — which one?'
EITHER_KEEP = 'Keeping it needs nothing, so only one of the two is a move: say "%s" to do it.'
EITHER_HOW = 'You asked for one or the other, so I won\'t guess. Say the request again with just the one you want.'


def either(t):
    """One request OR another ("send 0.1 usdc to bob.sui or lend it on navi", "… or else swap it to sui"): which one — a choice whose two
    buttons are the two requests (the second one's "it" said as the first one's money, so each builds what it names). The readers took the
    first and dropped the "or" (C2, 2026-11-30). A keep is no move (said); several steps before the "or" are said how. None for any other
    "or": two recipients, two amounts, two coins or two markets ("… to bob.sui or alice.sui", "0.1 or 0.2 usdc") keep their readers' asks,
    and "or so", "or more", "or not" are no second request."""
    m0 = _mask(t)
    if QUESTION_RE.search(m0) or not _STEP_START.match(m0) or _OR_FIX.search(m0):
        return None
    o = _OR_RE.search(m0)
    if not o:
        return None
    a, b = str(t)[:o.start()].strip(' ,;'), str(t)[o.end():].strip()
    if not ('#' in m0[:o.start()] or any(_gcoin(w) for w in re.findall(r'[A-Za-z][A-Za-z0-9]{1,9}', m0[:o.start()]))):
        return None                                   # "lend or swap sui", "swap or lend my sui?": one coin, which job — the readers' own choice
    v1 = _ASK_LEAD.sub('', _mask(a), count=1)
    k1 = next((k for k, rx in _KIND if re.match(rx + r"\b", v1, re.I)), None)
    k2 = next((k for k, rx in _KIND if re.match(rx + r"\b", b, re.I)), None)
    if k1 == 'send' and re.match(r"(?i)(?:move|shift)\b", v1) and '#' not in m0[:o.start()]:
        k1 = 'lend'                                   # ("move my usdc to navi or …": a move to a market, not a send)
    mv = _MOVE_MKT.match(b) if k2 == 'send' and '#' not in m0[o.end():] else None
    mp = _MOVE_PERPS.match(b) if k2 == 'send' and '#' not in m0[o.end():] else None
    if mv:
        k2, b = 'lend', 'lend' + mv.group('mid') + ' on ' + b[mv.end():]
    elif mp:
        k2, b = 'perps', 'deposit' + mp.group('mid') + ' into perps' + b[mp.end():]
    if k1 and k1 == k2 and k1 in ('send', 'withdraw', 'stake', 'keep'):
        return None                                   # two sends: the send reader's own choice ("One send — which one?")
    b = b[:_TAIL_PICK.search(b).start()] if _TAIL_PICK.search(b) else b   # ("…, whichever is better": they still pick)
    if len(_clauses(_mask(a))) > 1 and any(re.match(_ALT_V + r"\b", _first_word(c)[0] or '', re.I) for _, _, c in _clauses(_mask(a))[1:]):
        return {'text': EITHER_HOW}                   # ("withdraw 5 usdc from navi and send it to bob.sui or lend it on suilend")
    if re.match(r"(?i)(?:keep|hold|leave|save|stash)\b", b):
        return {'text': EITHER_KEEP % _plain(a)}
    if _NOT_WALLET.search(_mask(a)) or re.match(r"(?i)(?:withdraw|redeem|take|pull)\b", v1):
        return {'text': EITHER_HOW}
    monies = [x for x in _MONEY_RE.finditer(_mask(a)) if _gcoin(x.group(2))]
    money = monies[0] if len(monies) == 1 else None   # ("send 0.1 usdc to bob.sui and 0.1 usdc to alice.sui or lend it": which "it"? said how)
    if len(re.findall(r'(?<![\w.$])\$?\d+(?:\.\d+)?(?![\w.])', _mask(a))) > 1:
        return {'text': EITHER_HOW}                   # (two numbers in the first one — "deposit 5 5 usdc into perps …", a reply filled in by a follow-up: no button)
    it = re.search(r"(?i)\b(?:it|them|that|those|this)\b", b)
    if it and money:
        b = b[:it.start()] + str(t)[money.start(1):money.end(1)] + b[it.end():]
    elif it or not (money and (re.search(r'\d', b) or any(_gcoin(w) for w in re.findall(r'[A-Za-z][A-Za-z0-9]{1,9}', _mask(b))))):
        if not money:
            return {'text': EITHER_HOW}
        v = re.match(r"(?i)%s\b" % _ALT_V, b)          # "… or lend on navi": the first one's money, after the verb
        b = b[:v.end()] + ' ' + str(t)[money.start(1):money.end(1)] + b[v.end():]
    a, b = _plain(a), _plain(b)
    # ("… or lend it": "lend 0.1 usdc" alone went to the AI; the lend card at the best rate is what it names — either side, review 2)
    a, b = [x + ' at the best rate' if re.match(r"(?i)(?:lend|supply)\b", x) and not re.search(r"(?i)\b(?:on|in|at|into|to)\b", x) else x for x in (a, b)]
    if a.lower() == b.lower():
        return None                                   # ("swap 1 sui to usdc or swap it to usdc": one request, said twice — the readers' card)
    return {'text': EITHER, 'widget': {'type': 'choose', 'options': [{'label': a, 'ask': a}, {'label': b, 'ask': b}]}}


# ── dated(t): a date on a money step ──
_WD = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day"
_MON = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?(?!\w)"
_DN = r"(?:3[01]|[12]\d|0?[1-9])(?:st|nd|rd|th)?(?!\w)"
_ORDW = (r"(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|(?:thir|four|fif|six|seven|eigh|nine)teenth|twentieth"
         r"|twenty[-\s](?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)|thirtieth|thirty[-\s]first)")
_YEAR = r"(?:,?\s{1,3}(?:19|20)\d\d)?"
DATE = (r"(?:(?:on|this|coming|come)\s{1,3}(?:the\s{1,3})?(?:coming\s{1,3})?" + _WD
        + r"|on\s{1,3}(?:the\s{1,3})?" + _DN + r"\s{1,3}(?:of\s{1,3})?" + _MON + _YEAR   # (before the bare day: "on 3 december" is no "on 3")
        + r"|on\s{1,3}(?:the\s{1,3})?(?:" + _DN + r"|" + _ORDW + r")(?:\s{1,3}of\s{1,3}(?:" + _MON + r"|(?:this|next|the)\s{1,3}month))?" + _YEAR
        + r"|on\s{1,3}" + _MON + r"\s{1,3}(?:the\s{1,3})?(?:" + _DN + r"|" + _ORDW + r")" + _YEAR
        + r"|on\s{1,3}\d{1,2}[/.-]\d{1,2}(?:[/.-]\d{2,4})?(?![\d/.-])|on\s{1,3}\d{4}-\d{1,2}-\d{1,2}(?![\d-])"
        + r"|in\s{1,3}" + _MON + r")")
_MONEY_V = re.compile(r"\b(?:%s|withdraw\w{0,3}|redeem|remove|pull|move|shift|deposit|put|add|fund|top\s{0,2}up|lend|supply|park|stake|unstake|swap|convert"
                      r"|exchange|trade|buy|sell|cash\s{1,3}out|take\b(?=.{0,60}\b(?:out|off|from)\b))\b" % _SEND, re.I)
# a date anywhere in a step's clause: at its end ("send 0.1 usdc to bob.sui on the third of december"), in its middle ("send 5 usdc on monday
# to bob.sui", "withdraw 100 usdc on friday from navi …" were built for now: review 2026-11-30) or at its start before the verb ("… and on
# friday send it to bob.sui", "on the 3rd, send …") — never one that names a thing ("on the 1st market", "on the 3rd of my list")
_DATE_ANY = re.compile(r"(%s)(?!\w)(?![/.-]\d)(?!\s?%%)(?!\s{1,3}(?:markets?|pools?|vaults?|options?|ones?|pages?|floors?|accounts?|wallets?|positions?|steps?|rows?|items?"
                       r"|lines?|addresse?s?|of\s{1,3}(?:my|the|your|our|it|them|those|these|this|that)\b))" % DATE, re.I)
_DATE_DONE = re.compile(r"(?:[\s,.!]{0,3}\b(?:please|pls|plz|thanks|thank\s+you|thx|ty|kivy)\b){0,3}[\s,.!]{0,3}(?:$|[,;]|\band\b|\bthen\b)", re.I)
_BARE_DAY = re.compile(r"on\s{1,3}(?:the\s{1,3})?\d{1,2}", re.I)   # "on 20": a date only where the step ends ("… put it on 20 tab" is none)
# what may follow a date in the middle of a step: its place or its recipient ("on monday to bob.sui", "on friday from navi", "on monday on navi"),
# a time of day, or the next step — any other word makes it no date ("send 5 usdc to bob.sui on the third try")
_DATE_NEXT = re.compile(r"\s{1,3}(?:to|from|into|onto|on|in|at|via|with|for|out|off|and|then|please|pls|morning|afternoon|evening|night|noon)\b", re.I)
_VERB_AFTER = re.compile(r"\s{0,3},?\s{0,3}(?:(?:please|pls)\s{1,3})?(?=%s)" % _MONEY_V.pattern, re.I)
_DATE_LEAD = re.compile(r"^\s{0,3}(%s)\s{0,3},?\s{0,3}(?:(?:please|pls)\s{1,3})?(?=%s)" % (DATE, _MONEY_V.pattern), re.I)
# a reason or a remark before the date in its step: "… for his birthday on the 3rd", "… as promised on monday", "… due on the 1st", "… by friday"
_WHY = re.compile(r"\b(?:because|since|cause|cuz|coz|so|for|as|due|before|by|until|till|when|while|after|promised|owed|owe|was|were|is|it'?s"
                  r"|i|i'?m|i'?ll|i'?d|we|you|he|she|they|need|needs|want|wants)\b", re.I)
_ASK_LEAD = re.compile(_LEAD, re.I)
# the words of a step's own clause between its verb and a date: amount, coin, recipient, place. Any other word ("send bob.sui 10 usdc from the
# trip on monday", "… my half of the taxi on friday", "… regarding the dinner on friday", "… to settle the bet on sunday", "send 5 usdc won on
# sunday to …") puts the date in a remark, and the send is built as before (review 2, 2026-11-30: 19 everyday sends were refused)
_PART_W = re.compile(r"(?:\$?\d[\d.,]*%?|#+\d*|0x[0-9a-f]+|@[\w-]+|all|half|max|everything|entire|whole|my|the|of|a|an|it|them|that|this|those|to|into|onto"
                     r"|from|out|off|on|in|at|via|back|over|please|pls|plz|kindly|just|also|now|usd|dollars?|bucks|worth|navi|suilend|ember|matrix\w{0,4}|prime"
                     r"|main|market|high|yield|perps?|perpetuals?|margin|account|wallet|position|third|thirds|quarter|quarters|fifth|fifths|tenth|tenths|percent)", re.I)


def _own_parts(head):
    """head (the clause before a date) holds nothing but the step's verb and its own parts after it."""
    v = _MONEY_V.search(head)
    words = re.findall(r"[^\s,;:()!?\"'’]+", head[v.end():]) if v else ['?']
    return all(_PART_W.fullmatch(w.strip('.')) or _gcoin(w.strip('.')) for w in words if w.strip('.'))


def _today(d):
    """The date said is today's ("on the 30th of november", "on 2026-11-30", "on 30/11" said on 2026-11-30): a move now, as before. A
    weekday, or a number that reads as two different dates ("11/12"), is never today here."""
    t, s = datetime.date.today(), str(d or '').lower()
    iso = re.search(r'(\d{4})-(\d{1,2})-(\d{1,2})', s)
    if iso:
        return (int(iso.group(1)), int(iso.group(2)), int(iso.group(3))) == (t.year, t.month, t.day)
    if re.search(r'(?:19|20)\d\d', s) and str(t.year) not in s:
        return False
    nm = re.search(r'(\d{1,2})[/.-](\d{1,2})', s)
    if nm:
        a, b = int(nm.group(1)), int(nm.group(2))
        reads = {x for x in ((b, a), (a, b)) if 1 <= x[0] <= 12 and 1 <= x[1] <= 31}   # (month, day): day/month or month/day
        return reads == {(t.month, t.day)}
    if re.search(_WD, s) or re.search(r'\bnext\s{1,3}month\b', s):
        return False
    day = re.search(r'(?<!\d)(\d{1,2})(?:st|nd|rd|th)?(?!\d)', s)
    ords = [(len(w), i + 1) for i, w in enumerate(_ORD_WORDS) if re.search(r'\b%s\b' % w, s)]   # (the longest: "twenty-first" is no "first")
    dn = int(day.group(1)) if day else max(ords)[1] if ords else None
    mon = next((i + 1 for i, w in enumerate(_MON_WORDS) if re.search(r'\b%s' % w, s)), None)
    return dn == t.day and (mon is None or mon == t.month)


_ORD_WORDS = ['first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth', 'tenth', 'eleventh', 'twelfth', 'thirteenth',
              'fourteenth', 'fifteenth', 'sixteenth', 'seventeenth', 'eighteenth', 'nineteenth', 'twentieth', 'twenty.first', 'twenty.second',
              'twenty.third', 'twenty.fourth', 'twenty.fifth', 'twenty.sixth', 'twenty.seventh', 'twenty.eighth', 'twenty.ninth', 'thirtieth',
              'thirty.first']
_MON_WORDS = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec']


def dated(t):
    """A date said on a money step — anywhere in its own clause after the verb ("send 0.1 usdc to bob.sui on the third of december", "send 5
    usdc on monday to bob.sui", "withdraw 100 usdc from navi on friday and send it …"), or right before the verb ("on the 3rd, send …", "…
    and on friday send it to bob.sui") — as typed, or ''. A move runs when it is approved, so it was built for now with the date dropped
    (C3, 2026-11-30). A date after a reason word ("for his birthday on the 3rd", "due on the 1st") or after words that are no part of the step
    ("from the trip on monday": _own_parts), in a clause with no money verb ("…, it was due on monday"), a deadline ("by friday") or today's
    date ("on the 30th" said on the 30th) is left as before."""
    m0 = _mask(t)
    if QUESTION_RE.search(m0):
        return ''
    ld = _DATE_LEAD.match(m0)
    if ld and not _today(ld.group(1)):
        return ld.group(1)
    for a, b, cl in _clauses(m0, dot=False):
        for d in _DATE_ANY.finditer(cl):
            head = _ASK_LEAD.sub('', cl[:d.start()], count=1)   # (a reason or a statement anywhere before the date: "…, i will pay on friday")
            if not head.strip(' ,'):                  # before the step's verb: "… and on friday send it to bob.sui"
                if _VERB_AFTER.match(cl, d.end()) and not _today(d.group(1)):
                    return d.group(1)
                continue
            if not _DATE_DONE.match(cl, d.end()) and (_BARE_DAY.fullmatch(d.group(1)) or not _DATE_NEXT.match(cl, d.end())):
                continue                              # (in the middle, only before its place, a time of day or the next step)
            if _MONEY_V.search(head) and not _WHY.search(head) and _own_parts(head) and not _today(d.group(1)):
                return d.group(1)
    return ''


def without_date(t, d):
    """The request without its date d, as typed (one place: the first)."""
    i = str(t).lower().find(str(d).lower())
    if i < 0:
        return str(t)
    out = (str(t)[:i].rstrip(' ,') + ' ' + str(t)[i + len(d):].lstrip(' ,')).strip()
    return re.sub(r'\s{2,}', ' ', re.sub(r'\s+([,;.!?])', r'\1', out)).strip(' ,')


# ── it_steps(t): "<coin> it" / "<market> it" right after a step ──
_IT_W = (r"(?P<w>(?:navi|suilend)(?:\s{1,3}(?:prime|main|high\s{1,3}yield|ember|matrixdock|sui\s{1,3}(?:prime|high\s{1,3}yield)))?|ember|matrixdock"
         r"|[A-Za-z][A-Za-z0-9]{1,9})")
_IT_RE = re.compile(r"(?P<sep>,|;|\band\s{1,3}then\b|\band\b|\bthen\b)\s{1,3}(?:then\s{1,3})?" + _IT_W + r"\s{1,3}(?:it|them|that)"
                    r"(?=[\s.!]{0,3}(?:(?:please|pls|plz|thanks|thank\s+you|thx|ty)\b[\s.!]{0,3})?(?:$|[,;]|\band\b|\bthen\b))", re.I)
# the steps that leave the money in hand, so "<coin> it" / "<market> it" can follow: a withdrawal or a swap ("… lend 5 usdc on navi, suilend it",
# "send 5 usdc to bob.sui, eth it": the money is gone — as typed, review 2026-11-30)
_HAND_V = re.compile(r"(?:withdraw\w{0,3}|redeem|remove|pull|take|swap|convert|exchange|trade|buy|sell|cash\s{1,3}out)$", re.I)
_LEND_MKT_RE = re.compile(r"(?:navi|suilend)(?:\s{1,3}(?:prime|main|high\s{1,3}yield|ember|matrixdock|sui\s{1,3}(?:prime|high\s{1,3}yield)))?|ember|matrixdock", re.I)


def it_steps(t):
    """"withdraw my navi usdc 0.2, sui it, suilend it" -> "withdraw my navi usdc 0.2, swap it to sui, lend it on suilend": right after a
    step, a coin with "it" is a swap to that coin and a market with "it" a lend there (C5, 2026-11-30; it went to the AI). Only directly
    after a step (its own verb, or one read so), never anywhere else. The new words, or None."""
    m0 = _mask(t)
    if QUESTION_RE.search(m0):
        return None
    out, i, prev_ok = [], 0, None
    if len(_IT_RE.findall(m0)) > 4:                   # (one transaction holds at most 2 swaps and 4 final steps: more is said by the readers, never
        return None                                   # read here — and the words never grow past a few steps)
    for x in _IT_RE.finditer(m0):
        w = x.group('w')
        new = ('lend it on %s' % w) if _LEND_MKT_RE.fullmatch(w) else ('swap it to %s' % w) if _gcoin(w) and not re.fullmatch(_ANY_V, w, re.I) \
            and w.lower() not in ENGLISH else None   # (a coin that is also an English word is none: "… and up it", "…, buck it" — review 2026-11-30)
        if not new:
            return None                               # ("withdraw 0.2 usdc from navi, treat it, suilend it": a word that is no coin or market in the
                                                      # run — what follows is no longer right after a step; main's answer)
        before = m0[i:x.start()]
        last = [v.group(0) for v in _MONEY_V.finditer(before)]
        if not (prev_ok is not None and not before.strip()) and not (last and _HAND_V.match(last[-1])):
            return None                               # (not right after a step that leaves the money in hand: "sui it" anywhere else is left alone)
        out.append(str(t)[i:x.start('w')] + new)
        i = x.end()
        prev_ok = x.end()
    if not out:
        return None
    return ''.join(out) + str(t)[i:]


def guard(m0):
    """The read guard's step 9b: a choice (one request or another) or a plain sentence (a step after a send no reader joins or reads), or
    None. ("<coin> it" is said the readers' way at the door, by tidy_wording: every reader then reads the same words.)"""
    alt = either(m0)
    if alt:
        return alt
    gap = after(m0)
    return gap if isinstance(gap, dict) else None


# ── Names from the other reader modules. The readers call each other in a cycle, so these imports come last (read when called). ──
from .config import disp  # noqa: E402
from .readguard import _gcoin  # noqa: E402
from .chains import fix_chain_typos  # noqa: E402
from .intent import ENGLISH  # noqa: E402
