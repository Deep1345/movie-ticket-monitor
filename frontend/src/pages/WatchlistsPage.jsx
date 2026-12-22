import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { apiDelete, apiGetAll, apiPatch, apiPost, query } from "../api.js";
import { FieldErrors, errorsFrom } from "../components/FormErrors.jsx";
import { BellIcon } from "../components/Icons.jsx";
import { Empty, ErrorMessage, RowsSkeleton } from "../components/Status.jsx";
import { EVENT_TYPES, FORMATS, eventTypeLabel, formatDay, formatLabel } from "../format.js";
import { useApi } from "../useApi.js";

// My Watchlists (/watchlists, login required).
// Lists your watchlists with Pause/Resume and Delete, and has a form to create a new one.
// The movie page links here as /watchlists?new=1&movie=<id>&city=<slug> to open the form pre-filled.
export default function WatchlistsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  // `reload` is bumped after every change, which makes useApi fetch the list again.
  const [reload, setReload] = useState(0);
  const watchlists = useApi(() => apiGetAll("/api/watchlists/"), [reload]);
  const showForm = searchParams.get("new") === "1";

  const openForm = () => setSearchParams({ new: "1" });
  const closeForm = () => setSearchParams({});
  const refresh = () => setReload((n) => n + 1);

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Watchlists</h1>
          <p className="muted">Get notified when shows matching your criteria change.</p>
        </div>
        {!showForm && (
          <button type="button" className="button" onClick={openForm}>
            New watchlist
          </button>
        )}
      </div>

      {showForm && (
        <WatchlistForm
          initialMovie={searchParams.get("movie") || ""}
          initialCitySlug={searchParams.get("city") || ""}
          onCancel={closeForm}
          onCreated={() => {
            closeForm();
            refresh();
          }}
        />
      )}

      {watchlists.loading && !watchlists.data && <RowsSkeleton />}
      {watchlists.error && <ErrorMessage error={watchlists.error} />}
      {watchlists.data?.length === 0 && !showForm && (
        <Empty icon={BellIcon} title="No watchlists yet">
          Create one here, or use "Add to watchlist" on any movie page.
        </Empty>
      )}
      <div className="watchlist-list">
        {watchlists.data?.map((watchlist) => (
          <WatchlistCard key={watchlist.id} watchlist={watchlist} onChange={refresh} />
        ))}
      </div>
    </>
  );
}

// One watchlist, described in plain words, with Pause/Resume and Delete.
function WatchlistCard({ watchlist, onChange }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const w = watchlist;

  // After a change the list is fetched again, and this card gets a new `watchlist` object.
  // Only then is it ready for the next click: earlier, a click would act on the old values.
  useEffect(() => setBusy(false), [watchlist]);

  async function run(action) {
    setBusy(true);
    setError(null);
    try {
      await action();
      onChange();
    } catch (problem) {
      setError(problem);
      setBusy(false);
    }
  }

  const togglePause = () => run(() => apiPatch(`/api/watchlists/${w.id}/`, { is_active: !w.is_active }));
  const toggleTelegram = () => run(() => apiPatch(`/api/watchlists/${w.id}/`, { telegram: !w.telegram }));
  const remove = () => {
    if (window.confirm(`Delete the watchlist for ${w.movie_title || "any movie"} in ${w.city_name}?`)) {
      run(() => apiDelete(`/api/watchlists/${w.id}/`));
    }
  };

  return (
    <article className={w.is_active ? "watchlist-card" : "watchlist-card paused"}>
      <div className="watchlist-main">
        <h3>
          {w.movie ? <Link to={`/movies/${w.movie}`}>{w.movie_title}</Link> : "Any movie"}
          <span className="muted"> in {w.city_name}</span>
          {!w.is_active && <span className="pill">Paused</span>}
        </h3>
        <div className="pills">
          <span className="pill">{w.theatre ? w.theatre_name : "Any theatre"}</span>
          <span className="pill">{w.format ? formatLabel(w.format) : "Any format"}</span>
          <span className="pill">{dateRange(w.date_from, w.date_to)}</span>
        </div>
        <p className="muted small">
          Alerts for:{" "}
          {w.event_types.length ? w.event_types.map(eventTypeLabel).join(", ") : "every kind of change"}
        </p>
        <label className="checkbox small watchlist-telegram">
          <input type="checkbox" checked={w.telegram} onChange={toggleTelegram} disabled={busy} />
          Also send to Telegram (when connected on your Account page)
        </label>
        {error && <FieldErrors messages={errorsFrom(error)._form} />}
      </div>
      <div className="watchlist-actions">
        <button type="button" className="button button-ghost button-small" onClick={togglePause} disabled={busy}>
          {w.is_active ? "Pause" : "Resume"}
        </button>
        <button type="button" className="button button-ghost button-small danger" onClick={remove} disabled={busy}>
          Delete
        </button>
      </div>
    </article>
  );
}

function dateRange(from, to) {
  if (from && to) return from === to ? formatDay(from) : `${formatDay(from)} – ${formatDay(to)}`;
  if (from) return `From ${formatDay(from)}`;
  if (to) return `Until ${formatDay(to)}`;
  return "Any date";
}

