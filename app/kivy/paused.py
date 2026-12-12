"""Lending markets their own protocol has paused: what Kivy says, and which markets it stops offering (2026-11-25 "2. A"; 2026-11-26).

On 2026-11-24 NAVI paused one of the five markets inside NAVI Prime. Its contract syncs every market before any deposit or withdrawal,
so the whole vault stopped — while NAVI's own list still said "open" with its rate, and Kivy said "try again in a minute".
The flags come from the chain (builder 'paused': a market's or vault's own switch, and since NAVI v27 one flag per operation —
deposits, withdrawals, reward claims). They only ever take an offer away or add a plain sentence: a withdrawal is never hidden, a
market never read counts as open — the build's own test run decides — and a pause once read counts until a reading reads that market
again (a failed read is not a reopening). While withdrawals are paused Kivy offers no deposits there: no new money where it can't
come out (2026-11-26).
reply() answers only a WHOLE message that is one request about one paused market, or asks why it is paused; everything else is read as
usual and, if it ends in a build into or out of that market, is refused there with the same reason (review 2026-11-25).
Every paused sentence Kivy says is written here, once (2026-11-26): the chat, the plan steps, and the builder's refusals — the
builder sends a typed failure ({paused: market key, ops, op}) and the door (kivy/upstream.py) words it with failure_text().
A protocol updating its contracts is said here too (item 3, 2026-11-26), in two honest ways: the protocol's own version check refused
the test run while it upgrades (builder {upgrade, stage: 'updating'}), or it has finished and Kivy's allowlist is refusing the new
code until a person checks it (finish_build -> unlisted(), {upgrade, stage: 'checking'}) — never one sentence blaming the protocol
for Kivy's own check. Each such failure is remembered for 15 minutes (renewed by the next one, ended by a build of that protocol
that goes through, or a release): meanwhile its markets are not offered, the table tags them, and the chat says why before any card
— the first person still meets the failure, everyone after is told before tapping. It can only take offers away.
Suilend gets the same two messages (its version abort, also in the version it has just published and its SDK already calls: builder
guard.ts + core.ts haltProto; a newer version off the list: lineage.py, or its SDK's refusal at start once the markets moved to a
version it has no package for: builder suilend.ts; its SDK's refusal while it moves its markets one by one: 'updating', said without a
test run) but no memory (2026-11-27): one failure must never take every Suilend market off offer, so each build that meets it says
it again.
"""
# How it runs: imported by site/server.py (code_answer, the lending table, the build answers), lending.py (rates, the best market),
# chains.py, pieces.py, perpslend.py and upstream.py. ON is set by server.py's start-up block: tests and tools that import the server
# read no flags. Tests: tests/test_paused_20261125.py, tests/test_pauseops_20261126.py.
import re
import time

from .upstream import lend_cli

ON = False
TTL = 60                                              # the builder is asked at most once a minute
_S = {'at': 0.0, 'tried': 0.0, 'v': {}}               # v: {market key: [operations paused there]}; at: the last answer's time
UPGRADE_KEEP = 900                                    # a protocol seen updating / being checked: remembered 15 minutes (renewed by each failure)
_UP = {}                                              # protocol -> (stage, until)
# Suilend's update failures are said and never remembered (2026-11-27): one failure must never take every Suilend market off
# offer; each build that meets it says it again
NOT_REMEMBERED = ('suilend',)
OPS = ('deposit', 'withdraw', 'claim')
PROTO_NAMES = {'navi': 'NAVI', 'suilend': 'Suilend', 'aftermath': 'Aftermath'}
VAULT_COIN = {'navi-highyield': 'USDC', 'navi-prime': 'USDC', 'navi-sui-yield': 'SUI', 'navi-sui-prime': 'SUI'}
NAVI_KEYS = ('navi', 'navi-highyield', 'navi-prime', 'navi-sui-yield', 'navi-sui-prime')


def _ops_list(o):
    """The operations of one market, in OPS order. A builder from before 2026-11-26 sends none: its "paused" was the whole market."""
    o = [x for x in OPS if isinstance(o, list) and x in o]
    return o or list(OPS)


