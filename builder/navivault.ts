/*
 * navivault.ts — which market of a NAVI vault pays a withdrawal, and the withdrawal's calls when that is not the vault's default
 * market (2026-12-08). In detail: the vault object as plain numbers, the contract's share math (value, shares burned, the most one
 * receipt pays out), the choice (sdkPays: the default market can pay it, the SDK's own path; pickMarket: else what the default market
 * pays at no fee first and the rest from the vault market that can), the plain refusals (typed: vault_short + op, so a test can check
 * them against the chain — tests/paused_truth.py), and the navi_vault::withdraw calls.
 * Why (release test, 2026-12-08): NAVI High Yield's default market held 0.1455 USDC and its other markets 2.4 million, and NAVI's vault
 * SDK (@naviprotocol/vault 0.0.1) always withdraws from the default market, so every withdrawal over 0.1455 USDC aborted (10002).
 * The contract (navi_vault::withdraw, disassembled 2026-12-08) pays from any market of the vault when its from_default_market flag is
 * false — and then burns extra shares: that market's penalty (2% on every non-default market of all four vaults Kivy uses, read on
 * chain 2026-12-08) of what it pays from there. So another market is used only when the request says yes to that fee (fee_ok), and
 * then only for what the default market can't pay (review 2026-12-08: the whole payout at 2% cost ~3.5x more); otherwise the build is
 * refused with what the vault pays now. Never a part of a withdrawal.
 * 2026-12-11: NAVI made the idle reserve (0x0) both USDC vaults' default market (IDLE_MARKET; @naviprotocol/vault 0.2.0 reads it):
 * then only the idle coins pay at no penalty (freeOf), the SDK's path pays from them alone, and anything more is refused (payRefusal).
 * Known limit, unreachable while the server never sends fee_ok: with the idle reserve as default, pickMarket plans the whole payout
 * from another market at its penalty (the idle coins it takes first are not counted as free) and an 'everything' leaves no sweep.
 * Fix that before fee_ok is ever sent.
 * Called by: navi.ts vaultLend / vaultFromMarket (the chain and API reads, the price refresh and the SDK's sync + reward steps stay
 * there). Imports: none of Kivy's (plain numbers in, so a test hands in its own vault).
 */
import { normalizeSuiAddress } from '@mysten/sui/utils';

export const U64_MAX = 18446744073709551615n;
// The idle reserve as a vault's default market (NAVI, 2026-12-11: both USDC vaults; @naviprotocol/vault 0.2.0 IDLE_MARKET): no market
// of the vault then pays at no penalty — only its idle coins do. NAVI's own library then withdraws from the idle coins alone (refusing
// more, INSUFFICIENT_LIQUIDITY) and a deposit stays idle in the vault until NAVI's curator lends it out.
export const IDLE_MARKET = normalizeSuiAddress('0x0');
export const idleDefault = (st: VaultState) => st.def === IDLE_MARKET;
const VIRT = 1_000_000n;                 // the contract's virtual shares and assets: +1e6 on both sides of every share price
const WAD = 10n ** 18n;                  // a market's penalty scale (2e16 = 2%; the contract caps it at 30%)

export type VaultMarket = { key: string; balance: bigint; penalty: bigint; active: boolean; storage: string; incV2: string; incV3: string };
export type VaultState = { def: string; ta: bigint; ts: bigint; idle: bigint; markets: VaultMarket[] };
export type VaultReceipt = { id: string; shares: bigint };
// one navi_vault::withdraw of a receipt: dflt = from the vault's default market at no penalty (its idle coins first, from_default_market
// true), else from the chosen market at its penalty; burn = the call's cap on the shares it burns (the planned burn)
export type Plan = { id: string; amount: bigint; burn: bigint; dflt: boolean };
// the last shares of a receipt after its parts (rounding, and the interest since the vault last moved), from the default market at no
// penalty: at most `amount`, what that market surely still holds — the contract pays the receipt's whole worth when that is less
export type Sweep = { id: string; amount: bigint };

// the vault object as NAVI's vault library reads it (navi.getVaultInfo: numbers as text, enums as {$kind}) -> plain numbers; the GraphQL
// JSON shape ('@variant', a bare idle balance) reads the same
export function vaultState(info: any): VaultState {
  const n = (x: any) => BigInt(String(x ?? '0'));
  const a = (x: any) => normalizeSuiAddress(String(x));
  const kind = (s: any) => String(s?.$kind ?? s?.['@variant'] ?? Object.keys(s ?? {})[0] ?? '');
  return { def: a(info.default_market), ta: n(info.total_assets), ts: n(info.total_shares), idle: n(info.idle_balance?.value ?? info.idle_balance),
           markets: (info.markets?.contents ?? []).map((e: any) => ({ key: a(e.key), balance: n(e.value?.current_balance), penalty: n(e.value?.penalty),
             active: kind(e.value?.status) === 'Active', storage: a(e.value?.storage_address), incV2: a(e.value?.incentive_v2_address),
             incV3: a(e.value?.incentive_v3_address) })) };
}

