"""The safety guard (2026-12-02, branch fix/send-safe-1202): one job — compare the card the chat order built with the user's words.

A big reading round (fix/send-reader-followups) taught Kivy many money wordings; each of its eight reviews closed findings and opened
new misreadings, so it was not released. This module ships the safe part instead: it never reads an amount into a card. It is called
once, by the wrapper around the chat order (kivy/perpacct.py chat_scope, the outermost call of code_answer), after the chat order has
answered and before the answer goes out. Where live's card disagrees with the words in one of the eight ways below, it may only
  (a) put a plain question in the card's place: no card, no buttons, one short example of how to say it in one line, or
  (b) add one line (G5).
Every other answer goes back untouched, and any error in here gives live's answer unchanged (look).

G1 keep: a part kept — keep / leave / hold back / save / reserve / set aside / except / minus a number, "so 20 is left", "…, 20 left",
   "keeping at most 10%" (digits, %, half, a third, $, number words) — and the card moves the whole balance or position, or exactly
   the kept number: asked for the request again with the amount. A card that already keeps it stays: "send all my usdc to bob.sui but
   keep at most 5" = 145 (1A).
G2 a share or number after a comma, colon or dash at the end ("…, a third", "(half)", "; 50", "…, 25%") of a request whose send comes
   after a withdrawal, swap or lend, and the card moves the whole balance or position: asked for the request again with the amount.
   Since 2026-12-08 (narrow, two shapes only): (1) a chain that withdraws or swaps and then only sends (a lend after it is outside: the owner's
   A1), ALL of one source, with no amount typed before the end (only "all" / "my"), whose LAST segment (after a comma, colon, semicolon
   or a space and " - " / " – " / " — ", then only punctuation and please / pls / thanks / thx) is a fraction a/b in digits with b 2..10
   ("…, 1/3", "1 / 3"), "none" / "nothing", a cap "upto N" / "up to N" / "max N" / "N max" / "at most N" / "no more than N" (N digits or
   $N), or "N for" one to three words ("…, 20 for rent"; not a cost, a split, a count of time or an idiom: "0.01 for the tx", "2 for
   confirmations", "100 for sure", "2 for the road"); a cap or "N for" only with no swap (one coin), when the whole is over the cap or is
   not N. (2) m7: a single swap whose amount is N, the end "N%" / "N %" / "N percent" (the % dropped; "swap my usdc to sui, 25%" built 25
   of 150), not the whole, not already N% of it. Structural (review round 4): the text right before the separator, after spaces only, is
   the person the card sends to (the one person the message names, in a clause that says send / transfer / pay), the chain's coin or
   protocol in that clause, or (m7) the swap's from or to coin in a clause that says swap / convert / exchange / sell / buy / change. Any
   other character or word there is not read: a label, a closing bracket, a quote, '.', '!', '*', an emoji, "now", "please" ("…, leftover
   - none", "…, gas (sui) - max 0.5", "…, memo (optional): none", "…, 'leftover': none", "…, leftover usdc - none", "… now, 1/3"). The
   coin or protocol only with nothing but the chain's own coin / protocol words and it / my / all / the / of / in / as / from / via / on /
   using / out / everything between it and the person (or the send verb when no person follows it; structural narrowing round 2: "… bob.sui
   from navi, 1/3" is read; a label typed after the person with no comma is not: "… bob.sui remaining usdc: none", "… bob.sui and tip in
   usdc: none", "… bob.sui kept in usdc: nothing"; " and" does not end a clause, so it is a word that is not on the list). Gas /
   fee / slippage / impact in the end's clause (cut at , and ; only) is a cap on the fee. The message as typed (before the chat's tidier)
   must end the same way, right after the same kind of word: the tidier drops a final "for me" ("…, none for me" keeps none: the card that
   moves all is right), a "please" or an emoji before the separator, and respells "20$", "25 pct", "33,3%". Not read
   (live's / main's answer stays): other spellings ("one-third", "1/3rd", "⅓", "1/3 of it", "only 1/3", "~50", "none for now", "nada",
   "20 is for rent", "20 usdc for rent", "half for rent", "10 or less", "<= 10", "upto ten", a sentence break before the end), the same
   words after a typed amount or anywhere else than right after the person, coin or protocol, "$" dropped on a single swap, a swap of all
   with a share, and caps G6 does not read.
G3 a correction ("or rather", "actually", "i mean", "no wait", "sorry", "instead", "nvm", "change of plan", "scratch that", …) with two
   versions, and the card is not exactly the last version (its amount, coin, person and source): asked for the one they want.
G4 a gas, fee or slippage cap ("max gas 0.5", "fee up to 0.1", "slippage 1%", "gas: max 0.5", "0.5 max gas") and the card's amount
   is that number: Kivy sets the gas itself, asked for the request again without the limit.
G5 (the owner's 2A) a date or time at the end of a payment ("… on the 1st", "… on friday", "… tomorrow", "… next week", "… at 9pm", "… on
   sunday or monday") on a card that pays someone: live's card as built, plus the line "This sends now; Kivy can't schedule." Where
   live refuses or asks, nothing changes; the date is never taken out and nothing is read again.
G6 (the owner's 3A) a cap at the end (max / up to / at most / no more than / limit / cap N, number words too) of a request with two or more
   different steps (a swap and a send, a withdrawal, a swap and a lend, a lend and a send …) on a card that moves something and does not
   already meet it in every step: asked which step it is for. A cap inside its own step, a single step, one coin withdrawn then moved on
   (one coin through the whole chain), a gas cap or a slider still at 0 is not this rule.
G7 (2026-12-08, a narrow subset: review rounds of a wider reader widened it; structural narrowing round 1 the same day) a cap that is
   the message's whole last part, right after a comma, semicolon, " - " or " — ", then only punctuation or please / pls / thanks / thx:
   "max / maximum / max of / up to / upto / at most / no more than / not more than / limit / cap N" or "N max" (N: digits, $N, a whole
   number in words); the text right before that separator (spaces only) is the person (after "to" or a money verb), the coin (never
   after for / to / on / in … ) or the protocol the chain's last step lends on or deposits to (after on / in / into / to; navi / suilend /
   aftermath / perps), no other separator (, ; ( - or a sentence's end) comes before it, no joining word (because / since / as / while
   / before / after / with / so / if / when / btw …) anywhere before the cap, and the request's last step (after and / then) opens with
   its one money verb ("… to bob.sui, max twenty"; never "… to bob.sui max twenty", "… (max thirty)", "… for rent, max twenty", "…
   since suilend up to 8", "…, sui up to 5", "… i sent usdc, max 20") — or "up to N" right after a first verb send / swap / withdraw /
   lend, N ending at a space or the end, then the line's coin, a joining word or nothing ("swap up to twenty to sui then send it to
   mia.sui"; never "up to three k usdc", "up to three transactions", "up to fifty €", "up to fifty-percent") — on a card with one money
   line (one send, or a chain moving one coin on in one step; never a plan swap) whose amount is above N: a bare N in the line's coin,
   a $N only on a dollar coin. Asked for the request again with the amount. Never with each / per / price / at $ / under $ / below /
   keep / leave / save / except / minus / gas / fee / slippage / network / long / short / leverage, a coin word _unit can't read
   (bitcoin / ether / solana / a stablecoin / walrus / deepbook; in a swap btc / eth / sol too, and any word after to / into / for that
   is no coin), a second coin, a $ or dollars beside a bare N, another number than the cap and the line's own amount ("for 3 nights,
   max 30"), or a fee-like cap (under 1 and at most 5% of the amount: "send 5 sui to bob.sui, max 0.01").
   Not read (live's answer stays): a cap with a unit or in other words ("max 10 usdc", "max twenty dollars", "ten tops", "capped at",
   "under twenty", "twenty or less", "a max of"), a word after it ("…, max twenty ok", "…, max twenty, for the rent"), a cap with no
   comma / semicolon / dash right before it, a cap in the middle or on a later step ("send all my usdc (max twenty) to bob.sui", "fund
   perps with max 10 usdc", "… and send max twenty to bob.sui"), lend / withdraw plans and sliders, swaps, several lines ("in total",
   "each"), a share read as the amount ("half …, max 100" sends 100), a $ cap on another coin, remarks ("i want max 20", "so he gets
   max twenty").
G8 (2026-12-10, a narrow subset; class 3, a deposit read as a withdrawal: "move my sui to navi and send the rest to bob.sui" withdrew all
   50 SUI from NAVI and sent it, the market after "to" read as the source) a chain that withdraws from a lending market M (never a plan,
   a slider, a chain of several sources or a wallet plus), and the message, from its first character, is exactly: [please / pls / can
   you / could you / i want to / i'd like to] move|shift <what> [over] to|into|onto [the|my] <place> [market / vault / pool / account]
   [for yield / for interest / to earn / first], then the end, a separator (, ; . ! ? & + : or a dash) or " and" / " then" (deposit8).
   <what>: [all [of]] [my|the] <coin>, <digits> <coin> or $<digits> of [my] <coin>, the coin being the card's coin. <place>: one name
   (_PLACES8: navi, suilend, navi main, suilend main [market], [navi] prime, [navi] high yield, navi sui prime, navi sui high yield,
   [suilend] ember, [suilend] matrixdock) that is M, or a bare "navi" / "suilend" whose protocol M is in ("to navi" on a NAVI High
   Yield card; never "to navi prime" on a NAVI card: a move between markets). No other place word anywhere (another market or
   protocol, perps / aftermath / margin, market / vault / pool, best: _MKT8) and no source, correction, condition or doubt word anywhere
   (from / out / off / withdraw… / redeem… / remove… / pull… / take / took / unlend… / unstake… / back / return… / lent / deposited /
   supplied / staked / parked / placed / stored / position… / wallet… / mean / actually / rather / instead / not / don't / never / no /
   wait / sorry / oops / scratch / cancel… / undo / reverse… / already / currently / existing / sitting / there / or / if / unless / when
   / whether / should / would / how / why, and every correction word G3 reads: nvm / my bad / make it / correction / typo / misspoke /
   second thoughts / better …, its typos and arrows: _NOT8). The message as typed (look's raw, before the tidier) must read the same (the same
   coin and place). Asked which way the coin goes: "Does the USDC go into NAVI or come out of it? Say the whole request in one line."
   (the card's coin and market as the card shows them; no example, no number). Reads one bounded shape from the start (re.match) and
   two flat word lists: linear. Not read (live's answer stays: known gaps in its test): other openings ("can i …", "how do i …", "ok
   …", "kivy, …"), other verbs ("rebalance", "mvoe"; put / deposit / transfer: main asks or hands those to the AI), typos the tidier
   fixes ("navvi", "suilnd", "suii": the message as typed reads otherwise), "in" / "on" / "across to" / "back to", a quoted or
   possessive place ("“navi”", "navi's usdc pool"), a coin between "to" and the place ("move everything to USDC suilend main …", the
   start choice's own buttons), "from my wallet" / "my wallet usdc", "i mean", a second market ("… then lend the rest on suilend"),
   "up to N", a number with no coin ("move 100 to suilend …").
A rule fires only when its words are there AND the card disagrees with them; a wrong guess can only be a question, never another card.
A question holds nothing a follow-up reader takes from Kivy's last turn: no example of a request, no money verb, no "withdraw",
"market" or "rate", and it never opens "How much" / "Who should receive" / "Which coin should". The readers of the next message read
Kivy's own latest words (journeys.amount_followup, sends, perpsend, lentsend, lendmoves, server.py's market-name and bare-coin
readers): an example "withdraw 250 usdc from navi and send it to bob.sui" in a question made a short "lend 50 usdc" a withdrawal of
the whole position (gate review, 2026-12-03), and "How much …?" first read a bare "all" back into the misread words. So a question
says the balance and asks for the whole request again in one line, which is then read as a new message; look checks every question
at its one exit (_LEADS, _ANSWERED). G3 reads at most the last 12 correction words (versions), so the guard stays fast on any length.
"""
# How it runs: imported at call time by kivy/perpacct.py (chat_scope, kind 'code', depth 0: once per chat message, after the perps
# stamp and check); nothing here runs on its own. Reads: the card itself first (the plan's "Your wallet holds …" line, the slider's
# balance, the chain's 'all'); where a rule's words are present and the card leaves it open, the cached wallet balances (20 s), lent
# positions and perps margin, and a .sui name through the chat's 60 s name cache. Writes nothing. Prints one line per question put
# in a card's place (the rule only, never the words). Rules run in the order G3, G4, G1, G2, G6, G7, G8: the first question wins (one
# question, never two), and G5's line runs only when none asked (an error inside G7 or G8 is no question: _g7, _g8). G2's narrow end readers (tail_more, _PCT_END) read the last 120 characters only,
# and the end of the message as typed (look's typed: _typed_end); G8 reads one bounded shape from the start (deposit8).
# Tests: tests/test_safeguard_20261202.py, tests/test_guardtail_20261208.py (G2 end forms), tests/test_guardg7_20261208.py (G7),
# tests/test_guardmove_20261210.py (G8).
import re

DATE_LINE = "This sends now; Kivy can't schedule."
_DOLLAR = ('USDC', 'USDsui', 'USDT', 'AUSD', 'USDY', 'BUCK', 'FDUSD', 'suiUSDT', 'wUSDC', 'USDB')

# ── numbers as typed: digits, $, %, shares, number words (only to compare with the card — never put on one) ──
_ONES = {'zero': 0, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
         'eleven': 11, 'twelve': 12, 'thirteen': 13, 'fourteen': 14, 'fifteen': 15, 'sixteen': 16, 'seventeen': 17, 'eighteen': 18,
         'nineteen': 19}
_TENS = {'twenty': 20, 'thirty': 30, 'forty': 40, 'fourty': 40, 'fifty': 50, 'sixty': 60, 'seventy': 70, 'eighty': 80, 'ninety': 90}
_SHARES = {'half': 0.5, 'a half': 0.5, 'one half': 0.5, 'a third': 1 / 3.0, 'one third': 1 / 3.0, 'two thirds': 2 / 3.0, 'a quarter': 0.25,
           'one quarter': 0.25, 'a fourth': 0.25, 'three quarters': 0.75, 'a fifth': 0.2, 'one fifth': 0.2, 'a tenth': 0.1, 'one tenth': 0.1}
