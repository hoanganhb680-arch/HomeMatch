"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import {
  ApiError, api, type AnswerMutationResponse, type AnswerSource, type DecisionAnalysis,
  type DecisionQuestion, type Versions,
} from "./contracts";

const groupLabels: Record<string, string> = {
  MATCHES_LISTING: "Đạt chuẩn",
  NEEDS_VERIFICATION: "Cần xác minh",
  SUGGESTION: "Gợi ý",
  EXCLUDED: "Không đạt",
  EXPIRED: "Nguồn hết hạn",
};

const impactLabels: Record<DecisionQuestion["impact"], string> = {
  EXCLUDES_AND_FLIPS_TOP2: "Có thể loại vượt trần & đảo Top 2",
  FLIPS_TOP2: "Có thể đảo Top 2",
  EXCLUDES_CANDIDATE: "Có thể loại khỏi danh sách",
  CLARIFIES_COST: "Làm rõ tổng chi phí",
};

const sourceLabels: Record<AnswerSource, string> = {
  LANDLORD_REPLY: "Chủ nhà trả lời",
  USER_CHECKED: "Tôi đã kiểm tra",
  LISTING_TEXT: "Tin đăng ghi",
};

function vnd(value: number | null | undefined) {
  return value == null ? "Chưa rõ" : value.toLocaleString("vi-VN") + " ₫";
}

function QuestionAnswerRow({
  item, busy, onRecord,
}: {
  item: DecisionQuestion;
  busy: boolean;
  onRecord: (savedId: string, body: { field: string; value: number | boolean; source: AnswerSource; quote: string }) => Promise<boolean>;
}) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const [source, setSource] = useState<AnswerSource>("LANDLORD_REPLY");
  const [amount, setAmount] = useState("");
  const [boolVal, setBoolVal] = useState("true");
  const [quote, setQuote] = useState("");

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

  return (
    <li className="voi-item">
      <div className="voi-item-head">
        <div>
          <span className="voi-impact-badge">{impactLabels[item.impact]}</span>
          <strong>{item.offer_title} · {item.label}</strong>
        </div>
        <div className="voi-item-actions">
          <button
            type="button"
            className="text-button"
            onClick={() => {
              void navigator.clipboard?.writeText(item.question);
              setCopied(true);
              window.setTimeout(() => setCopied(false), 1800);
            }}
          >
            {copied ? "Đã chép ✓" : "Chép câu hỏi"}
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
          <div className="saved-form-grid">
            <label>Nguồn thông tin
              <select value={source} onChange={e => setSource(e.target.value as AnswerSource)}>
                {(Object.keys(sourceLabels) as AnswerSource[]).map(k => (
                  <option key={k} value={k}>{sourceLabels[k]}</option>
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
                  placeholder="Ví dụ: 200000"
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
            <input maxLength={500} value={quote} placeholder="Ví dụ: Chủ nhà báo điện 3.5k/số, ước tính 250k"
              onChange={e => setQuote(e.target.value)} />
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
  const [scopeInput, setScopeInput] = useState<"" | "TOTAL_COST" | "RENT_ONLY">("");
  const [feedback, setFeedback] = useState("");
  const [problem, setProblem] = useState("");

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
      await client.invalidateQueries({ queryKey: ["saved-offers", account, searchId] });
      await client.invalidateQueries({ queryKey: ["saved-offers-decision", account, searchId] });
    },
    onError: (err) => {
      setProblem(err instanceof ApiError ? err.message : "Không thể hoàn tác phản hồi.");
    },
  });

  if (offerCount === 0) return null;
  const data = decision.data;
  const busy = recordAnswer.isPending || undoAnswer.isPending;

  return (
    <section className="decision-workbench" aria-label="Phân tích dòng tiền và gợi ý câu hỏi F04">
      <div className="saved-compare-head">
        <div>
          <h3>Phân tích chi phí & Câu hỏi đổi quyết định (F04)</h3>
          <p className="subdued">
            Mô phỏng số người ở hoặc trần ngân sách không làm thay đổi hồ sơ F01. Khoản chưa biết không được tính là 0 ₫.
          </p>
        </div>
        {hasSimulation && (
          <button
            type="button"
            className="text-button"
            onClick={() => { setOccupantsInput(""); setCapInput(""); setScopeInput(""); }}
          >
            Đặt lại theo hồ sơ
          </button>
        )}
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
      {feedback && <p className="preference-confirmation" role="status">{feedback}</p>}
      {problem && <p className="alert" role="alert">{problem}</p>}

      {data && (
        <>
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
                    <td>{groupLabels[row.effective_group] ?? row.effective_group}</td>
                    <td>
                      {vnd(row.cashflow.high_month_floor_vnd)}
                      {!row.cashflow.complete && <small> (còn thiếu phí)</small>}
                    </td>
                    <td>{vnd(row.cashflow.per_person_monthly_floor_vnd)}</td>
                    <td>
                      {row.cashflow.headroom_vnd == null
                        ? "—"
                        : (row.cashflow.headroom_vnd >= 0 ? "+" : "") + row.cashflow.headroom_vnd.toLocaleString("vi-VN") + " ₫"}
                    </td>
                    <td>{vnd(row.cashflow.move_in_cash_vnd)}</td>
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

          {data.questions.length > 0 && (
            <div className="voi-section">
              <h4>Ưu tiên câu hỏi có khả năng đổi lựa chọn</h4>
              <ol className="voi-list">
                {data.questions.map(q => (
                  <QuestionAnswerRow
                    key={`${q.saved_id}:${q.field}`}
                    item={q}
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
