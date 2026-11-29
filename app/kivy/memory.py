"""Wallet memory + Activity labels, read back from Kivy's diary and the chain (Section 8).

Moved verbatim out of site/server.py (server split 2, 2026-11-14); server.py imports every name back, so callers
and tests that use them through server.py (S.name, kivy.seam) are unchanged."""
# How it runs: imported by site/server.py inside kivy-site; nothing here runs on its own.
# activity_labels (tx_labels + the wallet warnings, kivy/altered.py) feeds GET /api/tx/labels; wallet_memory / memory_text the AI's prompt
# (server.py).
# Imports: stdlib, settings, the earlier kivy modules and the leaf modules (config, patterns, intentwords) at the top;
# the other reader modules at the END (they call each other in a cycle — see the note there).
import re
import time
from pathlib import Path
from . import ledger as LEDGER


# ── Section 8: wallet memory + Activity labels — read back from Kivy's diary and the chain, never stored per user;
#    used by GET /api/tx/labels and the AI's prompt ──
def tx_labels(digests, owner=None):
    """{digest: what Kivy called it} from Kivy's own transaction log. Public: the transactions are public on chain and every
    Kivy transaction pays Kivy's fee on chain, so these labels reveal nothing new (2026-10-22). owner: only that sender's.
    Read from the ledger by digest (2026-11-25); the whole diary only while the ledger may not be used (ledger.labels)."""
    out = {}
    if not digests:
        return out
    got = LEDGER.labels(digests, owner)
    if got is not None:
        return got
    me, rows, gone = LEDGER.short(owner).lower() if owner else None, {}, set()
    try:
        text = Path(KIVY_DIARY).read_text(encoding='utf-8', errors='replace')
        rows, gone = LEDGER.diary_rows(text), set(LEDGER.REMOVED.findall(text))
        for d, (who, label, warned) in rows.items():
            if d in digests and (me is None or who.lower() == me) and label not in ('', 'transaction'):
                out[d] = label + (' ⚠️' if warned else '')   # 'transaction' = no Kivy plan: the chain's own title stays
    except Exception:
        pass
    out.update(LEDGER.labels([d for d in digests if d not in rows and d not in gone], owner, anyway=True) or {})   # what the diary has no line for
    return out


def activity_labels(digests):
    """GET /api/tx/labels: tx_labels() and, under '_warnings', {digest: sentence} for each of these transactions its wallet changed
    before signing (kivy/altered.py, 2026-11-27). Public like the names; the page shows a warning on the signer's own row only."""
    out = tx_labels(digests)
    warn = ALTERED.get(digests)
    if warn:
        out['_warnings'] = warn
    return out


def nice_label(s):
    """'swaplend Suilend Ember USDC→USDsui' -> 'Swap & lend · Ember USDC→USDsui' (same wording as the Activity tab)."""
    for a, b in (('swaplend', 'Swap & lend ·'), ('withdrawswap', 'Withdraw & swap ·'), ('move', 'Move ·'), ('chain', 'Steps ·'), ('lend deposit', 'Lend ·'),
                 ('lend withdraw', 'Withdraw ·'), ('lend claim', 'Claim rewards')):
        if s.lower().startswith(a):
            s = b + s[len(a):]
            break
    s = re.sub(r'\s*\(backfilled\)', '', s, flags=re.I)
    s = re.sub(r'\b(Suilend|NAVI)\s+(?=\S)', '', s).replace('Main Market', 'Main')
    return s[:1].upper() + s[1:]


_MEM = {}


def wallet_memory(address):
    """What Kivy remembers about a wallet — rebuilt from public data each time, never stored (2026-10-20):
    its recent actions through Kivy (chain + Kivy's transaction log), the transactions Kivy warned it about (changed by the wallet
    before signing, kivy/altered.py) and what it has lent right now. Cached 60 s."""
    hit = _MEM.get(address)
    if hit and time.time() - hit[0] < 60:
        return hit[1]
    acts, lent, warned = [], [], []
    try:
        d = gql('query($a: SuiAddress!) { transactions(last: 30, filter: {affectedAddress: $a}) { nodes { digest effects { status timestamp } } } }',
                {'a': address})
        shadow_note('history', {'a': address, 'n': 30, 'kind': 'affected', 'detail': 1}, ((d.get('transactions') or {}).get('nodes')) or [])
        nodes = list(reversed(((d.get('transactions') or {}).get('nodes')) or []))
        L = tx_labels({n['digest'] for n in nodes}, owner=address)   # a Kivy tx someone else sent you is not yours (audit nv #8)
        warn = ALTERED.get({n['digest'] for n in nodes}, owner=address)   # changed by their wallet before signing (2026-11-27)
        warned = [str((n.get('effects') or {}).get('timestamp') or '')[:16].replace('T', ' ') + ' UTC' for n in nodes if n['digest'] in warn][:3]
        for n in nodes:
            if n['digest'] in L and len(acts) < 6:
                e = n.get('effects') or {}
                acts.append({'what': nice_label(L[n['digest']]), 'when': str(e.get('timestamp') or '')[:16].replace('T', ' ') + ' UTC',
                             'ok': e.get('status') == 'SUCCESS'})
    except Exception:
        pass
    try:
        pos = lend_positions(address)
        for p in PROTOS:
            v = float((pos.get(p) or {}).get('usdc') or 0)
            if v >= 0.01:
                lent.append({'coin': 'USDC', 'amount': v, 'usd': v, 'market': PROTOS[p], 'apr': apr_of(p) or 0})
        for x in other_lent(address):
            lent.append({'coin': x['coin'], 'amount': x['lent'], 'usd': x['lent'] * x['px'], 'market': x['name'], 'apr': x['total']})
    except Exception:
        pass
    lent.sort(key=lambda x: -x['usd'])
    held = []
    try:
        for k, v in (all_balances(address) or {}).items():
            if float(v or 0) > 0 and float(v) * float(coin_px(k) or 0) >= 0.02:
                held.append((k, float(v)))
    except Exception:
        pass
    m = {'actions': acts, 'lent': lent, 'held': held, 'warned': warned}
    _MEM[address] = (time.time(), m)
    return m


def memory_text(m):
    """The memory as lines for the AI's prompt."""
    out = []
    if m.get('actions'):
        out.append('- Their recent actions through Kivy (newest first): ' + '; '.join(
            '%s %s%s' % (a['when'], a['what'], '' if a['ok'] else ' (failed)') for a in m['actions']))
    if m.get('warned'):
        out.append('- Kivy warned them in their Activity that their wallet changed a transaction before signing (%s)' % ', '.join(m['warned']))
    if m.get('held'):
        out.append('- In their wallet: ' + ', '.join('%s %s' % (dec(v), k) for k, v in m['held']))
    if m.get('lent'):
        out.append('- Lent right now: ' + '; '.join('%s %s on %s at %.2f%% a year' % (dec(x['amount']), x['coin'], x['market'], x['apr'])
                                                    for x in m['lent']))
    return '\n'.join(out)


# ── Names from the other reader modules (server split 2). The readers call each other in a cycle, so these imports come
#    last: by the time any module reads this one, all of this module's own code is defined. Each name comes from the module
#    that defines it and is held here, in this module's namespace, so the tests' S.name = fake reaches it (kivy.seam). ──
from .check2 import KIVY_DIARY  # noqa: E402
from .chainreads import all_balances, dec, gql, shadow_note  # noqa: E402
from .lending import PROTOS, apr_of, coin_px, lend_positions, other_lent  # noqa: E402
from . import altered as ALTERED  # noqa: E402
