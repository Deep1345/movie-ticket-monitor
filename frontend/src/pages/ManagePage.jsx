import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router";

import { apiGet, apiPatch, apiPost, query } from "../api.js";
import { useAuth } from "../auth.jsx";
import { DateChips, useParamSetter } from "../components/Filters.jsx";
import { errorsFrom, FieldErrors } from "../components/FormErrors.jsx";
import { BellIcon, BuildingIcon, CheckIcon, PencilIcon, PinIcon, PlusIcon, TicketIcon, XIcon } from "../components/Icons.jsx";
import Poster from "../components/Poster.jsx";
import { Empty, ErrorMessage, RowsSkeleton } from "../components/Status.jsx";
import {
  dayKey,
  eventTypeLabel,
  formatDay,
  formatLabel,
  formatPrice,
  FORMATS,
  formatTime,
  groupBy,
  STATUS_LABELS,
  todayKey,
} from "../format.js";
import { useApi } from "../useApi.js";

// /manage: a theatre manager's shows. Every change goes through the same alert logic as the
// provider, so marking a show "Sold out" here alerts the users whose watchlists match it.
// There is no delete: a show that shouldn't happen is cancelled, which tells the people watching it.
export default function ManagePage() {
  const { user } = useAuth();
  if (!user.is_theatre_manager) {
    return (
      <Empty icon={BuildingIcon} title="For theatre managers">
        This page is for people who manage a theatre.
      </Empty>
    );
  }
  return <ManageShows />;
}

// The status tiles at the top double as filters.
const FILTERS = [
  { value: "", label: "All shows" },
  { value: "available", label: "Available" },
  { value: "filling_fast", label: "Filling fast" },
  { value: "sold_out", label: "Sold out" },
  { value: "cancelled", label: "Cancelled" },
];

