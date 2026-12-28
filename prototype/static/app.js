import { commit, initialState, watch, Conflict } from "./store.js";
import {
  esc,
  money,
  labels,
  cost,
  assessment,
  icon,
  validRooms,
  validIds,
  maxAmount,
  feeKeys,
} from "./room.js";
import { detach, highlight, showMap } from "./map.js";

const $ = (q) => document.querySelector(q);
const screen = $("#screen"),
  sheet = $("#sheet"),
  notice = $("#notice");
document
  .querySelectorAll("[data-icon]")
  .forEach((el) => (el.outerHTML = icon(el.dataset.icon)));
let source = [];
let catalogError = false;
async function loadCatalog() {
  try {
    const response = await fetch("/catalog", {
      signal: AbortSignal.timeout(10000),
    });
    if (!response.ok) throw new Error();
    const items = await response.json();
    if (!validRooms(items)) throw new Error();
    source = items;
    catalogError = false;
  } catch {
    catalogError = true;
  }
}
await loadCatalog();
let user = initialState(),
  writing = false;
const catalogNotice = () =>
  (user.unreadable
    ? '<p role="alert">Không đọc được dữ liệu đã lưu trên máy. Bạn vẫn có thể xem phòng mẫu. <button data-reload>Đọc lại</button></p>'
    : "") +
  (catalogError
    ? '<p role="alert">Chưa tải được kho mẫu. <button data-retry>Tải lại danh sách</button></p>'
    : "");
const rooms = () =>
  [...user.added, ...source].map((r) => ({ ...r, ...user.edits[r.id] }));
const find = (id) => rooms().find((r) => r.id === id);
const base = {
  route: "home",
  panel: null,
  id: null,
  query: "",
  ids: null,
  map: false,
  view: null,
  scroll: 0,
  list: 0,
  selected: [],
  onlyMissing: false,
};
let state = { ...base, ...history.state },
  drafts = {},
  pending,
  timeout,
  previousFocus;
