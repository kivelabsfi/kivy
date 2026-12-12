"""A send of lent coins (2026-11-29; found by the chain-gaps review 2026-11-28, confirmed by a live dry run on
2026-11-29: "move 0.1 usdc from navi to bob.sui" built a WALLET send, the "from navi" dropped without a word).

Lent coins are withdrawn first, then sent, in one approval: the chain reader builds "withdraw 0.1 usdc from navi and send it to bob.sui"
(the withdrawal, then the send to the name as typed). This module adds no plan of its own. A send whose money is lent coins gets:
- the choice — withdraw from that market and send (the chain reader's sentence), or send from the wallet instead (the old answer, one tap
  away; the swap kept when they asked for one) — only when EVERY word of the request is on a button: one amount of one coin (as the chain
  reader reads it exactly: a number, a percent, half, all — "quarter of my usdc" withdrew ALL, review 3), the source,
  one recipient (or up to 4, each with an amount), a coin to arrive as, and nothing else but a "please", a reason, a remark or an emoji.
  Review 2 (2026-11-29) found a corrected recipient, a second destination, an "as sui" after the clause and a vague amount dropped or
  turned into ALL: the gate is on what is left over, never on what matched (lesson 2026-10-29); review 3 added a day, a repeat, a split,
  fees taken off, "or" and a question after the send;
- "From which market?" for lent coins of no market named; "which one?" for one recipient OR another;
- otherwise a plain sentence: how to say it in one line, the recipient no payment may go to, a coin Kivy doesn't list, a place Kivy can't
  reach ("from scallop"), or two sources in one send. Never a wallet send.
Where it runs:
1. reply — the read guard (guard 9) and the send reader (sends.send_reply, with the chat: "send it to alice.sui" after the choice). read()
   finds the source in the send's own clause ("… from navi", "my navi usdc", "5 usdc (that i lent) on navi to …", "… via navi", "my lent
   usdc", "from my lending", or a closing "…, from my navi" / "… (it's on navi)"); every send verb the send reader takes ("move" only to a
   person: a recipient or another of the person's accounts, "wallet 2" asked which), the recipient first or last. A move to a person with
   later steps is said how, as the send is (review 3). No one named yet ("send 0.1 usdc on navi"): said how; and the recipient or amount
   typed after Kivy asked for it ("bob.sui" after "Who should receive 0.1 USDC?", also after "send 0.1 usdc, i keep it on navi") is that
   send filled in (followup) — the send reader filled in the part alone and built a WALLET send (review 4).
2. place — "send 5 usdc from navi to suilend / perps / my wallet" is a move, not a send: read as that move (the read guard only).
3. the last catch (caught) — a send to a person whose other words still say its money is lent ("…, i keep it on navi", "… since my usdc is
   on navi", "… - navi has it"): the same choice when the send itself is fully read, a plain sentence otherwise. A step Kivy is asked to do
   ("…, then lend the rest on navi") is the chain reader's; remarks about the person or the market ("my navi buddy", "he is on navi",
   "navi is down", "he'll swap it", "i love navi") and money already out of lending are no source; nor is a remark that says the money is
   not there, is other money, another coin or stays put, or that names the wallet ("…, i have no usdc on navi", "…, my sui is on navi",
   "… from my wallet, navi stays": review 5 found them offered "Withdraw from navi" first, or the plain how, where main built the send),
   nor one that says the money left or was there before ("…, i redeemed it from navi", "…, it's off navi now", "…, i'm done with navi",
   "…, i had it on navi until yesterday", "…, the party is at navi": review 6) — a source word counts only as an order, a place only when
   the word before it names the money.
4. guard — the last look at a code answer (code_answer): one that moves WALLET money to someone for such a message becomes reply's
   answer, read from the words that answer was built from (typo_chain's "Read as: …"); so does any other answer to sign for a send of lent
   coins to a person (a wallet swap dropped the send: review 3).
5. ai_error — the model's plan_send for such a message is refused, with what to tell them.
A lending word anywhere else keeps the read guard's no of before ("…, he lent me 5 usdc"; _before).
"""
# How it runs: imported by kivy/readguard.py (guard 9), kivy/sends.py (send_reply), kivy/aiguard.py (plan_error) and site/server.py
# (code_answer's last look); nothing here runs on its own. Text work plus the person's lent coins, wallet coins, connected accounts and the
# names typed (all read through the reader modules, so the tests' stubs reach them). Test: tests/test_movesend_20261129.py.
import functools
import re
from decimal import Decimal
from .closest import close_matches
from .config import K, disp
from .intentwords import QUESTION_RE
from .patterns import NAME_SPAN_RE
from .runstart import after_dash
from .policy import payee_refusal, short_system

# the send reader's verbs (sends.SEND_VERB_RE) and the polite ways in that it, or tidy_wording before it, lets through
_V = r'(?:send|sned|snd|transfer|trasnfer|tranfer|trnasfer|pay|give|move)'
_LEAD = (r"^\s*(?:(?:pls|please|kindly|just)\s+)?(?:(?:can|could|would|will)\s+you\s+(?:please\s+|pls\s+)?|i\s+(?:want|wanna|need|would\s+like)\s+(?:to\s+)?"
         r"|i'?d\s+like\s+to\s+)?(?:please\s+|pls\s+)?")
_SEND_RE = re.compile(_LEAD + r'(?P<v>' + _V + r')\b', re.I)
# the AI's plan_send and the last look: a send verb said anywhere, typos too ("mvoe", "sedn"); without one, the whole message is the send
_ANY_V = re.compile(r'\b(?:send|sned|snd|sedn|semd|transfer|trans?fer|trasnfer|trnasfer|pay|give|move|mvoe|moev|mve|forward|shift|wire|tip)\b', re.I)
_CANON = {'mvoe': 'move', 'moev': 'move', 'mve': 'move', 'shift': 'move', 'sedn': 'send', 'semd': 'send', 'forward': 'send', 'wire': 'send', 'tip': 'send'}
# a recipient as typed: a 0x address (a short one is said wrong here, before any button), name.sui, sub.name.sui, @name
# (after_dash, ++: a long run of name characters is read once, the same matches — kivy/runstart.py, 2026-12-04)
_RC = r"(?<![\w.@])(?:0x[0-9a-fA-F]+|@?" + after_dash(r'[\w.@]') + r"[a-z0-9-]++(?:\.[a-z0-9-]++)*\.sui|@[a-z0-9-]{2,})(?![\w@-]|\.\w)"
_RC_PLAIN = r"(?<![\w.@])(?:0x[0-9a-fA-F]+|@?[a-z0-9-]+(?:\.[a-z0-9-]+)*\.sui|@[a-z0-9-]{2,})(?![\w@-]|\.\w)"   # unguarded: for _REQ_BITS,
# where it follows \d, which can end inside a name run (the start guard would then miss names findall/sub found; review 2026-12-04)
_RC_RE = re.compile(_RC, re.I)
_OTHER = re.compile(r'\bto\s+(?:my\s+)?(?:other|second|2nd|another)\s+(?:connected\s+)?(?:wallet|account)\b', re.I)
_ARROW = re.compile(r'\s*(?:-+>|=+>|→|⇒|⟶|➡️?)\s*')   # "move 0.1 usdc navi -> bob.sui": an arrow is "to"
# market names typed glued or spaced ("naviprime", "navi-prime", "sui lend", "matrix dock"): read as the market (names are left alone)
_GLUED = [(re.compile(r'\bnavi[-_]?prime\b', re.I), 'navi prime'), (re.compile(r'\bnavi[-_]?main\b', re.I), 'navi main'),
          (re.compile(r'\bnavi[-_]?high[-_]?yield\b', re.I), 'navi high yield'), (re.compile(r'\bsuilend[-_]?main\b', re.I), 'suilend main'),
          (re.compile(r'\bsuilend[-_]?(ember|matrixdock)\b', re.I), r'suilend \1'), (re.compile(r'\bmatrix\s+dock\b', re.I), 'matrixdock'),
          (re.compile(r"\b(suilend|navi)['’]s\s+(ember|matrixdock|main|prime|high\s+yield)\b", re.I), r'\1 \2'),
          (re.compile(r'\b(from|of|off|via|using|through|with|my|the|on|in|at)\s+sui\s+lend\b', re.I), r'\1 suilend')]
# where the send's own clause ends: a new sentence, a clause word, or a next step ("…, then lend the rest", "… and swap the rest", "… n lend
# the rest", "… and the rest on navi")
_STEP = (r'(?:lend|swap|convert|deposit|put|park|keep|leave|withdraw|stake|unstake|buy|sell|long|short|close|claim|supply|exchange|bridge'
         r'|save|stash|store|invest|earn|hold)')
_STEP_WORDS = ['lend', 'swap', 'convert', 'deposit', 'park', 'keep', 'leave', 'withdraw', 'stake', 'unstake', 'sell', 'close', 'claim', 'supply',
               'exchange', 'bridge', 'save', 'stash', 'store', 'invest', 'send', 'transfer', 'move']   # (a typo of one of these is that step)
_CONN = r'(?:,|\band\b|&|\+|\bplus\b|\balso\b|\bthn\b|\bthan\b|\bn\b)'
_REST = r'(?:the\s+)?(?:rest|remainder|remaining|leftover)\b'
_END = re.compile(r"[;!?]|(?<=[a-z#])\.(?=\s|$)|\s[-–—]\s|\b(?:and\s+then|then|so|because|cause|cuz|coz|since|while|when|whenever|if|unless|once|after"
                  r"|before|who|which(?!\s+(?:is|are|was|were|sits?|stays?|lies|lives?)\s+(?:\w+\s+)?(?:on|in|at)\b)|but)\b"   # ("0.1 usdc which is / sits on navi to
                                                  # bob.sui": where it is lent)
                  r"|" + _CONN + r"\s*(?=(?:then\s+)?(?:" + _STEP + r"|" + _V + r")\b|" + _REST + r")"
                  r"|,(?!\s*(?:and\s+)?\$?\d[\d.]*\s+(?:[A-Za-z][A-Za-z0-9]{1,9}\s+)?(?:each\s+)?to\s)", re.I)   # (", 2 usdc to alice.sui": the same send list)
_LATER = re.compile(r'\b(?:%s|send|transfer|move|pay|give)\b|%s' % (_STEP, _REST), re.I)   # a step said after the send's clause
# the last catch: a step that puts money somewhere (any tense: "…, then lend the rest on navi", "after you've lent 50 usdc on navi and sent
# …") makes the message a plan of steps, the chain reader's; after one of _WHERE ("i keep it on navi", "it is lent on navi", "my lent
# usdc") the verb only says where the money is
_PUT_RE = re.compile(r"\b(?:lend|lent|lending|put|putting|deposit|deposited|depositing|supply|supplied|supplying|park|parked|parking|stake|staked"
                     r"|staking|keep|kept|leave|swap|swapped|swapping|convert|converted|exchange|buy|bought|sell|sold|long|short|close|claim|bridge"
                     r"|earn|save|saving|stash|stashed|store|stored|storing|invest|invested|investing|hold|holding)\b", re.I)
_WHERE = {'i', 'we', "i've", 'ive', "we've", 'is', 'are', 'was', 'were', 'been', 'be', 'my', 'the', "it's", 'its', "that's", 'still', 'currently',
          'already', 'just', 'of', 'from', 'in', 'on', 'at', 'a', 'an', 'very', 'too', 'only', 'all'}   # (a noun: "out of lending"; "a long time")
# a list item with no verb that lends: "use 0.4 usdc from my wallet: 0.1 to alice.sui, the rest on ember" (an amount + a market is a lend)
_LIST_LEND = r"^\s*(?:the\s+)?(?:rest|remainder|remaining|leftover|\$?\d[\d.]*%?(?:\s+[a-z][a-z0-9]{1,9})?)\s+(?:of\s+it\s+)?(?:on|in|at|to|into)\s+(?:my\s+|the\s+)?"
_AFTER_WD = re.compile(r'(?:[,;.!?(&+#-]|\band\b|\bthen\b|\bplus\b|\balso\b)\s*(?:then\s+)?withdraw\b', re.I)   # "…, then withdraw 10 usdc from navi"
# a reason after the clause is no next step: "… so he can buy lunch", "… because i lent it there" ("… so lend the rest" is one)
_WHY = re.compile(r'^\s*(?:(?:because|cause|cuz|coz|since)\b|so(?:\s+that)?\s+(?!(?:then\s+)?(?:%s|%s)\b))' % (_STEP, _V), re.I)
_HARMLESS = re.compile(r"(?i)^[\W_]*(?:(?:(?:right\s+)?now|asap|today|immediately|right\s+away|straight\s+away|please|pls|plz|thanks|thank\s+you|thx|ty|for\s+me"
                       r"|lol|haha|in\s+one\s+(?:go|approval|transaction)|:-?[dp]|xd|<3)[\W_]*)*$")   # (emoji and ":)" too)
_MKT_WORDS = ('navi', 'suilend', 'ember', 'matrixdock')   # a word one typo off one of these, after from / out of, is that market
_MKT_SHORT = {'nav': 'navi', 'nvi': 'navi', 'nai': 'navi'}   # navi with a letter dropped ("nav" is an English word, so listed: review 3)
_COIN = r'[A-Za-z][A-Za-z0-9]{1,9}'
_PERPS = re.compile(r'\b(?:perps?|perpetuals?|margin|aftermath|futures|collateral)\b', re.I)
_LENT_W = r'(?:lent|lending|supplied|deposited)'
# "from" and the ways it is mistyped or said: "form" is a real word, so no typo fixer turns it into "from"; "off" only after a word
# ("pay off my navi loan" is no source)
_FROM = r'(?:from|out\s+of|outta|(?<=\w\s)off(?:\s+of)?|form|frm|fron|frum|fom)'
_HELD_V = r'(?:have|got|lent|deposited|supplied|put|parked|keep|hold|holding)'
_MK_TAIL = r"(?:['’]s)?(?:\s+(?:account|positions?|lending|pool|market|vault|deposits?|balance|savings|protocol|finance|app|platform))?\b"
# the words between a coin and the market it is lent on: "0.1 usdc (that i lent | deposited in | which is | on) navi to bob.sui"
_FILL = {'that', 'which', 'is', 'are', 'i', 'we', "i've", 'ive', "we've", 'have', 'has', 'had', 'lent', 'deposited', 'supplied', 'sitting',
         'parked', 'held', 'kept', 'keep', 'hold', 'got', 'put', 'stored', 'on', 'in', 'at', 'with', 'my', 'the', 'our', 'currently', 'still',
         "it's", 'its', "that's", 'thats', 'stashed', 'invested', 'saved', 'sits'}   # ("give 0.1 usdc i have stashed on navi to bob.sui": review 4)
