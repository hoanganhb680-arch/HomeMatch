"use client";

import { Icon } from "./interface-icon";
import { useEffect, useRef, useState, useSyncExternalStore, type FormEvent, type RefObject } from "react";
import { useBackLayer } from "./workspace-history";
import { AquaDialog } from "./aqua-dialog";
import {
  ApiError, api, formatCondition, type Field, type Item, type Operation, type Profile, type Receipt,
  type Scope, type Strength, type ViewScope,
} from "./contracts";
import { editGroups, ValueControls } from "./preference-controls";
import { createDraft, formatValue, prepareEdit, summaryFields, type Draft, type PendingEdit } from "./preference-model";
import {
  discardDraft, draftKey, notifyEdits, readRaw, readStored, recentKey, saveDraft, savingProfiles,
  storeValue, watchEdits,
} from "./profile-storage";
import "./preferences.css";

export { formatValue } from "./preference-model";

const scopes: Record<Scope, string> = { CURRENT_SEARCH: "Hiện tại", PERSISTENT: "Mặc định" };
const operations: Record<Operation, string> = {
  SET: "Đặt giá trị", CLEAR: "Để chưa xác định", MARK_INDIFFERENT: "Không quan tâm",
  RESET_TO_DEFAULT: "Dùng lại mặc định",
};
const affectedScope: Record<Operation, string> = {
  SET: "", CLEAR: "Tiêu chí sẽ hiển thị là “Chưa xác định”.",
  MARK_INDIFFERENT: "Tiêu chí sẽ hiển thị là “Không quan tâm”.",
  RESET_TO_DEFAULT: "Hiện tại sẽ dùng giá trị trong hồ sơ mặc định nếu có.",
};

type ProfileFieldRowProps = {
  entry: Field; item?: Item; fields: Field[]; scope: ViewScope; summary: boolean;
  prefix: string; search?: string; ready: boolean; pending: PendingEdit | null;
  onStart: (entry: Field, trigger: HTMLButtonElement) => void;
};

function ProfileFieldRow({
  entry, item, fields, scope, summary, prefix, search, ready, pending, onStart,
}: ProfileFieldRowProps) {
  const hasDraft = search && (readRaw(draftKey(prefix, entry.key, "CURRENT_SEARCH"))
    || readRaw(draftKey(prefix, entry.key, "PERSISTENT")));
  const iconName = entry.group === "budget" ? "wallet" : entry.group === "location" ? "pin"
    : entry.key === "property_type" ? "house" : "settings";
  return <button className="profile-row" onClick={event => onStart(entry, event.currentTarget)} disabled={!ready || !!pending}>
    {summary && <span className="field-icon" aria-hidden="true">
      <Icon name={iconName} size={17} />
    </span>}
    <span className="preference-row-copy">
      <small>{entry.label}</small>
      <strong className={!item || item.state === "UNKNOWN" ? "subdued" : undefined}>
        {formatValue(item, entry, fields)}
        {item && "cost_scope" in item && <small> · {item.cost_scope === "TOTAL_COST" ? "Tổng cả phí"
          : item.cost_scope === "RENT_ONLY" ? "Riêng tiền thuê" : "Chưa rõ phạm vi chi phí"}</small>}
      </strong>
    </span>
    <span className="row-status">
      <span className="preference-badges">
        {item && (scope === "EFFECTIVE" || summary) && <small>{scopes[item.scope]}</small>}
        {item?.strength && <small className={item.strength === "HARD" ? "hard" : ""}>
          {item.strength === "HARD" ? "Bắt buộc" : "Linh hoạt"}
        </small>}
        {hasDraft && <small>Bản nháp</small>}
      </span>
      <span className="preference-edit-action">Sửa</span>
    </span>
  </button>;
}

type ProfileEditorFormProps = {
  field: Field; draft: Draft; fields: Field[]; items: Record<string, Item>; scope: ViewScope;
  prefix: string; defaults: boolean; busy: boolean; pending: PendingEdit | null; problem: string;
  editorHeading: RefObject<HTMLHeadingElement | null>;
  onChange: (patch: Partial<Draft>) => void;
  onChangeScope: (target: Scope) => void;
  onSave: (event: FormEvent<HTMLFormElement>) => void;
  onDiscard: () => void;
};