_W1 = r'(?:%s)' % '|'.join(sorted(list(_ONES) + list(_TENS), key=len, reverse=True))
_NUMW = (r'(?:(?:a|an|%s)[\s-]{1,3}(?:hundred|thousand)(?:[\s-]{1,3}(?:and[\s-]{1,3})?%s(?:[\s-]%s)?)?|%s(?:[\s-]%s)?)(?:\s{1,3}and\s{1,3}an?\s{1,3}(?:half|quarter))?'
         % (_W1, _W1, _W1, _W1, _W1))
_SHARE = r'(?:half|(?:a|one)\s{1,3}(?:half|third|quarter|fourth|fifth|tenth)|two\s{1,3}thirds|three\s{1,3}quarters)'
QTY = (r'(?:\$\s?\d+(?:\.\d+)?|\d+(?:\.\d+)?(?:\s?%|\s{1,3}percent)?|' + _SHARE + r'|' + _NUMW + r'(?:\s?%|\s{1,3}percent)?)')
_NOT_UNIT = (r'(?:is|are|was|for|to|of|in|on|at|and|or|so|but|left|stays?|remains?|remaining|over|max|maximum|tops|please|pls|plz|thanks|thx|ty|'
             r'from|into|onto|the|my|it|me|back|aside|each|more|less|only|just|then|now|today|tomorrow|instead|actually|rather|should|must|needs?|'
             r'has|have|will|would|be|been|kept|leftover)')
_UNIT = r'(?:\s{0,3}(?P<unit>(?!' + _NOT_UNIT + r'\b)[A-Za-z][A-Za-z0-9]{1,9}))?'


def _words_value(t):
    """'fifty' -> 50, 'one hundred and twenty five' -> 125, 'a thousand' -> 1000, 'eleven and a half' -> 11.5; None when it is not one
    number in words ("one fifty", "five five", "fifty fifty" are none: never guessed)."""
    t = t.lower().strip()
    frac = 0.0
    m = re.search(r'\s+and\s+an?\s+(half|quarter)$', t)
    if m:
        frac, t = (0.5 if m.group(1) == 'half' else 0.25), t[:m.start()]
    total, cur, seen, last = 0, 0, False, None              # last: 'one', 'ten' (a tens word), 'big' (hundred / thousand)
    for w in re.split(r'[\s-]+', t):
        if not w or w == 'and':
            continue
        if w in _ONES:
            if last == 'one' or (last == 'ten' and _ONES[w] >= 10):
                return None
            cur, seen, last = cur + _ONES[w], True, 'one'
        elif w in _TENS:
            if last in ('one', 'ten'):
                return None
            cur, seen, last = cur + _TENS[w], True, 'ten'
        elif w in ('a', 'an') and last is None:
            cur, seen, last = 1, True, 'one'
        elif w == 'hundred' and last in ('one', None):
            cur, last = max(cur, 1) * 100, 'big'
        elif w == 'thousand' and last != 'big' or w == 'thousand' and cur:
            total, cur, last = total + max(cur, 1) * 1000, 0, 'big'
        else:
            return None
    return float(total + cur) + frac if seen else None


def qty(t):
    """('units' | 'frac' | 'usd', value) for one quantity as typed, or None."""
    t = re.sub(r'\s+', ' ', str(t or '').strip().lower())
    if not t:
        return None
    if t in _SHARES:
        return ('frac', _SHARES[t])
    m = re.fullmatch(r'\$ ?(\d+(?:\.\d+)?)', t)
    if m:
        return ('usd', float(m.group(1)))
    m = re.fullmatch(r'(\d+(?:\.\d+)?) ?(%|percent)?', t)
    if m:
        return ('frac', float(m.group(1)) / 100.0) if m.group(2) else ('units', float(m.group(1)))
    m = re.fullmatch(r'(.+?) ?(%|percent)?', t)
    v = _words_value(m.group(1)) if m else None
    if v is None:
        return None
    return ('frac', v / 100.0) if m.group(2) else ('units', v)


def _unit(u):
    """The coin a unit word names ('usdc' -> 'USDC'), 'usd' for dollars, or None."""
    u = str(u or '').lower()
    if not u:
        return None
    if u in ('usd', 'dollar', 'dollars', 'bucks', 'buck'):
        return 'usd'
    if u in ('eur', 'euro', 'euros', 'gbp', 'pound', 'pounds', 'yen', 'baht', 'thb', 'quid'):
        return 'fiat'                                         # another money: the number counts, no coin
    try:
        return ckey(u) or lend_token(u)
    except Exception:
        return None


def _near(a, b, rel=1e-6):
    try:
        a, b = float(a), float(b)
    except (TypeError, ValueError):
        return False
    return abs(a - b) <= max(abs(b) * rel, 1e-9)


def _f(x):
    try:
        v = float(x)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def _numtxt(x):
    return dec(x, 6, commas=False) if x is not None else ''


def _mask(t):
    """Recipients and addresses blanked to '#' runs (same length), so their letters and digits are never read as words or numbers."""
    return AM.RCPT_ALL_RE.sub(lambda m: '#' * len(m.group(0)), str(t or ''))


def _typed_once(m, value):
    """How many times a number is typed in the masked message (digits only; words and shares count once)."""
    n = 0
    for x in re.finditer(r'(?<![\w.$])\$?(\d+(?:\.\d+)?)(?![\w.]*\d)', m):
        if _near(float(x.group(1)), value):
            n += 1
    return n


# ── the card: what a money card moves, read from the card itself ──
def card(out):
    """{'kind': 'plan' | 'chain' | 'slider', …} for an answer that builds something, or None (a sentence, a choice, a list, a chart)."""
    if not isinstance(out, dict):
        return None
    p, w = out.get('plan') or {}, out.get('widget') or {}
    a = p.get('action') if isinstance(p, dict) else None
    if isinstance(a, dict):
        k = a.get('kind')
        held = _held(p)
        if k == 'send':
            items = a.get('items') or [{'coin': a.get('coin'), 'amount': a.get('amount')}]
            return {'kind': 'plan', 'op': 'send', 'src': 'wallet', 'have': held, 'usd': _f(p.get('value_usd')),
                    'lines': [{'op': 'send', 'amt': _f(x.get('amount')), 'coin': x.get('coin'), 'to': a.get('to')} for x in items]}
        if k == 'sendmany':
            return {'kind': 'plan', 'op': 'send', 'src': 'wallet', 'have': None,
                    'lines': [{'op': 'send', 'amt': _f(x.get('amount')), 'coin': x.get('coin'), 'to': x.get('to')} for x in a.get('lines') or []]}
        if k == 'swap':
            return {'kind': 'plan', 'op': 'swap', 'src': 'wallet', 'have': held,
                    'lines': [{'op': 'swap', 'amt': _f(a.get('amount')), 'coin': a.get('from'), 'into': a.get('to')}]}
        if k == 'lend':
            dep = a.get('action') == 'deposit'
            amt = 'all' if a.get('amount') == 'all' else _f(a.get('amount'))
            return {'kind': 'plan', 'op': 'lend' if dep else 'withdraw', 'src': 'wallet' if dep else 'withdraw', 'market': a.get('protocol'),
                    'have': held if dep else None, 'lines': [{'op': 'lend' if dep else 'withdraw', 'amt': amt, 'coin': 'USDC', 'market': a.get('protocol')}]}
        return None
    t = w.get('type') if isinstance(w, dict) else None
    if t == 'chain' and isinstance(w.get('spec'), dict):
        sp = w['spec']
        s = sp.get('source') or {}
        steps = w.get('steps') or []
        est = _f((steps[0] or {}).get('q')) if steps and isinstance(steps[0], dict) else None
        sinks = []
        for k in sp.get('sinks') or []:
            am = k.get('amount') or {}
            sinks.append({'op': k.get('op'), 'to': k.get('to'), 'market': k.get('market'),
                          'units': _f(am.get('units')) if 'units' in am else None, 'frac': _f(am.get('frac')) if 'frac' in am else None,
                          'rest': bool(am.get('rest'))})
        swaps = [x.get('to') for x in sp.get('swaps') or [] if isinstance(x, dict)]
        qs = [_f(st.get('q')) for st in steps if isinstance(st, dict) and st.get('q') is not None]
        return {'kind': 'chain', 'src': s.get('op'), 'coin': s.get('coin'), 'amt': 'all' if s.get('amount') == 'all' else _f(s.get('amount')),
                'market': s.get('market'), 'more': bool(s.get('more')), 'plus': _f(s.get('plus')), 'est': est, 'swaps': swaps,
                'hand': swaps[-1] if swaps else s.get('coin'), 'sinks': sinks, 'qs': [q for q in qs if q is not None]}
    if t == 'perpdep' and re.search(r'not enough for this order|This order needs', str(out.get('text') or '')):
        return None                                           # (an order's top-up: its preset is what the order needs, never an amount said)
    if t in ('lend', 'withdraw', 'perpdep', 'perpwd', 'swaplend', 'swap'):
        coin = w.get('coin') or ('USDC' if t in ('lend', 'perpdep', 'perpwd') else w.get('from'))
        if t == 'swaplend':
            whole = _f(((w.get('sources') or {}).get(w.get('from')) or {}).get('bal'))
        elif t == 'swap':
            whole = _f((w.get('held') or {}).get(w.get('from')))
        else:
            whole = _f(w.get('balance'))
        op = {'lend': 'lend', 'withdraw': 'withdraw', 'perpdep': 'perps', 'perpwd': 'perps_out', 'swaplend': 'swaplend', 'swap': 'swap'}[t]
        return {'kind': 'slider', 'op': op, 'amt': _f(w.get('preset')) or 0.0, 'coin': coin, 'whole': whole, 'into': w.get('to'),
                'market': w.get('protocol'), 'name': w.get('name')}
    return None


def _held(p):
    """The wallet balance the plan itself was checked against ("Your wallet holds 150 USDC — enough ✓"), or None."""
    for s in (p.get('steps') or [])[:2]:
        m = re.match(r'Your wallet holds ([\d,]+(?:\.\d+)?) ', str(s or ''))
        if m:
            return _f(m.group(1).replace(',', ''))
    return None


def _amounts(c):
    """Every amount the card puts on screen, in its own coin: [(amount, coin)]."""
    if c['kind'] == 'plan':
        return [(x['amt'], x.get('coin')) for x in c['lines'] if isinstance(x['amt'], float)]
    if c['kind'] == 'slider':
        return [(c['amt'], c['coin'])] if c['amt'] else []
    out = [(c['amt'], c['coin'])] if isinstance(c['amt'], float) else []
    return out + [(k['units'], c['hand']) for k in c['sinks'] if k['units'] is not None]


def _sends(c):
    if c['kind'] == 'plan':
        return [x for x in c['lines'] if x['op'] == 'send']
    if c['kind'] == 'chain':
        return [k for k in c['sinks'] if k['op'] == 'send']
    return []


def _wallet(address):
    try:
        return all_balances(address) or {}
    except Exception:
        return {}


def _have_wallet(coin, address):
    b = _wallet(address)
    return _f(b.get(coin)) if coin in b else None


def _position(c, address):
    """What the chain's source holds: the wallet's coin, the market's lent coin, or the perps margin; None when unknown."""
    src, coin = c.get('src'), c.get('coin')
    if src == 'wallet':
        return _have_wallet(coin, address)
    if src == 'withdraw':
        if c.get('more'):
            return None
        try:
            if coin == 'USDC':
                return _f(((lend_positions(address) or {}).get(c.get('market')) or {}).get('usdc'))
            row = next((r for r in other_lent(address) or [] if r.get('id') == c.get('market') and r.get('coin') == coin), None)
            return _f(row.get('lent')) if row else None
        except Exception:
            return None
    if src == 'perps_out':
        try:
            return _f((perp_account(address) or {}).get('collateral'))
        except Exception:
            return None
    return None


def _whole_of(c, address):
    """(the whole the card could move, does it move all of it?) — the whole balance, position or slider, in the card's coin."""
    if c['kind'] == 'slider':
        w = c['whole']
        return w, bool(w and c['amt'] and _full(c['amt'], w, c['coin']))
    if c['kind'] == 'plan':
        x = c['lines'][0]
        if x['amt'] == 'all':
            return None, True
        w = c.get('have')
        if w is None and c['src'] == 'wallet':
            w = _have_wallet(x.get('coin'), address)
        return w, bool(w and isinstance(x['amt'], float) and _full(x['amt'], w, x.get('coin')))
    if c['amt'] == 'all':
        return c.get('est'), True
    w = _position(c, address)
    return w, bool(w and isinstance(c['amt'], float) and _full(c['amt'], w, c['coin']))


def _full(a, whole, coin):
    """a is the whole (SUI: a little is always kept back for gas)."""
    return a >= whole - (0.06 if coin == 'SUI' else max(whole * 1e-6, 1e-9))


# ── the words ──
_ACT = re.compile(r'(?i)\b(?:send|sent|transfer|pay|give|tip|wire|forward|move|swap|convert|exchange|trade|sell|buy|lend|deposit|supply|'
                  r'withdraw|take|pull|redeem|stake|put|get|fund|top\s{1,3}up|cash\s{1,3}out)\b')
_BACK = r'(?:back|bak|bakc|bck|bac)'
_KEEP_V = (r'(?:keep(?:s|ing)?(?:\s{1,3}' + _BACK + r'|\s{1,3}aside)?|leav(?:e|es|ing)|hold(?:s|ing)?(?:\s{1,3}' + _BACK + r'|\s{1,3}on\s{1,3}to|\s{1,3}onto)?|'
           r'hang(?:s|ing)?\s{1,3}on(?:\s{1,3}to|to)|sav(?:e|es|ing)|reserv(?:e|es|ing)|retain(?:s|ing)?|withh[oe]ld(?:s|ing)?|spar(?:e|es|ing)|park(?:s|ing)?|'
           r'hodl(?:s|ing)?|set(?:s|ting)?\s{1,3}aside|put(?:s|ting)?\s{1,3}aside|stash(?:es|ing)?|except(?:\s{1,3}for)?|excluding|minus|'
           r'(?<=but\s)(?:subtract(?:ing)?|deduct(?:ing)?|remov(?:e|ing)|tak(?:e|ing)\s{1,3}off)|'
           r'less(?!\s{1,3}than)(?!\s{1,3}(?:max|maximum|at\s{1,3}most|up\s{1,3}to|no\s{1,3}more)\b))')   # ("all … less max 5" is a cap: tests/test_readgaps R2-4)
