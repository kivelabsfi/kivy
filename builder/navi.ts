/*
 * navi.ts — the NAVI adapter: every call into NAVI's lending and vault SDKs (vaults, positions, rewards).
 * In detail: the vault list, the wallet's lending and vault positions, reward reads, then the adapter jobs lending.ts calls for
 * NAVI lending (navi*) and NAVI vaults (vault*, suiVault*) — the same jobs as suilend.ts (table in lending.ts's header).
 * A NAVI SDK upgrade (@naviprotocol/lending, @naviprotocol/vault) should touch this file only.
 * Called by: lending.ts, builder.ts (clears a wallet's cached positions, keeps the vault list warm, restarts when NAVI's own
 * stores are full). Imports: core.ts, warm.ts.
 * State: the 60 s vault list (_vaults, reloaded ahead of expiry — warm.ts), NAVI's config (60 s, _cfg — warm.ts), NAVI's pause switches (PZ), the 15 s
 * per-wallet position caches (_naviPos, _vaultPos; at most 5,000 wallets each, expired entries dropped), and the count of wallets
 * handed to NAVI's libraries (libWallets).
 * A NAVI withdrawal's price refresh is built here (naviRefresh, fix package 6, 2026-11-17), never with Pyth's own update step:
 * Pyth and Wormhole stay off Kivy's allowlist (the owner's D1); a coin NAVI's oracle then can't price is named and the build refused.
 */
import { Transaction, coinWithBalance } from '@mysten/sui/transactions';
import { deriveDynamicFieldID, normalizeSuiAddress } from '@mysten/sui/utils';
import * as navi from '@naviprotocol/lending';
import * as vault from '@naviprotocol/vault';
import { grpc } from './chain.ts';
import { normType } from './txfacts.ts';
import { allowedPkgs, byKey, type Coin, coinMeta, HALT, KIVY_COINS, lendFee, type LendStep, type Market, MARKETS, type Reward, settle, SUI_T, SUI_VAULT_MARKETS, takeLendFee, USDC, VARIANT_OF, webIcon } from './core.ts';
import { type Warm, WARM, warmAhead, warmGet } from './warm.ts';

// ══════════════════════════════════════════════════════════════════════════════════════════════════════════════
// [S7] NAVI
// the NAVI lending + vault SDKs: vault list (60 s), positions (15 s, capped), rewards; then the adapter lending.ts calls
// ══════════════════════════════════════════════════════════════════════════════════════════════════════════════
// ── NAVI vaults ──
// disableCache: the library keeps its own 60 s copy, which made a reload hand back the old list (one fixed key: no growth)
const _vaults = new Map<string, Warm<any[]>>();
const loadVaults = () => within(vault.getVaults({ disableCache: true } as any) as Promise<any[]>, "NAVI's vault list");   // a stuck call ends (15 s)
export function vaults() { return warmGet(_vaults, 'all', loadVaults); }
// the keep-warm tick (builder.ts): reload the list in the background shortly before it expires
export function vaultsAhead() { warmAhead(_vaults, 'all', loadVaults); }

// a NAVI vault market's vault object (from NAVI's vault SDK list, refreshed every 60 s)
export async function vaultOf(m: Market) {
  const v = (await vaults()).find((x: any) => x.name === m.vaultName);
  if (!v) throw new Error(m.name + ' is not listed by NAVI right now');
  return v;
}

// ── positions (USDC) ──
// NAVI's lending library caches results FOREVER unless told otherwise, and this service runs non-stop — so a new
// deposit never showed up (the owner's WBTC on NAVI, 2026-10-20). Positions are read fresh and kept 15 s at most.
export const _naviPos = new Map<string, { at: number; v: Promise<any[]> }>();
export const _vaultPos = new Map<string, { at: number; v: Promise<any[]> }>();
const POS_MAX = 5_000, POS_TTL = 15_000;          // wallets kept per cache (zero-day review 2026-11-13: they grew without a bound)
export function capSet<V extends { at: number }>(m: Map<string, V>, k: string, v: V, now = Date.now()) {
  m.delete(k);                                      // re-inserted at the end: a Map keeps insertion order, so the first key is the oldest
  for (const [x, e] of m) { if (now - e.at < POS_TTL) break; m.delete(x); }   // expired ones go too (fix package 4): oldest first, stop at the first fresh
  while (m.size >= POS_MAX) m.delete(m.keys().next().value as string);
  m.set(k, v);
}
// NAVI's own libraries store one result per wallet for good: their cache writes on every call and disableCache only skips
// the read (@naviprotocol/lending getLendingPositions, also behind updateOraclePriceBeforeUserOperationPTB; @naviprotocol/vault
// getPositions; a reviewer builder scan S1). Nothing outside the library can empty those stores, so the builder counts the wallets
// it hands them; past LIB.wallets (20,000), or a day after the first, builder.ts restarts itself cleanly when no request is running
// (systemd's socket holds new requests meanwhile). Fix package 4, 2026-11-15.
export const LIB = { wallets: 20_000, ageMs: 24 * 3600_000, started: Date.now() };
const libWallets = new Set<string>();
export function libNote(addr: string) {
  if (libWallets.size >= LIB.wallets) return;
  if (!libWallets.size) LIB.started = Date.now();   // the stores' age runs from the first wallet in them
  libWallets.add(String(addr).toLowerCase());
}
export const libraryFull = (now = Date.now()) => libWallets.size >= LIB.wallets || (libWallets.size > 0 && now - LIB.started >= LIB.ageMs);
export const libraryCount = () => libWallets.size;
export function naviPositions(addr: string) {
  const h = _naviPos.get(addr);
  if (h && Date.now() - h.at < POS_TTL) return h.v;
  libNote(addr);
  const v = navi.getLendingPositions(addr, { disableCache: true, client: grpc } as any) as any as Promise<any[]>;
  capSet(_naviPos, addr, { at: Date.now(), v }); v.catch(() => _naviPos.delete(addr));
  return v;
}
export function vaultPositions(addr: string) {
  const h = _vaultPos.get(addr);
  if (h && Date.now() - h.at < POS_TTL) return h.v;
  libNote(addr);
  const v = vault.getPositions(addr, { disableCache: true } as any) as any as Promise<any[]>;
  capSet(_vaultPos, addr, { at: Date.now(), v }); v.catch(() => _vaultPos.delete(addr));
  return v;
}