function ManageShows() {
  const [searchParams, setSearchParams] = useSearchParams();
  const setParam = useParamSetter(searchParams, setSearchParams);
  const date = searchParams.get("date") || "";
  const statusFilter = searchParams.get("status") || "";

  // Bumped after every change, to reload the lists.
  const [version, setVersion] = useState(0);
  // The message about the last change, shown as a toast.
  const [toast, setToast] = useState(null);
  const [adding, setAdding] = useState(false);

  const theatres = useApi(() => apiGet("/api/manage/theatres/"), [version]);
  const theatreId = searchParams.get("theatre") || String(theatres.data?.[0]?.id ?? "");
  const theatre = theatres.data?.find((t) => String(t.id) === theatreId);

  const shows = useApi(
    () => (theatreId ? apiGet(`/api/manage/showtimes/${query({ theatre: theatreId, date })}`) : Promise.resolve(null)),
    [theatreId, date, version],
  );

  const counts = useMemo(() => {
    const result = { "": shows.data?.length ?? 0 };
    for (const show of shows.data ?? []) result[show.status] = (result[show.status] ?? 0) + 1;
    return result;
  }, [shows.data]);
  const visible = (shows.data ?? []).filter((s) => !statusFilter || s.status === statusFilter);

  function done(message) {
    setToast({ ...message, id: Date.now() });
    setVersion((v) => v + 1);
  }

  if (theatres.error) return <ErrorMessage error={theatres.error} />;

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Manage shows</h1>
          <p className="muted">Changes here alert everyone whose watchlist matches the show, in the app and on Telegram.</p>
        </div>
        {!adding && theatre && (
          <button type="button" className="button" onClick={() => setAdding(true)}>
            <PlusIcon size={16} /> Add show
          </button>
        )}
      </div>

      {theatres.data && theatres.data.length > 1 && (
        <div className="tabs manage-theatre-tabs" role="tablist" aria-label="Your theatres">
          {theatres.data.map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={String(t.id) === theatreId}
              className={String(t.id) === theatreId ? "tab active" : "tab"}
              onClick={() => {
                setAdding(false);
                setParam("theatre")(String(t.id));
              }}
            >
              {t.name}
            </button>
          ))}
        </div>
      )}

      {theatre && (
        <div className="manage-theatre">
          <span className="manage-theatre-icon">
            <BuildingIcon size={20} />
          </span>
          <div>
            <div className="manage-theatre-name">{theatre.name}</div>
            <div className="muted small">
              <PinIcon size={13} /> {theatre.area}, {theatre.city} · {theatre.upcoming_shows} upcoming shows
            </div>
          </div>
        </div>
      )}

      {adding && theatre && (
        <AddShowForm
          theatre={theatre}
          initialDate={date || todayKey()}
          onCancel={() => setAdding(false)}
          onAdded={(result) => {
            setAdding(false);
            done(describeResult("Show added", result));
          }}
        />
      )}

      <DateChips value={date} onChange={setParam("date")} />

      <div className="manage-stats" role="group" aria-label="Filter by status">
        {FILTERS.map((f) => (
          <button
            key={f.value || "all"}
            type="button"
            className={`manage-stat status-${f.value || "all"}${statusFilter === f.value ? " active" : ""}`}
            aria-pressed={statusFilter === f.value}
            onClick={() => setParam("status")(f.value)}
          >
            <span className="manage-stat-value">{counts[f.value] ?? 0}</span>
            <span className="manage-stat-label">
              {f.value && <span className="dot" />}
              {f.label}
            </span>
          </button>
        ))}
      </div>

      {shows.loading && !shows.data && <RowsSkeleton />}
      {shows.error && <ErrorMessage error={shows.error} />}
      {shows.data && visible.length === 0 && (
        <Empty icon={TicketIcon} title={statusFilter ? `No ${STATUS_LABELS[statusFilter].toLowerCase()} shows` : "No upcoming shows"}>
          {statusFilter ? "Try another filter or date." : "Pick another date, or add a show."}
        </Empty>
      )}
      {visible.length > 0 &&
        groupBy(visible, (s) => dayKey(s.start_time)).map(([day, dayShows]) => (
          <section key={day} className="day-section">
            <h2 className="day-title">
              {formatDay(day)} <span className="muted small">{dayShows.length} shows</span>
            </h2>
            <div className="manage-list">
              {dayShows.map((show) => (
                <ShowRow key={show.id} show={show} onDone={done} />
              ))}
            </div>
          </section>
        ))}

      {toast && <Toast key={toast.id} toast={toast} onClose={() => setToast(null)} />}
    </>
  );
}

// A message in the corner after each change. It goes away by itself after a few seconds.
function Toast({ toast, onClose }) {
  useEffect(() => {
    const timer = setTimeout(onClose, 7000);
    return () => clearTimeout(timer);
  }, [onClose]);
  return (
    <div className="toast" role="status">
      <span className="toast-icon">
        <CheckIcon size={16} />
      </span>
      <div>
        <div className="toast-title">{toast.title}</div>
        <div className="toast-text">{toast.text}</div>
      </div>
      <button type="button" className="toast-close" onClick={onClose} aria-label="Dismiss">
        <XIcon size={15} />
      </button>
    </div>
  );
}

// What a change did, for the toast: e.g. "Marked sold out" / "Sold out alert sent to 3 people."
function describeResult(title, result) {
  const { events, notifications } = result.alerts;
  if (events.length === 0) return { title, text: "This change doesn't send alerts." };
  const types = events.map(eventTypeLabel).join(" and ");
  if (notifications === 0) return { title, text: `No watchlist matches this show, so nobody was alerted.` };
  const people = notifications === 1 ? "1 person" : `${notifications} people`;
  return { title, text: `"${types}" alert sent to ${people}.` };
}

const ACTION_TITLES = {
  available: "Back on sale",
  filling_fast: "Marked filling fast",
  sold_out: "Marked sold out",
  cancelled: "Show cancelled",
};

// The three bookable states, as a segmented control.
const STATUS_STEPS = ["available", "filling_fast", "sold_out"];