def _reading():
    """{market key: [operations its protocol paused]} — asked of the builder at most once a minute; {} when off or not known. A market
    an answer did not read (or no answer at all) keeps the pause an earlier answer showed: a failed read is not a reopening (review
    2026-11-26 — the builder keeps them the same way, and a builder restart starts its own memory empty)."""
    if not ON:
        return {}
    now = time.time()
    if now - _S['tried'] >= TTL:
        _S['tried'] = now
        try:
            d = lend_cli('paused', timeout=6) or {}
            v, ops = d.get('paused'), d.get('ops')
            if isinstance(v, dict):
                ops, read = ops if isinstance(ops, dict) else {}, {str(k) for k, x in v.items() if isinstance(x, bool)}
                _S.update(at=now, v=dict({k: o for k, o in _S['v'].items() if k not in read}, **{str(k): _ops_list(ops.get(k)) for k, x in v.items() if x is True}))
        except Exception:
            pass
    return _S['v']


def reread():
    """A test run just met a pause: the next question asks the builder again (it has read its switches anew) instead of waiting out
    the minute, so the next people are told before tapping."""
    _S['tried'] = 0.0


def ops_of(key):
    """The operations its protocol paused on one market right now ([] = none, or not known)."""
    return list(_reading().get(key) or [])


def paused():
    """{market key: True} — closed to new money right now: its protocol paused deposits or withdrawals there, or the protocol is
    updating its contracts (the 15-minute memory). A pause of reward claims alone keeps the market on offer. {} when off or not known."""
    out = {k: True for k, o in _reading().items() if 'deposit' in o or 'withdraw' in o}
    if ON and _UP:
        from .lending import LEND_MKTS
        out.update({k: True for k in LEND_MKTS if upgrading(k)})
    return out


# ── the 15-minute memory of a protocol updating its contracts (item 4, 2026-11-26): fed by typed failures at the door and by
#    unlisted(); read by paused() (offers), reply() and cant() (what the chat says), and the lending table's tag ──
def note_upgrade(proto, stage):
    """A typed upgrade failure: remember the protocol as updating / being checked for 15 minutes (each failure renews it) — never
    Suilend (NOT_REMEMBERED)."""
    if proto in PROTO_NAMES and proto not in NOT_REMEMBERED and stage in ('updating', 'checking'):
        _UP[proto] = (stage, time.time() + UPGRADE_KEEP)


def upgrade_cleared(keys):
    """Builds on these markets went through: their protocols are not updating any more."""
    for k in keys or ():
        _UP.pop(str(k or '').split('-')[0], None)


def upgrading(key):
    """'updating' / 'checking' while a market's protocol (or a protocol, by name) is remembered as such; None when not, or when off."""
    v = _UP.get(str(key or '').split('-')[0]) if ON else None
    return v[0] if v and v[1] > time.time() else None


def tag(key):
    """What the lending table adds to a market's row while its protocol updates its contracts: {'updating': True}, else {}."""
    return {'updating': True} if upgrading(key) else {}


# ── the words: every paused sentence Kivy says (the reviewer's wording, 2026-11-26) ──
def name_of(key):
    """A market's name as the lending table shows it ('NAVI', 'NAVI Prime')."""
    from .lending import LEND_MKTS                    # lending.py imports this module
    return LEND_MKTS.get(key, key)


def pause_name(key):
    """A market's name in a sentence about its pause: the table's, except NAVI's main market ("NAVI has paused NAVI" read as a bug)."""
    return "NAVI's main market" if key == 'navi' else name_of(key)


def proto_name(key):
    """Who can reopen a market: its protocol ('navi-prime' -> 'NAVI')."""
    p = str(key or '').split('-')[0]
    return PROTO_NAMES.get(p, p.title())


def closed_text(key):
    return '%s is paused, so nothing can go in or out until %s reopens it.' % (pause_name(key), proto_name(key))


def deposits_text(key):
    return '%s has paused deposits into %s; withdrawals still work.' % (proto_name(key), pause_name(key))