history.scrollRestoration = "manual";
history.replaceState(state, "");
function notify(text) {
  clearTimeout(timeout);
  notice.textContent = text;
  notice.classList.add("show");
  timeout = setTimeout(() => notice.classList.remove("show"), 3200);
}
function remember() {
  if (!sheet.open) {
    state.scroll = scrollY;
    state.list = $(".results")?.scrollTop || 0;
  }
  history.replaceState(state, "");
}
function open(next, replace = false) {
  remember();
  state = { ...state, ...next };
  history[replace ? "replaceState" : "pushState"](state, "");
  render();
}
function go(route, extra = {}) {
  open({ ...base, route, ...extra });
}
function panel(panel, id = state.id, extra = {}) {
  if (!sheet.open) previousFocus = document.activeElement;
  open({ panel, id, ...extra });
}
function dismiss() {
  if (state.panel) history.back();
}
sheet.oncancel = (e) => {
  e.preventDefault();
  dismiss();
};
sheet.onclick = (e) => {
  if (e.target === sheet && e.clientX < sheet.getBoundingClientRect().left)
    dismiss();
};
window.onpopstate = (e) => {
  user = initialState();
  state = { ...base, ...e.state };
  render();
};
const prompt = (
  compact = false,
) => `<form id="search" class="search ${compact ? "compact" : ""}">${icon("pin")}
<input aria-label="Nhu cầu tìm phòng" name="query" maxlength="900" placeholder="Nhập địa điểm hoặc mô tả nhu cầu" value="${esc(state.query)}">
<button class="solid">${icon("search")}<span>Tìm phòng</span></button></form>`;
const addBtn = `<button class="outline" data-panel="add">${icon("add")} Thêm tin</button>`;
const saved = () => user.saved.map(find).filter(Boolean);
const mock = "Dữ liệu minh họa · Ảnh không đại diện cho phòng thật";
function card(r) {
  const { total, missing } = cost(r);
  const isSaved = user.saved.includes(r.id),
    isSelected = state.selected.includes(r.id);
  const price =
    user.basis === "rent"
      ? money(r.rent)
      : (missing.length ? "Ít nhất " : "") + money(total);
  return `<article class="card" data-card="${r.id}">
  <button class="cover" data-room="${r.id}" aria-label="Xem ${esc(r.title)}">${r.photo ? `<img alt="" src="/static/photos/${r.photo}.jpg">` : icon("home")}</button>
  <button class="heart ${isSaved ? "filled" : ""}" data-save="${r.id}" aria-label="${isSaved ? "Bỏ lưu" : "Lưu"} ${esc(r.title)}" aria-pressed="${isSaved}">${icon("heart")}</button>
  <div class="body"><button class="info" data-room="${r.id}"><strong>${price}<small> / tháng</small></strong>
  <b>${esc(r.title)}${r.area ? " · " + r.area + " m²" : ""}</b>
  <span>${esc(r.address)}${!r.point ? " · Thiếu ghim" : ""}</span></button>
  <p class="${missing.length ? "warn" : "good"}">${missing.length ? "Cần hỏi " + missing.map((k) => labels[k].toLowerCase()).join(", ") : "Đã rõ các khoản tháng"}</p>
  <button class="select" data-select="${r.id}" aria-pressed="${isSelected}">${icon(isSelected ? "check" : "add")}${isSelected ? "Đã chọn" : "So sánh"}</button>
  </div></article>`;
}
function home() {
  const items = saved();
  return `<div class="wrap">
 ${catalogNotice()}<section class="hero ${items.length ? "returning" : ""}">
 <h1>${items.length ? "Tìm tiếp phòng ưng ý" : "Bạn muốn ở<br>gần đâu?"}</h1>
 <p>Tìm quanh trường, chỗ làm hoặc nơi bạn thích.</p>
 ${prompt()}
 <button class="link" data-panel="add">${icon("link")}Hoặc thêm tin bạn đã thấy</button>
 <span class="sample">Bản thử · Phòng minh họa</span>
 </section>
 ${
   items.length
     ? `<div class="row"><h2>Phòng bạn đang cân nhắc</h2><button data-go="saved">Xem tất cả ${icon("arrow")}</button></div>
 <div class="grid">${items.slice(0, 3).map(card).join("")}</div>
 ${Object.keys(user.visits).length ? '<button class="outline" data-go="visits">Xem lịch đã ghi</button>' : ""}`
     : `
 <h2>Bạn đã có tin phòng?</h2>
 <div class="promo"><div class="prints">${source
   .filter((r) => r.photo)
   .slice(0, 2)
   .map((r) => `<img alt="" src="/static/photos/${r.photo}.jpg">`)
   .join("")}</div>
 <div><h3>So sánh trước khi đi xem</h3><p>Xem tổng chi mỗi tháng và những khoản cần hỏi thêm.</p></div>${addBtn}</div>`
 }
 <div class="row"><h2>Khám phá phòng mẫu</h2><button data-go="explore">Xem tất cả ${icon("arrow")}</button></div>
 <div class="grid">${source
   .slice(0, 3)
   .map((r) => card(find(r.id)))
   .join("")}</div>
 <p class="disclaimer">${mock} · Bản duyệt M0.5</p></div>`;
}
function explore() {
  const all = state.ids ? state.ids.map(find).filter(Boolean) : rooms();
  const basis = user.basis === "rent" ? "Tiền thuê" : "Tổng chi";
  const eligible = all.filter(
    (r) =>
      !user.cap || (user.basis === "rent" ? r.rent : cost(r).total) <= user.cap,
  );
  const result = eligible.filter((r) => !state.onlyMissing || !r.point);
  const noPin = eligible.filter((r) => !r.point).length;
  screen.innerHTML = `<div class="explore ${state.map ? "mapMode" : ""}">
 <div class="filters">${prompt(true)}
 <button class="outline" data-panel="profile">${icon("filter")}${basis} ${user.cap ? "≤ " + money(user.cap) : ""}</button>
 ${noPin ? `<button data-missing aria-pressed="${state.onlyMissing}">${noPin} thiếu ghim</button>` : ""}
 <button class="mobile outline" data-map>${icon("map")}${state.map ? "Danh sách" : "Bản đồ"}</button></div>
 <div class="split"><div class="results"><div class="row"><h2>${result.length} phòng minh họa</h2>
 ${state.ids || state.onlyMissing ? '<button data-go="explore">Xem tất cả</button>' : ""}</div>
 <p class="muted">${state.ids ? "AI gợi ý trong kho mẫu · Cần đối chiếu tiêu chí" : mock}</p>
 ${catalogNotice()}
 ${result.map(card).join("") || empty("Chưa có phòng trong phạm vi này", "Đổi nhu cầu hoặc thử thêm tin bạn tìm được.")}
 </div><div id="map"></div></div></div>`;
  showMap($("#map"), result, user.basis, state.view, (v) => {
    state.view = v;
  });
}
function empty(title, sub) {
  return `<div class="empty">${icon("home")}<h3>${title}</h3><p>${sub}</p><button data-go="explore" class="solid">Khám phá phòng</button>${addBtn}</div>`;
}
function library() {
  const visits = state.route === "visits";
  const items = visits
    ? Object.keys(user.visits)
        .sort((a, b) => user.visits[a].localeCompare(user.visits[b]))
        .map(find)
        .filter(Boolean)
    : saved();
  screen.innerHTML = `<div class="wrap"><div class="row"><h1>${visits ? "Lịch xem" : "Phòng đã lưu"}</h1>${addBtn}</div>
 ${catalogNotice()}<p>${visits ? "Lịch cá nhân trên trình duyệt này. Chưa xác nhận với chủ trọ." : "Chọn phòng để so chi phí và xem khoản nào còn thiếu."}</p>
 <div class="grid">${items.map((r) => `<div>${visits ? `<button class="date" data-visit="${r.id}">${icon("calendar")}${new Date(user.visits[r.id]).toLocaleString("vi-VN")}</button>` : ""}${card(r)}</div>`).join("")}</div>
 ${!items.length ? empty(visits ? "Chưa có lịch xem" : "Chưa lưu phòng nào", visits ? "Mở chi tiết phòng và chọn Ghi lịch xem." : "Bấm trái tim để giữ những phòng đáng xem.") : ""}</div>`;
}
const num = (key, label, value, required = false) =>
  `<label>${label} (₫)<input name="${key}" inputmode="numeric" type="number" step="1" min="${required || key === "cap" ? 1 : 0}" max="${maxAmount}" value="${value ?? ""}" placeholder="Chưa rõ" ${required ? "required" : ""}></label>`;
