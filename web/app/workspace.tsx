"use client";

import { QueryClient, QueryClientProvider, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, api, consumeEvents, type Conversation, type Field, type Privacy, type Profile,
         type Receipt, type Revision, type Run, type Scope, type Thread, type Versions, type ViewScope } from "./contracts";
import ProfilePanel, { formatValue } from "./profile";

type Session = { account: string; model_mode?: string };
type Draft = { requestId: string; content: string; threadId: string };

const modelExamples = ["Ngân sách khoảng 4 triệu", "Tôi muốn ở gần trường", "Tôi đang tìm một căn studio"];
const deletionLabels: Record<string, string> = {
  NOT_REQUESTED: "Chưa có yêu cầu xóa", WAITING: "Đang chờ các lượt gửi hoàn tất",
  SUBMITTING: "Đang gửi yêu cầu xóa", DELETING: "Đang xử lý yêu cầu xóa", COMPLETED: "Đã xóa bộ nhớ dài hạn",
  FAILED: "Xóa chưa thành công", NEEDS_RECONCILIATION: "Cần kiểm tra kết quả với dịch vụ bộ nhớ",
};

function Mark() {
  return <span className="mark" aria-hidden="true"><i /><b /></span>;
}

function Login({ onLogin, unavailable }: { onLogin: (session: Session) => void; unavailable: boolean }) {
  const [account, setAccount] = useState("an");
  const [password, setPassword] = useState("");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setProblem("");
    try {
      const session = await api<Session>("/auth/login", { method: "POST", body: JSON.stringify({ account, password }) });
      onLogin(session);
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "Đăng nhập chưa thành công.");
    } finally {
      setBusy(false);
    }
  }
  return <main className="welcome">
    <section className="welcome-panel">
      <div className="brand hero-brand"><Mark /> <span>HomeMatch</span></div>
      <div className="welcome-copy"><h1>Tìm nơi hợp với mình.</h1>
        <p>Trò chuyện về nơi bạn muốn ở, rồi điều chỉnh nhu cầu trong hồ sơ của mình.</p></div>
      <form className="login" onSubmit={submit}>
        <h2>Đăng nhập</h2>
        <label>Tài khoản<select value={account} onChange={event => setAccount(event.target.value)}>
          <option value="an">An</option><option value="binh">Bình</option></select></label>
        <label>Mật khẩu<input type="password" value={password} onChange={event => setPassword(event.target.value)}
          autoComplete="current-password" placeholder="Nhập mật khẩu" required /></label>
        {(problem || unavailable) && <p className="alert" role="alert">{problem || "Chưa kết nối được HomeMatch."}</p>}
        <button className="button primary" disabled={busy}>{busy ? "Đang đăng nhập…" : "Đăng nhập"}</button>
        <p className="subdued">Tài khoản thử nghiệm local · Mật khẩu mặc định: <code>homematch-demo</code></p>
      </form>
    </section>
  </main>;
}

