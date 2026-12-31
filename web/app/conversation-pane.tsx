import { useChatDraft } from "./chat-drafts";
import { Icon } from "./interface-icon";
import { MascotMiu } from "./mascot-miu";
import { Neighborhood } from "./neighborhood";
import { memo, useEffect, useLayoutEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from "react";
import { ChatResearchResult } from "./chat-research-result";
import type { AttachedListingRef } from "./catalog-panel";
import type { Message, Thread, Versions } from "./contracts";
import { isResearchActive } from "./research-job";
import type { useChat } from "./use-chat";

type ScrollPosition = { top: number; following: boolean; lastMessage: string; lastResearch?: string };
type ChatUpdate = "message" | "research";
const EMPTY_MESSAGES: Message[] = [];

const sceneKey = "homematch-welcome-scene";
const WelcomeScene = memo(function WelcomeScene({onExplore,disabled}:{onExplore:()=>void;disabled:boolean}) {
  const [lake, setLake] = useState(() => {
    try { return localStorage.getItem(sceneKey) !== "street"; }
    catch { return true; }
  });
  function switchScene() {
    setLake(!lake);
    try { localStorage.setItem(sceneKey, lake ? "street" : "lake"); }
    catch { /* Keep the in-memory choice when browser storage is restricted. */ }
  }
  return <div className="chat-empty" data-scene={lake ? "lake" : "street"}>
    {lake ? <div className="neighborhood lakeside" aria-hidden="true"/> : <Neighborhood />}
    <h2>Bạn đang tìm nơi ở thế nào?</h2>
    <button type="button" className="home-explore" disabled={disabled} onClick={onExplore}>
      <Icon name="search" size={17}/>Khám phá phòng trọ
    </button>
    <button type="button" className="scene-change" aria-label="Đổi cảnh"
      title={lake ? "Chuyển sang phố nhỏ" : "Chuyển sang ven hồ"} onClick={switchScene}>
      <Icon name="landscape" size={17}/><span>Đổi cảnh</span>
    </button>
  </div>;
});

export function ConversationPane({ account, threadId, thread, versions, chat, hidden, loading, focusThread, creation, canCreate, problem,
  threadError, onRetryThread, onFirstMessage, onReview, onOpenResearch, onExplore, onOpenCatalog, onOpenSaved,
  prefillPrompt, onConsumePrefill, research, researchUpdate }: {
  account: string; threadId: string; thread?: Thread; versions?: Versions; chat: ReturnType<typeof useChat>; hidden: boolean;
  loading: boolean; focusThread: string; creation: boolean; canCreate: boolean; problem: string; threadError: boolean;
  onExplore: () => void; onOpenResearch: (id: string, region?: string) => void; onReview: () => void;
  onOpenCatalog?: () => void; onOpenSaved?: () => void;
  prefillPrompt?: { id: string; text: string; attachedListing?: AttachedListingRef } | null; onConsumePrefill?: () => void;
  onRetryThread: () => void; onFirstMessage: (content: string, attachedListingId?: string) => Promise<boolean>;
  research?: ReactNode; researchUpdate?: number;
}) {
  const {draft, write, flush} = useChatDraft(account, threadId);
  const [attachedListing, setAttachedListing] = useState<AttachedListingRef | null>(null);
  const {rejected, removeRejected} = chat;
  const lastAppliedPrefill = useRef("");
  useLayoutEffect(() => {
    if (!prefillPrompt || prefillPrompt.id === lastAppliedPrefill.current || hidden) return;
    lastAppliedPrefill.current = prefillPrompt.id;
    write(prefillPrompt.text);
    setAttachedListing(prefillPrompt.attachedListing ?? null);
    onConsumePrefill?.();
    requestAnimationFrame(() => composer.current?.focus({ preventScroll: true }));
  }, [prefillPrompt, hidden, write, onConsumePrefill]);
  useLayoutEffect(() => {
    if (!rejected || draft) return;
    write(rejected.content);
    removeRejected(rejected.requestId);
  }, [draft, rejected, removeRejected, write]);
  const [unreadUpdate, setUnreadUpdate] = useState<ChatUpdate | null>(null);
  const composer = useRef<HTMLTextAreaElement>(null);
  const focusedNewThread = useRef("");
  const feed = useRef<HTMLElement>(null);
  const reading = useRef<HTMLDivElement>(null);
  const composing = useRef(false);
  const savedScroll = useRef<Record<string, ScrollPosition>>({});
  const scrollWrite = useRef<{key: string; snapshot: ScrollPosition; timer: number} | null>(null);
  const position = useRef({ thread: "", following: true, lastMessage: "", lastResearch: "" });
  const messages = thread?.messages ?? EMPTY_MESSAGES;
  const lastMessageId = messages.at(-1)?.id ?? "";
  const researchVersion = useMemo(() => messages.flatMap(message => {
    const status = message.research?.status;
    return status && !isResearchActive(status) ? [message.id + "/" + status] : [];
  }).join(","), [messages]);
  const ready = !creation && (threadId ? !!thread && !threadError : canCreate);
  const visibleNotice = chat.notice || problem;

  useLayoutEffect(() => {
    if (!ready || !threadId || threadId !== focusThread || focusedNewThread.current === threadId) return;
    focusedNewThread.current = threadId;
    const active = document.activeElement;
    if (matchMedia("(pointer: fine)").matches &&
      (active === document.body || active?.hasAttribute("data-create-thread"))) {
      composer.current?.focus({preventScroll: true});
    }
  }, [focusThread, ready, threadId]);

  function flushScroll() {
    const pending = scrollWrite.current;
    if (!pending) return;
    scrollWrite.current = null;
    window.clearTimeout(pending.timer);
    try { sessionStorage.setItem(pending.key, JSON.stringify(pending.snapshot)); }
    catch { /* The current tab still remembers positions in memory. */ }
  }

  useEffect(() => {
    window.addEventListener("pagehide", flushScroll);
    return () => {
      window.removeEventListener("pagehide", flushScroll);
      flushScroll();
    };
  }, []);

  function remember(area: HTMLElement) {
    const snapshot = { top: area.scrollTop, following: position.current.following,
      lastMessage: position.current.lastMessage, lastResearch: position.current.lastResearch };
    const previous = savedScroll.current[threadId];
    if (previous?.top === snapshot.top && previous.following === snapshot.following &&
      previous.lastMessage === snapshot.lastMessage && previous.lastResearch === snapshot.lastResearch) return;
    savedScroll.current[threadId] = snapshot;
    const key = "homematch-chat-scroll:" + account + "/" + threadId;
    if (scrollWrite.current?.key === key) scrollWrite.current.snapshot = snapshot;
    else {
      flushScroll();
      scrollWrite.current = {key, snapshot, timer: window.setTimeout(flushScroll, 180)};
    }
  }

  useLayoutEffect(() => {
    const area = feed.current;
    if (!area || hidden || loading || !threadId) return;
    if (position.current.thread !== threadId) {
      let remembered = savedScroll.current[threadId];
      if (!remembered) {
        try {
          const stored = JSON.parse(sessionStorage.getItem("homematch-chat-scroll:" + account + "/" + threadId) ?? "null");
          if (stored && typeof stored.following === "boolean") remembered = stored;
        } catch { /* A missing or older saved position starts at the newest message. */ }
      }
      const following = remembered?.following ?? true;
      area.scrollTop = following ? area.scrollHeight : remembered.top;
      position.current = { thread: threadId, following, lastMessage: lastMessageId, lastResearch: researchVersion };
      setUnreadUpdate(null);
      if (!following && remembered) registerUpdate(remembered);
    } else if (position.current.following) {
      area.scrollTop = area.scrollHeight;
      setUnreadUpdate(null);
    } else {
      registerUpdate(position.current);
    }
    position.current.lastMessage = lastMessageId;
    position.current.lastResearch = researchVersion;

    function registerUpdate(previous: Pick<ScrollPosition, "lastMessage" | "lastResearch">) {
      if (previous.lastMessage !== lastMessageId) setUnreadUpdate("message");
      else if (previous.lastResearch !== undefined && previous.lastResearch !== researchVersion) {
        setUnreadUpdate(update => update ?? "research");
      }
    }
    remember(area);
  }, [account, threadId, hidden, loading, lastMessageId, researchVersion, chat.waiting, chat.text, visibleNotice, researchUpdate]);

  useLayoutEffect(() => {
    const area = feed.current;
    const content = reading.current;
    if (!area || !content || hidden || loading || !threadId) return;
    const observer = new ResizeObserver(() => {
      if (position.current.thread === threadId && position.current.following) area.scrollTop = area.scrollHeight;
    });
    observer.observe(content);
    return () => observer.disconnect();
  }, [hidden, loading, threadId]);

  function recordScroll() {
    const area = feed.current;
    if (!area || hidden || position.current.thread !== threadId) return;
    const distance = area.scrollHeight - area.scrollTop - area.clientHeight;
    position.current.following = distance < 64;
    remember(area);
    if (position.current.following) setUnreadUpdate(null);
  }

  function autofollow() {
    position.current.following = true;
    if (feed.current) feed.current.scrollTop = feed.current.scrollHeight;
    setUnreadUpdate(null);
  }

  async function send(event: FormEvent) {
    event.preventDefault();
    const content = draft.trim();
    if (!ready || !content) return;
    const attachedId = attachedListing?.id;
    const sent = threadId ? chat.submit(content, attachedId) : await onFirstMessage(content, attachedId);
    if (sent) {
      write("");
      setAttachedListing(null);
      autofollow();
    }
  }


  function onComposerKey(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing || composing.current
      || event.nativeEvent.keyCode === 229 || !window.matchMedia("(min-width: 768px) and (pointer: fine)").matches) return;
    event.preventDefault();
    event.currentTarget.form?.requestSubmit();
  }

  return <>
    {!hidden && visibleNotice && <p className="notice" role="status">{visibleNotice}</p>}
    <section className="chat-feed" aria-label="Tin nhắn" ref={feed} onScroll={recordScroll} hidden={hidden} tabIndex={0}>
      {!hidden && <div className="chat-reading" ref={reading}>
        {loading && <p className="subdued" role="status">Đang tải cuộc trò chuyện…</p>}
        {threadError && <p role="alert">Chưa tải được cuộc trò chuyện. <button className="text-button" onClick={onRetryThread}>Thử lại</button></p>}
        {!loading && !threadError && !messages.length && !chat.waiting && !research && <WelcomeScene onExplore={onExplore} disabled={creation || !canCreate}/>}
        <ChatTranscript account={account} threadId={threadId} messages={messages} versions={versions}
          onReview={onReview} onOpenResearch={onOpenResearch} />
        {chat.currentDraft && messages.at(-1)?.text !== chat.currentDraft.content && <article className="message user">
          <span className="message-by">Bạn</span><p>{chat.currentDraft.content}</p>
        </article>}
        {chat.waiting && <article className="message assistant">
          <span className="message-by"><MascotMiu size={20} state="search" /> HomeMatch</span><p className={chat.text ? undefined : "work-status"}>{chat.text || "Đang xử lý…"}</p>
        </article>}
        {thread?.id === threadId && thread.state?.pending_search?.interrupted &&
          messages.at(-1)?.role === "assistant" && !chat.waiting && !chat.canReconnect &&
          <button type="button" className="button secondary" disabled={!ready || !chat.canSend || !!draft || !!rejected}
            onClick={() => { if (chat.submit("Tìm tin thuê ngay với hồ sơ hiện tại.")) autofollow(); }}>
            Tìm với hồ sơ hiện tại
          </button>}
        {research}
      </div>}
    </section>
    {!hidden && unreadUpdate && <div className="new-messages" role="status">
      <button className="button secondary" onClick={() => {
        autofollow();
        feed.current?.focus({ preventScroll: true });
      }}>{unreadUpdate === "message" ? "Tin nhắn mới" : "Kết quả tìm đã cập nhật"}</button>
    </div>}
    <form className="composer" onSubmit={send} hidden={hidden}>
      {attachedListing && (
        <div className="attached-listing-pill" role="status" aria-label="Phòng đính kèm để tham khảo">
          <span className="attached-listing-tag">Dữ liệu ngoài · tham khảo</span>
          <strong className="attached-listing-title">{attachedListing.title}</strong>
          <button
            type="button"
            className="text-button attached-listing-remove"
            onClick={() => setAttachedListing(null)}
            aria-label="Gỡ phòng đính kèm"
          >
            ✕
          </button>
        </div>
      )}
      {rejected && <div className="retry">
        <div role="status">Tin chưa gửi<p style={{overflowWrap:"anywhere", maxHeight:"5em", overflow:"auto"}}>{rejected.content}</p></div>
        <button type="button" className="button secondary" onClick={() => removeRejected(rejected.requestId)}>Bỏ tin này</button>
      </div>}
      {chat.canReconnect && <div className="retry">
        <span>Tin nhắn đang chờ xác nhận.</span>
        <button type="button" className="button secondary" onClick={chat.reconnect}>Kết nối lại</button>
      </div>}
      <div className="composer-line">
        <textarea ref={composer} aria-label="Nhu cầu thuê nhà" placeholder={messages.length ? "Nhắn cho HomeMatch…" : "Mô tả nơi bạn muốn thuê…"}
          maxLength={4000} rows={2} value={draft} onChange={event => write(event.target.value)} disabled={!ready}
          onCompositionStart={() => { composing.current = true; }} onCompositionEnd={() => { composing.current = false; }}
          onKeyDown={onComposerKey} onBlur={flush} />
        <div className="compose-controls">
          {threadId && ready && <button type="button" className="compose-preferences" onClick={onReview}>
            <Icon name="settings" size={17}/> Hồ sơ
          </button>}
          <span className="compose-meter" aria-live="polite">{draft.length > 3600 && draft.length + " / 4000"}</span>
          <span className="send-hint" aria-hidden="true">Shift + Enter để xuống dòng</span>
        {chat.waiting ? <button className="button secondary" type="button" onClick={() => void chat.stop()}>Dừng</button>
          : <button className="button primary composer-send" disabled={!ready || (!!threadId && !chat.canSend) || !draft.trim()}
              aria-label={creation ? "Đang mở…" : "Gửi"} title="Gửi">
              <Icon name="send" size={22}/>
            </button>}
        </div>
      </div>
    </form>
    {!hidden && !chat.waiting && !messages.length && (
      <div className="chat-quick-bar" aria-label="Gợi ý nhanh">
        {onOpenCatalog && <button type="button" className="quick-chip" onClick={onOpenCatalog}>🏠 Xem kho phòng sẵn có</button>}
        {onOpenSaved && <button type="button" className="quick-chip" onClick={onOpenSaved}>📋 Dán bài Facebook/Zalo soi phí</button>}
        <button type="button" className="quick-chip" onClick={() => { write("Tìm studio Cầu Giấy tối đa 4,5 triệu trọn gói cả điện nước, đi xe máy dưới 15 phút."); composer.current?.focus(); }}>
          ⚡ Thử mẫu: Studio Cầu Giấy ≤ 4,5tr
        </button>
      </div>
    )}
  </>;
}

