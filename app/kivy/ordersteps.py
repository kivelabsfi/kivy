"""A money step said before or after a perps order: every part kept (follow-up A of the 2026-11-26 money-safety work).

Kivy's top rule is never to drop part of a request silently. "lend 5 usdc on navi then long dogecoin $10" gave only the order card;
"swap 2 sui to usdc then long dogecoin $10" and "long dogecoin $10 and send 5 usdc to bob.sui" asked which market the order was on
(SUI from the swap, or from bob.sui) and lost the send. One perps order and the money steps around it (a lend, swap, send,
withdrawal, stake, claim or move) are separate approvals. The part that comes first is answered — its card, or its own question —
and every later part is named for the user to say ('Then say "long DOGE $10" for the order.'):
  - The part said first comes first, unless the words put a later one first ("…, but first send …", "… and before that …", "send …
    after you long …", "… first" at the end): that part comes first.
  - A card that carries a next step (a chain, a perps deposit) carries the order when the order is all that is left: the page sends it
    once the step has landed, and the order's card comes up for its own approval (the deposit-then-trade pattern, 2026-11-13).
    With more after the order, every part is named and nothing is sent by itself (it would cover only part of what is left).
  - A choice keeps the rest on each of its buttons: tapped, it comes back here with every part.
  - The order is checked before a money step said ahead of it is offered, with the order reader's own checks: two orders or two
    markets ask which, a name that means two things asks which, a near miss asks "Did you mean …?", a leverage the market doesn't
    allow asks which (each choice keeps the whole request), a market Kivy can't trade is said in the user's word while the money
    step still comes, and a trailing stop is said, never placed as a fixed stop-loss.
  - A question tag at the end ("…, is that ok?") is no part; a question ("…, what are the fees?") is said back, to ask on its own; a
    polite request that is a part ("…, could you then long sui $10?") stays a part.
  - A job on an open position said with them (close, cancel, reduce, flip, a stop-loss on another market's position) is its own part,
    named in turn — said first, its card comes first — never read as a second order's market, with or without a money step ("close my
    btc long then long eth $10", "long eth $10 and close my btc long"); a close card carries the order as its next step when the order
    is all that is left (the close reader's own next step); a job on the order's own market comes first (one net position per market:
    "short btc $10 and close my btc long" closes first). A job names what it acts on ("… and close the app" is no part; a bare "… then
    cancel and …" is one). A step that moves what a close frees ("… and lend it on navi", "close my btc long. send the usdc to bob.sui")
    stays with the close, joined so the close reader reads it as its next step; "close everything" is the close reader's close of every
    position, never the wind-down list. A step said done ("once you've lent 50 usdc on navi, long …", "after i lend …", "once 50 usdc is
    lent …", "… after sending 5 usdc to bob.sui and lending …") is that step, put first — a job only with a subject and its own market
    ("after you've closed my btc long"); a bare "once closed" stays with the order. An order said right after a step with nothing
    between ("lend 5 usdc on navi long sui $10") or after next / later / a numbered list ("1) lend … 2) long …") is its own part, never
    sized by the step ("followed by" too); an order after a step no split reads is said with it, one tap keeping both (_lost). Steps
    side by side joined by a separator the step readers don't read (". ", " - ", "&", "+", "plus", none) are read and named joined by
    "then"; money to someone said with a deposit verb ("chuck 5 usdc to bob.sui", "fund bob.sui with 5 usdc") is a send. A polite
    request ending in "?" ("could you long sui $10 then lend …?") is a request (reviews 2026-11-28).
A perps deposit right before the order is deposit_then_trade's (kivy/wordings.py; "af" read as Aftermath for it, as perpslend.af
does) unless more follows the order. Each part gets code_answer's last look too.
  reply(msg, address, history)  the answer, or None when the message is not one perps order with money steps or a job around it.
  steps_after(trade)            True when money steps follow the order in a trade part (deposit_then_trade then leaves it to reply).
  step_in(text)                 True when a part of text after a separator is a money step (perpwords.step_after: after a stop-loss).
  takes(msg)                    True when reply() answers msg itself (the read guard's order rules and deposit_then_trade step aside then).
  order_clause(text) / job_at   the order's own words (the read guard's "with N usdc"); text starts a job on an open position.
  named_after(text) / say_step  'Then say "…" for the send.' for the parts after a separator in text (the read guard's own order answers);
                                for one money step (the close reader's "send … and close my long").
"""
# How it runs: called by kivy/wordings.py (wallet_wording, right after deposit_then_trade) and kivy/intent.py (the typo path, before
# the send reader), both after the read guard has seen the whole message. Each part gets the answer it gets when typed alone: _part
# runs it through code_answer, the ONE chat order (server.py hands it in), so every reader, guard and last look sees that part on its
# own. The other reader modules are imported at the END (they import each other in a cycle).
from bisect import bisect_left, bisect_right
import re
from . import perpwords as PERPWORDS
from .config import K
from .intentwords import QUESTION_RE
from .patterns import MKT_SPACE_RE, NAME_SPAN, NAME_SPAN_RE

code_answer = None         # server.py's (the ONE chat order): set by server.py once it is defined (a module never imports server.py)

# words in front of a step: "please", "ok", "also", "i want to", "can you" (tidy_wording keeps some of them). *+: the run of them is
# never given back word by word — none of them starts what may follow (a verb, a side, a market word followed by its side), so the
# match is the same, and a run of "and, and, …" before every cut is read once each time, not twice (2026-12-04)
_LEAD = (r"(?:(?:please|pls|plz|ok|okay|so|now|hey|hi|kivy|also|first|and|then|afterwards|later|next|finally|lastly)[\s,]+)*+"
         r"(?:(?:can|could|would)\s+you\s+(?:please\s+)?|i\s+(?:want|wanna|would\s+like|need)\s+to\s+|i'?d\s+like\s+to\s+|let'?s\s+)?")
# a money step's verb: the send reader's (sends.SEND_VERB_RE, typos too), the swap reader's (patterns.SWAP_VERB_RE: swap, convert,
# trade, exchange; "change 2 sui to usdc" and "turn 2 sui into usdc" are swaps too), lending, withdrawals, staking, claims
_VERB = (r'(?:lend|supply|deposit|put|park|stake|unstake|swap|convert|exchange|trade|change|turn|send|sned|snd|transfer|trasnfer|tranfer|'
         r'trnasfer|pay|give|tip|withdraw|redeem|take|pull|move|shift|claim|sweep|cash\s+out|add|fund|top\s*up|refill|chuck)')   # the last five:
# money put into the perps account ("add 10 usdc to my perps then long sui $10 3x and send …": deposit_then_trade leaves it here; review 2026-11-28)
MONEY_RE = re.compile(r'^\s*' + _LEAD + r'(?P<v>' + _VERB + r')\b', re.I)
# "sell 2 sui for usdc", "buy sui with 5 usdc": a swap between two of Kivy's coins — never an order ("buy doge", "sell sui $10 3x")
SPOT_RE = re.compile(r'^\s*' + _LEAD + r'(?P<v>sell|buy)\s+(?P<a>[^,;]+?)\s+(?:for|to|into|with|using)\s+(?P<b>[^,;]+)', re.I)
# the order said first in its part: "long dogecoin $10", "go long on sui", "open a btc long", "i want to short eth 3x", "dogecoin long"
# — never a remark ("he is long sui", "so long", "…, bob long sui $10 lol": the word before the side must be a market) or a time
# ("hold it long term")
ORDER_RE = re.compile(r'^\s*' + _LEAD + r'(?:go\s+|open\s+(?:a\s+|an\s+|my\s+)?|take\s+(?:a\s+)?|place\s+(?:a\s+)?|enter\s+(?:a\s+)?)?'
                      r'(?:(?P<free>[a-z0-9&$]+)\s+)?(?:long|short)\b(?![\s-]+(?:term|run|haul|while|time)\b)', re.I)