_KEEP_MOD = (r'(?:\s{1,3}(?:me|myself|for\s{1,3}me|back|aside|only|just|around|about|roughly|approximately|approx\.?|like|at\s{1,3}most|at\s{1,3}max|'
             r'max(?:imum)?\.?|up\s{1,3}to|no\s{1,3}more\s{1,3}than|not\s{1,3}more\s{1,3}than|a\s{1,3}max(?:imum)?\s{1,3}of|at\s{1,3}least|min(?:imum)?|'
             r'a\s{1,3}min(?:imum)?\s{1,3}of|a\s{1,3}total\s{1,3}of)){0,3}')
_KEEP_A = re.compile(r'(?i)\b(?P<verb>' + _KEEP_V + r')' + _KEEP_MOD + r'\s{1,3}(?P<q>' + QTY + r')' + _UNIT + r'(?![\w.])')
_KEEP_B = re.compile(r'(?i)\bso\s{1,3}(?:that\s{1,3})?(?:i\s{1,3}(?:still\s{1,3})?(?:have|keep)\s{1,3})?(?P<q>' + QTY + r')' + _UNIT
                     + r'\s{1,3}(?:is\s{1,3}|are\s{1,3})?(?:left|remaining|remains?|stays?)\b')
_KEEP_C = re.compile(r'(?i)(?:^|[,;(]|\s(?:and|with|leaving))\s{0,3}(?P<q>' + QTY + r')' + _UNIT
                     + r'\s{1,3}(?:(?:should|must|has\s{1,3}to|needs?\s{1,3}to|will|to)\s{1,3})?(?:be\s{1,3})?(?:left(?:\s{1,3}over)?|leftover|remaining|remains?|'
                     r'stays?|kept|to\s{1,3}spare)\b')
_KEEP_E = re.compile(r'(?i)\b(?:all|everything|whole|entire|my\s{1,3}[a-z]{2,10})\b[^,;]{0,40}?\s(?:[–—−－]|-(?=\s))\s{0,3}(?P<q>' + QTY + r')' + _UNIT + r'\s{0,3}[.!]*\s*$')
_KEEP_D = re.compile(r'(?i)\b(?:set|put|keep|hold)(?:s|ting|ing)?\s{1,3}(?P<q>' + QTY + r')' + _UNIT + r'\s{1,3}(?:aside|back|apart)\b')
_THEIRS = re.compile(r"(?i)\b(?:he|she|they|him|her|them|his|their|he'?ll|she'?ll|they'?ll|he'?s|she'?s|they'?re|he'?d|she'?d|they'?d|"
                     r"you|u|ya|ur|your|youre|you'?ll|you'?re|you'?d|ull|we|we'?ll|us)\b|"
                     r"(?:\b[a-z]{2,15}|#{3,})\s{1,3}(?:can|could|wants?|needs?|will|may|should|gets?|has|have|is|was|must|might)\b|"
                     r"\bfor\s{1,3}(?:\b[a-z]{2,15}|#{3,})\s{1,3}to\b")
_MINE = re.compile(r"(?i)\b(?:i|me|myself)\s{1,3}(?:can|could|want|need|will|may|should|get|have|must|might|would|wanna|gotta)\b")


_KEEP_NEXT = re.compile(r'(?i)^(?:for|in|on|at|back|there|here|behind|aside|apart|please|pls|plz|thanks|thx|as|of|to|from|untouched|safe|extra|just|'
                        r'only|then|cash|liquid|free|spare|myself|ok|okay|if|when|because|bc|since|until|till|incase|minimum|min|maximum|max|with|instead)$')


_THERE = re.compile(r'(?i)\s{0,3}(?:[a-z]{2,8}\s{1,3})?(?:there|behind|in\s{1,3}(?:the\s{1,3})?(?:perps?|margin|aftermath|lending|pool|market|account)|'
                    r'on\s{1,3}(?:navi|suilend|the\s{1,3}market|perps?|aftermath)|where\s{1,3}it\s{1,3}is|untouched)\b')


def kept(m):
    """The part kept the words name: {'kind', 'v', 'coin', 'text', 'span'}, or None. m: the masked message."""
    for rx in (_KEEP_A, _KEEP_D, _KEEP_B, _KEEP_C, _KEEP_E):
        for x in rx.finditer(m):
            if rx in (_KEEP_A, _KEEP_D):
                cl = re.split(r'[,;:.!?(]|\bso\b|\band\b|\bbut\b', m[max(0, x.start() - 60):x.start()])[-1]
                if _THEIRS.search(cl.replace(_MINE.search(cl).group(0), ' ') if _MINE.search(cl) else cl):
                    continue                                  # "so he can keep 5", "bob can keep 20": the person paid keeps it
                if not _ACT.search(m[:x.start()] + ' ' + m[x.end():]):
                    continue                                  # "save 50 usdc on navi": the request itself, not a part kept
            q = qty(x.group('q'))
            if not q or q[1] <= 0:
                continue                                      # (none, or "leaving 0 in perps": nothing kept)
            if rx in (_KEEP_A, _KEEP_D) and re.match(r'(?i)\s{0,3}(?:[a-z]{2,8}\s{1,3})?for\s{1,3}(?:him|her|them|#{3,}|[a-z]{2,15}(?<!me)(?<!myself)(?<!gas)(?<!fees)(?<!fee)\b)', m[x.end('q'):]) \
                    and not re.match(r'(?i)\s{0,3}(?:[a-z]{2,8}\s{1,3})?for\s{1,3}(?:me|myself|gas|fees?|later|now|emergencies|safety|rent|bills?|the\s)', m[x.end('q'):]):
                continue                                      # ("keep 20 for him": kept for the person paid)
            u = _unit(x.group('unit'))
            if x.group('unit') and not u and (rx not in (_KEEP_A, _KEEP_D) or not _KEEP_NEXT.match(x.group('unit'))):
                continue                                      # "20 coffees left", "leaving 1 position open": no money
            if q[0] == 'units' and u == 'usd':
                q = ('usd', q[1])
            there = bool(_THERE.match(m, x.end('q')))
            return {'kind': q[0], 'v': q[1], 'coin': u if u not in (None, 'usd', 'fiat') else None, 'text': x.group(0).strip(' ,;('), 'span': x.span('q'),
                    'there': there}
    return None


_TAIL = re.compile(r'(?i)(?P<pre>\b[A-Za-z]{1,12})?\s{0,3}(?:[,;:(]|\s[-–—])\s{0,3}(?:(?:about|around|roughly|approx(?:imately|\.)?|only|just|like|exactly)\s{1,3})?'
                   r'(?P<q>' + QTY + r')(?:\s{1,3}of\s{1,3}(?:it|that|them|this|those))?' + _UNIT
                   + r'(?:\s{1,3}(?:please|pls|plz|thanks|thank\s{1,3}you|thx|ty))?\s{0,3}\)?\s{0,3}[.!]*\s*$')
_REF = re.compile(r'(?i)^(?:ref|reference|invoice|inv|order|id|no|number|acct|account|memo|note|ticket|bill|receipt|case|code|pin|room|table)$')


_TAIL2 = re.compile(r'(?i)(?P<pre>\b[A-Za-z]{1,12})?\s{0,3}[,;:(]\s{0,3}(?:(?:about|around|roughly|only|just|exactly)\s{1,3})?(?P<q>' + QTY + r')(?:\s{1,3}of\s{1,3}it)?'
                    + _UNIT + r'\s{0,3}(?:[,;)]|\s-\s|\s(?=please|thanks|and\s{1,3}thanks))\s{0,3}(?:for|it\'?s|it\s{1,3}is|max|maximum|thanks|thank|please|pls|and\s{1,3}thanks)\b[^,;]{0,60}$')


def tail_share(m):
    """A bare share or number after a comma, colon or dash at the very end ("…, a third", "(half)", "; 50"), or in a clause of its own before a last
    remark ("…, half, for the rent"): {'kind', 'v', 'text'}, or None."""
    x = _TAIL.search(m) or _TAIL2.search(m)
    if not x or (x.group('pre') and _REF.match(x.group('pre'))):
        return None
    q = qty(x.group('q'))
    u = x.group('unit')
    if not q or (u and not _unit(u)):
        return None                                           # ", 2 coffees": a count, no money
    if q[0] == 'units' and _unit(u) == 'usd':
        q = ('usd', q[1])
    return {'kind': q[0], 'v': q[1], 'text': m[x.start('q'):].strip(' .!)')}


# G2's narrow end forms (2026-12-08): the LAST segment, after a comma, colon, semicolon or " - ", then only punctuation and please / pls /
# thanks / thx. One pattern anchored to the end, read on the last 120 characters; every piece is bounded.
_END_SEP = r'(?P<pre>\b[A-Za-z]{1,12})?\s{0,3}(?P<sep>(?<!\d)[,;:]|\s[-–—](?=\s))\s{0,3}'
_END_TAIL = r'(?:\s{0,3},?\s{0,3}\b(?:please|pls|thanks|thx))?\s{0,3}[.!?]{0,3}\s*$'
_END_N = r'\$?\d{1,9}(?:\.\d{1,9})?'
_END = re.compile(r'(?i)' + _END_SEP + r'(?:(?P<fn>[1-9])\s?/\s?(?P<fd>10|[2-9])(?!\d|/|\.\d)|(?P<none>none|nothing)'
                  r'|(?:upto|up\s{1,3}to|max|at\s{1,3}most|no\s{1,3}more\s{1,3}than)\s{1,3}(?P<c1>' + _END_N + r')|(?P<c2>' + _END_N + r')\s{1,3}max'
                  r'|(?P<r>' + _END_N + r')\s{1,3}for\s{1,3}(?P<rw>[a-z]{1,15}(?:\s{1,3}[a-z]{1,15}){0,2}))' + _END_TAIL)
_PCT_END = re.compile(r'(?i)' + _END_SEP + r'(?P<n>\d{1,9}(?:\.\d{1,9})?)(?:\s?%|\s{1,3}percent)' + _END_TAIL)   # m7: "…, 25%"
# a remark that is a cost, a split per person, a count of time or blocks or an idiom ("0.5 for gas", "0.01 for the tx", "10 for each of us",
# "20 for two", "2 for confirmations", "100 for sure", "2 for the road", "7 for days"), not the amount
_NOT_FOR = re.compile(r'(?i)\b(?:gas|fees?|slippage|slip|network|tx|txs|txn|txns|transactions?|costs?|charges?|commissions?|swaps?|routing|bridge|'
                      r'bridging|impact|priority|confirmations?|blocks?|epochs?|hours?|hrs?|minutes?|mins?|seconds?|secs?|'
                      r'each|apiece|per|heads?|person|people|everyone|everybody|all|both|us|them|every|total|'
                      r'sure|real|luck|road|measure|yes|no|dozen|now|today|tonight|tomorrow|later|days?|weeks?|months?|years?|' + _W1 + r')\b')
# a gas, fee, slippage or price-impact cap or remark in the end's own clause ("…, gas - max 0.5"), as main's G6 skips it
_GAS_CLAUSE = re.compile(r'(?i)\b(?:gas|fees?|slippage|slip|impact)\b')
# an amount typed before the end: a digit, $, %, a number word or a share word
_HEAD_AMT = re.compile(r'(?i)[\d$%]|\b(?:' + _W1 + r'|hundred|thousand|half|halves|thirds?|quarters?|fourths?|fifths?|tenths?|percent)\b')


def _end_at(m, rx, near=None):
    """rx's match on the last 120 characters of m and where its last segment starts in m, or (None, None). Structural (2026-12-08, review
    round 4): the text right before the separator (, ; : or a space and a dash), after spaces only, is what near(m, s) accepts (s: where
    the separator starts in m): by default the person, masked; _g2_more also takes the chain's coin or protocol, _g2_swap only the swap's
    two coins (_near_chain, _words_at). Any other character or word there is not read: a label ("leftover - none", "fees, none"), a closing
    bracket ("gas (sui) - max 0.5", "memo (optional): none"), a quote, '.', '!', '*', an emoji, "now", "please". Never with gas / fee /
    slippage / impact in its clause, never when an amount is typed before it."""
    w = m[-120:]
    x = rx.search(w)
    if not x or (x.group('pre') and _REF.match(x.group('pre'))):
        return None, None
    head = len(m) - len(w) + x.start('sep')
    if m[head] not in ' ,;:' or not (near or _person_at)(m, head):
        return None, None                                     # (2026-12-08 review round 4: only right after the person, the coin or the protocol)
    if _GAS_CLAUSE.search(re.split(r'[,;]', m[:head])[-1] + ' ' + m[head:]):
        return None, None                                     # ("…, gas - max 0.5", "…, gas (limit): max 0.5": a cap on the fee, as main's G6)
    if _HEAD_AMT.search(m[:head]):
        return None, None                                     # (an amount typed before the end: live's / main's G2 reads that)
    return x, head


# The clause right before the separator: from the last , ; : bracket, quote, sentence mark, line break or " - " before it
_CLAUSE_CUT = re.compile(r'[,;:()\[\]{}"\'.!?*\n]|\s[-–—]\s')
_SEND_V = re.compile(r'(?i)\b(?:send|transfer|pay)\b')
_SWAP_V = re.compile(r'(?i)\b(?:swap|convert|exchange|sell|buy|change)\b')


def _clause(m, s):
    return _CLAUSE_CUT.split(m[max(0, s - 200):s])[-1]


def _person_at(m, s, c=None):
    """m[:s] ends with the person, masked (spaces only after it), in a clause that sends ("… and send it to bob.sui, 1/3"; not "…, memo for
    bob.sui: none"). With the card: the one person the message names (every masked name the same as typed) and the one the card sends to
    (an address typed: that address). m: the masked message; s: where the separator starts."""
    t = m[max(0, s - 200):s].rstrip(' ')
    if not t.endswith('###') or not _SEND_V.search(_clause(m, s)):
        return False
    if c is None:
        return True                                           # (the readers' unit cases: no card)
    tos = {str(k.get('to') or '') for k in _sends(c)}
    if len(tos) != 1 or '' in tos:
        return False
    typed = c.get('_typed') or m
    names = [_orig(typed, m, x.start(), x.end()) for x in re.finditer(r'#{3,}', m)]
    if not names or None in names or len({n.lower() for n in names}) != 1:
        return False
    return not re.fullmatch(r'0x[0-9a-fA-F]{64}', names[0]) or names[0].lower() == tos.pop().lower()


