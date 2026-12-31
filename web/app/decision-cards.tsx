"use client";

import { useMemo, useState, type FormEvent } from "react";
import type { AnswerSource, DecisionQuestion, RankedOffer } from "./contracts";
import {
  answerSourceLabels, boundsSourceLabels, buildLandlordInquiryMessage,
  effectiveGroupShortLabels, formatCompactVnd, formatSignedVnd, formatVnd,
  impactLabels, missingCostItemLabels,
} from "./domain-labels";

export function computeAdaptiveSliderScale(offers: RankedOffer[], budgetCap: number | null) {
  const prices: number[] = [];
  for (const row of offers) {
    if (row.cashflow.high_month_floor_vnd != null && row.cashflow.high_month_floor_vnd > 0) {
      prices.push(row.cashflow.high_month_floor_vnd);
    }
    if (row.cashflow.combined_high_floor_vnd != null && row.cashflow.combined_high_floor_vnd > 0) {
      prices.push(row.cashflow.combined_high_floor_vnd);
    }
  }
  if (budgetCap != null && budgetCap > 0) prices.push(budgetCap);
  if (prices.length === 0) {
    return { min: 1_000_000, max: 10_000_000, step: 100_000 };
  }
  const minPrice = Math.min(...prices);
  const maxPrice = Math.max(...prices);
  const span = Math.max(maxPrice - minPrice, maxPrice * 0.4, 500_000);
  const magnitude = Math.max(4, Math.floor(Math.log10(span)) - 1);
  const step = Math.max(50_000, 10 ** magnitude);
  const min = Math.max(step, Math.floor((minPrice * 0.75) / step) * step);
  const max = Math.max(min + step * 4, Math.ceil((maxPrice * 1.25) / step) * step);
  return { min, max, step };
}

function buildQuickChips(bounds: [number, number] | null): { label: string; value: number }[] {
  if (!bounds) return [];
  const [low, high] = bounds;
  const mid = Math.round(((low + high) / 2) / 10_000) * 10_000;
  const raw: { label: string; value: number }[] = [
    { label: "Miễn phí", value: 0 },
    { label: `Thấp (${formatCompactVnd(low)})`, value: low },
    { label: `Giữa (${formatCompactVnd(mid)})`, value: mid },
    { label: `Cao (${formatCompactVnd(high)})`, value: high },
  ];
  const seen = new Set<number>();
  return raw.filter(item => {
    if (item.value < 0 || seen.has(item.value)) return false;
    seen.add(item.value);
    return true;
  });
}

function statusTone(group: string, headroom: number | null, jointExceedsCap: boolean): "ok" | "warn" | "danger" | "muted" {
  if (group === "EXCLUDED") return "danger";
  if (group === "EXPIRED") return "muted";
  if (headroom != null && headroom < 0) return "danger";
  if (jointExceedsCap || (headroom != null && headroom <= 300_000)) return "warn";
  return group === "MATCHES_LISTING" ? "ok" : "warn";
}

