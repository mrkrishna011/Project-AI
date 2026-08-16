import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { authApi, tokenStore, apiErrorMessage } from "./api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null); // null while loading, false when logged out
  const [initializing, setInitializing] = useState(true);

  useEffect(() => {
    const token = tokenStore.get();
    if (!token) {
      setUser(false);
      setInitializing(false);
      return;
    }
    authApi
      .me()
      .then((u) => setUser(u))
      .catch(() => {
        tokenStore.clear();
        setUser(false);
      })
      .finally(() => setInitializing(false));
  }, []);

  const login = useCallback(async ({ email, password }) => {
    try {
      const { token, user: u } = await authApi.login({ email, password });
      tokenStore.set(token);
      setUser(u);
      return { ok: true };
    } catch (e) {
      return { ok: false, error: apiErrorMessage(e) };
    }
  }, []);

  const register = useCallback(async ({ email, password, name }) => {
    try {
      const { token, user: u } = await authApi.register({ email, password, name });
      tokenStore.set(token);
      setUser(u);
      return { ok: true };
    } catch (e) {
      return { ok: false, error: apiErrorMessage(e) };
    }
  }, []);

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } catch (_) {
      // ignore
    }
    tokenStore.clear();
    setUser(false);
  }, []);

  const refreshUser = useCallback(async () => {
    try {
      const u = await authApi.me();
      setUser(u);
      return u;
    } catch (e) {
      return null;
    }
  }, []);

  const value = useMemo(() => ({ user, initializing, login, register, logout, refreshUser, setUser }), [user, initializing, login, register, logout, refreshUser]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
