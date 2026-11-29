"""Perps money into lending, said in any words (2026-11-25 "2"; to-fix report of 2026-11-19).

"move my perps usdc to navi", "get my usdc out of aftermath and into suilend", "lend the usdc in my perps account on ember",
"5 usdc from perps -> navi": free margin leaves the perps account and is lent, one approval. The chain reader builds exactly that
from one wording, "withdraw usdc from aftermath then lend it on navi". Before, the other wordings opened a lend card for WALLET
usdc (or a SUI -> USDC swap when the wallet had none), dropped the lending, asked who to send to, or reached the AI, which has
no tool for it.

- af(t, names): "af" is Aftermath, where it can only be a place; "by af I mean aftermath: …". Never "cool af", "@af", "af.sui", never
  when one of the person's accounts is called af.
- rewrite(t): a WHOLE message that is one of the wordings becomes the chain reader's sentence; a message with anything else in it
  (a condition, a time, a "don't", a second job, another coin, a report, a question, a typo) is left as typed — a matched part of a
  sentence built money cards from complaints and lists (design review 2026-11-25), a fixed typo from a friend's name (third review).
  Also: the plain withdrawal without its "i need to …".
- wants(t) / ordered(t): perps USDC is plainly the OBJECT of a lend / move verb, towards lending ("lend the usdc in my perps …"); ordered:
  said as an order. Never "to my perps margin", never "my usdc is in perps" next to another job, never a report. Used only to ask.
  one_job(t): and it is the message's only money job (the AI's plan for the other one is fine).
- guard(t, out): the last look in code_answer. A card that would lend WALLET usdc for such an order becomes the choice (perps or wallet); a
  plan whose amount is not what the message says is asked (odd). Everything else stays as it was.
- net(t) / card(t): that choice, the amount kept when it is typed for that money, asked when it could not be read; card(t) is the AI's
  show_card perps_to_lending.
- timed(t): such a move with a rate to wait for.
Sends and swaps "from perps" are NOT read here: the typo fixer turned a rewritten send's "ravi.sui" into "navi.sui" (third review).
"""
# How it runs: imported by the reader modules (hygiene.py, intent.py, followup.py, sends.py) and server.py; nothing here runs on its
# own. Pure text work: no chain reads, no server state. Test: tests/test_wronganswers_20261125.py.
import re
from . import paused as PAUSED
from .perpwords import PERP_WORD

_I = re.I
_PW = PERP_WORD[:-1] + r'|trading\s+account|margin\s+account)'            # the one list of perps words (perpwords.py) + its everyday names
_PERPS = r'(?:aftermath(?:\s+(?:perps?|perpetuals?|futures|trading))?|' + PERP_WORD[3:]
_PLACE = r"(?:(?:my|the|our)\s+)?(?:%s(?:(?:'s)?\s+(?:account|acct|acc|balance))?|trading\s+account|margin\s+account)" % _PERPS
_N1 = r'(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[-\s](?:one|two|three|four|five|six|seven|eight|nine))?)'
_NUM = r'(?:\$\s?)?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\d+,\d{1,2}|\.\d+)k?(?![\w.,]*\d)(?:\s*%|\s+percent)?(?:\s*(?:usd|dollars?|bucks?)(?!c))?'
_AMT = r'(?:%s|%s(?:\s+(?:dollars?|bucks?))?|(?:a\s+)?half|(?:a|one)\s+(?:third|quarter|fifth|tenth)|two\s+thirds|three\s+quarters|all|everything|max)' % (_NUM, _N1)
_ADJ = r'(?:(?:free|spare|idle|unused|available|leftover|extra|whole|entire|total)\s+)*'
_NOUN = r'(?:usdc|margin|balance|money|funds|cash|collateral|deposit|dollars|stables?|stack|bag)'
_DET = r'(?:my|the|our)'
_G = lambda n: r'(?P<%s>%s)' % (n, _AMT)


# The money, four ways. M1 "[5 usdc of] my idle perps usdc", M2 "[5] usdc from / that's in my perps account", M2B "the usdc in my perps
# account" ("in" / "on" need my / the and no amount: "put 5 usdc in perps" goes the other way), M3 "my margin".
def _m1(n, noun_opt=False):
    return (r'(?:' + _G(n) + r'\s+(?:usdc\s+)?(?:of\s+)?)?(?:(?:all|of)\s+)*(?:' + _DET + r'\s+)?' + _ADJ + _PERPS + r"(?:\s+(?:account|acct))?(?:'s)?(?:\s+"
            + _ADJ + _NOUN + r'(?:\s+(?:usdc|balance))?)' + ('?' if noun_opt else ''))


_SRC = (r"(?:from|out\s+of|off|(?:that'?s|that\s+is|which\s+is|i\s+have|i'?ve\s+got)\s+(?:\w+ing\s+)?(?:in|on)|"
        r"(?:sitting|parked|lying|resting|stuck|idle|left|unused|free)\s+(?:in|on)|that'?s\s+(?:sitting|parked|lying|idle)\s+in)")


def _m2(n):
    return r'(?:' + _G(n) + r'\s+(?:of\s+)?)?(?:(?:all|of)\s+)*(?:' + _DET + r'\s+)?' + _ADJ + r'(?:' + _NOUN + r'\s+)?' + _SRC + r'\s+(?:' + _PLACE + r'|my\s+' + _ADJ + r'margin)'


def _m2b(n):
    return r'(?:(?P<%s>all)\s+(?:of\s+)?)?%s\s+%s%s\s+(?:in|on)\s+%s' % (n, _DET, _ADJ, _NOUN, _PLACE)


def _m3(n):                                          # "my margin", "free margin": never bare ("deposit margin on navi" may mean INTO perps)
    return (r'(?:' + _G(n) + r'\s+(?:usdc\s+)?(?:of\s+)?)?(?:of\s+)?(?:(?:my|the|our)\s+' + _ADJ + r'(?:usdc\s+)?margin|'
            r'(?:free|spare|idle|unused|available|leftover|extra)\s+(?:usdc\s+)?margin)')


# Where to: one named market, or "lending / earn / the best market".
_MARKET = (r'(?:navi(?:\s+(?:main(?:\s+market)?|prime|high\s*yield|sui\s+(?:prime|high\s*yield)))?|suilend(?:\s+(?:main(?:\s+market)?|ember|matrixdock))?|ember|matrixdock|prime|high\s*yield(?=\s+(?:market|vault)\b))'
           r'(?:\s+(?:lending\s+)?(?:market|vault|pool|lending|savings|account|lend))?')
_ANY = (r'(?:lending|lend|earn(?:ing)?|savings|(?:the\s+)?(?:best|highest|top)(?:[\s-]+paying)?\s+(?:lending\s+)?(?:market|rate|yield|place|apy|apr|option))(?:\s+market)?')
_END = r"(?![\w'’]|[.-]\w|\s+(?:wallet|rates?|page|tab|positions?|history|card|table|section|app))"
_TGT = r'(?:the\s+|my\s+)?(?:(?P<mk>' + _MARKET + r')|(?P<gen>' + _ANY + r'))' + _END
_NAMED = r'(?:the\s+|my\s+)?(?:(?P<mk>' + _MARKET + r'))' + _END
_TO = r'(?:\s+(?:over\s+|back\s+|straight\s+)?(?:into|to|onto|in\s+to)\s+|\s*(?:->|→|=>|-->)\s*)'
_ON = r'(?:\s+(?:on|in|at|for|into|to|onto|with|in\s+to|over\s+(?:to|on|at))\s+|\s*(?:->|→|=>)\s*)'
_AT = r'(?:\s+(?:on|in|at)\s+' + _TGT + r')?'
_OUT = (r'(?:move|shift|transfer|trasnfer|tranfer|trnasfer|send|bring|take|pull|get|withdraw|grab|empty|drain|unlock|release|free\s+up|unstake|cash\s+out|remove|migrate|relocate|reallocate|allocate|'
        r'rotate|roll|switch|push|drop|shove|chuck|throw|toss|dump|sweep)(?:\s+(?:out|over|back))?')