def deposits_seen_text(key):
    """A deposit the chain's own test run refused while the market's other switches could not be read (builder seen: 'test run'):
    that, and no word about withdrawals — NAVI's deposit check also stops for the whole-market switch (review 2026-11-26)."""
    return '%s has paused deposits into %s right now.' % (proto_name(key), pause_name(key))


def limit_text(key):
    """NAVI's withdrawal limit reached (v27, abort 3200): only so much may leave a market in a short time."""
    return ('%s limits how much can be withdrawn from %s in a short time, and that limit is reached right now. Nothing was prepared or '
            'sent. A smaller amount may go through, or try again later.' % (proto_name(key), pause_name(key)))


def restricted_text(key):
    """A wallet NAVI restricted (v27, abort 1608)."""
    return ('%s has restricted this wallet on %s and refused the withdrawal. Nothing was prepared or sent; only %s can lift the '
            'restriction.' % (proto_name(key), pause_name(key), proto_name(key)))


def withdrawals_text(key):
    return ("%s has paused withdrawals from %s, so money there stays put until %s reopens them. Kivy won't put new money in while it "
            "can't come out." % (proto_name(key), pause_name(key), proto_name(key)))


def claims_text(key, built=True):
    return '%s has paused reward claims on %s right now%s' % (proto_name(key), pause_name(key), '; nothing was prepared.' if built else '.')


WHOLE = ('All of NAVI is paused — its main market and its four vaults — so nothing can go in or out of any of them until NAVI '
         'reopens them.')
WHY_TAIL = " Kivy can't see why, or when it will reopen."


def say(key, op=None, ops=None, built=False, seen=None):
    """What Kivy says about a market's pause for one operation ('deposit', 'withdraw', 'claim'; None: a question about it). ops: the
    operations paused there (default: the current reading); seen 'test run': only the refused operation is sure, so nothing is said
    about the others. '' when nothing paused there stops that operation."""
    o = set(ops_of(key) if ops is None else _ops_list(ops))
    if op == 'claim' or (op is None and o == {'claim'}):
        return claims_text(key, built) if 'claim' in o else ''
    if {'deposit', 'withdraw'} <= o:
        t = closed_text(key)
    elif 'withdraw' in o:                             # a deposit stops too: no new money where it can't come out
        t = withdrawals_text(key)
    elif 'deposit' in o and op != 'withdraw':
        t = deposits_seen_text(key) if seen == 'test run' else deposits_text(key)
    else:
        return ''
    if op is None and 'claim' in o and not {'deposit', 'withdraw'} <= o:   # a question: claims paused too are said, never left out
        t += ' ' + claims_text(key, False)
    return t + (' Nothing was prepared.' if built else '')


def whole_paused():
    """True when every NAVI market is closed both ways (2026-11-26 01:55-03:40): one sentence for all of them."""
    r = _reading()
    return all({'deposit', 'withdraw'} <= set(r.get(k) or ()) for k in NAVI_KEYS)


def best_tail(coin, but=None, proto=None):
    """' The best open market for {coin} right now is …' — '' when no other market for it is open (but: a market, proto: a protocol's
    markets, left out)."""
    from .lending import lend_rows_for
    try:
        best = next((r for r in lend_rows_for(coin) if r['market'] != but and r['market'].split('-')[0] != proto and not paused().get(r['market'])), None)
    except Exception:
        best = None
    return (' The best open market for %s right now is %s (%.2f%% a year) — say "lend %s on %s".' % (
        coin, name_of(best['market']), float(best['total_apr']), coin, name_of(best['market']))) if best else ''


def only_market(coin, key):
    """The coin's only market is closed: said with its reason."""
    if upgrading(key) and not set(ops_of(key)) & {'deposit', 'withdraw'}:
        return '%s can only be lent on %s, and %s' % (coin, pause_name(key), upgrade_short(key))   # it starts with the protocol's name
    return '%s can only be lent on %s, and it is paused right now.' % (coin, pause_name(key))


