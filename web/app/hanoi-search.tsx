"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, api, type Profile, type ResearchJob } from "./contracts";
import { HanoiSearchResults } from "./hanoi-search-results";
import { describeSource } from "./listing-gaps";
import { PartialResearch } from "./partial-research";
import { Reassessment } from "./reassessment";
import { isResearchActive, researchJobQuery } from "./research-job";
import { isRequestId, tabStorage } from "./tab-storage";

const statusText: Record<ResearchJob["status"], string> = {
  QUEUED: "Đang chờ tìm", READING: "Đang đọc nguồn", COMPLETED: "Đã đọc nguồn",
  FAILED: "Lỗi nguồn", STALE: "Hồ sơ đã đổi", EXPIRED: "Kết quả đã hết hạn", CANCELLED: "Đã dừng",
};
type HistoryPage = { jobs: ResearchJob[]; next: string | null };
type SearchDraft = { budget?: string; area?: string; destination?: string; edited?: boolean };

function readDraft(key: string): SearchDraft {
  let stored: unknown;
  try { stored = JSON.parse(tabStorage.getItem(key) ?? "null"); }
  catch { return {}; }
  if (!stored || typeof stored !== "object" || Array.isArray(stored)) return {};
  const { area, budget, destination, edited } = stored as Record<string, unknown>;
  const amount = typeof budget === "string" ? Number(budget) : NaN;
  return {
    area: typeof area === "string" && area.length <= 160 ? area : undefined,
    budget: typeof budget === "string" && (budget === ""
      || (Number.isSafeInteger(amount) && amount > 0 && amount <= 1_000_000_000)) ? budget : undefined,
    destination: typeof destination === "string" ? destination : undefined,
    edited: edited === true,
  };
}

function readPendingRequest(key: string): { signature: string; id: string } | null {
  try {
    const pending = JSON.parse(tabStorage.getItem(key) ?? "null");
    return isRequestId(pending?.id) && typeof pending.signature === "string" ? pending : null;
  } catch {
    return null;
  }
}

