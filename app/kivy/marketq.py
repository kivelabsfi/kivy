"""The market a question names (chart, price, funding, max leverage, a position), read through the one name table (2026-11-27).

"chart dogecoin" answered "Which chart?"; "dogecoin funding rate", "max leverage on dogecoin", "price of dogecoin" and "my dogecoin
position" went to the AI; "close my dogecoin position" said there were no positions at all. Those readers knew tickers and a few names
(chart_symbol), while an order's market slot reads the one table (kivy/marketnames.py). Each reader hands in its question's words; what
is left once they and the fillers are out is the question's market slot, read with the order rules (kivy/marketslot.py,
kivy/marketask.py): a name in the table or a ticker is that market; a name that means two things (spx, bp, chip, oil) asks which, each
choice the same question on one market; an everyday word never matches; a near miss is only a "Did you mean …?", never an answer from a
guess. A slot that holds anything else (two markets, other words) is no slot: the reader goes on as before.
  read(text, own, strict)   the slot of text once the words in own (the reader's) and the fillers are out: {'kind', 'sym', 'key',
                    'word', 's', 'e'} — kind 'name' / 'ticker' (sym is the market; a currency alone is its pair), 'ambiguous', or 'near'
                    (sym is the market the word is close to); s / e: where the slot stands in text — or None. strict (a position or a
                    close): a word that says which position ("my net position") or a currency that is an English word read as one ("the
                    position i won") names no market; "my won position", "my yen short" name theirs.
  sym(found)        the market a question may be answered on: a name or a ticker, else None.
  amb(word)         a word that means two things ("spx") as a slot for ask(): the readers' ticker fallbacks ask it too.
  ask(found, say)   the choice for a slot that is no plain market (say(word) is the question on one market, said as an order names it
                    once picked: "spx6900", never the ticker that asks again), or None for a plain one.
  chart(word)       "chart X" (server.py's chart reader, moved here): the live chart, the choice, or what Kivy has charts for.
"""
# How it runs: imported by site/server.py (the "chart X" reader), kivy/situations.py (charts, funding), kivy/wordings.py (max
# leverage), kivy/journeys.py (prices) and kivy/perps.py (close / stop-loss on a position, "my X position"). Pure text plus the live
# market list (af_markets, cached an hour). The other reader modules are imported at the END (they import each other in a cycle).
import re

# words no question names a market with ("what is the funding rate on dogecoin right now"), and the pronouns of a question
FILL = {'the', 'a', 'an', 'my', 'me', 'i', 'you', 'your', 'can', 'could', 'would', 'will', 'please', 'pls', 'plz', 'show', 'see', 'give', 'tell',
        'check', 'view', 'look', 'let', 'get', 'what', 'whats', "what's", 'is', 'are', 'was', 'of', 'for', 'on', 'in', 'at', 'to', 'and', 'now',
        'today', 'current', 'currently', 'right', 'rn', 'atm', 'just', 'it', 'its', 'that', 'this', 'them', 'there', 'here', 'about', 'how',
        'much', 'like', 'do', 'does', 'kivy', 'hey', 'hi', 'ok', 'okay', 'so', 'thanks', 'thx', 'perps', 'perp', 'perpetual', 'perpetuals',
        'futures', 'market', 'aftermath', 'moment', 'pair', 'live', 'up', 'pull', 'open', 'bring'}
# words that say which position, never a market, in a close or "my X position" ("my net position", "close my biggest position")
POS_WORDS = {'net', 'total', 'overall', 'whole', 'entire', 'biggest', 'largest', 'smallest', 'oldest', 'newest', 'latest', 'last', 'first', 'only',
             'current', 'best', 'worst', 'losing', 'winning', 'main', 'other', 'old', 'new'}
_TOK = re.compile(r"[A-Za-z0-9&][A-Za-z0-9&.]*(?:['’][A-Za-z]{1,2})?")
_NUM = re.compile(r'^\d+(?:\.\d+)?%?$')
_GLUE = re.compile(r'^[\s\-/]*$')                     # "nasdaq-100", "s & p 500": one name


def _norm(w):
    w = re.sub(r"['’](?:s|d|ll|re|ve)?$", '', w.lower()).rstrip('.')
    return w


def read(text, own=(), strict=False):
    """The question's market slot in text (see the module note), or None."""
    t = str(text or '')
    toks = [(m.group(0), m.start(), m.end()) for m in _TOK.finditer(t)]
    out = lambda w: _norm(w) in FILL or _norm(w) in own

    def of_name(k):                                  # a number right after a market's word ("nasdaq 100", "us 500"), never an amount
        w, s, _ = toks[k]                            # or a price ("close 50% of …", "stop loss at 0.8")
        return k > 0 and bool(_GLUE.match(t[toks[k - 1][2]:s])) and not _NUM.match(toks[k - 1][0]) and not out(toks[k - 1][0])
    keep = [k for k, (w, _, _) in enumerate(toks) if not out(w) and (not _NUM.match(w) or of_name(k))]
    if not keep or any(b - a != 1 or not _GLUE.match(t[toks[a][2]:toks[b][1]]) for a, b in zip(keep, keep[1:])) or len(keep) > 6:
        return None                                  # nothing left, or words apart (two markets, other words): no slot
    s, e = toks[keep[0]][1], toks[keep[-1]][2]
    words = [_norm(toks[k][0]) for k in keep]
    if not any(re.search(r'[a-z]', w) for w in words):
        return None                                  # numbers only ("close 50%"): no market said
    key = ' '.join(words).replace(' & ', '&')         # "s & p 500" is the table's "s&p 500"
    if strict and (key in POS_WORDS or key in CURRENCY_ONLY and key in ENGLISH and re.search(r"(?i)\b(?:i|we|you|they|he|she|it|that|which|who)\s*$", t[:s])):
        return None                                  # "close the position i won": the verb, never the Korean won; "my won / yen position" is the market
        # (review 2026-11-28: "close my yen short" closed a SUI long)
    hit = _find(key, words)
    return dict(hit, key=key, word=t[s:e], s=s, e=e) if hit else None


