"""Which perps account: the wallet's own Aftermath accounts, the ⛔ rule, the choice card and the pick the chat carries (fix
package 2 "Your perps account is yours", QA 2026-11-17 BLD-V1; "no need to remember for other wallet. Just what you found
on that wallet").

An Aftermath account key can be sent to any wallet, and its giver may keep an assistant key that trades the margin away. The
builder (perps.ts "whose perps account") reads every USDC account whose ADMIN key the wallet holds and blocks any that another
wallet can trade. When one usable account has no open orders and no stop / TWAP orders it is used; otherwise the user picks:
  - the chat: a choice card (`card`), whose options ask again with the pick at the end ("… on perps account #1042"). `take`
    reads the account the message names anywhere (`read`, 2026-11-26) — or, when it names none, this chat's own earlier
    messages — and `chat_scope` keeps it for the request; two numbers or a vague "my other perps account" are asked;
  - every perps card the chat returns carries the account in use (`stamp`: widget.perps_account, a chain's spec.perps_account),
    so its build names it; the page's own perps calls send it back (perps_account in the body, &account= on reads), read once
    per HTTP request by `begin`;
  - upstream.lend_cli adds it to every builder perps command (&acct=), lend_post to /perp-pro-orders.
  - the last look (`check`, 2026-11-26): an answer that moves perps money must use the account the message names (`read`: anywhere
    in it); one that doesn't — a reader that missed the words, an AI card — becomes the choice card with that account first.
Nothing is stored: no table, no file, no browser storage. The builder checks the named account again at build time.
"""
# How it runs: imported by kivy/perps.py (perp_account raises Choose), kivy/upstream.py (acct on builder calls) and site/server.py
# (begin, scope around code_answer / ai_reply, spec on /api/tx/compose). Leaf module: stdlib only (the one call into kivy/safeguard.py, after
# code_answer, imports it when first made: _safeguard). State: one thread-local per
# request (the Handler runs one request per thread at a time; begin() resets it at the start of each). Tests:
# tests/test_perpaccount_20261117.py, tests/test_perpsacct_20261126.py.
import difflib
import functools
import json
import re
import threading
from urllib.parse import parse_qs, urlparse

_REQ = threading.local()          # .pick (the account the request names, '' = none), .used (the account an answer resolved),
                                  # .depth (inside a chat answer), .quiet (a summary: never ask), .rd (what the message as typed
                                  # names: read), .seen (the builder's last answer listing every account)
PICK_ONLY_RE = re.compile(r'^\s*(?:use\s+|switch\s+to\s+|pick\s+)?(?:my\s+)?(?:aftermath\s+)?perps?\s+account\s*#\s*(\d{1,20})\s*[.!]*\s*$', re.I)
NEW_RE = re.compile(r'^\s*(?:please\s+)?open\s+(?:me\s+)?(?:a\s+)?(?:new|fresh|another|second|separate)\s+(?:aftermath\s+)?perps?\s+account\s*[.!]*\s*$', re.I)
LIST_RE = re.compile(r'^\s*(?:show\s+(?:me\s+)?|list\s+|see\s+)?(?:all\s+)?(?:my\s+)?(?:aftermath\s+)?perps?\s+accounts\s*[?.!]*\s*$'
                     r'|^\s*which\s+(?:aftermath\s+)?perps?\s+account\b.*$', re.I)
CARDS = {'perpdep', 'perpwd', 'perpconfirm', 'perpclose', 'perptpsl', 'perppos', 'perpacct'}
MONEY_CARDS = {'perpdep', 'perpwd', 'perpconfirm', 'perpclose', 'perptpsl'}   # move perps money or act on that account's positions

# ── The account words of a message (2026-11-26; the owner "A": a perps account the user types anywhere is the one used) ──
# `read` finds every perps account a message names, anywhere: "perps account #2000" (acct / acc; "#", "no.", "number", "id", ":"
# or a bare number), "perps (account #2000)", "perps #2000", "account #2000 on perps", every number of "perps accounts #1 and #2".
# Always a number tied to an account word next to a perps or Aftermath word ("invoice #12", "his account #12" are not perps
# accounts); typos of those words count ("prps acount #2000", `_respell`). A bare number is an amount, never an account, only when an
# amount word follows it: a coin or a typo of one, a unit, a count ("my perps account 5 usdt / 5 usdcc / 5 coins / 50 percent", "… 2
# weeks ago": `_amountish`); anything else after it ("perps account 2000 tomorrow") leaves it an account, so it is used or asked about,
# never silently replaced by another account. Each mention has a role in its own clause (`_role`): money out of perps, money into it,
# a pick (an order, a position, a read), a swap, or none (a remark, a question, "not from perps account #2000"). Only the account
# words go, the place stays:
#   - "from / out of / off / into / onto / to / in perps account #2000" -> "from / … perps" ("in" with money going out -> "from perps");
#   - a pick said with on / with / using / via / for becomes the place of its money: "withdraw 5 usdc using perps account #2000 and send
#     it to bob.sui" -> "withdraw 5 usdc from perps and send it to bob.sui", "deposit 10 usdc on perps account #2000" -> "deposit 10 usdc
#     into perps" (cut whole, the perps word went with it and the plan took NAVI or wallet money); said first, it moves to the end of the
#     next clause ("using perps account #2000, withdraw 5 usdc …" -> "withdraw 5 usdc from perps …");
#   - an order, a position, a read, a swap, or the choice card's button at the very end ("… from perps … on perps account #1042") goes
#     whole, as the end-only reader cut it ("long sui $10 3x on perps account #2000, stop loss 0.8" -> "long sui $10 3x, stop loss 0.8").
# An "account #2000" / "account 2000" / "(acct 2000)" / "the account is #2000" said away from the perps word, in a message that says
# perps, is named too (`loose`, the wide net that replaced perpsend's "say it at the end" refusal): never the pick, but the chat's
# earlier pick is never used for it, its words never reach the amount readers ("from account 2000 withdraw 5 usdc …" withdrew 2,000),
# and the last check asks with it first. Someone else's ("his / bob's / bob.sui account #12") or a wallet / bank account never counts,
# unless the money is taken from it ("withdraw 5 usdc from bob's perps account #12": named, so the answer is that it isn't this wallet's).
_PW = r"(?:aftermath(?:\s+perps?)?|perps?|perpetuals?|futures|margin)"   # ("margin account #2000", "margin #2000": the perps account's money said as
                                                                  # margin is read like "from perps", the account named too — B1, 2026-11-30)