# the only words a chain's coin or protocol may follow, after the person (or the send verb when no person follows it), besides the chain's
# own coin and protocol words: "send it to bob.sui from navi", "send bob.sui my usdc", "… to bob.sui via navi" (structural narrowing
# round 2, 2026-12-08: any other word there is a label: "… bob.sui remaining usdc: none", "… bob.sui and tip in usdc: none")
_GLUE = frozenset(('it', 'my', 'all', 'the', 'of', 'in', 'as', 'from', 'via', 'on', 'using', 'out', 'everything'))


def _words_at(forms, verb, glue=False):
    """A near() for _end_at: one of forms (patterns) ends m[:s] (spaces only after it) as a word of its own, in a clause with verb ("send
    bob.sui my usdc, 1/3", "… to bob.sui from navi, 1/3", "swap my usdc to sui, 25%"); never a coin or protocol word in a clause of its
    own ("…, usdc: none", "…, leftover usdc - none", "…, leave on navi - nothing": a label). glue (the chain's): every word between the last
    person (masked) after the clause's first verb (no person after it: the last verb) and the form is one of forms or _GLUE ("… bob.sui
    remaining usdc: none", "… bob.sui and leftover usdc - none", "… bob.sui kept in usdc: nothing", "… bob.sui pay in usdc: none" are not
    read)."""
    rx = re.compile(r'(?i)(?:^|(?<=\s))(?:%s)\Z' % '|'.join(forms)) if forms else None
    fx = re.compile(r'(?i)(?<!\S)(?:%s)(?!\S)' % '|'.join(forms)) if forms else None

    def near(m, s):
        cl = _clause(m, s)
        if not (rx and verb.search(cl) and rx.search(m[max(0, s - 60):s].rstrip(' '))):
            return False
        if not glue:
            return True
        v = list(verb.finditer(cl))
        ps = [x.end() for x in re.finditer(r'#{3,}', cl) if x.start() > v[0].start()]
        a = ps[-1] if ps else v[-1].end()                     # (the last person after the verb; none: the last verb. A verb after it is a word)
        return all(w.lower() in _GLUE for w in fx.sub(' ', cl[a:]).split())   # (only the closed list and the chain's own words)
    return near


def _near_chain(c, card=True):
    """The chain's near(): the person the card sends to (card=False: the person, masked, for the message as typed), or the chain's coin (the
    source's, a swap's) or protocol (the market it withdraws from: its names in lending.MARKET_ALIASES, but not a bare "main", and the
    protocol's first word: "navi" of navi-prime), with only _GLUE words or its own between it and the person or the send verb before it
    ("… bob.sui from navi, 1/3"; not "… bob.sui remaining usdc: none": _words_at's glue)."""
    forms = [re.escape(str(x)) for x in [c.get('coin')] + list(c.get('swaps') or []) if x]
    mk = c.get('market') if c.get('src') == 'withdraw' else None
    if mk:
        forms += [p for k, p in MARKET_ALIASES if k == mk and p != 'main'] + [re.escape(str(mk).split('-')[0])]
    words = _words_at(forms, _SEND_V, glue=True)
    return lambda m, s: _person_at(m, s, c if card else None) or words(m, s)


def _typed_end(c, read):
    """read (a reader of a masked message's end) on the message as typed (look's typed, before the chat's tidier), or None when it is not
    known. The tidier drops a final "for me" ("…, none for me" keeps none: the card that moves all is right), "please", "cheers", an emoji
    or a word before the separator ("… bob.sui 🙂, none", "… bob.sui pls, 1/3") and spells "20$", "25 pct", "10 bucks", "33,3%" its own
    way, so G2's end readers fire only when the typed message reads the same (review round 4)."""
    raw = c.get('_raw')
    return read(_mask(raw[-240:])) if raw is not None else None   # (the end only: a name cut at the start of the slice is never read)


def tail_more(m, near=None):
    """G2's narrow end forms (shape 1): {'kind': 'frac' | 'none' | 'units' | 'usd', 'v', 'cap': a cap?, 'head'} for a fraction a/b (b 2..10,
    a < b), none / nothing, a cap ("upto 10", "up to 10", "max 10", "10 max", "at most 10", "no more than 10"; N digits or $N) or a number
    with a remark of one to three words ("20 for rent"), at the very end with no amount typed before it, right after what near accepts
    (_end_at; default the person); or None. m: the masked message."""
    x, head = _end_at(m, _END, near)
    if not x:
        return None
    if x.group('fn'):
        n, d = int(x.group('fn')), int(x.group('fd'))
        return {'kind': 'frac', 'v': n / float(d), 'cap': False, 'head': head} if n < d else None
    if x.group('none'):
        return {'kind': 'none', 'v': 0.0, 'cap': False, 'head': head}
    q = qty(x.group('c1') or x.group('c2') or x.group('r'))
    if not q or q[0] not in ('units', 'usd') or (x.group('r') and (q[1] <= 0 or _NOT_FOR.search(x.group('rw')))):
        return None
    return {'kind': q[0], 'v': q[1], 'cap': not x.group('r'), 'head': head}


# steps the words say, by kind: a withdrawal, a swap, a send, a lend, a perps deposit, a stake
_STEP = {
    'withdraw': re.compile(r'(?i)\b(?:withdraw\w*|redeem\w*|unlend\w*|take\s{1,3}(?:\S+\s{1,3}){0,4}?out|pull\s{1,3}(?:\S+\s{1,3}){0,4}?out|'
                           r'get\s{1,3}(?:\S+\s{1,3}){0,4}?out|take\s{1,3}(?:\S+\s{1,3}){0,4}?(?:from|off)\b|cash\s{1,3}out)\b'),
    'swap': re.compile(r'(?i)\b(?:swap\w*|swp|swpa|sawp|swao|convert\w*|exchang\w*|trade\w*|sell\w*|buy\w*|turn\s{1,3}(?:\S+\s{1,3}){0,4}?into|'
                       r'change\s{1,3}(?:\S+\s{1,3}){0,4}?(?:in)?to)\b'),
    'send': re.compile(r'(?i)\b(?:send\w*|snd|sned|sedn|sen|transfer\w*|trasnfer|tranfer|pay\w*|giv\w*|tip\w*|wire\w*|forward\w*)\b|'
                       r'\bmov\w*\s{1,3}(?:\S+\s{1,3}){0,5}?to\s{1,3}#'),
    'lend': re.compile(r'(?i)\b(?:lend\w*|lnd|ledn|lned|suppl\w*|put\s{1,3}(?:\S+\s{1,3}){0,4}?(?:on|in|into)\s{1,3}(?:navi|suilend|lending)|earn\w*|'
                       r'deposit\w*(?!\s{1,3}(?:\S+\s{1,3}){0,4}?(?:perps?|margin|futures|aftermath)))\b'),
    'perps': re.compile(r'(?i)\b(?:deposit\w*|fund\w*|top\s{1,3}up|add\w*|put\w*|move\w*|send\w*|transfer\w*)\s{1,3}(?:\S+\s{1,3}){0,5}?(?:perps?|margin|futures)\b'),
    'stake': re.compile(r'(?i)\bstak\w*\b'),
}


def steps(m):
    """The kinds of step the words name (a set)."""
    s = {k for k, rx in _STEP.items() if rx.search(m)}
    if 'perps' in s and not re.search(r'(?i)\b(?:deposit\w*|fund\w*|top\s{1,3}up|add\w*)\b', m) and 'send' in s:
        s.discard('perps')                                    # ("send … from perps to bob.sui": money out of perps, a send)
    if 'perps' in s and re.search(r'(?i)\b(?:from|out\s{1,3}of)\s{1,3}(?:my\s{1,3})?(?:perps?|margin)', m) and not re.search(r'(?i)\b(?:in)?to\s{1,3}(?:my\s{1,3})?(?:perps?|margin)', m):
        s.discard('perps')
        s.add('withdraw')
    if 'lend' in s and 'perps' in s and not re.search(r'(?i)\b(?:lend\w*|suppl\w*|earn\w*|navi|suilend)\b', m):
        s.discard('lend')                                     # ("deposit 10 usdc into perps": one step)
    return s


def _different(ws, c):
    """Two or more different steps the words name: a swap and anything else, or two of send / lend / perps / stake. One coin withdrawn and
    moved on (withdraw + one of send / lend / perps) is one coin through the whole chain, not this; nor is one step the card spells out in
    several ("swap the navi usdc to sui": withdraw, swap, lend back — one step said)."""
    sinks = ws & {'send', 'lend', 'perps', 'stake'}
    return ('swap' in ws and len(ws) >= 2) or len(sinks) >= 2


# ── G1 keep ──
def g1(m, c, address):
    k = kept(m)
    if not k:
        return None
    coin = c['coin'] if c['kind'] != 'plan' else c['lines'][0].get('coin')
    hand = c.get('hand') or coin
    lines = [x.get('coin') for x in c['lines']] if c['kind'] == 'plan' else []
    if k['coin'] and k['coin'] not in [coin, hand] + lines:
        return None                                           # "… but keep 0.1 sui for gas" on a USDC card: another coin
    whole, full = _whole_of(c, address)
    nu = _kept_units(k, whole, coin)
    once = k['kind'] != 'units' or _typed_once(m, k['v']) <= 1
    near = lambda a, b: _near(a, b, 0.01 if k['kind'] == 'frac' else 1e-6)   # (a share of SUI is taken of what is spendable)
    if c['kind'] == 'chain':
        keeps = [x for x in c['sinks'] if x['op'] == 'keep']
        moves = [x for x in c['sinks'] if x['op'] != 'keep']
        a = c['amt'] if isinstance(c['amt'], float) else None
        twice = bool(whole and nu is not None and _near(whole, 2 * nu, 1e-3))   # (half kept = half moved: both readings build this card)
        if nu is not None and once and not twice and (any(x['units'] is not None and near(x['units'], nu) for x in moves) or (a is not None and near(a, nu))):
            return _ask_g1(c, m, whole)                       # the part kept is what it moves
        if any((x['units'] is not None and nu is not None and near(x['units'], nu)) or (x['frac'] is not None and k['kind'] == 'frac'
               and _near(x['frac'], k['v'], 0.01)) for x in keeps):
            return None                                       # the part kept is on the card
        if keeps and moves and any(x['units'] is not None or x['frac'] is not None for x in moves):
            return None                                       # a part moved and the rest kept ("send 250 … and keep 50")
        if a is not None and whole and nu is not None and not full and _consistent(a, whole, nu, coin):
            return None                                       # the part kept left where it is ("withdraw all but 50 …", "swap the navi usdc, keep half")
        if not (c['amt'] == 'all' or full):                   # a typed amount, all of it moved on
            if keeps or not moves or any(x['units'] is not None or x['frac'] is not None for x in moves) or c['src'] == 'wallet' or k.get('there'):
                return None                                   # the rest stays where it is (the wallet, or "keep 10 there")
            return _ask_g1(c, m, whole)                       # "withdraw 100 … and send it …, keeping at most 20": the part kept dropped
        return _ask_g1(c, m, whole)                           # all of it moved on, the part kept dropped
    if c['kind'] == 'plan':
        for x in c['lines']:
            if k['coin'] and x.get('coin') != k['coin']:
                continue
            a = x['amt']
            if a == 'all':
                return _ask_g1(c, m, whole)
            if not isinstance(a, float):
                continue
            w = whole if x is c['lines'][0] else None
            if nu is not None and once and near(a, nu) and not (w and _near(w, 2 * nu, 1e-3)):
                return _ask_g1(c, m, whole)                   # the kept number is what it sends ("hold 5 sui" sent 5 SUI)
            if w and nu is not None and _consistent(a, w, nu, x.get('coin')):
                continue                                      # 1A: all but the part kept
            if (w and _full(a, w, x.get('coin'))) or (nu is not None and once and near(a, nu)):
                return _ask_g1(c, m, whole)
        return None
    a = c['amt']
    if not a:
        return None                                           # a slider at 0: nothing moves until they pick
    if whole and nu is not None and _consistent(a, whole, nu, coin):
        return None
    twice = bool(whole and nu is not None and _near(whole, 2 * nu, 1e-3))
    if (whole and _full(a, whole, coin)) or (nu is not None and once and not twice and near(a, nu)):
        return _ask_g1(c, m, whole)
    return None


def _kept_units(k, whole, coin):
    if k['kind'] == 'units':
        return k['v']
    if k['kind'] == 'frac':
        return whole * k['v'] if whole else None
    return k['v'] if coin in _DOLLAR else None


def _consistent(a, whole, nu, coin):
    """a = whole − the part kept (SUI: the gas kept back may come off too, and a share of it is a share of what is spendable)."""
    want = whole - nu
    if coin == 'SUI':                                          # (the gas kept back: the whole may be the balance or what is spendable)
        return want - 0.06 - max(nu * 0.01, 1e-9) <= a <= want + 0.06 + max(nu * 0.01, 1e-9)
    return _near(a, want, 1e-4)


# ── G2 a share at the end, after a withdrawal / swap / lend before a send ──
def g2(m, c, address):
    for f in (_g2_more, _g2_swap):                            # (2026-12-08: the two narrow shapes; an error in one is that one skipped)
        try:
            q = f(m, c, address)
        except Exception as exc:
            print('kivy safeguard: a G2 end reader skipped (%s)' % type(exc).__name__, flush=True)
            q = None
        if q is not None:
            return q
    t = tail_share(m)
    if not t:
        return None
    ws = steps(m)
    before = bool(ws & {'withdraw', 'swap', 'lend'}) and 'send' in ws
    if c['kind'] == 'chain':
        before = before or (bool(_sends(c)) and (c['src'] in ('withdraw', 'perps_out') or bool(c['swaps']) or any(k['op'] == 'lend' for k in c['sinks'])))
    if not before:
        return None
    whole, full = _whole_of(c, address)
    if c['kind'] == 'chain':
        if any(k['op'] == 'keep' or k['units'] is not None or k['frac'] is not None for k in c['sinks']):
            return None                                       # a part of it is said on the card
        if not (c['amt'] == 'all' or full):                   # all of what it takes goes on: the part said at the end is that amount, or dropped
            if not (isinstance(c['amt'], float) and ((t['kind'] in ('units', 'usd') and not _near(c['amt'], t['v'])) or (t['kind'] == 'frac' and t['v'] < 1))):
                return None
    elif not full:
        return None
    return _ask_g1(c, m, whole, share=t)


