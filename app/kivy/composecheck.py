"""The compose builder's answer against the request, piece by piece, before its guard is made (review K-1, 2026-10-30; amounts
2026-11-26). /api/tx/compose builds the guard and check 2's expectations from the builder's plan, so that plan must be what the
request asked for, never only the builder's word: a plan that differs in a send's address, a lending market, a coin type,
decimals or an amount is refused (the route answers 502 and hands out nothing), never corrected. Check 1 and check 2 then judge the transaction
against the request, not against the builder's own numbers.

Amounts (item 12 of the 2026-11-26 recommendations — the part of K-1 still open; /api/tx/sendmany has had it since 10-30):
- a piece of a set number of coins ('units') is exactly that, give or take ROOM base units of float rounding;
- a share ('frac') is that share of the coin in hand, rounded down as the builder rounds it;
- the last exact piece may be cut by the builder's documented trim (builder/compose.ts trimDust: when a withdrawal hands back
  a hair less than asked, by at most 0.1% of the pieces);
- in a split into several coins, "the rest" is what the other pieces leave of the coin in hand.
The coin in hand is worked out the way buildCompose does it: the start — the wallet amount asked; each withdrawal, never more
than asked ("all" of a position is the builder's figure); the perps margin, never more than asked; the dust sweep's minimum —
plus the wallet top-up asked; or, after a swap, that swap's guaranteed minimum. Whether a swap's minimum is right is NOT judged
here: that needs Kivy's own price (plan-first B, a later step)."""
# How it runs: imported by site/server.py; /api/tx/compose calls mismatch() once the builder answered, before the guard is made.
# Test: tests/test_composeamounts_20261126.py (a lying builder, one field at a time) and tests/fable1030/test_k1_guard_source.py.
import math
import re

from .chainreads import base_units, cinfo, ecoins, plain_num
from .policy import normaddr, type_key

SINKS = ('lend', 'send', 'keep', 'perps')
ROOM = 2                                             # base units of float rounding on one piece (/api/tx/sendmany allows 1)


def mismatch(src, swaps, clean, fan, cplan, out):
    """'' when the builder's plan `cplan` (and the final coin in its answer `out`) is the request — src, swaps and clean as the
    route checked them; fan = a split into several coins — else what differs, for the journal line. Never raises: a plan that
    can't be read differs."""
    try:
        return fields(src, swaps, clean, fan, cplan, out) or amounts(src, swaps, clean, fan, cplan, out)
    except Exception as exc:
        return 'a plan that could not be read (%s)' % type(exc).__name__


def fields(src, swaps, clean, fan, cplan, out):
    """Each send goes to the address the route checked, each lend to the market asked, and the final coin is Kivy's own type with
    its own decimals — the guard and check 2 are built from these (review K-1, 2026-10-30; moved here from server.py unchanged on
    2026-11-26, its asserts written as returns; the market check added that day)."""
    nt = type_key
    fin_k = swaps[-1]['to'] if swaps else src['coin']
    if [normaddr(p.get('to')) for p in cplan if p['op'] == 'send'] != (
            [normaddr(k['to']) for k in clean if k['op'] == 'send'] if fan else      # a split keeps the steps in order
            [normaddr(k['to']) for k in clean if k['op'] == 'send' and 'rest' not in k['amount']] + [normaddr(k['to']) for k in clean if k['op'] == 'send' and 'rest' in k['amount']]):
        return 'a send address'
    # each lend goes to the market asked: check 2 expects the deposit where the plan says it went (2026-11-26; a split's markets were
    # already compared, step by step, in the route)
    if [p.get('market') for p in cplan if p['op'] == 'lend'] != [k.get('market') for k in clean if k['op'] == 'lend' and (fan or 'rest' not in k['amount'])] + \
            ([] if fan else [k.get('market') for k in clean if k['op'] == 'lend' and 'rest' in k['amount']]):
        return 'a lending market'
    if fan:                                          # each split send / keep: its coin's own type and decimals, from Kivy's list (review 11-08 C-4)
        ok_c = lambda p: p.get('coin') in ecoins() and nt(p.get('type')) == nt(cinfo(p['coin'])['type']) \
            and int(p.get('dec') if p.get('dec') is not None else -1) == int(cinfo(p['coin'])['decimals'])
        if not all(ok_c(p) if (p['op'] == 'send' or p.get('coin') in ecoins()) else True   # a send: always a listed coin
                   for p in cplan if p['op'] in ('send', 'keep', 'perps')):
            return 'the coin type or decimals of a split piece'
    else:
        if (swaps or src['op'] != 'withdraw') and fin_k in ecoins():   # a lent coin's label can name another type (WBTC): its decimals only
            if nt(out.get('final_type')) != nt(cinfo(fin_k)['type']):
                return 'the final coin type'
        known = next((int(x['decimals']) for x in ecoins().values() if nt(x['type']) == nt(out.get('final_type'))), None)
        if not (re.match(r'^0x[0-9a-fA-F]+::\w+::\w+$', str(out.get('final_type') or '')) and known in (None, int(out.get('final_dec') or 0))):
            return 'the final coin decimals'
    return ''


