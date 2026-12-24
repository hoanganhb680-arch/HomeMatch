"use client";

import {tabStorage} from "./tab-storage";
import { QueryClient, QueryClientProvider, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { BackLayer, useWorkspaceHistory, type Panel, type View } from "./workspace-history";
import { useAppearance } from "./appearance";
import { clearDrafts } from "./chat-drafts";
import { Icon } from "./interface-icon";
import { AquaDialog } from "./aqua-dialog";
import { ApiError, api, sessionChangedEvent, type Conversation, type Field, type Profile, type Receipt, type Scope, type Thread, type ViewScope } from "./contracts";
import { ConversationPane } from "./conversation-pane";
import ProfilePanel from "./profile";
import { ManualAssessmentPanel } from "./manual-assessment";
import { MapIcon, ResearchMapPanel, ResearchReport } from "./research-preview";
import { advancePreview, beginPreview, type PreviewRun } from "./research-preview-data";
import { HistoryPanel, MemorySettings } from "./settings";
import { useChat } from "./use-chat";

type Session = { account: string; model_mode?: string; display_name?: string };

export function Mark() {
  return <span className="mark" aria-hidden="true"><Icon name="house" size={21} /></span>;
}

function Login({ initialUsername, onLogin, unavailable }: {
  initialUsername: string; onLogin: (session: Session) => void; unavailable: boolean;
}) {
  const [account, setAccount] = useState(initialUsername);
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [problem, setProblem] = useState<"credentials" | "connection" | null>(null);
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);
  const passwordInput = useRef<HTMLInputElement>(null);
  const invalid = problem === "credentials";
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setProblem(null);
    try {
      const session = await api<Session>("/auth/login", { method: "POST", body: JSON.stringify({ account, password }) });
      onLogin(session);
    } catch (error) {
      if (error instanceof ApiError && error.httpStatus === 401) {
        setProblem("credentials");
        passwordInput.current?.focus();
      } else {
        setProblem("connection");
      }
    } finally {
      setBusy(false);
      submitting.current = false;
    }
  }
  return <main className="welcome">
    <div className="welcome-panel">
      <section className="welcome-auth" aria-labelledby="login-title">
        <div className="brand welcome-brand"><Mark /><span>HomeMatch</span></div>
        <form className="login" onSubmit={submit}>
          <header className="login-heading">
            <h1 id="login-title">Đăng nhập</h1>
            <p>Tiếp tục cuộc trò chuyện tìm nhà của bạn.</p>
          </header>
          <div className="login-fields">
            <div className="login-field">
              <label htmlFor="login-account">Tài khoản</label>
              <input id="login-account" name="username" value={account}
                onChange={event => setAccount(event.target.value)} autoComplete="username"
                autoCapitalize="none" spellCheck={false} maxLength={60} required
                aria-invalid={invalid || undefined} aria-describedby={invalid ? "login-error" : undefined} />
            </div>
            <div className="login-field">
              <label htmlFor="login-password">Mật khẩu</label>
              <div className="password-field">
                <input ref={passwordInput} id="login-password" name="password" type={showPassword ? "text" : "password"}
                  value={password} onChange={event => setPassword(event.target.value)}
                  autoComplete="current-password" maxLength={200} required
                  aria-invalid={invalid || undefined} aria-describedby={invalid ? "login-error" : undefined} />
                <button className="login-visibility" type="button" aria-controls="login-password"
                  onClick={() => setShowPassword(!showPassword)}>
                  {showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                </button>
              </div>
            </div>
          </div>
          {(problem || unavailable) && <p id="login-error" className="login-error" role="alert">
            {invalid ? "Tài khoản hoặc mật khẩu không đúng." : "Chưa kết nối được HomeMatch. Vui lòng thử lại."}
          </p>}
          <button type="submit" className="button primary login-submit" disabled={busy}>
            {busy ? "Đang đăng nhập…" : "Đăng nhập"} <Icon name="arrow" size={19}/>
          </button>
        </form>
      </section>
      <div className="welcome-scene">
        <p>Tìm nơi hợp với mình.</p>
      </div>
    </div>
  </main>;
}

