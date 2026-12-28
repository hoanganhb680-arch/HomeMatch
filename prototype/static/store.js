import {
  feeKeys,
  validAmount,
  validFees,
  validId,
  validIds,
  validRooms,
} from "./room.js";

// All writers share one lock for the existing origin-local preview document.
const key = "homematch:preview:05";
const empty = () => ({
  saved: [],
  added: [],
  edits: {},
  visits: {},
  cap: null,
  basis: "total",
});

function validEntries(record, check) {
  return (
    record &&
    typeof record === "object" &&
    !Array.isArray(record) &&
    Object.entries(record).every(([id, value]) => validId(id) && check(value))
  );
}

function validate(data) {
  if (
    !validIds(data.saved) ||
    !validRooms(data.added) ||
    !validEntries(
      data.edits,
      (row) => validFees(row) && Object.keys(row).length === feeKeys.length,
    ) ||
    !validEntries(
      data.visits,
      (date) =>
        typeof date === "string" &&
        /^\d{4,}-\d\d-\d\dT\d\d:\d\d$/.test(date) &&
        Number.isFinite(Date.parse(date)),
    ) ||
    (data.cap !== null && !validAmount(data.cap, 1)) ||
    !["total", "rent"].includes(data.basis)
  )
    throw new Error("Unreadable preview");
  return data;
}

export function load() {
  const raw = localStorage.getItem(key);
  if (raw === null) return empty();
  const data = JSON.parse(raw);
  return validate({ cap: null, basis: "total", ...data });
}

export function initialState() {
  try {
    return load();
  } catch {
    return { ...empty(), unreadable: true };
  }
}

export function watch(refresh) {
  window.addEventListener("storage", (event) => {
    if (event.key === key || event.key === null) refresh();
  });
}

export class Conflict extends Error {}

function same(a, b) {
  return Object.keys({ ...a, ...b }).every((k) => a?.[k] === b?.[k]);
}

// Only apply the user's changed fields to the latest version.
function merge(before, current, values) {
  const next = { ...current };
  for (const [field, value] of Object.entries(values)) {
    if (value === before[field]) continue;
    if (current[field] !== before[field] && value !== current[field])
      throw new Conflict();
    next[field] = value;
  }
  return next;
}

function apply(latest, before, action) {
  const { kind, id, value, original } = action;
  switch (kind) {
    case "save":
      latest.saved = latest.saved.filter((k) => k !== id);
      if (value) latest.saved.unshift(id);
      break;
    case "add":
      latest.added.unshift(value);
      latest.saved.unshift(value.id);
      break;
    case "edit": {
      const merged = merge(
        before.edits[id] ?? original,
        latest.edits[id] ?? original,
        value,
      );
      if (same(merged, original)) delete latest.edits[id];
      else latest.edits[id] = merged;
      break;
    }
    case "undo":
      if (latest.edits[id] && !same(before.edits[id], latest.edits[id]))
        throw new Conflict();
      delete latest.edits[id];
      break;
    case "visit":
      if (
        latest.visits[id] !== before.visits[id] &&
        latest.visits[id] !== value
      )
        throw new Conflict();
      if (value) latest.visits[id] = value;
      else delete latest.visits[id];
      break;
    case "profile": {
      // Amount and basis together describe one decision. Never mix two tabs' intentions.
      const budget = (state) => ({ cap: state.cap, basis: state.basis });
      if (same(budget(before), value)) break;
      if (!same(budget(before), budget(latest)) && !same(budget(latest), value))
        throw new Conflict();
      Object.assign(latest, value);
      break;
    }
    default:
      throw new Error("Invalid preview action");
  }
}

export async function commit(before, action) {
  return navigator.locks.request(key, () => {
    const next = load();
    apply(next, before, action);
    localStorage.setItem(key, JSON.stringify(validate(next)));
    return next;
  });
}
