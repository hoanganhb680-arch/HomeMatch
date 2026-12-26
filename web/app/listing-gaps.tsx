import {useEffect, useState} from "react";
import {Icon} from "./interface-icon";
import { offerKey } from "./contracts";
import { formatCondition, type CriterionGap, type Condition, type RentalLead, type ResearchSource } from "./contracts";
import { formatValue, optionLabels } from "./preference-model";

export function describeSource(source: ResearchSource) {
  if (source.status === "RATE_LIMITED") return "nguồn đang giới hạn lượt đọc";
  if (source.status === "PARSE_ERROR") return "chưa đọc được định dạng nguồn";
  if (source.status === "EMPTY") return "đã tìm, không có kết quả";
  if (source.status === "PARTIAL") return "chỉ nhận được một phần kết quả";
  if (source.status !== "OK") return "chưa đọc được nguồn";
  if (source.hits != null) return `${source.hits} URL tìm thấy · ${source.new_listings ?? 0} tin bổ sung`;
  return `đã xét ${source.read ?? 0} thẻ tin`;
}


export function monthlyPrice(lead: RentalLead) {
  const price = lead.evidence === "MONTHLY_MENTION" ? lead.rent_vnd : lead.published_monthly_vnd;
  return price && Number.isFinite(price) && price > 0 ? price : null;
}

export function ListingPrice({lead, compact}: {lead: RentalLead; compact?: boolean}) {
  const verified = lead.evidence === "MONTHLY_MENTION";
  const price = monthlyPrice(lead);
  if (!price) return <span className="subdued">Chưa xác minh giá tháng</span>;
  return <>
    <strong>{price.toLocaleString("vi-VN")} ₫/tháng</strong>
    {!verified && <small className="subdued">{lead.published_property_type === "SHARED_ROOM"
      ? "Giá chỗ ở ghép · cần xác minh theo người" : compact ? "Giá niêm yết" : " · Giá niêm yết, chưa rõ có phải giá cả căn hay phòng"}</small>}
  </>;
}

export function MatchLabel({lead}: {lead: RentalLead}) {
  if (!lead.match_group || lead.match_group === "EXCLUDED") return null;
  const labels = {
    MATCHES_LISTING: "Đủ căn cứ cho điều kiện bắt buộc",
    NEEDS_VERIFICATION: "Cần xác minh điều kiện bắt buộc",
    SUGGESTION: "Gợi ý theo hồ sơ",
  };
  return <span className="match-label">{labels[lead.match_group]}</span>;
}

function Inquiry({text}: {text: string}) {
  const [state, setState] = useState<"idle" | "copied" | "denied">("idle");
  useEffect(() => {
    if (state === "idle") return;
    const timer = window.setTimeout(() => setState("idle"), 2800);
    return () => window.clearTimeout(timer);
  }, [state]);
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setState("copied");
    } catch { setState("denied"); }
  }
  return <details className="inquiry">
    <summary>Câu hỏi cho người đăng</summary>
    <p>{text}</p>
    <button type="button" className="text-button" onClick={() => void copy()}>
      <Icon name={state === "copied" ? "check" : "copy"} size={16}/>
      <span aria-live="polite">{state === "copied" ? "Đã sao chép" : "Sao chép câu hỏi"}</span>
    </button>
    {state === "denied" && <p role="status">Hãy chọn đoạn chữ phía trên để sao chép thủ công.</p>}
  </details>;
}

export function hasFixedTotal(lead: RentalLead) {
  if (lead.cost) return lead.cost.complete && lead.cost.monthly_floor === lead.cost.high_month_floor;
  return Boolean(lead.evidence === "MONTHLY_MENTION" && lead.fee_coverage_quote &&
    lead.monthly_min_vnd != null && !lead.occupants_missing &&
    !lead.conflicting_fields?.some(field => field.startsWith("budget.")));
}

