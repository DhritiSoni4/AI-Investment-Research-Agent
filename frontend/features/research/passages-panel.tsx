import { FileText } from "lucide-react";
import React from "react";
import { shortDate } from "@/lib/format";
import type { AgentArtifact } from "@/lib/api";
import { ErrorCard } from "./financials-panel";

const THEME_LABEL: Record<string, string> = { business: "Business", risks: "Risk factors", performance: "Performance", liquidity: "Liquidity" };

type Passage = { theme: string; section: string; text: string; score: number };

export function PassagesPanel({ artifact }: { artifact?: AgentArtifact }) {
  if (!artifact) return null;
  if (artifact.status !== "completed") return <ErrorCard title="Filing retrieval" message={artifact.summary} />;
  const passages = (artifact.output.passages as Passage[]) ?? [];
  const source = artifact.sources[0];
  return (
    <section aria-label="Retrieved 10-K passages" className="rounded-xl border border-[#26324c] bg-[#11182b] p-5">
      <div className="flex items-baseline justify-between gap-3">
        <p className="text-sm font-semibold">Retrieved from the 10-K <span className="font-normal text-[#7f8fae]">· filed {shortDate(artifact.output.filing_date)}</span></p>
        {source && <a className="flex items-center gap-1 text-xs text-teal-200 hover:underline" href={source.url} target="_blank" rel="noreferrer"><FileText size={13} /> Full filing</a>}
      </div>
      <p className="mt-1 text-xs text-[#7f8fae]">{artifact.output.chunks_indexed} sections indexed · BM25 retrieval, no embeddings. These passages are the evidence the committee may cite.</p>
      <ul className="mt-4 space-y-3">
        {passages.map((p) => (
          <li key={`${p.theme}-${p.text.slice(0, 24)}`} className="rounded-lg border border-[#26324c] bg-[#0b1322] p-3">
            <p className="text-[11px] font-medium uppercase tracking-wide text-teal-200">{THEME_LABEL[p.theme] ?? p.theme} · {p.section}</p>
            <p className="mt-1.5 text-[13px] leading-relaxed text-[#cfd8ea]">{p.text}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}
