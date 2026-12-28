import { isRequestId, tabStorage } from "./tab-storage";
import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { AquaDialog } from "./aqua-dialog";
import { ApiError, api, formatCondition, type Change, type Field, type Privacy, type Receipt, type RestorePreview, type Revision, type Versions } from "./contracts";
import { formatValue } from "./profile";

const deletingStates = ["WAITING", "SUBMITTING", "DELETING"];

const deletionLabels: Record<string, string> = {
  NOT_REQUESTED: "Chưa có yêu cầu xóa", WAITING: "Đang chờ các lượt gửi hoàn tất",
  SUBMITTING: "Đang gửi yêu cầu xóa", DELETING: "Đang xử lý yêu cầu xóa",
  COMPLETED: "Đã xóa bộ nhớ dài hạn", FAILED: "Xóa chưa thành công",
  NEEDS_RECONCILIATION: "Đang chờ đối soát kết quả xóa với dịch vụ bộ nhớ.",
};

export function MemorySettings({ account, guest }: { account: string; guest?: boolean }) {
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const changing = useRef(false);
  const [submitted, setSubmitted] = useState<Privacy["deletion"] | null>(null);
  const isOlder = (deletion?: Privacy["deletion"]) =>
    !!submitted && deletion?.id !== submitted.id &&
    !(deletion?.requested_at && submitted.requested_at && deletion.requested_at > submitted.requested_at);
  const privacy = useQuery({
    queryKey: ["privacy", account], queryFn: () => api<Privacy>("/privacy", { expectedAccount: account }),
    refetchInterval: query => isOlder(query.state.data?.deletion) ||
      deletingStates.includes(query.state.data?.deletion.status ?? "") ? 1500 : false,
  });
  // Do not let a cached completion from the prior consent cycle confirm
  // the current request while the privacy endpoint catches up.
  const settings = privacy.data && submitted && isOlder(privacy.data.deletion)
    ? {...privacy.data, memory_enabled: false, deletion: submitted}
    : privacy.data;
  const boundElsewhere = settings?.bound_provider && settings.bound_provider !== settings.provider;

  async function change(enabled?: boolean) {
    if (changing.current) return;
    changing.current = true;
    setBusy(true);
    setProblem("");
    try {
      if (enabled === undefined) {
        const deletion = await api<Privacy["deletion"]>("/memory/long-term", { method: "DELETE", expectedAccount: account });
        setSubmitted(deletion);
      } else {
        await api("/privacy", { method: "PATCH", expectedAccount: account, body: JSON.stringify({ memory_enabled: enabled }) });
        setSubmitted(null);
      }
      setConfirmDelete(false);
    } catch {
      setProblem("Chưa xác nhận được thay đổi. HomeMatch đang kiểm tra lại cài đặt.");
    } finally {
      await privacy.refetch();
      changing.current = false;
      setBusy(false);
    }
  }

  return <section className="settings-view" aria-label="Bộ nhớ">
    <section className="settings-card">
      <h2>Bộ nhớ dài hạn</h2>
      <p>Khi bật, HomeMatch có thể dùng bối cảnh từ các cuộc trò chuyện trước để hỗ trợ lần tìm hiện tại.</p>
      {privacy.isPending && <p role="status">Đang tải cài đặt…</p>}
      {privacy.isError && <p role="alert">Chưa tải được cài đặt bộ nhớ. <button className="text-button"
        onClick={() => void privacy.refetch()}>Thử lại</button></p>}
      {problem && <p className="alert" role="alert">{problem}</p>}
      {settings && <>
        {guest && <p className="notice">Tạo tài khoản trước khi bật bộ nhớ để có thể quản lý và xóa dữ liệu sau khi hết phiên khách.</p>}
        <p className="subdued">{{
          graphiti: "Bộ nhớ lưu trên máy này qua Graphiti. Nội dung cần xử lý được gửi tới Gemini khi bạn bật bộ nhớ.",
          zep: "Bộ nhớ lưu tại dịch vụ Zep khi bạn bật bộ nhớ.",
          offline: "Ứng dụng đang ở chế độ offline. Dữ liệu hội thoại không được gửi tới dịch vụ bộ nhớ.",
        }[settings.provider]}</p>
        {boundElsewhere && <p className="notice">{settings.bound_provider === "unresolved" ? "Một yêu cầu bộ nhớ cũ cần đối soát trước khi bật lại dịch vụ." : `Bộ nhớ hiện gắn với ${settings.bound_provider}. Để xử lý dữ liệu đã lưu, cần chạy lại dịch vụ đã liên kết.`}</p>}
        <label className="check">
          <input type="checkbox" role="switch" className="memory-switch" checked={settings.memory_enabled}
            disabled={busy || Boolean(guest && !settings.memory_enabled) || Boolean(boundElsewhere && !settings.memory_enabled) || !["NOT_REQUESTED", "COMPLETED"].includes(settings.deletion.status)}
            onChange={event => void change(event.target.checked)} />
          Bật bộ nhớ dài hạn
        </label>
        {busy && !confirmDelete && <p className="work-status" role="status">Đang cập nhật cài đặt…</p>}
      </>}
    </section>
    {settings && <section className="settings-card">
      <h2>{(settings.bound_provider ?? settings.provider) === "graphiti" ? "Xóa bộ nhớ trên máy này" : "Xóa dữ liệu bộ nhớ"}</h2>
      <p>Xóa bộ nhớ cũng tắt tính năng này. Hồ sơ nhu cầu và lịch sử trò chuyện vẫn được giữ trong HomeMatch.</p>
      {!(settings.deletion.status === "COMPLETED" && (settings.memory_enabled || confirmDelete || busy || problem)) &&
        <p role="status" className={deletingStates.includes(settings.deletion.status) ? "work-status" : undefined}>{deletionLabels[settings.deletion.status] ?? "Chưa xác định được trạng thái xóa."}</p>}
      <button className="button danger"
        disabled={busy || !["NOT_REQUESTED", "COMPLETED", "FAILED"].includes(settings.deletion.status)}
        onClick={() => { setProblem(""); setConfirmDelete(true); }}>Xóa bộ nhớ dài hạn</button>
      <AquaDialog open={confirmDelete} onClose={() => setConfirmDelete(false)} title="Xóa bộ nhớ dài hạn?" safeFocus>
        <p>Bộ nhớ {(settings.bound_provider ?? settings.provider) === "graphiti" ? "trên máy này" : (settings.bound_provider ?? settings.provider) === "zep" ? "tại Zep" : "dài hạn"} sẽ bị xóa.
          Hồ sơ nhu cầu và lịch sử trò chuyện vẫn còn.</p>
        {problem && <p className="alert" role="alert">{problem}</p>}
        <div className="panel-actions">
          <button className="button secondary" data-safe-focus onClick={() => setConfirmDelete(false)}>Hủy</button>
          <button className="button danger" disabled={busy} onClick={() => void change()}>
            {busy ? "Đang gửi…" : "Xác nhận xóa"}
          </button>
        </div>
      </AquaDialog>
    </section>}
  </section>;
}