function OfferStatus({lead}: {lead: RentalLead}) {
  if (!lead.match_group || lead.match_group === "EXCLUDED") return null;
  const cost = lead.monthly_min_vnd;
  const questions = [...new Set((lead.criteria_gaps ?? [])
    .filter(gap => !gap.field.startsWith("budget."))
    .map(gap => gap.label.toLocaleLowerCase("vi-VN")))];
  const askRent = lead.evidence !== "MONTHLY_MENTION" ||
    lead.criteria_gaps?.some(gap => gap.field.startsWith("budget."));
  return <>
    <p><strong><MatchLabel lead={lead} /></strong></p>
    {hasFixedTotal(lead) && cost != null ? <p>
      Tổng cố định theo tin {cost.toLocaleString("vi-VN")} ₫/tháng. Chưa tính chi phí theo sử dụng.
    </p> : cost != null && cost > lead.rent_vnd && <p>
      Ít nhất {cost.toLocaleString("vi-VN")} ₫/tháng gồm tiền thuê và phụ phí đã biết. Chưa chốt tổng phí.
    </p>}
    {!!lead.room_fee_vnd && <p>Phí cố định {lead.room_fee_vnd.toLocaleString("vi-VN")} ₫/phòng mỗi tháng.</p>}
    {!!lead.person_fee_vnd && <p>Phí cố định {lead.person_fee_vnd.toLocaleString("vi-VN")} ₫/người mỗi tháng.</p>}
    {hasFixedTotal(lead) && <details><summary>Căn cứ tính tổng</summary><q>{lead.fee_coverage_quote}</q></details>}
    <p className="subdued">{lead.availability === "PUBLISHED_VACANT"
      ? "Nguồn ghi còn phòng. Chưa xác nhận ngày nhận phòng."
      : "Chưa xác nhận còn phòng."}</p>
    <Inquiry text={"Anh/chị cho em hỏi " + (lead.room_code ? "phòng " + lead.room_code : "chỗ này") +
      " còn trống và có thể nhận từ ngày nào ạ?" +
      (askRent ? " Anh/chị cho em xin giá thuê nguyên phòng hoặc căn mỗi tháng và các khoản phí bắt buộc được không ạ?" : "") +
      (questions.length ? " Em muốn kiểm tra thêm về " + questions.join(", ") + "." : "")} />
  </>;
}

export function ListingGaps({ lead, minimum, hideGaps, conditions = [] }: {
  lead: RentalLead; minimum?: number | null; hideGaps?: boolean; conditions?: (Condition | string)[];
}) {
  const gaps = lead.criteria_gaps;
  const choice = lead.criteria_findings?.find(f => f.field === "property_type" && f.status === "PASS" && f.option_rank);
  const area = [lead.published_ward, lead.published_district || lead.published_locality,
    lead.published_region].filter(Boolean).join(", ");
  return <>
    <OfferStatus lead={lead} />
    {lead.occupants_missing && <p>Chưa rõ số người ở. Chi phí tối thiểu chỉ tính phí cho một người.</p>}
    {!!lead.reader_notes?.length && <details>
      <summary>Dữ kiện đọc từ mô tả</summary>
      <p className="subdued">Kiểm tra lại điều kiện áp dụng trên tin gốc trước khi liên hệ.</p>
      <ul>{lead.reader_notes.map((note, index) =>
        <li key={index}><q>{note.quote}</q></li>)}</ul>
      <a href={lead.url} target="_blank" rel="noreferrer">{lead.source}</a>
      {lead.observed_at && <> · Đọc lúc {new Date(lead.observed_at).toLocaleString("vi-VN")}</>}
    </details>}
    {choice && <p>{optionLabels[String(choice.observed)] ?? choice.observed} · {choice.option_rank === 1 ? "Lựa chọn ưu tiên" : "Phương án thay thế"}</p>}
    {lead.attribution && <p className="subdued">{lead.attribution}</p>}
    {!lead.street_address?.trim() && area &&
      <p className="subdued">Địa bàn theo tin · {area}. Chưa có địa chỉ chính xác.</p>}
    <p className="subdued">{lead.published_point
      ? "Ghim theo nguồn đăng. Chưa xác minh cửa vào phòng."
      : "Chưa có tọa độ phòng. Cần xác nhận điểm đi để ước tính hành trình."}</p>
    {lead.physical_unit && <p>Mã phòng theo nguồn: {lead.physical_unit.unit_id}</p>}
    {!!lead.possible_duplicate_urls?.length && <p className="subdued">Có tin cùng địa chỉ. Cần xác minh có phải cùng một phòng.</p>}
    {lead.floor_area_m2 != null && <p>Diện tích theo tin: {lead.floor_area_m2} m².</p>}
    {!hideGaps && gaps === undefined && <>
      {minimum != null && lead.floor_area_m2 == null && <p>Chưa xác minh diện tích tối thiểu {minimum} m².</p>}
      <p>Lượt tìm này chưa lưu đối chiếu từng tiêu chí.</p>
    </>}
    {lead.observed_at && lead.review_reason && !lead.criteria_findings?.some(f => f.status === "PASS") && <details>
      <summary>Bằng chứng theo tin đăng</summary>
      <p>Dữ liệu của bài đăng, chưa xác minh cho từng phòng.</p>
      <ul>
        {area && <li>Địa bàn · {area}</li>}
        {lead.price_quote && <li>Giá đăng · {lead.price_quote}</li>}
        {lead.scope_excerpt && <li><q>{lead.scope_excerpt}</q></li>}
      </ul>
      <a href={lead.url} target="_blank" rel="noreferrer">{lead.source}</a>
      {" · Đọc lúc "}{new Date(lead.observed_at).toLocaleString("vi-VN")}
    </details>}
    {lead.criteria_findings?.some(f => f.status === "PASS") && <details>
      <summary>Bằng chứng theo tin đăng</summary>
      {lead.offer_excerpt && <blockquote>{lead.offer_excerpt}</blockquote>}
      <ul>{lead.criteria_findings.filter(f => f.status === "PASS").map(f => <li key={f.field}>
        {f.label} · {f.excerpt && f.excerpt !== lead.offer_excerpt ? f.excerpt : String(f.observed)} {f.locator && <small>({f.locator})</small>}
      </li>)}</ul>
      <a href={lead.url} target="_blank" rel="noreferrer">{lead.source}</a>
      {lead.observed_at && <> · Đọc lúc {new Date(lead.observed_at).toLocaleString("vi-VN")}</>}
    </details>}
    {!hideGaps && <GapList items={gaps} conditions={conditions} />}
  </>;
}