# a source said after the send's clause: "…, from my navi", "…, use my navi usdc", "— take it out of suilend", "… (it's on navi)", "…, withdraw
# it from navi first", "…. it is lent on navi", "…, the one on navi"; what follows the source in it is gated like any word after the clause
_CLOSE = re.compile(r"[\s,;:.(\[—–-]*(?:but\s+|and\s+)?(?P<s>(?:take|pay|use|get|withdraw|pull|grab|from|out\s+of|off|using|with|via|through|it'?s|it\s+is"
                    r"|its|they'?re|they\s+are|that'?s|that\s+is|which\s+is|the\s+(?:one|ones|coins?|money|funds?))\b.*)$", re.I | re.S)
# a closing source dated in the past says where the money came from: "…, out of navi since monday", "…, from navi yesterday" (review 6)
_DATED = re.compile(r"(?i)^\W*(?:(?:since|until|till)\s+(?:yesterday|today|last|this|then|early|earlier|the\s+\w+|\d|(?:mon|tues|wednes|thurs|fri|satur|sun)day"
                    r"|morning|noon|tonight)|yesterday|earlier|last\s+\w+|(?:\w+\s+){1,2}ago|previously|before)\b")
# the money is out of lending already: "the 5 usdc i withdrew from navi", "what came out of suilend", "my navi rewards"
_ALREADY = re.compile(r"\b(?:i|we)(?:'ve|\s+have|\s+had)?\s+(?:already\s+|just\s+)?(?:withdrew|withdrawn|took|taken|pulled|moved|got|received|earned|made|claimed)\b"
                      r"[^.!?]{0,40}?\b(?:from|out\s+of|off)\b|\b(?:came|received|withdrawn)\s+(?:from|out\s+of)\b"
                      r"|\b(?:rewards?|interest|earnings|yield|profits?)\s+(?:from|on|of)\b", re.I)
# "to my friend bob.sui", "to the address 0x…": words between "to" and the recipient
_TO = (r"(?:over\s+)?(?:to|into)(?:\s+(?:my|our|the|this|that|his|her|their)\b)?(?:\s+(?:friend|buddy|pal|mate|bro|brother|sister|sis|mom|mum|dad|wife|husband"
       r"|son|daughter|cousin|colleague|boss|partner|girlfriend|boyfriend)(?:['’]s)?)?(?:\s+(?:wallet|address|account|acct)\s*:?)?\s*$")
# what is sent, word by word: one amount (a number, %, all, half, max) and one coin; "out" / "over" / "back" / "just" say nothing. Only
# words the chain reader reads as that amount: it read "quarter / third of my usdc" as ALL of it, and the button withdrew and sent all 300
# (review 3, 2026-11-29) — those, and two amount words ("half of half"), are said how
_AMT_W = {'all', 'half', 'max', 'maximum', 'everything', 'entire', 'whole'}
_AMT_OK = {'of', 'my', 'the', 'worth', 'dollars', 'dollar', 'usd', 'bucks'}
_DROP = {'out', 'over', 'back', 'across', 'just', 'only', 'away'}
# words after the recipient that change what a button would do: a correction, a second source, an amount word, a condition
_CORR = re.compile(r"\b(?:actually|sorry|mean|meant|rather|instead|wait|oops|correction|scratch|change|make\s+it)\b|^[\W_]*(?:no|nope|nah)\b", re.I)
_AMTW = re.compile(r'\b(?:all|half|max|everything|entire|whole|rest|remainder|remaining|leftover|each|both)\b', re.I)
_SRC_P = re.compile(r'\b(?:from|out\s+of|outta|via|using|through|thru)\b', re.I)
# (a day, a repeat, a split or the fees taken off are a condition too: "… on monday", "… per day", "… ten times", "… in two parts", "… minus
# fees" were dropped from the button — review 3, 2026-11-29)
_COND = re.compile(r'\b(?:after|when|whenever|if|unless|once|before|until|till|tomorrow|tonight|later|next|every|daily|weekly|monthly|hourly'
                   r'|(?:mon|tues|wednes|thurs|fri|satur|sun)days?|weekends?|payday|pay\s+day|per\s+(?:day|week|month|hour|year)'
                   r'|by\s+(?:the\s+)?(?:end|noon|midnight)|end\s+of\s+(?:the\s+)?(?:day|week|month|year)|twice|thrice|times|parts|halves|instal{1,2}ments?'
                   r'|chunks|batches|(?:minus|less|net\s+of|excluding|plus)\s+(?:the\s+)?(?:network\s+)?(?:fees?|gas|tax(?:es)?)'
                   r'|(?:in\s+the|this|tomorrow|at|around|by|before|after|until|till|on)\s+(?:morning|evening|afternoon|noon|midnight)'   # (review 4:
                   r'|soon|eod|eow|eom|in\s+a\s+(?:bit|while|moment|minute|min|sec|second|few)'   # "… in the morning", "… soon"; "good morning" and "for
                   r"|(?:on|at|by|before|after)\s+(?:christmas|xmas|new\s+year'?s?(?:\s+(?:eve|day))?|the\s+holidays?))\b", re.I)   # the evening out" stay remarks)
# the coin it should arrive as, said after the recipient: "as sui", ", in sui please", "(as sui)", "but as sui", ", swapped to sui"
_SWAP_TAIL = re.compile(r"[\s,;:.(\[—–-]*(?:but\s+|and\s+)?(?:as|in|into|swapped\s+(?:to|into)|converted\s+(?:to|into)|deliver(?:ed)?\s+(?:as|in))\s+"
                        r"(?P<c>[A-Za-z][A-Za-z0-9]{1,9})\b[\s)\]]*", re.I)
_REASON_AS = re.compile(r"(?i)^(?:a|an|my|his|her|their|our)?\s*(?:gift|present|tip|payment|thanks|thank\s+you|promised|agreed|discussed|requested|usual"
                        r"|always|loan|reimbursement|refund|share|donation|bonus|reward|rent|full|advance|total|cash)\b")   # "as a gift", "in full"
_NOT_LISTED = {'bitcoin', 'ether', 'ethereum', 'solana', 'tether', 'dogecoin', 'stablecoin', 'stablecoins'}   # (+ G_OTHER_COINS, REAL_COINS)
# "…, or alice.sui" / "…. sorry, i mean alice.sui": another recipient said instead (what is left once that recipient is taken out)
_ALT_RE = re.compile(r"(?i)[\W_]*(?:(?:or|rather|sorry|oops|no|nope|nah|wait|actually|i\s+mean|i\s+meant|meant|mean|instead|correction|send\s+it|to|make\s+(?:it|that)|please"
                     r"|pls|thanks)\b[\W_]*)+")
# the last catch's sources in other words: where the money is ("my usdc is on navi", "i only have usdc on navi", "it's all in suilend",
# "the money sits on suilend") and the market that has it ("navi has it", "navi is where my usdc is")
_WHERE_RE = (r"\b(?:(?:my|the|our|all(?:\s+of\s+it)?|everything|i|we|i'?ve|we'?ve|money|funds?|coins?|cash)\b(?:\s+[a-z']+){0,4}?\s+(?:is|are|was|were"
                       r"|sits?|sitting|lent|kept|parked|held|stays?|staying|lives?|deposited|supplied|have|has|keep|hold|holding|got|put|stored)"
                       r"|(?:it'?s|it\s+is|its|that'?s|that\s+is|it\s+has\s+been|it'?s\s+been))\b(?:\s+[a-z']+){0,3}?\s+(?:on|in|at|with)\s+(?:my\s+|the\s+)?(?P<mk>%s)\b")
_HAS_RE = r"\b(?P<mk>%s)\s+(?:(?:has|holds|keeps|is\s+holding)\s+(?:(?:it|them|that|those|this|all\s+of\s+it)\b|(?:my|the|our)\s+(?P<obj>[a-z][a-z0-9]{1,9})\b)|is\s+where\b)"
# Review 5 (2026-11-29): the last catch read any market said near a send as its source — "…, i have no usdc on navi", "… (i withdrew it
# yesterday)", "…, my sui is on navi", "… from my wallet, navi stays", "…, i love navi" got the choice with "Withdraw from navi" first, or
# the plain how with no button, where main built the wallet send. A remark counts only when it says the money sent is on the market now:
# never with the money said to be out of lending, or the wallet said as where it is (anywhere in the message) —
_OUT = re.compile(r"\b(?:withdrew|withdrawn|took\s+(?:it|them|that|those)\s+out|taken\s+out|pulled\s+(?:(?:it|them|that|those)\s+)?out|moved\s+(?:it|them|that|those)\s+out"
                  r"|got\s+(?:it|them|that|those)\s+back|cashed\s+(?:(?:it|them)\s+)?out|closed|exited|emptied|quit|no\s+longer|anymore|any\s+more|used\s+to"
                  r"|(?:took|taken|brought|pulled|moved)\s+(?:it|them|that|those)\s+back"   # (review 6: "…, i had lent it on navi but took it back",
                  r"|(?:moved|sent|transferred|brought|put)\s+(?:it|them|that|those)\s+(?:back\s+)?(?:to|into|in)\s+(?:my\s+|the\s+)?wallet)\b", re.I)   # "… but moved it to my wallet")
_WALLET_SAID = re.compile(r"\b(?:from|out\s+of|outta|use|using|with|via|in|inside)\s+(?:my\s+|the\s+|our\s+)?(?:own\s+)?wallet\b|\bwallet\s+instead\b", re.I)
# — nor when the words around the market say none is there, other or more money, money that stays or was there ("my other usdc is on navi",
# "i have usdc on navi too", "my usdc on navi stays", "it was on navi"), another coin or another number than the send's
_NOT_IT = re.compile(r"\b(?:no|not|never|nothing|none|neither|nor|without|other|more|else|too|also|another|extra|additional|rest|remaining|remainder"
                     r"|besides|stays?|staying|remains?|was|were|dont|doesnt|isnt|arent|wasnt|cant|wont|didnt|havent|hasnt)\b|\b[a-z]+n['’]t\b", re.I)
# — nor when they say it was there before: a time gone by or a past holding ("i had it on navi until yesterday", "i kept it on navi until
# today", "it's been on navi until now", "i used it on navi before", "i had it on navi but moved it"; "i have had / kept it on navi" is
# now, and "i had parked it on navi" says where it was put): review 6 found them offered "Withdraw from navi" first, or the plain how
_GONE = re.compile(r"\b(?:until|till|before|earlier|ago|last|yesterday|previously|formerly|used|sat|stayed|remained)\b"
                   r"|(?<!have\s)(?<!has\s)(?<!'ve\s)(?<!’ve\s)\b(?:had|kept|held)\b"
                   r"(?!\s+(?:(?:it|them)\s+)?(?:put|parked|stashed|invested|saved|stored|lent|deposited|supplied|staked)\b)", re.I)
_FRAG = re.compile(r"[,;:!?()\[\]—–]|(?<=[a-z#\d])\.(?=\s|$)|\s-+\s|\b(?:but|and|so|because|cause|cuz|coz|since|while|though|although|yet|whereas)\b", re.I)
# the word before "on / in / at <market>" that ties the place to the money ("it on navi", "5 usdc in navi", "parked on navi"): "dinner at navi",
# "my friend at navi", "met him at navi" say where a person or a thing is. Review 6 (2026-11-29): a verb ties it only after the money ("the
# usdc is in navi", "what is on navi"), never "the party is at navi"; a holding only the person's own ("from my position on navi"), never
# "his position on navi"; and a past state is no source (_GONE: "i had it on navi until yesterday")
_TIE = {'it', 'them', 'that', 'those', 'this', 'money', 'funds', 'fund', 'coins', 'cash', 'savings', "it's", 'its', "that's", 'lent', 'kept', 'keep', 'held',
        'hold', 'holding', 'parked', 'stored', 'deposited', 'supplied', 'stashed', 'invested', 'saved', 'put', 'have', 'has', 'got', 'earning', "what's",
        'whats'}   # ("usdc earning on navi", "from what's on navi"; never "account": "bob.sui's account on navi")
_TIE_V = {'is', 'are', 'sits', 'sit', 'sitting', 'lies', 'lives'}
_TIE_N = {'position', 'positions', 'deposit', 'deposits', 'balance', 'supply', 'lending'}
_SUBJ = {'it', 'them', 'that', 'this', 'those', 'which', 'what', 'money', 'funds', 'fund', 'coins', 'cash', 'savings', 'all', 'everything', "it's", 'its'}
# words about the person, never the source: "…, he is on navi too", "… so he can buy lunch", "…, they work at navi", "he'll swap it"
_PERSON = re.compile(r"(?:^|[,;.!?(—–-]|\band\b|\bso(?:\s+that)?\b|\bbecause\b|\bcause\b|\bcuz\b|\bcoz\b|\bsince\b|\bas\b|\bbut\b)\s*(?:he|she|they|his|her|him|their"
                     r"|them|he'?s|she'?s|they'?re|he'?ll|she'?ll|they'?ll|he'?d|she'?d)\b[^,;.!?)]*", re.I)
SAY = 'Lent coins have to be withdrawn first. Say which market, e.g. "withdraw 5 USDC from Suilend and send it to alice.sui".'
HOW = 'Lent coins are withdrawn first, then sent — one approval. Say it in one line, e.g. "%s".'
MANY = ('Lent coins are withdrawn first, then sent — one approval for one coin to at most 4 people, each with an amount. Say it in one line, '
        'e.g. "withdraw 3 USDC from %s and send 1 USDC to alice.sui and 2 USDC to bob.sui".')
TWICE = 'You named the same address twice (%s). Say one amount for it, e.g. "withdraw 3 USDC from %s and send it to %s".'
TEXT = 'Lent coins are withdrawn first, then sent — one approval:'
ONE_SRC = 'One send takes its coins from one place. Say each part as its own send, e.g. "withdraw 5 USDC from navi and send it to alice.sui".'
PERPS_LENT = ('Perps money and lent coins are two different places. Say which one the send takes, e.g. "send 5 USDC from perps to alice.sui" or '
              '"withdraw 5 USDC from navi and send it to alice.sui".')
