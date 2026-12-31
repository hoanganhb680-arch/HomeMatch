"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  ApiError, api, type CatalogListingItem, type CatalogListingsResponse,
  type CatalogSyncResponse, type MapIsochrone, type SavedOffer, type Versions,
} from "./contracts";
import {
  effectiveGroupShortLabels, formatCompactVnd, formatObservedTime,
  formatSignedVnd, formatVnd, isHttpUrl,
} from "./domain-labels";
import { JourneyMap } from "./listing-journey";
import { MascotMiu } from "./mascot-miu";
import { optionLabels } from "./preference-model";

type SortMode = "match" | "price_asc" | "price_desc" | "area_desc" | "newest";

function matchTone(group: CatalogListingItem["match_group"]): "ok" | "warn" | "danger" | "muted" {
  if (group === "MATCHES_LISTING") return "ok";
  if (group === "EXCLUDED") return "danger";
  if (group === "NEEDS_VERIFICATION" || group === "SUGGESTION") return "warn";
  return "muted";
}

export type AttachedListingRef = {
  id: string;
  title: string;
  rent_vnd?: number | null;
  address?: string | null;
};

export type AiHandoffPayload = {
  prompt: string;
  attachedListing?: AttachedListingRef;
};

export function CatalogPanel({
  account, searchId, versions, onOpenSaved, onOpenAi, onEnsureSearch,
}: {
  account: string;
  searchId?: string;
  versions?: Versions;
  onOpenSaved: () => void;
  onOpenAi: (payload?: string | AiHandoffPayload) => void;
  onEnsureSearch: () => Promise<string | undefined>;
}) {
  const client = useQueryClient();
  const [q, setQ] = useState("");
  const [debouncedQ, setDebouncedQ] = useState("");
  const [region, setRegion] = useState("");
  const [district, setDistrict] = useState("");
  const [propertyType, setPropertyType] = useState("");
  const [source, setSource] = useState("");
  const [maxRent, setMaxRent] = useState("");
  const [debouncedMaxRent, setDebouncedMaxRent] = useState("");
  const [sort, setSort] = useState<SortMode>("match");
  const [activeId, setActiveId] = useState<string | null>(null);
  const [viewMode, setViewMode] = useState<"split" | "grid">("split");
  const [isochroneMinutes, setIsochroneMinutes] = useState<number | null>(null);
  const [scrolledDeep, setScrolledDeep] = useState(false);
  const hoverTimer = useRef<number | null>(null);
  const panelRef = useRef<HTMLElement>(null);
  const [mobilePane, setMobilePane] = useState<"list" | "map">("list");
  const [notice, setNotice] = useState("");
  const [problem, setProblem] = useState("");

  useEffect(() => {
    const handle = window.setTimeout(() => setDebouncedQ(q.trim()), 150);
    return () => window.clearTimeout(handle);
  }, [q]);

  useEffect(() => {
    const handle = window.setTimeout(() => setDebouncedMaxRent(maxRent.trim()), 150);
    return () => window.clearTimeout(handle);
  }, [maxRent]);

  useEffect(() => () => {
    if (hoverTimer.current != null) window.clearTimeout(hoverTimer.current);
  }, []);

  function scheduleHover(id: string) {
    if (hoverTimer.current != null) window.clearTimeout(hoverTimer.current);
    hoverTimer.current = window.setTimeout(() => setActiveId(id), 60);
  }

  const parsedMaxRent = debouncedMaxRent ? Number(debouncedMaxRent) : NaN;
  const validMaxRent = Number.isInteger(parsedMaxRent) && parsedMaxRent > 0 && parsedMaxRent <= 1_000_000_000
    ? parsedMaxRent
    : undefined;

  const queryPath = useMemo(() => {
    const params = new URLSearchParams();
    if (searchId) params.set("search_id", searchId);
    if (debouncedQ) params.set("q", debouncedQ);
    if (region) params.set("region", region);
    if (district) params.set("district", district);
    if (propertyType) params.set("property_type", propertyType);
    if (source) params.set("source", source);
    if (validMaxRent !== undefined) params.set("max_rent", String(validMaxRent));
    params.set("sort", sort);
    return "/catalog/listings?" + params.toString();
  }, [searchId, debouncedQ, region, district, propertyType, source, validMaxRent, sort]);

  const catalog = useQuery({
    queryKey: [
      "catalog-listings", account, queryPath,
      versions?.current_search ?? 0, versions?.persistent ?? 0,
    ],
    queryFn: ({ signal }) => api<CatalogListingsResponse>(queryPath, {
      expectedAccount: account, signal,
    }),
    networkMode: "always",
    retry: false,
    staleTime: 0,
  });

  const syncCatalog = useMutation({
    mutationFn: () => api<CatalogSyncResponse>("/catalog/sync", {
      expectedAccount: account, method: "POST", body: JSON.stringify({}),
    }),
    onSuccess: async (res) => {
      setProblem("");
      setNotice(`Đã cập nhật ${res.total_active} phòng công khai (mới: ${res.inserted}, làm mới: ${res.updated}).`);
      await client.invalidateQueries({ queryKey: ["catalog-listings", account] });
    },
    onError: (err) => {
      setProblem(err instanceof ApiError ? err.message : "Chưa đồng bộ được danh mục phòng.");
    },
  });

  const saveListing = useMutation({
    mutationFn: async (listingId: string) => {
      const targetSearch = searchId || await onEnsureSearch();
      if (!targetSearch) throw new Error("Chưa khởi tạo được phiên so sánh.");
      return api<SavedOffer>(
        `/catalog/listings/${encodeURIComponent(listingId)}/save?search_id=${encodeURIComponent(targetSearch)}`,
        { expectedAccount: account, method: "POST" },
      );
    },
    onSuccess: async (saved) => {
      setProblem("");
      setNotice(`Đã lưu “${saved.title}” vào Kho phòng (F03) để so sánh và phân tích F04.`);
      await client.invalidateQueries({ queryKey: ["catalog-listings", account] });
      await client.invalidateQueries({ queryKey: ["saved-offers", account] });
      await client.invalidateQueries({ queryKey: ["saved-offers-decision", account] });
    },
    onError: (err) => {
      setProblem(err instanceof ApiError ? err.message : "Chưa lưu được phòng vào kho so sánh.");
    },
  });

  const data = catalog.data;
  const items = data?.items ?? [];
  const facets = data?.facets;
  const hasFilters = Boolean(q.trim() || region || district || propertyType || source || maxRent.trim());

  const pins = useMemo(
    () => items.flatMap((item, idx) => (
      item.point && Number.isFinite(item.point.lat) && Number.isFinite(item.point.lon)
        ? [{
          url: item.id,
          rank: idx + 1,
          title: item.address || item.title,
          point: item.point,
          price: item.rent_vnd != null ? item.rent_vnd.toLocaleString("vi-VN") : undefined,
        }]
        : []
    )),
    [items],
  );

  const selectedPinItem = items.find(i => i.id === activeId) ?? items.find(i => i.point != null) ?? null;
  const isochroneOrigin = selectedPinItem?.point ?? null;

  const isochroneQuery = useQuery({
    queryKey: [
      "catalog-isochrone",
      account,
      isochroneOrigin ? `${isochroneOrigin.lat.toFixed(3)},${isochroneOrigin.lon.toFixed(3)}` : "none",
      isochroneMinutes,
    ],
    enabled: isochroneMinutes != null && isochroneOrigin != null,
    staleTime: 300_000,
    retry: false,
    queryFn: ({ signal }) => {
      const contours = isochroneMinutes && isochroneMinutes >= 15
        ? [Math.max(5, isochroneMinutes - 5), isochroneMinutes]
        : [isochroneMinutes ?? 10];
      return api<MapIsochrone>("/research/map/isochrone", {
        expectedAccount: account,
        method: "POST",
        signal,
        body: JSON.stringify({
          origin: isochroneOrigin,
          mode: "MOTORBIKE",
          contours_minutes: contours,
        }),
      });
    },
  });

  function buildListingHandoff(item: CatalogListingItem): AiHandoffPayload {
    // OWASP Agentic ASI01/ASI06: NEVER stuff untrusted external title/address text into the
    // user's chat prompt. Pass `attachedListing.id` on a separate untrusted reference channel.
    return {
      prompt: "Nhờ Miu AI phân tích rủi ro phí ẩn và câu cần hỏi chủ nhà cho căn phòng đang đính kèm.",
      attachedListing: {
        id: item.id,
        title: item.title,
        rent_vnd: item.rent_vnd,
        address: item.address,
      },
    };
  }

  const filterPrompt = useMemo(() => {
    const area = district || region || "Hà Nội";
    const budgetPart = validMaxRent != null ? `tối đa ${formatCompactVnd(validMaxRent)} trọn gói` : "dưới 4,5 triệu trọn gói cả điện nước";
    const typePart = propertyType ? (optionLabels[propertyType] ?? propertyType).toLowerCase() : "phòng trọ / studio";
    return `Tìm giúp mình ${typePart} khu vực ${area}, ngân sách ${budgetPart}, đi xe máy trong 15 phút và minh bạch giá điện nước.`;
  }, [district, region, validMaxRent, propertyType]);

  function onPanelScroll() {
    const el = panelRef.current;
    if (!el) return;
    setScrolledDeep(el.scrollTop > 180);
  }

  function focusCardFromMap(id: string) {
    setActiveId(id);
    setMobilePane("list");
    window.setTimeout(() => {
      document.getElementById("catalog-card-" + id)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }, 40);
  }

  function clearFilters() {
    setQ("");
    setRegion("");
    setDistrict("");
    setPropertyType("");
    setSource("");
    setMaxRent("");
  }

  return (
    <section
      ref={panelRef}
      className="catalog-panel"
      aria-label="Kho phòng sẵn có (F05)"
      onScroll={onPanelScroll}
    >
      {/* Compact High-Impact Miu AI Concierge Strip (Browse-First -> AI Escalation) */}
      <div className="miu-concierge-strip" role="region" aria-label="Chuyển nhanh sang trợ lý Miu AI">
        <div className="miu-strip-lead">
          <MascotMiu size={52} state="idle" />
          <div className="miu-strip-copy">
            <div className="miu-strip-heading">
              <strong>Muốn lọc thông minh thay vì tự dò từng tin?</strong>
              <span className="miu-strip-pill">Tự mang theo bộ lọc hiện tại</span>
            </div>
            <div className="miu-strip-chips">
              <button type="button" className="miu-prompt-chip" onClick={() => onOpenAi(filterPrompt)}>
                ⚡ Lọc theo nhu cầu &amp; trần thực chi
              </button>
              <button type="button" className="miu-prompt-chip" onClick={onOpenSaved}>
                📋 Dán bài Facebook/Zalo soi phí ẩn
              </button>
              <button
                type="button"
                className="miu-prompt-chip"
                onClick={() => onOpenAi("Giúp mình đối chiếu và chọn ra 3 căn an toàn nhất theo tổng thực chi và đường đi làm dưới 15 phút.")}
              >
                🛡 Xếp hạng 3 căn an toàn nhất
              </button>
            </div>
          </div>
        </div>
        <button
          type="button"
          className="button primary miu-strip-cta"
          onClick={() => onOpenAi()}
        >
          Sang Chatbot tư vấn →
        </button>
      </div>

      <header className="catalog-header">
        <div>
          <h2>Kho phòng sẵn có {data ? `(${data.total})` : ""}</h2>
          <p className="subdued">
            Tổng hợp định kỳ từ nguồn công khai đã đăng ký, tự động đối chiếu trực tiếp theo hồ sơ F01 hiện tại.
            {facets?.last_observed_at && ` · ${formatObservedTime(facets.last_observed_at)}`}
          </p>
        </div>
        <div className="catalog-header-actions">
          <div className="catalog-view-toggle" role="group" aria-label="Kiểu hiển thị kho phòng">
            <button
              type="button"
              className={"seg-pill" + (viewMode === "split" ? " active" : "")}
              aria-pressed={viewMode === "split"}
              onClick={() => setViewMode("split")}
            >
              Danh sách + Bản đồ
            </button>
            <button
              type="button"
              className={"seg-pill" + (viewMode === "grid" ? " active" : "")}
              aria-pressed={viewMode === "grid"}
              onClick={() => setViewMode("grid")}
            >
              Lưới rộng
            </button>
          </div>
          <button
            type="button"
            className="button secondary"
            disabled={syncCatalog.isPending}
            onClick={() => syncCatalog.mutate()}
          >
            {syncCatalog.isPending ? "Đang cập nhật…" : "↻ Cập nhật nguồn"}
          </button>
          <button type="button" className="button primary" onClick={onOpenSaved}>
            Kho lưu &amp; F04 →
          </button>
        </div>
      </header>

      {notice && <p className="preference-confirmation" role="status">{notice}</p>}
      {problem && <p className="alert" role="alert">{problem}</p>}

      <div className="catalog-filters" role="region" aria-label="Bộ lọc kho phòng">
        <div className="catalog-filter-row">
          <input
            type="search"
            className="catalog-search"
            aria-label="Tìm theo đường, quận hoặc tiêu đề"
            placeholder="Tìm theo đường, quận, tiêu đề..."
            value={q}
            onChange={e => setQ(e.target.value)}
          />
          <select
            aria-label="Lọc theo tỉnh thành"
            value={region}
            onChange={e => { setRegion(e.target.value); setDistrict(""); }}
          >
            <option value="">Tất cả khu vực</option>
            {(facets?.regions ?? []).map(r => <option key={r} value={r}>{r}</option>)}
          </select>
          <select
            aria-label="Lọc theo quận huyện"
            value={district}
            onChange={e => setDistrict(e.target.value)}
          >
            <option value="">Tất cả quận/huyện</option>
            {(facets?.districts ?? []).map(d => <option key={d} value={d}>{d}</option>)}
          </select>
          <select
            aria-label="Lọc theo nguồn đăng"
            value={source}
            onChange={e => setSource(e.target.value)}
          >
            <option value="">Tất cả nguồn</option>
            {(facets?.sources ?? []).map(s => <option key={s} value={s}>{s}</option>)}
          </select>
          <input
            type="number"
            min={1}
            max={1000000000}
            aria-label="Giá tối đa (VNĐ)"
            placeholder={facets?.price_max_vnd ? `Tối đa (${formatCompactVnd(facets.price_max_vnd)})` : "Giá tối đa (VNĐ)"}
            value={maxRent}
            onChange={e => setMaxRent(e.target.value)}
          />
          <select aria-label="Sắp xếp" value={sort} onChange={e => setSort(e.target.value as SortMode)}>
            <option value="match">Phù hợp hồ sơ nhất</option>
            <option value="price_asc">Giá thấp → cao</option>
            <option value="price_desc">Giá cao → thấp</option>
            <option value="area_desc">Diện tích lớn → nhỏ</option>
            <option value="newest">Mới cập nhật</option>
          </select>
        </div>

        {(facets?.property_types?.length ?? 0) > 0 && (
          <div className="catalog-chips-row">
            <button
              type="button"
              className={"quick-chip" + (!propertyType ? " active" : "")}
              onClick={() => setPropertyType("")}
            >
              Tất cả loại nhà
            </button>
            {(facets?.property_types ?? []).map(pt => (
              <button
                key={pt}
                type="button"
                className={"quick-chip" + (propertyType === pt ? " active" : "")}
                onClick={() => setPropertyType(propertyType === pt ? "" : pt)}
              >
                {optionLabels[pt] ?? pt}
              </button>
            ))}
            {hasFilters && (
              <button type="button" className="text-button" onClick={clearFilters}>
                Xóa bộ lọc
              </button>
            )}
          </div>
        )}
      </div>

      {catalog.isPending && <p className="work-status" role="status">Đang tải danh mục phòng…</p>}
      {catalog.isError && (
        <p className="alert" role="alert">
          {catalog.error instanceof ApiError ? catalog.error.message : "Chưa tải được danh mục phòng."}{" "}
          <button type="button" className="text-button" onClick={() => void catalog.refetch()}>Thử lại</button>
        </p>
      )}

      {!catalog.isPending && !catalog.isError && facets?.total_catalog === 0 && (
        <div className="catalog-empty">
          <h3>Kho phòng chưa có bản ghi nào</h3>
          <p className="subdued">
            Bấm cập nhật để quét dữ liệu từ các nguồn công khai đã đăng ký, hoặc chạy tìm kiếm phòng trong trò chuyện để tự động gom tin vào đây.
          </p>
          <button
            type="button"
            className="button primary"
            disabled={syncCatalog.isPending}
            onClick={() => syncCatalog.mutate()}
          >
            {syncCatalog.isPending ? "Đang đồng bộ…" : "Cập nhật nguồn ngay"}
          </button>
        </div>
      )}

      {!catalog.isPending && !catalog.isError && (facets?.total_catalog ?? 0) > 0 && (
        <>
          <div className="catalog-mobile-tabs" role="tablist" aria-label="Chuyển đổi danh sách và bản đồ">
            <button
              type="button"
              role="tab"
              aria-selected={mobilePane === "list"}
              className={"seg-pill" + (mobilePane === "list" ? " active" : "")}
              onClick={() => setMobilePane("list")}
            >
              Danh sách ({items.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mobilePane === "map"}
              className={"seg-pill" + (mobilePane === "map" ? " active" : "")}
              onClick={() => setMobilePane("map")}
            >
              Bản đồ ({pins.length})
            </button>
          </div>

          <div className={`catalog-split view-${viewMode} mobile-${mobilePane}`}>
            <div className="catalog-cards">
              {items.length === 0 ? (
                <p className="preference-empty">
                  Không có phòng nào khớp bộ lọc hiện tại.{" "}
                  <button type="button" className="text-button" onClick={clearFilters}>Xóa bộ lọc</button>
                </p>
              ) : (
                items.map((item, idx) => {
                  const tone = matchTone(item.match_group);
                  const selected = activeId === item.id;
                  const estFloor = item.cost?.high_month_floor
                    ?? (item.rent_vnd != null && (item.room_fee_vnd > 0 || item.person_fee_vnd > 0)
                      ? item.rent_vnd + item.room_fee_vnd + item.person_fee_vnd
                      : null);
                  return (
                    <article
                      key={item.id}
                      id={"catalog-card-" + item.id}
                      className={`catalog-card${selected ? " is-selected" : ""}`}
                      onMouseEnter={() => scheduleHover(item.id)}
                      onClick={() => setActiveId(item.id)}
                    >
                      <div className="catalog-card-head">
                        <div className="catalog-card-badges">
                          <span className="rank-pill rank-other">#{idx + 1}</span>
                          <span className="voi-meta-pill">{item.source}</span>
                          {item.property_type && (
                            <span className="voi-meta-pill">{optionLabels[item.property_type] ?? item.property_type}</span>
                          )}
                          {item.match_group && (
                            <span className={`status-pill tone-${tone}`}>
                              {effectiveGroupShortLabels[item.match_group] ?? item.match_group}
                            </span>
                          )}
                        </div>
                        <small className="subdued">{formatObservedTime(item.observed_at)}</small>
                      </div>

                      <h3 className="catalog-card-title">
                        {isHttpUrl(item.url)
                          ? <a href={item.url} target="_blank" rel="noreferrer">{item.title}<span aria-hidden="true"> ↗</span></a>
                          : item.title}
                      </h3>

                      <div className="catalog-card-price">
                        <strong>{formatVnd(item.rent_vnd)}</strong>
                        {estFloor != null && item.rent_vnd != null && estFloor > item.rent_vnd && (
                          <span className="catalog-est-total">· Thực chi ~{formatCompactVnd(estFloor)}/th</span>
                        )}
                        {item.floor_area_m2 != null && <span>· {item.floor_area_m2} m²</span>}
                        {item.cost?.headroom_vnd != null && (
                          <span className={`headroom-badge tone-${item.cost.headroom_vnd < 0 ? "danger" : "ok"}`}>
                            Dư trần {formatSignedVnd(item.cost.headroom_vnd)}
                          </span>
                        )}
                      </div>

                      {item.address && <p className="subdued catalog-card-addr">{item.address}</p>}
                      {(item.room_fee_vnd > 0 || item.person_fee_vnd > 0) && (
                        <p className="subdued catalog-card-fees">
                          Phí cố định:{" "}
                          {[
                            item.room_fee_vnd > 0 ? `${formatCompactVnd(item.room_fee_vnd)}/phòng` : "",
                            item.person_fee_vnd > 0 ? `${formatCompactVnd(item.person_fee_vnd)}/người` : "",
                          ].filter(Boolean).join(" + ")}
                        </p>
                      )}
                      {item.criteria_gaps.length > 0 && (
                        <p className="subdued catalog-card-gaps">
                          Cần kiểm tra: {item.criteria_gaps.map(g => g.label).join(", ")}
                        </p>
                      )}

                      <div className="catalog-card-actions">
                        <button
                          type="button"
                          className="button secondary catalog-ask-ai"
                          onClick={(e) => {
                            e.stopPropagation();
                            onOpenAi(buildListingHandoff(item));
                          }}
                        >
                          ✦ Hỏi Miu AI
                        </button>
                        {item.saved_offer_id ? (
                          <button
                            type="button"
                            className="button secondary"
                            onClick={(e) => { e.stopPropagation(); onOpenSaved(); }}
                          >
                            Đã lưu ✓ · Mở F04
                          </button>
                        ) : (
                          <button
                            type="button"
                            className="button primary"
                            disabled={saveListing.isPending}
                            onClick={(e) => { e.stopPropagation(); saveListing.mutate(item.id); }}
                          >
                            ＋ Lưu để so sánh
                          </button>
                        )}
                      </div>
                    </article>
                  );
                })
              )}
            </div>

            {viewMode === "split" && (
              <aside className="catalog-map-pane" aria-label="Bản đồ phân bố kho phòng">
                {pins.length > 0 ? (
                  <JourneyMap
                    overview
                    pins={pins}
                    selectedUrl={activeId ?? selectedPinItem?.id ?? ""}
                    onSelect={focusCardFromMap}
                    isochrone={isochroneMinutes != null ? (isochroneQuery.data ?? null) : null}
                    isochroneMinutes={isochroneMinutes}
                    isochroneBusy={isochroneQuery.isFetching}
                    isochroneError={isochroneQuery.isError ? "Chưa dựng được vùng Valhalla lúc này." : undefined}
                    onSelectIsochrone={isochroneOrigin ? setIsochroneMinutes : undefined}
                  />
                ) : (
                  <div className="catalog-map-empty">
                    <p className="subdued">Các phòng đang lọc chưa có tọa độ ghim bản đồ.</p>
                  </div>
                )}
                <small className="subdued">
                  Ghim hiển thị vị trí gần đúng từ nguồn đăng. Bấm 10p / 15p / 20p để xem vùng di chuyển Valhalla từ phòng đang chọn.
                </small>
              </aside>
            )}
          </div>
        </>
      )}

      {/* Floating Miu AI Companion Launcher (always prominent when user scrolls deep) */}
      <button
        type="button"
        className={"miu-floating-fab" + (scrolledDeep ? " is-emphasized" : "")}
        onClick={() => onOpenAi()}
        aria-label="Mở Trợ lý Miu AI tư vấn tìm phòng"
      >
        <MascotMiu size={34} state="idle" />
        <span className="miu-fab-copy">
          <strong>Hỏi Miu AI</strong>
          <small>Lọc phòng &amp; soi phí ẩn</small>
        </span>
      </button>
    </section>
  );
}