def _g2_more(m, c, address):
    """Shape (1): a chain that withdraws or swaps and then only sends, ALL of one source (no second market, no wallet plus), with tail_more's
    end. A fraction or none is asked; a cap or "N for …" only with no swap and not two different steps (one coin: the number is in it), and
    only when the whole is known and over the cap, or is not N ("…, 300 for rent" of 300 stays live's)."""
    if c['kind'] != 'chain' or not c['sinks'] or any(k['op'] != 'send' or k['units'] is not None or k['frac'] is not None for k in c['sinks']):
        return None
    if not (c['src'] in ('withdraw', 'perps_out') or c['swaps']) or c['more'] or c['plus']:
        return None
    t = tail_more(m, _near_chain(c))
    u = t and _typed_end(c, lambda mt: tail_more(mt, _near_chain(c, card=False)))
    if not u or (u['kind'], u['v'], u['cap']) != (t['kind'], t['v'], t['cap']):
        return None                                           # (no end, or the message as typed does not end the same way: _typed_end)
    whole, full = _whole_of(c, address)
    if not (c['amt'] == 'all' or full):
        return None
    if t['kind'] in ('frac', 'none'):
        return _ask_g1(c, m, whole, share=t)
    if c['swaps'] or _different(steps(m), c) or (t['kind'] == 'usd' and c['coin'] not in _DOLLAR):
        return None                                           # (after a swap, or dollars of a coin that is not one: the number's coin is open)
    w = whole if whole is not None else _position(c, address)   # (a perps 'all' has no estimate: its margin)
    if not w:
        return None
    if t['cap']:
        return _ask_g1(c, m, whole, share=t) if w > t['v'] * (1 + 1e-6) else None
    return None if abs(w - t['v']) <= (0.06 if c['coin'] == 'SUI' else max(w * 1e-4, 1e-9)) else _ask_g1(c, m, whole, share=t)


def _g2_swap(m, c, address):
    """Shape (2), m7: a single swap whose amount is N, the end "N%" with no amount typed before it (the % dropped: "swap my usdc to sui,
    25%" swapped 25 of 150). Not when the amount is the whole, or already N% of it (1%: SUI keeps some back for gas)."""
    if c['kind'] != 'plan' or c['op'] != 'swap' or len(c['lines']) != 1 or not steps(m) <= {'swap'}:
        return None
    ln = c['lines'][0]
    near = _words_at([re.escape(str(k)) for k in (ln.get('coin'), ln.get('into')) if k], _SWAP_V)
    x, _ = _end_at(m, _PCT_END, near)
    y = x and _typed_end(c, lambda mt: _end_at(mt, _PCT_END, near)[0])
    if not y or float(y.group('n')) != float(x.group('n')):
        return None
    n, a = float(x.group('n')), ln['amt']
    if not (0 < n <= 100) or not isinstance(a, float) or not _near(a, n):
        return None
    whole, full = _whole_of(c, address)
    if not whole or full or _near(a, whole * n / 100.0, 0.01):
        return None
    return _ask_g1(c, m, whole, share={'kind': 'frac', 'v': n / 100.0})


# ── G3 two versions ──
_FIX = (r'(?:(?:or|oh|ah|er|um|uh|ugh)\s{1,3})?(?:rather|rahter|rathr|actually|actualy|acutally|acually|actully|i\s{1,3}mean|i\s{1,3}meant|meant|'
        r'no\s{1,3}wait|wait|sorry|soz|oops|whoops|my\s{1,3}bad|instead|insted|instaed|nvm|never\s{0,3}mind|change\s{1,3}of\s{1,3}plans?|scratch\s{1,3}that|'
        r'make\s{1,3}(?:it|that)|correction|update|edit|typo|ugh|i\s{1,3}misspoke|misspoke|(?:on\s{1,3})?second\s{1,3}thoughts?|better|no\s{1,3}no|nope|no)')
_FIX_RE = re.compile(r'(?i)(?:^|(?<=[\s,;.!:(\-–—]))(?P<fix>' + _FIX + r')\b\s{0,3}[,:.!;-]*\s{0,3}|(?P<arrow>->|=>|→)\s{0,3}')
_VERB1 = re.compile(r'(?i)^\s{0,3}(send|transfer|pay|give|lend|swap|withdraw|deposit|supply|tip|wire|move)\b')
_FIX_END = re.compile(r'(?i)[\s,;:.!-]+(?P<fix>instead|actually|rather|i\s{1,3}mean|then)\s{0,3}[.!]*\s*$')
_ADD = re.compile(r'(?i)\b(?:too|as\s{1,3}well|also|plus|additionally|in\s{1,3}addition|and\s{1,3}then|another)\b')
_WAIT = re.compile(r'(?i)\bwait\s{1,3}(?:for\s{1,3})?(?:\d|a\b|an\b|one\b|two\b|few\b|some\b|until\b|till\b|til\b|for\b|till?\b|a\s{1,3}bit)')
_REF_NO = re.compile(r'(?i)\b(?:room|invoice|inv|order|ticket|ref|reference|account|acct|id|bill|receipt|case|table|seat|flat|apt|apartment|unit|'
                     r'house|item|lot|batch|tx|with|number|serial|po)\s{1,3}$')
_NOT_FIX_NO = re.compile(r'(?i)^no\s{1,3}(?:more|less|fewer|later|than|fee|fees|gas|need|rush|problem|worries)\b')
_AMT_RE = re.compile(r'(?i)(?<![\w.#])(?<!the\s)(?<!this\s)(?<!that\s)(?<!each\s)(?<!which\s)(?<!other\s)(?:' + QTY + r')(?![\w.])|\ball\b|\beverything\b')
_MKT = {'navi': 'navi', 'suilend': 'suilend', 'perps': 'perps_out', 'perp': 'perps_out', 'wallet': 'wallet', 'aftermath': 'perps_out',
        'margin': 'perps_out'}


_FIX_READ = 12      # correction words read at most, counted back from the end (versions: the work stays linear in the message's length)


def versions(m):
    """(first version's span, last version's span) of a correction with two versions, or None. m: the masked message.
    The last correction word that splits the message into two versions wins. Read from the end, and at most _FIX_READ of the words
    that pass the quick checks: a message with more of them than that ("send 5 usdc to bob.sui no no no …") is not split, so G3 leaves
    live's answer. Before (gate review, 2026-12-02) every word re-scanned the whole message: 3 s at 2,000 characters of "no no …"."""
    x = _FIX_END.search(m)
    if x and not _ADD.search(m[max(0, x.start() - 40):x.start()]):
        head = m[:x.start()]
        cut = max(head.rfind(','), head.rfind(';'), head.rfind('.'), head.rfind(' - '))
        if cut > 0 and _AMT_RE.search(m[cut + 1:x.start()]) and (_AMT_RE.search(m[:cut]) or '#' in m[:cut]):
            return (0, cut), (cut + 1, len(m))                # "…, 20 instead": the last clause is the second version
    found = list(_FIX_RE.finditer(m))
    starts = []                                               # "…, oops, i mean send 2": the markers said together are one (start of the first)
    for i, x in enumerate(found):
        starts.append(starts[-1] if i and re.fullmatch(r'[\s,;.!:\-]*', m[found[i - 1].end():x.start()]) else x.start())
    v1w = _VERB1.match(m)
    read = 0
    for i in range(len(found) - 1, -1, -1):
        x = found[i]
        if x.group('arrow'):
            v2w = _VERB1.match(m[x.end():])
            if not (v1w and v2w and v1w.group(1).lower() == v2w.group(1).lower()):
                continue                                      # ("swap 1 sui → usdc", "usdc -> sui -> perps": a flow, not a correction)
        fix = (x.group('fix') or x.group('arrow')).lower()
        if fix == 'better' and not re.match(r'(?i)\s{0,3}(?:send|lend|swap|make|deposit|withdraw|transfer|pay|give|move)\b', m[x.end('fix'):]):
            continue                                          # ("… on the better one", "a better rate")
        if fix == 'wait' and _WAIT.match(m, x.start()):
            continue                                          # "… but wait 5 minutes": a wait, not a correction
        if fix in ('no', 'nope') and (_NOT_FIX_NO.match(m, x.start()) or _REF_NO.search(m[max(0, x.start() - 40):x.start()]) or not re.match(
                r'\s{0,3}[,.!]?\s{0,3}(?:\$|\d|send|transfer|pay|give|lend|swap|withdraw|deposit|make|to\s|it\b)', m[x.end('fix'):], re.I)):
            continue                                          # "no more than 10", "no fee", "room no 3": no correction
        if fix == 'instead' and re.match(r'\s{1,3}of\b', m[x.end('fix'):], re.I):
            continue
        if read >= _FIX_READ:
            return None
        read += 1
        start = starts[i]
        v1, v2 = m[:start], m[x.end():]
        if not v1.strip(' ,;.!-') or not v2.strip(' ,;.!-'):
            continue
        if _ADD.search(v2) or _ADD.search(m[max(0, start - 16):start]) or re.search(r'(?i)\band\s{0,3}$', m[max(0, start - 10):start]):
            continue                                          # "… wait, send 5 to alice.sui too", "… and then actually …": a second step
        if not ('#' in v1 or _AMT_RE.search(v1)):
            continue
        if not ('#' in v2 or _AMT_RE.search(v2)):
            words = [w for w in re.findall(r'[A-Za-z]+', v2) if w.lower() not in ('i', 'mean', 'meant', 'in', 'make', 'it', 'that', 'send', 'please')]
            if not (len(words) <= 2 and _coin_in(v2)):
                continue                                      # ("…, i'd rather keep my sui": a remark, not a version)
        return (0, start), (x.end(), len(m))
    return None


def _coin_in(t):
    for w in re.findall(r'[A-Za-z][A-Za-z0-9]{1,9}', t):
        if w.lower() in ('to', 'it', 'on', 'from', 'send', 'lend', 'swap', 'the', 'my', 'all', 'and', 'of', 'in', 'for', 'max', 'me', 'i', 'mean'):
            continue
        if _unit(w) not in (None, 'usd'):
            return _unit(w)
    return None


def g3(m, c, typed, address, history):
    v = versions(m)
    if not v:
        return None
    (s1, e1), (s2, e2) = v
    v1, v2 = m[s1:e1], m[s2:e2]
    a1, a2 = _first_amt(v1), _first_amt(v2)
    coin = _coin_in(v2) or _coin_in(v1)
    r1, r2 = _rcpts(typed, m, s1, e1), _rcpts(typed, m, s2, e2)
    want = a2 if a2 is not None else a1
    last = {'amt': want, 'coin': coin, 'who': r2[-1] if r2 else (r1[-1] if r1 else None), 'moved': bool(r2 and r1 and r2[-1] != r1[-1]),
            'src': _source(v2) or _source(v1), 'dest': _dest(v2) or _dest(v1), 'coin2': _coin_in(v2),
            'first_usd': bool(a1 and a1[0] == 'usd' or re.search(r'(?i)\b(?:dollars?|usd|bucks)\b|\$', v1)),
            'kept': bool(kept(v1)) and bool(re.fullmatch(r'(?i)\s{0,3}(?:' + QTY + r')\s{0,3}[.!]*\s*', v2))}
    if _one_version(c, last, m, address, history):
        return None
    return _ask_g3()


def _first_amt(t):
    x = _AMT_RE.search(t)
    if not x:
        return None
    w = x.group(0).lower()
    if w in ('all', 'everything'):
        return ('all', None)
    return qty(w)


def _source(t):
    x = re.search(r'(?i)\b(?:from|out\s{1,3}of|off)\s{1,3}(?:my\s{1,3})?(navi|suilend|perps?|aftermath|margin|wallet)\b', t)
    return _MKT.get(x.group(1).lower()) if x else None


def _dest(t):
    x = re.search(r'(?i)\b(?:on|in|into|to|at)\s{1,3}(?:my\s{1,3})?(navi|suilend|perps?|aftermath|margin)\b', t)
    return _MKT.get(x.group(1).lower()) if x else None


def _rcpts(typed, m, a, b):
    """The recipients typed between a and b of the masked message, as typed (lower case)."""
    return [n.lower() for n in (_orig(typed, m, a + x.start(), a + x.end()) for x in re.finditer(r'#{3,}', m[a:b])) if n]


def _orig(typed, m, s, e):
    t = str(typed or '')
    if len(t) == len(m):
        return t[s:e]
    found = AM.RCPT_ALL_RE.findall(t)
    k = len(re.findall(r'#{3,}', m[:s]))
    return found[k] if k < len(found) else None


def _one_version(c, last, m, address, history):
    """The card is exactly the last version: one movement, its amount, coin, person, source and place."""
    want = last['amt']
    if want is None:
        return False
    market = None
    usd = None
    if c['kind'] == 'plan':
        if len(c['lines']) != 1:
            return False
        x = c['lines'][0]
        amt, ccoin, to, csrc, market = x['amt'], x.get('coin'), x.get('to'), c['src'], x.get('market')
        usd = c.get('usd')
    elif c['kind'] == 'slider':
        amt, ccoin, to, market = c['amt'] or None, c['coin'], None, c.get('market')
        csrc = {'withdraw': 'withdraw', 'perps_out': 'perps_out'}.get(c['op'], 'wallet')
    else:
        moves = [k for k in c['sinks'] if k['op'] != 'keep']
        if len(moves) > 1 or c['more'] or (not moves and not c['swaps']):
            return False
        k = moves[0] if moves else {'units': None, 'op': 'keep'}
        if k['units'] is not None:
            amt, ccoin = k['units'], c['hand']                # the step's own amount, in the coin it moves
        else:
            amt, ccoin = c['amt'], c['coin']                  # all it takes moves on: the amount taken, in its coin ("swap 10 usdc …, actually 15")
        to, csrc = k.get('to'), c['src']
        market = k.get('market') if k['op'] == 'lend' else None
    kind, val = want
    if kind == 'all':
        if amt != 'all' and not _whole_of(c, address)[1]:
            return False
    elif kind == 'units':
        if last['kept'] and isinstance(amt, float):           # "… but keep 20, sorry 30": the number kept changed — all but the last one
            whole = _whole_of(c, address)[0]
            if whole and _consistent(amt, whole, val, ccoin):
                return True
        if not isinstance(amt, float) or not (_near(amt, val) or (last['first_usd'] and not last['coin2'] and usd is not None and _near(usd, val, 0.01))):
            return False
    elif kind == 'usd':
        if not isinstance(amt, float) or not ((ccoin in _DOLLAR and _near(amt, val)) or (usd is not None and _near(usd, val, 0.01))):
            return False
    elif kind == 'frac':
        whole = _whole_of(c, address)[0]
        if not (isinstance(amt, float) and whole and _near(amt, whole * val, 0.01)):
            return False                                      # ("send 10% of my usdc …, actually 15%" built 15%: that version)
    else:
        return False
    if last['coin'] and ccoin and last['coin'] != ccoin:
        return False
    src = last['src']
    if src == 'perps_out' and csrc != 'perps_out':
        return False
    if src in ('navi', 'suilend') and not (csrc == 'withdraw' and str(c.get('market') or market or '').startswith(src)):
        return False
    if src == 'wallet' and csrc != 'wallet':
        return False
    dest = last['dest']
    if dest in ('navi', 'suilend') and to is None and not str(market or '').startswith(dest):
        return False
    if last['moved']:                                         # the person changed: the card must pay the last one
        if not to:
            return False
        got = _resolve(m, history, last['who'])
        if not got or str(got).lower() != str(to).lower():
            return False
    return True


