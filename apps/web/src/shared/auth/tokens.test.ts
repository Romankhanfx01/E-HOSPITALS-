import { beforeEach, describe, expect, it } from "vitest";

import { tokenPair } from "../../test/fakes";

import { clearTokens, getTokens, setTokens } from "./tokens";

describe("session token store", () => {
  beforeEach(() => clearTokens());

  it("stores only the session-scoped pair and clears it on demand", () => {
    setTokens(tokenPair());
    expect(getTokens()?.accessToken).toBe("access-token");
    expect(getTokens()?.refreshToken).toBe("refresh-token");
    expect(window.localStorage.getItem("ehospital.session")).toBeNull();
    clearTokens();
    expect(getTokens()).toBeNull();
  });

  it("discards a corrupt stored session", () => {
    window.sessionStorage.setItem("ehospital.session", "{not-json");
    expect(getTokens()).toBeNull();
    expect(window.sessionStorage.getItem("ehospital.session")).toBeNull();
  });
});
