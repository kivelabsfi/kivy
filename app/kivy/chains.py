"""Chains: one sentence with several steps (withdraw/swap/lend/send/perps/keep), one card (Section 17).

Moved verbatim out of site/server.py (server split 2, 2026-11-14); server.py imports every name back, so callers
and tests that use them through server.py (S.name, kivy.seam) are unchanged."""
# How it runs: imported by site/server.py inside kivy-site; nothing here runs on its own.
# chain_parse is called by widget_reply and intent; typo_chain by code_answer (server.py).
# Imports: stdlib, settings, the earlier kivy modules and the leaf modules (config, patterns, intentwords) at the top;
# the other reader modules at the END (they call each other in a cycle — see the note there).
import difflib
import re
import threading
from . import perpacct as PERPACCT
from . import paused as PAUSED
from . import amounts as AM
from . import perpwords as PERPWORDS
from .closest import close_matches
from .config import K, cap_usd, disp
from .intentwords import COIN_NAMES, INTENT_FORMS, INTENT_STOP, QUESTION_RE, VERB_OF
from .patterns import in_span, name_spans
from .policy import payee_refusal, payees_refusal

widget_reply = None        # server.py's (Section 7): set by server.py once it is defined (a module never imports server.py)


# ── Section 17: chains — a sentence with several steps (withdraw / swap / lend / send / perps / keep) read into one spec;
#    chain_parse is called by widget_reply and typo_chain, the card posts the spec to /api/tx/compose -> builder.ts POST /compose ──
# ── Chains: several steps in ONE transaction (2026-10-20: "can kivy handle several complex txn steps") ──
# A message like "use 5 SUI from my wallet, swap to USDC, lend half on NAVI and send the rest to bob.sui" becomes a
# spec for the builder's compose engine: one source (wallet coin or a withdrawal), up to 2 swaps, then 1-4 final steps
# (lend / send / keep) with amounts (a number, half / 75%, or the rest). Gaps are filled from the user's wallet when
# there is exactly one sensible answer; otherwise Kivy asks. Borrowing, perps and unknown coins are refused.
CHAIN_SPLIT = re.compile(r'\s*(?:;|:|,|\band\s+then\b|\bthen\b|\bafter\s+that\b|\band\b(?=\s+(?:then\s+)?(?:lend(?:ing)?|send(?:ing)?|swap(?:ping)?|deposit(?:ing)?|put|park(?:ing)?|stick|keep|leave|sell|buy|turn|convert|move|add|withdraw|claim|transfer|pay|give|use|lend|forward)\b)|(?<=\w)(?<!\bto)(?<!\bnot)(?<!\bthen)(?<!\bthat)(?<!\bthe)(?<!\bthis)(?<!\ba)(?<!\bmy)(?<!\beach)\s+(?=(?:swap|convert|deposit|lend|supply|park|put|send|keep|stake|transfer|forward)\s))\s*', re.I)   # "withdraw ssui from suilend swap all to vsui" (2026-10-21)
# withdraw also reads "remove unused margin" and "take my free margin out" (2026-10-23)
CHAIN_VERB = [('withdraw', r'withdr[ae]w\w*|pull|redeem|remove|free\s+up|cash\s+out|take\s+out|take\s+\S+(?:\s+\S+){0,2}\s+out|get\s+(?:\S+\s+){0,4}back'), ('move', r'move|shift|rebalance'),
              ('claim', r'claim|harvest'), ('send', r'send|transfer|pay|give|forward'), ('lend', r'lend(?:ing)?|deposit(?:ing)?|put|park(?:ing)?|stick|add|supply|stake'),
              ('keep', r'keep|leave|hold'), ('swap', r'swap|convert|sell|buy|turn|exchange|change|get'), ('use', r'use|take|grab|spend')]
CHAIN_REFUSE = re.compile(r'\b(borrow\w*|loan\s+against|leverage\w*|\d+(?:\.\d+)?x\b|long|short|open\s+(?:a\s+)?(?:\w+\s+)?(?:position|trade|perpetual\w*))\b', re.I)
CHAIN_BOT = re.compile(r'\b(?:bots?|trading\s+bot|auto[- ]?trad\w*|copy[- ]?trad\w*|dca|every\s+(?:day|week|hour|month)|daily|weekly|hourly|schedul\w*|recurring)\b', re.I)
CHAIN_PERPS = re.compile(PERPWORDS.CHAIN_PERPS_PAT, re.I)   # the same list as PERP_WORD, + margin/collateral ("futures" was missing: lent on Ember, scan 2026-11-14 C1)
MKT_PHRASES = [('navi-sui-yield', r'navi\s+sui\s+high\s*yield|sui\s+high\s*yield'), ('navi-sui-prime', r'navi\s+sui\s+prime|sui\s+prime'),
               ('navi-highyield', r'(?:navi\s+)?high\s*yield'), ('navi-prime', r'(?:navi\s+)?prim(?:e)?'), ('suilend-ember', r'(?:suilend\s+)?ember'),
               ('suilend-matrixdock', r'(?:suilend\s+)?matrix\w*'), ('suilend', r'suilend\s+main(?:\s+market)?'), ('navi', r'navi\s+main'),
               ('fam:suilend', r'suilend'), ('fam:navi', r'navi')]


def _mkt_hit(text):
    """The first market named in text, the most specific pattern on a tie: (key, its match) or (None, None). chain_market and the
    start choice's buttons (start_choice) read the same words."""
    t = text.lower()
    hits = []
    for i, (key, pat) in enumerate(MKT_PHRASES):
        m = re.search(r'\b(?:%s)\b' % pat, t)
        if m:
            hits.append((m.start(), i, key, m))
    return min(hits)[2:] if hits else (None, None)


def chain_market(text, coin=None):
    """('key', None) for a named market, ('fam:navi', ..) for a protocol, ('best', ..) for 'best/somewhere good', else (None, text_wo)."""
    t = text.lower()
    key, m = _mkt_hit(text)
    if key:
        if coin == 'SUI' and key in ('navi-highyield', 'navi-prime'):
            key = {'navi-highyield': 'navi-sui-yield', 'navi-prime': 'navi-sui-prime'}[key]
        return key, text[:m.start()] + ' ' + text[m.end():]
    if re.search(r'\b(best|highest|somewhere\s+good|good\s+(?:place|market|yield)|top)\b', t):
        return 'best', text
    if re.search(r'\bthere\b', t):
        return 'there', text
    return None, text


def fam_pick(rows, fam):
    """A bare protocol as a LENDING TARGET ("…lend it on navi"): its main market ('navi' = NAVI, 'suilend' = Suilend Main Market)
    when that lists the coin, else its best market that does — the same market the one-step lend card opens (review P-13,
    2026-10-29: chains took the best one, Prime / Ember, so one word meant two markets). rows = lend_rows_for(coin), best first."""
    if PAUSED.paused().get(fam):                     # its main market is paused: said, never swapped for one of its vaults
        return None
    rows = [r for r in rows if r['market'].split('-')[0] == fam]
    return next((r for r in rows if r['market'] == fam), rows[0] if rows else None)


def chain_coins(text):
    """Coins named in a clause (market names already cut out), plus words that look like unsupported coin tickers."""
    found, bad = [], []
    for w in re.findall(r'[A-Za-z][A-Za-z0-9.]*', text):
        w = w.rstrip('.')
        lw = w.lower()
        if lw in ('navi', 'suilend', 'ember', 'prime', 'main', 'matrixdock', 'high', 'yield', 'aftermath', 'sui.', 'apr', 'apy', 'tvl', 'ptb'):
            continue                                 # market / protocol words, not coins
        if lw in INTENT_STOP or lw in VERB_OF or lw in INTENT_FORMS or lw in ('wallet', 'proceeds', 'output', 'rest', 'remaining', 'other',
                                                                           'half', 'liquid', 'sui.', 'go', 'one', 'deposit', 'market', 'friend',
                                                                           'rewards', 'reward', 'coin', 'swap', 'router', 'whatever', 'comes'):
            continue
        k = COIN_NAMES.get(lw) or (ckey(w) if (len(lw) >= 3 or w.isupper()) else None)
        if k:
            if k not in found:
                found.append(k)
        elif w.isupper() and 3 <= len(w) <= 14 and not re.match(r'^0X', w):
            bad.append(w)                            # looks like a ticker Kivy doesn't know (DOGE, NOTAREALCOIN)
    return found, bad


# the words before a share said bare ("withdraw quarter of my usdc"): a verb, a joining word, a hedge — nothing that says an amount or a place
_SHARE_SLOT = re.compile(r"\s*(?:(?:and|then|also|plus|now|just|pls|please)\s+)*(?:[a-z]+\s+)?(?:(?:about|roughly|around|approximately|only|just|like|maybe|exactly)\s+)?", re.I)
# "all … but / minus <share>": the share is what stays out of all ("less than a third" compares, so it is no such word)
_ALL_W = re.compile(r'\b(?:all|everything|whole|entire)\b', re.I)
_BUT_W = re.compile(r"\b(?:but|except(?:\s+for)?|excluding|minus|less(?!\s+than)|save|without|apart\s+from|other\s+than|leaving|leave|keep(?:ing)?)\b", re.I)
_SHARE_END = re.compile(r"(?:(?:a|an|one|two|three|four|five|six|seven|eight|nine|\d)\s+)?(?:half|halves|thirds?|quarters?|fifths?|sixths?|sevenths?|eighths?|ninths?|tenths?)\b", re.I)


def all_but_share(text):
    """"all my usdc minus a third", "the whole thing but a quarter of it": a share said as what stays out of all, in one step — those words,
    or ''. Neither all nor the share is the step's amount: main read the share, and fix 4's "all said before it wins" read all — both
    withdrew and sent the wrong money (review 5, 2026-11-29). The chain reader asks (unread_ask)."""
    t = str(text or '')
    sp = AM.share_span(t)
    a = _ALL_W.search(t, 0, sp[1]) if sp else None
    if not a or not _BUT_W.search(t, a.end(), sp[1]):
        return ''
    e = _SHARE_END.match(t, sp[1])
    start = a.start() - 4 if t[:a.start()].lower().endswith('the ') else a.start()
    return ' '.join(t[start:e.end() if e else sp[1]].split())


def chain_amount(text, coin=None):
    """('units', n) | ('frac', f) | ('rest', None) | ('all', None) | (None, None) — amounts as a user writes them."""
    t = text.lower()
    if re.search(r'\b(the\s+)?(rest|remaining|remainder|leftover|other\s+half|what\'?s\s+left)\b', t):
        return 'rest', AM.first(t)                   # "the remaining 10": what they expect is left
    pct = AM.first_pct(t)                            # the amount reader's reading (round 2, 2026-11-16): "at 5% apy" is a rate, not a share
    if pct is not None:
        return 'frac', pct
    if re.search(r'\bhalf\b', t):
        return 'frac', 0.5
    fr = AM.frac(t)                                  # "1/2", "2/3" (review multi-step scenarios 2026-10-25); "1/10" was read as 1 (QA 2026-11-17, RDR-V20)
    if fr is not None:
        return 'frac', fr
    sw = AM.share_span(t)                            # "a third", "two thirds", "three quarters", "a fifth" (2026-11-17: read, not ask) — only as
    if sw and not (AM.first_dollars(t[:sw[1]]) is not None or _ALL_W.search(t, 0, sw[1]) and not all_but_share(t)   # the step's amount: an amount or
                   or sw[2] and not _SHARE_SLOT.fullmatch(t[:sw[1]])):   # "all" typed before it wins ("withdraw 50 usdc from navi main which is a quarter
        return 'frac', sw[0]                         # of my usdc" withdrew 62.5), and a bare "quarter of my …" is one right after the verb (review 4).
                                                     # "max a quarter" is at most a quarter: the share, as before (review 5: "max" read as all, so
                                                     # ALL was withdrawn and sent); "all … minus a third" is asked first (all_but_share)
    n = AM.first_dollars(t)                          # a count, a date, a reference or an account number is passed over; a $ amount
    if n is not None:                                # stays known as dollars (_chain_parse asks when the step moves another coin)
        return 'units', n
    if re.search(r'\b(all|everything|whole|max)\b', t):
        return 'all', None
    return None, None


def unread_ask(msg):
    """A step of a multi-step request whose amount is a word the readers can't turn into one number ("some", "a bit", "a fifth",
    "three quarters", "2 thirds", "ten") or is repeated ("3 times", "twice", "3 payments of 10"): the question to ask, or None.
    A step with no amount word at all ("send it to bob.sui") still takes the rest; the first step keeps its amount picker for
    "some" / "a bit" (QA 2026-11-17, RDR-V3, V20). A step that says all but a share ("all my usdc minus a third") is asked too (review 5,
    2026-11-29; one-step requests keep their own readers' answers)."""
    ss = AM.share_of_share(msg) or AM.share_of_share(fix_chain_typos(msg))   # (a misspelled one too: "a qaurter of half")
    if ss:                                            # "withdraw a quarter of half my usdc … and send it": the half withdrawn, the quarter dropped —
        return {'text': AM.SHARE_OF_SHARE % ss}       # asked (the read guard asks first; here for a reader that skips it, 2026-11-30)
    cl = [c for c in CHAIN_SPLIT.split(msg) if c and c.strip()]
    def verb(c):                                      # the clause's first action word, as _chain_parse reads it
        hits = [(m.start(), v) for v, pat in CHAIN_VERB for m in [re.search(r'\b(?:%s)\b' % pat, c, re.I)] if m]
        return min(hits)[1] if hits else None
    vi = [i for i, c in enumerate(cl) if verb(c)]
    if len(vi) < 2:
        return None
    ab = next((x for x in map(all_but_share, cl) if x), '')
    if ab:                                            # "withdraw all my usdc minus a third from navi and send it to bob.sui" withdrew and sent ALL
        return {'text': 'How much is "%s"? Say that step\'s amount as a number or a share — e.g. "20 USDC", "20%%" or "half".' % ab}   # (review 5)
    for i in vi:
        if verb(cl[i]) == 'keep':
            continue                                  # "…, leave three quarters in my wallet": what stays is the rest
        body = AM.RCPT_ALL_RE.sub(' ', cl[i])
        rp = AM.repeated(body)
        if rp:
            return {'text': 'One card is one transaction, so a step can\'t run "%s". Say the total for that step in one go — e.g. "send 30 USDC to bob.sui".' % rp}
        w = AM.unread(body, vague=i != vi[0])
        if w and AM.share_word(w) is None and (w[0].isdigit() or chain_amount(body)[0] is None):
            return {'text': 'How much is "%s"? Say that step\'s amount as a number or a share — e.g. "20 USDC", "20%%" or "half".' % w}
    return None


# "use 0.4 usdc from my wallet: 0.1 to 0x…, 0.1 to 0x…, the rest on ember" — items of a list start with an amount and
# say no verb: a recipient makes it a send, a market a lend (2026-10-25)
LIST_ITEM_RE = re.compile(r'^\s*(?:(?:the\s+)?(?:rest|remainder|other\s+half)|half|a\s+(?:third|quarter)|\$?\d+(?:\.\d+)?\s*%?'
                          r'(?:\s+(?:of\s+)?(?:my\s+)?[A-Za-z][A-Za-z0-9]{1,9})?)\s+(?:to|on|in|into|at)\b', re.I)
_CRCPT = AM.RCPT                                   # the one recipient pattern: exactly 64 characters, never the first 64 of more (R3)
# "A, B" between two recipients (the list reader below): the first found with AM.RCPT_ALL, the same matches without re-walking a long
# run of name characters from each of them (2026-12-04)
_CRCPT_LIST_RE = re.compile(r'(?i)(%s)\s*,\s*(?=(?:and\s+)?(?:%s))' % (AM.RCPT_ALL, _CRCPT))


def chain_sends(c):
    """The sends of one clause: [(kind, amt, who, words)] — "send 0.2 usdc to A and 0.1 usdc to B" pairs each recipient with
    the words before it; "0.1 usdc each to A and B" gives every recipient the one amount (2026-10-25)."""
    ms = list(AM.RCPT_ALL_RE.finditer(c))
    if not ms:
        return []
    if len(ms) == 1 or re.search(r'\beach\b', c, re.I):
        body = AM.RCPT_ALL_RE.sub(' ', c)
        kind, amt = chain_amount(body)
        return [(kind, amt, m.group(0), body) for m in ms]
    out, pos = [], 0
    for m in ms:
        seg = c[pos:m.start()]
        kind, amt = chain_amount(seg)
        out.append((kind, amt, m.group(0), seg))
        pos = m.end()
    return out


INPROTO_RE = re.compile(r'\b(?:change|swap|convert|switch|turn|rotate|flip|exchange)\b', re.I)
MKT_EXACT = {'navi': 'navi main', 'suilend': 'suilend main'}
# the "to" before a destination ("move my margin to navi", "move the perps usdc i have to navi"), never a "to" before a money verb, whoever
# says it: "i want to / i'd love to / help me to / we have to / it's time to withdraw … from X" was cut there, so "from X" was never read and
# a lending position was used (reviews 2026-11-27 and 3, 2026-11-28). "i was trying to withdraw …" is the read guard's (G_PAST), first.
_DEST_TO = r'\b(?:to|into|over\s+to)\b(?!\s+(?:withdraw|take|pull|move|shift|send|transfer|lend|deposit|put|swap|convert|get|cash|redeem|remove)\b)'
# a start step "move / shift <coin> to <market>" that names no source (class 3, 2026-12-11): the market is where the money GOES, from the
# wallet, as "lend … on <market>" reads it. It was read as the source: "move my sui to navi and send the rest to bob.sui" withdrew all the
# SUI lent on NAVI and sent it away (safety guard G8 asks instead since b6a9cae860, and asked again when it was said again with "into").
# A WHITELIST of the whole message (_movein_ok), after four review rounds in which every list of words to refuse left new misreadings:
# polite opening words, "move / shift", one amount pattern and the one coin (_MI_AMT), "to / into / onto / over to" one lending market
# with nothing after it but "market / pool / for yield / please", "from my wallet" optional; then at most two later steps, each one of
# _MI_STEP's (send N / the rest to a .sui name or an 0x address, keep the rest, lend N / the rest on one market) or polite words; no rate,
# condition, time, cap, source or place word anywhere. The chat order's message must be one too (movein_top). Everything else keeps the old
# reading (G8 the backstop); a question with this shape is the read guard's (readguard._movein_q: the AI answers).
_MOVE_IN_TO = r'\b(?:to|into|onto|over\s+to)\b(?!\s+(?:withdraw|take|pull|move|shift|send|transfer|lend|deposit|put|swap|convert|get|cash|redeem|remove)\b)'
_MOVE_IN_SRC = re.compile(r"\b(?:from|out\s+of|off|lent|lended|lending|deposit\w*|supplied|staked|positions?|vaults?|savings|earn\w*|withdr\w*|redeem\w*"
                          r"|rewards?|airdrop\w*|profits?|gains?|proceeds|loan\w*|borrow\w*|collateral)\b", re.I)
# a rate, a percent or a condition anywhere in the request keeps the old reading too: "move my usdc to navi at 8% and send the rest to
# bob.sui" lent 8% and sent the rest, "… since it pays 9% …", "… provided the apy is above 4% …", "… once …", "… tomorrow …" (review 2026-12-11)
_MOVE_IN_IFS = re.compile(r"%|\bper\s*cent\b|\bpercent\b|\bap[ry]s?\b|\brates?\b|\bpays?\b|\bpaying\b|\breturns?\b|\binterest\b"
                          r"|\b(?:if|when|whenever|once|unless|provided|providing|as\s+soon\s+as|the\s+second|the\s+moment|since|because|cause|cuz|after|before"
                          r"|until|till|tomorrow|tonight|later|next|every|daily|weekly|monthly|schedul\w*|maybe|perhaps|might|probably"
                          r"|tmrw?|tmrrw|tomoz|2mor+ow|2moro|tonite|soon|eventually|weekend|monday|tuesday|wednesday|thursday|friday|saturday|sunday"
                          r"|end\s+of|eod|eow|eom|o'?clock|noon|midnight|hrs?|hours?|mins?|minutes?|weeks?|months?|years?"
                          r"|yesterday|ago|already|earlier|previously|did|done|last\s+(?:week|month|night|time|year)"
                          r"|legit|scam\w*|safe(?:ly)?|risk\w*|worth|recommend\w*|suggest\w*|advis\w*|told|tells?|said|says|asked|asks|wants?\s+me"
                          r"|hypothetic\w*|imagine|suppose|pretend|simulat\w*|let'?s\s+say|say\s+i|what\s+happens|scenario|stak\w*|unstak\w*)\b|\d\s*(?:am|pm)\b", re.I)
# a question, a joke or a cancel, a cap, a rough amount, a date anywhere: the old reading as well (review round 2, 2026-12-11: "…? ", "… jk",
# "…, at most 20" (G6 asks the "lend" twin), "around 5", "on dec 25", "… at 5", "assuming gas is cheap")
_MOVE_IN_NOT = re.compile(r"\?|\b(?:how|why|which|who|whom|whether|jk|j/k|kidding|joking|lol|lmao|haha|wait|hold\s+on|not\s+yet|ignore|nvm|never\s*mind"
                          r"|cancel\w*|example|e\.g|test\w*|dnt|dont|don'?t|do\s+not|won'?t|wouldn'?t|shouldn'?t|can'?t|cannot|at\s+most|up\s+to|upto"
                          r"|no\s+more\s+than|not\s+more\s+than|max\w*|min(?:imum)?|at\s+least|cap|capped|limit\w*|less\s+than|more\s+than|below|above"
                          r"|approx\w*|roughly|around|about|assum\w*|payday|pay\s*day|in\s+a\s+bit|jan(?:uary)?|feb(?:ruary)?|march|april|june|july"
                          r"|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|\d+(?:st|nd|rd|th)|(?:at|on|by)\s+(?:the\s+)?\$?\d)\b"
                          r"|\bwhat\b(?!(?:'s|\s+is)\s+left)", re.I)
