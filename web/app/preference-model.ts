import type { Field, Item, Operation, Profile, Scope, Strength, Versions } from "./contracts";

export const groupLabels: Record<string, string> = {
  property_type: "Loại nhà", budget: "Ngân sách", location: "Vị trí", occupant_count: "Số người ở",
  move_in_date: "Thời điểm chuyển", commute: "Di chuyển", floor_area: "Diện tích", furnishing_level: "Nội thất",
  amenities: "Tiện nghi", living_rules: "Điều kiện sinh hoạt", lease_duration: "Thời hạn thuê", priorities: "Ưu tiên",
};

export const catalogGroups = [
  { name: "Ngân sách và khu vực", groups: ["budget", "location", "commute"] },
  { name: "Nhà và tiện nghi", groups: ["property_type", "floor_area", "furnishing_level", "amenities"] },
  { name: "Nhu cầu sinh hoạt", groups: ["occupant_count", "living_rules"] },
  { name: "Thời gian và ưu tiên", groups: ["move_in_date", "lease_duration", "priorities"] },
];

export const optionLabels: Record<string, string> = {
  ROOM: "Phòng trọ", STUDIO: "Studio", APARTMENT: "Căn hộ", HOUSE: "Nhà nguyên căn", SHARED_ROOM: "Ở ghép",
  RENT_ONLY: "Tiền thuê", TOTAL_COST: "Tổng chi phí", WALK: "Đi bộ", BICYCLE: "Xe đạp", MOTORBIKE: "Xe máy",
  CAR: "Ô tô", PUBLIC_TRANSIT: "Phương tiện công cộng", NONE: "Không nội thất", UNFURNISHED: "Không nội thất",
  BASIC: "Cơ bản", FULL: "Đầy đủ", FLEXIBLE: "Linh hoạt", CAT: "Mèo", DOG: "Chó", BIRD: "Chim", OTHER: "Khác",
};

export function priorityLabel(key: string, fields: Field[]) {
  return fields.find(field => field.key === key)?.label ?? groupLabels[key] ?? "Tiêu chí khác";
}

export function valueUnit(field?: Pick<Field, "group">) {
  if (field?.group === "budget") return "đ/tháng";
  if (field?.group === "floor_area") return "m²";
  if (field?.group === "commute") return "phút";
  if (field?.group === "occupant_count") return "người";
  return "";
}

export function formatValue(item: Pick<Item, "state" | "value" | "option_order"> | undefined, field?: Pick<Field, "group">, fields: Field[] = []): string {
  if (!item || item.state === "UNKNOWN") return "Chưa xác định";
  if (item.state === "INDIFFERENT") return "Không quan tâm";
  const value = item.value;
  if (typeof value === "boolean") return value ? "Có" : "Không";
  if (typeof value === "number") {
    return [new Intl.NumberFormat("vi-VN").format(value), valueUnit(field)].filter(Boolean).join(" ");
  }
  if (Array.isArray(value)) {
    const names = (options: string[], separator = ", ") => options.map(part => optionLabels[part] ?? part).join(separator);
    const order = item.option_order ?? [];
    if (!order.length) return names(value);
    const others = value.filter(option => !order.includes(option));
    return "Ưu tiên " + names(order, " → ") + (others.length ? " · Cũng nhận " + names(others) : "");
  }
  if (value && typeof value === "object") {
    const data = value as Record<string, unknown>;
    if ("start" in data) {
      const shortDate = (date: string) => date.split("-").reverse().join("/");
      const start = shortDate(String(data.start));
      const end = data.end && data.end !== data.start ? shortDate(String(data.end)) : "";
      return end ? [start, end].join(" – ") : start;
    }
    if ("min_months" in data) return `${data.min_months}–${data.max_months} tháng`;
    const order = (data.order as string[] | undefined)?.map(key => priorityLabel(key, fields)).join(" › ");
    const weights = Object.entries((data.weights ?? {}) as Record<string, number>)
      .map(([key, weight]) => `${priorityLabel(key, fields)} ${weight}`).join(", ");
    return [order, weights].filter(Boolean).join(" · ");
  }
  return optionLabels[String(value)] ?? String(value ?? "");
}

const core = ["budget.max", "budget.target", "location.area", "location.anchor", "property_type", "budget.cost_scope"];