export function HanoiSearch({ account, searchId, profile, onProfileChanged, initialJob, initialRegion }: {
  account: string; searchId: string; initialJob?: string; initialRegion?: string; profile?: Profile; onProfileChanged: () => Promise<unknown>;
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
    queryFn: ({ pageParam, signal }) => api<HistoryPage>("/research/jobs?" + new URLSearchParams({
      search_id: searchId, ...(pageParam ? { before: pageParam } : {}),
    }), { expectedAccount: account, signal }),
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
  const stale = !!job && (job.status === "STALE" || !!versions && (job.versions.current_search !== versions.current_search
    || job.versions.persistent !== versions.persistent));
  const expired = !!job && (job.status === "EXPIRED" || !!job.expires_at && Date.now() >= job.expires_at * 1000);
  // Bind this one-off choice to the original job, never to a newer history row.
  const choosingRegion = !!initialRegion && jobId === initialJob && !editing;
  const qualifiedArea = choosingRegion && job && !stale && !expired && job.status === "COMPLETED"
    && job.report?.area && job.report.region_options?.includes(initialRegion)
    ? [job.report.area, initialRegion].join(", ") : undefined;
  const regionBlocked = choosingRegion && !qualifiedArea;
  const tried = inputs && inputs.trial_changes;
  const displayed = inputs ? {
    area: qualifiedArea ?? (tried && typeof tried["location.area"] === "string" ? tried["location.area"] : inputs.area ?? undefined),
    budget: tried && typeof tried["budget.max"] === "number" && job && job.report?.decision?.cost_scope === "RENT_ONLY"
      ? String(tried["budget.max"]) : inputs.max_rent_vnd === null ? "" : inputs.max_rent_vnd?.toString(),
    destination: draft.destination,
  } : draft;
  const { budget: editedBudget, area: editedArea, destination: editedDestination } = displayed;

  function storeDraft(next: SearchDraft) {
    tabStorage.setItem(draftKey, JSON.stringify(next));
    setDraft(next);
  }

  function editDraft(field: "budget" | "area" | "destination", value: string) {
    if (field === "destination") {
      storeDraft({ ...draft, destination: value });
      return;
    }
    storeDraft({ ...displayed, [field]: value, edited: true });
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
  const reading = !!job && !stale && !expired && isResearchActive(job.status);
  const run = !choosingRegion && !editing && !!job && !stale && !expired && job.report;
  const [regionQuery, setRegionQuery] = useState("");
  const locality = area.trim();
  useEffect(() => {
    const timer = setTimeout(() => setRegionQuery(locality), 300);
    return () => clearTimeout(timer);
  }, [locality]);
  const parents = useQuery({
    queryKey: ["rental-regions", account, regionQuery],
    enabled: !!regionQuery && regionQuery === locality && !reading,
    queryFn: ({ signal }) => api<{ regions: string[] }>("/localities/regions", {
      expectedAccount: account, method: "POST", signal,
      body: JSON.stringify({ area: regionQuery }),
    }),
    retry: false,
    staleTime: 60_000,
  });
  const regions = regionQuery === locality ? parents.data?.regions : undefined;
  const publishers = run ? (run.sources ?? []).filter(source => source.hits === undefined) : [];
  const availableSources = publishers.filter(source => ["OK", "PARTIAL"].includes(source.status) && source.read !== null).length;
  const showResults = run && availableSources > 0;
  const unavailable = !editing && !!job && !stale && !expired && job.status === "FAILED";

  async function submit(refresh = false, trial?: number) {
    if (busy || !versions || regionBlocked) return;
    setBusy(true);
    setError("");
    const path = trial != null && jobId ? "/research/jobs/" + jobId + "/alternatives/" + trial + "/try"
      : refresh && jobId ? "/research/jobs/" + jobId + "/refresh" : "/research/jobs?search_id=" + searchId;
    const payload = {
      expected_versions: versions,
      ...(!refresh && editedArea !== undefined ? { area: area.trim() } : {}),
      ...(!refresh && editedBudget !== undefined ? { max_rent_vnd: budget ? Number(budget) : null } : {}),
    };
    const signature = JSON.stringify([path, payload]);
    const previous = readPendingRequest(pendingKey);
    const retry = previous?.signature === signature;
    const requestId = retry ? previous.id : crypto.randomUUID();
    tabStorage.setItem(pendingKey, JSON.stringify({ signature, id: requestId }));
    try {
      const reconcile = () => api<ResearchJob>(
        "/research/jobs/by-request/" + requestId + "?search_id=" + searchId,
        { expectedAccount: account },
      );
      let receipt: ResearchJob | undefined;
      if (retry) {
        try { receipt = await reconcile(); }
        catch (reason) {
          if (!(reason instanceof ApiError && reason.httpStatus === 404)) throw reason;
        }
      }
      if (!receipt) {
        try {
          receipt = await api<ResearchJob>(path, {
            expectedAccount: account, method: "POST",
            body: JSON.stringify({ ...payload, request_id: requestId }),
          });
        } catch (reason) {
          if (reason instanceof ApiError && reason.httpStatus < 500 && reason.httpStatus !== 408) throw reason;
          // The transaction may have committed even if its reply never reached this tab.
          receipt = await reconcile();
        }
      }
      if (readPendingRequest(pendingKey)?.id === requestId) tabStorage.removeItem(pendingKey);
      select(receipt.id);
      if (editing && tabStorage.getItem(draftKey) === JSON.stringify(draft)) {
        storeDraft({ ...draft, edited: false });
      }
      setEditing(false);
      cache.setQueryData(["research-job", account, receipt.id, versions.current_search, versions.persistent], receipt);
      await cache.invalidateQueries({ queryKey: historyKey });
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
      const receipt = await api<ResearchJob>("/research/jobs/" + jobId + "/cancel", { expectedAccount: account, method: "POST" });
      await cache.cancelQueries({ queryKey: detailKey, exact: true });
      cache.setQueryData(detailKey, receipt);
      await cache.invalidateQueries({ queryKey: historyKey });
    } catch {
      setError("Chưa xác nhận được lượt tìm đã dừng. Hãy thử lại.");
    } finally {
      setBusy(false);
    }
  }

  function search(event: FormEvent) { event.preventDefault(); void submit(); }
  const facebook = new URL("https://www.facebook.com/search/posts/");
  facebook.searchParams.set("q", ["cho thuê nhà", area.trim()].filter(Boolean).join(" "));

  return <section className="listing-search">
    <h2>Tìm tin thuê nhà</h2>
    {qualifiedArea && <p className="subdued">Chỉ áp dụng khu vực đã chọn cho lượt tìm này. Bấm “Tìm tin thật” để tiếp tục.</p>}
    {regionBlocked && !detail.isFetching && <p role="alert">Lượt tìm đã thay đổi. Hãy chọn lại khu vực.</p>}
    <form onSubmit={search} aria-busy={busy}>
      <label>Khu vực muốn thuê
        <input value={area} maxLength={160} disabled={busy || reading} placeholder="Nhập tỉnh, thành phố, khu vực hoặc địa điểm"
          onChange={event => editDraft("area", event.target.value)} />
      </label>
      <label>Trần tiền thuê cả phòng (VNĐ/tháng)
        <input type="number" min="1" max="1000000000" placeholder="Chưa đặt trần" disabled={busy || reading} value={budget}
          onChange={event => editDraft("budget", event.target.value)} />
      </label>
      <button className="button primary" disabled={busy || reading || regionBlocked || !versions || (!!jobId && !editing && !inputs)}>{busy ? "Đang tìm tin…" : "Tìm tin thật"}</button>
    </form>
    {!!regions?.length && !reading && <div role="group" aria-label="Chọn tỉnh hoặc thành phố">
      <p className="subdued">Có nhiều nơi cùng tên. Chọn tỉnh hoặc thành phố để đối chiếu đúng khu vực.</p>
      {regions.map(region => <button type="button" className="text-button" key={region}
        disabled={busy || locality.length + region.length + 2 > 160}
        onClick={() => editDraft("area", locality + ", " + region)}>{region}</button>)}
    </div>}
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
    {showResults && job && <HanoiSearchResults
      account={account} searchId={searchId} jobId={jobId} job={job} run={run}
      availableSources={availableSources} publisherCount={publishers.length}
      busy={busy} canTry={Boolean(versions)} destination={destination}
      commuteMode={preference("commute.mode")}
      onEditDestination={value => editDraft("destination", value)}
      onTryAlternative={index => void submit(true, index)} />}
    <p><a href={facebook.toString()} target="_blank" rel="noreferrer">Tìm bài đăng trên Facebook ↗</a></p>
    <p className="subdued">Bạn có thể dán đoạn tin được phép chia sẻ và liên kết gốc vào form bên dưới.</p>
  </section>;
}