# the opening before the verb: polite words only ("please", "can you", "i want to"): never a number, a coin, a place or a reason ("task 1 move
# 10 usdc …" lent 1, "i need 2 move 100 usdc …" lent 2, "sui is pumping so move my usdc …") (review round 2)
_MOVE_IN_LEAD = tuple(tuple(x.split()) for x in (
    'please', 'pls', 'plz', 'kindly', 'ok', 'okay', 'now', 'just', 'hey', 'kivy', 'can you', 'can u', 'could you', 'could u', 'would you',
    'would u', 'will you', 'will u', 'i want to', 'i wanna', "i'd like to", 'id like to', 'i would like to', 'i need to', 'help me', "let's",
    'lets', 'go ahead and'))
# a question about the move ("can i / should i / how do i move my usdc to navi and …?"): read as its "lend" twin, a question (handed on)
_MOVE_IN_QLEAD = tuple(tuple(x.split()) for x in (
    'please', 'pls', 'ok', 'okay', 'so', 'hey', 'kivy', 'can i', 'could i', 'should i', 'shall i', 'may i', 'would it be ok to',
    'would it be okay to', 'would it be wise to', 'would it be smart to', 'is it ok to', 'is it okay to', 'is it safe to', 'is it wise to',
    'is it smart to', 'is it possible to', 'how do i', 'how can i', 'how would i', 'how should i', 'do you think i should', 'u reckon i',
    'you reckon i', 'what if i', 'i wonder if i should', 'can you', 'could you'))


def _lead_ok(t, phrases):
    """t is made only of the phrases, one after another (read word by word: linear, never a regex's backtracking)."""
    w = re.findall(r"[^\s,.;:!]+", t.lower())
    if len(w) > 12:                                   # (no opening is longer)
        return False
    ok = [True] + [False] * len(w)
    for i in range(len(w)):
        if ok[i]:
            for ph in phrases:
                if tuple(w[i:i + len(ph)]) == ph:
                    ok[i + len(ph)] = True
    return ok[len(w)]
# the amount and coin, as ONE pattern: a number (above 0), a dollar amount, all, or a share, then the one coin; nothing else ("binance usdc",
# "alice's 50 usdc", "5 accrued usdc", "less than 10 usdc", "the rest of my usdc", "three of my 10 usdc", "half of 10 usdc": the old reading)
_MI_N = r"\$?\d[\d,]*(?:\.\d+)?k?"
_MI_AMT_WORDS = set("exactly just only dollars bucks usd worth of all everything my the our entire whole total half a one third two thirds quarter three "
                    "quarters fourth fifth tenth".split())
_MI_AMT = re.compile(r"(?:(?:exactly|just|only) )?(?:N (?:(?:dollars|bucks|usd) )?(?:(?:worth )?of )?|(?:all |all of |everything of )?(?:(?:my|the|our) )?"
                     r"(?:(?:entire|whole|total) )?|(?:(?:a |one )?half|a third|one third|two thirds|a quarter|one quarter|three quarters|a fourth|a fifth"
                     r"|a tenth) (?:of )?(?:(?:my|the|our) )?)C ")
# a later step, as ONE pattern each (round 4: every other wording was the old reading's): send / give / transfer / pay a number or the rest
# to a .sui name or an 0x address, keep the rest, lend a number or the rest on one market. "put 5 in my wallet", "use 0.2 for gas", "everything
# bar 5", "1/3 of the rest", "… tommorow", "… wen gas drops" match none of them
_MI_R = r"(?:[a-z]+(?:-[a-z]+)*(?:\.[a-z]+(?:-[a-z]+)*)*\.sui|0x[0-9a-f]{64})"
_MI_R_BAD = set("half halves rest remainder left leftover leftovers all everything other quarter quarters third thirds fourth fifth tenth max min most "
                "part some none zero nothing one two three four five six seven eight nine ten hundred thousand million k m each every".split())
_MI_WORDS = set("send give transfer pay to keep in my the wallet lend deposit supply on into at rest remainder whats what's left everything else all "
                "of it other half and then please pls thanks".split())
_MI_REST = r"(?:the rest|the remainder|what'?s left|everything else|all the rest|the rest of it|the other half)"
_MI_STEP = re.compile(r"(?:(?:and|then) )*(?:(?:send|give|transfer|pay) (?:N|%s) (?:C )?to R |keep %s (?:in (?:my|the) wallet )?"
                      r"|(?:lend|deposit|supply) (?:N|%s) (?:C )?(?:on|in|into|at|to) (?:the )?M )(?:(?:please|pls|thanks) )?" % (_MI_REST, _MI_REST, _MI_REST))
# after the market: nothing but the end of the step ("market", "for yield", "please"): never a number, a time, a person or a word Kivy does
# not read as a market ("in 2 hrs", "at 9", "for alice", "and back", "navi hy", a typo like "navi primee": the old reading or the typo reader's)
_MOVE_IN_END = re.compile(r"(?:(?:lending )?(?:market|pool|protocol|account) )?(?:for (?:the )?yield )?(?:(?:please|pls|plz|now|asap|right now|thanks|thx|ty"
                          r"|today) )?", re.I)
# "from my wallet" (the answer the where-from question invites) is the wallet said: read, never asked again (review round 2)
_MOVE_IN_WALLET = re.compile(r"\b(?:from|out\s+of|using|with|via)\s+(?:my|the|your)\s+wallet\b", re.I)
# a place or a state said anywhere ("…, it's on scallop", "… (scallop)", "… held at okx", "my binance"), what stays behind ("leaving 5",
# "except 10"): the old reading (round 3, 2026-12-11: the card took it from the wallet and sent the wallet's rest)
_MOVE_IN_ELSE = re.compile(r"[()\[\]]|\b(?:it'?s|its|is|are|was|were|be|been|held|holding|hold|holds|parked|sitting|sits?|stored|storing|currently|still"
                           r"|located|lives?|living|account|exchange|cex|dex|app|binance|coinbase|okx|bybit|kraken|kucoin|bitget|mexc|gate|htx|huobi"
                           r"|upbit|bitkub|bithumb|scallop|bluefin|alphafi|kai|cetus|turbos|bucket|haedal|volo|deepbook|momentum|typus|springsui"
                           r"|ledger|slush|phantom|nightly|suiet|surf|leav\w*|left\s+over|except\w*|excluding|minus|but|besides|other\s+than"
                           r"|apart\s+from|reserv\w*|spare|keeping)\b", re.I)
_MOVE_IN_POLITE = re.compile(r"(?:(?:please|pls|plz|thanks|thank you|thx|ty|cheers|asap|now|ok|okay|kivy) )*", re.I)
MOVEIN_EACH = 'Say the whole request in one line, with an amount for each step.'
_MOVEIN_SEEN = threading.local()                      # set when a reading went through _move_in: typo_chain passes its texts (below)


def _words(t):
    """The words of t joined by single spaces, each followed by one: "please,  can you " -> "please can you " (patterns on it stay linear)."""
    return ''.join(w + ' ' for w in re.findall(r"[^\s,.;:!]+", t)).lower()


def _mi_num(t):
    """t is a typed amount above 0 ("10", "$20", "1,000", "0.5", "1k")."""
    if not re.fullmatch(_MI_N, t):
        return False
    try:
        return float(re.sub(r'[$,k]', '', t)) > 0
    except ValueError:
        return False


def _move_in(c, ask=False):
    """(market key, coin, the clause without "from my wallet", wallet said, a half said) a start clause's "move / shift <one coin> to
    <market>" puts money into, when it names no source but the wallet; else None. ask: the opening may be a question's ("can i …")."""
    if len(c) > 200:                                  # (no such step is longer)
        return None
    w = _MOVE_IN_WALLET.search(c)
    if w:
        c = (c[:w.start()].rstrip(' ,') + ' ' + c[w.end():].lstrip()).strip()
    mv = re.search(r'\b(?:move|shift)\b', c, re.I)
    if not mv or not _lead_ok(c[:mv.start()], _MOVE_IN_QLEAD if ask else _MOVE_IN_LEAD):
        return None
    parts = re.split(_MOVE_IN_TO, c[mv.end():], maxsplit=1, flags=re.I)
    if len(parts) != 2 or _MOVE_IN_SRC.search(c):
        return None
    before, after = parts
    coins, bad = chain_coins(before)
    if bad or len(coins) != 1:
        return None
    toks = []
    for t in re.findall(r"\S+", before):
        t = t.strip(",;:!").rstrip('.')
        tl = t.lower()
        if not t:
            continue
        if _mi_num(tl):
            toks.append('N')
        elif tl in _MI_AMT_WORDS:
            toks.append(tl)
        elif (COIN_NAMES.get(tl) or (ckey(t) if (len(t) >= 3 or t.isupper()) else None)) == coins[0]:
            toks.append('C')
        else:
            return None
        if len(toks) > 8:
            return None
    amt = ' '.join(toks) + ' '
    if not _MI_AMT.fullmatch(amt):
        return None
    key, rest = chain_market(after, coins[0])
    hit = _mkt_hit(after)[1]                          # the market right after the "to" ("… meant to be on navi to suilend": not "to be"), and only one
    if key in (None, 'best', 'there') or not hit or not re.fullmatch(r'\s*(?:(?:the|my|our)\s+)?', after[:hit.start()], re.I) \
            or not _MOVE_IN_END.fullmatch(_words(after[hit.end():])) or CHAIN_PERPS.search(after):
        return None
    return key, coins[0], c, bool(w), bool(re.match(r'(?:(?:exactly|just|only) )?(?:a |one )?half ', amt))


def _movein_step(x, coin, half):
    """A later step of the move-in reading is one of _MI_STEP's (its coin the move's), or only polite words ("thanks")."""
    if _MOVE_IN_POLITE.fullmatch(_words(x)):
        return True
    x = x.strip().lower().rstrip('.!')
    if 'other half' in x and not half:                # "move a quarter … send the other half": the rest is not a half (round 4)
        return False
    if re.match(r'(?:(?:and|then) )*(?:lend|deposit|supply)\b', x):
        key, hit = chain_market(x, coin)[0], _mkt_hit(x)[1]
        if key in (None, 'best', 'there') or not hit or CHAIN_PERPS.search(x) or not _MOVE_IN_END.fullmatch(_words(x[hit.end():])):
            return False
        x = x[:hit.start()] + ' M'
    out = []
    for t in x.split():
        t = t.strip(",;:!").rstrip('.')
        if not t:
            continue
        if t == 'M':
            out.append('M')
        elif re.fullmatch(_MI_R, t):
            if any(w in _MI_R_BAD or COIN_NAMES.get(w) or (len(w) >= 3 and ckey(w)) for w in re.split(r'[.-]', t[:-4]) if not t.startswith('0x')):
                return False                          # (the amount readers read a word of the name: "half.sui", "usdc.sui")
            out.append('R')
        elif _mi_num(t):
            out.append('N')
        elif t in _MI_WORDS:
            out.append(t)
        elif (COIN_NAMES.get(t) or (ckey(t) if len(t) >= 3 else None)) == coin:
            out.append('C')
        else:
            return False
        if len(out) > 12:
            return False
    return bool(_MI_STEP.fullmatch(' '.join(out) + ' '))


def _movein_ok(t):
    """The whole message is the move-in reading's: "move / shift <amount> <coin> to <market>" (_move_in) and at most two later steps of
    _MI_STEP's, with none of the words that keep the old reading anywhere (a source, a rate, a condition, a time, a cap, a place …)."""
    t = re.sub(r'(?<=[A-Za-z0-9%)])\.\s+(?=[A-Za-z])', ', ', str(t or ''))
    if len(t) > 300:
        return False
    cl = [c.strip() for c in CHAIN_SPLIT.split(t) if c and c.strip()]
    mi = _move_in(cl[0]) if 1 <= len(cl) <= 3 else None
    if not mi or _MOVE_IN_IFS.search(t) or _MOVE_IN_NOT.search(t) or _MOVE_IN_SRC.search(_MOVE_IN_WALLET.sub(' ', t)) or _MOVE_IN_ELSE.search(t):
        return False
    # a word the typo fixer changes is none of the whitelist's ("move 1 ether …" was ETH here, and its button's tap read "move 1 the …")
    if len(cl) > 2 and 'other half' in t.lower():
        return False
    return all(_movein_step(x, mi[1], mi[4]) for x in cl[1:]) and fix_chain_typos(t) == t


def movein_top(msg, typed=None):
    """The chat order's message (code_answer, after tidying) and as typed: a reading of other words below it (a rewrite: "i have 100 usdc in
    my wallet, move 50 …" read as "move 50 …"; the start choice's buttons) takes the move-in reading only when these are the move-in reading's
    too. As typed: tidying cuts a cap ("move up to 10 usdc …") or a step ("… and withdraw it") the whitelist must see."""
    if getattr(_MOVEIN_SEEN, 'hold', 0):              # a part of the message read through the chat order again (ordersteps: "… then long sui
        return                                        # $10. the usdc is on scallop"): the whole message stays the one checked (round 7)
    _MOVEIN_SEEN.top, _MOVEIN_SEEN.raw = msg, typed



_MOVEIN_ASKED = re.compile(r'(?:^|\. )Where does the (\S+) come from: your wallet\b|(?:^|\. )Your wallet holds no (\S+)\. It sits on '
                           r'|^Say the whole request in one line, with where the (\S+) comes from\.')
_MOVEIN_PLACE = set("from out of use using via into in on at the my it its it's is one market wallet please pls plz both either neither main mine yes "
                    "no ok okay thanks thank you thx ty cheers asap now sir bro mate coins coin money funds all".split())
_MOVEIN_INFO = set("rates rate apy apr yield yields rewards reward show balance balances price prices chart history harvest info details tvl risk "
                   "risks safe safer safest better best compare vs versus".split())
_MOVEIN_REPLY_VERB = re.compile(r"\b(?:mov|shift|send|sent|lend|lent|deposit|withdr|swap|transfer|put|add|stick|top|suppl|pay|paid|giv|gave|keep|kept|leav|tak|took|pull"
                                r"|park|stak|convert|exchang|redeem|unlend|clos|open|long|short|buy|bought|sell|sold|bridg|wrap|claim)\w*", re.I)


def movein_followup(msg, history):
    """A short reply to the move-in reading's "Where does the USDC come from: your wallet or Suilend Main? …" (or "… It sits on X: say where
    it comes from …") that names a place ("Suilend Main", "from navi", "my wallet", "both"): the whole request again, in one line. Read alone,
    a bare market name is a lend card INTO that market (server.py's market-name card), the opposite of "it comes from there" (review 2026-12-11).
    Any other reply is answered as after any other turn."""
    if not history or len(msg) > 160 or QUESTION_RE.search(msg) or _MOVEIN_REPLY_VERB.search(msg) or re.search(_MI_R, msg.lower()):
        return None
    mk, rest = chain_market(msg)                      # a place, with any filler: "Suilend Main", "from my wallet", "main", "both", "no, navi",
    if mk is None:                                    # "suilend main thanks", "navi 🙏", "Suilend Main?", "eh navi prime"; misspelt too ("nvai",
        fx = fix_chain_typos(msg)                     # "suilnd": the typo reader made it the market-name lend card, round 7)
        if fx != msg:
            msg, (mk, rest) = fx, chain_market(fx)
    toks = re.findall(r"[a-z][a-z0-9']*", (rest if mk else msg).lower())
    if (mk is None and not {'wallet', 'both', 'mine', 'either', 'neither', 'main'} & set(toks)) or len(toks) > 7 or _MOVEIN_INFO & set(toks):
        return None
    last = next((str(h.get('text') or h.get('content') or '') for h in reversed(history)
                 if isinstance(h, dict) and h.get('role') in ('model', 'assistant', 'kivy')), '')
    m = _MOVEIN_ASKED.search(last)
    return {'text': 'Say the whole request in one line, with where the %s comes from.' % (m.group(1) or m.group(2) or m.group(3))} if m else None

# a source said other ways (reviews 2 and 3, 2026-11-28): "the usdc i withdrew / received", "earlier today i withdrew my usdc from suilend,
# …" is in the wallet already, whatever market it names (_held); "… except 10", "… but keep 10%", "…, leave 25 there", "keep 10 in perps"
# is what stays where the money is, never the amount and never a step (_kept); a place Kivy doesn't know ("from my exchange", "from af"
# where perpslend.af left it as typed: a report, profit, a name) is said, never a lending position in its place
_HELD = re.compile(r"\b(?:i|we|you)(?:'ve|'d|\s+have|\s+had)?\s+(?:(?:just|already|also|then|recently|finally|actually|previously|earlier|\w+ly)\s+){0,2}"
                   r"(?:withdrew|withdrawn|took\s+out|pulled(?:\s+out)?|received|got(?:\s+back)?)\b"   # ("i finally withdrew …": review 3)
                   r"|\b(?:withdrew|withdrawn)\b|\b(?:is|are|was|were|been|'s)\s+(?:already\s+|just\s+|all\s+|now\s+)?(?:taken|pulled)\s+out\b", re.I)
# (the start step's own verb in the past: "already withdrew from perps, lend …", "my margin is withdrawn, …", "5 usdc withdrawn, lend it …";
#  a step that opens with "withdrew …" is the order, said back by the typo fixer: fix_chain_typos)
_NOW_V = re.compile(r'\b(?:withdraw|take|pull|move|shift|redeem|remove|get|cash|unlend|use|grab)\b', re.I)
_KEEP_N = re.compile(r"\b(?:but\s+(?:keep|leave)|except(?:\s+for)?|excluding|leaving|keeping|minus|apart\s+from|other\s+than|(?:all|everything)\s+but)\s+"
                     r"(?:only\s+|just\s+|about\s+)?\$?(\d+(?:\.\d+)?)(?!\d|\.\d)\s*(%|percent\b)?(?!\s*(?:positions?|orders?|trades?|accounts?|longs?|shorts?|open|x)\b)"
                     r"\s*([a-z]+)?", re.I)
_STAY = re.compile(r"^\s*(?:(?:and|but|then|just|please|pls)\s+)*(?:leave|keep|leaving|keeping)\s+(?:only\s+|just\s+|about\s+)?\$?(\d+(?:\.\d+)?)(?!\d|\.\d)\s*(%|percent\b)?"
                   r"\s*(?:([a-z]+)\s+)??(?:there|lent|deposited|in\s+place|where\s+it\s+is|behind|(?:in|on|at)\s+(?:the\s+|my\s+)?(?:perps?|aftermath|margin|navi|suilend"
                   r"|ember|prime|matrixdock|market|account|position|lending))\b", re.I)
# a wallet top-up, read by ONE pattern both where its step is skipped and where its amount is read ("add another 5 usdc from my wallet"
# was lent on the best market AND added; "top it up with 5 usdc from my wallet" was skipped and never added: review 3)
_TOPUP = (r"\b(add(?:ing)?|top(?:ping)?\s+(?:it\s+|that\s+|this\s+|them\s+)?up(?:\s+with)?)\s+((?:another\s+|an?\s+extra\s+|extra\s+|an?\s+additional\s+|additional\s+)?"
          r"(?:\$?\d+(?:\.\d+)?\s*)?(?:more\s+)?(?:[a-z]+\s+)?(?:more\s+)?)(?:from|out\s+of)\s+(?:my\s+|the\s+)?wall?et\b")
_TOPUP_RE = re.compile(_TOPUP, re.I)
_TOPUP_CL = re.compile(r"^\s*(?:and\s+)?(?:also\s+)?%s[\s.!]*$" % _TOPUP, re.I)
# a money verb said after "to" is the order only after an ask: "i want / i'd love / we have / it's time / help me / you need to …" (read whole:
# review 3). Any other lead talks about a move — "he told me to …", "i managed to …", "approvals needed to …", "the button to … is gone", "how
# much gas to …", "steps to …", "i forgot to …" — and is no order (read whole, they built the move; before, the cut at "to" hid them)
_ASK_LEAD = re.compile(r"^\s*(?:(?:please|pls|kivy|hey|hi|hello|ok|okay|alright|yes|yeah|now|just|and|then|first|also|but)\s*,?\s+)*(?:(?:i|we)(?:'d|\s+would"
                       r"|\s+really|\s+just|\s+also|\s+still|\s+actually|\s+now|\s+truly){0,3}\s+(?:want|wanna|need|like|love|wish|have|got|gotta)|want|need|have|got"
                       r"|(?:i|we)'?ve\s+got|(?:i|we)(?:'m|\s+am|'re|\s+are)\s+(?:going|gonna)|(?:you|kivy)\s+(?:need|have|must)|(?:please\s+)?help\s+(?:me|us)"
                       r"|(?:it'?s\s+|it\s+is\s+)?(?:high\s+)?time|(?:please\s+)?proceed|use\b[^,;!?]{0,80}?)(?:\s+you)?\s+to\s*$", re.I)
_AT_RATE = re.compile(r'\bat\s+(?:an?\s+)?(?:rate\s+of\s+)?\d+(?:\.\d+)?\s*(?:%|percent\b)', re.I)   # "lend it on navi at 9%": a rate, never a share
_RATE_TEXT = ('Lending has no fixed term and no rate you can set: Kivy lends now at the market\'s current rate, and you can withdraw any time. '
              'Say it without the rate to lend now, or ask "best rate for USDC" to compare.')
_SRC_WORDS = set('lending lent lended savings saving deposits deposit deposited positions position markets market earn earning earnings yield yields '
                 'supply supplied it that this them those these there here both each every everywhere all everything what where wherever which '
                 'whichever either one ones any some a an protocols protocol places place best highest top lowest worst usual same kivy'.split())


