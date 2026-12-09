"use client";

import { QueryClient, QueryClientProvider, useQuery, useQueryClient } from "@tanstack/react-query";
import { useDeferredValue, useEffect, useRef, useState, type FormEvent } from "react";
import { AquaDialog } from "./aqua-dialog";
import { ApiError, api, sessionChangedEvent, type Conversation, type Field, type Profile, type Receipt, type Scope, type Thread, type ViewScope } from "./contracts";
import { ConversationPane } from "./conversation-pane";
import ProfilePanel from "./profile";
import { ManualAssessmentPanel } from "./manual-assessment";
import { MapIcon, ResearchMapPanel, ResearchReport } from "./research-preview";
import { advancePreview, beginPreview, type PreviewRun } from "./research-preview-data";
import { HistoryPanel, MemorySettings } from "./settings";
import { useChat } from "./use-chat";

type Session = { account: string; model_mode?: string };
type Panel = "navigation" | "profile";

type View = "chat" | "history" | "privacy" | "review" | "defaults" | "assessment" | "research";

export function Mark() {
  return <span className="mark" aria-hidden="true"><i /><b /></span>;
}

const glyphPaths = {
  chat: "M5 5.5h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-8l-5 3v-3H5a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2Z",
  search: "m16 16 4 4m-2.5-8.5a6 6 0 1 1-12 0 6 6 0 0 1 12 0Z",
  memory: "M7 18a3 3 0 0 1-3-3V9a3 3 0 0 1 3-3h10a3 3 0 0 1 3 3v6a3 3 0 0 1-3 3ZM9 9v6m6-6v6M2 10h2m16 0h2M2 14h2m16 0h2",
  create: "M11 5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-6m1-9a2 2 0 0 0-3 0l-7 7-1 4 4-1 7-7a2 2 0 0 0 0-3Z",
} as const;

function WorkspaceGlyph({ name }: { name: keyof typeof glyphPaths }) {
  return <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.6"
    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={glyphPaths[name]} /></svg>;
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
  return new Intl.DateTimeFormat("vi-VN", {
    day: "numeric", month: "numeric", year: "numeric", hour: "2-digit", minute: "2-digit",
  }).format(timestamp * 1000);
}