def units(x, dec):
    """A plan amount (coins, a float) in base units, rounded down like base_units."""
    return base_units(plain_num(float(x)), dec)


def trim(wants, E):
    """builder/compose.ts trimDust on the request's own pieces: when the exact pieces add up to at most 0.1% more than the coin in
    hand, the last one gives up the difference. wants: the exact pieces in base units, in order (changed in place)."""
    total = sum(wants)
    short = total - E
    if short > 0 and wants and short * 1000 <= total and wants[-1] - short > 0:
        wants[-1] -= short


def amounts(src, swaps, clean, fan, cplan, out):
    """'' when every piece of the plan has the size the request asked for (the module note says how), else which one differs."""
    heads = [p for p in cplan if p['op'] == src['op']]
    plus = [p for p in cplan if p['op'] == 'plus']
    d0 = int(cinfo(src['coin'])['decimals']) if src['coin'] in ecoins() else \
        next((int(p['dec']) for p in cplan if p['op'] in SINKS and p.get('coin') == src['coin'] and p.get('dec') is not None), 9)
    # 1. the start: what the request fixed, the builder may not exceed
    if src['op'] == 'wallet' and (len(heads) != 1 or abs(units(heads[0]['amount'], d0) - units(src['amount'], d0)) > ROOM):
        return 'the starting amount'
    if src['op'] == 'withdraw':
        asked = [src['amount']] + [x['amount'] for x in src.get('more') or []]
        if len(heads) != len(asked) or any(a != 'all' and units(h['amount'], d0) > units(a, d0) + ROOM for h, a in zip(heads, asked)):
            return 'a withdrawal larger than asked'
    if src['op'] == 'perps_out' and (len(heads) != 1 or (src['amount'] != 'all' and units(heads[0]['amount'], 6) > units(src['amount'], 6) + ROOM)):
        return 'a perps withdrawal larger than asked'
    if bool(plus) != bool(src.get('plus')) or (plus and abs(units(plus[0]['amount'], d0) - units(src['plus'], d0)) > ROOM):
        return 'the wallet top-up'
    # 2. the coin in hand, in base units of its coin (buildCompose's h.est): a split cuts the start coin; otherwise the pieces are
    # of the final coin, in the decimals the route builds the guard with (fields() held them to Kivy's list)
    d = d0 if fan else int(out.get('final_dec') or 0)
    legs = [p for p in cplan if p['op'] == 'swap']
    if swaps and not fan:
        E = units(legs[-1]['min'], d)                 # after a swap: its guaranteed minimum
    elif src['op'] == 'wallet':
        E = units(src['amount'], d)
    elif src['op'] == 'withdraw':
        E = int(math.floor(sum(float(h['amount']) for h in heads) * 10 ** d * 0.9999)) - 1   # a hair below: rounding and interest
    elif src['op'] == 'perps_out':
        E = int(math.floor(float(heads[0]['amount']) * 1e6))
    else:                                            # the dust sweep: its swaps' minimum
        E = units(heads[0]['min'], d)
    if not (swaps and not fan) and src.get('plus'):
        E += units(src['plus'], d)
    want = lambda k: units(k['amount']['units'], d) if 'units' in k['amount'] else int(math.floor(E * k['amount']['frac'])) if 'frac' in k['amount'] else None
    rows = [p for p in cplan if p['op'] in SINKS]
    # 3. every piece against the request
    if fan:                                          # one split: each piece in the start coin — its swap's input, or the piece itself
        wants = [want(k) for k in clean]
        fixed = [w for w in wants if w is not None]
        trim(fixed, E)
        it = iter(fixed)
        wants = [next(it) if w is not None else None for w in wants]
        wants = [w if w is not None else E - sum(fixed) for w in wants]
        kc = lambda k: k['coin'] if k['op'] == 'send' else k['to']
        got, j = [], 0
        for i, k in enumerate(clean):
            if kc(k) == src['coin']:
                got.append(units(rows[i]['amount'], d))
            else:
                got.append(units(legs[j]['in'], d))
                j += 1
        if len(rows) != len(clean) or j != len(legs):
            return 'the number of pieces'
        for i, (g, w) in enumerate(zip(got, wants)):
            if abs(g - w) > ROOM * (1 if 'rest' not in clean[i]['amount'] else len(clean)):
                return 'the amount of piece %d of the split' % (i + 1)
        return ''
    fx = [k for k in clean if 'rest' not in k['amount']]
    fr = [p for p in rows if not p.get('rest')]
    if len(fr) != len(fx):
        return 'the number of exact pieces'
    wants = [want(k) for k in fx]
    trim(wants, E)
    for i, (p, w) in enumerate(zip(fr, wants)):
        if p.get('amount') is None or abs(units(p['amount'], d) - w) > ROOM:
            return 'the amount of step %d' % (i + 1)
    if sum(units(p['amount'], d) for p in fr) > E + ROOM * len(fr):
        return 'more than the coin in hand'
    perp = [p for p in rows if p.get('rest') and p['op'] == 'perps']   # "the rest" into perps: the plan names its amount
    if perp and abs(units(perp[0]['amount'], d) - (E - sum(wants))) > ROOM * (len(fr) + 1):
        return 'the perps deposit'
    return ''
