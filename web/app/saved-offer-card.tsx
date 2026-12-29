"use client";

import { useMemo, useState } from "react";
import type { SavedOffer } from "./contracts";
import {
  duplicateReasonLabels, formatSignedVnd, formatVnd, isHttpUrl, matchGroupLabels,
} from "./domain-labels";

function formatFees(offer: SavedOffer) {
  const parts: string[] = [];
  if (offer.room_fee_vnd > 0) parts.push(offer.room_fee_vnd.toLocaleString("vi-VN") + " ₫/phòng");
  if (offer.person_fee_vnd > 0) parts.push(offer.person_fee_vnd.toLocaleString("vi-VN") + " ₫/người");
  return parts.length ? parts.join(" + ") : "Chưa ghi phí cố định";
}

export function SavedComparisonTable({ offers }: { offers: SavedOffer[] }) {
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
          return formatSignedVnd(h);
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
    <section id="saved-compare-section" className="saved-compare" aria-label="Bảng so sánh phòng đã lưu">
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

export type SavedOfferCardProps = {
  offer: SavedOffer;
  selectedForCompare: boolean;
  onToggleCompare: (id: string) => void;
  onSaveNote: (id: string, note: string) => void;
  onChangeStatus: (id: string, status: "SAVED" | "DISMISSED") => void;
  onDelete: (id: string) => void;
  busy: boolean;
};

export function SavedOfferCard({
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
              {offer.cost.headroom_vnd != null && ` · Dư trần: ${formatSignedVnd(offer.cost.headroom_vnd)}`}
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
