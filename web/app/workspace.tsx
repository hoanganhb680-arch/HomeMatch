"use client";

import { QueryClient, QueryClientProvider, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { AquaDialog } from "./aqua-dialog";
import { ApiError, api, sessionChangedEvent, type Conversation, type Field, type Profile, type Receipt, type Scope, type Thread, type ViewScope } from "./contracts";
import { ConversationPane } from "./conversation-pane";
import ProfilePanel from "./profile";
import { HistoryPanel, MemorySettings } from "./settings";
import { useChat } from "./use-chat";

type Session = { account: string; model_mode?: string };
type View = "chat" | "history" | "privacy" | "review" | "defaults";

export function Mark() {
  return <span className="mark" aria-hidden="true"><i /><b /></span>;
}

function Login({ onLogin, unavailable }: { onLogin: (session: Session) => void; unavailable: boolean }) {
  const [account, setAccount] = useState("an");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setProblem("");
    try {
      const session = await api<Session>("/auth/login", { method: "POST", body: JSON.stringify({ account, password }) });
      onLogin(session);
    } catch {
      setProblem("Chưa đăng nhập được. Kiểm tra mật khẩu hoặc thử lại sau.");
    } finally {
      setBusy(false);
      submitting.current = false;
    }
  }
  return <main className="welcome">
    <section className="welcome-panel">
      <div className="brand hero-brand"><Mark /> <span>HomeMatch</span></div>
      <div className="welcome-copy"><h1>Tìm nơi hợp với mình</h1>
        <p>Trò chuyện về nơi bạn muốn ở và điều chỉnh nhu cầu bất cứ lúc nào.</p></div>
      <form className="login" onSubmit={submit}>
        <h2>Đăng nhập</h2>
        <label>Tài khoản<select value={account} onChange={event => setAccount(event.target.value)} autoComplete="username">
          <option value="an">An</option><option value="binh">Bình</option></select></label>
        <label htmlFor="login-password">Mật khẩu</label>
        <div className="password-field">
          <input id="login-password" type={showPassword ? "text" : "password"} value={password}
            onChange={event => setPassword(event.target.value)} autoComplete="current-password" required />
          <button className="text-button" type="button" onClick={() => setShowPassword(!showPassword)}>
            {showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
          </button>
        </div>
        {(problem || unavailable) && <p className="alert" role="alert">{problem || "Chưa kết nối được HomeMatch."}</p>}
        <button className="button primary" disabled={busy}>{busy ? "Đang đăng nhập…" : "Đăng nhập"}</button>
        {process.env.NEXT_PUBLIC_HOMEMATCH_FIXTURE === "1" && <p className="subdued">Tài khoản thử nghiệm local · Mật khẩu <code>homematch-demo</code></p>}
      </form>
    </section>
  </main>;
}

function titleDate(timestamp: number) {
  if (!timestamp) return "";
  return new Date(timestamp * 1000).toLocaleDateString("vi-VN", { day: "numeric", month: "numeric", year: "numeric" });
}

function groupConversations(threads: Conversation[]) {
  const groups = new Map<string, { id: string; title: string; date: number; threads: Conversation[] }>();
  for (const thread of threads) {
    const existing = groups.get(thread.search_id);
    if (existing) existing.threads.push(thread);
    else groups.set(thread.search_id, {
      id: thread.search_id, title: thread.search_title || "Lần tìm nhà",
      date: thread.search_created_at || thread.created_at, threads: [thread],
    });
  }
  return [...groups.values()].sort((first, second) => second.date - first.date || second.id.localeCompare(first.id));
}

function Dashboard({ session, onLogout }: { session: Session; onLogout: () => void }) {
  const client = useQueryClient();
  const [selected, setSelected] = useState("");
  const [scope, setScope] = useState<ViewScope>("EFFECTIVE");
  const [creation, setCreation] = useState(false);
  const [focusThread, setFocusThread] = useState("");
  const [creationProblem, setCreationProblem] = useState("");
  const [view, setView] = useState<View>("chat");
  const [drawer, setDrawer] = useState<"navigation" | "profile" | null>(null);
  const [desktop, setDesktop] = useState(false);
  const createBusy = useRef(false);
  const navigation = useRef(0);
  const account = session.account;
  const selectedKey = "homematch-selected-thread:" + account;
  const conversations = useQuery({
    queryKey: ["conversations", account], queryFn: () => api<{ conversations: Conversation[] }>("/conversations", { expectedAccount: account }),
  });
  const available = conversations.data?.conversations ?? [];
  const threadId = selected || available[0]?.id || "";
  const thread = useQuery({
    queryKey: ["thread", account, threadId], queryFn: () => api<Thread>("/conversations/" + threadId, { expectedAccount: account }), enabled: !!threadId, staleTime: 0,
  });
  const entry = available.find(candidate => candidate.id === threadId);
  const search = thread.data?.search_id ?? entry?.search_id;
  const activeGroup = available.filter(candidate => candidate.search_id === search);
  const editing = view === "review" || view === "defaults";
  const management = view === "privacy" || view === "history";
  const effective = useQuery({
    queryKey: ["profile", account, search, "EFFECTIVE"],
    queryFn: () => api<Profile>("/preferences?scope=EFFECTIVE&search_id=" + search, { expectedAccount: account }),
    enabled: !!search,
  });
  const chosenScope = view === "defaults" ? "PERSISTENT" : scope;
  const scoped = useQuery({
    queryKey: ["profile", account, search, chosenScope === "EFFECTIVE" ? "EFFECTIVE" : chosenScope],
    queryFn: () => api<Profile>("/preferences?scope=" + chosenScope + "&search_id=" + search, { expectedAccount: account }),
    enabled: !!search && editing && chosenScope !== "EFFECTIVE",
  });
  const fields = useQuery({
    queryKey: ["fields", account], queryFn: () => api<{ fields: Field[] }>("/preferences/catalog", { expectedAccount: account }),
  });
  const selectedProfile = editing && chosenScope !== "EFFECTIVE" ? scoped : effective;

  useEffect(() => {
    const query = window.matchMedia("(min-width: 1200px)");
    function update() {
      setDesktop(query.matches);
      setDrawer(previous => query.matches ? null : previous);
    }
    update();
    query.addEventListener("change", update);
    const lastThread = sessionStorage.getItem(selectedKey);
    if (lastThread) setSelected(lastThread);
    return () => query.removeEventListener("change", update);
  }, [selectedKey]);

  useEffect(() => {
    if (selected && conversations.data && !conversations.data.conversations.some(candidate => candidate.id === selected)) {
      setSelected("");
      sessionStorage.removeItem(selectedKey);
    }
  }, [conversations.data, selected, selectedKey]);

  function refreshSearch(target: string, persistent: boolean) {
    const key = persistent ? ["profile", account] : ["profile", account, target];
    void client.invalidateQueries({ queryKey: key });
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

  const chat = useChat(account, threadId, search, thread.data, reconcile);

  function selectThread(id: string, focus = false) {
    setFocusThread(focus ? id : "");
    navigation.current++;
    sessionStorage.setItem(selectedKey, id);
    setSelected(id);
    setScope("EFFECTIVE");
    setView("chat");
    setDrawer(null);
    setCreationProblem("");
  }

  function openView(next: View) {
    navigation.current++;
    setScope(next === "defaults" ? "PERSISTENT" : "EFFECTIVE");
    setView(next);
    setDrawer(null);
    setCreationProblem("");
  }

  async function newConversation(sameSearch = false) {
    if (createBusy.current || (sameSearch && !search)) return;
    createBusy.current = true;
    const navigationAtStart = navigation.current;
    setCreation(true);
    setCreationProblem("");
    try {
      await client.cancelQueries({ queryKey: ["conversations", account] });
      const created = await api<Conversation>("/conversations", { expectedAccount: account, method: "POST", body: JSON.stringify({
        title: sameSearch ? "Trò chuyện " + (activeGroup.length + 1) : "Trò chuyện đầu tiên",
        ...(sameSearch ? { search_id: search } : { search_title: "Lần tìm " + (groupConversations(available).length + 1) }),
      }) });
      client.setQueryData<{ conversations: Conversation[] }>(["conversations", account], previous => ({
        conversations: [created, ...(previous?.conversations ?? []).filter(candidate => candidate.id !== created.id)],
      }));
      if (navigation.current === navigationAtStart) selectThread(created.id, true);
      void client.invalidateQueries({ queryKey: ["conversations", account] });
      return created;
    } catch {
      await conversations.refetch();
      setCreationProblem("Chưa xác nhận được lần tạo. Kiểm tra danh sách trước khi thử lại.");
    } finally {
      createBusy.current = false;
      setCreation(false);
    }
  }

  const label = view === "privacy" ? "Cài đặt bộ nhớ" : view === "history" ? "Lịch sử thay đổi" : "Tìm nhà của bạn";
  const hasList = !!conversations.data;
  const showInlineProfile = desktop && !management;
  const showProfile = !!search && !management;
  const showMain = !desktop || !editing;

  return <div className={"workspace" + (!showProfile ? " no-profile" : "") +
    (management ? " manage" : "") + (desktop && editing ? " reviewing" : "")}>
    <header className="topbar">
      <div className="brand"><Mark /><span>HomeMatch</span></div>
      <div className="topbar-actions">
        <button className="button secondary" aria-haspopup="dialog" aria-expanded={drawer === "navigation"}
          onClick={() => setDrawer("navigation")}>Lần tìm</button>
        {showProfile && <button className="button secondary" aria-haspopup="dialog" aria-expanded={drawer === "profile" || editing}
          onClick={() => setDrawer("profile")}>Nhu cầu</button>}
      </div>
    </header>
    <aside className="compact-rail" aria-label="Điều hướng">
      <span className="rail-brand" title="HomeMatch"><Mark /></span>
      <button className="icon-button rail-create" aria-label="Lần tìm mới" title="Lần tìm mới"
        onClick={() => void newConversation()} disabled={creation || !hasList}>
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7"
          strokeLinecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
      </button>
      <button className="icon-button" aria-label="Lần tìm" title="Lần tìm" aria-haspopup="dialog"
        aria-expanded={drawer === "navigation"} onClick={() => setDrawer("navigation")}>
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7"
          strokeLinecap="round" aria-hidden="true"><rect x="3.5" y="5" width="17" height="14" rx="2" /><path d="M9 5v14" /></svg>
      </button>
      <button className="icon-button rail-account" aria-label="Tài khoản và cài đặt" title="Tài khoản và cài đặt"
        aria-haspopup="dialog" onClick={() => setDrawer("navigation")}>
        <span className="avatar" aria-hidden="true">{account[0].toUpperCase()}</span>
      </button>
    </aside>
    <AquaDialog open={drawer === "navigation"} onClose={() => setDrawer(null)}
      className="rail-shell" title="Lần tìm">
      <aside className="rail">
        <div className="brand"><Mark /><span>HomeMatch</span></div>
        <button className="button primary new-thread" onClick={() => void newConversation()} disabled={creation || !hasList}>
          <span aria-hidden="true">+</span> Lần tìm mới
        </button>
        <nav aria-label="Cuộc trò chuyện" className="thread-list">
          <h2>Lần tìm của bạn</h2>
          {conversations.isError && <p role="alert">Chưa tải được danh sách. <button className="text-button"
            onClick={() => void conversations.refetch()}>Thử lại</button></p>}
          {creationProblem && <p role="status">{creationProblem}</p>}
          {groupConversations(available).map(group => <section className="search-group" key={group.id} data-search-id={group.id} aria-label={group.title}>
            <div className="search-group-heading"><h3>{group.title}</h3><span>{titleDate(group.date)}</span></div>
            {group.threads.map(item => <button key={item.id}
              aria-current={item.id === threadId && !management ? "true" : undefined}
              className={item.id === threadId && !management ? "selected" : ""}
              onClick={() => selectThread(item.id)}>{item.title}</button>)}
          </section>)}
        </nav>
        <div className="rail-bottom">
          {search && <button className={"rail-link " + (view === "defaults" ? "selected" : "")}
            onClick={() => openView("defaults")}>Mặc định lâu dài</button>}
          <button className={"rail-link " + (view === "privacy" ? "selected" : "")}
            onClick={() => openView("privacy")}>Cài đặt bộ nhớ</button>
          <div className="account"><span className="avatar" aria-hidden="true">{account[0].toUpperCase()}</span>
            <span>{account === "an" ? "An" : "Bình"}<small>{session.model_mode === "live" ? "Local" : "Bản thử nghiệm"}</small></span>
            <button className="text-button" onClick={onLogout}>Thoát</button>
          </div>
        </div>
      </aside>
    </AquaDialog>
    <main className="main-panel" hidden={!showMain}>
      <header className="main-heading">
        <div>
          <h1>{label}</h1>
          {!management && entry && <p>{entry.search_title || "Lần tìm nhà"} · {entry.title}</p>}
        </div>
        <div className="header-actions">
          {management ? <button className="button secondary" onClick={() => openView("chat")}>Về trò chuyện</button>
            : search && <button className="button secondary continue" onClick={() => void newConversation(true)} disabled={creation}>
              Trò chuyện mới cùng lần tìm
            </button>}
        </div>
      </header>
      <ConversationPane account={account} threadId={threadId} thread={thread.data} chat={chat} onReview={() => openView("review")}
        problem={creationProblem} threadError={thread.isError} onRetryThread={() => void thread.refetch()}
        loading={!hasList && !conversations.isError || !!threadId && thread.isPending}
        hidden={management} focusThread={focusThread} creation={creation} canCreate={hasList} onFirstMessage={async content => {
          const created = await newConversation();
          return !!created && chat.submitTo(created.id, created.search_id, content);
        }} />
      {view === "history" && search && <HistoryPanel key={search} account={account} search={search} fields={fields.data?.fields ?? []}
        onSave={(receipt, target) => reconcile(receipt, target)} />}
      {view === "privacy" && <MemorySettings account={account} />}
    </main>
    {showProfile && <AquaDialog inline={showInlineProfile} open={showInlineProfile || drawer === "profile" || editing}
      className={"profile-shell" + (desktop && editing ? " detail-in-main" : "")}
      title={view === "review" ? "Xem lại nhu cầu" : view === "defaults" ? "Mặc định lâu dài" : "Nhu cầu"}
      onClose={() => {
        if (editing) { setScope("EFFECTIVE"); setView("chat"); }
        setDrawer(null);
      }}>
      {editing && desktop && <button className="button secondary profile-back" onClick={() => openView("chat")}>Về trò chuyện</button>}
      {selectedProfile.isError || fields.isError
        ? <p role="alert">Chưa tải được nhu cầu. <button className="text-button" onClick={() => {
          void selectedProfile.refetch(); void fields.refetch();
        }}>Thử lại</button></p>
        : <ProfilePanel key={account + "/" + search} profile={selectedProfile.data} fields={fields.data?.fields ?? []}
          scope={chosenScope} onScope={setScope} search={search} account={account}
          mode={view === "defaults" ? "defaults" : editing ? "review" : "summary"} inSheet={!desktop}
          onSave={(receipt, targetScope, targetSearch) => reconcile(receipt, targetSearch, targetScope)}
          onHistory={() => openView("history")} onReview={() => openView("review")} />}
    </AquaDialog>}
  </div>;
}

function SessionGate() {
  const client = useQueryClient();
  const session = useQuery({
    queryKey: ["session"],
    queryFn: async () => {
      try { return await api<Session>("/auth/session"); }
      catch (error) {
        if (error instanceof ApiError && error.httpStatus === 401) return null;
        throw error;
      }
    },
    retry: false,
  });
  const account = session.data?.account;
  const previousAccount = useRef<string | undefined>(undefined);
  useEffect(() => {
    const previous = previousAccount.current;
    if (previous && previous !== account) {
      client.removeQueries({ predicate: query => query.queryKey[1] === previous });
    }
    previousAccount.current = account;
  }, [account, client]);
  useEffect(() => {
    function syncSession() { void client.invalidateQueries({ queryKey: ["session"] }); }
    window.addEventListener(sessionChangedEvent, syncSession);
    return () => window.removeEventListener(sessionChangedEvent, syncSession);
  }, [client]);
  if (session.isPending) return <main className="loading"><Mark /> <p>Đang mở HomeMatch…</p></main>;
  if (!session.data) return <Login onLogin={data => {
    client.setQueryData(["session"], data);
    void client.invalidateQueries({ queryKey: ["session"] });
  }} unavailable={session.isError} />;
  const activeSession = session.data;
  return <Dashboard key={activeSession.account} session={activeSession} onLogout={() => {
    void api("/auth/logout", { method: "POST", expectedAccount: activeSession.account }).then(() => {
      client.removeQueries({ predicate: query => query.queryKey[0] !== "session" });
      client.setQueryData(["session"], null);
    }).catch(() => void client.invalidateQueries({ queryKey: ["session"] }));
  }} />;
}

export default function Workspace() {
  const [client] = useState(() => new QueryClient({ defaultOptions: { queries: { staleTime: 3000, retry: false } } }));
  return <QueryClientProvider client={client}><SessionGate /></QueryClientProvider>;
}