# "buy doge $10 2x", "sell eth $10 2x": a perps order said with buy / sell (the order reader reads it so) — only with a leverage or a
# perps word, and never the swap "sell 2 sui for usdc" (a money step)
BUYSELL_RE = re.compile(r'^(\s*' + _LEAD + r')(?P<bs>buy|sell)\b', re.I)
# a stop-loss / take-profit typed with the order is part of it, never a money step ("long sui $10 and put a stop loss at 0.8")
TPSL_RE = re.compile(r'^\s*' + _LEAD + r'(?:(?:put|set|add|place)\s+(?:a\s+|an\s+|my\s+|the\s+)?)?(?:stop[\s-]*loss|take[\s-]*profit|sl|tp|trailing|stop)\b', re.I)
# where one part ends and the next begins: a comma, semicolon, "(", the end of a sentence, "&", "+", a dash, or and / then / plus /
# also / after that (_END_RE); before "but", "before that", "after you" (read by _FIRST), and before a money verb with nothing
# between ("long doge $10 send 5 usdc to bob.sui"): the next part is only taken when its words are an order or a money step
_LIST = r'(?:\(\d\)|\d[.)]|#\d|step\s*\d+\s*[:.)-]?)'      # "2)", "2.", "(2)", "step 2:": the next item of a numbered list (review 2026-11-28)
_END = (r'(?<=\S)\s+' + _LIST + r'\s+'
        r'|\s*(?:[,;(]|[.!](?=\s)|(?<=\s)[&+](?=\s)|(?<=\s)[-–—](?=\s))\s*(?:(?:and|plus)\s+)?(?:then\s+|after\s+that,?\s+|afterwards,?\s+|also\s+|next,?\s+|later,?\s+|'
        + _LIST + r'\s+)?'
        r'|(?<=\S)\s+(?:and\s+then|then|and\s+next|and\s+later|and|plus|after\s+that,?|afterwards,?|also|next,?|later,?|followed\s+by(?:\s+an?)?)\s+')
_END_RE = re.compile(_END, re.I)
SEP_RE = re.compile(_END + r'|(?<=\S)\s+(?=(?:but|before\s+(?:that|you)|after\s+you|once\s+you|when\s+you|as\s+soon\s+as\s+you|' + _VERB + r')\b)', re.I)
# the words a part starts with that put it first ("but first", "before that", "after you", "once you") or only join it ("but", "before
# you": the part before still comes first)
_FIRST = re.compile(r"(?:(?:and|but|so)\s+)?(?:(?P<rev>first(?:\s+of\s+all)?|before\s+(?:that|this|you\s+do\s+(?:that|this|it)|doing\s+(?:that|this|it))|"
                    r"(?:after|once|when|as\s+soon\s+as)\s+you(?:'ve|\s+have)?)"
                    r"|before\s+you)?[\s,]*", re.I)
# a step said done ("once you've lent 50 usdc on navi, long sui $10", "long sui $10 after sending 5 usdc to bob.sui", "after you've closed
# my btc long, …"): the same step said as a request, put first — it was dropped, and the order took the step's 50 as its size (review
# 2026-11-28)
_TENSE = {'lent': 'lend', 'lending': 'lend', 'supplied': 'supply', 'supplying': 'supply', 'deposited': 'deposit', 'depositing': 'deposit',
          'parked': 'park', 'parking': 'park', 'putting': 'put', 'staked': 'stake', 'staking': 'stake', 'unstaked': 'unstake', 'unstaking': 'unstake',
          'swapped': 'swap', 'swapping': 'swap', 'converted': 'convert', 'converting': 'convert', 'exchanged': 'exchange', 'exchanging': 'exchange',
          'traded': 'trade', 'changed': 'change', 'turned': 'turn', 'sent': 'send', 'sending': 'send', 'transferred': 'transfer',
          'transfered': 'transfer', 'transferring': 'transfer', 'paid': 'pay', 'paying': 'pay', 'gave': 'give', 'given': 'give', 'giving': 'give',
          'tipped': 'tip', 'tipping': 'tip', 'withdrew': 'withdraw', 'withdrawn': 'withdraw', 'withdrawed': 'withdraw', 'withdrawing': 'withdraw',
          'redeemed': 'redeem', 'redeeming': 'redeem', 'took': 'take', 'taken': 'take', 'pulled': 'pull', 'moved': 'move', 'moving': 'move',
          'shifted': 'shift', 'claimed': 'claim', 'claiming': 'claim', 'swept': 'sweep', 'sweeping': 'sweep', 'added': 'add', 'adding': 'add',
          'funded': 'fund', 'refilled': 'refill', 'sold': 'sell', 'selling': 'sell', 'bought': 'buy', 'buying': 'buy', 'opened': 'open',
          'opening': 'open', 'closed': 'close', 'closing': 'close', 'reduced': 'reduce', 'reducing': 'reduce', 'cancelled': 'cancel',
          'canceled': 'cancel', 'cancelling': 'cancel', 'canceling': 'cancel', 'flipped': 'flip', 'flipping': 'flip'}
_TENSE['lended'] = 'lend'
# a job said done ("closed", "closing"): a step put first only with a subject and its own position named ("after you've closed my btc
# long, …"); a bare "once closed" / "after closing it" is a condition on the order and stays with it (review 2026-11-28: "long eth $10,
# once closed send the usdc to bob.sui" closed a SUI long read from bob.sui)
_JOB_DONE = {'opened', 'opening', 'closed', 'closing', 'reduced', 'reducing', 'cancelled', 'canceled', 'cancelling', 'canceling', 'flipped', 'flipping'}
# the step said done after once / after / when: inflected ("lent", "sending") or as typed ("after deposit 40 usdc …" — the typo path
# makes "depositing" "deposit"), with any subject ("after i lend …", "when u send …") and "finished / done (with)" ("once you've finished
# lending …"); the order took the step's amount as its size (review 2026-11-28)
_TENSE_RE = re.compile(r"\b(?P<o>once|after|when|as\s+soon\s+as)\s+(?:(?P<s>you|u|i|we)(?:'ve|'d|'re|'m|\s+have|\s+had|\s+are|\s+am)?\s+)?"
                       r"(?:(?:finished|done|completed|through)\s+(?:with\s+)?)?"
                       r"(?P<v>" + '|'.join(sorted(_TENSE, key=len, reverse=True)) + '|' + _VERB + r')\b', re.I)
# the step said done in the passive ("once 50 usdc is lent on navi", "after it is sent to bob.sui"): the same step as a request
_PASSIVE_RE = re.compile(r"\b(?P<o>once|after|when|as\s+soon\s+as)\s+(?P<a>(?:(?:the|my|all(?:\s+(?:of\s+)?my)?)\s+)?(?:\$\s*)?\d[\d.,]*\s*[a-z]*|it|that|they|"
                         r"(?:the|my)\s+[a-z]+)\s+(?:is|are|was|were|has\s+been|have\s+been|gets?|got)\s+(?P<v>"
                         + '|'.join(sorted((k for k in _TENSE if not k.endswith('ing') and k not in _JOB_DONE), key=len, reverse=True)) + r')\b', re.I)
# the next step of a step said done, said done too ("once you've sent 5 usdc to bob.sui and lent 3 usdc on navi, long …": the lend was dropped
# and the order card came alone; review 2026-11-28)
_AND_DONE_RE = re.compile(r"(?P<j>\band\s+(?:also\s+|then\s+)?)(?P<v>" + '|'.join(sorted((k for k in _TENSE if k not in _JOB_DONE), key=len, reverse=True)) + r')\b', re.I)
# a step said with its -ing form after "followed by" ("long sui $10 followed by sending 5 usdc to bob.sui"): said as a request
_FOLLOWED_RE = re.compile(r"(?P<j>\bfollowed\s+by\s+)(?P<v>" + '|'.join(sorted((k for k in _TENSE if k.endswith('ing')), key=len, reverse=True)) + r'|going(?=\s+(?:long|short)\b))\b', re.I)
# a request that opens with "once / after / when you …": that part comes first anyway ("after you send 5 usdc to bob.sui, long sui $10")
_OPENER_RE = re.compile(r"^\s*(?:(?:ok|okay|so|and|please|pls)[\s,]+)*(?:once|after|when|as\s+soon\s+as)\s+you(?:'ve|\s+have)?\s+", re.I)
# an order said right after a money step with nothing between ("lend 5 usdc on navi long sui $10", "once you've lent 50 usdc on navi long
# sui $10"): the step's clause swallowed the order, the step was dropped and the order took the step's 50 as its size (review 2026-11-28)
_BARE_ORDER = re.compile(r'(?<=\S)\s+(?=(?:go\s+|open\s+(?:a\s+|an\s+)?)?(?:long|short)\b)', re.I)
# the word right before such an order that ties it to the step's words, never a new part: "… from navi to long sui" (in order to), "lend
# … or long sui, what's smarter", "… so he can go long"
_JOIN_WORDS = {'to', 'or', 'and', 'then', 'can', 'could', 'will', 'would', 'should', 'might', 'may', 'must', 'i', 'we', 'you', 'he', 'she',
               'they', 'not', 'go', 'gonna', 'wanna', 'want', 'be', 'is', 'are', 'am', 'was', 'were'}
