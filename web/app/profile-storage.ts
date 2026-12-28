import { tabStorage } from "./tab-storage";
import type { Scope } from "./contracts";
import type { Draft } from "./preference-model";

export const savingProfiles = new Set<string>();
const listeners = new Set<() => void>();

export function watchEdits(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function notifyEdits() {
  listeners.forEach(listener => listener());
}

export const readRaw = tabStorage.getItem;

export function readStored<T>(key: string): T | null {
  try {
    return JSON.parse(readRaw(key) ?? "null") as T | null;
  } catch {
    return null;
  }
}

export function storeValue(key: string, value: unknown) {
  if (value === null) tabStorage.removeItem(key);
  else tabStorage.setItem(key, JSON.stringify(value));
}

export function draftKey(prefix: string, field: string, scope: Scope) {
  return [prefix, scope, field].join(":");
}

export function recentKey(prefix: string, field: string) {
  return [prefix, "recent", field].join(":");
}

export function saveDraft(prefix: string, draft: Draft) {
  storeValue(draftKey(prefix, draft.field, draft.scope), draft);
  storeValue(recentKey(prefix, draft.field), draft.scope);
}

export function discardDraft(prefix: string, field: string, scope: Scope) {
  storeValue(draftKey(prefix, field, scope), null);
  if (readStored<Scope>(recentKey(prefix, field)) === scope) {
    storeValue(recentKey(prefix, field), null);
  }
}
