"use client";

import type { RefObject } from "react";
import { AquaDialog } from "./aqua-dialog";
import type { Conversation, Session } from "./contracts";
import { Icon } from "./interface-icon";
import type { View } from "./workspace-history";

const chatDate = new Intl.DateTimeFormat("vi-VN", { day: "numeric", month: "short", year: "numeric" });
const chatTime = new Intl.DateTimeFormat("vi-VN", { hour: "2-digit", minute: "2-digit" });

function ChatTimestamp({ seconds }: { seconds: number }) {
  if (!seconds) return null;
  const date = new Date(seconds * 1000);
  if (!Number.isFinite(date.getTime())) return null;
  return <small><time dateTime={date.toISOString()}>{chatTime.format(date)} · {chatDate.format(date)}</time></small>;
}

type ConversationSidebarProps = {
  desktop: boolean;
  open: boolean;
  onClose: () => void;
  creation: boolean;
  hasList: boolean;
  onNewConversation: () => void;
  searchInput: RefObject<HTMLInputElement | null>;
  threadFilter: string;
  onThreadFilter: (value: string) => void;
  searching: boolean;
  filter: string;
  queryText: string;
  listError: boolean;
  listPending: boolean;
  listSuccess: boolean;
  onRetryList: () => void;
  creationProblem: string;
  visibleConversations: Conversation[];
  threadId: string;
  management: boolean;
  onSelectThread: (id: string) => void;
  view: View;
  search?: string;
  onOpenView: (view: View) => void;
  accountName: string;
  session: Session;
  onManageAccount: () => void;
  onLogout: () => void;
};

export function ConversationSidebar({
  desktop, open, onClose, creation, hasList, onNewConversation, searchInput,
  threadFilter, onThreadFilter, searching, filter, queryText, listError, listPending, listSuccess,
  onRetryList, creationProblem, visibleConversations, threadId, management, onSelectThread,
  view, search, onOpenView, accountName, session, onManageAccount, onLogout,
}: ConversationSidebarProps) {
  return <AquaDialog inline={desktop} open={open} onClose={onClose}
    panelId="search-panel" className="rail-shell" title="Cuộc trò chuyện">
    <div className="rail">
      <button className="button primary new-thread" data-create-thread onClick={onNewConversation} disabled={creation || !hasList}>
        <Icon name="create" /> Chat mới
      </button>
      <div className="thread-search">
        <button type="button" aria-label="Tìm trong lịch sử chat" title="Tìm trong lịch sử chat"
          onClick={() => searchInput.current?.focus()}><Icon name="search" /></button>
        <input ref={searchInput} type="search" maxLength={120} aria-label="Tìm cuộc trò chuyện" placeholder="Tìm chat" aria-keyshortcuts="Control+K Meta+K"
          value={threadFilter} onChange={event => onThreadFilter(event.target.value)} />
        {!threadFilter && desktop && <kbd aria-hidden="true">Ctrl K</kbd>}
      </div>
      <nav aria-label="Cuộc trò chuyện" className="thread-list" aria-busy={searching || (Boolean(filter) && listPending)}>
        {listError && <p role="alert">
          Chưa tải được danh sách. <button className="text-button" onClick={onRetryList}>Thử lại</button>
        </p>}
        {creationProblem && <p role="status">{creationProblem}</p>}
        {(searching || (Boolean(filter) && listPending)) && <p className="thread-empty" role="status">Đang tìm…</p>}
        {filter && !searching && listSuccess && visibleConversations.length === 0 &&
          <p className="thread-empty" role="status">Không tìm thấy cuộc trò chuyện.</p>}
        {!queryText && visibleConversations.length > 0 && <h2>Lịch sử trò chuyện</h2>}
        {visibleConversations.map(item => <button type="button" key={item.id} data-thread-id={item.id}
          aria-current={item.id === threadId && !management ? "true" : undefined}
          className={"thread-link" + (item.id === threadId && !management ? " selected" : "")}
          onClick={() => onSelectThread(item.id)}>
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
            aria-pressed={view === "chat"} title="Cuộc trò chuyện hiện tại" onClick={() => onOpenView("chat")}>
            <Icon name="chat" /><span>Trò chuyện</span>
          </button>
          <button type="button" className="icon-button sidebar-memory" aria-label="Cài đặt bộ nhớ"
            aria-pressed={view === "privacy"} title="Cài đặt bộ nhớ" onClick={() => onOpenView("privacy")}>
            <Icon name="memory" /><span>Bộ nhớ</span>
          </button>
        </div>
        <button className={"rail-link " + (view === "catalog" ? "selected" : "")}
          onClick={() => onOpenView("catalog")}><Icon name="search" /> Kho phòng sẵn có</button>
        {search && <button className={"rail-link " + (view === "saved" ? "selected" : "")}
          onClick={() => onOpenView("saved")}><Icon name="list" /> Phòng đã lưu</button>}
        {search && <button className={"rail-link " + (view === "defaults" ? "selected" : "")}
          onClick={() => onOpenView("defaults")}><Icon name="settings" /> Mặc định lâu dài</button>}
        <button className={"rail-link mobile-memory " + (view === "privacy" ? "selected" : "")}
          onClick={() => onOpenView("privacy")}><Icon name="memory" /> Cài đặt bộ nhớ</button>
        <div className="account"><span className="avatar" aria-hidden="true">{accountName[0].toUpperCase()}</span>
          <button className="account-profile" aria-label="Tài khoản và phiên" onClick={onManageAccount}>
            {accountName}<small>{session.guest ? "Tạo tài khoản" : "Quản lý phiên"}</small>
          </button>
          <button className="text-button sign-out" onClick={onLogout} title="Thoát" aria-label="Thoát"><Icon name="exit" /></button>
        </div>
      </div>
    </div>
  </AquaDialog>;
}