_LAST_FIRST = re.compile(r'(?<![\s,])[\s,]+(?:first|before\s+that|beforehand)\s*[.!]*\s*$', re.I)   # "… but send 5 usdc to bob.sui first"; starts
# where its run of spaces and commas starts (the same match: the word never starts with one), not again from each of them (2026-12-04)
_SIDE = re.compile(r'\b(?:long|short|buy|sell|ape)\b', re.I)
_OTHER_JOB = re.compile(r'\b(?:close(?!\s+(?:enough|call|to|by)\b)|cancel|reduce|flip|reverse|borrow\w*|loan)\b', re.I)
# a job on an open position said with the order ("long eth $10 and close my btc long then send 5 usdc to bob.sui"): its own part, named in
# turn — never a second order's market (review 2026-11-28: the order was offered on the BTC to close). "close it at 2" is the order's own.
_JOB_RE = re.compile(r'^\s*' + _LEAD + r'(?P<j>close|cancel|reduce|flip|reverse)\b(?!\s+(?:it|that|this|them)\b|\s+(?:at|@|when|if|once)\b)'
                     r'(?!(?<=close)\s+(?:enough|call|to|by)\b)(?!(?<=close)\s+(?:the|my|this|that)\s+(?:position|trade|long|short)\s+(?:at|@|when|if|once)\b)', re.I)
# review 2026-11-28: "…, close enough" was named as a close; "close the position at 2" is the order's own take-profit, as "close it at 2" is
# "close it / that / them" said first, before an order ("close it then long eth $10 and send …"): a close of the position meant (it was read as
# no part, and deposit-then-trade said it couldn't read a deposit; review probe 2026-11-28)
_CLOSE_IT = re.compile(r'^(\s*' + _LEAD + r')close\s+(it|that|this|them)\b(?!\s+(?:at|@|when|if|once)\b)', re.I)
_JOB_KIND = {'close': 'close', 'cancel': 'cancel', 'reduce': 'reduce', 'flip': 'flip', 'reverse': 'flip'}
# money put INTO the perps account before the order ("put 5 usdc on af", "… chuck it in perpss"): deposit-then-trade's own flow
_PERPS_WORD = r'(?:aftermath|af|perp\w*|pere?ps\w*|preps?|peprs?|prps|margin|collateral|futures)'
_INTO_PERPS = re.compile(r'\b(?:in|into|to|on|onto)\s+(?:my\s+|the\s+|your\s+)?(?:aftermath\s+)?' + _PERPS_WORD + r'\b|^\s*(?:fund|top\s*up|refill)\b'
                         r'|\b(?:fund|top\s*up|refill)\s+(?:my\s+|the\s+|your\s+)?(?:aftermath\s+)?' + _PERPS_WORD + r'\b', re.I)   # "…, top up my perps and …"
# "add 10 usdc margin" said FIRST: money into the perps account (said after an order it is that order's own margin: is_step)
_MARGIN_DEP = re.compile(r'^\s*' + _LEAD + r'(?:add|deposit|put|fund|top\s*up|refill|chuck|move|transfer)\s+\$?\d+(?:\.\d+)?\s*(?:usdc\s+)?'
                         r'(?:as\s+|of\s+|more\s+|in\s+|into\s+)?(?:margin|collateral)\b', re.I)
# a deposit that names no place before an order most likely means the perps account: asked, never lent somewhere
_BARE_DEP = re.compile(r'^\s*' + _LEAD + r'(?:deposit|put|add|fund|top\s*up)\b(?!.*\b(?:on|in|into|to|at|onto)\s+\S)', re.I)
_KIND = {'send': 'send', 'sned': 'send', 'snd': 'send', 'transfer': 'send', 'trasnfer': 'send', 'tranfer': 'send', 'trnasfer': 'send',
         'pay': 'send', 'give': 'send', 'tip': 'send', 'lend': 'lend', 'supply': 'lend', 'put': 'lend', 'park': 'lend', 'deposit': 'deposit',
         'add': 'deposit', 'fund': 'deposit', 'top up': 'deposit', 'topup': 'deposit', 'refill': 'deposit', 'chuck': 'deposit',
         'swap': 'swap', 'convert': 'swap', 'exchange': 'swap', 'trade': 'swap', 'change': 'swap', 'turn': 'swap', 'sell': 'swap', 'buy': 'swap',
         'withdraw': 'withdrawal', 'redeem': 'withdrawal', 'take': 'withdrawal', 'pull': 'withdrawal', 'cash out': 'withdrawal', 'move': 'move',
         'shift': 'move', 'stake': 'stake', 'unstake': 'unstake', 'claim': 'claim', 'sweep': 'sweep'}
# the place money goes INTO the perps account named in a step ("… to my perps", "top up my perps"): with it, a recipient's name is no send
_PERPS_PLACE = re.compile(r'\b(?:in|into|to|on|onto)\s+(?:my\s+|the\s+|your\s+)?(?:aftermath\s+)?' + _PERPS_WORD + r'\b'
                          r'|\b(?:fund|top\s*up|refill)\s+(?:my\s+|the\s+|your\s+)?(?:aftermath\s+)?' + _PERPS_WORD + r'\b', re.I)
# a send said with a verb the send reader doesn't read: said as "send <amount> to <name>" (review 2026-11-28: "chuck 5 usdc to bob.sui"
# and "fund bob.sui with 5 usdc then long sui $10" became a USDC menu or a perps deposit, and the send was lost)
_ODD_SEND = re.compile(r'^(\s*)(?:chuck|add|fund|top\s*up|topup|refill)\s+(?:(?P<a>.+?)\s+(?:to|over\s+to|into)\s+(?P<n>' + NAME_SPAN + r')'
                       r'|(?P<n2>' + NAME_SPAN + r')\s+with\s+(?P<a2>.+?))(?=\s*$)', re.I)
# a question tag at the end is no part to say again (the cards are the approval); any other question at the end is said back
_TAG_RE = re.compile(r"(?:^|(?<=[\s,;!?]))(?:is\s+(?:that|this|it)\s+(?:ok(?:ay)?|possible|fine|alright|cool)|ok(?:ay)?|right|correct|alright|"
                     r"(?:can|could|would)\s+you(?:\s+do\s+(?:that|it|this))?(?:\s+for\s+me)?|(?:would|does|will)\s+that\s+work|"
                     r"please|pls|plz|thanks|thank\s+you|thx|ty|close\s+(?:enough|call|one)(?:\s+though)?)\s*[?.!]*\s*$", re.I)
_QTAIL_RE = re.compile(r"(?:[,;.!]|\s[-–—])\s*(?P<q>(?:what|what's|how|why|when|where|which|who|is|are|can|could|would|will|should|do|does|did)\b[^,;.!?]*\?)\s*$", re.I)


def _order_at(text):
    """True when text starts an order: its side word first, or after a market's own word ("btc long $10", "dogecoin short") — never
    after a person or any other word; or buy / sell with a leverage or a perps word ("sell eth $10 2x"), never a swap."""
    bs = BUYSELL_RE.match(text or '')
    if bs:
        m = SEP_RE.search(text, bs.end())
        own = NAME_SPAN_RE.sub(' ', text[:m.start()] if m else text)   # the order's own clause; a recipient's name is data
        return bool(re.search(r'\d\s*x\b|\bperps?\b|\blev(?:erage)?\b', own, re.I)) and not SPOT_RE.match(own)
    m = ORDER_RE.match(text or '')
    if not m:
        return False
    f = (m.group('free') or '').lower()
    return not f or f in ('just', 'a', 'an') or bool(chart_symbol(f)) or f in MARKET_NAMES


def _clause(text):
    """A part's own first clause: its words up to the next place a part may start ("send it to bob.sui then …", "send 5 usdc to
    bob.sui after you long …" -> "send it to bob.sui", "send 5 usdc to bob.sui")."""
    t = text or ''
    v = MONEY_RE.match(t) or SPOT_RE.match(t)        # after its own verb ("please lend …" is one clause)
    m = SEP_RE.search(t, v.end('v') if v else 0)
    return t[:m.start()] if m else t


