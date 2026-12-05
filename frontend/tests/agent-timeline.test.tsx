import { render, screen } from "@testing-library/react";
import React from "react";
import { describe, expect, it } from "vitest";
import { AgentTimeline, agentStates } from "@/features/research/agent-timeline";
import { EVENTS } from "./fixtures";

describe("agent timeline", () => {
  it("derives per-agent state from the event stream", () => {
    const states = agentStates(EVENTS);
    expect(states.financial_analysis.state).toBe("completed");
    expect(states.investment_committee.state).toBe("completed");
    expect(states.news.state).toBe("pending");
  });

  it("treats a skipped committee as skipped, matched by title when the payload has no agent", () => {
    const skipped = [{ ...EVENTS[0], sequence: 9, type: "agent.skipped", title: "Investment Committee skipped", payload: null, detail: "ANTHROPIC_API_KEY is not configured." }];
    expect(agentStates(skipped).investment_committee.state).toBe("skipped");
  });

  it("renders every agent with a visible state", () => {
    const { container } = render(<AgentTimeline events={EVENTS} running={false} />);
    expect(screen.getByText("Filing retrieval (10-K)")).toBeInTheDocument();
    expect(container.querySelectorAll('li[data-state="completed"]')).toHaveLength(2);
    expect(container.querySelectorAll('li[data-state="pending"]')).toHaveLength(5);
  });
});
