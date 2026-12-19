import { describe, expect, it, vi } from "vitest";

import { ApiClient, ApiError } from "../../../../../packages/api-contract/src";
import { jsonResponse, tokenPair, user } from "../../test/fakes";

import { clearTokens, setTokens } from "../auth/tokens";

describe("generated API client", () => {
  it("surfaces the generic error envelope without leaking input", async () => {
    const fetchFn = vi.fn(async (_input: RequestInfo | URL) =>
      jsonResponse(
        { code: "UNAUTHENTICATED", message: "Invalid credentials", correlation_id: "corr-1" },
        401,
      ),
    );
    const client = new ApiClient({ fetchFn });
    await expect(
      client.login({ username_or_email: "someone", password: "secret" }),
    ).rejects.toMatchObject({ code: "UNAUTHENTICATED", correlationId: "corr-1" });
    expect(fetchFn.mock.calls[0][0]).toContain("/api/v1/auth/login");
  });

  it("refreshes an expired access token once and retries", async () => {
    clearTokens();
    setTokens(tokenPair());
    let meCalls = 0;
    let seenAuthorization = "";
    const fetchFn = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(_input);
      if (url.endsWith("/auth/me")) {
        meCalls += 1;
        seenAuthorization = (init?.headers as Headers).get("Authorization") ?? "";
        return meCalls === 1
          ? jsonResponse({ code: "UNAUTHENTICATED", message: "Expired", correlation_id: "" }, 401)
          : jsonResponse(user());
      }
      if (url.endsWith("/auth/refresh")) return jsonResponse(tokenPair({ access_token: "fresh" }));
      throw new Error(`Unexpected URL ${url}`);
    });
    const onAuthLost = vi.fn();
    let lastAccess = "access-token";
    const client = new ApiClient({
      fetchFn,
      getAccessToken: () => lastAccess,
      getRefreshToken: () => "refresh-token",
      onTokens: (pair) => {
        lastAccess = pair.access_token;
      },
      onAuthLost,
    });
    const result = await client.me();
    expect(result.username).toBe("reception.1");
    expect(seenAuthorization).toBe("Bearer fresh");
    expect(fetchFn).toHaveBeenCalledTimes(3);
    expect(lastAccess).toBe("fresh");
    expect(onAuthLost).not.toHaveBeenCalled();
  });

  it("reports network loss as a safe error", async () => {
    const client = new ApiClient({ fetchFn: vi.fn(async () => { throw new Error("offline"); }) });
    await expect(client.me()).rejects.toBeInstanceOf(ApiError);
  });

  it("clears the local session when refresh fails", async () => {
    const fetchFn = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      return url.endsWith("/auth/refresh")
        ? jsonResponse({ code: "UNAUTHENTICATED", message: "Session ended", correlation_id: "" }, 401)
        : jsonResponse({ code: "UNAUTHENTICATED", message: "Expired", correlation_id: "" }, 401);
    });
    const onAuthLost = vi.fn();
    const client = new ApiClient({
      fetchFn,
      getAccessToken: () => "access",
      getRefreshToken: () => "refresh",
      onAuthLost,
    });
    await expect(client.me()).rejects.toBeInstanceOf(ApiError);
    expect(onAuthLost).toHaveBeenCalled();
  });

  it("does not retry when there is no refresh token", async () => {
    const fetchFn = vi.fn(async (_input: RequestInfo | URL) =>
      jsonResponse({ code: "UNAUTHENTICATED", message: "Expired", correlation_id: "" }, 401),
    );
    const client = new ApiClient({ fetchFn, getAccessToken: () => "access" });
    await expect(client.me()).rejects.toBeInstanceOf(ApiError);
    expect(fetchFn).toHaveBeenCalledTimes(1);
  });

  it("uses a safe default message when an error has no JSON body", async () => {
    const fetchFn = vi.fn(async (_input: RequestInfo | URL) =>
      new Response("gateway error", { status: 502 }),
    );
    const client = new ApiClient({ fetchFn });
    await expect(client.me()).rejects.toMatchObject({
      message: "The request could not be completed",
      code: "UNKNOWN",
    });
  });
});