const saveBtn = (label = "Lưu thay đổi") =>
  `<button class="solid">${label}</button>`;
function details(r) {
  const { floor, missing } = cost(r);
  return `${r.photo ? `<img class="photo" alt="Ảnh minh họa" src="/static/photos/${r.photo}.jpg">` : ""}
 <p>${esc(r.address)} · ${r.point ? "Ghim minh họa" : "Chưa đủ thông tin đặt ghim"}</p>
 <div class="chips">${r.features.map((t) => `<span>${esc(t)}</span>`).join("")}</div>
 <h3>Chi phí một tháng</h3>
 ${Object.entries(labels)
   .map(
     ([k, l]) =>
       `<div class="line"><span>${l}</span><b class="${r[k] == null ? "warn" : ""}">${money(r[k])}</b></div>`,
   )
   .join("")}
 <div class="line sum"><b>Tổng</b><strong>${floor}</strong></div>
 <p class="warn">${assessment(r, user.cap, user.basis)}</p>
 ${missing.length ? `<div class="tip">Cần hỏi thêm về ${missing.map((k) => labels[k].toLowerCase()).join(", ")}. Chưa thể chốt tổng chi.</div>` : ""}
 <p class="muted">${source.some((x) => x.id === r.id) ? mock : "Tin bạn tự nhập"}${user.edits[r.id] ? " · Có phí bạn cập nhật" : ""}</p>
 <div class="actions"><button class="solid" data-panel="edit">Cập nhật phí</button>
 <button class="outline" data-save="${r.id}">${icon("heart")}${user.saved.includes(r.id) ? "Bỏ lưu" : "Lưu phòng"}</button>
 <button class="outline" data-panel="visit">${icon("calendar")}${user.visits[r.id] ? "Sửa lịch" : "Ghi lịch xem"}</button>
 <button class="outline" data-panel="ai">${icon("spark")}Hỏi AI</button></div>`;
}
function compare() {
  const items = state.selected.map(find).filter(Boolean);
  const line = (label, fn) =>
    `<tr><th scope="row">${label}</th>${items.map((r) => `<td>${fn(r)}</td>`).join("")}</tr>`;
  return `<p>So theo tháng. Khoản chưa rõ vẫn cần xác minh.</p>
 <div class="table"><table><thead><tr><th>Phòng</th>${items.map((r) => `<th><button data-room="${r.id}">${esc(r.title)}</button></th>`).join("")}</tr></thead>
 <tbody>${line("Tổng", (r) => cost(r).floor)}${Object.keys(labels)
   .map((k) => line(labels[k], (r) => money(r[k])))
   .join("")}
 ${line(
   "Cần hỏi",
   (r) =>
     cost(r)
       .missing.map((k) => labels[k])
       .join(", ") || "Đã rõ phí",
 )}
 ${line("Địa chỉ", (r) => esc(r.address))}
 ${user.cap ? line("Ngân sách", (r) => assessment(r, user.cap, user.basis)) : ""}
 ${line("Phản hồi", (r) => `<button class="outline" data-edit="${r.id}">Sửa phí</button>`)}</tbody></table></div>
 <div class="actions"><button class="outline" data-panel="profile">Đặt ngân sách</button><button data-panel="ai">${icon("spark")}Hỏi AI</button></div>`;
}
function editor(r) {
  return `<form id="edit"><p>${esc(r.title)} · Để trống nếu chưa biết. Nhập 0 nếu đã bao gồm.</p>
 ${feeKeys.map((k) => num(k, labels[k], r[k])).join("")}
 <output id="sum"></output>${saveBtn()}
 ${user.edits[r.id] ? '<button type="button" data-undo>Hoàn tác về tin gốc</button>' : ""}</form>`;
}
function profile() {
  return `<form id="profile"><p>Thiết lập dùng thử trên trình duyệt này, tách riêng hồ sơ HomeMatch thật.</p>
 ${num("cap", "Ngân sách tháng", user.cap)}
 <label>Phạm vi<select name="basis"><option value="total">Tổng chi mỗi tháng</option><option value="rent" ${user.basis === "rent" ? "selected" : ""}>Riêng tiền thuê</option></select></label>
 <p>Khi tính tổng, phòng thiếu phí được giữ nếu phần đã biết chưa vượt trần.</p>${saveBtn("Áp dụng")}
 <button type="button" data-reset>Bỏ giới hạn</button></form>`;
}
function add() {
  return `<form id="add"><p>Thêm thủ công vào danh sách đã lưu trên thiết bị này.</p>
 <label>Tên phòng<input required name="title" maxlength="80" placeholder="Tên dễ nhớ"></label>
 <label>Khu vực<input required name="address" maxlength="120" placeholder="Đường, phường hoặc điểm gần đó"></label>
 ${num("rent", "Tiền thuê tháng", null, true)}${saveBtn("Thêm vào đã lưu")}</form>`;
}
function visit(r) {
  return `<form id="visit"><p>${esc(r.title)} · Lịch riêng trên máy này. Không gửi cho chủ trọ.</p>
 <label>Ngày và giờ<input required name="date" type="datetime-local" value="${user.visits[r.id] || ""}"></label>
 ${saveBtn("Ghi lịch cá nhân")}${user.visits[r.id] ? '<button type="button" data-cancel>Hủy lịch</button>' : ""}</form>`;
}
function ai() {
  const context = state.id ? [find(state.id)] : state.selected.map(find);
  return `<form id="ai"><div class="tip">Qwen chạy trên máy này. Trợ lý chỉ đọc kho phòng mẫu, chưa gửi tin hay sửa hồ sơ.</div>
 ${
   context.length
     ? `<p>Đang hỏi về ${context
         .filter(Boolean)
         .map((r) => esc(r.title))
         .join(", ")}</p><button type="button" data-clear>Bỏ ngữ cảnh</button>`
     : ""
 }
 <label>Yêu cầu của bạn<textarea name="query" rows="4" required maxlength="900" placeholder="Bạn muốn tìm, so sánh hay xem chi phí phòng nào?">${esc(drafts.ai || "")}</textarea></label>
 ${saveBtn("Gửi yêu cầu")}<output></output></form>`;
}
function updateSheet() {
  const name = state.panel,
    room = find(state.id);
  if (!name) {
    if (sheet.open) sheet.close();
    sheet.replaceChildren();
    return;
  }
  const config = {
    detail: [room?.title, () => details(room)],
    edit: ["Cập nhật phí", () => editor(room)],
    visit: ["Lịch xem phòng", () => visit(room)],
    profile: ["Ngân sách của bạn", profile],
    compare: ["So sánh phòng", compare],
    add: ["Thêm tin", add],
    ai: ["Hỏi HomeMatch", ai],
  };
  const [title, content] = config[name];
  sheet.className = name === "compare" ? "wide" : "";
  sheet.innerHTML = `<div class="sheetHead"><h2 id="title">${esc(title || "Tin đã thay đổi")}</h2><button data-close aria-label="Quay lại">${icon("close")}</button></div>
 <div class="sheetBody">${!room && ["detail", "edit", "visit"].includes(name) ? "Phòng không còn trong danh sách." : content()}</div><div class="feedback" role="status"></div>`;
  if (!sheet.open) sheet.showModal();
  if (name === "add" && drafts.add) {
    for (const field of $("#add").elements) {
      if (field.name) field.value = drafts.add[field.name] ?? "";
    }
  }
  sheet.scrollTop = 0;
  sheet.querySelector("[data-close]").focus({ preventScroll: true });
  if ($("#edit")) updateSum();
}
function render() {
  pending?.abort();
  pending = null;
  detach();
  $("nav")
    .querySelectorAll("[data-go]")
    .forEach((b) =>
      b.classList.toggle(
        "active",
        b.dataset.go === (state.route === "home" ? "explore" : state.route),
      ),
    );
  $("#count").textContent = saved().length ? " " + saved().length : "";
  if (state.route === "home") screen.innerHTML = home();
  else if (state.route === "explore") explore();
  else library();
  if (state.selected.length)
    screen.insertAdjacentHTML(
      "beforeend",
      `<div class="tray"><button data-clear aria-label="Bỏ chọn">${icon("close")}</button><span>${state.selected.length} đã chọn</span><button class="solid" data-panel="compare" ${state.selected.length < 2 ? "disabled" : ""}>So sánh ${icon("arrow")}</button></div>`,
    );
  updateSheet();
  if (!state.panel && previousFocus) {
    const attr = previousFocus
      .getAttributeNames()
      .find((n) => n.startsWith("data-"));
    if (attr)
      document
        .querySelector(
          "[" +
            attr +
            '="' +
            CSS.escape(previousFocus.getAttribute(attr)) +
            '"]',
        )
        ?.focus({ preventScroll: true });
    previousFocus = null;
  }
  window.scrollTo(0, state.scroll);
  if ($(".results")) $(".results").scrollTop = state.list;
}
function updateSum() {
  const room = find(state.id);
  const next = { ...room, ...fees(new FormData($("#edit"))) };
  $("#sum").textContent =
    cost(room).floor +
    " → " +
    cost(next).floor +
    " / tháng. " +
    assessment(next, user.cap, user.basis);
}
const fees = (data) =>
  Object.fromEntries(
    feeKeys.map((k) => [k, data.get(k) === "" ? null : Number(data.get(k))]),
  );