export function CostStackCard({
  row, isMinimaxBest, scaleMax, budgetCap, busy, onUndo,
}: {
  row: RankedOffer;
  isMinimaxBest: boolean;
  scaleMax: number;
  budgetCap: number | null;
  busy: boolean;
  onUndo: (savedId: string) => void;
}) {
  const cf = row.cashflow;
  const rent = cf.rent_vnd ?? 0;
  const fixedFees = (cf.room_fee_vnd ?? 0) + (cf.person_fee_total_vnd ?? 0);
  const verifiedExtra = (cf.utilities_vnd ?? 0) + (cf.parking_fee_vnd ?? 0);
  const floor = cf.high_month_floor_vnd ?? (rent + fixedFees + verifiedExtra);
  const worstCase = cf.combined_high_floor_vnd ?? floor;
  const uncertainSpan = Math.max(0, worstCase - floor);

  const pct = (val: number) => `${Math.max(0, Math.min(100, (val / Math.max(1, scaleMax)) * 100)).toFixed(2)}%`;
  const capPct = budgetCap != null ? Math.min(100, (budgetCap / Math.max(1, scaleMax)) * 100) : null;
  const tone = statusTone(row.effective_group, cf.headroom_vnd, Boolean(cf.joint_exceeds_cap));
  const missingLabels = cf.missing_cost_items
    .filter(k => k !== "deposit_vnd")
    .map(k => missingCostItemLabels[k] ?? k);

  return (
    <article className={`cost-stack-card tone-${tone}${row.dominated_by ? " is-dominated" : ""}`}>
      <div className="cost-stack-head">
        <div className="cost-stack-title">
          <span className={`rank-pill rank-${row.rank <= 2 ? "top" : "other"}`}>#{row.rank}</span>
          <strong>{row.title}</strong>
          <span className={`status-pill tone-${tone}`}>
            {effectiveGroupShortLabels[row.effective_group] ?? row.effective_group}
          </span>
          {isMinimaxBest && (
            <span className="status-pill tone-ok" title="Lựa chọn có rủi ro hớ chi phí tối đa thấp nhất (Minimax Regret)">
              An toàn nhất (Minimax Regret)
            </span>
          )}
          {row.dominated_by && (
            <span className="status-pill tone-muted" title="Chi phí xấu nhất của ít nhất 2 phòng xếp trên vẫn tốt hơn phòng này">
              Kém ưu thế hơn Top 2
            </span>
          )}
        </div>
        <div className="cost-stack-headroom">
          {cf.headroom_vnd != null ? (
            <span className={`headroom-badge tone-${cf.headroom_vnd < 0 ? "danger" : cf.joint_exceeds_cap ? "warn" : "ok"}`}>
              Dư trần: {formatSignedVnd(cf.headroom_vnd)}
            </span>
          ) : (
            <span className="headroom-badge tone-muted">Chưa đặt trần</span>
          )}
        </div>
      </div>

      {cf.high_month_floor_vnd != null ? (
        <div className="cost-bar-wrap" aria-label={`Biểu đồ chi phí ${row.title}`}>
          <div className="cost-bar-track">
            {rent > 0 && (
              <div className="cost-seg seg-rent" style={{ width: pct(rent) }} title={`Tiền thuê: ${formatVnd(rent)}`} />
            )}
            {fixedFees > 0 && (
              <div className="cost-seg seg-fixed" style={{ width: pct(fixedFees) }} title={`Phí cố định: ${formatVnd(fixedFees)}`} />
            )}
            {verifiedExtra > 0 && (
              <div className="cost-seg seg-verified" style={{ width: pct(verifiedExtra) }} title={`Điện nước / gửi xe đã xác nhận: ${formatVnd(verifiedExtra)}`} />
            )}
            {uncertainSpan > 0 && (
              <div
                className="cost-seg seg-uncertain"
                style={{ width: pct(uncertainSpan) }}
                title={`Khoản chưa rõ có thể tăng thêm tới +${formatVnd(uncertainSpan)}`}
              />
            )}
            {capPct != null && (
              <div
                className="cost-cap-marker"
                style={{ left: `${capPct.toFixed(2)}%` }}
                title={`Trần ngân sách: ${formatVnd(budgetCap)}`}
              />
            )}
          </div>
          <div className="cost-bar-metrics">
            <span>
              Cận dưới: <strong>{formatVnd(cf.high_month_floor_vnd)}</strong>
            </span>
            {uncertainSpan > 0 && (
              <span className={cf.joint_exceeds_cap ? "cost-risk-text" : "subdued"}>
                Kịch bản cao nhất: <strong>{formatVnd(worstCase)}</strong>
              </span>
            )}
            {cf.per_person_monthly_floor_vnd != null && (
              <span className="subdued">
                Chia đều: <strong>{formatCompactVnd(cf.per_person_monthly_floor_vnd)}</strong>/người
              </span>
            )}
            {cf.move_in_cash_vnd != null && (
              <span className="subdued">
                Nhận phòng: <strong>{formatCompactVnd(cf.move_in_cash_vnd)}</strong>
              </span>
            )}
            {row.max_regret_vnd != null && (
              <span className="subdued" title="Chênh lệch xấu nhất so với phòng rẻ nhất cộng phần vượt trần nếu có">
                Rủi ro hớ tối đa: <strong>{formatCompactVnd(row.max_regret_vnd)}</strong>
              </span>
            )}
            {row.smaa && (
              <span className="subdued" title="Tỷ lệ kịch bản SMAA đa tiêu chí (10.000 mẫu Monte Carlo) mà phòng này đạt Hạng #1">
                Xác suất Hạng #1: <strong>{row.smaa.rank1_acceptability_pct.toFixed(1)}%</strong>
              </span>
            )}
            {row.smaa && row.smaa.over_cap_prob_pct > 0 && (
              <span className="cost-risk-text" title="Xác suất tổng chi thực tế vượt trần ngân sách khi xét tương quan phụ phí">
                Rủi ro vượt trần: <strong>{row.smaa.over_cap_prob_pct.toFixed(1)}%</strong>
              </span>
            )}
          </div>
        </div>
      ) : (
        <p className="subdued">Chưa đủ dữ kiện tiền thuê để dựng thanh dòng tiền.</p>
      )}
      {row.legal_alerts && row.legal_alerts.length > 0 && (
        <div className="legal-risk-banner" role="alert">
          {row.legal_alerts.map(alert => (
            <p key={alert.code}>
              <strong>Cảnh báo pháp lý giá điện ({alert.unit_vnd.toLocaleString("vi-VN")} đ/kWh):</strong>{" "}
              {alert.summary} {alert.penalty_reference}
            </p>
          ))}
        </div>
      )}

      <div className="cost-stack-foot">
        <span className="subdued">
          {missingLabels.length > 0
            ? `Khoản chưa rõ (không tính 0 ₫): ${missingLabels.join(", ")}`
            : "Đã xác minh đầy đủ các khoản phí chính hàng tháng."}
        </span>
        {row.can_undo && (
          <button type="button" className="text-button" disabled={busy} onClick={() => onUndo(row.saved_id)}>
            Hoàn tác phản hồi gần nhất
          </button>
        )}
      </div>
    </article>
  );
}

