// rate.js — in-memory sliding-window rate limiter for the generation routes.
// Keyed by the authenticated user id. Stateless across restarts (the real
// backstop is OpenRouter's quota + the credit economy), but this converts a
// tight generation loop into a 429 instead of a free-tier burn.

const buckets = new Map(); // uid -> number[] (timestamps)

export function rateLimit(key, limit = 30, windowMs = 5 * 60 * 1000) {
  const now = Date.now();
  let arr = buckets.get(key);
  if (!arr) {
    arr = [now];
    buckets.set(key, arr);
    return true;
  }
  // prune old hits
  const fresh = arr.filter((t) => now - t < windowMs);
  if (fresh.length >= limit) {
    buckets.set(key, fresh);
    return false;
  }
  fresh.push(now);
  buckets.set(key, fresh);
  return true;
}

// Coarse cleanup so the map can't grow unboundedly.
const sweep = setInterval(() => {
  const now = Date.now();
  for (const [k, v] of buckets) {
    const fresh = v.filter((t) => now - t < 2 * 60 * 60 * 1000);
    if (fresh.length) buckets.set(k, fresh);
    else buckets.delete(k);
  }
}, 60 * 1000);
if (sweep.unref) sweep.unref();