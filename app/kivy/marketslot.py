"""The market an order names, read from its market slot only (2026-11-26, item 2 of the recommendations).

An order's market is the first market word after its side word (long / short / buy / sell / ape), in the same clause: "long
dogecoin $10", "go long on the nasdaq-100 $4", "long $10 of doge", "long a little btc", "short sell btc", "long $doge", "long
(btc) $10" — or right before the side word when nothing follows it ("dogecoin long $10", "open a btc long", "btc: long $10 5x").
On the way it passes fillers, amounts, leverage, cashtags, quotes and brackets, and everyday English words that name no market
("long a bit of eth", "long isolated eth"). A word that is no English word and names no market is the user's own market word
("long shiba inu $10"): it is said back — unless a market follows in the same clause that can only be a market, never an
everyday word ("long the shit out of doge"; "long shiba inu $10 near the bottom" stays SHIBA INU). Of several side words, the
first that names a market counts ("as long as it's cheap, long sui $10"). Full market names are read only here (the one table,
kivy/marketnames.py); after buy / sell only in a sentence that is clearly perps ("buy dogecoin $10 3x"; "buy dogecoin" stays what
it was), while a name that means two things (spx, oil, bp, chip) is asked about after every side word.
  read(text)   the slot as typed and what it names: a market ('name' / 'ticker'), a name that means two things ('ambiguous'), a
               currency alone ('currency'), a Kivy coin with no perps market ('coin'), or a word that is no market ('unknown').
  sym(text)    the market an order may be built on (None: nothing named, or a slot that is not one plain market — a name that
               means two things is asked about, never traded: kivy/marketask.py).
The slot is the only place an order's market comes from (part 3, 2026-11-26): a ticker elsewhere in the sentence is never borrowed
("based on the data, short dogecoin $10" built a DATA short, "near term, long pepe $10" a NEAR long).
"""
# How it runs: imported by kivy/perps.py (parse_trade, trade_ask, one_market), kivy/wordings.py (deposit then trade),
# kivy/marketask.py, kivy/readguard.py (two amounts, one of them a market's name) and site/server.py (the short order form).
# Pure text plus the live market list (af_markets, cached an hour). The other reader modules are imported at the END (they import
# each other in a cycle; see the note there).
import re

SIDE_RE = re.compile(r'\b(long|short|buy|sell|ape)\b', re.I)
SIDES = {'long', 'short', 'buy', 'sell', 'ape'}
# clearly perps: a leverage, or perps / futures / margin named — full names are read after buy / sell only then
PERPS_RE = re.compile(r'(?i)(?<![\w.])\d+(?:\.\d+)?\s*[x×](?![a-z0-9])|(?<![\w.$])[x×]\s?\d|\b(?:perps?|perpetuals?|futures|leverage[d]?|lev|margin)\b')
# words (an "it's" / "don't" stays one word), numbers, $ amounts, leverage, an address ("0x…": never a market or an amount) and
# punctuation; a space, "-" or "/" only separates ("nasdaq-100" = nasdaq 100, "btc/usdc")
_TOK_RE = re.compile(r'(?P<h>(?<![\w.])0x[0-9a-f]*)|(?P<usd>\$\s*\d+(?:\.\d+)?)|(?P<x>(?<![\w.])\d+(?:\.\d+)?\s*x)(?!\w)|(?P<n>(?<![\w.])\d+(?:\.\d+)?%?)'
                     r"|(?P<w>[a-z&][a-z0-9&]*(?:\.[a-z0-9&]+)*(?:['’][a-z]{1,3}(?![a-z]))?)|(?P<p>[^\s/-])", re.I)
FILL = {'on', 'onto', 'into', 'in', 'the', 'a', 'an', 'some', 'more', 'my', 'position', 'positions', 'trade', 'bet', 'perps', 'perp', 'perpetual',
        'perpetuals', 'futures', 'leveraged'}                       # between the side word and the market: "long on the sui perps"
