import { useEffect, useState } from "react";
import { useSearchParams } from "react-router";

import { apiDelete, apiGet, apiPatch, apiPost, query } from "../api.js";
import { useAuth } from "../auth.jsx";
import { DateChips, useParamSetter } from "../components/Filters.jsx";
import { errorsFrom, FieldErrors } from "../components/FormErrors.jsx";
import { BuildingIcon, TicketIcon } from "../components/Icons.jsx";
import { Empty, ErrorMessage, RowsSkeleton, StatusBadge } from "../components/Status.jsx";
import {
  dayKey,
  eventTypeLabel,
  formatDay,
  formatLabel,
  formatPrice,
  FORMATS,
  formatTime,
  groupBy,
  todayKey,
} from "../format.js";
import { useApi } from "../useApi.js";

// /manage: a theatre manager's shows. Every change goes through the same alert logic as the
// provider, so marking a show "Sold out" here alerts the users whose watchlists match it.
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

function ManageShows() {
  const [searchParams, setSearchParams] = useSearchParams();
  const setParam = useParamSetter(searchParams, setSearchParams);
  const date = searchParams.get("date") || "";

  // Bumped after every change, to reload the lists.
  const [version, setVersion] = useState(0);
  const reload = () => setVersion((v) => v + 1);
  // The message about the last change, e.g. "Sold out: 3 people were alerted."
  const [flash, setFlash] = useState(null);
  const [adding, setAdding] = useState(false);

  const theatres = useApi(() => apiGet("/api/manage/theatres/"), [version]);
  const theatreId = searchParams.get("theatre") || String(theatres.data?.[0]?.id ?? "");
  const theatre = theatres.data?.find((t) => String(t.id) === theatreId);

  const shows = useApi(
    () => (theatreId ? apiGet(`/api/manage/showtimes/${query({ theatre: theatreId, date })}`) : Promise.resolve(null)),
    [theatreId, date, version],
  );

  function done(message) {
    setFlash(message);
    reload();
  }

  if (theatres.error) return <ErrorMessage error={theatres.error} />;

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Manage shows</h1>
          <p className="muted">Each change alerts the people whose watchlists match the show.</p>
        </div>
        {!adding && theatre && (
          <button type="button" className="button" onClick={() => setAdding(true)}>
            Add show
          </button>
        )}
      </div>

      {theatres.data && theatres.data.length > 1 && (
        <div className="tabs" role="tablist" aria-label="Your theatres">
          {theatres.data.map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={String(t.id) === theatreId}
              className={String(t.id) === theatreId ? "tab active" : "tab"}
              onClick={() => {
                setFlash(null);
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
        <p className="manage-theatre muted">
          <BuildingIcon size={15} /> {theatre.name}, {theatre.area}, {theatre.city} · {theatre.upcoming_shows} upcoming
          shows
        </p>
      )}

      {flash && (
        <div className={`notice ${flash.kind === "error" ? "notice-error" : "notice-success"}`} role="status">
          {flash.text}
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

      {shows.loading && !shows.data && <RowsSkeleton />}
      {shows.error && <ErrorMessage error={shows.error} />}
      {shows.data && shows.data.length === 0 && (
        <Empty icon={TicketIcon} title="No upcoming shows">
          Pick another date, or add a show.
        </Empty>
      )}
      {shows.data &&
        groupBy(shows.data, (s) => dayKey(s.start_time)).map(([day, dayShows]) => (
          <section key={day} className="day-section">
            <h2 className="day-title">{formatDay(day)}</h2>
            <div className="manage-list">
              {dayShows.map((show) => (
                <ShowRow key={show.id} show={show} onDone={done} />
              ))}
            </div>
          </section>
        ))}
    </>
  );
}

// "Sold out. 3 people were alerted (in the app, and on Telegram if they linked it)."
function describeResult(action, result) {
  const { events, notifications } = result.alerts;
  if (events.length === 0) return { text: `${action}. This change doesn't send alerts.` };
  const types = events.map(eventTypeLabel).join(" and ");
  if (notifications === 0) {
    return { text: `${action}. "${types}" was recorded, but no watchlist matches this show, so nobody was alerted.` };
  }
  const people = notifications === 1 ? "1 alert" : `${notifications} alerts`;
  return { text: `${action}. "${types}": ${people} sent (in the app, and on Telegram for linked users).` };
}

const ACTION_NAMES = {
  available: "Back on sale",
  filling_fast: "Marked filling fast",
  sold_out: "Marked sold out",
  cancelled: "Show cancelled",
};

// One show with the buttons that fit its status. `mode` opens a small inline form.
function ShowRow({ show, onDone }) {
  const [mode, setMode] = useState(null); // null | "reopen" | "edit" | "cancel" | "delete"
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState({});

  // A new copy of the show arrives after every change: close forms, enable buttons.
  useEffect(() => {
    setMode(null);
    setBusy(false);
    setErrors({});
  }, [show]);

  async function run(request, describe) {
    setBusy(true);
    setErrors({});
    try {
      const result = await request();
      onDone(describe(result));
    } catch (error) {
      setErrors(errorsFrom(error));
      setBusy(false);
    }
  }

  const setStatus = (status, extra = {}) =>
    run(
      () => apiPost(`/api/manage/showtimes/${show.id}/status/`, { status, ...extra }),
      (result) => describeResult(ACTION_NAMES[status], result),
    );

  const cancelled = show.status === "cancelled";
  const bookable = show.status === "available" || show.status === "filling_fast";

  return (
    <article className={cancelled ? "manage-show cancelled" : "manage-show"}>
      <div className="manage-show-main">
        <div className="manage-show-time">{formatTime(show.start_time)}</div>
        <div className="manage-show-info">
          <h3>
            {show.movie.title} <StatusBadge status={show.status} />
          </h3>
          <p className="muted small">
            {[
              formatLabel(show.format),
              show.language,
              show.screen_name,
              formatPrice(show.price),
              cancelled ? null : `${show.seats_left} seats left`,
            ]
              .filter(Boolean)
              .join(" · ")}
            {show.alerts_sent > 0 && ` · ${show.alerts_sent} alert${show.alerts_sent === 1 ? "" : "s"} sent`}
          </p>
        </div>
        {mode === null && !cancelled && (
          <div className="manage-actions">
            {show.status === "available" && (
              <button type="button" className="button button-ghost button-small" disabled={busy} onClick={() => setStatus("filling_fast")}>
                Filling fast
              </button>
            )}
            {show.status === "filling_fast" && (
              <button type="button" className="button button-ghost button-small" disabled={busy} onClick={() => setStatus("available")}>
                Available
              </button>
            )}
            {bookable && (
              <button type="button" className="button button-ghost button-small" disabled={busy} onClick={() => setStatus("sold_out")}>
                Sold out
              </button>
            )}
            {show.status === "sold_out" && (
              <button type="button" className="button button-ghost button-small" disabled={busy} onClick={() => setMode("reopen")}>
                Reopen
              </button>
            )}
            {bookable && (
              <button type="button" className="button button-ghost button-small" disabled={busy} onClick={() => setMode("edit")}>
                Edit
              </button>
            )}
            <button type="button" className="button button-ghost button-small danger" disabled={busy} onClick={() => setMode("cancel")}>
              Cancel show
            </button>
            {show.can_delete && (
              <button type="button" className="button button-ghost button-small danger" disabled={busy} onClick={() => setMode("delete")}>
                Delete
              </button>
            )}
          </div>
        )}
      </div>

      <FieldErrors messages={errors._form} />
      <FieldErrors messages={errors.status} />

      {mode === "reopen" && (
        <ReopenForm busy={busy} errors={errors} onBack={() => setMode(null)} onSubmit={(seats) => setStatus("available", { seats_left: seats })} />
      )}
      {mode === "edit" && (
        <EditForm
          show={show}
          busy={busy}
          errors={errors}
          onBack={() => setMode(null)}
          onSubmit={(changes) =>
            run(
              () => apiPatch(`/api/manage/showtimes/${show.id}/`, changes),
              (result) => describeResult("Saved", result),
            )
          }
        />
      )}
      {mode === "cancel" && (
        <Confirm
          busy={busy}
          text="Cancel this show? People whose watchlists match it will be alerted. This can't be undone."
          action="Cancel show"
          onBack={() => setMode(null)}
          onConfirm={() => setStatus("cancelled")}
        />
      )}
      {mode === "delete" && (
        <Confirm
          busy={busy}
          text="Delete this show? Nobody has been alerted about it yet, so it simply disappears."
          action="Delete show"
          onBack={() => setMode(null)}
          onConfirm={() =>
            run(
              () => apiDelete(`/api/manage/showtimes/${show.id}/`),
              () => ({ text: "Show deleted." }),
            )
          }
        />
      )}
    </article>
  );
}

function Confirm({ text, action, busy, onBack, onConfirm }) {
  return (
    <div className="manage-inline">
      <p>{text}</p>
      <div className="manage-inline-actions">
        <button type="button" className="button button-ghost button-small" onClick={onBack} disabled={busy}>
          Keep it
        </button>
        <button type="button" className="button button-small button-danger" onClick={onConfirm} disabled={busy}>
          {action}
        </button>
      </div>
    </div>
  );
}

function ReopenForm({ busy, errors, onBack, onSubmit }) {
  const [seats, setSeats] = useState("20");
  return (
    <form
      className="manage-inline"
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit(Number(seats));
      }}
    >
      <label className="field">
        Seats on sale again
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
      <div className="form-grid">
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
      </div>
      <p className="muted small">Price, seats and screen changes don't send alerts.</p>
      <div className="manage-inline-actions">
        <button type="button" className="button button-ghost button-small" onClick={onBack} disabled={busy}>
          Back
        </button>
        <button type="submit" className="button button-small" disabled={busy}>
          Save
        </button>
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
    <form className="watchlist-form" onSubmit={submit} noValidate>
      <h2>Add a show at {theatre.name}</h2>
      <p className="muted small">People watching this city, movie or theatre get a "New showtime" alert.</p>
      <FieldErrors messages={errors._form} />
      <div className="form-grid">
        <label className="field">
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
          Time (India)
          <input type="time" value={form.time} onChange={update("time")} />
          <FieldErrors messages={errors.start_time} />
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
          <input value={form.language} onChange={update("language")} placeholder={movie?.language ?? "The movie's language"} maxLength={50} />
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
      </div>
      <div className="form-actions">
        <button type="button" className="button button-ghost" onClick={onCancel} disabled={busy}>
          Cancel
        </button>
        <button type="submit" className="button" disabled={busy}>
          Add show
        </button>
      </div>
    </form>
  );
}
