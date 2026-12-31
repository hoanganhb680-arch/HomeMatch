export type Session = { guest?: boolean; personal?: boolean; account: string; model_mode?: string; display_name?: string };
export type Scope = "CURRENT_SEARCH" | "PERSISTENT";
export type ViewScope = Scope | "EFFECTIVE";
export type Versions = { persistent: number; current_search: number };
export type Operation = "SET" | "CLEAR" | "MARK_INDIFFERENT" | "RESET_TO_DEFAULT";
export type Strength = "HARD" | "SOFT";
export type Field = {
  key: string; group: string; label: string; description: string;
  kind: string; options: string[] | null; unit: string | null;
  minimum: number | null; maximum: number | null;
};
export type Item = { bound_amounts?: string[]; cost_scope?: "RENT_ONLY" | "TOTAL_COST" | null; option_order?: string[]; value: unknown; state: string; strength: Strength | null; scope: Scope };
export type Profile = {
  scope: ViewScope; versions: Versions;
  profile: { items: Record<string, Item>; unresolved_notes: Note[] };
};
export type Condition = { text: string; strength?: Strength | null; scope?: Scope | null };
type Note = Condition & { state?: string; status?: string };

export function formatCondition(note: Condition) {
  if (note.strength === "HARD") return note.text + " (bắt buộc)";
  if (note.strength === "SOFT") return note.text + " (ưu tiên)";
  return note.text;
}
export type Change = { scope: Scope; field: string; old: Item | Note[] | null; new: Item | Note[] | null };
export type RestorePreview = { scope: Scope; versions: Versions; changes: Change[]; effective_changes: Change[] };
export type Receipt = {
  status: string; operation_id: string; versions: Versions | null; committed_changes: Change[];
  snapshot: Profile | null; detail?: string;
};
export type Revision = { id: string; scope: Scope; version: number; changes: Change[]; timestamp: number };
export type Conversation = {
  id: string; search_id: string; title: string; created_at: number;
  search_title: string; search_created_at: number; preview?: string;
};
export type CriterionGap = {
  field: string; label: string; value: unknown; strength: Strength | null; status: "UNKNOWN" | "DIFFERS" | "OTHER_VALUE";
  observed?: number | string | boolean | null;
  reason?: "RENT_BASIS" | "TOTAL_COST" | "COST_SCOPE" | "CONFLICT" | null;
};
export const travelModes = {WALK: "Đi bộ", MOTORBIKE: "Xe máy", BICYCLE: "Xe đạp", CAR: "Ô tô"};
export type MapPoint = {lat: number; lon: number};
export type MapPlace = MapPoint & {label: string; kind: string};
export type MapJourney = {km: number; seconds: number; path: [number, number][]; origin_offset_m: number; destination_offset_m: number};
export type IsochroneFeature = {
  type: "Feature";
  properties?: {contour?: number | null};
  geometry: {type: "Polygon" | "MultiPolygon"; coordinates: unknown};
};
export type MapIsochrone = {
  mode: keyof typeof travelModes;
  origin: MapPoint;
  contours_minutes: number[];
  features: IsochroneFeature[];
};
export function offerKey(lead: Pick<RentalLead, "url" | "offer_id">) {
  return lead.offer_id ?? lead.url;
}