# ── G4 a gas / fee / slippage cap ──
_GASW = r'(?:gas(?:\s{1,3}fees?)?|network\s{1,3}fees?|tx\s{1,3}fees?|transaction\s{1,3}fees?|fees?|slippage|slip)'
_CAPW = (r'(?:max(?:imum)?\.?|up\s{1,3}to|at\s{1,3}most|no\s{1,3}more\s{1,3}than|not\s{1,3}more\s{1,3}than|limit(?:ed)?(?:\s{1,3}(?:to|of|at))?|'
         r'budget(?:\s{1,3}of)?|cap(?:ped)?(?:\s{1,3}(?:at|of|to))?|(?:should\s{1,3}be\s{1,3}|must\s{1,3}be\s{1,3})?(?:under|below|less\s{1,3}than)|'
         r'a\s{1,3}max(?:imum)?\s{1,3}of|within|<=|<|≤)')
_SLIPW = r'(?:slippage|slip)'
_G4 = [re.compile(r'(?i)\b' + p) for p in (
    _CAPW + r'\s{1,3}(?:the\s{1,3}|a\s{1,3}|my\s{1,3})?' + _GASW + r'\s{0,3}:?\s{0,3}(?:of\s{1,3}|at\s{1,3}|=\s{0,3})?(?P<q>' + QTY + r')',   # max gas 0.5
    _GASW + r'\s{0,3}:?\s{0,3}(?:(?:of|is|at)\s{1,3})?' + _CAPW + r'\s{0,3}:?\s{0,3}(?:of\s{1,3})?(?P<q>' + QTY + r')',                   # gas: max 0.5
    _SLIPW + r'\s{0,3}:?\s{0,3}(?:(?:of|is|at)\s{1,3}|=\s{0,3})?(?P<q>\d+(?:\.\d+)?\s?%)',                                               # slippage 1%
    _CAPW + r'\s{1,3}(?P<q>' + QTY + r')(?:\s{0,3}[A-Za-z]{2,10})?\s{1,3}(?:(?:in|of|for|on|as)\s{1,3})?(?:the\s{1,3})?' + _GASW + r'\b',  # max 0.5 sui for gas
    r'(?P<q>' + QTY + r')(?:\s{0,3}[A-Za-z]{2,10})?\s{1,3}(?:max(?:imum)?|tops)\s{1,3}(?:(?:for|in|on)\s{1,3})?' + _GASW + r'\b',                    # 0.5 (sui) max (for) gas
    _GASW + r'\s{0,3}:\s{0,3}(?P<q>' + QTY + r')(?:\s{0,3}[A-Za-z]{2,10})?\s{1,3}(?:max(?:imum)?|tops)\b',                                              # gas: 0.5 max
    r'(?P<q>\d+(?:\.\d+)?\s?%)\s{1,3}(?:max(?:imum)?\s{1,3})?' + _SLIPW + r'\b')]                                                         # 1% slippage


def gas_cap(m):
    """(the cap's value, its span) of a gas, fee or slippage cap in the masked message, or None. "… and max 0.5 sui for gas" is a second thing
    sent ("for gas": what it is for), not a cap on Kivy's gas."""
    for i, rx in enumerate(_G4):
        x = rx.search(m)
        if x and i in (3, 4) and re.search(r'(?i)\b(?:and|plus|also)\s{1,3}$', m[:x.start()]):
            continue
        if x:
            q = qty(x.group('q'))
            if q:
                return q[1] if q[0] != 'frac' else q[1] * 100, x.span()
    return None


def g4(m, c):
    g = gas_cap(m)
    if not g:
        return None
    cap, (s, e) = g
    rest = m[:s] + ' ' + m[e:]
    if _typed_once(rest, cap) > 0:
        return None                                           # the same number typed as the amount too ("send 0.5 sui …, max gas 0.5")
    if any(_near(a, cap) for a, _ in _amounts(c)):
        return _ask_g4()
    return None


# ── G5 a date or time at the end of a payment ──
_DAY = r'(?:mon|tues|wednes|thurs|fri|satur|sun)day'
_MON = r'(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)'
_ORD = r'(?:\d{1,2}(?:st|nd|rd|th)|first|second|third|fourth|fifth|tenth|fifteenth|twentieth|thirtieth)'
_PART = r'(?:\s{1,3}(?:morning|afternoon|evening|night|noon))?'
_WHEN1 = (r'(?:(?:on|by|this|next|before|coming|until|till)\s{1,3})?(?:the\s{1,3})?' + _DAY + _PART
          + r'|(?:(?:on|by|over|this|next|before)\s{1,3})?(?:the\s{1,3})?weekend'
          + r'|(?:(?:on|by|before)\s{1,3})?the\s{1,3}' + _ORD + r'(?:\s{1,3}of\s{1,3}(?:the\s{1,3})?(?:month|' + _MON + r'))?'
          + r'|(?:(?:on|by|before)\s{1,3})?(?:\d{1,2}|' + _ORD + r')\s{1,3}(?:of\s{1,3})?' + _MON
          + r'|(?:(?:on|by|before)\s{1,3})?' + _MON + r'\s{1,3}(?:\d{1,2}|' + _ORD + r')'
          + r'|tomorrow' + _PART + r'|tmrw|tmr|tonight|tonite|later(?:\s{1,3}(?:today|tonight|on|this\s{1,3}week))?|soon|eod|eow|cob'
          + r'|(?:by\s{1,3})?(?:the\s{1,3})?end\s{1,3}of\s{1,3}(?:the\s{1,3})?(?:day|week|month|year)'
          + r'|next\s{1,3}(?:week|month|year)|in\s{1,3}(?:a|an|one|two|three|four|five|a\s{1,3}few|\d{1,3})\s{1,3}(?:minutes?|mins?|hours?|hrs?|days?|weeks?|months?)'
          + r'|(?:at|around|by|before)\s{1,3}\d{1,2}(?:[:.]\d{2})?\s{0,2}(?:am|pm|a\.m\.?|p\.m\.?|o\'?clock)(?:\s{1,3}(?:tonight|today|tomorrow))?'
          + r'|(?:at|around|by|before)\s{1,3}(?:noon|midnight)|(?:in\s{1,3}the\s{1,3})(?:morning|afternoon|evening)'
          + r'|on\s{1,3}(?:christmas(?:\s{1,3}(?:day|eve))?|new\s{1,3}year\'?s?(?:\s{1,3}(?:day|eve))?|(?:my|his|her)\s{1,3}birthday|payday)'
          + r'|(?:every|each)\s{1,3}(?:day|week|month|year|morning|night|' + _DAY + r')|weekly|monthly|daily|yearly|annually|biweekly|fortnightly'
          + r'|per\s{1,3}(?:day|week|month|year)|(?:once|twice)\s{1,3}a\s{1,3}(?:day|week|month|year)')
_WHEN_END = re.compile(r'(?i)(?:^|[\s,;(\-–—])(?P<when>(?:' + _WHEN1 + r')(?:\s{1,3}or\s{1,3}(?:on\s{1,3})?(?:the\s{1,3})?(?:' + _WHEN1 + r'|' + _ORD + r'))?)'
                       r'(?:\s{1,3}(?:please|pls|plz|thanks|thank\s{1,3}you|thx|ty|ok|okay))?\s{0,3}\)?\s{0,3}[.!]*\s*$')
_NOT_WHEN = re.compile(r'(?i)\b(?:today|now|asap|immediately|right\s{1,3}away|straight\s{1,3}away)\b|\bwait\b|\b(?:if|when|once|as\s{1,3}soon\s{1,3}as|unless)\b')
_PAST = re.compile(r"(?i)\b(?:happy|see\s{1,3}you|paid|sent|got|was|were|did|had|last|ago|yesterday|since)\b")
SCHED_SAID = re.compile(r"Kivy doesn't run automatic|Kivy sends once|can't schedule|can't hold money")


def g5(m, out, c):
    if not _sends(c):
        return None
    x = _WHEN_END.search(m)
    if not x:
        return None
    head = m[:x.start('when')]
    if not re.search(r'#{3,}', head) or not _AMT_RE.search(head):
        return None                                           # the time is not after the person and the amount
    if _NOT_WHEN.search(m) or re.match(r'(?i)(?:until|till)\b', x.group('when')):
        return None                                           # "… now", a wait, a condition, "until friday": not a date for the payment
    clause = re.split(r'[,;:.!?(]', m[:x.start('when')])[-1]
    if _PAST.search(clause + ' ' + x.group('when')):
        return None                                           # "…, happy friday", "…, see you soon", "…, i paid on monday", "… for last monday"
    t = str(out.get('text') or '')
    if t.startswith(DATE_LINE) or SCHED_SAID.search(t):
        return None
    return dict(out, text=DATE_LINE + ' ' + t)


# ── G6 a cap at the end of several different steps ──
_CAPW6 = (r'(?:max(?:imum)?\.?|a\s{1,3}max(?:imum)?\s{1,3}of|up\s{1,3}to|at\s{1,3}most|at\s{1,3}the\s{1,3}most|no\s{1,3}more\s{1,3}than|not\s{1,3}more\s{1,3}than|'
          r'never\s{1,3}more\s{1,3}than|limit(?:ed)?(?:\s{1,3}(?:to|of|at))?|cap(?:ped)?(?:\s{1,3}(?:at|to|of))?|under|below|less\s{1,3}than|not\s{1,3}over)')
_CAPW6S = r'(?:max(?:imum)?\.?|maxx|mx|a\s{1,3}max(?:imum)?\s{1,3}of|max(?:imum)?\s{1,3}of|up\s{1,3}to|at\s{1,3}most|no\s{1,3}more\s{1,3}than|not\s{1,3}more\s{1,3}than|capped\s{1,3}at)'
_CAP_TAIL = (r'(?:\s{0,3}(?:or|to|-|–)\s{0,3}\d+(?:\.\d+)?)?(?:\s{0,3}[A-Za-z]{2,10})?(?:\s{1,3}(?:in\s{1,3}total|total|overall|altogether|each|apiece|of\s{1,3}it|worth))?'
             r'(?:\s{1,3}(?:please|pls|plz|thanks|thx|ty))*\s{0,3}\)?\s{0,3}[.!]*\s*$')
_CAP_END = re.compile(r'(?i)(?:(?:[,;(]|\s[-–—]|\s(?:and|but))\s{0,3}(?:(?:but|and)\s{1,3})?(?P<cap>(?:' + _CAPW6 + r'|maxx|mx|max(?:imum)?\s{1,3}of)\s{0,3}(?P<q1>' + QTY + r')'
                     r'|(?P<q2>' + QTY + r')(?:\s{0,3}[A-Za-z]{2,10})?\s{1,3}(?:max(?:imum)?|tops|at\s{1,3}most|or\s{1,3}less|at\s{1,3}the\s{1,3}most))'
                     r'|\s(?P<cap2>(?:' + _CAPW6S + r')\s{0,3}(?P<q3>' + QTY + r'))|\sbut\s{1,3}(?P<cap3>only\s{1,3}(?P<q4>' + QTY + r')))' + _CAP_TAIL)


def g6(m, typed, c):
    x = _CAP_END.search(m)
    if not x:
        return None
    capt = x.group('cap') or x.group('cap2') or x.group('cap3')
    if re.search(r'(?i)\b(?:gas|fees?|slippage|slip)\b', capt) or re.search(r'(?i)\d\s{0,2}[x×]\b', capt):
        return None                                           # a gas cap (G4) or a leverage
    q = qty(x.group('q1') or x.group('q2') or x.group('q3') or x.group('q4')) or ('unread', None)
    if q[0] == 'frac' and q[1] <= 0.05 and re.search(r'%|percent', capt):
        return None                                           # ("…, max 1%" after a swap: the slippage, as live reads it)
    head = m[:x.start()]
    if re.search(r'(?i)\b' + _KEEP_V + r'\s{0,3}$', head):
        return None                                           # ("…, keep max 10": a part kept, G1)
    clause = re.split(r'[,;(]', m[:x.end()])[-1]
    if re.search(r'(?i)\b(?:gas|fees?|slippage|slip|spend\s{1,3}at\s{1,3}most\s{1,3}\S+\s{1,3}on\s{1,3}gas)\b', clause + ' ' + m[x.end():]):
        return None                                           # ("…, gas max 0.5", "…, 0.5 max gas": a gas cap, G4)
    ws = steps(head)
    if not _different(ws, c):
        return None
    if c['kind'] == 'slider' and not c['amt']:
        return None                                           # (a slider at 0: nothing moves until they pick, and they pick within the cap)
    if q[1] is not None and not x.group('cap') and c['kind'] == 'chain' and c['sinks'] and _within_last(c, q):
        return None                                           # ("… lend it on navi up to 8%": the last step's own cap, applied there)
    g = 'cap' if x.group('cap') else 'cap2' if x.group('cap2') else 'cap3'
    qg = 'q1' if x.group('q1') else 'q2' if x.group('q2') else 'q3' if x.group('q3') else 'q4'
    uw = re.match(r'\s{0,3}([A-Za-z]{2,10})\b', m[x.end(qg):])
    cu = _unit(uw.group(1)) if uw else None
    end = max(x.end(g), x.end(qg) + (uw.end() if uw and cu else 0))
    if q[1] is not None and cu not in (None, 'usd', 'fiat') and c['kind'] == 'chain' and c['swaps'] and cu == c['hand'] != c['coin'] and _within_last(c, q):
        return None                                           # ("…, max 10 sui" after a swap to SUI: the step in SUI holds it)
    if _meets(c, q, ws):
        return None
    return _ask_g6(_orig_text(typed, m, x.start(g), end) or m[x.start(g):end])