async function request(form, text) {
  if (pending) return;
  const fromAI = form.id === "ai";
  if (!text.trim()) {
    if (!fromAI) go("explore");
    return;
  }
  if (
    fromAI &&
    (state.id ? [state.id] : state.selected).some(
      (id) => !source.some((r) => r.id === id),
    )
  ) {
    form.querySelector("output").textContent =
      "Tin tự nhập được giữ trên máy. Bỏ ngữ cảnh để hỏi về kho mẫu.";
    return;
  }
  const control = (pending = new AbortController());
  const field = form.elements.namedItem("query");
  field.readOnly = true;
  const button = form.querySelector(".solid"),
    old = button.innerHTML;
  button.disabled = true;
  button.textContent = "Đang đọc…";
  function explain(msg) {
    if (fromAI) form.querySelector("output").textContent = msg;
    else notify(msg);
  }
  try {
    const res = await fetch("/plan", {
      method: "POST",
      signal: AbortSignal.any([control.signal, AbortSignal.timeout(12000)]),
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        request: crypto.randomUUID(),
        surface: fromAI ? "assistant" : "explore",
        adjustments: Object.fromEntries(
          source
            .filter((r) => user.edits[r.id])
            .map((r) => [r.id, user.edits[r.id]]),
        ),
        selected: fromAI
          ? (state.id ? [state.id] : state.selected).filter((id) =>
              source.some((r) => r.id === id),
            )
          : [],
      }),
    });
    const reply = await res.json();
    if (control.signal.aborted) return;
    if (!res.ok) {
      explain(
        reply.detail === "ambiguous_target"
          ? "Chọn phòng cần xem để trợ lý hiểu rõ hơn."
          : "Chưa kết nối được trợ lý. Bạn vẫn có thể mở Khám phá và tự so phòng.",
      );
      return;
    }
    if (reply.action === "defer") {
      explain("Đã dừng. Không chạy tìm kiếm.");
      return;
    }
    if (reply.action === "clarify") {
      explain(reply.question || "Bạn muốn xem phòng nào?");
      return;
    }
    if (!validResult(reply)) {
      explain(
        "Kết quả chưa đầy đủ hoặc dữ liệu đã thay đổi. Vui lòng thử lại.",
      );
      return;
    }
    drafts.ai = "";
    if (reply.action === "find") go("explore", { query: text, ids: reply.ids });
    else if (reply.action === "compare") {
      panel("compare", null, { selected: reply.ids });
      if (reply.differences?.length)
        $(".feedback").textContent =
          "Các khoản khác nhau hoặc thiếu dữ kiện đối chiếu · " +
          reply.differences.map((k) => labels[k]).join(", ");
    } else panel("detail", reply.ids[0]);
  } catch {
    if (!control.signal.aborted) explain("Kết nối bị ngắt. Vui lòng thử lại.");
  } finally {
    if (control === pending) pending = null;
    field.readOnly = false;
    button.disabled = false;
    button.innerHTML = old;
  }
}
function validResult({ action, ids, costs, differences }) {
  if (!validIds(ids) || !ids.every((id) => source.some((r) => r.id === id)))
    return false;
  if (action === "find") return true;
  if (action !== "compare" && action !== "explain") return false;
  if (action === "compare" ? ids.length < 2 : ids.length !== 1) return false;
  if (
    !costs ||
    Object.keys(costs).length !== ids.length ||
    !Array.isArray(differences) ||
    !differences.every((key) => Object.hasOwn(labels, key))
  )
    return false;
  return ids.every((id) => {
    const { total, missing } = cost(find(id));
    return (
      costs[id]?.floor === total &&
      JSON.stringify(costs[id].missing) === JSON.stringify(missing)
    );
  });
}
function feedback(message, conflict = false) {
  if (!sheet.open) return notify(message);
  const box = $(".feedback");
  box.textContent = message;
  if (conflict) {
    const btn = document.createElement("button");
    btn.dataset.reload = "";
    btn.type = "button";
    btn.textContent = "Xem bản mới và bỏ nháp";
    box.append(document.createElement("br"), btn);
  }
  box.scrollIntoView({ block: "nearest" });
}
async function write(action, onSuccess = dismiss) {
  if (writing)
    return feedback("Đang lưu thay đổi trước. Hãy thử lại sau khi lưu xong.");
  writing = true;
  const origin = state;
  const submitted = drafts.add;
  const controls = sheet.querySelectorAll("form :enabled");
  controls.forEach((el) => (el.disabled = true));
  let updated;
  try {
    updated = await commit(user, action);
  } catch (error) {
    const conflict = error instanceof Conflict;
    if (state !== origin)
      return feedback("Chưa lưu được thay đổi trước. Hãy kiểm tra lại.");
    feedback(
      conflict
        ? "Tab khác đã sửa cùng dữ liệu. Bản nhập vẫn còn, chưa ghi đè."
        : "Chưa lưu được. Kiểm tra quyền và dung lượng lưu trữ của trình duyệt.",
      conflict,
    );
    return;
  } finally {
    controls.forEach((el) => (el.disabled = false));
    writing = false;
  }
  if (action.kind === "add" && drafts.add === submitted) delete drafts.add;
  // A reopened form must keep the exact snapshot used to populate its fields.
  if (state !== origin && sheet.querySelector("form")) {
    feedback("Đã lưu thay đổi trước. Bản nhập hiện tại được giữ lại.");
    return;
  }
  user = updated;
  if (state === origin) onSuccess();
  else {
    // Back may arrive while the lock is queued. Refresh the current destination only.
    remember();
    render();
  }
}
document.addEventListener("submit", (e) => {
  e.preventDefault();
  const form = e.target,
    data = new FormData(form);
  if (["ai", "search"].includes(form.id))
    return request(form, data.get("query"));
  if (form.id === "profile")
    return write({
      kind: "profile",
      value: {
        basis: data.get("basis"),
        cap: data.get("cap") === "" ? null : Number(data.get("cap")),
      },
    });
  if (form.id === "edit") {
    const original = [...user.added, ...source].find((r) => r.id === state.id);
    const base = Object.fromEntries(feeKeys.map((k) => [k, original[k]]));
    return write({
      kind: "edit",
      id: state.id,
      value: fees(data),
      original: base,
    });
  }
  if (form.id === "visit")
    return write({ kind: "visit", id: state.id, value: data.get("date") });
  if (form.id === "add") {
    const room = {
      id: crypto.randomUUID(),
      title: data.get("title").trim(),
      address: data.get("address").trim(),
      rent: Number(data.get("rent")),
      features: [],
      fees: null,
      parking: null,
      utilities: null,
    };
    if (!room.title || !room.address)
      return feedback("Nhập tên phòng và khu vực.");
    return write({ kind: "add", value: room }, () => {
      open({ panel: "detail", id: room.id }, true);
    });
  }
});
document.addEventListener("input", (e) => {
  if (e.target.form?.id === "add")
    drafts.add = Object.fromEntries(new FormData(e.target.form));
  if (e.target.form?.id === "edit") updateSum();
  if (e.target.form?.id === "ai") drafts.ai = e.target.value;
  if (e.target.form?.id === "search") state.query = e.target.value;
});
const toggle = (arr, id) =>
  arr.includes(id) ? arr.filter((k) => k !== id) : [...arr, id];