_LENDV = r'(?:lend|supply|deposit|put|park|stick|invest|stash|place|stow|save)'
_LEAD = (r'^\s*(?:(?:please|pls|plz|kindly|hey|hi|hello|yo|ok|okay|alright|so|now|just|then|and|also|kivy|yes|yeah|yep|sure|quick)\b[\s,!.:-]*)*'
         r"(?:i\s+(?:want|need|would\s+like|wanna)\s+(?:you\s+)?(?:to\s+)?|i'd\s+(?:like|love)\s+(?:you\s+)?to\s+|let'?s\s+|let\s+me\s+|help\s+me\s+(?:to\s+)?|"
         r'(?:can|could|would|will)\s+(?:you|u)\s+(?:please\s+|pls\s+|kindly\s+)?|go\s+ahead\s+and\s+|please\s+|just\s+)*')
_TAIL = (r'(?:[\s,]*(?:please|pls|plz|thanks|thank\s+you|thx|ty|now|right\s+now|rn|today|asap|for\s+me|ok|okay|kivy|mate|bro|'
         r'in\s+one\s+(?:go|transaction|tx|approval|step)|all\s+(?:at\s+once|together))\b)*[\s.!?]*$')
_PRON = r'(?:it|that|them|the\s+(?:usdc|money|lot)|it\s+all|all\s+of\s+it|everything)'
_AND_LEND = r'\s*(?:,|;|&|\+|\band\b|\bthen\b|\band\s+then\b)\s*(?:then\s+)?(?:go\s+)?(?:lend|supply|deposit|put|park|stick|invest|earn)(?:\s+' + _PRON + r')?'
_OR = lambda *xs: '(?:' + '|'.join(xs) + ')'


def _templates():
    """Every wording, as whole-message patterns."""
    out = []
    add = lambda p: out.append(re.compile(_LEAD + p + _TAIL, _I))
    for mk in (_m1, _m2, _m2b, _m3):
        # clear: "my perps usdc", "usdc from perps". Not clear: "my usdc in perps" ("put my usdc in perps to earn" goes INTO perps), "my
        # margin" ("put my margin to work" may be a trade): those two only towards a named market, or behind a lend verb
        a, clear = mk('a'), mk in (_m1, _m2)
        add(_OUT + r'\s+' + a + _TO + (_TGT if clear else _NAMED))       # move my perps usdc to navi
        add(_LENDV + r'\s+' + a + _ON + _TGT if clear else (r'(?:lend|supply)' if mk is _m2b else _LENDV) + r'\s+' + a + _ON + _NAMED)   # lend my perps usdc on navi
        add(_OUT + r'\s+' + a + r'\s+to\s+' + (r'(?:lend|put|supply|earn)' if clear else r'(?:lend|supply)') + r'(?:\s+it)?' + _AT)   # pull usdc from perps to lend on suilend
        add(a + _TO + _NAMED)                                            # 5 usdc from perps to navi
        add(r'use\s+' + a + r'\s+(?:to\s+(?:lend|supply)|for\s+lending)(?:\s+it)?' + _AT)
        if clear:
            add(r'use\s+' + a + r'\s+to\s+earn' + _AT)
            add(r'(?:put|get)\s+' + a + r'\s+(?:to\s+work|working|earning|lent(?:\s+out)?)' + _AT)
            add(r'(?:make|let|have)\s+' + a + r'\s+earn(?:\s+(?:interest|yield|something))?' + _AT)
        if mk is not _m2b:
            add(r'(?:lend|supply)(?:\s+out)?\s+' + a)                   # lend my perps usdc ("lend the usdc in perps": is it there, or going there?)
        if mk is _m1:
            add(r'(?:earn(?:\s+(?:some\s+)?(?:yield|interest))?|get\s+(?:some\s+)?(?:yield|interest))\s+(?:on|with|from)\s+' + a + _AT)
    add(r'(?:unlock|release|empty|drain|unstake|get)\s+' + _OR(_m1('a1'), _m2('a2'), _m3('a3')) + r'(?:\s+out)?' + _AND_LEND + r'\s+(?:on|in|into|to|at)\s+' + _TGT)
    add(r'(?:unlock|release|empty|drain|unstake|get)\s+' + _OR(_m1('a1'), _m2('a2'), _m3('a3')) + r'(?:\s+out)?' + _AND_LEND.replace('lend|supply|deposit|put|park|stick|invest|earn', 'lend|supply'))
    add(r'(?:empty|drain|unlock|release)\s+' + _PLACE + _TO + _TGT)
    add(r'(?:from\s+)?' + _PLACE + _TO + _NAMED)                         # perps to suilend · aftermath -> navi
    add(_G('a') + r'\s+(?:usdc\s+)?' + _PLACE + r'\s*(?:->|→|=>)\s*' + _TGT)
    add(r'(?:(?:move|shift|transfer|send|get|withdraw)\s+)?(?:' + _G('a') + r'\s+)?(?:my\s+)?usdc\s*:?\s+' + _PLACE + r'\s*(?:->|→|=>)\s*' + _TGT)
    add(_LENDV + r'\s+(?:' + _G('a') + r'\s+)?(?:(?:my|the)\s+)?(?:usdc\s+|money\s+)?(?:on|in|into|to|at)\s+' + _TGT
        + _OR(r'\s+(?:from|out\s+of)\s+' + _PLACE, r'\s+(?:from|out\s+of|using|with)\s+' + _OR(r'my\s+(?:free\s+|idle\s+|spare\s+)?margin', r'(?:my\s+|the\s+)' + _ADJ + _PERPS + r'\s+' + _NOUN)))   # lend 5 usdc on navi from perps
    add(_LENDV + r'\s+(?:on|in|into|to)\s+' + _TGT + r'[\s,:]+' + _OR(_m1('a1'), _m2('a2')))        # lend on navi my perps usdc
    add(r'(?:(?:on|in|into|to)\s+)?' + _TGT + r'\s*[:,]\s*(?:lend|supply|deposit|put|park)\s+' + _OR(_m1('a1'), _m2('a2')))   # on suilend, lend the usdc that's in my perps
    add(r'(?:on|in)\s+' + _TGT + r'\s*[:,]\s*(?:lend|supply)\s+' + _m2b('a'))                    # never "navi: put my usdc in perps" (it goes INTO perps)
    add(r'from\s+' + _PLACE + r'\s*,?\s*(?:lend|supply|deposit|put)\s+(?:' + _G('a') + r'\s*)?(?:(?:my|the)\s+)?(?:usdc\s+)?(?:on|in|into|to|at)\s+' + _TGT)
    add(r'(?:lend|supply)\s+from\s+' + _PLACE + r'(?:\s+' + _G('a') + r'(?:\s+usdc)?)?(?:\s+(?:on|in|into|to|at)\s+' + _TGT + r')?')
    add(_LENDV + r'\s+from\s+' + _PLACE + r'(?:\s+' + _G('a') + r'(?:\s+usdc)?)?\s+(?:on|in|into|to|at)\s+' + _NAMED)
    add(r'(?:fund|top\s*up|refill|feed)\s+(?:my\s+)?' + _NAMED + r'\s+(?:with|from|using)\s+' + _OR(_m1('a1', True), _m2('a2'), _PLACE, _m3('a3')))
    add(_OUT + r'\s+' + _m2('a') + r'\s*(?:,|&|\+|\band\b)\s+(?:into|onto|to|in)\s+' + _TGT)        # get my usdc out of perps and into suilend
    add(r'(?:(?:move|transfer|shift|send)\s+)?(?:usdc\s+)?from\s+' + _PLACE + _TO + _TGT + r'[\s,:]+' + _G('a') + r'(?:\s+usdc)?')    # from perps to navi 5 usdc
    add(_OR(_LENDV, _OUT) + r"\s+(?P<a>everything|all|whatever(?:'s|\s+is)?(?:\s+(?:free|idle|left|there))?)\s+(?:from|out\s+of)\s+" + _PLACE + _OR(_ON, _TO) + _TGT)
    add(r"(?:lend|supply)\s+(?P<a>everything|all|whatever(?:'s|\s+is)?(?:\s+(?:free|idle|left|there))?)\s+(?:in|on)\s+" + _PLACE + _ON + _NAMED)   # "put everything in perps to earn" goes INTO perps
    add(r'(?:supply|fund|feed|load)\s+(?:my\s+)?' + _NAMED + r'\s+(?:up\s+)?with\s+' + _OR(_m1('a1'), _m2('a2'), _m3('a3')))
    add(r'(?:exit|cash\s+out|leave)\s+(?:my\s+)?' + _PLACE + r'\s+(?:in)?to\s+' + _TGT)
    add(r'(?:move|transfer|shift)\s+(?:over\s+)?from\s+' + _PLACE + _TO + _TGT)
    return out


