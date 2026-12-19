import { QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { BrowserRouter } from "react-router-dom";

import { ApiProvider } from "../shared/api/ApiProvider";
import { createQueryClient } from "../shared/api/queryClient";
import { AuthProvider } from "../shared/auth/AuthProvider";

import { AppRoutes } from "./AppRoutes";

export function App(): React.JSX.Element {
  const [client] = useState(createQueryClient);
  return (
    <QueryClientProvider client={client}>
      <ApiProvider>
        <BrowserRouter>
          <AuthProvider>
            <AppRoutes />
          </AuthProvider>
        </BrowserRouter>
      </ApiProvider>
    </QueryClientProvider>
  );
}