def _src_place(t, names=(), own=()):
    """The place a step's words name after "from" / "out of", when Kivy reads it nowhere else: 'wallet' (also this wallet's own name, with or
    without "wallet": "from slush", "from my okx wallet"), 'other:<name>' (another connected account), the word itself (a place Kivy doesn't
    know), or None (a lending word, a coin, "it", a .sui name, … — read as before). A wallet top-up ("plus 5 from my wallet") is not the
    source. names: the connected accounts' names; own: this wallet's."""
    t = re.split(r'\b(?:plus|including|incl\.?|together\s+with|along\s+with|as\s+well\s+as|and\s+also)\b', t or '', maxsplit=1, flags=re.I)[0]
    m = re.search(r"\b(?:from|out\s+of|outta)\s+(?:of\s+)?(?:my\s+|the\s+|our\s+)?([a-z][\w.@'-]*)(?:\s+([a-z]+))?", t, re.I)
    if not m:
        return None
    w, nxt = m.group(1).lower().rstrip('.'), (m.group(2) or '').lower()
    if w == 'after' and nxt == 'math':
        return 'after math'
    if w == 'main' and not re.match(r'account$|acct$|wall?ets?$', nxt):
        return None                                   # "outta main": the main market of the coin's protocol, read as before
    if re.match(r'wall?ets?$', w) or (w in own and not re.match(r'exchanges?$|cex$', nxt)) \
            or ((ckey(w) or COIN_NAMES.get(w)) and re.match(r'wall?ets?$', nxt)):   # "from my sui wallet"
        return 'wallet'
    if w in names and w not in own:                   # another connected account: Kivy works in the connected one only
        return 'other:' + w
    if w.endswith('.sui') or w.startswith('@') or w in _SRC_WORDS or ckey(w) or lend_token(w) or COIN_NAMES.get(w) \
            or chain_market(w)[0] or CHAIN_PERPS.search(w):
        return None
    return m.group(1).rstrip('.')


def _held(c):
    """The words of a step that say its coins were taken out or received already (_HELD), or None. Its own verb said first with its place
    keeps it a step: "withdraw the 5 usdc from perps that i received yesterday", "withdraw the 5 usdc i got from bob from perps" are still
    in perps (review 3, 2026-11-28); "take the usdc i withdrew from navi" is not. "what i('ve) got / received IN perps" is where they are now."""
    h = _HELD.search(c or '')
    if h and _NOW_V.search(c[:h.start()]) and (re.search(r'\b(?:from|out\s+of|off)\b', c[:h.start()], re.I)
                                               or len(re.findall(r'\b(?:from|out\s+of)\b', c[h.end():], re.I)) >= 2):
        return None
    if h and re.match(r"\s+(?:in|on|at|inside)\s+(?:my\s+|the\s+|our\s+)?(?:aftermath\s+)?(?:perps?|perpetuals?|margin|aftermath|futures|navi|suilend|ember"
                      r"|matrixdock|prime|lending)\b", c[h.end():], re.I):
        return None
    return h


def _kept(msg, clauses, coin, have):
    """What a request says stays where the money is ("… except 10", "… but keep 10%", "…, leave 25 there", "keep 10 in perps"), in coins
    of have, or None (none said; a kept amount of another coin, or one kept for gas: "but keep 0.1 sui for gas")."""
    m = next((x for x in (_STAY.match(c) for c in clauses) if x), None) or _KEEP_N.search(msg or '')
    if not m or re.match(r'\s*(?:[a-z]+\s+)?for\s+(?:gas|fees?)\b', m.string[m.end(1):], re.I):
        return None
    if m.group(2):                                    # "keep 10%": that share of what is there
        return float(have) * min(float(m.group(1)), 100) / 100
    c = m.group(3) and (ckey(m.group(3)) or COIN_NAMES.get(m.group(3).lower()))
    return None if c and str(c).lower() != str(coin).lower() else float(m.group(1))


def _keep_text(have, n, coin, where, verb='withdraw', to=''):
    """"All but N" asked as the one amount to take: "withdraw 290 USDC from navi main" (or "move 290 USDC from perps to navi") leaves 10."""
    if n >= have - 1e-9:
        return 'You have %s %s on %s, so nothing is left to %s after keeping %s there.' % (dec(have), disp(coin), where, verb, dec(n))
    return 'Say the amount to %s as one number — e.g. "%s %s %s from %s%s" leaves %s there.' % (verb, verb, dec(have - n), disp(coin), where,
                                                                                            ' to ' + to if to else '', dec(n))


def inproto(msg, address):
    """"change vsui to hasui in navi": a LENT coin swapped into another and lent back on the same market, as one chain
    (2026-10-21). The rewritten chain message, a 'which one?' reply, or None when it isn't that."""
    verb = INPROTO_RE.search(msg)
    if not address or QUESTION_RE.search(msg) or re.search(r'\b(?:withdraw|deposit|lend|park|put|send|pull|move|take\s+out|then)\b', msg, re.I) \
            or re.search(r'\b(?:%s)\b' % dict(CHAIN_VERB)['withdraw'], msg, re.I) or re.search(r'\bout\s+of\b|\bboth\b|\beverywhere\b', msg, re.I):
        return None                                  # a question, or already spelled out as steps ("take all my usdc out of…"): the chain reader has it
    mk, rest = chain_market(msg)
    if mk in ('best', 'there') or not (verb or (mk and re.search(r'\b(?:to|into|for)\b', rest, re.I))):
        return None                                  # "half my navi main sui to usdc" needs no verb
    if CHAIN_PERPS.search(msg) or AM.RCPT_ALL_RE.search(msg):
        return None                                  # perps margin or a recipient is involved: the chain reader's job ("free up my margin…", 2026-10-23; sends 2026-10-25)
    if CHAIN_REFUSE.search(msg) or BORROW_RE.search(msg):
        return {'text': 'Kivy never borrows, loops or uses leverage on lending. I can swap the lent coin into another and lend it back on '
                        'the same market — without the leverage part.'} if mk else None
    coins = []
    for w in re.findall(r'[A-Za-z][A-Za-z0-9]*', rest):
        c = ckey(w) if w.lower() not in ('it', 'my', 'me', 'to', 'in', 'on', 'of', 'all', 'half', 'max') else None
        if c and c not in coins:
            coins.append(c)
    if len(coins) != 2:
        return None
    x, y = coins
    if not mk and float((all_balances(address) or {}).get(x) or 0) > 0:
        return None                                  # no market named and the wallet has it: a normal wallet swap
    rows = [r for r in lend_positions_rows(address) if r['coin'].lower() == x.lower()
            and (not mk or r['id'] == mk or (mk.startswith('fam:') and r['id'].split('-')[0] == mk[4:]))]
    if not rows:                                     # not lent there: say so when a market was named, else the wallet cards handle it
        return {'text': 'You have no %s lent on %s through Kivy.%s' % (disp(x), LEND_MKTS.get(mk, mk.replace('fam:', '').title()
                                                                                       .replace('Navi', 'NAVI')), lent_hint(address, x, lead=': '))} if mk else None
    amt = AM.first_or_word(rest) or 'all'            # the amount reader's reading (round 2): never a count, a date, an account number
    ys = lend_rows_for(y)                            # markets that take the new coin, best rate first
    def dest(r):
        """Lend it back on the same market — or, when that market doesn't list the new coin, the best one of the same protocol
        ("swap my usdc in suilend to deep in suilend": Ember has no DEEP, Suilend Main does — 2026-10-24)."""
        if any(z['market'] == r['id'] for z in ys):
            return r['id']
        if mk and not mk.startswith('fam:'):         # a market named exactly ("in ember"): never swap it for another quietly
            return None
        fam = mk[4:] if mk else r['id'].split('-')[0]
        return next((z['market'] for z in ys if z['market'].split('-')[0] == fam), None)
    line = lambda r: 'withdraw %s %s from %s, swap it to %s, then deposit into %s' % (amt, x, MKT_EXACT.get(r['id'], r['name']), y,
                                                                                     MKT_EXACT.get(dest(r), LEND_MKTS.get(dest(r), dest(r))))
    if mk and rows and len(rows) == 1 and not dest(rows[0]):   # no market of that protocol takes it: say where it can go
        r0 = rows[0]
        opts = [{'label': 'Swap to %s, lend it on %s' % (disp(y), LEND_MKTS.get(z['market'], z['name'])), 'sub': '%.2f%% a year' % float(z.get('total_apr') or 0),
                 'ask': 'withdraw %s %s from %s, swap it to %s, then deposit into %s' % (amt, x, MKT_EXACT.get(r0['id'], r0['name']), y, MKT_EXACT.get(z['market'], LEND_MKTS.get(z['market'], z['market'])))}
                for z in ys[:2]]
        opts.append({'label': 'Withdraw to my wallet as %s' % disp(y), 'sub': 'from %s' % r0['name'],
                     'ask': 'withdraw %s %s from %s, swap it to %s, then keep it in my wallet' % (amt, x, MKT_EXACT.get(r0['id'], r0['name']), y)})
        return {'text': ('No %s market lists %s.' % (mk[4:].title().replace('Navi', 'NAVI'), disp(y)) if mk.startswith('fam:') else
                         '%s doesn\'t list %s.' % (r0['name'], disp(y))) + ' Where should it go?',
                'widget': {'type': 'choose', 'options': opts}}
    if not mk:                                       # no market named and none in the wallet: keep it lent, or take it out? (ask)
        opts = [{'label': 'Swap to %s, keep it lent on %s' % (disp(y), r['name']), 'sub': '%s %s lent' % (dec(r['lent']), disp(x)), 'ask': line(r)}
                for r in rows]
        opts += [{'label': 'Withdraw to my wallet as %s' % disp(y), 'sub': 'from %s' % r['name'],
                  'ask': 'withdraw %s %s from %s, swap it to %s, then keep it in my wallet' % (amt, x, MKT_EXACT.get(r['id'], r['name']), y)} for r in rows]
        return {'text': 'Your %s is lent, not in your wallet. What should I do?' % disp(x), 'widget': {'type': 'choose', 'options': opts}}
    if len(rows) > 1:
        return {'text': 'You have %s lent on %d %s markets. Which one should I switch to %s?' % (disp(x), len(rows), mk.replace('fam:', '').title()
                                                                                               if mk and mk.startswith('fam:') else 'lending', disp(y)),
                'widget': {'type': 'choose', 'options': [{'label': '%s on %s' % (disp(x), r['name']), 'sub': '%s lent' % dec(r['lent']), 'ask': line(r)}
                                                         for r in rows]}}
    return line(rows[0])


CHAIN_VOCAB = ['split', 'divide', 'spread', 'half', 'halves', 'evenly', 'equally', 'between', 'across', 'withdraw', 'swap', 'convert', 'lend',
               'deposit', 'supply', 'stake', 'park', 'then', 'into', 'from', 'rest', 'remaining', 'those', 'these', 'them', 'that', 'best', 'market',
               'markets', 'yield', 'suilend', 'navi', 'ember', 'matrixdock', 'prime', 'main', 'high', 'vault', 'wallet', 'send', 'keep', 'perps',
               'margin', 'aftermath', 'each', 'with', 'also', 'plus', 'lent', 'every', 'everything', 'all', 'and', 'the', 'my', 'it', 'to', 'on', 'in',
               'move']   # "mvoe 0.1 usdc from navi to bob.sui" went to the AI unread: a typo of the move verb reads as "move" (2026-11-29)
# a share word misspelled read as no amount, so ALL of it: "withdraw a thrid of my usdc from navi and send it to bob.sui" sent all 300 (the send
# reader gaps, 2026-11-30, A1) — read as the share, said back ("Read as: …"), like "hlaf"
CHAIN_VOCAB += ['third', 'thirds', 'quarter', 'quarters', 'fifth', 'fifths', 'tenth', 'tenths']
_SHARE_VOCAB = ('third', 'thirds', 'quarter', 'quarters', 'fifth', 'fifths', 'tenth', 'tenths')


# where a step's verb goes: the start, or right after a joining word ("… and ledn the rest", "…, then ledn it on navi"); read on the last
# few characters before the word only
_VERB_SLOT = re.compile(r"(?:[,;:&+]|\b(?:and|then|also|plus|n)\b)\s{0,3}(?:then\s{1,3})?(?:(?:please|pls|just|also)\s{1,3})?$"
                        r"|^\s{0,3}(?:(?:please|pls|plz|kindly|just|can\s{1,3}you|could\s{1,3}you)\s{1,3}){0,2}$", re.I)
_MKT_VOCAB = ('navi', 'suilend', 'ember', 'matrixdock')


def _typo_of(w, mk):
    """w is a typo of the market mk ("nvai", "sulend", "emebr"): its first letter kept, or its own letters in another order. A word one
    letter off with another first letter is a name ("from ravi with love", "via ravi"): read as navi, it offered "Withdraw from navi" first
    (E1, 2026-11-30). lentsend reads a source said in a remark the same way (a typo in the send's own clause is still the market there)."""
    return w[:1] == mk[:1] or sorted(w) == sorted(mk)


REAL_WORD_TYPOS = {'spilt': 'split', 'spit': 'split', 'slit': 'split', 'swp': 'swap', 'kep': 'keep', 'lnd': 'lend',   # (3 letters: never fuzzy-read; "… and kep the
                   # rest" lent ALL, its keep dropped; "… and lnd the rest" was a step no reader read — C4, 2026-11-30)
                   'dsut': 'dust', 'duts': 'dust', 'dustt': 'dust', 'swep': 'sweep', 'sweeep': 'sweep', 'sweap': 'sweep', 'swepp': 'sweep'}   # dust/sweep misspellings, listed: a fuzzy match turned 'just' into 'dust'   # real words that are typos in a money request


def fix_chain_typos(msg):
    """Near-misses of the words a multi-step request uses ("splt hlaf hlaf into suilnd and nvai", "sulend", "usdcc", "ssiu"),
    corrected — chain wording, market names and coin names only, never other words (2026-10-24, ripple of the split fix)."""
    try:
        coin_names = {c.lower(): c for c in COINS()}
        coin_names.update({{'USDSUI': 'USDsui'}.get(r['token'], r['token']).lower(): {'USDSUI': 'USDsui'}.get(r['token'], r['token'])
                           for r in lend_rates_all() if r.get('token')})
    except Exception:
        coin_names = {}
    names = name_spans(msg)

    def fix(m):
        w = m.group(0)
        lw = w.lower()
        if in_span(names, m.start()):
            return w                                      # part of a recipient ("ravi.sui", "@navid"): never "corrected" into somebody else (2026-11-25)
        if lw in REAL_WORD_TYPOS:
            return REAL_WORD_TYPOS[lw]
        if re.match(r'with?d?rew$|withdrawn$|wi\w*rew$', lw) and re.search(PAST_LEAD, msg[:m.start()], re.I):   # the word first: the search
            return 'withdrew' if lw != 'withdrawn' else w   # "the usdc i withdrew / i (just) witdrew …": a report keeps its tense, never "i withdraw" (reviews 2, 3)
                                                          # scans all the text before the word (once per word: slow on a long message, 2026-12-04)
        if lw in ('withdrew', 'withdrawn') and re.search(r'(?:^|[,;!?:]|\.\s)\s*(?:(?:and|then|ok|okay|please|pls|kivy|hey)\s+)*$', msg[:m.start()], re.I) \
                and not re.search(r'\bnow\s+(?:lend|send|swap|deposit|put|move|transfer|convert|park|stake)\b', msg[m.end():], re.I):
            return 'withdraw'                               # "withdrew 20 usdc from aftermath then deposit …": the order, said back as before (review 3)
        if len(lw) < 4 or lw in NEVER_FIX or lw in REAL_COINS or lw in CHAIN_VOCAB or lw in coin_names or ckey(w) or lend_token(w) or lw in ENGLISH:
            return w                                      # a real English word ("what", "lending") is never "corrected"
        v = close_matches(lw, CHAIN_VOCAB, n=1, cutoff=0.75)
        if v and v[0] == 'lent' and _VERB_SLOT.search(msg[max(0, m.start() - 24):m.start()] if m.start() > 24 else msg[:m.start()]) \
                and difflib.SequenceMatcher(None, lw, 'lend').ratio() >= 0.75:
            return 'lend'                                 # where a step's verb goes: "… and ledn the rest" is lend (it read "lent the rest", C4 2026-11-30)
        if v and v[0] in _MKT_VOCAB and not _typo_of(lw, v[0]):
            v = None                                      # "from ravi with love": a name, never navi (E1, 2026-11-30)
        if v and v[0] in _SHARE_VOCAB and (abs(len(lw) - len(v[0])) > 1 or difflib.SequenceMatcher(None, lw, v[0]).ratio() < 0.8):
            v = None                                      # a share word only one slip off ("thrid", "quater", "fifht"): "a fiftieth" is no fifth, "quartz" no
                                                          # quarter, "thirdly" no third (review 2026-11-30)
        if v:
            return v[0]
        c = close_matches(lw, list(coin_names), n=1, cutoff=0.75)
        return coin_names[c[0]] if c else w
    return re.sub(r'[A-Za-z]+', fix, msg)


def typo_chain(msg, address):
    """A multi-step request with typos: read it with the typos fixed, and say how it was read (the card shows every step anyway)."""
    n = fix_chain_typos(msg)
    if n == msg:
        return None
    top0, raw0 = getattr(_MOVEIN_SEEN, 'top', None), getattr(_MOVEIN_SEEN, 'raw', None)
    _MOVEIN_SEEN.top, _MOVEIN_SEEN.raw = n, (fix_chain_typos(raw0) if raw0 else None)   # (the fixed words, and the words as typed with
    # their typos fixed, are the messages the move-in reading reads: movein_top; a cap tidying cut is still there, round 6)
    try:
        return _typo_chain(msg, n, address)
    finally:
        _MOVEIN_SEEN.top, _MOVEIN_SEEN.raw = top0, raw0


def _typo_chain(msg, n, address):
    try:                                             # the words as typed meet the read guard first: a report, a question about a move or its status
        if read_guard(msg, address) is GUARD_AI:     # is nothing to sign, whatever the fixed words read as (review 3, 2026-11-28)
            return None
    except Exception:
        pass
    try:                                             # a typo gets exactly what the fixed words get (2026-10-25: "withdaw $0.50 from ember")
        r = widget_reply(n, address)
    except Exception:
        r = None
    if r and isinstance(r.get('widget'), dict):
        r['text'] = 'Read as: "%s". %s' % (n, r.get('text') or '')
        return r
    said = r
    try:
        ai = said is None and read_guard(n, address) is GUARD_AI
    except Exception:
        ai = False
    if ai:                                           # a question or "don't …" with a typo: nothing to sign (the guard sent it to the AI, and the
        return None                                  # chain reader below never sees the guard: "don't witdraw … and send it to bob.sui" built, 2026-11-27)
    _MOVEIN_SEEN.on = False
    r = chain_parse(n, address)
    if r and not r.get('widget') and not r.get('plan') and r.get('text') and getattr(_MOVEIN_SEEN, 'on', False):
        return dict(r, text='Read as: "%s". %s' % (n, r['text']))   # the fixed words' plain question or refusal from the move-in reading (class 3,
        # 2026-12-11): dropped, the words fell to a reader that took "move 10 usdc to nvai and send the rest to bob.sui" as "send 10 USDC to bob.sui"
    if r and isinstance(r.get('widget'), dict) and r['widget'].get('type') == 'chain':
        if said and said.get('text') and not said.get('plan'):   # the readers refused the fixed words ("… and don't lend it"): no plan behind their back (2026-11-25)
            return dict(said, text='Read as: "%s". %s' % (n, said['text']))
        r['text'] = 'Read as: "%s". %s' % (n, r.get('text') or '')
        return r
    return None


SPLIT_RE = re.compile(r'\b(?:split|divide|spread)\b(?:\s+(?:it|them|that|this|those|the\s+\w+))?'
                      r'\s*(?P<how>half\s*(?:/|and|-|,)?\s*half|50\s*/\s*50|50-50|evenly|equally|in\s+(?:half|two|three)|(?P<p1>\d{1,2})\s*(?:/|-|:|\s)\s*(?P<p2>\d{1,2})(?:\s*(?:/|-|:|\s)\s*(?P<p3>\d{1,2}))?)?'
                      r'\s*(?:,?\s*(?:and\s+)?(?:deposit|lend|put|park|supply|stake)\w*)?\s*(?:it\s+|them\s+)?'
                      r'(?:in\s*to|into|between|across|on|in|to)\s+(?P<tgt>.+?)\s*[.!]*$', re.I)


def split_rewrite(msg):
    """"…then split half half deposit into suilend and navi best market", "split it 50/50 between suilend and navi",
    "split 30/70 between ember and navi": the same as "lend half on suilend and the rest on navi" (2026-10-24)."""
    m = SPLIT_RE.search(msg)
    if not m:
        return msg
    tgt = re.sub(r'\b(?:best|top|highest)\s+(?:yield\s+|rate\s+)?markets?\b|\bmarkets?\b|\b(?:best|top|highest)\b', ' ', m.group('tgt'), flags=re.I)
    parts = [x.strip() for x in re.split(r'\s*(?:,|&|\band\b|\bplus\b)\s*', tgt) if x.strip()]
    if not 2 <= len(parts) <= 3 or not all(chain_market(x)[0] for x in parts):
        return msg
    if m.group('p1'):
        ws = [int(m.group('p1')), int(m.group('p2'))] + ([int(m.group('p3'))] if m.group('p3') else [])
        if len(ws) != len(parts) or sum(ws) != 100:
            return msg
    else:
        ws = [round(100 / len(parts), 4)] * len(parts)
    share = lambda w: 'half' if abs(w - 50) < 1e-9 else '%g%%' % w
    lines = ['lend %s on %s' % (share(w), x) for w, x in zip(ws[:-1], parts[:-1])]
    out = ', '.join(lines) + ' and lend the rest on %s' % parts[-1]
    return msg[:m.start()] + out


_FW = r'[A-Za-z][A-Za-z0-9]{1,9}'
_FLIST = r'%s(?:\s*(?:,|&|\+|\band\b|\bplus\b)\s*(?:and\s+)?%s){1,4}' % (_FW, _FW)
_FSH = r'\d{1,3}(?:\.\d+)?\s*%\s*each|each\s+\d{1,3}(?:\.\d+)?\s*%|(?:a\s+)?(?:half|third|quarter)\s+each|equally|evenly|in\s+equal\s+(?:parts|shares|amounts)|(?:\d{1,3}\s*/\s*){1,4}\d{1,3}'
FAN_RE = re.compile(r'(?:\b(?P<verb>split|divide|spread|swap|convert|turn|change)\b(?P<obj>(?:\s+(?!(?:in)?to\b|equally\b|evenly\b|\d{1,3}\s*%%)[\w.$]+){0,4}?)\s+)?'
                    r'(?P<sh>%s)?\s*(?:(?:in)?to|as)\s+(?P<list>%s)(?:\s+(?P<sh2>%s))?' % (_FSH, _FLIST, _FSH), re.I)
