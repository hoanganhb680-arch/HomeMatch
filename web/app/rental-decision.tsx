"use client";

import {useState} from "react";
import {offerKey, travelModes, type RentalLead, type SearchDecision, type TrialChanges} from "./contracts";
import {optionLabels} from "./preference-model";

const money = (n:number) => n.toLocaleString("vi-VN") + " ₫";
const explanations = {
  MATCHES: "Có tin đủ bằng chứng theo yêu cầu bắt buộc.",
  VERIFY: "Cần xác minh thêm trước khi kết luận.",
  PARTIAL: "Mới khảo sát được một phần nguồn. Các nhận xét chỉ dựa trên tin đã đọc.",
  COVERAGE: "Chưa có đủ tin để kết luận về khu vực này.",
  LIMITS: "Một số tin đã đọc nằm ngoài giới hạn của bạn.",
};

const journeyNotes: Record<string, string> = {
  AMBIGUOUS: "Có thể có nhiều điểm đến. Đặt ghim khi xem đường để chọn đúng nơi.",
  NO_PINS: "Chưa có ghim đủ căn cứ để so đường đi. Bạn có thể đặt ghim riêng.",
  NO_ROUTE: "Chưa tìm được tuyến tới điểm đến từ các ghim trong danh sách.",
  BUDGET: "Lượt tìm đã hết thời gian hoặc số lượt tra tuyến. Vẫn có thể xem đường từng tin.",
  UNAVAILABLE: "Chưa tra được thời gian di chuyển. Kết quả phòng được giữ nguyên.",
  NOT_CONFIGURED: "Có thể xem đường từng tin. Chưa bật tính tuyến tự động.",
};

export function changesLabel(changes: TrialChanges, scope?: string | null, labels?: Record<string,string>) {
  return Object.entries(changes).map(([field, value]) => {
    if (value === null) return (labels?.[field] ?? "Điều kiện") + " chuyển thành ưu tiên";
    if (Array.isArray(value)) return "Thêm loại nhà " + value.map(v => optionLabels[v] ?? v).join(", ");
    if (typeof value === "string") return field === "property_type"
      ? "Thêm loại nhà " + (optionLabels[value] ?? value) : "Thử khu vực " + value;
    if (field === "floor_area.min") return "diện tích từ " + value + " m²";
    return (field === "budget.total_max" || scope === "TOTAL_COST" ? "tổng chi tối đa "
      : scope === "RENT_ONLY" ? "tiền thuê tối đa " : "ngân sách tối đa ") + money(value);
  }).join(" · ");
}

export function DecisionSummary({decision:d, busy, onTry}: {
  decision?:SearchDecision; busy?:boolean; onTry?:(index:number)=>void;
}) {
  if (!d) return null;
  return <section className="decision-summary" aria-label="Phạm vi đánh giá">
    <strong>{explanations[d.reason]}</strong>
    <small>{d.observations} phương án đã đối chiếu
      {d.withdrawn > 0 && " · " + d.withdrawn + " tin bị giữ lại do tình trạng cho thuê"}
      {d.limited && " · Kết quả chưa đầy đủ"}</small>
    {d.reason !== "MATCHES" && Object.entries(d.labels ?? {}).filter(([key]) => d.missing[key] || d.violations[key]).map(([key,label]) =>
      <small key={key}>{[d.missing[key] && `${d.missing[key]} tin thiếu dữ liệu`,
        d.violations[key] && `${d.violations[key]} tin không đạt`].filter(Boolean).join(" · ")} — {label}</small>
    )}
    {d.journey && journeyNotes[d.journey] && <small>{journeyNotes[d.journey]}</small>}
    {d.alternatives.length > 0 && <details>
      <summary>Xem thử nếu đổi điều kiện</summary>
      <p>Chỉ tính các tin đã đọc. Hồ sơ và danh sách gốc không đổi.</p>
      {d.alternatives.map((a,i) => <div key={i} className="rental-alternative">
        <strong>Phương án {i+1} · {changesLabel(a.changes, d.cost_scope, d.labels)}</strong>
        {a.units > 0 && <span>Thêm {a.units} căn có mã riêng</span>}
        {a.offers > 0 && <span>{a.offers} tin chưa xác định được số căn riêng biệt</span>}
        <a href={a.example} rel="noreferrer" target="_blank">Xem tin minh họa ↗</a>
        {onTry ? <button type="button" className="text-button" disabled={busy}
          onClick={() => onTry(i)}>Tìm thử một lần</button> : <small>Mở lượt tìm để thử riêng.</small>}
      </div>)}
    </details>}
  </section>;
}

