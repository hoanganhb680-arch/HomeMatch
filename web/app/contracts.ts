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
export type Change = { scope: Scope; field: string; old: Item | null; new: Item | null };
export type Receipt = {
  status: string; operation_id: string; versions: Versions | null; committed_changes: Change[];
  snapshot: Profile | null; detail?: string;
};
export type Revision = { id: string; scope: Scope; version: number; changes: Change[]; timestamp: number };
export type Conversation = { id: string; search_id: string; title: string; created_at: number };
export type Message = { id: string; role: "user" | "assistant"; text: string; created_at: number };
export type Thread = Conversation & { messages: Message[]; active_run_id: string | null };
export type Run = {
  id: string; run_id: string; request_id: string; status: string;
  result?: { receipts?: Receipt[]; text?: string; handoff_requested?: boolean };
};
export type Privacy = {
  memory_enabled: boolean; provider: "zep" | "graphiti" | "offline"; deletion: { status: string };
};
export type ChatEvent = { type: string; run_id: string; text?: string; receipt?: Receipt; result?: Run["result"] };

export class ApiError extends Error {
  constructor(public httpStatus: number, public payload: { status?: string; detail?: string; snapshot?: Profile }) {
    super(typeof payload.detail === "string" && payload.detail ? payload.detail : "Không thể hoàn tất thao tác.");
  }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch("/api/v1" + path, {
    ...init, cache: "no-store",
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  const data = await response.json();
  if (!response.ok) throw new ApiError(response.status, data);
  return data;
}

export async function consumeEvents(response: Response, onEvent: (event: ChatEvent) => void) {
  if (!response.ok) throw new ApiError(response.status, await response.json());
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