_AW = r"(?:accounts?|accts?|acc)"
_NO = r"(?P<no>\s*#\s*|\s*(?:no|num|number|nr|id)\.?\s*[#:]?\s*|\s*:\s*#?\s*|\s+)"
_ID = r"(?P<id>\d{1,3}(?:,\d{3})+|\d{1,20})(?![\d.,]*\d)(?!\s*(?:%|x\b|k\b|usdc|usd|dollars?|bucks|sui|deep|wal|btc|eth|sol)\b)"
_MORE = r"(?P<more>(?:\s*(?:,\s*(?:and\s+|or\s+)?|and\s+|or\s+|&\s*|\+\s*)#?\s*\d{1,20}\b(?![.,]\d))*)"   # "#1 and #2": each number named (asked; `_ids`)
_ITEM = re.compile(r"\s*(?:,\s*(?:and\s+|or\s+)?|and\s+|or\s+|&\s*|\+\s*)(#?)\s*(\d{1,20})\b")
_MENTIONS = [re.compile(p, re.I) for p in (
    r"(?:(?P<lead>[,;(]\s*)?\b(?P<prep>on|with|using|use|via|for|in|from|out\s+of|off|into|onto|to)\s+)?(?:(?:my|the|our)\s+)?\b%s\s+(?P<acct>%s%s%s%s)(?P<close>\s*\))?"
    % (_PW, _AW, _NO, _ID, _MORE),                                                 # [from] [my] perps account #2000
    r"\b%s\s*(?P<acct>\(\s*(?:my\s+)?%s%s%s%s\s*\))" % (_PW, _AW, _NO, _ID, _MORE),   # perps (account #2000)
    r"\b%s\s*(?P<acct>#\s*%s%s)" % (_PW, _ID, _MORE),                              # perps #2000
    r"\b(?P<acct>%s%s%s%s\s+(?:on|in|at|of)\s+(?:(?:my|the)\s+)?)(?=%s\b)" % (_AW, _NO, _ID, _MORE, _PW),   # account #2000 on perps
)]
# what makes a bare number after the account words an amount: a unit, a count or a money word right after it, or a coin (`_amountish`)
_UNIT = re.compile(r"\s*(?:[%$\u20ac\u00a3\u00a5]|(?:x|k|m|percent|pct|pc|coins?|tokens?|dollars?|bucks|cents?|days?|weeks?|months?|years?|hours?|hrs?|"
                   r"minutes?|mins?|seconds?|secs?|times|ago|more|less|extra|of|worth|left)\b)", re.I)
_COINS = ('usdc', 'usdt', 'usdsui', 'usdy', 'ausd', 'fdusd', 'deep', 'vsui', 'hasui', 'afsui', 'ssui', 'wbtc', 'weth', 'cetus', 'navx', 'blue')
_COINS3 = ('usd', 'sui', 'wal', 'btc', 'eth', 'sol', 'sca')
# "account #2000" away from the perps word (the loose net): a marked or bare number, "(acct 2000)", "the account is #2000"
_LOOSE = [re.compile(p, re.I) for p in (
    r"(?P<lead>\(\s*)(?:(?:my|its|the|our)\s+)?(?P<acct>(?:account|acct|acc)\s*(?:#\s*|(?:no|number|id)\.?\s*)?(?P<id>\d{1,20})\s*\))",
    r"(?P<lead>[,;]\s*)?(?:\b(?P<prep>on|with|using|use|via|for|from|in|into|to)\s+)?(?:\b(?:it\s+is|it['\u2019]?s|that\s+is|that['\u2019]?s|which\s+is|my|its|the|our|that)\s+)?"
    r"\b(?P<acct>(?:account|acct|acc)%s%s)" % (_NO, _ID),
    r"(?:\b(?:the|my|that)\s+)?\b(?P<acct>(?:account|acct|acc)\s+(?:is|=)%s%s)" % (_NO, _ID),
)]
_THEIRS = re.compile(r"(?:\b(?:his|her|their)|\b(?!(?:it|that|what|which|here|there|who|he|she)['\u2019]s\b)[\w.@-]*\w['\u2019]s|\.sui|0x[0-9a-fA-F]{4,}|@[\w-]+)\s+$",
                     re.I)   # someone else's account ("bob's", "bob.sui"); "it's account #2" is the user's
_NOT_PERPS = re.compile(r"\b(?:wallet|bank|savings|checking|exchange|cex|binance|coinbase|okx|bybit|kraken|paypal|email|twitter|telegram|discord)\s+$", re.I)
_NEG = re.compile(r"(?:\b(?:not|never|instead\s+of|rather\s+than|except|without|but\s+not)|n't)\s+(?:(?:from|in|into|to|on|with|using|out\s+of|my|the|our)\s+)*$", re.I)
# a typo of the account words is read as the word ("prps acount #2000" = perps account #2000: an order on another account under a
# "Read as: … on perps account #2000" line, 2026-11-26); real words that look alike ("perhaps", "count") never are
_SPELL = ('perps', 'perpetual', 'aftermath', 'account')
_EXACT = {'perp', 'perps', 'perpetual', 'perpetuals', 'futures', 'aftermath', 'account', 'accounts', 'acct', 'accts'}
_REAL = {'perhaps', 'peers', 'peeps', 'perks', 'perms', 'preps', 'accounting'}   # real words within the typo distance
_PICK_P = {'on', 'with', 'using', 'use', 'via', 'for'}
_SEP = re.compile(r'[,;:]|\bthen\b|\band\b|\bor\b|\bbut\b', re.I)
_PERPW = re.compile(r'\b(?:perps?|aftermath|futures|perpetuals?|margin)\b', re.I)
# an order, a position or a read ("put limit buy sui at 0.5 in …", "add to my sui in …", "show my positions on …"): the pick goes whole
_PICK_CL = re.compile(r'\b(?:long|short|stop(?:[\s-]*loss)?|sl|tp|take[\s-]*profit|orders?|positions?|leverage|limit|bid|buy|sell|close|open|trade|show|see|'
                      r'list|view|check|out\s+of|add\s+to|increase|decrease|reduce)\b|\d\s*x\b', re.I)
_SWAP_V = re.compile(r'\b(?:swap|convert|exchange)\b', re.I)
_ORDER_W = re.compile(r'\b(?:long|short|stop(?:[\s-]*loss)?|sl|tp|take[\s-]*profit|orders?|positions?|leverage)\b|\d\s*x\b', re.I)
_IN_V = re.compile(r'\b(?:deposit|put|add|top(?:\s*|-)?up|fund|park|stick|place|chuck|load|refill)\b', re.I)
_OUT_V = re.compile(r"\b(?:withdraw|take|pull|move|send|transfer|pay|give|tip|gift|wire|lend|supply|cash|get|remove|bring|spend|empty|drain|sweep|use)\b(?!\s+me\b)", re.I)
_DEST = re.compile(r'\b(?:on|in|into|onto|to)\s+(?!(?:(?:my|the|our)\s+)?(?:aftermath|perps?|perpetuals?|futures)\b)(?!(?:top|put|add|deposit|fund|send|'
                   r'move|withdraw|take|lend|supply|swap|convert|get|use|be|do|have|buy|sell|long|short|open|close|pay|transfer|make|keep|park)\b)\S', re.I)   # another place than perps ("to top up" is no place)
