import { offerKey } from "./contracts";
import type { ChatResearch, ResearchActivity, SourceReport } from "./contracts";
import { ListingGaps, ListingPrice } from "./listing-gaps";

export function RemainingReads({report}: {report: Pick<ChatResearch, "summary" | "stop_reason" | "remaining_by_source">}) {
  const remaining = Object.entries(report.remaining_by_source ?? {});
  const stop = report.stop_reason;
  return <>
    {report.summary && <p className="subdued">Đã đối chiếu {report.summary.assessed} phương án
      {" · "}{report.summary.matched} kết quả đủ căn cứ cho điều kiện bắt buộc</p>}
    {stop === "SOURCE_CAPPED" && <p>Nguồn giới hạn số kết quả có thể đọc.</p>}
    {stop === "UNRESOLVED_REGION" && <p>Chưa xác định được địa bàn. Cần đối chiếu lại vị trí từng tin.</p>}
    {stop === "BUDGET_EXHAUSTED" && <p>Đã hết lượt đọc cho lần tìm này.</p>}
    {stop === "CURSOR_STALLED" && <p>Nguồn trả lại trang đã đọc. Đã dừng để tránh trùng.</p>}
    {remaining.length > 0 && <p className="subdued">Lượt tìm còn các bước chưa khảo sát · {remaining.map(([source, count]) => `${source} (${count})`).join(" · ")}</p>}
  </>;
}

export function PartialResearch({activity, partial}: {activity?: ResearchActivity; partial?: SourceReport}) {
  return <>
    {activity && <div role="status" className="read-counts">Đã nhận kết quả <strong>{activity.completed}/{activity.attempted}</strong> lượt đọc · {activity.discovery} lượt tìm · {activity.detail} lượt đọc chi tiết</div>}
    {!!partial?.leads?.length && <section aria-label="Kết quả tạm thời">
      <h4>Kết quả tạm thời</h4>
      <ol>{partial.leads.map(lead => <li key={offerKey(lead)}>
        <a href={lead.url} target="_blank" rel="noreferrer">{lead.title}</a>
        <p><ListingPrice lead={lead} /> · {lead.source}</p>
        <ListingGaps lead={lead} conditions={partial.condition_details ?? partial.unverified_conditions} minimum={partial.min_floor_area_m2} />
      </li>)}</ol>
    </section>}
  </>;
}