export async function naviRewards(addr: string): Promise<Reward[]> {
  libNote(addr);
  const rw: any[] = ((await navi.getUserAvailableLendingRewards(addr, { disableCache: true, client: grpc } as any)) as any[]).filter((r) => Number(r.userClaimableReward) > 0);
  return Promise.all(rw.map(async (r) => {
    const t = navi.normalizeCoinType(r.rewardCoinType); const m = await coinMeta(t);
    return { market: 'navi', coinType: t, symbol: m.symbol, amount: Number(r.userClaimableReward), usd: 0, raw: r };
  }));
}
export async function vaultRewards(m: Market, addr: string): Promise<Reward[]> {
  const v: any = await vaultOf(m);
  const rw: any[] = ((await vault.getVaultRewards(v, addr, { client: grpc } as any)) as any[]).filter((r) => BigInt(r.claimable ?? 0) > 0n);
  return Promise.all(rw.map(async (r) => {
    const t = navi.normalizeCoinType(r.rewardCoinType); const md = await coinMeta(t);
    return { market: m.key, coinType: t, symbol: md.symbol, amount: Number(BigInt(r.claimable)) / 10 ** md.decimals, usd: 0, raw: r };
  }));
}

// ── the adapter: what lending.ts asks of NAVI lending (navi*) and NAVI vaults (vault*, suiVault*) — the same jobs as suilend.ts ──
// NAVI lending's USDC yearly % (supply + incentives) — rate() in lending.ts
export async function naviRate() {
  const p: any = await navi.getPool(USDC, { cacheTime: 60_000 } as any);
  const i = p.supplyIncentiveApyInfo || {};
  return Number(i.apy ?? 0) || Number(i.vaultApr ?? 0);
}

// a NAVI vault's yearly % as NAVI's app shows it — rate() in lending.ts
export async function vaultRate(m: Market) {
  const v: any = await vaultOf(m);
  return Number(v.apy?.instant ?? v.apy?.target ?? 0) * 100;   // the rate NAVI's app shows
}

// how much of coin T these NAVI positions supply (E-mode deposits included)
export function supplied(ps: any[], T: string) {
  let usdc = 0;
  for (const p of ps ?? []) {
    const s = p['navi-lending-supply'] ?? p['navi-lending-emode-supply'];   // E-mode deposits count too
    if (s && navi.normalizeCoinType(s.token?.coinType ?? s.pool?.coinType ?? s.pool?.suiCoinType ?? '') === navi.normalizeCoinType(T)) usdc += Number(s.amount ?? 0);
  }
  return usdc;
}

// how much of coin T this wallet has lent on NAVI (E-mode deposits included) — position() in lending.ts
export async function naviPosition(addr: string, T = USDC) {
  return { usdc: supplied(await naviPositions(addr), T) };
}

// what this wallet holds in a NAVI vault (coin amount + shares) — position() in lending.ts
export async function vaultPosition(m: Market, addr: string) {
  const v: any = await vaultOf(m);
  const p: any = (await vaultPositions(addr)).find((x: any) => x.vaultId === v.id);
  return { usdc: Number(p?.tokenBalance ?? 0), shares: p?.shares ?? '0' };
}

// ── NAVI's config, the build's one positions read, and the price refresh before a withdrawal (fix package 6, 2026-11-17) ──
// NAVI's own API answers in well under a second; past NAVI_WAIT a build says so instead of waiting on (the library's reads
// have no deadline of their own: BLD-W1)
export const NAVI = { wait: 15_000 };
export function within<T>(p: Promise<T>, what: string, ms = NAVI.wait): Promise<T> {
  let t: ReturnType<typeof setTimeout> | undefined;
  const late = new Promise<T>((_, no) => { t = setTimeout(() => no(new Error(`${what} did not answer in ${ms / 1000} s — try again in a minute.`)), ms); });
  return Promise.race([p, late]).finally(() => clearTimeout(t));
}

// NAVI's config (its oracle's objects and every coin's price feed): one read a minute at most, with a deadline. It is not a
// wallet's positions: disableCache, passed into the library's price helper, reached its config reader too, so every NAVI
// withdrawal build fetched the config 5 to 28 times (BLD-W1/S1). This fills the same library cache entry its deposit and
// withdraw helpers read (no options: one key), so they reuse it.
const _cfg = new Map<string, Warm<any>>();
const loadConfig = () => within((navi as any).getConfig({ cacheTime: WARM.ttl }) as Promise<any>, "NAVI's config");
export const naviConfig = () => warmGet(_cfg, 'main', loadConfig);