def _moves(step):
    """True when a step moves something: an amount, a coin, a lending market or a recipient ("give me a chart" moves nothing)."""
    t = str(step or '')
    if re.search(r'\d|\b(?:all|half|everything|max|rest|rewards?)\b|0x[0-9a-fA-F]{6,}|(?<![\w@])@[\w-]{2,}|\b[\w-]+\.sui\b', t, re.I):
        return True
    return any(ckey(w) or lend_token(w) for w in re.findall(r'[A-Za-z][A-Za-z0-9]{1,9}', t)) or bool(_mk_of(t))


def is_step(text):
    """True when text starts a money step that moves something ("send 5 usdc to bob.sui", "lend it on navi", "sell 2 sui for usdc") —
    never a stop-loss ("put a stop loss at 0.8"), the order's own margin or leverage ("put 10 usdc as margin", "take 3x"), an order, or
    a remark ("move it to breakeven later", "give me the chart"). Only the step's own clause is read, and a recipient's name is data
    ("long.sui", "bob3x.sui")."""
    t = str(text or '')
    c = _clause(t)
    bare = NAME_SPAN_RE.sub(' ', c)
    pl = r'' if re.match(r'(?i)\s*' + _LEAD + r'(?:send|pay|give|transfer|tip)\b', c) and NAME_SPAN_RE.search(c) else r'profit|loss|'   # "send the profit to
    if TPSL_RE.match(t) or re.search(r'\b(?:' + pl + r'stop|leverage|lev)\b|\b(?:as|for|of)\s+(?:the\s+|my\s+)?(?:margin|collateral)\b'   # bob.sui": a send
                                     r'|\d\s*(?:usdc\s+)?(?:margin|collateral)\b|\d\s*x\b|\b(?:all|everything|it\s+all)\s+in\s*$', bare, re.I):   # "put it all in": all-in
        return False
    sp = SPOT_RE.match(bare)
    if sp:
        coin = lambda s: any(ckey(w) for w in re.findall(r'[A-Za-z][A-Za-z0-9]{1,9}', s))
        return coin(sp.group('a')) and coin(sp.group('b')) and not re.search(r'\d\s*x\b|\$', bare, re.I)
    return bool(MONEY_RE.match(c)) and not _SIDE.search(bare) and _moves(c)


def _to_someone(step):
    """True when a step moves money to a person ("chuck 5 usdc to bob.sui", "fund bob.sui with 5 usdc"): a recipient's name in its own
    clause and no perps account named there."""
    c = _clause(step or '')
    return bool(NAME_SPAN_RE.search(c)) and not _PERPS_PLACE.search(NAME_SPAN_RE.sub(' ', c))


def _job_syms(text):
    """The markets a job names in its own words ("close my btc long then send …" -> BTC): a recipient's name is no market."""
    c = _cuts(text or '')
    return _syms_in(text[:c[0][0]] if c else text or '')


def _kind(step):
    """What a money step is called in a sentence ("the send", "the lend"); a job on an open position too ("the close", "the stop-loss")."""
    if TPSL_RE.match(step or ''):
        return 'take-profit' if re.search(r'(?i)take[\s-]*profit|\btp\b', step) else 'stop-loss'
    j = _JOB_RE.match(step or '')
    if j:
        return _JOB_KIND[j.group('j').lower()]
    m = MONEY_RE.match(step or '') or SPOT_RE.match(step or '')
    k = _KIND.get(re.sub(r'\s+', ' ', m.group('v').lower()), 'first step') if m else 'first step'
    if k == 'deposit' and _to_someone(step):
        return 'send'                                # "chuck 5 usdc to bob.sui", "fund bob.sui with 5 usdc": money to someone
    return k


def _what(step):
    """What a part of money steps is called: "send", "withdrawal and the send"."""
    ks = [_kind(step)]
    for _, e, _ in _cuts(step):
        if is_step(step[e:]) and _kind(step[e:]) not in ks:
            ks.append(_kind(step[e:]))
    return ' and the '.join(ks)


_KNOWN_SEP = re.compile(r'(?i)^\s*(?:,|(?:,\s*)?(?:(?:and\s+)?then|and))\s*$')   # never a bare space ("send … lend …": none at all)


def _said(part):
    """Steps side by side as the step readers read them: two steps joined by a separator those readers don't know (". ", " - ", "&",
    "+", "plus", "after that", "also", none at all) are joined by "then" (review 2026-11-28: "send 5 usdc to bob.sui. lend 3 usdc on
    navi" built the send alone, and the lend was dropped); ",", "and" and "then" stay as typed."""
    t, out, at = part or '', [], 0
    job = _JOB_RE.match(t)
    for s, e, _ in _cuts(t):
        if s < at or not is_step(t[e:]):
            continue
        if job and job.group('j').lower() in ('close', 'reduce') and not out:   # the step after a close moves what it frees: joined so the close
            out.append(t[:s].rstrip(' )') + ' then ' if not CLOSE_THEN_RE.match(t, s) else t[:e])   # reader reads it as its next step
            at = e                                   # (review 2026-11-28: "close my btc long. send the usdc to bob.sui" lost the send)
        elif not _KNOWN_SEP.match(t[s:e]) and is_step(t[at:s]):   # a step on both sides ("could you send …": one)
            out.append(t[at:s].rstrip(' )') + ' then ')
            at = e
    return ''.join(out) + t[at:]


def _clean(part):
    """A part as the user will say it again: no leading "and / then / also / please", no trailing punctuation, a send's typo said right,
    steps side by side joined the way the step readers read them (_said)."""
    p = re.sub(r'(?i)^\s*(?:(?:and|then|also|please|pls|plz|so)[\s,]+)+', '', _said(part or ''))
    p = re.sub(r'(?i)^(\s*)(?:sned|snd)\b', r'\1send', p)
    p = re.sub(r'(?i)^(\s*)(?:trasnfer|tranfer|trnasfer)\b', r'\1transfer', p)
    os_ = _ODD_SEND.match(p.rstrip(' ,.;!?()'))
    if os_ and _to_someone(p):                       # "chuck 5 usdc to bob.sui" -> "send 5 usdc to bob.sui": the words the send reader reads
        p = '%ssend %s to %s' % (os_.group(1), os_.group('a') or os_.group('a2'), os_.group('n') or os_.group('n2'))
    return p.strip(' ,.;!?()')


def _cuts(t):
    """Every place one part may end and the next begin, in order: (where the words before it end, where the next part starts, put
    first?)."""
    out = []
    for m in SEP_RE.finditer(t or ''):
        f = _FIRST.match(t, m.end())
        if out and m.start() < out[-1][1]:            # inside the last cut's words ("but | before that"): the same place, one cut
            continue                                 # (review 2026-11-28: an empty part answered with the help menu)
        if t[:m.start()].strip() and t[f.end():].strip():
            out.append((m.start(), f.end(), bool(f.group('rev'))))
    return out


def _split(msg):
    """The parts of a message that holds a perps order and money steps, as said: [['order' | 'step' | 'job', text, put first?], …] —
    money steps side by side are one part (a chain may join them: "withdraw 5 usdc from navi and send it to bob.sui"); a job is a
    close, cancel, reduce or flip of an open position — or None when the message is not that: no order, no money step, or words
    before the order that are no money step or job ("pump is coming, long sol")."""
    t = _tense(msg)
    # a close said first ("close my btc long then long eth $10 and send …") is its own part too: the close's market was offered as the
    # order's (review 2026-11-28)
    k0 = 'order' if _order_at(t) else 'step' if is_step(t) or _MARGIN_DEP.match(t) else 'job' if _job(t) or _CLOSE_IT.match(t) else None
    if not k0:
        return None
    segs = [[k0, 0, False]]
    for s, e, rv in _cuts(t):
        r = t[e:]
        last = segs[-1]
        order = next((t[x[1]:] for x in reversed(segs) if x[0] == 'order'), '')
        k = 'order' if _order_at(r) and not (last[0] == 'job' and _held(r)) else 'step' if is_step(r) else \
            'job' if _job(r) or _other_pos(r, order) else None
        if k and (k in ('order', 'job') or last[0] == 'order' or rv or last[0] == 'job' and not _with_close(t[last[1]:s], r)):
            last.append(s)
            segs.append([k, e, rv])
    segs[-1].append(len(t))
    parts = []
    for k, a, rv, b in segs:
        x = t[a:b]
        lf = _LAST_FIRST.search(x)                   # "… long sui $10 first", "… send 5 usdc to bob.sui first": that part first
        parts.append([k, x[:lf.start()] if lf else x, rv or bool(lf)])
    parts = [p for p in parts if p[1].strip(' ,.;:!?()-–—&+')]   # never an empty part
    kinds = [p[0] for p in parts]
    return parts if 'order' in kinds and ('step' in kinds or 'job' in kinds) else None   # an order and a job alone too: "close my btc long
    # then long eth $10" offered an order on the BTC being closed, "long eth $10 and close my btc long" never named the close (review 2026-11-28)


