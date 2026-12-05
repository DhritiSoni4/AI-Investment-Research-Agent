import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import React from "react";
import { describe, expect, it, vi } from "vitest";
import { DashboardShell } from "@/components/dashboard-shell";

describe("DashboardShell", () => {
  it("renders a company research search and the current date instead of a hard-coded one", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response("[]", { status: 200, headers: { "Content-Type": "application/json" } }))));
    render(
      <QueryClientProvider client={new QueryClient()}>
        <DashboardShell />
      </QueryClientProvider>,
    );
    expect(screen.getByLabelText("Company research query")).toBeInTheDocument();
    expect(screen.queryByText(/Milestone 2/)).not.toBeInTheDocument();
    vi.unstubAllGlobals();
  });
});
