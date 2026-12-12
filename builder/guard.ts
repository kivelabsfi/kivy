/*
 * guard.ts — the builder's own fail-closed rules on what a built transaction does: typed failures, the perps event table, the object rule.
 * In detail (fix package 3, 2026-11-15 — "safety checks stay shut when something unexpected happens"):
 *   · typed failures: what failed, read from the error OBJECT the Sui library gives (the failing step, the program and module
 *     of an abort) — never from the layout of an error text. routed() uses it to tell a route failure from any other;
 *   · the perps event table: per perps command, every event the chain may show and how many. Anything else is refused
 *     (default refuse — the old check named what to refuse, so a command without a rule was not checked at all);
 *   · the object rule: nothing of the wallet's that is not a coin may leave it (the perps account key, a lending key).
 * Called by: core.ts simulate() (every build ends there), perps.ts perpGuard(), routers.ts routed() / swapCheck(), compose.ts.
 * Imports: @mysten/sui/utils only — no builder module (core.ts imports this file). No state, no network: plain functions, so
 * tests/test_failclosed_20261115.mts runs them on made-up events and errors.
 */
import { normalizeSuiAddress } from '@mysten/sui/utils';

// ══════════════════════════════════════════════════════════════════════════════════════════════════════════════
// [S23] TYPED FAILURES
// what failed, from the error object (step, program, module) — route failure or not, without reading error text
// ══════════════════════════════════════════════════════════════════════════════════════════════════════════════
const addr = (a: any): string | null => { try { return normalizeSuiAddress(String(a)); } catch { return null; } };
const FRAMEWORK = new Set(['0x1', '0x2', '0x3'].map((x) => normalizeSuiAddress(x)));

// The failed step of a transaction, as the Sui library reports it on a failed test run (SimulationError.executionError from
// tx.build(), or the status of simulateTransaction — simulate() attaches the same object). null = the error carries none.
//   kind: 'MoveAbort', 'InsufficientCoinBalance', …   command: the failing step (0-based), or null
//   pkg / module / fn / code: where a Move abort happened and its code, as written by the chain (never parsed from text)
export type ExecErr = { kind: string; command: number | null; pkg: string | null; module: string | null; fn: string | null; code: string | null };
export function execErr(e: any): ExecErr | null {
  const x = e?.executionError;
  if (!x || typeof x !== 'object') return null;
  const kind = String(x.$kind ?? Object.keys(x).find((k) => !['message', 'command', '$kind'].includes(k)) ?? '');
  const n = x.command == null || x.command === '' ? NaN : Number(x.command);
  const loc = x.MoveAbort?.location ?? null;
  return { kind, command: Number.isInteger(n) && n >= 0 ? n : null, pkg: loc?.package ? addr(loc.package) : null,
           module: loc?.module != null ? String(loc.module) : null, fn: loc?.functionName != null ? String(loc.functionName) : null,
           code: x.MoveAbort?.abortCode != null ? String(x.MoveAbort.abortCode) : null };
}

// An error the swap route itself caused (no route, the router's API, a route calling an unlisted program, a route paying an
// unplanned coin): routed() tries the next router. Thrown only by the route code (routers.ts, core.ts routeOnlyCheck).
export const routeError = (msg: string, extra: Record<string, any> = {}): Error => Object.assign(new Error(msg), { route: true, ...extra });

// A build Kivy's OWN rules refused (fix package 6, 2026-11-17, OPS-A1): the allowlist, the call rules, the object rule, a route
// paying a coin the plan never names. `rule` = the short reason; it travels with the error to the HTTP answer (refusal()), where
// builder.ts prints ONE registered line for it (refusalLine(): "kivy refused build (builder): <route> <reason>" — the watchdog's
// alert, site/kivy/events.py). A refusal the user caused (not enough USDC, slippage, no position) carries no rule and prints none.
export const ruleError = (msg: string, why: string, extra: Record<string, any> = {}): Error => Object.assign(new Error(msg), { rule: why, ...extra });