function Dashboard({ session, onLogout }: { session: Session; onLogout: () => void }) {
  const client = useQueryClient();
  const [selected, setSelected] = useState("");
  const [scope, setScope] = useState<ViewScope>("EFFECTIVE");
  const [composer, setComposer] = useState("");
  const [turn, setTurn] = useState<Draft | null>(null);
  const [run, setRun] = useState<{ thread: string; id: string; requestId: string } | null>(null);
  const [streamText, setStreamText] = useState("");
  const [notice, setNotice] = useState("");
  const [creation, setCreation] = useState(false);
  const [view, setView] = useState<"chat" | "history" | "privacy">("chat");
  const [retry, setRetry] = useState<Draft | null>(null);
  const [busyPrivacy, setBusyPrivacy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [restoreDraft, setRestoreDraft] = useState<{ search: string; revisionId: string; id: string; versions: Versions } | null>(null);
  const [restoring, setRestoring] = useState(false);
  const [compactPanel, setCompactPanel] = useState(false);
  const busy = useRef(false);
  const bottom = useRef<HTMLDivElement>(null);
  const composerRef = useRef<HTMLTextAreaElement>(null);

  const account = session.account;
  const localKey = "homematch-active-request:" + account;
  const selectedKey = "homematch-selected-thread:" + account;
  const conversations = useQuery({
    queryKey: ["conversations", account], queryFn: () => api<{ conversations: Conversation[] }>("/conversations"),
  });
  const available = conversations.data?.conversations ?? [];
  const threadId = selected || available[0]?.id || "";
  const thread = useQuery({
    queryKey: ["thread", account, threadId], queryFn: () => api<Thread>("/conversations/" + threadId), enabled: !!threadId,
    refetchInterval: query => query.state.data?.active_run_id ? 900 : false,
  });
  const search = thread.data?.search_id ?? available.find(entry => entry.id === threadId)?.search_id;
  const profile = useQuery({
    queryKey: ["profile", account, search, scope],
    queryFn: () => api<Profile>("/preferences?scope=" + scope + "&search_id=" + search), enabled: !!search,
  });
  const fields = useQuery({
    queryKey: ["fields", account], queryFn: () => api<{ fields: Field[] }>("/preferences/catalog"),
  }).data?.fields ?? [];
  const history = useQuery({
    queryKey: ["history", account, search], queryFn: () => api<{ revisions: Revision[] }>("/preferences/revisions?search_id=" + search),
    enabled: !!search && view === "history",
  });
  const privacy = useQuery({
    queryKey: ["privacy", account], queryFn: () => api<Privacy>("/privacy"), enabled: view === "privacy",
    refetchInterval: query => ["WAITING", "SUBMITTING", "DELETING"].includes(query.state.data?.deletion.status ?? "") ? 1500 : false,
  });

  useEffect(() => {
    const lastThread = sessionStorage.getItem(selectedKey);
    if (lastThread) setSelected(lastThread);
    const value = sessionStorage.getItem(localKey);
    if (!value) return;
    let draft: Draft;
    try { draft = JSON.parse(value); } catch { sessionStorage.removeItem(localKey); return; }
    let disposed = false;
    api<Run>("/conversations/" + draft.threadId + "/runs/by-request/" + draft.requestId).then(status => {
      if (disposed) return;
      if (status.status === "RUNNING") setRun({ thread: draft.threadId, id: status.run_id, requestId: draft.requestId });
      if (status.result?.receipts?.some(receipt => receipt.status === "SUCCESS")) setNotice("Đã cập nhật hồ sơ.");
      sessionStorage.removeItem(localKey);
      void client.invalidateQueries({ queryKey: ["thread", account, draft.threadId] });
      void client.invalidateQueries({ queryKey: ["profile", account] });
    }).catch(() => {
      if (!disposed) setRetry(draft);
    });
    return () => { disposed = true; };
  }, [account, client, localKey, selectedKey]);

  const activeDraft = turn?.threadId === threadId ? turn : null;
  const matchedRun = run?.thread === threadId && (!activeDraft || activeDraft.requestId === run.requestId) ? run : null;
  const runId = matchedRun?.id ?? (activeDraft ? null : thread.data?.active_run_id);
  const liveStatus = useQuery({
    queryKey: ["run", account, runId], queryFn: () => api<Run>("/runs/" + runId),
    enabled: !!runId && !turn,
    refetchInterval: query => query.state.data?.status === "RUNNING" ? 800 : false,
  });
  const waiting = turn?.threadId === threadId || !!runId &&
    (!liveStatus.data || liveStatus.data.status === "RUNNING");

  useEffect(() => {
    if (!liveStatus.data || liveStatus.data.status === "RUNNING") return;
    void client.invalidateQueries({ queryKey: ["thread", account, threadId] });
    void client.invalidateQueries({ queryKey: ["profile", account] });
  }, [liveStatus.data, client, account, threadId]);

  useEffect(() => { bottom.current?.scrollIntoView({ block: "end" }); }, [thread.data?.messages.length, streamText, waiting]);

  function selectThread(id: string) {
    sessionStorage.setItem(selectedKey, id);
    setSelected(id);
    setNotice("");
    setView("chat");
    setCompactPanel(false);
  }

  function refreshProfile() {
    void client.invalidateQueries({ queryKey: ["profile", account] });
    void client.invalidateQueries({ queryKey: ["history", account] });
  }

  function saved(receipt: Receipt, targetScope?: Scope) {
    if (receipt.snapshot && search) {
      client.setQueryData(["profile", account, search, "EFFECTIVE"], receipt.snapshot);
    }
    if (targetScope) setScope(targetScope);
    refreshProfile();
    setNotice(receipt.status === "NO_CHANGE" ? "Hồ sơ đã có giá trị này." : "Đã cập nhật hồ sơ.");
  }

  async function newConversation(sameSearch = false) {
    if (creation) return;
    setCreation(true);
    setNotice("");
    try {
      const created = await api<Conversation>("/conversations", { method: "POST", body: JSON.stringify({
        title: sameSearch ? "Trò chuyện tiếp" : "Đợt tìm nhà mới",
        ...(sameSearch && search ? { search_id: search } : {}),
      }) });
      void client.invalidateQueries({ queryKey: ["conversations", account] });
      selectThread(created.id);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Chưa tạo được cuộc trò chuyện.");
    } finally {
      setCreation(false);
    }
  }

  async function send(draft: Draft) {
    if (busy.current) return;
    busy.current = true;
    setTurn(draft);
    setRun(null);
    setRetry(null);
    setStreamText("");
    setNotice("");
    sessionStorage.setItem(localKey, JSON.stringify(draft));
    let terminal = false;
    try {
      const response = await fetch("/api/v1/conversations/" + draft.threadId + "/messages:stream", {
        method: "POST", headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
        body: JSON.stringify({ request_id: draft.requestId, content: draft.content }),
      });
      await consumeEvents(response, event => {
        setRun({ thread: draft.threadId, id: event.run_id, requestId: draft.requestId });
        if (event.type === "profile.updated" && event.receipt) {
          refreshProfile();
          setNotice("Đã cập nhật hồ sơ.");
        }
        if (event.type === "message.delta" && event.text) setStreamText(value => value + event.text);
        if (["message.completed", "run.failed", "run.cancelled"].includes(event.type)) {
          terminal = true;
          if (event.type === "run.failed") {
            setNotice(event.result?.receipts?.some(receipt => receipt.status === "SUCCESS")
              ? "Đã cập nhật hồ sơ. Lượt chat kết thúc sớm." : "Lượt chat kết thúc sớm. Bạn có thể thử lại.");
          }
          if (event.type === "run.cancelled") setNotice("Đã dừng lượt chat.");
        }
      });
      if (!terminal) throw new Error("Luồng phản hồi bị gián đoạn.");
      sessionStorage.removeItem(localKey);
    } catch (error) {
      try {
        const recovered = await api<Run>("/conversations/" + draft.threadId + "/runs/by-request/" + draft.requestId);
        setRun({ thread: draft.threadId, id: recovered.run_id, requestId: draft.requestId });
        sessionStorage.removeItem(localKey);
        if (recovered.result?.receipts?.some(receipt => receipt.status === "SUCCESS")) setNotice("Đã cập nhật hồ sơ.");
      } catch {
        setRetry(draft);
        setNotice(error instanceof Error ? error.message : "Kết nối bị gián đoạn.");
      }
    } finally {
      await client.invalidateQueries({ queryKey: ["thread", account, draft.threadId] });
      refreshProfile();
      setTurn(null);
      setStreamText("");
      busy.current = false;
    }
  }

  function submitChat(event: FormEvent) {
    event.preventDefault();
    if (!threadId || !composer.trim() || waiting || retry?.threadId === threadId || busy.current) return;
    const content = composer.trim();
    setComposer("");
    void send({ requestId: crypto.randomUUID(), content, threadId });
  }

  async function stop() {
    try {
      let id = runId;
      if (!id && activeDraft) {
        for (let attempt = 0; attempt < 6; attempt++) {
          try {
            const accepted = await api<Run>("/conversations/" + activeDraft.threadId
              + "/runs/by-request/" + activeDraft.requestId);
            id = accepted.run_id;
            break;
          } catch (error) {
            if (!(error instanceof ApiError) || error.httpStatus !== 404) throw error;
            await new Promise(resolve => setTimeout(resolve, 100));
          }
        }
      }
      if (!id && activeDraft) {
        setNotice("Lượt chat đang khởi động. Hãy thử dừng lại.");
        return;
      }
      if (!id) return;
      const stopped = await api<Run>("/runs/" + id + ":cancel", { method: "POST" });
      if (stopped.status === "CANCELLED") {
        setNotice(stopped.result?.receipts?.some(receipt => receipt.status === "SUCCESS")
          ? "Đã dừng. Hồ sơ đã lưu các thay đổi hoàn tất." : "Đã dừng lượt chat.");
      } else if (stopped.status === "COMPLETED") {
        setNotice("Lượt chat đã hoàn tất.");
      } else {
        setNotice("Lượt chat đã kết thúc.");
      }
      void client.invalidateQueries({ queryKey: ["thread", account, threadId] });
      refreshProfile();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Chưa dừng được lượt chat.");
    }
  }

  async function restore(revision: Revision) {
    if (restoring || !search || !profile.data) return;
    setRestoring(true);
    setNotice("");
    try {
      const pending = restoreDraft?.search === search && restoreDraft.revisionId === revision.id ? restoreDraft : {
        search, revisionId: revision.id, id: crypto.randomUUID(), versions: profile.data.versions,
      };
      setRestoreDraft(pending);
      const receipt = await api<Receipt>("/preferences:restore?search_id=" + search, {
        method: "POST", body: JSON.stringify({
          revision_id: pending.revisionId, expected_versions: pending.versions, operation_id: pending.id,
        }),
      });
      setRestoreDraft(null);
      saved(receipt);
    } catch (error) {
      if (error instanceof ApiError && error.httpStatus < 500) setRestoreDraft(null);
      setNotice(error instanceof ApiError && error.httpStatus === 409
        ? "Hồ sơ đã thay đổi. Kiểm tra phiên bản mới trước khi khôi phục." : "Chưa xác nhận được lượt khôi phục.");
      refreshProfile();
    } finally {
      setRestoring(false);
    }
  }

  async function changePrivacy(enabled?: boolean) {
    if (busyPrivacy) return;
    setBusyPrivacy(true);
    try {
      if (enabled === undefined) await api("/memory/long-term", { method: "DELETE" });
      else await api("/privacy", { method: "PATCH", body: JSON.stringify({ memory_enabled: enabled }) });
      setConfirmDelete(false);
      await privacy.refetch();
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Chưa thay đổi được cài đặt.");
    } finally {
      setBusyPrivacy(false);
    }
  }

  const messages = thread.data?.messages ?? [];
  return <div className="workspace">
    <aside className="rail">
      <div className="brand"><Mark /><span>HomeMatch</span></div>
      <button className="button new-thread" onClick={() => void newConversation()} disabled={creation}><span aria-hidden="true">+</span> Đợt tìm mới</button>
      <nav aria-label="Cuộc trò chuyện" className="thread-list">
        <h2>Cuộc trò chuyện</h2>
        {conversations.isError && <p>Chưa tải được danh sách.</p>}
        {available.map(entry => <button className={entry.id === threadId && view === "chat" ? "selected" : ""}
          key={entry.id} onClick={() => selectThread(entry.id)}><span aria-hidden="true">○</span>{entry.title}</button>)}
      </nav>
      <div className="rail-bottom">
        <button className={"rail-link " + (view === "privacy" ? "selected" : "")}
          onClick={() => { setView("privacy"); setNotice(""); }}>Cài đặt bộ nhớ</button>
        <div className="account"><span className="avatar">{account[0].toUpperCase()}</span>
          <span>{account === "an" ? "An" : "Bình"}<small>{session.model_mode === "live" ? "Local · Model kết nối" : "Local · Chế độ thử nghiệm"}</small></span>
          <button className="text-button" onClick={onLogout}>Thoát</button></div>
      </div>
    </aside>
    <main className="main-panel">
      <header className="main-heading">
        <div><h1>{view === "privacy" ? "Cài đặt bộ nhớ" : view === "history" ? "Lịch sử thay đổi" : "Tìm nhà của bạn"}</h1>
          {view === "chat" && <p>Chia sẻ nhu cầu để HomeMatch ghi vào hồ sơ.</p>}</div>
        <div className="header-actions">
          {view !== "chat" ? <button className="button secondary" onClick={() => setView("chat")}>Về trò chuyện</button>
            : <>
              {search && <button className="text-button continue" onClick={() => void newConversation(true)}
                disabled={creation}>Trò chuyện mới cùng đợt</button>}
              <button className="button secondary mobile-profile" aria-expanded={compactPanel}
                onClick={() => setCompactPanel(!compactPanel)}>{compactPanel ? "Ẩn hồ sơ" : "Hồ sơ"}</button>
            </>}
        </div>
      </header>
      {notice && <p className="notice" role="status">{notice}</p>}
      {view === "chat" && <>
        <section className="chat-feed" aria-label="Tin nhắn" aria-live="polite">
          {!messages.length && !turn && <div className="chat-empty">
            <Mark /><h2>Bạn đang tìm nơi ở thế nào?</h2>
            <p>{threadId ? "Bạn có thể bắt đầu với ngân sách, khu vực hoặc loại nhà." : "Tạo một đợt tìm mới để bắt đầu."}</p>
            {threadId ? <div className="suggestions">{modelExamples.map(example =>
              <button key={example} onClick={() => { setComposer(example); composerRef.current?.focus(); }}>{example}</button>
            )}</div> : <button className="button primary" onClick={() => void newConversation()} disabled={creation}>Bắt đầu đợt tìm</button>}
          </div>}
          {messages.map(message => <article key={message.id} className={"message " + message.role}>
            <span className="message-by">{message.role === "user" ? "Bạn" : "HomeMatch"}</span><p>{message.text}</p>
          </article>)}
          {turn?.threadId === threadId && messages[messages.length - 1]?.text !== turn.content &&
            <article className="message user"><span className="message-by">Bạn</span><p>{turn.content}</p></article>}
          {(waiting || (turn?.threadId === threadId && streamText)) && <article className="message assistant">
            <span className="message-by">HomeMatch</span><p>{streamText || "Đang xử lý…"}</p></article>}
          <div ref={bottom} />
        </section>
        <form className="composer" onSubmit={submitChat}>
          {retry?.threadId === threadId && <div className="retry">
            <span>Tin nhắn đang chờ xác nhận.</span>
            <button type="button" className="button secondary" onClick={() => void send(retry)}>Kết nối lại</button>
          </div>}
          <div className="composer-line">
            <textarea ref={composerRef} aria-label="Nhu cầu thuê nhà" placeholder="Nhập nhu cầu thuê nhà…"
              maxLength={4000} rows={2} value={composer} onChange={event => setComposer(event.target.value)} disabled={!threadId} />
            {waiting ? <button className="button secondary" type="button" onClick={() => void stop()}>Dừng</button>
              : <button className="button primary" disabled={!threadId || !composer.trim() || retry?.threadId === threadId}>Gửi</button>}
          </div>
        </form>
      </>}
      {view === "history" && <section className="settings-view history" aria-label="Lịch sử">
        <p className="subdued">Khôi phục dùng giá trị trước lượt đã chọn và tạo một thay đổi mới.</p>
        {history.isError && <p role="alert">Chưa tải được lịch sử.</p>}
        {history.data?.revisions.length === 0 && <p>Hồ sơ chưa có thay đổi.</p>}
        {history.data?.revisions.map(revision => <article className="revision" key={revision.id}>
          <div><strong>{revision.scope === "PERSISTENT" ? "Mặc định" : "Đợt tìm này"} · v{revision.version}</strong>
            <p className="subdued">{new Date(revision.timestamp * 1000).toLocaleString("vi-VN")}</p>
            <ul>{revision.changes.map(change => {
              const field = fields.find(field => field.key === change.field);
              return <li key={change.field}>{field?.label ?? "Ghi chú cần làm rõ"}: {field
                ? formatValue(change.new ?? undefined, field, fields) : "Đã thay đổi"}</li>;
            })}</ul>
          </div><button className="button secondary" disabled={restoring || !profile.data
            || Boolean(restoreDraft && restoreDraft.search === search && restoreDraft.revisionId !== revision.id)}
            onClick={() => void restore(revision)}>{restoreDraft && restoreDraft.search === search && restoreDraft.revisionId === revision.id
              ? "Xác nhận lại khôi phục" : "Khôi phục"}</button>
        </article>)}
      </section>}
      {view === "privacy" && <section className="settings-view" aria-label="Bộ nhớ">
        <h2>Bộ nhớ dài hạn</h2>
        <p>Cho phép dùng bối cảnh từ cuộc trò chuyện trước. Hồ sơ nhu cầu và lịch sử chat hiển thị trong ứng dụng.</p>
        {privacy.isError && <p role="alert">Chưa tải được cài đặt bộ nhớ.</p>}
        {privacy.data && <>
          {privacy.data.provider === "offline" && <p className="subdued">Chưa kết nối dịch vụ bộ nhớ.</p>}
          {privacy.data.provider === "graphiti" && <p className="subdued">
            Bộ nhớ lưu trên máy này. Khi bật, nội dung cần xử lý được gửi tới Gemini.
          </p>}
          <label className="check"><input type="checkbox" checked={privacy.data.memory_enabled} disabled={busyPrivacy
            || !["NOT_REQUESTED", "COMPLETED"].includes(privacy.data.deletion.status)}
            onChange={event => void changePrivacy(event.target.checked)} />Bật bộ nhớ dài hạn</label>
          <hr />
          <h3>{privacy.data.provider === "graphiti" ? "Xóa bộ nhớ trên máy này" : "Xóa bộ nhớ dài hạn"}</h3>
          <p role="status">{deletionLabels[privacy.data.deletion.status] ?? privacy.data.deletion.status}</p>
          {!confirmDelete ? <button className="button danger" disabled={busyPrivacy
            || !["NOT_REQUESTED", "COMPLETED", "FAILED"].includes(privacy.data.deletion.status)}
            onClick={() => setConfirmDelete(true)}>Xóa bộ nhớ dài hạn</button>
            : <div className="panel-actions">
              <button className="button secondary" onClick={() => setConfirmDelete(false)}>Hủy</button>
              <button className="button danger" disabled={busyPrivacy} onClick={() => void changePrivacy()}>Xác nhận xóa</button>
            </div>}
        </>}
      </section>}
    </main>
    <div className={"profile-shell" + (compactPanel ? " show-profile" : "")}>
      <ProfilePanel key={account + "/" + search} profile={profile.data} fields={fields} scope={scope} onScope={setScope}
        search={search} onSave={saved} onHistory={() => { setView("history"); setCompactPanel(false); setNotice(""); }} />
    </div>
  </div>;
}

function SessionGate() {
  const client = useQueryClient();
  const session = useQuery({ queryKey: ["session"], queryFn: () => api<Session>("/auth/session"), retry: false });
  if (session.isPending) return <main className="loading"><Mark /> <p>Đang mở HomeMatch…</p></main>;
  if (!session.data) return <Login onLogin={data => {
    client.setQueryData(["session"], data);
    void client.invalidateQueries({ queryKey: ["session"] });
  }} unavailable={session.error instanceof ApiError && session.error.httpStatus >= 500} />;
  return <Dashboard key={session.data.account} session={session.data} onLogout={() => {
    void api("/auth/logout", { method: "POST" }).then(() => {
      client.removeQueries({ predicate: query => query.queryKey[0] !== "session" });
      client.setQueryData(["session"], null);
    }).catch(() => void client.invalidateQueries({ queryKey: ["session"] }));
  }} />;
}

export default function Workspace() {
  const [client] = useState(() => new QueryClient({ defaultOptions: { queries: { staleTime: 3000, retry: false } } }));
  return <QueryClientProvider client={client}><SessionGate /></QueryClientProvider>;
}
