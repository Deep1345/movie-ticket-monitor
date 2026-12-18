import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Where Django runs. Overridable for Docker later: BACKEND_URL=http://backend:8000 npm run dev
const backend = process.env.BACKEND_URL || "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // The browser only ever talks to this dev server. Requests to /api and /ws are forwarded to
    // Django, so UI and API share one origin and the session cookie + CSRF work without CORS.
    // changeOrigin: false keeps the browser's Host header (localhost:5173). Django's CSRF check
    // compares it with the Origin header, so rewriting it to the backend's host would reject POSTs.
    proxy: {
      "/api": { target: backend, changeOrigin: false },
      "/ws": { target: backend.replace(/^http/, "ws"), ws: true, changeOrigin: false },
    },
  },
});