// ── the contract's share math (navi_vault, 2026-12-08) ──
// shares in coin units, rounded down (navi_vault::withdraw's cap of a full withdrawal)
export const valueOf = (st: VaultState, s: bigint) => s * (st.ta + VIRT) / (st.ts + VIRT);
// the shares a payout of `a` burns from a market with penalty p (navi_vault::shares_to_burn: the payout's shares rounded up, plus
// the penalty of the part the market pays, rounded up). All of it is counted as the market's: the vault's idle coins, paid first,
// carry no penalty, so the real burn is never more.
export function burnOf(st: VaultState, a: bigint, p: bigint) {
  const T = st.ts + VIRT, A = st.ta + VIRT, b = (a * T + A - 1n) / A;
  return p > 0n && a > 0n ? b + (b * p + WAD - 1n) / WAD : b;
}
// What a receipt can spend: its shares less a hair for rounding. The share price only rises between this read and the withdrawal
// (interest; the fee is 5% of it, and there is no management fee — read on chain 2026-12-08), so a payout priced now burns no more
// then; a loss NAVI books in between would fail the test run (or the withdrawal's own cap on the shares burned), never take more.
const budget = (s: bigint) => s - s / 1_000_000n - 2n;
// the most one receipt pays out from a market with penalty p
export function maxOut(st: VaultState, s: bigint, p: bigint) {
  const b = budget(s);
  if (b <= 0n) return 0n;
  let lo = 0n, hi = valueOf(st, s) + 1n;
  while (lo < hi) { const mid = (lo + hi + 1n) / 2n; if (burnOf(st, mid, p) <= b) lo = mid; else hi = mid - 1n; }
  return lo;
}
// what the vault pays with no penalty (its idle coins and the default market), and what the wallet's receipts are worth
export const freeOf = (st: VaultState) => st.idle + (idleDefault(st) ? 0n : st.markets.find((m) => m.key === st.def)?.balance ?? 0n);
export const ownedOf = (st: VaultState, rcs: VaultReceipt[]) => rcs.reduce((t, r) => t + valueOf(st, r.shares), 0n);
const least = (...xs: bigint[]) => xs.reduce((a, b) => (b < a ? b : a));
// tests only (navi.ts vaultFault, KIVY_VAULT_FAULT): the vault as if it paid at most n with no penalty — its idle coins first, then
// the default market; the chain may hold more, never less, so what is built on it still runs
export function capFree(st: VaultState, n: bigint): VaultState {
  const idle = least(st.idle, n);
  return { ...st, idle, markets: st.markets.map((m) => (m.key === st.def ? { ...m, balance: least(m.balance, n - idle) } : m)) };
}

// ── the choice ──
// The SDK's own path, unchanged: the default market (with the vault's idle coins) pays it. want: base units, or null = everything —
// then with 0.1% to spare, since the SDK pays the receipts' worth when the withdrawal runs, which grows with interest. More than the
// receipts are worth stays the SDK's too: its own refusal, as before ("Vault receipts cannot cover the requested withdrawal").
export function sdkPays(st: VaultState, rcs: VaultReceipt[], want: bigint | null) {
  const free = freeOf(st), owned = ownedOf(st, rcs);
  return want == null ? free >= owned + owned / 1000n + 1n : free >= want || want > owned;
}

// One receipt after another (fewest shares first, as the SDK plans): first what the vault pays with no penalty (free: its idle coins
// and its default market — from_default_market true), then the rest from a market with penalty p, each part at most what the shares
// left pay. want: base units, or null = everything. room: what that market holds — its parts are cut to it (`most`), or null = not
// cut. null = these receipts can't pay it. other: what comes from that market (its penalty is on this part only).
type Planned = { plans: Plan[]; payout: bigint; other: bigint };
function planFor(st: VaultState, rs: VaultReceipt[], want: bigint | null, p: bigint, free: bigint, room: bigint | null): Planned | null {
  const plans: Plan[] = [];
  let need = want, f = free, r = room, payout = 0n, other = 0n;
  for (const x of rs) {
    let s = x.shares;
    for (const dflt of [true, false]) {
      if (need === 0n) break;
      const top = maxOut(st, s, dflt ? 0n : p);
      let a = need == null ? top : least(need, top);
      if (dflt) a = least(a, f); else if (r != null) a = least(a, r);
      if (a <= 0n) continue;
      const burn = burnOf(st, a, dflt ? 0n : p);
      plans.push({ id: x.id, amount: a, burn, dflt });
      s -= burn; payout += a;
      if (dflt) f -= a; else { other += a; if (r != null) r -= a; }
      if (need != null) need -= a;
    }
  }
  return (need != null && need > 0n) || !plans.length ? null : { plans, payout, other };
}