_LEAD = re.compile(r"[\s,;:.!?(]*(?:(?:please|pls|plz|ok|okay|hey|kivy|so|now|just|yes|yeah)\b[\s,;:.!?]*)*", re.I)
_CONN = re.compile(r"[\s,;:]*(?:(?:and|then|to)\b\s*)?", re.I)
_FILL = re.compile(r"(?:[\s,.!?)]*\b(?:please|pls|plz|thanks|thank\s+you|thx|ty|now|right\s+now|asap|cheers|kindly)\b)*[\s,.!?)]*", re.I)
_FILL_END = re.compile(_FILL.pattern + r'$', re.I)
_EMOJI = re.compile(r'[\U0001F000-\U0001FAFF\u2600-\u26FF\u2700-\u27BF\uFE0F\u200d]')
# an account Kivy can't tell from the words ("my other perps account", "both perps accounts", "perps account two"): asked, never the
# chat's earlier pick
_VAGUE = re.compile(r"\b(?P<w>(?:other|second|2nd|third|3rd|fourth|4th|old|older|oldest|new|newer|newest|first|1st|another|different|previous|prior|last|latest|main|"
                    r"primary|backup|spare|original|blocked)\s+)(?:aftermath\s+)?(?:perps?|perpetuals?|futures)\s+(?:account|acct|acc)\b"
                    r"|\b(?P<q>(?:both|each|either|one\s+of)\s+)(?:(?:my|the|your)\s+)?(?:aftermath\s+)?(?:perps?|perpetuals?|futures)\s+(?:accounts?|accts?)\b"
                    r"|\b(?:aftermath\s+)?(?:perps?|perpetuals?|futures)\s+(?P<n>(?:account|acct|acc)\s+(?:no\.?\s+|number\s+|#\s*)?(?P<nw>one|two|three|four|five|six|seven|"
                    r"eight|nine|ten|eleven|twelve)\b(?!\s+(?:more|of|days?|weeks?|months?|years?|hours?|minutes?|times?|things?|another|usdc|usd|dollars?|bucks|sui|"
                    r"coins?)\b))", re.I)
_OPEN_NEW = re.compile(r"\b(?:open|create|make|start|set\s+up|get)\s+(?:me\s+)?(?:a\s+)?(?:new|fresh|another|second|separate)\s+(?:aftermath\s+)?(?:perps?|futures)\s+(?:account|acct)\b", re.I)
_PREP_BEFORE = re.compile(r"\b(on|with|using|use|via|for|in|from|out\s+of|off|into|onto|to)\s+(?:(?:my|the|our|your)\s+)?$", re.I)
# money from one perps account into another (Kivy can't, in one step): "from perps … to / into perps" once the account words are gone
_XFER = re.compile(r'\b(?:from|out\s+of|off)\s+(?:(?:my|the|your)\s+)?(?:aftermath\s+)?perps?\b(?!\s+(?:usdc|margin|money|balance|funds?)\b)[^.]*?'
                   r'\b(?:to|into|onto)\s+(?:(?:my|the|your)\s+)?(?:aftermath\s+)?perps?\b', re.I)


def _norm(n):
    n = str(n or '').replace(',', '')
    return str(int(n)) if n.isdigit() else ''


@functools.lru_cache(maxsize=4096)
def _near(w):
    """The account word a typed word is a typo of ('prps' -> 'perps', 'acount' -> 'account'), or ''. Same first letter, and
    never a real word or a word already spelled right."""
    if w in _EXACT or w in _REAL or w[:1] not in ('p', 'a'):
        return ''
    return next((c for c in _SPELL if c[0] == w[0] and difflib.SequenceMatcher(None, w, c).ratio() >= 0.8), '')


def _respell(t):
    """(t with typos of the account words spelled right, src): src[i] is the span of t that character i came from (None when
    nothing was respelled), so `read` reads the respelled words and cuts the words as typed."""
    parts, src, at = [], [], 0
    for m in re.finditer(r'(?<![A-Za-z])[A-Za-z]{4,12}(?![A-Za-z])', t):
        fix = _near(m.group(0).lower())
        if fix:
            parts += [t[at:m.start()], fix]
            src += [(i, i + 1) for i in range(at, m.start())] + [(m.start(), m.end())] * len(fix)
            at = m.end()
    if not parts:
        return t, None
    src += [(i, i + 1) for i in range(at, len(t))]
    return ''.join(parts) + t[at:], src


def _join(a, b, rep=''):
    """Two pieces of a sentence around words taken out (or put in: rep): one space between, none before punctuation, no comma left
    at either end."""
    a, b = a.rstrip(), b.lstrip()
    if rep:
        a = (a + ' ' + rep) if a else rep
    if not a:
        return re.sub(r'^[\s,;:]+', '', b)
    if not b:
        return a.rstrip(' ,;:(-\u2013\u2014')
    return a + ('' if re.match(r'[,;:.!?)]', b) else ' ') + b


def _role(own):
    """What a mention's own clause does with the account: 'pick' (an order, a position, a read), 'swap', 'in' (money into perps:
    deposit / put / add with no other place named), 'out' (money out of perps: withdraw / send / lend …, or a deposit somewhere
    else: "put 5 usdc on navi using perps account #1042"), '' (none: a remark, a question)."""
    if _PICK_CL.search(own):
        return 'pick'
    if _SWAP_V.search(own):
        return 'swap'
    if _IN_V.search(own) and not _DEST.search(own):
        return 'in'
    return 'out' if _OUT_V.search(own) or _IN_V.search(own) else ''


def _clause(t, s, e):
    """(own clause, said first, start and end of the next clause) of a mention at t[s:e]: its own clause is the words before it up
    to a clause break, or, when nothing but filler stands there (said first), the clause after it."""
    before = _SEP.split(t[:s])[-1]
    n0 = _CONN.match(t, e).end()
    m = _SEP.search(t, n0)
    n1 = m.start() if m else len(t)
    lead = bool(_LEAD.fullmatch(before))
    return (t[n0:n1] if lead else before), lead, n0, n1


def _bare(m):
    """The mention's number is bare: no "#", "no.", "number", "id" or ":" before it."""
    no = m.groupdict().get('no')
    return no is not None and not no.strip()


def _amountish(t, i):
    """What follows a bare number at t[i:] makes it an amount: a unit, a count or a money word ("5 percent", "2 weeks ago", "5 coins"),
    or a coin, typos included ("5 usdt", "5 usdcc", "5 usdcs"), read before the typo fixer runs."""
    if _UNIT.match(t, i):
        return True
    w = re.match(r'\s*([A-Za-z]{2,10})\b', t[i:])
    w = w.group(1).lower() if w else ''
    return bool(w) and (any(w.startswith(c) or len(w) >= 4 and difflib.SequenceMatcher(None, w, c).ratio() >= 0.8 for c in _COINS)
                        or any(w.startswith(c) and len(w) <= len(c) + 1 for c in _COINS3))


def _ids(t, m):
    """(the numbers of one mention, in order; where its account words end): the first number, then each of a list ("#1 and #2",
    "perps accounts 2000 and 1042"). A list number without "#" counts after a plural account word or a bare first number, never
    before an amount word ("perps account #2000 and 5 usdc": the list ends at the 5)."""
    ids, end = [_norm(m.group('id'))], m.end('acct')
    more = m.groupdict().get('more')
    if more:
        loose_ok = _bare(m) or bool(re.match(r'\s*\(?\s*(?:my\s+)?(?:accounts|accts)\b', m.group('acct'), re.I))
        at = m.start('more')
        for x in _ITEM.finditer(more):
            if not x.group(1) and (not loose_ok or _amountish(t, at + x.end())):
                end = at + x.start()
                break
            ids.append(_norm(x.group(2)))
    return [n for n in ids if n], end


