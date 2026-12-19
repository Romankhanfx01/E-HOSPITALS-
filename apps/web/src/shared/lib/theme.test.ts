import { beforeEach, describe, expect, it } from "vitest";

import { applyTheme, readTheme } from "./theme";

describe("theme preference", () => {
  beforeEach(() => {
    window.localStorage.clear();
    delete document.documentElement.dataset.theme;
  });

  it("defaults to system and persists an explicit choice", () => {
    expect(readTheme()).toBe("system");
    applyTheme("dark");
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(readTheme()).toBe("dark");
    applyTheme("light");
    expect(document.documentElement.dataset.theme).toBe("light");
  });

  it("ignores invalid stored values", () => {
    window.localStorage.setItem("ehospital.theme", "neon");
    expect(readTheme()).toBe("system");
  });
});