def closed_why(key):
    """Why a market is not offered for new money right now, in one sentence ('' when it is offered): all of NAVI paused, its protocol
    updating its contracts, or what its protocol paused there — for answers that would otherwise say the protocol doesn't list the coin."""
    o = set(ops_of(key))
    if str(key).split('-')[0] == 'navi' and whole_paused():
        return WHOLE
    if not o & {'deposit', 'withdraw'}:
        return upgrade_short(key) if upgrading(key) else ''
    return say(key, 'deposit')


# A REQUEST whose one place is the paused market, whole message; every other sentence goes on ("except navi prime", a question
# about a balance, "prime" as a word). A market's own name first: "navi sui prime" is not "navi" nor "prime".
_MK = {'navi-sui-yield': r'(?:navi\s+)?sui\s+high\s*yield', 'navi-sui-prime': r'(?:navi\s+)?sui\s+prime', 'navi-highyield': r'(?:navi\s+)?high\s*yield',
       'navi-prime': r'(?:navi\s+)?prime', 'navi': r'navi(?:\s+main)?'}
_PLACE = r'(?:the\s+)?(?P<mk>%s)(?:\s+(?:vault|market))?' % '|'.join(_MK.values())
_LEAD = r"(?:(?:please|pls|can\s+i|can\s+you|could\s+i|how\s+(?:do|can)\s+i|why\s+can'?t\s+i|i\s+(?:want|need)\s+to|i'?d\s+like\s+to|let\s+me)\s+)*"
# The words before the place, each read ONE way (2026-12-04): a listed word is never also tried as the coin, or a failing match costs
# 2^words ("withdraw my my my …", 80 characters: ~6 s of CPU while a market is paused; this runs on every message). The listed word is
# tried first anyway, and as the coin it ends at the same place, so the match is the same.
_AMT_WORDS = r'all|everything|half|max|my|the|of|it|money|funds'
_AMT = r'(?:(?:' + _AMT_WORDS + r'|\$?\d[\d.]*%?|(?P<coin>(?!(?:' + _AMT_WORDS + r')\s)[A-Za-z]{2,10}))\s+)*?'
_END = r'(?:\s+(?:please|pls|now|today))?\s*[?.!]*\s*$'
_OUT = re.compile(r'(?i)^\s*' + _LEAD + r'(?:withdraw|redeem|unlend|pull|take|get|move|exit|remove)\s+' + _AMT + r'(?:(?:out|back)\s+)?(?:from|of|out\s+of)\s+' + _PLACE + _END)
_IN = re.compile(r'(?i)^\s*' + _LEAD + r'(?:lend|deposit|supply|put|park|invest|add|top\s*up|move)\s+' + _AMT + r'(?:from\s+(?:my\s+)?wallet\s+)?(?:on|in|into|to|with|at)\s+' + _PLACE + _END)
_WHY = re.compile(r"(?i)^\s*(?:(?:why|when|is|are|has|will|how\s+long)\b(?:\s+\S+){0,6}?\s+)?" + _PLACE + r"(?:\s+\S+){0,4}?\s+(?:paused?|frozen|froze|stuck|locked|closed|reopen\w*|open\s+again|updat\w*|upgrad\w*)" + _END
                  + r"|^\s*(?:why\s+)?(?:is|are)\s+(?:my\s+)?\S+\s+(?:stuck|locked|frozen)\s+(?:in|on|at)\s+" + _PLACE.replace('mk>', 'mk2>') + _END)
_NOT = re.compile(r"(?i)\b(?:except|but|not|other\s+than|skip|leave|leaving|without|avoid|instead|rewards?|claim\w*|perps?|margin)\b")
_ASK = re.compile(r"(?i)^\s*(?:(?:can|could|may)\s+i|how\s+(?:do|can)\s+i|why\s+can'?t\s+i)\b")   # a withdrawal asked about, not ordered


