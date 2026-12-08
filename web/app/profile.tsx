"use client";

import { useState } from "react";
import { ApiError, api, type Field, type Item, type Operation, type Profile, type Receipt,
         type Scope, type Strength, type Versions, type ViewScope } from "./contracts";

const groups: Record<string, string> = {
  property_type: "Loại nhà", budget: "Ngân sách", location: "Vị trí", occupant_count: "Số người ở",
  move_in_date: "Thời điểm chuyển", commute: "Di chuyển", floor_area: "Diện tích", furnishing_level: "Nội thất",
  amenities: "Tiện nghi", living_rules: "Điều kiện sinh hoạt", lease_duration: "Thời hạn thuê", priorities: "Ưu tiên",
};
const options: Record<string, string> = {
  ROOM: "Phòng trọ", STUDIO: "Studio", APARTMENT: "Căn hộ", HOUSE: "Nhà nguyên căn", SHARED_ROOM: "Ở ghép",
  RENT_ONLY: "Tiền thuê", TOTAL_COST: "Tổng chi phí", WALK: "Đi bộ", BICYCLE: "Xe đạp", MOTORBIKE: "Xe máy",
  CAR: "Ô tô", PUBLIC_TRANSIT: "Phương tiện công cộng", NONE: "Không nội thất", BASIC: "Cơ bản", FULL: "Đầy đủ",
  FLEXIBLE: "Linh hoạt", CAT: "Mèo", DOG: "Chó", BIRD: "Chim", OTHER: "Khác",
};

export function formatValue(item: Item | undefined, field?: Field, fields: Field[] = []): string {
  if (!item || item.state === "UNKNOWN") return "Chưa xác định";
  if (item.state === "INDIFFERENT") return "Không quan tâm";
  const value = item.value;
  if (typeof value === "boolean") return value ? "Có" : "Không";
  if (typeof value === "number") {
    const unit = field?.group === "budget" ? "đ/tháng" : field?.group === "floor_area" ? "m²"
      : field?.group === "commute" ? "phút" : field?.group === "occupant_count" ? "người" : "";
    return [new Intl.NumberFormat("vi-VN").format(value), unit].filter(Boolean).join(" ");
  }
  if (Array.isArray(value)) return value.map(part => options[part] ?? part).join(", ");
  if (value && typeof value === "object") {
    const data = value as Record<string, unknown>;
    if ("start" in data) return data.end && data.end !== data.start
      ? `${data.start} đến ${data.end}` : String(data.start);
    if ("min_months" in data) return `${data.min_months}–${data.max_months} tháng`;
    const names = (key: string) => fields.find(candidate => candidate.key === key)?.label ?? key;
    const order = (data.order as string[] | undefined)?.map(names).join(" › ");
    const weights = Object.entries((data.weights ?? {}) as Record<string, number>)
      .map(([key, weight]) => `${names(key)} ${weight}`).join(", ");
    return [order, weights].filter(Boolean).join(" · ");
  }
  return options[String(value)] ?? String(value ?? "");
}

type Form = { key: string; operation: Operation; strength: Strength | ""; scope: Scope; value: string;
              end: string; weights: string; custom: boolean; versions: Versions };