_T = _templates()

# What keeps a message away from the rewriting, anywhere in it (each from a sentence a looser rule read wrong: the design review's list).
_BLOCK = [(n, re.compile(p, _I)) for n, p in (
    ('name', r'0x[0-9a-f]{4,}|(?<!\w)@\w|\.sui\b'),
    ('question', r"^\s*(?:how|what|whats|why|when|where|which|who|whose|should|shall|is|are|am|was|were|do|does|did|has|have|had|can\s+(?:i|my|the|we|perps|usdc|aftermath)|"
                 r"could\s+(?:i|my|the|we)|may\s+i|would\s+(?:i|it|my|the|lending|moving)|will\s+(?:i|it|my|the)|if|suppose|imagine|explain|describe|compare|tell|show|see|check|view|"
                 r"list|open|calculate|estimate|simulate|quote|preview|i\s+(?:think|wonder|thought|heard|like|prefer|love|hate))\b|\b(?:vs|versus|better|worse|difference)\b"),
    ('no', r"\b(?:don't|do\s+not|never|not|no|without|stop|cancel|undo|leave|leaving|keep|keeping|except|excluding|apart\s+from|other\s+than|besides|but|instead|rather|avoid|skip|"
           r"can't|cannot|won't|shouldn't|didn't|doesn't|isn't|wasn't|haven't|hasn't|couldn't|wouldn't)\b"),
    ('later', r'\b(?:if|when|whenever|once|unless|until|till|while|after|before|as\s+soon\s+as|in\s+case|every|each|daily|weekly|monthly|hourly|recurring|automatic\w*|schedul\w*|remind|'
              r'alert|notify|tomorrow|tmrw|tonight|later|next|monday|tuesday|wednesday|thursday|friday|saturday|sunday|apy|apr|above|below|at\s+least|at\s+most|minimum)\b|\bat\s+\d|'
              r'\b(?:in|for)\s+(?:an?|\d+|one|two|three|six|few|a\s+few)\s+(?:min\w*|hours?|days?|weeks?|months?|years?)\b'),
    ('report', r'\b(?:said|says|told|tells|\w*drew|moved|sent|lent|withdrew|withdrawn|took|taken|pulled|transferred|deposited|supplied|went|gone|came|was|were|did|had|has|already|yesterday|ago|earlier|last|failed|'
               r'fail|fails|failing|stuck|pending|error|missing|arrived|landed|receipt|(?:my|the|last|that|this)\s+(?:last\s+)?transaction|transaction\s+(?:id|hash|digest)|tx\s+(?:hash|id))\b(?!\s+(?:in|on)\s+(?:my\s+)?(?:perps?|aftermath|futures))'),
    ('trade', r'\b(?:long|short|close|closing|position|positions|orders?|leverage\w*|\d+(?:\.\d+)?x|stop|tp|sl|profits?|pnl|gains?|winnings|earnings|liquidat\w*|swap\w*|convert\w*|'
              r'exchang\w*|buy\w*|sell\w*|trade|trades|bridge\w*|borrow\w*|repay|loans?|claim\w*|rewards?|staked?|staking|split|divide|spread|rebalance|pools?|farms?|lp|router|dex|amm)\b'),
    ('vague', r"\b(?:some|a\s+bit|a\s+little|part|portion|most|a\s+few|a\s+couple|several|about|around|roughly|approx\w*|up\s+to|more\s+than|less\s+than|or\s+so|rest|remaining|remainder|"
              r"what'?s\s+left|other\s+half|minus|plus|between)\b|\d\s*-\s*\d|~"),
    ('list', r'\bor\b|/|\b(?:both|either|wallets|accounts)\b'),
    ('coin', r'\b(?:usdt|usdsui|usde|wusdc|suiusdt|ausd|fdusd|buck|usdy|deep|wal|btc|xbtc|wbtc|lbtc|eth|weth|sol|navx|cetus|vsui|hasui|ssui|stsui|afsui|gold|xaut)\b|\bsui\b(?!\s+(?:prime|high))'),
)]
_BLOCK_COIN = dict(_BLOCK)['coin'].pattern
_PERPISH = re.compile(r'(?i)\b(?:%s|margin|collateral)\b' % _PW)
_MK_WORD = r'(?:navi|suilend|ember|matrixdock|prime|high\s*yield)'


def blocked(t):
    """Why this message is not the plain request ('name', 'question', 'no', 'later', 'report', 'trade', 'vague', 'list', 'coin', 'markets'), or ''."""
    for name, p in _BLOCK:
        if p.search(t):
            return name
    one = re.sub(r'(?i)\b(?:navi|suilend)\s+(?:main|prime|high\s*yield|ember|matrixdock)', ' navi ', t)
    return 'markets' if len(re.findall(r'(?i)\b%s\b' % _MK_WORD, one)) > 1 else ''


_POLITE = re.compile(r"(?i)^\s*(?:(?:hey|hi|ok|okay|so|please|pls|kivy)[\s,]+)*(?:(?:can|could|would|will)\s+(?:you|u)|would\s+you\s+mind)\b")
_GER = {'mov': 'move', 'shift': 'shift', 'transferr': 'transfer', 'transfer': 'transfer', 'send': 'send', 'bring': 'bring', 'tak': 'take', 'pull': 'pull', 'gett': 'get',
        'withdraw': 'withdraw', 'lend': 'lend', 'supply': 'supply', 'deposit': 'deposit', 'putt': 'put', 'park': 'park', 'stick': 'stick', 'invest': 'invest', 'shov': 'shove'}
