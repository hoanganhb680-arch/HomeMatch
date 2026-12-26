"use client";

import {Reassessment} from "./reassessment";
import {isRequestId, tabStorage} from "./tab-storage";
import { offerKey } from "./contracts";
import { ListingPrice } from "./listing-gaps";
import { useState, type FormEvent } from "react";
import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, api, type Profile, type ResearchJob } from "./contracts";
import { isResearchActive, researchJobQuery } from "./research-job";

import { describeSource, ListingGaps, UncertainListings } from "./listing-gaps";
import { PartialResearch, RemainingReads } from "./partial-research";
import { DecisionSummary, CostDetails, changesLabel } from "./rental-decision";
import { ListingJourney } from "./listing-journey";

const statusText: Record<ResearchJob["status"], string> = {
  QUEUED: "Đang chờ tìm", READING: "Đang đọc nguồn", COMPLETED: "Đã đọc nguồn",
  FAILED: "Lỗi nguồn", STALE: "Hồ sơ đã đổi", EXPIRED: "Kết quả đã hết hạn", CANCELLED: "Đã dừng",
};
type HistoryPage = {jobs: ResearchJob[]; next: string | null};
type SearchDraft = {budget?: string; area?: string; destination?: string; edited?: boolean};

function readDraft(key: string): SearchDraft {
  let stored: unknown;
  try { stored = JSON.parse(tabStorage.getItem(key) ?? "null"); }
  catch { return {}; }
  if (!stored || typeof stored !== "object" || Array.isArray(stored)) return {};
  const {area, budget, destination, edited} = stored as Record<string, unknown>;
  const amount = typeof budget === "string" ? Number(budget) : NaN;
  return {
    area: typeof area === "string" && area.length <= 160 ? area : undefined,
    budget: typeof budget === "string" && (budget === "" ||
      (Number.isSafeInteger(amount) && amount > 0 && amount <= 1_000_000_000)) ? budget : undefined,
    destination: typeof destination === "string" ? destination : undefined,
    edited: edited === true,
  };
}

