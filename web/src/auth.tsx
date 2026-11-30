import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { Api } from "./api";
import type { Me } from "./types";

interface AuthState {
  api: Api;
  user: Me | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
}

const AuthCtx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [api] = useState(() => new Api());
  const [user, setUser] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!api.token) {
      setLoading(false);
      return;
    }
    api
      .me()
      .then(setUser)
      .catch(() => api.setToken(null))
      .finally(() => setLoading(false));
  }, [api]);

  const login = async (username: string, password: string) => {
    const res = await api.login(username, password);
    api.setToken(res.access_token);
    setUser({ username: res.username, role: res.role });
  };

  const logout = () => {
    api.setToken(null);
    setUser(null);
  };

  return <AuthCtx.Provider value={{ api, user, loading, login, logout }}>{children}</AuthCtx.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthCtx);
  if (!ctx) throw new Error("useAuth outside provider");
  return ctx;
}