// ── NAVI's own pause switches (2026-11-25; one operation at a time since NAVI v27, 2026-11-26) ──
// On 2026-11-24 NAVI paused one of the five markets inside NAVI Prime: the vault's contract syncs EVERY market before a deposit or a
// withdrawal, so all of it stopped, while NAVI's list still says "open" with its rate. Read from the chain: market key -> the operations
// NAVI paused there. NAVI's main market by its own Storage; a vault by itself or by any market it holds. A market that can't be read
// keeps a pause an earlier reading found there (fold below); never read = unknown, never "paused": the build's own test run decides.
// GET /paused — callers: server.py (kivy/paused.py), tools/watchdog.py.
// Since v27 (2026-11-26) NAVI can also pause deposits, withdrawals or reward claims one at a time: a u64 of flags in a dynamic field
// on each Storage (storage::pause_flags; bit 1 supply, 2 withdraw, 7 claim_reward — constants.move), checked by
// storage::when_operation_not_paused (abort 1500) besides the old all-or-nothing Storage.paused. No field = nothing paused that way.
// The field's key type was first defined in v27, so its type name carries v27's id for good (type origin, read on chain 2026-11-26).
export type Op = 'deposit' | 'withdraw' | 'claim';
export const OPS: Op[] = ['deposit', 'withdraw', 'claim'];
const FLAG_BIT: Record<Op, bigint> = { deposit: 1n, withdraw: 2n, claim: 7n };
const FLAGS_KEY = '0xb3e30ea20b048e468ec403bce5ae63769d7b3b3ff81dbed8e4a813167bbc0089::storage::PAUSE_FLAGS_KEY';
export const flagsId = (storage: string) => deriveDynamicFieldID(storage, FLAGS_KEY, new Uint8Array([0]));   // PAUSE_FLAGS_KEY { dummy_field: false }
// The objects behind NAVI's main market and the four vaults Kivy uses: permanent ids (read on chain 2026-11-26, the same as
// tests/paused_truth.py's), used only when NAVI's config or vault list can't be read, so an API hiccup never leaves a market unread.
// NAVI's own answer wins whenever it comes (review 2026-11-26).
export const NAVI_STORAGE = '0xbb4e2f4b6205c2e2a2db47aeb4f830796ec7c005f88537ee775986639bc442fe';
export const VAULT_IDS: Record<string, string> = {
  'navi-prime': '0x908c978d1a007aec4bcdc8233a0273de27ab059b9e6611bdad083457abb7f062', 'navi-highyield': '0x54359eb5d0e4364bd26989899fdb472f5594d1885e1f0d816ef4a066cab2ae4c',
  'navi-sui-prime': '0x01236ff6c66c0c668950f9702629b42f372bf478793d055d2a7eca15e0b0d1e7', 'navi-sui-yield': '0x864527a8ed2435aed828b46c6d9d0244506b418761cca25b7dd47a83c7797a29' };
// the flags field's u64 (JSON gives it as text), or null when it is not a number
const flagBits = (f: any): bigint | null => { const v = f?.value; return typeof v === 'number' || (typeof v === 'string' && /^\d{1,20}$/.test(v)) ? BigInt(v) : null; };
// id -> the object's JSON; null = not on chain (a flags field NAVI never set); UNREAD = the provider answered with another error for
// it; an id left out was not in the answer
export const UNREAD = Symbol('unread');
async function jsonOf(ids: string[]): Promise<Map<string, any>> {
  const out = new Map<string, any>();
  for (let i = 0; i < ids.length; i += 40) {
    const part = ids.slice(i, i + 40);
    const r: any = await (grpc as any).core.getObjects({ objectIds: part, include: { json: true } });
    (r.objects ?? []).forEach((o: any, j: number) => {
      if (o instanceof Error) out.set(normalizeSuiAddress((o as any).objectId ?? part[j]), ['notFound', 'deleted'].includes((o as any).reason) ? null : UNREAD);
      else if (o?.objectId && o.json) out.set(normalizeSuiAddress(o.objectId), o.json);
    });
  }
  return out;
}
// A flags field the provider answered with an error other than "not found": its Storage's own field list decides (a provider may word
// a missing object its own way, and only Mysten's public node was tried — review 2026-11-26). The flags; 0n = not listed (NAVI never
// set them); null = the list can't be read, or is too long to be sure. (a test hands in its own lister)
export async function listedFlags(storage: string, list = (o: any) => (grpc as any).listDynamicFields(o)): Promise<bigint | null> {
  let cursor: string | null = null;
  for (let page = 0; page < 10; page++) {
    const r: any = await list({ parentId: storage, cursor, limit: 50, include: { value: true } });
    const f = (r?.dynamicFields ?? []).find((x: any) => normType(String(x?.name?.type ?? '')) === normType(FLAGS_KEY));
    if (f) { const b = f.value?.bcs; return b instanceof Uint8Array && b.length === 8 ? new DataView(b.buffer, b.byteOffset, 8).getBigUint64(0, true) : null; }
    if (!r?.hasNextPage || !r.cursor) return 0n;
    cursor = r.cursor;
  }
  return null;
}
// market key -> the operations paused there, in OPS order ([] = every switch was read and is off). A vault's own switch stops all three;
// a held market's whole-market switch stops its deposits and withdrawals (the vault syncs every market it holds; its reward claims
// touch none of them — navi_vault::claim_reward reads only the vault's own switch); a held market's one-operation flags stop the
// vault's deposits or withdrawals too (Kivy can't tell which held market a vault deposit goes to: refusals only).
// (a test hands in its own readers)
export async function loadPaused(readVaults: () => Promise<any[]> = vaults, readConfig: () => Promise<any> = naviConfig, read = jsonOf, lister = listedFlags): Promise<Record<string, Op[]>> {
  const all = [...MARKETS, ...SUI_VAULT_MARKETS].filter((m) => m.protocol === 'navi');
  const [vs, cfg] = await Promise.all([readVaults().catch(() => [] as any[]), readConfig().catch(() => null)]);
  const vaultId = new Map<string, string>(), stores = new Map<string, string[]>();
  for (const m of all) if (m.kind === 'vault') { const id = vs.find((x: any) => x.name === m.vaultName)?.id ?? VAULT_IDS[m.key]; if (id) vaultId.set(m.key, normalizeSuiAddress(id)); }
  const vo = vaultId.size ? await read([...vaultId.values()]) : new Map<string, any>();
  stores.set('navi', [normalizeSuiAddress(cfg?.storage || NAVI_STORAGE)]);
  for (const [k, id] of vaultId) {
    const list = vo.get(id)?.markets?.contents;
    if (Array.isArray(list)) stores.set(k, list.map((x: any) => String(x?.value?.storage_address ?? '')).filter(Boolean).map((x: string) => normalizeSuiAddress(x)));
  }
  const ids = [...new Set([...stores.values()].flat())];
  const so = ids.length ? await read([...ids, ...ids.map(flagsId)]) : new Map<string, any>();   // each market and its flags: one read
  const odd = new Map(await Promise.all(ids.filter((s) => so.get(flagsId(s)) === UNREAD).map(async (s) => [s, await lister(s).catch(() => null)] as const)));
  const out: Record<string, Op[]> = {};
  for (const [k, list] of stores) {
    const vault = vaultId.has(k), ops = new Set<Op>();
    const own = vault ? vo.get(vaultId.get(k)!)?.paused : false;
    let known = list.length > 0 && own === false;
    if (own === true) OPS.forEach((o) => ops.add(o));
    for (const s of list) {
      const whole = so.get(s)?.paused;
      if (whole === true) OPS.forEach((o) => { if (!vault || o !== 'claim') ops.add(o); });
      else if (whole !== false) known = false;
      const f = so.has(flagsId(s)) ? so.get(flagsId(s)) : undefined;
      const bits = f === UNREAD ? odd.get(s) ?? null : f === null ? 0n : f === undefined ? null : flagBits(f);
      if (bits == null) { known = false; continue; }
      for (const o of OPS) if ((bits >> FLAG_BIT[o]) & 1n && (!vault || o !== 'claim')) ops.add(o);
    }
    if (ops.size) out[k] = OPS.filter((o) => ops.has(o));
    else if (known) out[k] = [];                                                       // every switch was read and is off
  }
  return out;
}
// The last reading: used at once by builds and renewed in the background once over 60 s old (keep-warm tick while Kivy is in use). One
// load at a time, 5 s at most; with no reading under 90 s old a build waits 1 s once, then 30 s of builds go on without a new one — a
// stuck NAVI list must never add a wait to every build (review 2026-11-25). seen: market -> when the load that last read it began;
// kept: the markets whose pause comes from an earlier load (the last one could not read them); met: pauses a build's test run met
// that no load begun since has read (pausedMet).
export const PZ = { at: 0, tried: 0, v: {} as Record<string, Op[]>, seen: {} as Record<string, number>, kept: [] as string[],
  met: {} as Record<string, { ops: Op[]; at: number }>, busy: null as Promise<void> | null,
  fresh: 60_000, use: 90_000, wait: 1_000, retry: 30_000, load: () => loadPaused() };