export default function ProfilePanel({ profile, fields, scope, onScope, search, onSave, onHistory }: {
  profile?: Profile; fields: Field[]; scope: ViewScope; onScope: (scope: ViewScope) => void;
  search?: string; onSave: (receipt: Receipt, scope: Scope) => void; onHistory: () => void;
}) {
  const [form, setForm] = useState<Form | null>(null);
  const [problem, setProblem] = useState("");
  const [conflict, setConflict] = useState<Profile | null>(null);
  const [busy, setBusy] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [pending, setPending] = useState<{ identity: string; id: string } | null>(null);
  const items = profile?.profile.items ?? {};
  const keyFields = ["budget.max", "budget.target", "location.area", "location.anchor", "property_type"];
  const fixed = ["budget.max", "location.area", "property_type"];
  const visible = fields.filter(field => expanded || items[field.key] || fixed.includes(field.key))
    .sort((a, b) => (keyFields.includes(a.key) ? keyFields.indexOf(a.key) : 99)
                  - (keyFields.includes(b.key) ? keyFields.indexOf(b.key) : 99));

  function start(key?: string) {
    if (!profile) return;
    setProblem("");
    setConflict(null);
    const initial = key ?? "budget.max";
    const value = items[initial]?.value;
    const data = value && typeof value === "object" && !Array.isArray(value)
      ? value as Record<string, unknown> : null;
    setForm({
      key: initial, operation: "SET", strength: items[initial]?.strength ?? "",
      scope: scope === "PERSISTENT" ? "PERSISTENT" : "CURRENT_SEARCH",
      value: data ? String(data.start ?? data.min_months ?? (data.order as string[] | undefined)?.join(", ") ?? "")
        : Array.isArray(value) ? value.join(", ") : value != null ? String(value) : "",
      end: data ? String(data.end ?? data.max_months ?? "") : "",
      weights: data?.weights ? Object.entries(data.weights).map(([k, v]) => k + "=" + v).join(", ") : "",
      custom: Array.isArray(value),
      versions: profile.versions,
    });
  }

  function valueFor(field: Field, draft: Form): unknown {
    const raw = draft.value.trim();
    const list = raw.split(",").map(entry => entry.trim()).filter(Boolean);
    if (field.kind === "integer" || field.kind === "decimal") return Number(raw);
    if (field.kind === "boolean" || (field.kind === "pets" && !draft.custom)) return raw === "true";
    if (field.kind === "enum_list" || field.kind === "pets") return list;
    if (field.kind === "date_window") return { start: raw, end: draft.end || null,
      precision: draft.end && draft.end !== raw ? "RANGE" : "DAY", timezone: "Asia/Ho_Chi_Minh" };
    if (field.kind === "month_range") return { min_months: Number(raw), max_months: Number(draft.end || raw) };
    if (field.kind === "priorities") {
      const weights: Record<string, number> = {};
      for (const pair of draft.weights.split(",").map(entry => entry.trim()).filter(Boolean)) {
        const [key, weight, extra] = pair.split("=").map(entry => entry.trim());
        if (!key || !weight || extra !== undefined || !Number.isFinite(Number(weight))) {
          throw new Error("Nhập trọng số theo dạng trường=số.");
        }
        weights[key] = Number(weight);
      }
      return { ...(list.length ? { order: list } : {}), ...(Object.keys(weights).length ? { weights } : {}) };
    }
    return raw;
  }

  const field = fields.find(entry => entry.key === form?.key);
  const change = (fields: Partial<Form>) => setForm(previous => previous ? { ...previous, ...fields } : null);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (!form || !field || !search || !profile || busy) return;
    setBusy(true);
    setProblem("");
    try {
      const operation = { op: form.operation, field: form.key,
        ...(form.operation === "SET" ? { value: valueFor(field, form), strength: form.strength || null } : {}) };
      const payload = { scope: form.scope, expected_versions: conflict?.versions ?? form.versions, operations: [operation] };
      const identity = [search, JSON.stringify(payload)].join("/");
      const id = pending?.identity === identity ? pending.id : crypto.randomUUID();
      setPending({ identity, id });
      const receipt = await api<Receipt>("/preferences?search_id=" + search, {
        method: "PATCH", body: JSON.stringify({ operation_id: id, ...payload }),
      });
      setForm(null);
      setConflict(null);
      setPending(null);
      onSave(receipt, form.scope);
    } catch (error) {
      if (error instanceof ApiError && error.payload.status === "VERSION_CONFLICT" && error.payload.snapshot) {
        setConflict(error.payload.snapshot);
        setProblem("Hồ sơ vừa thay đổi. Kiểm tra giá trị mới trước khi lưu lại.");
      } else {
        setProblem(error instanceof ApiError && error.httpStatus === 422
          ? "Giá trị chưa hợp lệ. Kiểm tra dữ liệu hoặc chọn cách cập nhật khác."
          : error instanceof Error ? error.message : "Chưa xác nhận được thay đổi.");
      }
    } finally {
      setBusy(false);
    }
  }

  return <aside className="profile-panel">
    <div className="panel-heading">
      <div><h2>Hồ sơ nhu cầu</h2><p>Lưu theo đợt tìm hoặc dùng lâu dài.</p></div>
      <button className="icon-button" aria-label="Xem lịch sử thay đổi" title="Lịch sử thay đổi"
        onClick={onHistory} disabled={!search}>↶</button>
    </div>
    <div className="scope-tabs" role="group" aria-label="Phạm vi hồ sơ">
      {([["EFFECTIVE", "Đang dùng"], ["CURRENT_SEARCH", "Đợt này"], ["PERSISTENT", "Mặc định"]] as const)
        .map(([key, label]) => <button key={key} aria-pressed={scope === key} onClick={() => onScope(key)}>{label}</button>)}
    </div>
    {profile && <p className="profile-version">Đợt này v{profile.versions.current_search} · Mặc định v{profile.versions.persistent}</p>}
    <div className="profile-list">
      {visible.map(entry => {
        const item = items[entry.key];
        return <button className="profile-row" key={entry.key} onClick={() => start(entry.key)} disabled={!profile}>
          <span><small>{entry.label}</small><strong className={item?.state === "KNOWN" ? "" : "subdued"}>
            {formatValue(item, entry, fields)}</strong></span>
          <span className="row-status">
            {scope === "EFFECTIVE" && item?.scope === "PERSISTENT" && <small>Mặc định</small>}
            {item?.strength && <small className={item.strength === "HARD" ? "hard" : ""}>
              {item.strength === "HARD" ? "Bắt buộc" : "Linh hoạt"}</small>}
            <span aria-hidden="true">›</span>
          </span>
        </button>;
      })}
    </div>
    {profile?.profile.unresolved_notes.length ? <section className="notes">
      <h3>Cần làm rõ</h3>
      <ul>{profile.profile.unresolved_notes.filter(note => note.status !== "RESOLVED")
        .map((note, index) => <li key={index}>{note.text}</li>)}</ul>
    </section> : null}
    <div className="panel-actions">
      <button className="text-button" onClick={() => setExpanded(!expanded)} disabled={!profile}>
        {expanded ? "Thu gọn" : "Xem tất cả tiêu chí"}
      </button>
      <button className="button secondary" onClick={() => start()} disabled={!profile}>Sửa hồ sơ</button>
    </div>
    {form && field && <dialog open className="dialog" aria-label="Sửa hồ sơ">
      <form onSubmit={save}>
        <div className="panel-heading"><h2>Sửa hồ sơ</h2>
          <button type="button" className="icon-button" aria-label="Đóng" onClick={() => setForm(null)}>×</button></div>
        <label>Tiêu chí
          <select value={form.key} onChange={event => change({ key: event.target.value, value: "", end: "",
            weights: "", custom: false, strength: "" })}>
            {Object.entries(groups).map(([key, label]) => <optgroup key={key} label={label}>
              {fields.filter(entry => entry.group === key).map(entry => <option key={entry.key} value={entry.key}>{entry.label}</option>)}
            </optgroup>)}
          </select>
        </label>
        <div className="form-grid">
          <label>Phạm vi<select value={form.scope} onChange={event => change({
            scope: event.target.value as Scope, operation: "SET",
          })}><option value="CURRENT_SEARCH">Đợt tìm này</option><option value="PERSISTENT">Mặc định lâu dài</option>
          </select></label>
          <label>Thao tác<select value={form.operation} onChange={event => change({ operation: event.target.value as Operation })}>
            <option value="SET">Đặt giá trị</option><option value="CLEAR">Để chưa xác định</option>
            <option value="MARK_INDIFFERENT">Không quan tâm</option>
            {form.scope === "CURRENT_SEARCH" && <option value="RESET_TO_DEFAULT">Dùng lại mặc định</option>}
          </select></label>
        </div>
        {form.operation === "SET" && <>
          {field.kind === "pets" && <label className="check"><input type="checkbox" checked={form.custom}
            onChange={event => change({ custom: event.target.checked, value: "" })} />Chọn loại thú cưng</label>}
          {field.kind === "boolean" || (field.kind === "pets" && !form.custom)
            ? <label>Giá trị<select required value={form.value} onChange={event => change({ value: event.target.value })}>
                <option value="">Chọn giá trị</option><option value="true">Có</option><option value="false">Không</option></select></label>
            : field.kind === "enum"
              ? <label>Giá trị<select required value={form.value} onChange={event => change({ value: event.target.value })}>
                  <option value="">Chọn giá trị</option>{field.options?.map(value =>
                    <option key={value} value={value}>{options[value] ?? value}</option>)}</select></label>
              : (field.kind === "enum_list" || (field.kind === "pets" && form.custom)) && field.options?.length
                ? <label>Giá trị<select multiple required value={form.value.split(",").map(entry => entry.trim()).filter(Boolean)}
                    onChange={event => change({ value: Array.from(event.target.selectedOptions).map(option => option.value).join(", ") })}>
                    {field.options.map(value => <option key={value} value={value}>{options[value] ?? value}</option>)}</select></label>
                : <label>{field.kind === "priorities" ? "Thứ tự ưu tiên (mã trường)" : field.kind === "date_window" ? "Từ ngày" : "Giá trị"}
                    <input value={form.value} required={field.kind !== "priorities"}
                      type={field.kind === "date_window" ? "date" : ["integer", "decimal", "month_range"].includes(field.kind) ? "number" : "text"}
                      step={field.kind === "decimal" ? "any" : undefined} min={field.minimum ?? undefined} max={field.maximum ?? undefined}
                      onChange={event => change({ value: event.target.value })}
                      placeholder={field.kind === "priorities" ? "location.anchor, floor_area.min" : undefined} /></label>}
          {["date_window", "month_range"].includes(field.kind) && <label>
            {field.kind === "date_window" ? "Đến ngày" : "Đến tháng (tùy chọn)"}
            <input type={field.kind === "date_window" ? "date" : "number"} value={form.end}
              onChange={event => change({ end: event.target.value })} /></label>}
          {field.kind === "priorities" && <label>Trọng số từng tiêu chí
            <input value={form.weights} onChange={event => change({ weights: event.target.value })}
              placeholder="location.anchor=60, floor_area.min=40" /></label>}
          <label>Mức cần thiết<select value={form.strength} onChange={event => change({ strength: event.target.value as Strength | "" })}>
            <option value="">Chưa xác định</option><option value="SOFT">Linh hoạt</option>
            <option value="HARD">Bắt buộc</option></select></label>
        </>}
        {problem && <p role="alert" className="alert">{problem}
          {conflict && <span> Giá trị đang dùng: {formatValue(conflict.profile.items[field.key], field, fields)}.</span>}</p>}
        <button className="button primary" disabled={busy}>{busy ? "Đang lưu…" : conflict ? "Lưu theo bản mới" : "Lưu thay đổi"}</button>
      </form>
    </dialog>}
  </aside>;
}