def _tense(msg):
    """msg with a step said done after "once / after / when (you('ve))" said as a request ("after sending 5 usdc" -> "after you send 5
    usdc"), a comma between a money step and an order said right after it (_comma), and an opening "once / after / when you" left
    off when an order or a money step follows it (that part comes first)."""
    t = re.sub(r'(?i)^\s*(?:\(1\)|1[.)]|#1|step\s*(?:1|one)\s*[:.)-]?)\s+', '', str(msg or ''))   # "1) lend … 2) long …": the list's first marker
    t = _PASSIVE_RE.sub(lambda m: '%s you %s %s' % (m.group('o'), _TENSE[m.group('v').lower()], 'them' if m.group('a').lower() == 'they' else m.group('a')), t)
    t = _FOLLOWED_RE.sub(lambda m: m.group('j') + _TENSE.get(m.group('v').lower(), 'go'), t)   # "… followed by sending 5 usdc to bob.sui": a request
    t = _TENSE_RE.sub(lambda m: _done(m, t), t)
    d = next((m for m in _TENSE_RE.finditer(t) if m.group('v').lower() not in _JOB_DONE), None)
    if d:                                            # "… and lent 3 usdc on navi" after it: that step said as a request too
        t = t[:d.end()] + _AND_DONE_RE.sub(lambda m: m.group('j') + _TENSE[m.group('v').lower()], t[d.end():])
    t = _comma(t)
    op = _OPENER_RE.match(t)
    return t[op.end():] if op and (_order_at(t[op.end():]) or is_step(t[op.end():]) or _JOB_RE.match(t[op.end():])) else t


def _done(m, t):
    """A step said done, said as a request ("after sending 5 usdc" -> "after you send 5 usdc", "after i lend" -> "after you lend"); a job
    only with a subject and its own market ("after you've closed my btc long"), else as typed."""
    v = m.group('v').lower()
    if v in _JOB_DONE:
        c = SEP_RE.search(t, m.end())
        if not m.group('s') or not _syms_in(t[m.end():c.start() if c else len(t)]):
            return m.group(0)
    return '%s you %s' % (m.group('o'), _TENSE.get(v, re.sub(r'\s+', ' ', m.group('v'))))


# _comma's quick checks (2026-12-04): the letters a step or a job before the order must hold (is_step: a money verb, or sell / buy;
# _JOB_RE: a job word; no word edges asked, so a cut ending mid-text cannot hide one), and the order's side words
_MAYBE_STEP = re.compile(_VERB + r'|close|cancel|reduce|flip|reverse|sell|buy', re.I)
_SIDE_WORD = re.compile(r'\b(?:long|short)\b', re.I)


def _comma(t):
    """t with a comma where an order follows a money step's own words with nothing between (_BARE_ORDER) — "lend 5 usdc on navi long
    sui $10" -> "lend 5 usdc on navi, long sui $10"; a recipient's name ("long.sui") is never an order, and the order names its market
    after its side word ("top up the margin on my sui long with 5 usdc" is a position; "swap my sui long to btc long" no order)."""
    names = [(m.start(), m.end()) for m in NAME_SPAN_RE.finditer(t)]
    starts = {e for _, e, _ in _cuts(t)}             # "… on navi then short …": a separator is there already
    seps = None
    for m in _BARE_ORDER.finditer(t):
        if m.end() in starts or any(a <= m.end() < b for a, b in names):
            continue
        head, rest = t[:m.start()], t[m.end():]
        prev = re.search(r"([A-Za-z']+)\W*$", head)
        if prev and prev.group(1).lower() in _JOIN_WORDS:
            continue
        # Two quick checks that only skip what the full check below refuses, without cutting head and rest again for every side word
        # ("long eth long eth …", 2,000 characters: ~1 s of CPU, 2026-12-04): (1) no step or job letters before the order; (2) two side
        # words or more before the first separator after the order (the order's own words reach at least that far: a separator match
        # starting after m.end() reads the same there as in rest — rest starts with a letter after a space — and a match of the whole
        # text that runs across m.end() gives no bound, so then nothing is skipped).
        if not _MAYBE_STEP.search(t, 0, m.start()):
            continue
        if seps is None:
            seps = [(x.start(), x.end()) for x in SEP_RE.finditer(t)]
            sep_end = [x[1] for x in seps]
            side_s, side_e = zip(*[w.span() for w in _SIDE_WORD.finditer(t)]) if _SIDE_WORD.search(t) else ((), ())
        k = bisect_right(sep_end, m.end())               # the first match of the whole text that ends after m.end()
        low = len(t) if k == len(seps) else seps[k][0] if seps[k][0] >= m.end() else m.end()
        if bisect_right(side_e, low) - bisect_left(side_s, m.end()) >= 2:
            continue
        cs, rc = [e for _, e, _ in _cuts(head)], _cuts(rest)
        own = rest[:rc[0][0]] if rc else rest        # the order's own words, its market after the side word, one side only
        h = head[cs[-1] if cs else 0:]               # a money step's words, or a job's ("close my btc long long eth $10 then …"; review 2026-11-28)
        whole = prev and (prev.group(1).lower() in ('long', 'short', 'longs', 'shorts', 'position', 'positions', 'trade', 'trades') or chart_symbol(prev.group(1)))
        if (is_step(h) or _JOB_RE.match(h) and whole) and _order_at(rest) and MKTSLOT.sym(own) and len(re.findall(r'(?i)\b(?:long|short)\b', own)) == 1:
            return head + ', ' + rest
    return t


def _job(text):
    """True when text starts a job that names what it acts on ("close my btc long", "cancel my orders", "close everything"), never a
    remark ("… and close the app", "… and reduce risk"): an order and a job alone are a request of two parts (review 2026-11-28)."""
    j = _JOB_RE.match(text or '')
    if not j:
        return False
    m = SEP_RE.search(text, j.end())
    c = NAME_SPAN_RE.sub(' ', text[j.end():m.start() if m else len(text)])
    if not c.strip(' ,.;!?') and j.group('j').lower() in ('cancel', 'flip', 'reverse'):
        return True                                  # "… then cancel and send …": a cancel / flip on its own, named (never the order dropped)
    return bool(_syms_in(c) or re.search(r'(?i)\b(?:positions?|longs?|shorts?|trades?|orders?|everything|all|them)\b', c))


def _held(text):
    """True when text starts "<market> long / short" with no size or leverage in its own clause ("eth long" in "close my sui short and
    eth long"): after a close it names another open position, never a new order."""
    m = ORDER_RE.match(text or '')
    return bool(m and m.group('free') and m.group('free').lower() not in ('just', 'a', 'an')) and not MARKETASK.SIZED_RE.search(_clause(text))


def _with_close(job, step):
    """True when a money step right after a close or a reduce moves what the close frees ("close my sui long and lend it on navi",
    "… and send the usdc to bob.sui"): one part, the close reader's own next step. A step with its own amount is its own part."""
    j = _JOB_RE.match(job or '')
    return bool(j) and j.group('j').lower() in ('close', 'reduce') and not re.search(r'\d|\b(?:half|all|max|quarter|third)\b', NAME_SPAN_RE.sub(' ', _clause(step)), re.I)


def _other_pos(text, order):
    """A stop-loss / take-profit for an open position of another market than the order's ("long eth $10 and set stop loss on my btc at
    80000"): a job on that position, never the new order's own stop-loss (review 2026-11-28: it was pinned on the ETH order)."""
    if not TPSL_RE.match(text or '') or not order:
        return False
    on = re.search(r'(?i)\bon\s+(?:my|the)\s+([a-z][a-z0-9&]*)', _clause(text))
    sym = on and (chart_symbol(on.group(1)) or MARKET_NAMES.get(on.group(1).lower()))
    return bool(sym) and sym != MKTSLOT.sym(order)


