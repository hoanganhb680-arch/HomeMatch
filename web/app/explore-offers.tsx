import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AquaDialog } from "./aqua-dialog";
import { api, ApiError, offerKey, type RentalLead, type SavedOffer, type SavedOffersResponse } from "./contracts";
import { JourneyMap } from "./listing-journey";
import { hasFixedTotal, ListingPrice, ListingGaps, MatchLabel, monthlyPrice } from "./listing-gaps";
import { Icon } from "./interface-icon";

const questions = {
  cost: "Giá và phí",
  location: "Vị trí",
  details: "Đặc điểm",
  availability: "Còn phòng?",
  match: "Hợp nhu cầu?",
};
type Topic = keyof typeof questions;
type Answer = { job_id: string; lead: RentalLead; topics: Topic[] };
type Origin = { jobId: string; account: string };
function keyOf(row: RentalLead) {
  return JSON.stringify([row.offer_id ?? null, row.url]);
}
function validPoint({ published_point: p }: RentalLead) {
  return p &&
    Number.isFinite(p.lat) &&
    Number.isFinite(p.lon) &&
    Math.abs(p.lat) <= 90 &&
    Math.abs(p.lon) <= 180
    ? p
    : null;
}
function address(row: RentalLead) {
  return [
    row.street_address,
    row.published_ward,
    row.published_district || row.published_locality,
    row.published_region,
  ]
    .filter(Boolean)
    .join(", ");
}

function Evidence({ topic, lead }: { topic: Topic; lead: RentalLead }) {
  const total = lead.cost?.monthly_floor ?? lead.monthly_min_vnd;
  switch (topic) {
    case "cost":
      return (
        <>
          <p>
            <ListingPrice lead={lead} />
          </p>
          <p>
            {total != null && hasFixedTotal(lead)
              ? "Tổng cố định theo tin " + total.toLocaleString("vi-VN") + " ₫/tháng."
              : "Chưa đủ dữ liệu để chốt tổng chi phí. Hãy kiểm tra tiền điện, nước, dịch vụ, gửi xe và tiền cọc."}
          </p>
          {lead.fee_coverage_quote && <blockquote>{lead.fee_coverage_quote}</blockquote>}
        </>
      );
    case "location":
      return (
        <p>
          {address(lead) || "Chưa có địa chỉ."}{" "}
          {validPoint(lead) ? "Ghim chỉ vị trí gần đúng." : "Tin chưa có ghim hợp lệ."}
        </p>
      );
    case "details":
      return (
        <>
          <p>
            {lead.floor_area_m2 != null ? lead.floor_area_m2 + " m²" : "Chưa rõ diện tích"}
            {lead.room_code && " · Mã phòng " + lead.room_code}
          </p>
          {lead.offer_excerpt && <blockquote>{lead.offer_excerpt}</blockquote>}
          <p>Đặc điểm không được ghi trong tin vẫn cần xác minh.</p>
        </>
      );
    case "availability":
      return (
        <p>
          {lead.availability === "PUBLISHED_VACANT"
            ? "Nguồn đăng cho biết còn phòng tại thời điểm ghi nhận. Hãy xác nhận lại trước khi đi xem."
            : lead.availability === "WITHDRAWN"
              ? "Tin đã được gỡ."
              : lead.availability === "DISPUTED"
                ? "Các nguồn chưa thống nhất về tình trạng phòng."
                : "Chưa có xác nhận còn phòng."}
        </p>
      );
    case "match":
      return (
        <>
          {lead.match_group ? <MatchLabel lead={lead} /> : <p>Chưa có kết luận về mức độ phù hợp.</p>}
          <ListingGaps lead={lead} />
        </>
      );
  }
}