_MIND = re.compile(r'(?i)^\s*(?:would|do)\s+you\s+mind\s+(%s)ing\b' % '|'.join(_GER))
_N_LEND = re.compile(r'(?i)\s*(?:&|\+|\bn\b)\s*(?=(?:then\s+)?(?:lend|supply|deposit|put|park|stick|earn)\b)')
_TAKE = re.compile(r'(?i)^\s*(?:please\s+)?(?:take|pull|withdraw|get|move|grab|remove)\b')
_WANT = re.compile(r"(?i)^\s*(?:(?:today|now|so|ok|okay|hey|hi|please|pls|kivy|just)[\s,]+)*(?:i\s+(?:want|need|would\s+like|wanna)\s+(?:you\s+)?(?:to\s+)?|i'd\s+(?:like|love)\s+(?:you\s+)?to\s+|"
                   r"(?:please\s+)?help\s+me\s+(?:to\s+)?|time\s+to\s+|(?:i'm\s+)?trying\s+to\s+|let\s+me\s+)(?=(?:%s|%s|use)\b)" % (_OUT, _LENDV))

# "i need to withdraw my usdc from aftermath": the plain withdrawal without its lead (with it, the list of LENT money came)
_OUT_ONLY = re.compile(r"(?i)^\s*(?:(?:please|pls|plz|hey|hi|hello|ok|okay|so|now|just|kivy)[\s,!.]+)*(?:i\s+(?:want|need|would\s+like|wanna|wish)\s+(?:to\s+)?|i'd\s+(?:like|love)\s+to\s+|(?:need|want)\s+to\s+|help\s+me\s+(?:to\s+)?|let\s+me\s+|(?:can|could|may)\s+i\s+(?:please\s+)?)"
                       r"(?P<rest>(?:withdraw|(?:take|pull|get|remove)(?=\s+(?:out\s+)?(?:\$?\d|my|the|all|half|usdc|money)))\s+(?:out\s+)?(?:%s\s+)?(?:of\s+)?(?:(?:my|the)\s+)?%s(?:%s\s+)?(?:out\s+)?(?:from|out\s+of|off)\s+%s|withdraw\s+(?:all\s+)?(?:of\s+)?(?:my|the)\s+%s(?:(?:perps?|aftermath|futures)\s+)?margin)%s"
                       % (_AMT, _ADJ, _NOUN, _PLACE, _ADJ, _TAIL))
_STEPS2 = re.compile(r'(?i)^\s*(?:please\s+)?(?:withdraw|take|pull|get|move)\s+(?:out\s+)?(?:%s\s+)?(?:of\s+)?(?:(?:my|the)\s+)?%s(?:%s\s+)?(?:out\s+)?(?:from|out\s+of|off)\s+%s\s*(?:,|and|then|and\s+then|,\s*then)\s+'
                     r'(?:lend|supply|deposit|put|park)\s+(?:it|that|them|it\s+all|all\s+of\s+it|the\s+(?:usdc|money|lot))(?:\s+(?:on|in|into|to|at)\s+%s)?%s' % (_AMT, _ADJ, _NOUN, _PLACE, re.sub(r'\?P<\w+>', '?:', _TGT), _TAIL))


def _match(t):
    """(amount as typed, market as typed) of a message that is one of the wordings, or None."""
    for p in _T:
        m = p.match(t)
        if m:
            g = m.groupdict()
            a = re.sub(r'\s+', ' ', next((g[k] for k in ('a', 'a1', 'a2', 'a3') if g.get(k)), '') or '').strip()
            mk = g.get('mk') or ''
            if re.fullmatch(r'(?i)ember|prime', mk) and re.search(r'(?i)\b(?:send|transfer)\b', t):
                return None                           # "send 5 usdc from perps to ember": also a person's name — who should receive it is asked, as before
            if re.fullmatch(r'(?i)high\s*yield', mk) and re.search(r'(?i)\b(?:for|at|with)\s+(?:a\s+|some\s+)?high\s*yield', t):
                mk = ''                               # "lend my perps usdc at high yield" is a wish: the best market, not NAVI's vault
            return a, mk
    return None


def say(a, mk):
    """The chain reader's sentence. A percent is said of the margin: "withdraw 50% usdc" is read as a share of the LENT usdc (read guard 2c)."""
    a = 'all' if re.match(r'(?i)^(?:everything|all|max|whatever.*)$', a) else re.sub(r'(?i)\s*usdc$', '', a)
    if not re.search(r'(?i)main\s+market$', mk):
        mk = re.sub(r'(?i)\s+(?:lending\s+)?(?:market|vault|pool|lending|savings|account|lend)$', '', mk)
    on = ' on ' + mk if mk else ''
    if re.search(r'(?i)%|percent', a):
        return 'withdraw %s of my perps margin then lend it%s' % (a, on)
    return 'withdraw %susdc from aftermath then lend it%s' % (a + ' ' if a else '', on)


def named(t, names):
    """One of the person's account names is in the message (as a phrase), or is a word the sentences below bring in ("aftermath", "perps")."""
    low = (t or '').lower()
    for n in names:
        n = str(n).lower().strip()
        if n and (n in ('aftermath', 'perps', 'perp', 'margin', 'usdc', 'lend', 'withdraw', 'then', 'it') or re.search(r'(?<![\w.-])%s(?![\w-])' % re.escape(n), low)):
            return True
    return False


_ONE_GO = re.compile(r'(?i)\s*\bin\s+(?:one|a\s+single|1)\s+(?:go|transaction|tx|approval|step|click)\b')


def rewrite(t, names=()):
    """A message that is, as a whole, "perps money into lending" in the chain reader's sentence; anything else comes back as typed.
    names: the person's own account names — a word of the message that is one of them means an account, so nothing is rewritten."""
    if not t or len(t) > 160 or not _PERPISH.search(t):
        return t
    if named(t, names):
        return t
    s = _MIND.sub(lambda m: _GER[m.group(1).lower()], _ONE_GO.sub('', t))
    out = _OUT_ONLY.match(s)
    if out:
        return out.group('rest')
    if _TAKE.match(s) and _N_LEND.search(s) and not blocked(s):
        s = _N_LEND.sub(' and ', s)                  # "take my usdc out of perps n lend it on navi"
    if blocked(s) or s.rstrip().endswith('?') and not _POLITE.match(t):   # "earn with margin?" is a question, "can you …?" an order
        return t
    hit = _match(s)
    if hit:
        a, mk = hit
        c, nums = clean(a), len(re.findall(r'(?<![\w.])(?:\d+(?:[.,]\d+)?|\.\d+)', s))
        # one amount, clean, not zero; any other digit in the message: as typed (a typed number never becomes "all", and never another one)
        if c is not None and nums <= (1 if re.search(r'\d', a) else 0) and (re.search(r'\d', a) or not re.search(r'\d', s)):
            return say(c or ('all' if a else ''), mk)
        return t
    w = _WANT.sub('', s)                             # "i'd like to withdraw 5 usdc from aftermath and lend it on suilend": two steps the chain reader knows; only the
    if w != s and _STEPS2.match(w):                  # lead goes ("i want to get rich with perps" keeps its lead)
        return w
    return s if s != t and _N_LEND.search(t) and _STEPS2.match(s) else t


# ── "af" = Aftermath ──
_AF_END = r"(?![\w'’]|[.-]\w)"


