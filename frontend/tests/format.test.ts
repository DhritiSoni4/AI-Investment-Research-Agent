import { describe, expect, it } from "vitest";
import { formatPct, formatUsd, shortDate, titleCase } from "@/lib/format";

describe("format", () => {
  it("formats USD magnitudes", () => {
    expect(formatUsd(2.04e12)).toBe("$2.04T");
    expect(formatUsd(130.5e9)).toBe("$130.50B");
    expect(formatUsd(-4.2e6)).toBe("-$4.2M");
    expect(formatUsd(950)).toBe("$950");
    expect(formatUsd(null)).toBe("n/a");
  });
  it("formats percentages with a sign", () => {
    expect(formatPct(25)).toBe("+25.0%");
    expect(formatPct(-3.14159, 2)).toBe("-3.14%");
    expect(formatPct(undefined)).toBe("n/a");
  });
  it("formats dates and slugs", () => {
    expect(shortDate("2024-12-31")).toBe("Dec 31, 2024");
    expect(shortDate(null)).toBe("");
    expect(titleCase("financial_analysis")).toBe("Financial Analysis");
  });
});
