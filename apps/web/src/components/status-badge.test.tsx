import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { StatusBadge } from "@/components/status-badge";

describe("StatusBadge", () => {
  it("shows a status with underscores as spaces", () => {
    render(<StatusBadge status="PENDING_REVIEW" />);
    expect(screen.getByText("PENDING REVIEW")).toBeInTheDocument();
  });

  it("uses the amber colours for a status waiting on a person", () => {
    render(<StatusBadge status="PENDING_REVIEW" />);
    expect(screen.getByText("PENDING REVIEW").className).toContain("text-amber-300");
  });
});