// Two budget fields can describe a single missing fact. Preserve both values,
// and keep them separate when their status, evidence or priority differs.
function displayGaps(gaps: CriterionGap[]) {
  const scope = gaps.find(g => g.field === "budget.cost_scope");
  const cap = gaps.find(g => g.field === "budget.max");
  if (!cap || !scope || !scope.reason || cap.reason !== scope.reason || cap.strength !== scope.strength
    || cap.status !== scope.status || scope.observed != null || cap.observed != null) return gaps;
  const basis = formatValue({state: "KNOWN", value: scope.value}, {group: "budget"});
  return gaps.filter(g => g !== scope).map(g => g === cap ? {...cap, label: cap.label + " · " + basis} : g);
}

export function GapList({items = [], conditions = []}: {items?: CriterionGap[]; conditions?: (Condition | string)[]}) {
  const gaps = displayGaps(items);
  return <>
    {(!!gaps?.length || !!conditions.length) && <div className="listing-gaps">
      <strong>Cần kiểm tra theo nhu cầu của bạn</strong>
      <ul>{gaps?.map(gap => <li key={gap.field}>
        {gap.label} · {formatValue({state: "KNOWN", value: gap.value}, {group: gap.field.split(".")[0]})}
        {gap.strength === "HARD" ? " (bắt buộc)" : gap.strength === "SOFT" ? " (ưu tiên)" : ""}
        {" — "}{gap.observed != null ? (gap.status === "DIFFERS" ? "khác nhu cầu, theo tin: " : "theo tin: ")
          + formatValue({state: "KNOWN", value: gap.observed}, {group: gap.field.split(".")[0]})
          : gap.reason === "RENT_BASIS" ? "chưa rõ giá cho cả căn hay phòng"
          : gap.reason === "CONFLICT" ? "dữ liệu trong tin mâu thuẫn"
          : gap.reason === "TOTAL_COST" ? "chưa xác minh tổng tiền thuê và phí"
          : gap.reason === "COST_SCOPE" ? "chưa rõ ngân sách có bao gồm phí" : "chưa xác minh"}
      </li>)}
      {conditions.map(condition => {
        const note = typeof condition === "string" ? {text: condition} : condition;
        return <li key={JSON.stringify([note.scope, note.text])}>{formatCondition(note)} — chưa xác minh</li>;
      })}</ul>
    </div>}
  </>;
}

const reviewReasons: Record<NonNullable<RentalLead["review_reason"]>, string> = {
  AREA: "Diện tích mô tả có thể thấp hơn yêu cầu",
  NON_RESIDENTIAL: "Chưa có căn cứ đây là chỗ ở",
  SHARE: "Tin có thể chỉ cho thuê một chỗ ở ghép",
  MULTIPLE: "Chưa tách được giá của từng căn",
  RESTRICTION: "Cần kiểm tra điều kiện thuê",
  CONDITIONAL: "Giá có điều kiện hoặc đã thay đổi",
  CARD_DISAGREES: "Giá trên thẻ và tin chi tiết khác nhau",
  UNVERIFIED: "Chưa xác minh được đối tượng thuê và giá tương ứng",
  AMBIGUOUS_REGION: "Địa danh trùng ở nhiều tỉnh thành, cần làm rõ khu vực",
};

export function UncertainListings({ leads = [], conditions, minimum, expand = false }: {
  leads?: RentalLead[]; conditions?: (Condition | string)[]; minimum?: number | null; expand?: boolean;
}) {
  if (!leads.length) return null;
  const contents = <>
    <p>Các tin này nằm ngoài danh sách ưu tiên. Bạn có thể mở tin gốc để kiểm tra thêm.</p>
    <ul>{leads.map(lead => <li key={offerKey(lead)}><a href={lead.url} target="_blank" rel="noreferrer">{lead.title}</a>
      <p>{lead.price_quote} · {lead.source}{lead.evidence === "CARD_ONLY" ? " · Mới có giá trên thẻ tin" : lead.evidence !== "MONTHLY_MENTION" && " · Chưa đối chiếu được mức giá tháng"}</p>
      {lead.review_reason && <p>{reviewReasons[lead.review_reason]}</p>}
      <ListingGaps lead={lead} conditions={conditions} minimum={minimum} />
    </li>)}</ul>
  </>;
  return expand
    ? <section><h3>Tin cần kiểm tra thêm ({leads.length})</h3>{contents}</section>
    : <details><summary>Giá thẻ tin cần kiểm tra ({leads.length})</summary>{contents}</details>;
}
