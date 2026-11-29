"""An order's size, as the ONE amount reader (kivy/amounts.py) reads it (2026-11-26, item 2 of the recommendations).

The two order readers (parse_trade in kivy/perps.py, and the short form "long sui $10 3x" in server.py) found the size with
their own number patterns, and those took numbers that belong to something else: "short nasdaq-100 $4 2x" built a $100 order,
"long spx 6900 $10" a $6,900 one, "long eth 3 $10" a $3 one, and "long nasdaq 100 2x" (no size at all) a $100 one. The shared
reader already reads all of these right, so it decides:

  checked(text, usd, at, slot)   the size an order reader found, kept when the amount reader sees it as a dollar amount ($10,
                       10 usd, 10 usdc), or as any amount when no dollar amount is typed ("long sui 10"); otherwise the ONE dollar
                       amount typed; otherwise None: ask how big. A number inside the order's market slot ("nikkei 225", "spx 6900",
                       "us 500"), or in a step before the order ("lend 5 usdc on navi then long sui $10"), is never the size.
  how_big(...)         the "How big should the order be?" card (moved out of server.py, where only the short form had it).
"""
# How it runs: imported by kivy/perps.py (parse_trade) and site/server.py (the order readers of widget_reply_raw). Pure text, no state.
# Like amounts.py it is imported at the top of perps.py, before the other reader modules exist, so marketask's plain() is fetched
# when how_big runs.
import re
from . import amounts as AM

# a step before the order ends at "then", at a sentence end, or at an "and" right before the order ("put 5 usdc on af and long sui
# $10"); never at an "and" inside the order ("with $10 and 3x leverage, long btc")
_CLAUSE_RE = re.compile(r'(?i)\bthen\b|(?<!\d)[.;!?](?!\d)|\band(?=\s+(?:(?:then|also|now|go|open|a|an)\s+)*(?:long|short|buy|sell|ape)\b)')


def checked(text, usd, at=None, slot=None):
    """The order's $ size: usd (what the order reader found in text) when the amount reader sees it as a dollar amount — "$10",
    "10 usd" or "10 usdc" ("short sol 10 usdc 2x target $100" is $10: a $ figure elsewhere never replaces it) — or as any amount
    when no dollar amount is typed ("long sui 10"); else the ONE dollar amount typed ("short nasdaq-100 $4 2x" is $4, "long eth 3
    $10" is $10); else None — ask how big ("long nasdaq 100 2x": the 100 is the index's name, never a size; two other dollar
    amounts: which?). at: where usd starts in text; slot: the order's market slot (marketslot.read(text)). A number inside it ("long
    nikkei 225 usdc 2x") is no size and no amount, and so is one in a step before the order's own clause ("lend 5 usdc on navi then
    long sui $10" is a $10 order). A size of 0 (none found) comes back as it is."""
    if not usd:
        return usd
    usd, t, cs = float(usd), str(text or ''), 0
    if slot and slot.get('sym'):
        if at is not None and slot['s'] <= at < slot['e']:
            return None
        t = t[:slot['s']] + re.sub(r'\d', ' ', t[slot['s']:slot['e']]) + t[slot['e']:]   # its words stay: "sui 10" is still 10 SUI
        cs = max([m.end() for m in _CLAUSE_RE.finditer(t[:slot['side_e']])] or [0])     # where the order's own clause starts
        if any(a['s'] >= slot['side_s'] and (a['kind'] == 'usd' or (a['kind'] == 'units' and a.get('coin') == 'USDC')) for a in AM.amounts(t)):
            cs = max(cs, slot['side_s'])             # a dollar size in the order's own words: an amount before them is never its size, whatever
            # stands between ("i have 50 usdc, long sui $10", "lend 50 usdc on navi, next long sui $10" was a $50 order; review 2026-11-28)
    same = lambda v: abs(float(v) - usd) <= 1e-9 * max(1.0, usd)
    ams = [a for a in AM.amounts(t) if a['s'] >= cs]
    dollars = list(dict.fromkeys(a['v'] for a in ams if a['kind'] == 'usd' or (a['kind'] == 'units' and a.get('coin') == 'USDC')))
    if (at is None or at >= cs) and (any(same(v) for v in dollars) or (not dollars and any(same(a['v']) for a in ams))):
        return usd
    return dollars[0] if len(dollars) == 1 else None


def how_big(sym, side, lev=0, price=0):
    """No size given, or none Kivy can read: ask how big, with quick picks — "All my perps USDC" is one of them, the whole free
    margin is never sized silently (review P-6, 2026-10-29; the owner's 2026-10-23 rule) — and the market view one tap away. A limit price
    typed with the order stays on every pick ("long btc 3x at $95000"). Each pick names the market as an order names it once picked
    ("long spx6900 $5": the ticker SPX would ask which one again)."""
    from .marketask import plain
    sd, lx, ps = side, (' %gx' % float(lev) if lev else '') + (' at %s' % AM._plain(price) if price else ''), plain(sym)
    return {'text': 'How big should the %s %s be?' % (sym, sd),
            'widget': {'type': 'choose', 'options': [
                {'label': '$5 order', 'sub': '%s %s%s' % (sd, sym, lx), 'ask': '%s %s $5%s' % (sd, ps, lx)},
                {'label': '$10 order', 'sub': '%s %s%s' % (sd, sym, lx), 'ask': '%s %s $10%s' % (sd, ps, lx)},
                {'label': 'All my perps USDC', 'sub': 'biggest order your perps balance allows', 'ask': '%s %s for max usdc%s' % (sd, ps, lx)},
                {'label': 'See the %s market first' % sym, 'sub': 'chart, order book and trades', 'ask': '%s market' % sym}]}}