function Dashboard({ session, onLogout }: { session: Session; onLogout: () => void }) {
  const client = useQueryClient();
  const [selected, setSelected] = useState("");
  const [scope, setScope] = useState<ViewScope>("EFFECTIVE");
  const [creation, setCreation] = useState(false);
  const [focusThread, setFocusThread] = useState("");
  const [creationProblem, setCreationProblem] = useState("");
  const [view, setView] = useState<View>("chat");
  const [drawer, setDrawer] = useState<Panel | null>(null);
  const [closedPanels, setClosedPanels] = useState<Panel[]>([]);
  const [threadFilter, setThreadFilter] = useState("");
  const [researchPreview, setResearchPreview] = useState<PreviewRun | null>(null);
  const [selectedPin, setSelectedPin] = useState<string | null>(null);
  const [pinFocus, setPinFocus] = useState<{ id: string } | null>(null);
  const searchInput = useRef<HTMLInputElement>(null);
  const [desktop, setDesktop] = useState(false);
  const createBusy = useRef(false);
  const navigation = useRef(0);
  const account = session.account;
  const selectedKey = "homematch-selected-thread:" + account;
  const layoutKey = "homematch-panels:" + account;
  const conversations = useQuery({
    queryKey: ["conversations", account], queryFn: () => api<{ conversations: Conversation[] }>("/conversations", { expectedAccount: account }),
  });
  const available = conversations.data?.conversations ?? [];
  const filter = useDeferredValue(threadFilter.trim());
  const matching = useQuery({
    queryKey: ["conversations", account, "search", filter],
    queryFn: ({ signal }) => api<{ conversations: Conversation[] }>(
      "/conversations?" + new URLSearchParams({ q: filter }), { expectedAccount: account, signal }),
    enabled: Boolean(filter),
  });
  const visibleConversations = (filter ? matching.data?.conversations : available) ?? [];
  const threadId = selected || available[0]?.id || "";
  const thread = useQuery({
    queryKey: ["thread", account, threadId], queryFn: () => api<Thread>("/conversations/" + threadId, { expectedAccount: account }), enabled: !!threadId, staleTime: 0,
    refetchInterval: query => query.state.data?.messages.some(m => m.research?.status === "QUEUED" || m.research?.status === "READING") ? 900 : false,
  });
  const entry = available.find(candidate => candidate.id === threadId)
    ?? matching.data?.conversations.find(candidate => candidate.id === threadId);
  const search = thread.data?.search_id ?? entry?.search_id;
  const editing = view === "review" || view === "defaults";
  const inspecting = editing || view === "assessment" || view === "research";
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
  const activeResearch = researchPreview?.threadId === threadId ? researchPreview : null;
  const canPreviewResearch = session.model_mode === "fixture";

  useEffect(() => {
    if (researchPreview?.status !== "running") return;
    const timer = window.setTimeout(() => setResearchPreview(advancePreview), 560);
    return () => window.clearTimeout(timer);
  }, [researchPreview]);

  useEffect(() => {
    const query = window.matchMedia("(min-width: 1200px)");
    function update() {
      setDesktop(query.matches);
      setDrawer(previous => query.matches ? null : previous);
    }
    update();
    query.addEventListener("change", update);
    const layout = sessionStorage.getItem(layoutKey)?.split(",");
    setClosedPanels((["navigation", "profile"] as const).filter(panel => layout?.includes(panel)));
    const lastThread = sessionStorage.getItem(selectedKey);
    if (lastThread) setSelected(lastThread);
    return () => query.removeEventListener("change", update);
  }, [layoutKey, selectedKey]);

  useEffect(() => {
    if (selected && thread.error instanceof ApiError && [403, 404].includes(thread.error.httpStatus)) {
      setSelected("");
      sessionStorage.removeItem(selectedKey);
    }
  }, [selected, selectedKey, thread.error]);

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

  function setPanel(panel: Panel, open: boolean) {
    const next = closedPanels.filter(item => item !== panel);
    if (!open) next.push(panel);
    setClosedPanels(next);
    sessionStorage.setItem(layoutKey, next.join(","));
  }

  function openView(next: View) {
    navigation.current++;
    setScope(next === "defaults" ? "PERSISTENT" : "EFFECTIVE");
    if (desktop && (next === "review" || next === "defaults" || next === "assessment" || next === "research")) {
      setPanel("profile", true);
    }
    setView(next);
    setDrawer(!desktop && next === "research" ? "profile" : null);
    setCreationProblem("");
  }

  function startResearchPreview() {
    if (createBusy.current || threadId && thread.isPending) return;
    setSelectedPin(null);
    setPinFocus(null);
    setResearchPreview(beginPreview(threadId));
    openView("research");
  }

  function stopResearchPreview() {
    setResearchPreview(previous => previous?.status === "running" ? { ...previous, status: "stopped" } : previous);
  }

  function showOnMap(id: string) {
    setSelectedPin(id);
    setPinFocus({ id });
    openView("research");
  }

  function showInChat(id: string) {
    if (!desktop) setDrawer(null);
    requestAnimationFrame(() => {
      const card = document.getElementById("research-card-" + id);
      card?.scrollIntoView({ block: "nearest" });
      card?.focus({ preventScroll: true });
    });
  }

  async function newConversation() {
    if (createBusy.current) return;
    createBusy.current = true;
    const navigationAtStart = navigation.current;
    setCreation(true);
    setCreationProblem("");
    setThreadFilter("");
    try {
      await client.cancelQueries({ queryKey: ["conversations", account] });
      const created = await api<Conversation>("/conversations", {
        expectedAccount: account, method: "POST", body: JSON.stringify({ title: "Cuộc trò chuyện mới" }),
      });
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
  const showMap = view === "research" && !!activeResearch;
  const showProfile = (!!search || showMap) && !management;
  const leftOpen = desktop ? !closedPanels.includes("navigation") : drawer === "navigation";
  const rightOpen = showProfile && (desktop ? !closedPanels.includes("profile") : drawer === "profile" || (inspecting && !showMap));

  function togglePanel(panel: Panel) {
    if (!desktop) {
      setDrawer(panel);
      return;
    }
    const wasOpen = panel === "navigation" ? leftOpen : rightOpen;
    if (panel === "profile" && wasOpen && inspecting) openView("chat");
    setPanel(panel, !wasOpen);
  }

  return <div className="workspace" data-navigation={desktop && leftOpen} data-profile={desktop && rightOpen}
    data-research-map={desktop && rightOpen && showMap}>
    <header className="topbar">
      <div className="topbar-actions">
        <button type="button" className="button panel-toggle" aria-label="Cuộc trò chuyện"
          aria-haspopup={desktop ? undefined : "dialog"} aria-expanded={leftOpen} aria-controls="search-panel"
          onClick={() => togglePanel("navigation")}>
          <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
            <rect x="3.5" y="5" width="17" height="14" rx="2" /><path d="M9 5v14" />
          </svg>
          <span>Chat</span>
        </button>
        <div className="brand"><Mark /><span>HomeMatch</span></div>
      </div>
      <div className="topbar-actions">
        {desktop && !leftOpen && <button className="button secondary topbar-create" onClick={() => void newConversation()}
          disabled={creation || !hasList}>Chat mới</button>}
        {showProfile && <button type="button" className="button panel-toggle" aria-label={showMap ? "Bản đồ" : "Nhu cầu"}
          aria-haspopup={desktop ? undefined : "dialog"} aria-expanded={rightOpen} aria-controls="profile-panel"
          onClick={() => togglePanel("profile")}>
          <span>{showMap ? "Bản đồ" : "Nhu cầu"}</span>
          <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
            <rect x="3.5" y="5" width="17" height="14" rx="2" /><path d="M15 5v14" />
          </svg>
        </button>}
      </div>
    </header>
    <AquaDialog inline={desktop} open={leftOpen} onClose={() => setDrawer(null)}
      panelId="search-panel" className="rail-shell" title="Cuộc trò chuyện">
      <div className="sidebar-tools" role="group" aria-label="Lối tắt">
        <button type="button" className="icon-button" aria-label="Mở cuộc trò chuyện hiện tại"
          aria-pressed={view === "chat"} title="Cuộc trò chuyện hiện tại" onClick={() => openView("chat")}>
          <WorkspaceGlyph name="chat" />
        </button>
        <button type="button" className="icon-button" aria-label="Tìm trong lịch sử chat"
          title="Tìm trong lịch sử chat" onClick={() => searchInput.current?.focus()}>
          <WorkspaceGlyph name="search" />
        </button>
        <button type="button" className="icon-button sidebar-memory" aria-label="Cài đặt bộ nhớ"
          aria-pressed={view === "privacy"} title="Cài đặt bộ nhớ" onClick={() => openView("privacy")}>
          <WorkspaceGlyph name="memory" />
        </button>
      </div>
      <div className="rail">
        <button className="button primary new-thread" onClick={() => void newConversation()} disabled={creation || !hasList}>
          <WorkspaceGlyph name="create" /> Chat mới
        </button>
        <label className="thread-search">
          <WorkspaceGlyph name="search" />
          <input ref={searchInput} type="search" maxLength={120} aria-label="Tìm cuộc trò chuyện" placeholder="Tìm cuộc trò chuyện"
            value={threadFilter} onChange={event => setThreadFilter(event.target.value)} />
        </label>
        <nav aria-label="Cuộc trò chuyện" className="thread-list">
          {(filter ? matching.isError : conversations.isError) && <p role="alert">
            Chưa tải được danh sách. <button className="text-button" onClick={() => {
              void (filter ? matching : conversations).refetch();
            }}>Thử lại</button>
          </p>}
          {creationProblem && <p role="status">{creationProblem}</p>}
          {filter && matching.isPending && <p className="thread-empty" role="status">Đang tìm…</p>}
          {filter && matching.isSuccess && visibleConversations.length === 0 &&
            <p className="thread-empty" role="status">Không tìm thấy cuộc trò chuyện.</p>}
          {!filter && visibleConversations.length > 0 && <h2>Lịch sử trò chuyện</h2>}
          {visibleConversations.map(item => <button type="button" key={item.id} data-thread-id={item.id}
            aria-current={item.id === threadId && !management ? "true" : undefined}
            className={"thread-link" + (item.id === threadId && !management ? " selected" : "")}
            onClick={() => selectThread(item.id)}>
            <WorkspaceGlyph name="chat" />
            <span className="thread-copy">
              <strong title={item.preview || item.title}>{item.preview || item.title}</strong>
              <small>{titleDate(item.created_at)}</small>
            </span>
          </button>)}
        </nav>
        <div className="rail-bottom">
          {search && <button className={"rail-link " + (view === "defaults" ? "selected" : "")}
            onClick={() => openView("defaults")}>Mặc định lâu dài</button>}
          <button className={"rail-link mobile-memory " + (view === "privacy" ? "selected" : "")}
            onClick={() => openView("privacy")}>Cài đặt bộ nhớ</button>
          <div className="account"><span className="avatar" aria-hidden="true">{account[0].toUpperCase()}</span>
            <span>{account === "an" ? "An" : "Bình"}<small>{session.model_mode === "live" ? "Local" : "Bản thử nghiệm"}</small></span>
            <button className="text-button" onClick={onLogout}>Thoát</button>
          </div>
        </div>
      </div>
    </AquaDialog>
    <main className="main-panel">
      <header className="main-heading">
        <div>
          <h1>{label}</h1>
          {!management && (entry || thread.data) && <p>{entry?.preview || entry?.title || thread.data?.title}</p>}
        </div>
        <div className="header-actions">
          {management && <button className="button secondary" onClick={() => openView("chat")}>Về trò chuyện</button>}
          {canPreviewResearch && !management && activeResearch?.status !== "running" &&
            <button type="button" className="button secondary research-start" onClick={startResearchPreview}
              disabled={!hasList || creation || !!threadId && thread.isPending}>
              <MapIcon /> Xem thử tìm nhà
            </button>}
        </div>
      </header>
      <ConversationPane account={account} threadId={threadId} thread={thread.data} chat={chat} onReview={() => openView("review")}
        problem={creationProblem} threadError={thread.isError} onRetryThread={() => void thread.refetch()}
        loading={!hasList && !conversations.isError || !!threadId && thread.isPending}
        researchUpdate={activeResearch?.cursor}
        research={activeResearch && <ResearchReport run={activeResearch} selectedId={selectedPin}
          onOpenMap={() => openView("research")} onShowOnMap={showOnMap}
          onStop={stopResearchPreview} />}
        hidden={management} focusThread={focusThread} creation={creation} canCreate={hasList} onFirstMessage={async content => {
          const created = await newConversation();
          return !!created && chat.submitTo(created.id, created.search_id, content);
        }} />
      {view === "history" && search && <HistoryPanel key={search} account={account} search={search} fields={fields.data?.fields ?? []}
        onSave={(receipt, target) => reconcile(receipt, target)} />}
      {view === "privacy" && <MemorySettings account={account} />}
    </main>
    {showProfile && <AquaDialog inline={desktop} open={rightOpen}
      panelId="profile-panel" className={showMap ? "profile-shell research-shell" : "profile-shell"}
      title={view === "review" ? "Xem lại nhu cầu" : view === "defaults" ? "Mặc định lâu dài"
        : view === "assessment" ? "Đối chiếu tin thuê" : showMap ? "Bản đồ tìm nhà" : "Nhu cầu"}
      onClose={() => {
        if (inspecting && !showMap) { setScope("EFFECTIVE"); setView("chat"); }
        setDrawer(null);
      }}>
      {inspecting && !showMap && desktop && <button className="button secondary profile-back" onClick={() => openView("chat")}>
        {view === "assessment" ? "Về hồ sơ" : "Về trò chuyện"}
      </button>}
      {showMap && activeResearch
        ? rightOpen && <>
          {search && <button className="text-button research-profile-link" onClick={() => {
            openView("chat");
            if (!desktop) setDrawer("profile");
          }}>Xem nhu cầu</button>}
          <ResearchMapPanel run={activeResearch} selectedId={selectedPin} focusRequest={pinFocus}
            onSelect={setSelectedPin} onShowInChat={showInChat} onStop={stopResearchPreview} />
        </>
        : (!selectedProfile.data && selectedProfile.isError) || (!fields.data && fields.isError)
        ? <p className="alert" role="alert">Chưa tải được nhu cầu. <button className="text-button" onClick={() => {
          void selectedProfile.refetch(); void fields.refetch();
        }}>Thử lại</button></p>
        : view === "assessment" && search
        ? (effective.data && fields.data
          ? <ManualAssessmentPanel key={account + "/" + search} searchId={search} account={account}
            fields={fields.data.fields} profile={effective.data} onProfileChanged={() => effective.refetch()} />
          : <p className="work-status" role="status">Đang tải hồ sơ để đối chiếu tin…</p>)
        : <ProfilePanel key={account + "/" + search} profile={selectedProfile.data} fields={fields.data?.fields ?? []}
          scope={chosenScope} onScope={setScope} search={search} account={account}
          mode={view === "defaults" ? "defaults" : editing ? "review" : "summary"} inSheet={!desktop}
          onSave={(receipt, targetScope, targetSearch) => reconcile(receipt, targetSearch, targetScope)}
          onHistory={() => openView("history")} onReview={() => openView("review")} onAssess={() => openView("assessment")} />}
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
