import {useCallback, useEffect, useState} from "react";

const keyFor = (account:string) => "homematch-unsent:" + account;

export function clearDrafts(account:string) {
  try { sessionStorage.removeItem(keyFor(account)); }
  catch { /* Storage unavailable. Dashboard unmount discards the in-memory copy. */ }
}

function restore(account:string): Map<string,string> {
  try {
    const data = JSON.parse(sessionStorage.getItem(keyFor(account)) ?? "[]");
    if (Array.isArray(data)) return new Map(data.filter(row => Array.isArray(row) &&
      typeof row[0] === "string" && typeof row[1] === "string" && row[1].length <= 4000));
  } catch { /* Ignore malformed or unavailable storage. */ }
  return new Map();
}

// Dashboard remounts on account changes. Unsent text never enters a run,
// memory retrieval or profile evidence until explicitly submitted.
export function useChatDraft(account:string, thread:string) {
  const [entries, setEntries] = useState(() => restore(account));
  const flush = useCallback(() => {
    try {
      if (entries.size) sessionStorage.setItem(keyFor(account), JSON.stringify([...entries]));
      else clearDrafts(account);
    } catch { /* In-memory drafting still works. */ }
  }, [entries, account]);
  useEffect(() => {
    window.addEventListener("pagehide", flush);
    return () => window.removeEventListener("pagehide", flush);
  }, [flush]);

  const draft = entries.get(thread) ?? "";
  // Clear submitted/erased text immediately. For typing, persist only on
  // blur or pagehide, keeping storage work out of input events.
  useEffect(() => { if (!draft) flush(); }, [draft, flush]);
  function write(value:string) {
    setEntries(previous => {
      const next = new Map(previous);
      if (value) next.set(thread, value);
      else next.delete(thread);
      return next;
    });
  }
  return {draft, write, flush};
}