def af(t, names=()):
    """"af" read as Aftermath where it can only be a place; "by af I mean aftermath: …" reads the rest with it."""
    if not t or 'af' in {str(n).lower() for n in names} or re.search(r'(?i)(?<!\w)@af\b|\baf\.sui\b', t):
        return t
    by = re.match(r"(?i)^\s*(?:by|with)\s+[\"'“]?af[\"'”]?\s+i\s+(?:mean|meant)\s+(?:the\s+)?aftermath(?:\s+(?:finance|perps?))?\s*[:,.;—–-]+\s*(.+)$", t)
    if by:
        body = re.sub(r'(?i)(?<![\w@.-])af' + _AF_END, 'aftermath', by.group(1))
        return re.sub(r'(?i)\b(from|out\s+of|in|on|into)\s+(?:it|there)\b', r'\1 aftermath', body, count=1)
    if not re.search(r'(?i)(?<![\w@.-])af' + _AF_END, t) or re.search(r'(?i)\baf\s+(?:pool|farm|lp|vault|router|dex|amm|staking|rewards?|points|token|sui)\b', t):
        return t
    sub = lambda p, r, s: re.sub('(?i)' + p, r, s)
    s = sub(r'\b((?:from|out\s+of|outta)\s+(?:my\s+|the\s+)?)af' + _AF_END, r'\1aftermath', t)   # never "off af" ("something is off af")
    if not re.search(r'(?i)\b(?:swap|convert|exchange|trade|buy|sell|stake|unstake|claim)\b', s):   # Aftermath is also where Kivy swaps
        money = re.search(r'(?i)\b(?:usdc|money|funds|margin|cash|balance|deposit|put|add|withdraw|lend|move|\$?\d[\d.]*)\b[^,;.!?]*?\b(?:in|into|on)\s+(?:my\s+|the\s+)?af\b', s)
        if money:                                     # "put 5 usdc in af", "my usdc in af"; never "locked in af", "spot on af"
            s = sub(r'\b((?:in|into|on)\s+(?:my\s+|the\s+)?)af' + _AF_END + r'(?=\s*(?:$|[,.;!?]|\b(?:and|then|to|on|into|in|perps?|account|margin|balance|usdc)\b))', r'\1aftermath', s)
        s = sub(r'(?<!to )\b((?:my|the)\s+(?:(?:free|idle|spare|unused)\s+)?)af' + _AF_END + r'(?=\s+(?:account|acct|margin|balance|perps?|usdc|collateral|funds|money|futures)\b)', r'\1aftermath', s)
        s = sub(r'^((?:\s*(?:move|lend|supply|deposit|put|withdraw|take|pull|get|transfer|send|all|half|\d[\d.]*|usdc|my)\b)*\s*)af' + _AF_END
                + r'(?=\s+(?:account|margin|balance|perps?|usdc|collateral)\b|\s*(?:->|→|=>))', r'\1aftermath', s)
        s = sub(r'^((?:please\s+)?(?:deposit|add|put|move|top\s*up|fund)\b[^,;]*\bto\s+(?:my\s+)?)af' + _AF_END, r'\1aftermath', s)
        s = sub(r'^(\s*(?:fund|top\s*up)\s+(?:my\s+)?)af' + _AF_END, r'\1aftermath', s)
    return s


def wording(t, names=()):
    """"af" read as Aftermath, then the whole-message rewriting. A sentence with "af" that the rewriting refuses (a time, a report, another coin, a
    name, profit …) stays as typed: "af" must not lead it into the old Aftermath readers' gaps ("withdraw 5 sui from af" became 5 USDC)."""
    s = af(t, names)
    r = rewrite(s, names)
    return t if r == s and s != t and blocked(s) not in ('', 'vague') else r   # "some": the perps plan asks how much (odd)


# ── Is perps USDC plainly what this message wants lent? Used only to ASK, never to build. ──
_plain = lambda pat: re.sub(r'\?P<\w+>', '?:', pat)
_OUT2 = _OUT.replace('transfer|', '').replace('send|', '')           # "send my perps usdc to the navi team" goes to people: the send readers
_VERBS = r'(?:%s|%s|use|make|let)' % (_OUT2, _LENDV)
_VAGUE = r'(?P<vague>(?:about|around|roughly|up\s+to|at\s+least|some|most|part|a\s+portion|a\s+bit|a\s+little|a\s+few|several|a\s+couple|(?:a|\w+)\s+(?:hundred|thousand|dozen))\s+(?:of\s+)?(?:usdc\s+(?:of\s+)?)?)?'
_FILLER = r'(?:\s+(?:all|out|over|back|now|please|pls|straight|directly|right|away|today|first|instead|for\s+me|it|as\s+well|too))*'
_LINK = r'\s*(?:,|;|->|→|=>|&|\+|\b(?:to|into|onto|in|on|at|over|and|then|so|for|lent|earning|working)\b)'
_MK_RUN = r"(?:navi|suilend|ember|matrix\s*dock|prime|high\s*yield|lend\w*|lent|suppl(?:y|ied)|earn\w*|yield|interest|to\s+work)"
_OBJ1 = re.compile(r'(?i)(?:^|[\s,;:.(!])(?P<v>%s)\s+(?:out\s+)?%s(?P<mon>%s|%s|%s)(?P<after>%s(?:%s.*)?)$' % (_VERBS, _VAGUE, _m1('a1'), _m2('a2'), _m3('a3'), _FILLER, _LINK), re.S)
# "my usdc is (stuck) in aftermath, lend it on navi" · "aftermath has my usdc, lend it" · "lend my usdc (perps) on navi"
_IT_THEN = r'\s*(?:[,;:.!—–-]+|\band\b|\bso\b)\s*(?:(?:and|so|then|please|pls|just|now|can\s+you|could\s+you)\s+)*(?:lend|supply|put|move|park|deposit)\s+(?:it|that|this|them)\b'
_OBJ3 = re.compile(r"(?i)\b(?:my|the|all\s+my|(?:i\s+have|i've\s+got|there(?:'s|\s+is)))(?:\s+(?:some|\$?\d[\d.]*))?\s+(?:usdc|money|cash|funds)\s+(?:(?:is|'s|sits|sitting|stuck|idle|still|just|lying|rotting|i\s+keep|i\s+have)\s+)*(?:in|on|inside|at|with)\s+%s(?![.-]\w)(?:\s+(?:doing\s+nothing|idle|unused|earning\s+nothing))?%s"
                   r"|\bmy\s+(?:perps?\s+|aftermath\s+|free\s+|idle\s+)?margin\s+is\s+(?:idle|unused|free|doing\s+nothing|earning\s+nothing)%s|\b%s\s+(?:has|holds)\s+(?:my|some)\s+(?:usdc|money)%s"
                   r"|\b(?:lend|supply)\s+(?:my\s+|the\s+)?(?:\$?\d[\d.]*\s+)?usdc\s*[,(]\s*(?:the\s+)?(?:perps?|aftermath|futures)\s*(?:one|money|usdc)?\s*[,)]\s*(?:on|in|to)\s+\w" % (_PLACE, _IT_THEN, _IT_THEN, _PLACE, _IT_THEN))