def _within_last(c, q):
    """The chain's last moving step already holds the cap (units at most the cap, or a share at most the share said)."""
    k = [x for x in c['sinks'] if x['op'] != 'keep']
    if not k:
        return False
    k = k[-1]
    if q[0] == 'frac' and k['frac'] is not None:
        return k['frac'] <= q[1] + 1e-9
    if q[0] == 'units' and k['units'] is not None:
        return k['units'] <= q[1] + 1e-9
    return False


def _meets(c, q, ws):
    """The card does every step the words name and stays within the cap in each of them already."""
    if q[0] != 'units':
        return False
    if c['kind'] != 'chain':
        return False                                          # one step on screen for a request of several
    have = {'send' if k['op'] == 'send' else 'lend' if k['op'] == 'lend' else 'perps' if k['op'] == 'perps' else k['op'] for k in c['sinks']}
    if c['swaps']:
        have.add('swap')
    if c['src'] in ('withdraw', 'perps_out'):
        have.add('withdraw')
    if not (ws - {'stake'}) <= have:
        return False
    qs = c['qs'] or [a for a, _ in _amounts(c)]
    return bool(qs) and all(v <= q[1] * (1 + 1e-9) for v in qs)


def _orig_text(typed, m, s, e):
    t = str(typed or '')
    return t[s:e].strip() if len(t) == len(m) else None


# ── G7 a cap at the end on the card's one amount (the narrow subset, structural narrowing round 1; see the module notes) ──
_N7 = r'(?:\$\s?\d+(?:\.\d{1,2})?|(?<![\w.])\d+(?:\.\d{1,2})?|\b' + _NUMW + r')'   # digits ("1.000" may be a thousand: never read), $N, words
_CAP7 = (r'(?:(?:max(?:imum)?(?:\s{1,3}of)?|up\s{1,3}to|upto|at\s{1,3}most|no\s{1,3}more\s{1,3}than|not\s{1,3}more\s{1,3}than|limit|cap)'
         r'\s{1,3}(?P<q>' + _N7 + r')|(?P<q2>' + _N7 + r')\s{1,3}max)(?![\w$%]|\.\d)')
# (structural narrowing round 1: a tail cap only after a comma, semicolon, " - " or " — "; never after a space alone, "(" or a
# sentence's end)
_TAIL7 = re.compile(r'(?i)(?P<sep>[,;]|\s{1,3}[-—](?=\s))\s{0,3}(?P<cap>' + _CAP7 + r')(?:[\s.,;:!?)]|\b(?:please|pls|thanks|thx)\b)*$')
# a cap at the end in any of the earlier shapes (also after "(", a sentence's end or a space): when G7 refuses it, it never reads the head
_END7 = re.compile(r'(?i)(?:(?:[,;(]|\s[-–—]|[.!?](?=\s))|(?<=\s))\s{0,3}' + _CAP7 + r'(?:[\s.,;:!?)]|\b(?:please|pls|thanks|thx)\b)*$')
# a head "up to N": N ends at a space or the message's end, and the WHOLE next token is read (no length limit): "twenty€", "fifty-percent",
# "three transactions", "fifty €", "three k" are never a cap (cap7 keeps only no token, a coin or a joining word)
_HEAD7 = re.compile(r'(?i)\s{1,3}(?P<cap>up\s{1,3}to\s{1,3}(?P<q>' + _N7 + r'))(?=\s|$)(?:\s{1,3}(?P<u>[^\s,;.!?()]+))?')
_NEXT7 = ('to', 'into', 'from', 'on', 'in', 'of', 'for', 'and', 'then')        # (the word after a head "up to N" when it is no coin)
_PLACE7 = ('navi', 'suilend', 'aftermath', 'perps', 'perp')                   # the protocol names a tail cap may follow
_PREP7 = ('for', 'to', 'into', 'onto', 'on', 'in', 'from', 'of', 'with', 'as', 'at', 'by', 'about', 'than', 'like', 'per', 'via')
_PART7 = re.compile(r'(?i)[,;(]|\s[-–—]|[.!?](?=\s)')        # a part separator: none may come before a tail cap's own ("<request>, <cap>")
_STEP7 = re.compile(r'(?i)\b(?:then|and)\b')                 # a chain's steps: the tail cap's request is the last one
_GO7 = re.compile(r'(?i)\s*(?:(?:please|pls|plz|kindly|can\s{1,3}you|could\s{1,3}you)\s{1,3})?(?:send|transfer|pay|give|tip|wire|forward|move|'
                  r'swap|convert|exchange|trade|sell|buy|lend|deposit|supply|withdraw|take|pull|redeem|stake|put|get|fund|top\s{1,3}up|'
                  r'cash\s{1,3}out)\b')                      # that step opens with its money verb (never "i sent …", "last time …")
_JOIN7 = re.compile(r'(?i)\b(?:because|since|as|while|before|after|coz|cos|cause|cuz|bc|given|now\s{1,3}that|with|though|although|btw|so|'
                    r'if|when|unless|until)\b')               # a joining word anywhere before a tail cap: a remark, never this rule
_ODD7 = re.compile(r'(?i)\b(?:bitcoin|ether|ethereum|solana|stablecoins?|walrus|deepbook)\b')   # coin words _unit can't read: never G7
_ODDS7 = re.compile(r'(?i)\b(?:btc|eth|sol)\b')              # and, in a message with a swap verb, these too ("swap 1 eth for …")
_SWAP7 = re.compile(r'(?i)\b(?:swap|convert|exchang|trad|sell|buy)\w*')
_INTO7 = re.compile(r'(?i)(?<!\bup\s)(?<!\bup\s\s)(?<!\bup\s\s\s)\b(?:to|into|for)\s{1,3}([^\s,;.!?()]+)')   # (never the "to" of "up to")
_NOT7 = re.compile(r'(?i)\b(?:each|per|price\w*|below|keep\w*|leav\w*|sav\w*|except\w*|minus|gas|fees?|slippage|network\w*|long\w*|short\w*|'
                   r'leverag\w*)\b|\b(?:at|under)\s{0,3}\$')
_NUMS7 = re.compile(r'(?i)(?<![\d.])\d+(?:\.\d+)?|\b' + _NUMW + r'\b')


def _coin7(w):
    """The coin a word names; "send" and "up" are coins on Kivy's list (SEND, UP) and never one here."""
    u = _unit(w) if str(w).lower() not in ('send', 'up') else None
    return u if u not in ('usd', 'fiat') else None


def cap7(m):
    """The cap the words set in G7's two places: {'v', 'unit' ('units' | 'usd'), 's', 'e', 'where' ('tail' | 'head')}, or None.
    m: the masked message; 'tok': the coin right before a tail cap's separator or after a head "up to N" (None: a person, a protocol, a
    joining word or nothing). 'tail' ("<request>, <cap>"): the whole last part is the cap, right after a comma, semicolon, " - " or " — ";
    the text right before that separator (spaces only) is the person (a masked name, after "to" or a money verb), a coin (never after
    a preposition: "… for sui, max 5") or a protocol (navi / suilend / aftermath / perps, after on / in / into / to; 'place': g7 keeps it
    only as the chain's own last stop); no part separator (, ; ( - and a sentence's end) comes before it and no joining word (because / since / as / while / with /
    so / if / btw …) anywhere before the cap; the request's last step (after and / then) opens with its one money verb ("… to bob.sui,
    max twenty"; never "… to bob.sui max twenty", "… to bob.sui (max twenty)", "… for rent, max twenty", "… since suilend up to 8",
    "…, sui up to 5", "… i sent usdc, max 20"). 'head': "up to N" right after the first verb (send / swap / withdraw / lend), N ending
    at a space or the end, then a coin, a joining word or nothing ("up to three k usdc", "up to three transactions", "up to fifty €",
    "up to fifty-percent": no cap). A message ending in a cap G7 refuses is never read at the head."""
    x, where, tok, place = _TAIL7.search(m), 'tail', None, None
    if x:
        head = m[:x.start('sep')]
        step = _STEP7.split(head)[-1]
        w = re.search(r'(?:(\S+)\s{1,3})?(#{3,}|[A-Za-z][A-Za-z0-9]*) {0,3}$', head)
        tok, prev = (w.group(2), (w.group(1) or '').lower()) if w else ('', '')
        if tok.startswith('#'):
            ok = prev == 'to' or _ACT.fullmatch(prev) is not None            # "… to bob.sui", "… and pay @rita" (never "… for bob.sui")
        elif tok.lower() in _PLACE7:
            ok, place = prev in ('on', 'in', 'into', 'onto', 'to'), tok.lower()   # "… lend it on suilend" (its card is checked in g7)
        else:
            ok = bool(_coin7(tok)) and prev not in _PREP7                  # "… 50 usdc", "… all my usdc" (never "… for sui")
        if (not ok or _PART7.search(head) or not _GO7.match(step) or len(_ACT.findall(step)) != 1
                or _JOIN7.search(m[:x.start('cap')])):
            x = None
    if x is None and _END7.search(m):
        return None                                           # a cap at the end G7 refused: never the head's "up to N" instead
    if x is None:
        v, where, tok, place = _ACT.search(m), 'head', None, None
        x = _HEAD7.match(m, v.end()) if v and v.group(0).lower() in ('send', 'swap', 'withdraw', 'lend') else None
        tok = x.group('u') if x else None
        if tok and tok.lower() not in _NEXT7 and not _coin7(tok):
            x = None                                          # ("send up to 20 percent of …", "… up to 20 dollars of sui", "up to 3 k")
    if x is None:
        return None
    q = qty(x.group('q') or x.group('q2'))
    if not q or q[0] not in ('units', 'usd') or q[1] <= 0 or (x.group('q') or x.group('q2'))[0].isalpha() and q[1] != int(q[1]):
        return None                                           # (a share, a %, "eleven and a half", "one fifty": never this rule)
    return {'v': q[1], 'unit': q[0], 's': x.start('cap'), 'e': x.end('cap'), 'where': where, 'tok': _coin7(tok) if tok else None,
            'place': place}


def _line7(c):
    """(amount, coin) of the card's one money line — one send, or a chain without a swap moving what it takes on in one step (no amount
    or share of its own) — or None. A plan swap is never one (structural narrowing round 1: its bought coin is a second coin; where
    _unit can't read it, "bitcoin", "ether", "a stablecoin", a card already within the cap in the bought coin was asked)."""
    if c['kind'] == 'plan':
        if c['op'] != 'send' or len(c['lines']) != 1 or not isinstance(c['lines'][0]['amt'], float):
            return None
        return c['lines'][0]['amt'], c['lines'][0].get('coin')
    if c['kind'] == 'chain' and not (c['swaps'] or c['more'] or c['plus']) and len(c['sinks']) == 1:
        k = c['sinks'][0]
        a = c['amt'] if isinstance(c['amt'], float) else c['est']
        if k['op'] != 'keep' and k['units'] is None and k['frac'] is None and a:
            return a, c['coin']
    return None


def g7(m, typed, c):
    k = cap7(m)
    if not k or _NOT7.search(m) or _ODD7.search(m) or (_SWAP7.search(m) and _ODDS7.search(m)):
        return None                                           # (a coin word _unit can't read: "bitcoin", "ether", "a stablecoin" …)
    line = _line7(c)
    if not line:
        return None
    a, coin = line
    if k['tok'] and k['tok'] != coin:
        return None                                           # (the coin by the cap is not the line's)
    if k['place'] and not (c['kind'] == 'chain' and any(
            x['op'] == 'lend' and str(x.get('market') or '').split('-')[0] == k['place'] or x['op'] == 'perps' and k['place'] in ('perps', 'perp', 'aftermath')
            for x in c['sinks'])):
        return None                                           # a protocol before the cap is only the chain's own last stop ("… lend it on suilend")
    if _SWAP7.search(m) and any(not (w.startswith('#') or _coin7(w)) for w in _INTO7.findall(m)):
        return None                                           # a swap to / into / for a word that is no coin _unit reads ("for a …")
    if k['v'] < 1 and k['v'] <= a * 0.05:
        return None                                           # a fee-like cap ("send 5 sui to bob.sui, max 0.01"): live's card stays
    if (k['unit'] == 'usd' and coin not in _DOLLAR) or (k['unit'] == 'units' and '$' in m):
        return None                                           # a $ cap only on a dollar coin; a bare cap never beside a $
    for x in _NUMS7.finditer(m):
        if x.end() <= k['s'] or x.start() >= k['e']:
            q = qty(x.group(0))
            if not q or not _near(q[1], a):
                return None                                   # another number: a count, a price, a second amount ("for 3 nights, max 30")
    if a <= k['v'] + max(k['v'] * 1e-9, 1e-9):
        return None                                           # at or below the cap: the card stays
    units = {_unit(w) or COIN_NAMES.get(w) for w in set(re.findall(r'\b[a-z][a-z0-9]{1,11}\b', m.lower())) if w not in ('send', 'up')} - {None}
    if units - {coin, 'usd'} or ('usd' in units and k['unit'] == 'units'):
        return None                                           # a second coin, another money, or dollars beside a bare cap
    capt = _inert(str(_orig_text(typed, m, k['s'], k['e']) or m[k['s']:k['e']]).strip(' ,;()'))
    return _ask_g7(capt, _inert(_who(c, m, typed)) if _sends(c) else None)


def _g7(m, typed, c):
    """G7, its errors kept to itself: an error is no question, so G5's line still comes (look's catch would drop it)."""
    try:
        return g7(m, typed, c)
    except Exception as exc:
        print('kivy safeguard: G7 skipped (%s)' % type(exc).__name__, flush=True)
        return None