def read(text):
    """{'nums': the perps accounts the message names next to a perps word, in order, each once; 'loose': "account #N" said away from
    it (never the pick); 'vague': it names one Kivy can't tell ("my other perps account"); 'each': one of those is "each / both / either
    perps account"; 'roles': (number or '' for a vague one, role) per mention; 'bare': numbers named without "#" / "no." / "id";
    'words': number words read as a vague account ("perps account two"); 'transfer': (from, to) when money goes from one perps account
    into another; 'clean': the message without the account words; 'base': without the vague words too}."""
    typed = str(text or '')
    t, src = _respell(typed)                          # the words read with their typos fixed; cut as typed (back)
    found = []
    for rx in _MENTIONS:
        for m in rx.finditer(t):
            if _bare(m) and _amountish(t, m.end('id')) or not m.groupdict().get('prep') and _THEIRS.search(t[:m.start()]):
                continue                              # "my perps account 5 usdt", "… 2 weeks ago": an amount or a count; "bob's perps account"
            found.append((m.start(), m.end(), m))
    found.sort(key=lambda x: (x[0], -x[1]))
    hits = []
    for s, e, m in found:                             # the first of two overlapping readings
        if _norm(m.group('id')) and not any(s < e2 and s2 < e for s2, e2, _ in hits):
            hits.append((s, e, m))
    nums, cuts, roles, bare = [], [], [], set()       # roles: (mention, number, role)
    for k, (s, e, m) in enumerate(hits):
        g = m.groupdict()
        ids, aend = _ids(t, m)
        nums += [n for n in ids if n not in nums]
        if _bare(m) and len(ids) == 1:
            bare.add(ids[0])
        prep = re.sub(r'\s+', ' ', (g.get('prep') or '').lower())
        end = m.end('close') if g.get('close') and '(' in (g.get('lead') or '') and aend == m.end('acct') else aend
        own, lead, n0, n1 = _clause(t, s, end)
        at_end = bool(_FILL.fullmatch(_EMOJI.sub(' ', t[end:])))
        whole, only = [s, n0 if lead else end, ''], [m.start('acct'), aend, '']   # said first: its "and" / "to" / comma go too
        if _NEG.search(t[:s]):                        # "not from perps account #2000": a remark about it, only the account words go
            role = ''
            cuts.append(only)
        elif prep in _PICK_P:
            role = _role(own)
            if role not in ('pick', 'swap') and at_end and _PERPW.search(t[:s] + ' ' + t[end:]):
                role = 'pick'                         # the choice card's button: perps is said before it
            if role in ('pick', 'swap'):
                cuts.append(whole)                    # an order, a read, a swap, the button: whole, as before
            elif role in ('in', 'out'):
                place = 'into perps' if role == 'in' else 'from perps'
                if lead:                              # said first: the place goes to the end of the next clause
                    p = n0 + _FILL_END.search(t[n0:n1]).start()
                    cuts += [[s, n0, ''], [p, p, place]]
                else:
                    cuts.append([s, end, place])
            else:                                     # no money and no order in its clause: at the end whole, as before; else the
                cuts.append(whole if at_end else only)   # words around it stay ("how much is on perps …")
        elif prep in ('from', 'out of', 'off'):
            role = 'pick' if _ORDER_W.search(own) else 'out'
            cuts.append(whole if role == 'pick' else only)   # "close my sui long from perps account #2000 and withdraw the margin"
        elif prep in ('into', 'onto', 'to'):
            role = 'in'
            cuts.append(only)
        elif prep == 'in':                            # a place ("put 5 usdc in perps account #1042"), unless an order, a position, a swap
            role = _role(own)                         # or a read: then a pick, whole as before
            if role in ('pick', 'swap'):
                cuts.append(whole)
            elif role == 'out':                       # money going out: "send all usdc in perps account #2000 to bob.sui" (a wallet send)
                cuts.append([m.start('prep'), aend, 'from perps'])
            else:
                cuts.append(only)
        else:                                         # no place word ("top up perps account #2000 with 10 usdc"): its clause says
            role = _role(own)                         # what it does; only the account words go
            cuts.append(only)
        roles += [(k, n, role) for n in ids]
    if cuts and _FILL.fullmatch(_EMOJI.sub(' ', t[cuts[-1][1]:])) and cuts[-1][0] < cuts[-1][1]:
        cuts[-1][1] = len(t)                          # "… account #2000 thanks 🙏": nothing after the pick but filler
    loose = []
    if _PERPW.search(t):                              # "account #2000" away from the perps word, in a message that says perps
        for rx in _LOOSE:
            for m in rx.finditer(t):
                s, e = m.start(), m.end()
                pre = re.sub(r'(?i)\b(?:aftermath\s+)?(?:perps?|perpetuals?|futures)\s+$', '', t[:m.start('acct')])   # whose: the words before
                n = _norm(m.group('id'))
                theirs = _THEIRS.search(pre) and not re.search(r"\b(?:from|out\s+of|off)\s+\S+\s+$", pre)   # money FROM bob's account: named (asked)
                if not n or any(s < c[1] and c[0] < e for c in cuts) or _bare(m) and _amountish(t, m.end('id')) or theirs or _NOT_PERPS.search(pre):
                    continue                          # "account 2 weeks", "his / bob's / bob.sui account #12", "my wallet account #3"
                if (m.groupdict().get('lead') or '').startswith(',') and re.match(r'\s*,', t[e:]):
                    e = t.index(',', e) + 1           # ", account #2000," : both commas go
                if n not in nums and n not in loose:
                    loose.append(n)
                if _bare(m):
                    bare.add(n)                       # "… using account 50 …": asked if 50 is the amount when no other amount is typed (card)
                roles.append((len(hits) + len(loose) + len(cuts), n, '' if _NEG.search(t[:s]) else _role(_clause(t, s, e)[0])))
                cuts.append([s, e, ''])
    taken = [(s, e) for s, e, _ in hits] + [x.span() for x in _OPEN_NEW.finditer(t)]   # "my old perps account #2000" names it; "open a new one" is no pick
    vague = [v for v in _VAGUE.finditer(t) if not any(v.start() < e and s < v.end() for s, e in taken)]
    words = []                                        # what the choice card's buttons drop of each vague mention (base)
    for j, v in enumerate(vague):
        pm = _PREP_BEFORE.search(t[:v.start()])
        p = re.sub(r'\s+', ' ', pm.group(1).lower()) if pm else ''
        own = _clause(t, v.start(), v.end())[0]
        r = '' if _NEG.search(t[:v.start()]) else ('pick' if _ORDER_W.search(own) else 'out') if p in ('from', 'out of', 'off') else \
            'in' if p in ('into', 'onto', 'to') else _role(own) if p else ''
        roles.append((-1 - j, '', r))
        g = 'w' if v.group('w') else 'q' if v.group('q') else 'n'
        if p in _PICK_P and r in ('pick', 'swap', 'in', 'out'):   # "using my other perps account" -> "from perps"; an order's pick goes whole
            words.append([pm.start(1), v.end(), {'in': 'into perps', 'out': 'from perps'}.get(r, ''), g])
        else:
            words.append([v.start(g), v.end(g), '', g])

    def back(s, e):                                   # a span of the respelled text -> the same words as typed
        if not src:
            return s, e
        return (src[s][0], src[e - 1][1]) if e > s else ((src[s][0],) * 2 if s < len(src) else (len(typed),) * 2)

    def cut(cs):
        s2 = typed
        for s, e, rep in sorted(cs, key=lambda c: (c[0], c[1]), reverse=True):
            s, e = back(s, e)
            s2 = _join(s2[:s], s2[e:], rep)
        return s2 if cs else typed
    # base, for a choice card's buttons, also drops the vague word: "… from my perps account … on perps account #1042" must not read
    # as vague again. The readers see it (clean): a remark such as "my other perps account is empty" answers as before.
    clean, base = cut(cuts), cut(cuts + [x[:3] for x in words])
    # money from one perps account into another: an "out" mention and an "in" mention that are not the same account, or "from perps …
    # to perps" once the account words are gone
    outs, ins = [(k, n) for k, n, r in roles if r == 'out'], [(k, n) for k, n, r in roles if r == 'in']
    pair = next(((a, b) for a in outs for b in ins if a[0] != b[0] and (a[1] != b[1] or not a[1])), None)
    transfer = (pair[0][1], pair[1][1]) if pair else (next((n for _, n in outs if n), ''), next((n for _, n in ins if n), '')) \
        if (nums or loose or vague) and _XFER.search(base) else None
    return {'nums': nums, 'loose': loose, 'vague': bool(vague), 'each': any(v.group('q') for v in vague), 'roles': [(n, r) for _, n, r in roles],
            'bare': bare, 'words': [v.group('nw').lower() for v in vague if v.group('n')], 'transfer': transfer, 'clean': clean, 'base': base}


