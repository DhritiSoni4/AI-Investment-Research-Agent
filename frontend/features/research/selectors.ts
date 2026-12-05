import type { AgentArtifact, ResearchSessionDetail } from "@/lib/api";

export function artifactOf(session: ResearchSessionDetail | null, name: string): AgentArtifact | undefined {
  return session?.artifacts.find((a) => a.agent_name === name);
}

export type EvidenceRef = { id: number; text: string; source_url: string; source_title: string; publisher: string };
export type Claim = { text: string; evidence_ids: number[] };
export type CommitteeOutput = {
  report: {
    rating: "positive" | "neutral" | "negative";
    confidence: number;
    summary: string;
    bull_case: Claim[];
    bear_case: Claim[];
    risks: Claim[];
  };
  grounding_rate: number;
  dropped: { text: string; reason: string }[];
  evidence: EvidenceRef[];
  disclaimer: string;
};

export function committeeOf(session: ResearchSessionDetail | null): CommitteeOutput | null {
  const artifact = artifactOf(session, "investment_committee");
  return artifact?.status === "completed" ? (artifact.output as unknown as CommitteeOutput) : null;
}

export const AGENT_LABELS: Record<string, string> = {
  company_profile: "Company profile",
  financial_analysis: "Financial analysis",
  sec_filings: "SEC filings",
  filing_retrieval: "Filing retrieval (10-K)",
  news: "News",
  sentiment: "Headline sentiment",
  investment_committee: "Investment committee",
};

export const AGENT_ORDER = Object.keys(AGENT_LABELS);