// A load's answer folded into the reading: a market it read takes the new value; one it could not read keeps a pause an earlier load
// found there — a failed read is not a reopening (review 2026-11-26: one failed read of NAVI's config or vault list let a deposit into
// a market whose withdrawals were paused go through, and the chain's own test run does not refuse that deposit). A load begun after
// a test run met a pause there decides that market (met dropped); one begun before it never does.
function fold(v: Record<string, Op[]>, t: number) {
  const out: Record<string, Op[]> = {};
  for (const [k, o] of Object.entries(PZ.v)) if (!(k in v) && Array.isArray(o) && o.length) out[k] = o;
  PZ.kept = Object.keys(out);
  for (const [k, o] of Object.entries(v)) { out[k] = o; PZ.seen[k] = t; if ((PZ.met[k]?.at ?? Infinity) <= t) delete PZ.met[k]; }
  PZ.v = out;
}
// a market's paused operations as the builder knows them: its reading, and what a build's test run met there since (in OPS order)
const known = (k: string): Op[] => { const o = new Set<Op>([...(Array.isArray(PZ.v[k]) ? PZ.v[k] : []), ...(PZ.met[k]?.ops ?? [])]); return OPS.filter((x) => o.has(x)); };
// A pause a build's own test run met that the reading did not show (core.ts halted, HALT.met; at = when the abort was met): it counts
// as read for those operations until a load begun after it reads that market. A withdrawal refused this way stops deposits there at
// once — no new money where it can't come out, as the refusal says — even while NAVI's switches can't be read (review 2026-11-26).
export function pausedMet(key: string, ops: string[], at: number) {
  const had = known(key), add = OPS.filter((o) => ops.includes(o) && !had.includes(o));
  if (!add.length) return;
  const o = new Set<Op>([...(PZ.met[key]?.ops ?? []), ...add]);
  PZ.met[key] = { ops: OPS.filter((x) => o.has(x)), at: Math.max(at, PZ.met[key]?.at ?? 0) };
}
function pausedLoad(): Promise<void> {
  if (!PZ.busy) {
    const t = PZ.tried = Date.now();
    PZ.busy = within(PZ.load(), "NAVI's pause switches", 5_000).then((v) => { fold(v, t); PZ.at = Date.now(); }).finally(() => { PZ.busy = null; });
    PZ.busy.catch(() => {});
  }
  return PZ.busy;
}
export async function pausedNow(): Promise<Record<string, Op[]>> { if (Date.now() - PZ.at > PZ.fresh) await pausedLoad(); return PZ.v; }
// GET /paused: { paused: {key: true = NAVI paused at least one operation there, false = nothing}, ops: {key: [the operations]}, kept:
// [keys whose pause an earlier reading found, or a test run met: not readable just now] } — the old 'paused' map kept as it was, so a
// reader from before 2026-11-26 (a rollback) still sees every pause; the watchdog counts a kept market as not read
export async function pausedReply() {
  const v = await pausedNow(), keys = [...new Set([...Object.keys(v), ...Object.keys(PZ.met)])], all = Object.fromEntries(keys.map((k) => [k, known(k)]));
  return { paused: Object.fromEntries(keys.map((k) => [k, all[k].length > 0])), ops: Object.fromEntries(keys.filter((k) => all[k].length).map((k) => [k, all[k]])),
           kept: [...new Set([...PZ.kept.filter((k) => k in v), ...Object.keys(PZ.met)])] };
}
export function pausedAhead() { if (Date.now() - PZ.at > PZ.fresh - 15_000) pausedLoad().catch(() => {}); }
// NAVI's switches read again at once after a pause abort the last reading did not show (core.ts halted, review 2026-11-26): v27's
// when_operation_not_paused aborts for the operation's own flag AND for the market's whole switch, and a vault's other held markets
// may stop more, so the abort alone names one stopped operation. The market's operations from a load begun after the abort, within
// `ms`; null when there is none (a load already on its way may have read the chain before the abort: it is waited out, not used).
export async function pausedAgain(key: string, ms = 2_000): Promise<Op[] | null> {
  const t0 = Date.now(), left = () => Math.max(1, ms - (Date.now() - t0));
  try {
    if (PZ.busy) await within(PZ.busy, "NAVI's pause switches", left()).catch(() => {});
    if ((PZ.seen[key] ?? 0) < t0) await within(pausedLoad(), "NAVI's pause switches", left());
  } catch { return null; }
  return (PZ.seen[key] ?? 0) >= t0 && Array.isArray(PZ.v[key]) ? PZ.v[key] : null;
}
// What stops one operation: a deposit also stops while withdrawals are paused — Kivy puts no new money where it can't come out
// (2026-11-26)
export const BLOCKS: Record<Op, Op[]> = { deposit: ['deposit', 'withdraw'], withdraw: ['withdraw'], claim: ['claim'] };
// A typed failure (as guard.ts's): the market, every operation NAVI paused there, and the one refused — no sentence: the server
// writes every paused sentence (kivy/paused.py, words it at its door); this message is only the log line's. builder.ts hands the
// three fields on in its answer (guard.ts refusal()).
export const pausedError = (m: Market, ops: Op[], op: Op): Error =>
  Object.assign(new Error(`${m.key}: ${ops.join(', ')} paused by NAVI (refused: ${op})`), { paused: m.key, ops, op });
