import { fireEvent, render, screen } from "@testing-library/react";
import React from "react";
import { describe, expect, it } from "vitest";
import { ReportPanel } from "@/features/research/report-panel";
import type { CommitteeOutput } from "@/features/research/selectors";
import { COMMITTEE_OUTPUT } from "./fixtures";

const committee = COMMITTEE_OUTPUT as unknown as CommitteeOutput;

describe("ReportPanel", () => {
  it("shows the rating, grounding rate and claims", () => {
    render(<ReportPanel committee={committee} />);
    expect(screen.getByText("Positive")).toBeInTheDocument();
    expect(screen.getByText(/75% of claims verified/)).toBeInTheDocument();
    expect(screen.getByText(/Revenue grew 25.0% year over year/)).toBeInTheDocument();
  });

  it("reveals the cited evidence and its source when a citation is clicked", () => {
    render(<ReportPanel committee={committee} />);
    expect(screen.queryByLabelText("Evidence 1")).not.toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Show evidence 1"));
    const evidence = screen.getByLabelText("Evidence 1");
    expect(evidence).toHaveTextContent("revenue_growth_pct = 25");
    expect(screen.getByRole("link", { name: /SEC EDGAR XBRL company facts/ })).toHaveAttribute("href", "https://data.sec.gov/x");
  });

  it("lists the claims the verifier removed, with reasons", () => {
    render(<ReportPanel committee={committee} />);
    expect(screen.getByText(/1 claim removed by the verifier/)).toBeInTheDocument();
    expect(screen.getByText(/no valid evidence cited/)).toBeInTheDocument();
  });

  it("explains why there is no report instead of rendering nothing", () => {
    render(<ReportPanel committee={null} missingReason="ANTHROPIC_API_KEY is not configured." />);
    expect(screen.getByText(/ANTHROPIC_API_KEY is not configured/)).toBeInTheDocument();
  });
});
