"use client";

import { useState, type FormEvent } from "react";
import { ApiError, api, type Profile, type Versions } from "./contracts";

import type { RentalLead } from "./contracts";
import { ListingGaps, UncertainListings } from "./listing-gaps";

type Run = {
  versions: Versions;
  checked_at: string;
  max_rent_vnd: number | null;
  min_floor_area_m2?: number | null;
  area: string;
  portal_pages?: string[];
  sources: { name: string; status: string; read: number | null }[];
  leads: RentalLead[];
  uncertain: RentalLead[];
  unverified_conditions?: string[];
};

export function HanoiSearch({ account, searchId, profile, onProfileChanged }: {
  account: string; searchId: string; profile?: Profile; onProfileChanged: () => Promise<unknown>;
}) {
  const versions = profile?.versions;
  function preference(key: string) {
    const item = profile?.profile.items[key];
    return item?.state === "KNOWN" ? String(item.value) : "";
  }
  const [editedBudget, setBudget] = useState<string>();
  const [editedArea, setArea] = useState<string>();
  const [editedDestination, setDestination] = useState<string>();
  const maxIsFlexible = profile?.profile.items["budget.max"]?.strength === "SOFT";
  const budget = editedBudget ?? (maxIsFlexible ? "" : preference("budget.max"));
  const area = editedArea ?? preference("location.area");
  const destination = editedDestination ?? preference("location.anchor");
  const [busy, setBusy] = useState(false);
  const [run, setRun] = useState<Run>();
  const [error, setError] = useState("");
  const stale = run && versions && (
    run.versions.current_search !== versions.current_search || run.versions.persistent !== versions.persistent
  );
  const availableSources = run?.sources.filter(source => source.status === "OK").length ?? 0;
  const showResults = run && !stale && availableSources > 0;
  const unavailable = run && !stale && availableSources === 0;
  async function search(event: FormEvent) {
    event.preventDefault();
    if (busy || !versions) return;
    setBusy(true);
    setRun(undefined);
    setError("");
    try {
      setRun(await api<Run>("/research/hanoi?search_id=" + encodeURIComponent(searchId), {
        expectedAccount: account, method: "POST",
        body: JSON.stringify({ area: area.trim(), max_rent_vnd: budget ? Number(budget) : null, expected_versions: versions }),
      }));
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
  const facebook = new URL("https://www.facebook.com/search/posts/");
  facebook.searchParams.set("q", ["phòng trọ", area.trim(), "Hà Nội"].filter(Boolean).join(" "));
  function mapLink(address: string) {
    const origin = address + ", Hà Nội";
    if (!destination.trim()) return "https://www.google.com/maps/search/?" + new URLSearchParams({api:"1", query:origin});
    return "https://www.google.com/maps/dir/?" + new URLSearchParams({api:"1", origin, destination:destination.trim() + ", Hà Nội"});
  }
  return <section className="listing-search">
    <h2>Tìm phòng trọ Hà Nội</h2>
    <form onSubmit={search} aria-busy={busy}>
      <label>Khu vực muốn thuê
        <input value={area} maxLength={160} disabled={busy} placeholder="Toàn Hà Nội · nhập phường, quận cũ, đường hoặc trường"
          onChange={event => { setArea(event.target.value); setRun(undefined); setError(""); }} />
      </label>
      <label>Trần tiền thuê cả phòng (VNĐ/tháng)
        <input type="number" min="1" max="1000000000" placeholder="Chưa đặt trần" disabled={busy} value={budget}
          onChange={event => { setBudget(event.target.value); setRun(undefined); setError(""); }} />
      </label>
      <button className="button primary" disabled={busy || !versions}>{busy ? "Đang tìm tin…" : "Tìm tin thật"}</button>
    </form>
    {busy && <p className="work-status" role="status">Đang đọc các nguồn tin thuê…</p>}
    {error && <p className="alert" role="alert">{error}</p>}
    {unavailable && <p className="alert" role="alert">Các nguồn tin chưa phản hồi. Bấm Tìm tin thật để thử lại.</p>}
    {stale && <p role="status">Hồ sơ đã thay đổi. Hãy tìm lại theo nhu cầu mới.</p>}
    <p className="sr-only" role="status">{showResults
      ? `Tìm xong. Có ${run.leads.length} tin ưu tiên và ${run.uncertain.length} tin cần kiểm tra giá.`
      : ""}</p>
    {showResults && <div className="listing-search-results result-reveal">
      {availableSources < run.sources.length && <p className="notice" role="status">
        Đã đọc được {availableSources}/{run.sources.length} nguồn. Kết quả bên dưới đến từ các nguồn đã phản hồi.
      </p>}
      <p>{run.sources.map(s => s.name + (s.status === "OK" ? " · đã xét " + s.read + " thẻ tin" : " · nguồn chưa phản hồi")).join(" / ")}</p>
      {!!run.portal_pages?.length && <details><summary>Trang danh sách đã đọc ({run.portal_pages.length})</summary>
        <ul>{run.portal_pages.map(url => <li key={url}><a href={url} target="_blank" rel="noreferrer">{url.replace("https://trohanoi.com", "")}</a></li>)}</ul>
      </details>}
      <p>{run.area || "Toàn Hà Nội"} · {run.max_rent_vnd == null ? "Chưa đặt trần tiền thuê." : "Trần áp dụng " + run.max_rent_vnd.toLocaleString("vi-VN") + " ₫/tháng."}</p>
      {run.leads.length ? <>
        <h3>Tin cần xác minh</h3>
        <p>{run.min_floor_area_m2 != null && `Ưu tiên tin có bằng chứng diện tích từ ${run.min_floor_area_m2} m². `}
          {run.area ? "Trong cùng mức bằng chứng, ưu tiên tin mới rồi giá thấp." : "Danh sách trải trên các địa bàn có tin."} Phí, vị trí chính xác và tình trạng còn phòng vẫn cần xác minh.</p>
        <label>Điểm đến để xem đường (tùy chọn)
          <input value={destination} onChange={e => setDestination(e.target.value)} placeholder="Địa chỉ nơi học hoặc làm việc" />
        </label>
        <ol>{run.leads.map(row => <li key={row.url}><a href={row.url} target="_blank" rel="noreferrer">{row.title}</a>
          <p>Giá trong mô tả · <q>{row.detail_price_quote}</q></p>
          <ListingGaps lead={row} minimum={run.min_floor_area_m2} conditions={run.unverified_conditions} />
          {row.street_address && <p>Địa chỉ theo tin · {row.street_address} · <a target="_blank" rel="noreferrer"
            href={mapLink(row.street_address)}>{destination.trim() ? "Xem đường đi" : "Xem địa chỉ"} ↗</a></p>}
          <p>{row.source}{row.publisher_origin && " ghi nguồn " + row.publisher_origin}
            {row.posted_on && <> · Đăng ngày <time dateTime={row.posted_on}>{row.posted_on.split("-").reverse().join("/")}</time></>}</p></li>)}</ol>
      </> : run.uncertain.length === 0 && <p>Chưa thu được tin có bằng chứng giá phù hợp từ các nguồn đã đọc.</p>}
      <UncertainListings leads={run.uncertain} minimum={run.min_floor_area_m2}
        conditions={run.unverified_conditions} expand={run.leads.length === 0} />
      {run.checked_at && <p className="subdued">Đọc nguồn lúc {new Date(run.checked_at).toLocaleString("vi-VN")}. Bản đồ khu vực của nguồn chỉ cho vị trí gần đúng.</p>}
    </div>}
    <p><a href={facebook.toString()} target="_blank" rel="noreferrer">Tìm bài đăng trên Facebook ↗</a></p>
    <p className="subdued">Bạn có thể dán đoạn tin được phép chia sẻ và liên kết gốc vào form bên dưới.</p>
  </section>;
}
