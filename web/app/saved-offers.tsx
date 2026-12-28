"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState, type FormEvent } from "react";
import {
  ApiError, api, type DuplicateWarning, type Field, type SavedOffer, type SavedOffersResponse, type Versions,
} from "./contracts";
import { DecisionWorkbench } from "./decision-workbench";
import { optionLabels } from "./preference-model";

const matchGroupLabels: Record<string, string> = {
  MATCHES_LISTING: "Đạt điều kiện bắt buộc",
  NEEDS_VERIFICATION: "Cần xác minh thêm",
  SUGGESTION: "Gợi ý tham khảo",
  EXCLUDED: "Không đạt điều kiện bắt buộc",
};

const duplicateReasonLabels: Record<DuplicateWarning["reason"], string> = {
  SAME_URL: "trùng đường dẫn",
  SAME_ADDRESS_AND_AREA: "trùng địa chỉ và diện tích gần bằng nhau",
  SOURCE_FLAGGED: "nguồn đánh dấu có thể đăng lại",
};

function formatVnd(amount: number | null | undefined) {
  return amount == null ? "Chưa rõ" : amount.toLocaleString("vi-VN") + " ₫";
}

function formatFees(offer: SavedOffer) {
  const parts: string[] = [];
  if (offer.room_fee_vnd > 0) parts.push(offer.room_fee_vnd.toLocaleString("vi-VN") + " ₫/phòng");
  if (offer.person_fee_vnd > 0) parts.push(offer.person_fee_vnd.toLocaleString("vi-VN") + " ₫/người");
  return parts.length ? parts.join(" + ") : "Chưa ghi phí cố định";
}

