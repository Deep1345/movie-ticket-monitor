import { ApiError } from "../api.js";
import { STATUS_LABELS } from "../format.js";

export function StatusBadge({ status }) {
  return <span className={`badge badge-${status}`}>{STATUS_LABELS[status] ?? status}</span>;
}

export function Loading() {
  return <p className="muted">Loading…</p>;
}

export function ErrorMessage({ error }) {
  const text =
    error instanceof ApiError && error.status === 404
      ? "Not found."
      : error?.message || "Something went wrong.";
  return <p className="error">{text}</p>;
}

export function Empty({ children }) {
  return <p className="muted empty">{children}</p>;
}
