"use client";

import {useEffect, useState} from "react";
import {useQuery} from "@tanstack/react-query";
import {api, offerKey, type Condition, type RentalLead, type Versions} from "./contracts";
import {GapList, ListingPrice, MatchLabel} from "./listing-gaps";

type Review = {
  source_job_id: string;
  versions: Versions;
  expires_at: number;
  assessments: RentalLead[];
  conditions: Condition[];
  skipped: number;
};

export function Reassessment({account, jobId, versions}: {
  account: string; jobId: string; versions: Versions;
}) {
  const {data, isPending, isError} = useQuery({
    queryKey: ["research-review", account, jobId, versions.current_search, versions.persistent],
    queryFn: ({signal}) => api<Review>("/research/jobs/" + jobId + "/reassess", {
      expectedAccount: account, method: "POST", signal,
      body: JSON.stringify({expected_versions: versions}),
    }),
    retry: false, gcTime: 0,
  });
  const deadline = data?.expires_at;
  const [, setExpired] = useState<number>();
  useEffect(() => {
    if (!deadline) return;
    const timer = window.setTimeout(() => setExpired(deadline), Math.max(0, deadline * 1000 - Date.now()));
    return () => window.clearTimeout(timer);
  }, [deadline]);
  if (isPending) return <p role="status">Đang đối chiếu lại từng tin…</p>;
  if (isError || !data || data.source_job_id !== jobId || Date.now() >= data.expires_at * 1000
    || data.versions.current_search !== versions.current_search || data.versions.persistent !== versions.persistent) {
    return <p role="status">Cần tìm lại để cập nhật thông tin từ nguồn.</p>;
  }
  return <section aria-label="Đối chiếu lại từng tin">
    <h3>Tin cũ theo hồ sơ hiện tại</h3>
    <p className="subdued">Chỉ so lại dữ kiện đã đọc với hồ sơ đã lưu. Chưa tìm thêm hay xác nhận phòng còn trống.</p>
    {data.assessments.map(lead => <details key={offerKey(lead)}>
      <summary>{lead.title} · {lead.match_group === "EXCLUDED"
        ? "Không còn phù hợp" : <MatchLabel lead={lead} />}</summary>
      <ListingPrice lead={lead} />
      <GapList items={lead.criteria_gaps} conditions={data.conditions} />
      <a href={lead.url} target="_blank" rel="noreferrer">{lead.source}</a>
      {lead.observed_at && <> · Đọc lúc {new Date(lead.observed_at).toLocaleString("vi-VN")}</>}
    </details>)}
    {!!data.skipped && <p>Có {data.skipped} tin cần đọc lại từ nguồn.</p>}
  </section>;
}
