import { Link, useParams, useSearchParams } from "react-router";

import { apiGet, apiGetAll, query } from "../api.js";
import { DateChips, FormatSelect, useParamSetter } from "../components/Filters.jsx";
import { BellIcon, ClockIcon, PinIcon, TicketIcon } from "../components/Icons.jsx";
import Poster, { posterVars } from "../components/Poster.jsx";
import ShowtimeChip from "../components/ShowtimeChip.jsx";
import { Empty, ErrorMessage, RowsSkeleton, StatusLegend } from "../components/Status.jsx";
import { dayKey, formatDate, formatDay, formatRuntime, groupBy } from "../format.js";
import { useApi } from "../useApi.js";

export default function MovieShowtimes() {
  const { id } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const setParam = useParamSetter(searchParams, setSearchParams);
  const city = searchParams.get("city") || "";
  const date = searchParams.get("date") || "";
  const format = searchParams.get("format") || "";

  const movie = useApi(() => apiGet(`/api/movies/${id}/`), [id]);
  const cities = useApi(() => apiGetAll("/api/cities/"), []);
  const showtimes = useApi(
    () => apiGetAll(`/api/showtimes/${query({ movie: id, city, date, format })}`),
    [id, city, date, format],
  );

  if (movie.error) return <ErrorMessage error={movie.error} />;
  const cityName = (slug) => cities.data?.find((c) => c.slug === slug)?.name ?? slug;
  const m = movie.data;

  return (
    <>
      <nav className="crumbs">
        <Link to="/">Cities</Link>
        {city && (
          <>
            <span>/</span>
            <Link to={`/cities/${city}`}>{cityName(city)}</Link>
          </>
        )}
        <span>/</span>
        <span>{m?.title ?? "…"}</span>
      </nav>

      <section className="movie-hero" style={m ? posterVars(m.title) : undefined}>
        <div className="hero-backdrop" />
        {/* A blurred, zoomed copy of the poster behind the hero, like streaming apps do. */}
        {m?.poster_url && (
          <div className="hero-backdrop-image" style={{ backgroundImage: `url("${m.poster_url}")` }} />
        )}
        {m ? (
          <div className="movie-hero-content">
            <Poster title={m.title} certificate={m.certificate} language={m.language} src={m.poster_url} size="lg" />
            <div className="movie-hero-text">
              <h1>{m.title}</h1>
              <div className="pills">
                <span className="pill pill-strong">{m.certificate}</span>
                <span className="pill">{m.language}</span>
                <span className="pill">
                  <ClockIcon size={14} /> {formatRuntime(m.runtime_minutes)}
                </span>
                <span className="pill">Released {formatDate(m.release_date)}</span>
              </div>
              {/* Opens the watchlist form with this movie (and city, if chosen) filled in.
                  Logged-out visitors are sent to log in first, then come back here. */}
              <div className="hero-actions">
                <Link to={`/watchlists${query({ new: 1, movie: m.id, city })}`} className="button">
                  <BellIcon size={16} /> Add to watchlist
                </Link>
              </div>
            </div>
          </div>
        ) : (
          <div className="movie-hero-content">
            <div className="skeleton skeleton-poster-lg" />
          </div>
        )}
      </section>

      <div className="toolbar">
        <label className="select-field">
          <span>
            <PinIcon size={13} /> City
          </span>
          <select value={city} onChange={(event) => setParam("city")(event.target.value)}>
            <option value="">All cities</option>
            {cities.data?.map((c) => (
              <option key={c.slug} value={c.slug}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        <FormatSelect value={format} onChange={setParam("format")} />
        <StatusLegend />
      </div>
      <DateChips value={date} onChange={setParam("date")} />

      {showtimes.loading && !showtimes.data && <RowsSkeleton />}
      {showtimes.error && <ErrorMessage error={showtimes.error} />}
      {showtimes.data && showtimes.data.length === 0 && (
        <Empty icon={TicketIcon} title="No upcoming shows">
          Try another date, format or city.
        </Empty>
      )}
      {showtimes.data &&
        groupBy(showtimes.data, (s) => dayKey(s.start_time)).map(([day, dayShows]) => (
          <section key={day} className="day-section">
            <h2 className="day-title">{formatDay(day)}</h2>
            {groupBy(dayShows, (s) => s.theatre.id).map(([theatreId, shows]) => (
              <div key={theatreId} className="venue-card">
                <div className="venue-info">
                  <Link to={`/theatres/${theatreId}`} className="venue-name">
                    {shows[0].theatre.name}
                  </Link>
                  <span className="venue-area">
                    <PinIcon size={13} /> {shows[0].theatre.area}
                    {!city && `, ${cityName(shows[0].theatre.city)}`}
                  </span>
                </div>
                <div className="showtimes">
                  {shows.map((showtime) => (
                    <ShowtimeChip key={showtime.id} showtime={showtime} />
                  ))}
                </div>
              </div>
            ))}
          </section>
        ))}
    </>
  );
}
