import { ExternalLink } from "lucide-react";
import React from "react";
import type { AgentArtifact } from "@/lib/api";
import { ErrorCard } from "./financials-panel";

type Article = { title: string; url: string; publisher: string };

export function NewsPanel({ news, sentiment }: { news?: AgentArtifact; sentiment?: AgentArtifact }) {
  if (!news) return null;
  if (news.status !== "completed") return <ErrorCard title="News" message={news.summary} />;
  const categories = (news.output.categories as Record<string, Article[]>) ?? {};
  const articles = Object.entries(categories).flatMap(([category, items]) => items.map((a) => ({ ...a, category })));
  const s = sentiment?.status === "completed" ? sentiment.output : null;
  return (
    <section aria-label="News" className="rounded-xl border border-[#26324c] bg-[#11182b] p-5">
      <p className="text-sm font-semibold">Recent news</p>
      {s && (
        <div className="mt-3" aria-label="Headline sentiment">
          <div className="flex h-2 overflow-hidden rounded-full bg-[#26324c]">
            <i style={{ width: `${s.bullish}%` }} className="bg-emerald-400" />
            <i style={{ width: `${s.neutral}%` }} className="bg-[#51607c]" />
            <i style={{ width: `${s.bearish}%` }} className="bg-rose-400" />
          </div>
          <p className="mt-1.5 text-[11px] text-[#7f8fae]">{s.bullish}% bullish · {s.neutral}% neutral · {s.bearish}% bearish — keyword classification of {s.article_count} headlines, not analyst sentiment</p>
        </div>
      )}
      <ul className="mt-4 space-y-2.5">
        {articles.slice(0, 8).map((a) => (
          <li key={a.url}>
            <a href={a.url} target="_blank" rel="noreferrer" className="group flex items-start gap-2 text-[13px] text-[#cfd8ea] hover:text-white">
              <ExternalLink size={13} className="mt-1 shrink-0 text-[#51607c] group-hover:text-teal-200" />
              <span>{a.title} <span className="text-[#61708b]">· {a.publisher}</span></span>
            </a>
          </li>
        ))}
        {articles.length === 0 && <li className="text-sm text-[#7f8fae]">No recent articles were returned.</li>}
      </ul>
    </section>
  );
}
