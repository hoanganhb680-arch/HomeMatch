import type { RentalLead } from "./contracts";
import { formatValue } from "./preference-model";

export function ListingGaps({ lead, minimum, conditions = [] }: {
  lead: RentalLead; minimum?: number | null; conditions?: string[];
}) {
  const gaps = lead.criteria_gaps;
  return <>
    {lead.floor_area_m2 != null && minimum != null && <p>Diện tích theo tin: {lead.floor_area_m2} m².</p>}
    {gaps === undefined && <>
      {minimum != null && lead.floor_area_m2 == null && <p>Chưa xác minh diện tích tối thiểu {minimum} m².</p>}
      <p>Lượt tìm này chưa lưu đối chiếu từng tiêu chí.</p>
    </>}
    {(!!gaps?.length || !!conditions.length) && <div>
      <strong>Cần kiểm tra theo nhu cầu của bạn</strong>
      <ul>{gaps?.map(gap => <li key={gap.field}>
        {gap.label} · {formatValue({state: "KNOWN", value: gap.value}, {group: gap.field.split(".")[0]})}
        {gap.strength === "HARD" ? " (bắt buộc)" : gap.strength === "SOFT" ? " (ưu tiên)" : ""}
        {" — "}{gap.observed != null ? "theo tin: " + formatValue({state: "KNOWN", value: gap.observed}, {group: gap.field.split(".")[0]})
          : gap.reason === "TOTAL_COST" ? "chưa xác minh tổng tiền thuê và phí"
          : gap.reason === "COST_SCOPE" ? "chưa rõ ngân sách có bao gồm phí" : "chưa xác minh"}
      </li>)}
      {conditions.map(text => <li key={text}>{text} — chưa xác minh</li>)}</ul>
    </div>}
  </>;
}

export function UncertainListings({ leads = [], conditions, minimum, expand = false }: {
  leads?: RentalLead[]; conditions?: string[]; minimum?: number | null; expand?: boolean;
}) {
  if (!leads.length) return null;
  return <details open={expand || undefined}><summary>Giá thẻ tin cần kiểm tra ({leads.length})</summary>
    <p>Mô tả chưa chứng minh giá cố định của phòng. Các tin này nằm ngoài danh sách ưu tiên.</p>
    <ul>{leads.map(lead => <li key={lead.url}><a href={lead.url} target="_blank" rel="noreferrer">{lead.title}</a>
      <p>{lead.price_quote} · {lead.source} · {lead.evidence === "CARD_ONLY" ? "Mới có giá trên thẻ tin" : "Chưa đối chiếu được mức giá tháng"}</p>
      <ListingGaps lead={lead} conditions={conditions} minimum={minimum} />
    </li>)}</ul>
  </details>;
}