def steps_after(trade):
    """True when a trade part that starts with an order ("long sui $10 and send 3 usdc to bob.sui") has money steps after the order:
    deposit_then_trade steps aside, and reply() keeps every part."""
    parts = _split(trade)
    return bool(parts) and parts[0][0] == 'order'


def step_in(text):
    """True when a part of text after a separator is a money step ("stop loss at 0.8 and send 5 usdc to bob.sui"), never a remark
    ("stop loss at 0.5 and move it to breakeven later"): the stop-loss ends there (perpwords.step_after)."""
    return any(is_step(text[e:]) for _, e, _ in _cuts(text or ''))


def takes(msg):
    """True when reply() answers msg itself — orders with money steps around them, every order part clean (no close inside it): the
    read guard's own order rules (two orders, an order with a stop-loss or a close) then leave it here, and only then (review
    2026-11-28: they stepped aside for a message this reader declined, and the close's market was offered as an order)."""
    t = str(msg or '')
    if _asks(t) or CHAIN_BOT.search(t) or BORROW_RE.search(t):
        return False
    parts = _split(_untag(t)[0])
    return bool(parts) and not any(k == 'order' and _OTHER_JOB.search(PERPWORDS.order_tpsl(_clean(x))[0]) for k, x, _ in parts)


def _asks(t):
    """True when t is a question (QUESTION_RE) — once a polite lead and the "?" are off: "could you long sui $10 then lend 5 usdc on
    navi?" is a request (review 2026-11-28: the lend was dropped)."""
    return bool(QUESTION_RE.search(re.sub(r'\?+\s*$', '', re.sub(r'(?i)^\s*(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?)', '', t or ''))))


def named_after(text):
    """' Then say "…" for the send.' for the money steps or job after a separator in text, or '': a reader that answers only the order
    names the rest (the read guard's "long eth $10 and close it then send 5 usdc to bob.sui"; review 2026-11-28)."""
    t = text or ''
    for _, e, _ in _cuts(t):
        if is_step(t[e:]) or _JOB_RE.match(t[e:]):
            x = _clean(t[e:])
            return ' ' + _then([(x, _what(x))])
    return ''


def say_step(step):
    """' Then say "send 5 usdc to bob.sui" for the send.' for a money step a reader leaves for later (the close reader's "send … and close my
    long": the close from its own words, the step named)."""
    x = _clean(step)
    return (' ' + _then([(x, _what(x))])) if x else ''


_LOST_PREV = {'then', 'and', 'also', 'next', 'later', 'now', 'afterwards', 'after', 'that', 'week', 'day', 'tomorrow', 'today', 'tonight',
              'please', 'pls', 'plz', 'plus', 'finally', 'lastly', 'second', 'secondly', 'two'}   # words an order may follow a step after


def _lost(t):
    """An order sized in its own words after a money step that no split here reads ("lend 50 usdc on navi and next week long sui $10"):
    never the order alone, never sized by the step — both said, one tap keeps both (review 2026-11-28). None otherwise."""
    sl = MKTSLOT.read(t)
    if not sl or not MKTSLOT.sym_of(sl) or sl.get('where') != 'after':
        return None
    head, own = t[:sl['side_s']], _clean(order_clause(t[sl['side_s']:]))
    prev = [w for w in re.findall(r"[A-Za-z']+|[^\sA-Za-z']", head) if w.lower() not in ('go', 'open', 'a', 'an')][-1:]
    if prev and re.match(r"[A-Za-z']", prev[0]) and prev[0].lower() not in _LOST_PREV:
        return None                                  # a remark ("…, he is long sui $10"): the side word follows no separator
    v = re.search(r'\b' + _VERB + r'\b', head, re.I)
    if not v or not MARKETASK.SIZED_RE.search(own) or not re.search(r'\d|\b(?:all|half|everything|max)\b', NAME_SPAN_RE.sub(' ', head[v.start():]), re.I):
        return None
    step = _clean(re.sub(r'(?i)[\s,;.&+-]*(?:(?:and|then|plus|so|also|next|later|now|after\s+that|afterwards|(?:next|this)\s+(?:week|day|month|time)|tomorrow|today|tonight)\b[\s,]*)*$', '', head[v.start():]))
    if not is_step(step):
        return None
    return {'text': 'That reads as two steps — "%s" and "%s". Each is its own approval, so they come one at a time.' % (step, own),
            'widget': {'type': 'choose', 'options': [{'label': 'The %s, then the order' % _kind(step), 'ask': '%s then %s' % (step, own)},
                                                     {'label': 'Only the order', 'ask': own}]}}


def job_at(text):
    """True when text (after its separator) starts a job on an open position ("and close my sui long"), never "close it at 2"."""
    return _job(re.sub(r'(?i)^[\s,;+&]*(?:(?:and|then|with)\s+)*', '', text or ''))


def order_clause(text):
    """The order's own words in text that starts with an order: up to the first part after it that is a money step, another order or a
    job ("long eth $10 and send 5 usdc to bob.sui and buy some wal with 3 usdc" -> "long eth $10"), so the read guard never reads a
    later step's "with 3 usdc" as the order's size (review 2026-11-28)."""
    t = _tense(text)
    for s, e, _ in _cuts(t):
        r = t[e:]
        if _order_at(r) or is_step(r) or _JOB_RE.match(r):
            return t[:s]
    return t


def _untag(t):
    """(the message without a question tag at its end, a question at its end to say back or '')."""
    m = _TAG_RE.search(t)
    if m and t[:m.start()].strip(' ,;.!?-'):
        return t[:m.start()].rstrip(' ,;.!?-'), ''
    m = _QTAIL_RE.search(t)
    if m and t[:m.start()].strip():
        p = re.sub(r"(?i)^(?:can|could|would|will)\s+you\s+(?:please\s+)?(?:(?:also|then|now|too)\s+)*", '', m.group('q')).rstrip(' ?')
        p = re.sub(r"(?i)\s+(?:too|as\s+well|also|after(?:wards)?|after\s+that|please|pls|for\s+me)\s*$", '', p)
        if p != m.group('q').rstrip(' ?') and (_order_at(p) or is_step(p)):   # "…, could you then long sui $10?" is a part, never a question
            return '%s, then %s' % (t[:m.start()].rstrip(' ,;.!-–—'), p), ''   # to say back (review 2026-11-28)
        return t[:m.start()], m.group('q')
    return t, ''


def _is_order(order, sl, sym):
    """A real order: a market Kivy trades, or a size / leverage typed with the word in the market slot ("…, so long" is no order)."""
    return bool(sym) or bool(MARKETASK.SIZED_RE.search(order or '')) and bool(sl)


def reply(msg, address, history=None):
    """One perps order and money steps in one message: every part kept, the first one answered, the rest named (see the module note).
    None otherwise."""
    t = str(msg or '')
    if not code_answer or _asks(t) or CHAIN_BOT.search(t) or BORROW_RE.search(t):
        return None                                  # a question, a bot or a borrow: their own answers (the read guard has seen the rest)
    t, q = _untag(t)
    parts = _split(t)
    if not parts:
        return _lost(_tense(t))
    run = [p for p in parts if p[2]][:1] + [p for p in parts if not p[2]] + [p for p in parts if p[2]][1:]   # the part put first, first
    oi = next((i for i, p in enumerate(run) if p[0] == 'order'), None)
    osym = MKTSLOT.sym(PERPWORDS.trade_extras(_clean(run[oi][1]))[0]) if oi is not None else None
    ji = next((i for i, p in enumerate(run) if i > oi and p[0] == 'job' and osym and osym in _job_syms(_clean(p[1]))), None) if osym else None
    if ji is not None:                               # "short btc $10 and close my btc long": the close first, then the order — one net position
        run.insert(oi, run.pop(ji))                  # per market, so the order first would shrink the long and the close flatten it (review 2026-11-28)
    if sum(1 for p in parts if p[0] == 'order') > 1:
        r = _two_orders(run)
    else:
        r = _order_first(run, address, history) if run[0][0] == 'order' else _step_first(run, address, history)
    if r and q:                                      # "…, what are the fees?": the question is said back, never folded into a step
        r = dict(r, text=(str(r.get('text') or '').rstrip() + ' Ask "%s" on its own and I\'ll answer it.' % q).strip())
    return r