class Choose(BaseException):
    """Raised inside a chat answer when the request must name a perps account first; the chat scope turns it into the choice
    card. A BaseException on purpose: the readers' own `except Exception` must never swallow it into a wrong "no account"."""
    def __init__(self, answer):
        super().__init__('pick a perps account')
        self.answer = answer or {}


def current():
    return getattr(_REQ, 'pick', '') or ''


def _clean_id(v):
    s = str(v or '').strip().lstrip('#').rstrip('n')
    return s if re.fullmatch(r'\d{1,20}', s) else ''


def begin(path, raw=None):
    """Start of every HTTP request (server.py _heavy): forget the last request's pick, take this one's — perps_account in a
    perps POST body (or spec.perps_account), &account= on a perps read. Returns the path without its query."""
    _REQ.pick, _REQ.used, _REQ.depth, _REQ.quiet = '', '', 0, False
    _REQ.rd, _REQ.seen = None, None
    p = str(path or '').split('?', 1)[0]
    if p.startswith('/api/perp/') or p in ('/api/tx/perp', '/api/tx/compose'):
        try:
            if raw:
                b = json.loads(raw)
                _REQ.pick = _clean_id(b.get('perps_account') or (b.get('spec') or {}).get('perps_account')) if isinstance(b, dict) else ''
            else:
                _REQ.pick = _clean_id((parse_qs(urlparse(str(path)).query).get('account') or [''])[0])
        except Exception:
            _REQ.pick = ''
    return p


def _named(rd):
    """Every account a reading names (next to a perps word, then the loose ones), in order, each once."""
    rd = rd or {}
    return list(dict.fromkeys(list(rd.get('nums') or []) + list(rd.get('loose') or [])))


def _one(rd):
    """The pick a reading gives: its one account, named next to a perps word; '' for two different ones, a vague one, or one said
    only away from the perps word (asked, never guessed)."""
    return rd['nums'][0] if rd['nums'] and len(_named(rd)) == 1 and not rd['vague'] else ''


# an earlier turn that acted on an account: a money or order request (not a question, not a remark), the choice card's button, a
# bare pick ("perps account #1042"). Only those pick it for the turns after (2026-11-26: a question "is perps account #2000 safe?"
# placed the next order on #2000, over the account the user had picked).
_ACT = re.compile(r'\b(?:withdraw|move|lend|supply|take|pull|send|transfer|pay|give|tip|deposit|put|add|top\s*up|fund|park|swap|convert|close|long|short|'
                  r'buy|sell|stop|sl|tp|leverage|margin|trade|cancel|bring|get|use)\b|\d\s*x\b', re.I)
_ASK = re.compile(r"^\s*(?:what|what's|whats|how|why|is|are|am|was|were|does|do|did|should|which|who|when|where|explain|tell\s+me|can\s+i|could\s+i)\b|\?\s*$", re.I)
_POLITE = re.compile(r"^\s*(?:(?:please|pls|ok|okay|hey|kivy)[\s,]+)*(?:can|could|would|will)\s+you\b", re.I)
_BUTTON = re.compile(r'\bon perps account #\d{1,20}\s*$', re.I)   # the choice card's own button ("… on perps account #1042")


def _acted(t, rd):
    if _BUTTON.search(t):
        return True
    return bool(_ACT.search(rd['clean'])) and (bool(_POLITE.match(t)) or not _ASK.search(t))


def take(msg, history=None):
    """(message without its account words, the pick): the perps account this message names anywhere (read); when it names none,
    the newest one an earlier turn of this chat acted on (user turns only: a request, a button, a bare pick; `_acted`), up to an
    "open a new perps account" (after that the user picks again). A message that names an account — even two, a vague one, or one
    said away from the perps word — never takes the chat's earlier pick; nor does a newer question or remark that names another."""
    m = PICK_ONLY_RE.match(msg or '')
    if m:
        return 'perps', _norm(m.group(1))
    rd = read(msg)
    if _named(rd) or rd['vague']:
        return rd['clean'] or 'perps', _one(rd)
    said = set()                                     # accounts newer questions and remarks name
    for h in reversed(history or []):
        if not (isinstance(h, dict) and h.get('role') == 'user'):
            continue
        t = str(h.get('text') or h.get('content') or '')
        if NEW_RE.match(t):
            return msg, ''
        m = PICK_ONLY_RE.match(t)
        hr = None if m else read(t)
        if not m and not (_named(hr) or hr['vague']):
            continue
        if not m and not _acted(t, hr):
            said.update(_named(hr))                  # "is perps account #2000 safe?": no pick; asked if it differs from the pick
            continue
        # the request's one account is the pick, also one said away from the perps word ("pay bob.sui 5 usdc from perps with account
        # 2000"): a button of its answer that drops the account never falls back to another one
        named = [] if m else _named(hr)
        pick = _norm(m.group(1)) if m else named[0] if len(named) == 1 and not hr['vague'] else ''
        return msg, '' if said - {pick} else pick
    return msg, ''


def _clean_history(history):
    """This chat's user turns without their account words, so no reader takes "#2000" in an earlier turn for an amount."""
    out = []
    for h in history or []:
        if isinstance(h, dict) and h.get('role') == 'user' and isinstance(h.get('text'), str):
            rd = read(h['text'])
            if _named(rd):
                h = dict(h, text=rd['clean'] or 'perps')
        out.append(h)
    return out