def _cant(coin, key, name, word):
    """(why a named market is not offered for a coin, True when that sentence is about the market rather than the coin). coin can name
    several ('USDC and WAL', the split reader): when the vault's own coin is one of them, the pause is the reason, not the coin."""
    o = set(ops_of(key))
    never = key in VAULT_COIN and VAULT_COIN[key] not in str(coin).split(' and ')   # a coin (every coin named) that vault never takes
    if not o & {'deposit', 'withdraw'} and upgrading(key) and not never:
        return upgrade_short(key), True
    if not o & {'deposit', 'withdraw'}:
        return '%s %s %s.' % (coin, word, str(name).rstrip('.')), False
    if never:                                         # a vault paused for a coin it never takes: that, not the pause (review 2026-11-26)
        return '%s only takes %s.' % (pause_name(key), VAULT_COIN[key]), True
    return ('%s is paused right now.' % pause_name(key) if {'deposit', 'withdraw'} <= o else say(key, 'deposit')), True


def cant(coin, key, name, word="can't be lent on"):
    """Why a named market is not offered for a coin: its protocol paused deposits or withdrawals there, or it does not list the coin."""
    return _cant(coin, key, name, word)[0]


def where_else(coin, key, name, places, word="can't be lent on", tail='It is on'):
    """cant() + where the coin can be lent. After a sentence about the market ("NAVI Prime is paused right now.") the list says whose
    it is — '{coin} can be lent on: …' ('It' read as the market); after "{coin} can't be lent on X." the caller's own words stay."""
    first, market = _cant(coin, key, name, word)
    return '%s %s: %s.' % (first, '%s can be lent on' % coin if market else tail, places)


def key_of(where, coin):
    """The market a place names, for that coin (SUI's vaults share their names with the USDC vaults)."""
    from .lending import market_in
    k = market_in(str(where or ''))
    return {'navi-highyield': 'navi-sui-yield', 'navi-prime': 'navi-sui-prime'}.get(k, k) if coin == 'SUI' else k


def reply(msg):
    """The plain answer when a message puts money in or takes it out of ONE named market that is paused (or asks why it is); else
    None. Anything unsure — several markets or coins, rewards — goes on: the build refuses with the same reason."""
    if not ON or _NOT.search(msg):
        return None
    from .lending import lend_token, market_in, market_only
    out, into, why = _OUT.match(msg), _IN.match(msg), _WHY.match(msg)
    m = out or into or why
    only = market_only(msg) if not m else None
    place = m.groupdict().get('mk') or m.groupdict().get('mk2') if m else msg if only else ''
    key = market_in(place) if place else None
    w = ((out or into).groupdict().get('coin') if (out or into) else None)
    coin = lend_token(w) if w else None
    if w and not coin:
        return None
    if coin == 'SUI':                                 # SUI's vaults share their names with the USDC vaults
        key = {'navi-highyield': 'navi-sui-yield', 'navi-prime': 'navi-sui-prime'}.get(key, key)
    if not key or not ops_of(key) and not upgrading(key):
        return None
    bare = key == 'navi' and 'main' not in place.lower()
    if bare and out and not whole_paused():
        return None                                   # "navi" alone may mean its vaults: the positions card, never hidden
    if key in VAULT_COIN and coin and coin != VAULT_COIN[key]:
        return None                                   # a coin that vault never takes: the usual answer says where it is listed
    if not out and not why:                           # a lend, or the market's name alone: what stops new money there, if anything
        return lend_closed(key, coin or VAULT_COIN.get(key, 'USDC'), bare)
    if bare and whole_paused():                       # "navi" while all of NAVI is paused: one sentence for all of it (review 2026-11-26)
        return {'text': WHOLE + (WHY_TAIL if why else '')}
    if upgrading(key) and not ops_of(key):            # its protocol is updating its contracts (the 15-minute memory): a question is told
        # ("can i withdraw from navi prime?" went to the AI, which can't know); an order to withdraw stays a card (withdraw_note)
        return None if out and not _ASK.match(msg) else {'text': upgrade_said(key.split('-')[0], upgrading(key))}
    text = say(key, 'withdraw' if out else None)
    if not text:
        return None                                   # nothing paused there stops this (a deposit pause and a withdrawal): as usual
    return {'text': text + (WHY_TAIL if why else '')}