def _two_orders(run):
    """Two orders and a money step: one order at a time — each choice is the whole request with one of the orders (as deposit then
    trade asks, perpwords.orders_reply). run is in the order the parts come: a step put first ("…, but first send …") stays first."""
    steps = [_clean(x) for k, x, _ in run if k != 'order']
    first = run[0][0] != 'order'
    joined = ' and '.join(_clean(x) for k, x, _ in run if k == 'order')
    orders = PERPWORDS.split_orders(joined) or [_clean(x) for k, x, _ in run if k == 'order']
    head = steps[0] if first else ''
    after = steps[1:] if first else steps
    keep = lambda o: ' then '.join(([head] if head else []) + [o] + after)
    return PERPWORDS.orders_reply(head, orders, _kind(head) if first else None, keep)


def _then(names, first=None):
    """'Then say "long DOGE $10" for the order, then "send 5 usdc to bob.sui" for the send.' — every part still to come, in order;
    with first: 'First the lend below, then say …' (for a card whose own text the page hides under its slider)."""
    s = ', then '.join('"%s" for the %s' % n for n in names)
    return ('First the %s below, then say %s.' % (first, s)) if first else ('Then say %s.' % s)


def _with(r, line, lead):
    """A reply with one more sentence: line after its text, or lead in front of it when the text starts "Slide to choose" — the page
    hides that text under a slider card, and a sentence behind it would never be seen."""
    t = str((r or {}).get('text') or '')
    return dict(r or {}, text=(lead + ' ' + t) if re.match(r'(?i)\s*slide\s+to\s+choose\b', t) else (t.rstrip() + ' ' + line).strip())


def _part(text, address, history):
    """The answer one part gets when typed alone: code_answer's (its wording, typo and paused-market steps, every reader, the intent
    reader, and the last look — perps money is never a wallet card or a wallet send). None when it would go to the AI."""
    from . import chains as CH                        # (the move-in reading checks the whole message, never this part alone: chains.movein_top)
    h0, CH._MOVEIN_SEEN.hold = getattr(CH._MOVEIN_SEEN, 'hold', 0), 1
    try:
        return code_answer(text, list(history or []), address)[0]
    except Exception as exc:
        print('kivy ordersteps: %s' % str(exc)[:160], flush=True)
        return None
    finally:
        CH._MOVEIN_SEEN.hold = h0


def _keep_asks(w, keep):
    """Each choice of the order reader's own question (a widget) said inside the whole request: keep(the choice's order)."""
    for o in (w or {}).get('options') or []:
        if _order_at(str(o.get('ask') or '')):
            o['ask'] = keep(o['ask'])
    return w


def _check(trade, keep, step, address=None):
    """The order said after a money step, checked before the step is offered (the order reader's own checks): ('ok', the order as Kivy
    will take it — "long DOGE $10 3x, stop loss at 0.8" —, a sentence about its extras, its market, its side, the order as typed),
    ('ask', a question whose every choice keeps the whole request: keep(the order)), ('nope', a sentence: no market Kivy trades), or
    None when it is no order Kivy reads here (a close in it: the readers say what to type, as before)."""
    order, extras = PERPWORDS.trade_extras(trade)
    if _OTHER_JOB.search(order):
        return None
    order = BUYSELL_RE.sub(lambda m: m.group(1) + ('long' if m.group('bs').lower() == 'buy' else 'short'), order, count=1)   # "sell eth $10 2x" = short
    accts = xw_accounts(address) if address else []
    ow = PERPWORDS.other_wallet(order, [n for x in accts for n in list(x.get('n') or []) + (x.get('w') or '').lower().split()[:1]])
    if ow:                                           # "…then long sui $10 from my ledger wallet": the connected wallet only, as deposit
        return None if len(accts) > 1 else ('ask', PERPWORDS.wallet_reply(ow))   # then trade says (several connected: the cross-account reader)
    typed = order + ((', ' + extras) if extras else '')
    keep2 = lambda o: keep(o + ((', ' + extras) if extras else ''))
    orders = PERPWORDS.split_orders(order)
    if orders:                                       # "long and short btc 2x": one order at a time
        return 'ask', PERPWORDS.orders_reply('', orders, step, keep2)
    side = re.search(r'(?i)\b(long|short)\b', order).group(1).lower()
    t2 = MKT_SPACE_RE.sub(lambda x: (x.group(1) + x.group(2)) if chart_symbol(x.group(1) + x.group(2)) else x.group(0), order)
    sl = MKTSLOT.read(t2)                            # the order's market: its market slot only, a full name works there
    sym = MKTSLOT.sym_of(sl)
    if not _is_order(t2, sl, sym):
        return None
    ta = trade_ask(t2)                               # two markets ("long sui and eth $10") or two sides: the order reader's own question
    if ta:
        if (ta.get('widget') or {}).get('options'):
            return 'ask', dict(ta, widget=_keep_asks(ta['widget'], keep2))
        return 'ask', dict(ta, text=ta['text'] + ' Say it again with the %s first, in one message.' % step)
    if not sym:
        if sl['kind'] in ('ambiguous', 'currency'):   # "…then long spx $10": SPX6900 or the S&P 500? each choice keeps the request
            ma = MARKETASK.which(t2)
            if ma:
                return 'ask', dict(ma, widget=_keep_asks(ma['widget'], keep2))
        hit = MARKETASK.near(sl['word']) if sl['kind'] == 'unknown' else None
        if hit:                                      # "dogecoins": "Did you mean DOGE (Dogecoin)?" — one tap that keeps the request
            return 'ask', {'text': "%s isn't one of the perps markets I can trade. Did you mean %s?" % (sl['word'].upper(), MARKETASK.named(hit)),
                           'widget': {'type': 'choose', 'options': [
                               {'label': '%s %s' % (side.title(), hit), 'sub': 'after the %s' % step, 'ask': keep2(t2[:sl['s']] + MARKETASK.plain(hit) + t2[sl['e']:])},
                               {'label': 'All markets', 'sub': 'search the perps markets', 'ask': 'market'}]}}
        # no market Kivy trades: the money step still comes, and the order is refused in the user's own word (never a guessed market)
        return 'nope', "%s isn't one of the perps markets I can trade, so no order follows the %s." % (sl['word'].upper(), step)
    try:
        mk = perp_market(sym) or {}
    except Exception:
        mk = {}
    mx, mark = float(mk.get('max_lev') or 0), float(mk.get('price') or 0)
    named = t2 if not (sl['kind'] in ('name', 'ticker') and MARKETASK.plain(sym) != sym) else t2[:sl['s']] + MARKETASK.plain(sym) + t2[sl['e']:]
    named = re.sub(r'\s+', ' ', named).strip()       # "spx6900", never "spx" (which asks which one again)
    pt = parse_trade(t2) or {}
    blank = MKTSLOT.blank(t2, sl)                    # the name's own numbers are no size ("nasdaq 100")
    oa = PERPWORDS.order_ask(blank, MARKETASK.plain(sym), mx)
    if pt.get('margin') or pt.get('qty') or pt.get('liq') or pt.get('price') or _lossy(blank, oa):
        oa = named                                   # a margin, an amount of the coin, a price, or words order_ask drops ("10" with no unit,
        # "max", "twice", "with my margin"): said as typed — the order reader reads them, or asks
    lev, note = lev_check(t2, sym, PERPWORDS.lev_of(oa) or 0)   # 500x on a 15x market, or 0x: asked before the money step is signed; each
    if lev is None:                                  # choice the whole request at a leverage the market allows (the order reader's question)
        return 'ask', dict(note, widget=_keep_asks(note['widget'], keep2))
    words, say = PERPWORDS.order_extras(extras, sym, side, mark or None)
    return 'ok', (oa + ', ' + words) if words else oa, say, sym, side, typed


_AMT_WORDS = r'\b(?:max\w*|half|all|everything|twice|double|triple|rest|margin|quarter|third|full|whole|entire)\b'


def _lossy(order, oa):
    """True when the order as order_ask says it lost a number or an amount word typed with it ("long sui 10 3x" -> "long SUI 3x")."""
    o = re.sub(r'(?i)\b(?:max\w*|highest|full)\s+lev\w*|\blev\w*\s+(?:at\s+)?max\b', ' ', order or '')   # "max leverage": the market's own limit
    nums = lambda s: {float(x) for x in re.findall(r'\d+(?:\.\d+)?', (s or '').replace(',', ''))}
    words = lambda s: set(re.findall(_AMT_WORDS, (s or '').lower()))
    return not nums(o) <= nums(oa) or not words(o) <= words(oa)