_LENDW = re.compile(r'(?i)\b%s\b' % _MK_RUN)
_DONE = re.compile(r"(?i)\b(?:i(?:'ve|\s+have|\s+had)?\s+(?:already\s+|just\s+)?(?:moved|withdrew|withdrawn|took|taken|pulled|transferred|cashed|sent|lent|made|earned|bought|won)|arrived|landed|received|already|"
                   r"came\s+(?:out|from|back)|got\s+(?:it|\w+\s+\w+)\s+(?:back\s+)?(?:from|out)|cashed\s+out|failed|didn't|doesn't|worked|told|said|says|suggest\w*|recommend\w*|advised?)\b|\b(?:in|to|into|from)\s+(?:my\s+|the\s+)?wallet\b|\bwallet\s+usdc\b")
_FROM_LENT = re.compile(r'(?i)\b(?:from|out\s+of|off)\s+(?:my\s+|the\s+)?(?:navi|suilend|ember|matrixdock|prime|high\s*yield|lending|main\s+market)\b|\bmy\s+(?:navi|suilend|ember|lent|lending)\s+(?:usdc|money|deposit|balance|funds)\b')
_NEG = re.compile(r"(?i)\b(?:don't|do\s+not|never|not|nothing|none|zero|without|instead\s+of|except|but|(?<!i\s)keep|leave|leaving|stays?|locked|stop(?!\s+trading)|cancel)\b")
_OTHERS = re.compile(r"(?i)\b(?:\w+'s\s+(?:navi|suilend|wallet|account)|team|support|treasury|address|friend|debt|loan|collateral\s+(?:on|at)|pay|borrow\w*)\b")


def wants(t):
    """Perps USDC is plainly the object of a lend / move verb, towards lending."""
    t = t or ''
    if len(t) > 300 or not _PERPISH.search(t) or not _LENDW.search(t) or _DONE.search(t) or _FROM_LENT.search(t) or _NEG.search(t) or _OTHERS.search(t):
        return False
    m = _OBJ1.search(t)
    if m and _TOWARDS.match(m.group('after')) and (re.match(r'(?i)(?:lend|supply)', m.group('v')) or _LENDW.search(m.group('after'))):
        return True
    return bool(_OBJ3.search(t))


# what may follow the money: nothing, "to / on / in …", "and lend …" — never "and navi" (two sources: "withdraw usdc from perps and navi")
_TOWARDS = re.compile(r'(?i)%s\s*(?:$|[.!?]|(?:->|→|=>)|\b(?:to|into|onto|in|on|at|over|for|lent|earning|working)\b|(?:[,;&+]|\b(?:and|then|so)\b)\s*(?:and\s+|then\s+|please\s+|pls\s+)*(?:lend|supply|deposit|put|park|stick|invest|earn|into|onto|to|on|in|please|pls|thanks|thx|now)\b)' % _FILLER)
_BEFORE = re.compile(r"(?i)(?:^|[,.;:!?\n—–-]\s*|\b(?:and|then|so|please|pls|just|now)\s+)(?:(?:please|pls|plz|kivy|hey|hi|hello|gm|yo|ok|okay|just|now|then|so|kindly|(?:can|could|would|will)\s+(?:you|u)|i\s+(?:want|need|would\s+like|wanna)\s+(?:you\s+)?to|i'd\s+(?:like|love)\s+(?:you\s+)?to|"
                     r"let'?s|help\s+me|go\s+ahead\s+and)[\s,]+)*$")
_TALK = re.compile(r"(?i)\b(?:how|what|why|which|who|when|cost|worth|explain|teach|idk|wonder\w*|know|tell|tweet|notes?|subject|plan|goal|idea|feature|feedback|example|someone|they|he|she|friend|guy|people|everyone|maybe|perhaps|should)\b")
_JOB2 = re.compile(r"(?i)(?:\b(?:and|then|also|plus)\b|[,;&.])\s*(?:then\s+|also\s+|please\s+)?(?:deposit|send|swap|withdraw|open|show|tell|set|give|close|cancel|claim|buy|sell|long|short|compound|check|pay|transfer|bridge|stake|remind|explain|go|make|convert|what|how|why)\b")


_JOBV = re.compile(r'(?i)\b(?:get|grab|give|lend|supply|deposit|put|withdraw|unlend|redeem|swap|convert|exchange|buy|sell|send|transfer|pay|claim|stake|close|long|short)\b')
_LEND2 = re.compile(r"(?i)\b(?:and|then|also|plus)\b\s*(?:then\s+|also\s+|please\s+)?(?:lend|supply|deposit|put)\s+(?!(?:it|that|them|this|everything|the\s+(?:usdc|money|lot)|on|in|into|to|at|all\s+(?:of\s+)?(?:it|that|them)|all\s+(?:on|in|into|to|at))\b)")


def one_job(t):
    """The perps lending is the message's only money job: no money verb in front of it, no second order behind it."""
    m = _OBJ1.search(t or '') if wants(t) else None
    head, rest = (t[:m.start('v')], m.group('after')) if m else ('', t or '')
    return not _JOBV.search(head) and not _JOB2.search(rest) and not _LEND2.search(rest)


def ordered(t):
    """wants(t), said as an order: the verb starts the sentence, and no second job comes behind it."""
    if not wants(t) or not one_job(t):
        return False
    m = _OBJ1.search(t)
    head = t[:m.start('v')] if m else ''
    return bool(m and _BEFORE.search(head) and not _TALK.search(head) or not m and not _TALK.search(t) and not t.rstrip().endswith('?'))


# a real condition on such a move (the chain reader took the rate for the amount: "… once rates go above 8%" lent 8% of it)
_IF_RATE = re.compile(r"(?i)\b(?:if|when(?:ever)?|once|unless|until|as\s+soon\s+as)\s+(?:the\s+)?(?:(?:navi|suilend|ember|usdc)(?:['’]s)?\s+)?(?:rates?|apy|apr|yields?|it|that)\s+(?:goes?|go|is|are|gets?|pays?|reach(?:es)?|hits?|rises?|drops?|falls?|crosses)\b[^,;.]{0,30}?\d[\d.]*\s*(?:%|percent)")


def timed(t):
    """A perps -> lending move with a rate to wait for: Kivy never waits."""
    return bool(t and len(t) <= 300 and wants(t) and _IF_RATE.search(t))


def taken_from(t):
    """"withdraw 50% of my usdc from aftermath": a share of the margin, not of what is lent."""
    return bool(re.match(r'(?i)\s*(?:withdraw|take\s+out)\s+[\d.]+\s*(?:%%|percent)\s+(?:of\s+)?(?:(?:my|the)\s+)?usdc\s+(?:from|out\s+of|off)\s+%s(?![.-]\w)' % _PLACE, t or ''))


# ── The choice: perps or wallet, how much, where ──
_MK1 = r"(?:navi(?:(?:['’]s)?\s+(?:main(?:\s+market)?|prime|high\s*yield))?|suilend(?:(?:['’]s)?\s+(?:main(?:\s+market)?|ember|matrixdock))?|ember|matrixdock|prime|high\s*yield)"
_RUN = re.compile(r"(?i)(?:\b(?:on|in|into|to|onto|at|with)\s+|(?:->|→|=>)\s*)(?:the\s+|my\s+)?(?P<run>%s\b(?:(?:\s*,\s*%s\b)*\s*,?\s*(?:\band\b|&|\bor\b|\+|/)\s*(?:(?:on|in|to|into)\s+)?(?:the\s+)?%s\b)*)" % (_MK1, _MK1, _MK1))
_NO_SUCH = re.compile(r"(?i)\bsuilend(?:['’]s)?\s+(?:prime|high\s*yield)\b|\bnavi(?:['’]s)?\s+(?:ember|matrixdock)\b")   # markets that do not exist: the AI says so