// One show. The segmented control sets its status; "Edit" and "Cancel show" open small forms.
function ShowRow({ show, onDone }) {
  // null | { kind: "reopen", status } | { kind: "edit" } | { kind: "cancel" }
  const [panel, setPanel] = useState(null);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState({});

  // A new copy of the show arrives after every change: close forms, enable buttons.
  useEffect(() => {
    setPanel(null);
    setBusy(false);
    setErrors({});
  }, [show]);

  async function run(request, describe) {
    setBusy(true);
    setErrors({});
    try {
      onDone(describe(await request()));
    } catch (error) {
      setErrors(errorsFrom(error));
      setBusy(false);
    }
  }

  const setStatus = (status, extra = {}) =>
    run(
      () => apiPost(`/api/manage/showtimes/${show.id}/status/`, { status, ...extra }),
      (result) => describeResult(ACTION_TITLES[status], result),
    );

  function choose(status) {
    if (status === show.status) return;
    // A sold-out show has 0 seats: ask how many are on sale again first.
    if (show.status === "sold_out") setPanel({ kind: "reopen", status });
    else setStatus(status);
  }

  const cancelled = show.status === "cancelled";
  const movie = show.movie;

  return (
    <article className={`manage-show${cancelled ? " cancelled" : ""}`}>
      <div className="manage-show-main">
        <div className="manage-show-when">
          <span className="manage-show-time">{formatTime(show.start_time)}</span>
          {show.screen_name && <span className="manage-show-screen">{show.screen_name}</span>}
        </div>

        <div className="manage-show-movie">
          <Poster title={movie.title} certificate={movie.certificate} src={movie.poster_url} size="sm" />
          <div className="manage-show-info">
            <h3>{movie.title}</h3>
            <p className="muted small">
              {[formatLabel(show.format), show.language, formatPrice(show.price)].join(" · ")}
            </p>
          </div>
        </div>

        <div className="manage-show-figures">
          <span className={!cancelled && show.seats_left <= 20 ? "seats low" : "seats"}>
            {cancelled ? "—" : show.seats_left}
            <small>seats left</small>
          </span>
          <span className="alerts-sent" title="Alerts people received about this show">
            <BellIcon size={13} /> {show.alerts_sent}
          </span>
        </div>

        <div className="manage-show-controls">
          {cancelled ? (
            <span className="manage-cancelled-label">Cancelled</span>
          ) : (
            <>
              <div className="segmented" role="group" aria-label="Status">
                {STATUS_STEPS.map((status) => (
                  <button
                    key={status}
                    type="button"
                    className={`segment status-${status}${show.status === status ? " active" : ""}`}
                    aria-pressed={show.status === status}
                    disabled={busy}
                    onClick={() => choose(status)}
                  >
                    {STATUS_LABELS[status]}
                  </button>
                ))}
              </div>
              <div className="manage-show-more">
                {show.status !== "sold_out" && (
                  <button
                    type="button"
                    className="icon-button"
                    disabled={busy}
                    onClick={() => setPanel({ kind: "edit" })}
                    aria-label="Edit price, seats or screen"
                    title="Edit price, seats or screen"
                  >
                    <PencilIcon size={15} />
                  </button>
                )}
                <button
                  type="button"
                  className="icon-button danger"
                  disabled={busy}
                  onClick={() => setPanel({ kind: "cancel" })}
                  aria-label="Cancel show"
                  title="Cancel show"
                >
                  <XIcon size={16} />
                </button>
              </div>
            </>
          )}
        </div>
      </div>

      <FieldErrors messages={errors._form} />
      <FieldErrors messages={errors.status} />

      {panel?.kind === "reopen" && (
        <ReopenForm
          status={panel.status}
          busy={busy}
          errors={errors}
          onBack={() => setPanel(null)}
          onSubmit={(seats) => setStatus(panel.status, { seats_left: seats })}
        />
      )}
      {panel?.kind === "edit" && (
        <EditForm
          show={show}
          busy={busy}
          errors={errors}
          onBack={() => setPanel(null)}
          onSubmit={(changes) =>
            run(
              () => apiPatch(`/api/manage/showtimes/${show.id}/`, changes),
              (result) => describeResult("Changes saved", result),
            )
          }
        />
      )}
      {panel?.kind === "cancel" && (
        <div className="manage-inline manage-inline-danger">
          <div>
            <strong>Cancel this show?</strong>
            <p className="muted small">
              Everyone whose watchlist matches it gets a "Cancelled" alert. A cancelled show can't be changed again.
            </p>
          </div>
          <div className="manage-inline-actions">
            <button type="button" className="button button-ghost button-small" onClick={() => setPanel(null)} disabled={busy}>
              Keep show
            </button>
            <button type="button" className="button button-small button-danger" onClick={() => setStatus("cancelled")} disabled={busy}>
              Cancel show
            </button>
          </div>
        </div>
      )}
    </article>
  );
}

