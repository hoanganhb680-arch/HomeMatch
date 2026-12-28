import { ExploreOffers } from "./explore-offers";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, type ChatResearch, type Message, type ResearchJob, type Thread, type Versions } from "./contracts";
import { describeSource, UncertainListings } from "./listing-gaps";
import { PartialResearch, RemainingReads } from "./partial-research";
import { Icon } from "./interface-icon";
import { RentalShortlist } from "./rental-shortlist";
import { isResearchActive, researchJobQuery } from "./research-job";

export function ChatResearchResult({ account, threadId, message, versions, onOpen }: {
  account: string; threadId: string; message: Message; versions?: Versions; onOpen: (id: string, region?: string) => void;
}) {
  const client = useQueryClient();
  const id = message.research_job_id;
  const snapshot = message.research;
  const watching = !!id && isResearchActive(snapshot?.status);
  const query = researchJobQuery(account, id, versions);
  const job = useQuery({...query, enabled: watching});
  const currentJob = watching ? job.data : undefined;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!currentJob || isResearchActive(currentJob.status)) return;
    const latest: ChatResearch = { ...currentJob.report, status: currentJob.status };
    client.setQueryData<Thread>(["thread", account, threadId], current => current && ({
      ...current,
      messages: current.messages.map(row => row.id === message.id && row.research_job_id === currentJob.id &&
        isResearchActive(row.research?.status)
        ? {...row, research: latest, research_expires_at: currentJob.expires_at, research_versions: currentJob.versions}
        : row),
    }));
    void client.invalidateQueries({queryKey: ["research-history", account, currentJob.search_id]});
  }, [account, client, currentJob, message.id, threadId]);

  async function cancel() {
    if (!id || busy) return;
    setBusy(true);
    setError("");
    try {
      const receipt = await api<ResearchJob>("/research/jobs/" + id + "/cancel", {
        expectedAccount: account, method: "POST",
      });
      await client.cancelQueries({queryKey: query.queryKey, exact: true});
      client.setQueryData(query.queryKey, receipt);
    } catch {
      setError("Chưa xác nhận được lượt tìm đã dừng. Hãy thử lại.");
    } finally {
      setBusy(false);
    }
  }

  if (!snapshot) return null;
  const recorded = currentJob?.versions ?? message.research_versions;
  const expiresAt = currentJob?.expires_at ?? message.research_expires_at;
  const report: ChatResearch = expiresAt && expiresAt * 1000 <= Date.now()
    ? {status: "EXPIRED" as const}
    : recorded && versions && (versions.current_search !== recorded.current_search || versions.persistent !== recorded.persistent)
    ? {status: "STALE" as const}
    : currentJob
    ? {...currentJob.report, status: currentJob.status, progress: currentJob.progress, partial: currentJob.partial, activity: currentJob.activity}
    : snapshot;

  return <div className="chat-research-result">
    {id && report.status === "COMPLETED" && report.area && !!report.region_options?.length &&
      <div role="group" aria-label="Xác định khu vực tìm trọ">
        <p>“{report.area}” có ở nhiều tỉnh, thành. Chọn nơi bạn muốn thuê để mở mẫu tìm lại. Hồ sơ đã lưu vẫn giữ nguyên.</p>
        {report.region_options.map(region => <button type="button" key={region} className="text-button"
          disabled={report.area!.length + region.length + 2 > 160}
          onClick={() => onOpen(id, region)}>{region}</button>)}
      </div>}
    <ChatListings jobId={id} report={report} account={account} />
    {id && <div className="chat-research-actions">
      {isResearchActive(report.status) && <button type="button" className="text-button" disabled={busy}
        onClick={() => void cancel()}>Dừng tìm tin</button>}
      <button type="button" className="text-button" onClick={() => onOpen(id)}>Mở lượt tìm</button>
    </div>}
    {watching && job.isError && <p role="status">Chưa cập nhật được tiến độ. Đang thử kết nối lại…</p>}
    {error && <p role="alert">{error}</p>}
  </div>;
}

function ChatListings({ report, account, jobId }: { jobId?:string; report: ChatResearch; account: string }) {
  if (isResearchActive(report.status)) return <section className="chat-research-progress" aria-label="Tiến độ tìm phòng">
    <h3><Icon name="search" /> Đang tìm phòng</h3>
    <div role="status">
      <p className="work-status">{report.status === "QUEUED"
        ? "Đang chờ tìm tin thuê…" : "Đang tìm và đọc tin thuê…"}</p>
      {report.status === "READING" && <PartialResearch activity={report.activity} partial={report.partial} />}
      {!!report.progress?.length && <ul>{report.progress.map(source => <li key={source.name}>
        <strong>{source.name}</strong> · {describeSource(source)}
      </li>)}</ul>}
    </div>
  </section>;
  if (report.status === "CANCELLED") return <p>Đã dừng lượt tìm này.</p>;
  if (report.status === "EXPIRED") return <p>Kết quả nguồn đã hết hạn. Mở lượt tìm để tìm lại.</p>;
  if (report.status === "STALE") return <p>Lượt tìm này dùng hồ sơ cũ. Bạn có thể nhắn để tìm theo nhu cầu mới.</p>;
  if (report.status === "FAILED") return <div className="alert" role="status">
    <p>Chưa đọc được nguồn tin cho lượt này. Bạn có thể nhắn để thử lại.</p>
    {report.sources?.map(s => <p key={s.name}>{s.name} · {describeSource(s)}</p>)}
  </div>;

  const leads = report.leads ?? [];
  return <section className="chat-listings result-reveal" aria-label="Kết quả tìm phòng">
    {jobId && <ExploreOffers key={jobId} jobId={jobId} account={account} leads={leads}/>}
    <RentalShortlist key={account} account={account} report={report} leads={leads} />
    <UncertainListings leads={report.uncertain} minimum={report.min_floor_area_m2}
      conditions={report.condition_details ?? report.unverified_conditions} expand={!leads.length} />
    {report.incomplete && <p role="status">Lượt đọc kết thúc sớm. Đây là các tin đã đối chiếu được.</p>}
    <RemainingReads report={report} />
    {report.sources?.some(source => source.status !== "OK") && <p className="subdued">
      Danh sách dựa trên các nguồn đã đọc được.
    </p>}
    {report.sources && report.sources.length > 0 && <small>
      {report.sources.map(source => source.name + " · " + describeSource(source)).join(" / ")}
    </small>}
  </section>;
}
