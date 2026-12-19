import { describe, expect, it } from "vitest";

import { findNavItem, visibleNavItems } from "./navigation";

describe("role-filtered navigation", () => {
  it("shows everyone a dashboard and hides unauthorized modules", () => {
    const items = visibleNavItems([]);
    expect(items.map((item) => item.label)).toEqual(["Dashboard"]);
  });

  it("adds only modules granted by server permissions", () => {
    const items = visibleNavItems(["patient:read", "organization:read"]);
    expect(items.map((item) => item.id)).toEqual(["DASH-01", "REC-01", "ADM-01"]);
  });

  it("resolves the active module from nested URLs", () => {
    expect(findNavItem("/patients/123")?.id).toBe("REC-01");
    expect(findNavItem("/unknown")).toBeNull();
  });
});