function ReopenForm({ status, busy, errors, onBack, onSubmit }) {
  const [seats, setSeats] = useState("20");
  return (
    <form
      className="manage-inline"
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit(Number(seats));
      }}
    >
      <div>
        <strong>Put seats back on sale</strong>
        <p className="muted small">
          The show becomes {STATUS_LABELS[status].toLowerCase()}, and people watching it get a "Seats available again" alert.
        </p>
      </div>
      <div className="manage-inline-row">
        <label className="field">
          Seats on sale
          <input type="number" min="1" max="1000" value={seats} onChange={(e) => setSeats(e.target.value)} autoFocus />
          <FieldErrors messages={errors.seats_left} />
        </label>
        <div className="manage-inline-actions">
          <button type="button" className="button button-ghost button-small" onClick={onBack} disabled={busy}>
            Back
          </button>
          <button type="submit" className="button button-small" disabled={busy}>
            Reopen
          </button>
        </div>
      </div>
    </form>
  );
}

function EditForm({ show, busy, errors, onBack, onSubmit }) {
  const [form, setForm] = useState({
    price: String(Number(show.price)),
    seats_left: String(show.seats_left),
    screen_name: show.screen_name,
  });
  const update = (field) => (event) => setForm((previous) => ({ ...previous, [field]: event.target.value }));

  function submit(event) {
    event.preventDefault();
    // Only send what changed.
    const changes = {};
    if (Number(form.price) !== Number(show.price)) changes.price = form.price;
    if (Number(form.seats_left) !== show.seats_left) changes.seats_left = Number(form.seats_left);
    if (form.screen_name !== show.screen_name) changes.screen_name = form.screen_name;
    if (Object.keys(changes).length === 0) return onBack();
    onSubmit(changes);
  }

  return (
    <form className="manage-inline" onSubmit={submit}>
      <div>
        <strong>Edit show</strong>
        <p className="muted small">Price, seats and screen changes don't send alerts.</p>
      </div>
      <div className="manage-inline-row">
        <label className="field">
          Price (₹)
          <input type="number" min="1" max="5000" step="1" value={form.price} onChange={update("price")} />
          <FieldErrors messages={errors.price} />
        </label>
        <label className="field">
          Seats left
          <input type="number" min="1" max="1000" value={form.seats_left} onChange={update("seats_left")} />
          <FieldErrors messages={errors.seats_left} />
        </label>
        <label className="field">
          Screen
          <input value={form.screen_name} onChange={update("screen_name")} maxLength={50} />
          <FieldErrors messages={errors.screen_name} />
        </label>
        <div className="manage-inline-actions">
          <button type="button" className="button button-ghost button-small" onClick={onBack} disabled={busy}>
            Back
          </button>
          <button type="submit" className="button button-small" disabled={busy}>
            Save
          </button>
        </div>
      </div>
    </form>
  );
}