// The fields of a typed failure the server words itself (kivy/paused.py, 2026-11-26): a market its protocol paused (paused = the
// market key, ops = the operations known paused there, op = the one refused, seen = 'test run' when only `op` is sure — navi.ts
// pausedError, core.ts halted), a protocol updating its contracts (upgrade = the protocol, stage 'updating' — core.ts simulate(), from
// protocolHalt below; 'checking' or seen 'start' — the Suilend SDK refused at start, before any test run: suilend.ts sdkUpgrade),
// NAVI's withdrawal limit reached (limit = the market key, op) or a wallet NAVI restricted (restricted = the key, op), a NAVI vault that
// can't pay the withdrawal without its fee (vault_short = the market key, op 'withdraw' — navivault.ts shortError, 2026-12-08; the
// sentence is the builder's own, and tests/paused_truth.py checks the field against the chain)
export const TYPED = ['paused', 'ops', 'op', 'seen', 'upgrade', 'stage', 'limit', 'restricted', 'vault_short'];
// A typed failure keeps its fields to the server, which words it: a catch that rewords failures (a Suilend "price isn't fresh") must
// pass it on as it is — a Suilend withdrawal's version abort fails first in lending_market::refresh_reserve_price_pro_compatible,
// a name with "price" in it, and was told "price isn't fresh" after two 20 s retries (2026-11-27)
export const isTyped = (e: any): boolean => e != null && typeof e === 'object' && TYPED.some((k) => e[k] !== undefined);

// A test run that failed inside a protocol's own version check, or one of NAVI's stops (2026-11-26) — read from the error object
// (execErr), never its text. protoOf: a program -> its protocol ('navi', 'suilend', 'aftermath'), else null (core.ts haltProto: a
// LISTED program, or the one the Suilend SDK calls right now — Suilend's newest version, before Kivy lists it — for the words only).
//   version:    a version check in a listed protocol program (NAVI: version::pre_check_version, abort 1400) — the protocol is mid-upgrade
//               and its own API still hands out the old version (NAVI 2026-11-26 03:25-04:00: raw abort text, "or a smaller amount").
//               Suilend checks its version inside every lending_market function: abort 1 there (EIncorrectVersion; all 42 abort-1
//               places of v26's lending_market follow its version check, read from the module's code 2026-11-27). Abort 1 in
//               another Suilend module, or in another program, is something else (2026-11-27). Most often met in the version
//               Suilend has just published and not yet moved its markets to, which its SDK already calls (core.ts haltProto)
//   paused:     NAVI's when_not_paused (whole: the market's own switch — also what a vault's market sync meets) or
//               when_operation_not_paused (one operation's flag OR the whole switch: v27's base_deposit / base_withdraw / claims call
//               only this one), abort 1500 — a pause Kivy's reading did not have yet (it is up to 90 s old, or could not be read)
//   limit:      NAVI's withdrawal rate limit (storage::consume_rate_limit, abort 3200, new in v27): too much left that market in a short
//               time; a smaller amount, or later, may go through
//   restricted: NAVI restricted this wallet there (logic::execute_withdraw, abort 1608, new in v27)
export type Halt = { kind: 'version' | 'paused' | 'limit' | 'restricted'; proto: string; whole: boolean };
export function protocolHalt(e: any, protoOf: (pkg: string) => string | null): Halt | null {
  const x = execErr(e);
  if (!x || x.kind !== 'MoveAbort' || !x.pkg) return null;
  const proto = protoOf(x.pkg);
  if (!proto) return null;
  if (x.module === 'version' || /version/i.test(x.fn ?? '')) return { kind: 'version', proto, whole: false };
  if (proto === 'suilend' && x.module === 'lending_market' && x.code === '1') return { kind: 'version', proto, whole: false };
  if (proto !== 'navi') return null;
  if (x.code === '1500' && /^when_(?:operation_)?not_paused$/.test(x.fn ?? '')) return { kind: 'paused', proto, whole: x.fn === 'when_not_paused' };
  if (x.code === '3200' && x.module === 'storage') return { kind: 'limit', proto, whole: false };
  if (x.code === '1608' && x.module === 'logic') return { kind: 'restricted', proto, whole: false };
  return null;
}
// An error -> the builder's answer object { ok: false, error, rule?, ...typed }: `rule` only for a rule refusal (builder.ts takes it
// off before the answer goes out, so the server sees the same answer as before); a typed failure's fields go out with it
export function refusal(e: any, n = 300): { ok: false; error: string; rule?: string } {
  const o: any = { ok: false, error: String(e?.message ?? e).slice(0, n) };
  if (e?.rule) o.rule = String(e.rule).slice(0, 200);
  for (const k of TYPED) if (e?.[k] !== undefined) o[k] = e[k];
  return o;
}

// The registered line for one build's answer: '' unless the builder refused it by Kivy's own rules
export const REFUSED_LINE = 'kivy refused build (builder):';
export function refusalLine(path: string, o: any): string {
  return o && o.ok === false && o.rule ? `${REFUSED_LINE} ${path} ${String(o.error ?? o.rule).replace(/\s+/g, ' ').slice(0, 300)}` : '';
}