function AskOffer({
  lead, jobId, account, stale, invalidate,
}: Origin & { lead: RentalLead; stale: boolean; invalidate: () => void }) {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<Answer>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);
  async function ask(event: FormEvent) {
    event.preventDefault();
    if (stale || !question.trim() || request.current) return;
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    setError("");
    setAnswer(undefined);
    try {
      const data = await api<Answer>("/research/jobs/" + jobId + "/question", {
        method: "POST",
        expectedAccount: account,
        signal: controller.signal,
        body: JSON.stringify({ question, offer_id: lead.offer_id, url: lead.url }),
      });
      if (controller.signal.aborted) return;
      if (data.job_id !== jobId || keyOf(data.lead) !== keyOf(lead)) return invalidate();
      setAnswer(data);
    } catch (err) {
      if (controller.signal.aborted) return;
      if (err instanceof ApiError && [401, 403, 404, 409, 410].includes(err.httpStatus)) {
        invalidate();
        return;
      }
      setError(
        err instanceof ApiError && err.httpStatus === 422
          ? "Hãy bỏ thông tin liên hệ và đường dẫn khỏi câu hỏi."
          : "Chưa kết nối được AI. Bạn có thể xem các mục có sẵn trong tin.",
      );
    } finally {
      request.current = null;
      setBusy(false);
    }
  }
  return (
    <div className="offer-ask">
      <p>AI chọn phần thông tin liên quan trong tin này. Câu hỏi không sửa hồ sơ hay liên hệ chủ nhà.</p>
      <form onSubmit={ask}>
        <label>
          Hỏi về phòng đang xem
          <textarea
            autoFocus
            maxLength={500}
            value={question}
            disabled={busy || stale}
            rows={3}
            placeholder="Ví dụ, giá đã bao gồm phí dịch vụ chưa?"
            onChange={(e) => {
              setQuestion(e.target.value);
              setAnswer(undefined);
              setError("");
            }}
          />
        </label>
        <button className="button primary" disabled={busy || stale || !question.trim()}>
          {busy ? "Đang đọc câu hỏi…" : "Hỏi AI"}
        </button>
      </form>
      {stale && <p role="alert">Lượt tìm đã thay đổi. Hãy mở lại kết quả hiện tại.</p>}
      {error && <p role="alert">{error}</p>}
      <div className="offer-topics" role="group" aria-label="Tra cứu trực tiếp">
        {(Object.keys(questions) as Topic[]).map((topic) => (
          <button
            key={topic}
            type="button"
            disabled={busy || stale}
            onClick={() => {
              setError("");
              setAnswer({ job_id: jobId, lead, topics: [topic] });
            }}
          >
            {questions[topic]}
          </button>
        ))}
      </div>
      <div aria-live="polite">
        {!stale && answer &&
          (!answer.topics.length ? (
            <p>Chưa tìm được mục phù hợp. Chọn một nội dung trong tin để đối chiếu.</p>
          ) : (
            answer.topics.map((t) => (
              <section key={t}>
                <h4>{questions[t]}</h4>
                <Evidence lead={answer.lead} topic={t} />
              </section>
            ))
          ))}
      </div>
    </div>
  );
}

function OfferDetailCard({
  picked, jobId, account, asking, stale, onAsk, onInvalidate, canSave, alreadySaved, savingOffer, onSaveOffer,
}: Origin & {
  picked: RentalLead; asking: boolean; stale: boolean; onAsk: () => void; onInvalidate: () => void;
  canSave?: boolean; alreadySaved?: boolean; savingOffer?: boolean; onSaveOffer?: () => void;
}) {
  return (
    <article className="discover-detail">
      <small>
        {picked.source}
        {picked.room_code && " · " + picked.room_code}
      </small>
      <h3>{picked.title}</h3>
      <p>{address(picked)}</p>
      {asking ? (
        <AskOffer
          lead={picked}
          jobId={jobId}
          account={account}
          stale={stale}
          invalidate={onInvalidate}
        />
      ) : (
        <>
          <Evidence topic="cost" lead={picked} />
          <div className="saved-card-actions">
            <button className="button primary" onClick={onAsk}>
              <Icon name="chat" />
              Hỏi về phòng này
            </button>
            {canSave && onSaveOffer && (
              <button
                type="button"
                className="button secondary"
                disabled={alreadySaved || savingOffer}
                onClick={onSaveOffer}
              >
                {alreadySaved ? "Đã lưu ✓" : "Lưu phòng"}
              </button>
            )}
          </div>
          <Evidence topic="details" lead={picked} />
          <Evidence topic="availability" lead={picked} />
          <ListingGaps lead={picked} />
          {!!picked.possible_duplicate_urls?.length && (
            <p>Có tin có thể đăng lại. Chưa xác nhận đây là cùng phòng.</p>
          )}
        </>
      )}
      <a href={picked.url} target="_blank" rel="noreferrer">
        Xem nguồn đăng ↗
      </a>
    </article>
  );
}

