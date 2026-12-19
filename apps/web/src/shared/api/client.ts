/** Single API client instance, wired to the session token store. */
import { ApiClient } from "../../../../../packages/api-contract/src";

import { clearTokens, getTokens, setTokens } from "../auth/tokens";

export const api = new ApiClient({
  getAccessToken: () => getTokens()?.accessToken ?? null,
  getRefreshToken: () => getTokens()?.refreshToken ?? null,
  onTokens: setTokens,
  onAuthLost: clearTokens,
});

export { ApiError } from "../../../../../packages/api-contract/src";
export type { Schemas } from "../../../../../packages/api-contract/src";
