/** TanStack Query-backed session state for the whole application. */
import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import type { Schemas } from "../../../../../packages/api-contract/src";
import { useApi } from "../api/ApiProvider";
import { queryKeys } from "../api/queryClient";
import { clearTokens, getTokens, setTokens } from "../auth/tokens";
import { ApiError } from "../api/client";

export type SessionStatus = "loading" | "authenticated" | "unauthenticated";

export interface AuthContextValue {
  status: SessionStatus;
  user: Schemas["UserResponse"] | null;
  error: string | null;
  login: (input: {
    username_or_email: string;
    password: string;
    totp_code?: string | null;
  }) => Promise<Schemas["ehospital__modules__identity__api__schemas__TokenResponse"]>;
  changePassword: (currentPassword: string, newPassword: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshMe: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }): React.JSX.Element {
  const api = useApi();
  const queryClient: QueryClient = useQueryClient();
  const [hasToken, setHasToken] = useState(() => getTokens() !== null);

  const me = useQuery({
    queryKey: queryKeys.me,
    queryFn: () => api.me(),
    enabled: hasToken,
    retry: false,
  });

  const status: SessionStatus = me.isPending && hasToken
    ? "loading"
    : me.data
      ? "authenticated"
      : "unauthenticated";

  const loginMutation = useMutation({
    mutationFn: (input: { username_or_email: string; password: string; totp_code?: string | null }) =>
      api.login(input),
  });
  const changeMutation = useMutation({
    mutationFn: (input: { current_password: string; new_password: string }) =>
      api.changePassword(input),
  });
  const logoutMutation = useMutation({ mutationFn: () => api.logout() });

  useEffect(() => {
    if (me.error instanceof ApiError && me.error.status === 401) {
      clearTokens();
      setHasToken(false);
    }
  }, [me.error]);

  const login = useCallback(
    async (input: { username_or_email: string; password: string; totp_code?: string | null }) => {
      const pair = await loginMutation.mutateAsync(input);
      setTokens(pair);
      setHasToken(true);
      await queryClient.invalidateQueries({ queryKey: queryKeys.me });
      await me.refetch();
      return pair;
    },
    [loginMutation, queryClient, me],
  );

  const refreshMe = useCallback(async () => {
    await queryClient.invalidateQueries({ queryKey: queryKeys.me });
  }, [queryClient]);

  const changePassword = useCallback(
    async (currentPassword: string, newPassword: string) => {
      await changeMutation.mutateAsync({
        current_password: currentPassword,
        new_password: newPassword,
      });
      await refreshMe();
    },
    [changeMutation, refreshMe],
  );

  const logout = useCallback(async () => {
    try {
      await logoutMutation.mutateAsync();
    } catch {
      // Clearing the local session must never depend on network success.
    }
    clearTokens();
    setHasToken(false);
    queryClient.setQueryData(queryKeys.me, null);
    queryClient.clear();
  }, [logoutMutation, queryClient]);

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      user: me.data ?? null,
      error: me.error instanceof Error ? me.error.message : null,
      login,
      changePassword,
      logout,
      refreshMe,
    }),
    [status, me.data, me.error, login, changePassword, logout, refreshMe],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}