def markets_in(t):
    """The lending markets a message names as where to lend, as Kivy says them ('NAVI Prime', 'Suilend Ember'): the run behind "on / in / to …",
    else the only one it names at all."""
    m = _RUN.search(t or '')
    out = []
    for x in re.finditer(r'(?i)\b%s\b' % _MK1, m.group('run') if m else t or ''):
        w = ' '.join(re.sub(r"['’]s\b", '', x.group(0).lower()).split())
        if w in ('high yield', 'highyield') and re.search(r'(?i)\b(?:a|an|some|any|higher|for|with|at|good)\s+$', (t or '')[:(m.start('run') if m else 0) + x.start()]):
            continue                                 # "at a high yield" is a wish, not NAVI's vault
        w = {'ember': 'suilend ember', 'matrixdock': 'suilend matrixdock', 'prime': 'navi prime', 'high yield': 'navi high yield'}.get(w, w)
        name = ' '.join({'navi': 'NAVI', 'suilend': 'Suilend', 'main': 'Main', 'market': 'Market'}.get(y, y.capitalize()) for y in w.split())
        if name not in out:
            out.append(name)
    return out if m or len(out) == 1 else []


_WORDNUM = {w: n for n, w in enumerate('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split())}
_WORDNUM.update({w: 20 + 10 * n for n, w in enumerate('twenty thirty forty fifty sixty seventy eighty ninety'.split())})
_OTHER_AMT = re.compile(r"(?i)\d|%%|\b(?:percent|hundred|thousand|dozen|couple|few|several|some|most|part|portion|bit|little|half|thirds?|quarters?|fifth|tenth|rest|remaining|twice|thrice|double|each|another|more|%s)\b" % '|'.join(w for w in _WORDNUM if w not in ('zero', 'one')))


def clean(a):
    """One amount as the chain reader reads it ('5', '$5', '50%', 'half', '25'), '' for none / all, or None when it is not clean."""
    a = re.sub(r'\s+', ' ', a or '').strip().lower()
    a = re.sub(r'(\d),(\d{1,2})(?=\s*(?:%|percent)|$)', r'\1.\2', re.sub(r'\s*usdc$', '', a))
    if a in ('', 'all', 'everything', 'max') or a.startswith('whatever'):
        return ''
    if re.match(r'\$?\s?[1-9]\d{0,2}\.\d{3}(?!\d)', a):
        return None                                  # "1.000": one, or a thousand? — asked by the readers that know (amounts.py)
    m = re.fullmatch(r'(\$?)\s?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)(k?)\s*(%|percent)?(?:\s*(?:usd|dollars?|bucks?))?', a)
    if m:
        n = float(m.group(2).replace(',', '')) * (1000 if m.group(3) else 1)
        s = ('%f' % n).rstrip('0').rstrip('.')
        return (m.group(1) + s + ('%' if m.group(4) else '')) if n >= 0.000001 and not (m.group(1) and m.group(4)) else None   # smaller: the readers that say so
    if a in ('half', 'a half', 'a third', 'one third', 'a quarter', 'one quarter', 'two thirds', 'three quarters', 'a fifth', 'one fifth', 'a tenth', 'one tenth'):
        return a.replace('one ', 'a ').replace('a half', 'half')
    w = re.split(r'[\s-]+', re.sub(r'\s+(?:dollars?|bucks?)$', '', a))
    if all(x in _WORDNUM for x in w) and (len(w) == 1 and _WORDNUM[w[0]] or len(w) == 2 and _WORDNUM[w[0]] >= 20 and 0 < _WORDNUM[w[1]] < 10):
        return str(sum(_WORDNUM[x] for x in w))
    return None


def amount_in(t):
    """The amount typed for the money itself ("lend 5 usdc of my perps money"): ('5', True); ('', True) when there is none; ('', False) when
    another number or share is in the message, or it is not a clean one — then it is asked, never taken from somewhere else."""
    t = t or ''
    m = _OBJ1.search(t)
    a = next((m.group(g) for g in ('a1', 'a2', 'a3') if m.group(g)), '') if m else ''
    rest = t[:m.start('v')] + ' ' + m.group('after') if m else t
    rest = re.sub(r'(?i)\b(?:one|1)\s+(?:go|approval|transaction|tx|step|click|signature)\b|#\s*\d+|\btop\s+(?:1|one)\b|\bnumber\s+(?:1|one)\b|\b(?:best|top|safest|highest|right|good)\s+one\b|\b\d+(?:\.\d+)?x\b', ' ', rest)
    c = clean(a)
    return (c, True) if c is not None and not (m and m.group('vague')) and not _OTHER_AMT.search(rest) else ('', False)


_INTO = re.compile(r'(?i)\b(?:more|need|give\s+me|get\s+me)\s+(?:some\s+|more\s+)?margin\b|\bmargin\s+is\s+(?:too\s+|getting\s+)?(?:low|thin|short)\b|\b(?:to|into|onto|in\s+to|for|as)\s+(?:my\s+|the\s+)?%s\b(?!\s+(?:usdc|money|balance|margin)\s+(?:on|to|into))|\b(?:to|into|for|as)\s+(?:my\s+|the\s+|perps?\s+|more\s+)*(?:margin|collateral)\b|\b(?:fund|top\s*up|deposit|add|refill|increase|raise|boost)\b[^.!?]{0,30}\b(?:perps?|aftermath|futures|margin)\b|\bto\s+(?:my\s+)?wallet\b' % _PERPS)
_GOAL = re.compile(r'(?i)\b(?:%s|margin|idle|passive|unused|earn\w*|yield|interest|lend\w*|savings?|safe|low\s+risk|doing\s+nothing|put\s+.*\bwork)\b' % _PW)
# a place Kivy does not lend on, behind "on / to / in …" of the money ("lend my perps usdc on kamino", "… to my girlfriend")
_ELSEWHERE = re.compile(r"(?i)\b(?:lend|supply|move|put|park|send|transfer|deposit|invest|go)\b[^.!?]{0,60}?\b(?:on|to|into|onto|via|through|with)\s+(?:the\s+|my\s+|a\s+|an\s+)?(?!(?:the|my|an?|%s|lend\w*|lent|earn\w*|work|savings?|interest|yield|best|highest|top|safest|market\w*|which|what|both|either|it|that|them|one|two|any|some|other|half|thirds?|quarter|all|everything|most|low|high|good|better|perps?|aftermath|futures|margin|usdc|kivy|me|you|someone|which|where|get|see|be|do|have|make|avoid|save|pay|start|stop|keep|try|know)\b)[a-z][\w'-]{2,}" % _MK1)
_BEST_OF = re.compile(r'(?i)\b(?:best|highest|top|safest|most)\b')
_ALL_MK = ('NAVI', 'NAVI Prime', 'NAVI High Yield', 'Suilend Main Market', 'Suilend Ember', 'Suilend Matrixdock')
_KEYS = {'NAVI': 'navi', 'NAVI Main': 'navi', 'NAVI Main Market': 'navi', 'NAVI Prime': 'navi-prime', 'NAVI High Yield': 'navi-highyield'}


def net(t, names=(), loose=False, held=None, best=None, free=None, opening=False):
    """Perps or wallet: the choice, with the sentences Kivy does understand. None: not said as an order, a "don't", a report, a trade,
    another coin, a time …, or an account name in it (Kivy works with the selected account only). loose (the AI asked for it): also for
    a question about it. held(): does the wallet hold USDC? Without any, its option would open a SUI -> USDC swap, so it is left out.
    opening: a WALLET card is about to open (guard), so it is asked whatever time or place the message names too; best: that card's market,
    when the message names none. free(): is any margin free? Without it there is nothing to offer from perps."""
    t = t or ''
    why = {n for n, p in _BLOCK if p.search(_ONE_GO.sub('', t))}
    if not (loose or ordered(t)) or named(t, names) or _NO_SUCH.search(t) or why & ({'no', 'report', 'trade', 'coin', 'name'} | (set() if opening else {'later'})):
        return None
    if loose and (_FROM_LENT.search(t) or _OTHERS.search(t) or _INTO.search(t) or not _GOAL.search(t)):
        return None                                  # money going INTO perps, a plain withdrawal to the wallet, somebody else, another subject
    mks = [best] if best else markets_in(t)
    if not opening and (_ELSEWHERE.search(t) or mks and _BEST_OF.search(t)) or free is not None and not free() or any(PAUSED.paused().get(_KEYS.get(m)) for m in mks):
        return None                                  # "on kamino", a paused market: the answer says so, no button lends there
    amt, read = amount_in(_ONE_GO.sub('', t))
    on = [' on ' + m for m in mks] or ['']
    ask = lambda a, o: say(a, o.replace(' on ', '', 1).lower() if o else '')
    num = amt + ' ' if re.fullmatch(r'\d+(?:\.\d+)?', amt) else ''
    wal = [{'label': 'Lend %sUSDC from my wallet%s' % (num, on[0]), 'ask': 'lend %susdc%s' % (num, on[0].lower())}] if held is None or held() else []
    what = num + 'USDC' if num else 'all my free USDC' if not amt else '%s of my free USDC' % amt if '$' not in amt else amt
    if len(on) > 1 and read:
        return {'text': 'Where should your perps USDC go?', 'widget': {'type': 'choose', 'options': [{'label': 'Lend %s from perps%s' % (what, o), 'ask': ask(amt, o)} for o in on[:3]] + wal}}
    if len(on) > 1:
        return {'text': 'Say how to split it, e.g. "withdraw 30 usdc from aftermath, lend 10 on %s and lend the rest on %s".' % (mks[0].lower(), mks[1].lower())}
    if not read:                                     # an amount nobody could read is asked, never taken as "all"
        return {'text': 'Which part of your free perps USDC should I lend%s? Tap one, or say it whole, e.g. "move 5 usdc from perps to %s".' % (on[0], (mks or ['navi'])[0].lower()),
                'widget': {'type': 'choose', 'options': [{'label': '%s%s' % (l, on[0]), 'ask': ask(a, on[0])} for l, a in (('All of it', 'all'), ('Half', 'half'), ('A quarter', 'a quarter'))] + wal}}
    return {'text': 'Which USDC should I lend?' if wal else 'Your wallet has no USDC, so this would come from your perps account.',
            'widget': {'type': 'choose', 'options': [{'label': 'Lend %s from my perps account%s' % (what, on[0]), 'ask': ask(amt, on[0])}] + wal}}


def card(t, names=(), held=None, free=None):
    """The AI's show_card perps_to_lending: always the choice (with the amount and the market the message names), never a card to sign."""
    return net(t, names, True, held, free=free)


# ── A perps -> lending plan whose amount is not what the message says ──
_POOL = re.compile(r'(?i)\baftermath(?:\s+finance)?\s+(?:pools?|farms?|lp|vaults?)\b|\b(?:pool|farm|lp|vault)\s+(?:on|at|in)\s+aftermath\b')
_LEAVE = re.compile(r'(?i)\b(?:leave|leaving|keep|keeping|except(?:\s+for)?|excluding|besides|other\s+than|(?:all|everything)\s+but)\s+(?:only\s+|just\s+|the\s+last\s+)?\$?(\d+(?:\.\d+)?)(?![\d.]*\s*(?:%|percent|positions?|orders?|trades?|accounts?|longs?|shorts?|open|sui|btc|eth|sol|deep|wal|x)\b)')
_SOME = re.compile(r'(?i)\b(?:withdraw|take|pull|move|transfer|shift|lend|supply|deposit|put|park)\s+(?:out\s+)?(?:some|most|part|a\s+portion|a\s+bit|a\s+little|a\s+few|several|a\s+couple|(?:a\s+)?(?:hundred|thousand|dozen))\s+(?:of\s+)?(?:(?:my|the)\s+)?%s(?:(?:perps?|aftermath|futures)\s+%s|(?:usdc\s+)?margin|%s\s+(?:from|out\s+of|in|on)\s+%s)\b' % (_ADJ, _NOUN, _NOUN, _PLACE))   # never "save some money\"


def odd(t, spec, held=None, free=None):
    """What to answer instead of this perps -> lending plan when its amount is not what the message says ("some", "except 10"), or it names an
    Aftermath pool (Kivy has no way in: the plan would take the margin); None = the plan stands."""
    amt, sinks, mks = (spec.get('source') or {}).get('amount'), spec.get('sinks') or [], markets_in(t)
    if _POOL.search(t):
        return {'text': "Kivy can't reach Aftermath's pools, farms or vaults — only your perps account there. \"Move my perps usdc to navi\" lends your free margin."}
    left = _LEAVE.search(t)                           # "except 5" moved the 5, or everything; "move 25 …, leaving 25" says both
    rest = t[:left.start()] + ' ' + t[left.end():] if left else ''
    if left and float(left.group(1)) > 0 and len(sinks) < 2 and (amt == 'all' or amt == float(left.group(1)) and not re.search(r'(?<![\d.])%s(?!\d|\.\d)|(?i:\b(?:half|third|quarter|fifth|tenth|percent)\b|%%)' % re.escape(left.group(1)), rest)):
        return {'text': 'Say how much should move, e.g. "move 5 usdc from perps to %s" — the rest stays in your perps account.' % (mks or ['navi'])[0].lower()}
    if amt == 'all' and _SOME.search(t):
        return net('lend some of my perps usdc' + (' on ' + mks[0].lower() if mks else ''), held=held, free=free)
    return None


def guard(t, out, names=(), held=None, free=None, signed=False):
    """The last look at a code answer (code_answer). A card that lends WALLET usdc for an order that wants PERPS usdc lent becomes the
    choice; a perps -> lending plan whose amount is not what the message says is asked (odd). Everything else stays. signed: a withdrawal from
    perps was signed in the turn before — then that money is in the wallet, and the wallet's card is right."""
    w = (out or {}).get('widget') or {}
    typ, spec = w.get('type') or '', w.get('spec') or {}
    if typ == 'chain' and (spec.get('source') or {}).get('op') == 'perps_out' and any(k.get('op') == 'lend' for k in spec.get('sinks') or []):
        read = re.match(r'Read as: "([^"]+)"', str(out.get('text') or ''))   # a message with a typo: what it was read as is looked at too
        return odd(read.group(1) if read else t, spec, held, free) or out
    if typ in ('lend', 'swaplend') and not signed and str(w.get('coin') or w.get('to') or 'USDC').upper() == 'USDC' and ordered(t):
        mine, name = markets_in(t), w.get('name')
        best = name if name in _ALL_MK and (not mine or _BEST_OF.search(t) and all(name.startswith(m.split()[0]) for m in mine)) else None
        return net(t, names, held=held, best=best, free=free, opening=True) or out
    return out
