export const labels = {
  rent: "Tiền thuê",
  fees: "Phí dịch vụ",
  parking: "Gửi xe",
  utilities: "Điện nước",
};
export const maxAmount = 1_000_000_000;
export const validAmount = (n, min = 0) =>
  Number.isSafeInteger(n) && n >= min && n <= maxAmount;
export const validId = (id) =>
  typeof id === "string" &&
  /^[A-Za-z0-9_-]+$/.test(id) &&
  !(id in Object.prototype);
export const validIds = (ids) =>
  Array.isArray(ids) && ids.every(validId) && new Set(ids).size === ids.length;
export const feeKeys = Object.keys(labels).slice(1);
export const validFees = (row) =>
  feeKeys.every((k) => row?.[k] === null || validAmount(row?.[k]));

export function validRooms(items) {
  return (
    Array.isArray(items) &&
    validIds(items.map((r) => r?.id)) &&
    items.every(
      (r) =>
        typeof r.title === "string" &&
        r.title.trim() &&
        typeof r.address === "string" &&
        r.address.trim() &&
        validAmount(r.rent, 1) &&
        validFees(r) &&
        Array.isArray(r.features) &&
        r.features.every((v) => typeof v === "string") &&
        (r.photo == null || validId(r.photo)) &&
        (r.area == null || (Number.isFinite(r.area) && r.area > 0)) &&
        (r.point == null ||
          (Array.isArray(r.point) &&
            r.point.length === 2 &&
            r.point.every(Number.isFinite) &&
            Math.abs(r.point[0]) <= 90 &&
            Math.abs(r.point[1]) <= 180)),
    )
  );
}
export const money = (n) =>
  n == null ? "Chưa rõ" : n.toLocaleString("vi-VN") + " ₫";
export const short = (n) =>
  (n / 1e6).toLocaleString("vi-VN", { maximumFractionDigits: 6 }) + " tr";
export function cost(room) {
  const fields = Object.keys(labels);
  const missing = fields.filter((key) => room[key] == null);
  const total = fields.reduce((sum, k) => sum + (room[k] ?? 0), 0);
  return {
    total,
    missing,
    floor: (missing.length ? "Ít nhất " : "") + money(total),
  };
}
export function assessment(room, cap, basis) {
  const { total, missing } = cost(room);
  const amount = basis === "rent" ? room.rent : total;
  if (!cap) return "";
  if (amount > cap) return "Vượt trần " + money(amount - cap);
  if (basis !== "rent" && missing.length)
    return "Còn " + money(cap - amount) + " cho khoản chưa rõ";
  return "Trong ngân sách";
}
export const esc = (value) =>
  String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
const lines = {
  search: "M20.5 20.5 16 16 M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0",
  heart: "M12 21 3.5 12.5C-2 6 6 0 12 6.6 18 0 26 6 20.5 12.5Z",
  calendar:
    "M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2M3 10h18M8 3v4m8-4v4",
  spark:
    "M10 4q1 8 8 8-7 1-8 9-1-8-8-9 7 0 8-8ZM19 2v6m-3-3h6M19 16v5m-2.5-2.5h5",
  user: "M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21v-2c0-7 16-7 16 0v2",
  pin: "M12 22S4 15 4 9a8 8 0 1 1 16 0c0 6-8 13-8 13ZM15 9a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z",
  add: "M4 12h16M12 4v16",
  close: "M5 5l14 14M19 5 5 19",
  arrow: "M4 12h16m-6-6 6 6-6 6",
  back: "M20 12H4m6-6-6 6 6 6",
  filter: "M3 7h9m4 0h5M3 17h4m4 0h10M12 5v4h4V5ZM7 15v4h4v-4Z",
  map: "m3 5 6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16m6 2V5",
  link: "M10 13a4 4 0 0 0 6 0l4-4a4 4 0 0 0-6-6l-3 3M14 11a4 4 0 0 0-6 0l-4 4a4 4 0 0 0 6 6l3-3",
  home: "M3 10l9-8 9 8v11h-6v-7H9v7H3Z",
  check: "M4 12l5 5L20 6",
};
export const icon = (name) =>
  `<svg aria-hidden="true" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24"><path d="${lines[name]}"/></svg>`;