LEAD = {'with', 'for', 'using', 'at'}                               # before an amount: "long with $10 on btc"
SOFT = {'now', 'please', 'pls', 'again', 'today', 'quickly', 'asap', 'here', 'me'}
UNIT = {'usd', 'usdc', 'dollar', 'dollars', 'bucks', 'worth', 'of', 'on', 'in', 'into', 'leverage', 'lev', 'margin', 'collateral'}
STOP = FILL | LEAD | UNIT | {
    'use', 'and', 'then', 'but', 'or', 'to', 'from', 'by', 'market', 'markets', 'order', 'orders', 'now', 'please', 'pls', 'plz', 'today', 'times',
    'limit', 'stop', 'sl', 'tp', 'take', 'profit', 'loss', 'entry', 'price', 'when', 'if', 'it', 'that', 'this', 'them', 'those', 'these', 'one',
    'me', 'here', 'there', 'again', 'too', 'also', 'right', 'asap', 'immediately', 'quick', 'quickly', 'all', 'max', 'everything', 'half', 'your',
    'x', 'term', 'run', 'while', 'time', 'story', 'answer', 'list', 'message', 'way', 'day', 'week', 'wait', 'is', 'are', 'was', 'be', 'been',
    'do', 'does', 'did', 'can', 'will', 'would', 'should', 'could', 'cannot', 'must', 'may', 'might', 'not', 'so', 'as', 'than', 'just', 'only',
    'first', 'instead', 'something', 'anything', 'whatever', 'coin', 'token', 'thing', 'what', 'which', 'how', 'why', 'who', 'i', 'you', 'we'}
# where a slot ends: another clause ("…, then lend it"), a coin to get ("sell 10 usdc from perps for sui"), a condition
HARD_W = {'and', 'then', 'but', 'or', 'from', 'to', 'if', 'when', 'than', 'because', 'since', 'unless', 'until'}
HARD_P = set(';.!?|—–…')                             # a clause ends here
SOFT_P = {',', ':'}                                                # …and here once an amount or a word that is no market was passed
INTENSE = {'shit', 'crap', 'fuck', 'fucking', 'freaking', 'frickin', 'damn', 'hell', 'heck'}   # "long the shit out of gold"
LEV_W = re.compile(r'(?i)[x×]\d+(?:\.\d+)?')                    # "x3" is a leverage, never a market word
MAJORS = {'BTC', 'ETH', 'SOL', 'SUI'}                               # "sol" is an English word, yet only ever a market here
_MARKET = ('name', 'ticker', 'ambiguous', 'currency')


def _toks(t):
    return [(m.lastgroup, m.group(0), m.start(), m.end()) for m in _TOK_RE.finditer(t)]


def _resolve(words, names, live):
    """What the words name (a list of tokens, lower case): (kind, symbol) or None. Full names only when names is True (an order
    to long or short, or a buy / sell that is clearly perps); a name that means two things is one after every side word ("buy spx
    $10" was an SPX6900 order); a name of another coin that starts with a market's name ("bitcoin cash") is no market. live: the
    listed markets."""
    phrase, joined = ' '.join(words).replace(' & ', '&'), ''.join(words)   # "s & p 500" is the table's "s&p 500"
    if phrase in AMBIGUOUS:
        return 'ambiguous', None
    if phrase in NOT_A_MARKET:
        return 'unknown', None
    if names:
        if phrase in CURRENCY_ONLY:
            return 'currency', MARKET_NAMES[phrase]
        if phrase in MARKET_NAMES:
            return ('name', MARKET_NAMES[phrase]) if MARKET_NAMES[phrase] in live else ('unknown', None)   # walrus / deepbook: no perps market
    if len(words) <= 2 and not (len(words) == 2 and words[1] in STOP):
        s = chart_symbol(joined)                     # a ticker ("jp 225" = JP225) or one of the names read on any word (gold, nasdaq)
        if s:
            return 'ticker', s
    return None


def _run(toks, k):
    """The tokens from k on that can make one market name: words and numbers side by side, at most 6."""
    run = []
    while k + len(run) < len(toks) and toks[k + len(run)][0] in ('w', 'n') and len(run) < 6:
        run.append(k + len(run))
    return run


def _own(t, toks, k, names, live):
    """The user's own market word from toks[k], to say it back whole ("shiba inu", "moonpup69"): up to 3 words side by side."""
    own = []
    for x in _run(toks, k)[:3]:
        w = toks[x][1].lower()
        if toks[x][0] != 'w' or w in STOP | SIDES | HARD_W or (own and _resolve([w], names, live)):
            break
        own.append(x)
    own = own or [k]
    return toks[own[0]][2], toks[own[-1]][3], ' '.join(toks[x][1].lower() for x in own)


_MEMO_FROM = 8                                       # side words in a message from which read() fills _forward's memo first