// The same error under a clearer first line ("This chain would fail right now: …"): the text is cut for the card as before
// (160 characters), but what failed travels with it — the cut used to be all routed() had to go on.
export function failWrap(prefix: string, e: any): Error {
  const o: any = new Error(prefix + String(e?.message ?? e).slice(0, 160));
  for (const k of ['executionError', 'route', 'unlisted', 'badLeg', 'why', 'rule', ...TYPED]) if (e != null && e[k] !== undefined) o[k] = e[k];
  o.cause = e;
  return o;
}

// Is this failure the swap route's? ranges: the steps each route (and Kivy's floor under it) added, [from, to) per swap leg.
//   yes: an error typed as a route error, or a failed step INSIDE a route's own steps (whatever the abort is called);
//   no:  everything else — a failed step of Kivy's own (a lending deposit, a split), or an error with no step at all.
export function isRouteFailure(e: any, ranges: [number, number][] = []): boolean {
  if (e?.route === true) return true;
  const x = execErr(e);
  return !!x && x.command != null && ranges.some(([a, b]) => x.command! >= a && x.command! < b);
}

// A transaction made only of a router's swap (the plain swap card): a Move abort outside the Sui framework is the route's.
export function isSwapAbort(e: any): boolean {
  const x = execErr(e);
  return !!x && x.kind === 'MoveAbort' && !!x.pkg && !FRAMEWORK.has(x.pkg);
}

// ══════════════════════════════════════════════════════════════════════════════════════════════════════════════
// [S24] PERPS EVENT TABLE
// per perps command: the events the chain may show, and how many; anything else is refused (default refuse)
// ══════════════════════════════════════════════════════════════════════════════════════════════════════════════
// Aftermath's API writes every perps transaction; the chain's own events say what it does. The table lists, per command, every
// event of the perps program that command may produce and its count [least, most]. An event that is not listed — an order
// placed by a "cancel", a fill in a "withdraw", a second market order, an event kind added later — refuses the build.
// Built from the program's 53 event kinds (read on chain 2026-11-15) and ~600 real transactions of every command shape.
//   background: bookkeeping the program does whenever a market is touched; never an action of its own
//   margin:     margin moving inside the user's own perps account (account <-> one of its markets)
//   setup:      a position slot or its leverage set before an order (only with commands that open one)
//   fill:       what comes with a fill (the other side's orders, open interest)
export type PerpsTable = { cmd: string; pure: boolean; allow: Record<string, [number, number]> };
const span = (names: string[], lo: number, hi: number) => Object.fromEntries(names.map((n) => [n, [lo, hi] as [number, number]]));
const BACKGROUND = span(['SettledFunding', 'UpdatedFunding', 'UpdatedPremiumTwap', 'UpdatedSpreadTwap'], 0, 16);
const MARGIN = span(['AllocatedCollateral', 'DeallocatedCollateral'], 0, 4);
const FREED = span(['DeallocatedCollateral'], 0, 20);                  // idle margin parked on markets, brought back (one per market)
const SETUP = span(['CreatedPosition', 'SetPositionInitialMarginRatio'], 0, 1);
const fill = (n: number) => span(['FilledMakerOrders', 'FilledMakerOrder', 'UpdatedOpenInterestAndFeesAccrued'], 0, 2 * n);
// a position's own stop-loss / take-profit tickets replaced or resized when new ones are set or the position is closed
const TICKET_UPKEEP = span(['DeletedStopOrderTicket', 'EditedStopOrderTicketDetails'], 0, 8);
const num = (v: any) => Number(v) || 0;