function AddShowForm({ theatre, initialDate, onCancel, onAdded }) {
  const movies = useApi(() => apiGet("/api/manage/movies/"), []);
  const [form, setForm] = useState({
    movie: "",
    date: initialDate,
    time: "19:00",
    format: "2D",
    language: "",
    price: "300",
    seats_left: "150",
    screen_name: theatre.screens[0] ?? "",
  });
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);
  const update = (field) => (event) => setForm((previous) => ({ ...previous, [field]: event.target.value }));
  const movie = movies.data?.find((m) => String(m.id) === form.movie);

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setErrors({});
    try {
      const result = await apiPost("/api/manage/showtimes/", {
        theatre: theatre.id,
        movie: form.movie || null,
        // The manager types Indian time; send it with its offset so the server stores it right.
        start_time: form.date && form.time ? `${form.date}T${form.time}:00+05:30` : null,
        format: form.format,
        language: form.language,
        price: form.price,
        seats_left: form.seats_left === "" ? null : Number(form.seats_left),
        screen_name: form.screen_name,
      });
      onAdded(result);
    } catch (error) {
      setErrors(errorsFrom(error));
      setBusy(false);
    }
  }

  return (
    <form className="manage-panel" onSubmit={submit} noValidate>
      <div className="manage-panel-head">
        <div>
          <h2>Add a show</h2>
          <p className="muted small">
            At {theatre.name}. People watching this city, movie or theatre get a "New showtime" alert.
          </p>
        </div>
        <button type="button" className="icon-button" onClick={onCancel} aria-label="Close">
          <XIcon size={16} />
        </button>
      </div>
      <FieldErrors messages={errors._form} />

      <div className="manage-panel-body">
        <div className="manage-panel-preview">
          <Poster title={movie?.title ?? "Choose a movie"} certificate={movie?.certificate} src={movie?.poster_url} size="md" />
          {movie && (
            <p className="muted small">
              {movie.certificate} · {movie.language} · {Math.floor(movie.runtime_minutes / 60)}h {movie.runtime_minutes % 60}m
            </p>
          )}
        </div>
        <div className="form-grid">
          <label className="field field-wide">
            Movie
            <select value={form.movie} onChange={update("movie")}>
              <option value="">Choose a movie…</option>
              {movies.data?.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.title}
                </option>
              ))}
            </select>
            <FieldErrors messages={errors.movie} />
          </label>
          <label className="field">
            Date
            <input type="date" value={form.date} min={todayKey()} onChange={update("date")} />
          </label>
          <label className="field">
            Start time (India)
            <input type="time" value={form.time} onChange={update("time")} />
            <FieldErrors messages={errors.start_time} />
          </label>
          <label className="field">
            Screen
            <input value={form.screen_name} onChange={update("screen_name")} list="manage-screens" maxLength={50} />
            <datalist id="manage-screens">
              {theatre.screens.map((name) => (
                <option key={name} value={name} />
              ))}
            </datalist>
            <FieldErrors messages={errors.screen_name} />
          </label>
          <label className="field">
            Format
            <select value={form.format} onChange={update("format")}>
              {FORMATS.map((f) => (
                <option key={f.value} value={f.value}>
                  {f.label}
                </option>
              ))}
            </select>
            <FieldErrors messages={errors.format} />
          </label>
          <label className="field">
            Language
            <input value={form.language} onChange={update("language")} placeholder={movie?.language ?? "Movie's language"} maxLength={50} />
            <FieldErrors messages={errors.language} />
          </label>
          <label className="field">
            Price (₹)
            <input type="number" min="1" max="5000" value={form.price} onChange={update("price")} />
            <FieldErrors messages={errors.price} />
          </label>
          <label className="field">
            Seats
            <input type="number" min="1" max="1000" value={form.seats_left} onChange={update("seats_left")} />
            <FieldErrors messages={errors.seats_left} />
          </label>
        </div>
      </div>

      <div className="form-actions">
        <button type="button" className="button button-ghost" onClick={onCancel} disabled={busy}>
          Discard
        </button>
        <button type="submit" className="button" disabled={busy}>
          Add show
        </button>
      </div>
    </form>
  );
}
