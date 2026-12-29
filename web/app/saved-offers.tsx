"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState, type FormEvent } from "react";
import {
  ApiError, api, type Field, type ParsedManualOffer, type SavedOffer,
  type SavedOffersResponse, type Versions,
} from "./contracts";
import { DecisionWorkbench } from "./decision-workbench";
import {
  duplicateReasonLabels, formatSignedVnd, formatVnd, matchGroupLabels,
} from "./domain-labels";
import { optionLabels } from "./preference-model";

const parsedFieldLabels: Record<string, string> = {
  title: "Tiêu đề",
  address: "Địa chỉ",
  rent_vnd: "Tiền thuê",
  floor_area_m2: "Diện tích",
  room_fee_vnd: "Phí cố định phòng",
  person_fee_vnd: "Phí theo đầu người",
  property_type: "Loại nhà",
};

type ManualDraft = {
  title: string;
  address: string;
  rent_vnd: string;
  floor_area_m2: string;
  room_fee_vnd: string;
  person_fee_vnd: string;
  property_type: string;
  url: string;
  source_text: string;
  note: string;
};

const EMPTY_DRAFT: ManualDraft = {
  title: "",
  address: "",
  rent_vnd: "",
  floor_area_m2: "",
  room_fee_vnd: "0",
  person_fee_vnd: "0",
  property_type: "",
  url: "",
  source_text: "",
  note: "",
};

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
    networkMode: "always",
    retry: false,
    staleTime: 0,
  });
  const [adding, setAdding] = useState(false);
  const [manualRequestId, setManualRequestId] = useState(() => crypto.randomUUID());
  const [draft, setDraft] = useState<ManualDraft>(EMPTY_DRAFT);
  const [pasteText, setPasteText] = useState("");
  const [parsedQuotes, setParsedQuotes] = useState<Record<string, string>>({});
  const [parsedMissing, setParsedMissing] = useState<string[]>([]);
  const [problem, setProblem] = useState("");
  const [compareIds, setCompareIds] = useState<string[] | null>(null);
  const propertyTypes = fields.find(f => f.key === "property_type")?.options ?? [];

  const invalidate = async () => {
    await client.invalidateQueries({ queryKey: ["saved-offers", account, searchId] });
  };

  const parsePaste = useMutation({
    mutationFn: (payload: { text: string; url: string | null }) =>
      api<ParsedManualOffer>("/saved-offers:parse-text", {
        expectedAccount: account,
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: (parsed) => {
      setProblem("");
      setDraft(prev => ({
        ...prev,
        title: parsed.title || prev.title,
        address: parsed.address ?? prev.address,
        rent_vnd: parsed.rent_vnd != null ? String(parsed.rent_vnd) : prev.rent_vnd,
        floor_area_m2: parsed.floor_area_m2 != null ? String(parsed.floor_area_m2) : prev.floor_area_m2,
        room_fee_vnd: String(parsed.room_fee_vnd ?? 0),
        person_fee_vnd: String(parsed.person_fee_vnd ?? 0),
        property_type: parsed.property_type ?? prev.property_type,
        url: parsed.url ?? prev.url,
        source_text: parsed.source_text || prev.source_text,
      }));
      setParsedQuotes(parsed.quotes ?? {});
      setParsedMissing(parsed.missing_fields ?? []);
    },
    onError: (err) => {
      setProblem(err instanceof ApiError ? err.message : "Chưa trích xuất được từ đoạn văn bản.");
    },
  });

  const createManual = useMutation({
    mutationFn: (payload: Record<string, unknown>) => api<SavedOffer>(
      "/saved-offers?search_id=" + encodeURIComponent(searchId),
      { expectedAccount: account, method: "POST", body: JSON.stringify(payload) },
    ),
    onSuccess: async () => {
      setAdding(false);
      setDraft(EMPTY_DRAFT);
      setPasteText("");
      setParsedQuotes({});
      setParsedMissing([]);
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
  const busy = createManual.isPending || patchOffer.isPending || deleteOffer.isPending || parsePaste.isPending;

  function toggleCompare(id: string) {
    const base = effectiveCompareIds;
    setCompareIds(base.includes(id) ? base.filter(x => x !== id) : [...base, id]);
  }

  function submitManual(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const title = draft.title.trim();
    if (!title) {
      setProblem("Hãy nhập tên gợi nhớ hoặc tiêu đề phòng.");
      return;
    }
    const intNum = (raw: string) => {
      const trimmed = raw.trim();
      if (!trimmed) return null;
      const parsed = Number(trimmed);
      return Number.isFinite(parsed) ? Math.round(parsed) : null;
    };
    const floatNum = (raw: string) => {
      const trimmed = raw.trim();
      if (!trimmed) return null;
      const parsed = Number(trimmed);
      return Number.isFinite(parsed) ? parsed : null;
    };
    setProblem("");
    createManual.mutate({
      origin: "MANUAL",
      request_id: manualRequestId,
      title,
      address: draft.address.trim() || null,
      url: draft.url.trim() || null,
      rent_vnd: intNum(draft.rent_vnd),
      room_fee_vnd: intNum(draft.room_fee_vnd) ?? 0,
      person_fee_vnd: intNum(draft.person_fee_vnd) ?? 0,
      floor_area_m2: floatNum(draft.floor_area_m2),
      property_type: draft.property_type.trim() || null,
      source_text: draft.source_text.trim(),
      note: draft.note.trim(),
    });
  }

  const quoteEntries = Object.entries(parsedQuotes);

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

          <div className="quick-paste-box">
            <label>Dán nhanh bài đăng Facebook / Zalo (tự tách dữ kiện có trích dẫn)
              <textarea
                rows={3}
                maxLength={12000}
                value={pasteText}
                placeholder="Dán nguyên nội dung bài đăng Facebook/Zalo (giá, diện tích, địa chỉ, phí dịch vụ...) rồi bấm Phân tích tự động"
                onChange={e => setPasteText(e.target.value)}
              />
            </label>
            <div className="quick-paste-actions">
              <button
                type="button"
                className="button secondary"
                disabled={busy || !pasteText.trim()}
                onClick={() => parsePaste.mutate({ text: pasteText.trim(), url: draft.url.trim() || null })}
              >
                {parsePaste.isPending ? "Đang tách dữ kiện…" : "Phân tích tự động"}
              </button>
              <span className="subdued">Chỉ điền mục có trích dẫn gốc; mục thiếu sẽ để trống để bạn kiểm tra.</span>
            </div>

            {quoteEntries.length > 0 && (
              <div className="quote-chips" role="status" aria-label="Bằng chứng trích dẫn từ bài đăng">
                {quoteEntries.map(([fieldKey, quoteText]) => (
                  <span key={fieldKey} className="quote-chip">
                    <strong>{parsedFieldLabels[fieldKey] ?? fieldKey}:</strong> “{quoteText}”
                  </span>
                ))}
              </div>
            )}
            {parsedMissing.length > 0 && (
              <p className="subdued">
                Chưa thấy trong tin gốc: {parsedMissing.map(k => parsedFieldLabels[k] ?? k).join(", ")}.
              </p>
            )}
          </div>

          <label>Tên gợi nhớ / Tiêu đề*
            <input
              name="title"
              maxLength={240}
              required
              value={draft.title}
              placeholder="Ví dụ: Phòng tầng 3 ngõ 12 Xuân La"
              onChange={e => setDraft(d => ({ ...d, title: e.target.value }))}
            />
          </label>
          <label>Địa chỉ
            <input
              name="address"
              maxLength={300}
              value={draft.address}
              placeholder="Số nhà, đường, quận/huyện"
              onChange={e => setDraft(d => ({ ...d, address: e.target.value }))}
            />
          </label>
          <div className="saved-form-grid">
            <label>Tiền thuê (VNĐ/tháng)
              <input
                name="rent_vnd"
                type="number"
                min={1}
                max={1000000000}
                value={draft.rent_vnd}
                placeholder="3600000"
                onChange={e => setDraft(d => ({ ...d, rent_vnd: e.target.value }))}
              />
            </label>
            <label>Diện tích (m²)
              <input
                name="floor_area_m2"
                type="number"
                step="0.5"
                min={1}
                max={10000}
                value={draft.floor_area_m2}
                placeholder="25"
                onChange={e => setDraft(d => ({ ...d, floor_area_m2: e.target.value }))}
              />
            </label>
            <label>Phí cố định phòng (VNĐ)
              <input
                name="room_fee_vnd"
                type="number"
                min={0}
                max={200000000}
                value={draft.room_fee_vnd}
                onChange={e => setDraft(d => ({ ...d, room_fee_vnd: e.target.value }))}
              />
            </label>
            <label>Phí theo đầu người (VNĐ)
              <input
                name="person_fee_vnd"
                type="number"
                min={0}
                max={200000000}
                value={draft.person_fee_vnd}
                onChange={e => setDraft(d => ({ ...d, person_fee_vnd: e.target.value }))}
              />
            </label>
          </div>
          <label>Loại nhà
            <select
              name="property_type"
              value={draft.property_type}
              onChange={e => setDraft(d => ({ ...d, property_type: e.target.value }))}
            >
              <option value="">Chưa rõ</option>
              {propertyTypes.map(item => <option key={item} value={item}>{optionLabels[item] ?? item}</option>)}
            </select>
          </label>
          <label>Liên kết gốc (tùy chọn)
            <input
              name="url"
              type="url"
              maxLength={2083}
              value={draft.url}
              placeholder="https://..."
              onChange={e => setDraft(d => ({ ...d, url: e.target.value }))}
            />
          </label>
          <label>Nội dung tin gốc (tùy chọn)
            <textarea
              name="source_text"
              rows={3}
              maxLength={12000}
              value={draft.source_text}
              placeholder="Dán đoạn mô tả để đối chiếu về sau"
              onChange={e => setDraft(d => ({ ...d, source_text: e.target.value }))}
            />
          </label>
          <label>Ghi chú cá nhân
            <textarea
              name="note"
              rows={2}
              maxLength={2000}
              value={draft.note}
              placeholder="Ghi chú riêng của bạn"
              onChange={e => setDraft(d => ({ ...d, note: e.target.value }))}
            />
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

      {comparedOffers.length >= 2 && (
        <aside className="compare-dock" aria-label="Thanh so sánh nhanh">
          <div className="compare-dock-chips">
            {comparedOffers.map(o => (
              <span key={o.id} className="compare-dock-chip">
                {o.title}
                <button
                  type="button"
                  aria-label={`Bỏ ${o.title} khỏi so sánh`}
                  onClick={() => toggleCompare(o.id)}
                >
                  ×
                </button>
              </span>
            ))}
          </div>
          <button
            type="button"
            className="button primary"
            onClick={() => {
              document.getElementById("saved-compare-section")?.scrollIntoView({ behavior: "smooth", block: "start" });
            }}
          >
            Xem bảng so sánh ({comparedOffers.length})
          </button>
        </aside>
      )}
    </section>
  );
}
