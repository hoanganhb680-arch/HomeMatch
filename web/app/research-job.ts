import { api, type ChatResearch, type ResearchJob, type Versions } from "./contracts";

export function isResearchActive(status?: ChatResearch["status"]) {
  return status === "QUEUED" || status === "READING";
}

export function researchJobQuery(account: string, id?: string, versions?: Versions) {
  return {
    queryKey: ["research-job", account, id, versions?.current_search, versions?.persistent],
    queryFn: ({signal}: {signal: AbortSignal}) => api<ResearchJob>("/research/jobs/" + id, {
      expectedAccount: account,
      signal: AbortSignal.any([signal, AbortSignal.timeout(5_000)]),
    }),
    enabled: !!id,
    refetchInterval: (query: {state: {data: ResearchJob | undefined}}) => {
      const job = query.state.data;
      if (!job || isResearchActive(job.status)) return 900;
      return job.expires_at && job.status !== "EXPIRED" ? Math.max(200, job.expires_at * 1000 - Date.now()) : false;
    },
  };
}
