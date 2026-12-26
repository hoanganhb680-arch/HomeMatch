import { CostDetails, DecisionSummary } from "./rental-decision";
import { Icon } from "./interface-icon";
import {useMemo, useState, type Dispatch, type SetStateAction} from "react";
import {offerKey, type ChatResearch, type Condition, type CriterionGap, type RentalLead} from "./contracts";
import {hasFixedTotal, monthlyPrice, GapList, ListingGaps, ListingPrice, MatchLabel} from "./listing-gaps";
import {JourneyMap, ListingJourney} from "./listing-journey";

type ShortlistProps = {account: string; report: ChatResearch; leads: RentalLead[]};
type Criteria = {decision?: ChatResearch["decision"]; conditions?: (Condition | string)[]; minimum?: number | null};

function budgetLabel(leads: RentalLead[]) {
  const facts = leads.flatMap(lead => lead.criteria_findings ?? []);
  if (facts.some(f => f.field === "budget.total_max")) return "Trần áp dụng";
  const scope = facts.find(f => f.field === "budget.cost_scope")?.value;
  if (scope === "TOTAL_COST") return "Tổng cả phí";
  if (scope === "RENT_ONLY") return "Riêng tiền thuê";
  if (facts.some(f => f.reason === "COST_SCOPE")) return "Ngân sách chưa rõ phí";
  return "Ngân sách";
}

function Price({lead}: {lead: RentalLead}) {
  const minimum = lead.monthly_min_vnd;
  return <div className="listing-price">
    <ListingPrice lead={lead} compact />
    {lead.evidence === "MONTHLY_MENTION" && monthlyPrice(lead) !== null &&
      <small className="price-basis">Tiền thuê</small>}
    {hasFixedTotal(lead) && minimum != null ?
      <small className="fee-breakdown">Tổng cố định {minimum.toLocaleString("vi-VN")} ₫/tháng</small> :
      minimum != null && minimum > lead.rent_vnd &&
      <small className="fee-breakdown">
        Phí đã biết +{(minimum - lead.rent_vnd).toLocaleString("vi-VN")} ₫.
        {" "}Tổng ít nhất {minimum.toLocaleString("vi-VN")} ₫/tháng.
      </small>}
  </div>;
}

function Missing({lead, criteria, shared}: {lead: RentalLead; criteria: Criteria; shared?: CriterionGap[]}) {
  const unknownBasis = lead.evidence !== "MONTHLY_MENTION" &&
    !lead.criteria_gaps?.some(g => g.reason === "RENT_BASIS" && g.observed == null);
  return <>
    {unknownBasis && <p className="basis-note">Chưa rõ giá cho cả căn hay phòng.</p>}
    <GapList items={lead.criteria_gaps?.filter(g => !shared?.some(common => common.field === g.field))}
      conditions={shared ? undefined : criteria.conditions} />
    {lead.criteria_gaps === undefined && <>
      {criteria.minimum != null && lead.floor_area_m2 == null &&
        <p>Chưa xác minh diện tích tối thiểu {criteria.minimum} m².</p>}
      <p>Lượt tìm này chưa lưu đối chiếu từng tiêu chí.</p>
    </>}
  </>;
}

function Comparison({leads: all, criteria, hidden, setHidden}: {
  leads: RentalLead[]; criteria: Criteria; hidden: string[]; setHidden: Dispatch<SetStateAction<string[]>>;
}) {
  const leads = all.filter(row => !hidden.includes(offerKey(row)));
  function toggle(key: string) {
    setHidden(current => current.includes(key) ? current.filter(id => id !== key) : [...current, key]);
  }
  // Only move identical missing facts into the caption. Observations and
  // differing priorities belong to the specific offer, even at the same URL.
  const shared = (leads[0].criteria_gaps ?? []).filter(gap =>
    gap.status === "UNKNOWN" && gap.observed == null &&
    leads.every(row => row.criteria_gaps?.some(item => JSON.stringify(item) === JSON.stringify(gap))));
  return <div className="comparison-view">
    {all.length > 2 && <div className="compare-picks" role="group" aria-label="Chọn tin để so sánh">
      <span>So sánh</span>
      {all.map((lead, index) => {
        const key = offerKey(lead);
        const active = !hidden.includes(key);
        return <button key={key} type="button" aria-pressed={active} disabled={active && leads.length <= 2}
          title={lead.street_address || lead.title} onClick={() => toggle(key)}>
          {active && <Icon name="check" size={13}/>}Tin {index + 1}
        </button>;
      })}
      {hidden.length > 0 && <button type="button" className="text-button" onClick={() => setHidden([])}>Chọn tất cả</button>}
    </div>}
    <table className="rent-comparison" aria-label="So sánh tin thuê">
    {(shared.length > 0 || !!criteria.conditions?.length) && <caption>
      <strong>Cần kiểm tra ở cả {leads.length} tin</strong>
      <GapList items={shared} conditions={criteria.conditions} />
    </caption>}
    <thead><tr><th scope="col">Tin đăng</th><th scope="col">Giá tháng</th>
      <th scope="col">Diện tích</th><th scope="col">Đối chiếu</th></tr></thead>
    <tbody>{leads.map(lead => <tr key={offerKey(lead)}>
      <th scope="row"><a href={lead.url} target="_blank" rel="noreferrer">{all.indexOf(lead) + 1}. {lead.street_address || lead.title}</a>
        <small>{lead.source}{lead.room_code ? " · " + lead.room_code : ""}</small></th>
      <td><Price lead={lead} /><CostDetails compact lead={lead} decision={criteria.decision} /></td>
      <td>{lead.floor_area_m2 != null ? lead.floor_area_m2 + " m²" : "Chưa rõ diện tích"}</td>
      <td><MatchLabel lead={lead} /><Missing lead={lead} criteria={criteria} shared={shared} /></td>
    </tr>)}</tbody>
  </table></div>;
}