const EMPTY_FORM = {
  city: "",
  movie: "",
  theatre: "",
  format: "",
  date_from: "",
  date_to: "",
  event_types: [],
  telegram: true,
};

// The create form. Errors from the API appear under the field they belong to.
function WatchlistForm({ initialMovie, initialCitySlug, onCancel, onCreated }) {
  const [form, setForm] = useState({ ...EMPTY_FORM, movie: initialMovie });
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);

  const cities = useApi(() => apiGetAll("/api/cities/"), []);
  const movies = useApi(() => apiGetAll("/api/movies/"), []);
  const citySlug = cities.data?.find((c) => String(c.id) === form.city)?.slug;
  // Only the chosen city's theatres: the API rejects a theatre from another city anyway.
  const theatres = useApi(
    () => (citySlug ? apiGetAll(`/api/theatres/${query({ city: citySlug })}`) : Promise.resolve([])),
    [citySlug],
  );

  // Pre-select the city from the link (?city=<slug>) once the city list has loaded.
  useEffect(() => {
    const match = cities.data?.find((c) => c.slug === initialCitySlug);
    if (match) setForm((previous) => (previous.city ? previous : { ...previous, city: String(match.id) }));
  }, [cities.data, initialCitySlug]);

  const update = (field) => (event) => {
    const value = event.target.value;
    // A new city makes the chosen theatre invalid, so clear it.
    setForm((previous) => ({ ...previous, [field]: value, ...(field === "city" ? { theatre: "" } : {}) }));
  };

  const toggleEvent = (value) => (event) =>
    setForm((previous) => ({
      ...previous,
      event_types: event.target.checked
        ? [...previous.event_types, value]
        : previous.event_types.filter((v) => v !== value),
    }));

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setErrors({});
    // Empty inputs mean "any": send null for ids and dates, "" for format.
    const orNull = (value) => (value === "" ? null : value);
    const payload = {
      city: orNull(form.city),
      movie: orNull(form.movie),
      theatre: orNull(form.theatre),
      format: form.format,
      date_from: orNull(form.date_from),
      date_to: orNull(form.date_to),
      event_types: form.event_types,
      telegram: form.telegram,
    };
    try {
      await apiPost("/api/watchlists/", payload);
      onCreated();
    } catch (error) {
      setErrors(errorsFrom(error));
      setBusy(false);
    }
  }

  return (
    <form className="watchlist-form" onSubmit={submit} noValidate>
      <h2>New watchlist</h2>
      <p className="muted small">Only the city is required. Leave anything else empty to mean "any".</p>
      <FieldErrors messages={errors._form} />

      <div className="form-grid">
        <label className="field">
          City
          <select value={form.city} onChange={update("city")}>
            <option value="">Choose a city…</option>
            {cities.data?.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <FieldErrors messages={errors.city} />
        </label>

        <label className="field">
          Movie
          <select value={form.movie} onChange={update("movie")}>
            <option value="">Any movie</option>
            {movies.data?.map((m) => (
              <option key={m.id} value={m.id}>
                {m.title}
              </option>
            ))}
          </select>
          <FieldErrors messages={errors.movie} />
        </label>

        <label className="field">
          Theatre
          <select value={form.theatre} onChange={update("theatre")} disabled={!form.city}>
            <option value="">{form.city ? "Any theatre" : "Choose a city first"}</option>
            {theatres.data?.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}
              </option>
            ))}
          </select>
          <FieldErrors messages={errors.theatre} />
        </label>

        <label className="field">
          Format
          <select value={form.format} onChange={update("format")}>
            <option value="">Any format</option>
            {FORMATS.map((f) => (
              <option key={f.value} value={f.value}>
                {f.label}
              </option>
            ))}
          </select>
          <FieldErrors messages={errors.format} />
        </label>

        <label className="field">
          From date
          <input type="date" value={form.date_from} onChange={update("date_from")} />
          <FieldErrors messages={errors.date_from} />
        </label>

        <label className="field">
          To date
          <input type="date" value={form.date_to} onChange={update("date_to")} />
          <FieldErrors messages={errors.date_to} />
        </label>
      </div>

      <fieldset className="field event-types">
        <legend>Alert me about (none ticked = everything)</legend>
        <div className="checkbox-grid">
          {EVENT_TYPES.map((e) => (
            <label key={e.value} className="checkbox">
              <input type="checkbox" checked={form.event_types.includes(e.value)} onChange={toggleEvent(e.value)} />
              {e.label}
            </label>
          ))}
        </div>
        <FieldErrors messages={flatten(errors.event_types)} />
      </fieldset>

      <label className="checkbox">
        <input
          type="checkbox"
          checked={form.telegram}
          onChange={(event) => setForm((previous) => ({ ...previous, telegram: event.target.checked }))}
        />
        Also send these alerts to Telegram (when connected on your Account page)
      </label>

      <div className="form-actions">
        <button type="button" className="button button-ghost" onClick={onCancel}>
          Cancel
        </button>
        <button type="submit" className="button" disabled={busy}>
          {busy ? "Saving…" : "Save watchlist"}
        </button>
      </div>
    </form>
  );
}

// List fields can return errors per item: {"0": ["..."]}. Turn either shape into a flat list.
function flatten(messages) {
  if (!messages) return messages;
  return Array.isArray(messages) ? messages : Object.values(messages).flat();
}