// The table for one request. cmd + args as handle() gets them (args[0] = the wallet). null = no rule for it: the caller refuses.
export function perpsTable(cmd: string, a: string[]): PerpsTable | null {
  const t = (allow: Record<string, [number, number]>): PerpsTable => ({ cmd, pure: true, allow: { ...BACKGROUND, ...allow } });
  if (cmd === 'perp' && a[1] === 'open') return { cmd, pure: true, allow: { CreatedAccount: [1, 1] } };
  if (cmd === 'perp' && a[1] === 'deposit') return t({ DepositedCollateral: [1, 1] });
  if (cmd === 'perp' && a[1] === 'withdraw') return t({ WithdrewCollateral: [1, 1], ...FREED });
  if (cmd === 'perp-order') {                           // one market order: exactly one fill, nothing left resting; one ticket when a
    const k = num(a[6]) > 0 || num(a[7]) > 0 ? 1 : 0;   // stop-loss / take-profit was asked with it (live A4Veo2pH, 2026-11-15)
    return t({ FilledTakerOrder: [1, 1], ...fill(1), ...MARGIN, ...SETUP, CreatedStopOrderTicket: [k, k], ...(k ? TICKET_UPKEEP : {}) });
  }
  if (cmd === 'perp-limit') {                           // rests, or crosses the book and fills now (perpGuard: at least one of the two)
    const k = num(a[7]) > 0 || num(a[8]) > 0 ? 1 : 0;
    return t({ PostedOrder: [0, 1], FilledTakerOrder: [0, 1], ...fill(1), ...MARGIN, ...SETUP, CreatedStopOrderTicket: [k, k], ...(k ? TICKET_UPKEEP : {}) });
  }
  if (cmd === 'perp-scale') {
    const n = Math.max(1, Math.min(50, Math.floor(num(a[7]))));
    return t({ PostedOrder: [0, n], FilledTakerOrder: [0, n], ...fill(n), ...MARGIN, ...SETUP });
  }
  if (cmd === 'perp-stop') return t({ CreatedStopOrderTicket: [1, 1], ...MARGIN, ...SETUP });
  if (cmd === 'perp-twap') return t({ CreatedTWAPOrderTicket: [1, 1], ...MARGIN, ...SETUP });
  if (cmd === 'perp-margin') return t({ AllocatedCollateral: [1, 1], ...FREED });
  if (cmd === 'perp-close')                             // one market order on the other side; the position's own stop-loss / take-profit
    return t({ FilledTakerOrder: [1, 1], ...fill(1), ...MARGIN, ...TICKET_UPKEEP });   // tickets may go with it (cancelSlTp on a full close)
  if (cmd === 'perp-tpsl') {                            // one ticket for all, or TP1 + (TP2) + (SL) — as buildTpSl places them
    const sl = num(a[2]), tp = num(a[3]), frac = num(a[4]) || 1, tp2 = num(a[5]);
    const k = !(tp > 0) || frac >= 1 ? 1 : 1 + (sl > 0 ? 1 : 0) + (tp2 > 0 ? 1 : 0);
    return t({ CreatedStopOrderTicket: [tp2 > 0 && k > 1 ? k - 1 : k, k], ...TICKET_UPKEEP });   // TP2 is left out when TP1 already takes the whole size
  }
  if (cmd === 'perp-tpsl-multi') {
    const tps = String(a[3] || '').split('-').filter(Boolean).map((p) => Number(p.split('x')[0])).filter((p) => p > 0).slice(0, 3);
    const k = tps.length + (num(a[2]) > 0 ? 1 : 0);
    return t({ CreatedStopOrderTicket: [k, k], ...TICKET_UPKEEP });
  }
  if (cmd === 'perp-cancel') {                          // exactly the one order named; its freed margin may come back, and go to the
    const out: [number, number] = [0, a[4] === '1' ? 1 : 0];   // wallet only when the request said so
    if (a[1] === 'limit') return t({ CanceledOrder: [0, 1], ...FREED, WithdrewCollateral: out });   // 0: it filled or went a moment ago
    if (a[1] === 'stop') return t({ DeletedStopOrderTicket: [1, 1], ...FREED, WithdrewCollateral: out });
    if (a[1] === 'twap') return t({ CanceledTWAPOrderTicket: [1, 1], DeletedTWAPOrderTicket: [0, 1], ...FREED, WithdrewCollateral: out });
  }
  return null;
}

// The table for a /compose chain: margin out of the perps account as its source and / or the rest deposited into it. A chain
// also swaps and lends, so events of other programs are not judged here (pure: false) — only what the perps program does.
export function chainPerpsTable(marginOut: boolean, marginIn: boolean): PerpsTable | null {
  if (!marginOut && !marginIn) return null;
  return { cmd: 'compose', pure: false, allow: { ...BACKGROUND, ...(marginOut ? { WithdrewCollateral: [1, 1], ...FREED } : {}),
                                                 ...(marginIn ? { DepositedCollateral: [1, 1] } : {}) } };
}

