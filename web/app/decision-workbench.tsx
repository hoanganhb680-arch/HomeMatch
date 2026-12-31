"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import {
  ApiError, api, type AnswerMutationResponse, type DecisionAnalysis,
  type DecisionQuestion, type Versions,
} from "./contracts";
import { CostStackCard, QuestionAnswerRow, computeAdaptiveSliderScale } from "./decision-cards";
import {
  effectiveGroupShortLabels, formatCompactVnd, formatSignedVnd, formatVnd,
} from "./domain-labels";

const OCCUPANT_PRESETS = [1, 2, 3, 4] as const;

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
  const [vehicleInput, setVehicleInput] = useState<"" | "MOTORBIKE" | "CAR" | "NONE">("");
  const [copiedBundleId, setCopiedBundleId] = useState<string | null>(null);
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
  const hasSimulation = occupantsInput !== "" || capInput !== "" || scopeInput !== "" || vehicleInput !== "";
  const scenarioBody = {
    ...(validOccupants !== undefined ? { occupants: validOccupants } : {}),
    ...(validCap !== undefined ? { budget_cap_vnd: validCap } : {}),
    ...(scopeInput ? { cost_scope: scopeInput } : {}),
    ...(vehicleInput ? { vehicle_type: vehicleInput } : {}),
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
              onClick={() => { setOccupantsInput(""); setCapInput(""); setSliderDraftCap(null); setScopeInput(""); setVehicleInput(""); }}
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
        <label>Phương tiện gửi xe
          <select value={vehicleInput} onChange={e => setVehicleInput(e.target.value as "" | "MOTORBIKE" | "CAR" | "NONE")}>
            <option value="">Mặc định (Xe máy)</option>
            <option value="MOTORBIKE">Xe máy (~100–160k)</option>
            <option value="CAR">Ô tô (~1,4–2,0tr)</option>
            <option value="NONE">Không gửi xe (0 ₫)</option>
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
          {data.legal_alerts && data.legal_alerts.length > 0 && (
            <div className="legal-risk-banner" role="alert" aria-label="Cảnh báo pháp lý biểu giá điện EVN">
              <strong>Cảnh báo pháp lý điện sinh hoạt (QĐ 2892/QĐ-BCT &amp; Thông tư 60/2025/TT-BCT):</strong>
              <p>{data.legal_alerts[0].summary} {data.legal_alerts[0].penalty_reference}</p>
            </div>
          )}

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

          {data.bundled_questions && data.bundled_questions.length > 0 && (
            <div className="voi-section" aria-label="Gói tin nhắn Zalo tối ưu theo EVSI">
              <h4>Gói hỏi chủ nhà gộp 1 tin nhắn Zalo (Correlated Bundled EVSI)</h4>
              <ol className="voi-list">
                {data.bundled_questions.slice(0, 3).map(bundle => (
                  <li key={bundle.saved_id} className="voi-bundle-item">
                    <div className="voi-item-head">
                      <div className="voi-badges">
                        <span className="voi-meta-pill">
                          EVSI: {formatCompactVnd(bundle.evsi_vnd)}
                        </span>
                        <span className="voi-meta-pill">
                          Xác suất #1: {bundle.rank1_acceptability_pct.toFixed(1)}%
                        </span>
                        <strong>{bundle.offer_title}</strong>
                      </div>
                      <button
                        type="button"
                        className="button secondary"
                        onClick={() => {
                          void navigator.clipboard?.writeText(bundle.zalo_draft_message);
                          setCopiedBundleId(bundle.saved_id);
                          window.setTimeout(() => setCopiedBundleId(null), 1800);
                        }}
                      >
                        {copiedBundleId === bundle.saved_id ? "Đã chép gói tin ✓" : "Chép gói tin Zalo"}
                      </button>
                    </div>
                    <p className="subdued">{bundle.zalo_draft_message}</p>
                  </li>
                ))}
              </ol>
            </div>
          )}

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