export type RentalLead = {
  offer_id?: string | null;
  room_code?: string | null;
  offer_excerpt?: string | null;
  match_group?: "MATCHES_LISTING" | "NEEDS_VERIFICATION" | "SUGGESTION" | "EXCLUDED" | null;
  cost?: {occupants: number|null; rent_vnd: number; room_fee_vnd: number; person_fee_vnd: number;
    monthly_floor: number; high_month_floor: number; complete: boolean; headroom_vnd: number|null} | null;
  monthly_min_vnd?: number | null;
  room_fee_vnd?: number;
  person_fee_vnd?: number;
  fee_coverage_quote?: string | null;
  conflicting_fields?: string[];
  occupants_missing?: boolean;
  review_reason?: "AREA" | "NON_RESIDENTIAL" | "SHARE" | "MULTIPLE" | "RESTRICTION" | "CONDITIONAL" | "CARD_DISAGREES" | "UNVERIFIED" | "AMBIGUOUS_REGION" | null;
  published_property_type?: string | null;
  scope_excerpt?: string | null;
  reader_review?: boolean;
  reader_notes?: {kind: string; quote: string; amount: number | null}[];
  availability?: "PUBLISHED_VACANT" | "UNCONFIRMED" | "WITHDRAWN" | "DISPUTED";
  published_point?: MapPoint | null;
  url: string; title: string; source: string; price_quote: string; rent_vnd: number;
  attribution?: string | null;
  published_monthly_vnd?: number | null;
  detail_price_quote: string | null; evidence: string; publisher_origin?: string | null;
  posted_on?: string | null; street_address: string | null; floor_area_m2?: number | null;
  published_ward?: string | null; published_district?: string | null;
  published_locality?: string | null; published_region?: string | null;
  criteria_gaps?: CriterionGap[];
  physical_unit?: {unit_id: string} | null; possible_duplicate_urls?: string[]; publication_urls?: string[];
  observed_at?: string | null;
  discovered_via?: string | null;
  criteria_findings?: (Omit<CriterionGap, "status"> & {
    option_rank?: number | null; status: CriterionGap["status"] | "PASS" | "CONFLICT"; locator?: string | null; excerpt?: string | null;
  })[];
};
export type ResearchSource = {name: string; status: string; read: number | null; hits?: number; admitted?: number; new_listings?: number};
export type ResearchActivity = { attempted: number; completed: number; discovery: number; detail: number };
export type TrialChanges = Record<string, number | string | string[] | null>;
export type SearchDecision = {
  reason: "MATCHES" | "PARTIAL" | "VERIFY" | "LIMITS" | "COVERAGE";
  observations: number; limited: boolean; withdrawn: number;
  cost_scope?: string | null;
  labels?: Record<string, string>;
  missing: Record<string, number>; violations: Record<string, number>;
  alternatives: {changes: TrialChanges; units: number; offers: number; example: string}[];
  matrix_enabled?: boolean; journey?: string;
  routes?: {key:string; seconds:number; km:number; mode:keyof typeof travelModes; destination:string}[];
};
export type ChatResearch = {
  region_options?: string[];
  decision?: SearchDecision;
  schema_version?: number;
  stop_reason?: string;
  summary?: { assessed: number; matched: number; published_vacant: number; identified_units: number };
  partial?: SourceReport;
  activity?: ResearchActivity;
  incomplete?: boolean;
  remaining_by_source?: Record<string, number>;
  progress?: ResearchSource[];
  status: "QUEUED" | "READING" | "FAILED" | "STALE" | "COMPLETED" | "CANCELLED" | "EXPIRED"; area?: string;
  max_rent_vnd?: number | null; checked_at?: string;
  min_floor_area_m2?: number | null;
  leads?: RentalLead[]; uncertain?: RentalLead[]; unverified_conditions?: string[]; condition_details?: Condition[];
  sources?: ResearchSource[];
};
export type SourceReport = Omit<ChatResearch, "status" | "leads" | "uncertain" | "sources" | "partial"> & {
  portal_pages?: string[]; leads: RentalLead[]; uncertain: RentalLead[];
  sources: ResearchSource[];
};
export type ResearchJob = {
  can_reassess?: boolean;
  activity?: ResearchActivity; partial?: SourceReport; engine?: string;
  id: string; origin: string; search_id: string; status: ChatResearch["status"]; created_at: number;
  expires_at: number | null; versions: Versions; report?: SourceReport;
  progress?: ResearchSource[];
  inputs: {area?: string | null; max_rent_vnd?: number | null; trial_changes?: TrialChanges};
};
export type Message = { id: string; role: "user" | "assistant"; text: string; created_at: number; profile_written?: boolean; research?: ChatResearch; research_job_id?: string; research_versions?: Versions; research_expires_at?: number | null };
export type Thread = Conversation & {
  messages: Message[];
  active_run_id: string | null;
  state?: { pending_search?: { interrupted?: boolean } };
};
export type Run = {
  id: string; run_id: string; request_id: string; status: string;
  result?: { receipts?: Receipt[]; text?: string; handoff_requested?: boolean };
};
export type Privacy = {
  memory_enabled: boolean; provider: "zep" | "graphiti" | "offline"; bound_provider?: "zep" | "graphiti" | "offline" | "unresolved" | null;
  deletion: { id?: string; status: string; requested_at?: number };
};
export type DuplicateWarning = {
  saved_id: string;
  title: string;
  reason:
    | "SAME_URL"
    | "SAME_ADDRESS_AND_AREA"
    | "SOURCE_FLAGGED"
    | "PROBABILISTIC_MATCH"
    | "VISUAL_DUPLICATE_PHOTO"
    | "VISUAL_AND_STRUCTURED_MATCH";
  match_probability?: number;
  channel?: string;
  waterfall_weights?: { feature: string; level: string; weight_bits: number }[];
};
export type SavedOffer = {
  id: string;
  search_id: string;
  origin: "RESEARCH" | "MANUAL";
  status: "SAVED" | "DISMISSED";
  source_job_id: string | null;
  offer_key: string;
  title: string;
  url: string | null;
  source: string;
  address: string | null;
  floor_area_m2: number | null;
  rent_vnd: number | null;
  room_fee_vnd: number;
  person_fee_vnd: number;
  property_type: string | null;
  note: string;
  source_expired: boolean;
  expires_at: number | null;
  created_at: number;
  updated_at: number;
  source_details: Record<string, unknown> | null;
  match_group: RentalLead["match_group"];
  cost: RentalLead["cost"];
  criteria_gaps: CriterionGap[];
  criteria_findings: NonNullable<RentalLead["criteria_findings"]>;
  duplicate_warnings: DuplicateWarning[];
};
export type SavedOffersResponse = {
  search_id: string;
  versions: Versions;
  offers: SavedOffer[];
  diff_fields: string[];
};
export type AnswerSource = "LANDLORD_REPLY" | "USER_CHECKED" | "LISTING_TEXT";
export type ParsedManualOffer = {
  title: string | null;
  url: string | null;
  address: string | null;
  rent_vnd: number | null;
  room_fee_vnd: number;
  person_fee_vnd: number;
  floor_area_m2: number | null;
  property_type: string | null;
  source_text: string;
  quotes: Record<string, string>;
  missing_fields: string[];
};
export type OfferCashflow = {
  rent_vnd: number | null;
  first_month_rent_vnd: number | null;
  room_fee_vnd: number;
  person_fee_total_vnd: number;
  utilities_vnd: number | null;
  parking_fee_vnd: number | null;
  deposit_vnd: number | null;
  monthly_floor_vnd: number | null;
  first_month_floor_vnd: number | null;
  high_month_floor_vnd: number | null;
  per_person_monthly_floor_vnd: number | null;
  move_in_cash_vnd: number | null;
  headroom_vnd: number | null;
  complete: boolean;
  exceeds_cap: boolean;
  missing_cost_items: string[];
  uncertainty_bounds?: Record<string, [number, number]>;
  combined_low_floor_vnd?: number | null;
  combined_high_floor_vnd?: number | null;
  joint_exceeds_cap?: boolean;
};
export type LegalAlert = {
  code: string;
  severity: "HIGH" | "WARNING";
  unit_vnd: number;
  legal_tier2_ex_vat_vnd: number;
  legal_tier2_inc_vat_vnd: number;
  legal_tier5_inc_vat_vnd: number;
  exceeds_tier5_cap: boolean;
  overcharge_per_kwh_vnd: number;
  estimated_monthly_kwh: number;
  estimated_monthly_overcharge_vnd: number;
  legal_basis: string;
  penalty_reference: string;
  summary: string;
  negotiation_tip: string;
  saved_id?: string;
  offer_title?: string;
};
export type SmaaMetrics = {
  smaa_rank: number;
  rank1_acceptability_pct: number;
  top2_acceptability_pct: number;
  over_cap_prob_pct: number;
  expected_utility: number;
  axis_scores: { cost: number; commute: number; area: number; soft: number; trust: number };
};
export type BundledQuestion = {
  saved_id: string;
  offer_title: string;
  fields: string[];
  evsi_utility: number;
  evsi_vnd: number;
  effort_cost: number;
  evsi_per_effort: number;
  rank1_acceptability_pct: number;
  over_cap_prob_pct: number;
  zalo_draft_message: string;
};
export type DecisionQuestion = {
  saved_id: string;
  offer_title: string;
  field: string;
  answer_kind: "VND" | "BOOLEAN";
  label: string;
  question: string;
  impact: "EXCLUDES_AND_FLIPS_TOP2" | "FLIPS_TOP2" | "EXCLUDES_CANDIDATE" | "CLARIFIES_COST";
  can_exclude_hard: boolean;
  can_flip_top2: boolean;
  probe_bounds_vnd: [number, number] | null;
  current_rank: number;
  explanation: string;
  joint_risk?: boolean;
  dominated?: boolean;
  bounds_source?: "EMPIRICAL_BAYES" | "COMPONENT" | "COHORT" | "PROPORTIONAL" | null;
  regret_reduction_vnd?: number | null;
  voi_score?: number;
};
export type RankedOffer = {
  rank: number;
  saved_id: string;
  title: string;
  floor_area_m2: number | null;
  source_expired: boolean;
  effective_group: string;
  remaining_gaps: CriterionGap[];
  cashflow: OfferCashflow;
  recorded_answers: Record<string, { field: string; value: number | boolean; source: AnswerSource; quote: string; recorded_at: number }>;
  can_undo: boolean;
  dominated_by?: string | null;
  max_regret_vnd?: number | null;
  legal_alerts?: LegalAlert[];
  smaa?: SmaaMetrics | null;
};
export type DecisionAnalysis = {
  search_id: string;
  versions: Versions;
  scenario: {
    occupants: number;
    budget_cap_vnd: number | null;
    cost_scope: "RENT_ONLY" | "TOTAL_COST" | "UNSPECIFIED";
    vehicle_type?: "MOTORBIKE" | "CAR" | "NONE";
  };
  ranked_offers: RankedOffer[];
  top2: { saved_id: string; title: string; rank: number }[];
  minimax_regret_id?: string | null;
  minimax_regret_vnd?: number | null;
  questions: DecisionQuestion[];
  legal_alerts?: LegalAlert[];
  smaa?: {
    samples: number;
    copula_rho: number;
    recommended_id: string | null;
    evpi_vnd: number;
  };
  bundled_questions?: BundledQuestion[];
};
export type AnswerMutationResponse = {
  analysis: DecisionAnalysis;
  rank_change: {
    saved_id: string | null;
    before_rank: number | null;
    after_rank: number | null;
    before_group: string | null;
    after_group: string | null;
    explanation: string;
  };
};
export type CatalogSourceCapability = {
  id: string;
  display_name: string;
  phase: string;
  supports_local_rent_audit: boolean;
  supports_catalog_sync: boolean;
  default_regions: string[];
  description: string;
  active_listings?: number;
};
export type CatalogListingItem = {
  id: string;
  offer_key: string;
  source: string;
  title: string;
  url: string;
  address: string | null;
  region: string | null;
  district: string | null;
  ward: string | null;
  property_type: string | null;
  rent_vnd: number | null;
  room_fee_vnd: number;
  person_fee_vnd: number;
  floor_area_m2: number | null;
  point: MapPoint | null;
  availability: string;
  observed_at: number;
  expires_at: number;
  match_group: RentalLead["match_group"];
  cost: RentalLead["cost"];
  criteria_gaps: CriterionGap[];
  saved_offer_id: string | null;
};
export type CatalogFacets = {
  regions: string[];
  districts: string[];
  property_types: string[];
  sources: string[];
  price_min_vnd: number | null;
  price_max_vnd: number | null;
  total_catalog: number;
  last_observed_at: number | null;
};
export type CatalogListingsResponse = {
  search_id: string | null;
  versions: Versions | null;
  total: number;
  items: CatalogListingItem[];
  facets: CatalogFacets;
  sources: CatalogSourceCapability[];
};
export type CatalogSyncResponse = {
  inserted: number;
  updated: number;
  expired_removed: number;
  total_active: number;
  synced_at?: number;
};
type ChatEvent = {
  type: string; run_id: string; event_id: string; sequence: number; timestamp: number;
  text?: string; receipt?: Receipt; result?: Run["result"];
};

