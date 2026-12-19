import { ApiError } from "../api.js";
import { STATUS_LABELS } from "../format.js";

export function StatusBadge({ status }) {
  return (
    <span className={`status-badge status-${status}`}>
      <span className="dot" />
      {STATUS_LABELS[status] ?? status}
    </span>
  );
}

export function StatusLegend() {
  return (
    <div className="legend" aria-label="Status legend">
      {Object.keys(STATUS_LABELS).map((status) => (
        <StatusBadge key={status} status={status} />
      ))}
    </div>
  );
}

export function Loading() {
  return <div className="spinner" role="status" aria-label="Loading" />;
}

export function PosterGridSkeleton({ count = 8 }) {
  return (
    <div className="poster-grid" aria-hidden="true">
      {Array.from({ length: count }, (_, index) => (
        <div key={index} className="movie-card">
          <div className="skeleton skeleton-poster" />
          <div className="skeleton skeleton-line" />
          <div className="skeleton skeleton-line short" />
        </div>
      ))}
    </div>
  );
}

export function RowsSkeleton({ count = 3 }) {
  return (
    <div aria-hidden="true">
      {Array.from({ length: count }, (_, index) => (
        <div key={index} className="skeleton skeleton-row" />
      ))}
    </div>
  );
}

export function ErrorMessage({ error }) {
  const text =
    error instanceof ApiError && error.status === 404
      ? "We couldn't find that."
      : error?.message || "Something went wrong.";
  return (
    <div className="notice notice-error" role="alert">
      <strong>Oops.</strong> {text}
    </div>
  );
}

export function Empty({ icon = "🎞️", title, children }) {
  return (
    <div className="empty-state">
      <div className="empty-icon">{icon}</div>
      {title && <h3>{title}</h3>}
      {children && <p className="muted">{children}</p>}
    </div>
  );
}
