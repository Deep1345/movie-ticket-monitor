import { Link, useParams, useSearchParams } from "react-router";

import { apiGet, apiGetAll, query } from "../api.js";
import { DateChips, FormatSelect, useParamSetter } from "../components/Filters.jsx";
import ShowtimeChip from "../components/ShowtimeChip.jsx";
import { Empty, ErrorMessage, Loading } from "../components/Status.jsx";
import { dayKey, formatDay, formatRuntime, groupBy } from "../format.js";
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
  const cityName = cities.data?.find((c) => c.slug === city)?.name;

  return (
    <>
      <p className="crumbs">
        <Link to="/">Cities</Link>
        {city && (
          <>
            {" / "}
            <Link to={`/cities/${city}`}>{cityName ?? city}</Link>
          </>
        )}
        {" / "}
        {movie.data?.title ?? "…"}
      </p>
      {movie.data && (
        <div className="movie-header">
          <h1>{movie.data.title}</h1>
          <p className="muted">
            {movie.data.language} · {movie.data.certificate} · {formatRuntime(movie.data.runtime_minutes)} ·
            released {movie.data.release_date}
          </p>
        </div>
      )}

      <div className="filters">
        <label className="field">
          City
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
      </div>
      <DateChips value={date} onChange={setParam("date")} />

      {showtimes.loading && <Loading />}
      {showtimes.error && <ErrorMessage error={showtimes.error} />}
      {showtimes.data && showtimes.data.length === 0 && <Empty>No upcoming showtimes match these filters.</Empty>}
      {showtimes.data &&
        groupBy(showtimes.data, (s) => dayKey(s.start_time)).map(([day, dayShows]) => (
          <section key={day} className="day">
            <h2>{formatDay(day)}</h2>
            {groupBy(dayShows, (s) => s.theatre.id).map(([theatreId, shows]) => (
              <div key={theatreId} className="theatre-row">
                <div className="theatre-name">
                  <Link to={`/theatres/${theatreId}`}>{shows[0].theatre.name}</Link>
                  <span className="muted small">
                    {" "}
                    · {shows[0].theatre.area}
                    {!city && `, ${cities.data?.find((c) => c.slug === shows[0].theatre.city)?.name ?? shows[0].theatre.city}`}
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