_FPART = r'(\d{1,3}(?:\.\d+)?\s*%%|half|a\s+third|a\s+quarter|(?:the\s+)?rest)\s+(?:of\s+it\s+)?(?:in)?to\s+(%s)' % _FW   # "half to USDC"
_FPART_NC = re.sub(r'\((?!\?)', '(?:', _FPART)
FAN2_RE = re.compile(r'%s(?:\s*(?:,|\band\b|&)\s*(?:and\s+)?%s){1,4}' % (_FPART_NC, _FPART_NC), re.I)


def fanout_parse(msg, address):
    """One coin into several coins in ONE transaction (2026-10-24: "withdraw hasui from navi, then 25% each into USDC,
    USDsui, SUI and deep then deposit into suilend"): the start (a withdrawal or a wallet coin), a share per coin, and where
    each lands (lent on the named protocol's best market for that coin, or kept). None when the message is not one."""
    if getattr(XW, 'fan_depth', 0):
        return None
    tok = lambda w: COIN_NAMES.get(w.lower()) or ckey(w) or lend_token(w)
    m, legs = FAN_RE.search(msg), None
    if m and (m.group('sh') or m.group('sh2') or (m.group('verb') or '').lower() in ('split', 'divide', 'spread')):
        coins, end = [], m.end()
        for wm in re.finditer(_FW, m.group('list')):     # coins only: "… and SUI and lend on navi" stops before "lend"
            if wm.group(0).lower() in ('and', 'plus'):
                continue
            if not tok(wm.group(0)) or wm.group(0).lower() in VERB_OF or wm.group(0).lower() in INTENT_STOP:   # 'send' is also a coin
                end = m.start('list') + wm.start()
                break
            coins.append(tok(wm.group(0)))
        if len(set(coins)) != len(coins) or len(coins) < 2:
            return None
        sh = (m.group('sh') or m.group('sh2') or 'equally').lower()
        n = len(coins)
        if '/' in sh:
            ws = [float(x) for x in re.findall(r'\d+', sh)]
            if len(ws) != n or abs(sum(ws) - 100) > 1e-6:
                return {'text': 'Give one share per coin that adds up to 100, e.g. "%s into %s".' % ('/'.join(['%g' % (100.0 / n)] * n), ', '.join(disp(c) for c in coins))}
            fr = [w / 100 for w in ws]
        elif '%' in sh:
            each = float(re.search(r'\d+(?:\.\d+)?', sh).group(0)) / 100
            if abs(each * n - 1) > 1e-6:
                return {'text': '%g%% each of %d coins is %g%%, not all of it. Say "equally", or give each share, e.g. "%s into %s".'
                                % (each * 100, n, each * n * 100, '/'.join(['%g' % (100.0 / n)] * n), ', '.join(disp(c) for c in coins))}
            fr = [each] * n
        else:
            fr = [1.0 / n] * n
        legs, start = list(zip(coins, fr)), m.start()
    else:
        m = FAN2_RE.search(msg)
        if not m:
            return None
        parts = [(a.lower(), tok(c)) for a, c in re.findall(_FPART, m.group(0), re.I)]
        if len(parts) < 2 or not all(c for _, c in parts) or len({c for _, c in parts}) != len(parts):
            return None
        val = lambda a: 0.5 if a == 'half' else 1 / 3 if 'third' in a else 0.25 if 'quarter' in a else None if 'rest' in a else float(a.rstrip('% ')) / 100
        fixed = [val(a) for a, _ in parts]
        if sum(1 for x in fixed if x is None) > 1:
            return {'text': 'Only one coin can take "the rest" — give the others a share.'}
        tot = sum(x for x in fixed if x is not None)
        if tot > 1 + 1e-6:
            return {'text': 'Those shares add up to more than everything.'}
        fr = [x if x is not None else 1 - tot for x in fixed]
        if None not in fixed and abs(tot - 1) > 1e-6:
            return {'text': 'Those shares add up to %g%%, not all of it. Say where the rest goes, e.g. "… and the rest to %s".' % (tot * 100, disp(parts[-1][1]))}
        legs, start, end = [(c, f) for (_, c), f in zip(parts, fr)], m.start(), m.end()
    if len(legs) > 4:                                 # the builder's limit: 4 final steps per transaction
        return {'text': 'At most 4 coins in one split — that keeps it to one transaction. Split into 4 now and swap the rest in a second step.'}
    head = re.sub(r'(?i)[\s,;:]*(?:\b(?:and|then|after\s+that|swap|convert|change|turn|exchange|split|divide|it)\b[\s,]*)*$', '', msg[:start]).strip()   # "…, swap half to X and half to Y": "swap" is the split's own verb
    obj = (m.group('obj') or '').strip() if 'obj' in m.groupdict() else ''
    if not head:
        if not obj or obj.lower() in ('it', 'them', 'that', 'everything'):
            return None
        head = 'use %s' % obj
    tail = msg[end:]
    if re.search(r'\b(?:send|transfer|pay|give|forward)\b|0x[0-9a-fA-F]{6,}|\.sui\b', tail, re.I):
        return {'text': 'Each coin of a split can be lent or kept in your wallet — sending isn\'t part of a split yet. Send it as its own step.'}
    lend = re.search(r'\b(?:lend|deposit|put|park|supply|stake|earn)\w*\b', tail, re.I)
    mk = (chain_market(tail)[0] or 'best') if lend else 'best'

    def split_sinks():
        """Each coin's step (lent where the message says, or kept), and the refusal when a coin can't be lent there. The same for every
        start, so it is read before "which one should I start from?" too (every button met "DEEP can't be lent on NAVI": review 2)."""
        per = {}                                     # "lend the SUI on navi and the DEEP on suilend" / "keep the DEEP": each coin its own place
        for to, _ in legs:                           # (review 2026-10-25: the split read one market for all coins and lent both on NAVI)
            names = [x for x, v in COIN_NAMES.items() if v == to] + [to.lower(), disp(to).lower()]
            alt = '|'.join(sorted({re.escape(x) for x in names if x}, key=len, reverse=True))
            pm = re.search(r'\b(?:the\s+)?(?:%s)\b\s+(?:on|in|into|at|to|with)\s+(.+?)(?=\s*(?:,|;|\band\b|\bthen\b|$))' % alt, tail, re.I)
            if pm and chain_market(pm.group(1))[0]:
                per[to] = ('lend', chain_market(pm.group(1))[0])
            elif re.search(r'\bkeep\s+(?:the\s+)?(?:%s)\b' % alt, tail, re.I):
                per[to] = ('keep', None)
        sinks, bad = [], []
        for i, (to, f) in enumerate(legs):
            lend_i, mk_i = (per[to][0] == 'lend', per[to][1]) if to in per else (bool(lend), mk)
            k = {'op': 'lend' if lend_i else 'keep', 'to': to, 'amount': {'rest': True} if i == len(legs) - 1 else {'frac': round(f, 6)}}
            if lend_i:
                rows = lend_rows_for(to)
                if mk_i.startswith('fam:'):
                    rows = [x for x in [fam_pick(rows, mk_i[4:])] if x]   # the protocol's main market first (review P-13)
                elif mk_i not in ('best', 'there'):
                    rows = [x for x in rows if x['market'] == mk_i]
                if not rows:
                    bad.append(to)
                    continue
                k['market'], k['apr'] = rows[0]['market'], round(float(rows[0]['total_apr']), 2)
            sinks.append(k)
        if not bad:
            return sinks, None
        where = '; '.join('%s: %s' % (disp(c), ', '.join(LEND_MKTS.get(x['market'], x['name']) for x in lend_rows_for(c)) or 'nowhere Kivy supports') for c in bad)
        wname = LEND_MKTS.get(mk) or (mk[4:].title().replace('Navi', 'NAVI') if mk.startswith('fam:') else 'that market')
        return sinks, {'text': '%s Where each can be lent — %s.' % (PAUSED.cant(' and '.join(disp(c) for c in bad), mk.replace('fam:', ''), wname), where)}
    XW.fan_depth = 1
    try:
        r = chain_parse(head + ', then keep it in my wallet', address)
    finally:
        XW.fan_depth = 0
    if r is None:
        return None
    w = r.get('widget') or {}
    if w.get('type') == 'choose':                      # "which one should I start from?": each choice keeps the split
        no = split_sinks()[1]
        if no and str(r.get('text')).endswith(START_Q):
            return no
        for o in w.get('options') or []:
            if isinstance(o.get('ask'), str):
                o['ask'] = re.sub(r',\s*then keep it in my wallet\s*$', '', o['ask']) + ', then ' + msg[start:]
        return r
    if w.get('type') != 'chain':
        return r                                     # "you have no haSUI lent", …
    spec0 = w['spec']
    if spec0.get('swaps'):
        return {'text': 'Split it straight from the start coin, without a swap first — e.g. "withdraw my USDC from NAVI, then 50%% each into SUI and DEEP".'}
    src = dict(spec0['source'])
    coin = 'USDC' if src.get('op') == 'perps_out' else src.get('coin')
    est = float(w['steps'][-1].get('q') or 0)
    steps = w['steps'][:-1]
    sinks, no = split_sinks()
    if no:
        return no
    for (to, f), k in zip(legs, sinks):
        part = est * f
        if to != coin:
            try:
                out = float(swap_quote(coin, to, part)['out']) if part > 0 else 0
            except Exception:
                p1, p2 = coin_px(coin) or 0, coin_px(to) or 0
                out = part * p1 / p2 if p2 else 0
            sp = round(slip_for(coin, to) * 100, 3)
            steps.append({'coin': to, 'title': 'Swap %s %s to %s' % (dec(part), disp(coin), disp(to)), 'q': part,
                          'tt': 'Swap {q} %s to %s' % (disp(coin), disp(to)), 'sub': '≈ %s %s (max %g%% slippage)' % (dec(out), disp(to), sp)})
        else:
            out = part
        if k['op'] == 'lend':
            nm = LEND_MKTS.get(k['market'], k['market'])
            steps.append({'coin': to, 'proto': k['market'], 'title': 'Lend ≈ %s %s on %s' % (dec(out), disp(to), nm), 'q': out,
                          'tt': 'Lend ≈ {q} %s on %s' % (disp(to), nm), 'sub': '%.2f%% a year' % k['apr'] + (' · Kivy fee %g%%' % rev_lend_pct() if rev_lend_pct() else '')})
        else:
            steps.append({'coin': to, 'title': 'Keep ≈ %s %s in your wallet' % (dec(out), disp(to)), 'q': out, 'tt': 'Keep ≈ {q} %s in your wallet' % disp(to)})
    for st in steps:
        st['icon'] = coin_icon(st.get('coin'))
    spec = {'source': src, 'swaps': [], 'sinks': [{x: k[x] for x in ('op', 'to', 'amount', 'market') if x in k} for k in sinks]}
    return {'text': 'Here is the plan: %d steps in one transaction — you approve once, and if any step fails nothing happens.' % len(steps),
            'widget': dict({'type': 'chain', 'steps': steps, 'spec': spec, 'fee_pct': rev_fee_pct() if any(to != coin for to, _ in legs) else 0},
                           **({'pick': w['pick']} if w.get('pick') else {}))}


START_Q = 'Which one should I start from?'
_CANT_FIT = "I can't fit all of that into one transaction"


def _mkt_only(x):
    """The coverage refusal of a market name only ("…isn't in the plan: Prime."), never a coin, a transfer or the perps account."""
    m = re.match(r"%s — this part isn't in the plan: (.+?)\. One transaction" % _CANT_FIT, str((x or {}).get('text') or '') if isinstance(x, dict) else '')
    return bool(m) and all(p.strip() in {n for _, n in _MKT_WORDS} for p in m.group(1).split(','))


def start_choice(msg, clause, cands, address, said, m2=None):
    """"Which one should I start from?" when several positions fit the source (2026-11-27). Each button is the request as it stands,
    with only that position named: its market words swapped for the exact market ("NAVI" alone is the protocol, so tapping NAVI
    main asked the same question again), or "from <market>" put after the coin; the coin too when the positions hold different
    coins. The amount, a wallet top-up, a move's destination and the later steps stay as typed (rebuilt buttons lost them).
    Every button is read here as its tap will be (chain_parse) and next to the request read with only that position (start_only):
    a button is offered only when both do the same, so a position the request can't use is left out, and when none is left the
    answer is the one-position answer ("…isn't in the plan: the perps account"), never a choice whose tap swaps the source.
    clause: the source clause in msg; said: it names the coin; m2: a move's "from A to B" match on the clause."""
    i0 = max(msg.find(clause), 0)
    lo, hi = m2.span(1) if m2 else (0, len(clause))   # where the reader took the source market from
    key, m = _mkt_hit(clause[lo:hi])
    many = not said and len({r['coin'] for r in cands[:4]}) > 1
    coin_at = None                                    # just after the coin word, as typed
    for w in re.finditer(r'[A-Za-z][A-Za-z0-9.]*', clause):
        lw = w.group(0).rstrip('.')
        if said and lw.lower() not in ('navi', 'suilend', 'ember', 'prime', 'main', 'matrixdock') \
                and str(COIN_NAMES.get(lw.lower()) or ckey(lw) or '').lower() == cands[0]['coin'].lower():
            coin_at = w.start() + len(lw)
            break
    src_end = len(re.split(_DEST_TO, clause, maxsplit=1, flags=re.I)[0].rstrip(' ,.!?'))
    gen = re.search(r'(?i)\b(?:from|out\s+of|off)\s+(?:my\s+|the\s+)?(?:lending|lent|savings|deposits?|positions?|markets?|earn|kivy)(?:\s+(?:positions?|markets?|accounts?))?\b',
                    clause[:src_end])                 # "from lending": the market takes its place ("…from suilend main from lending" read "lending" as a lend)

    def ask(r):
        mk = MKT_EXACT.get(r['id'], r['name'])
        cw = r['coin'] + ' ' if many else ''
        if key:                                       # "withdraw 5 usdc from navi …" -> "… from navi main …"
            a, b = lo + m.start(), lo + m.end()
            p = re.search(r'(?i)\b(?:from|out\s+of|off|on|in)\s+(?:the\s+|my\s+)?$', clause[:a]) if cw else None
            j = p.start() if p else a
            new = clause[:j] + cw + clause[j:a] + mk + clause[b:]
        elif m2:                                      # "move my usdc from cetus to navi": before "from cetus", which stays
            new = clause[:m2.start()] + cw + 'from %s ' % mk + clause[m2.start():]
        elif gen:
            new = clause[:gen.start()] + cw + 'from ' + mk + clause[gen.end():]
        else:                                         # no market said: after the coin, or at the end of the source words
            at = coin_at if coin_at is not None else src_end
            new = clause[:at] + (' ' + cw.strip() if cw else '') + ' from ' + mk + clause[at:]
        tail = msg[i0 + len(clause):]
        return msg[:i0] + new + (' ' if new[-1:].isalnum() and tail[:1].isalnum() else '') + tail   # ("withdraw-then-swap" is cut at "then")

    def choice(rs):
        return {'text': START_Q, 'widget': {'type': 'choose', 'options': [{'label': '%s on %s' % (r['coin'], r['name']), 'sub': '%s lent' % dec(r['lent']),
                                                                           'ask': a} for r, a in rs]}}
    opts = [(r, ask(r)) for r in cands[:4]]
    if getattr(XW, 'start_probe', 0):                 # a button being read below: its own buttons are not read again
        return choice(opts)
    read = []
    XW.start_probe = 1
    try:
        for r, a in opts:                             # the button as its tap reads it, and the request with only that position
            try:
                tap = chain_parse(a, address)
                XW.start_only = [r]
                try:
                    one = chain_parse(msg, address)
                finally:
                    XW.start_only = None
            except Exception:                         # unread: the button stays, as it was before this check
                tap = one = 'unread'
            try:                                      # no chain either way: what the exact readers (never the AI) make of the tap
                card = widget_reply(a, address) if tap is None and one is None else None
            except Exception:
                card = None
            read.append((r, a, tap, one, card))
    finally:
        XW.start_probe = 0
    wt = lambda x: (x.get('widget') or {}).get('type') if isinstance(x, dict) else None
    spec = lambda x: (x.get('widget') or {}).get('spec')

    def same(r, a, tap, one, card):
        if tap == 'unread':
            return True
        if wt(tap) != wt(one) or (wt(tap) == 'chain' and spec(tap) != spec(one)):
            return False                              # the tap would do something else than the request does with that position
        if tap is None:                               # no chain: a button only when the exact readers build a card from its own market
            w = card.get('widget') if isinstance(card, dict) and isinstance(card.get('widget'), dict) else {}   # ("withdraw 5 usdc … and swap
            src = (w.get('spec') or {}).get('source') or {}   # it to sui": its slider); a tap the AI would answer is no button ("how much gas to
            return one is None and (src.get('market') == r['id'] or (w.get('type') == 'withdraw' and w.get('protocol') == r['id']   # move my margin
                                                                     and str(w.get('coin')).lower() == r['coin'].lower()))           # to navi?", review 2)
        return wt(tap) == 'chain' or (wt(tap) == 'choose' and not str(tap.get('text')).endswith(START_Q))
    ok = [(r, a) for r, a, tap, one, card in read if same(r, a, tap, one, card)]
    # a market said outside the steps ("navi prime is paused, withdraw my usdc from navi", "suilend is too risky, …"): every other button
    # fails the coverage check for not carrying it, so only that market was left, maybe the one to avoid. Never offered alone: asked in
    # words (review 2, 2026-11-28)
    off = [r for r, a, tap, one, card in read if (r, a) not in ok and _mkt_only(one)]
    if ok and off:
        return say_which(cands, off[0])
    if ok:
        return choice(ok)
    said_no = [x for _, _, _, x, _ in read if isinstance(x, dict) and x.get('text') and not x.get('widget')]
    if said_no:                                       # what the request gets with one position: "…isn't in the plan: the perps account"
        return next((x for x in said_no if x['text'].startswith(_CANT_FIT)), said_no[0])
    if all(x is None for _, _, _, x, _ in read):      # not a chain with one position either ("how much gas to move my margin…?"):
        return None                                   # the other readers answer it, as they would with one position
    return say_which(cands, cands[0])


def say_which(cands, ex):
    """"Which one should I start from?" in words: every position that fits (with its coin when they differ), e.g. the market of ex."""
    many = len({r['coin'] for r in cands}) > 1
    where = ', '.join(('%s on %s' % (disp(r['coin']), r['name'])) if many else r['name'] for r in cands)
    return {'text': '%s %d %s (%s). Say the one to start from, e.g. "… from %s".' % ('Your coins are in' if many else 'Your %s is on' % disp(cands[0]['coin']),
                                                                                 len(cands), 'positions' if many else 'markets', where, MKT_EXACT.get(ex['id'], ex['name']))}


def chain_parse(msg, address):
    """A chain spec + card, a question, a refusal, or None when the message is not a multi-step chain. Every card is checked
    against the message first: nothing the user named may be missing from it (chain_coverage)."""
    if AM.long_address(msg) and re.search(r'(?i)\b(?:send|sned|snd|transfer|trasnfer|tranfer|trnasfer|pay|give|move)\b', msg):
        return {'text': AM.long_address(msg)}      # a send to an address over 64 characters: refused, never cut to its first 64 (R3)
    if SEND_BRIDGE_RE.search(msg) and CHAIN_SPLIT.search(msg):
        return {'text': 'Kivy works on Sui only — it can\'t bridge to another chain. I can do the Sui part on its own if you ask for it without the bridge.'}
    r = _chain_parse_staked(msg, address)
    return chain_coverage(msg, r)


_MKT_WORDS = (('navi', 'NAVI'), ('suilend', 'Suilend'), ('ember', 'Ember'), ('matrixdock', 'Matrixdock'), ('matrix', 'Matrixdock'),
              ('prime', 'Prime'), ('high yield', 'High Yield'), ('highyield', 'High Yield'))