export function HanoiSearch({ account, searchId, profile, onProfileChanged, initialJob }: {
  account: string; searchId: string; initialJob?: string; profile?: Profile; onProfileChanged: () => Promise<unknown>;
}) {
  const versions = profile?.versions;
  function preference(key: string) {
    const item = profile?.profile.items[key];
    return item?.state === "KNOWN" ? String(item.value) : "";
  }
  const draftKey = "homematch-rental-search:" + account + "/" + searchId;
  const [draft, setDraft] = useState(() => readDraft(draftKey));
  const cache = useQueryClient();
  const historyKey = ["research-history", account, searchId];
  const history = useInfiniteQuery({
    queryKey: historyKey, initialPageParam: "",
    queryFn: ({pageParam, signal}) => api<HistoryPage>("/research/jobs?" + new URLSearchParams({
      search_id: searchId, ...(pageParam ? {before: pageParam} : {}),
    }), {expectedAccount: account, signal}),
    getNextPageParam: (page) => page.next || undefined, staleTime: 0,
  });
  const jobs = history.data?.pages.flatMap(page => page.jobs) ?? [];
  const [selected, select] = useState(initialJob);
  const [editing, setEditing] = useState(!initialJob && draft.edited === true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pendingKey = draftKey + ":pending";
  const jobId = selected ?? jobs[0]?.id;
  const jobQuery = researchJobQuery(account, jobId, versions);
  const detailKey = jobQuery.queryKey;
  const detail = useQuery(jobQuery);
  const job = !detail.isError && detail.data;
  // Use the same overrides for the form and POST. Omitted fields inherit the
  // current profile, whereas an explicit null rent removes the cap.
  const inputs = !editing && (job || jobs.find(item => item.id === jobId))?.inputs;
  const tried = inputs && inputs.trial_changes;
  const displayed = inputs ? {
    area: tried && typeof tried["location.area"] === "string" ? tried["location.area"] : inputs.area ?? undefined,
    budget: tried && typeof tried["budget.max"] === "number" && job && job.report?.decision?.cost_scope==="RENT_ONLY"
      ? String(tried["budget.max"]) : inputs.max_rent_vnd === null ? "" : inputs.max_rent_vnd?.toString(),
    destination: draft.destination,
  } : draft;
  const {budget: editedBudget, area: editedArea, destination: editedDestination} = displayed;

  function storeDraft(next: SearchDraft) {
    tabStorage.setItem(draftKey, JSON.stringify(next));
    setDraft(next);
  }

  function editDraft(field: "budget" | "area" | "destination", value: string) {
    if (field === "destination") {
      storeDraft({...draft, destination: value});
      return;
    }
    storeDraft({...displayed, [field]: value, edited: true});
    setEditing(true);
    setError("");
  }
  const maxIsFlexible = profile?.profile.items["budget.max"]?.strength === "SOFT";
  const ceiling = maxIsFlexible ? "" : preference("budget.max");
  const maxItem = profile?.profile.items["budget.max"];
  const costScope = maxItem && "cost_scope" in maxItem ? maxItem.cost_scope : preference("budget.cost_scope");
  const budget = editedBudget ?? (costScope === "RENT_ONLY" ? ceiling : "");
  const area = editedArea ?? (preference("location.area") || preference("location.anchor"));
  const destination = editedDestination ?? preference("location.anchor");
  const stale = !!job && (job.status === "STALE" || !!versions && (job.versions.current_search !== versions.current_search
    || job.versions.persistent !== versions.persistent));
  const expired = !!job && (job.status === "EXPIRED" || !!job.expires_at && Date.now() >= job.expires_at * 1000);
  const reading = !!job && !stale && !expired && isResearchActive(job.status);
  const run = !editing && !!job && !stale && !expired && job.report;
  const publishers = run ? (run.sources ?? []).filter(source => source.hits === undefined) : [];
  const availableSources = publishers.filter(source => ["OK","PARTIAL"].includes(source.status) && source.read !== null).length;
  const showResults = run && availableSources > 0;
  const unavailable = !editing && !!job && !stale && !expired && job.status === "FAILED";

  function readPending(): {signature: string; id: string} | null {
    try {
      const pending = JSON.parse(tabStorage.getItem(pendingKey) ?? "null");
      return isRequestId(pending?.id) && typeof pending.signature === "string" ? pending : null;
    }
    catch { return null; }
  }

  async function submit(refresh = false, trial?: number) {
    if (busy || !versions) return;
    setBusy(true);
    setError("");
    const path = trial != null && jobId ? "/research/jobs/" + jobId + "/alternatives/" + trial + "/try" : refresh && jobId ? "/research/jobs/" + jobId + "/refresh" : "/research/jobs?search_id=" + searchId;
    const payload = {expected_versions: versions, ...(!refresh && editedArea !== undefined ? {area: area.trim()} : {}),
      ...(!refresh && editedBudget !== undefined ? {max_rent_vnd: budget ? Number(budget) : null} : {})};
    const signature = JSON.stringify([path, payload]);
    const previous = readPending();
    const requestId = previous?.signature === signature ? previous.id : crypto.randomUUID();
    tabStorage.setItem(pendingKey, JSON.stringify({signature, id: requestId}));
    try {
      const receipt = await api<ResearchJob>(path, {expectedAccount: account, method: "POST",
        body: JSON.stringify({...payload, request_id: requestId})});
      if (readPending()?.id === requestId) tabStorage.removeItem(pendingKey);
      select(receipt.id);
      if (editing && tabStorage.getItem(draftKey) === JSON.stringify(draft)) {
        storeDraft({...draft, edited: false});
      }
      setEditing(false);
      cache.setQueryData(["research-job", account, receipt.id, versions.current_search, versions.persistent], receipt);
      await cache.invalidateQueries({queryKey: historyKey});
    } catch (failure) {
      if (failure instanceof ApiError && failure.payload.status === "VERSION_CONFLICT") {
        await onProfileChanged();
        setError("Hồ sơ đã thay đổi. Hãy tìm lại theo nhu cầu mới.");
      } else {
        setError("Chưa nhận được kết quả. Bạn có thể thử lại.");
      }
    } finally {
      setBusy(false);
    }
  }
  async function cancel() {
    if (!jobId || busy) return;
    setBusy(true);
    try {
      const receipt = await api<ResearchJob>("/research/jobs/" + jobId + "/cancel", {expectedAccount: account, method: "POST"});
      await cache.cancelQueries({queryKey: detailKey, exact: true});
      cache.setQueryData(detailKey, receipt);
      await cache.invalidateQueries({queryKey: historyKey});
    } catch {
      setError("Chưa xác nhận được lượt tìm đã dừng. Hãy thử lại.");
    } finally {
      setBusy(false);
    }
  }
  function search(event: FormEvent) { event.preventDefault(); void submit(); }
  const facebook = new URL("https://www.facebook.com/search/posts/");
  facebook.searchParams.set("q", ["cho thuê nhà", area.trim()].filter(Boolean).join(" "));
  function mapLink(...parts: (string | null | undefined)[]) {
    const origin = [...new Set(parts.filter(Boolean))].join(", ");
    if (!destination.trim()) return "https://www.google.com/maps/search/?" + new URLSearchParams({api:"1", query:origin});
    return "https://www.google.com/maps/dir/?" + new URLSearchParams({api:"1", origin, destination:destination.trim()});
  }
  return <section className="listing-search">
    <h2>Tìm tin thuê nhà</h2>
    <form onSubmit={search} aria-busy={busy}>
      <label>Khu vực muốn thuê
        <input value={area} maxLength={160} disabled={busy || reading} placeholder="Nhập tỉnh, thành phố, khu vực hoặc địa điểm"
          onChange={event => editDraft("area", event.target.value)} />
      </label>
      <label>Trần tiền thuê cả phòng (VNĐ/tháng)
        <input type="number" min="1" max="1000000000" placeholder="Chưa đặt trần" disabled={busy || reading} value={budget}
          onChange={event => editDraft("budget", event.target.value)} />
      </label>
      <button className="button primary" disabled={busy || reading || !versions || (!!jobId && !editing && !inputs)}>{busy ? "Đang tìm tin…" : "Tìm tin thật"}</button>
    </form>
    {ceiling && costScope !== "RENT_ONLY" && <p className="budget-context">
      {costScope === "TOTAL_COST" ? "Trần tổng cả phí vẫn áp dụng" : "Ngân sách chưa rõ có gồm phí"}
      {" · "}{Number(ceiling).toLocaleString("vi-VN")} ₫/tháng.
      {costScope !== "TOTAL_COST" && " Nhập trần tiền thuê sẽ thay ngân sách này cho riêng lượt tìm."}
    </p>}
    {!editing && draft.edited && <button type="button" className="text-button" disabled={busy || reading}
      onClick={() => { setEditing(true); setError(""); }}>Quay lại bản nháp</button>}
    {jobs.length > 0 && <details><summary>Lịch sử tìm tin ({jobs.length}{history.hasNextPage ? "+" : ""})</summary>
      <ol>{jobs.map(item => <li key={item.id}><button type="button" className="text-button"
        disabled={busy} aria-current={!editing && item.id === jobId ? "true" : undefined}
        onClick={() => { select(item.id); setEditing(false); setError(""); }}>
        {new Date(item.created_at * 1000).toLocaleString("vi-VN")} · {item.origin === "CHAT" ? "Trò chuyện" : "Tìm tin"} · {item.id === jobId && job ? statusText[job.status] : statusText[item.status]}
      </button></li>)}</ol>
      {history.hasNextPage && <button type="button" disabled={history.isFetchingNextPage} onClick={() => void history.fetchNextPage()}>Xem lượt cũ hơn</button>}
    </details>}
    {history.isError && <p role="alert">Chưa tải được lịch sử. <button onClick={() => void history.refetch()}>Tải lại lịch sử</button></p>}
    {detail.isError && <p role="alert">Chưa tải được lượt tìm. <button onClick={() => void detail.refetch()}>Tải lại</button></p>}
    {reading && <div><p className="work-status" role="status">{job.status === "QUEUED" ? "Đang chờ tìm tin thuê…" : "Đang đọc các nguồn tin thuê…"}</p>
      {job.status === "READING" && <PartialResearch activity={job.activity} partial={job.partial} />}
      {job.progress?.map(s => <p key={s.name}>{s.name} · {describeSource(s)}</p>)}
      <button type="button" className="text-button" disabled={busy} onClick={() => void cancel()}>Dừng tìm tin</button></div>}
    {job && !reading && !editing && <button type="button" className="text-button" disabled={busy || !versions}
      onClick={() => void submit(true)}>Tìm lại theo hồ sơ hiện tại</button>}
    {job && !editing && job.status === "CANCELLED" && <p role="status">Đã dừng lượt tìm này.</p>}
    {!editing && expired && <p role="status">Kết quả nguồn đã hết hạn.</p>}
    {error && <p className="alert" role="alert">{error}</p>}
    {unavailable && <div className="alert" role="alert">
      <p>Các nguồn tin chưa phản hồi. Bấm Tìm tin thật để thử lại.</p>
      {run && run.sources?.map(s => <p key={s.name}>{s.name} · {describeSource(s)}</p>)}
    </div>}
    {!editing && stale && !expired && (job && job.can_reassess && versions
      ? <Reassessment account={account} jobId={job.id} versions={versions} />
      : <p role="status">Hồ sơ đã thay đổi. Hãy tìm lại theo nhu cầu mới.</p>)}
    <p className="sr-only" role="status">{showResults
      ? `Tìm xong. Có ${run.leads.length} tin ưu tiên và ${run.uncertain.length} tin cần kiểm tra giá.`
      : ""}</p>
    {showResults && <div key={jobId} className="listing-search-results result-reveal">
      {run.incomplete && <p role="status">Lượt đọc kết thúc sớm. Đây là các tin đã đối chiếu được.</p>}
      <RemainingReads report={run} />
      {job && job.inputs.trial_changes && <p className="budget-context">Đang thử riêng {changesLabel(job.inputs.trial_changes, run.decision?.cost_scope, run.decision?.labels)}. Hồ sơ vẫn giữ nguyên.</p>}
      <DecisionSummary decision={run.decision} busy={busy || !versions} onTry={i => void submit(true,i)} />
      {availableSources < publishers.length && <p className="notice" role="status">
        Đã đọc được {availableSources}/{publishers.length} nguồn. Kết quả bên dưới đến từ các nguồn đã phản hồi.
      </p>}
      <p>{run.sources.map(s => s.name + " · " + describeSource(s)).join(" / ")}</p>
      {!!run.portal_pages?.length && <details><summary>Trang danh sách đã đọc ({run.portal_pages.length})</summary>
        <ul>{run.portal_pages.map(url => <li key={url}><a href={url} target="_blank" rel="noreferrer">{url.replace("https://trohanoi.com", "")}</a></li>)}</ul>
      </details>}
      <p>{run.area || "Theo phạm vi các nguồn đã đọc"} · {run.max_rent_vnd == null ? "Chưa đặt trần tiền thuê." : "Trần áp dụng " + run.max_rent_vnd.toLocaleString("vi-VN") + " ₫/tháng."}</p>
      {run.leads.length ? <>
        <h3>Tin cần xác minh</h3>
        <p>{run.min_floor_area_m2 != null && `Ưu tiên tin có bằng chứng diện tích từ ${run.min_floor_area_m2} m². `}
          {run.area ? "Trong cùng mức bằng chứng, ưu tiên tin mới rồi giá thấp." : "Danh sách trải trên các địa bàn có tin."} Phí, vị trí chính xác và tình trạng còn phòng vẫn cần xác minh.</p>
        <label>Điểm đến để xem đường (tùy chọn)
          <input value={destination} onChange={e => editDraft("destination", e.target.value)} placeholder="Địa chỉ nơi học hoặc làm việc" />
        </label>
        <ol>{run.leads.map(row => <li key={offerKey(row)}><a href={row.url} target="_blank" rel="noreferrer">{row.title}</a>
          <p><ListingPrice lead={row} /></p>
          <CostDetails lead={row} decision={run.decision} />
          <ListingGaps lead={row} minimum={run.min_floor_area_m2} conditions={run.condition_details ?? run.unverified_conditions} />
          {row.street_address && <p>Địa chỉ theo tin · {row.street_address} · <a target="_blank" rel="noreferrer"
            href={mapLink(row.street_address, row.published_ward, row.published_district || row.published_locality, row.published_region)}>{destination.trim() ? "Xem đường đi" : "Xem địa chỉ"} ↗</a></p>}
          <ListingJourney account={account} lead={row} leads={run.leads} matrix={run.decision?.matrix_enabled} target={destination} initialMode={preference("commute.mode")} />
          <p>{row.source}{row.publisher_origin && " ghi nguồn " + row.publisher_origin}
            {row.posted_on && <> · Đăng ngày <time dateTime={row.posted_on}>{row.posted_on.split("-").reverse().join("/")}</time></>}</p></li>)}</ol>
      </> : run.uncertain.length === 0 && <p>Chưa thu được tin có bằng chứng giá phù hợp từ các nguồn đã đọc.</p>}
      <UncertainListings leads={run.uncertain} minimum={run.min_floor_area_m2}
        conditions={run.condition_details ?? run.unverified_conditions} expand={run.leads.length === 0} />
      {run.checked_at && <p className="subdued">Đọc nguồn lúc {new Date(run.checked_at).toLocaleString("vi-VN")}. Bản đồ khu vực của nguồn chỉ cho vị trí gần đúng.</p>}
    </div>}
    <p><a href={facebook.toString()} target="_blank" rel="noreferrer">Tìm bài đăng trên Facebook ↗</a></p>
    <p className="subdued">Bạn có thể dán đoạn tin được phép chia sẻ và liên kết gốc vào form bên dưới.</p>
  </section>;
}