type Offers = {account: string; leads: RentalLead[]; criteria: Criteria};
function OfferCard({lead, rank, account, leads, criteria}: Offers & {lead: RentalLead; rank: number}) {
  return <>
        <div className="listing-head">
          <span className="listing-rank" aria-hidden="true">{rank}</span>
          <Price lead={lead} />
          {lead.floor_area_m2 != null && <span className="listing-size">{lead.floor_area_m2} m²</span>}
        </div>
        {lead.street_address?.trim() && <p className="listing-address"><Icon name="pin" size={16}/><span>{lead.street_address}</span></p>}
        <h4 className="listing-title"><a href={lead.url} target="_blank" rel="noreferrer">{lead.title}</a></h4>
        <div className="listing-byline">{lead.source} <MatchLabel lead={lead} /></div>
        <CostDetails lead={lead} decision={criteria.decision} />
        <Missing lead={lead} criteria={criteria} />
        <div className="listing-actions">
          <ListingJourney account={account} lead={lead} leads={leads} matrix={criteria.decision?.matrix_enabled} />
          {lead.match_group ? <details>
            <summary><Icon name="expand" size={16}/>Chi tiết tin</summary>
            <ListingGaps lead={lead} {...criteria} hideGaps />
          </details> : <ListingGaps lead={lead} {...criteria} hideGaps />}
        </div>
  </>;
}

function listingPins(leads: RentalLead[]) {
  return leads.flatMap((lead, index) => {
    const point = lead.published_point;
    if (!point || !Number.isFinite(point.lat) || !Number.isFinite(point.lon) ||
      Math.abs(point.lat) > 90 || Math.abs(point.lon) > 180) return [];
    return [{url: offerKey(lead), title: lead.street_address || lead.title, rank: index + 1, point,
      price: monthlyPrice(lead)?.toLocaleString("vi-VN")}];
  });
}

const views = [
  {value:"list", label:"Danh sách"}, {value:"compare", label:"So sánh"}, {value:"map", label:"Bản đồ"},
] as const;
type View = typeof views[number]["value"];

export function RentalShortlist({account, report, leads}: ShortlistProps) {
  const [view, setView] = useState<View>("list");
  const [hidden, setHidden] = useState<string[]>([]);
  const pins = useMemo(() => listingPins(leads), [leads]);
  const [selected, setSelected] = useState("");
  const current = leads.find(row => offerKey(row) === selected)
    ?? leads.find(row => offerKey(row) === pins[0]?.url) ?? leads[0];
  const criteria = {decision: report.decision, conditions: report.condition_details ?? report.unverified_conditions, minimum: report.min_floor_area_m2};
  const mode = view === "compare" && leads.length < 2 ? "list" : view;
  return <>
    <header className="chat-result-heading">
      <div>
        <h3>{leads.length === 5 ? "Top 5 tin thuê" : leads.length ? leads.length + " tin thuê ưu tiên" : "Kết quả tìm phòng"}</h3>
        <p>{report.area || "Theo phạm vi các nguồn đã đọc"}{report.max_rent_vnd != null &&
          " · " + budgetLabel(leads) + " đến " + report.max_rent_vnd.toLocaleString("vi-VN") + " ₫/tháng"}</p>
        {report.incomplete && <small>Chưa khảo sát hết các nguồn</small>}
      </div>
    </header>
    <DecisionSummary decision={report.decision}/>
    {!!leads.length && <div role="group" aria-label="Cách xem tin thuê" className="result-views">
      {views.map(({value, label}) => value === "compare" && leads.length < 2 ? null :
        <button key={value} type="button" aria-pressed={mode === value} onClick={() => setView(value)}>
          <Icon name={value} size={17}/>{label}
        </button>)}
    </div>}
    {!leads.length ? <p>Chưa thấy tin có bằng chứng giá tháng phù hợp trong các nguồn đã đọc.</p> :
      mode === "compare" ? <Comparison leads={leads} criteria={criteria} hidden={hidden} setHidden={setHidden} /> :
      mode === "map" ? <div className="offers-map">
        {pins.length > 0 ? <>
          <JourneyMap overview pins={pins} selectedUrl={offerKey(current)} onSelect={setSelected}/>
          <p className="map-caption">Ghim gần đúng theo nguồn đăng. Giá theo tháng (₫), chưa chốt các khoản phí.</p>
        </> : <p className="map-caption">Các tin chưa có tọa độ. Mở Bản đồ và đường đi để chọn điểm xuất phát.</p>}
        <div role="group" aria-label="Chọn tin trên bản đồ" className="map-offers">
          {leads.map((row, i) => <button type="button" key={offerKey(row)}
            aria-pressed={row === current} onClick={() => setSelected(offerKey(row))}>
            <Icon name="pin" size={14}/>Tin {i + 1}
            {!pins.some(pin => pin.url === offerKey(row)) && <small>Thiếu ghim</small>}
          </button>)}
        </div>
        <div key={offerKey(current)} aria-live="polite" className="chat-listing">
          <OfferCard account={account} leads={leads} criteria={criteria} lead={current} rank={leads.indexOf(current) + 1}/>
        </div>
      </div> :
      <ol className="chat-listing-rank">{leads.map((lead, i) => <li className="chat-listing" key={offerKey(lead)}>
        <OfferCard account={account} leads={leads} lead={lead} criteria={criteria} rank={i + 1}/>
      </li>)}</ol>}
    {!!leads.length && <p className="subdued">Giá lấy từ tin đăng. Hỏi bên cho thuê về phí và tình trạng còn phòng.</p>}
  </>;
}
