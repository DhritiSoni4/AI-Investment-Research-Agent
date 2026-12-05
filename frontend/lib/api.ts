const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

export type HealthStatus = { status: string; timestamp: string; service: string };

export type SourceCitation = { title: string; url: string; publisher: string; published_at?: string | null };

export type ResearchEvent = {
  id: string;
  sequence: number;
  type: string;
  title: string;
  detail: string | null;
  payload: Record<string, unknown> | null;
  created_at: string;
};

export type AgentArtifact = {
  id: string;
  agent_name: string;
  status: "completed" | "failed" | string;
  summary: string;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  output: Record<string, any>;
  sources: SourceCitation[];
  created_at: string;
};

export type ResearchSessionSummary = {
  id: string;
  query: string;
  normalized_query: string;
  status: "planned" | "queued" | "running" | "completed" | "partial_failure" | "failed" | string;
  created_at: string;
  updated_at: string | null;
};

export type ResearchSessionDetail = ResearchSessionSummary & {
  research_plan: { objective: string; steps: { agent: string; objective: string; status: string }[] } | null;
  events: ResearchEvent[];
  artifacts: AgentArtifact[];
};

export const TERMINAL_STATUSES = ["completed", "partial_failure", "failed"];

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch {
    throw new Error("Cannot reach the AlphaAgent API. Is the backend running?");
  }
  if (!response.ok) {
    const detail = await response.json().then((body) => body?.detail).catch(() => undefined);
    throw new Error(typeof detail === "string" ? detail : `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export const getHealth = () => request<HealthStatus>("/health");
export const listSessions = () => request<ResearchSessionSummary[]>("/research-sessions");
export const getSession = (id: string) => request<ResearchSessionDetail>(`/research-sessions/${id}`);
export const createSession = (query: string) =>
  request<ResearchSessionDetail>("/research-sessions", { method: "POST", body: JSON.stringify({ query }) });
export const executeSession = (id: string) =>
  request<ResearchSessionSummary>(`/research-sessions/${id}/execute`, { method: "POST" });

/** Stream persisted execution events (SSE). Returns a function that closes the stream. */
export function subscribeToEvents(
  id: string,
  onEvent: (event: ResearchEvent) => void,
  onDone: () => void,
): () => void {
  const source = new EventSource(`${API_URL}/research-sessions/${id}/events`);
  source.addEventListener("research.event", (message) => {
    onEvent(JSON.parse((message as MessageEvent<string>).data) as ResearchEvent);
  });
  source.addEventListener("stream.complete", () => {
    source.close();
    onDone();
  });
  source.onerror = () => {
    source.close();
    onDone();
  };
  return () => source.close();
}
