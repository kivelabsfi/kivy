"""What the AI may build and say (2026-11-25; the wrong answers of 2026-11-19): small checks around its plan tools and its text.
Each refuses only what was plainly wrong that day; everything else is answered as before (the third review's rule: a guard that knows
wordings refuses honest orders, so there is none about "it", swaps or approvals).

1. Perps money (plan_error). A message whose ONLY money job is to lend PERPS usdc (perpslend.wants + one_job) gets no USDC wallet plan from
   the model: plan_lend lent WALLET usdc, and with none there its card swapped SUI into it. The model is told to show the choice
   (show_card perps_to_lending: perps or wallet). Not after a withdrawal from perps that was just signed: that money is in the wallet.
2. No lending / swap tool is forced on such a message (perps_place).
3. A send they want from perps (perpsend.ai_error): no WALLET plan_send; they are told how to say it (one approval). The same for a send
   that takes lent coins (lentsend.ai_error, 2026-11-29: "move 0.1 usdc from navi to bob.sui").
4. A promise without a card (last_look): the 2026-10-21 texts (AI_FAKE_PLAN), and an answer that is nothing but "I'll set that up now.".
5. The same person named twice (2026-11-29, review 3): no plan_send of one of the amounts ("mvoe 1 usdc to bob.sui and 2 usdc to bob.sui"
   reached the model: a typo the readers left alone); they are asked, as the read guard asks. Nor a plan_send of the number they said to
   keep ("forward all my usdc to bob.sui but keep 5": the 5 was typed, so the amount check let it through — review 4), nor of "all" there
   or of a number they never typed (the amount check lets the whole balance through as "all": review 5). An amount kept of another coin
   is no part of the send ("all my usdc … and keep 1 sui for gas": all the USDC — review 6).
"""
# How it runs: imported by site/server.py (_ai_reply's tool gate, ai_reply); nothing here runs on its own. Pure text work: no chain
# reads, no server state (lentsend reads coin names only). Tests: tests/test_wronganswers_20261125.py, tests/test_movesend_20261129.py (faked brain).
import re
from . import perpsend as PERPSEND
from . import perpslend as PERPSLEND


def prev_coin(history, coin_of, ref_nums):
    """The coins of the user's own latest earlier turn that names any (moved here from server.py): {coin}; set() when it names two ("it" is
    unclear — the model must ask); None when no turn names one."""
    for h in reversed(history or []):
        tx = str(h.get('text') or h.get('content') or '') if isinstance(h, dict) and h.get('role') == 'user' else ''
        if not tx or tx.lstrip().startswith('['):
            continue
        pc = {c for c in (coin_of(w) for w in re.findall(r'[A-Za-z][A-Za-z0-9]{1,9}', ref_nums.sub(' ', re.sub(r'0x[0-9a-fA-F]+(?:::\w+)*', ' ', tx)))) if c}
        if pc:
            return pc if len(pc) == 1 else set()
    return None


# ── 1 + 2. Perps money ──
_PLACE = re.compile(r'\b(?:perps?|margin|long|short|leverage)\b'
                    r'|\b(?:withdraw|take|pull|get|move|put|deposit|add|lend|supply)\b[^,.;:!?]*\b(?:from|out\s+of|in|into|to|on|onto)\s+(?:my\s+|the\s+)?(?:aftermath|af|futures|trading\s+account)\b(?![.-]\w)', re.I)


def perps_place(msg):
    """The message is about the perps account (or an order), so no lending / swap tool is forced on the model: "withdraw that from aftermath"
    forced the LENDING withdrawal (2026-11-19). "swap it on aftermath" is the swap venue, "lend it on navi, aftermath is hard" a remark."""
    return bool(_PLACE.search(msg or '')) or PERPSLEND.wants(msg)


PERPS_ASK = '(private: the instruction Kivy gives its AI here is not published)'
PERPS_ERR = '(private: the instruction Kivy gives its AI here is not published)'
NO_CHOICE = '(private: the instruction Kivy gives its AI here is not published)'