def chain_coverage(msg, r):
    """A multi-step card must carry EVERYTHING the user named — each coin, market, address and the perps account. the reviewer's
    60 multi-step scenarios (2026-10-25) found six cards that silently dropped a part (a 3rd swap, a bridge, a 2nd coin's
    withdrawal, a perps leg, a SUI lend, a send-to-address). A dropped part = no card: say what can't fit."""
    w = (r or {}).get('widget') if isinstance(r, dict) else None
    if not isinstance(w, dict) or w.get('type') != 'chain':
        return r
    text = ' '.join('%s %s' % (st.get('title') or '', st.get('sub') or '') for st in w.get('steps') or []).lower()
    body = re.sub(r'0x[0-9a-fA-F]{6,}|(?<![\w.])@?[a-z0-9-]+(?:\.[a-z0-9-]+)*\.sui\b', ' ', msg, flags=re.I)
    body = re.sub(r'(?<=[A-Za-z0-9%)])\.\s+(?=[A-Za-z])', ', ', body)   # read it the way the reader does: sentences are steps
    body = STAKED_ASK.sub(' staked ', body)          # "the best staked sui" became sSUI/vSUI/haSUI in the plan
    body = re.sub(r'(?i)\b(my|the|your|our)\s+([a-z]{2,10})\s+(wall?et)\b', lambda m: m.group(1) + ' ' + m.group(3)   # "from my sui wallet"
                  if ckey(m.group(2)) or COIN_NAMES.get(m.group(2).lower()) else m.group(0), body)   # names a wallet, no SUI step ("my BUCK account" stays)
    body = pieces_rewrite(body)                      # "empty my USDC deposit on X" = a withdrawal, as the reader reads it (2026-11-08)
    missing = []
    ctext = re.sub(r'0x[0-9a-f]{4,}…?[0-9a-f]*|(?<![\w.])@?[a-z0-9-]+(?:\.[a-z0-9-]+)*\.sui\b', ' ', text)   # the card's coins only: the "sui" of "bob.sui" is
    for wd in re.findall(r'[A-Za-z][A-Za-z0-9]{1,9}', body):                                             # no SUI step ("… as sui and send it to bob.sui": review 3)
        c = ckey(wd) or lend_token(wd)
        if c and wd.lower() not in ('my', 'all', 'it', 'to', 'on', 'in', 'of', 'and', 'the', 'max', 'half', 'rest', 'usd', 'dollars', 'dollar',
                                   'up', 'out', 'back', 'more', 'any', 'one', 'two', 'free', 'go', 'get', 'put', 'add', 'pay') \
                and not re.search(r'(?<![a-z0-9])(?:%s|%s)(?![a-z0-9])' % (re.escape(disp(c).lower()), re.escape(c.lower())), ctext) and disp(c) not in missing:
            missing.append(disp(c))                  # whole words: "sui" inside "Suilend" once hid a dropped SUI withdrawal
    for word, name in _MKT_WORDS:
        if re.search(r'\b%s\b' % word, body, re.I) and name.lower() not in text and name not in missing:
            missing.append(name)
    for a in re.findall(r'0x[0-9a-fA-F]{64}', msg):
        if a.lower() not in text and (a[:6] + '…' + a[-4:]).lower() not in text and a.lower()[:10] not in text:
            missing.append('the transfer to %s…%s' % (a[:6], a[-4:]))
    for n in re.findall(r'(?<![\w.])@?[a-z0-9-]+(?:\.[a-z0-9-]+)*\.sui\b', msg, re.I):
        if n.lower() not in text:
            missing.append('the transfer to %s' % n)
    if CHAIN_PERPS.search(re.sub(r'(?i)\b(?:collateral|margin)(?:\s+[a-z]{2,10})?\s+(?:on|in|at|from|out\s+of|off)\s+(?:the\s+|my\s+)?(?:suilend|navi|ember|matrixdock|prime)\b',
                                 ' ', body)) and 'perps' not in text:   # ("my collateral on suilend" is a lending deposit, never the perps account: 2026-11-27)
        missing.append('the perps account')
    # each clause that names a market is served by a step OF ITS KIND: a lend clause by a lend there, a withdraw clause by a
    # withdrawal from there (a "High Yield" withdrawal once satisfied a dropped "half into NAVI SUI High Yield" lend)
    spec = w.get('spec') or {}
    src_m = {(spec.get('source') or {}).get('market')} | {x.get('market') for x in (spec.get('source') or {}).get('more') or []}
    sink_m = {k.get('market') for k in spec.get('sinks') or [] if k.get('op') == 'lend'}
    sui_alias = {'navi-prime': 'navi-sui-prime', 'navi-highyield': 'navi-sui-yield'}   # "NAVI Prime" for SUI is NAVI SUI Prime
    same = lambda want, have: any(h and (h == want or h == sui_alias.get(want) or (want.startswith('fam:') and h.split('-')[0] == want[4:])) for h in have)
    parts = [q for p0 in CHAIN_SPLIT.split(body) for q in re.split(r'\band\b(?!\s+(?:ember|navi|suilend|matrixdock|prime|high)\b)', p0 or '', flags=re.I)]
    for part in parts:                               # "put half into X and the rest as margin": each half checked on its own
        part = (part or '').strip()
        mk = chain_market(part)[0] if part else None
        if not mk or mk in ('best', 'there') or CHAIN_PERPS.search(part) or re.search(r'\b(?:move|shift|rebalance|switch)\b', part, re.I):
            continue                                 # a move names both its markets; the perps account has its own check above
        name = LEND_MKTS.get(mk) or mk.replace('fam:', '').title().replace('Navi', 'NAVI')
        lendv = None if re.search(r'\bempty\b', part, re.I) else re.search(r'\b(?:lend\w*|deposit\w*|put|park\w*|supply|stick)\b', part, re.I)   # "empty my USDC deposit on X": a noun   # a lend verb decides first ("put the withdrawn funds into X")
        if not lendv and re.search(r'\b(?:withdr\w*|take|pull|remove|get|cash|from|out\s+of|empty)\b', part, re.I):
            if not same(mk, src_m) and name not in missing:
                missing.append('the withdrawal from %s' % name)
        elif lendv or re.search(r'\b(?:into|on|in)\b', part, re.I):
            if not same(mk, sink_m) and name not in missing:
                missing.append('the deposit on %s' % name)
    if not missing:
        return r
    return {'text': _CANT_FIT + " — this part isn't in the plan: %s. One transaction takes one starting coin, "
                    "at most 2 swaps, and each split part can be lent, sent or kept. Split it into two requests, or say it differently." % ', '.join(missing[:5])}


# 'the best staked SUI': swaps in the best-paying staked SUI (staked_ranked) and reads the sentence again.
def _chain_parse_staked(msg, address):
    if STAKED_ASK.search(msg) and not STAKED_NAMED.search(msg) and not re.search(r'\bunstak', msg, re.I):
        lend_at = re.search(r'\b(?:lend|deposit|put|park|supply)\w*\b(.*)$', msg, re.I)   # "…and lend it on suilend": best staked SUI THERE
        mk = _mk_of(lend_at.group(1)) if lend_at else None
        ranked = staked_ranked(mk)
        where = LEND_MKTS.get(ranked[0][1]['market'], ranked[0][1]['market']) if ranked and mk else None
        ranked = ranked or staked_ranked()
        if ranked:                                    # "swap my sui to the best staked sui and lend it": was read as plain SUI (2026-10-25)
            r = _chain_parse(STAKED_ASK.sub(ranked[0][0], msg, count=1), address)
            if r and r.get('text') and isinstance(r.get('widget'), dict):
                r['text'] = staked_line(ranked, where) + ' ' + r['text']
            return r
    return _chain_parse(msg, address)


