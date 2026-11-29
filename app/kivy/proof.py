"""Records need proof: who may write a record on a wallet (item 14 of the 2026-11-26 recommendations, 2026-11-26).

Anyone can build a plan for any address — building needs no signature — and report a transaction that wallet made elsewhere
against it. That wrote a false name with ⚠️ into the wallet's Activity and the AI's memory, a check record, a 🚨 alert, a
master-diary alert and a a reviewer run, investor numbers and a permanent Walrus record (QA 2026-11-17 ATK-V1). The 60-second window,
"check 2 green" (faked with no guessing on a plan whose guard is empty: a perps trade, a claim) and the IP that once got a verified
plan (the scan's owner-IP rule) all failed as proof.

A record goes on a wallet only with PROOF that the wallet made THIS plan's transaction (judge):
  · fingerprint — the landed transaction holds exactly what Kivy built for the plan (check2.keep_fingerprint at build, the shape
    tx-facts reads after): the built inputs and commands, in order; after them only Kivy's flat fee, which the page adds
  · sign-in — the wallet's sign-in cookie came with the plan's build or with the report
  · page send — a send the page builds (the server has no bytes of it): check 2 green, so the exact amount reached the exact
    recipient, and it landed after the plan, within PAGE_SEND_MAX of it (the page builds it at Approve, seconds before the wallet)
Nothing counts for a transaction that landed before its plan (LANDED_MARGIN seconds of clock difference; it was 60 s).
One transaction = one plan: the first plan that proves a digest holds it (IntentStore.hold); a claim without proof holds nothing,
so it never keeps a transaction from the wallet's own plan. Without proof the verdict goes to the operator-only file
(check2.unproven), never to the wallet.
Not read is not a verdict (wait_for): when check 2 could not read what judge needs, it reads it again later (check2.CHECK_AGAIN)
before anything is written. Kivy's own transaction changed before signing (altered) is no proof either, but its mismatch is the
🚨 kind: the operator hears of it at once (tools/watchdog.py operator_alerts), not in the grouped line.
Its wallet sees a warning in its Activity too, only with the proof kivy/altered.py asks for (Kivy's fee paid in it, or the wallet's
sign-in: 2026-11-27); the 🚨 stays.
"""
# How it runs: imported by site/server.py (POST /api/tx/log: attach, reported) and kivy/check2.py (verify_later: wait_for, judge,
# altered; scan_once: fp_match); nothing here runs on its own. Tests: tests/test_txproof_20261126.py.
import calendar
import re
import time

import accounts

LANDED_MARGIN = 5                                     # seconds a transaction's chain time may read before its plan's (both clocks NTP-synced)
# commands the page may add after Kivy's own: the flat fee (index.html addFee). From the gas coin: a split and a transfer (2). From
# the address balance (the SDK's coinWithBalance, @mysten/sui 2.36): redeem, split, send the rest back, transfer (4); SUI in coins AND
# the balance at once adds a merge (5, one more for every 500 coins past the first 500). Past 6 it is not the fee.
FEE_TAIL = 6
# a page send counts as proof only when it lands within this long after its plan: the page builds the plan at Approve, seconds
# before the wallet opens, so 30 minutes is room for a slow signer. A plan lives 24 h: someone who knows a payment is coming
# (an invoice: the amount and their own address) could build its plan for the payer's wallet hours ahead (review 2026-11-26)
PAGE_SEND_MAX = 1800


def landed_at(s):
    """A chain time ('2026-11-26T11:53:12.345Z') in seconds, or None."""
    try:
        t = str(s or '')
        ms = re.search(r'\.(\d+)', t)
        return calendar.timegm(time.strptime(t[:19], '%Y-%m-%dT%H:%M:%S')) + (float('0.' + ms.group(1)) if ms else 0.0)
    except (ValueError, TypeError):
        return None


def signed_in(cookie, address):
    """True when a request's Cookie header holds the sign-in of exactly this wallet (accounts.py)."""
    a = str(address or '').lower()
    try:
        return bool(a) and str(accounts.email_from_cookie(cookie) or '').lower() == a
    except Exception:
        return False


def fp_match(fp, shape, fee):
    """Does the landed transaction (its shape, from tx-facts) hold exactly what Kivy built (the plan's fingerprint)? The built inputs
    and commands, in order, at its start; after them nothing — or, on a plan that carries Kivy's flat fee, at most FEE_TAIL commands:
    the fee the page adds (addFee)."""
    if not (isinstance(fp, dict) and isinstance(shape, dict)):
        return False
    bi, bc = list(fp.get('in') or []), list(fp.get('cmd') or [])
    li, lc = list(shape.get('in') or []), list(shape.get('cmd') or [])
    if not bc or li[:len(bi)] != bi or lc[:len(bc)] != bc:
        return False
    extra = len(lc) - len(bc)
    return len(li) == len(bi) if extra == 0 else bool(fee) and 0 < extra <= FEE_TAIL


