// Kivy check 1 — runs in the user's browser right before the wallet opens (copied unchanged from the live site,
// site/src/check1.js). It simulates the exact transaction on Sui and refuses it unless what would happen matches the card
// the user approved; the page calls makeCheck1(document, gqlUrl, NET, pipe). The server re-checks the landed transaction
// against the plan as check 2 (app/kivy/check2.py, check_tx). The rules it reads come from app/kivy_pkgs.json.

// Kivy check 1 — runs in the user's browser right before the wallet opens. It simulates the exact transaction on Sui and
// refuses it unless what would happen matches the card the user approved (the server's guard): allowlisted programs only,
// the call rules, no publish/upgrade, no more of the user's coins out than approved, at least the promised amount in, exact
// amounts to recipients, no payment to an address no one can own, route-only coins only in a pure aggregator swap, no object
// of the user leaving the wallet, account-balance spends bounded, the rules version the page loaded.
// How it runs: its own ES module since 2026-11-14 (architecture programme change 7). The page's wallet module imports
// makeCheck1() and tools/build_page.py bundles it into /app/kivy-<n>.<hash>.js; tests import this file directly.
// makeCheck1(document, gqlUrl, NET, pipe): the four things it takes from the page — the DOM (the #kivy-pkgs, #kivy-calls and
// #kivy-policy data blocks), the Sui GraphQL address for a network, the network, and the stats reporter (never blocks).
export function makeCheck1(document, gqlUrl, NET, pipe) {
// Audit T11: before the wallet opens, simulate the FINAL transaction and compare what it does to this wallet
// with what the user approved (the server's `guard`). Simulation success alone is not enough.
function normAddr(a) { try { return '0x' + BigInt(a).toString(16).padStart(64, '0'); } catch (e) { return String(a).toLowerCase(); } }
function normType(t) { var p = String(t).split('::'); p[0] = normAddr(p[0]); return p.join('::'); }
function ownerAddr(o) { return o && (o.AddressOwner || (o.ConsensusAddressOwner && o.ConsensusAddressOwner.owner)) || null; }
function ownerShared(o) { return !!(o && (o.Shared || o.Immutable || o.$kind === 'Shared' || o.$kind === 'Immutable')); }   // shared or frozen: out of the owner's sole control
// Audit V01: the Move packages a Kivy transaction may call — Suilend, NAVI, Aftermath perps, the framework and the swap
// routes seen so far (same list as /opt/kivy/kivy_pkgs.json). A call to any other package is refused, whatever its module is
// called — a swap-route adapter too (review H1, 2026-10-29: a module NAMED 'router' could drain lent coins); it is also
// reported so it can be vetted and listed (kivy-vet-package).
// Aftermath's swap-route fee wallet: its share can come in a middle coin of the route (afSUI…), which the plan doesn't list
var KIVY_PKGS = (function () {                      // the allowlist: the server puts kivy_pkgs.json in #kivy-pkgs (one list)
  var el = document.getElementById('kivy-pkgs'); try { if (el) return JSON.parse(el.textContent); } catch (e) {}
  return [];                                      // no block: nothing is allowlisted, every call is refused (was a stale copy; a reviewer 2026-11-04 S2)
})().map(normAddr);
// Call rules (the owner "Go" 2026-11-13, after a defensive review found check 1 looked only at WHICH PACKAGES a transaction calls):
// each kind of plan step may call only the functions it needs — a lend plan can't call deposit_ctokens_into_obligation_by_id
// (someone else's account) or repay, a swap plan can't call lending at all. One table, kivy_pkgs.json "calls", which the server
// puts in #kivy-calls; the guard names the plan's steps (g.steps). The server (call_watch) and the builder enforce the same
// table. No table: every call outside the framework is refused (fails closed, as KIVY_PKGS does).
var KIVY_CALLS = (function () {
  var el = document.getElementById('kivy-calls');
  try { if (el) { var c = JSON.parse(el.textContent); if (c && c.steps) return c; } } catch (e) {}
  return {};
})();
// Shared values: kivy_pkgs.json calls.consts is their ONLY copy — this page, the server and the builder read it (architecture
// programme change 5, 2026-11-14; they were typed by hand in all three). A missing value makes check 1 stricter, and a guard
// without the table is refused below.
var KIVY_CONSTS = KIVY_CALLS.consts || {};
// swap routers' own fee wallets (Aftermath; Cetus pays none for Kivy's routes): the ONLY addresses a coin the plan
// never mentions may go to during a swap (audit nv #1 — any address used to pass, so a route could drain lent positions)
var ROUTER_FEE_WALLETS = (KIVY_CONSTS.route_fee_wallets || []).map(normAddr);
// the swap aggregators' entry programs (Aftermath router, Cetus aggregator v3). 2026-10-28: a hop inside their
// route is trusted wherever it goes — a coin only the route touches may go to any address (a pool's fee wallet); the user's own
// coins keep the 1% limit and every "you must receive" check below
var AGG_PKGS = (KIVY_CONSTS.aggregator_entry || []).map(normAddr);
// Aftermath perps (allowlisted): only a perps plan may call it — the server marks its guard `perps`. An order slipped into a swap
// moves no coin and no object, so no other rule here would see it (review K-4, 2026-10-30; the server's check 2 refuses it too)
var PERPS_PKGS = (KIVY_CONSTS.perps_programs || []).map(normAddr);
// a step that takes value out of a protocol (withdraw, redeem, claim, perps collateral …): never part of a pure swap
var PULLS_VALUE = (function () { try { return KIVY_CONSTS.pulls_value ? new RegExp(KIVY_CONSTS.pulls_value, 'i') : /./; } catch (e) { return /./; } })();
// the version of the rules this page loaded (#kivy-policy); every guard names the version that judged its plan
var KIVY_POLICY = (function () { var el = document.getElementById('kivy-policy'); try { return el ? String(JSON.parse(el.textContent)) : ''; } catch (e) { return ''; } })();
var CALL_NEVER = (function () {                  // refused in every plan; a rule that can't be read refuses every call
  try { return KIVY_CALLS.never ? new RegExp(KIVY_CALLS.never, 'i') : null; } catch (e) { return new RegExp(''); }
})();
// a listed package's group: 'fw' (0x1, 0x2) or one of KIVY_CALLS.groups (swap, lend, oracle, perps). In no group: '' — no group
// rule fits it, so every call of it is refused (default deny, a reviewer scan 2026-11-15; it used to count as a swap program)
function callGroup(pkg) {
  if (pkg === normAddr('0x1') || pkg === normAddr('0x2')) return 'fw';
  var gs = KIVY_CALLS.groups || {}, hit = '';
  Object.keys(gs).forEach(function (k) { if ((gs[k] || []).map(normAddr).indexOf(pkg) >= 0) hit = k; });
  return hit;
}
// one rule ('<group or 0x-address>::<module>::<function>', '*' = any, a trailing '*' = starts with) against one call
function callRule(r, c, grp) {
  var p = String(r).split('::');
  var part = function (want, got) { return want === '*' || want === got || (want.slice(-1) === '*' && got.indexOf(want.slice(0, -1)) === 0); };
  return p.length === 3 && (p[0].slice(0, 2) === '0x' ? normAddr(p[0]) === c.pkg : p[0] === grp) && part(p[1], c.mod) && part(p[2], c.fn);
}
// why a call (of a listed package) does not belong in a plan with these steps; '' = it does
function callWhy(c, steps) {
  var grp = callGroup(c.pkg), rules = (KIVY_CALLS.fw || []).slice();
  if (CALL_NEVER && CALL_NEVER.test(c.fn)) return 'it calls ' + c.mod + '::' + c.fn + ', which no Kivy plan may call';
  (steps || []).forEach(function (s) { rules = rules.concat(((KIVY_CALLS.steps || {})[s]) || []); });
  return rules.some(function (r) { return callRule(r, c, grp); }) ? '' : 'it calls ' + c.mod + '::' + c.fn + ', which this plan does not need';
}
// a payment to an address no one can own (2026-11-26): Sui's zero address, or any address whose first 32 hex characters are zeros
// after padding to 64 — Sui's own programs and system objects; no key can produce one, so a coin sent there is gone for good. The same
// rule as the server's payee_refusal (kivy/policy.py; shared cases: tests/policy_vectors.json "payees"). Only the guard's payments are
// judged, never other credits (a route may pay a fee to such an address). '' = fine
function payeeWhy(a) {
  var m = /^0x([0-9a-f]{1,64})$/.exec(String(a == null ? '' : a).trim().toLowerCase());
  return m && m[1].replace(/^0+/, '').length <= 32 ? 'it would pay ' + ('0x' + (m[1].replace(/^0+/, '') || '0')) + ', an address no one can own (coins sent there are gone for good)' : '';
}
// the user's lending keys (a Suilend account's ObligationOwnerCap, NAVI's AccountCap and vault Receipt) and perps key: used only by
// a plan with a step that needs them (KIVY_CALLS.caps) — a swap or a send never touches them; '' = fine
function capWhy(ty, steps) {
  var m = /^0x[0-9a-fA-F]+::(\w+::\w+)(?:<|$)/.exec(String(ty)), caps = KIVY_CALLS.caps || {};
  if (!m || !caps[m[1]]) return '';
  return caps[m[1]].some(function (s) { return (steps || []).indexOf(s) >= 0; }) ? '' : 'it would use your ' + m[1].split('::')[1] + ', which this plan does not need';
}
// json: the transaction as the wallet will get it; g: the server's guard (out / in / vol / pay / gas / fee);
// addr: the signer. Resolves with the balance changes (for pipe), rejects with the reason the card shows.
// Called by sign() in kivyAct1.
function checkIntent(json, g, addr) {
  if (!g) return Promise.reject(new Error('Kivy could not check this transaction, so it was not sent.'));
  // the rules version covers the rules table, this file and the libraries' checksums (kivy/policy.py policy_version). A guard
  // judged by another version, a guard with NO version, or a page that has none itself is refused — it passed before
  // (2026-11-15, a reviewer scan page findings 10 and V12: `g.policy && …` let a guard without a version through)
  if (!KIVY_CALLS.consts || !KIVY_POLICY || !g.policy || g.policy !== KIVY_POLICY)   // rules changed since this page loaded, or unreadable (change 5)
    return Promise.reject(new Error('Kivy\'s safety rules were updated after this page loaded. Reload the page and ask again — nothing was signed.'));
  // a payment to an address no one can own is refused before anything is simulated (2026-11-26): it can't depend on the chain answering
  var nobody = (g.pay ? (Array.isArray(g.pay) ? g.pay : [g.pay]) : []).map(function (p) { return payeeWhy(p && p.address); }).filter(Boolean)[0];
  if (nobody) return Promise.reject(new Error('Kivy stopped this transaction: ' + nobody + '. Nothing was signed.'));
  var calls = [], reserve = {}, odd = false, budget = null, gasOwner = null;
  return import('/vendor/sui-2.36.0.js').then(function (s) { return [s, s]; }).then(function (m) {
    var client = new m[1].SuiGraphQLClient({url: gqlUrl(NET), network: NET});
    var tx = m[0].Transaction.from(json);
    // spending straight from the account balance (FundsWithdrawal): each reserved maximum is read here, not only the simulated
    // result, and must fit what was approved (audit nv #4)
    (tx.getData().inputs || []).forEach(function (inp) {
      var fw = inp && inp.FundsWithdrawal; if (!fw) return;
      var wf = fw.withdrawFrom || {}, mine = wf.Sender || wf.$kind === 'Sender' || (wf.SenderAllowance && normAddr(wf.SenderAllowance.funder) === normAddr(addr));
      if (!mine) return;
      var rs = fw.reservation || {}, ty = fw.typeArg && fw.typeArg.Balance;
      if (rs.MaxAmountU64 == null || !ty) { odd = true; return; }
      var k = normType(String(ty)); reserve[k] = (reserve[k] || 0n) + BigInt(rs.MaxAmountU64);
    });
    var gd = tx.getData().gasData || {};
    if (gd.budget != null && gd.budget !== '') budget = BigInt(gd.budget);   // the transaction's own gas limit (L1)
    gasOwner = gd.owner || null;                     // who pays the network fee (none set: the signer)
    var cmds0 = tx.getData().commands || [];
    if (cmds0.some(function (c) { return c.Publish || c.Upgrade || c.$kind === 'Publish' || c.$kind === 'Upgrade'; }))   // audit nv #2
      throw new Error('Kivy stopped this transaction: it would publish or upgrade a program. Nothing was signed.');
    try { calls = (tx.getData().commands || []).filter(function (c) { return c.MoveCall; }).map(function (c) { return {pkg: normAddr(c.MoveCall.package), mod: c.MoveCall.module, fn: c.MoveCall.function}; }); }
    catch (e) { throw new Error('Kivy could not read this transaction, so it was not sent.'); }
    return tx.build({client: client}).then(function (b) {
      return client.core.simulateTransaction({transaction: b, include: {effects: true, balanceChanges: true, objectTypes: true}});
    });
  }).then(function (s) {
    var t = s.Transaction || s.FailedTransaction || s, st = t.status || {};
    var why = st.error && typeof st.error === 'object' ? (st.error.message || st.error.$kind || JSON.stringify(st.error)) : st.error;   // not "[object Object]"
    if (!st.success) throw new Error('This transaction would fail on-chain' + (why ? ' (' + String(why).slice(0, 100) + ')' : '') + ', so it was not sent.');
    var me = normAddr(addr), SUI = normType('0x2::sui::SUI'), out = {}, inn = {}, got = {}, vol = {}, credit = {}, need = {}, bad = [], warn = [];
    var pays = g.pay ? (Array.isArray(g.pay) ? g.pay : [g.pay]) : [];
    Object.keys(g.out || {}).forEach(function (k) { out[normType(k)] = BigInt(g.out[k]); });
    Object.keys(g.in || {}).forEach(function (k) { inn[normType(k)] = BigInt(g.in[k]); });
    Object.keys(g.vol || {}).forEach(function (k) { vol[normType(k)] = BigInt(g.vol[k]); });
    // gas: never more than this transaction's own budget + 10% (it can't burn more), and never more than the server's cap —
    // a flat 0.1 SUI let a route skim ~0.09 SUI unseen (review L1, 2026-10-29)
    var gasOk = BigInt(g.gas || 0); if (budget != null && budget * 11n / 10n < gasOk) gasOk = budget * 11n / 10n;
    out[SUI] = (out[SUI] || 0n) + gasOk;
    // SUI promised to the user is counted before the network fee, which comes out of the same SUI — a small SUI withdrawal
    // was refused as "short" by its own fee (review K-8 follow-up, 2026-10-30)
    var gu = (t.effects || {}).gasUsed, suiNet = 0n, gasNet = gu ? BigInt(gu.computationCost || 0) + BigInt(gu.storageCost || 0) - BigInt(gu.storageRebate || 0) : gasOk;
    if (gasNet < 0n) gasNet = 0n; if (gasNet > gasOk) gasNet = gasOk;
    // Kivy's own fee comes out of the same SUI too; it is an approved payment (in g.pay, checked below), so it is added back —
    // a dust sweep into SUI was refused for exactly its fee
    var fa = g.fee || g.fee_added;                    // sign() adds the fee, then passes it here as fee_added
    var feeBack = fa && pays.some(function (p) { return normAddr(p.address) === normAddr(fa.address) && normType(p.coin_type) === SUI; }) ? BigInt(fa.mist || 0) : 0n;
    // every approved payment, added up per recipient and coin: two sends to one address need both amounts (audit V01)
    pays.forEach(function (p) { var k = normAddr(p.address) + '|' + normType(p.coin_type); need[k] = (need[k] || 0n) + BigInt(p.amount); });
    Object.keys(reserve).forEach(function (ty) {
      if (reserve[ty] > (out[ty] || 0n)) bad.push('it could take up to ' + reserve[ty].toString() + ' units of ' + ty.split('::').pop() + ' from your account balance' + (out[ty] ? ' (approved ' + out[ty].toString() + ')' : ', which you did not approve'));
    });
    if (odd) {                                       // a new format: reported, and refused (was reported only; a reviewer 2026-11-04 S3)
      pipe(g, 'pkg_unlisted', {pkgs: ['FundsWithdrawal: unreadable reservation']});
      bad.push('it takes from your account balance in a way Kivy cannot read');
    }
    var swapping = !!g.swap && calls.some(function (c) { return c.mod === 'router' && KIVY_PKGS.indexOf(c.pkg) >= 0; });   // Aftermath's own (allowlisted) router, not any module named 'router' (S-01); only in a plan with a swap step (2026-11-13)
    calls.forEach(function (c) {
      if (KIVY_PKGS.indexOf(c.pkg) >= 0) return;
      warn.push(c.pkg + '::' + c.mod);                 // reported for vetting, and refused: no exemption for a module's NAME (review H1)
      bad.push('it calls a program Kivy has not verified (' + c.pkg.slice(0, 10) + '…::' + c.mod + ')');
    });
    if (!g.perps && calls.some(function (c) { return PERPS_PKGS.indexOf(c.pkg) >= 0; })) bad.push('it calls the perps program, which this plan does not use');
    var steps = Array.isArray(g.steps) ? g.steps : [];   // the plan's kinds of step (server: plan_steps); none named = framework helpers only
    calls.forEach(function (c) { if (KIVY_PKGS.indexOf(c.pkg) >= 0) { var why = callWhy(c, steps); if (why) bad.push(why); } });
    // pure aggregator swap: an aggregator is called and nothing outside a router pulls value out of a protocol (no lending
    // withdraw / redeem / borrow / claim, no perps collateral withdraw) — else a route-only coin keeps the strict rule
    var FW = [normAddr('0x1'), normAddr('0x2')];
    var pureAggSwap = !!g.swap && calls.some(function (c) { return AGG_PKGS.indexOf(c.pkg) >= 0; }) &&   // a plan with a swap step only (zero-day review C)
      !calls.some(function (c) { return FW.indexOf(c.pkg) < 0 && PULLS_VALUE.test(c.fn); });   // any module (H1); the pattern: calls.consts.pulls_value
    (t.balanceChanges || []).forEach(function (c) {
      var who = normAddr(c.address), ty = normType(c.coinType), v = BigInt(c.amount);
      if (who === me) {
        if (ty === SUI) suiNet += v;
        if (v >= 0n) { got[ty] = (got[ty] || 0n) + v; return; }
        var ct = g.ctokens && /::reserve::CToken<.+?,\s*(.+)>$/.exec(ty);
        if (ct) {                                   // a withdrawal hands back the user's own receipts — only of the planned coin, and
          var und = normType(ct[1].trim());         // never more receipt units than the planned coin amount (a receipt is worth ≥ 1 unit)
          if (!(und in vol)) bad.push('it would spend receipts of ' + und.split('::').pop() + ', which this plan does not withdraw');
          else if (vol[und] > 0n && -v > vol[und] * 101n / 100n) bad.push('it would spend more ' + und.split('::').pop() + ' receipts than this withdrawal needs');
          return;
        }
        if (-v > (out[ty] || 0n)) bad.push('it would take ' + (-v).toString() + ' units of ' + ty.split('::').pop() + (out[ty] ? ' (approved ' + out[ty].toString() + ')' : ', which you did not approve'));
      } else if (v > 0n) credit[who + '|' + ty] = (credit[who + '|' + ty] || 0n) + v;
    });
    // no balance list is not "nothing moved" (zero-day review D, 2026-11-13): when the signer pays a network fee, the simulation
    // must show the signer's SUI moving — otherwise Kivy can't tell what this transaction does
    var feeRaw = gu ? BigInt(gu.computationCost || 0) + BigInt(gu.storageCost || 0) - BigInt(gu.storageRebate || 0) : null;
    if ((!gasOwner || normAddr(gasOwner) === me) && feeRaw !== 0n &&
        !(t.balanceChanges || []).some(function (c) { return normAddr(c.address) === me && normType(c.coinType) === SUI; }))
      throw new Error('Kivy could not check this transaction, so it was not sent.');
    Object.keys(inn).forEach(function (ty) { if ((ty === SUI ? suiNet + gasNet + feeBack : (got[ty] || 0n)) < inn[ty]) bad.push('you would not receive the ' + ty.split('::').pop() + ' this should pay you'); });
    Object.keys(need).forEach(function (k) { if ((credit[k] || 0n) < need[k]) bad.push('the recipient would not get the ' + k.split('::').pop() + ' you approved'); });
    var payee = {}; pays.forEach(function (p) { payee[normAddr(p.address)] = 1; });
    Object.keys(credit).forEach(function (k) {     // anyone else (a swap route's fee wallet): at most 1% of the most of that coin the plan moves
      var who = k.split('|')[0], ty = k.split('|')[1];
      if (k in need || payee[who]) return;
      var base = [vol[ty], out[ty], inn[ty], got[ty]].reduce(function (m, x) { return x && x > m ? x : m; }, 0n);
      if (swapping && !base && ROUTER_FEE_WALLETS.some(function (w) { return normAddr(w) === who; })) return;   // the route's own fee wallet only (audit nv #1)
      if (!base && pureAggSwap) return;               // a route-only coin inside a PURE trusted-aggregator swap (review pre-launch H1)
                                       // (2026-10-25); the user's own coins keep the 1% limit below, as the server's check 2 does
      if (!base) { bad.push('another address (' + who.slice(0, 10) + '…) would receive ' + ty.split('::').pop() + ' that this plan never mentions'); return; }
      if (credit[k] * 100n > base) bad.push('another address (' + who.slice(0, 10) + '…) would receive ' + credit[k].toString() + ' units of ' + ty.split('::').pop());
    });
    var types = s.objectTypes || t.objectTypes || {};
    ((t.effects || {}).changedObjects || []).forEach(function (o) {
      var was = ownerAddr(o.inputOwner), now = ownerAddr(o.outputOwner), ty = String(types[o.objectId] || '');
      var cw = was && normAddr(was) === me ? capWhy(ty, steps) : '';   // your lending / perps key in a plan that doesn't need it (2026-11-13)
      if (cw) bad.push(cw);
      if (was && normAddr(was) === me && now && normAddr(now) !== me) bad.push('it would hand one of your objects to another address');
      // one of your objects that is not a coin may not leave your wallet in any other way either: wrapped, deleted, put under
      // another object or shared (audit nv #3 — only transfers to an address were caught). Coins merge and split all the time.
      else if (was && normAddr(was) === me && !(now && normAddr(now) === me) && !/^0x0*2::coin::Coin</.test(ty)) bad.push('it would take one of your objects (' + (ty.split('::').slice(-2).join('::') || 'an object') + ') out of your wallet');
      // a NEW object for someone else must be a plain coin (a payment, checked above) — never a wrapper that could carry your funds
      else if (!was && now && normAddr(now) !== me && !/^0x0*2::coin::Coin</.test(ty)) bad.push('it would create something (' + (ty.split('::').slice(-2).join('::') || 'an object') + ') for another address');
      // a coin of yours, or a new coin, made shared or frozen is out of your hands too — anyone may take a shared coin (review M1)
      else if (ownerShared(o.outputOwner) && /^0x0*2::coin::Coin</.test(ty) && (was ? normAddr(was) === me : !o.inputOwner)) bad.push('it would put a coin where anyone can take it (shared)');
      // any other object that already existed and was not shared — another object's child, a wrapped one, someone's — may not
      // end up shared or frozen either (zero-day review E, 2026-11-13). A NEW object may be shared (a new perps account is).
      else if (ownerShared(o.outputOwner) && !/^0x0*2::coin::Coin</.test(ty) && !ownerShared(o.inputOwner) && o.idOperation !== 'Created')
        bad.push('it would make an object (' + (ty.split('::').slice(-2).join('::') || 'an object') + ') shared or frozen');
    });
    if (warn.length) pipe(g, 'pkg_unlisted', {pkgs: warn.slice(0, 5)});
    if (bad.length) throw new Error('Kivy stopped this transaction: ' + bad[0] + '. Nothing was signed.');
    return (t.balanceChanges || []).slice(0, 12).map(function (c) { return {a: normAddr(c.address), t: c.coinType, v: String(c.amount)}; });   // for the stats pipeline
  });
}
  return { normAddr, normType, ownerAddr, ownerShared, KIVY_PKGS, KIVY_CALLS, KIVY_CONSTS, ROUTER_FEE_WALLETS, AGG_PKGS, PERPS_PKGS, PULLS_VALUE, KIVY_POLICY, CALL_NEVER, callGroup, callRule, callWhy, capWhy, payeeWhy, checkIntent };
}
