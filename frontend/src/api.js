// Tiny wrapper around fetch for the Django API. Same origin (via the Vite proxy), so the
// session cookie is sent automatically.

// Every API error has the body {"error": {"code", "message", "fields"}} (backend core/exceptions.py).
// ApiError keeps the status and those three parts, so pages can react to them.
export class ApiError extends Error {
  constructor(status, body) {
    const error = body?.error || {};
    super(error.message || `Request failed (${status})`);
    this.status = status;
    this.code = error.code || "unknown";
    this.fields = error.fields || {};
    this.body = body;
  }
}

export async function apiGet(path) {
  const response = await fetch(path, {
    credentials: "same-origin",
    headers: { Accept: "application/json" },
  });
  const body = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, body);
  return body;
}

// Follows the paginated "next" links and returns every row.
export async function apiGetAll(path) {
  const rows = [];
  let url = path;
  while (url) {
    const page = await apiGet(url);
    rows.push(...page.results);
    url = page.next ? toRelative(page.next) : null;
  }
  return rows;
}

// "http://host/api/x/?page=2" -> "/api/x/?page=2", so requests always go through our own origin.
export function toRelative(url) {
  const parsed = new URL(url, window.location.origin);
  return parsed.pathname + parsed.search;
}

// { city: "pune", date: "" } -> "?city=pune" (empty values are left out)
export function query(params) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") search.set(key, value);
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

// --- Writes (POST, PATCH, DELETE) -------------------------------------------------------------------------------
// Django requires the csrftoken cookie's value in an X-CSRFToken header on every write.

function getCookie(name) {
  const match = document.cookie.split("; ").find((part) => part.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.split("=")[1]) : null;
}

async function csrfToken() {
  if (!getCookie("csrftoken")) await apiGet("/api/auth/csrf/");
  return getCookie("csrftoken");
}

// Sends a request that changes data (POST, PATCH, DELETE) with the CSRF token.
async function apiSend(method, path, data) {
  const response = await fetch(path, {
    method,
    credentials: "same-origin",
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
      // Read fresh every time: Django issues a new token after login.
      "X-CSRFToken": await csrfToken(),
    },
    body: data === undefined ? undefined : JSON.stringify(data),
  });
  // 204 No Content (e.g. after DELETE) has no body to read.
  const body = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, body);
  return body;
}

export const apiPost = (path, data) => apiSend("POST", path, data);
export const apiPatch = (path, data) => apiSend("PATCH", path, data);
export const apiDelete = (path) => apiSend("DELETE", path);