function ProfileEditorForm({
  field, draft, fields, items, scope, prefix, defaults, busy, pending, problem, editorHeading,
  onChange, onChangeScope, onSave, onDiscard,
}: ProfileEditorFormProps) {
  return <form className="preference-form" onSubmit={onSave}>
    <div className="preference-field-heading">
      <h3 ref={editorHeading} tabIndex={-1}>{field.label}</h3>
      <p>{field.description}</p>
    </div>
    {scope === "PERSISTENT" && draft.scope === "CURRENT_SEARCH" &&
      <p className="notice">Bạn đang xem mặc định. Lần sửa này chỉ áp dụng cho hồ sơ hiện tại. Chọn “Mặc định lâu dài” để lưu cho những lần sau.</p>}
    <fieldset className="preference-editable" disabled={busy || Boolean(pending)}>
      <div className="preference-form-grid">
        <label>Phạm vi
          <select value={draft.scope} disabled={defaults} onChange={event => onChangeScope(event.target.value as Scope)}>
            {Object.keys(scopes).map(key => <option key={key} value={key}>
              {key === "PERSISTENT" ? "Mặc định lâu dài" : "Hồ sơ hiện tại"}
              {key !== draft.scope && readStored<Draft>(draftKey(prefix, field.key, key as Scope)) ? " · Có bản nháp" : ""}
            </option>)}
          </select>
        </label>
        <label>Thao tác
          <select value={draft.operation} onChange={event => onChange({ operation: event.target.value as Operation })}>
            {Object.entries(operations).filter(([key]) => draft.scope === "CURRENT_SEARCH" || key !== "RESET_TO_DEFAULT")
              .map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
        </label>
      </div>
      {draft.operation === "RESET_TO_DEFAULT" && items["budget.cost_scope"]?.bound_amounts?.length === 1 &&
        items["budget.cost_scope"].bound_amounts?.includes(field.key) &&
        <p className="notice">Phạm vi chi phí đã lưu cùng mức này cũng sẽ trở về mặc định.</p>}
      {draft.operation === "SET" ? <>
        <ValueControls field={field} draft={draft} fields={fields} change={onChange} />
        <label>Mức cần thiết
          <select value={draft.strength} onChange={event => onChange({ strength: event.target.value as Strength | "" })}>
            <option value="">Chưa xác định</option><option value="SOFT">Linh hoạt</option><option value="HARD">Bắt buộc</option>
          </select>
        </label>
      </> : <p className="preference-help">{affectedScope[draft.operation]}</p>}
      {draft.scope === "PERSISTENT" && <p className="preference-help">Áp dụng cho các hồ sơ dùng mặc định.</p>}
      {draft.scope === "CURRENT_SEARCH" && items[field.key]?.scope === "PERSISTENT"
        && <p className="preference-help">Tiêu chí đang xem lấy từ mặc định. Lượt sửa áp dụng cho hồ sơ hiện tại.</p>}
    </fieldset>
    {draft.conflict?.target && !pending && <div className="alert" role="alert">
      <p>Hồ sơ vừa thay đổi. Kiểm tra giá trị mới trước khi lưu lại.</p>
      <p>{scopes[draft.scope]} · {formatValue(draft.conflict.target.item, field, fields)}</p>
    </div>}
    {problem && <p role="alert" className="alert">{problem}</p>}
    {pending && !busy && <p role="alert" className="alert">Chưa xác nhận được lượt lưu. Xác nhận lại để nhận kết quả.</p>}
    <div className="preference-form-actions">
      <button type="button" className="text-button" disabled={busy || Boolean(pending)} onClick={onDiscard}>Bỏ bản nháp</button>
      <button className="button primary" disabled={busy}>
        {busy ? "Đang kiểm tra…" : pending ? "Xác nhận lại lượt lưu" : draft.conflict?.target ? "Lưu theo bản mới"
          : draft.conflict ? "Kiểm tra lại hồ sơ" : "Lưu thay đổi"}
      </button>
    </div>
  </form>;
}

type ProfilePanelProps = {
  profile?: Profile; fields: Field[]; scope: ViewScope; onScope: (scope: ViewScope) => void;
  search?: string; account: string; mode?: "summary" | "review" | "defaults"; inSheet?: boolean;
  onSave: (receipt: Receipt, scope: Scope, searchId: string) => void; onHistory: () => void; onReview?: () => void; onAssess?: () => void; onSaved?: () => void;
};

export default function ProfilePanel({
  profile, fields, scope, onScope, search, account, mode = "summary", inSheet = false, onSave, onHistory, onReview, onAssess, onSaved,
}: ProfilePanelProps) {
  const prefix = "homematch-preference:" + JSON.stringify([account, search]);
  const pendingKey = prefix + ":pending";
  const pendingRaw = useSyncExternalStore(watchEdits, () => readRaw(pendingKey), () => null);
  const pending = pendingRaw ? readStored<PendingEdit>(pendingKey) : null;
  const busy = useSyncExternalStore(watchEdits, () => savingProfiles.has(prefix), () => false);
  const [editor, setEditor] = useState<{ prefix: string; draft: Draft | null } | null>(null);
  const [problem, setProblem] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const lastControl = useRef<HTMLButtonElement>(null);
  const sheetBack = useRef<HTMLButtonElement>(null);
  const editorHeading = useRef<HTMLHeadingElement>(null);
  const historyControl = useRef<HTMLButtonElement>(null);
  const activeEditor = editor?.prefix === prefix ? editor : null;
  const open = activeEditor !== null;
  const draft = activeEditor?.draft;
  const field = fields.find(entry => entry.key === draft?.field);
  const defaults = mode === "defaults";
  const summary = mode === "summary";
  const items = profile?.profile.items ?? {};
  const activeFields = summaryFields(fields, items);
  const availableGroups = editGroups(fields);
  const notes = profile?.profile.unresolved_notes.filter(note => (note.state ?? note.status) !== "RESOLVED") ?? [];
  const filterOptions: [ViewScope, string][] = [["EFFECTIVE", "Đang dùng"],
    ["CURRENT_SEARCH", scopes.CURRENT_SEARCH], ["PERSISTENT", scopes.PERSISTENT]];
  const ready = Boolean(profile && search && fields.length);

  useEffect(() => {
    if (inSheet && open) sheetBack.current?.focus();
  }, [inSheet, open]);

  useEffect(() => {
    if (field) editorHeading.current?.focus();
  }, [field?.key]);

  function close() {
    setEditor(null);
    setProblem("");
    if (inSheet) requestAnimationFrame(() => {
      const control = lastControl.current?.isConnected ? lastControl.current : historyControl.current;
      control?.focus();
    });
  }

  useBackLayer(inSheet && open, close);

  function start(entry?: Field, trigger?: HTMLButtonElement) {
    if (!profile || !search) return;
    lastControl.current = trigger ?? lastControl.current;
    const key = pending?.field ?? entry?.key;
    // Only resume a default draft when looking at defaults. A pending receipt
    // always keeps its original scope and operation key, even after navigation.
    const resumeDefault = key && scope === "PERSISTENT" && readStored<Scope>(recentKey(prefix, key)) === "PERSISTENT";
    const target = pending?.scope ?? (defaults || resumeDefault ? "PERSISTENT" : "CURRENT_SEARCH");
    setProblem("");
    setConfirmation("");
    setEditor({ prefix, draft: key ? readStored<Draft>(draftKey(prefix, key, target)) ?? createDraft(key, target, profile) : null });
  }

  function change(patch: Partial<Draft>) {
    if (!draft || pending || busy) return;
    const next = { ...draft, ...patch };
    saveDraft(prefix, next);
    setEditor({ prefix, draft: next });
  }

  function changeScope(target: Scope) {
    if (!draft || pending || busy || !profile) return;
    const saved = readStored<Draft>(draftKey(prefix, draft.field, target));
    const next: Draft = saved ?? { ...draft, scope: target, conflict: undefined, versions: profile.versions,
      operation: draft.operation === "RESET_TO_DEFAULT" ? "SET" : draft.operation };
    setProblem("");
    saveDraft(prefix, next);
    setEditor({ prefix, draft: next });
  }

  function updateConflict(current: Draft, conflict: Draft["conflict"]) {
    const next = { ...current, conflict };
    saveDraft(prefix, next);
    setEditor(previous => previous?.prefix === prefix && previous.draft?.field === next.field
      && previous.draft?.scope === next.scope ? { prefix, draft: next } : previous);
  }

  async function checkScope(current: Draft, searchId: string) {
    updateConflict(current, { target: null });
    try {
      const query = new URLSearchParams({ search_id: searchId, scope: current.scope });
      const target = await api<Profile>("/preferences?" + query, { expectedAccount: account, signal: AbortSignal.timeout(12_000) });
      if (target.scope !== current.scope) throw new Error("WRONG_SCOPE");
      updateConflict(current, { target: { versions: target.versions, item: target.profile.items[current.field] } });
    } catch {
      setProblem("Chưa đọc được hồ sơ ở phạm vi này. Kiểm tra lại trước khi lưu.");
    }
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft || !field || !search || savingProfiles.has(prefix)) return;
    const searchId = search;
    const replay = readStored<PendingEdit>(pendingKey);

    savingProfiles.add(prefix);
    notifyEdits();
    setProblem("");
    try {
      if (draft.conflict && !draft.conflict.target && !replay) {
        await checkScope(draft, searchId);
        return;
      }

      let request: PendingEdit;
      try {
        request = replay ?? prepareEdit(field, draft);
      } catch (error) {
        setProblem(error instanceof Error ? error.message : "Kiểm tra giá trị trước khi lưu.");
        return;
      }
      if (request.field !== draft.field || request.scope !== draft.scope) return;
      if (!replay) {
        saveDraft(prefix, draft);
        storeValue(pendingKey, request);
        notifyEdits();
      }

      try {
        const query = new URLSearchParams({ search_id: searchId });
        const receipt = await api<Receipt>("/preferences?" + query, {
          method: "PATCH", expectedAccount: account, body: request.body, signal: AbortSignal.timeout(12_000),
        });
        if (receipt.operation_id !== request.id || !["SUCCESS", "NO_CHANGE"].includes(receipt.status) || !receipt.versions) {
          throw new Error("UNRECOGNIZED_RECEIPT");
        }
        storeValue(pendingKey, null);
        discardDraft(prefix, request.field, request.scope);
        close();
        setConfirmation(request.scope === "PERSISTENT"
          ? receipt.status === "SUCCESS" ? "Đã lưu vào hồ sơ mặc định." : "Hồ sơ mặc định đã ở trạng thái bạn chọn."
          : receipt.status === "SUCCESS" ? "Đã lưu vào hồ sơ hiện tại." : "Hồ sơ hiện tại đã ở trạng thái bạn chọn.");
        onSave(receipt, request.scope, searchId);
      } catch (error) {
        if (error instanceof ApiError && error.payload.status === "VERSION_CONFLICT") {
          storeValue(pendingKey, null);
          notifyEdits();
          await checkScope(draft, searchId);
        } else if (error instanceof ApiError && (error.httpStatus === 422 || (!replay && [401, 403].includes(error.httpStatus)))) {
          storeValue(pendingKey, null);
          setProblem(error.httpStatus === 422 ? "Giá trị chưa hợp lệ. Kiểm tra dữ liệu hoặc chọn cách cập nhật khác."
            : "Bạn chưa có quyền thay đổi hồ sơ này.");
        }
      }
    } finally {
      savingProfiles.delete(prefix);
      notifyEdits();
    }
  }

  function discard() {
    if (!draft || pending || busy) return;
    discardDraft(prefix, draft.field, draft.scope);
    close();
  }

  const chooser = <div className="preference-chooser">
    {availableGroups.map(group => {
      const unset = group.fields.filter(entry => !items[entry.key] || items[entry.key].state === "UNKNOWN");
      return unset.length > 0 && <section key={group.name}>
        <h3>{group.name}</h3>
        {unset.map(entry => <button type="button" className="preference-choose" key={entry.key}
          onClick={() => start(entry)}>{entry.label}<span aria-hidden="true">›</span></button>)}
      </section>;
    })}
  </div>;

  const editorContent = field && draft
    ? <ProfileEditorForm field={field} draft={draft} fields={fields} items={items} scope={scope}
        prefix={prefix} defaults={defaults} busy={busy} pending={pending} problem={problem}
        editorHeading={editorHeading} onChange={change} onChangeScope={changeScope}
        onSave={save} onDiscard={discard} />
    : chooser;

  const renderRow = (entry: Field) => (
    <ProfileFieldRow key={entry.key} entry={entry} item={items[entry.key]} fields={fields}
      scope={scope} summary={summary} prefix={prefix} search={search} ready={ready}
      pending={pending} onStart={start} />
  );

  const title = defaults ? "Mặc định lâu dài" : "Hồ sơ nhu cầu";
  const editorTitle = draft ? "Sửa hồ sơ" : "Thêm tiêu chí";

  return <aside className={`preferences profile-panel preferences-${mode}${inSheet ? " preferences-sheet" : ""}`}
    onKeyDown={event => {
      if (inSheet && open && event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        close();
      }
    }}>
    <div hidden={inSheet && open}>
      <header className="preference-heading">
        <div>{!inSheet && <h2>{title}</h2>}
          {inSheet && summary && ready && activeFields.length > 0 && <h3 className="profile-section-title">Đang áp dụng</h3>}
          {defaults && <p>Dùng lại tiêu chí cho các cuộc chat sau.</p>}</div>
        <button ref={historyControl} className="icon-button" type="button" aria-label="Xem lịch sử thay đổi" title="Lịch sử thay đổi"
          onClick={onHistory} disabled={!search}>
          <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" strokeWidth="1.6"
            strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M3 12a9 9 0 1 1 2.7 6.4M3 6v6h6m3-5v5l3 2" />
          </svg>
        </button>
      </header>
      {confirmation && <p className="preference-confirmation" role="status">{confirmation}</p>}
      {!summary && !defaults && <div className="scope-tabs" role="group" aria-label="Phạm vi hồ sơ">
        {filterOptions.map(([key, label]) => <button type="button" key={key} aria-pressed={scope === key}
          onClick={() => onScope(key)}>{label}</button>)}
      </div>}
      {pending && !open && <div><p className="subdued">Có một lượt lưu đang chờ xác nhận ở phạm vi {scopes[pending.scope]}.</p><button type="button" className="preference-resume button secondary" disabled={!ready}
        onClick={event => start(undefined, event.currentTarget)}>
        {busy ? "Xem lượt lưu đang xử lý" : "Xác nhận lại lượt lưu"}
      </button></div>}
      {summary ? <>
        {!inSheet && ready && activeFields.length > 0 && <h3 className="profile-section-title">Đang áp dụng</h3>}
        <div className="profile-list">
          {activeFields.map(renderRow)}
          {activeFields.length === 0 && <p className="preference-empty">{!search
            ? "Tạo một cuộc chat để lưu nhu cầu của bạn."
            : profile ? "Bạn có thể thêm tiêu chí tại đây hoặc mô tả nhu cầu trong chat." : "Đang tải hồ sơ nhu cầu…"}</p>}
        </div>
        <div className="preference-panel-actions">
          <button type="button" className="button secondary" onClick={event => start(undefined, event.currentTarget)}
            disabled={!ready || !!pending || !fields.some(entry => !items[entry.key] || items[entry.key].state === "UNKNOWN")}>
            <span aria-hidden="true">＋ </span>Thêm tiêu chí
          </button>
          {onReview && <button type="button" className="text-button" onClick={onReview} disabled={!search}><Icon name="list" size={16}/> Xem lại nhu cầu</button>}
          {onAssess && <button type="button" className="text-button" onClick={onAssess} disabled={!ready}><Icon name="map" size={16}/> Đối chiếu tin thuê</button>}
          {onSaved && <button type="button" className="text-button" onClick={onSaved} disabled={!search}><Icon name="list" size={16}/> Phòng đã lưu</button>}
        </div>
      </> : <>
        {profile && <p className="profile-version">{defaults ? `Mặc định v${profile.versions.persistent}`
          : `Hiện tại v${profile.versions.current_search} · Mặc định v${profile.versions.persistent}`}</p>}
        <div className="preference-panel-actions preference-review-actions">
          <button type="button" className="button secondary" disabled={!ready || !!pending || !fields.some(entry =>
            !items[entry.key] || items[entry.key].state === "UNKNOWN")} onClick={event => start(undefined, event.currentTarget)}>
            <span aria-hidden="true">＋ </span>Thêm tiêu chí
          </button>
        </div>
        {ready ? <div className="preference-groups">{availableGroups.map((group, index) => {
          const count = group.fields.filter(entry => items[entry.key]?.state && items[entry.key].state !== "UNKNOWN").length;
          return <details key={group.name} open={index === 0 || count > 0}>
            <summary>{group.name}<small>{count}/{group.fields.length} đã có</small></summary>
            <div className="profile-list">{group.fields.map(renderRow)}</div>
          </details>;
        })}</div> : <p className="preference-empty">{search ? "Đang tải hồ sơ nhu cầu…" : "Tạo một cuộc chat để chỉnh hồ sơ."}</p>}
      </>}
      {!!notes.length && <section className="preference-notes">
        <h3>Cần làm rõ</h3>
        <ul>{notes.map((note, index) => <li key={index}>{formatCondition(note)}</li>)}</ul>
      </section>}
    </div>
    {inSheet ? open && <section className="preference-sheet-editor" aria-label={editorTitle}>
      <button ref={sheetBack} type="button" className="text-button preference-back" onClick={close}>← Quay lại hồ sơ</button>
      <h2>{editorTitle}</h2>
      {editorContent}
    </section> : <AquaDialog open={open} title={editorTitle} onClose={close} className="preference-dialog">
      {open && editorContent}
    </AquaDialog>}
  </aside>;
}