def altered(fp, shape, fee):
    """Kivy's own transaction, changed before signing (review 2026-11-26): what landed starts with every input Kivy built and with
    Kivy's first command, yet is not what Kivy built — commands added past the fee, or one put in between (that shifts the ones after
    it). No proof: the wallet's own app can build the same start (a claim, a close) and add to it. But its mismatch is the one the 🚨
    alarm is for (a wallet or a page that adds a transfer), so the operator hears of it at once instead of in the grouped line."""
    if not (isinstance(fp, dict) and isinstance(shape, dict)) or fp_match(fp, shape, fee):
        return False
    bi, bc = list(fp.get('in') or []), list(fp.get('cmd') or [])
    li, lc = list(shape.get('in') or []), list(shape.get('cmd') or [])
    return bool(bi) and bool(bc) and li[:len(bi)] == bi and lc[:1] == bc[:1]


def wait_for(it, res, shape, t_landed):
    """True while check 2 has not read what judge needs to decide this plan: not a verdict, so check 2 reads it again later
    (check2.CHECK_AGAIN) instead of writing anything (review 2026-11-26: one unreadable half-minute — kivy-lend restarting, every
    provider failing — sent a real user's record to the operator's file for good). Needed: the transaction itself (res ok None:
    check 2 could not read it), and for proof without a sign-in the shape of what landed (a plan with a fingerprint) or its landing
    time (a page send)."""
    if not it:
        return False                                  # no plan: nothing to prove, whatever the chain says
    if res.get('ok') is None:
        return True
    if it.get('signed_in') or it.get('signed_in_report'):
        return False
    if it.get('kind') == 'check-send':
        return res.get('ok') is True and t_landed is None
    return bool(it.get('fp')) and not shape


def judge(it, res, shape, t_landed, sender=None):
    """(proof, why) for one plan and its landed transaction: 'sign-in', 'fingerprint' or 'page send' — or None with the reason in a
    few words (for the operator-only file). res: check 2's verdict; shape, t_landed (seconds), sender: what the chain says, None =
    not read. One transaction = one plan is decided by the caller, under its lock (check2.verify_later)."""
    if not it:
        return None, 'no plan on record'
    if sender and str(sender).lower() != str(it.get('address') or '').lower():
        return None, 'another wallet signed it'      # whatever else matches: a name never goes on someone else's transaction
    if t_landed is not None and t_landed < float(it.get('at') or 0) - LANDED_MARGIN:
        return None, 'it landed before the plan was built'
    if it.get('signed_in') or it.get('signed_in_report'):
        return 'sign-in', ''
    if fp_match(it.get('fp'), shape, it.get('fee_sui')):
        return 'fingerprint', ''
    if it.get('kind') == 'check-send':                # the page builds it: no fingerprint, the exact payment after the plan instead
        if res.get('ok') is True and t_landed is not None and t_landed <= float(it.get('at') or 0) + PAGE_SEND_MAX:
            return 'page send', ''
        if res.get('ok') is True and t_landed is not None:
            return None, 'a send that landed more than %d minutes after its plan' % (PAGE_SEND_MAX // 60)
        return None, 'a send that did not match its plan exactly' if res.get('ok') is False else 'a send whose result or landing time was not read'
    if not it.get('fp'):
        return None, 'no fingerprint of what Kivy built, and not signed in'
    if not shape:
        return None, 'the landed transaction could not be read, and not signed in'
    return None, 'not the transaction Kivy built for this plan, and not signed in'


def attach(it, iid, dg, dd, ip):
    """POST /api/tx/log: may this report attach digest `dg` to the plan? The plan's wallet sent it (dd: tx_detail), the visitor who
    built the plan reports it (audit nv #7), it landed after the plan was built (a transfer made before a plan can't be claimed), and
    no other plan holds it with proof. The plan, or None. Proof itself is check 2's (judge), once tx-facts has read what landed."""
    if not dd or dd.get('error') or str(dd.get('sender') or '').lower() != it.get('address'):
        return None                                   # the plan was for another wallet
    if it.get('ip') and it['ip'] != ip:
        return None                                   # only the visitor who built the plan may attach it
    t = landed_at(dd.get('time_utc'))
    if t is None or t < float(it.get('at') or 0) - LANDED_MARGIN:
        return None                                   # it landed before the plan: never this plan's
    h = _INTENTS.holder(dg)
    if h and h != iid:
        return None                                   # one transaction = one plan: another plan proved it first
    return it


def reported(it, iid, dg, cookie):
    """POST /api/tx/log once attach() took the report: the plan's one transaction is `dg`, and its check 2 starts. The wallet's
    sign-in cookie on the report is proof too. With proof known already (signed in at the build or now) the diary line — the name
    in Activity — goes on at once, as before; otherwise it waits for check 2 to find proof ('checking'). Returns that word."""
    first = not it.get('logged')
    it['logged'] = dg
    if signed_in(cookie, it.get('address')):
        it['signed_in_report'] = True
    _INTENTS.save(iid)
    mark_dirty(it.get('address'))
    d = diary_line(dg, it.get('label')) if it.get('signed_in') or it.get('signed_in_report') else 'checking'
    if first:                                         # its plan's check, even if someone logged the digest first
        verify_later(dg, iid)
    return d


# ── Names from the plan and lending modules. check2 imports this module back at its end, so these imports come last
#    (kivy/__init__.py: the tests' S.name = fake reaches the names held here too). ──
from .check2 import _INTENTS, diary_line, verify_later  # noqa: E402
from .lending import mark_dirty  # noqa: E402