# The chain reader itself: normalise the sentence, try fan-outs, split into clauses, read source -> swaps -> sinks,
# then chain_coverage makes sure nothing the user named was dropped. Returns a chain_card, a question, or None.
def _chain_parse(msg, address):
    typed0 = msg                                      # (as typed: the move-in reading's exclusions read it, never the rewrites below)
    msg = re.sub(r'(?<=[A-Za-z0-9%)])\.\s+(?=[A-Za-z])', ', ', msg)   # "Withdraw … . Swap to SUI. Lend …": sentences are steps (review 2026-10-25)
    msg = re.sub(r'\s\+\s*(?=\$?\d)', ' plus ', msg)                # "+ 0.4 usdc from my wallet" = a top-up
    # "take 0.1 usdc off suilend ember", "get all my usdc out of navi prime", "unlend …": a withdrawal from that market.
    # They were read as wallet money and the coverage check then refused the card (Claude's 3-4 step scenarios, 2026-11-07).
    _mk = r'(?:the\s+)?(?:suilend|navi|ember|matrixdock|prime|high\s*yield)\b'
    _nb = r'(?:[^,;.]|\.(?=\d)){0,40}?'               # within the clause; a decimal point is not a sentence end
    msg = re.sub(r'(?i)\b(?:take|get|grab|pull)\b(?=%s\b(?:off|out\s+of|from)\s+%s)' % (_nb, _mk), 'withdraw', msg)
    msg = re.sub(r'(?i)(\bwithdraw\b%s)\b(?:off|out\s+of)\s+(?=%s)' % (_nb, _mk), r'\1from ', msg)
    # arrows as steps: "… -> sui -> navi -> done" = swap to SUI, lend on NAVI (they read as a list of source markets)
    _ar = r'\s*(?:->|→|=>)\s*' if not re.search(r'[\'"“‘][^\'"”’]*(?:->|→|=>)', msg) else r'(?!x)x'   # quoted arrows are text, not steps
    msg = re.sub(r'(?i)%s(?:done|finish(?:ed)?)\b' % _ar, '', msg)
    msg = re.sub(r'(?i)%s(?=(?:lend|send|swap|keep|deposit|withdraw|put|park|transfer)\b)' % _ar, ', ', msg)
    msg = re.sub(r'(?i)%s(?=(?:the\s+)?(?:navi|suilend|ember|matrixdock|prime|high\s*yield)\b)' % _ar, ', lend on ', msg)
    msg = re.sub(r'(?i)%s(?=[a-z]{2,8}\b)' % _ar, ', swap to ', msg)
    msg = re.sub(r'(?i)\bunlend\b', 'withdraw', msg)
    # "withdraw all my lent usdc and put it in perps": every market that lends it, one approval — it asked which one (2026-11-13)
    msg = re.sub(r'(?i)\b(withdraw|take\s+out|pull|redeem|move|get)\s+all\s+(?:of\s+)?(?:my\s+|the\s+)?(?:lent|lended|deposited|supplied)\s+([a-z][a-z0-9]{1,9})\b(?!\s+(?:from|on|in)\b)',
                 lambda m: '%s all my %s from everywhere' % (m.group(1), m.group(2)) if _pw_coin(m.group(2)) else m.group(0), msg)
    msg = split_rewrite(pieces_rewrite(msg))
    ua = unread_ask(msg)                             # "…and send some / a fifth / ten to bob.sui" sent all of it (QA 2026-11-17, RDR-V3, V20)
    if ua:
        return ua
    us = STEPGAPS.unread(msg)                        # a step no reader reads ("… and lnd the rest"): said, never dropped while "the rest" became
    if us:                                           # the send's amount (C4, 2026-11-30)
        return {'text': STEPGAPS.UNREAD % us}
    fo = fanout_parse(msg, address)                  # one coin into several coins, each lent or kept (2026-10-24)
    if fo is not None:
        return fo
    pc = pieces_parse(msg, address)                  # part of a coin swapped, the rest kept or used (2026-11-08)
    if pc is not None:
        return pc
    # "from suilend, navi and ember": a list of SOURCE markets, not separate steps (the comma would split it)
    for _ in range(3):
        msg = re.sub(r'(?i)(\b(?:from|out\s+of)\s+(?:both\s+)?(?:[a-z]+\s+)?(?:suilend|navi|ember|matrixdock)(?:\s+(?:main|prime|ember|market))?)\s*,\s*(?=(?:suilend|navi|ember|matrixdock)\b)',
                     r'\1 and ', msg)
    for _ in range(5):                                # "lend 0.4 on prime, 0.3 on high yield, 0.2 on ember": every item, not just the first
        new = re.sub(r'(?i)\b(lend|deposit|park|put|supply)\b([^,;]*?)(?:\band\s+|,\s*)(half|the\s+rest|rest|a\s+third|a\s+quarter|\d+(?:\.\d+)?\s*%?)(\s+[a-z]{2,10})?\s+(on|in|into|at)\b',
                     lambda m: re.sub(r'\s{2,}', ' ', '%s%s and %s %s%s %s' % (m.group(1), m.group(2), m.group(1), m.group(3), m.group(4) or '', m.group(5))), msg)
        if new == msg:                                # (a comma glued "prime" + "and" into "primeand", misreading the market — a reviewer 2026-10-25)
            break
        msg = new   # "…and 0.2 sui on suilend", "…, 0.2 on suilend" too (2026-10-25)
    msg = re.sub(r'\s*:\s*(?=0x[0-9a-fA-F]{4,})', ' ', msg)   # "to this wallet: 0x…" — not a step break
    for _ in range(4):                                # "0.1 usdc each to A, B, C and D": a comma between two recipients is a list, not a step (2026-10-25)
        msg = _CRCPT_LIST_RE.sub(r'\1 and ', msg)
    # "send half my sui to bob.sui and lend the rest": the start is ALL of it, half one way, the rest the other (2026-10-23); every send verb
    # ("give half my sui to example.sui and lend the rest" lent half and dropped the send: C1, 2026-11-30)
    msg = re.sub(r'(?i)^\s*(send|transfer|give|lend|deposit|put|swap|move)\s+(half|a\s+third|a\s+quarter|\d+(?:\.\d+)?\s*%)\s+(?:of\s+)?my\s+([a-z]+)\b(?=.*\b(?:the\s+rest|remainder|what(?:\'s|\s+is)\s+left)\b)',
                 r'take all my \3, \1 \2', msg)
    clauses = [c.strip() for c in CHAIN_SPLIT.split(msg) if c and c.strip()]
    verbs = []
    for c in clauses:
        hit = None
        for v, pat in CHAIN_VERB:
            m = re.search(r'\b(?:%s)\b' % pat, c, re.I)
            if m and (hit is None or m.start() < hit[1]):
                hit = (v, m.start())
        if hit and hit[0] == 'use' and CHAIN_PERPS.search(c) and not re.search(r'\b(?:wallet|deposit\w*|lend\w*|put|park|add|as)\b', c, re.I):
            hit = ('withdraw', hit[1])                # "grab the leftover margin in my perps account": margin is the source
        if hit and hit[0] == 'move' and re.search(r'\b(?:to|into)\s+(?:%s)' % _CRCPT, c, re.I) \
                and not re.search(r'\b(?:from|out\s+of|off)\b(?!\s+(?:my\s+|the\s+)?wallet\b)', c, re.I):
            hit = ('send', hit[1])                    # a move to a person is a send: "move 0.1 usdc to bob.sui and swap it to sui first" read no step and
                                                      # the swap alone was built (review 3, 2026-11-29); one from a market stays a move (kivy/lentsend.py)
        if not hit and LIST_ITEM_RE.match(c):         # "0.1 to 0x…" / "the rest on ember": list items say no verb (2026-10-25)
            if AM.RCPT_ALL_RE.search(c):
                hit = ('send', 0)
            elif chain_market(c)[0] not in (None, 'there'):
                hit = ('lend', 0)
        verbs.append(hit[0] if hit else None)
    # "swap it to usdc, then to usdsui": a bare "to X" right after a swap is the second swap (2026-11-04: it was refused as
    # "isn't in the plan", and "swap 0.5 sui to usdc then to usdsui" built SUI -> USDC only, dropping the USDsui hop)
    for i, c in enumerate(clauses):
        mt = verbs[i] is None and re.match(r'^\s*(?:on)?(?:in)?to\s+(?:some\s+)?([A-Za-z]+)\s*[?.!]*\s*$', c, re.I)
        if mt and [v for v in verbs[:i] if v][-1:] == ['swap'] and (ckey(mt.group(1)) or COIN_NAMES.get(mt.group(1).lower())):
            verbs[i] = 'swap'
        elif verbs[i] is None and [v for v in verbs[:i] if v][-1:] == ['swap'] and re.match(r'^\s*to\s+(?:%s)\s*[?.!]*\s*$' % _CRCPT, c, re.I):
            verbs[i] = 'send'                         # "swap 0.5 sui to usdc then to bob.sui": the send was dropped
    trade_at = [i for i, c in enumerate(clauses) if re.search(r'\b(?:long|short|ape)\b|\bopen\s+(?:a\s+)?(?:\w+\s+)?position\b', c, re.I)]
    perpish = re.search(r'\b(?:perps?|leverage|margin|\d+(?:\.\d+)?\s*x)\b', msg, re.I)
    side_only = lambda c: perpish and re.match(r'^\s*(?:(?:market|limit)\s+)?(?:buy|sell)(?:\s+order)?\s*[?.!]*\s*$', c, re.I)   # "…, market buy" = the order side
    joined = re.search(r'\b(?:withdraw|swap|convert|send|move|take)\b.+\b(?:and|then|&)\s+(?:then\s+)?(?:go\s+|open\s+(?:a\s+)?)?(?:long|short|ape)\b', msg, re.I)
    if joined or trade_at and any(v in ('withdraw', 'swap', 'move', 'send') for i, v in enumerate(verbs) if v and i not in trade_at and not side_only(clauses[i])):   # a money step AND a trade step
        return {'text': PERPWORDS.chain_trade_text(msg)}   # what to type: the deposit, then the order for its own approval (C9)
    verbs = [None if v and side_only(c) else v for c, v in zip(clauses, verbs)]
    verbs = ['swap' if not v and DUST_RE.search(c) else v for c, v in zip(clauses, verbs)]   # "sweep my dust, then …": the dust is the start
    ops = [v for v in verbs if v]
    single_move = len(ops) == 1 and ops[0] == 'move' and (re.search(r'\bfrom\b.+\b(?:to|into)\b', msg, re.I)
                                                         or re.search(r'\b(?:margin|perps?|aftermath|collateral)\b.*\b(?:to|into)\s+\w', msg, re.I))
    multi_from = len(ops) == 1 and ops[0] == 'withdraw' and (
        re.search(r'\b(?:both|everywhere|every\s+market|all\s+(?:my\s+)?(?:markets|protocols|places))\b', msg, re.I)
        or len(re.findall(r'\b(?:suilend|navi|ember|matrixdock)\b', msg, re.I)) >= 2)   # "withdraw USDC from suilend and navi": one approval, home
    if len(ops) < 2 and not single_move and not multi_from:
        return None                                  # one step: the normal cards handle it
    inf = re.search(r'\b(?:withdr[ae]w\w*|take|pull|move|shift|send|transfer|lend|deposit|put|swap|convert|cash|redeem|remove)\b', msg, re.I)
    if inf and re.search(r'\bto\s+$', msg[:inf.start()], re.I) and not _ASK_LEAD.match(re.split(r'[,;!?]|\.(?!\S)', msg[:inf.start()])[-1]):
        return None                                  # "he told me to move …", "how much gas to move …?": talk about a move, no order (review 3)
    # a send step to an address no one can own: refused before any question or choice below — "Which one should I start from?"
    # offered options that each sent to 0x0, and only the pick met the refusal (review 2026-11-26). Only the send steps' own
    # recipients are read, as the step below reads them; a .sui name is resolved, and refused, where its step is built.
    why = payees_refusal((who, '') for c, v in zip(clauses, verbs) if v == 'send' for _, _, who, _ in chain_sends(c))
    if why:
        return {'text': why}
    accts = xw_accounts(address)
    ow = PERPWORDS.other_wallet(msg, [n for x in accts for n in list(x.get('n') or []) + (x.get('w') or '').lower().split()[:1]])
    if ow and len(accts) < 2:                         # "withdraw from navi on my ledger wallet, deposit to perps on my slush wallet" (C8);
        return PERPWORDS.wallet_reply(ow)             # with 2+ accounts the cross-account reader (xw_parse) already had it
    if CHAIN_BOT.search(msg):                         # "…then start a trading bot with all the SUI" (2026-10-21)
        return {'text': 'Kivy doesn\'t run bots, schedules or repeating trades — every step needs your own approval. '
                        'I can do the money steps once, here, if you drop that part.'}
    if CHAIN_REFUSE.search(msg):
        return {'text': PERPWORDS.chain_trade_text(msg)}   # what to type: the deposit, then the order for its own approval (C9)
    if address is None:
        return {'text': K()['no_wallet']}
    if not ADDR_RE.match(address or ''):
        return None
    lent = getattr(XW, 'start_only', None) or lend_positions_rows(address)   # (start_only: the start choice reading the request with one position)
    hold = dict(all_balances(address) or {})
    # the start step "move <coin> to <market>" with no source said (_move_in): a typed amount is read as "lend <amount> <coin> on <market>"
    # (the wallet start below adds up every step's amount); any other amount starts from all of that coin in the wallet, its share lent there
    # A place said in a step of its own ("my usdc sits at navi main, move …", "perps is full, move …") keeps the old reading; the coin lent
    # somewhere else than where it goes is asked (the wallet, or that market?), and a wallet without the coin is said.
    i0 = next((i for i, v in enumerate(verbs) if v), None)
    mvin, mvin_units = None, False
    if i0 == 0 and verbs[0] == 'move' \
            and not any(not vb and not LIST_ITEM_RE.match(x) and not _MOVE_IN_POLITE.fullmatch(_words(x)) for x, vb in zip(clauses, verbs)) \
            and not any(vb not in (None, '', 'lend') and (chain_market(x)[0] not in (None, 'best') or CHAIN_PERPS.search(x))
                        for x, vb in zip(clauses[1:], verbs[1:])):   # ("… and send my suilend usdc to bob.sui", "… move the rest to suilend": a 2nd source)
        if (QUESTION_RE.search(msg) or '?' in msg) and _move_in(clauses[0], ask=True):
            return None                               # "should i / can i / how do i move my usdc to navi and …?": a question, read as its "lend" twin
        top = getattr(_MOVEIN_SEEN, 'top', None)      # ("can i lend my usdc on navi and …?"), never a chain (the old reading built the withdrawal)
        raw = getattr(_MOVEIN_SEEN, 'raw', None)
        mi = _move_in(clauses[0]) if _movein_ok(typed0) and _movein_ok(msg) and (top is None or top == typed0 or _movein_ok(top)) \
            and (raw is None or raw == typed0 or _movein_ok(raw)) else None
        t0 = re.sub(r'(?<=[A-Za-z0-9%)])\.\s+(?=[A-Za-z])', ', ', typed0)
        if mi and (_move_in(CHAIN_SPLIT.split(t0)[0].strip()) or (None, None))[:2] != mi[:2]:
            mi = None                                 # (the rewrites above changed the move step: the old reading)
        # the message as typed, as rewritten here and as the chat order got it: only the move-in reading's words (_movein_ok), else the old reading
        if mi:
            _MOVEIN_SEEN.on = True
            k0, cn, clauses[0], wsaid = mi[:4]          # (the step without "from my wallet": the wallet start below)
            nm = lambda k: re.sub(r'\s+Market$', '', LEND_MKTS.get(k) or k.replace('fam:', '').title().replace('Navi', 'NAVI'))
            kr = (fam_pick(lend_rows_for(cn), k0[4:]) or {}).get('market') if k0.startswith('fam:') else k0   # a bare "navi": NAVI main, as the lend goes
            here = lambda r: r['id'] == kr if kr else (r['id'] == k0 or (k0.startswith('fam:') and r['id'].split('-')[0] == k0[4:]))
            mine = [r for r in lent if str(r['coin']).lower() == str(cn).lower()]
            away = list(dict.fromkeys(nm(r['id']) for r in mine if not here(r)))[:3]
            have0 = spendable(cn, hold)
            if away and have0 > 0 and not wsaid:      # "move 15 usdc to navi prime …" with USDC in the wallet AND on NAVI main: which one
                return {'text': 'Where does the %s come from: your wallet%s or %s? Say the whole request in one line.' % (disp(cn), ''.join(', ' + x for x in away[:-1]), away[-1])}
            if have0 <= 0:                            # (where it is lent, said: a move out of there is said with its source, as before)
                return {'text': 'Your wallet holds no %s.%s' % (disp(cn), (    # (no money verb: a short reply is never read back as an order)
                    ' It sits on %s: say where it comes from, in one line.' % ' and '.join(away)) if away else (
                    ' It is on %s already.' % nm(k0)) if mine else '')}
            if chain_amount(chain_market(clauses[0])[1])[0] == 'units':
                verbs, mvin_units = ['lend'] + verbs[1:], True
            else:
                mvin = (clauses[0], k0, cn)
    src, swaps, sinks, hand, last_mkt = None, [], [], None, None
    for c, v in zip(clauses, verbs):
        if src is None and DUST_RE.search(c):         # "swap all my dust as USDC then deposit into suilend" (2026-10-25): the sweep starts the chain
            if NET() != 'mainnet':
                return {'text': 'Dust sweeps need the swap router, which is mainnet-only.'}
            m = DUST_TO_RE.search(c)
            to = ((ckey(m.group(1)) or lend_token(m.group(1))) if m else None) or 'SUI'
            dust, _ = dust_coins(address, to)
            if not dust:
                return {'text': 'No dust: every coin Kivy recognises in your wallet is worth $0.01 or more (SUI is kept for gas).'}
            px0 = coin_px(to) or 0
            src = {'op': 'dust', 'coin': to, 'amount': 'all', 'px': px0, 'types': [x['type'] for x in dust], 'syms': [x['sym'] for x in dust],
                   'est': sum(x['usd'] for x in dust) / px0 * 0.98 if px0 else 0}   # the router's real quote comes with the transaction
            hand = to
            continue
        if src is None and not v:                    # "I've got 80 USDC from my wallet:" — the start, said without an action word
            mw = re.search(r'(\d+(?:\.\d+)?)\s+([A-Za-z]+)', AM.plain_text(c))   # never a count or a date (round 2)
            wc = (ckey(mw.group(2)) or COIN_NAMES.get(mw.group(2).lower())) if mw else None
            if wc and re.search(r"\bmy\s+wallet\b|\bi\s*(?:have|'ve\s+got|got)\b", c, re.I):
                have = spendable(wc, hold)
                if float(mw.group(1)) > have + 1e-9:
                    return {'text': 'Your wallet has %s %s, not %s.' % (dec(have), wc, mw.group(1))}
                src = {'op': 'wallet', 'coin': wc, 'amount': float(mw.group(1)), 'est': float(mw.group(1)), 'px': coin_px(wc) or 0}
                hand = wc
            continue
        if not v:
            continue
        st = _STAY.match(c) if src and src['op'] in ('withdraw', 'perps_out') else None   # "…, leave 25 there": what stays where the start
        if st or re.search(r'\b(?:leave|keep)\b.*\b(?:deposited|where\s+it\s+is|in\s+place|lent|there)\b', c, re.I):   # is, read with it (_kept)
            continue                                 # "leave the other half deposited": nothing to do
        if src is None and v in ('lend', 'send', 'keep', 'swap') and re.search(r"\b(?:from|in|of)\s+my\s+wallet\b|\bi\s*(?:have|'ve\s+got|got)\b", c, re.I):
            mw = re.search(r'(\d+(?:\.\d+)?)\s+([A-Za-z]+)', AM.plain_text(c))   # never a count or a date (round 2)
            wc = (ckey(mw.group(2)) or COIN_NAMES.get(mw.group(2).lower())) if mw else None
            if wc and v != 'swap':                   # "I've got 80 USDC from my wallet: lend half…" — the start, then this step
                have = spendable(wc, hold)
                if float(mw.group(1)) > have + 1e-9:
                    return {'text': 'Your wallet has %s %s, not %s.' % (dec(have), wc, mw.group(1))}
                src = {'op': 'wallet', 'coin': wc, 'amount': float(mw.group(1)), 'est': float(mw.group(1)), 'px': coin_px(wc) or 0}
                hand = wc
                c = c[mw.end():]
        mk, rest_txt = chain_market(c, hand)
        coins, bad = chain_coins(rest_txt)
        if bad:
            return {'text': '%s isn\'t a coin Kivy supports. I work with SUI, USDC, DEEP, WAL, BTC, ETH, SOL and the coins Suilend or NAVI list.' % bad[0]}
        # the amount is read only BEFORE a wallet top-up ("withdraw usdc from aftermath plus 5 usdc from my wallet": not 5)
        own_txt = re.split(r'\b(?:plus|including|incl\.?|together\s+with|along\s+with|as\s+well\s+as|and\s+also)\b', rest_txt, maxsplit=1, flags=re.I)[0]
        kind, amt = chain_amount(own_txt)
        # "withdraw some usdc…": no amount — the card opens with its amount picker (2026-10-24; it used to ask "how much?")
        if v == 'claim':                             # the claim is its own transaction: offer it, and say the next step
            return {'text': 'Claiming is its own transaction, so it can\'t be one step of a chain yet. Claim first; then ask me to swap or lend what arrived.',
                    'widget': {'type': 'choose', 'options': [{'label': 'Claim my rewards', 'sub': 'step 1 of 2', 'ask': 'claim my rewards'}]}}
        if src is None and v in ('lend', 'send') and coins and kind == 'units':   # "lend 2 USDC … send the remaining 10 USDC": from the wallet
            total, rest_all = 0.0, False
            for c2, v2 in zip(clauses, verbs):
                if v2 == 'send' and len(chain_sends(c2)) > 1:   # several recipients in one clause: every send counts (2026-10-25)
                    for k2, a2, _, _ in chain_sends(c2):
                        if k2 == 'rest':
                            rest_all = True
                        elif k2 == 'units':
                            total += a2
                        elif k2 is None:
                            return {'text': 'Give each recipient an amount, e.g. "0.2 %s to A and 0.1 %s to B", or "0.1 %s each to A and B".' % ((disp(coins[0]),) * 3)}
                        else:
                            return {'text': MOVEIN_EACH if mvin_units else 'How much in total should I take from your wallet?'}
                    continue
                if v2 in ('lend', 'send', 'keep'):
                    oc = [x for x in chain_coins(re.sub(r'0x[0-9a-fA-F]+', ' ', c2))[0] if x != coins[0]]
                    if oc:                           # "lend 1 sui and 2 usdc on navi": never add up two coins ("not enough for 3"; 2026-11-14)
                        return {'text': PERPWORDS.after_swap_text(v2, disp(coins[0]), disp(oc[0]), swapped=False)}
                    n2 = AM.first(c2)
                    if n2 is None and re.search(r'\b(?:the\s+rest|rest\s+of|remaining|what(?:\'s|\s+is)\s+left|everything\s+else)\b', c2, re.I):
                        rest_all = True                  # "send 1 usdc to x and lend the rest of my usdc": the rest of the wallet (2026-10-24)
                        continue
                    if n2 is None:                   # (the move-in reading: no "How much …?", a bare number after it is put into the request)
                        return {'text': MOVEIN_EACH if mvin_units else 'How much in total should I take from your wallet?'}
                    total += n2
            wc = coins[0]
            have = spendable(wc, hold)
            if rest_all:
                if have <= total + 1e-9 and mvin_units:   # "move 100 usdc to navi and send the rest …" with 20 in the wallet: said plainly, no
                    return {'text': 'Your wallet holds %s %s, %s.' % (dec(have), disp(wc), ('less than %s' % dec(total)) if have < total - 1e-9 else (
                        'so nothing is left after %s' % dec(total)))}    # "withdraw it first, e.g. …" (a short reply after it reads as a withdrawal)
                if have <= total + 1e-9:
                    where = [r for r in lend_positions_rows(address) if r['coin'].lower() == wc.lower()]
                    return {'text': 'Your wallet has %s %s, so there is no rest to lend.%s' % (dec(have), disp(wc), (
                        ' Your %s is lent (%s) — withdraw it first, e.g. "withdraw %s %s from %s and send it to …".' % (
                            disp(wc), ', '.join('%s %s' % (r['name'], dec(r['lent'], 6)) for r in where), dec(total), wc, where[0]['name'])) if where else '')}
                total = have
            if total > have + 1e-9:
                return {'text': 'Your wallet has %s %s — not enough for %s. Try smaller amounts.' % (dec(have), disp(wc), dec(total))}
            total = round(total, 9)                   # 0.4 + 0.3 + 0.2 + 0.1 is 0.9999999999999999 in floats: the start was 1 unit short (review 2026-10-25)
            src = {'op': 'wallet', 'coin': wc, 'amount': total, 'est': total, 'px': coin_px(wc) or 0, 'summed': not rest_all}   # summed: every part typed (C3/C10)
            hand = wc
        if v == 'move' and src is None and mvin and c == mvin[0]:   # "move my sui to navi …": all the SUI in the wallet, its share on NAVI (_move_in)
            have = spendable(mvin[2], hold)
            src = {'op': 'wallet', 'coin': mvin[2], 'amount': round(have, 9), 'est': have, 'px': coin_px(mvin[2]) or 0, 'pick': kind is None, 'max': round(have, 9)}
            hand = mvin[2]
            sinks.append({'op': 'lend', 'mk': mvin[1], 'amount': (kind, amt), 'said': coins})
            continue
        if v in ('withdraw', 'move') or (v == 'use' and mk and mk not in ('best', 'there') and re.search(r'\b(from|out\s+of)\b', c, re.I)):
            if src and v in ('withdraw', 'move') and not re.search(r'\b(?:from|out\s+of|off)\b', c, re.I) \
                    and (not coins or coins == [hand]) and kind in (None, 'all', 'rest'):
                # "swap 2 sui to usdc then MOVE IT to my perps account", "…then move the money to navi", "withdraw my perps margin and
                # WITHDRAW the usdc and lend…": the coin in hand goes on — a next step, not a second start (perps scan 2026-11-13)
                dm = re.search(r'\b(?:to|into|onto|in)\s+(.+?)\s*[.!]*$', c, re.I)
                if v == 'move' and dm and CHAIN_PERPS.search(dm.group(1)):
                    sinks.append({'op': 'perps', 'amount': ('rest', None)})
                    continue
                if v == 'move' and dm and chain_market(dm.group(1), hand)[0] not in (None, 'there'):
                    sinks.append({'op': 'lend', 'mk': chain_market(dm.group(1), hand)[0], 'amount': ('rest', None)})
                    continue
                if (v == 'move' and dm and re.search(r'\bwallet\b', dm.group(1), re.I)) or (v == 'withdraw' and re.search(r'\bwallet\b', c, re.I)):
                    sinks.append({'op': 'keep', 'amount': ('rest', None)})
                    continue
                if v == 'withdraw' and src['op'] in ('perps_out', 'withdraw') and not mk and not CHAIN_PERPS.search(re.sub(r'(?i)\bthe\s+margin\b|\bmy\s+margin\b', ' ', c)):
                    continue                             # "…and withdraw it": already out
            if src:
                return {'text': 'One starting coin per transaction, please. Split it into two requests.'}
            if v == 'move' and _AT_RATE.search(c):   # "move my perps usdc to navi at 9%" moved 9% of it (review 3)
                return {'text': _RATE_TEXT}
            frm, c0, move_to_coin = mk, c, None      # c0: the clause before "… as USDC" is cut (the start choice's buttons keep it)
            was = re.search(r'\bas\s+([A-Za-z]{2,10})\b|\bin\s+([A-Za-z]{2,10})\s*[?.!]*\s*$', c, re.I) if v == 'withdraw' else None
            was_c = was and (ckey(was.group(1) or was.group(2)) or COIN_NAMES.get((was.group(1) or was.group(2)).lower()))
            if was_c:                                # "withdraw 5 usdc from navi as sui and send it to bob.sui": the swap on the way, as a move's
                c_wo = c[:was.start()] + c[was.end():]   # "as" (it was dropped: review 3); the start's coin is the one said without it
                cw0 = chain_coins(chain_market(c_wo, hand)[1])[0]
                if not cw0 or str(was_c).lower() != str(cw0[0]).lower():
                    move_to_coin, c, coins = was_c, c_wo, cw0
            if v == 'move':                          # "move X from A to B": A is the source, B the lending target
                m2 = re.search(r'\b(?:from|on|in|out\s+of)\s+(.+?)\s+(?:to|into|over\s+to)\s+(.+?)$', c, re.I)
                mas = re.search(r'\bas\s+([A-Za-z]{2,10})\s*[?.!]*\s*$', c, re.I)          # "… to navi as USDC": swap on the way
                if mas and (ckey(mas.group(1)) or COIN_NAMES.get(mas.group(1).lower())):
                    move_to_coin = ckey(mas.group(1)) or COIN_NAMES.get(mas.group(1).lower())
                    c = c[:mas.start()]
                    m2 = re.search(r'\b(?:from|on|in|out\s+of)\s+(.+?)\s+(?:to|into|over\s+to)\s+(.+?)$', c, re.I)
                if m2:
                    frm = chain_market(m2.group(1))[0]
                    to_mk = chain_market(m2.group(2))[0]
                    if to_mk:
                        sinks.append({'op': 'lend', 'mk': to_mk, 'amount': ('rest', None)})
                    elif CHAIN_PERPS.search(m2.group(2)):      # "move my usdc from suilend main to my perps account"
                        sinks.append({'op': 'perps', 'amount': ('rest', None)})
                    elif single_move and re.match(r'(?:my\s+|the\s+)?wallet\b', m2.group(2).strip(), re.I):   # "move 5 usdc from navi to my wallet": a
                        sinks.append({'op': 'keep', 'amount': ('rest', None)})   # withdrawal (it went to the AI; its start choice too, 2026-11-27)
                else:                                # "move my margin to navi": from the perps account
                    m3 = re.search(r'^(.*?)%s\s+(.+?)$' % _DEST_TO, c, re.I)
                    if m3 and CHAIN_PERPS.search(m3.group(1)) and chain_market(m3.group(2))[0]:
                        sinks.append({'op': 'lend', 'mk': chain_market(m3.group(2))[0], 'amount': ('rest', None)})
                        m2 = m3
            pz = c[m2.start(1):m2.end(1)] if v == 'move' and m2 else re.split(_DEST_TO, c, maxsplit=1, flags=re.I)[0]   # the source part only
            # the places said with "from" are read in the whole step: "move my usdc from cetus to navi" passed only "cetus", "move 5 usdc to
            # navi from my wallet" nothing (reviews 2 and 3)
            held = _held(c)                           # "the usdc i withdrew, lend it on navi" withdrew a lending position (review 2): it is in the wallet;
            if held:                                  # "earlier today i withdrew my usdc from suilend, send it …" is that too, whatever market it names
                cw = disp(coins[0]) if coins else 'it'   # (review 3)
                return {'text': 'If %s is in your wallet now, there is nothing to withdraw first — say what to do with it, e.g. "lend 5 %s on NAVI".'
                                % ('that %s' % cw if coins else cw, cw if coins else 'USDC')}
            # a place Kivy can't reach, said as the source, is refused before anything is read from it ("from my deepbook margin" was the
            # Aftermath account, "from my scallop account" a lending position: review 2, 2026-11-28)
            away = PERPWORDS.unknown_source(c, account_names()) if not frm else None
            if away:
                return {'text': away}
            # what stays where the money is ("… except 10", "…, leave 25 there"): never the amount (it withdrew the 10, or all of it); asked
            # as the one amount to take (review 3). A move says where it goes.
            kx = _KEEP_N.search(own_txt)
            if kx:
                kind, amt = chain_amount(own_txt[:kx.start()] + ' ' + own_txt[kx.end():])
            stay = any(_STAY.match(x) for x in clauses)
            dest = next((MKT_EXACT.get(k.get('mk')) or LEND_MKTS.get(k.get('mk')) or str(k.get('mk')).replace('fam:', '') if k['op'] == 'lend' else 'perps'
                         for k in sinks if k['op'] in ('lend', 'perps')), '') if v == 'move' else ''
            # (an amount typed is the amount, as before: "withdraw 20 usdc from perps …, leaving 20 in perps"; all, or a share that leaves
            # something else, is asked)
            asks_kept = lambda a, have, n: n is not None and kind != 'units' and (n > 0 if a == 'all' else abs(have - a - n) > 1e-6)
            if CHAIN_PERPS.search(pz) and not re.search(r'\b(?:suilend|navi|ember|matrixdock|prime|high\s*yield|lent|lending)\b', pz, re.I):
                acct = perp_account(address, fresh=True)
                if not acct.get('has'):
                    return {'text': PERPACCT.blocked_text(acct) or 'You don\'t have an Aftermath perps account, so there is no margin to withdraw.'}
                free = float(acct.get('collateral') or 0)
                if free <= 0:
                    return {'text': 'Your Aftermath perps account has no free USDC to withdraw.'}
                a = 'all' if kind in (None, 'all', 'rest') else (round(free * amt, 6) if kind == 'frac' else amt)
                if a != 'all' and a > free + 1e-9:
                    return {'text': 'Your perps account has %s USDC free — less than %s.' % (dec(free), dec(a))}
                kn = _kept(msg, clauses, 'USDC', free)   # (into lending, "… except 10" said in the move: PERPSLEND.odd asks it)
                if asks_kept(a, free, kn) and (stay or not (any(k['op'] == 'lend' for k in sinks) or 'lend' in verbs)):
                    return {'text': _keep_text(free, kn, 'USDC', 'perps', 'move' if dest else 'withdraw', dest)}
                src = {'op': 'perps_out', 'coin': 'USDC', 'amount': a, 'est': free if a == 'all' else a, 'px': 1.0}
                hand, last_mkt = 'USDC', None
                if move_to_coin and move_to_coin != 'USDC':
                    swaps.append({'to': move_to_coin}); hand = move_to_coin
                continue
            coin = coins[0] if coins else None
            # "withdraw USDC from both suilend and navi" / "from suilend, navi and ember" / "from everywhere": several withdrawals
            # of ONE coin into one transaction (2026-10-24: the NAVI half was silently dropped)
            frms, t_ = [], pz
            for _ in range(4):
                k_, t_ = chain_market(t_)
                if not k_ or k_ in ('best', 'there'):
                    break
                frms.append(k_)
            every = re.search(r'\b(?:everywhere|every\s+market|all\s+(?:my\s+)?(?:markets|protocols|places|positions))\b', pz, re.I)
            if (len(frms) >= 2 or every) and coin:
                hit = lambda r, f: r['id'] == f or (f.startswith('fam:') and r['id'].split('-')[0] == f[4:])
                many = [r for r in lent if r['coin'].lower() == coin.lower() and (every or any(hit(r, f) for f in frms))]
                if len(many) >= 2 and kind != 'units' and (_kept(msg, clauses, coin, 1.0) or 0) > 0:   # what stays, from several markets: one amount each
                    return {'text': 'Say one amount for each market ("0.1 from NAVI and 0.2 from Ember"), one amount for every market '
                                    '("0.2 USDC from NAVI and Ember" = 0.2 from each), "all" or a share ("half").'}
                if len(many) >= 2:
                    pz_src = re.sub(r'(?i)\b(?:plus|including|incl\.?|and|with|\+)\b[^,;]*?\bwallet\b', ' ', re.sub(r'0x\w+', ' ', pz))   # a wallet top-up's number is not a market's
                    if kind != 'units' and re.search(r'(?<![\w.])\d*\.?\d+(?!\s*%)', pz_src):   # a number AND "the rest / all / half":
                        return {'text': 'Say one amount for each market ("0.1 from NAVI and 0.2 from Ember"), one amount for every market '   # never re-read it
                                        '("0.2 USDC from NAVI and Ember" = 0.2 from each), "all" or a share ("half").'}               # (review 11-08 C-1)
                    if kind == 'units':
                        # a number per market ("0.1 from navi and 0.2 from ember") = those amounts; ONE number for several
                        # markets ("0.2 usdc from navi and ember") = that much from EACH (2026-11-08)
                        per = []
                        for sg in re.split(r'\s*(?:,|&|\band\b|\bplus\b)\s*', pz):
                            k2 = chain_market(sg)[0] if sg.strip() else None
                            if k2 and k2 not in ('best', 'there'):
                                nm = re.search(r'(?<![\w.])(\d*\.?\d+)(?!\s*%)', re.sub(r'0x\w+', ' ', sg))
                                per.append((k2, float(nm.group(1)) if nm else None))
                        nums = [a for _, a in per if a is not None]
                        worded = any(re.search(r'(?i)\b(?:rest|all|half|everything|remaining|remainder|third|quarter|max)\b|%', sg)
                                     for sg in re.split(r'\s*(?:,|&|\band\b|\bplus\b)\s*', pz) if chain_market(sg)[0])
                        if worded or every or len(per) != len(frms) or not nums or per[0][1] is None or len(nums) not in (1, len(per)):   # "0.1 from navi and the rest from ember" (review 11-08 C-1)
                            return {'text': 'Say one amount for each market ("0.1 from NAVI and 0.2 from Ember"), one amount for every market '
                                            '("0.2 USDC from NAVI and Ember" = 0.2 from each), "all" or a share ("half").'}
                        amts = nums * len(per) if len(nums) == 1 else nums
                        picked, exact = [], {k for k, _ in per if not k.startswith('fam:')}
                        for (k2, a2) in zip([k for k, _ in per], amts):
                            rs = [r for r in lent if r['coin'].lower() == coin.lower() and hit(r, k2) and (k2 == r['id'] or r['id'] not in exact)]
                            nm2 = LEND_MKTS.get(k2) or k2.replace('fam:', '').title().replace('Navi', 'NAVI')
                            if not rs:
                                return {'text': 'You have no %s lent on %s.' % (disp(coin), nm2)}
                            if len(rs) > 1:                    # "0.1 from navi and …": which NAVI market — one tap each (2026-11-08)
                                wm = re.search(r'(?i)\b%s\b(?!\s+(?:main|prime|high|sui|ember))' % re.escape(k2[4:] if k2.startswith('fam:') else k2), msg)
                                if not wm:
                                    return {'text': 'Your %s is on %d %s markets (%s) — which one?' % (disp(coin), len(rs), nm2, ', '.join(r['name'] for r in rs))}
                                return {'text': 'Which %s market? Your %s is on %d of them.' % (nm2, disp(coin), len(rs)),
                                        'widget': {'type': 'choose', 'options': [
                                            {'label': r['name'], 'sub': '%s %s lent' % (dec(r['lent']), disp(coin)),
                                             'ask': msg[:wm.start()] + MKT_EXACT.get(r['id'], r['name']) + msg[wm.end():]} for r in rs[:4]]}}
                            if a2 > rs[0]['lent'] + 1e-9:
                                return {'text': 'You have %s %s on %s — less than %s.' % (dec(rs[0]['lent']), disp(coin), rs[0]['name'], dec(a2))}
                            picked.append((rs[0], round(a2, 9)))
                        if len({r['id'] for r, _ in picked}) != len(picked):
                            return {'text': 'That names the same market twice — say each market once.'}
                        r0, a0 = picked[0]
                        src = {'op': 'withdraw', 'market': r0['id'], 'coin': r0['coin'], 'amount': a0, 'est': sum(a for _, a in picked),
                               'px': r0.get('px') or coin_px(r0['coin']) or 0, 'first_est': a0,
                               'more': [{'market': r['id'], 'coin': r['coin'], 'amount': a, 'est': a} for r, a in picked[1:]]}
                        hand, last_mkt = r0['coin'], None
                        if move_to_coin and move_to_coin != hand:
                            swaps.append({'to': move_to_coin}); hand = move_to_coin
                        continue
                    each = lambda r: 'all' if kind in (None, 'all', 'rest') else round(r['lent'] * amt, 9)
                    r0 = many[0]
                    src = {'op': 'withdraw', 'market': r0['id'], 'coin': r0['coin'], 'amount': each(r0),
                           'est': sum(r['lent'] if each(r) == 'all' else each(r) for r in many), 'px': r0.get('px') or coin_px(r0['coin']) or 0,
                           'more': [{'market': r['id'], 'coin': r['coin'], 'amount': each(r), 'est': r['lent'] if each(r) == 'all' else each(r)} for r in many[1:]],
                           'first_est': r0['lent'] if each(r0) == 'all' else each(r0)}
                    hand, last_mkt = r0['coin'], None
                    if move_to_coin and move_to_coin != hand:
                        swaps.append({'to': move_to_coin}); hand = move_to_coin
                    continue
            own = [str(n).lower() for x in accts if str(x.get('a')).lower() == address.lower() for n in list(x.get('n') or []) + (x.get('w') or '').split()[:1]]
            place = None if frm else _src_place(c, account_names(), own)
            if place == 'wallet':                     # "withdraw 5 usdc from my wallet and send it …": the wallet is the start (a lending position
                if not coin:                          # was used, review 2, 2026-11-28); "from slush" with Slush connected too (review 3)
                    return {'text': 'Which coin should I start with, and how much?'}
                have = spendable(coin, hold)
                a = have * amt if kind == 'frac' else (have if kind in (None, 'all', 'rest') else amt)
                if a > have + 1e-9:
                    return {'text': 'Your wallet has %s %s, not %s.' % (dec(have), disp(coin), dec(a))}
                kn = _kept(msg, clauses, coin, have)
                if asks_kept(a if kind not in (None, 'all', 'rest') else 'all', have, kn):
                    return {'text': _keep_text(have, kn, coin, 'your wallet', 'take')}
                src = {'op': 'wallet', 'coin': coin, 'amount': a if kind == 'units' else round(a, 9), 'est': a, 'px': coin_px(coin) or 0, 'pick': kind is None,
                       'max': round(have, 9)}
                hand = coin
                if move_to_coin and move_to_coin != hand:
                    swaps.append({'to': move_to_coin}); hand = move_to_coin
                continue
            if place and place.startswith('other:'):  # another connected account named as the start: Kivy works in the connected one
                return PERPWORDS.wallet_reply('from ' + place[6:])
            if place:                                 # "from my exchange", "from af…" typed some other way: never a lending position instead
                return {'text': PERPWORDS.unknown_from_text(place)}
            cands = [r for r in lent if (not coin or r['coin'].lower() == coin.lower())
                     and (not frm or frm == 'best' or (frm.startswith('fam:') and r['id'].split('-')[0] == frm[4:]) or r['id'] == frm)]
            if not cands:
                return {'text': 'You have no %s lent%s through Kivy.%s' % (disp(coin) if coin else 'coins', (' on %s' % LEND_MKTS.get(frm, frm.replace('fam:', '').title())) if frm and frm != 'best' else '',
                                                                       lent_hint(address, coin, lead=': ') if coin and frm and frm != 'best' else '')}
            if len(cands) > 1:                        # several positions fit: ask, each choice re-sends the whole chain made precise
                # some of them named in a clause with no step ("navi prime is paused, withdraw my usdc from navi", "suilend is too risky,
                # …"): to avoid or to use? Asked in words, never a choice of just those (review 2, 2026-11-28)
                said = [k for k in (chain_market(x)[0] for x, vb in zip(clauses, verbs) if not vb and not LIST_ITEM_RE.match(x)) if k not in (None, 'best', 'there')]
                named = [r for r in cands if any(r['id'] == k or (k.startswith('fam:') and r['id'].split('-')[0] == k[4:]) for k in said)]
                if named and len(named) < len(cands):
                    return say_which(cands, next(r for r in cands if r not in named))
                big = max(cands, key=lambda x: float(x['lent']))   # what stays ("… except 10", "…, leave 25 there"): the position and the amount,
                kn = _kept(msg, clauses, big['coin'], big['lent'])   # asked in words (every button withdrew the 10: review 3)
                if asks_kept('all' if kind in (None, 'all', 'rest') else -1, big['lent'], kn):
                    return {'text': say_which(cands, big)['text'].split(' Say the one')[0] + ' ' + _keep_text(big['lent'], kn, big['coin'],
                                    MKT_EXACT.get(big['id'], big['name']), 'move' if dest else 'withdraw', dest)}
                return start_choice(msg, c0, cands, address, bool(coins), m2 if v == 'move' else None)
            r = cands[0]
            a = 'all' if kind in (None, 'all', 'rest') else (round(r['lent'] * amt, 9) if kind == 'frac' else amt)
            if a != 'all' and a > r['lent'] + 1e-9:
                return {'text': 'You have %s %s lent on %s — that is less than %s.' % (dec(r['lent']), r['coin'], r['name'], dec(a))}
            kn = _kept(msg, clauses, r['coin'], r['lent'])
            if asks_kept(a, r['lent'], kn):
                return {'text': _keep_text(r['lent'], kn, r['coin'], MKT_EXACT.get(r['id'], r['name']), 'move' if dest else 'withdraw', dest)}
            src = {'op': 'withdraw', 'market': r['id'], 'coin': r['coin'], 'amount': a,
                   'est': r['lent'] if a == 'all' else a, 'px': r.get('px') or coin_px(r['coin']) or 0,
                   'pick': kind is None, 'max': r['lent']}     # no amount said: the card's picker starts at all (2026-10-24)
            hand, last_mkt = r['coin'], r['id']
            if move_to_coin and move_to_coin != hand:
                swaps.append({'to': move_to_coin}); hand = move_to_coin
            continue
        if v in ('use', 'swap') and src is None:     # the starting coin comes from the wallet
            tgt = None
            mb = re.search(r'\b(?:buy|get)\s+(?:me\s+)?(?:some\s+)?([A-Za-z]+)\b', c, re.I)          # "to buy USDC", "to get (me) vSUI", "buy X with Y"
            mt = re.search(r'\b(?:to|into|for)\s+(?:some\s+)?([A-Za-z]+)\b', c, re.I)
            if mb and (ckey(mb.group(1)) or COIN_NAMES.get(mb.group(1).lower())):
                tgt = ckey(mb.group(1)) or COIN_NAMES.get(mb.group(1).lower())
            elif mt and (ckey(mt.group(1)) or COIN_NAMES.get(mt.group(1).lower())):
                tgt = ckey(mt.group(1)) or COIN_NAMES.get(mt.group(1).lower())
            srcs = [x for x in coins if x != tgt]
            if not srcs and kind == 'units':          # "use 6 from my wallet": the only coin they hold
                held = [k for k, v in hold.items() if float(v or 0) * float(coin_px(k) or 0) >= 0.02 and k != tgt]
                if len(held) == 1:
                    srcs = held
            if len(srcs) > 1:
                return {'text': 'One starting coin per transaction, please — which one: %s?' % ' or '.join(srcs)}
            if not srcs:
                return None if v == 'swap' and not tgt else {'text': 'Which coin should I start with, and how much?'}
            coin = srcs[0]
            # "swap THAT usdc to deep…" with no USDC in the wallet but USDC lent: start from the lent coin (2026-10-24)
            mine = [r for r in lent if r['coin'].lower() == coin.lower()]
            if mine and not re.search(r'\bwallet\b', c, re.I) and (spendable(coin, hold) * float(coin_px(coin) or 0) < 0.01 or re.search(r'\b(?:that|lent)\b', c, re.I)):
                if len(mine) > 1:
                    after = msg[msg.find(c) + len(c):].lstrip(' ,;') if c in msg else ''
                    tail = re.sub(r'^.*?\b(?:to|into|for)\s+', 'swap it to ', c, count=1, flags=re.I) if tgt else ''
                    return {'text': 'Your %s is lent on %d markets. Which one should I use?' % (disp(coin), len(mine)),
                            'widget': {'type': 'choose', 'options': [{'label': '%s on %s' % (disp(coin), r['name']), 'sub': '%s lent' % dec(r['lent']),
                                                                      'ask': ', '.join(x for x in ('withdraw all %s from %s' % (coin, r['name']), tail, after) if x)} for r in mine]}}
                r = mine[0]
                a = 'all' if kind in (None, 'all', 'rest') else (round(r['lent'] * amt, 9) if kind == 'frac' else amt)
                if a != 'all' and a > r['lent'] + 1e-9:
                    return {'text': 'You have %s %s lent on %s — that is less than %s.' % (dec(r['lent']), r['coin'], r['name'], dec(a))}
                src = {'op': 'withdraw', 'market': r['id'], 'coin': r['coin'], 'amount': a,
                       'est': r['lent'] if a == 'all' else a, 'px': r.get('px') or coin_px(r['coin']) or 0, 'pick': kind is None, 'max': r['lent']}
                hand, last_mkt = r['coin'], r['id']
                if tgt and tgt != hand:
                    swaps.append({'to': tgt}); hand = tgt
                continue
            if kind is None and re.search(r'\b(?:the\s+rest|remainder|what(?:\'s|\s+is)\s+left)\b', msg, re.I):
                kind, amt = 'all', 1.0                   # "take my sui, send half … and lend the rest": all of it (2026-10-23)
            pick = False
            if kind in (None, 'rest') or (kind == 'frac' and not re.search(r'\bhalf\b|%', c)):
                kind, amt, pick = 'all', 1.0, True       # no amount said: the card opens at the max with an amount picker (2026-10-24)
            have = spendable(coin, hold)
            a = have * amt if kind == 'frac' else (have if kind == 'all' else amt)
            src = {'op': 'wallet', 'coin': coin, 'amount': round(a, 9), 'est': a, 'px': coin_px(coin) or 0, 'pick': pick, 'max': round(have, 9)}
            hand = coin
            if tgt and tgt != coin:
                swaps.append({'to': tgt}); hand = tgt
            continue
        if src is None:
            return None                              # a chain must start with a coin; not ours
        if v == 'swap':
            mt = re.search(r'\b(?:to|into|for)\s+(?:some\s+)?([A-Za-z]+)\b', c, re.I)
            mb = re.search(r'\bbuy\s+([A-Za-z]+)\b', c, re.I)
            word = (mb.group(1) if mb else None) or (mt.group(1) if mt else None) or (coins[-1] if coins else None)
            tgt = (ckey(word) or COIN_NAMES.get(str(word).lower())) if word else None
            if not tgt:
                return {'text': 'Which coin should I swap it into?'}
            part = (kind == 'frac' and amt < 1 - 1e-9) or (kind == 'units' and not (not swaps and isinstance(src.get('amount'), (int, float))
                                                                                    and abs(float(src['amount']) - amt) < 1e-9))
            if part or any(k['amount'][0] in ('units', 'frac') for k in sinks):   # "withdraw all my margin, swap half to sui …" swapped ALL of it; "send 10 to
                return {'text': PERPWORDS.mid_swap_text(disp(hand))}   # alice.sui, swap the rest to sui" sent 10 SUI — every step after a swap is in the new coin (C5)
            if tgt != hand:
                if len(swaps) >= 2:
                    return {'text': 'At most two swaps in one transaction — please split it.'}
                swaps.append({'to': tgt}); hand = tgt
            continue
        if v == 'lend' and _TOPUP_CL.match(c):     # "… and add (another) 5 usdc from my wallet, then lend it all on navi": a top-up of the start (read
            continue                                  # below by the same pattern), never a lend on the best market (reviews 2 and 3, 2026-11-28)
        if (v == 'lend' or (v == 'use' and src)) and CHAIN_PERPS.search(c) \
                and not re.search(r'\b(?:from|out\s+of)\s+(?:my\s+|the\s+)?(?:aftermath\s+)?(?:perps?|perpetuals?|futures|margin|aftermath)\b', c, re.I):
            # "deposit into aftermath as margin", "use it as margin"; never "lend it on navi from perps" (the perps account is where it comes
            # from: it was "withdraw from navi, deposit into perps", review 2, 2026-11-28)
            sinks.append({'op': 'perps', 'amount': (kind, amt) if kind in ('frac', 'units') else ('rest', None)})
            continue
        if v == 'lend' and _AT_RATE.search(c):     # "… lend it on navi at 9%" lent 9% of it (review 3): a rate, and Kivy sets none
            return {'text': _RATE_TEXT}
        if v == 'lend':
            up = None if mk else PERPWORDS.unknown_place(c, lambda w: bool(ckey(w) or lend_token(w) or COIN_NAMES.get(w.lower())))
            if up:                                    # "put it in futures" was lent on the best market (scan 2026-11-14 C1): ask where
                return {'text': PERPWORDS.unknown_place_text(up)}
            sinks.append({'op': 'lend', 'mk': mk or 'best', 'amount': (kind, amt), 'said': coins})
            continue
        if v == 'send':
            sends = chain_sends(c)
            if not sends:
                return {'text': 'Which address or .sui name should I send it to? (I always show the full address before you approve.)'}
            if len(sends) == 1:
                sends = [(kind, amt, sends[0][2], '')]   # one recipient: the clause's own amount, market words cut out
            elif re.search(r'\beach\b', c, re.I) and sends[0][0] not in ('units', 'frac'):
                return {'text': '"Each" needs an amount, e.g. "send 0.1 %s each to %s".' % (disp(hand), ' and '.join(x[2] if not ADDR_RE.match(x[2]) else x[2][:6] + '…' + x[2][-4:] for x in sends))}
            for sk, sa, who, seg in sends:            # "send 0.2 usdc to A and 0.1 usdc to B": one step per recipient (2026-10-25)
                if sk is None and len(sends) > 1:     # (one recipient with no amount takes the rest, as before)
                    return {'text': 'Give each recipient an amount, e.g. "0.2 %s to A and 0.1 %s to B", or "0.1 %s each to A and B".' % ((disp(hand),) * 3)}
                oc = [x for x in chain_coins(seg)[0] if x != hand]
                if oc:
                    return {'text': 'Every send in one plan is in the coin in hand here (%s). Send the %s in its own request.' % (disp(hand), disp(oc[0]))}
                to = resolve_recipient(who)
                if not to:
                    return {'text': 'I couldn\'t find %s. Give a full 0x… address or a .sui name that exists.' % who}
                if payee_refusal(to, who):           # an address no one can own (2026-11-26): never a step of a plan — perps sends too
                    return {'text': payee_refusal(to, who)}
                if to == address.lower():
                    return {'text': '%s…%s is your own wallet — sending there moves nothing. Remove it and ask again.' % (address[:6], address[-4:])}
                sinks.append({'op': 'send', 'to': to, 'name': who, 'amount': (sk, sa),
                              'said': [x for x in chain_coins(AM.RCPT_ALL_RE.sub(' ', seg or c))[0]]})   # the coin typed for this send (C5)
            continue
        if v == 'keep':
            sinks.append({'op': 'keep', 'amount': (kind if kind else 'rest', amt), 'said': coins})
            continue
    if src is None:
        return None
    for k in sinks:                                   # "…, send $3 of it to bob.sui" sent 3 SUI: dollars on a step that moves a coin that is
        if isinstance(k['amount'][1], AM.Dollars) and k['op'] != 'perps' and AM.dollars_ask(msg, k['amount'][1], hand, coin_px(hand)):
            return AM.dollars_ask(msg, k['amount'][1], hand, coin_px(hand))   # not a dollar coin -> asked, in coins (round 2, 2026-11-16)
    if isinstance(src.get('amount'), AM.Dollars) and AM.dollars_ask(msg, src['amount'], src['coin'], coin_px(src['coin'])):
        return AM.dollars_ask(msg, src['amount'], src['coin'], coin_px(src['coin']))
    if len(sinks) > 4:
        return {'text': 'A plan can end in at most 4 steps — split it into two.'}
    if (src['op'] == 'perps_out' or src.get('more')) and not sinks:
        sinks.append({'op': 'keep', 'amount': ('rest', None)})       # "withdraw from aftermath and swap to sui" / "…from suilend and navi": it comes home
    if not sinks and len(swaps) <= 1:
        return None                                  # withdraw-then-swap / a plain swap: their own cards (with a slider) do it
    if not sinks:
        sinks.append({'op': 'keep', 'amount': ('rest', None)})
    # amounts: "all"/none on the last step = the rest; a lone step takes everything — unless an amount was typed on it: "withdraw
    # 100 usdc from navi and send 50 to bob.sui" sent all 100 (review scan R1, 2026-11-15). AM.lone_step says what the typed amount means.
    if len(sinks) == 1:
        a0 = sinks[0]['amount']
        how, val = AM.lone_step(src, sinks[0], swaps, disp(hand))
        if how == 'refuse':
            return {'text': val}
        if how == 'start':                            # no start amount typed: start with exactly what the step needs
            src.update(amount=round(val, 9), est=val, pick=False)
            sinks[0]['amount'] = ('rest', None)
        elif how == 'keep':                           # the typed amount (or share) stands; the rest stays in the wallet
            sinks.append({'op': 'keep', 'amount': ('rest', None)})
        elif how == 'swap':                           # "…then lend 3 usdc": 3, the rest stays in the wallet (review P-23)
            try:
                est = float(src.get('est') or 0) * float(src.get('px') or 0) / float(coin_px(hand) or 0)
            except Exception:
                est = 0
            if est and float(a0[1]) > est * 0.98:
                return {'text': 'That swap gives about %s %s — not enough to %s %s. Say "%s it" for all of it, or a smaller amount.' % (dec(est), disp(hand), sinks[0]['op'], dec(a0[1]), sinks[0]['op'])}
            sinks.append({'op': 'keep', 'amount': ('rest', None)})
        else:
            sinks[0]['amount'] = ('rest', None)
    for i, k in enumerate(sinks):
        if k['amount'][0] in (None, 'all') and i == len(sinks) - 1:
            k['amount'] = ('rest', None)
        elif k['amount'][0] in (None, 'all'):        # (the move-in reading: no example, no money verb: a short reply is never read back)
            return {'text': MOVEIN_EACH if (mvin or mvin_units) else 'How should I split it between the steps? For example "lend half … and send the rest …".'}
    if src and src.get('op') == 'perps_out' and any(k['op'] == 'perps' for k in sinks):
        return {'text': 'That USDC is already in your perps account.'}
    if any(k['op'] == 'perps' for k in sinks):
        if sum(1 for k in sinks if k['op'] == 'perps') > 1:
            return {'text': 'One perps deposit per transaction, please.'}
        if hand != 'USDC':
            if swaps:                                 # "withdraw 20 usdc, swap to sui and put it in perps": the swap typed makes SUI, margin is USDC (scan #112)
                return {'text': PERPWORDS.swapped_not_usdc_text(disp(hand), len(sinks) > 1 or any(chain_market(x)[0] not in (None, 'best', 'there')
                                                                                                  for x in clauses[1:] if CHAIN_PERPS.search(x)))}
            if len(swaps) >= 2:
                return {'text': 'Perps margin is USDC, and that would need a third swap. Please split it.'}
            swaps.append({'to': 'USDC'}); hand = 'USDC'      # margin is USDC: swap to it first
        pk = next(k for k in sinks if k['op'] == 'perps')
        later = sinks[sinks.index(pk) + 1:]
        others = [k for k in sinks if k is not pk]
        if pk['amount'][0] == 'rest' and later:             # "deposit it into perps, then lend": nothing would be left to lend
            return {'text': 'Once it is in your perps account there is nothing left for the next step. Say how to split it, '
                            'e.g. "lend half on NAVI and put the rest into perps".'}
        if pk['amount'][0] == 'frac':                         # "half into perps, lend the rest": the perps step takes the rest instead
            rest = [k for k in others if k['amount'][0] == 'rest']
            if rest:
                fixed = sum(k['amount'][1] for k in others if k['amount'][0] == 'frac')
                rest[0]['amount'] = ('frac', round(max(1 - pk['amount'][1] - fixed, 0), 6))
                if rest[0]['amount'][1] <= 0:
                    return {'text': 'Those shares add up to more than everything.'}
            elif others and not (all(k['amount'][0] == 'frac' for k in others)
                                 and abs(pk['amount'][1] + sum(k['amount'][1] for k in others) - 1) < 1e-6):   # "half into perps, half lent": all of it
                return {'text': 'Say where the rest goes, e.g. "half into perps and lend the rest on NAVI".'}
        elif pk['amount'][0] == 'units' and others:
            # "take 0.2 usdc, put 0.1 into perps and lend the rest": from a known start the other part is what perps leaves
            rest = [k for k in others if k['amount'][0] == 'rest']
            said = float(src['amount']) if src and src.get('op') in ('wallet', 'withdraw') and not swaps and not src.get('more') \
                and isinstance(src.get('amount'), (int, float)) and not re.search(r'\b(?:plus|including|together\s+with|along\s+with|as\s+well\s+as)\b', msg, re.I) else None   # a typed withdrawal too (C10)
            if said and not src.get('summed') and not any(abs(float(x) - said) < 1e-12 for x in re.findall(r'(?<![\w.])\d*\.?\d+', msg)):
                said = None                                    # only a start the user typed (or the sum of the parts typed), never a balance filled in for them
            if not rest and said and others and all(k['amount'][0] == 'units' for k in others) \
                    and abs(said - pk['amount'][1] - sum(k['amount'][1] for k in others)) < 1e-9:
                pass                                           # "send 5 usdc to alice.sui, deposit 20 usdc to perps": every part typed, perps takes exactly its 20 (C10)
            elif len(rest) == 1 and said and all(k['amount'][0] in ('units', 'rest') for k in others):
                left = said - pk['amount'][1] - sum(k['amount'][1] for k in others if k['amount'][0] == 'units')
                if left <= 1e-12:
                    return {'text': 'Those amounts add up to more than the %s %s you start with.' % (dec(said), disp(src['coin']))}
                rest[0]['amount'] = ('units', round(left, 9))
            elif AM.all_then_fixed(src, pk, others, src.get('est'), swaps) is not None:
                kept = AM.all_then_fixed(src, pk, others, src.get('est'), swaps)   # all out, the typed amount to perps, the rest stays in the wallet
                if kept > 0:
                    rest[0]['amount'] = ('units', kept)
                else:
                    sinks = others = []                   # the typed amount is the whole position: everything goes to perps
            elif src and src.get('op') == 'withdraw' and src.get('amount') == 'all' and not src.get('more') and len(rest) == 1:
                return {'text': PERPWORDS.exact_start_text(dec(src['est']), disp(src['coin']), LEND_MKTS.get(src['market'], src['market']), dec(pk['amount'][1]))}   # (C10)
            else:
                return {'text': 'With other steps, give the perps deposit as a share ("half") or make it the last step ("the rest into perps").'}
        sinks = others + [pk]                                  # Aftermath appends its deposit, so it goes last and takes the rest
        if pk['amount'][0] == 'units' and not others and src and src.get('op') == 'wallet' and not swaps and abs(float(src['amount']) - pk['amount'][1]) > 1e-9:
            return {'text': 'Start with exactly the amount for perps, e.g. "take %s USDC from my wallet and put it into perps".' % dec(pk['amount'][1])}
        pk['amount'] = ('rest', None)
        try:
            pa = perp_account(address)
            if not pa.get('has'):
                return {'text': PERPACCT.blocked_text(pa) or 'You don\'t have an Aftermath perps account yet. Say "open perps account" first, then ask again.'}
        except Exception:
            pass
    for k in sinks:                                   # "swap to sui, send 10 usdc to alice.sui" sent 10 SUI: every step after the swaps (and the swap
        bad_c = [x for x in k.get('said') or [] if x != hand]   # to USDC that perps margin needs) is in the coin in hand at the end (C5)
        if bad_c:
            return {'text': PERPWORDS.after_swap_text(k['op'], disp(hand), disp(bad_c[0]), bool(swaps))}
    if sum(1 for k in sinks if k['amount'][0] == 'rest') > 1:
        return {'text': 'Only one step can take "the rest" — give the others an amount.'}
    # "take 0.2 sui from my wallet, lend 0.1 on navi, keep the rest": the kept part never leaves the wallet — start with only what is
    # used and drop the keep step (2026-11-08). Withdrawals, swaps, top-ups and picker cards are left as they are.
    kk = [k for k in sinks if k['op'] == 'keep']
    if src and src.get('op') == 'wallet' and not swaps and not src.get('pick') and not src.get('plus') and len(kk) == 1 \
            and len(sinks) > 1 and not any(k['op'] == 'perps' for k in sinks) and isinstance(src.get('amount'), (int, float)) \
            and not (kk[0]['amount'][0] == 'rest' and kk[0]['amount'][1]):   # "keep the remaining 0.5": its arithmetic is checked below
        tot = float(src['amount'])
        sz = lambda k, fx: tot * k['amount'][1] if k['amount'][0] == 'frac' else k['amount'][1] if k['amount'][0] == 'units' else max(tot - fx, 0)
        fx0 = sum(sz(k, 0) for k in sinks if k['amount'][0] != 'rest')
        others = [k for k in sinks if k is not kk[0]]
        sizes = [sz(k, fx0) for k in others]
        if fx0 <= tot * 1.0001 and sum(sizes) > 0 and all(z > 0 for z in sizes):   # amounts over the start: left for the check below to refuse
            for k, z in zip(others, sizes):
                k['amount'] = ('units', round(z, 9))
            others[-1]['amount'] = ('rest', None)
            src['amount'] = src['est'] = round(sum(sizes), 9)
            sinks = others
    # "…including my remaining USDC in wallet": add the wallet's own coins of the same kind (2026-10-21)
    # (+ "and add 5 usdc from my wallet" / "top it up with …" by the one top-up pattern, "… with my wallet usdc": reviews 2 and 3, 2026-11-28 —
    # a lend on the best market, and nothing; "with my wallet usdc as backup / for gas", "… with my wallet address" are no top-up)
    pm = _TOPUP_RE.search(msg) \
        or re.search(r'\b(including|incl\.?|plus|together\s+with|along\s+with|as\s+well\s+as|and\s+also|also\s+(?:add|use|put))\b(.{0,50}?)\bwallet\b', msg, re.I) \
        or re.search(r'\b(and|with)\s+((?:all\s+)?(?:of\s+)?(?:my|the)\s+(?:remain\w*\s+|rest\s+of\s+|other\s+|leftover\s+|wallet\s+)?\w*\s*(?:in|from)\s+(?:my\s+)?)wallet\b', msg, re.I) \
        or next((x for x in re.finditer(r"\b(with|plus)\s+((?:all\s+)?(?:of\s+)?(?:my|the)\s+)wallet(?:'s)?(?=\s+([a-z]{2,10})\b)", msg, re.I)
                 if (ckey(x.group(3)) or COIN_NAMES.get(x.group(3).lower())) and not re.match(
                     r"\s+[a-z]{2,10}\s+(?:as\s+(?:a\s+|my\s+)?(?:backup|fallback|reserve|buffer|cushion)|for\s+(?:gas|fees?))\b", msg[x.end():], re.I)), None)
    if pm and src['op'] == 'dust':
        return {'text': 'Sweep the dust on its own first, then add wallet coins in a second request.'}
    if pm and src['op'] == 'wallet':
        return {'text': 'That\'s your wallet twice — say it as one amount, e.g. "use 15 %s from my wallet, then …".' % disp(src['coin'])}
    if pm and src['op'] in ('withdraw', 'perps_out') and src.get('pick') and re.search(r'\bsome\b', msg, re.I):   # "withdraw some … plus 5 from my wallet": a picker can't show both parts
        return {'text': 'How much should I start with? Say a number, "half" or "all".'}
    if pm and src['op'] in ('withdraw', 'perps_out'):
        after = re.match(r'\s*([A-Za-z]{2,10})', msg[pm.end():])
        said = [ckey(w) for w in re.findall(r'[A-Za-z]{2,10}', pm.group(2)) + ([after.group(1)] if after else []) if ckey(w)]
        if re.search(r'\bsome\b', pm.group(2), re.I) and not re.search(r'\d', pm.group(2)):
            have0 = spendable(src['coin'], hold)
            return {'text': 'How much %s should I add from your wallet? You have %s.' % (disp(src['coin']), dec(have0)),
                    'widget': {'type': 'choose', 'options': [{'label': l, 'ask': re.sub(r'(?i)\bsome\b', v, msg, count=1)}
                                                             for l, v in (('Half (%s)' % dec(have0 / 2), dec(have0 / 2)), ('All (%s)' % dec(have0), 'all'))]}}
        if said and said[0] != src['coin']:
            return {'text': 'I can add your wallet\'s %s only if it\'s the same coin as the withdrawal (%s). Swap it first, or say it as two steps.' % (disp(said[0]), disp(src['coin']))}
        have = spendable(src['coin'], hold)
        nm = AM.first(pm.group(2))
        if nm is None and any(k['op'] == 'send' for k in sinks) and not re.search(r'\b(?:all|everything|entire|whole|max|remain\w*|rest|leftover)\b', pm.group(2), re.I):
            return {'text': 'How much %s should I add from your wallet to the send? You have %s — say it as a number, e.g. "… plus 5 %s from my wallet".'
                            % (disp(src['coin']), dec(have), disp(src['coin']))}   # never all of the wallet to someone else unasked (review 3)
        plus = nm if nm is not None else have
        if plus <= 0:
            return {'text': 'Your wallet has no %s to add.' % disp(src['coin'])}
        if plus > have + 1e-9:
            return {'text': 'Your wallet has %s %s — less than %s.' % (dec(have), disp(src['coin']), dec(plus))}
        why = spend_check(src['coin'], plus, address)
        if why:
            return {'text': why}
        src['plus'] = round(plus, 9)
        src['est'] = float(src['est'] or 0) + plus
    # estimates for the card: the swap router's real quote for each swap, the same route the transaction will use (2026-10-24:
    # a price-based guess minus 0.3% showed 9.922 USDsui for 9.951 USDC, then 9.949 arrived). Prices only if the router can't answer.
    est, px, cur = src['est'], src['px'], src['coin']
    for s in swaps:
        p2 = coin_px(s['to']) or 0
        try:
            s['est'] = float(swap_quote(cur, s['to'], est)['out']) if est > 0 else 0
        except Exception:
            s['est'] = est * px / p2 if p2 else 0
        est, px, cur = s['est'], p2, s['to']
    for k in sinks:
        if k['op'] == 'lend':
            rows = lend_rows_for(hand)
            m = k['mk']
            if m == 'there':
                m = last_mkt
            if m and m.startswith('fam:'):
                pk = fam_pick(rows, m[4:])           # the protocol's main market first, like the one-step card (review P-13)
                m = pk['market'] if pk else None
            elif m == 'best':
                m = rows[0]['market'] if rows else None
            row = next((r for r in rows if r['market'] == m), None)
            if not row:
                where_ok = [LEND_MKTS.get(r['market'], r['name']) for r in lend_rows_for(hand)]
                if src['op'] == 'withdraw' and hand == src['coin'] and len(lend_rows_for(hand)) == 1 and lend_rows_for(hand)[0]['market'] == src['market']:
                    return {'text': '%s can only be lent on %s, where it already is. To move it, swap it on the way, e.g. "... as USDC".' % (disp(hand), where_ok[0])}
                # name the market, and offer the ones that do list it — the same request, that market swapped in (2026-10-24)
                want = k['mk'] if k['mk'] not in ('there', 'best') else (m or '')
                wname = LEND_MKTS.get(want) or (want[4:].title().replace('Navi', 'NAVI') if want.startswith('fam:') else 'that market')
                pat = dict(MKT_PHRASES).get(want)
                spans = list(re.finditer(r'\b(?:%s)\b' % pat, msg, re.I)) if pat else []
                def _res(x):                                  # where another lend step of this request goes
                    mk2 = x.get('mk') or ''
                    if mk2.startswith('fam:'):
                        return (fam_pick(lend_rows_for(hand), mk2[4:]) or {}).get('market')
                    return mk2
                used = {_res(x) for x in sinks if x is not k and x.get('op') == 'lend'}
                opts = []
                if spans:
                    sp = spans[-1]                            # the last mention: where the money goes, not where it comes from
                    for r in [r for r in lend_rows_for(hand) if r['market'] not in used][:3]:
                        nm = MKT_EXACT.get(r['market'], LEND_MKTS.get(r['market'], r['name']))
                        opts.append({'label': 'Use %s instead' % LEND_MKTS.get(r['market'], r['name']), 'sub': '%.2f%% a year' % float(r.get('total_apr') or 0),
                                     'ask': msg[:sp.start()] + nm + msg[sp.end():]})
                return {'text': PAUSED.where_else(disp(hand), want.replace('fam:', ''), wname, ', '.join(where_ok), tail='It can be lent on') if where_ok
                        else '%s can\'t be lent on any market Kivy supports — it can only be kept in your wallet.' % disp(hand),
                        'widget': {'type': 'choose', 'options': opts} if opts else None}
            if src['op'] == 'withdraw' and row['market'] == src['market'] and hand == src['coin'] and not src.get('more') \
                    and len([x for x in sinks if x.get('op') in ('lend', 'send', 'keep', 'perps')]) == 1:   # part of a split may stay where it is
                return {'text': 'That is where your %s already is.' % disp(hand)}
            k['market'], k['apr'] = row['market'], round(float(row['total_apr']), 2)
    fixed = 0.0
    for k in sinks:
        kd, a = k['amount']
        k['est'] = est * a if kd == 'frac' else a if kd == 'units' else None
        fixed += k['est'] or 0
    if fixed > est * 1.0001:
        return {'text': 'Those amounts add up to %s %s, but you\'d have about %s. Try smaller amounts.' % (dec(fixed), hand, dec(est))}
    for k in sinks:
        if k['est'] is None:
            k['est'] = max(est - fixed, 0)
            said = k['amount'][1] if k['amount'][0] == 'rest' else None
            if said and abs(k['est'] - said) > max(said * 0.02, 1e-6):   # "send the remaining 10" but only 3 would be left
                return {'text': 'After the other steps you would have about %s %s left, not %s. Check the amounts.' % (dec(k['est']), disp(hand), dec(said))}
    # limits (testing phase): what leaves the wallet at the start, and every send to someone else
    if src['op'] == 'wallet':
        why = spend_check(src['coin'], src['amount'], address)
        if why:
            return {'text': why}
    for k in sinks:
        if k['op'] == 'send' and cap_usd() and (k['est'] or 0) * (px or 0) > cap_usd() * 1.0001:
            return {'text': "That send is about $%.2f, over my $%.0f limit per send. Try a smaller amount." % (k['est'] * px, cap_usd())}
    spec = {'source': dict({k: src[k] for k in ('op', 'coin', 'amount', 'market', 'plus', 'types') if k in src},
                           **({'more': [{k: x[k] for k in ('market', 'coin', 'amount')} for x in src['more']]} if src.get('more') else {})),
            'swaps': [{'to': s['to']} for s in swaps],
            'sinks': [dict({'op': k['op'], 'amount': ({'rest': True} if k['amount'][0] == 'rest' else
                                                      {'frac': k['amount'][1]} if k['amount'][0] == 'frac' else {'units': k['amount'][1]})},
                           **({'market': k['market']} if k['op'] == 'lend' else {}), **({'to': k['to']} if k['op'] == 'send' else {}))
                      for k in sinks]}
    return chain_card(spec, src, swaps, sinks, hand)