def _step_first(run, address, history):
    """A money step comes first: its card (or its own question), the order checked first and named after it, or carried as the card's
    next step when it is all that is left; every later part named."""
    head, step, job = _clean(run[0][1]), _kind(run[0][1]), run[0][0] == 'job'
    if job and _CLOSE_IT.match(head):                # "close it then long eth $10 and send …": the position meant — the close reader asks
        head = _CLOSE_IT.sub(lambda m: m.group(1) + 'close my position', head, count=1)   # which, or closes the one there is
    if job:                                          # "close everything then long …": the close reader's close of every position, never the
        head = re.sub(r'(?i)^(\s*)close\s+(?:out\s+)?(?:everything|all|it\s+all|them\s+all|all\s+of\s+(?:it|them))(?=\s*$|\s+then\b)',   # wind-down list of
                      r'\1close all my positions', head)   # every withdrawal, each carrying the order (review 2026-11-28)
    bare = NAME_SPAN_RE.sub(' ', head)               # a recipient's name is data: "af.sui" is no Aftermath
    perps = not job and not _to_someone(head) and bool(_INTO_PERPS.search(bare) or _MARGIN_DEP.match(bare))   # into the perps account ("add 10
    # usdc margin" put first too) — never money to someone ("fund bob.sui with 5 usdc"; review 2026-11-28)
    step = 'deposit' if perps else step
    later = [[k, _clean(x)] for k, x, _ in run[1:]]
    oi = next(i for i, (k, _) in enumerate(later) if k == 'order')
    keep = lambda o: ' then '.join([head] + [o if i == oi else x for i, (_, x) in enumerate(later)])   # the whole request, the order said as o
    if perps and len(later) == 1:                    # into the perps account first: the deposit-then-trade flow, never a wallet card for it
        return deposit_then_trade(PERPSLEND.af('%s then %s' % (head, later[0][1]), account_names()), address, history)
    if perps:                                        # more after the order: the deposit's own card, every later part named
        md = _MARGIN_DEP.match(bare) if not _INTO_PERPS.search(bare) else None
        head = ('deposit %s usdc to perps' % re.search(r'\d+(?:\.\d+)?', md.group(0)).group(0)) if md else PERPSLEND.af(head, account_names())
    c = _check(later[oi][1], keep, step, address)
    if c is None:
        return None
    if not address:
        return {'text': K()['no_wallet']}
    if _BARE_DEP.match(bare) and not _mk_of(head) and not perps and not job and not _to_someone(head):   # "deposit 10 usdc then long sui": into
        lend = re.sub(r'(?i)^\s*(?:deposit|put|add|fund|top\s*up)\b', 'lend', head)   # perps for the order, or lent? asked
        rest = ' then '.join((c[5] if c[0] == 'ok' and i == oi else x) for i, (_, x) in enumerate(later))   # the order as typed, its stop-loss too
        return {'text': 'Where should that go — into your perps account for the order, or lent on a lending market?',
                'widget': {'type': 'choose', 'options': [
                    {'label': 'Into my perps account', 'sub': 'then the order', 'ask': '%s into perps and %s' % (head, rest)},
                    {'label': 'Lend it, then the order', 'sub': 'the best lending market', 'ask': '%s on the best market then %s' % (lend, rest)}]}}
    if c[0] == 'ask':
        return c[1]
    oa, say = (c[1], c[2]) if c[0] == 'ok' else (None, '')
    names = [(oa, 'order') if i == oi else (x, _what(x)) for i, (_, x) in enumerate(later) if i != oi or oa]
    nope = (c[1] + ' ') if c[0] == 'nope' else ''
    r = _part(head, address, history)
    if not r:                                        # the first step goes to the AI alone: every part said, nothing built
        then = (', then say ' + ', then '.join('"%s" for the %s' % n for n in names)) if names else ''
        return {'text': ('I couldn\'t read the first step ("%s"). Say that step again on its own%s. %s' % (head, then, nope)).strip()}
    r = dict(r)
    w = r.get('widget') or {}
    if oa and len(later) == 1 and w.get('type') in ('chain', 'perpdep') and not w.get('next'):   # the page sends the order once this has
        w['next'] = oa                               # landed (the 2026-11-13 pattern): only when the order is all that is left
        sym, side = c[3], c[4]
        return _with(r, 'When it has landed, your %s %s order comes up for its own approval.%s' % (sym, side, say),
                     'First the %s below; once it has landed, your %s %s order comes up for its own approval.%s' % (step, sym, side, say))
    if oa and len(later) == 1 and job and w.get('type') == 'perpclose' and not w.get('next'):   # "close my sui long, then open a btc long 2x":
        w['next'] = oa                               # the close card carries the order, the close reader's own next step (scan 2026-11-14 C4)
        return _with(r, 'When it has closed, your %s %s order comes up for its own approval.%s' % (c[3], c[4], say), '')
    if w.get('type') == 'choose':                    # each button keeps the rest: tapped, it comes back here with every part — after a job,
        for o in w.get('options') or []:             # only its own close / reduce choices (never a withdrawal it never asked for)
            a = str(o.get('ask') or '')
            j = _JOB_RE.match(a)
            if names and ((j and j.group('j').lower() in ('close', 'reduce')) if job else (MONEY_RE.match(a) or SPOT_RE.match(a) or _order_at(a))):
                o['ask'] = ' then '.join([a] + [x for x, _ in names])
    if not names:                                    # only an order Kivy can't trade followed: said, the money step still comes
        return _with(r, nope.strip(), nope.strip())
    return _with(r, (nope + _then(names)) + say, (nope + _then(names, step)) + say)


def _order_first(run, address, history):
    """The order comes first: its card (with a typed stop-loss on it) or the order reader's own question, every choice keeping the
    money steps after it; those are named ('Then say "send 5 usdc to bob.sui" for the send.')."""
    trade = re.sub(r'(?i)^\s*(?:can|could|would|will)\s+you\s+(?:please\s+)?', '', _clean(run[0][1]))   # "can you long sui $10, stop loss …"
    later = [(_clean(x), _what(x)) for _, x, _ in run[1:]]
    order = PERPWORDS.order_tpsl(trade)[0]           # "long sui $10 3x, stop loss at 0.8 and send …": checked without its stop-loss,
    if _OTHER_JOB.search(order) or PERPWORDS.split_orders(order):   # read with it (code_answer places it on the order card)
        return None
    t2 = MKT_SPACE_RE.sub(lambda x: (x.group(1) + x.group(2)) if chart_symbol(x.group(1) + x.group(2)) else x.group(0), order)
    sl = MKTSLOT.read(t2)
    if not _is_order(t2, sl, MKTSLOT.sym_of(sl)):
        return None
    if not address:
        return {'text': K()['no_wallet']}
    r = _part(trade, address, history)
    line = _then(later)
    if not r:
        return {'text': 'I couldn\'t read the order ("%s"). Say it on its own, e.g. "long SUI $10 2x". %s' % (order, line)}
    r = dict(r)
    if (r.get('widget') or {}).get('type') == 'choose':   # the order reader's own question: each choice keeps the steps after it
        _keep_asks(r['widget'], lambda o: ' then '.join([o] + [x for x, _ in later]))
    return _with(r, line, 'First the order below. %s' % line)


# ── Names from the other reader modules. The readers call each other in a cycle, so these imports come last: by the time any
#    module reads this one, all of this module's own code is defined (the tests' S.name = fake reaches them, kivy.seam). ──
from .perps import BORROW_RE, CLOSE_THEN_RE, _syms_in, chart_symbol, lev_check, parse_trade, perp_market, trade_ask  # noqa: E402
from .chains import CHAIN_BOT  # noqa: E402
from .chainreads import ckey  # noqa: E402
from .lending import lend_token  # noqa: E402
from .situations import _mk_of  # noqa: E402
from .hygiene import account_names  # noqa: E402
from .wordings import deposit_then_trade  # noqa: E402
from .marketnames import MARKET_NAMES  # noqa: E402
from .sends import xw_accounts  # noqa: E402
from . import marketslot as MKTSLOT, marketask as MARKETASK, perpslend as PERPSLEND  # noqa: E402