// What may be left of each receipt after its parts: its unburned shares, and 1/per of the burned ones (the share price only rises
// before the withdrawal runs — interest, at most epoch+1 later — so each burn comes out that much smaller), worth rounded up
function leftOf(st: VaultState, rs: VaultReceipt[], plans: Plan[], per: bigint) {
  return rs.map((x) => {
    const b = plans.filter((q) => q.id === x.id).reduce((t, q) => t + q.burn, 0n);
    return valueOf(st, x.shares - b + b / per) + 1n;
  });
}

// When the default market can't pay it: what the vault pays with no penalty first (its idle coins and the default market, when NAVI
// lists that market with the vault's own objects — known), and only the rest from the vault market that can — Active, known, holding
// that rest — the lowest penalty first, then the most money. `everything` keeps ~0.1% of what it burns in the default market (the
// interest until the withdrawal runs: a transaction expires after epoch+1, at most 48 h — ~0.05% a year at 10%) and sweeps each
// receipt's last shares from there at no penalty, each sweep at most what that market surely still holds (the reviewer's 217 USDC
// wallet: 0.0123 USDC left while the default market held 0.1455 — the old 0.5% margin dropped the sweep). short: none can — `most`
// is the most any one market pays this wallet with the free part (pen: its penalty), never more than the wallet's worth.
export type Pick = { kind: 'market'; m: VaultMarket; plans: Plan[]; sweeps: Sweep[]; payout: bigint; fee: bigint }
                 | { kind: 'short'; most: bigint; pen: bigint };
export function pickMarket(st: VaultState, rcs: VaultReceipt[], want: bigint | null, known: Set<string>): Pick {
  const rs = rcs.filter((r) => r.shares > 0n).sort((a, b) => (a.shares < b.shares ? -1 : a.shares > b.shares ? 1 : 0));
  const ms = st.markets.filter((m) => m.key !== st.def && m.active && m.balance > 0n && known.has(m.key))
    .sort((a, b) => (a.penalty !== b.penalty ? (a.penalty < b.penalty ? -1 : 1) : a.balance > b.balance ? -1 : a.balance < b.balance ? 1 : 0));
  const def = st.markets.find((x) => x.key === st.def);
  const dk = !!def && def.active && known.has(def.key);      // the no-penalty part needs the default market's own objects
  const F = dk ? freeOf(st) : 0n, D = dk ? def!.balance : 0n;
  let most = least(freeOf(st), ownedOf(st, rs)), pen = 0n;
  for (const m of ms) {
    const top = planFor(st, rs, null, m.penalty, F, m.balance);
    if (top && top.payout > most) { most = top.payout; pen = top.other > 0n ? m.penalty : 0n; }
    let use = F;
    if (want == null) {                                       // the reserve for the sweeps, in the default market (not the idle coins)
      const p0 = planFor(st, rs, null, m.penalty, 0n, null);
      const keep = least(p0 ? leftOf(st, rs, p0.plans, 1000n).reduce((t, x) => t + x, 0n) : 0n, D);
      use = F - keep;
    }
    const pl = planFor(st, rs, want, m.penalty, use, null);
    if (!pl || pl.payout <= 0n || pl.other > m.balance) continue;
    const sweeps: Sweep[] = [];
    if (want == null && dk) {
      const took = pl.plans.filter((q) => q.dflt).reduce((t, q) => t + q.amount, 0n);
      let room = D - (took > st.idle ? took - st.idle : 0n);   // the default market after the free parts (they take the idle coins first)
      const est = leftOf(st, rs, pl.plans, 1000n);              // each receipt's own share of the room; the last (biggest) gets the rest
      rs.forEach((x, i) => {
        const a = i === rs.length - 1 ? room : least(est[i], room);
        if (a > 0n) { sweeps.push({ id: x.id, amount: a }); room -= a; }
      });
    }
    return { kind: 'market', m, plans: pl.plans, sweeps, payout: pl.payout, fee: (pl.other * m.penalty + WAD - 1n) / WAD };
  }
  return { kind: 'short', most, pen };
}