const chatDate = new Intl.DateTimeFormat("vi-VN", {day: "numeric", month: "short", year: "numeric"});
const chatTime = new Intl.DateTimeFormat("vi-VN", {hour: "2-digit", minute: "2-digit"});

function ChatTimestamp({seconds}: {seconds: number}) {
  if (!seconds) return null;
  const date = new Date(seconds * 1000);
  if (!Number.isFinite(date.getTime())) return null;
  return <small><time dateTime={date.toISOString()}>{chatTime.format(date)} · {chatDate.format(date)}</time></small>;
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
  const [selectedJob, setSelectedJob] = useState<{ search: string; id: string }>();
  const [researchPreviews, setResearchPreviews] = useState<Record<string, PreviewRun>>({});
  const [selectedPin, setSelectedPin] = useState<string | null>(null);
  const [pinFocus, setPinFocus] = useState<{ id: string } | null>(null);
  const searchInput = useRef<HTMLInputElement>(null);
  const appearance = useAppearance();
  const [desktop, setDesktop] = useState(false);
  const createBusy = useRef(false);
  const navigation = useRef(0);
  const [layoutReady, setLayoutReady] = useState(false);
  const historyOrigin = useRef<{ view: View; scope: ViewScope }>({view: "chat", scope: "EFFECTIVE"});
  const account = session.account;
  const accountName = session.display_name ?? (account === "an" ? "An" : "Bình");
  const selectedKey = "homematch-selected-thread:" + account;
  const layoutKey = "homematch-panels:" + account;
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
  const activeResearch = researchPreviews[threadId];
  const previewRunning = Object.values(researchPreviews).some(run => run.status === "running");

  useEffect(() => {
    if (!previewRunning) return;
    const timer = window.setInterval(() => setResearchPreviews(previous => Object.fromEntries(
      Object.entries(previous).map(([id, run]) => [id, advancePreview(run)]),
    )), 560);
    return () => window.clearInterval(timer);
  }, [previewRunning]);

  useEffect(() => {
    const query = window.matchMedia("(min-width: 1200px)");
    function update() {
      setDesktop(query.matches);
      setDrawer(previous => query.matches ? null : previous);
    }
    update();
    query.addEventListener("change", update);
    const layout = tabStorage.getItem(layoutKey)?.split(",");
    setClosedPanels((["navigation", "profile"] as const).filter(panel => layout?.includes(panel)));
    const lastThread = tabStorage.getItem(selectedKey);
    if (lastThread) setSelected(lastThread);
    setLayoutReady(true);
    return () => query.removeEventListener("change", update);
  }, [layoutKey, selectedKey]);

  useEffect(() => {
    if (selected && thread.error instanceof ApiError && [403, 404].includes(thread.error.httpStatus)) {
      setSelected("");
      tabStorage.removeItem(selectedKey);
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

  function rememberThread(id: string) {
    tabStorage.setItem(selectedKey, id);
    setSelected(id);
  }

  function selectThread(id: string, focus = false) {
    setFocusThread(focus ? id : "");
    navigation.current++;
    rememberThread(id);
    setSelectedPin(null);
    setPinFocus(null);
    setScope("EFFECTIVE");
    setView("chat");
    setDrawer(null);
    setCreationProblem("");
  }

  function setPanel(panel: Panel, open: boolean) {
    const next = closedPanels.filter(item => item !== panel);
    if (!open) next.push(panel);
    setClosedPanels(next);
    tabStorage.setItem(layoutKey, next.join(","));
  }

  function openView(next: View) {
    navigation.current++;
    if (next === "history") historyOrigin.current = {view, scope};
    setScope(next === "defaults" ? "PERSISTENT" : "EFFECTIVE");
    if (desktop && (next === "review" || next === "defaults" || next === "assessment" || next === "research")) {
      setPanel("profile", true);
    }
    setView(next);
    setDrawer(!desktop && ["review", "defaults", "assessment", "research"].includes(next) ? "profile" : null);
    setCreationProblem("");
  }

  function returnFromHistory() {
    const origin = historyOrigin.current;
    openView(origin.view);
    setScope(origin.scope);
    if (!desktop) setDrawer("profile");
  }

  function startResearchPreview() {
    if (createBusy.current || threadId && thread.isPending) return;
    setSelectedPin(null);
    setPinFocus(null);
    setResearchPreviews(previous => ({...previous, [threadId]: beginPreview(threadId)}));
    openView("research");
  }

  function stopResearchPreview() {
    setResearchPreviews(previous => previous[threadId]?.status === "running"
      ? {...previous, [threadId]: {...previous[threadId], status: "stopped"}} : previous);
  }

  function showOnMap(id: string) {
    setSelectedPin(id);
    setPinFocus({ id });
    openView("research");
  }

  function showInChat(id: string) {
    if (!desktop) openView("chat");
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
    // Pin the current chat before the list is reordered by the create response.
    if (!selected && threadId) setSelected(threadId);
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
  const rightOpen = showProfile && (desktop ? !closedPanels.includes("profile") : drawer === "profile" || (drawer === null && inspecting && !showMap));

  useEffect(() => {
    function findThread(event: KeyboardEvent) {
      if (!(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== "k" ||
          event.isComposing || event.altKey || event.shiftKey || event.defaultPrevented ||
          document.querySelector("dialog:modal:not(#search-panel)")) return;
      event.preventDefault();
      if (!leftOpen) {
        if (desktop) {
          const panels = closedPanels.filter(item => item !== "navigation");
          tabStorage.setItem(layoutKey, panels.join(","));
          setClosedPanels(panels);
        } else setDrawer("navigation");
      }
      requestAnimationFrame(() => searchInput.current?.select());
    }
    window.addEventListener("keydown", findThread);
    return () => window.removeEventListener("keydown", findThread);
  }, [closedPanels, desktop, layoutKey, leftOpen]);

  function togglePanel(panel: Panel) {
    if (!desktop) {
      setDrawer(panel);
      return;
    }
    const wasOpen = panel === "navigation" ? leftOpen : rightOpen;
    if (panel === "profile" && wasOpen && inspecting) openView("chat");
    setPanel(panel, !wasOpen);
  }

  const registerLayer = useWorkspaceHistory({
    thread: threadId, view, drawer, scope,
    job: view === "assessment" ? selectedJob : undefined,
    origin: view === "history" ? historyOrigin.current : undefined,
  }, layoutReady && hasList && !!threadId, route => {
    navigation.current++;
    if (route.thread !== threadId) {
      rememberThread(route.thread);
      setThreadFilter("");
      setSelectedPin(null);
      setPinFocus(null);
    }
    setFocusThread("");
    setCreationProblem("");
    setSelectedJob(route.job);
    if (route.origin) historyOrigin.current = route.origin;
    setScope(route.scope);
    setView(route.view);
    const panelView = ["review", "defaults", "assessment", "research"].includes(route.view);
    if (desktop && panelView && closedPanels.includes("profile")) setPanel("profile", true);
    setDrawer(desktop ? null : panelView ? "profile" : route.drawer);
  });

  const heading = <div className="main-heading">
        <div>
          <h1>{label}</h1>
          {!management && !!thread.data?.messages.length && <p>{entry?.preview || entry?.title || thread.data?.title}</p>}
        </div>
        <div className="header-actions">
          {view === "history" && <button className="button secondary" onClick={returnFromHistory}>Về hồ sơ</button>}
          {view === "privacy" && <button className="button secondary" onClick={() => openView("chat")}>Về trò chuyện</button>}
          {session.model_mode === "fixture" && !management && activeResearch?.status !== "running" &&
            <button type="button" className="button secondary research-start" onClick={startResearchPreview}
              disabled={!hasList || creation || !!threadId && thread.isPending}>
              <MapIcon /> Xem thử tìm nhà
            </button>}
        </div>
      </div>;

  return <BackLayer.Provider value={registerLayer}><div className="workspace" data-tone={appearance.tone} data-navigation={desktop && leftOpen} data-profile={desktop && rightOpen}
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
      {desktop && heading}
      <div className="topbar-actions">
        {desktop && !leftOpen && <button className="button secondary topbar-create" data-create-thread onClick={() => void newConversation()}
          disabled={creation || !hasList}>Chat mới</button>}
        {appearance.control}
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
      <div className="rail">
        <button className="button primary new-thread" data-create-thread onClick={() => void newConversation()} disabled={creation || !hasList}>
          <Icon name="create" /> Chat mới
        </button>
        <div className="thread-search">
          <button type="button" aria-label="Tìm trong lịch sử chat" title="Tìm trong lịch sử chat"
            onClick={() => searchInput.current?.focus()}><Icon name="search" /></button>
          <input ref={searchInput} type="search" maxLength={120} aria-label="Tìm cuộc trò chuyện" placeholder="Tìm chat" aria-keyshortcuts="Control+K Meta+K"
            value={threadFilter} onChange={event => setThreadFilter(event.target.value)} />
          {!threadFilter && desktop && <kbd aria-hidden="true">Ctrl K</kbd>}
        </div>
        <nav aria-label="Cuộc trò chuyện" className="thread-list" aria-busy={searching || (Boolean(filter) && matching.isPending)}>
          {(filter ? matching.isError : conversations.isError) && <p role="alert">
            Chưa tải được danh sách. <button className="text-button" onClick={() => {
              void (filter ? matching : conversations).refetch();
            }}>Thử lại</button>
          </p>}
          {creationProblem && <p role="status">{creationProblem}</p>}
          {(searching || filter && matching.isPending) && <p className="thread-empty" role="status">Đang tìm…</p>}
          {filter && !searching && matching.isSuccess && visibleConversations.length === 0 &&
            <p className="thread-empty" role="status">Không tìm thấy cuộc trò chuyện.</p>}
          {!queryText && visibleConversations.length > 0 && <h2>Lịch sử trò chuyện</h2>}
          {visibleConversations.map(item => <button type="button" key={item.id} data-thread-id={item.id}
            aria-current={item.id === threadId && !management ? "true" : undefined}
            className={"thread-link" + (item.id === threadId && !management ? " selected" : "")}
            onClick={() => selectThread(item.id)}>
            <Icon name="chat" />
            <span className="thread-copy">
              <strong title={item.preview || item.title}>{item.preview || item.title}</strong>
              <ChatTimestamp seconds={item.created_at} />
            </span>
          </button>)}
        </nav>
        <div className="rail-bottom">
          <div className="sidebar-tools" role="group" aria-label="Lối tắt">
            <button type="button" className="icon-button" aria-label="Mở cuộc trò chuyện hiện tại"
              aria-pressed={view === "chat"} title="Cuộc trò chuyện hiện tại" onClick={() => openView("chat")}>
              <Icon name="chat" /><span>Trò chuyện</span>
            </button>
            <button type="button" className="icon-button sidebar-memory" aria-label="Cài đặt bộ nhớ"
              aria-pressed={view === "privacy"} title="Cài đặt bộ nhớ" onClick={() => openView("privacy")}>
              <Icon name="memory" /><span>Bộ nhớ</span>
            </button>
          </div>
          {search && <button className={"rail-link " + (view === "defaults" ? "selected" : "")}
            onClick={() => openView("defaults")}><Icon name="settings" /> Mặc định lâu dài</button>}
          <button className={"rail-link mobile-memory " + (view === "privacy" ? "selected" : "")}
            onClick={() => openView("privacy")}><Icon name="memory" /> Cài đặt bộ nhớ</button>
          <div className="account"><span className="avatar" aria-hidden="true">{accountName[0].toUpperCase()}</span>
            <span>{accountName}<small>{session.model_mode === "live" ? "Chat với AI" : "Chat mô phỏng"}</small></span>
            <button className="text-button sign-out" onClick={onLogout} title="Thoát" aria-label="Thoát"><Icon name="exit" /></button>
          </div>
        </div>
      </div>
    </AquaDialog>
    <main className="main-panel" data-view={view}>
      {!desktop && heading}
      <ConversationPane account={account} threadId={threadId} thread={thread.data} versions={effective.data?.versions} chat={chat} onOpenResearch={id => {
        if (search) { setSelectedJob({search, id}); openView("assessment"); }
      }} onReview={() => openView("review")}
        problem={creationProblem} threadError={thread.isError && !thread.data} onRetryThread={() => void thread.refetch()}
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
        if (inspecting) { setScope("EFFECTIVE"); setView("chat"); }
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
        : creation ? <p className="work-status" role="status">Đang mở cuộc trò chuyện mới…</p>
        : (!selectedProfile.data && selectedProfile.isError) || (!fields.data && fields.isError)
        ? <p className="alert" role="alert">Chưa tải được nhu cầu. <button className="text-button" onClick={() => {
          void selectedProfile.refetch(); void fields.refetch();
        }}>Thử lại</button></p>
        : view === "assessment" && search
        ? (effective.data && fields.data
          ? <ManualAssessmentPanel key={account + "/" + search + "/" + (selectedJob?.search === search ? selectedJob.id : "")} initialJob={selectedJob?.search === search ? selectedJob.id : undefined} searchId={search} account={account}
            fields={fields.data.fields} profile={effective.data} onProfileChanged={() => effective.refetch()} />
          : <p className="work-status" role="status">Đang tải hồ sơ để đối chiếu tin…</p>)
        : <ProfilePanel key={JSON.stringify([account, search, view, rightOpen])} profile={selectedProfile.data} fields={fields.data?.fields ?? []}
          scope={chosenScope} onScope={setScope} search={search} account={account}
          mode={view === "defaults" ? "defaults" : editing ? "review" : "summary"} inSheet={!desktop}
          onSave={(receipt, targetScope, targetSearch) => reconcile(receipt, targetSearch, targetScope)}
          onHistory={() => openView("history")} onReview={() => openView("review")} onAssess={() => { setSelectedJob(undefined); openView("assessment"); }} />}
    </AquaDialog>}
  </div></BackLayer.Provider>;
}

function SessionGate({ initialUsername }: { initialUsername: string }) {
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
      clearDrafts(previous);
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
  if (!session.data) return <Login initialUsername={initialUsername} onLogin={data => {
    client.setQueryData(["session"], data);
    void client.invalidateQueries({ queryKey: ["session"] });
  }} unavailable={session.isError} />;
  const activeSession = session.data;
  return <Dashboard key={activeSession.account} session={activeSession} onLogout={() => {
    void api("/auth/logout", { method: "POST", expectedAccount: activeSession.account }).then(() => {
      clearDrafts(activeSession.account);
      client.removeQueries({ predicate: query => query.queryKey[0] !== "session" });
      client.setQueryData(["session"], null);
    }).catch(() => void client.invalidateQueries({ queryKey: ["session"] }));
  }} />;
}

export default function Workspace({ initialUsername }: { initialUsername: string }) {
  const [client] = useState(() => new QueryClient({ defaultOptions: { queries: { staleTime: 3000, retry: false } } }));
  return <QueryClientProvider client={client}><SessionGate initialUsername={initialUsername} /></QueryClientProvider>;
}