def _forward(t, toks, i, live, perps, memo=None):
    """The slot the side word toks[i] opens, read forward in its clause: (a slot with a market, None) or (None, what else was
    found: ('own', s, e, key, side token) for a word that is no market, ('eng', …) for an English word right after the side word).
    memo: the answers already read from later side words (read() fills it from the end when there are many, 2026-12-04)."""
    side = i
    names = lambda: toks[side][1].lower() in ('long', 'short', 'ape') or perps
    k, passed, first, own, eng, skipped = i + 1, False, True, None, None, 0
    while k < len(toks) and skipped <= 5:
        kind, w = toks[k][0], toks[k][1].lower()
        if kind == 'p':                              # quotes, brackets, $ # @ * ~: passed over ("long $doge", "long (btc)")
            if w in HARD_P or (w in SOFT_P and (passed or own)):
                break
            k += 1
            continue
        if kind == 'h':
            break                                    # an address: never a market, and the rest is another job (a send)
        if kind in ('usd', 'x', 'n') or LEV_W.fullmatch(w):
            passed = True                            # an amount or a leverage ("long about $10 of btc", "long 3x on eth")
            k += 1
            continue
        nxt = toks[k + 1] if k + 1 < len(toks) else None
        if w in HARD_W or (w in ('for', 'into') and toks[side][1].lower() in ('buy', 'sell') and nxt and nxt[0] == 'w' and nxt[1].lower() not in ('me', 'us')):
            break                                    # "sell 10 usdc for sui": SUI is what they get, not the market ("ape into doge" is DOGE)
        if w in SIDES:                               # the side word nearest the market ("…, long sui $10"), but "short sell btc" stays
            if _dir(w) != _dir(toks[side][1]) or toks[side][1].lower() not in ('long', 'short'):   # a short, never a sell that asks
                side = k                             # spot or perps
                if memo is not None and k in memo and not passed and own is None and eng is None and not skipped:
                    # nothing read yet: the rest reads as from side word k itself, but never as "an English word right after the side
                    # word" (first is over) — the same answer, without walking on from every side word of "buy buy buy …" (2026-12-04)
                    hit, other = memo[k]
                    return (dict(hit) if hit else None), (other if other and other[0] == 'own' else None)
            k, first = k + 1, False
            continue
        run = _run(toks, k)
        for n in range(len(run), 0, -1):             # the longest name first: "bank of china", "nikkei 225", "dollar yen"
            if n == 1 and (w in STOP or "'" in w or '’' in w):
                break                                # a lone filler word is no market ("long term", "long it")
            key = [toks[x][1].lower() for x in run[:n]]
            hit = _resolve(key, names(), live)
            if not hit:
                continue
            if hit[0] == 'unknown':                  # a name whose market isn't listed (walrus), or another coin (bitcoin cash)
                own = own or (toks[run[0]][2], toks[run[n - 1]][3], ' '.join(key).replace(' & ', '&'), side)
                k = run[n - 1]
                break
            if own and n == 1 and w in ENGLISH and hit[1] not in MAJORS:
                return None, ('own',) + own          # a word that is no market came first; an everyday word after it is not the market
            s, e = toks[run[0]][2], toks[run[n - 1]][3]
            return dict(_side(t, toks, side), s=s, e=e, word=t[s:e], key=' '.join(key).replace(' & ', '&'), kind=hit[0], sym=hit[1],
                        where='after'), None
        else:
            if w in STOP or w in INTENSE or "'" in w or '’' in w:
                skipped += w not in FILL | LEAD | SOFT | UNIT
            elif w in ENGLISH:                       # "long a little btc", "long isolated eth": an everyday word that names no market
                eng = eng or ((toks[k][2], toks[k][3], w, side) if first else None)
                skipped += 1
            elif not own:                            # no English word and no market: the user's own word ("shiba inu")
                s, e, key = _own(t, toks, k, names(), live)
                own = (s, e, key, side)
                skipped += 1
        k, first = k + 1, False
    return None, own and ('own',) + own or eng and ('eng',) + eng


