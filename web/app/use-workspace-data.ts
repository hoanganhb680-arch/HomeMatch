import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, type Conversation, type Field, type Profile, type Receipt, type Scope, type Session, type Thread, type ViewScope } from "./contracts";

export function useConversations(account: string, selected: string, threadFilter: string) {
  const conversations = useQuery({
    queryKey: ["conversations", account], queryFn: () => api<{ conversations: Conversation[] }>("/conversations", { expectedAccount: account }),
  });
  const available = conversations.data?.conversations ?? [];
  const queryText = threadFilter.trim();
  const [settledFilter, setSettledFilter] = useState("");
  const filter = queryText ? settledFilter : "";
  const searching = queryText !== filter;
  useEffect(() => {
    const timer = window.setTimeout(() => setSettledFilter(queryText), 220);
    return () => window.clearTimeout(timer);
  }, [queryText]);
  const matching = useQuery({
    queryKey: ["conversations", account, "search", filter],
    queryFn: ({ signal }) => api<{ conversations: Conversation[] }>(
      "/conversations?" + new URLSearchParams({ q: filter }), { expectedAccount: account, signal }),
    enabled: Boolean(filter),
  });
  const visibleConversations = searching ? [] : (filter ? matching.data?.conversations : available) ?? [];
  const threadId = selected || available[0]?.id || "";
  const thread = useQuery({
    queryKey: ["thread", account, threadId],
    queryFn: ({signal}) => api<Thread>("/conversations/" + threadId, { expectedAccount: account, signal }),
    enabled: !!threadId, staleTime: 0,
    refetchInterval: query => {
      const messages = query.state.data?.messages ?? [];
      const expirations = messages.flatMap(m => m.research?.status === "COMPLETED" && m.research_expires_at ? [m.research_expires_at * 1000] : []);
      return expirations.length ? Math.max(200, Math.min(...expirations) - Date.now()) : false;
    },
  });
  const entry = available.find(candidate => candidate.id === threadId)
    ?? matching.data?.conversations.find(candidate => candidate.id === threadId);
  const search = thread.data?.search_id ?? entry?.search_id;
  return { conversations, visibleConversations, queryText, filter, searching, matching, threadId, thread, entry, search };
}

function useProfile(account: string, search: string | undefined, scope: ViewScope, enabled = true) {
  return useQuery({
    queryKey: ["profile", account, search, scope],
    queryFn: () => api<Profile>("/preferences?scope=" + scope + "&search_id=" + search, { expectedAccount: account }),
    enabled: !!search && enabled,
  });
}

export function useProfiles(account: string, search: string | undefined, scope: ViewScope, editing: boolean) {
  const client = useQueryClient();
  const separate = editing && scope !== "EFFECTIVE";
  const effective = useProfile(account, search, "EFFECTIVE");
  const scoped = useProfile(account, search, scope, separate);
  const fields = useQuery({
    queryKey: ["fields", account], queryFn: () => api<{ fields: Field[] }>("/preferences/catalog", { expectedAccount: account }),
  });

  function refreshSearch(target: string, persistent: boolean) {
    const key = persistent ? ["profile", account] : ["profile", account, target];
    void client.invalidateQueries({ queryKey: key });
    void client.invalidateQueries({ queryKey: ["thread", account],
      predicate: query => persistent || (query.state.data as Thread | undefined)?.search_id === target });
    void client.invalidateQueries({ queryKey: persistent ? ["history", account] : ["history", account, target] });
  }

  function reconcile(receipt: Receipt, target: string, targetScope?: Scope) {
    if (client.getQueryData<Session>(["session"])?.account !== account) return;
    const snapshot = receipt.snapshot;
    if (snapshot?.scope === "EFFECTIVE" && ["SUCCESS", "NO_CHANGE"].includes(receipt.status)) {
      client.setQueryData<Profile>(["profile", account, target, "EFFECTIVE"], previous =>
        previous && (previous.versions.persistent > snapshot.versions.persistent ||
          previous.versions.current_search > snapshot.versions.current_search) ? previous : snapshot);
    }
    refreshSearch(target, targetScope === "PERSISTENT" || receipt.committed_changes.some(change => change.scope === "PERSISTENT"));
  }

  return { effective, selectedProfile: separate ? scoped : effective, fields, reconcile };
}
