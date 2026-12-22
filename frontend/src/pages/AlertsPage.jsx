import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { apiGet, apiPost, query, toRelative } from "../api.js";
import { FieldErrors, errorsFrom } from "../components/FormErrors.jsx";
import { BellIcon, CheckIcon } from "../components/Icons.jsx";
import { Empty, ErrorMessage, RowsSkeleton } from "../components/Status.jsx";
import { formatLabel, timeAgo } from "../format.js";
import { useUnread } from "../unread.jsx";

// Alerts (/alerts, login required): your notifications, newest first.
// ?unread=true shows only unread ones. Unread alerts are highlighted; they can be marked read one
// at a time or all at once, and the header badge follows straight away.
export default function AlertsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const onlyUnread = searchParams.get("unread") === "true";
  const { count: unreadCount, refresh: refreshCount, setCount } = useUnread();

  const [items, setItems] = useState([]);
  const [next, setNext] = useState(null); // the next page's URL, or null on the last page
  const [state, setState] = useState({ loading: true, error: null });
  const [actionError, setActionError] = useState(null);

  // Load the first page (again). Called on open, on switching tabs, and when new alerts arrive.
  const loadFirstPage = useCallback(async () => {
    setState((previous) => ({ ...previous, loading: true, error: null }));
    try {
      const page = await apiGet(`/api/notifications/${query({ unread: onlyUnread ? "true" : "" })}`);
      setItems(page.results);
      setNext(page.next ? toRelative(page.next) : null);
      setState({ loading: false, error: null });
    } catch (error) {
      setState({ loading: false, error });
    }
  }, [onlyUnread]);

  useEffect(() => {
    loadFirstPage();
  }, [loadFirstPage]);

  // The badge's poll found MORE unread alerts than before: new ones arrived, so show them.
  // (A smaller count just means we marked some read here; nothing to reload.)
  const lastCount = useRef(unreadCount);
  useEffect(() => {
    if (unreadCount > lastCount.current) loadFirstPage();
    lastCount.current = unreadCount;
  }, [unreadCount, loadFirstPage]);

  async function loadMore() {
    try {
      const page = await apiGet(next);
      // New alerts may have pushed older ones onto this page: skip any we already show.
      setItems((previous) => {
        const known = new Set(previous.map((item) => item.id));
        return [...previous, ...page.results.filter((item) => !known.has(item.id))];
      });
      setNext(page.next ? toRelative(page.next) : null);
    } catch (error) {
      setActionError(error);
    }
  }

  async function markRead(id) {
    setActionError(null);
    try {
      const updated = await apiPost(`/api/notifications/${id}/read/`);
      setItems((previous) =>
        onlyUnread ? previous.filter((item) => item.id !== id) : previous.map((item) => (item.id === id ? updated : item)),
      );
      setCount((n) => Math.max(0, n - 1));
    } catch (error) {
      setActionError(error);
    }
  }

  async function markAllRead() {
    setActionError(null);
    try {
      await apiPost("/api/notifications/read-all/");
      setItems((previous) => (onlyUnread ? [] : previous.map((item) => ({ ...item, is_read: true }))));
      setCount(0);
      refreshCount();
    } catch (error) {
      setActionError(error);
    }
  }

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Alerts</h1>
          <p className="muted">Changes to shows that match your watchlists.</p>
        </div>
        <button type="button" className="button button-ghost" onClick={markAllRead} disabled={unreadCount === 0}>
          <CheckIcon size={16} /> Mark all as read
        </button>
      </div>

      <div className="tabs" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={!onlyUnread}
          className={onlyUnread ? "tab" : "tab active"}
          onClick={() => setSearchParams({})}
        >
          All
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={onlyUnread}
          className={onlyUnread ? "tab active" : "tab"}
          onClick={() => setSearchParams({ unread: "true" })}
        >
          Unread {unreadCount > 0 && <span className="count-pill">{unreadCount}</span>}
        </button>
      </div>

      {actionError && <FieldErrors messages={errorsFrom(actionError)._form} />}
      {state.loading && items.length === 0 && <RowsSkeleton />}
      {state.error && <ErrorMessage error={state.error} />}
      {!state.loading && !state.error && items.length === 0 && (
        <Empty icon={BellIcon} title={onlyUnread ? "You're all caught up" : "No alerts yet"}>
          {onlyUnread ? (
            "There are no unread alerts."
          ) : (
            <>
              Alerts appear here when shows matching your <Link to="/watchlists">watchlists</Link> change.
            </>
          )}
        </Empty>
      )}

      <ul className="alert-list">
        {items.map((item) => (
          <AlertItem key={item.id} item={item} onRead={() => markRead(item.id)} />
        ))}
      </ul>

      {next && (
        <div className="load-more">
          <button type="button" className="button button-ghost" onClick={loadMore}>
            Load older alerts
          </button>
        </div>
      )}
    </>
  );
}

function AlertItem({ item, onRead }) {
  const { event } = item;
  const showLink = event.movie ? `/movies/${event.movie.id}${query({ city: event.city.slug })}` : null;
  return (
    <li className={item.is_read ? "alert-item" : "alert-item unread"}>
      <span className={`alert-marker type-${event.type}`} aria-hidden="true" />
      <div className="alert-body">
        <div className="alert-top">
          <span className="alert-type">{event.type_label}</span>
          {!item.is_read && <span className="sr-only">(unread)</span>}
          <time className="muted small" dateTime={item.created_at} title={new Date(item.created_at).toLocaleString("en-IN")}>
            {timeAgo(item.created_at)}
          </time>
        </div>
        <p className="alert-message">{item.message}</p>
        <div className="alert-meta muted small">
          {event.showtime && <span>{formatLabel(event.showtime.format)}</span>}
          {event.showtime && event.type === "seats_available" && <span>{event.showtime.seats_left} seats left now</span>}
        </div>
      </div>
      <div className="alert-actions">
        {showLink && (
          <Link to={showLink} className="button button-ghost button-small" onClick={item.is_read ? undefined : onRead}>
            See shows
          </Link>
        )}
        {!item.is_read && (
          <button type="button" className="button button-ghost button-small" onClick={onRead}>
            Mark as read
          </button>
        )}
      </div>
    </li>
  );
}
