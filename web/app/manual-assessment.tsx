"use client";

import {tabStorage} from "./tab-storage";
import { useRef, useState, type FormEvent } from "react";
import { ApiError, api, type Field, type Profile, type Versions } from "./contracts";
import { optionLabels } from "./preference-model";
import { HanoiSearch } from "./hanoi-search";

const groups = {
  MATCHES_PROVIDED_DATA: "Khớp theo thông tin đã nhập",
  NEEDS_VERIFICATION: "Cần xác minh",
  DOES_NOT_MATCH: "Không khớp nhu cầu bắt buộc",
  SUGGESTION: "Gợi ý theo dữ liệu đã nhập",
  LISTING_UNAVAILABLE: "Tin đã hết hạn hoặc đã cho thuê",
};

const verdicts = { PASS: "Khớp", FAIL: "Không khớp", UNKNOWN: "Chưa đủ căn cứ" };
const availabilityLabels = { EXPIRED: "Tin đã hết hạn", NO_LONGER_AVAILABLE: "Đã cho thuê hoặc không còn phòng" };

const reasons: Record<string, string> = {
  WITHIN_BUDGET: "Mức giá nằm trong ngân sách tối đa.",
  ABOVE_BUDGET: "Mức giá thấp nhất vượt ngân sách.",
  COST_SCOPE_MATCHES: "Hai bên đang tính cùng khoản chi phí.",
  PRICE_UPPER_BOUND_UNKNOWN: "Tin chỉ nêu giá từ, chưa biết mức giá cao nhất.",
  PRICE_RANGE_CROSSES_LIMIT: "Khoảng giá có mức nằm trên ngân sách.",
  PRICE_MISSING: "Chưa có thông tin giá để đối chiếu.",
  PRICE_EVIDENCE_UNVERIFIED: "Mức giá đã nhập chưa được chứng minh bằng số tiền trong tin.",
  COST_SCOPE_REQUIRED: "Hãy chọn tiền thuê hay tổng chi phí trong hồ sơ.",
  PRICE_NOT_COMPARABLE: "Kỳ tính, đối tượng tính hoặc khoản chi phí chưa tương đương.",
  PROPERTY_TYPE_MISSING: "Chưa có thông tin loại nhà.",
  PROPERTY_TYPE_MATCHES: "Loại nhà nằm trong lựa chọn của bạn.",
  PROPERTY_TYPE_DIFFERS: "Loại nhà khác lựa chọn của bạn.",
  UNSUPPORTED_CRITERION: "Tiêu chí này cần được kiểm tra riêng.",
};

type Assessment = {
  group: keyof typeof groups;
  availability: { status: keyof typeof availabilityLabels; quote: string } | null;
  versions: Versions;
  unresolved_note_count: number;
  criteria: { field: string; strength: "HARD" | "SOFT" | null; verdict: keyof typeof verdicts;
    reason: string; quote: string | null }[];
};

function readAssessmentDraft(key: string): Record<string, string> {
  const raw = tabStorage.getItem(key);
  if (raw === null) return {};
  try {
    const parsed: unknown = JSON.parse(raw);
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      return Object.fromEntries(
        Object.entries(parsed as Record<string, unknown>).filter(
          (entry): entry is [string, string] => typeof entry[1] === "string",
        ),
      );
    }
  } catch { /* Discard malformed draft. */ }
  tabStorage.removeItem(key);
  return {};
}