// ── the plain refusals ──
// a coin amount for a person: at most 6 decimals, rounded down (a fee: up), no trailing zeros
export function amt(u: bigint, dec: number, up = false) {
  const d = Math.min(dec, 6), f = 10n ** BigInt(dec - d), v = up ? (u + f - 1n) / f : u / f;
  const t = v.toString().padStart(d + 1, '0');
  return d ? (t.slice(0, -d) + '.' + t.slice(-d)).replace(/\.?0+$/, '') : t;
}
export const pctOf = (p: bigint) => String(Number(p) / 1e16);           // 2e16 -> '2'
// The vault can't pay it without NAVI's fee and the request did not say yes to one (fee_ok, which the server never sends yet — so the
// fee is not named: nobody can accept it; review 2026-12-08): what the vault pays now. several: one of several withdrawals in one go
// ("withdraw all my USDC from everywhere"), where the way on is to leave this one out
export function payRefusal(name: string, sym: string, dec: number, free: bigint, several = false) {
  const f = amt(free, dec), some = free > 0n && f !== '0';
  return (some ? `${name} can pay out only ${f} ${sym} right now: NAVI has the rest lent out in its markets. `
               : `${name} can't pay out right now: NAVI has the money lent out in its markets. `)
    + (several ? (some ? `Leave ${name} out, or take ${f} ${sym} or less from it.` : `Leave ${name} out, or try again later.`)
               : (some ? `Withdraw ${f} ${sym} or less, or try again later.` : 'Try again later.'));
}
// no market of the vault pays it all (pct: the most comes after NAVI's fee): the most it pays this wallet right now
export function shortRefusal(name: string, sym: string, dec: number, most: bigint, pct: string | null) {
  const m = amt(most, dec);
  return most > 0n && m !== '0'
    ? `${name} can pay out at most ${m} ${sym} to you right now${pct ? `, after NAVI's ${pct}% fee` : ''}. Withdraw ${m} ${sym} or less, or try again later.`
    : `${name} can't pay out right now — NAVI has the money lent out. Try again later.`;
}
// A refusal of this kind as an error the builder's answer types (guard.ts TYPED): vault_short = the market key, op = 'withdraw'. A test
// checks it against the chain (tests/paused_truth.py: the vault's idle coins + default market below what was asked), never the words.
export const shortError = (msg: string, key: string): Error => Object.assign(new Error(msg), { vault_short: key, op: 'withdraw' });

// ── the calls ──
// navi_vault::withdraw for each plan — first every default-market part (from_default_market true: the idle coins, then the default
// market), then every part from market m (from_default_market false; it too takes any idle coin left first), then the sweeps (from the
// default market, at most their amount, no cap on the shares: the contract stops at the receipt's whole worth). A part's shares-burned
// cap is its planned burn, so a penalty raised before the user signs fails the withdrawal instead of taking more. In that order no
// part of the default market planned for one call is taken by another. Objects: the market's Storage and incentives as the vault names
// them (navi_vault::check_market_info refuses others), its pool (the market's key) and NAVI's price oracle. The coins merged into one,
// returned unused.
export type MarketObjs = { key: string; storage: string; incV2: string; incV3: string; oracle: string };
export function marketWithdraw(tx: any, v: any, plans: Plan[], sweeps: Sweep[], m: MarketObjs | null, d: MarketObjs | null) {
  const T = v.assets.baseCoin.coinType, target = `${v.navi.package}::navi_vault::withdraw`;
  if ((!d && (sweeps.length || plans.some((p) => p.dflt))) || (!m && plans.some((p) => !p.dflt))) throw new Error('a NAVI vault withdrawal without its market');
  const call = (id: string, o: MarketObjs, amount: bigint, burn: bigint, dflt: boolean) => tx.moveCall({ target, typeArguments: [T], arguments: [
    tx.object(v.id), tx.object(id), tx.object('0x6'), tx.object(o.oracle), tx.object(o.storage), tx.object(o.key),
    tx.pure.u64(amount), tx.pure.u64(burn), tx.pure.bool(dflt), tx.object(o.incV2), tx.object(o.incV3), tx.object('0x5')] })[0];
  const coins: any[] = [];
  for (const p of plans) if (p.dflt) coins.push(call(p.id, d!, p.amount, p.burn, true));
  for (const p of plans) if (!p.dflt) coins.push(call(p.id, m!, p.amount, p.burn, false));
  for (const w of sweeps) coins.push(call(w.id, d!, w.amount, 0n, true));
  if (!coins.length) throw new Error('a NAVI vault withdrawal with nothing to withdraw');
  if (coins.length > 1) tx.mergeCoins(coins[0], coins.slice(1));
  return coins[0];
}