export function QuestionAnswerRow({
  item, offerQuestions, busy, onRecord,
}: {
  item: DecisionQuestion;
  offerQuestions: DecisionQuestion[];
  busy: boolean;
  onRecord: (savedId: string, body: { field: string; value: number | boolean; source: AnswerSource; quote: string }) => Promise<boolean>;
}) {
  const [open, setOpen] = useState(false);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const [source, setSource] = useState<AnswerSource>("LANDLORD_REPLY");
  const [amount, setAmount] = useState("");
  const [boolVal, setBoolVal] = useState("true");
  const [quote, setQuote] = useState("");
  const defaultInquiry = useMemo(
    () => buildLandlordInquiryMessage(item.offer_title, offerQuestions.length ? offerQuestions : [item]) || item.question,
    [item, offerQuestions],
  );
  const [draftMessage, setDraftMessage] = useState(defaultInquiry);

  const quickChips = useMemo(() => buildQuickChips(item.probe_bounds_vnd), [item.probe_bounds_vnd]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    let value: number | boolean;
    if (item.answer_kind === "VND") {
      const trimmed = amount.trim();
      if (!trimmed) return;
      const rawNum = Number(trimmed);
      if (!Number.isFinite(rawNum) || rawNum < 0 || rawNum > 1_000_000_000) return;
      value = Math.round(rawNum);
    } else {
      value = boolVal === "true";
    }
    const ok = await onRecord(item.saved_id, { field: item.field, value, source, quote: quote.trim() });
    if (ok) {
      setOpen(false);
      setAmount("");
      setQuote("");
    }
  }

  function copyInquiry(text?: string) {
    const msg = (text ?? defaultInquiry).trim() || item.question;
    void navigator.clipboard?.writeText(msg);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  }

  return (
    <li className={`voi-item impact-${item.impact.toLowerCase()}${item.dominated ? " is-dominated" : ""}`}>
      <div className="voi-item-head">
        <div className="voi-badges">
          <span className={`voi-impact-badge impact-${item.impact.toLowerCase()}`}>
            {impactLabels[item.impact]}
          </span>
          {item.joint_risk && (
            <span className="voi-meta-pill warn">Rủi ro gộp vượt trần</span>
          )}
          {item.bounds_source && (
            <span className="voi-meta-pill">
              {boundsSourceLabels[item.bounds_source]}
            </span>
          )}
          {item.regret_reduction_vnd != null && item.regret_reduction_vnd > 0 && (
            <span className="voi-meta-pill">
              Giảm rủi ro tới {formatCompactVnd(item.regret_reduction_vnd)}
            </span>
          )}
          <strong>{item.offer_title} · {item.label}</strong>
        </div>
        <div className="voi-item-actions">
          <button type="button" className="text-button" onClick={() => copyInquiry()}>
            {copied ? "Đã chép tin nhắn ✓" : "Chép tin nhắn hỏi chủ nhà"}
          </button>
          <button
            type="button"
            className="text-button"
            aria-expanded={previewOpen}
            onClick={() => {
              if (!previewOpen) setDraftMessage(defaultInquiry);
              setPreviewOpen(v => !v);
            }}
          >
            {previewOpen ? "Ẩn duyệt HITL" : "Duyệt & sửa tin"}
          </button>
          <button type="button" className="button secondary" onClick={() => setOpen(v => !v)}>
            {open ? "Đóng" : "Ghi phản hồi"}
          </button>
        </div>
      </div>
      <p className="voi-question-text">{item.question}</p>
      <p className="subdued">{item.explanation}</p>
      {previewOpen && (
        <div className="hitl-preview-card" role="region" aria-label="Chốt duyệt tin nhắn hỏi chủ nhà (HITL)">
          <div className="hitl-preview-head">
            <span className="hitl-badge">HITL · Chốt duyệt trước khi gửi</span>
            <button type="button" className="text-button" onClick={() => setDraftMessage(defaultInquiry)}>
              Khôi phục mẫu
            </button>
          </div>
          <label>
            Nội dung tin nhắn gửi chủ nhà (có thể sửa trực tiếp)
            <textarea
              rows={3}
              maxLength={2000}
              value={draftMessage}
              onChange={e => setDraftMessage(e.target.value)}
            />
          </label>
          <div className="hitl-preview-foot">
            <p className="hitl-safety-note">
              Không chuyển khoản cọc trước khi xem phòng thực tế và xác minh chính chủ.
            </p>
            <button type="button" className="button primary" onClick={() => copyInquiry(draftMessage)}>
              {copied ? "Đã chép tin đã duyệt ✓" : "Chép tin đã duyệt"}
            </button>
          </div>
        </div>
      )}
      {open && (
        <form className="voi-answer-form" onSubmit={submit}>
          {item.answer_kind === "VND" && quickChips.length > 0 && (
            <div className="voi-quick-chips" role="group" aria-label="Gợi ý mức phí nhanh từ dữ liệu phòng">
              <span className="subdued">Điền nhanh:</span>
              {quickChips.map(chip => (
                <button
                  key={chip.value}
                  type="button"
                  className={"quick-chip" + (amount === String(chip.value) ? " active" : "")}
                  onClick={() => setAmount(String(chip.value))}
                >
                  {chip.label}
                </button>
              ))}
            </div>
          )}
          <div className="saved-form-grid">
            <label>Nguồn thông tin
              <select value={source} onChange={e => setSource(e.target.value as AnswerSource)}>
                {(Object.keys(answerSourceLabels) as AnswerSource[]).map(k => (
                  <option key={k} value={k}>{answerSourceLabels[k]}</option>
                ))}
              </select>
            </label>
            {item.answer_kind === "VND" ? (
              <label>Mức phí / tháng (VNĐ)
                <input
                  type="number"
                  min={0}
                  max={1000000000}
                  required
                  value={amount}
                  placeholder={item.probe_bounds_vnd ? String(item.probe_bounds_vnd[0]) : "200000"}
                  onChange={e => setAmount(e.target.value)}
                />
              </label>
            ) : (
              <label>Kết quả xác minh
                <select value={boolVal} onChange={e => setBoolVal(e.target.value)}>
                  <option value="true">Có / Đáp ứng</option>
                  <option value="false">Không đáp ứng</option>
                </select>
              </label>
            )}
          </div>
          <label>Trích dẫn / Ghi chú phản hồi (tùy chọn)
            <input
              maxLength={500}
              value={quote}
              placeholder="Ví dụ: Chủ nhà báo điện 3.5k/số, ước tính 250k"
              onChange={e => setQuote(e.target.value)}
            />
          </label>
          <button type="submit" className="button primary" disabled={busy}>
            Lưu phản hồi & tính lại hạng
          </button>
        </form>
      )}
    </li>
  );
}