function SavedComparisonTable({ offers }: { offers: SavedOffer[] }) {
  const [onlyDiff, setOnlyDiff] = useState(false);

  const rows = useMemo(() => {
    const hasHardGap = offers.some(o => o.criteria_gaps.some(g => g.strength === "HARD"));
    const specs: { key: string; label: string; keepAlways?: boolean; values: string[] }[] = [
      {
        key: "match",
        label: "Mức độ phù hợp",
        keepAlways: hasHardGap,
        values: offers.map(o => o.source_expired ? "Nguồn hết hạn" : (o.match_group ? matchGroupLabels[o.match_group] ?? o.match_group : "Chưa đánh giá")),
      },
      {
        key: "rent",
        label: "Tiền thuê cơ bản",
        values: offers.map(o => formatVnd(o.rent_vnd)),
      },
      {
        key: "fees",
        label: "Phí cố định đã biết",
        values: offers.map(o => o.source_expired ? "—" : formatFees(o)),
      },
      {
        key: "floor",
        label: "Cận dưới mỗi tháng",
        values: offers.map(o => {
          if (!o.cost) return "Chưa đủ dữ kiện";
          return formatVnd(o.cost.monthly_floor) + (o.cost.complete ? " (đủ phí cố định)" : " (còn thiếu khoản chi)");
        }),
      },
      {
        key: "headroom",
        label: "Khoảng dư trước trần",
        values: offers.map(o => {
          const h = o.cost?.headroom_vnd;
          if (h == null) return "Chưa đặt trần tổng";
          return (h >= 0 ? "+" : "") + h.toLocaleString("vi-VN") + " ₫";
        }),
      },
      {
        key: "area",
        label: "Diện tích",
        values: offers.map(o => o.floor_area_m2 != null ? `${o.floor_area_m2} m²` : "Chưa rõ"),
      },
      {
        key: "address",
        label: "Địa chỉ",
        values: offers.map(o => o.address || "Chưa rõ"),
      },
      {
        key: "gaps",
        label: "Tiêu chí thiếu / trái yêu cầu",
        keepAlways: hasHardGap,
        values: offers.map(o => o.criteria_gaps.length
          ? o.criteria_gaps.map(g => `${g.label} (${g.status === "DIFFERS" ? "không khớp" : "chưa rõ"})`).join("; ")
          : "Không ghi nhận thiếu"),
      },
      {
        key: "note",
        label: "Ghi chú cá nhân",
        values: offers.map(o => o.note || "—"),
      },
    ];
    return onlyDiff
      ? specs.filter(row => row.keepAlways || new Set(row.values).size > 1)
      : specs;
  }, [offers, onlyDiff]);

  return (
    <section className="saved-compare" aria-label="Bảng so sánh phòng đã lưu">
      <div className="saved-compare-head">
        <h3>So sánh {offers.length} phòng</h3>
        <label className="saved-diff-toggle">
          <input type="checkbox" checked={onlyDiff} onChange={e => setOnlyDiff(e.target.checked)} />
          Chỉ hiện dòng khác nhau
        </label>
      </div>
      <div className="saved-compare-scroll">
        <table>
          <thead>
            <tr>
              <th>Hạng mục</th>
              {offers.map(o => <th key={o.id}>{o.title}</th>)}
            </tr>
          </thead>
          <tbody>
            {rows.map(row => (
              <tr key={row.key}>
                <th scope="row">{row.label}</th>
                {row.values.map((val, idx) => <td key={offers[idx].id}>{val}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

type SavedOfferCardProps = {
  offer: SavedOffer;
  selectedForCompare: boolean;
  onToggleCompare: (id: string) => void;
  onSaveNote: (id: string, note: string) => void;
  onChangeStatus: (id: string, status: "SAVED" | "DISMISSED") => void;
  onDelete: (id: string) => void;
  busy: boolean;
};

function isHttpUrl(url: string | null | undefined): url is string {
  return Boolean(url && /^https?:\/\//i.test(url));
}

function SavedOfferCard({
  offer, selectedForCompare, onToggleCompare, onSaveNote, onChangeStatus, onDelete, busy,
}: SavedOfferCardProps) {
  const [noteDraft, setNoteDraft] = useState(offer.note);
  const noteChanged = noteDraft !== offer.note;

  return (
    <article className={"saved-card" + (offer.status === "DISMISSED" ? " dismissed" : "")}>
      <div className="saved-card-top">
        <div className="saved-card-title">
          <small>{offer.origin === "MANUAL" ? "Tự nhập" : offer.source}</small>
          <h3>
            {isHttpUrl(offer.url) && !offer.source_expired
              ? <a href={offer.url} target="_blank" rel="noreferrer">{offer.title} ↗</a>
              : offer.title}
          </h3>
        </div>
        {offer.status === "SAVED" && (
          <label className="saved-check">
            <input type="checkbox" checked={selectedForCompare} onChange={() => onToggleCompare(offer.id)} />
            So sánh
          </label>
        )}
      </div>

      {offer.source_expired ? (
        <p className="notice" role="status">Dữ liệu nguồn đã hết hạn sau TTL. Ghi chú cá nhân của bạn vẫn được giữ.</p>
      ) : (
        <div className="saved-card-meta">
          {offer.match_group && <p><strong>{matchGroupLabels[offer.match_group] ?? offer.match_group}</strong></p>}
          <p>
            Tiền thuê: <strong>{formatVnd(offer.rent_vnd)}</strong>
            {offer.floor_area_m2 != null && ` · ${offer.floor_area_m2} m²`}
          </p>
          <p>{formatFees(offer)}</p>
          {offer.cost && (
            <p className="subdued">
              Cận dưới tháng: <strong>{formatVnd(offer.cost.monthly_floor)}</strong>
              {offer.cost.headroom_vnd != null && ` · Dư trần: ${offer.cost.headroom_vnd >= 0 ? "+" : ""}${offer.cost.headroom_vnd.toLocaleString("vi-VN")} ₫`}
              {!offer.cost.complete && " · Còn thiếu khoản chi chưa xác minh"}
            </p>
          )}
          {offer.address && <p className="subdued">{offer.address}</p>}
          {offer.criteria_gaps.length > 0 && (
            <p className="subdued">
              Cần kiểm tra: {offer.criteria_gaps.map(g => g.label).join(", ")}
            </p>
          )}
        </div>
      )}

      {offer.duplicate_warnings.length > 0 && (
        <div className="saved-dup-warning" role="status">
          Có thể trùng với {offer.duplicate_warnings.map(w => `“${w.title}” (${duplicateReasonLabels[w.reason]})`).join(", ")}. Hệ thống không tự gộp để tránh mất dữ kiện.
        </div>
      )}

      <div className="saved-note-box">
        <label>Ghi chú cá nhân
          <textarea
            rows={2}
            maxLength={2000}
            value={noteDraft}
            disabled={busy}
            placeholder="Ví dụ: Hỏi giá điện, giờ giấc, đặt lịch xem tối mai..."
            onChange={e => setNoteDraft(e.target.value)}
          />
        </label>
        <div className="saved-card-actions">
          {noteChanged && (
            <button type="button" className="button secondary" disabled={busy} onClick={() => onSaveNote(offer.id, noteDraft)}>
              Lưu ghi chú
            </button>
          )}
          <button
            type="button"
            className="text-button"
            disabled={busy}
            onClick={() => onChangeStatus(offer.id, offer.status === "SAVED" ? "DISMISSED" : "SAVED")}
          >
            {offer.status === "SAVED" ? "Loại tạm" : "Khôi phục"}
          </button>
          <button type="button" className="text-button" disabled={busy} onClick={() => onDelete(offer.id)}>
            Xóa hẳn
          </button>
        </div>
      </div>
    </article>
  );
}

export function SavedOffersPanel({
  account, searchId, fields, versions,
}: {
  account: string; searchId: string; fields: Field[]; versions?: Versions;
}) {
  const client = useQueryClient();
  const queryKey = ["saved-offers", account, searchId, versions?.current_search ?? 0, versions?.persistent ?? 0];
  const saved = useQuery({
    queryKey,
    queryFn: ({ signal }) => api<SavedOffersResponse>(
      "/saved-offers?search_id=" + encodeURIComponent(searchId),
      { expectedAccount: account, signal },
    ),
    staleTime: 0,
  });
  const [adding, setAdding] = useState(false);
  const [manualRequestId, setManualRequestId] = useState(() => crypto.randomUUID());
  const [problem, setProblem] = useState("");
  const [compareIds, setCompareIds] = useState<string[] | null>(null);
  const propertyTypes = fields.find(f => f.key === "property_type")?.options ?? [];

  const invalidate = async () => {
    await client.invalidateQueries({ queryKey: ["saved-offers", account, searchId] });
  };

  const createManual = useMutation({
    mutationFn: (payload: Record<string, unknown>) => api<SavedOffer>(
      "/saved-offers?search_id=" + encodeURIComponent(searchId),
      { expectedAccount: account, method: "POST", body: JSON.stringify(payload) },
    ),
    onSuccess: async () => {
      setAdding(false);
      setProblem("");
      setManualRequestId(crypto.randomUUID());
      await invalidate();
    },
    onError: (err) => {
      setProblem(err instanceof ApiError ? err.message : "Chưa lưu được tin. Hãy kiểm tra lại dữ liệu.");
    },
  });

  const patchOffer = useMutation({
    mutationFn: ({ id, body }: { id: string; body: Record<string, unknown> }) => api<SavedOffer>(
      "/saved-offers/" + encodeURIComponent(id),
      { expectedAccount: account, method: "PATCH", body: JSON.stringify(body) },
    ),
    onSuccess: async () => { setProblem(""); await invalidate(); },
    onError: (err) => { setProblem(err instanceof ApiError ? err.message : "Chưa cập nhật được phòng đã lưu."); },
  });

  const deleteOffer = useMutation({
    mutationFn: (id: string) => api<{ status: string }>(
      "/saved-offers/" + encodeURIComponent(id),
      { expectedAccount: account, method: "DELETE" },
    ),
    onSuccess: async () => { setProblem(""); await invalidate(); },
    onError: (err) => { setProblem(err instanceof ApiError ? err.message : "Chưa xóa được phòng đã lưu."); },
  });

  const offers = saved.data?.offers ?? [];
  const activeOffers = offers.filter(o => o.status === "SAVED");
  const dismissedOffers = offers.filter(o => o.status === "DISMISSED");
  const effectiveCompareIds = compareIds === null
    ? activeOffers.slice(0, 2).map(o => o.id)
    : compareIds.filter(id => activeOffers.some(o => o.id === id));
  const comparedOffers = activeOffers.filter(o => effectiveCompareIds.includes(o.id));
  const busy = createManual.isPending || patchOffer.isPending || deleteOffer.isPending;

  function toggleCompare(id: string) {
    const base = effectiveCompareIds;
    setCompareIds(base.includes(id) ? base.filter(x => x !== id) : [...base, id]);
  }

  function submitManual(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const str = (name: string) => String(form.get(name) ?? "").trim();
    const title = str("title");
    if (!title) {
      setProblem("Hãy nhập tên gợi nhớ hoặc tiêu đề phòng.");
      return;
    }
    const intNum = (name: string) => {
      const raw = str(name);
      if (!raw) return null;
      const parsed = Number(raw);
      return Number.isFinite(parsed) ? Math.round(parsed) : null;
    };
    const floatNum = (name: string) => {
      const raw = str(name);
      if (!raw) return null;
      const parsed = Number(raw);
      return Number.isFinite(parsed) ? parsed : null;
    };
    setProblem("");
    createManual.mutate({
      origin: "MANUAL",
      request_id: manualRequestId,
      title,
      address: str("address") || null,
      url: str("url") || null,
      rent_vnd: intNum("rent_vnd"),
      room_fee_vnd: intNum("room_fee_vnd") ?? 0,
      person_fee_vnd: intNum("person_fee_vnd") ?? 0,
      floor_area_m2: floatNum("floor_area_m2"),
      property_type: str("property_type") || null,
      source_text: str("source_text"),
      note: str("note"),
    });
  }

  return (
    <section className="preferences profile-panel saved-offers-panel">
      <div className="saved-panel-head">
        <div>
          <h2>Kho phòng đã lưu ({activeOffers.length})</h2>
          <p className="subdued">Lưu bền theo tài khoản, tự động đối chiếu theo hồ sơ hiện tại.</p>
        </div>
        <button
          type="button"
          className="button secondary"
          onClick={() => {
            setAdding(v => !v);
            setProblem("");
            setManualRequestId(crypto.randomUUID());
          }}
        >
          {adding ? "Đóng form" : "＋ Thêm tin ngoài"}
        </button>
      </div>

      {problem && <p className="alert" role="alert">{problem}</p>}

      {adding && (
        <form className="saved-manual-form" onSubmit={submitManual}>
          <h3>Thêm phòng từ nguồn ngoài</h3>
          <label>Tên gợi nhớ / Tiêu đề*
            <input name="title" maxLength={240} required placeholder="Ví dụ: Phòng tầng 3 ngõ 12 Xuân La" />
          </label>
          <label>Địa chỉ
            <input name="address" maxLength={300} placeholder="Số nhà, đường, quận/huyện" />
          </label>
          <div className="saved-form-grid">
            <label>Tiền thuê (VNĐ/tháng)
              <input name="rent_vnd" type="number" min={1} max={1000000000} placeholder="3600000" />
            </label>
            <label>Diện tích (m²)
              <input name="floor_area_m2" type="number" step="0.5" min={1} max={10000} placeholder="25" />
            </label>
            <label>Phí cố định phòng (VNĐ)
              <input name="room_fee_vnd" type="number" min={0} max={200000000} defaultValue="0" />
            </label>
            <label>Phí theo đầu người (VNĐ)
              <input name="person_fee_vnd" type="number" min={0} max={200000000} defaultValue="0" />
            </label>
          </div>
          <label>Loại nhà
            <select name="property_type" defaultValue="">
              <option value="">Chưa rõ</option>
              {propertyTypes.map(item => <option key={item} value={item}>{optionLabels[item] ?? item}</option>)}
            </select>
          </label>
          <label>Liên kết gốc (tùy chọn)
            <input name="url" type="url" maxLength={2083} placeholder="https://..." />
          </label>
          <label>Nội dung tin gốc (tùy chọn)
            <textarea name="source_text" rows={3} maxLength={12000} placeholder="Dán đoạn mô tả để đối chiếu về sau" />
          </label>
          <label>Ghi chú cá nhân
            <textarea name="note" rows={2} maxLength={2000} placeholder="Ghi chú riêng của bạn" />
          </label>
          <button type="submit" className="button primary" disabled={busy}>
            {createManual.isPending ? "Đang lưu…" : "Lưu vào kho phòng"}
          </button>
        </form>
      )}

      {saved.isPending && <p className="work-status" role="status">Đang tải kho phòng đã lưu…</p>}
      {saved.isError && (
        <p className="alert" role="alert">
          Chưa tải được danh sách phòng đã lưu.{" "}
          <button type="button" className="text-button" onClick={() => void saved.refetch()}>Thử lại</button>
        </p>
      )}

      {activeOffers.length > 0 && (
        <DecisionWorkbench
          account={account}
          searchId={searchId}
          offerCount={activeOffers.length}
          versions={versions}
        />
      )}

      {comparedOffers.length >= 2 && <SavedComparisonTable offers={comparedOffers} />}

      {!saved.isPending && !saved.isError && activeOffers.length === 0 && (
        <p className="preference-empty">
          Chưa có phòng nào được lưu trong đợt tìm này. Bạn có thể bấm “Lưu phòng” trên kết quả tìm kiếm hoặc thêm tin ngoài ở trên.
        </p>
      )}

      <div className="saved-list">
        {activeOffers.map(offer => (
          <SavedOfferCard
            key={offer.id + ":" + offer.updated_at}
            offer={offer}
            selectedForCompare={effectiveCompareIds.includes(offer.id)}
            onToggleCompare={toggleCompare}
            onSaveNote={(id, note) => { patchOffer.mutate({ id, body: { note } }); }}
            onChangeStatus={(id, status) => { patchOffer.mutate({ id, body: { status } }); }}
            onDelete={(id) => { deleteOffer.mutate(id); }}
            busy={busy}
          />
        ))}
      </div>

      {dismissedOffers.length > 0 && (
        <details className="saved-dismissed">
          <summary>Đã loại tạm ({dismissedOffers.length})</summary>
          <div className="saved-list">
            {dismissedOffers.map(offer => (
              <SavedOfferCard
                key={offer.id + ":" + offer.updated_at}
                offer={offer}
                selectedForCompare={false}
                onToggleCompare={toggleCompare}
                onSaveNote={(id, note) => { patchOffer.mutate({ id, body: { note } }); }}
                onChangeStatus={(id, status) => { patchOffer.mutate({ id, body: { status } }); }}
                onDelete={(id) => { deleteOffer.mutate(id); }}
                busy={busy}
              />
            ))}
          </div>
        </details>
      )}
    </section>
  );
}