PLACE_HOW = 'Say the move in one line, with the amount as a number, a percent, "half" or "all" — e.g. "move 5 USDC from %s to %s".'
NOTHING = 'Nothing to send.'
AWAY = ('Kivy can\'t take coins out of %s — it reaches your wallet, Suilend, NAVI and your Aftermath perps account. Withdraw them there first, '
        'or send from your wallet.')


@functools.lru_cache(maxsize=512)
def _norm(t):
    """The message with glued or spaced market names read as the market ("from naviprime" -> "from navi prime"); names stay as typed.
    (_norm and _mask are cached: the name pattern backtracks on "1.1.1…", and one message is read here many times.)"""
    out, i = [], 0
    for m in list(NAME_SPAN_RE.finditer(t)) + [None]:
        part = t[i:m.start() if m else len(t)]
        for rx, rep in _GLUED:
            part = rx.sub(rep, part)
        out.append(part + (m.group(0) if m else ''))
        i = m.end() if m else i
    return ''.join(out)


@functools.lru_cache(maxsize=512)
def _mask(t):
    """Names as '#', same length (a dot right after one stays: "… to @rita. it is lent on navi" ends a sentence there)."""
    return NAME_SPAN_RE.sub(lambda m: '#' * len(m.group(0).rstrip('.')) + '.' * (len(m.group(0)) - len(m.group(0).rstrip('.'))), t)


def _mkt(w, strict=False):
    """A market word as typed, or the market one typo off it ("nvai", "sulend", "bavi"); None for any other word. strict (a source said in a
    remark after the send, the last catch): only a typo that keeps the first letter or is the market's own letters ("from ravi with love" is
    a name, never navi — E1, 2026-11-30); in the send's own clause ("send 0.1 usdc from bavi to bob.sui") a typo is still the market."""
    if re.fullmatch(G_LEND_MKT, w, re.I):
        return w
    lw = w.lower()
    if lw in _MKT_SHORT:
        return _MKT_SHORT[lw]
    if len(lw) < 4 or lw in ENGLISH or _gcoin(lw):
        return None
    hit = close_matches(lw, _MKT_WORDS, n=1, cutoff=0.75)
    return hit[0] if hit and (not strict or _typo_of(lw, hit[0])) else None


def _typo_step(w):
    """A word one typo off a step ("leand", "depsoit", "supplly"): never a real word or a coin."""
    lw = w.lower()
    return len(lw) >= 4 and lw not in ENGLISH and not _gcoin(lw) and bool(close_matches(lw, _STEP_WORDS, n=1, cutoff=0.75))


def _tstep(m0):
    """Where a typo'd next step starts ("… and leand the rest on navi"): its position in m0, or None."""
    for x in re.finditer(r'(?:' + _CONN + r'|\bthen\b)\s*(?:then\s+)?([a-z]{4,})\b', m0, re.I):
        if not re.fullmatch(_STEP + '|' + _V, x.group(1), re.I) and _typo_step(x.group(1)):
            return x.start()
    return None


def _coinlike(w):
    """A coin Kivy doesn't list ("usdt", "doge", "bitcoin", "afsui")."""
    lw = str(w or '').lower()
    return bool(re.fullmatch(G_OTHER_COINS, lw)) or lw in REAL_COINS or lw in _NOT_LISTED


def _src(a, b, mk, coin, form, eaten=''):
    """A source found: its span, the market as typed ('' for lent coins of no market named), that lent coin, the form, the coin said with it."""
    return {'span': (a, b), 'mk': mk, 'coin': coin, 'form': form, 'eaten': eaten}


def _eat_coin(m0, b):
    """The end of a source said with its coin ("from my navi usdc", "using my suilend main usdc", "use my navi usdc"): (b moved past the
    coin, that coin)."""
    nx = re.match(r'\s*(?:%s\s+)?(%s)\b' % (_LENT_W, _COIN), m0[b:], re.I)
    return (b + nx.end(), _gcoin(nx.group(1))) if nx and _gcoin(nx.group(1)) else (b, '')


def _held(m0, end=False):
    """"… <coin> [that i lent on | deposited in | on] <market> to …": (span of the words after the coin through the market, market) when
    every word between the coin and the market says where it is lent; None otherwise ("… usdc from my wallet to navi to …" names none).
    With end, the market closes the clause instead, no recipient said ("send 0.1 usdc on navi", "… which is on navi", "… i have in navi",
    "… navi"): that turn asked "Who should receive 0.1 USDC?" and the name typed next built a WALLET send (review 4, 2026-11-29)."""
    for mm in re.finditer(r'\b(?P<mk>%s)%s%s' % (G_LEND_MKT, _MK_TAIL, '' if end else r'(?=\s+(?:over\s+)?(?:to|into)\s)'), m0, re.I):
        if end and not _HARMLESS.match(m0[mm.end():]):
            continue
        toks = list(re.finditer(r"[A-Za-z0-9'’]+", m0[:mm.start()]))
        i = len(toks)
        while i and (toks[i - 1].group(0).lower() in _FILL or toks[i - 1].group(0).lower() in ('to', 'into') and i > 1
                     and toks[i - 2].group(0).lower() in ('lent', 'deposited', 'supplied', 'put', 'parked')):
            i -= 1
        if i and _gcoin(toks[i - 1].group(0)):
            return (toks[i - 1].end(), mm.end()), mm.group('mk')
    return None


def _source(cl, strict=False):
    """The lending source said in the clause cl (a _src dict), or None. Names are masked first, so a recipient like navi.sui or @suilend
    is never a market. strict: a market one typo off only as _mkt(strict) reads it (a closing remark)."""
    m0 = _mask(cl)
    f = re.search(r"\s*\b%s\s+(?:what\s+(?:i|we)(?:\s+have|'ve)?\s+%s\s+(?:on|in|at|to|into|with)\s+)?(?:my\s+|the\s+|our\s+)?(?:%s\s+)?(?P<mk>%s)%s"
                  % (_FROM, _HELD_V, _LENT_W, G_LEND_MKT, _MK_TAIL), m0, re.I) \
        or re.search(r'\s*\b(?:from|out\s+of|form|frm)\s+(?:my\s+|the\s+)?(?P<mk>[a-z]{3,})\b', m0, re.I)
    if f and _mkt(f.group('mk'), strict):            # "from navi", "out of my suilend main", "from navi's pool", "from what i have on navi"
        b, eaten = _eat_coin(m0, f.end())
        return _src(f.start(), b, _mkt(f.group('mk'), strict), '', 'from', eaten)
    via = re.search(r'\s+(?:using|via|with|through|thru)\s+(?:my\s+|the\s+|our\s+)?(?:%s\s+)?(?P<mk>%s)%s' % (_LENT_W, G_LEND_MKT, _MK_TAIL), m0, re.I)
    if via and not _PERPS.search(m0):                # "send 0.1 usdc to bob.sui using navi", "… via suilend", "… with my navi usdc"
        b, eaten = _eat_coin(m0, via.end())
        return _src(via.start(), b, via.group('mk'), '', 'via', eaten)
    pre = re.search(r'\b(?P<mk>%s)\s+(?:%s\s+)?(?P<c>%s)\b' % (G_LEND_MKT, _LENT_W, _COIN), m0, re.I)
    if pre and _gcoin(pre.group('c')) and not re.search(r'\b(?:to|into|on|in|at)\s+(?:my\s+|the\s+)?$', m0[:pre.start()], re.I):
        return _src(pre.start(), pre.start('c'), pre.group('mk'), '', 'pre')   # "my navi usdc", "0.1 navi usdc", "all the suilend main usdc"
    held = _held(m0)                                  # "5 usdc on navi to bob.sui", "0.1 usdc that i lent on navi to …", "0.1 usdc navi -> …"
    if held:
        return _src(held[0][0], held[0][1], held[1], '', 'held')
    if not _PERPS.search(m0):                         # (never "my margin … on navi")
        on = r'(?P<on>\s+(?:lent\s+)?(?:on|in|at)\s+(?:my\s+|the\s+)?(?P<mk>%s)\b)' % G_LEND_MKT
        end = re.search(r'(?<=#)' + on, m0, re.I)     # "send 5 usdc to bob.sui on navi"; the recipient first: "pay bob.sui 0.1 usdc on navi"
        first = re.match(r'\s*#+\s+(?P<w>[^#]+?)' + on, m0, re.I)   # (only an amount and a coin between: never "… and leand the rest on navi")
        for e in (end, first if first and _amount(first.group('w'), True) else None):
            rest = m0[e.end():] if e else ''
            if e and (_HARMLESS.match(rest) or _SWAP_TAIL.match(rest)) and any(_gcoin(x) for x in re.findall(_COIN, m0[:e.start('on')])):
                return _src(e.start('on'), e.end('on'), e.group('mk'), '', 'end')
        held = _held(m0, True)                        # the market closes the clause: "send 0.1 usdc on navi" (no recipient yet: said how,
        if held and _amount(m0[:held[0][0]].replace('#', ' '), True):   # never "Who should receive …?" — review 4), "send bob.sui my 0.1 usdc
            return _src(held[0][0], held[0][1], held[1], '', 'held')    # which is on navi"; only an amount before it ("take 0.25 usdc and do:
                                                                        # 0.1 sui on navi, …" lends that 0.1 sui)
    lent = re.search(r'\b(?P<lw>%s)\s+(?P<c>%s)\b' % (_LENT_W, _COIN), m0, re.I)   # "my lent usdc", "my supplied usdc"
    if lent and _gcoin(lent.group('c')):
        return _src(lent.start('lw'), lent.start('c'), '', _gcoin(lent.group('c')), 'lent')
    ls = re.search(r"\s*\b(?:from|out\s+of)\s+(?:my\s+|the\s+|what\s+(?:i|we)(?:\s+have|'ve)?\s+)?(?:%s|deposits|lend|supply|supplies)(?:\s+(?:balance|coins?|funds"
                   r"|money|positions?|account))?\b(?:\s+(?:on|in|at|with)\s+(?:my\s+|the\s+)?(?P<mk>%s)%s)?" % (_LENT_W, G_LEND_MKT, _MK_TAIL), m0, re.I)   # "from
    if ls and ls.group('mk'):                         # my supply on navi" is navi (it was read as two sources — review 4)
        b, eaten = _eat_coin(m0, ls.end())
        return _src(ls.start(), b, ls.group('mk'), '', 'from', eaten)
    c = next((_gcoin(x) for x in re.findall(_COIN, m0[:ls.start()] + ' ' + m0[ls.end():]) if _gcoin(x)), None) if ls else None
    if c:                                             # "from my lending", "out of what i lent", "from my supply", "from my lend"
        return _src(ls.start(), ls.end(), '', c, 'lentsrc')
    return None


def _amount(w, vague_ok=False):
    """What is sent, as words for a button, and its coin: (words, coin or '') when w is one amount (a number, %, all, half, max, "$5 of")
    and at most one coin, nothing else — "0.1 usdc to my other wallet and 0.2" holds a second destination; with vague_ok no amount is
    needed ("my usdc"). None for anything else."""
    toks = re.findall(r"\$?\d+(?:\.\d+)?%?|[A-Za-z][A-Za-z0-9']*|\S", str(w or ''))
    keep, nums, coins, definite = [], 0, [], False
    for i, x in enumerate(toks):
        lx = x.lower()
        if re.fullmatch(r'\$?\d+(?:\.\d+)?%?', x):
            if not float(re.sub(r'[$%]', '', x)):
                return None                           # nothing to send ("0% usdc" built a withdrawal of 0): said how
            nums, definite = nums + 1, True
        elif lx in _AMT_W:
            nums, definite = nums + 1, True           # (one amount: a number OR a word, never both — "half of half", "all 5")
        elif lx in _DROP:
            continue
        elif lx in _AMT_OK or lx == 'in' and i + 1 < len(toks) and _gcoin(toks[i + 1]) and any(y.startswith('$') or y.lower() in ('dollars', 'dollar', 'usd', 'bucks') for y in toks[:i]):
            pass                                      # ("$5 in usdc": the coin sent)
        elif _gcoin(x):
            coins.append(_gcoin(x))
        else:
            return None
        keep.append(x)
    if not keep or nums > 1 or len(coins) > 1 or not (definite or vague_ok):
        return None
    return ' '.join(keep), (coins[0] if coins else '')


# a sign-off with a name after the send: "from ravi with love", "love from savi", "cheers from mavi", "from ravi xx" (E1, 2026-11-30)
_SIGNOFF = re.compile(r"^\s*(?:(?:with\s+)?(?:lots\s+of\s+)?(?:love|hugs|cheers|regards|thanks|thx|best|greetings)\s+from\b|from\s+[a-z]{3,}\s+(?:with\s+(?:love|thanks|regards|hugs)"
                      r"|x{1,3}\b|xo+\b|<3|cheers\b|love\b))", re.I)


def _close_src(s, cl):
    """The source in a closing phrase s ("from my navi", "take it out of suilend", "it's on navi", "use my navi usdc", "out of what i lent")
    and the words after it there: (source, words); None when s names none ("with my thanks", "use my wallet")."""
    v = re.match(r'(?:(?:take|pay|use|get|withdraw|pull|grab)\s+(?:(?:it|that|them|this|those)\s+)?)?', s, re.I)
    body = ' ' + s[v.end():]
    m0 = _mask(body)
    src = _source(body, _SIGNOFF.search(s) is not None and not v.group(0))   # (a name one letter off a market in a sign-off is no source: "…, from
                                                      # ravi with love", E1; "…, take it from bavi" and "…, from bavi" keep main's reading — review 2026-11-30)
    bare = re.match(r'\s*(?:my\s+|the\s+|our\s+)?(?P<mk>%s)%s' % (G_LEND_MKT, _MK_TAIL), m0, re.I) if v.group(0) else None
    if bare and not (src and src['mk']):              # "use navi prime", "use my navi usdc" (a verb, then the market itself)
        src = _src(bare.start('mk'), bare.end(), bare.group('mk'), '', 'close')
    if src and (src['mk'] or src['coin']) and re.fullmatch(r"\s*(?:(?:from|out\s+of|off|with|using|via|through)\s+)?(?:(?:my|the|our)\s+)?", m0[:src['span'][0]], re.I):
        end = src['span'][1]
    else:
        mk = re.match(r"\s*(?:(?:it'?s|it\s+is|its|they'?re|they\s+are|that'?s|that\s+is|which\s+is|the\s+(?:one|ones|coins?|money|funds?)(?:\s+(?:that'?s|that\s+is"
                      r"|which\s+is))?)\s+)?(?:(?:lent|sitting|parked|deposited|supplied|held)\s+)?(?:on|in|at|with|via|using|through)\s+(?:my\s+|the\s+)?(?P<mk>%s)\b"
                      % G_LEND_MKT, m0, re.I)
        lw = re.match(r"\s*(?:(?:it'?s|it\s+is|they'?re|they\s+are)\s+)?(?:all\s+)?%s\b" % _LENT_W, m0, re.I)   # "…, it's lent"
        c = next((_gcoin(x) for x in re.findall(_COIN, _mask(cl)) if _gcoin(x)), None)
        if mk:
            src, end = _src(0, 0, mk.group('mk'), '', 'close'), mk.end()
        elif lw and c:
            src, end = _src(0, 0, '', c, 'close'), lw.end()
        else:
            return None
    end, eaten = _eat_coin(m0, end)
    return dict(src, eaten=src['eaten'] or eaten), re.sub(r'(?i)^\s*first\b', '', body[end:])


