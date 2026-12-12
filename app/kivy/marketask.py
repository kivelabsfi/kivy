"""What Kivy says when an order's market slot is not one plain market (2026-11-26, item 2 of the recommendations).

  which(msg)   an order on a name that means two things (2026-11-26: it ASKS which one, never trades it silently): "spx" is
               SPX6900, a memecoin, on Aftermath, not the S&P 500 (that is US500); "bp" is Backpack's token, not BP plc; "chip" is
               USD.AI's token; "oil" is WTI or Brent. A currency alone ("long yen") asks which way: Aftermath lists it against the
               dollar (USDJPY rises when the yen falls). Each choice is the user's own sentence with the market said plainly (and
               its side word as long / short), so the size, leverage and the rest stay as typed, and it is never asked again.
  refuse(msg)  an order whose market slot (kivy/marketslot.py) holds a word that is no market Kivy trades: the user's own word,
               said back whole ("SHIBA INU isn't one of the perps markets I can trade" — it said "SHIBA", and "ON" for "go long
               on dogecoin"), with "Did you mean DOGE (Dogecoin)?" only for a near miss: a choice, never an order built from a
               guess. The other buttons say what they open (a chart), never "Long BTC".
  reply(msg)   what widget_reply answers for an order the readers could not build: which(), else refuse() (None: nothing here).
  near(word)   the listed market a mistyped name is close to ("dogecoins" -> DOGE, "chainlnk" -> LINK), or None.
  named(sym) / plain(sym)   a market as Kivy says it ("DOGE (Dogecoin)") / as an order names it once picked ("spx6900").
"""
# How it runs: imported by site/server.py (widget_reply, where an order no reader could build is answered) and kivy/wordings.py
# (deposit then trade). Pure text plus the live market list (af_markets, cached an hour). The other reader modules are imported
# at the END (they import each other in a cycle; see the note there).
import re
from .closest import close_matches

# a size or a leverage typed: the sentence is an order ("0x" is the start of an address, never a leverage: "a short 0x hex")
SIZED_RE = re.compile(r'\$\s*\d|\d\s*(?:\$|usd\b|usdc\b)|(?<![\w.])(?!0x)\d+(?:\.\d+)?\s*x\b', re.I)
LEAD_RE = re.compile(r'^\s*(?:go\s+)?(?:long|short)\b', re.I)                 # the order's side word starts the message
MAJORS = ('BTC', 'ETH', 'SOL', 'SUI')
# the order and nothing else once the market's word is taken out: "long spx", "short the oil", "spx long", "i want to long oil"
BARE_RE = re.compile(r"\s*(?:(?:please|pls|ok|okay|so|now|kivy)[\s,]+)*(?:i\s+(?:want|wanna|would\s+like)\s+to\s+|let'?s\s+)?(?:open\s+(?:a\s+)?|go\s+)?"
                     r"(?:long|short|ape|buy|sell)(?:\s+(?:on|in|into))?(?:\s+(?:the|some))?\s*(?:perps?|position|please|pls|now)?\s*[?.!]*\s*", re.I)


def plain(sym):
    """How an order names a market once picked: its ticker, or a name that means only it where the ticker means two things
    ("spx6900" for SPX, which also reads as the S&P 500)."""
    return PLAIN.get(sym, sym)


def named(sym):
    """A market as Kivy says it: its ticker and, where they add something, its words ("DOGE (Dogecoin)", "SUI")."""
    return sym + (' (%s)' % market_words(sym) if market_words(sym) else '')


def near(word):
    """The listed market a mistyped name is close to, or None. Short words (under 4 letters), real English words ("real" is no typo
    of Pearl), names that mean two things and a currency alone are never guessed at."""
    w = ' '.join(str(word or '').lower().split())
    if len(w) < 4 or all(x in ENGLISH for x in w.split()):
        return None
    try:
        live = set(af_markets())
    except Exception:
        return None
    names = {n: s for n, s in MARKET_NAMES.items() if s in live and n not in AMBIGUOUS and n not in CURRENCY_ONLY}
    hit = close_matches(w, list(names) + [s.lower() for s in live], n=1, cutoff=0.8)
    return (names.get(hit[0]) or hit[0].upper()) if hit else None


def _order(t, sl):
    """The sentence is an order: a size or a leverage typed, a number after the market's word ("long spx with 10"), or nothing but
    the order itself ("long spx") — never a remark ("i'm long oil since monday")."""
    return bool(SIZED_RE.search(t) or re.search(r'\d', t[sl['e']:]) or BARE_RE.fullmatch(t[:sl['s']] + t[sl['e']:]))


