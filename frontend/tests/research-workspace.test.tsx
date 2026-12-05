import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ResearchWorkspace } from "@/features/research/research-workspace";
import { EVENTS, SESSION } from "./fixtures";

class FakeEventSource {
  static last: FakeEventSource;
  listeners: Record<string, ((message: { data: string }) => void)[]> = {};
  onerror: (() => void) | null = null;
  constructor(public url: string) {
    FakeEventSource.last = this;
  }
  addEventListener(type: string, callback: (message: { data: string }) => void) {
    (this.listeners[type] ??= []).push(callback);
  }
  close() {}
  emit(type: string, data: unknown = {}) {
    (this.listeners[type] ?? []).forEach((callback) => callback({ data: JSON.stringify(data) }));
  }
}

const json = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));

function renderWorkspace(props: React.ComponentProps<typeof ResearchWorkspace> = {}) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ResearchWorkspace {...props} />
    </QueryClientProvider>,
  );
}

describe("ResearchWorkspace", () => {
  const calls: string[] = [];

  beforeEach(() => {
    calls.length = 0;
    vi.stubGlobal("EventSource", FakeEventSource);
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string, init?: RequestInit) => {
        const route = `${init?.method ?? "GET"} ${new URL(url).pathname.replace("/api/v1", "")}`;
        calls.push(route);
        if (route === "GET /research-sessions") return json([]);
        if (route === "POST /research-sessions") return json({ ...SESSION, status: "planned", events: [EVENTS[0]], artifacts: [] }, 201);
        if (route === "POST /research-sessions/s1/execute") return json({ ...SESSION, status: "queued" }, 202);
        if (route === "GET /research-sessions/s1") return json(SESSION);
        return json({ detail: "not found" }, 404);
      }),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("runs the full live flow: create, execute, stream events, then render the cited report", async () => {
    renderWorkspace();
    fireEvent.change(screen.getByLabelText("Company research query"), { target: { value: "Analyze Acme" } });
    fireEvent.click(screen.getByRole("button", { name: /^Research$/ }));

    await screen.findByLabelText("Agent trail");
    await waitFor(() => expect(calls).toContain("POST /research-sessions/s1/execute"));
    await waitFor(() => expect(FakeEventSource.last).toBeDefined());
    expect(FakeEventSource.last.url).toContain("/research-sessions/s1/events");

    act(() => {
      EVENTS.slice(1).forEach((event) => FakeEventSource.last.emit("research.event", event));
      FakeEventSource.last.emit("stream.complete");
    });

    expect(await screen.findByText(/Acme is growing quickly/)).toBeInTheDocument();
    expect(within(screen.getByLabelText("Investment committee report")).getByText(/75% of claims verified/)).toBeInTheDocument();
    expect(screen.getByLabelText("Financials")).toHaveTextContent("$2.00B");
    expect(screen.getByLabelText("Financials")).toHaveTextContent("+25.0% YoY");
    expect(screen.getByLabelText("Retrieved 10-K passages")).toHaveTextContent("Competition is intense.");
    expect(screen.getByLabelText("News")).toHaveTextContent("Acme posts record growth");
  });

  it("shows a helpful error when the API is unreachable", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new TypeError("Failed to fetch"))));
    renderWorkspace();
    fireEvent.change(screen.getByLabelText("Company research query"), { target: { value: "Acme" } });
    fireEvent.click(screen.getByRole("button", { name: /^Research$/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Cannot reach the AlphaAgent API/);
  });

  it("does not submit a one-character query", () => {
    renderWorkspace();
    fireEvent.change(screen.getByLabelText("Company research query"), { target: { value: "A" } });
    expect(screen.getByRole("button", { name: /^Research$/ })).toBeDisabled();
  });

  it("labels a recorded sample clearly so it is never mistaken for a live run", async () => {
    renderWorkspace({ sample: SESSION });
    fireEvent.click(screen.getByRole("button", { name: /View sample report/ }));
    expect(await screen.findByRole("note")).toHaveTextContent(/Recorded sample/);
    expect(screen.getByText(/Acme is growing quickly/)).toBeInTheDocument();
  });

  it("explains a missing committee report when the server has no API key", async () => {
    const skipped = { ...SESSION, artifacts: SESSION.artifacts.filter((a) => a.agent_name !== "investment_committee"), events: [...EVENTS, { ...EVENTS[0], sequence: 6, type: "agent.skipped", title: "Investment Committee skipped" }] };
    renderWorkspace({ sample: skipped });
    fireEvent.click(screen.getByRole("button", { name: /View sample report/ }));
    expect(await screen.findByText(/ANTHROPIC_API_KEY is not configured on the server/)).toBeInTheDocument();
  });

  it("demo mode opens the sample immediately and disables live search", async () => {
    renderWorkspace({ sample: SESSION, demo: true });
    expect(await screen.findByRole("note")).toHaveTextContent(/hosted demo/);
    expect(screen.getByRole("button", { name: "Research" })).toBeDisabled();
    expect(calls).toHaveLength(0);
  });
});
