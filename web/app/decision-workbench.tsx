"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  ApiError, api, type AnswerMutationResponse, type AnswerSource, type DecisionAnalysis,
  type DecisionQuestion, type RankedOffer, type Versions,
} from "./contracts";
import {
  answerSourceLabels, boundsSourceLabels, buildLandlordInquiryMessage,
  effectiveGroupShortLabels, formatCompactVnd, formatSignedVnd, formatVnd,
  impactLabels, missingCostItemLabels,
} from "./domain-labels";

const OCCUPANT_PRESETS = [1, 2, 3, 4] as const;

function computeAdaptiveSliderScale(offers: RankedOffer[], budgetCap: number | null) {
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

function CostStackCard({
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
          </div>
        </div>
      ) : (
        <p className="subdued">Chưa đủ dữ kiện tiền thuê để dựng thanh dòng tiền.</p>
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

function QuestionAnswerRow({
  item, offerQuestions, busy, onRecord,
}: {
  item: DecisionQuestion;
  offerQuestions: DecisionQuestion[];
  busy: boolean;
  onRecord: (savedId: string, body: { field: string; value: number | boolean; source: AnswerSource; quote: string }) => Promise<boolean>;
}) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const [source, setSource] = useState<AnswerSource>("LANDLORD_REPLY");
  const [amount, setAmount] = useState("");
  const [boolVal, setBoolVal] = useState("true");
  const [quote, setQuote] = useState("");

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

  function copyInquiry() {
    const msg = buildLandlordInquiryMessage(item.offer_title, offerQuestions.length ? offerQuestions : [item]);
    void navigator.clipboard?.writeText(msg || item.question);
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
          <button type="button" className="text-button" onClick={copyInquiry}>
            {copied ? "Đã chép tin nhắn ✓" : "Chép tin nhắn hỏi chủ nhà"}
          </button>
          <button type="button" className="button secondary" onClick={() => setOpen(v => !v)}>
            {open ? "Đóng" : "Ghi phản hồi"}
          </button>
        </div>
      </div>
      <p className="voi-question-text">{item.question}</p>
      <p className="subdued">{item.explanation}</p>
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

export function DecisionWorkbench({
  account, searchId, offerCount, versions,
}: {
  account: string; searchId: string; offerCount: number; versions?: Versions;
}) {
  const client = useQueryClient();
  const [occupantsInput, setOccupantsInput] = useState<string>("");
  const [capInput, setCapInput] = useState<string>("");
  const [sliderDraftCap, setSliderDraftCap] = useState<string | null>(null);
  const [scopeInput, setScopeInput] = useState<"" | "TOTAL_COST" | "RENT_ONLY">("");
  const [feedback, setFeedback] = useState("");
  const [lastMutatedId, setLastMutatedId] = useState<string | null>(null);
  const [problem, setProblem] = useState("");

  useEffect(() => {
    if (sliderDraftCap === null) return;
    const timer = window.setTimeout(() => {
      setCapInput(sliderDraftCap);
      setSliderDraftCap(null);
    }, 120);
    return () => window.clearTimeout(timer);
  }, [sliderDraftCap]);

  const parsedOccupants = occupantsInput.trim() ? Number(occupantsInput.trim()) : NaN;
  const validOccupants = Number.isInteger(parsedOccupants) && parsedOccupants >= 1 && parsedOccupants <= 20
    ? parsedOccupants
    : undefined;
  const parsedCap = capInput.trim() ? Number(capInput.trim()) : NaN;
  const validCap = Number.isInteger(parsedCap) && parsedCap >= 1 && parsedCap <= 1_000_000_000
    ? parsedCap
    : undefined;
  const invalidSimInput =
    (occupantsInput.trim() !== "" && validOccupants === undefined)
    || (capInput.trim() !== "" && validCap === undefined);
  const hasSimulation = occupantsInput !== "" || capInput !== "" || scopeInput !== "";
  const scenarioBody = {
    ...(validOccupants !== undefined ? { occupants: validOccupants } : {}),
    ...(validCap !== undefined ? { budget_cap_vnd: validCap } : {}),
    ...(scopeInput ? { cost_scope: scopeInput } : {}),
  };

  const decision = useQuery({
    queryKey: [
      "saved-offers-decision", account, searchId, offerCount,
      versions?.current_search ?? 0, versions?.persistent ?? 0, scenarioBody,
    ],
    enabled: offerCount > 0,
    queryFn: ({ signal }) => api<DecisionAnalysis>(
      "/saved-offers/decision?search_id=" + encodeURIComponent(searchId),
      { expectedAccount: account, method: "POST", signal, body: JSON.stringify(scenarioBody) },
    ),
    networkMode: "always",
    retry: false,
    staleTime: 0,
  });

  const recordAnswer = useMutation({
    mutationFn: ({ savedId, body }: { savedId: string; body: Record<string, unknown> }) =>
      api<AnswerMutationResponse>(
        "/saved-offers/" + encodeURIComponent(savedId) + "/answers",
        { expectedAccount: account, method: "POST", body: JSON.stringify(body) },
      ),
    onSuccess: async (data) => {
      setProblem("");
      setFeedback(data.rank_change.explanation);
      setLastMutatedId(data.rank_change.saved_id);
      await client.invalidateQueries({ queryKey: ["saved-offers", account, searchId] });
      await client.invalidateQueries({ queryKey: ["saved-offers-decision", account, searchId] });
    },
    onError: (err) => {
      setProblem(err instanceof ApiError ? err.message : "Chưa ghi nhận được phản hồi.");
    },
  });

  const undoAnswer = useMutation({
    mutationFn: (savedId: string) =>
      api<AnswerMutationResponse>(
        "/saved-offers/" + encodeURIComponent(savedId) + "/answers:undo",
        { expectedAccount: account, method: "POST" },
      ),
    onSuccess: async (data) => {
      setProblem("");
      setFeedback(data.rank_change.explanation);
      setLastMutatedId(null);
      await client.invalidateQueries({ queryKey: ["saved-offers", account, searchId] });
      await client.invalidateQueries({ queryKey: ["saved-offers-decision", account, searchId] });
    },
    onError: (err) => {
      setProblem(err instanceof ApiError ? err.message : "Không thể hoàn tác phản hồi.");
    },
  });

  const data = decision.data;
  const activeOccupants = validOccupants ?? data?.scenario.occupants ?? 1;
  const activeCap = validCap ?? data?.scenario.budget_cap_vnd ?? null;
  const displayedCap = sliderDraftCap !== null ? Number(sliderDraftCap) : activeCap;

  const sliderScale = useMemo(
    () => computeAdaptiveSliderScale(data?.ranked_offers ?? [], activeCap),
    [data?.ranked_offers, activeCap],
  );

  const barScaleMax = useMemo(() => {
    const vals: number[] = [];
    for (const row of data?.ranked_offers ?? []) {
      if (row.cashflow.combined_high_floor_vnd != null) vals.push(row.cashflow.combined_high_floor_vnd);
      if (row.cashflow.high_month_floor_vnd != null) vals.push(row.cashflow.high_month_floor_vnd);
    }
    if (activeCap != null) vals.push(activeCap);
    return Math.max(...vals, 1) * 1.06;
  }, [data?.ranked_offers, activeCap]);

  const questionsByOffer = useMemo(() => {
    const map = new Map<string, DecisionQuestion[]>();
    for (const q of data?.questions ?? []) {
      const list = map.get(q.saved_id) ?? [];
      list.push(q);
      map.set(q.saved_id, list);
    }
    return map;
  }, [data?.questions]);

  if (offerCount === 0) return null;
  const busy = recordAnswer.isPending || undoAnswer.isPending;

  return (
    <section className="decision-workbench" aria-label="Phân tích dòng tiền và gợi ý câu hỏi F04">
      <div className="saved-compare-head">
        <div>
          <h3>Phân tích chi phí & Câu hỏi đổi quyết định (F04)</h3>
          <p className="subdued">
            Mô phỏng What-If không sửa hồ sơ F01. Khoản chưa xác minh hiển thị bằng vùng gạch chéo, không bị tính là 0 ₫.
          </p>
        </div>
        {hasSimulation && (
          <div className="voi-item-actions">
            <span className="status-pill tone-warn">Đang mô phỏng · Không sửa hồ sơ F01</span>
            <button
              type="button"
              className="text-button"
              onClick={() => { setOccupantsInput(""); setCapInput(""); setSliderDraftCap(null); setScopeInput(""); }}
            >
              Đặt lại theo hồ sơ
            </button>
          </div>
        )}
      </div>

      <div className="whatif-bar">
        <div className="whatif-pills-group">
          <span className="whatif-label">Số người ở nhanh</span>
          <div className="segmented-pills" role="group" aria-label="Chọn nhanh số người ở">
            {OCCUPANT_PRESETS.map(count => (
              <button
                key={count}
                type="button"
                className={"seg-pill" + (activeOccupants === count ? " active" : "")}
                onClick={() => setOccupantsInput(String(count))}
              >
                {count} người
              </button>
            ))}
          </div>
        </div>

        <div className="whatif-slider-group">
          <div className="whatif-slider-head">
            <span className="whatif-label">Kéo thử trần ngân sách</span>
            <strong>{displayedCap != null && Number.isFinite(displayedCap) ? formatVnd(displayedCap) : "Chưa giới hạn"}</strong>
          </div>
          <input
            type="range"
            className="whatif-range"
            aria-label="Thanh trượt mô phỏng trần ngân sách"
            min={sliderScale.min}
            max={sliderScale.max}
            step={sliderScale.step}
            value={Math.min(sliderScale.max, Math.max(sliderScale.min, displayedCap ?? sliderScale.max))}
            onChange={e => setSliderDraftCap(e.target.value)}
          />
          <div className="whatif-slider-ticks">
            <span>{formatCompactVnd(sliderScale.min)}</span>
            <span>{formatCompactVnd(Math.round((sliderScale.min + sliderScale.max) / 2))}</span>
            <span>{formatCompactVnd(sliderScale.max)}</span>
          </div>
        </div>
      </div>

      <div className="saved-form-grid">
        <label>Số người ở (mô phỏng)
          <input
            type="number"
            min={1}
            max={20}
            value={occupantsInput}
            placeholder={data ? String(data.scenario.occupants) : "1"}
            onChange={e => setOccupantsInput(e.target.value)}
          />
        </label>
        <label>Trần ngân sách (VNĐ/tháng)
          <input
            type="number"
            min={1}
            max={1000000000}
            value={capInput}
            placeholder={data?.scenario.budget_cap_vnd ? String(data.scenario.budget_cap_vnd) : "Theo hồ sơ"}
            onChange={e => setCapInput(e.target.value)}
          />
        </label>
        <label>Phạm vi tính trần
          <select value={scopeInput} onChange={e => setScopeInput(e.target.value as "" | "TOTAL_COST" | "RENT_ONLY")}>
            <option value="">Theo hồ sơ ({data?.scenario.cost_scope === "RENT_ONLY" ? "Riêng tiền thuê" : "Tổng cả phí"})</option>
            <option value="TOTAL_COST">Tổng chi phí tháng</option>
            <option value="RENT_ONLY">Riêng tiền thuê</option>
          </select>
        </label>
      </div>

      {invalidSimInput && (
        <p className="notice" role="status">Hãy nhập số nguyên dương hợp lệ (1–20 người; trần 1–1.000.000.000 ₫) để mô phỏng.</p>
      )}
      {decision.isError && (
        <p className="alert" role="alert">
          {decision.error instanceof ApiError ? decision.error.message : "Chưa tính được bảng dòng tiền."}{" "}
          <button type="button" className="text-button" onClick={() => void decision.refetch()}>Thử lại</button>
        </p>
      )}
      {feedback && (
        <div className="preference-confirmation decision-feedback-banner" role="status">
          <span>{feedback}</span>
          {lastMutatedId && (
            <button
              type="button"
              className="text-button"
              disabled={busy}
              onClick={() => undoAnswer.mutate(lastMutatedId)}
            >
              Hoàn tác ngay
            </button>
          )}
        </div>
      )}
      {problem && <p className="alert" role="alert">{problem}</p>}

      {data && (
        <>
          <div className="cost-legend" aria-label="Chú giải thanh dòng tiền">
            <span><i className="swatch seg-rent" />Tiền thuê</span>
            <span><i className="swatch seg-fixed" />Phí cố định</span>
            <span><i className="swatch seg-verified" />Phí đã xác minh</span>
            <span><i className="swatch seg-uncertain" />Khoản chưa rõ (biên rủi ro)</span>
            {activeCap != null && (
              <span><i className="swatch swatch-cap" />Trần {formatCompactVnd(activeCap)}</span>
            )}
          </div>

          <div className="cost-stack-list">
            {data.ranked_offers.map(row => (
              <CostStackCard
                key={row.saved_id}
                row={row}
                isMinimaxBest={row.saved_id === data.minimax_regret_id && data.ranked_offers.length >= 2}
                scaleMax={barScaleMax}
                budgetCap={activeCap}
                busy={busy}
                onUndo={(savedId) => undoAnswer.mutate(savedId)}
              />
            ))}
          </div>

          <details open className="decision-table-details">
            <summary>Bảng số liệu chi tiết ({data.ranked_offers.length} phòng)</summary>
            <div className="saved-compare-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Hạng</th>
                    <th>Phòng</th>
                    <th>Trạng thái</th>
                    <th>Cận dưới / tháng</th>
                    <th>Chia đều / người</th>
                    <th>Dư trần</th>
                    <th>Lúc nhận phòng (tháng đầu + cọc)</th>
                    <th>Hoàn tác</th>
                  </tr>
                </thead>
                <tbody>
                  {data.ranked_offers.map(row => (
                    <tr key={row.saved_id}>
                      <td><strong>#{row.rank}</strong></td>
                      <td>{row.title}</td>
                      <td>{effectiveGroupShortLabels[row.effective_group] ?? row.effective_group}</td>
                      <td className="num-cell">
                        {formatVnd(row.cashflow.high_month_floor_vnd)}
                        {!row.cashflow.complete && <small> (còn thiếu phí)</small>}
                      </td>
                      <td className="num-cell">{formatVnd(row.cashflow.per_person_monthly_floor_vnd)}</td>
                      <td className="num-cell">{formatSignedVnd(row.cashflow.headroom_vnd)}</td>
                      <td className="num-cell">{formatVnd(row.cashflow.move_in_cash_vnd)}</td>
                      <td>
                        {row.can_undo ? (
                          <button type="button" className="text-button" disabled={busy} onClick={() => undoAnswer.mutate(row.saved_id)}>
                            Hoàn tác
                          </button>
                        ) : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>

          {data.questions.length > 0 && (
            <div className="voi-section">
              <h4>Nhiệm vụ hỏi chủ nhà ưu tiên (H3 Value-of-Information)</h4>
              <ol className="voi-list">
                {data.questions.map(q => (
                  <QuestionAnswerRow
                    key={`${q.saved_id}:${q.field}`}
                    item={q}
                    offerQuestions={questionsByOffer.get(q.saved_id) ?? [q]}
                    busy={busy}
                    onRecord={async (savedId, body) => {
                      try {
                        await recordAnswer.mutateAsync({ savedId, body });
                        return true;
                      } catch {
                        return false;
                      }
                    }}
                  />
                ))}
              </ol>
            </div>
          )}
        </>
      )}
    </section>
  );
}
