import { QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";

import type { ApiClient } from "../../../../packages/api-contract/src";
import { ApiProvider } from "../shared/api/ApiProvider";
import { createQueryClient } from "../shared/api/queryClient";
import { AuthProvider } from "../shared/auth/AuthProvider";

/** Render any subtree with the same providers the real app uses. */
export function renderWithProviders({
  client,
  children,
  path = "/",
}: {
  client: ApiClient;
  children: ReactNode;
  path?: string;
}) {
  return render(
    <QueryClientProvider client={createQueryClient()}>
      <ApiProvider client={client}>
        <MemoryRouter initialEntries={[path]}>
          <AuthProvider>{children}</AuthProvider>
        </MemoryRouter>
      </ApiProvider>
    </QueryClientProvider>,
  );
}

export function renderAuthProviders({
  client,
  children,
  path = "/",
}: {
  client: ApiClient;
  children: ReactNode;
  path?: string;
}) {
  return render(
    <QueryClientProvider client={createQueryClient()}>
      <ApiProvider client={client}>
        <MemoryRouter initialEntries={[path]}>
          <AuthProvider>{children}</AuthProvider>
        </MemoryRouter>
      </ApiProvider>
    </QueryClientProvider>,
  );
}
