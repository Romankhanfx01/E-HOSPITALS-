import { createContext, useContext, type ReactNode } from "react";

import { ApiClient } from "../../../../../packages/api-contract/src";
import { api } from "./client";

const ApiContext = createContext<ApiClient>(api);

export function ApiProvider({
  client = api,
  children,
}: {
  client?: ApiClient;
  children: ReactNode;
}): React.JSX.Element {
  return <ApiContext.Provider value={client}>{children}</ApiContext.Provider>;
}

export function useApi(): ApiClient {
  return useContext(ApiContext);
}
