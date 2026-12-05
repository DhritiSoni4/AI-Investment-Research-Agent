"use client";

import { BarChart3, BookOpen, BriefcaseBusiness, Settings, Sparkles } from "lucide-react";
import React, { useEffect, useState } from "react";
import { ResearchWorkspace } from "@/features/research/research-workspace";
import { SAMPLE_SESSION } from "@/features/research/sample";

const nav = [
  [BarChart3, "Research", true],
  [BookOpen, "Reports", false],
  [BriefcaseBusiness, "Portfolio", false],
  [Settings, "Settings", false],
] as const;

export function DashboardShell() {
  const [today, setToday] = useState("");
  useEffect(() => setToday(new Date().toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric" })), []);
  return (
    <main className="min-h-screen bg-[radial-gradient(ellipse_at_top,_#17213d_0%,_#0b1020_55%)] p-4 text-[#e8edf7] md:p-6">
      <div className="mx-auto grid min-h-[calc(100vh-2rem)] max-w-[1500px] grid-cols-1 overflow-hidden rounded-2xl border border-[#26324c] bg-[#0e1526]/90 shadow-2xl shadow-black/30 md:grid-cols-[218px_1fr]">
        <aside className="border-b border-[#26324c] p-5 md:border-b-0 md:border-r">
          <div className="mb-10 flex items-center gap-3">
            <span className="grid size-9 place-items-center rounded-xl bg-teal-300 text-[#06201e]"><Sparkles size={19} /></span>
            <span className="text-lg font-semibold tracking-tight">AlphaAgent</span>
          </div>
          <nav className="flex gap-2 md:flex-col">
            {nav.map(([Icon, label, active]) => (
              <button key={label} disabled={!active} className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm ${active ? "bg-teal-300/10 text-teal-200" : "cursor-not-allowed text-[#51607c]"}`}>
                <Icon size={17} />{label}{!active && <span className="ml-auto text-[10px] uppercase">soon</span>}
              </button>
            ))}
          </nav>
          <div className="mt-10 rounded-xl border border-[#26324c] bg-[#11182b] p-4">
            <p className="text-xs font-medium text-teal-200">HOW IT STAYS HONEST</p>
            <p className="mt-2 text-sm text-[#91a0bb]">Claims need citations. A verifier drops any claim whose evidence doesn&apos;t contain its numbers.</p>
          </div>
        </aside>
        <section className="p-5 md:p-8">
          <header>
            <p className="text-sm text-[#91a0bb]" suppressHydrationWarning>{today}</p>
            <h1 className="mt-1 text-2xl font-semibold tracking-tight">Research workspace</h1>
          </header>
          <ResearchWorkspace sample={SAMPLE_SESSION} demo={process.env.NEXT_PUBLIC_DEMO_MODE === "sample"} />
        </section>
      </div>
    </main>
  );
}
