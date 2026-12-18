import { Link, useParams, useSearchParams } from "react-router";

import { apiGet, apiGetAll, query } from "../api.js";
import { DateChips, useParamSetter } from "../components/Filters.jsx";
import ShowtimeChip from "../components/ShowtimeChip.jsx";
import { Empty, ErrorMessage, Loading } from "../components/Status.jsx";
import { dayKey, formatDay, groupBy } from "../format.js";
import { useApi } from "../useApi.js";

export default function TheatrePage() {
  const { id } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const setParam = useParamSetter(searchParams, setSearchParams);
  const date = searchParams.get("date") || "";

  const theatre = useApi(() => apiGet(`/api/theatres/${id}/`), [id]);
  const showtimes = useApi(() => apiGetAll(`/api/showtimes/${query({ theatre: id, date })}`), [id, date]);

  if (theatre.error) return <ErrorMessage error={theatre.error} />;
  const city = theatre.data?.city;

  return (
    <>
      <p className="crumbs">
        <Link to="/">Cities</Link>
        {city && (
          <>
            {" / "}
            <Link to={`/cities/${city.slug}`}>{city.name}</Link>
          </>
        )}
        {" / "}
        {theatre.data?.name ?? "…"}
      </p>
      {theatre.data && (
        <>
          <h1>{theatre.data.name}</h1>
          <p className="muted">
            {theatre.data.area}, {city.name}
          </p>
        </>
      )}

      <DateChips value={date} onChange={setParam("date")} />

      {showtimes.loading && <Loading />}
      {showtimes.error && <ErrorMessage error={showtimes.error} />}
      {showtimes.data && showtimes.data.length === 0 && <Empty>No upcoming showtimes.</Empty>}
      {showtimes.data &&
        groupBy(showtimes.data, (s) => dayKey(s.start_time)).map(([day, dayShows]) => (
          <section key={day} className="day">
            <h2>{formatDay(day)}</h2>
            {groupBy(dayShows, (s) => s.movie.id).map(([movieId, shows]) => (
              <div key={movieId} className="theatre-row">
                <div className="theatre-name">
                  <Link to={`/movies/${movieId}${query({ city: city?.slug })}`}>{shows[0].movie.title}</Link>
                  <span className="muted small"> · {shows[0].movie.certificate}</span>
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