const SAYS: Record<string, string> = {                  // an unexpected event, in the words of the card
  PostedOrder: 'it places an order', FilledTakerOrder: 'it fills an order now', CreatedStopOrderTicket: 'it sets a stop / take-profit order',
  DeletedStopOrderTicket: 'it removes a stop / take-profit order', EditedStopOrderTicketDetails: 'it changes a stop / take-profit order',
  EditedStopOrderTicketExecutors: 'it changes who may run a stop order', CreatedTWAPOrderTicket: 'it starts a TWAP order',
  CanceledTWAPOrderTicket: 'it cancels a TWAP order', DeletedTWAPOrderTicket: 'it removes a TWAP order', CanceledOrder: 'it cancels an order',
  WithdrewCollateral: 'it withdraws from the perps account', DepositedCollateral: 'it deposits into the perps account',
  AllocatedCollateral: 'it moves margin onto a market', DeallocatedCollateral: 'it takes margin off a market',
  SetPositionInitialMarginRatio: 'it changes a position\'s leverage', CreatedPosition: 'it opens a position slot', CreatedAccount: 'it creates a perps account',
};
// Why these events do not fit the table ('' = they do). evs: the simulated transaction's events ({type}); progs: the perps
// program ids. An event of another program refuses a pure perps transaction (it calls nothing else); Sui's own framework
// (0x1 / 0x2 / 0x3) is not "another program".
export function perpsEventProblem(evs: { type: string }[], table: PerpsTable, progs: Iterable<string>): string {
  const mine = new Set([...progs].map((p) => addr(p)).filter(Boolean) as string[]);
  if (!mine.size) return 'the perps program list is missing';
  const seen: Record<string, number> = {};
  for (const e of evs ?? []) {
    const p = String(e?.type ?? '').split('<')[0].split('::');
    const pkg = addr(p[0]);
    if (p.length !== 3 || !pkg) return 'it has an event Kivy cannot read';
    if (!mine.has(pkg)) {
      if (table.pure && !FRAMEWORK.has(pkg)) return `it has an event of another program (${pkg.slice(0, 10)}…::${p[1]}::${p[2]})`;
      continue;
    }
    if (p[1] !== 'events') return `it has a perps event Kivy does not know (${p[1]}::${p[2]})`;
    seen[p[2]] = (seen[p[2]] ?? 0) + 1;
  }
  for (const [name, n] of Object.entries(seen)) {
    const lim = table.allow[name];
    if (!lim || lim[1] < 1) return `${SAYS[name] ?? 'it does something else (' + name + ')'}, which this request did not ask for`;
    if (n > lim[1]) return `${SAYS[name] ?? name}: ${n} times, this request allows ${lim[1]}`;
  }
  for (const [name, lim] of Object.entries(table.allow))
    if ((seen[name] ?? 0) < lim[0]) return `it is missing a step this request needs (${name}: ${seen[name] ?? 0} of ${lim[0]})`;
  return '';
}

// ══════════════════════════════════════════════════════════════════════════════════════════════════════════════
// [S25] OBJECT RULE
// nothing of the wallet's that is not a coin leaves it; nothing that is not a coin is made for someone else
// ══════════════════════════════════════════════════════════════════════════════════════════════════════════════
// The same rule check 1 applies in the browser (site/src/check1.js), now also before a card goes out. An owner is read in BOTH
// its kinds — a plain address owner and a party object's single owner (the perps account key is a party object; perpGuard read
// only the first kind, so the key moving was invisible to it — a reviewer scan B2).
//   · an object of the sender's that is not a coin may not end with another owner, or with none (wrapped, deleted, shared);
//   · a NEW object that is not a coin may not be made for another address.
// t: the simulated transaction (effects.changedObjects + objectTypes). strict: an object whose type the chain did not give is
// refused (perps builds); otherwise it is left to check 1. Returns the reason, '' = fine.
export function objectProblem(t: any, sender: string, strict = false): string {
  const me = sender ? addr(sender) : null;
  if (!me) return 'the sender is missing';
  const own = (o: any): string | null => { const a = o?.AddressOwner ?? o?.ConsensusAddressOwner?.owner ?? null; return a ? addr(a) : null; };
  const types: Record<string, string> = t?.objectTypes ?? {};
  for (const o of t?.effects?.changedObjects ?? []) {
    const was = own(o.inputOwner), now = own(o.outputOwner), ty = String(types[o.objectId] ?? '');
    const leaves = was === me && now !== me, forOther = !was && !!now && now !== me;
    if (!leaves && !forOther) continue;
    if (/^0x0*2::coin::Coin</.test(ty)) continue;       // coins merge, split and get paid all the time: the money rules judge them
    const what = ty ? ty.split('<')[0].split('::').slice(-2).join('::') : 'an object of unknown type';
    if (!ty && !strict) continue;
    return leaves ? `one of the wallet's objects (${what}) would leave the wallet` : `it would create something (${what}) for another address`;
  }
  return '';
}
