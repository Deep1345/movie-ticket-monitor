import { createContext, useCallback, useContext, useEffect, useState } from "react";

import { apiGet } from "./api.js";
import { useAuth } from "./auth.jsx";

// The number of unread alerts, shared by the header badge and the Alerts page.
//
// It is fetched from GET /api/notifications/unread-count/ every 15 seconds while someone is signed
// in, and right away when the tab becomes visible again. Hidden tabs don't poll, so a forgotten
// tab costs the server nothing. (Day 20 replaces polling with a WebSocket push.)
const POLL_MS = 15000;

const UnreadContext = createContext({ count: 0, refresh: () => {}, setCount: () => {} });

export function UnreadProvider({ children }) {
  const { user } = useAuth();
  const [count, setCount] = useState(0);

  const refresh = useCallback(async () => {
    try {
      const { unread } = await apiGet("/api/notifications/unread-count/");
      setCount(unread);
    } catch {
      // Offline or signed out in another tab: keep the last number; the next poll tries again.
    }
  }, []);

  useEffect(() => {
    // Logged out, or a theatre manager (they have no watchlists, so never any alerts): no polling.
    if (!user || user.is_theatre_manager) {
      setCount(0);
      return undefined;
    }
    refresh();
    const timer = setInterval(() => document.visibilityState === "visible" && refresh(), POLL_MS);
    const onVisible = () => document.visibilityState === "visible" && refresh();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [user, refresh]);

  return <UnreadContext.Provider value={{ count, refresh, setCount }}>{children}</UnreadContext.Provider>;
}

export const useUnread = () => useContext(UnreadContext);
