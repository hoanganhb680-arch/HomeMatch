"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ApiError, api, offerKey, type ResearchJob, type SavedOffer, type SavedOffersResponse } from "./contracts";
import { ExploreOffers } from "./explore-offers";
import { describeSource, ListingGaps, ListingPrice, UncertainListings } from "./listing-gaps";
import { ListingJourney } from "./listing-journey";
import { RemainingReads } from "./partial-research";
import { changesLabel, CostDetails, DecisionSummary } from "./rental-decision";

type SearchReport = NonNullable<ResearchJob["report"]>;

function buildMapLink(destination: string, ...parts: (string | null | undefined)[]) {
  const origin = [...new Set(parts.filter(Boolean))].join(", ");
  if (!destination.trim()) {
    return "https://www.google.com/maps/search/?" + new URLSearchParams({ api: "1", query: origin });
  }
  return "https://www.google.com/maps/dir/?" + new URLSearchParams({
    api: "1", origin, destination: destination.trim(),
  });
}

type HanoiSearchResultsProps = {
  account: string;
  searchId: string;
  jobId?: string;
  job: ResearchJob;
  run: SearchReport;
  availableSources: number;
  publisherCount: number;
  busy: boolean;
  canTry: boolean;
  destination: string;
  commuteMode: string;
  onEditDestination: (value: string) => void;
  onTryAlternative: (index: number) => void;
};

export function HanoiSearchResults({
  account, searchId, jobId, job, run, availableSources, publisherCount, busy, canTry,
  destination, commuteMode, onEditDestination, onTryAlternative,
}: HanoiSearchResultsProps) {
  const client = useQueryClient();
  const [saveError, setSaveError] = useState("");
  const savedQuery = useQuery({
    queryKey: ["saved-offers", account, searchId],
    queryFn: ({ signal }) => api<SavedOffersResponse>(
      "/saved-offers?search_id=" + encodeURIComponent(searchId),
      { expectedAccount: account, signal },
    ),
    staleTime: 10_000,
  });
  const savedKeys = new Set(
    (savedQuery.data?.offers ?? []).filter(o => o.status === "SAVED").map(o => o.offer_key),
  );
  const saveOffer = useMutation({
    mutationFn: (key: string) => api<SavedOffer>(
      "/saved-offers?search_id=" + encodeURIComponent(searchId),
      {
        expectedAccount: account,
        method: "POST",
        body: JSON.stringify({ origin: "RESEARCH", job_id: jobId, offer_key: key }),
      },
    ),
    onSuccess: async () => {
      setSaveError("");
      await client.invalidateQueries({ queryKey: ["saved-offers", account, searchId] });
    },
    onError: (err) => {
      setSaveError(err instanceof ApiError ? err.message : "Chưa lưu được phòng này. Thử lại sau.");
    },
  });

  return <div key={jobId} className="listing-search-results result-reveal">
    {run.incomplete && <p role="status">Lượt đọc kết thúc sớm. Đây là các tin đã đối chiếu được.</p>}
    <RemainingReads report={run} />
    {job.inputs.trial_changes && (
      <p className="budget-context">
        Đang thử riêng {changesLabel(job.inputs.trial_changes, run.decision?.cost_scope, run.decision?.labels)}. Hồ sơ vẫn giữ nguyên.
      </p>
    )}
    <DecisionSummary decision={run.decision} busy={busy || !canTry} onTry={onTryAlternative} />
    {availableSources < publisherCount && <p className="notice" role="status">
      Đã đọc được {availableSources}/{publisherCount} nguồn. Kết quả bên dưới đến từ các nguồn đã phản hồi.
    </p>}
    <p>{run.sources.map(s => s.name + " · " + describeSource(s)).join(" / ")}</p>
    {!!run.portal_pages?.length && <details><summary>Trang danh sách đã đọc ({run.portal_pages.length})</summary>
      <ul>{run.portal_pages.map(url => <li key={url}><a href={url} target="_blank" rel="noreferrer">{url.replace("https://trohanoi.com", "")}</a></li>)}</ul>
    </details>}
    <p>{run.area || "Theo phạm vi các nguồn đã đọc"} · {run.max_rent_vnd == null ? "Chưa đặt trần tiền thuê." : "Trần áp dụng " + run.max_rent_vnd.toLocaleString("vi-VN") + " ₫/tháng."}</p>
    {saveError && <p className="alert" role="alert">{saveError}</p>}
    {run.leads.length ? <>
      {jobId && <ExploreOffers key={jobId} account={account} jobId={jobId} searchId={searchId} leads={run.leads} />}
      <h3>Tin cần xác minh</h3>
      <p>{run.min_floor_area_m2 != null && `Ưu tiên tin có bằng chứng diện tích từ ${run.min_floor_area_m2} m². `}
        {run.area ? "Trong cùng mức bằng chứng, ưu tiên tin mới rồi giá thấp." : "Danh sách trải trên các địa bàn có tin."} Phí, vị trí chính xác và tình trạng còn phòng vẫn cần xác minh.</p>
      <label>Điểm đến để xem đường (tùy chọn)
        <input value={destination} onChange={e => onEditDestination(e.target.value)} placeholder="Địa chỉ nơi học hoặc làm việc" />
      </label>
      <ol>{run.leads.map(row => {
        const key = offerKey(row);
        const alreadySaved = savedKeys.has(key);
        return <li key={key}><a href={row.url} target="_blank" rel="noreferrer">{row.title}</a>
          <p><ListingPrice lead={row} /></p>
          <CostDetails lead={row} decision={run.decision} />
          <ListingGaps lead={row} minimum={run.min_floor_area_m2} conditions={run.condition_details ?? run.unverified_conditions} />
          {row.street_address && <p>Địa chỉ theo tin · {row.street_address} · <a target="_blank" rel="noreferrer"
            href={buildMapLink(destination, row.street_address, row.published_ward, row.published_district || row.published_locality, row.published_region)}>{destination.trim() ? "Xem đường đi" : "Xem địa chỉ"} ↗</a></p>}
          <ListingJourney account={account} lead={row} leads={run.leads} matrix={run.decision?.matrix_enabled} target={destination} initialMode={commuteMode} />
          <p>{row.source}{row.publisher_origin && " ghi nguồn " + row.publisher_origin}
            {row.posted_on && <> · Đăng ngày <time dateTime={row.posted_on}>{row.posted_on.split("-").reverse().join("/")}</time></>}</p>
          {jobId && (
            <button
              type="button"
              className="button secondary save-offer-btn"
              disabled={alreadySaved || saveOffer.isPending}
              onClick={() => saveOffer.mutate(key)}
            >
              {alreadySaved ? "Đã lưu ✓" : "Lưu phòng"}
            </button>
          )}
        </li>;
      })}</ol>
    </> : run.uncertain.length === 0 && <p>Chưa thu được tin có bằng chứng giá phù hợp từ các nguồn đã đọc.</p>}
    <UncertainListings leads={run.uncertain} minimum={run.min_floor_area_m2}
      conditions={run.condition_details ?? run.unverified_conditions} expand={run.leads.length === 0} />
    {run.checked_at && <p className="subdued">Đọc nguồn lúc {new Date(run.checked_at).toLocaleString("vi-VN")}. Bản đồ khu vực của nguồn chỉ cho vị trí gần đúng.</p>}
  </div>;
}