export function summaryFields(fields: Field[], items: Record<string, Item>) {
  const rank = (field: Field) => {
    const index = core.indexOf(field.key);
    return index >= 0 ? index : items[field.key]?.strength === "HARD" ? core.length : core.length + 1;
  };
  return fields.filter(field => items[field.key] && items[field.key].state !== "UNKNOWN")
    .sort((a, b) => rank(a) - rank(b)).slice(0, 6);
}

type DateValue = { start: string; end?: string | null; precision: string; [key: string]: unknown };
export type Conflict = { target: { versions: Versions; item?: Item } | null };
export type Draft = {
  field: string; scope: Scope; versions: Versions; operation: Operation; strength: Strength | "";
  value: string; end: string; choices: string[]; optionOrder: string[]; custom: boolean; weights: Record<string, string>;
  originalDate?: DateValue; conflict?: Conflict;
};

export function createDraft(field: string, scope: Scope, profile: Profile): Draft {
  const item = profile.profile.items[field];
  const value = item?.value;
  const data = value && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : null;
  return {
    field, scope, versions: profile.versions,
    operation: item?.state === "INDIFFERENT" ? "MARK_INDIFFERENT" : "SET", strength: item?.strength ?? "",
    value: data ? String(data.start ?? data.min_months ?? "") : value != null && !Array.isArray(value) ? String(value) : "",
    end: data ? String(data.end ?? data.max_months ?? "") : "",
    choices: Array.isArray(value) ? value : (data?.order as string[] | undefined) ?? [],
    optionOrder: item?.option_order ?? [],
    custom: Array.isArray(value),
    weights: Object.fromEntries(Object.entries(data?.weights ?? {}).map(([key, weight]) => [key, String(weight)])),
    ...(data && "start" in data ? { originalDate: data as DateValue } : {}),
  };
}

function draftValue(field: Field, draft: Draft): unknown {
  const raw = draft.value.trim();
  switch (field.kind) {
    case "integer":
    case "decimal":
      return Number(raw);
    case "pets":
      if (draft.custom) {
        if (!draft.choices.length) throw new Error("Chọn ít nhất một loại thú cưng.");
        return draft.choices;
      }
      return raw === "true";
    case "boolean":
      return raw === "true";
    case "enum_list":
      if (!draft.choices.length) throw new Error("Chọn ít nhất một giá trị.");
      return draft.choices;
    case "date_window":
      if (draft.end && draft.end < raw) throw new Error("Ngày kết thúc phải từ ngày bắt đầu trở đi.");
      if (draft.originalDate?.start === raw && (draft.originalDate.end ?? "") === draft.end) {
        return draft.originalDate;
      }
      return { start: raw, end: draft.end || null,
        precision: draft.end && draft.end !== raw ? "RANGE" : "DAY", timezone: "Asia/Ho_Chi_Minh" };
    case "month_range":
      if (draft.end && Number(draft.end) < Number(raw)) throw new Error("Số tháng tối đa phải từ mức tối thiểu trở lên.");
      return { min_months: Number(raw), max_months: Number(draft.end || raw) };
    case "priorities": {
      const weights = Object.fromEntries(Object.entries(draft.weights)
        .filter(([, weight]) => weight !== "").map(([key, weight]) => [key, Number(weight)]));
      if (!draft.choices.length && !Object.keys(weights).length) throw new Error("Thêm ít nhất một ưu tiên hoặc trọng số.");
      return { order: draft.choices, weights };
    }
    default:
      if (!raw) throw new Error("Nhập giá trị cho tiêu chí này.");
      return raw;
  }
}

export type PendingEdit = { scope: Scope; field: string; body: string; id: string };

export function prepareEdit(field: Field, draft: Draft): PendingEdit {
  const ranked = draft.operation === "SET" && field.kind === "enum_list" && draft.choices.length > 1
    ? draft.optionOrder.filter(choice => draft.choices.includes(choice)) : [];
  const operation = { op: draft.operation, field: field.key,
    ...(ranked.length ? {option_order: ranked} : {}),
    ...(draft.operation === "SET" ? { value: draftValue(field, draft), strength: draft.strength || null } : {}) };
  const id = crypto.randomUUID();
  return {
    scope: draft.scope, field: draft.field, id,
    body: JSON.stringify({ operation_id: id, scope: draft.scope,
      expected_versions: draft.conflict?.target?.versions ?? draft.versions, operations: [operation] }),
  };
}