def need(answer):
    """A perps account answer (builder /perp-account, /perp-preview, /perp-positions): remember the account it resolved; inside
    a chat answer, one that says the user must pick raises Choose (the scope shows the choice card)."""
    if isinstance(answer, dict):
        a = _clean_id(answer.get('id') or answer.get('account') if answer.get('has', True) else '')
        if a and not answer.get('choose'):
            _REQ.used = a
        if isinstance(answer.get('accounts'), list):
            _REQ.seen = answer                       # every account found: the last check's choice card lists them (check)
        if answer.get('choose') and getattr(_REQ, 'depth', 0) > 0 and not getattr(_REQ, 'quiet', False):
            raise Choose(answer)
    return answer


class quiet:
    """`with quiet():` — a summary (net worth, the wallet's positions list) reads the account without ever asking to pick."""
    def __enter__(self):
        self.was = getattr(_REQ, 'quiet', False)
        _REQ.quiet = True

    def __exit__(self, *a):
        _REQ.quiet = self.was


def _num(x, d=2):
    try:
        v = float(x or 0)
    except Exception:
        v = 0.0
    s = ('%.' + str(d) + 'f') % v
    return s.rstrip('0').rstrip('.') if '.' in s else s


def short(a):
    a = str(a or '')
    return a[:6] + '…' + a[-4:] if len(a) > 12 else a


def blocked_line(a):
    who = next((x for x in a.get('others') or [] if x), '')
    return '⛔ Account #%s — another wallet%s can trade it, so Kivy won\'t use it' % (a.get('id'), ' (%s)' % short(who) if who else '')


def blocked_text(answer):
    """The ⛔ lines for every blocked account, with what the user can do; '' when none."""
    bl = [a for a in (answer or {}).get('accounts') or [] if a.get('blocked')]
    if not bl:
        return ''
    return '\n'.join(blocked_line(a) + '.' for a in bl) + '\nRemove the other key in Aftermath\'s app, or open a new account.'


def number(answer):
    """' #1042' for the account an answer uses, '' when none."""
    a = _clean_id((answer or {}).get('id') or (answer or {}).get('account'))
    return ' #%s' % a if a else ''


def others(answer):
    """When the wallet holds more perps accounts than the one in use: say so, and how to see them; '' otherwise."""
    n = len([a for a in (answer or {}).get('accounts') or [] if _clean_id(a.get('id')) != _clean_id((answer or {}).get('id') or (answer or {}).get('account'))])
    if not n or not number(answer):
        return ''
    return ' This wallet holds %d other perps account%s — "my perps accounts" lists them.' % (n, '' if n == 1 else 's')


def summary(a):
    """One account in a line: margin · positions · open orders · stop / TWAP orders."""
    ps = a.get('positions') or []
    parts = ['%s USDC margin' % _num(a.get('margin'))]
    if ps:
        parts.append('%d position%s (%s)' % (len(ps), '' if len(ps) == 1 else 's', ', '.join('%s %s' % (p.get('symbol'), p.get('side')) for p in ps[:3])))
    else:
        parts.append('no positions')
    if a.get('orders'):
        parts.append('%d open order%s' % (a['orders'], '' if a['orders'] == 1 else 's'))
    elif a.get('orders') is None and 'orders' in a:
        parts.append('open orders unknown')
    if a.get('tickets'):
        parts.append('%d stop / TWAP order%s' % (a['tickets'], '' if a['tickets'] == 1 else 's'))
    elif a.get('tickets') is None:
        parts.append('stop / TWAP orders unknown')
    return ' · '.join(parts)


_WORDNUM = dict(zip('one two three four five six seven eight nine ten eleven twelve'.split(), [str(i) for i in range(1, 13)]))


def card(answer, msg, first=(), note=None):
    """The choice card: each usable account (id, margin, positions, open orders and stop / TWAP orders) + "Open a new account".
    Each option asks again: the request without its account words, the pick at the end. Blocked accounts are named in the text,
    never offered. first: accounts the user named, offered first; note: said instead of the usual head line."""
    first = [x for x in first or () if x]
    accts = sorted((a for a in (answer or {}).get('accounts') or [] if not a.get('blocked')),
                   key=lambda a: first.index(_clean_id(a.get('id'))) if _clean_id(a.get('id')) in first else len(first))
    base = re.sub(r'[\s.!?]+$', '', read(msg or '')['base'] or 'perps') or 'perps'
    opts = [{'label': 'Account #%s' % a.get('id'), 'sub': summary(a) if 'margin' in a else '', 'value': '$%s' % _num(a.get('margin')) if 'margin' in a else '',
             'icon': '/icons/aftermath.png', 'coin': 'Aftermath', 'ask': '%s on perps account #%s' % (base, a.get('id'))} for a in accts]
    opts.append({'label': 'Open a new account', 'sub': 'a new Aftermath perps account, only your wallet holds its key',
                 'icon': '/icons/aftermath.png', 'coin': 'Aftermath', 'ask': 'open a new perps account'})
    pe = (answer or {}).get('pick_error')
    if (answer or {}).get('accounts'):               # a number the user named that is none of this wallet's accounts: said, never dropped quietly
        known = [_clean_id(a.get('id')) for a in answer['accounts']]
        pe = '\n'.join([x for x in [pe] if x] + ["Perps account #%s is not one whose key is in this wallet, so Kivy won't use it." % n
                                                 for n in first if n not in known and '#%s ' % n not in (pe or '')]) or None
    # the ⛔ lines; an account the builder's own line already names is said once (it came twice under a blocked pick)
    bt = blocked_text(dict(answer or {}, accounts=[a for a in (answer or {}).get('accounts') or [] if '#%s ' % a.get('id') not in (pe or '')]))
    if not bt and pe and '⛔' in pe:
        bt = 'Remove the other key in Aftermath\'s app, or open a new account.'
    ids = [_clean_id(a.get('id')) for a in accts]
    rd = getattr(_REQ, 'rd', None) or {}
    said = re.sub(r'0x[0-9a-fA-F]+|\S+\.sui\b|@\S+', ' ', base)
    lost = [n for n in sorted(rd.get('bare') or ()) if n in first and n not in ids] + list(rd.get('words') or ()) \
        if not re.search(r'(?<![\w.])\d|%|\b(?:all|half|everything|max|rest|quarter|third)\b', said, re.I) else []
    if lost:                                         # "withdraw from my perps account 50 / five and send it to bob.sui": no other amount is
        n = lost[0]                                  # typed and a button would drop the 50 (its plan took "all"): asked, never dropped
        num = _WORDNUM.get(n, n)
        head = (pe or "Perps account #%s is not one whose key is in this wallet, so Kivy won't use it." % n) if n.isdigit() else 'Which perps account do you mean?'
        return {'text': '\n'.join(x for x in (head, 'If %s is the amount, say it with its coin, e.g. "%s usdc".' % (n, num), bt) if x),
                'widget': {'type': 'choose', 'options': [{'label': 'My perps accounts', 'sub': 'each account with its margin and positions',
                                                          'icon': '/icons/aftermath.png', 'coin': 'Aftermath', 'ask': 'my perps accounts'}]}}
    if len(accts) > 1:
        head = 'Which perps account should Kivy use? This wallet holds the keys of %d Aftermath perps accounts, and Kivy never picks one for you.' % len(accts)
    elif accts and accts[0].get('orders') == 0 and accts[0].get('tickets') == 0:
        head = 'This wallet holds the key of one Aftermath perps account: #%s.' % accts[0].get('id')
    elif accts:
        a = accts[0]
        head = ('Account #%s already has %s. If you placed %s, use it; if not, open a new account — anyone can send a perps account to a wallet.'
                % (a.get('id'), ' and '.join(x for x in ('open orders' if a.get('orders') else '', 'stop / TWAP orders' if a.get('tickets') else '') if x)
                   or 'orders Kivy could not check', 'them' if (a.get('orders') or a.get('tickets')) else 'any'))
    else:
        head = 'This wallet has no perps account Kivy can use.'
    return {'text': '\n'.join(x for x in ((pe or ''), head if note is None else note, bt) if x), 'widget': {'type': 'choose', 'options': opts}}


