/*
 * warm.ts — the keep-warm cache rule: reloaded in the background just before it expires, the old copy served meanwhile.
 * For what the builder keeps loaded (Suilend markets, NAVI's vault list): a copy is fresh for WARM.ttl; while Kivy is in use
 * the keep-warm tick reloads it in the background shortly BEFORE it expires, and requests keep the old copy until the new one
 * is ready (fix package 4, 2026-11-15; a reviewer builder scan W2: a 55 s keep-warm against a 60 s
 * cache did nothing every other tick, so markets were cold 50 s of every 110 s and the first request in each cold window paid
 * the load — 0.4-0.5 CPU-s and 0.5-1 s for Suilend's main market).
 * Called by: suilend.ts and navi.ts (their caches), builder.ts (the keep-warm tick, every WARM.tick while someone used Kivy in
 * the last 10 minutes). Imports: nothing. Tests: tests/test_waste_20261115.mts (through tests/test_waste_20261115.py).
 * State: none of its own (each caller owns its Map).
 */
export type Warm<T> = { at: number; v: Promise<T>; next?: Promise<T> };
// ttl: how long a copy counts as fresh · ahead: the tick reloads a copy this long before it expires · grace: how long past
// ttl a request may still get the old copy while the reload is on its way (then it waits for the new one) · tick: keep-warm
// period (must stay under ahead minus a load, so a copy in use never expires: 10 s < 15 s - ~1 s)
export const WARM = { ttl: 60_000, ahead: 15_000, grace: 30_000, tick: 10_000, now: () => Date.now() };

// a request's copy: the fresh one; past ttl, the old one while a background reload is on its way (up to ttl + grace old);
// else a new load, shared by every request until it lands (a failed load is dropped, so the next request tries again)
export function warmGet<T>(m: Map<string, Warm<T>>, key: string, load: () => Promise<T>): Promise<T> {
  const now = WARM.now(), hit = m.get(key), age = hit ? now - hit.at : Infinity;
  if (hit && age < WARM.ttl) return hit.v;
  if (hit?.next) return age < WARM.ttl + WARM.grace ? hit.v : hit.next;
  const e: Warm<T> = { at: now, v: load() };
  m.set(key, e);
  e.v.catch(() => { if (m.get(key) === e) m.delete(key); });
  return e.v;
}

// the keep-warm tick: a copy that expires within `ahead` (or is gone) is loaded again in the background, one load at a time;
// the new copy replaces the old only once it has loaded, so no request waits and a failed reload leaves the old copy in place
export function warmAhead<T>(m: Map<string, Warm<T>>, key: string, load: () => Promise<T>) {
  const now = WARM.now(), hit = m.get(key);
  if (!hit) { warmGet(m, key, load).catch(() => {}); return; }
  if (hit.next || now - hit.at < WARM.ttl - WARM.ahead) return;
  const next = load();
  hit.next = next;
  next.then(() => { if (m.get(key) === hit) m.set(key, { at: now, v: next }); },
            () => { if (m.get(key) === hit) delete hit.next; });
}