def _cut(t):
    """(verb, the send's own clause, what follows it) of a message that opens with a send; (None, '', '') for any other message."""
    m = _SEND_RE.match(t or '')
    if not m:
        return None, '', ''
    rest = _ARROW.sub(' to ', t[m.end():])
    m0 = _mask(rest)                                  # a dot in a name ends no sentence
    e = _END.search(m0)
    k = e.start() if e else len(rest)
    ts = _tstep(m0[:k])                               # a typo'd next step ends it too: "… and leand the rest on navi"
    k = ts if ts is not None else k
    cl, after = rest[:k], rest[k:]
    aside = re.search(r'\s*\([^()]*\)\s*$', cl)       # a closing aside in brackets: "… to bob.sui (it's on navi)", "… (for dinner)"
    return m.group('v').lower(), cl[:aside.start()] if aside else cl, (cl[aside.start():] + after) if aside else after


def _tidy(base):
    """The clause with its source taken out, as words to put on a button: no empty brackets, no lending word before the coin ("my supplied
    usdc" -> "my usdc"), single spaces."""
    base = re.sub(r'\(\s*\)|\[\s*\]', ' ', base)
    base = re.sub(r'\b%s\s+(?=(%s)\b)' % (_LENT_W, _COIN), lambda m: '' if _gcoin(m.group(1)) else m.group(0), base, flags=re.I)
    return ' '.join(base.split())


def read(t):
    """The send in the message, read for a lending source; None when it is no send of lent coins. {'v': the verb, 'mk': the market as
    typed ('' for lent coins of no market named), 'coin': that lent coin, 'eaten': the coin said with the source ("from my navi usdc"),
    'base': the clause without its source, 'after': what follows the clause, 'more': a later step follows, 'text': the words read}."""
    t = _norm(str(t or ''))
    v, cl, after = _cut(t)
    if not v or (QUESTION_RE.search(t) and not re.match(r'\s*(?:%s)\b' % _V, t, re.I)):
        return None                                   # "can you send … from navi to bob.sui?": a question, the AI answers it (its plan_send is refused)
    src, close = _source(cl), False
    if (not src or not src['mk']) and after:          # the source closes the request: "…, from my navi", "… (it's on navi)", "— take it out of suilend"
        tail = _CLOSE.match(after) or re.match(r'\s*[(\[]\s*(?P<s>(?:on|in|at)\s.*)$', after, re.I | re.S)   # (a market said there beats "my lent
                                                      # usdc" in the clause; "… (on navi)" too: review 4); what follows it there is gated below
        c = _close_src(re.sub(_REMARK.replace('{m}', G_LEND_MKT), ' ', tail.group('s'), flags=re.I), cl) if tail else None   # ("…, the one
                                                      # from navi points": a remark, no source — review 3)
        if c and (not src or c[0]['mk']) and _DATED.match(c[1]):
            return None                               # "…, out of navi since monday": where it came from, no source (review 6: the AI's send refused)
        if c and (not src or c[0]['mk']):
            src, close, after = c[0], True, c[1]
    if not src or _ALREADY.search(cl) or src['form'] in ('pre', 'held', 'end', 'via') and re.match(r'\s*(?:me|myself|us)\b', cl, re.I):
        return None                                   # ("give me back my navi usdc" is no send)
    if src['form'] in ('held', 'end') and (_ALREADY.search(after) or _OUT.search(after) or _WALLET_SAID.search(after)):
        return None                                   # "send bob.sui the 5 usdc i had on navi (i withdrew it yesterday)": in the wallet now (review 5)
    a, b = src['span']
    base = cl if close else cl[:a] + ' ' + cl[b:]     # what is sent: the send's own clause, as typed, without its source
    rest = _PERSON.sub(' ', _mask(after))             # (the person's own step is none of ours: "…, take it from navi, he'll stake it")
    more = (bool(_LATER.search(rest)) or _tstep(rest) is not None) and not _WHY.match(after)
    return {'v': v, 'mk': src['mk'], 'coin': src['coin'], 'eaten': src['eaten'], 'base': _tidy(base), 'after': after, 'more': more, 'text': t}


def said(t):
    """The message's send takes lent coins: read's dict, or None. Looser than the readers' read(): the send verb may stand anywhere (typos
    too: "mvoe", "sedn"; without one the whole message is the send), as plain_command reads a sentence when wallet sharing is off ("i would
    like you to transfer 0.1 usdc from navi to bob.sui") and as the model reads it. A move counts only with a person to send to."""
    t = _norm(str(t or ''))
    v = _ANY_V.search(t)
    n = '%s %s' % (_CANON.get(v.group(0).lower(), v.group(0)), t[v.end():].lstrip(' :,-')) if v else 'send ' + t
    s = read(n)
    if not s or s['v'] == 'move' and not (_RC_RE.search(s['base']) or _OTHER.search(s['base'])):
        return None
    return dict(s, text=n)


def _send_of(t):
    """(verb, clause, after) of the send in t, its verb said anywhere ("hey kivy, shift 0.1 usdc to bob.sui"); None for no send verb."""
    t = _norm(str(t or ''))
    v, cl, after = _cut(t)
    if v:
        return v, cl, after
    m = _ANY_V.search(t)
    if not m:
        return None
    v, cl, after = _cut('%s %s' % (_CANON.get(m.group(0).lower(), m.group(0)), t[m.end():].lstrip(' :,-')))
    return (v, cl, after) if v else None


_REMARK = (r"\b(?:my|his|her|their|our|a|an|the|your)\s+(?:{m})\s+(?:buddy|buddies|friends?|pals?|mates?|teammates?|colleagues?|contacts?|guys?|bros?"
           r"|homies?|partners?|frens?)\b|\bwho(?:\s+uses|(?:['’]s|\s+is|\s+was)\s+(?:on|at|in|with|from)|\s+works\s+(?:at|for|on)|\s+likes|\s+joined|\s+built)\s+(?:the\s+)?(?:{m})\b"
           r"|\b(?:{m})\s+(?:users?|points?|airdrops?|invoices?|bills?|apps?|team|community|discord|telegram|twitter|website|site|token|nfts?|event"
           r"|meetup|conference|campaign|quests?|rewards?|referrals?|ambassadors?|fees?|stuff|dinner|party|hackathon)\b"
           r"|\b(?:met|meet|saw|see|know|knew)\s+(?:him|her|them)\s+(?:at|on|through|via)\s+(?:the\s+)?(?:{m})\b|\b(?:works?|working|worked)\s+(?:at|for|on)\s+(?:{m})\b"
           r"|\bwho\s+(?:i|we)\s+(?:met|meet|know|knew|saw)\s+(?:at|on|through|via|in|from)\s+(?:the\s+)?(?:{m})\b|\b(?:{m})\s+(?:paid|gave|sent)\s+(?:me|us)\b"
           r"|\bborrow(?:ed|ing)?\b[^,;.!?]*")   # words about a market that say nothing of where the money is ("my navi buddy", "navi points")


_ASKING = re.compile(r"(?:^|[,;]|\band\b|\bthen\b|\balso\b|\bplus\b)\s*(?:(?:pls|please|can\s+you|could\s+you)\s+)?(?:(?:show|tell|give)\s+me|let\s+me\s+know|explain"
                     r"|what(?:'s|\s+(?:is|are|was|were|will|would|does|do|did|about))|how\s+(?:much|many|long|fast|soon|do|does|is|are|can|will|would|did))\b[^,;.!?]*", re.I)
# (a question or a request to be told something, never a relative "which sits in navi" / "what i owe him")


def caught(t):
    """The last catch: the market (as typed; '' for lent coins of no market named) a send to a person still takes its money from, in words
    read() doesn't know; None for none. Never a step Kivy is asked to do (_PUT_RE: those are the chain reader's) — the person's own steps
    ("he'll swap it") are no steps of ours — read up to a withdrawal said after the send ("…, then withdraw 10 usdc from navi"); never a
    market the money goes to ("move my perps usdc to navi and send 1 to bob.sui", "… and stash the rest on navi"), words about the person
    or the market ("…, he is on navi too", "…, navi is down", "my navi buddy"), a reason that says nothing of the money ("… because navi is
    down", "… for the navi dinner") or money already out of lending. A reason that does say where it is counts ("… since my usdc is on
    navi", "…. navi is where my usdc is"). Since review 5 only words that say the money sent is there now: a market said with no source word
    or place tied to the money is a remark ("…, i love navi"), and the wallet said, money out of lending, "no / other / more / stays / was",
    another coin or another number keep the send of before (_plain). Since review 6 a source word counts only as an order ("…, take it from
    navi"), never in a sentence of its own ("…, i redeemed it from navi", "…, it's off navi now": _ordered); a place only when the word before
    it names the money ("…, the party is at navi" is none: _placed); and a time gone by or a past state ("…, i had it on navi until
    yesterday") is no source (_GONE)."""
    t = _norm(str(t or ''))
    if not (_RC_RE.search(t) or _OTHER.search(t)):
        return None
    m0 = _mask(fix_chain_typos(t))                    # the words as the typo fixer reads them: "lendd 0.3 usdc on ember, send …" lends first
    if _ALREADY.search(m0):
        return None
    m0 = re.sub(r'\b(lent|loaned)\s+out\b', r'\1', m0, flags=re.I)   # ("0.1 usdc lent out on navi" is lent there)
    sent = _sent(t)
    m0 = re.sub(_REMARK.replace('{m}', G_LEND_MKT), ' ', m0, flags=re.I)
    m0 = _PERSON.sub(' ', m0)                         # about the person: "…, he is on navi too", "…, he'll swap it to sui"
    m0 = _ASKING.sub(' ', m0)                         # a question or a request to be told: "… and show me navi rates" (the AI answers it, as before)
    if _OUT.search(m0) or any(not _NOT_IT.search(_piece(m0, w.start(), w.end())) for w in _WALLET_SAID.finditer(m0)):
        return None                                   # out of lending, or the wallet said: "…, i withdrew it yesterday", "… from my wallet, navi stays"
                                                      # (review 5); "i have nothing in my wallet" says it is not there
    if any(not _where_verb(m0, p) for p in _PUT_RE.finditer(m0)) \
            or any('#' not in c and re.match(_LIST_LEND + r'(?:%s)\b[\s.!]*$' % G_LEND_MKT, c, re.I) for c in re.split(r'[,;:&+]|\band\b|\bthen\b|\bplus\b|\s[-–—]\s', m0)):
        return None
    v = _ANY_V.search(m0)
    stop = _AFTER_WD.search(m0, v.end() if v else 0)
    m0 = m0[:stop.start()] if stop else m0
    m0 = re.sub(r'\b(?:to|into|onto)\s+(?:my\s+|the\s+|our\s+)?(?:%s)\b' % G_LEND_MKT, ' ', m0, flags=re.I)   # where money goes is no source
    m0 = re.sub(_REST + r'[^,;.!?]*?\b(?:on|in|at|to|into)\s+(?:my\s+|the\s+)?(?:%s)\b' % G_LEND_MKT, ' ', m0, flags=re.I)   # ("… & the rest on navi")
    w = next((x for x in re.finditer(_WHERE_RE % G_LEND_MKT, m0, re.I) if _plain(m0, x, sent) and _money(_piece(m0, x.start(), x.end()))), None) \
        or _has(m0, sent)                             # (about money: "…, i have been on navi for years" is about the person)
    if w:                                             # where the money is, a reason too: "since my usdc is on navi", "navi has it"
        return w.group('mk')
    m0 = re.sub(r'\b(?:because|cause|cuz|coz|since|so)\b[^;.!?)]*', ' ', m0, flags=re.I)   # a reason: "… because navi is down"
    m0 = re.sub(r"\bto\s+(?:[a-z']+\s+){1,3}(?=#)", 'to ', m0, flags=re.I)   # words about the recipient: "to my navi friend bob.sui"
    m0 = re.sub(r'\b(?:navi|suilend|ember|matrix\w*)\s+(?:is|was|are|were|seems|looks|went)\b[^,;.!?)]*', ' ', m0, flags=re.I)   # "…, navi is down" ("navi has it" stays)
    why = re.search(r'\bfor\s+[^,;.!?]*$', m0, re.I)
    if why and not re.search(r'\b(?:%s|via|using|with|through|on|in|at)\b' % _FROM, why.group(0), re.I):
        m0 = m0[:why.start()]
    # a source word said as an order ("…, take it from navi", "… via suilend"), a place tied to the money ("…. on navi"), or "source: navi"; a
    # market said with none of those is a remark ("…, i love navi", "… for dinner at navi", "…, ember told me to": the choice of before —
    # review 5; "…, paid by navi" too — review 6)
    f = next((x for x in re.finditer(r'\b(?:%s|fr|via|using|with|through|thru|funded\s+(?:by|with))\s+(?:my\s+|the\s+|our\s+)?(?:%s\s+)?(?P<mk>%s)\b'
                                     r'|\bthe\s+(?P<mk2>%s)\s+(?:one|ones|coins?|money|funds?)\b' % (_FROM, _LENT_W, G_LEND_MKT, G_LEND_MKT), m0, re.I)
              if _ordered(m0, x) and _plain(m0, x, sent)), None) or _placed(m0, sent) \
        or next((x for x in re.finditer(r'\bsource\s*[:=-]?\s*(?:is\s+)?(?P<mk>%s)\b' % G_LEND_MKT, m0, re.I) if _plain(m0, x, sent)), None)
    if f:
        return f.group('mk') or f.group('mk2')
    f = re.search(r'\b(?:from|out\s+of|form|frm)\s+(?:my\s+|the\s+)?(?P<mk>[a-z]{3,})\b', m0, re.I)
    if f and _mkt(f.group('mk'), True) and _ordered(m0, f) and _plain(m0, f, sent):   # (a name one letter off a market is no source: E1)
        return _mkt(f.group('mk'), True)
    lw = [x for x in re.finditer(r"\b(?:from|out\s+of)\s+(?:my\s+|the\s+|what\s+(?:i|we)(?:\s+have|'ve)?\s+)?(?:%s|deposits?|lend|supply|supplies)\b" % _LENT_W, m0, re.I)
          if _ordered(m0, x)] \
        + [x for x in re.finditer(r'\b(?:lent|supplied|deposited)\s+(%s)\b' % _COIN, m0, re.I) if _gcoin(x.group(1))] \
        + [x for x in re.finditer(r"\b(%s)\s+(?:which\s+|that\s+)?(?:i|we)(?:'ve|\s+have|\s+had)?\s+(?:already\s+)?(?:lent|supplied|deposited)\b"
                                  r"(?!\s+(?:it|them|\$?\d|to|into|on|in|at)\b)" % _COIN, m0, re.I) if _gcoin(x.group(1))]   # ("he lent me money" names none;
    if any(_plain(m0, x, sent) for x in lw):          # "0.1 usdc which i supplied" does)
        return ''
    so = _send_of(t)                                  # perps money with a market in the send's own clause ("send my perps usdc to bob.sui's navi",
    cl = re.sub(r'\b(?:to|into|onto)\s+(?:my\s+|the\s+|our\s+)?(?:%s)\b' % G_LEND_MKT, ' ',   # "… from perps and navi …"): its own sentence (_catch),
                _mask(re.sub(_REMARK.replace('{m}', G_LEND_MKT), ' ', so[1], flags=re.I)), flags=re.I) if so and _PERPS.search(so[1]) else ''   # never a wallet send;
    pm = next((x for x in re.finditer(r'\b(?P<mk>%s)\b' % G_LEND_MKT, cl, re.I) if cl[:x.start()].strip()), None)   # never where the money goes
    return pm.group('mk') if pm else None             # ("… from perps to ember", then "bob.sui") nor the one paid ("pay prime 5 usdc from perps")