def chain_card(spec, src, swaps, sinks, hand):
    """The step-by-step card: what happens, in order, with estimates. One approval for all of it."""
    steps = []
    if src['op'] == 'wallet':
        steps.append({'icon': 'wallet', 'coin': src['coin'], 'title': 'Take %s %s from your wallet' % (dec(src['amount']), disp(src['coin'])),
                      'q': src['amount'], 'tt': 'Take {q} %s from your wallet' % disp(src['coin'])})
    elif src['op'] == 'dust':
        steps.append({'icon': 'swap', 'coin': src['coin'], 'title': 'Sweep %d dust coin%s into %s' % (len(src['types']), '' if len(src['types']) == 1 else 's', disp(src['coin'])),
                      'sub': '≈ %s %s · %s' % (dec(src['est']), disp(src['coin']), ', '.join(src.get('syms') or []))})
    elif src['op'] == 'perps_out':
        steps.append({'icon': 'perps', 'coin': 'USDC', 'proto': 'aftermath', 'title': 'Withdraw %s USDC from your perps account' % ('all your free' if src['amount'] == 'all' else dec(src['amount'])),
                      'sub': '≈ %s USDC · Aftermath perps margin' % dec(src['est'])})
    elif src.get('more'):                              # several markets, one coin: a withdraw step each
        for x in [{'market': src['market'], 'amount': src['amount'], 'est': src.get('first_est')}] + src['more']:
            steps.append({'icon': 'withdraw', 'coin': src['coin'], 'proto': x['market'],
                          'title': 'Withdraw %s %s from %s' % ('all your' if x['amount'] == 'all' else dec(x['amount']), disp(src['coin']), LEND_MKTS.get(x['market'], x['market'])),
                          'sub': '≈ %s %s' % (dec(x.get('est') or 0), disp(src['coin']))})
    else:
        steps.append({'icon': 'withdraw', 'coin': src['coin'], 'title': 'Withdraw %s %s from %s' % ('all your' if src['amount'] == 'all' else dec(src['amount']),
                                                                                          disp(src['coin']), LEND_MKTS.get(src['market'], src['market'])),
                      'sub': '≈ %s %s' % (dec(src['est']), disp(src['coin'])),
                      'q': src['est'], 'tt': 'Withdraw {q} %s from %s' % (disp(src['coin']), LEND_MKTS.get(src['market'], src['market'])),
                      'ts': '≈ {q} %s' % disp(src['coin'])})
    if src.get('plus'):
        steps.append({'icon': 'wallet', 'coin': src['coin'], 'title': 'Add %s %s from your wallet' % (dec(src['plus']), disp(src['coin'])),
                      'sub': 'together ≈ %s %s' % (dec(src['est']), disp(src['coin']))})
    prev = src['coin']
    for s in swaps:
        sp = round(slip_for(prev, s['to']) * 100, 3)
        steps.append({'icon': 'swap', 'coin': s['to'], 'title': 'Swap %s to %s' % (disp(prev), disp(s['to'])), 'sub': '≈ %s %s (max %g%% slippage)' % (dec(s['est']), disp(s['to']), sp),
                      'q': s['est'], 'ts': '≈ {q} %s (max %g%% slippage)' % (disp(s['to']), sp)})
        prev = s['to']
    for k in sinks:
        amt = '≈ %s %s' % (dec(k['est']), disp(hand))
        if k['op'] == 'lend':
            steps.append({'icon': 'lend', 'coin': hand, 'proto': k['market'], 'title': 'Lend %s on %s' % (amt, LEND_MKTS.get(k['market'], k['market'])),
                          'q': k['est'], 'tt': 'Lend ≈ {q} %s on %s' % (disp(hand), LEND_MKTS.get(k['market'], k['market'])),
                          'sub': '%.2f%% a year' % k['apr'] + (' · Kivy fee %g%%' % rev_lend_pct() if rev_lend_pct() else '')})
        elif k['op'] == 'perps':
            steps.append({'icon': 'perps', 'coin': 'USDC', 'proto': 'aftermath', 'title': 'Deposit %s into your perps account' % amt,
                          'q': k['est'], 'tt': 'Deposit ≈ {q} %s into your perps account' % disp(hand),
                          'sub': 'Aftermath perps margin — no position is opened'})
        elif k['op'] == 'send':
            nm = (k['name'][:6] + '…' + k['name'][-4:]) if ADDR_RE.match(k['name']) else k['name']      # the full address goes below
            steps.append({'icon': 'send', 'coin': hand, 'title': 'Send %s to %s' % (amt, nm), 'sub': 'Full address: ' + k['to'], 'full': True,
                          'q': k['est'], 'tt': 'Send ≈ {q} %s to %s' % (disp(hand), nm)})
        else:
            steps.append({'icon': 'keep', 'coin': hand, 'title': 'Keep %s in your wallet' % amt, 'q': k['est'], 'tt': 'Keep ≈ {q} %s in your wallet' % disp(hand)})
    for st in steps:                                 # every coin's own icon (haSUI, LBTC, …), not just Kivy's seven
        st['icon'] = coin_icon(st.get('coin'))
    n = len(steps)
    return {'text': 'Here is the plan: %d steps in one transaction — you approve once, and if any step fails nothing happens.' % n,
            'widget': dict({'type': 'chain', 'steps': steps, 'spec': spec, 'fee_pct': rev_fee_pct() if swaps else 0},
                           **({'pick': {'coin': src['coin'], 'max': src['max'], 'base': src['est'] if src['amount'] == 'all' else src['amount'],
                                        'px': src.get('px') or 0, 'all': src['op'] == 'withdraw'}}
                              if src.get('pick') and src.get('max') and all(k['amount'][0] != 'units' for k in sinks) else {}))}