def stamp(out):
    """Every perps card names the account in use (the page shows "Account #1042" and its build sends it back)."""
    if not isinstance(out, dict) or not isinstance(out.get('widget'), dict):
        return out
    w = out['widget']
    # the account an answer read; else the one the card names; else the one the request names (no read resolved one: the builder
    # checks it at build time, so a card never goes out without the account the user asked for)
    a = getattr(_REQ, 'used', '') or _clean_id(w.get('perps_account')) or _clean_id(w.get('account')) or current()
    if not a:
        return out
    t = w.get('type')
    if t in CARDS or (t == 'chart' and w.get('trade')):
        w['perps_account'] = a
        if t in MONEY_CARDS:
            _say_account(out, a)
    elif t == 'chain' and isinstance(w.get('spec'), dict):
        sp = w['spec']
        if (sp.get('source') or {}).get('op') == 'perps_out' or any(isinstance(k, dict) and k.get('op') == 'perps' for k in sp.get('sinks') or []):
            w['perps_account'] = a
            sp['perps_account'] = a
            _say_account(out, a)
    return out


# the account in the words of each money step, not only in the card's header (2026-11-26): "Withdraw 5 USDC from perps account #1042"
_YOUR = [(re.compile(r'\b[Yy]our Aftermath perps account\b'), 'Aftermath perps account #%s'), (re.compile(r'\bYour perps account\b'), 'Perps account #%s'),
         (re.compile(r'\byour perps account\b'), 'perps account #%s')]
# the order, close and stop-loss texts, first or after a 'I read "lnog" as "long".' / "Read as $5." sentence
_ON = [(re.compile(r'(?:^|(?<=\. ))(Check your \S+ order)( and confirm)'), r'\1 on perps account #%s\2'),       # the order card
       (re.compile(r'(?:^|(?<=\. ))(Close .+?)( at market\?)'), r'\1 in perps account #%s\2'),               # a close
       (re.compile(r'(?:^|(?<=\. ))(Set .+? on your \S+ (?:long|short))\?'), r'\1 in perps account #%s?')]   # a stop-loss / take-profit


def _say_account(out, a):
    """Wording only: "your perps account" -> "perps account #1042" in the card's text and in each step of a chain; the order, close and
    stop-loss texts say which account they act on."""
    def name(s):
        for rx, rep in _YOUR:
            s = rx.sub(rep % a, s)
        return s
    for st in (out.get('widget') or {}).get('steps') or []:
        if isinstance(st, dict):
            for k in ('title', 'tt'):
                if isinstance(st.get(k), str):
                    st[k] = name(st[k])
    s = out.get('text')
    if isinstance(s, str) and '#%s' % a not in s:
        s = name(s)
        for rx, rep in _ON:
            if '#%s' % a not in s:
                s = rx.sub(rep % a, s, count=1)
        out['text'] = s


def _moves(w):
    """The card moves perps money or acts on that account's positions (a deposit, a withdrawal, an order, a close, a stop; a chain
    with a perps step) — not a read (positions, the panel) and not a choice."""
    t = w.get('type')
    if t in MONEY_CARDS or (t == 'chart' and w.get('trade')):
        return True
    sp = w.get('spec') if t == 'chain' else None
    return isinstance(sp, dict) and ((sp.get('source') or {}).get('op') == 'perps_out'
                                     or any(isinstance(k, dict) and k.get('op') == 'perps' for k in sp.get('sinks') or []))


_MONEY_W = {'lend', 'withdraw', 'swap', 'swaplend', 'sendcard', 'dust', 'chain'}   # wallet and lending money cards


def _money(out):
    """The answer moves money: a plan, a chain, a lend / withdraw / swap / send card, or a perps card that moves perps money."""
    w = out.get('widget') if isinstance(out, dict) and isinstance(out.get('widget'), dict) else {}
    return isinstance(out, dict) and (bool(out.get('plan')) or w.get('type') in _MONEY_W or _moves(w))


def check(out):
    """The last look at every chat answer (code, AI, route; 2026-11-26), for a message that names a perps account (`read`: anywhere in
    it, a vague one too). A message that names none is never touched.
      - an answer that moves perps money uses the account named, or it becomes the choice card with that account first — never a plan
        from another account (the chat's earlier pick, the wallet's only usable one);
      - an answer that moves money with no perps step, while the message says the money comes from or goes into that account (a reader
        that dropped it: a wallet send, a lend on the best market) or swaps in it: never built, said plainly (`_unused`);
      - money from one of the user's perps accounts into another: Kivy can't in one step — said, with the two steps (`_between`),
        whatever was read ("Who should receive 5 USDC?" asked for a recipient)."""
    rd = getattr(_REQ, 'rd', None) or {}
    nums, vague = _named(rd), rd.get('vague')
    if not (nums or vague):
        return out
    w = out.get('widget') if isinstance(out, dict) and isinstance(out.get('widget'), dict) else {}
    if rd.get('transfer'):
        return {'text': _between(*rd['transfer'])}
    if _moves(w):
        a = _clean_id(w.get('perps_account'))
        if len(nums) == 1 and not vague and a == nums[0]:
            return out
        ch = _named_card(nums, a)
        if not nums and not ch['text'].startswith(('Which', 'Kivy uses one')):   # "my other perps account": which one is it?
            ch['text'] = 'Which perps account do you mean? ' + ch['text']
        return ch
    roles = {r for _, r in rd.get('roles') or ()}
    if _money(out) and roles & {'swap', 'in', 'out'}:
        return _unused(rd, nums, roles)
    return out


def _between(src, dst):
    """Money from one perps account into another (out of scope for now, 2026-11-26): the honest no, with the two steps — never a
    card that builds something else (a wallet deposit)."""
    a = 'perps account #%s' % src if src else 'your other perps account' if dst else 'one perps account'
    b = 'perps account #%s' % dst if dst else 'the other one' if src else 'the other'
    return "Kivy can't move USDC from one perps account to another in one step. Withdraw it from %s to your wallet first, then deposit it into %s." % (a, b)


