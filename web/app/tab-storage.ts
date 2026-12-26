// Keep account-scoped pending operations and drafts usable in this tab when
// browser storage is unavailable. A failed write must shadow an older disk value.
const volatile = new Map<string, string | null>();

function write(key: string, value: string | null) {
  try {
    if (value === null) sessionStorage.removeItem(key);
    else sessionStorage.setItem(key, value);
    volatile.delete(key);
  } catch {
    volatile.set(key, value);
  }
}

export const tabStorage = {
  getItem(key: string): string | null {
    if (volatile.has(key)) return volatile.get(key) ?? null;
    try { return sessionStorage.getItem(key); }
    catch { return null; }
  },
  setItem(key: string, value: string) { write(key, value); },
  removeItem(key: string) { write(key, null); },
  removeMatching(matches: (key: string) => boolean) {
    const keys = new Set(volatile.keys());
    try { for (const key of Object.keys(sessionStorage)) keys.add(key); }
    catch { /* Storage denied. Still remove the in-memory copies. */ }
    for (const key of keys) if (matches(key)) write(key, null);
  },
};

export function isRequestId(value: unknown): value is string {
  return typeof value === "string" && /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(value);
}