# ── G8 a deposit read as a withdrawal (2026-12-10, a narrow subset; see the module notes) ──
# The one shape read, from the message's first character (re.match; every piece bounded, so it reads at most ~200 characters):
# [please / pls / can you / could you / i want to / i'd like to] move|shift <what> [over] to|into|onto [the|my] <place> [market / vault /
# pool / account] [for yield / for interest / to earn / first], then the end, a separator (, ; . ! ? & + : or a dash) or " and" / " then".
# <what>: [all [of]] [my|the] <coin>, <digits> <coin>, or $<digits> of [my] <coin> (the coin: a word _unit reads as the card's coin).
_LEAD8 = r'(?:(?:please|pls|can\s{1,3}you|could\s{1,3}you|i\s{1,3}want\s{1,3}to|i[\'’]?d\s{1,3}like\s{1,3}to)\s{1,3})?'
_WHAT8 = (r'(?:(?:all\s{1,3}(?:of\s{1,3})?)?(?:(?:my|the)\s{1,3})?|\d{1,12}(?:\.\d{1,12})?\s{1,3}|\$\s?\d{1,12}(?:\.\d{1,12})?\s{1,3}of\s{1,3}(?:my\s{1,3})?)'
          r'(?P<coin>[a-z][a-z0-9]{1,9})')
# the place said, as one of these names only (the chat's market names, chains.MKT_PHRASES / lending.MARKET_ALIASES, protocol first; a
# bare "navi" / "suilend" is the protocol: every market of it), and the markets each one can be (a SUI card: NAVI's SUI vaults)
_PLACES8 = ((r'navi\s{1,3}sui\s{1,3}high\s{0,3}yield', ('navi-sui-yield',)), (r'navi\s{1,3}sui\s{1,3}prime', ('navi-sui-prime',)),
            (r'(?:navi\s{1,3})?high\s{0,3}yield', ('navi-highyield', 'navi-sui-yield')), (r'(?:navi\s{1,3})?prime', ('navi-prime', 'navi-sui-prime')),
            (r'navi\s{1,3}main', ('navi',)), (r'suilend\s{1,3}main(?:\s{1,3}market)?', ('suilend',)), (r'(?:suilend\s{1,3})?ember', ('suilend-ember',)),
            (r'(?:suilend\s{1,3})?matrixdock', ('suilend-matrixdock',)), (r'navi', 'navi'), (r'suilend', 'suilend'))
_G8 = re.compile(r'(?i)\s{0,3}' + _LEAD8 + r'(?:move|shift)\s{1,3}' + _WHAT8 + r'\s{1,3}(?:over\s{1,3})?(?:to|into|onto)\s{1,3}(?:(?:the|my)\s{1,3})?'
                 r'(?P<place>' + '|'.join(p for p, _ in _PLACES8) + r')(?:\s{1,3}(?:market|vault|pool|account))?'
                 r'(?:\s{1,3}(?:for\s{1,3}(?:yield|interest)|to\s{1,3}earn|first))?(?=\s{0,3}(?:\Z|[,;.!?&+:]|[-–—]\s)|\s{1,3}(?:and|then)\b)')
# a source, a correction, a condition or a doubt anywhere in the message: never G8 (the card may be right, or the words say two things)
_NOT8 = re.compile(r'(?i)\b(?:from|out|off|withdr\w*|redeem\w*|remov\w*|pull\w*|tak(?:e|es|ing|en)|took|unlend\w*|unstak\w*|back|return\w*|'
                   r'lent|deposited|supplied|staked|parked|placed|stored|position\w*|wallet\w*|mean|meant|actually|rather|instead|not|'
                   r'don[\'’]?t|never|no|nope|nah|wait|sorry|oops|scratch|cancel\w*|undo|revers\w*|already|currently|existing|sitting|sits|'
                   r'there|or|if|unless|when|whether|should|would|how|why|'
                   r'rahter|rathr|actualy|acutally|acually|actully|insted|instaed|soz|whoops|bad|nvm|nevermind|mind|change|correction|update|'
                   r'edit|typo|ugh|misspoke|second|better|make|oh|ah|er|um|uh)\b|->|=>|→')   # (every correction word G3 reads, its arrows too)
# any other place word, anywhere outside the one place said (another market, a protocol, perps, a best market)
_MKT8 = re.compile(r'(?i)\b(?:navi|navx|suilend|scallop|aftermath|perps?|margin|futures|ember|matrix\w*|prime|high\s{0,3}yield|main|bluefin|cetus|'
                   r'deepbook|kai|bucket|haedal|volo|alphafi|turbos|momentum|steamm|typus|market|vault|pool|lending|protocol|best|highest)\b')


def _place8(t):
    """The markets the one place G8 reads can be ('navi' / 'suilend': the whole protocol), or None."""
    for p, ks in _PLACES8:
        if re.fullmatch(r'(?i)' + p, t):
            return ks
    return None


def deposit8(m):
    """G8's reading of a masked message: {'coin': the coin word's coin, 'place': the markets the place can be}, or None — the one shape
    (_G8) with no source / correction word (_NOT8) and no other place word (_MKT8) anywhere."""
    x = _G8.match(m)
    if not x or _NOT8.search(m) or _MKT8.search(m[:x.start('place')]) or _MKT8.search(m[x.end():]):
        return None
    coin, ks = _unit(x.group('coin')), _place8(x.group('place'))
    if coin in (None, 'usd', 'fiat') or not ks:
        return None
    return {'coin': coin, 'place': ks}


def g8(m, c):
    """A chain that withdraws from the market the words send the money to: asked which way it goes."""
    if c['kind'] != 'chain' or c['src'] != 'withdraw' or c['more'] or c['plus'] or not c.get('market'):
        return None
    d = deposit8(m)
    raw = c.get('_raw')
    if not d or d['coin'] != c['coin'] or (raw is not None and deposit8(_mask(raw)) != d):
        return None                                           # (the message as typed must read the same: _raw, before the tidier)
    mk = str(c['market'])
    if not (mk in d['place'] if isinstance(d['place'], tuple) else mk.split('-')[0] == d['place']):
        return None                                           # another market than the place said ("to navi prime" on a NAVI card)
    return _ask_g8(c)


def _g8(m, c):
    """G8, its errors kept to itself: an error is no question, so G5's line still comes."""
    try:
        return g8(m, c)
    except Exception as exc:
        print('kivy safeguard: G8 skipped (%s)' % type(exc).__name__, flush=True)
        return None


# ── the questions: no example, no money verb, nothing a follow-up reader takes from Kivy's last turn (see the module notes) ──
PLAIN = 'Say the whole request in one line, with the exact amount.'
# The words the readers of the next message take from Kivy's own latest turn, and every money verb: "withdraw" (server.py's market-name
# reader: "lend 50 usdc" after it became a withdrawal), "market" / "rate" / "move" / "switch" / "pays" (lendmoves.better_followup),
# "perps markets" / "live chart" / "long or short" (server.py's bare-coin reader), "withdrawn first" (lentsend), "no USDC" and
# "lending market"; the openings are _ANSWERED's. A question with one of them is never sent (look: PLAIN instead).
_LEADS = re.compile(r'(?i)\b(?:send\w*|sent|transfer\w*|pay\w*|paid|giv\w*|gave|tip\w*|wire\w*|forward\w*|mov\w*|swap\w*|convert\w*|exchang\w*|'
                    r'trad\w*|sell\w*|sold|buy\w*|bought|lend\w*|lent|deposit\w*|suppl\w*|withdr\w*|redeem\w*|stak\w*|unstak\w*|'
                    r'tak(?:e|es|ing|en)|took|pull\w*|put\w*|fund\w*|top\s{1,3}up|cash\s{1,3}out|claim\w*|clos\w*|long|short|open\w*|borrow\w*|'
                    r'repay\w*|bridg\w*|market\w*|rat(?:e|es|ed|ing)|switch\w*|chart\w*|transaction\w*|no\s{1,3}usdc)\b')


def _who(c, m, typed):
    names = [n for n in (_orig(typed, m, x.start(), x.end()) for x in re.finditer(r'#{3,}', m)) if n]
    uniq = list(dict.fromkeys(n.lower() for n in names))
    if len(uniq) == 1:
        return uniq[0]
    to = next((x.get('to') for x in _sends(c) if x.get('to')), None)
    return (to[:6] + '…' + to[-4:]) if to else None


def _inert(t):
    """t when it holds no word a follow-up reader takes from Kivy's last turn (a typed name, a cap as typed), else None."""
    return t if t and not _LEADS.search(t) else None


def _ask_g1(c, m, whole, share=None):
    """'You have 300 USDC on NAVI. Say the whole request in one line, with how much goes to bob.sui.' — the balance when it is known,
    the person when the card pays one; no example (the next message is read as a new one)."""
    typed = c.get('_typed') or m
    coin = (c['coin'] if c['kind'] != 'plan' else c['lines'][0].get('coin')) or ''
    place = ''
    if c['kind'] == 'chain' and c['src'] == 'withdraw' or c['kind'] == 'slider' and c['op'] == 'withdraw':
        name = re.sub(r'\s+Market$', '', str(LEND_MKTS.get(c.get('market')) or c.get('name') or c.get('market') or ''))   # ("Suilend Main")
        place = ' on %s' % name if _inert(name) else ''
    elif c['kind'] == 'chain' and c['src'] == 'perps_out' or c['kind'] == 'slider' and c['op'] == 'perps_out':
        place = ' in your perps account'
    who = _inert(_who(c, m, typed)) if _sends(c) else None
    ask = 'Say the whole request in one line, with %s.' % (('how much goes to %s' % who) if who else 'the exact amount')
    _log('G2' if share else 'G1')
    if whole and _inert(disp(coin)):
        return {'text': 'You have %s %s%s. %s' % (_numtxt(whole), disp(coin), place, ask)}
    return {'text': ask}                                      # (no balance known: a perps withdrawal of 'all' has no estimate)


def _ask_g3():
    _log('G3')
    return {'text': 'Your message has two versions. Say the one you want in one line.'}   # (never quoted: the versions hold money verbs)


def _ask_g4():
    _log('G4')
    return {'text': 'Kivy sets the gas itself and your wallet shows the fee before you approve. Say the whole request in one line, without the gas limit.'}


def _ask_g6(capt):
    _log('G6')
    capt = _inert(str(capt or '').strip(' ,;()'))
    return {'text': 'Which step is %s for? Say the whole request in one line, with the amount for each step.' % (('"%s"' % capt) if capt else 'the limit')}


def _ask_g7(capt, who):
    """'The amount is over "max twenty". Say the whole request in one line, with how much goes to bob.sui.' — the cap as typed (when it
    holds no reader word), the person when the card pays one; no example, no number of Kivy's own."""
    _log('G7')
    return {'text': 'The amount is over %s. Say the whole request in one line, with %s.' % (('"%s"' % capt) if capt else 'the limit',
                                                                                          ('how much goes to %s' % who) if who else 'the exact amount')}


def _ask_g8(c):
    """'Does the USDC go into NAVI or come out of it? Say the whole request in one line.' — the card's coin and market as the card shows
    them; no example, no number."""
    _log('G8')
    coin = disp(c['coin']) or ''
    name = re.sub(r'\s+Market$', '', str(LEND_MKTS.get(c.get('market')) or c.get('market') or ''))   # ("Suilend Main", as G1)
    return {'text': 'Does the %s go into %s or come out of it? Say the whole request in one line.' % (coin if _inert(coin) else 'money',
                                                                                                       name if _inert(name) else 'that place')}


def _log(rule):
    print('kivy safeguard: %s asked instead of the card' % rule, flush=True)


# ── the one entry ──
def look(typed, said, out, address, history=None):
    """code_answer's answer, given the last look: the answer, a plain question in its place, or the answer plus one line (G5).
    typed: the message as sent; said: the tidied message the readers read. Any error in here: the answer unchanged."""
    try:
        return _look(str(typed or ''), str(said or typed or ''), out, address, history)
    except Exception as exc:                                 # never a broken answer because of the guard
        print('kivy safeguard: skipped (%s)' % type(exc).__name__, flush=True)
        return out


def _look(typed, said, out, address, history):
    c = card(out)
    if c is None:
        return out
    m = _mask(said)
    c['_typed'] = typed if len(typed) == len(said) else said
    c['_raw'] = typed                                         # (the message as typed, before the tidier: G2's end, _typed_end)
    for rule in (lambda: g3(m, c, c['_typed'], address, history), lambda: g4(m, c), lambda: g1(m, c, address),
                 lambda: g2(m, c, address), lambda: g6(m, c['_typed'], c), lambda: _g7(m, c['_typed'], c), lambda: _g8(m, c)):
        q = rule()
        if q is not None:
            if _ANSWERED.match(q['text']) or _LEADS.search(q['text']):   # (by construction never; this keeps it so)
                q = dict(q, text=PLAIN)
            return q
    return g5(m, out, c) or out


# The openings of Kivy's own questions that the follow-up readers answer with the words before them: a bare "all" after "How much …?"
# (journeys.amount_followup), "10" after "How much USDC should I send …?" (sends / lentsend), a name after "Who should receive …?". A guard
# question that opened this way would get live's misread card back on the next turn (gate review, 2026-12-02: "… but hold back 20" from
# perps, then "all", sent the 20). With _LEADS (the words read anywhere in that turn) a guard question is checked at look's one exit.
_ANSWERED = re.compile(r'(?i)\s*(?:how\s+much|who\s+should\s+receive|which\s+coin\s+should)\b')


# ── Names from the other reader modules, imported last (the readers import each other in a cycle; kivy.seam passes the tests'
#    S.name = fake on to these) ──
from . import amounts as AM  # noqa: E402
from . import names as NAMES  # noqa: E402
from .config import disp  # noqa: E402
from .chainreads import all_balances, ckey, dec  # noqa: E402
from .lending import LEND_MKTS, MARKET_ALIASES, lend_positions, lend_token, other_lent  # noqa: E402
from .perps import perp_account  # noqa: E402
from .fallback import resolve_recipient  # noqa: E402
from .intentwords import COIN_NAMES  # noqa: E402


@NAMES.chat_scope
def _resolve(msg, history, name):
    """A .sui name the person typed, through the chat's 60 s name cache (the readers looked it up a moment ago)."""
    return resolve_recipient(name)