def _sent(t):
    """The coin and the numbers of the send's own clause in t: (coin or '', {numbers as typed}) — what a remark about the money must not
    contradict (names masked: the 2 of bob2.sui is no number)."""
    s = _send_of(t)
    cl = _mask(s[1]) if s else ''
    return next((_gcoin(x) for x in re.findall(_COIN, cl) if _gcoin(x)), ''), set(re.findall(r'\d+(?:\.\d+)?', cl))


def _plain(m0, x, sent):
    """The words around the market (or lending word) matched at x — its piece of the message, between clause marks and joining words —
    say the money sent is there now: no "no / not / other / more / too / stays / was", no other coin, no other number than the send's
    (review 5: "i have no usdc on navi", "my sui is on navi" for a USDC send, "i have 100 on navi" for a send of 5), no time gone by and no
    past state (review 6: "i had it on navi until yesterday", "i used it on navi before")."""
    g = next((k for k in ('mk', 'mk2') if k in x.re.groupindex and x.group(k)), None)
    piece = _piece(m0, x.start(g) if g else x.start(), x.end())
    if _NOT_IT.search(piece) or _GONE.search(piece):
        return False
    coin, nums = sent                                 # (only what the send's clause names: "take 0.1 usdc from navi and give it to bob.sui" says
    if coin and any(_gcoin(y) and _gcoin(y) != coin for y in re.findall(_COIN, piece)):   # its amount before the verb)
        return False
    return not (nums and any(n not in nums for n in re.findall(r'\d+(?:\.\d+)?', piece)))


def _piece(m0, i, j):
    """The piece of m0 holding the words from i to j: from the last clause mark or joining word before i to the first after j."""
    cuts = list(_FRAG.finditer(m0))
    return m0[max([c.end() for c in cuts if c.end() <= i] or [0]):min([c.start() for c in cuts if c.start() >= j] or [len(m0)])]


def _money(piece):
    """The words name money: it / them / that, the money, a coin, an amount, all of it."""
    return bool(re.search(r"\b(?:it|them|that|those|this|its|it['’]s|that['’]s|money|funds?|coins?|cash|savings|everything|all)\b|\d", piece, re.I)
                or any(_gcoin(y) for y in re.findall(_COIN, piece)))


def _has(m0, sent):
    """"navi has it", "suilend holds my usdc", "navi is where my usdc is": the match, or None ("navi has better rates" names no money)."""
    for x in re.finditer(_HAS_RE % G_LEND_MKT, m0, re.I):
        ob = (x.group('obj') or '').lower()
        if (not ob or ob in ('money', 'funds', 'fund', 'coins', 'coin', 'cash', 'savings') or _gcoin(ob)) and _plain(m0, x, sent):
            return x
    return None


def _placed(m0, sent):
    """"… on / in / at <market>" tied to the money — the word before it says what is there (_TIE, a coin, a number; a verb after the money,
    the person's own holding), or it opens its piece of the message ("…. on navi") — as a match, or None ("for dinner at navi", "to my
    colleague at suilend", "the party is at navi", "his position on navi": review 6)."""
    cuts = list(_FRAG.finditer(m0))
    num = lambda y: bool(re.fullmatch(r'\$?\d+(?:\.\d+)?', y))
    for x in re.finditer(r'\b(?:on|in|at)\s+(?:my\s+|the\s+|our\s+)?(?:%s\s+)?(?P<mk>%s)\b' % (_LENT_W, G_LEND_MKT), m0, re.I):
        a = max([c.end() for c in cuts if c.end() <= x.start()] or [0])
        ws = [y for y in (y.strip('.,;:!?()[]"\'').lower() for y in m0[a:x.start()].split()) if y]
        w, w2 = (ws[-1] if ws else ''), (ws[-2] if len(ws) > 1 else '')
        tied = not w or w.startswith('#') or w in _TIE or _gcoin(w) or num(w) or w in _TIE_V and (w2 in _SUBJ or _gcoin(w2) or num(w2)) \
            or w in _TIE_N and w2 in ('my', 'our')
        if tied and _plain(m0, x, sent):
            return x                                  # (right after the recipient, as read() takes "… to bob.sui on navi")
    return None


_ORDER_V = re.compile(r"(?:%s|\b(?:take|use|pull|get|grab|withdraw|draw|fund)\b)" % _ANY_V.pattern, re.I)
# words before a source word that say the money left already: "…, the money is back from navi", "…, just pulled from navi", "…, fresh out of
# navi", "… the 5 usdc i brought back from navi" (a past form: "-ed", came, took …)
_LEFT = re.compile(r"\b(?:back|already|fresh|freshly|done|finished|through|stopped|over|gone|came|brought|took|swept|went|got|left|sold|ran|\w+ed)\b", re.I)


def _ordered(m0, x):
    """The source word matched at x is said as an order or as the send's own words: nothing before it in its piece of the message but a
    polite way in, a send or take verb with what it takes, or the money and the one paid ("…, take it from navi", "send 0.1 usdc fr navi to
    bob.sui", "…, from my navi", "…, via suilend", "bob.sui, 0.1 usdc from navi", "bob.sui gets 0.1 usdc from navi"); "the navi one" only as a
    tag of its own. Never a sentence with a subject of its own, nor words that say the money left: review 6 found "…, i redeemed it from
    navi", "…, it's off navi now", "…, back from navi", "…, (already out of navi)", "…, i'm done with navi", "…, i stopped using navi"
    offered "Withdraw from navi" first."""
    cuts = list(_FRAG.finditer(m0))
    a = max([c.end() for c in cuts if c.end() <= x.start()] or [0])
    if 'mk2' in x.re.groupindex and x.group('mk2'):
        b = min([c.start() for c in cuts if c.start() >= x.end()] or [len(m0)])
        return bool(re.fullmatch(r"[\W_]*(?:(?:please|pls|just|use|take|from|it'?s|its|send|pay)\s+)*", m0[a:x.start()], re.I) and _HARMLESS.match(m0[x.end():b]))
    pre = re.sub(r'(?i)^\s*(?:(?:then|now|also|ok|okay|oh|btw|plus|n|thn)\s+)*', '', m0[a:x.start()])
    pre = pre[re.match(_LEAD, pre).end():].strip()
    if re.match(r'(?i)out|off', x.group(0)) and not _ORDER_V.match(pre):
        return False                                  # "out of / off" only after a verb ("…, take it out of navi"): "…, just out of navi" says where
                                                      # it came from (read() takes the plain "…, out of navi")
    if not pre or pre.lower() in ('it', 'them', 'that', 'this', 'those'):
        return True                                   # ("…, from my navi"; "i want it from navi")
    w = pre.split()[0].strip('.,;:!?()[]"\'').lower()
    if not (_ORDER_V.match(pre) or w.startswith('#') or w in ('my', 'the', 'our', 'all', 'half', 'some') or _gcoin(w) or re.fullmatch(r'\$?\d+(?:\.\d+)?%?', w)):
        return False                                  # a subject of its own: "i redeemed it", "it came back", "compare it"
    return not _LEFT.search(pre)


def _where_verb(m0, p):
    """The put / keep verb found at p only says where the money is ("i keep it on navi", "it is lent on navi", "my lent usdc", and since
    review 4 "the 0.1 usdc i have parked on navi", "i had put it in navi", "i have it parked on navi", "usdc parked on navi"), never a step
    Kivy is asked to do ("…, then lend the rest on navi", "after you have lent 50 usdc on navi")."""
    w = [x.strip('.,;:!?()[]"').lower() for x in m0[:p.start()].split()][-3:]
    w = [''] * (3 - len(w)) + w
    done = re.fullmatch(r'(?:\w+ed|lent|kept|held|got)', p.group(0), re.I)   # (a coin before an order: "…, then 5 usdc lend on navi" lends)
    return w[2] in _WHERE or bool(done and _gcoin(w[2])) or (w[2] in ('have', 'has', 'had') and w[1] in ('i', 'we')) \
        or (w[2] in ('it', 'them') and w[1] in ('have', 'has', 'had', "i've", 'ive', "we've", 'got'))


def _stepstart(m0, src_ok=False):
    """A step or a send said as an order of its own in m0 ("…, keep the rest", "… and lend it", "… then leand it"), not words about one;
    with src_ok, "take it from navi" / "use navi" say where the money is."""
    verbs = _STEP + '|' + _V + ('' if src_ok else '|take|pull|grab|get|use')
    for p in re.finditer(r"(?:^|[,;:.!?&+(\[—–-]|\b(?:and|then|plus|also|but|n|thn|than|so|pls|please|now|just)\b)\s*(?:then\s+)?([a-z]+)\b", m0, re.I):
        if re.fullmatch(verbs, p.group(1), re.I) or _typo_step(p.group(1)):
            return True
    return False


def _pure(x, coin=None, src_ok=False):
    """Words a button may leave out: a reason, a remark, a "please" — no number, recipient, coin (but the one sent), order of its own,
    correction or condition; without src_ok no amount word and no second source or market either ("…, from navi and suilend")."""
    m0 = _mask(x or '')
    if re.search(r'[\d#]', m0) or _OTHER.search(m0) or _CORR.search(m0) or _COND.search(m0) or re.search(r'\bor\b', m0, re.I) or _ASKING.search(m0):
        return False                                  # ('#': a masked recipient; "or": an alternative, "… or my wallet"; "… and tell me the fee": a question)
    if not src_ok and (re.search(r'\b%s\b' % G_LEND_MKT, m0, re.I) or any(_mkt(y) for y in re.findall(r'[a-z]{4,}', m0, re.I))):
        return False
    if any(_gcoin(y) and _gcoin(y) != coin for y in re.findall(r'[A-Za-z][A-Za-z0-9]*', m0)) \
            or any(_coinlike(y) for y in re.findall(r'\b(?:as|in|into|to)\s+([A-Za-z][A-Za-z0-9]*)', m0, re.I)):
        return False
    if re.search(r'\b(?:half|rest|remainder|remaining|leftover|each|both)\b', m0, re.I):   # a split of the money ("…, half from navi and half …")
        return False
    return not _stepstart(m0, src_ok) and (src_ok or not (_AMTW.search(m0) or _SRC_P.search(m0)))


def _rest(x, coin=None, src_ok=False):
    """What the words after the recipient ask for: ('', None) nothing a button leaves out; ('swap', C) arrive as C; ('alt', [r]) one
    recipient OR another ("…, or alice.sui", "…. sorry, i mean alice.sui"); ('many', None) more recipients; ('nocoin', w) a coin Kivy
    doesn't list; ('how', C) anything else (C: the coin of an "as <coin>" with more after it, else None)."""
    x = x or ''
    if _HARMLESS.match(x):
        return '', None
    m = _SWAP_TAIL.match(x)
    if m and not _REASON_AS.match(x[m.start('c'):]):
        c = m.group('c')
        if _gcoin(c):
            left = x[m.end():]
            return ('swap', _gcoin(c)) if _HARMLESS.match(left) or _pure(left, coin, src_ok) else ('how', _gcoin(c))
        if _coinlike(c):
            return 'nocoin', c
    rcs = [y.group(0) for y in _RC_RE.finditer(x)]
    if rcs or _OTHER.search(x):
        if len(rcs) == 1 and not _OTHER.search(x) and _ALT_RE.fullmatch(_RC_RE.sub(' ', x)) \
                and re.search(r'\b(?:or|rather|sorry|oops|no|nope|nah|wait|actually|mean|meant|instead|correction|make\s+that)\b', x, re.I):
            return 'alt', rcs
        return 'many', None
    return ('', None) if _pure(x, coin, src_ok) else ('how', None)


def _as(w):
    """(what is sent, the coin it arrives as) for an "as <coin>" said before the recipient: "0.1 usdc as sui" -> ("0.1 usdc", 'SUI'). Only
    after a coin of its own: in "$5 in usdc" the coin is what is sent."""
    m = re.match(r'(?P<w>.+?)\s+(?:as|in)\s+(?P<c>%s)$' % _COIN, w, re.I)
    if m and _gcoin(m.group('c')) and any(_gcoin(x) for x in re.findall(_COIN, m.group('w'))):
        return m.group('w'), _gcoin(m.group('c'))
    return w, ''


