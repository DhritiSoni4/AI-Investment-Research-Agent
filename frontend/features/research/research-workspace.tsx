"use client";

import { motion } from "framer-motion";
import { AlertCircle, Loader2, Search, Sparkles } from "lucide-react";
import React, { useEffect, useRef, useState } from "react";
import type { ResearchSessionDetail } from "@/lib/api";
import { AgentTimeline } from "./agent-timeline";
import { ErrorCard, FinancialsPanel } from "./financials-panel";
import { NewsPanel } from "./news-panel";
import { PassagesPanel } from "./passages-panel";
import { RecentSessions } from "./recent-sessions";
import { ReportPanel } from "./report-panel";
import { artifactOf, committeeOf } from "./selectors";
import { useResearchRun } from "./use-research-run";

const EXAMPLES = ["NVIDIA", "Apple", "Microsoft", "Costco"];

export function ResearchWorkspace({ sample = null, demo = false }: { sample?: ResearchSessionDetail | null; demo?: boolean }) {
  const { run, start, open, showSample, reset } = useResearchRun();
  // Hosted demo without an API: open the recorded sample once on first render.
  const demoShown = useRef(false);
  useEffect(() => {
    if (demo && sample && !demoShown.current) {
      demoShown.current = true;
      showSample(sample);
    }
  }, [demo, sample, showSample]);
  const [query, setQuery] = useState("");
  const busy = run.phase === "starting" || run.phase === "running" || demo;
  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (query.trim().length >= 2 && !busy) void start(query.trim());
  };

  const session = run.session;
  const committee = committeeOf(session);
  const skipped = run.events.find((e) => e.type === "agent.skipped");
  const missingReason = run.phase === "done" && !committee
    ? skipped
      ? "The committee step was skipped because ANTHROPIC_API_KEY is not configured on the server. The specialist agents above still ran on primary sources."
      : (artifactOf(session, "investment_committee")?.summary ?? "The committee report could not be generated for this run.")
    : undefined;

  return (
    <div>
      <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="mt-8 rounded-2xl border border-teal-300/20 bg-gradient-to-br from-teal-300/10 to-[#11182b] p-6 md:p-8">
        <p className="text-sm font-medium text-teal-200">EVIDENCE-GROUNDED EQUITY RESEARCH</p>
        <h2 className="mt-3 max-w-2xl text-2xl font-semibold tracking-tight md:text-3xl">Every claim cites evidence. Code checks the citations.</h2>
        <form onSubmit={submit} className="mt-6 flex max-w-3xl items-center rounded-xl border border-[#31415f] bg-[#09101e] p-2">
          <Search className="ml-2 text-[#91a0bb]" size={19} />
          <input
            aria-label="Company research query"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Analyze a company — e.g. NVIDIA or NVDA"
            className="min-w-0 flex-1 bg-transparent px-3 py-2 text-sm outline-none placeholder:text-[#61708b]"
          />
          <button type="submit" disabled={busy || query.trim().length < 2} className="flex items-center gap-2 rounded-lg bg-teal-300 px-4 py-2 text-sm font-semibold text-[#06201e] disabled:opacity-50">
            {busy && <Loader2 size={15} className="animate-spin" />} Research
          </button>
        </form>
        <div className="mt-4 flex flex-wrap items-center gap-2 text-xs text-[#91a0bb]">
          <span>Try</span>
          {EXAMPLES.map((name) => (
            <button key={name} onClick={() => { setQuery(name); if (!busy) void start(name); }} className="rounded-full border border-[#31415f] px-3 py-1 hover:border-teal-300/50 hover:text-white">{name}</button>
          ))}
          {sample && (
            <button onClick={() => showSample(sample)} className="ml-auto flex items-center gap-1.5 rounded-full border border-teal-300/40 px-3 py-1 text-teal-200 hover:bg-teal-300/10"><Sparkles size={13} /> View sample report</button>
          )}
        </div>
      </motion.div>

      {run.phase === "error" && (
        <div role="alert" className="mt-5 flex items-start gap-3 rounded-xl border border-rose-400/30 bg-rose-400/[0.06] p-4 text-sm">
          <AlertCircle size={18} className="mt-0.5 text-rose-300" />
          <div><p className="font-medium">{run.error}</p><p className="mt-1 text-xs text-[#c8a3a3]">Start the API with <code>docker compose up</code> or use “View sample report”.</p></div>
        </div>
      )}

      {run.isSample && (
        <div role="note" className="mt-5 rounded-xl border border-amber-300/30 bg-amber-300/[0.06] p-4 text-sm text-amber-100">
          <b>Recorded sample.</b> {demo ? "This hosted demo shows a saved research run; clone the repo and add API keys to research any company live." : "This is a saved research session, not a live run. Start the API and search a company to run the agents on current filings."}
          {!demo && <button onClick={reset} className="ml-3 underline">Clear</button>}
        </div>
      )}

      {session && (
        <div className="mt-6 grid gap-5 xl:grid-cols-[1fr_320px]">
          <div className="space-y-5">
            <h2 className="text-lg font-semibold">{session.query}</h2>
            <ReportPanel committee={committee} missingReason={missingReason} />
            <FinancialsPanel artifact={artifactOf(session, "financial_analysis")} />
            <PassagesPanel artifact={artifactOf(session, "filing_retrieval")} />
            <NewsPanel news={artifactOf(session, "news")} sentiment={artifactOf(session, "sentiment")} />
            {artifactOf(session, "company_profile")?.status === "failed" && <ErrorCard title="Company profile" message={artifactOf(session, "company_profile")!.summary} />}
          </div>
          <div className="space-y-5">
            <AgentTimeline events={run.events} running={busy} />
          </div>
        </div>
      )}

      {!demo && !session && run.phase !== "starting" && (
        <div className="mt-7"><RecentSessions onOpen={(id) => void open(id)} /></div>
      )}
    </div>
  );
}
