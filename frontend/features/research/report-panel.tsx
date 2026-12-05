"use client";

import { AlertTriangle, ExternalLink, ShieldCheck } from "lucide-react";
import React, { useState } from "react";
import type { Claim, CommitteeOutput, EvidenceRef } from "./selectors";

const RATING = {
  positive: { label: "Positive", classes: "bg-emerald-400/15 text-emerald-300 border-emerald-400/30" },
  neutral: { label: "Neutral", classes: "bg-amber-300/15 text-amber-200 border-amber-300/30" },
  negative: { label: "Negative", classes: "bg-rose-400/15 text-rose-300 border-rose-400/30" },
} as const;

export function ReportPanel({ committee, missingReason }: { committee: CommitteeOutput | null; missingReason?: string }) {
  const [selected, setSelected] = useState<number | null>(null);
  if (!committee) {
    return (
      <section className="rounded-xl border border-dashed border-[#3b4c6b] bg-[#11182b] p-6 text-sm text-[#91a0bb]">
        <p className="font-semibold text-[#e8edf7]">Investment committee report</p>
        <p className="mt-2">{missingReason ?? "The cited committee report appears here once the specialist agents finish."}</p>
      </section>
    );
  }
  const { report, grounding_rate, dropped, evidence } = committee;
  const byId = new Map<number, EvidenceRef>(evidence.map((e) => [e.id, e]));
  const rating = RATING[report.rating];
  const active = selected !== null ? byId.get(selected) : undefined;

  return (
    <section aria-label="Investment committee report" className="rounded-2xl border border-teal-300/20 bg-gradient-to-br from-teal-300/[0.07] to-[#11182b] p-6">
      <div className="flex flex-wrap items-center gap-3">
        <span className={`rounded-full border px-3 py-1 text-sm font-semibold ${rating.classes}`}>{rating.label}</span>
        <span className="text-sm text-[#91a0bb]">Confidence {Math.round(report.confidence * 100)}%</span>
        <span className="ml-auto flex items-center gap-2 rounded-full border border-[#31415f] px-3 py-1 text-xs text-teal-200" title="Share of model claims that survived the deterministic citation and number checks">
          <ShieldCheck size={14} /> {Math.round(grounding_rate * 100)}% of claims verified
        </span>
      </div>
      <p className="mt-4 text-[15px] leading-relaxed">{report.summary}</p>

      <div className="mt-6 grid gap-5 lg:grid-cols-2">
        <ClaimList title="Bull case" tone="text-emerald-300" claims={report.bull_case} selected={selected} onSelect={setSelected} />
        <ClaimList title="Bear case" tone="text-rose-300" claims={report.bear_case} selected={selected} onSelect={setSelected} />
      </div>
      <div className="mt-5">
        <ClaimList title="Key risks" tone="text-amber-200" claims={report.risks} selected={selected} onSelect={setSelected} />
      </div>

      {active && (
        <aside aria-label={`Evidence ${active.id}`} className="mt-5 rounded-lg border border-[#31415f] bg-[#09101e] p-4 text-sm">
          <p className="text-xs font-medium uppercase tracking-wide text-teal-200">Evidence [{active.id}] · {active.publisher}</p>
          <p className="mt-2 leading-relaxed text-[#cfd8ea]">{active.text}</p>
          {active.source_url && (
            <a href={active.source_url} target="_blank" rel="noreferrer" className="mt-3 inline-flex items-center gap-1 text-xs text-teal-200 hover:underline">
              {active.source_title || "Open source"} <ExternalLink size={12} />
            </a>
          )}
        </aside>
      )}

      {dropped.length > 0 && (
        <details className="mt-5 rounded-lg border border-[#26324c] bg-[#0b1322] p-4 text-sm">
          <summary className="flex cursor-pointer items-center gap-2 text-[#c8d2e6]">
            <AlertTriangle size={15} className="text-amber-300" /> {dropped.length} claim{dropped.length > 1 ? "s" : ""} removed by the verifier
          </summary>
          <ul className="mt-3 space-y-2">
            {dropped.map((item) => (
              <li key={item.text} className="text-xs text-[#91a0bb]">
                <span className="text-[#cfd8ea]">“{item.text}”</span> — {item.reason}
              </li>
            ))}
          </ul>
        </details>
      )}
      <p className="mt-5 text-xs text-[#61708b]">{committee.disclaimer}</p>
    </section>
  );
}

function ClaimList({ title, tone, claims, selected, onSelect }: { title: string; tone: string; claims: Claim[]; selected: number | null; onSelect: (id: number) => void }) {
  if (claims.length === 0) return null;
  return (
    <div>
      <h3 className={`text-sm font-semibold ${tone}`}>{title}</h3>
      <ul className="mt-3 space-y-3">
        {claims.map((claim) => (
          <li key={claim.text} className="text-sm leading-relaxed text-[#dbe3f2]">
            {claim.text}{" "}
            {claim.evidence_ids.map((id) => (
              <button
                key={id}
                onClick={() => onSelect(id)}
                aria-label={`Show evidence ${id}`}
                aria-pressed={selected === id}
                className={`mx-0.5 rounded px-1.5 py-0.5 align-baseline text-[11px] font-medium ${selected === id ? "bg-teal-300 text-[#06201e]" : "bg-teal-300/10 text-teal-200 hover:bg-teal-300/20"}`}
              >
                {id}
              </button>
            ))}
          </li>
        ))}
      </ul>
    </div>
  );
}
