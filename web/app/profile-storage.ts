import { isRequestId, tabStorage } from "./tab-storage";
import type { Scope } from "./contracts";
import type { Draft, PendingEdit } from "./preference-model";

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

export function readDraft(key: string): Draft | null {
  const parsed = readStored<unknown>(key);
  if (
    parsed &&
    typeof parsed === "object" &&
    !Array.isArray(parsed) &&
    typeof (parsed as Draft).field === "string" &&
    ((parsed as Draft).scope === "CURRENT_SEARCH" || (parsed as Draft).scope === "PERSISTENT") &&
    typeof (parsed as Draft).operation === "string"
  ) {
    return parsed as Draft;
  }
  if (readRaw(key) !== null) tabStorage.removeItem(key);
  return null;
}

export function readPendingEdit(key: string): PendingEdit | null {
  const parsed = readStored<unknown>(key);
  if (
    parsed &&
    typeof parsed === "object" &&
    !Array.isArray(parsed) &&
    isRequestId((parsed as PendingEdit).id) &&
    typeof (parsed as PendingEdit).body === "string" &&
    typeof (parsed as PendingEdit).field === "string" &&
    ((parsed as PendingEdit).scope === "CURRENT_SEARCH" || (parsed as PendingEdit).scope === "PERSISTENT")
  ) {
    return parsed as PendingEdit;
  }
  if (readRaw(key) !== null) tabStorage.removeItem(key);
  return null;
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