TWICE_ERR = '(private: the instruction Kivy gives its AI here is not published)'
KEPT_ERR = '(private: the instruction Kivy gives its AI here is not published)'
# "all … but keep 5 / leaving some" (a name's dot is no sentence end: "… to bob.sui but keep 5"); "leave enough for gas" is what all of it does
_KEPT_RE = re.compile(r'\b(?:all|everything|whole|entire)\b(?:[^.!?]|\.(?=\w))*?\b(?:keep(?:ing)?|leav(?:e|ing)|less|minus|except|but)\s+(?:only\s+|just\s+|about\s+)?'
                      r'(?:\$?\s*(\d+(?:\.\d+)?)|(?:one|two|three|four|five|six|seven|eight|nine|ten|twenty|fifty|hundred|a\s+quarter|a\s+third)(?![\w.])'
                      r'|(?:some|a\s+(?:little|bit|few|couple)|part|enough)(?![\w.])(?!.*\bfor\s+(?:the\s+)?(?:gas|fees?)\b))', re.I)
KEPT_ASK = '(private: the instruction Kivy gives its AI here is not published)'
KEPT_ALL = '(private: the instruction Kivy gives its AI here is not published)'


def plan_error(name, a, msg, coin_of, names=(), signed=False, history=None):
    """Why the model may not build this plan (its error text), or None: perps USDC is what they want lent, and nothing else."""
    c, t = coin_of(str(a.get('from_asset') or a.get('asset') or '')), coin_of(str(a.get('to_asset') or ''))
    if name == 'plan_send':
        from .readguard import G_RCPT_RE             # (read when called, as lentsend below)
        rcs = [x.lower() for x in G_RCPT_RE.findall(str(msg or ''))]
        dup = next((x for x in rcs if rcs.count(x) > 1), None)
        if dup:                                       # the same person twice: one amount sent, the other dropped (5.)
            return TWICE_ERR % dup
        km = _KEPT_RE.search(str(msg or ''))
        kc = coin_of(re.match(r'\s*(?:of\s+(?:my\s+|the\s+)?)?([A-Za-z][A-Za-z0-9]{1,9})?', str(msg)[km.end():]).group(1) or '') if km else None
        if km and kc and c and kc != c:               # the amount kept is of another coin: "transfer all my usdc to bob.sui and keep 1 sui for gas"
            km = None                                 # sends all the USDC (review 6: its plan_send was refused, the 1 said to be sent too)
        if km and not km.group(1):                    # "… but keep some": all of it, or a guess, sent (5.)
            return KEPT_ASK
        amt = str(a.get('amount') or '').replace('$', '').strip().lower()
        other = [x for x in re.findall(r'\d+(?:\.\d+)?', re.sub(r'0x[0-9a-fA-F]+|\S+\.sui\b|@\S+', ' ', str(msg or ''))) if km and x != km.group(1)]
        if km and (amt in ('all', 'max', 'maximum', 'everything', 'whole', 'entire', 'full')
                   or re.fullmatch(r'\d+(?:\.\d+)?', amt) and float(amt) != float(km.group(1)) and not any(float(x) == float(amt) for x in other)):
            return KEPT_ALL % (km.group(1), km.group(1))   # "forward all my usdc to bob.sui but keep 5" + plan_send('all') or of the whole balance (a number
                                                           # they never typed: the amount check passes it as "all") sent the 5 too (review 5)
        try:
            kept = km and abs(float(str(a.get('amount')).replace('$', '').strip()) - float(km.group(1))) < 1e-9
        except (TypeError, ValueError):
            kept = False
        if kept:                                      # the number they said to keep, sent (5.)
            return KEPT_ERR % (km.group(1), km.group(1))
    sent = PERPSEND.ai_error(name, c, msg, signed, history)   # a send they want from perps: no wallet send (2026-11-26)
    if sent:
        return sent
    from . import lentsend as LENTSEND               # (read when called: lentsend reads the reader modules, which load after this one)
    lent = LENTSEND.ai_error(name, msg, history)     # a send that takes lent coins: no wallet send either (2026-11-29)
    if lent:
        return lent
    if signed or name not in ('plan_lend', 'plan_withdraw', 'plan_swap') or 'USDC' not in (c, t) or not PERPSLEND.wants(msg) or not PERPSLEND.one_job(msg):
        return None
    return PERPS_ERR if PERPSLEND.card(msg, names) else PERPS_ASK