def _find(key, words):
    """What a slot's words name, with the order rules: (kind, sym) as a dict, or None."""
    try:
        live = set(af_markets())
    except Exception:
        return None                                  # the market list can't be read: nothing is named, nothing is guessed
    if key in AMBIGUOUS:
        return {'kind': 'ambiguous', 'sym': None}
    if key in NOT_A_MARKET:
        return None                                  # "bitcoin cash" is no BTC
    if key in MARKET_NAMES:
        return {'kind': 'name', 'sym': MARKET_NAMES[key]} if MARKET_NAMES[key] in live else None   # walrus / deepbook: no perps market
    if len(words) <= 2:
        s = chart_symbol(''.join(words))             # a ticker ("doge", "us 500") or a name read on any word
        if s:
            return {'kind': 'ticker', 'sym': s}
    if ckey(key) or lend_token(key) or _mk_of(key):
        return None                                  # Kivy's own coins and lending markets are never a mistyped perps market ("my navi position")
    near = MARKETASK.near(key)                       # never a short word or an everyday English word ("real" is no Pearl)
    return {'kind': 'near', 'sym': near} if near else None


def amb(word):
    """A word that is a name meaning two things ("spx" in "is funding positive on spx right now") as a slot for ask(), or None: a
    reader that falls back to a ticker anywhere in the sentence asks it too, never answers one of the two (review 2026-11-28)."""
    w = _norm(str(word or ''))
    return {'kind': 'ambiguous', 'sym': None, 'key': w, 'word': word, 's': 0, 'e': len(word)} if w in AMBIGUOUS else None


def sym(found):
    """The market a question may be answered on, or None (no slot, a name that means two things, a near miss)."""
    return found['sym'] if found and found['kind'] in ('name', 'ticker') else None


def ask(found, say):
    """The choice for a slot that is no plain market; None when it is one (or there is none)."""
    if not found or found['kind'] in ('name', 'ticker'):
        return None
    try:
        live = set(af_markets())
    except Exception:
        return None
    more = {'label': 'All markets', 'sub': 'search the perps markets', 'ask': 'market'}
    if found['kind'] == 'near':
        x = found['sym']
        return {'text': "%s isn't one of the perps markets I can trade. Did you mean %s?" % (found['word'].upper(), MARKETASK.named(x)),
                'widget': {'type': 'choose', 'options': [{'label': x, 'sub': market_words(x) or 'perps', 'ask': say(MARKETASK.plain(x))}, more]}}
    syms, note = AMBIGUOUS[found['key']]
    opts = [{'label': x, 'sub': market_words(x) or x, 'ask': say(MARKETASK.plain(x))} for x in syms if x in live]
    if not opts:
        return None
    return {'text': note + (' Which one do you mean?' if len(opts) > 1 else ' Is that the one you mean?'), 'widget': {'type': 'choose', 'options': opts + [more]}}


def chart(word):
    """server.py's "chart X" / "X chart" (CHART_RE): the live chart of the market X names — a full name too ("chart dogecoin") —, the
    choice when X means two things or is a near miss, or what Kivy has charts for."""
    found = read(word)
    a = ask(found, lambda x: 'chart %s' % x)
    if a:
        return a
    s = sym(found) or chart_symbol(word)
    if not s:
        return {'text': "I don't have a chart for that. Try BTC, ETH, SUI, SOL, gold, AAPL, TSLA, NVDA or US500."}
    img = None
    try:
        img = perp_market(s).get('image')
    except Exception:
        pass
    return {'text': 'Live %s / USD chart (Aftermath perps price).' % s, 'widget': {'type': 'chart', 'symbol': s, 'tf': '15m', 'image': img}}


# ── Names from the other reader modules. The readers call each other in a cycle, so these imports come last: by the time any
#    module reads this one, all of this module's own code is defined (the tests' S.name = fake reaches them, kivy.seam). ──
from .marketnames import AMBIGUOUS, CURRENCY_ONLY, MARKET_NAMES, NOT_A_MARKET, market_words  # noqa: E402
from .intent import ENGLISH  # noqa: E402
from .perps import af_markets, chart_symbol, perp_market  # noqa: E402
from .chainreads import ckey  # noqa: E402
from .lending import lend_token  # noqa: E402
from .situations import _mk_of  # noqa: E402
from . import marketask as MARKETASK  # noqa: E402