// refuse a build into or out of a paused market (op: what this step does there) with that reason
export async function notPaused(m: Market, op: Op) {
  const now = Date.now();
  if (now - PZ.at > PZ.use && now - PZ.tried > PZ.retry) await within(pausedLoad(), "NAVI's pause switches", PZ.wait).catch(() => {});
  else if (now - PZ.at > PZ.fresh && now - PZ.tried > PZ.retry) pausedLoad().catch(() => {});
  // a pause once read counts until a reading reads that market again, however old the reading (a failed read is not a reopening —
  // review 2026-11-26), and so does one a test run met (pausedMet); an old "open" counts as unknown, as before: the test run decides
  const ops = known(m.key);
  if (BLOCKS[op].some((o) => ops.includes(o))) throw pausedError(m, ops, op);
}

// The NAVI market a failed step acts on, and what it does there: a pause abort's typed failure (core.ts HALT, 2026-11-26). The step's
// own call says it — a vault call names its vault object (its deposit, withdrawal, claim, or the market sync before them); any other
// NAVI call works on NAVI's main market, the only NAVI lending market Kivy uses. null when the step names neither.
const objId = (inp: any): string | null => {
  const o = inp?.Object ?? inp, id = o?.SharedObject?.objectId ?? o?.ImmOrOwnedObject?.objectId ?? inp?.UnresolvedObject?.objectId;
  try { return id ? normalizeSuiAddress(id) : null; } catch { return null; }
};
// (a test hands in its own readers)
export async function naviMarketOf(tx: Transaction, i: number, readVaults: () => Promise<any[]> = vaults, readConfig: () => Promise<any> = naviConfig): Promise<{ key: string; op: string | null; vault: boolean } | null> {
  const d: any = tx.getData(), c = d?.commands?.[i]?.MoveCall;
  if (!c) return null;
  const fn = String(c.function ?? ''), op = /deposit/i.test(fn) ? 'deposit' : /withdraw/i.test(fn) ? 'withdraw' : /claim/i.test(fn) ? 'claim' : null;
  const ids = new Set((c.arguments ?? []).map((a: any) => (a?.Input != null ? objId(d.inputs?.[a.Input]) : null)).filter(Boolean));
  if (c.module === 'navi_vault') {                    // (NAVI's API down: the permanent ids, as loadPaused)
    const vs: any[] = await readVaults().catch(() => []);
    const m = [...MARKETS, ...SUI_VAULT_MARKETS].find((x) => x.kind === 'vault' && ids.has(normalizeSuiAddress(vs.find((v: any) => v.name === x.vaultName)?.id ?? VAULT_IDS[x.key] ?? '0x0')));
    return m ? { key: m.key, op, vault: true } : null;
  }
  const st = (await readConfig().catch(() => null))?.storage || NAVI_STORAGE;
  return ids.has(normalizeSuiAddress(st)) ? { key: 'navi', op, vault: false } : null;
}
HALT.marketOf = (tx, i) => naviMarketOf(tx, i);
HALT.again = (key) => pausedAgain(key);
HALT.met = (key, ops, at) => pausedMet(key, ops, at);

// a wallet's positions in one NAVI market, read fresh for a build — the ONE positions read of a withdrawal: its amount and its
// price refresh both come from it (the library's helper read them a second time, BLD-A5). disableCache: the library keeps a
// wallet's positions for good otherwise (2026-11-16, abort 1502 after a new deposit). One market: the withdrawal takes from it.
export async function buildPositions(addr: string, market: string): Promise<any[]> {
  libNote(addr);
  return ((await within(navi.getLendingPositions(addr, { disableCache: true, client: grpc, markets: [market] } as any) as any, "NAVI's positions read")) ?? []) as any[];
}

// a feed's coin name for a person: the position's own symbol, else the coin type's last part
const feedSym = (f: any, ps: any[] = []) => {
  for (const p of ps) { const s = p?.[p?.type]; if (s?.pool?.oracleId === f.oracleId && s?.token?.symbol) return String(s.token.symbol); }
  return String(f.coinType ?? '').split('::').pop() || 'a coin';
};
const names = (xs: string[]) => xs.length < 2 ? xs.join('') : xs.slice(0, -1).join(', ') + ' and ' + xs[xs.length - 1];

