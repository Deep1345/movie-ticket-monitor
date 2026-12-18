import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { Navigate, useLocation } from "react-router";

import { apiGet, apiPost } from "./api.js";
import { Loading } from "./components/Status.jsx";

const AuthContext = createContext(null);

// Holds the current user for the whole app. user: undefined = still checking, null = logged out.
export function AuthProvider({ children }) {
  const [user, setUser] = useState(undefined);

  useEffect(() => {
    // 401 means logged out. Any other error (backend down) is also treated as logged out.
    apiGet("/api/auth/me/").then(setUser, () => setUser(null));
  }, []);

  const login = useCallback(async (username, password) => {
    setUser(await apiPost("/api/auth/login/", { username, password }));
  }, []);

  const register = useCallback(async (fields) => {
    setUser(await apiPost("/api/auth/register/", fields));
  }, []);

  const logout = useCallback(async () => {
    await apiPost("/api/auth/logout/");
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading: user === undefined, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}

// Wrap a page in <RequireAuth> to send logged-out visitors to /login?next=<this page>.
export function RequireAuth({ children }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <Loading />;
  if (!user) {
    const next = location.pathname + location.search;
    return <Navigate to={`/login?next=${encodeURIComponent(next)}`} replace />;
  }
  return children;
}
