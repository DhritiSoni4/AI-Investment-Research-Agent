"use client";

import React from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { formatPct, formatUsd, shortDate } from "@/lib/format";
import type { AgentArtifact } from "@/lib/api";

function Kpi({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-lg border border-[#26324c] bg-[#0b1322] p-3">
      <p className="text-[11px] uppercase tracking-wide text-[#7f8fae]">{label}</p>
      <p className="mt-1 text-lg font-semibold">{value}</p>
      {hint && <p className="mt-0.5 text-[11px] text-[#61708b]">{hint}</p>}
    </div>
  );
}

export function FinancialsPanel({ artifact }: { artifact?: AgentArtifact }) {
  if (!artifact) return null;
  if (artifact.status !== "completed") return <ErrorCard title="Financials" message={artifact.summary} />;
  const o = artifact.output;
  const history = ((o.history as { fiscal_year_end: string; revenue?: number; net_income?: number }[]) ?? []).map((row) => ({
    year: `FY${row.fiscal_year_end.slice(0, 4)}`,
    Revenue: row.revenue ? row.revenue / 1e9 : undefined,
    "Net income": row.net_income ? row.net_income / 1e9 : undefined,
  }));
  return (
    <section aria-label="Financials" className="rounded-xl border border-[#26324c] bg-[#11182b] p-5">
      <div className="flex items-baseline justify-between">
        <p className="text-sm font-semibold">Financials <span className="font-normal text-[#7f8fae]">· fiscal year ended {shortDate(o.fiscal_year_end)}</span></p>
        <a className="text-xs text-teal-200 hover:underline" href={artifact.sources[0]?.url} target="_blank" rel="noreferrer">SEC XBRL</a>
      </div>
      <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-4">
        <Kpi label="Revenue" value={formatUsd(o.revenue)} hint={o.revenue_growth_pct != null ? `${formatPct(o.revenue_growth_pct)} YoY` : undefined} />
        <Kpi label="Net income" value={formatUsd(o.net_income)} hint={o.net_margin_pct != null ? `${o.net_margin_pct}% margin` : undefined} />
        <Kpi label="Free cash flow" value={formatUsd(o.free_cash_flow)} hint="operating cash flow − capex" />
        <Kpi label="Cash" value={formatUsd(o.cash)} />
      </div>
      {history.length > 1 && (
        <div className="mt-5 h-52" role="img" aria-label="Revenue and net income by fiscal year">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={history} margin={{ left: -10, right: 8, top: 8 }}>
              <CartesianGrid stroke="#26324c" vertical={false} />
              <XAxis dataKey="year" stroke="#7f8fae" fontSize={12} />
              <YAxis stroke="#7f8fae" fontSize={12} tickFormatter={(v: number) => `$${v}B`} />
              <Tooltip contentStyle={{ background: "#0b1322", border: "1px solid #31415f" }} formatter={(v: number) => `$${v.toFixed(1)}B`} />
              <Legend />
              <Bar dataKey="Revenue" fill="#5eead4" radius={[4, 4, 0, 0]} />
              <Bar dataKey="Net income" fill="#818cf8" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}

export function ErrorCard({ title, message }: { title: string; message: string }) {
  return (
    <section className="rounded-xl border border-rose-400/25 bg-rose-400/[0.04] p-5">
      <p className="text-sm font-semibold">{title} unavailable</p>
      <p className="mt-1 text-xs text-[#c8a3a3]">{message}</p>
    </section>
  );
}