// the feeds whose Pyth price on chain is over 30 s old — the library's own test (one chain read), the one that made it add
// Pyth's update step
export async function pythOld(feeds: any[]): Promise<any[]> {
  const fs = feeds.filter((f) => f.pythPriceFeedId && f.pythPriceInfoObject);
  if (!fs.length) return [];
  const ids: string[] = await within((navi as any).getPythStalePriceFeedIdV2(fs.map((f) => ({ priceFeedId: f.pythPriceFeedId, priceInfoObject: f.pythPriceInfoObject, expiration: 30 })),
                                                                           { client: grpc }), "NAVI's price feeds read");
  return fs.filter((f) => ids.includes(f.pythPriceFeedId));
}

// which of these coins NAVI's oracle still can't price after a refresh WITHOUT Pyth's step: one simulated transaction, nothing
// signed — the refresh, then the getter NAVI's withdrawal itself reads (calculator::calculate_value -> oracle::get_token_price;
// "not valid" = abort 1502). A coin with a second source (Supra) is priced; one with neither is returned.
export async function unpriced(o: any, feeds: any[], addr: string): Promise<any[]> {
  const tx = new Transaction(); tx.setSender(addr);
  await within((navi as any).updateOraclePricesPTB(tx, feeds, { client: grpc, updatePythPriceFeeds: false }), "NAVI's price refresh");
  const n0 = (tx.getData().commands as any[]).length;
  for (const f of feeds) tx.moveCall({ target: `${o.packageId}::oracle::get_token_price`, arguments: [tx.object('0x6'), tx.object(o.priceOracle), tx.pure.u8(f.oracleId)] });
  const r: any = await within((grpc as any).core.simulateTransaction({ transaction: tx, checksEnabled: false, include: { effects: true, commandResults: true } }), "NAVI's price check");
  const t = r?.Transaction ?? r?.FailedTransaction ?? r;
  if (t?.effects?.status?.success === false || !Array.isArray(r?.commandResults))
    throw new Error("NAVI's prices could not be checked right now, so this withdrawal can't be prepared — try again in a minute.");
  return feeds.filter((_f, i) => {
    const b = r.commandResults[n0 + i]?.returnValues?.[0]?.bcs;
    return (typeof b === 'string' ? Buffer.from(b, 'base64')[0] : b?.[0]) !== 1;
  });
}

// the plain refusal (the owner's D1): which coin, why, and where the user can still withdraw
export function naviBlocked(blocked: string[], sym: string) {
  const others = [...new Set(blocked.filter((x) => x.toUpperCase() !== sym.toUpperCase()))];
  return others.length
    ? `Your NAVI account also holds ${names(others)}, whose price NAVI can't refresh right now without a price feed Kivy doesn't use, so NAVI withdrawals through Kivy are blocked for now — withdraw in NAVI's app.`
    : `NAVI can't refresh the price of ${sym} right now without a price feed Kivy doesn't use, so this withdrawal would fail — try again in a few minutes, or withdraw in NAVI's app.`;
}

// The price refresh before a NAVI lending withdrawal. NAVI's withdrawal values EVERY coin the wallet has on that market, so each
// one's price is refreshed in the same transaction. Built here, no longer by the library's updateOraclePriceBeforeUserOperationPTB,
// which read the positions a second time and fetched the config up to 28 times (BLD-W1/S1), returned the transaction with NO
// refresh when anything failed (BLD-A5: a raw abort for the user), and — for a coin whose Pyth price on chain was over 30 s old —
// added Pyth's and Wormhole's own programs, which Kivy never lists, so Kivy refused its own exit (BLD-A2; the owner's D1: Pyth +
// Wormhole stay off for good). Here the refresh never has the Pyth step: NAVI's oracle then uses its second source (Supra) when
// that one is fresh — NAVX and BUCK at times (priced at 09:58 UTC on 2026-11-17, not at 10:15) — and a coin it can't price that
// way (NS, BLUE, HAEDAL, IKA have no Supra at all; probe/navi_nopyth.mts) is found before building, by NAVI's own oracle in one
// simulated refresh, and named in a plain refusal.
export async function naviRefresh(tx: Transaction, ps: any[], pool: any, C: Coin, addr: string) {
  const o = (await naviConfig())?.oracle;
  const feeds: any[] = navi.filterPriceFeeds(o?.feeds ?? [], { lendingPositions: ps, pools: [pool] } as any);
  if (!o?.packageId || !o?.priceOracle || !feeds.some((f) => f.oracleId === pool.oracleId))
    throw new Error(`NAVI's price list does not name ${C.sym} right now, so this withdrawal can't be prepared — try again in a minute.`);
  const old = await pythOld(feeds);
  if (old.length) {
    const blocked = await unpriced(o, old, addr);
    if (blocked.length) throw new Error(naviBlocked(blocked.map((f) => f.oracleId === pool.oracleId ? C.sym : feedSym(f, ps)), C.sym));
  }
  const n0 = (tx.getData().commands as any[]).length;
  await within((navi as any).updateOraclePricesPTB(tx, feeds, { client: grpc, updatePythPriceFeeds: false }), "NAVI's price refresh");
  // one oracle_pro refresh per coin and nothing else (never a withdrawal without its refresh — BLD-A5)
  const added = (tx.getData().commands as any[]).slice(n0);
  const pkg = normalizeSuiAddress(o.packageId);
  if (added.length !== feeds.length || !added.every((c) => c.MoveCall && normalizeSuiAddress(c.MoveCall.package) === pkg && c.MoveCall.module === 'oracle_pro'))
    throw new Error("NAVI's price refresh could not be prepared, so this withdrawal can't be — try again in a minute.");
}

// Pyth's or Wormhole's update steps (programs Kivy never lists) among the commands from n0 on — NAVI's vault library adds them
// on its own when the vault coin's Pyth price is over 30 s old
export function pythSteps(tx: Transaction, n0 = 0) {
  const allow = allowedPkgs();
  return (tx.getData().commands as any[]).slice(n0).some((c) => c.MoveCall && !allow.has(normalizeSuiAddress(c.MoveCall.package))
    && ['pyth', 'vaa', 'hot_potato_vector'].includes(String(c.MoveCall.module)));
}
const vaultBlocked = (sym: string) => `NAVI's price for ${sym} isn't fresh on chain right now, and NAVI's vault can only refresh it through a price feed Kivy doesn't use — try again in a minute, or withdraw in NAVI's app.`;