export class ApiError extends Error {
  constructor(public httpStatus: number, public payload: { status?: string; detail?: string; snapshot?: Profile }) {
    super(typeof payload.detail === "string" && payload.detail ? payload.detail : "Không thể hoàn tất thao tác.");
  }
}

export const sessionChangedEvent = "homematch-session-changed";

async function apiFailure(response: Response, notify = true): Promise<ApiError> {
  const payload = await response.json().catch(() => ({}));
  if (notify && (payload.status === "AUTH_SESSION_CHANGED" || response.status === 401)) {
    if (typeof window !== "undefined") window.dispatchEvent(new Event(sessionChangedEvent));
  }
  return new ApiError(response.status, payload);
}

export async function api<T>(path: string, init?: RequestInit & { expectedAccount?: string }): Promise<T> {
  const { expectedAccount, ...options } = init ?? {};
  const headers = new Headers(options.headers);
  headers.set("Content-Type", "application/json");
  if (expectedAccount) headers.set("X-HomeMatch-Account", expectedAccount);
  const response = await fetch("/api/v1" + path, {
    ...options, cache: "no-store", headers,
  });
  if (!response.ok) throw await apiFailure(response, !!expectedAccount);
  return response.json();
}

export async function consumeEvents(response: Response, onEvent: (event: ChatEvent) => void) {
  if (!response.ok) throw await apiFailure(response);
  if (!response.body) throw new Error("Luồng phản hồi đã đóng.");
  const decoder = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let pending = "";
  try {
    for (;;) {
      const { value, done } = await decoder.read();
      if (done) break;
      pending = (pending + value).replaceAll("\r\n", "\n");
      let end = pending.indexOf("\n\n");
      while (end >= 0) {
        const frame = pending.slice(0, end);
        pending = pending.slice(end + 2);
        const payload = frame.split("\n").filter(line => line.startsWith("data:"))
          .map(line => line.slice(5).trimStart()).join("\n");
        if (payload) onEvent(JSON.parse(payload));
        end = pending.indexOf("\n\n");
      }
    }
  } finally {
    decoder.releaseLock();
  }
}