document.addEventListener("click", (e) => {
  const button = e.target.closest("button");
  if (!button || button.disabled) return;
  const d = button.dataset;
  if (d.go) return go(d.go);
  if (d.panel) return panel(d.panel);
  if (d.room) return panel("detail", d.room);
  if (d.edit) return panel("edit", d.edit);
  if (d.visit) return panel("visit", d.visit);
  if ("close" in d) return dismiss();
  if ("reload" in d) {
    user = initialState();
    return render();
  }
  if ("retry" in d) {
    button.disabled = true;
    const origin = state;
    return loadCatalog().then(() => {
      if (state === origin) render();
    });
  }
  if ("reset" in d)
    return write({ kind: "profile", value: { cap: null, basis: user.basis } });
  if ("undo" in d) return write({ kind: "undo", id: state.id });
  if ("cancel" in d) return write({ kind: "visit", id: state.id });
  if ("map" in d) return open({ map: !state.map });
  if ("missing" in d)
    return open({ onlyMissing: !state.onlyMissing, map: false, list: 0 });
  if ("clear" in d) {
    remember();
    state.selected = [];
    state.id = null;
    history.replaceState(state, "");
    render();
    return;
  }
  if (d.save) {
    const value = !user.saved.includes(d.save);
    return write({ kind: "save", id: d.save, value }, () => {
      remember();
      render();
      feedback(value ? "Đã lưu trên thiết bị" : "Đã bỏ lưu");
    });
  }
  if (d.select) {
    remember();
    state.selected = toggle(state.selected, d.select);
    history.replaceState(state, "");
    render();
    document
      .querySelector('[data-select="' + d.select + '"]')
      ?.focus({ preventScroll: true });
  }
});
document.addEventListener("mouseover", (e) =>
  highlight(e.target.closest("[data-card]")?.dataset.card),
);
watch(() => {
  if (writing) return;
  if (sheet.querySelector("form") && state.panel !== "ai") {
    feedback("Dữ liệu đã thay đổi ở tab khác. Bản nhập của bạn được giữ lại.");
    return;
  }
  remember();
  user = initialState();
  render();
});
render();
