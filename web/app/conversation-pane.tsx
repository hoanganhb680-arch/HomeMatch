import { useLayoutEffect, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from "react";
import { ListingGaps, UncertainListings } from "./listing-gaps";
import type { Thread } from "./contracts";
import type { useChat } from "./use-chat";

type ScrollPosition = { top: number; following: boolean; lastMessage: string; lastResearch?: string };
type ChatUpdate = "message" | "research";

export function ConversationPane({ account, threadId, thread, chat, hidden, loading, focusThread, creation, canCreate, problem,
  threadError, onRetryThread, onFirstMessage, onReview, research, researchUpdate }: {
  account: string; threadId: string; thread?: Thread; chat: ReturnType<typeof useChat>; hidden: boolean;
  loading: boolean; focusThread: string; creation: boolean; canCreate: boolean; problem: string; threadError: boolean;
  onReview: () => void; onRetryThread: () => void; onFirstMessage: (content: string) => Promise<boolean>;
  research?: ReactNode; researchUpdate?: number;
}) {
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [unreadUpdate, setUnreadUpdate] = useState<ChatUpdate | null>(null);
  const composer = useRef<HTMLTextAreaElement>(null);
  const feed = useRef<HTMLElement>(null);
  const composing = useRef(false);
  const savedScroll = useRef<Record<string, ScrollPosition>>({});
  const position = useRef({ thread: "", following: true, lastMessage: "", lastResearch: "" });
  const messages = thread?.messages ?? [];
  const lastMessageId = messages.at(-1)?.id ?? "";
  const researchVersion = messages.flatMap(message => {
    const status = message.research?.status;
    return status && status !== "QUEUED" && status !== "READING" ? [message.id + "/" + status] : [];
  }).join(",");
  const draft = drafts[threadId] ?? "";
  const ready = !creation && (threadId ? !!thread && !threadError : canCreate);
  const visibleNotice = chat.notice || problem;

  useLayoutEffect(() => {
    if (ready && threadId && threadId === focusThread && matchMedia("(pointer: fine)").matches) {
      composer.current?.focus();
    }
  }, [focusThread, ready, threadId]);

  function remember(area: HTMLElement) {
    const snapshot = { top: area.scrollTop, following: position.current.following,
      lastMessage: position.current.lastMessage, lastResearch: position.current.lastResearch };
    savedScroll.current[threadId] = snapshot;
    sessionStorage.setItem("homematch-chat-scroll:" + account + "/" + threadId, JSON.stringify(snapshot));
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
      if (!following) registerUpdate(remembered);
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

  function write(value: string) {
    setDrafts(current => ({ ...current, [threadId]: value }));
  }

  async function send(event: FormEvent) {
    event.preventDefault();
    const content = draft.trim();
    if (!ready || !content) return;
    const sent = threadId ? chat.submit(content) : await onFirstMessage(content);
    if (sent) {
      write("");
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
      {!hidden && <div className="chat-reading">
        {loading && <p className="subdued" role="status">Đang tải cuộc trò chuyện…</p>}
        {threadError && <p role="alert">Chưa tải được cuộc trò chuyện. <button className="text-button" onClick={onRetryThread}>Thử lại</button></p>}
        {!loading && !threadError && !messages.length && !chat.waiting && !research && <div className="chat-empty">
          <span className="mark" aria-hidden="true"><i /><b /></span>
          <h2>Bạn đang tìm nơi ở thế nào?</h2>
        </div>}
        <div role="log" aria-label="Cuộc trò chuyện" aria-live="polite" aria-relevant="additions">
          {messages.map(message => <article key={message.id} className={"message " + message.role}>
            <span className="message-by">{message.role === "user" ? "Bạn" : "HomeMatch"}</span><p>{message.text}</p>
            {message.research && <ChatListings report={message.research} />}
            {message.role === "assistant" && typeof message.profile_written === "boolean" &&
              <div className="message-outcome">
                <span>{message.profile_written ? "Đã lưu thay đổi vào hồ sơ" : "Lượt này chưa thay đổi hồ sơ"}</span>
                {message.profile_written && <button type="button" className="text-button" onClick={onReview}>Xem nhu cầu</button>}
              </div>}
          </article>)}
        </div>
        {chat.currentDraft && messages.at(-1)?.text !== chat.currentDraft.content && <article className="message user">
          <span className="message-by">Bạn</span><p>{chat.currentDraft.content}</p>
        </article>}
        {chat.waiting && <article className="message assistant">
          <span className="message-by">HomeMatch</span><p className={chat.text ? undefined : "work-status"}>{chat.text || "Đang xử lý…"}</p>
        </article>}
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
      {chat.canReconnect && <div className="retry">
        <span>Tin nhắn đang chờ xác nhận.</span>
        <button type="button" className="button secondary" onClick={chat.reconnect}>Kết nối lại</button>
      </div>}
      <div className="composer-line">
        <textarea ref={composer} aria-label="Nhu cầu thuê nhà" placeholder="Nhập nhu cầu thuê nhà…"
          maxLength={4000} rows={2} value={draft} onChange={event => write(event.target.value)} disabled={!ready}
          onCompositionStart={() => { composing.current = true; }} onCompositionEnd={() => { composing.current = false; }}
          onKeyDown={onComposerKey} />
        {chat.waiting ? <button className="button secondary" type="button" onClick={() => void chat.stop()}>Dừng</button>
          : <button className="button primary composer-send" disabled={!ready || (!!threadId && !chat.canSend) || !draft.trim()}>
            {creation ? "Đang mở…" : "Gửi"}
            <svg viewBox="0 0 20 20" width="17" height="17" fill="none" stroke="currentColor" strokeWidth="1.6"
              strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M10 16V4m-5 5 5-5 5 5" /></svg>
          </button>}
      </div>
    </form>
  </>;
}

function ChatListings({ report }: { report: import("./contracts").ChatResearch }) {
  if (report.status === "QUEUED" || report.status === "READING") return <p role="status" className="work-status">
    {report.status === "QUEUED" ? "Đang chờ tìm tin thuê…" : "Đang tìm và đọc tin thuê ở Hà Nội…"}
  </p>;
  if (report.status === "STALE") return <p>Lượt tìm này dùng hồ sơ cũ. Bạn có thể nhắn để tìm theo nhu cầu mới.</p>;
  if (report.status === "FAILED") return <p className="alert" role="status">Chưa đọc được nguồn tin cho lượt này. Bạn có thể nhắn để thử lại.</p>;
  return <section className="chat-listings result-reveal" aria-label="Kết quả tìm phòng">
    <strong>{report.area || "Hà Nội"}{report.max_rent_vnd != null && " · đến " + report.max_rent_vnd.toLocaleString("vi-VN") + " ₫/tháng"}</strong>
    {report.leads?.length ? <><ol>{report.leads.map(lead => <li key={lead.url}>
      <a href={lead.url} target="_blank" rel="noreferrer">{lead.title}</a>
      <p>{lead.detail_price_quote} · {lead.source}{lead.street_address && " · " + lead.street_address}</p>
      <ListingGaps lead={lead} minimum={report.min_floor_area_m2} conditions={report.unverified_conditions} />
    </li>)}</ol><p>Đây là giá thuê theo tin. Tổng phí, các điều kiện khác và tình trạng còn phòng cần xác minh.</p></>
      : !report.uncertain?.length && <p>Chưa thấy tin có bằng chứng giá tháng phù hợp trong các nguồn đã đọc.</p>}
    <UncertainListings leads={report.uncertain} minimum={report.min_floor_area_m2}
      conditions={report.unverified_conditions} expand={!report.leads?.length} />
    {report.sources?.some(source => source.status !== "OK") && <p className="subdued">
      Một số nguồn chưa phản hồi. Danh sách dựa trên các nguồn đã đọc được.
    </p>}
    <small>{report.sources?.map(s => s.name + (s.status === "OK" ? " · " + s.read + " thẻ tin" : " · chưa đọc được")).join(" / ")}</small>
  </section>;
}