def _backward(t, toks, i, live, perps):
    """Nothing after the side word: the words right before it ("dogecoin long $10", "open a btc long", "btc: long $10 5x")."""
    names = toks[i][1].lower() in ('long', 'short', 'ape') or perps
    k = i - 1
    while k >= 0 and toks[k][0] == 'p' and toks[k][1] not in HARD_P and (toks[k][1] not in SOFT_P or (toks[k][1] == ':' and k == i - 1)):
        k -= 1                                       # "$btc long", "(btc) long", "btc: long"
    back = []
    while k >= 0 and toks[k][0] in ('w', 'n') and len(back) < 4:
        back.insert(0, k)
        k -= 1
    for n in range(len(back), 0, -1):
        part = back[-n:]
        if toks[part[0]][0] != 'w' or toks[part[0]][1].lower() in STOP | SIDES:
            continue
        key = [toks[x][1].lower() for x in part]
        hit = _resolve(key, names, live)
        if hit and hit[0] != 'unknown':
            s, e = toks[part[0]][2], toks[part[-1]][3]
            return dict(_side(t, toks, i), s=s, e=e, word=t[s:e], key=' '.join(key).replace(' & ', '&'), kind=hit[0], sym=hit[1], where='before')
    return None


def _dir(w):
    return 'short' if w.lower() in ('short', 'sell') else 'long'


def _side(t, toks, k):
    return {'side': toks[k][1].lower(), 'side_s': toks[k][2], 'side_e': toks[k][3]}


def read(text):
    """The market slot of an order sentence: {'side' (the side word nearest the market, lower case), 'side_s', 'side_e' (where it
    stands), 's', 'e', 'word' (as typed), 'key' (its words in lower case, as the name table holds them: "s&p-500" -> "s&p 500"), 'sym',
    'kind', 'where'} or None (no side word, nothing in the slot). kind: 'name' / 'ticker' (sym is the market), 'ambiguous', 'currency'
    (sym is its pair), 'coin', 'unknown'."""
    t = str(text or '')
    if not SIDE_RE.search(t):
        return None
    try:
        live = af_markets()
    except Exception:
        return None                                  # the market list can't be read: nothing is called "not a market"
    toks = _toks(t)
    perps = bool(PERPS_RE.search(t))
    found, memo = [], {}
    sides = [i for i, x in enumerate(toks) if x[0] == 'w' and x[1].lower() in SIDES]
    if len(sides) > _MEMO_FROM:                      # many side words ("buy buy buy …"): each one's answer read once, from the end
        for i in reversed(sides[1:]):
            try:
                memo[i] = _forward(t, toks, i, live, perps, memo)
            except Exception:                        # read in turn below, as before
                pass
    for i in sides:
        hit, other = memo[i] if i in memo else _forward(t, toks, i, live, perps, memo)
        if not hit and not (other and other[0] == 'own'):
            hit = _backward(t, toks, i, live, perps) or hit
        if hit:
            return hit                               # the first side word that names a market ("for the long haul, short eth $5")
        if other:
            found.append(other)
    other = next((x for x in found if x[0] == 'own'), None) or next(iter(found), None)
    if not other:
        return None
    _, s, e, key, side = other
    kind = 'coin' if ' ' not in key and ckey(t[s:e]) else 'unknown'
    return dict(_side(t, toks, side), s=s, e=e, word=t[s:e], key=key, kind=kind, sym=None, where='after')


def sym_of(r):
    """The market a slot (read()) lets an order be built on: one market, named plainly. A name that means two things (spx, oil,
    bp, chip) or a currency alone (yen) is none: Kivy asks which (2026-11-26), it never trades one silently."""
    return r['sym'] if r and r['kind'] in ('name', 'ticker') else None


def sym(text):
    """The market an order may be built on (None: the slot names none, or a word that is no market)."""
    return sym_of(read(text))


def blank(text, sl=None):
    """text with the numbers of the order's market name blanked (same length, so positions still fit): "long nikkei     usdc 2x" —
    a market's name holds no amount ("nikkei 225", "spx 6900", "us 500"), while its words stay ("sui 10" is still 10 SUI). sl: the
    slot already read (read(text)); text as it is when its slot names no market."""
    t = str(text or '')
    sl = read(t) if sl is None else sl
    return t[:sl['s']] + re.sub(r'\d', ' ', t[sl['s']:sl['e']]) + t[sl['e']:] if sl and sl['kind'] in _MARKET else t


# ── Names from the other reader modules. The readers call each other in a cycle, so these imports come last: by the time any
#    module reads this one, all of this module's own code is defined (the tests' S.name = fake reaches them, kivy.seam). ──
from .marketnames import AMBIGUOUS, CURRENCY_ONLY, MARKET_NAMES, NOT_A_MARKET  # noqa: E402
from .perps import af_markets, chart_symbol  # noqa: E402
from .chainreads import ckey  # noqa: E402
from .intent import ENGLISH  # noqa: E402