def which(msg, prefix=''):
    """The choice for an order whose market slot holds a name that means two things, or a currency alone; None otherwise. prefix:
    what each choice's sentence starts with (deposit then trade: "deposit 20 usdc to perps and ")."""
    t = str(msg or '')
    sl = MKTSLOT.read(t)
    if not sl or sl['kind'] not in ('ambiguous', 'currency') or not _order(t, sl):
        return None
    try:
        live = set(af_markets())
    except Exception:
        return None
    side = 'short' if sl['side'] in ('short', 'sell') else 'long'   # "sell oil $5 2x" asks between two shorts
    other = 'long' if side == 'short' else 'short'
    bare = not (SIZED_RE.search(t) or re.search(r'\d', t[sl['e']:]))

    def say(sym, new_side=None):                       # the user's sentence with the market said plainly and its side word as long / short;
        if bare:                                       # nothing else typed: the plain order ("long WTI"; "long the WTI" is no wording Kivy builds)
            return prefix + '%s %s' % (new_side or side, plain(sym))
        a, b = sorted([(sl['s'], sl['e'], plain(sym)), (sl['side_s'], sl['side_e'], new_side or side)])   # the slot's own side word, as long / short:
        # "buy spx6900 $10" is no perps order ("buy dogecoin" stays what it was), "long spx6900 $10" is the one the choice says
        return prefix + t[:a[0]] + a[2] + t[a[1]:b[0]] + b[2] + t[b[1]:]
    if sl['kind'] == 'currency':
        pair, cur = sl['sym'], CURRENCY_ONLY[sl['key']]
        if pair not in live:
            return None
        up, down = 'gains if the %s rises' % cur, 'gains if the %s falls' % cur
        return {'text': 'Aftermath trades the %s against the dollar, as %s (%s): it rises when the %s falls. Which order?' % (cur, pair, market_words(pair), cur),
                'widget': {'type': 'choose', 'options': [
                    {'label': '%s %s' % (other.title(), pair), 'sub': up if side == 'long' else down, 'ask': say(pair, other)},
                    {'label': '%s %s' % (side.title(), pair), 'sub': down if side == 'long' else up, 'ask': say(pair)}]}}
    syms, note = AMBIGUOUS[sl['key']]
    opts = [{'label': '%s %s' % (side.title(), x), 'sub': market_words(x) or x, 'ask': say(x)} for x in syms if x in live]
    if not opts:
        return None
    return {'text': note + (' Which one should the order be on?' if len(opts) > 1 else ' Is that the one you mean?'),
            'widget': {'type': 'choose', 'options': opts + [{'label': 'All markets', 'sub': 'search the perps markets', 'ask': 'market'}]}}


def refuse(msg):
    """The answer for an order whose market slot names no market Kivy trades, or None. Only an order (a size or a leverage typed);
    a side word that starts the message is answered whatever the word (as before), one inside a sentence only for a word that is
    no common English word ("based on the data, short cardano $10" — never "how long until …"). A Kivy coin with no perps market
    (DEEP, WAL) is left to the rest of the chat, as before."""
    t = str(msg or '')
    sl = MKTSLOT.read(t)
    if not sl or sl['kind'] != 'unknown' or sl['side'] not in ('long', 'short') or not SIZED_RE.search(t):
        return None
    word, side = sl['word'], sl['side']
    if not LEAD_RE.match(t) and all(w in ENGLISH for w in word.lower().split()):
        return None
    hit = near(word)
    if hit:
        return {'text': "%s isn't one of the perps markets I can trade. Did you mean %s?" % (word.upper(), named(hit)),
                'widget': {'type': 'choose', 'options': [
                    {'label': '%s %s' % (side.title(), hit), 'sub': market_words(hit) or 'perps', 'ask': t[:sl['s']] + plain(hit) + t[sl['e']:]},
                    {'label': 'All markets', 'sub': 'search the perps markets', 'ask': 'market'}]}}
    return {'text': "%s isn't one of the perps markets I can trade. Pick one of these, or open the market list." % word.upper(),
            'widget': {'type': 'choose', 'options': [{'label': '%s chart' % x, 'sub': 'perps', 'ask': 'chart %s' % x} for x in MAJORS]
                       + [{'label': 'All markets', 'sub': 'search the perps markets', 'ask': 'market'}]}}


def reply(msg):
    """What widget_reply says for an order sentence no reader could build: which market (a name that means two things, a
    currency alone), a market slot that is no market, or None."""
    return which(msg) or refuse(msg)


# ── Names from the other reader modules. The readers call each other in a cycle, so these imports come last: by the time any
#    module reads this one, all of this module's own code is defined (the tests' S.name = fake reaches them, kivy.seam). ──
from .marketnames import AMBIGUOUS, CURRENCY_ONLY, MARKET_NAMES, PLAIN, market_words  # noqa: E402
from .perps import af_markets  # noqa: E402
from .intent import ENGLISH  # noqa: E402
from . import marketslot as MKTSLOT  # noqa: E402