export function ExploreOffers({ leads, account, jobId, searchId }: Origin & { leads: RentalLead[]; searchId?: string }) {
  const client = useQueryClient();
  const [open, show] = useState(false);
  const savedQuery = useQuery({
    queryKey: ["saved-offers", account, searchId ?? ""],
    enabled: Boolean(searchId) && open,
    queryFn: ({ signal }) => api<SavedOffersResponse>(
      "/saved-offers?search_id=" + encodeURIComponent(searchId!),
      { expectedAccount: account, signal },
    ),
    staleTime: 10_000,
  });
  const savedKeys = new Set(
    (savedQuery.data?.offers ?? []).filter(o => o.status === "SAVED").map(o => o.offer_key),
  );
  const [saveError, setSaveError] = useState("");
  const saveOffer = useMutation({
    mutationFn: (key: string) => api<SavedOffer>(
      "/saved-offers?search_id=" + encodeURIComponent(searchId!),
      {
        expectedAccount: account,
        method: "POST",
        body: JSON.stringify({ origin: "RESEARCH", job_id: jobId, offer_key: key }),
      },
    ),
    onSuccess: async () => {
      setSaveError("");
      if (searchId) await client.invalidateQueries({ queryKey: ["saved-offers", account, searchId] });
    },
    onError: (err) => {
      setSaveError(err instanceof ApiError ? err.message : "Chưa lưu được phòng này. Thử lại sau.");
    },
  });
  const [sort, order] = useState("rank");
  const [filter, narrow] = useState("all");
  const [selection, select] = useState("");
  const [asking, ask] = useState(false);
  const [invalidated, invalidate] = useState<string>();
  const origin = JSON.stringify([account, jobId]);
  const [showMap, toggleMap] = useState(true);
  const [pin, setPin] = useState("");
  const panel = useRef<HTMLDivElement>(null);
  const backButton = useRef<HTMLButtonElement>(null);
  const visible = useMemo(() => {
    const rows = leads.filter(
      (l) =>
        filter === "all" ||
        (filter === "pin"
          ? validPoint(l)
          : filter === "matched"
            ? l.match_group === "MATCHES_LISTING"
            : hasFixedTotal(l)),
    );
    if (sort === "price") rows.sort((a, b) => (monthlyPrice(a) ?? Infinity) - (monthlyPrice(b) ?? Infinity));
    if (sort === "size") rows.sort((a, b) => (b.floor_area_m2 ?? 0) - (a.floor_area_m2 ?? 0));
    return rows;
  }, [leads, filter, sort]);
  const pins = useMemo(
    () =>
      visible.flatMap((item, i) => {
        const point = validPoint(item);
        return point
          ? [
              {
                point,
                url: keyOf(item),
                rank: i + 1,
                title: item.title,
                price: monthlyPrice(item)?.toLocaleString("vi-VN"),
              },
            ]
          : [];
      }),
    [visible],
  );
  const matches = leads.filter((row) => keyOf(row) === selection);
  const picked = matches.length === 1 ? matches[0] : undefined;
  function back() {
    if (asking) ask(false);
    else if (selection) select("");
    else show(false);
  }
  useEffect(() => {
    if (!open) return;
    if (selection && !asking) backButton.current?.focus({ preventScroll: true });
    if (!selection && pin) {
      const row = Array.from(panel.current?.querySelectorAll<HTMLButtonElement>("[data-offer]") ?? []).find(
        (el) => el.dataset.offer === pin,
      );
      row?.focus({ preventScroll: true });
      if (row && panel.current) {
        const box = row.getBoundingClientRect(),
          holder = panel.current.getBoundingClientRect();
        if (box.bottom > holder.bottom || box.top < holder.top) row.scrollIntoView({ block: "nearest" });
      }
    }
  }, [selection, asking, pin, open]);
  if (!leads.length) return null;
  return (
    <>
      <button type="button" className="button secondary browse-action" onClick={() => show(true)}>
        <Icon name="map" />
        Khám phá trên bản đồ
      </button>
      {open && (
        <AquaDialog
          open
          title={asking ? "Hỏi về tin đăng" : selection ? "Chi tiết phòng" : "Khám phá phòng trọ"}
          depth={asking ? 3 : selection ? 2 : 1}
          onClose={back}
          className="discovery-dialog"
        >
          <div className="discover-tools">
            {selection && (
              <button className="text-button" type="button" ref={backButton} onClick={back}>
                {asking ? "← Về chi tiết" : "← Về kết quả"}
              </button>
            )}
            {!selection && (
              <select aria-label="Lọc tin" value={filter} onChange={(e) => narrow(e.target.value)}>
                <option value="all">Tất cả tin</option>
                <option value="matched">Đủ điều kiện bắt buộc</option>
                <option value="pin">Có ghim bản đồ</option>
                <option value="fees">Rõ tổng cố định</option>
              </select>
            )}
            <select aria-label="Sắp xếp tin" value={sort} onChange={(e) => order(e.target.value)}>
              <option value="rank">Theo đề xuất</option>
              <option value="price">Giá thấp trước</option>
              <option value="size">Rộng nhất trước</option>
            </select>
            {!selection && (
              <button className="text-button" type="button" onClick={() => toggleMap(!showMap)}>
                {showMap ? "Ẩn bản đồ" : "Hiện bản đồ"}
              </button>
            )}
          </div>
          <div className="discover-body" hidden={!!selection}>
            {showMap && (
              <div className="discover-map">
                {pins.length ? (
                  <JourneyMap overview pins={pins} selectedUrl={pin} onSelect={setPin} />
                ) : (
                  <p>Không có tọa độ để đặt ghim. Bạn vẫn có thể mở từng tin.</p>
                )}
                {!!pins.length && <small>Vị trí gần đúng theo nguồn đăng</small>}
              </div>
            )}
            <div className="discover-rows" ref={panel}>
              {!visible.length && (
                <p role="status">
                  Không có tin đáp ứng bộ lọc.{" "}
                  <button className="text-button" onClick={() => narrow("all")}>
                    Bỏ lọc
                  </button>
                </p>
              )}
              {visible.map((item, index) => (
                <button
                  type="button"
                  className="discover-item"
                  key={keyOf(item)}
                  data-offer={keyOf(item)}
                  aria-pressed={keyOf(item) === pin}
                  onClick={() => {
                    setPin(keyOf(item));
                    select(keyOf(item));
                  }}
                >
                  <span className="pin-number">{index + 1}</span>
                  <span>
                    <strong>{item.title}</strong>
                    <span>
                      <ListingPrice lead={item} />
                    </span>
                    <small>
                      {item.source}
                      {item.room_code && " · " + item.room_code}
                      {!validPoint(item) && " · Thiếu ghim"}
                      {!hasFixedTotal(item) && " · Chưa rõ tổng phí"}
                    </small>
                  </span>
                </button>
              ))}
            </div>
          </div>
          {saveError && <p className="alert" role="alert">{saveError}</p>}
          {selection &&
            (picked ? (
              <OfferDetailCard
                key={JSON.stringify([origin, selection])}
                picked={picked}
                jobId={jobId}
                account={account}
                asking={asking}
                stale={invalidated === origin}
                onAsk={() => ask(true)}
                onInvalidate={() => invalidate(origin)}
                canSave={Boolean(searchId)}
                alreadySaved={savedKeys.has(offerKey(picked))}
                savingOffer={saveOffer.isPending}
                onSaveOffer={() => saveOffer.mutate(offerKey(picked))}
              />
            ) : (
              <p role="alert">Không xác định được tin đã chọn. Hãy quay lại danh sách.</p>
            ))}
        </AquaDialog>
      )}
    </>
  );
}
