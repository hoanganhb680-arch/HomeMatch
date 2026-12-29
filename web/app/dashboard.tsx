import {tabStorage} from "./tab-storage";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { BackLayer, useWorkspaceHistory, type Panel, type View } from "./workspace-history";
import { useAppearance } from "./appearance";
import { useConversations, useProfiles } from "./use-workspace-data";
import { Mark } from "./interface-icon";
import { AquaDialog } from "./aqua-dialog";
import { ApiError, api, type Session, type Conversation, type ViewScope } from "./contracts";
import { ConversationPane } from "./conversation-pane";
import { ConversationSidebar } from "./conversation-sidebar";
import ProfilePanel from "./profile";
import { CatalogPanel } from "./catalog-panel";
import { ManualAssessmentPanel } from "./manual-assessment";
import { SavedOffersPanel } from "./saved-offers";
import { MapIcon, ResearchMapPanel, ResearchReport } from "./research-preview";
import { advancePreview, beginPreview, type PreviewRun } from "./research-preview-data";
import { HistoryPanel, MemorySettings } from "./settings";
import { AccountPanel } from "./personal-access";
import { useChat } from "./use-chat";

export function Dashboard({ session, onLogout, updateSession }: { session: Session; updateSession:(s:Session)=>void; onLogout: () => void }) {
  const client = useQueryClient();
  const [manageAccount,setManageAccount]=useState(false);
  const [selected, setSelected] = useState("");
  const [scope, setScope] = useState<ViewScope>("EFFECTIVE");
  const [creation, setCreation] = useState(false);
  const [focusThread, setFocusThread] = useState("");
  const [creationProblem, setCreationProblem] = useState("");
  const [view, setView] = useState<View>("chat");
  const [drawer, setDrawer] = useState<Panel | null>(null);
  const [closedPanels, setClosedPanels] = useState<Panel[]>([]);
  const [threadFilter, setThreadFilter] = useState("");
  const [selectedJob, setSelectedJob] = useState<{ search: string; id: string; region?: string }>();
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
  const {
    conversations, visibleConversations, queryText, filter, searching, matching, threadId, thread, entry, search,
  } = useConversations(account, selected, threadFilter);
  const editing = view === "review" || view === "defaults";
  const inspecting = editing || view === "assessment" || view === "research" || view === "saved";
  const management = view === "privacy" || view === "history" || view === "catalog";
  const chosenScope = view === "defaults" ? "PERSISTENT" : scope;
  const { effective, selectedProfile, fields, reconcile } = useProfiles(account, search, chosenScope, editing);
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
    if (desktop && (next === "review" || next === "defaults" || next === "assessment" || next === "research" || next === "saved")) {
      setPanel("profile", true);
    }
    setView(next);
    setDrawer(!desktop && ["review", "defaults", "assessment", "research", "saved"].includes(next) ? "profile" : null);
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

  async function newConversation(explore=false) {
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
      if (navigation.current === navigationAtStart) {
        selectThread(created.id, !explore);
        if(explore) openView("assessment");
      }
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
    const panelView = ["review", "defaults", "assessment", "research", "saved"].includes(route.view);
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
    <ConversationSidebar
      desktop={desktop} open={leftOpen} onClose={() => setDrawer(null)}
      creation={creation} hasList={hasList} onNewConversation={() => void newConversation()}
      searchInput={searchInput} threadFilter={threadFilter} onThreadFilter={setThreadFilter}
      searching={searching} filter={filter} queryText={queryText}
      listError={filter ? matching.isError : conversations.isError}
      listPending={matching.isPending} listSuccess={matching.isSuccess}
      onRetryList={() => { void (filter ? matching : conversations).refetch(); }}
      creationProblem={creationProblem} visibleConversations={visibleConversations}
      threadId={threadId} management={management} onSelectThread={selectThread}
      view={view} search={search} onOpenView={openView} accountName={accountName}
      session={session} onManageAccount={() => setManageAccount(true)} onLogout={onLogout} />
    {manageAccount && <AccountPanel session={session} close={()=>setManageAccount(false)} update={updateSession}/>}
    <main className="main-panel" data-view={view}>
      {!desktop && heading}
      <ConversationPane onExplore={()=>{
        if(search) openView("assessment");
        else void newConversation(true);
      }} account={account} threadId={threadId} thread={thread.data} versions={effective.data?.versions} chat={chat} onOpenResearch={(id,region) => {
        if (search) { setSelectedJob({search, id, region}); openView("assessment"); }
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
      {view === "privacy" && <MemorySettings account={account} guest={session.guest} />}
      {view === "catalog" && <CatalogPanel key={account + "/" + (search || "all")} account={account}
        searchId={search || undefined} versions={effective.data?.versions} onOpenSaved={() => openView("saved")} />}
    </main>
    {showProfile && <AquaDialog inline={desktop} open={rightOpen}
      panelId="profile-panel" className={showMap ? "profile-shell research-shell" : "profile-shell"}
      title={view === "review" ? "Xem lại nhu cầu" : view === "defaults" ? "Mặc định lâu dài"
        : view === "assessment" ? "Đối chiếu tin thuê" : view === "saved" ? "Phòng đã lưu"
        : showMap ? "Bản đồ tìm nhà" : "Nhu cầu"}
      onClose={() => {
        if (inspecting) { setScope("EFFECTIVE"); setView("chat"); }
        setDrawer(null);
      }}>
      {inspecting && !showMap && desktop && <button className="button secondary profile-back" onClick={() => openView("chat")}>
        {view === "assessment" || view === "saved" ? "Về hồ sơ" : "Về trò chuyện"}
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
        : view === "saved" && search
        ? <SavedOffersPanel key={account + "/" + search} account={account} searchId={search}
            fields={fields.data?.fields ?? []} versions={effective.data?.versions} />
        : view === "assessment" && search
        ? (effective.data && fields.data
          ? <ManualAssessmentPanel key={account + "/" + search + "/" + (selectedJob?.search === search ? selectedJob.id : "")} initialRegion={selectedJob?.search === search ? selectedJob.region : undefined} initialJob={selectedJob?.search === search ? selectedJob.id : undefined} searchId={search} account={account}
            fields={fields.data.fields} profile={effective.data} onProfileChanged={() => effective.refetch()} />
          : <p className="work-status" role="status">Đang tải hồ sơ để đối chiếu tin…</p>)
        : <ProfilePanel key={JSON.stringify([account, search, view, rightOpen])} profile={selectedProfile.data} fields={fields.data?.fields ?? []}
          scope={chosenScope} onScope={setScope} search={search} account={account}
          mode={view === "defaults" ? "defaults" : editing ? "review" : "summary"} inSheet={!desktop}
          onSave={(receipt, targetScope, targetSearch) => reconcile(receipt, targetSearch, targetScope)}
          onHistory={() => openView("history")} onReview={() => openView("review")} onAssess={() => { setSelectedJob(undefined); openView("assessment"); }}
          onSaved={() => openView("saved")} />}
    </AquaDialog>}
  </div></BackLayer.Provider>;
}