def lend_closed(key, coin='USDC', bare=True):
    """What a lend into a market closed to new money gets instead of a card — all of NAVI paused ("navi" named alone: bare), what its
    protocol paused there, or its protocol updating its contracts — and the best open market for the coin; None while new money can go
    in (a pause of reward claims alone keeps it open). reply() and the USDC market slider (server.py widget_reply) use it."""
    if bare and key == 'navi' and whole_paused():
        return {'text': WHOLE + best_tail(coin)}
    if upgrading(key) and not ops_of(key):
        p = key.split('-')[0]
        return {'text': upgrade_said(p, upgrading(key)) + best_tail(coin, proto=p)}
    text = say(key, 'deposit')
    return {'text': text + best_tail(coin, key)} if text else None


def withdraw_note(key):
    """What a withdrawal card says first while its market's protocol is remembered updating its contracts; '' otherwise. The card
    stays: the build's own test run decides, and one that goes through ends the memory (review 2026-11-26: the card was hidden for
    up to 15 minutes, even after the protocol had finished)."""
    st, p = upgrading(key), PROTO_NAMES.get(str(key or '').split('-')[0], str(key))
    if not st:
        return ''
    return ('%s has just updated its contracts, and Kivy checks new contract code before using it, so this may not go through yet. ' % p
            if st == 'checking' else '%s is updating its contracts right now, so this may not go through yet. ' % p)


def upgrade_text(proto, stage):
    """A protocol updating its contracts (the reviewer's two sentences, 2026-11-26): 'updating' = its version check refused the test
    run (the protocol is mid-upgrade, its API may still hand out the old version); 'checking' = it has updated and Kivy checks the new
    code before using it (the allowlist's refusal, until a person approves the new version)."""
    p = PROTO_NAMES.get(proto, str(proto))
    if stage == 'checking':
        return ("%s has just updated its contracts. Kivy checks new contract code before using it, so it can't prepare %s plans yet. "
                "Nothing was prepared or sent; your money stays where it is." % (p, p))
    return ("%s is updating its contracts right now and refused this test run. Nothing was prepared or sent; your money hasn't moved. "
            "Try again in a little while." % p)


def upgrade_said(proto, stage):
    """The same, told before any card while the 15-minute memory lasts, or for a build the protocol's SDK refused before its test run
    (failure_text, seen 'start'): no test run was made, so 'updating' leaves out "and refused this test run"; 'checking' is said as
    it is."""
    return upgrade_text(proto, stage).replace(' and refused this test run.', '.')


def upgrade_short(key):
    """One sentence about a market's protocol updating its contracts, for a plan step: '{P} is updating its contracts right now.'"""
    p = PROTO_NAMES.get(str(key).split('-')[0], str(key))
    return ('%s has just updated its contracts, and Kivy checks new contract code before using it.' % p if upgrading(key) == 'checking'
            else '%s is updating its contracts right now.' % p)


# ── a builder's typed failure, worded (the door, kivy/upstream.py, calls failure_text on every failed answer) ──
TYPED = ('paused', 'ops', 'op', 'seen', 'upgrade', 'stage', 'limit', 'restricted', 'vault_short')   # the fields (builder guard.ts TYPED)


def typed(o):
    """True for a builder answer that is a typed failure: a pause, a protocol updating its contracts, NAVI's withdrawal limit, a wallet
    NAVI restricted, a NAVI vault that can't pay it without its fee (vault_short, 2026-12-08: the builder's own sentence is kept — said
    alone in a chat answer, never inside "I couldn't prepare …")."""
    return isinstance(o, dict) and o.get('ok') is False and any(o.get(k) for k in ('paused', 'upgrade', 'limit', 'restricted', 'vault_short'))


