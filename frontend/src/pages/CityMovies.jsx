import { Link, useParams, useSearchParams } from "react-router";

import { apiGetAll, query } from "../api.js";
import { useParamSetter } from "../components/Filters.jsx";
import { Empty, ErrorMessage, Loading } from "../components/Status.jsx";
import { formatRuntime } from "../format.js";
import { useApi } from "../useApi.js";

export default function CityMovies() {
  const { slug } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const setParam = useParamSetter(searchParams, setSearchParams);
  const search = searchParams.get("search") || "";

  const cities = useApi(() => apiGetAll("/api/cities/"), []);
  const movies = useApi(() => apiGetAll(`/api/movies/${query({ city: slug, search })}`), [slug, search]);
  const theatres = useApi(() => apiGetAll(`/api/theatres/${query({ city: slug })}`), [slug]);

  const city = cities.data?.find((c) => c.slug === slug);
  if (cities.data && !city) return <Empty>Unknown city “{slug}”. <Link to="/">Choose a city</Link></Empty>;

  return (
    <>
      <p className="crumbs">
        <Link to="/">Cities</Link> / {city?.name ?? slug}
      </p>
      <h1>Movies in {city?.name ?? slug}</h1>

      <div className="filters">
        <label className="field grow">
          Search
          <input
            type="search"
            placeholder="Movie title"
            defaultValue={search}
            onChange={(event) => setParam("search")(event.target.value.trim())}
          />
        </label>
      </div>

      {movies.loading && <Loading />}
      {movies.error && <ErrorMessage error={movies.error} />}
      {movies.data && movies.data.length === 0 && <Empty>No upcoming movies found.</Empty>}
      {movies.data && (
        <div className="grid">
          {movies.data.map((movie) => (
            <Link key={movie.id} to={`/movies/${movie.id}${query({ city: slug })}`} className="card movie-card">
              <span className="movie-title">{movie.title}</span>
              <span className="muted small">
                {movie.language} · {movie.certificate} · {formatRuntime(movie.runtime_minutes)}
              </span>
            </Link>
          ))}
        </div>
      )}

      <h2>Theatres</h2>
      {theatres.loading && <Loading />}
      {theatres.error && <ErrorMessage error={theatres.error} />}
      {theatres.data && (
        <ul className="list">
          {theatres.data.map((theatre) => (
            <li key={theatre.id}>
              <Link to={`/theatres/${theatre.id}`}>{theatre.name}</Link>
              <span className="muted small"> · {theatre.area}</span>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
