"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  ApiError, api, type CatalogListingItem, type CatalogListingsResponse,
  type CatalogSyncResponse, type SavedOffer, type Versions,
} from "./contracts";
import {
  effectiveGroupShortLabels, formatCompactVnd, formatSignedVnd, formatVnd,
} from "./domain-labels";
import { JourneyMap } from "./listing-journey";
import { optionLabels } from "./preference-model";

type SortMode = "match" | "price_asc" | "price_desc" | "area_desc" | "newest";

function isHttpUrl(url: string | null | undefined): url is string {
  return Boolean(url && /^https?:\/\//i.test(url));
}

function formatObservedTime(epochSeconds: number | null | undefined): string {
  if (!epochSeconds) return "Chưa đồng bộ";
  const diffMin = Math.max(0, Math.floor((Date.now() / 1000 - epochSeconds) / 60));
  if (diffMin < 1) return "Vừa cập nhật";
  if (diffMin < 60) return `${diffMin} phút trước`;
  const diffHours = Math.floor(diffMin / 60);
  if (diffHours < 24) return `${diffHours} giờ trước`;
  return new Date(epochSeconds * 1000).toLocaleDateString("vi-VN");
}

function matchTone(group: CatalogListingItem["match_group"]): "ok" | "warn" | "danger" | "muted" {
  if (group === "MATCHES_LISTING") return "ok";
  if (group === "EXCLUDED") return "danger";
  if (group === "NEEDS_VERIFICATION" || group === "SUGGESTION") return "warn";
  return "muted";
}

export function CatalogPanel({
  account, searchId, versions, onOpenSaved,
}: {
  account: string;
  searchId?: string;
  versions?: Versions;
  onOpenSaved: () => void;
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
  const hoverTimer = useRef<number | null>(null);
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
    mutationFn: (listingId: string) => api<SavedOffer>(
      `/catalog/listings/${encodeURIComponent(listingId)}/save?search_id=${encodeURIComponent(searchId ?? "")}`,
      { expectedAccount: account, method: "POST" },
    ),
    onSuccess: async (saved) => {
      setProblem("");
      setNotice(`Đã lưu “${saved.title}” vào Kho phòng (F03) để so sánh và phân tích F04.`);
      await client.invalidateQueries({ queryKey: ["catalog-listings", account] });
      if (searchId) {
        await client.invalidateQueries({ queryKey: ["saved-offers", account, searchId] });
        await client.invalidateQueries({ queryKey: ["saved-offers-decision", account, searchId] });
      }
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
    <section className="catalog-panel" aria-label="Kho phòng sẵn có (F05)">
      <header className="catalog-header">
        <div>
          <h2>Kho phòng sẵn có {data ? `(${data.total})` : ""}</h2>
          <p className="subdued">
            Tổng hợp định kỳ từ nguồn công khai đã đăng ký, tự động đối chiếu trực tiếp theo hồ sơ F01 hiện tại.
            {facets?.last_observed_at && ` · ${formatObservedTime(facets.last_observed_at)}`}
          </p>
        </div>
        <div className="catalog-header-actions">
          <button
            type="button"
            className="button secondary"
            disabled={syncCatalog.isPending}
            onClick={() => syncCatalog.mutate()}
          >
            {syncCatalog.isPending ? "Đang cập nhật…" : "↻ Cập nhật nguồn"}
          </button>
          {searchId && (
            <button type="button" className="button primary" onClick={onOpenSaved}>
              Kho lưu & F04 →
            </button>
          )}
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

          <div className={`catalog-split mobile-${mobilePane}`}>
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
                          ? <a href={item.url} target="_blank" rel="noreferrer">{item.title} ↗</a>
                          : item.title}
                      </h3>

                      <div className="catalog-card-price">
                        <strong>{formatVnd(item.rent_vnd)}</strong>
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
                        {item.saved_offer_id ? (
                          <button
                            type="button"
                            className="button secondary"
                            onClick={(e) => { e.stopPropagation(); onOpenSaved(); }}
                          >
                            Đã lưu ✓ · Mở F04
                          </button>
                        ) : searchId ? (
                          <button
                            type="button"
                            className="button primary"
                            disabled={saveListing.isPending}
                            onClick={(e) => { e.stopPropagation(); saveListing.mutate(item.id); }}
                          >
                            ＋ Lưu để so sánh
                          </button>
                        ) : (
                          <span className="subdued">Tạo chat để lưu & so sánh F04</span>
                        )}
                      </div>
                    </article>
                  );
                })
              )}
            </div>

            <aside className="catalog-map-pane" aria-label="Bản đồ phân bố kho phòng">
              {pins.length > 0 ? (
                <JourneyMap
                  overview
                  pins={pins}
                  selectedUrl={activeId ?? selectedPinItem?.id ?? ""}
                  onSelect={focusCardFromMap}
                />
              ) : (
                <div className="catalog-map-empty">
                  <p className="subdued">Các phòng đang lọc chưa có tọa độ ghim bản đồ.</p>
                </div>
              )}
              <small className="subdued">
                Ghim hiển thị vị trí gần đúng từ nguồn đăng. Nhấn vào ghim để xem nhanh thẻ phòng tương ứng.
              </small>
            </aside>
          </div>
        </>
      )}
    </section>
  );
}
