// @screen ADM-01 / REC-01 — honest placeholders for permissioned modules.
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { PendingModuleScreen } from "./PendingModuleScreen";

function renderPending(path: string, screenId: string, title: string): void {
  render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path={path} element={<PendingModuleScreen screenId={screenId} title={title} />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("PendingModuleScreen", () => {
  it("shows the request context without presenting demonstration data", () => {
    renderPending("/administration", "ADM-01", "Administration");
    expect(screen.getByText("Administration is not enabled in this build")).toBeTruthy();
    expect(screen.getByText("Current route: /administration")).toBeTruthy();
    expect(screen.queryByText("No patient in context")).toBeNull();
  });

  it("keeps the patient context banner on patient-scoped placeholders", () => {
    renderPending("/patients", "REC-01", "Patient registry");
    expect(screen.getByText("No patient in context")).toBeTruthy();
  });
});
