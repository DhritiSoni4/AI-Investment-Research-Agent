import type { AgentArtifact, ResearchEvent, ResearchSessionDetail } from "@/lib/api";

export const COMMITTEE_OUTPUT = {
  report: {
    rating: "positive",
    confidence: 0.72,
    summary: "Acme is growing quickly with strong cash generation.",
    bull_case: [{ text: "Revenue grew 25.0% year over year.", evidence_ids: [1] }],
    bear_case: [{ text: "Competition is intense.", evidence_ids: [2] }],
    risks: [],
  },
  grounding_rate: 0.75,
  dropped: [{ text: "Margins will double.", reason: "no valid evidence cited" }],
  evidence: [
    { id: 1, text: "financial_analysis.revenue_growth_pct = 25", source_url: "https://data.sec.gov/x", source_title: "SEC EDGAR XBRL company facts", publisher: "SEC" },
    { id: 2, text: '10-K Item 1A (risks): "Competition is intense."', source_url: "https://www.sec.gov/Archives/k.htm", source_title: "10-K Item 1A", publisher: "SEC" },
  ],
  disclaimer: "Not investment advice.",
};

const artifact = (agent_name: string, output: AgentArtifact["output"], extra: Partial<AgentArtifact> = {}): AgentArtifact => ({
  id: agent_name, agent_name, status: "completed", summary: `${agent_name} done`, output, sources: [{ title: "SEC", url: "https://data.sec.gov/x", publisher: "SEC" }], created_at: "2025-01-01T00:00:00Z", ...extra,
});

export const ARTIFACTS: AgentArtifact[] = [
  artifact("financial_analysis", {
    fiscal_year_end: "2024-12-31", revenue: 2e9, net_income: 3e8, free_cash_flow: 3e8, cash: 5e8, revenue_growth_pct: 25, net_margin_pct: 15,
    history: [{ fiscal_year_end: "2023-12-31", revenue: 1.6e9, net_income: 2e8 }, { fiscal_year_end: "2024-12-31", revenue: 2e9, net_income: 3e8 }],
  }),
  artifact("filing_retrieval", {
    filing_date: "2025-02-01", chunks_indexed: 120,
    passages: [{ theme: "risks", section: "Item 1A", text: "Competition is intense.", score: 3.2 }],
  }, { sources: [{ title: "Form 10-K", url: "https://www.sec.gov/Archives/k.htm", publisher: "SEC" }] }),
  artifact("news", { categories: { earnings: [{ title: "Acme posts record growth", url: "https://news.example/1", publisher: "Wire" }] } }),
  artifact("sentiment", { article_count: 1, bullish: 100, bearish: 0, neutral: 0 }),
  artifact("investment_committee", COMMITTEE_OUTPUT),
];

const event = (sequence: number, type: string, title: string, agent?: string, detail: string | null = null): ResearchEvent => ({
  id: `e${sequence}`, sequence, type, title, detail, payload: agent ? { agent } : null, created_at: "2025-01-01T00:00:00Z",
});

export const EVENTS: ResearchEvent[] = [
  event(1, "research.started", "Research session created"),
  event(2, "agent.started", "Financial Analysis started", "financial_analysis"),
  event(3, "agent.completed", "Financial Analysis completed", "financial_analysis", "Audited annual metrics collected."),
  event(4, "agent.started", "Investment Committee started", "investment_committee"),
  event(5, "agent.completed", "Investment Committee completed", "investment_committee", "Rating positive; 75% of claims verified."),
];

export const SESSION: ResearchSessionDetail = {
  id: "s1", query: "Analyze Acme", normalized_query: "analyze acme", status: "completed",
  created_at: "2025-01-01T00:00:00Z", updated_at: null, research_plan: null, events: EVENTS, artifacts: ARTIFACTS,
};
