import {tabStorage} from "./tab-storage";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { ApiError, api, consumeEvents, type Receipt, type Run, type Thread } from "./contracts";

type Draft = { requestId: string; content: string; threadId: string; searchId: string };
type ActiveRun = { draft: Draft; id: string };
type ThreadSendState = {
  hydrated?: boolean; turn?: Draft | null; run?: ActiveRun | null;
  retry?: Draft | null; text?: string; notice?: string;
};
type Terminal = "COMPLETED" | "FAILED" | "CANCELLED";

function pending(status?: string) {
  return status === "RUNNING" || status === "ACCEPTED";
}

function terminalNotice(status: string, saved: boolean) {
  if (status === "CANCELLED") return saved
    ? "Đã dừng lượt chat. Thay đổi đã lưu vẫn còn." : "Đã dừng lượt chat.";
  if (status === "FAILED") return saved
    ? "Đã cập nhật hồ sơ. Lượt chat kết thúc sớm." : "Lượt chat kết thúc sớm. Bạn có thể thử lại.";
  return saved ? "Đã cập nhật hồ sơ." : "";
}

function requestPath(draft: Draft) {
  return "/conversations/" + draft.threadId + "/runs/by-request/" + draft.requestId;
}

export function useChat(account: string, threadId: string, searchId: string | undefined, thread: Thread | undefined,
  onReceipt: (receipt: Receipt, searchId: string) => void) {
  const client = useQueryClient();
  const storagePrefix = "homematch-active-request:" + account;
  const [byThread, setByThread] = useState<Record<string, ThreadSendState>>({});
  const transports = useRef(new Map<string, AbortController>());
  const stopping = useRef(new Set<string>());
  const received = useRef(onReceipt);
  useEffect(() => { received.current = onReceipt; }, [onReceipt]);

  function update(id: string, patch: Partial<ThreadSendState> | ((current: ThreadSendState) => Partial<ThreadSendState>)) {
    setByThread(current => {
      const previous = current[id] ?? {};
      const next = typeof patch === "function" ? patch(previous) : patch;
      return { ...current, [id]: { ...previous, ...next } };
    });
  }

  function forgetRequest(draft: Draft) {
    const key = storagePrefix + "/" + draft.threadId;
    try {
      const raw = tabStorage.getItem(key);
      if (raw && JSON.parse(raw)?.requestId === draft.requestId) tabStorage.removeItem(key);
    } catch {
      tabStorage.removeItem(key);
    }
  }

  const state: ThreadSendState = byThread[threadId] ?? {};
  const { turn, run, retry, hydrated } = state;
  useEffect(() => {
    if (!threadId || hydrated || transports.current.has(threadId)) return;
    const key = storagePrefix + "/" + threadId;
    let draft: Draft | undefined;
    try {
      const raw = tabStorage.getItem(key);
      if (raw) draft = JSON.parse(raw);
      else {
        // Migrate a request left in the earlier account-wide slot when its conversation opens.
        const legacy = tabStorage.getItem(storagePrefix);
        const saved = legacy ? JSON.parse(legacy) as Draft : null;
        if (saved?.threadId === threadId) {
          draft = saved;
          tabStorage.setItem(key, legacy!);
          tabStorage.removeItem(storagePrefix);
        }
      }
    } catch {
      tabStorage.removeItem(key);
    }
    if (!draft || draft.threadId !== threadId) { update(threadId, { hydrated: true }); return; }
    const stored = draft;
    let disposed = false;
    api<Run>(requestPath(stored), { expectedAccount: account, signal: AbortSignal.timeout(5_000) }).then(status => {
      if (!disposed) update(stored.threadId, { hydrated: true, run: { draft: stored, id: status.run_id } });
    }).catch(() => {
      if (!disposed) update(stored.threadId, { hydrated: true, retry: stored });
    });
    return () => { disposed = true; };
  }, [account, hydrated, storagePrefix, threadId]);

  const currentRunId = turn ? run?.id : run?.id ?? thread?.active_run_id;
  const live = useQuery({
    queryKey: ["run", account, currentRunId],
    queryFn: () => api<Run>("/runs/" + currentRunId, { expectedAccount: account, signal: AbortSignal.timeout(5_000) }),
    enabled: !!currentRunId && !turn,
    refetchInterval: query => !query.state.data || pending(query.state.data.status) ? 800 : false,
  });
  const waiting = !!turn || !!currentRunId && (!live.data || pending(live.data.status));

  useEffect(() => {
    if (turn || !live.data || pending(live.data.status)) return;
    if (run) {
      const receipts = live.data.result?.receipts?.filter(receipt => receipt.status === "SUCCESS") ?? [];
      if (run.draft.searchId) receipts.forEach(receipt => received.current(receipt, run.draft.searchId));
      const message = terminalNotice(live.data.status, receipts.length > 0);
      forgetRequest(run.draft);
      update(threadId, current => ({ run: null, notice: current.notice || message }));
    }
    void client.invalidateQueries({ queryKey: ["thread", account, threadId] });
    void client.invalidateQueries({ queryKey: ["profile", account] });
    void client.invalidateQueries({ queryKey: ["conversations", account] });
  }, [live.data, run, turn, threadId, account, client]);

  function applyResult(draft: Draft, status: string, receipts: Receipt[], alreadySaved = false) {
    const committed = receipts.filter(receipt => receipt.status === "SUCCESS");
    if (draft.searchId) committed.forEach(receipt => received.current(receipt, draft.searchId));
    const message = terminalNotice(status, alreadySaved || committed.length > 0);
    if (message) update(draft.threadId, { notice: message });
  }

  async function send(draft: Draft) {
    const target = draft.threadId;
    if (transports.current.has(target)) return;
    const transport = new AbortController();
    transports.current.set(target, transport);
    update(target, { hydrated: true, turn: draft, run: null, retry: null, text: "", notice: "" });
    tabStorage.setItem(storagePrefix + "/" + target, JSON.stringify(draft));
    let terminal = false;
    let saved = false;
    let acceptedId: string | undefined;
    let lastSequence = -1;
    const operations = new Set<string>();
    function applyReceipt(receipt: Receipt) {
      if (receipt.status !== "SUCCESS" || operations.has(receipt.operation_id)) return;
      operations.add(receipt.operation_id);
      if (draft.searchId) received.current(receipt, draft.searchId);
      saved = true;
    }
    try {
      const response = await fetch("/api/v1/conversations/" + target + "/messages:stream", {
        method: "POST", headers: { "Content-Type": "application/json", Accept: "text/event-stream", "X-HomeMatch-Account": account },
        body: JSON.stringify({ request_id: draft.requestId, content: draft.content }),
        signal: AbortSignal.any([transport.signal, AbortSignal.timeout(20_000)]),
      });
      await consumeEvents(response, event => {
        if (terminal || transport.signal.aborted || (acceptedId && event.run_id !== acceptedId) || event.sequence <= lastSequence) return;
        lastSequence = event.sequence;
        if (!acceptedId) {
          acceptedId = event.run_id;
          update(target, { run: { draft, id: acceptedId } });
          void client.invalidateQueries({ queryKey: ["conversations", account] });
        }
        if (event.type === "profile.updated" && event.receipt?.status === "SUCCESS") {
          applyReceipt(event.receipt);
          update(target, { notice: "Đã cập nhật hồ sơ." });
        }
        if (event.type === "message.delta" && event.text) update(target, current => ({ text: (current.text ?? "") + event.text }));
        const finalStatus: Partial<Record<string, Terminal>> = {
          "message.completed": "COMPLETED", "run.failed": "FAILED", "run.cancelled": "CANCELLED",
        };
        const status = finalStatus[event.type];
        if (!status) return;
        terminal = true;
        event.result?.receipts?.forEach(applyReceipt);
        applyResult(draft, status, [], saved);
      });
      if (!terminal && !transport.signal.aborted) throw new Error("Luồng phản hồi bị gián đoạn.");
      forgetRequest(draft);
      update(target, { run: null });
    } catch {
      if (transport.signal.aborted) {
        forgetRequest(draft);
        update(target, { run: null });
        return;
      }
      try {
        const recovered = await api<Run>(requestPath(draft), { expectedAccount: account, signal: AbortSignal.timeout(5_000) });
        if (pending(recovered.status)) update(target, { run: { draft, id: recovered.run_id } });
        else {
          applyResult(draft, recovered.status, recovered.result?.receipts ?? [], saved);
          forgetRequest(draft);
          update(target, { run: null });
        }
      } catch {
        if (acceptedId) update(target, { run: { draft, id: acceptedId } });
        else update(target, { retry: draft, notice: "Chưa xác nhận được tin nhắn. Kết nối lại để kiểm tra lượt gửi." });
      }
    } finally {
      transports.current.delete(target);
      update(target, { turn: null, text: "" });
      void client.invalidateQueries({ queryKey: ["thread", account, target] });
      void client.invalidateQueries({ queryKey: ["conversations", account] });
    }
  }

  async function stop() {
    const target = threadId;
    if (stopping.current.has(target)) return;
    stopping.current.add(target);
    const transport = turn ? transports.current.get(target) : undefined;
    try {
      let id = currentRunId;
      if (!id && turn) {
        for (let attempt = 0; attempt < 6; attempt++) {
          try {
            id = (await api<Run>(requestPath(turn), { expectedAccount: account, signal: AbortSignal.timeout(2_000) })).run_id;
            break;
          } catch (error) {
            if (!(error instanceof ApiError) || error.httpStatus !== 404) throw error;
            await new Promise(resolve => setTimeout(resolve, 100));
          }
        }
      }
      if (!id) {
        update(target, { notice: "Lượt chat đang khởi động. Hãy thử dừng lại." });
        return;
      }
      const result = await api<Run>("/runs/" + id + ":cancel", { method: "POST", expectedAccount: account });
      if (!pending(result.status)) {
        client.setQueryData(["run", account, id], result);
        if (transport && transport === transports.current.get(target)) transport.abort();
      }
      const committed = result.result?.receipts?.filter(receipt => receipt.status === "SUCCESS") ?? [];
      if (searchId) committed.forEach(receipt => received.current(receipt, searchId));
      update(target, { notice: result.status === "COMPLETED" ? "Lượt chat đã hoàn tất."
        : terminalNotice(result.status, committed.length > 0) || "Lượt chat đã kết thúc." });
      void client.invalidateQueries({ queryKey: ["thread", account, target] });
    } catch {
      update(target, { notice: "Chưa dừng được lượt chat. Hãy thử lại." });
    } finally {
      stopping.current.delete(target);
    }
  }

  const canSend = !!hydrated && !retry && !waiting;
  function submitTo(target: string, search: string, content: string) {
    if (transports.current.has(target)) return false;
    void send({ requestId: crypto.randomUUID(), threadId: target, searchId: search, content });
    return true;
  }

  return {
    canSend, waiting, currentDraft: turn, text: state.text ?? "", notice: state.notice,
    canReconnect: !!retry || !!(currentRunId && live.isError),
    reconnect() {
      if (retry) void send(retry);
      else if (currentRunId) void live.refetch();
    },
    submit(content: string) {
      return !!(canSend && threadId && searchId && submitTo(threadId, searchId, content));
    },
    submitTo,
    stop,
  };
}