def _parts(base):
    """(what is sent, [recipients as typed], the coin it arrives as when said before "to" ("0.1 usdc as sui to …"), the words after the
    recipient) for "0.1 usdc to bob.sui …" and "bob.sui 0.1 usdc …"; ('', [recipients], '', None) for any other shape."""
    rcs = list(_RC_RE.finditer(base))
    if len(rcs) == 1:
        r = rcs[0]
        m = re.match(r'\s*(?:over\s+|out\s+|back\s+)?(?P<w>.+?)\s+' + _TO, base[:r.start()], re.I)
        if m:                                         # "… 0.1 usdc to bob.sui" (+ "as sui")
            w, to = _as(m.group('w'))
            return w, [r.group(0)], to, base[r.end():]
        if not re.sub(r'(?i)^\s*(?:over\s+)?(?:to|into)\b', '', base[:r.start()]).strip():   # "pay bob.sui 0.1 usdc", "send to bob.sui 0.1 usdc" (+ "as sui")
            rest = base[r.end():]
            c = next((x for x in re.finditer(_COIN, rest) if _gcoin(x.group(0))), None)
            return (rest.strip(' ,.!'), [r.group(0)], '', '') if not c else (rest[:c.end()].strip(), [r.group(0)], '', rest[c.end():])
        return '', [r.group(0)], '', None
    return '', [x.group(0) for x in rcs], '', None


_SEG = re.compile(r'(\d+(?:\.\d+)?)\s+(?:(?:of\s+)?(?:my\s+)?(%s)\s+)?(?:over\s+)?to\s+(%s)' % (_COIN, _RC), re.I)
_JOIN = re.compile(r'(?i)^[\s,]*(?:(?:and|&|plus)\s*)?[\s,]*$')


def _many(base, rcs):
    """Several recipients, each with an amount of ONE coin ("1 usdc to A and 2 usdc to B", "1 usdc each to A and B"), joined by nothing
    but "and" / commas: (coin, [(amount, recipient)]) or None. Anything between them ("… to A as sui and …") is not read."""
    each = re.match(r'\s*(?P<a>\d+(?:\.\d+)?)\s+(?:of\s+)?(?:my\s+)?(?P<c>%s)\s+(?:each\s+to|to\s+each\s+of)\s+' % _COIN, base, re.I)
    if each and _gcoin(each.group('c')):
        sp = [x.span() for x in _RC_RE.finditer(base, each.end())]
        if sp and not base[each.end():sp[0][0]].strip() and all(_JOIN.match(base[x[1]:y[0]]) for x, y in zip(sp, sp[1:])):
            return _gcoin(each.group('c')), [(each.group('a'), r) for r in rcs]
        return None
    segs, last, end = [], None, 0
    for m in _SEG.finditer(base):
        if not (_JOIN.match(base[end:m.start()]) if segs else not base[:m.start()].strip()):
            return None
        a, c, r = m.groups()
        c = _gcoin(c) if c else last
        if not c or (last and c != last):
            return None
        last, end = c, m.end()
        segs.append((a, r))
    return (last, segs) if segs and [r for _, r in segs] == rcs else None


def _alts(base, rcs):
    """"0.1 usdc to bob.sui or alice.sui": (what is sent) when the recipients are one OR another; None otherwise."""
    m = re.match(r'\s*(?P<w>.+?)\s+(?:over\s+)?to\s+(?:either\s+)?$', base[:base.find(rcs[0])], re.I)
    sp = [x.span() for x in _RC_RE.finditer(base)]
    gaps = [base[x[1]:y[0]] for x, y in zip(sp, sp[1:])]
    if m and gaps and all(re.fullmatch(r'\s*,?\s*(?:or\s+)?(?:to\s+)?', g, re.I) for g in gaps) and re.search(r'\bor\b', gaps[-1], re.I) \
            and _HARMLESS.match(base[sp[-1][1]:]):
        return m.group('w')
    return None


def _lc(r):
    """A recipient as the readers read it: lower case (an all-caps "BOB.SUI" was read as a coin when tapped)."""
    return str(r).lower()


def _in_wallet(w, address):
    """What is wrong with sending w ("0.1 usdc", "all my usdc") from the wallet, said ('' = nothing): it holds none of that coin, or less
    than the number typed — "swap 50 usdc to SUI and send it" was offered from a wallet of 20 USDC, and could not build (review 4). No
    wallet connected: '' (its tap says to connect one)."""
    if not address:
        return ''
    c = next((_gcoin(x) for x in re.findall(_COIN, w) if _gcoin(x)), None)
    try:
        bal = all_balances(address) or {}
        have = float(spendable(c, bal) or 0) if c else 0.0
    except Exception:
        return ''
    nums = re.findall(r'(?<![\w$.])\d+(?:\.\d+)?(?![\d.%])', w)
    need = float(nums[0]) if len(nums) == 1 and '$' not in w else 0.0   # (a share or "all" of what it holds: anything above none)
    if have <= 0:
        return 'Your wallet has no %s to send from there.' % disp(c or 'coins')
    return 'Your wallet has %s %s, less than %s.' % (dec(have), disp(c), nums[0]) if need > have + 1e-12 else ''


def _choice(w, mk, r, to='', address=None):
    """Withdraw from the market and send, or send from the wallet instead (with the swap kept when it should arrive as another coin; that
    option only when the wallet can send it — without the coin the chain reader would withdraw the lent coins under a wallet label — and
    a plain sentence says why it is left out)."""
    r = _lc(r)
    wd = {'label': 'Withdraw from %s%s and send' % (mk, (' as %s' % disp(to)) if to else ''), 'ask': 'withdraw %s from %s%s and send it to %s' % (w, mk, (' as %s' % to) if to else '', r)}
    if not to:
        return {'text': TEXT, 'widget': {'type': 'choose', 'options': [wd, {'label': 'Send from my wallet instead', 'ask': 'send %s to %s' % (w, r)}]}}
    short = _in_wallet(w, address)
    opts = [wd] + ([] if short else [{'label': 'Send from my wallet instead', 'sub': 'swapped to %s' % disp(to), 'ask': 'swap %s to %s and send it to %s' % (w, to, r)}])
    return {'text': ('%s %s' % (short, TEXT)) if short else TEXT, 'widget': {'type': 'choose', 'options': opts}}


def _which(w, coin, r, to, address):
    """Lent coins of no market named ("send 5 of my lent usdc to bob.sui"): from which market, one option per market that coin is lent on."""
    if to or not address:
        return {'text': SAY}
    try:
        rows = [x for x in lend_positions_rows(address) if str(x['coin']).lower() == str(coin).lower()]
    except Exception:
        rows = []
    r = _lc(r)
    if rows:
        return {'text': 'Lent %s is withdrawn first, then sent — one approval. From which market?' % disp(coin),
                'widget': {'type': 'choose', 'options': [{'label': '%s on %s' % (disp(x['coin']), x['name']), 'sub': '%s lent' % dec(x['lent']),
                                                          'ask': 'withdraw %s from %s and send it to %s' % (w, mk_name(x['id']), r)} for x in rows[:6]]}}
    return {'text': 'You have no %s lent. To send %s from your wallet, say "send %s to %s".' % (disp(coin), disp(coin), w, r)}


def _own(base, address):
    """Another of the person's own accounts as the recipient ("to my other wallet", "to my slush wallet"): (kind, value, what is sent,
    the words after it) with kind 'one' (value: its address), 'pick' (value: the other accounts) or 'none'; None when no other account is
    named."""
    accts = xw_accounts(address) if address else []
    named = [r for r in xw_refs(base, accts, address) if r[3] in ('to', 'into', 'over to') and isinstance(r[2], int)
             and accts[r[2]]['a'].lower() != str(address).lower()] if accts else []
    o = _OTHER.search(base)
    an = ACCT_NUM_RE.search(base) if not (o or named) else None   # "to wallet 2" (it read as "to my wallet": the money kept, not sent)
    an = an if an and re.search(r'\b(?:to|into)\s+$', base[:an.start()], re.I) else None
    if not (o or named or an):
        return None
    at, end = (o.start(), o.end()) if o else (an.start(), an.end()) if an else (named[0][0], named[0][1])
    w = re.sub(r'\s+(?:over\s+)?(?:to|into)\s*$', '', base[:at].strip(), flags=re.I).strip() if o or an or re.search(r'\b(?:to|into)\s+(?:my\s+|the\s+)?$', base[:at], re.I) else ''
    others = [x for x in accts if x['a'].lower() != str(address or '').lower()]
    if an:                                            # which of their accounts that is, never a guess (send_reply asks the same, a reviewer P-32)
        return ('num', others, w, base[end:]) if others else ('none', None, w, base[end:])
    pick = [accts[r[2]] for r in named]
    if pick or len(others) == 1:
        return 'one', (pick or others)[0]['a'], re.sub(r'\s+(?:my|the)$', '', w), base[end:]
    return ('pick', others, w, base[end:]) if others else ('none', None, w, base[end:])


def _payee(rcs, address):
    """What is wrong with a recipient as typed, said as send_reply says it ('' = nothing): an address no one can own (2026-11-26:
    refused first, never on a button), a short or Ethereum-style address, a name that points nowhere or to such an address, or the
    person's own wallet."""
    for rc in rcs:
        if rc.lower().startswith('0x'):
            n = len(rc) - 2
            if n == 40:
                return ETH_ADDR % rc[:10]
            if n != 64:
                return payee_refusal(rc) if short_system(rc) else SHORT_ADDR % n
            to = rc.lower()
        else:
            to = resolve_recipient(rc)
            if not to:
                return NO_NAME % rc
        if payee_refusal(to, rc):
            return payee_refusal(to, rc)
        if address and to == str(address).lower():
            return OWN_WALLET
    return ''


def place(t):
    """A send from a lending market to a market, perps or the wallet ("send 5 usdc from navi to suilend") is a move: the read guard's
    rewrite, or None (never with a recipient or a second destination in it: "… to bob.sui and the rest to my wallet")."""
    s = read(t)
    keep = s and s['more'] and re.match(r'(?i)[\s,;]*(?:but\s+|and\s+|while\s+)?(?:keep(?:ing)?|leav(?:e|ing))\b', s['after'])   # ("… but keep 5": the read guard's
    if not s or not s['mk'] or s['more'] and not keep or s['v'] == 'move' or _RC_RE.search(s['base']):   # "all except" rule reads the WALLET's all,
        return None                                   # so it leaves a send of lent coins to this module — review 4)
    m = re.match(r'\s*(?P<w>.+?)\s+(?:over\s+)?(?:in)?to\s+(?P<d>(?:my\s+|the\s+)?(?:own\s+)?wallet|(?:my\s+|the\s+)?(?:perps?|aftermath|futures)(?:\s+(?:account|margin|balance))?'
                 r'|(?:my\s+|the\s+)?%s)[\s.!]*$' % G_LEND_MKT, s['base'], re.I)
    if not m:
        return None
    if keep:
        return {'text': PLACE_HOW % (s['mk'], m.group('d'))}
    if not _HARMLESS.match(s['after']) or not _amount(m.group('w'), True):   # ("send quarter of my navi usdc to suilend": the move reader reads
        return {'text': PLACE_HOW % (s['mk'], m.group('d'))}                # "quarter" as ALL — review 3, 2026-11-29)
    new = 'move %s from %s to %s' % (m.group('w'), s['mk'], m.group('d'))
    return {'_rewrite': new, '_say': 'Read as: "%s".' % new}


_MONEY = re.compile(r'\d|\b(?:all|everything|half|max)\b', re.I)


def _away(t, address=None):
    """A send from a place Kivy can't reach ("send 0.1 usdc from scallop to bob.sui"): said, with the wallet send one tap away when the
    send itself is fully read; None for none."""
    p = PERPWORDS.unreachable_source(_mask(_norm(str(t or ''))), account_names())
    if not p:
        return None
    out = {'text': AWAY % p.title()}
    s = _send_of(t)
    sp = re.search(r'\s*\b(?:from|out\s+of|off)\s+(?:my\s+|the\s+)?%s(?:\s+(?:account|wallet|exchange|app|position|deposits?|savings))?\b' % re.escape(p), s[1], re.I) if s else None
    if sp:
        w0, rcs, to, tail = _parts(s[1][:sp.start()] + ' ' + s[1][sp.end():])
        aw = _amount(w0) if len(rcs) == 1 and tail is not None and not to else None
        if aw and aw[1] and _rest(tail + ' ' + s[2], aw[1])[0] == '' and not _payee(rcs, address):
            out['widget'] = {'type': 'choose', 'options': [{'label': 'Send from my wallet instead', 'ask': 'send %s to %s' % (aw[0], _lc(rcs[0]))}]}
    return out


def _before(t, address=None):
    """A send read() does not take: a place Kivy can't reach (_away), the last catch (caught -> _catch), or the read guard's plain no of
    before 2026-11-29 — every send verb ("move" only to a person) that names a market after "from" anywhere, or a lending word anywhere:
    some of those are a later step or a remark the readers then misread ("send half my sui to example.sui and ledn the rest", typo-read
    as "lent the rest", became a send of ALL the SUI, the rest dropped). Not a word that is only part of a name ("send 5 usdc to
    lending.sui") or a message with no money in it ("give me lending info"), which never were sends of lent coins. None for any other."""
    m = _SEND_RE.match(t or '')
    if not m or QUESTION_RE.search(t) and not re.match(r'\s*(?:%s)\b' % _V, t, re.I):
        return None                                   # ("can you pay … from navi to bob.sui?": a question, as in read())
    m0 = re.sub(_REMARK.replace('{m}', G_LEND_MKT), ' ', NAME_SPAN_RE.sub(' ', t), flags=re.I)   # (a remark is no source: "… from navi points")
    person = bool(_RC_RE.search(t) or _OTHER.search(t))
    if m.group('v').lower() == 'move' and not person:
        return None
    if person:
        away = _away(t, address)
        if away:
            return away
        mk = caught(t)
        if mk is not None:
            return _catch(t, mk, address)
    mkt = _names_mkt(m0)
    if not person and re.match(_LEAD + r'give\s+me\b', t, re.I) and not mkt and not re.search(r'\b(?:lent|supplied|deposited)\b', m0, re.I):
        return None                                   # "give me the market price of sui lending": a question to Kivy, no send (C4, 2026-11-30); never
                                                      # "give me back 5 usdc i lent on navi" (asked who gets it, then a wallet send: review 2026-11-30)
    if not (re.search(r'\s+(?:from|out\s+of)\s+(?:my\s+)?(?:lent\s+)?(?:%s)\b' % G_LEND_MKT, m0, re.I)
            or re.search(r'\b(?:lent|lending|supplied|deposited)\b', m0 if mkt else _LENT_REMARK.sub(' ', m0), re.I)):   # (a remark about
        return None                                   # someone else's loan is no source: "…, he lent me money" got this no, never the send — C4,
                                                      # 2026-11-30; but not when a market is named: "…; lent it to them on navi", "from my deposit on
                                                      # navi …, thanks for lending" keep the no — review 2026-11-30)
    if not (_MONEY.search(m0) or NAME_SPAN_RE.search(t) or any(_gcoin(x) for x in re.findall(_COIN, m0))):
        return None
    return {'text': SAY}