// put a coin already in the transaction into NAVI lending (base = the amount; none = the whole coin) — depositCoin()
export async function naviDeposit(tx: Transaction, C: Coin, coin: any, base?: bigint) {
  await notPaused(byKey('navi'), 'deposit');
  await navi.depositCoinPTB(tx, C.type, coin, base != null ? { amount: Number(base) } : {});   // no amount: the whole coin
}

// put a coin already in the transaction into a NAVI vault (it must be the vault's coin) — depositCoin() in lending.ts
export async function vaultDeposit(tx: Transaction, m: Market, C: Coin, coin: any, addr: string) {
  await notPaused(m, 'deposit');
  const v: any = await vaultOf(m);
  const vt = v.assets?.baseCoin?.coinType;
  if (!vt || normType(vt) !== normType(C.type)) throw new Error(`${m.name} takes ${v.assets?.baseCoin?.symbol ?? 'another coin'}, not ${C.sym}`);
  const value = tx.moveCall({ target: '0x2::coin::value', typeArguments: [C.type], arguments: [coin] });
  await vault.depositPTB(tx, v, addr, value as any, { coin, client: grpc } as any);
}

// build()'s NAVI lending step (lending.ts): a deposit, or a withdrawal after NAVI's oracle update; returns the amount
export async function naviLend(L: LendStep): Promise<number> {
  const { addr, C, tx, tb, give, all, action } = L;
  let amount = L.amount;
  await notPaused(L.m, action === 'deposit' ? 'deposit' : 'withdraw');
  if (action === 'deposit') {
    const coin = tx.add(coinWithBalance({ type: C.type, balance: tb(amount) }));
    const fee = takeLendFee(tx, coin, tb(amount));
    await naviDeposit(tx, C, coin, fee ? undefined : tb(amount));      // with a fee, NAVI reads the coin's value
  } else {
    const pool: any = await within(navi.getPool(C.type, { cacheTime: 60_000 } as any) as any, "NAVI's pool list");
    // positions read fresh (disableCache): the library read them once and reused that copy until a restart, so after a deposit of
    // a NEW coin no withdrawal refreshed its price and NAVI refused every withdrawal (abort 1502 in calculator::calculate_value —
    // live test 2026-11-16: WAL lent, then a USDC withdrawal refused on live and staging, built at once by a fresh process)
    const ps = await buildPositions(addr, String(pool?.market ?? 'main'));
    const have = supplied(ps, C.type);
    if (have <= 0) throw new Error(`No ${C.sym} lent on NAVI`);
    if (all) amount = have;
    await naviRefresh(tx, ps, pool, C, addr);         // every coin's price, never Pyth's step (D1); refused here when NAVI can't price one
    const coin: any = await navi.withdrawCoinPTB(tx, C.type, Number(tb(amount)));
    give(coin);
  }
  return amount;
}

// build()'s NAVI vault step (lending.ts): a deposit (through depositCoin's path when a lend fee is on), or a withdrawal
// (kept in the transaction when keep is given); returns the amount
export async function vaultLend(L: LendStep): Promise<number> {
  const { addr, m, C, tx, tb, all, action, keep } = L;
  let amount = L.amount;
  await notPaused(m, action === 'deposit' ? 'deposit' : 'withdraw');
  const v: any = await vaultOf(m);
  if (normType(v.assets?.baseCoin?.coinType ?? '') !== normType(C.type)) throw new Error(`${m.name} takes ${v.assets?.baseCoin?.symbol ?? 'another coin'}, not ${C.sym}`);
  if (action === 'deposit' && lendFee()) {
    const coin = tx.add(coinWithBalance({ type: C.type, balance: tb(amount) }));
    takeLendFee(tx, coin, tb(amount));
    await vaultDeposit(tx, m, C, coin, addr);
  } else if (action === 'deposit') {
    await vault.depositPTB(tx, v, addr, String(amount), { useGasCoin: C.type === SUI_T, client: grpc } as any);
  } else {
    const pos = await vaultPosition(m, addr);
    if (pos.usdc <= 0) throw new Error(`No ${C.sym} in ${m.name}`);
    if (all) amount = pos.usdc;
    // NAVI's vault library refreshes the vault coin's price itself, WITH Pyth's step when its Pyth price on chain is over 30 s old
    // (no way to turn it off): said plainly before building, and caught after it if the price aged in between (the owner's D1)
    const feeds = ((await naviConfig())?.oracle?.feeds ?? []).filter((f: any) => normType(String(f.coinType ?? '')) === normType(C.type));
    if ((await pythOld(feeds)).length) throw new Error(vaultBlocked(C.sym));
    const n0 = (tx.getData().commands as any[]).length;
    const w: any = await vault.withdrawPTB(tx, v, addr, all ? { kind: 'all' } as any : { kind: 'amount', amount: String(amount) } as any,
                                           (keep ? { disableAutoTransfer: true, client: grpc } : { client: grpc }) as any);
    if (pythSteps(tx, n0)) throw new Error(vaultBlocked(C.sym));
    if (keep) { if (!w?.coin) throw new Error(`${m.name} can't withdraw-and-swap in one go`); keep.push(w.coin); }
  }
  return amount;
}

// every coin NAVI lending lists, each passed to add() — knownCoins() in lending.ts
export async function naviKnownCoins(add: (sym: any, type: any, dec: any, icon?: any) => void) {
  const ps: any = await (navi as any).getPools({ cacheTime: 60_000 });
  for (const p of (Array.isArray(ps) ? ps : Object.values(ps)) as any[]) add(p.token?.symbol, p.suiCoinType ?? p.coinType, p.token?.decimals, p.token?.logoUri);
}

