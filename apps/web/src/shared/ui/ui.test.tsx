import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { Alert, Button, Card, EmptyState, Skeleton, Spinner, StatusPill } from "./index";

describe("shared UI kit", () => {
  it("labels every status with text, not colour alone", () => {
    render(
      <>
        <Alert tone="warning" title="Registration expires soon">Renew before seeing patients.</Alert>
        <StatusPill tone="danger">Blocked</StatusPill>
        <Spinner label="Loading worklist" />
        <EmptyState title="No results">Try another MRN.</EmptyState>
        <Skeleton rows={2} />
        <Card title="Panel" eyebrow="Context">Content</Card>
      </>,
    );
    expect(screen.getByText("Registration expires soon")).toBeTruthy();
    expect(screen.getByText(/Blocked/)).toBeTruthy();
    expect(screen.getByRole("status", { name: /Loading worklist/ })).toBeTruthy();
    expect(screen.getByText("No results")).toBeTruthy();
    expect(screen.getByRole("status", { name: "Loading content" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Panel" })).toBeTruthy();
  });

  it("keeps busy and disabled buttons inoperable", async () => {
    const onClick = vi.fn();
    render(<Button busy onClick={onClick}>Saving</Button>);
    const button = screen.getByRole("button", { name: "Saving" });
    expect((button as HTMLButtonElement).disabled).toBe(true);
    expect(button.getAttribute("aria-busy")).toBe("true");
  });
});