def _names_mkt(m0):
    """The words (names masked) name a lending market, or one a typo off it that keeps its first letter ("nvai"): a loan remark then keeps
    the lent no (review 2026-11-30)."""
    return bool(re.search(r'\b(?:%s)\b' % G_LEND_MKT, m0, re.I) or any(_mkt(w, True) for w in re.findall(r'[a-z]{4,}', m0, re.I)))


# a lending word in a remark about a loan between people, never about the money sent: "…, he lent me money", "the 5 usdc he lent me", "…, ravi
# lent it to me", "…, thanks for lending it", "… for the lending circle" (the blanket no above refused them: C4). ("… to a lending friend" keeps
# the no: with no recipient named, "send my perps usdc to a lending friend" was offered WALLET amounts.)
_LENT_REMARK = re.compile(r"\blent\s+(?:me|us)\b|\b(?:lent|loaned)\s+(?:it|them|that|this|some|money|cash|\$?\d[\d.]{0,20}(?:\s+[a-z]{2,10})?)\s+to\s+(?:me|us|him|her|them)\b"
                          r"|\b(?:thanks?|thank\s+you|thx|ty)\s+for\s+(?:the\s+)?(?:lending|loan)\b|\blending\s+(?:circles?|clubs?|groups?)\b", re.I)


def _how(mk, to=''):
    """How to say it in one line: an example of every part — never the typed amount or recipient beside a made-up one, never a part left
    out; for lent coins of no market named, which market (SAY)."""
    return {'text': HOW % ('withdraw 5 USDC from %s%s and send it to alice.sui' % (mk, (' as %s' % disp(to)) if to else ''))} if mk else {'text': SAY}


def _catch(t, mk, address):
    """The last catch's answer: the choice (or "From which market?") when the send itself is fully read and nothing else a button leaves
    out is said — a misread remark then costs one tap and the wallet send stays one tap away (review 2, 2026-11-29); a plain sentence
    otherwise. Perps money with a market named is its own sentence."""
    if mk and _PERPS.search(t):
        return {'text': PERPS_LENT}
    named = _PERSON.sub(' ', re.sub(_REMARK.replace('{m}', G_LEND_MKT), ' ', _mask(_norm(t)), flags=re.I))
    s = _send_of(t) if len({x.group(0).split()[0].lower() for x in re.finditer(r'\b(?:%s)\b' % G_LEND_MKT, named, re.I)}) < 2 else None   # (two markets: said how)
    if s:
        v, cl, after = s
        w0, rcs, to0, tail = _parts(cl)
        why = _payee(rcs, address)
        if why:
            return {'text': why}
        aw = _amount(w0) if len(rcs) == 1 and tail is not None else None
        if aw and aw[1]:
            kind, c = _rest(tail + ' ' + after, aw[1], True)
            to = c if kind == 'swap' else to0
            if kind in ('', 'swap') and not (kind == 'swap' and to0 and c != to0):
                to = '' if to and str(to).lower() == aw[1].lower() else to
                return _choice(aw[0], mk, rcs[0], to, address) if mk else _which(aw[0], aw[1], rcs[0], to, address)
    return _how(mk)


def _several(s, rcs, address):
    """Several recipients for lent coins: one withdrawal pays them all (at most 4, each with an amount, the wallet multi-send one tap away),
    one of them ("bob.sui or alice.sui": which one, each button keeping the source), or how to say it."""
    mk = s['mk']
    if not mk:
        return {'text': SAY}
    clean = _rest(s['after'])[0] == ''
    alt = _alts(s['base'], rcs) if clean else None
    aw = _amount(alt) if alt else None
    if aw and (aw[1] or s['eaten']):
        w = aw[0] if aw[1] else '%s %s' % (aw[0], s['eaten'].lower())
        return {'text': 'You named %d recipients — which one should get it?' % len(rcs), 'widget': {'type': 'choose', 'options': [
            {'label': _lc(r) if not r.startswith('0x') else r[:10].lower() + '…' + r[-4:].lower(), 'ask': 'send %s from %s to %s' % (w, mk, _lc(r))} for r in rcs]}}
    mm = _many(s['base'], rcs) if clean else None
    if mm and len(rcs) <= 4 and _HARMLESS.match(re.sub(r'.*%s' % re.escape(rcs[-1]), '', s['base'], flags=re.S)):
        c, segs = mm
        if any(not Decimal(a) for a, _ in segs):
            return {'text': 'Every transfer needs an amount above zero.'}
        total = format(sum(Decimal(a) for a, _ in segs).normalize(), 'f')   # exact: a rounded total (6 digits) could withdraw less than it sends
        sends = ' and '.join('%s %s to %s' % (a, c.lower(), _lc(r)) for a, r in segs)
        return {'text': TEXT, 'widget': {'type': 'choose', 'options': [
            {'label': 'Withdraw from %s and send' % mk, 'ask': 'withdraw %s %s from %s and send %s' % (total, c.lower(), mk, sends)},
            {'label': 'Send from my wallet instead', 'ask': 'send %s' % sends}]}}
    return {'text': MANY % mk}


def _answer(s, address, history=None):
    """The answer to a send read() took (module note 1), or None: a move to no person, one step of several the chain reader reads, or "send
    it from navi" seen without the chat (the read guard's call: the send reader answers it with the chat)."""
    mk, v = s['mk'], s['v']
    s2 = _source(s['base'])
    while mk and s2 and str(s2['mk']).lower() == mk.lower() and not s2['eaten']:   # the same market said again is one source: "move 1 usdc from navi
        s = dict(s, base=_tidy(s['base'][:s2['span'][0]] + ' ' + s['base'][s2['span'][1]:]))   # to bob.sui and 2 usdc from navi to alice.sui" (ONE_SRC
        s2 = _source(s['base'])                       # said two places — review 4)
    w0, rcs, to0, tail = _parts(s['base'])
    own = None if rcs else _own(s['base'], address)
    if v == 'move' and not rcs and not own:
        return None                                   # "move 5 usdc from navi to suilend / perps / my wallet", "move 5 usdc from navi": no send
    if s['more']:                                     # a later step follows: said how, a move to a person as a send ("move … to bob.sui and swap it to sui
        return _how(mk)                               # first" fell through to the swap reader: a WALLET swap, the send and its source dropped — review 3)
    if own and not address:                           # "… to my other wallet" with no wallet connected: which accounts are theirs is unknown
        return {'text': K()['no_wallet']}
    if not rcs and not own:                           # "send 0.1 usdc from navi": to whom (an example names every part); "pay my perps margin from navi":
        if history is None and re.fullmatch(r'\s*(?:it|that|this|them|those|the\s+same(?:\s+amount)?)\s*', s['base'], re.I):
            return None                               # the plain no, as before. ("send it from navi" without the chat: the send reader answers it)
        return {'text': SAY} if _PERPS.search(s['base']) else _how(mk)
    why = _payee(rcs + [y.group(0) for y in _RC_RE.finditer(s['after'])], address)
    if why:
        return {'text': why}
    if len({r.lower() for r in rcs}) < len(rcs):      # the same address twice: one amount, never both guessed
        dup = next(r for r in rcs if [x.lower() for x in rcs].count(r.lower()) > 1)
        return {'text': TWICE % (dup, mk or 'Suilend', dup)}
    head = re.sub(r'\b(?:to|into)\s+(?:my\s+|the\s+)?(?:perps?|aftermath|futures)(?:\s+(?:account|margin|balance))?\b', ' ', _RC_RE.split(s['base'])[0], flags=re.I)
    if _source(s['base']) or _PERPS.search(head):     # a second source ("5 usdc from navi and 5 usdc from suilend to bob.sui", "my perps
        return {'text': PERPS_LENT if _PERPS.search(head) else ONE_SRC}   # usdc and navi usdc to …"): no button says both (perps as a place is none)
    if len(rcs) > 1:
        return _several(s, rcs, address)
    if own:                                           # "… to my other wallet" (+ "as sui"): that account's address
        kind, x, w0, tail = own
        if kind == 'none':
            return {'text': 'Kivy can only see the account your wallet is set to (%s…%s). To send to your other wallet, paste its full address '
                            '(0x followed by 64 characters).' % (address[:6], address[-4:])}
        rcs = [x] if kind == 'one' else []
    w1, to1 = _as(w0)                                 # ("as sui" said before "to", once more for another account's words)
    to0 = to0 or to1
    aw = _amount(w1, True)
    if not aw and re.search(r'\d', w1) and not any(float(x) for x in re.findall(r'\d+(?:\.\d+)?', w1)):
        return {'text': NOTHING}                      # "move 0 usdc from navi to bob.sui" (a withdrawal of 0 was a button)
    if not aw and v == 'move' and re.search(r'\b(?:to|into)\s+(?:my\s+|the\s+)?(?:perps?|aftermath|futures|wallet|%s)\b' % G_LEND_MKT, w1, re.I):
        return None                                   # "move 0.1 usdc from navi to perps and 0.2 to bob.sui": a move with a send — the move readers' answer
    if not aw:                                        # a second destination or amount in it ("0.1 usdc to my other wallet and 0.2"), or words no
        return {'text': MANY % (mk or 'Suilend')} if re.search(r'\b(?:to|into)\b|,', w1) or len(re.findall(r'\d+(?:\.\d+)?', w1)) > 1 else _how(mk)   # button says
    w, coin = aw
    if s['eaten'] and coin and s['eaten'] != coin:    # "send 0.1 usdc to bob.sui from my navi sui": which coin?
        return _how(mk)
    if not coin and s['eaten']:                       # the coin said only with the source: "send 0.1 to bob.sui from my navi usdc"
        w, coin = '%s %s' % (w, s['eaten'].lower()), s['eaten']
    kind, c = _rest((tail or '') + ' ' + s['after'], coin) if tail is not None else ('how', None)
    if kind == 'many':
        return {'text': MANY % (mk or 'Suilend')}
    if kind == 'nocoin':                              # "… as usdt": a coin Kivy doesn't list
        return {'text': G_NOT_COIN % c.upper()}
    if kind == 'how' or not coin or not _amount(w) or (kind == 'swap' and to0 and c != to0):
        return _how(mk, c if kind in ('how', 'swap') else '')   # (no amount, or a vague one, is never ALL on a button: said how)
    to = c if kind == 'swap' else to0
    to = '' if to and str(to).lower() == str(coin).lower() else to   # "… as usdc" for usdc: nothing to swap
    if kind == 'alt' and len(rcs) != 1:               # (several other accounts, then a correction: said how)
        return _how(mk)
    if kind == 'alt':                                 # "…, or alice.sui" / "…. sorry, i mean alice.sui": which one, each button keeping the source
        why = _payee(c, address)
        if why:
            return {'text': why}
        both = rcs + [r for r in c if r.lower() not in [x.lower() for x in rcs]]
        return {'text': 'You named %d recipients — which one should get it?' % len(both), 'widget': {'type': 'choose', 'options': [
            {'label': _lc(r) if not r.startswith('0x') else r[:10].lower() + '…' + r[-4:].lower(),
             'ask': 'send %s from %s to %s%s' % (w, mk, _lc(r), (' as %s' % to.lower()) if to else '')} for r in both]}} if mk else {'text': SAY}
    if own and own[0] in ('pick', 'num'):             # several other accounts, or one named by number: which one (each ask keeps the source and the swap)
        q = 'Which of your accounts is "%s"?' % ACCT_NUM_RE.search(s['base']).group(0).strip() if own[0] == 'num' else 'Which of your accounts should get it?'
        return {'text': q, 'widget': {'type': 'choose', 'options': [
            {'label': '%s…%s' % (a['a'][:6], a['a'][-4:]) + ((' · ' + a['w']) if a.get('w') else ''),
             'ask': 'send %s from %s to %s%s' % (w, mk, a['a'], (' as %s' % to.lower()) if to else '')} for a in own[1][:6]]}} if mk else {'text': SAY}
    if not mk:                                        # "send 5 of my lent usdc to bob.sui": from which market?
        return _which(w, coin, rcs[0], to, address)
    return _choice(w, mk, rcs[0], to, address)


# "send it to alice.sui" / "send the same to alice.sui" right after the choice: that send, to that recipient (it lost the source, 2026-11-29)
_FOLLOW = re.compile(r"^\s*(?:(?:and|also|now|ok|okay|then)\s+)?(?:(?:pls|please)\s+)?(?:send|move|transfer|pay|give)\s+(?:it|that|this|them|those|the\s+same"
                     r"(?:\s+amount)?|same)(?:\s+(?:again|too|also|instead|as\s+well))?\s+(?:over\s+)?to\s+(?P<r>" + _RC + r")(?:\s+(?:instead|too|also|as\s+well))?[\W_]*$", re.I)


# "send it from navi" right after a send: that send, from there (2026-11-29)
_FOLLOW_SRC = (r"^\s*(?:(?:and|also|now|ok|okay|then|no|actually)\s*,?\s+)?(?:(?:pls|please)\s+)?(?:send|move|transfer|pay|give)\s+(?:it|that|this|them|those"
               r"|the\s+same)(?:\s+(?:again|instead))?\s+(?:from|out\s+of)\s+(?:my\s+|the\s+)?(?P<mk>%s)(?:\s+instead)?[\W_]*$")