// every coin this wallet has lent on NAVI, pushed to out — positionsAll() in lending.ts
export async function naviPositionsAll(m: Market, addr: string, label: (t: string) => any, out: any[]) {
  for (const p of (await naviPositions(addr)) ?? []) {
    const s = p['navi-lending-supply'] ?? p['navi-lending-emode-supply'];   // E-mode deposits count too
    if (!s || !(Number(s.amount) > 0)) continue;     // a borrow (or empty) entry has no supply: skip it — this guard had slipped into the comment above (2026-11-14)
    const t = normType(s.token?.coinType ?? s.pool?.coinType ?? s.pool?.suiCoinType ?? '');
    const lb = label(t) ?? { asset: s.token?.symbol ?? t.split('::').pop(), token: s.token?.symbol ?? t.split('::').pop() };
    out.push({ market: m.key, type: t, ...lb, amount: Number(s.amount) });
  }
}

// what this wallet holds in a NAVI vault (USDC or SUI), pushed to out — positionsAll() in lending.ts
export async function vaultPositionsAll(m: Market, addr: string, out: any[]) {
  const p: any = await vaultPosition(m, addr);
  const isSui = SUI_VAULT_MARKETS.includes(m);
  if (p.usdc > 0) out.push({ market: m.key, type: normType(isSui ? SUI_T : USDC), asset: isSui ? 'SUI' : 'USDC', token: isSui ? 'SUI' : 'USDC', amount: p.usdc });
}

// claim this wallet's listed NAVI lending rewards to the wallet — buildClaim() in lending.ts. Refused while NAVI pauses claims there
// (v27: incentive_v3 checks the claim flag and the whole-market switch, abort 1500 — the claim used to fail on chain with a raw error)
export async function naviClaim(tx: Transaction, mine: Reward[], addr: string) {
  await notPaused(byKey('navi'), 'claim');
  await navi.claimLendingRewardsPTB(tx, mine.map((r) => r.raw), { customCoinReceive: { type: 'transfer', transfer: addr } } as any);
}

// claim this wallet's listed NAVI vault rewards (one vault's: buildClaim() in lending.ts) — refused while the vault's own switch is on
export async function vaultClaim(tx: Transaction, mine: Reward[], addr: string) {
  if (mine.length) await notPaused(byKey(mine[0].market), 'claim');
  await vault.claimRewardsPTB(tx, mine.map((r) => r.raw), addr, { client: grpc } as any);
}

// NAVI lending's rows for /rates-all: the coin versions and Kivy's coins, pushed to rows — ratesAll() in lending.ts
export async function naviRateRows(m: Market, assets: { sym: string; type: string }[], rows: any[]) {
  await settle(async () => {
    const ps: any = await (navi as any).getPools({ cacheTime: 60_000 });
    const seen = new Set<string>();
    for (const p of (Array.isArray(ps) ? ps : Object.values(ps)) as any[]) {
      const sym = p.token?.symbol ?? p.symbol; if (!VARIANT_OF[sym] || seen.has(sym)) continue; seen.add(sym);
      const i = p.supplyIncentiveApyInfo || {};
      rows.push({ market: m.key, name: m.name, protocol: 'navi', asset: VARIANT_OF[sym], token: sym, icon: p.token?.logoUri ?? null,
                  type: normType(p.suiCoinType ?? p.coinType), dec: Number(p.token?.decimals),
                  total_apr: Number(i.apy ?? 0) || Number(i.vaultApr ?? 0) });
    }
  });
  await Promise.all(assets.map((a) => settle(async () => {
    const p: any = await navi.getPool(a.type, { cacheTime: 60_000 } as any); if (!p) return;
    const i = p.supplyIncentiveApyInfo || {};
    rows.push({ market: m.key, name: m.name, protocol: 'navi', asset: a.sym, type: a.type, dec: Number(p.token?.decimals ?? KIVY_COINS[a.sym]?.decimals),
                total_apr: Number(i.apy ?? 0) || Number(i.vaultApr ?? 0) });
  })));
}

// NAVI's own SUI vaults' rows for /rates-all, pushed to rows — ratesAll() in lending.ts
export async function suiVaultRateRows(rows: any[]) {
  for (const v of (await vaults()) as any[]) {
    const sm = SUI_VAULT_MARKETS.find((x) => x.vaultName === v.name); if (!sm) continue;
    rows.push({ market: sm.key, name: v.name.replace('NAVI SUI', 'NAVI'), protocol: 'navi',
                asset: 'SUI', vault: true, type: SUI_T, dec: 9, total_apr: Number(v.apy?.instant ?? v.apy?.target ?? 0) * 100 });
  }
}

// what borrowers post as collateral on NAVI lending (live coins with LTV > 0), into out[m.key] — collateralAll()
export async function naviCollateral(m: Market, out: Record<string, any>, num: (x: any) => number) {
  const ps: any = await (navi as any).getPools({ cacheTime: 60_000 });
  out[m.key] = { coins: ((Array.isArray(ps) ? ps : Object.values(ps)) as any[]).filter((p) => !p.isDeprecated && num(p.ltv) / 1e27 > 0).map((p) => ({
    sym: p.token?.symbol ?? p.symbol, type: normType(p.suiCoinType ?? p.coinType), icon: webIcon(p.token?.logoUri),
    ltv: Math.round(num(p.ltv) / 1e25), liq: Math.round(num(p.liquidationFactor?.threshold) * 100), usd: Math.round(num(p.poolSupplyValue)) })) };
}

// a NAVI USDC vault: no collateral list, only NAVI's risk level, into out[m.key] — collateralAll() in lending.ts
export async function vaultCollateral(m: Market, out: Record<string, any>) {
  const v: any = await vaultOf(m); out[m.key] = { vault: true, risk: v.riskLevel ?? null };
}

// NAVI's SUI vaults: their risk levels into out — collateralAll() in lending.ts
export async function suiVaultCollateral(out: Record<string, any>) {
  for (const sm of SUI_VAULT_MARKETS) { const v: any = (await vaults()).find((x: any) => x.name === sm.vaultName); if (v) out[sm.key] = { vault: true, risk: v.riskLevel ?? null }; }
}