# ── 3. A promise with no card ──
AI_FAKE_PLAN = re.compile(r"\b(?:i\s+(?:have|'ve)\s+(?:planned|prepared|set\s+up|created|built)|here'?s\s+(?:the|your)\s+(?:plan|transaction)|(?:confirm|approve|sign)\s+(?:it|this|the\s+\w+)?\s*(?:plan\s+|transaction\s+)?in\s+your\s+wallet|do\s+you\s+approve|please\s+(?:confirm|approve))\b", re.I)
_CLAIMED = re.compile(r"\bi\s+(?:have|'ve)\s+(?:planned|prepared|set\s+up|created|built)|here'?s\s+(?:the|your)\s+(?:plan|transaction)", re.I)
_CANT = re.compile(r"\b(?:can't|cannot|can not|won't|unable|not able)\b", re.I)
# the WHOLE answer is one promise: nothing is asked, explained or limited in it
_ONLY_PROMISE = re.compile(r"(?i)^\s*(?:(?:sure|got\s+it|okay|ok|great|perfect|alright|of\s+course|done|yes)\s*[,.!—–-]*\s*)*(?:i'll|i\s+will|i'm\s+going\s+to|let\s+me)\s+(?:now\s+|just\s+|go\s+ahead\s+and\s+)*"
                           r"(?:set\s+(?:that|this|it)\s+up|set\s+up\s+(?:that|this|it|the\s+(?:transaction|swap|transfer|send|lend|move|withdrawal|deposit)|(?:that|this|the)\s+\w+(?:-\w+)*\s+(?:move|transaction|step))|(?:prepare|build|create)\s+(?:that|this|it|the\s+(?:transaction|swap|transfer|send|lend|move|withdrawal|deposit|card)))"
                           r"(?:\s+(?:now|right\s+now|right\s+away|for\s+you))*\s*[.!]*\s*$")
_ONLY_DOING = re.compile(r"(?i)^\s*(?:(?:sure|got\s+it|okay|ok|great|perfect|alright|of\s+course|done|yes)\s*[,.!—–-]*\s*)*(?:(?:i'm\s+)?(?:now\s+)?(?:setting|preparing|building|creating)\s+(?:up\s+)?(?:that|this|it|the\s+(?:\w+\s+)?(?:transaction|swap|transfer|send|lend|move|withdrawal|deposit|card))(?:\s+up)?"
                         r"|i(?:'ve|\s+have)\s+(?:just\s+|now\s+|already\s+)?(?:prepared|created|built|planned|set\s+up)\s+(?:that|this|it|the\s+(?:\w+\s+)?(?:transaction|swap|transfer|send|lend|move|withdrawal|deposit|card)(?:\s+from\s+\w+)?)"
                         r"|i(?:'ve|\s+have)\s+(?:just\s+|now\s+|already\s+)?set\s+(?:that|this|it|the\s+transaction)\s+up)(?:\s+(?:now|right\s+now|right\s+away|for\s+you))*\s*[.!]*\s*$")
NOT_PREPARED = ('I haven\'t prepared a transaction for that yet. Say it in one line and I\'ll show the card to approve — '
                'e.g. "send 5 USDC to 0x…" or "lend all my USDC on NAVI".')


def fake(text, msg):
    """The AI's text says a transaction is planned, being made or ready to approve — and no plan and no card came with it."""
    raw = str(text or '')
    howto = bool(re.match(r'\s*(?:how|what|why|when|where|which|is|are|does|do|can|could|should)\b', msg or '', re.I) or str(msg or '').rstrip().endswith('?'))
    if AI_FAKE_PLAN.search(raw) and (not howto or _CLAIMED.search(raw)) and not _CANT.search(raw):   # a refusal isn't a fake plan (2026-10-23)
        return True
    t = raw.replace('’', "'")
    return not howto and bool(_ONLY_PROMISE.match(t) or _ONLY_DOING.match(t))


def last_look(out, msg):
    """The AI's answer before it is shown. With a plan or any card: as it is."""
    if not out or out.get('plan') or out.get('widget'):
        return out
    return dict(out, text=NOT_PREPARED) if fake(out.get('text'), msg) else out