def _unused(rd, nums, roles):
    """An answer that moves money, but not through the perps account the message names (a reader dropped "from / into perps account
    #N", an AI card): never built. When only vague words were in the way, the choice card (its buttons re-send words the readers have
    not read, so they can't rebuild this answer); else plain words with the request that works."""
    first = 'perps account #%s' % nums[0] if nums else 'perps'
    if 'swap' in roles:
        return {'text': 'A perps account holds only USDC and can\'t swap, so Kivy won\'t build that. To swap USDC from it, say "withdraw '
                        '<amount> usdc from %s and swap it to sui"; to fund it, "swap <amount> sui to usdc and deposit it into %s".' % (first, first)}
    if rd.get('base') != rd.get('clean'):
        ch = _named_card(nums, '')
        if not ch['text'].startswith(('Which', 'Kivy uses one')):
            ch['text'] = 'Which perps account do you mean? ' + ch['text']
        return ch
    acct = ' and '.join('perps account #%s' % n for n in nums) or 'that perps account'
    if 'out' in roles:
        return {'text': 'The plan Kivy read doesn\'t take the money from %s, so Kivy won\'t build it. Start the request with "withdraw '
                        '<amount> usdc from %s".' % (acct, first)}
    return {'text': 'The plan Kivy read doesn\'t put the money into %s, so Kivy won\'t build it. End the request with "… and deposit it '
                    'into %s".' % (acct, first)}


def _named_card(nums, used):
    """The choice card the last look gives: the named accounts first; each button the request without its account words + the pick."""
    seen = getattr(_REQ, 'seen', None) or {}
    rows = [a for a in seen.get('accounts') or [] if isinstance(a, dict)]
    ids = [_clean_id(a.get('id')) for a in rows]
    if not rows and not nums:                        # a vague word and no account list read: ask for its number, never "no account"
        each = (getattr(_REQ, 'rd', None) or {}).get('each')   # "from each perps account": one account per request
        return {'text': ('Kivy uses one perps account per request. Say which one' if each else 'Which perps account do you mean? Say its number')
                + ', e.g. "… on perps account #1042".',
                'widget': {'type': 'choose', 'options': [{'label': 'My perps accounts', 'sub': 'each account with its margin and positions',
                                                          'icon': '/icons/aftermath.png', 'coin': 'Aftermath', 'ask': 'my perps accounts'}]}}
    if rows:                                         # what the builder found this request: blocked ones in the text, never offered
        answer = dict(seen, pick_error='\n'.join("Perps account #%s is not one whose key is in this wallet, so Kivy won't use it." % n for n in nums if n not in ids))
    else:                                            # nothing read (an AI card): the accounts named, then the one the answer used
        answer = {'accounts': [{'id': n} for n in nums + ([used] if used and used not in nums else [])]}
    usable = [n for n in nums if n in ids and not next(a for a in rows if _clean_id(a.get('id')) == n).get('blocked')] if rows else nums
    note = ('You named %d perps accounts, %s. Which one should Kivy use?' % (len(nums), ' and '.join('#' + n for n in nums)) if len(nums) > 1 else
            'Which perps account should Kivy use? You named #%s.' % nums[0] if usable else None)
    return card(answer, (getattr(_REQ, 'rd', None) or {}).get('base') or '', first=nums, note=note)


def spec(sp):
    """/api/tx/compose: the clean spec the server sends the builder, with the account the card named (perps steps only)."""
    if current() and ((sp.get('source') or {}).get('op') == 'perps_out' or any(k.get('op') == 'perps' for k in sp.get('sinks') or [])):
        sp = dict(sp, perps_account=current())
    return sp


def chat_scope(kind):
    """Wraps code_answer ('code': the message and this chat's history give the pick), ai_reply ('ai') and apply_route_check
    ('route'; its second argument is the code answer, passed through) — those two keep the pick code_answer found. Inside,
    Choose becomes the choice card; every perps card that comes out is stamped with the account, then given the last look (check)
    against the accounts the message itself names."""
    def wrap(fn):
        @functools.wraps(fn)
        def inner(msg, history, *a, **k):
            depth, typed = getattr(_REQ, 'depth', 0), msg
            if depth == 0:
                _REQ.used, _REQ.quiet = '', False
                if kind == 'code':
                    _REQ.rd, _REQ.seen = read(msg), None   # the accounts the user typed anywhere, from the message as typed
                    msg, _REQ.pick = take(msg, history)
                    history = _clean_history(history)
            _REQ.depth = depth + 1
            try:
                r = fn(msg, history, *a, **k)
            except Choose as c:
                if depth:
                    raise
                ch = check(card(c.answer, msg, first=_named(getattr(_REQ, 'rd', None))))   # an account the message names comes first
                return (ch, msg, history, False) if kind == 'code' else ch
            finally:
                _REQ.depth = depth
            if depth == 0:
                if kind == 'code' and isinstance(r, tuple) and r:
                    _tidied(r[1] if len(r) > 1 else '')
                    if not (len(r) > 3 and r[3] is True):   # a fixed answer (a pasted secret, a scam) is never touched
                        r = (check(stamp(r[0])),) + tuple(r[1:])
                        r = (_safeguard(typed, r, a[0] if a else k.get('address'), history),) + tuple(r[1:])   # card vs words (kivy/safeguard.py)
                elif kind in ('ai', 'route'):
                    r = check(stamp(r))
            return r
        return inner
    return wrap


def _safeguard(typed, r, address, history):
    """code_answer's answer after the safety guard (kivy/safeguard.py, 2026-12-02): the card the chat order built, compared with the words —
    the answer, a plain question in its place, or the answer plus one line. Imported when first called, so this module stays a leaf when it
    loads; any error there: the answer unchanged."""
    try:
        from . import safeguard
        return safeguard.look(typed, r[1] if len(r) > 1 else typed, r[0], address, history)
    except Exception:
        return r[0]


def _tidied(msg):
    """The last look reads the tidied message too: an account its words name that the message as typed did not (a wording only
    the tidy steps turn into one) counts as named, and the choice card's buttons then re-send the tidied words without it, so a
    tapped button never asks again. The account words read as typed were cut before tidying, so this adds nothing for them."""
    rd, cur = read(msg), getattr(_REQ, 'rd', None)
    if cur is None:
        return
    extra = [n for n in _named(rd) if n not in _named(cur)]
    if extra:
        _REQ.rd = dict(cur, nums=list(cur['nums']) + [n for n in rd['nums'] if n in extra], loose=list(cur['loose']) + [n for n in rd['loose'] if n in extra],
                       roles=list(cur['roles']) + [x for x in rd['roles'] if x[0] in extra], bare=set(cur['bare']) | (set(rd['bare']) & set(extra)),
                       transfer=cur['transfer'] or rd['transfer'], base=rd['base'])


class wallet_only:
    """`with wallet_only():` — the wallet judged on its own: no pick, never ask ("open a new perps account")."""
    def __enter__(self):
        self.was = (current(), getattr(_REQ, 'quiet', False))
        _REQ.pick, _REQ.quiet = '', True

    def __exit__(self, *a):
        _REQ.pick, _REQ.quiet = self.was
