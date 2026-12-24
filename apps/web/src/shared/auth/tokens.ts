/** Session-scoped token storage. Tokens never go to localStorage (XSS resilience). */
import type { Schemas } from "../../../../../packages/api-contract/src";

export interface StoredTokens {
  accessToken: string;
  refreshToken: string;
  sessionId: string | null;
  accessExpiresAt: number | null;
  refreshExpiresAt: number | null;
}

const KEY = "ehospital.session";
let memory: StoredTokens | null = null;

function storage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.sessionStorage;
  } catch {
    return null;
  }
}

export function getTokens(): StoredTokens | null {
  if (memory) return memory;
  const raw = storage()?.getItem(KEY);
  if (!raw) return null;
  try {
    const parsed: unknown = JSON.parse(raw);
    if (
      typeof parsed === "object" &&
      parsed !== null &&
      typeof (parsed as StoredTokens).accessToken === "string" &&
      typeof (parsed as StoredTokens).refreshToken === "string"
    ) {
      memory = parsed as StoredTokens;
      return memory;
    }
  } catch {
    clearTokens();
  }
  return null;
}

export function setTokens(pair: Schemas["ehospital__modules__identity__api__schemas__TokenResponse"]): StoredTokens {
  memory = {
    accessToken: pair.access_token,
    refreshToken: pair.refresh_token,
    sessionId: pair.session_id,
    accessExpiresAt: pair.access_expires_at,
    refreshExpiresAt: pair.refresh_expires_at,
  };
  storage()?.setItem(KEY, JSON.stringify(memory));
  return memory;
}

export function clearTokens(): void {
  memory = null;
  storage()?.removeItem(KEY);
}