const ChatTranscript = memo(function ChatTranscript({account, threadId, messages, versions, onReview, onOpenResearch}: {
  account: string; threadId: string; messages: Message[]; versions?: Versions;
  onReview: () => void; onOpenResearch: (id: string, region?: string) => void;
}) {
  return <div role="log" aria-label="Cuộc trò chuyện" aria-live="polite" aria-relevant="additions">
    {messages.map(message => {
      const hasStages = message.role === "assistant" && (message.profile_written || !!message.research);
      const mascotState = message.research && isResearchActive(message.research.status)
        ? "search"
        : message.profile_written
          ? "happy"
          : "idle";
      return <article key={message.id} className={"message " + message.role}>
        <div className="message-head">
          <span className="message-by">
            {message.role === "assistant" && <MascotMiu size={20} state={mascotState} />}
            {message.role === "user" ? "Bạn" : "HomeMatch"}
          </span>
          {hasStages && (
            <div className="agent-stage-chips" aria-label="Trạng thái phối hợp tác tử">
              {message.profile_written && (
                <button type="button" className="stage-chip stage-ok" onClick={onReview}>
                  ✓ Hồ sơ F01
                </button>
              )}
              {message.research && (
                <button
                  type="button"
                  className={"stage-chip " + (isResearchActive(message.research.status) ? "stage-run" : "stage-info")}
                  onClick={() => message.research_job_id && onOpenResearch(message.research_job_id)}
                >
                  {isResearchActive(message.research.status) ? "⟳ Đang đọc nguồn F02" : "✓ Nguồn thật F02"}
                </button>
              )}
            </div>
          )}
        </div>
        <p>{message.text}</p>
        {message.research && <ChatResearchResult account={account} threadId={threadId} message={message}
          versions={versions} onOpen={onOpenResearch} />}
        {message.role === "assistant" && typeof message.profile_written === "boolean" &&
          <div className="message-outcome">
            <span>{message.profile_written ? "Đã lưu thay đổi vào hồ sơ" : "Lượt này chưa thay đổi hồ sơ"}</span>
            {message.profile_written && <button type="button" className="text-button" onClick={onReview}>Xem nhu cầu</button>}
          </div>}
      </article>;
    })}
  </div>;
});
