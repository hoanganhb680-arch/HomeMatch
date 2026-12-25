import {useCallback, useEffect, useLayoutEffect, useState} from "react";
import { tabStorage } from "./tab-storage";

const keyFor = (account:string) => "homematch-unsent:" + account;

const rejectedKey = (account:string) => "homematch-rejected:" + account;
type Rejected = { threadId: string; requestId: string; content: string };

// Rejected messages can arrive after the user has switched threads or
// started typing again. Keep them out of the active-request replay path.
export function useRejectedDrafts(account: string, thread: string) {
  const key = rejectedKey(account);
  const [queue, setQueue] = useState<Rejected[]>(() => {
    try {
      const stored = JSON.parse(tabStorage.getItem(key) ?? "[]");
      if (Array.isArray(stored)) return stored.filter(item =>
        typeof item?.threadId === "string" && typeof item.requestId === "string" &&
        typeof item.content === "string" && item.content.length <= 4000);
    } catch { /* A damaged local draft must not block chat. */ }
    return [];
  });
  useLayoutEffect(() => {
    if (queue.length) tabStorage.setItem(key, JSON.stringify(queue));
    else tabStorage.removeItem(key);
  }, [key, queue]);
  const removeRejected = useCallback((id: string) => {
    setQueue(previous => previous.filter(item => item.requestId !== id));
  }, []);
  function reject({threadId, requestId, content}: Rejected) {
    setQueue(previous => [...previous, {threadId, requestId, content}]);
  }
  return { rejected: queue.find(item => item.threadId === thread), reject, removeRejected };
}

export const requestKey = (account: string) => "homematch-active-request:" + account;

export function clearDrafts(account:string) {
  const requests = requestKey(account);
  const prefixes = [
    requests + "/",
    "homematch-rental-search:" + account + "/",
    "homematch-assessment:" + account + "/",
    "homematch-restore:" + account + "/",
    "homematch-preference:[" + JSON.stringify(account) + ",",
  ];
  tabStorage.removeMatching(key => key === requests || prefixes.some(prefix => key.startsWith(prefix)));
  tabStorage.removeItem(rejectedKey(account));
  clearUnsent(account);
}

function clearUnsent(account:string) {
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
      else clearUnsent(account);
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