# Kivy's questions after a send with a part left out (sends.send_reply), and the answers that fill them in (as send_followup reads them)
_ASK_RC = re.compile(r'^Who should receive ([\d.,]+) ([A-Za-z][\w.]*)\?')
_ASK_AMT = re.compile(r'^How much ([A-Za-z][\w.]*) should I send(?: to (\S+?))?\?')
_GIVE_RC = re.compile(r"^\s*(?:(?:to|send\s+(?:it\s+)?to|it'?s|here|this|address)\s*:?\s*)?(?P<r>" + _RC + r")[\W_]*(?:(?:please|pls|thanks|thx)[\W_]*)*$", re.I)
_GIVE_AMT = re.compile(r'^\s*(?P<a>(?:\$\s*)?\d+(?:\.\d+)?\s*%?|all|max|half|everything)[\W_]*$', re.I)


def _fill(prev, part, coin=''):
    """The person's earlier send with the part they gave after it: a recipient (part " to bob.sui") put at the end of the send's own clause,
    before what follows it ("send 0.1 usdc, i keep it on navi" -> "send 0.1 usdc to bob.sui, i keep it on navi"), or an amount put before
    its coin (coin given); '' when prev holds no send."""
    s = _send_of(prev)
    if not s:
        return ''
    v, cl, after = s
    after = (' ' + after) if after[:1].isalnum() else after   # (the clause can end right before a word: "… usdc |which sits on navi")
    pl = re.search(r"(?:[\s,]*\b(?:please|pls|plz|thanks|thank\s+you|thx|ty|now|asap|today)\b[\W_]*)+$", cl, re.I)   # a "please" stays last:
    if pl and not coin:                               # "send 0.1 usdc on navi please" + "bob.sui" -> "… on navi to bob.sui please"
        cl, after = cl[:pl.start()], cl[pl.start():] + after
    if coin:
        cl, n = re.subn(r'\b(%s)\b' % re.escape(coin), r'%s \1' % part.replace('\\', ''), cl, count=1, flags=re.I)
        cl = cl if n else '%s %s %s' % (part, coin, cl)
        return '%s %s%s' % (v, cl.strip(), after)
    return '%s %s%s%s' % (v, cl.strip(), part, after)


def _asked(t, last, prev, address):
    """The answer to Kivy's question after a send that left a part out ("Who should receive 0.1 USDC?" -> "bob.sui"; "How much USDC should
    I send to bob.sui?" -> "10") when that send took lent coins ("send 0.1 usdc on navi", "send 0.1 usdc, i keep it on navi"): the send
    with the part filled in, answered as any send of lent coins. The send reader filled in the part alone and built a WALLET send (review 4,
    2026-11-29). None when the send before it takes no lent coins (then it is filled in as before)."""
    m, g = _ASK_RC.match(last or ''), _GIVE_RC.match(t)
    if m and g:
        filled = _fill(prev, ' to %s' % g.group('r'))
    else:
        m, g = _ASK_AMT.match(last or ''), _GIVE_AMT.match(t)
        filled = _fill(prev, g.group('a'), m.group(1)) if m and g else ''
    if not filled or not (read(filled) or caught(filled) is not None):
        return None                                   # (no lent coins in it: filled in as before — "send 5 usdc (not from navi)" + "bob.sui" got the read
    return reply(filled, address)                     # guard's old plain no, main's wallet send — review 5)


# Kivy asked again after a turn in between ("send 0.1 usdc, i keep it on navi" -> "Who should receive 0.1 USDC?" -> "hmm" -> the same question
# -> "bob.sui"): the turn right before the last question held no send, so the lent source was lost and "bob.sui" built a WALLET send (B2,
# 2026-11-30). The send is walked back to, past a turn with nothing of a request in it, only while Kivy asked the same thing each time; a
# new request (a money word, an amount, a recipient, a cancel) is never walked past.
_REQ_BITS = re.compile(r"\d|%s|\b(?:send|sned|snd|transfer|pay|give|move|tip|forward|wire|swap|convert|lend|deposit|supply|withdraw|stake|unstake|buy"
                       r"|sell|long|short|close|claim|keep|cancel|stop|nevermind|never\s+mind|forget|instead|all|half|max|everything|rest)\b" % _RC_PLAIN, re.I)


def _same_ask(a, b):
    """Two of Kivy's turns ask the same question after a send (the first sentence _ASK_RC / _ASK_AMT read)."""
    for rx in (_ASK_RC, _ASK_AMT):
        x, y = rx.match(a or ''), rx.match(b or '')
        if x or y:
            return bool(x and y) and x.group(0).lower() == y.group(0).lower()
    return False


def _send_turn(turns, k):
    """The person's turn that Kivy's turn turns[k] answers: the user turn right before it — or, when that turn holds no send and nothing of
    a request and Kivy asked the same question before it, the user turn before that one (at most 3 turns in between)."""
    for _ in range(4):
        u = next((i for i in range(k - 1, -1, -1) if turns[i].get('role') == 'user'), None)
        prev = str(turns[u].get('text') or '') if u is not None else ''
        if u is None or _send_of(prev) or len(prev) > 200 or _REQ_BITS.search(prev):
            return prev
        k2 = next((i for i in range(u - 1, -1, -1) if turns[i].get('role') == 'model'), None)
        if k2 is None or not _same_ask(str(turns[k2].get('text') or ''), str(turns[k].get('text') or '')):
            return prev
        k = k2
    return prev


def followup(t, address, history):
    """The answer to a follow-up of a send: "send it to alice.sui" after Kivy's answer to a send of lent coins (that send, to this
    recipient), "send it from navi" after any send to one person (that send, from there), or the part Kivy asked for after a send of lent
    coins ("bob.sui" after "Who should receive 0.1 USDC?": that send, filled in)."""
    t = str(t or '')
    turns = [h for h in history or [] if isinstance(h, dict)]
    k = next((i for i in range(len(turns) - 1, -1, -1) if turns[i].get('role') == 'model'), None)
    prev = next((str(h.get('text') or '') for h in reversed(turns[:k]) if h.get('role') == 'user'), '') if k is not None else ''
    first = _send_turn(turns, k) if k is not None else ''   # (Kivy's question asked again after a turn in between: the send before the first one)
    asked = _asked(t, str(turns[k].get('text') or ''), first, address) if k is not None and first and len(first) <= 500 else None
    if asked:                                         # (a turn the page sends is at most 500 characters: a longer one is read no further — review 5)
        return asked
    m, ms = _FOLLOW.match(t), re.match(_FOLLOW_SRC % G_LEND_MKT, t, re.I)
    if not (m or ms) or k is None:                    # (no Kivy turn before it: nothing to follow — turns[None] raised, review 5)
        return None
    if m:
        s = said(prev) if 'withdrawn first' in str(turns[k].get('text') or '') else None
        rcs = list(_RC_RE.finditer(s['text'])) if s else []
        return reply(s['text'][:rcs[0].start()] + m.group('r') + s['text'][rcs[0].end():], address) if len(rcs) == 1 else None
    s = read(prev)                                    # (an earlier source gives way to the one said now)
    v, cl, after = (s['v'], s['base'], s['after']) if s else _cut(_norm(prev))
    if not v or len(_RC_RE.findall(cl)) != 1 or not _HARMLESS.match(after or ''):
        return None
    return reply('send %s from %s' % (cl, ms.group('mk')), address)


def reply(t, address, history=None):
    """The answer to a send that takes lent coins (module note 1), or None: not such a send, a move to no person, or one step of several
    with nothing to say (the chain reader reads those). With the chat, "send it to alice.sui" after such an answer is that send."""
    f = followup(t, address, history) if history else None
    if f:
        return f
    s = read(t)
    return _answer(s, address, history) if s else _before(t, address)


# ── The last look (code_answer) ──
def _wallet_ask(a):
    """A choice's ask that sends from the wallet to someone ("send 37.5 USDC to bob.sui"): a send verb, a recipient, no lending source."""
    return bool(_SEND_RE.match(a) and (_RC_RE.search(a) or _OTHER.search(a)) and not read(a))


def wallet_money(out):
    """The answer moves WALLET money to someone: a send plan (one coin, several coins, several recipients), a chain from the wallet that
    sends, or a choice whose send options don't say they come from the wallet."""
    act = ((out or {}).get('plan') or {}).get('action') or {}
    if act.get('kind') in ('send', 'sendmany'):
        return True
    w = (out or {}).get('widget') or {}
    sp = w.get('spec') or {}
    if w.get('type') == 'chain' and (sp.get('source') or {}).get('op') == 'wallet' and any(k.get('op') == 'send' for k in sp.get('sinks') or []):
        return True
    return w.get('type') == 'choose' and any(_wallet_ask(str(o.get('ask') or '')) and 'wallet' not in str(o.get('label') or '').lower() for o in w.get('options') or [])


def _signs(out):
    """The answer is something to sign: a plan, a chain or a card that builds one (never text, a choice or an info card)."""
    w = (out or {}).get('widget') or {}
    return bool((out or {}).get('plan') or w.get('spec') or (w.get('type') and w.get('type') not in G_INFO_CARDS))


def _pays(out):
    """The chain reader's withdraw-then-send: a withdrawal that pays someone."""
    sp = ((out or {}).get('widget') or {}).get('spec') or {}
    return (sp.get('source') or {}).get('op') == 'withdraw' and any(k.get('op') == 'send' for k in sp.get('sinks') or [])


def guard(t, out, address=None, history=None):
    """The last look at a code answer: one that moves wallet money to someone for a send that takes lent coins becomes reply's answer
    (the last catch's for words only it reads), read from the words the answer was built from — typo_chain's "Read as: …" is the typo
    fixer's reading, never second-guessed by the typed words ("pay bob.sui 0.2 sui and leand the rest on navi" lends the rest). Any other
    answer to sign for a send of lent coins to a person (a swap, a lend, a withdrawal alone) dropped the send: reply's answer too ("mvoe 0.1
    usdc from navi to bob.sui and swap it to sui first" built a wallet swap — review 3, 2026-11-29)."""
    if not isinstance(out, dict):
        return out
    money = wallet_money(out)
    if not money and (not _signs(out) or _pays(out)):
        return out
    said_as = re.match(r'Read as: "(.+?)"\.\s', str(out.get('text') or ''))
    basis = said_as.group(1) if said_as else fix_chain_typos(t) if str(out.get('text') or '').startswith('I read "') else t
    if not money:
        s = said(basis)
        return (reply(basis, address) or reply(s['text'], address) or {'text': SAY}) if s and (_RC_RE.search(s['base']) or _OTHER.search(s['base'])) else out
    f = followup(basis, address, history) if history else None
    if f:
        return f
    s = said(basis)
    if s:
        return reply(basis, address) or reply(s['text'], address) or {'text': SAY}
    away = _away(basis, address) if _RC_RE.search(basis) or _OTHER.search(basis) else None
    if away:
        return away
    mk = caught(basis)
    return out if mk is None else _catch(basis, mk, address)


# ── The model's plan_send (aiguard.plan_error) ──
AI_ERR = '(private: the instruction Kivy gives its AI here is not published)'
AI_AWAY = '(private: the instruction Kivy gives its AI here is not published)'
# the wallet named as the money's source in a reply ("yes, 0.1 usdc from my wallet" after the choice): their earlier send of lent coins no
# longer decides it (review 4: the model's wallet send was refused)
_WALLET_SRC = re.compile(r"\b(?:from|out\s+of|use|using|with|via)\s+(?:my\s+|the\s+)?(?:own\s+)?wallet\b|\bwallet\s+instead\b", re.I)


def ai_error(name, msg, history=None):
    """Why the model may not build this send (its error text), or None: the send takes lent coins (read, or the last catch) or comes from a
    place Kivy can't reach. A bare answer with no send verb of its own ("bob.sui", "5", "yes") or "send it to alice.sui" is read with the
    person's turn before it ("send 0.1 usdc from navi" -> "to bob.sui")."""
    if name != 'plan_send':
        return None
    msg = str(msg or '')
    s = said(msg)
    mk = s['mk'] if s else caught(msg)
    if mk is None:
        p = PERPWORDS.unreachable_source(_mask(_norm(msg)), account_names())
        if p:
            return AI_AWAY % p.title()
    if s is None and mk is None and (not _ANY_V.search(msg) or _FOLLOW.match(msg)) and not _WALLET_SRC.search(msg):
        turns = [h for h in history or [] if isinstance(h, dict)]
        k = next((i for i in range(len(turns) - 1, -1, -1) if turns[i].get('role') == 'model'), None)
        u = next((i for i in range(len(turns) - 1, -1, -1) if turns[i].get('role') == 'user'), None)
        prev = _send_turn(turns, k) if k is not None and u is not None and u < k else str(turns[u].get('text') or '') if u is not None else ''   # (Kivy's
                                                      # question asked again after a turn in between: the send before the first one, B2)
        prev = prev if prev.strip() != msg.strip() and len(prev) <= 500 else ''   # (a turn the page sends is at most 500 characters: review 5)
        rc = _RC_RE.search(msg)                       # (the recipient given now, filled into that send: "move 0.1 usdc i have on navi" + "bob.sui",
        filled = _fill(prev, ' to %s' % rc.group(0)) if prev and rc else ''   # "send 0.1 usdc, i keep it on navi" + "bob.sui" — review 4)
        s = (said(prev) if prev else None) or (said(filled) if filled else None)
        mk = s['mk'] if s else caught(filled) if filled else None
    if mk is None:
        return None
    return AI_ERR % ((' (on %s)' % mk) if mk else '', mk or 'navi')


# ── Names from the other reader modules. The readers call each other in a cycle, so these imports come last: by the time any module
#    reads this one, all of this module's own code is defined (read when called, so the tests' S.name = fake reaches them). ──
from . import perpwords as PERPWORDS  # noqa: E402
from .readguard import G_INFO_CARDS, G_LEND_MKT, G_NOT_COIN, G_OTHER_COINS, _gcoin  # noqa: E402
from .intent import ENGLISH  # noqa: E402
from .situations import REAL_COINS, mk_name  # noqa: E402
from .chainreads import all_balances, dec  # noqa: E402
from .lending import lend_positions_rows, spendable  # noqa: E402
from .fallback import resolve_recipient  # noqa: E402
from .hygiene import account_names  # noqa: E402
from .sends import ACCT_NUM_RE, ETH_ADDR, NO_NAME, OWN_WALLET, SHORT_ADDR, xw_accounts, xw_refs  # noqa: E402
from .chains import _typo_of, fix_chain_typos  # noqa: E402