export function CostDetails({lead, decision, compact}: {
  lead:RentalLead; decision?:SearchDecision; compact?:boolean;
}) {
  const cost=lead.cost;
  const route=decision?.routes?.find(r=>r.key===offerKey(lead));
  const [values,setValues]=useState({variable:"",deposit:"",prepaid:"",other:""});
  const passed=lead.criteria_findings?.filter(f=>f.status==="PASS" && f.strength==="HARD");
  const fields = {variable:"Phí tháng chưa tính",deposit:"Tiền cọc",prepaid:"Tiền trả trước gồm tháng đầu",other:"Khoản một lần khác"};
  const number = (key:keyof typeof fields) => {
    const raw = values[key], n = Number(raw);
    return raw !== "" && Number.isSafeInteger(n) && n >= 0 && n <= 1_000_000_000 ? n : null;
  };
  const extra=number("variable"), deposit=number("deposit"), prepaid=number("prepaid"), other=number("other");
  if (!decision && !cost) return null;
  const remaining = extra != null && cost?.headroom_vnd != null ? cost.headroom_vnd - extra : null;
  const journey = route && <small>{travelModes[route.mode]} từ ghim theo tin · Khoảng {Math.ceil(route.seconds/60)} phút tới {route.destination} · Chưa tính ùn tắc</small>;
  const peak = cost && cost.high_month_floor > cost.monthly_floor &&
    <small>Tháng giá cao từ {money(cost.high_month_floor)}.</small>;
  if (compact) return <>{peak}{journey}
    {cost && !cost.complete && <small>Chưa rõ tổng phí.</small>}
    {cost?.headroom_vnd != null && cost.headroom_vnd >= 0 && <small>Còn tối đa {money(cost.headroom_vnd)}.</small>}
  </>;
  return <div className="decision-detail">
    {!!passed?.length && <small>Đủ căn cứ theo tin · {[...new Set(passed.map(f=>f.label))].join(", ")}</small>}
    <small>{lead.availability==="PUBLISHED_VACANT" ? "Nguồn ghi còn phòng" : "Chưa xác nhận còn phòng"}
      {!lead.published_point && " · Thiếu tọa độ"}</small>
    {journey}
    {cost && <details>
      <summary>Chi phí từ {money(cost.monthly_floor)}/tháng</summary>
      <p>Tiền thuê {money(cost.rent_vnd)}
        {cost.room_fee_vnd>0 && " + " + money(cost.room_fee_vnd) + "/phòng"}
        {cost.person_fee_vnd>0 && " + " + money(cost.person_fee_vnd) + " × " + (cost.occupants ?? "ít nhất 1") + " người"}.</p>
      {peak}
      {cost.headroom_vnd != null && <p>{cost.headroom_vnd < 0 ? "Vượt trần ít nhất " : "Còn tối đa "}{money(Math.abs(cost.headroom_vnd))} so với trần tổng.</p>}
      {!cost.complete && <p>Chưa đủ căn cứ tính tổng. Cần xác minh các khoản chưa bao gồm.</p>}
      <fieldset><legend>Tính thử riêng · Không lưu vào hồ sơ</legend>
        {(Object.keys(fields) as (keyof typeof fields)[]).map(k=><label key={k}>{fields[k]} (₫)
          <input type="number" inputMode="numeric" min={0} step={1} max={1000000000} placeholder="Chưa rõ"
            value={values[k]} onChange={e=>setValues({...values,[k]:e.target.value})}/>
        </label>)}
      </fieldset>
      <output aria-live="polite">
        {extra!=null && <span>Tháng thường theo giả định từ {money(cost.monthly_floor+extra)}</span>}
        {extra!=null && cost.high_month_floor>cost.monthly_floor &&
          <span>Tháng giá cao theo giả định từ {money(cost.high_month_floor+extra)}</span>}
        {remaining!=null && <span>{remaining<0 ? "Vượt trần ít nhất " : "Còn tối đa "}{money(Math.abs(remaining))} theo giả định tháng cao nhất.</span>}
        {deposit!=null && prepaid!=null && other!=null
          ? <span>Cần chuẩn bị theo giả định {money(deposit+prepaid+other)}, gồm cọc {money(deposit)}.</span>
          : <span>Chưa đủ thông tin tính tiền vào ở. Nhập 0 nếu được miễn.</span>}
      </output>
    </details>}
  </div>;
}
