import { Link, useParams, useSearchParams } from "react-router";

import { apiGet, apiGetAll, query } from "../api.js";
import { DateChips, useParamSetter } from "../components/Filters.jsx";
import { BuildingIcon, PinIcon, TicketIcon } from "../components/Icons.jsx";
import Poster from "../components/Poster.jsx";
import TheatreMap from "../components/LazyTheatreMap.jsx";
import { directionsUrl, hasLocation } from "../location.js";
import ShowtimeChip from "../components/ShowtimeChip.jsx";
import { Empty, ErrorMessage, RowsSkeleton, StatusLegend } from "../components/Status.jsx";
import { dayKey, formatDay, formatRuntime, groupBy } from "../format.js";
import { useApi } from "../useApi.js";

export default function TheatrePage() {
  const { id } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const setParam = useParamSetter(searchParams, setSearchParams);
  const date = searchParams.get("date") || "";

  const theatre = useApi(() => apiGet(`/api/theatres/${id}/`), [id]);
  const showtimes = useApi(() => apiGetAll(`/api/showtimes/${query({ theatre: id, date })}`), [id, date]);

  if (theatre.error) return <ErrorMessage error={theatre.error} />;
  const t = theatre.data;
  const city = t?.city;

  return (
    <>
      <nav className="crumbs">
        <Link to="/">Cities</Link>
        {city && (
          <>
            <span>/</span>
            <Link to={`/cities/${city.slug}`}>{city.name}</Link>
          </>
        )}
        <span>/</span>
        <span>{t?.name ?? "…"}</span>
      </nav>

      <section className={`theatre-hero${t && hasLocation(t) ? " theatre-hero-with-map" : ""}`}>
        <div className="theatre-hero-info">
          <span className="theatre-hero-icon">
            <BuildingIcon size={28} />
          </span>
          <div>
            <h1>{t?.name ?? "…"}</h1>
            {t && (
              <p className="muted">
                <PinIcon size={14} /> {t.area}, {city.name}
              </p>
            )}
            {t && hasLocation(t) && (
              <a className="button button-small" href={directionsUrl(t)} target="_blank" rel="noreferrer">
                Get directions
              </a>
            )}
          </div>
        </div>
        {t && <TheatreMap theatres={[t]} activeId={t.id} showLinks={false} className="theatre-map-small" />}
      </section>

      <div className="toolbar">
        <StatusLegend />
      </div>
      <DateChips value={date} onChange={setParam("date")} />

      {showtimes.loading && !showtimes.data && <RowsSkeleton />}
      {showtimes.error && <ErrorMessage error={showtimes.error} />}
      {showtimes.data && showtimes.data.length === 0 && (
        <Empty icon={TicketIcon} title="No upcoming shows">
          Try another date.
        </Empty>
      )}
      {showtimes.data &&
        groupBy(showtimes.data, (s) => dayKey(s.start_time)).map(([day, dayShows]) => (
          <section key={day} className="day-section">
            <h2 className="day-title">{formatDay(day)}</h2>
            {groupBy(dayShows, (s) => s.movie.id).map(([movieId, shows]) => {
              const movie = shows[0].movie;
              return (
                <div key={movieId} className="venue-card">
                  <Link to={`/movies/${movieId}${query({ city: city?.slug })}`} className="venue-movie">
                    <Poster title={movie.title} certificate={movie.certificate} src={movie.poster_url} size="sm" />
                    <span>
                      <span className="venue-name">{movie.title}</span>
                      <span className="venue-area">
                        {movie.certificate} · {formatRuntime(movie.runtime_minutes)}
                      </span>
                    </span>
                  </Link>
                  <div className="showtimes">
                    {shows.map((showtime) => (
                      <ShowtimeChip key={showtime.id} showtime={showtime} />
                    ))}
                  </div>
                </div>
              );
            })}
          </section>
        ))}
    </>
  );
}
