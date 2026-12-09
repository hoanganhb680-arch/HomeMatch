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
export type Item = { value: unknown; state: string; strength: Strength | null; scope: Scope };
export type Profile = {
  scope: ViewScope; versions: Versions;
  profile: { items: Record<string, Item>; unresolved_notes: { text: string; status: string }[] };
};
export type Note = { text: string; status: string };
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
  observed?: number | null;
  reason?: "TOTAL_COST" | "COST_SCOPE" | null;
};
export type RentalLead = {
  url: string; title: string; source: string; price_quote: string;
  detail_price_quote: string | null; evidence: string; publisher_origin?: string | null;
  posted_on?: string | null; street_address: string | null; floor_area_m2?: number | null;
  criteria_gaps?: CriterionGap[];
};
export type ChatResearch = {
  status: "QUEUED" | "READING" | "FAILED" | "STALE" | "COMPLETED"; area?: string;
  max_rent_vnd?: number | null; checked_at?: string;
  min_floor_area_m2?: number | null;
  leads?: RentalLead[]; uncertain?: RentalLead[]; unverified_conditions?: string[];
  sources?: {name: string; status: string; read: number | null}[];
};
export type Message = { id: string; role: "user" | "assistant"; text: string; created_at: number; profile_written?: boolean; research?: ChatResearch };
export type Thread = Conversation & { messages: Message[]; active_run_id: string | null };
export type Run = {
  id: string; run_id: string; request_id: string; status: string;
  result?: { receipts?: Receipt[]; text?: string; handoff_requested?: boolean };
};
export type Privacy = {
  memory_enabled: boolean; provider: "zep" | "graphiti" | "offline"; deletion: { status: string };
};
export type ChatEvent = {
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
      pending += value;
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