type RestoreDraft = { revision_id: string; operation_id: string; expected_versions: Versions };

function changeValue(value: Change["new"], field: Field | undefined, fields: Field[]) {
  if (Array.isArray(value)) return value.map(formatCondition).join(" · ") || "Không có ghi chú";
  if (!value) return "Chưa đặt";
  return field ? formatValue(value, field, fields) : "Đã thay đổi";
}

function readRestoreDraft(key: string): RestoreDraft | null {
  const raw = tabStorage.getItem(key);
  if (raw === null) return null;
  try {
    const parsed = JSON.parse(raw);
    if (
      parsed &&
      typeof parsed === "object" &&
      !Array.isArray(parsed) &&
      isRequestId(parsed.revision_id) &&
      isRequestId(parsed.operation_id) &&
      parsed.expected_versions &&
      typeof parsed.expected_versions === "object" &&
      typeof parsed.expected_versions.persistent === "number" &&
      typeof parsed.expected_versions.current_search === "number"
    ) {
      return parsed as RestoreDraft;
    }
  } catch { /* Discard corrupt restore state. */ }
  tabStorage.removeItem(key);
  return null;
}

export function HistoryPanel({ account, search, fields, onSave }: {
  account: string; search: string; fields: Field[]; onSave: (receipt: Receipt, search: string) => void;
}) {
  const [revision, setRevision] = useState<Revision | null>(null);
  const draftKey = "homematch-restore:" + account + "/" + search;
  const [draft, setDraft] = useState<RestoreDraft | null>(() => readRestoreDraft(draftKey));
  function saveDraft(value: RestoreDraft | null) {
    if (value) tabStorage.setItem(draftKey, JSON.stringify(value));
    else tabStorage.removeItem(draftKey);
    setDraft(value);
  }
  const [restoring, setRestoring] = useState(false);
  const [problem, setProblem] = useState("");
  const [notice, setNotice] = useState("");
  const saving = useRef(false);
  const suffix = "?search_id=" + search;
  const history = useQuery({
    queryKey: ["history", account, search], queryFn: () => api<{ revisions: Revision[] }>("/preferences/revisions" + suffix, { expectedAccount: account }),
  });
  const preview = useQuery({
    queryKey: ["restore-preview", account, search, revision?.id],
    queryFn: () => api<RestorePreview>("/preferences/revisions/" + revision!.id + "/restore-preview" + suffix, { expectedAccount: account }),
    staleTime: 0, enabled: !!revision && !draft,
  });

  async function restore() {
    if (!revision || saving.current || (!draft && (!preview.data || preview.isFetching || preview.isError))) return;
    const pending = draft ?? {
      revision_id: revision.id, operation_id: crypto.randomUUID(), expected_versions: preview.data!.versions,
    };
    saving.current = true;
    setRestoring(true);
    setProblem("");
    setNotice("");
    saveDraft(pending);
    try {
      const receipt = await api<Receipt>("/preferences:restore" + suffix, {
        method: "POST", expectedAccount: account, body: JSON.stringify(pending), signal: AbortSignal.timeout(12_000),
      });
      if (receipt.operation_id !== pending.operation_id || !["SUCCESS", "NO_CHANGE"].includes(receipt.status)) {
        throw new Error("UNRECOGNIZED_RECEIPT");
      }
      saveDraft(null);
      setRevision(null);
      onSave(receipt, search);
      setNotice(receipt.status === "NO_CHANGE" ? "Hồ sơ đã ở phiên bản này." : "Đã khôi phục nhu cầu.");
    } catch (error) {
      if (error instanceof ApiError && error.httpStatus < 500) {
        saveDraft(null);
        setProblem(error.httpStatus === 409
          ? "Hồ sơ vừa thay đổi. Xem lại bản xem trước mới rồi xác nhận."
          : "Chưa thể khôi phục lần thay đổi này.");
        await preview.refetch();
      } else {
        setProblem("Chưa xác nhận được lượt khôi phục.");
      }
    } finally {
      saving.current = false;
      setRestoring(false);
    }
  }

  function changeList(changes: Change[], difference: boolean) {
    return <ul>{changes.map(change => {
      const field = fields.find(candidate => candidate.key === change.field);
      return <li key={change.field}>
        <strong>{field?.label ?? "Ghi chú cần làm rõ"}</strong>
        {difference && <><span>{changeValue(change.old, field, fields)}</span> <span aria-hidden="true">→</span>{" "}</>}
        <span>{changeValue(change.new, field, fields)}</span>
      </li>;
    })}</ul>;
  }

  return <section className="settings-view history" aria-label="Lịch sử">
    <p className="subdued">Khôi phục đưa toàn bộ phạm vi về trạng thái trước lần thay đổi đã chọn và tạo một bản ghi mới.</p>
    {notice && <p className="notice" role="status">{notice}</p>}
    {draft && !revision && <p role="status">Bạn có một lượt khôi phục đang chờ xác nhận.</p>}
    {history.isPending && <p role="status">Đang tải lịch sử…</p>}
    {history.isError && <p role="alert">Chưa tải được lịch sử. <button className="text-button" onClick={() => void history.refetch()}>Thử lại</button></p>}
    {history.data?.revisions.length === 0 && <p>Hồ sơ chưa có thay đổi.</p>}
    {history.data?.revisions.map(entry => <article className="revision" key={entry.id}>
      <div>
        <h2>{entry.scope === "PERSISTENT" ? "Mặc định lâu dài" : "Hồ sơ hiện tại"} · v{entry.version}</h2>
        <time className="subdued" dateTime={new Date(entry.timestamp * 1000).toISOString()}>
          {new Date(entry.timestamp * 1000).toLocaleString("vi-VN")}
        </time>
        {changeList(entry.changes, false)}
      </div>
      <button className="button secondary" disabled={!!draft && draft.revision_id !== entry.id}
        onClick={() => { setProblem(""); setRevision(entry); }}>{draft?.revision_id === entry.id
          ? "Kiểm tra lượt khôi phục" : "Khôi phục"}</button>
    </article>)}
    <AquaDialog open={!!revision} onClose={() => setRevision(null)} title="Xem trước khôi phục" safeFocus>
      {problem && <p className="alert" role="alert">{problem}</p>}
      {draft ? <p>Gửi lại yêu cầu đã lưu để đối chiếu kết quả.</p> : <>
        {preview.isFetching && <p role="status">Đang tải thay đổi dự kiến…</p>}
        {!preview.isFetching && preview.isError && <p role="alert">Chưa tải được bản xem trước. <button className="text-button"
          onClick={() => void preview.refetch()}>Thử lại</button></p>}
        {!preview.isFetching && !preview.isError && preview.data && <>
          <h3>{preview.data.scope === "PERSISTENT" ? "Mặc định lâu dài" : "Hồ sơ hiện tại"}</h3>
          {preview.data.changes.length ? changeList(preview.data.changes, true) : <p>Phạm vi này đã ở trạng thái được chọn.</p>}
          <h3>Nhu cầu hiệu lực trong lần tìm đang mở</h3>
          {preview.data.effective_changes.length ? changeList(preview.data.effective_changes, true)
            : <p>Nhu cầu hiệu lực giữ nguyên.</p>}
        </>}
      </>}
      <div className="panel-actions">
        <button className="button secondary" data-safe-focus onClick={() => setRevision(null)}>Đóng</button>
        <button className="button primary" disabled={restoring || (!draft && (!preview.data || preview.isFetching || preview.isError))}
          onClick={() => void restore()}>{restoring ? "Đang kiểm tra…"
            : draft ? "Xác nhận lại khôi phục" : "Xác nhận khôi phục"}</button>
      </div>
    </AquaDialog>
  </section>;
}