def failure_text(o, coin=None):
    """The sentence for a builder answer that is a typed failure; '' when it is not one. coin: what a lend puts in (adds the best
    open market for it)."""
    if not isinstance(o, dict):
        return ''
    from .lending import LEND_MKTS
    key, op = o.get('paused'), o.get('op')
    if isinstance(key, str) and key in LEND_MKTS:     # the builder's own reading of the market (ops), not the server's
        t = say(key, op if op in OPS else None, o.get('ops'), built=True, seen=o.get('seen')) or closed_text(key) + ' Nothing was prepared.'
        return t + (best_tail(coin, key) if coin and op == 'deposit' else '')
    for kind, words in (('limit', limit_text), ('restricted', restricted_text)):
        if isinstance(o.get(kind), str) and o[kind] in LEND_MKTS:
            return words(o[kind])
    proto, stage = o.get('upgrade'), o.get('stage')
    if proto in PROTO_NAMES and stage in ('updating', 'checking'):
        # seen 'start': the protocol's SDK refused before any test run (Suilend moving its markets one by one, builder suilend.ts)
        said = upgrade_said(proto, stage) if o.get('seen') == 'start' else upgrade_text(proto, stage)
        return said + (best_tail(coin, proto=proto) if coin else '')
    return ''


def _coin_word(c):
    """A coin as the lending table names it, from a request's word; None when it is not one."""
    if not c or not re.match(r'^[A-Za-z]{2,10}$', str(c)):
        return None
    from .lending import lend_token
    try:
        return lend_token(c)
    except Exception:
        return None


def chain_coin(spec, market=None, proto=None):
    """The coin a chain (a /compose spec) lends into that market, or into any of that protocol's markets — for the best-open-market
    line of its failure; None when it lends nothing there (review 2026-11-26: a chain's failure had no such line)."""
    try:
        src, swaps = spec.get('source') or {}, spec.get('swaps') or []
        hand = swaps[-1].get('to') if swaps else src.get('coin')
        for k in spec.get('sinks') or []:
            mk = str(k.get('market') or '')
            if k.get('op') == 'lend' and mk and (mk == market or mk.split('-')[0] == proto):
                return _coin_word(k.get('to') or hand)   # a split names each piece's coin; else the coin in hand after the swaps
    except Exception:
        pass
    return None


def _lend_coin(path, req, proto=None):
    """The coin a lend puts in (for its best-open-market line): a single lend's, or a chain's into that protocol; else None."""
    req = req if isinstance(req, dict) else {}
    if path == '/api/tx/compose':
        return chain_coin(req.get('spec'), proto=proto)
    return _coin_word((req.get('coin') or 'USDC') if path == '/api/tx/lend' and req.get('action') == 'deposit' else req.get('to') if path == '/api/tx/swaplend' else None)


def unlisted(tx, bad, path='', req=None):
    """The answer for a build refused because it calls a program off Kivy's list (finish_build). When every such program is a newer
    version of one Kivy lists, its protocol has just updated its contracts: said so plainly ({upgrade, stage: 'checking'}) instead of
    a hex id. Anything else keeps its words. Decided after the refusal: the refusal never depends on it."""
    old = {'error': "This transaction would call a program Kivy hasn't verified (%s), so I didn't prepare it." % bad[0]}
    proto = None
    try:
        from . import lineage
        from .policy import kivy_pkgs, normaddr, tx_commands
        pkgs = sorted({normaddr(mc.get('package')) for k, mc in tx_commands(tx) if k == 'MoveCall'} - kivy_pkgs())
        for x in pkgs if len(pkgs) <= 4 else []:      # one read each, stopping at the first doubt (one slow read at most)
            p = lineage.upgrade_of(x)
            if not p or proto not in (None, p):
                proto = None
                break
            proto = p
    except Exception:
        proto = None
    if not proto:
        return old
    note_upgrade(proto, 'checking')                   # the next people are told before tapping (15 minutes; never Suilend)
    return {'error': failure_text({'upgrade': proto, 'stage': 'checking'}, _lend_coin(path, req, proto)), 'upgrade': proto, 'stage': 'checking'}


def failure(out, default='could not build'):
    """A failed build's JSON answer: the error and, for a typed failure, its fields (paused / ops / op / seen, upgrade / stage, limit,
    restricted, vault_short) — tests and agents read the field, never the sentence."""
    o = {'error': (out or {}).get('error') or default}
    for k in TYPED:
        if isinstance(out, dict) and out.get(k) is not None:
            o[k] = out[k]
    return o