export function ManualAssessmentPanel({ account, searchId, profile, fields, onProfileChanged, initialJob, initialRegion }: {
  account: string; searchId: string; initialJob?: string; initialRegion?: string; profile?: Profile; fields: Field[]; onProfileChanged: () => Promise<unknown>;
}) {
  const versions = profile?.versions;
  const draftKey = "homematch-assessment:" + account + "/" + searchId;
  const [initialDraft] = useState<Record<string, string>>(() => readAssessmentDraft(draftKey));
  const draft = useRef(initialDraft);
  const [priceKind, setPriceKind] = useState(initialDraft.price_kind ?? "NONE");
  const [propertyType, setPropertyType] = useState(initialDraft.property_type ?? "");
  const [availability, setAvailability] = useState(initialDraft.availability ?? "");
  const [result, setResult] = useState<Assessment>();
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const stale = result && versions && (
    result.versions.current_search !== versions.current_search || result.versions.persistent !== versions.persistent
  );
  const propertyTypes = fields.find(field => field.key === "property_type")?.options ?? [];

  function updateDraft(event: FormEvent<HTMLFormElement>) {
    Object.assign(draft.current, Object.fromEntries(new FormData(event.currentTarget)));
    tabStorage.setItem(draftKey, JSON.stringify(draft.current));
    setResult(undefined);
    setProblem("");
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!versions || busy) return;
    const form = new FormData(event.currentTarget);
    const value = (name: string) => String(form.get(name) ?? "").trim();
    const lower = Number(value("lower"));
    const price = priceKind === "NONE" ? null : {
      lower_vnd: lower,
      upper_vnd: priceKind === "EXACT" ? lower : priceKind === "FROM" ? null : Number(value("upper")),
      period: value("period"), basis: value("basis"), cost_scope: value("cost_scope"), quote: value("price_quote"),
    };
    setBusy(true);
    setProblem("");
    setResult(undefined);
    try {
      setResult(await api<Assessment>("/research/assessments:preview?search_id=" + encodeURIComponent(searchId), {
        method: "POST", expectedAccount: account,
        body: JSON.stringify({
          expected_versions: versions,
          listing: {
            source_text: value("source"), reference_url: value("url") || null, price,
            property_type: propertyType ? { value: propertyType, quote: value("type_quote") } : null,
            availability: availability ? { status: availability, quote: value("availability_quote") } : null,
          },
        }),
      }));
    } catch (error) {
      if (error instanceof ApiError && error.httpStatus === 409 && error.payload.status === "VERSION_CONFLICT") {
        await onProfileChanged();
        setProblem("Hồ sơ vừa thay đổi. Dữ liệu tin vẫn còn trong form. Hãy bấm Đối chiếu lại.");
      } else if (error instanceof ApiError && error.httpStatus === 422) {
        setProblem("Kiểm tra khoảng giá, liên kết và đoạn trích. Đoạn trích phải có trong nội dung tin.");
      } else {
        setProblem("Chưa đối chiếu được tin. Thử lại sau.");
      }
    } finally {
      setBusy(false);
    }
  }

  return <section className="preferences profile-panel manual-assessment">
    <HanoiSearch key={JSON.stringify([account, searchId, initialJob, initialRegion])} initialRegion={initialRegion} initialJob={initialJob} account={account} searchId={searchId} profile={profile} onProfileChanged={onProfileChanged} />
    <h2>Đối chiếu tin thuê</h2>
    <p className="subdued">Dán tin và chọn thông tin ghi rõ trong đó để so với hồ sơ hiện tại.</p>
    <form onSubmit={submit} onChange={updateDraft} aria-busy={busy}>
      <fieldset disabled={busy}>
        <label>Nội dung tin đăng<textarea name="source" defaultValue={draft.current.source} rows={4} maxLength={12000} required /></label>
        <label>Liên kết tham chiếu (tùy chọn)<input name="url" defaultValue={draft.current.url} type="url" maxLength={2083} /></label>
        <label>Tình trạng theo tin<select name="availability" value={availability} onChange={event => setAvailability(event.target.value)}>
          <option value="">Chưa xác minh</option>
          {Object.entries(availabilityLabels).map(([status, label]) => <option value={status} key={status}>{label}</option>)}
        </select></label>
        {availability && <label>Trích tình trạng từ tin<input name="availability_quote" defaultValue={draft.current.availability_quote} maxLength={2000} required /></label>}
        <label>Dạng giá<select name="price_kind" value={priceKind} onChange={event => setPriceKind(event.target.value)}>
          <option value="NONE">Chưa rõ</option>
          <option value="EXACT">Một mức giá</option>
          <option value="FROM">Giá từ</option>
          <option value="RANGE">Khoảng giá</option>
        </select></label>
        {priceKind !== "NONE" && <>
          <label>{priceKind === "EXACT" ? "Giá (VNĐ)" : "Giá thấp nhất (VNĐ)"}
            <input name="lower" defaultValue={draft.current.lower} type="number" step={1} min={1} max={Number.MAX_SAFE_INTEGER} required /></label>
          {priceKind === "RANGE" && <label>Giá cao nhất (VNĐ)
            <input name="upper" defaultValue={draft.current.upper} type="number" step={1} min={1} max={Number.MAX_SAFE_INTEGER} required /></label>}
          <label>Kỳ tính giá<select name="period" defaultValue={draft.current.period ?? "UNSPECIFIED"}>
            <option value="UNSPECIFIED">Chưa rõ</option><option value="MONTH">Tháng</option>
            <option value="WEEK">Tuần</option><option value="DAY">Ngày</option><option value="YEAR">Năm</option>
          </select></label>
          <label>Giá tính cho<select name="basis" defaultValue={draft.current.basis ?? "UNSPECIFIED"}>
            <option value="UNSPECIFIED">Chưa rõ</option><option value="WHOLE_UNIT">Cả phòng hoặc căn</option>
            <option value="PER_PERSON">Mỗi người</option>
          </select></label>
          <label>Khoản chi phí<select name="cost_scope" defaultValue={draft.current.cost_scope ?? "UNSPECIFIED"}>
            <option value="UNSPECIFIED">Chưa rõ</option><option value="RENT_ONLY">Tiền thuê</option>
            <option value="TOTAL_COST">Tổng chi phí tháng</option>
          </select></label>
          <label>Trích giá từ tin<input name="price_quote" defaultValue={draft.current.price_quote} maxLength={2000} required /></label>
        </>}
        <label>Loại nhà<select name="property_type" value={propertyType} onChange={event => setPropertyType(event.target.value)}>
          <option value="">Chưa rõ</option>
          {propertyTypes.map(item => <option value={item} key={item}>{optionLabels[item] ?? item}</option>)}
        </select></label>
        {propertyType && <label>Trích loại nhà từ tin<input name="type_quote" defaultValue={draft.current.type_quote} maxLength={2000} required /></label>}
      </fieldset>
      {problem && <p className="alert" role="alert">{problem}</p>}
      <button type="submit" className="button primary" disabled={!versions || busy}>
        {busy ? "Đang đối chiếu…" : "Đối chiếu"}
      </button>
    </form>
    {stale && <p className="notice" role="status">Hồ sơ đã thay đổi. Hãy bấm Đối chiếu lại.</p>}
    <p role="status" className="sr-only">{result && !stale ? groups[result.group] : ""}</p>
    {result && !stale && <section className="assessment-result result-reveal" aria-labelledby="assessment-verdict">
      <h3 id="assessment-verdict">{groups[result.group]}</h3>
      {result.availability
        ? <p className="subdued">{availabilityLabels[result.availability.status]}. <q>{result.availability.quote}</q></p>
        : <p className="subdued">Dựa trên dữ liệu bạn nhập. Tình trạng còn phòng chưa được xác minh.</p>}
      {result.unresolved_note_count > 0 && <p>Còn {result.unresolved_note_count} ghi chú điều kiện chưa được kiểm tra.</p>}
      <ul>{result.criteria.map(criterion => <li key={criterion.field}>
        <strong>{fields.find(field => field.key === criterion.field)?.label ?? criterion.field}</strong>
        <span>{verdicts[criterion.verdict]} · {criterion.strength === "HARD" ? "Bắt buộc"
          : criterion.strength === "SOFT" ? "Linh hoạt" : "Chưa xác định mức cần thiết"}</span>
        <p>{reasons[criterion.reason]}</p>
        {criterion.quote && <q>{criterion.quote}</q>}
      </li>)}</ul>
    </section>}
  </section>;
}