# ── Names from the other reader modules (server split 2). The readers call each other in a cycle, so these imports come
#    last: by the time any module reads this one, all of this module's own code is defined. Each name comes from the module
#    that defines it and is held here, in this module's namespace, so the tests' S.name = fake reaches it (kivy.seam). ──
from .perps import BORROW_RE, perp_account  # noqa: E402
from .situations import (  # noqa: E402
    DUST_RE, DUST_TO_RE, REAL_COINS, STAKED_ASK, STAKED_NAMED, _mk_of, dust_coins, staked_line,
    staked_ranked)
from .wordings import _pw_coin  # noqa: E402
from .intent import ENGLISH, NEVER_FIX, PAST_LEAD  # noqa: E402
from .chainreads import ADDR_RE, COINS, NET, all_balances, ckey, coin_icon, dec  # noqa: E402
from .fallback import resolve_recipient  # noqa: E402
from .lending import (  # noqa: E402
    LEND_MKTS, coin_px, lend_positions_rows, lend_rates_all, lend_rows_for, lend_token, lent_hint, spend_check,
    spendable)
from .pieces import pieces_parse, pieces_rewrite  # noqa: E402
from .txreads import rev_fee_pct, rev_lend_pct, slip_for, swap_quote  # noqa: E402
from .sends import SEND_BRIDGE_RE, XW, xw_accounts  # noqa: E402
from .hygiene import account_names  # noqa: E402
from .readguard import GUARD_AI, read_guard  # noqa: E402
from . import stepgaps as STEPGAPS  # noqa: E402
