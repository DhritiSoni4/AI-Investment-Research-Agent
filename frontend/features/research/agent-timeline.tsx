import { CheckCircle2, CircleDashed, Loader2, MinusCircle, XCircle } from "lucide-react";
import React from "react";
import type { ResearchEvent } from "@/lib/api";
import { AGENT_LABELS, AGENT_ORDER } from "./selectors";

type AgentState = "pending" | "running" | "completed" | "failed" | "skipped";

export function agentStates(events: ResearchEvent[]): Record<string, { state: AgentState; detail: string | null }> {
  const states: Record<string, { state: AgentState; detail: string | null }> = {};
  for (const name of AGENT_ORDER) states[name] = { state: "pending", detail: null };
  for (const event of events) {
    const agent = (event.payload?.agent as string | undefined) ?? AGENT_ORDER.find((n) => event.title.toLowerCase().startsWith(AGENT_LABELS[n].toLowerCase().split(" (")[0]));
    const key = agent === undefined && event.title.startsWith("Investment Committee") ? "investment_committee" : agent;
    if (!key || !states[key]) continue;
    if (event.type === "agent.started") states[key] = { state: "running", detail: null };
    else if (event.type === "agent.completed") states[key] = { state: "completed", detail: event.detail };
    else if (event.type === "agent.failed") states[key] = { state: "failed", detail: event.detail };
    else if (event.type === "agent.skipped") states[key] = { state: "skipped", detail: event.detail };
  }
  return states;
}

const ICONS = {
  pending: <CircleDashed size={17} className="text-[#51607c]" />,
  running: <Loader2 size={17} className="animate-spin text-teal-300" />,
  completed: <CheckCircle2 size={17} className="text-teal-300" />,
  failed: <XCircle size={17} className="text-rose-400" />,
  skipped: <MinusCircle size={17} className="text-amber-300" />,
} as const;

export function AgentTimeline({ events, running }: { events: ResearchEvent[]; running: boolean }) {
  const states = agentStates(events);
  return (
    <section aria-label="Agent trail" className="rounded-xl border border-[#26324c] bg-[#11182b] p-5">
      <div className="flex items-center justify-between">
        <p className="text-sm font-semibold">Agent trail</p>
        <span className="text-xs text-[#91a0bb]">{running ? "Running…" : "Auditable, no hidden reasoning"}</span>
      </div>
      <ol className="mt-4 space-y-3">
        {AGENT_ORDER.map((name) => {
          const { state, detail } = states[name];
          return (
            <li key={name} className="flex gap-3" data-state={state}>
              <span className="mt-0.5">{ICONS[state]}</span>
              <div className="min-w-0">
                <p className={`text-sm ${state === "pending" ? "text-[#61708b]" : ""}`}>{AGENT_LABELS[name]}</p>
                {detail && state !== "pending" && <p className="mt-0.5 text-xs leading-relaxed text-[#91a0bb]">{detail}</p>}
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
