import {createContext, useCallback, useContext, useLayoutEffect, useRef, useState} from "react";
import type {ViewScope} from "./contracts";

export type Panel = "navigation" | "profile";
export type View = "chat" | "history" | "privacy" | "review" | "defaults" | "assessment" | "research" | "saved" | "catalog";
type Route = {
  thread: string;
  view: View;
  drawer: Panel | null;
  scope: ViewScope;
  job?: {id: string; search: string; region?: string};
  origin?: {view: View; scope: ViewScope};
};
type Layer = {close: () => void; depth: number};
type Entry = {route: Route; modal: number};
type Register = (layer: Layer) => () => void;

export const BackLayer = createContext<Register | null>(null);

// Editors and confirmation dialogs consume one Back step. Their payloads
// and callbacks are never serialized or replayed by Forward.
export function useBackLayer(open: boolean, close: () => void, depth=1) {
  const register = useContext(BackLayer);
  const latest = useRef(close);
  useLayoutEffect(() => { latest.current = close; });
  useLayoutEffect(() => {
    if (open) return register?.({depth, close: () => latest.current()});
  }, [open, register, depth]);
}

function same(a: Entry, b: Entry) {
  return a.modal === b.modal && a.route.thread === b.route.thread && a.route.view === b.route.view &&
    a.route.drawer === b.route.drawer && a.route.scope === b.route.scope && a.route.job?.id === b.route.job?.id && a.route.job?.region === b.route.job?.region;
}

export function useWorkspaceHistory(route: Route, ready: boolean, restore: (route: Route) => void) {
  const [layer, setLayer] = useState<Layer | null>(null);
  const register = useCallback((value: Layer) => {
    setLayer(value);
    return () => setLayer(current => current === value ? null : current);
  }, []);
  const [stack] = useState(() => ({
    id: crypto.randomUUID(), entries: [] as Entry[], index: -1, returning: false,
  }));
  const latest = useRef({restore, layer});
  useLayoutEffect(() => { latest.current = {restore, layer}; });

  useLayoutEffect(() => {
    function navigate(event: PopStateEvent) {
      const target = event.state?.homeMatch;
      if (target?.id !== stack.id) return;
      const entry = stack.entries[target.index];
      if (!entry) return;
      stack.index = target.index;
      if (stack.returning) {
        stack.returning = false;
        // A new action may have arrived while a manual dismissal was popping.
        setRefresh(value => value + 1);
        return;
      }
      if (latest.current.layer && entry.modal && entry.modal < latest.current.layer.depth) {
        latest.current.layer.close();
        return;
      }
      latest.current.layer?.close();
      latest.current.restore(entry.route);
    }
    window.addEventListener("popstate", navigate);
    return () => window.removeEventListener("popstate", navigate);
  }, [stack]);

  const [, setRefresh] = useState(0);
  useLayoutEffect(() => {
    if (!ready || stack.returning) return;
    const entry = {route, modal: layer?.depth ?? 0};
    const current = stack.entries[stack.index];
    if (current && same(current, entry)) return;
    const previous = stack.entries[stack.index - 1];
    // A close button or Escape should not leave a duplicate of the parent behind.
    if (previous && same(entry, previous) && current.route.thread === route.thread) {
      stack.returning = true;
      window.history.back();
      return;
    }
    const replace = !current || (current.modal && !layer) ||
      (current.route.drawer === "navigation" && route.drawer !== "navigation");
    const index = replace ? Math.max(0, stack.index) : stack.index + 1;
    const state = {homeMatch: {id: stack.id, index}};
    if (replace) window.history.replaceState({...window.history.state, ...state}, "");
    else window.history.pushState(state, "");
    stack.index = index;
    stack.entries[index] = entry;
    if (!replace) stack.entries.length = index + 1;
  });
  return register;
}
