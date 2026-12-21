import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";

import { apiGetAll, query } from "../api.js";
import { useParamSetter } from "../components/Filters.jsx";
import { BuildingIcon, FilmIcon, PinIcon, SearchIcon } from "../components/Icons.jsx";
import Poster from "../components/Poster.jsx";
import TheatreMap from "../components/LazyTheatreMap.jsx";
import { hasLocation } from "../location.js";
import { Empty, ErrorMessage, PosterGridSkeleton, RowsSkeleton } from "../components/Status.jsx";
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
  // The theatre under the mouse, in the list or on the map. Both sides highlight it.
  const [activeTheatre, setActiveTheatre] = useState(null);

  const city = cities.data?.find((c) => c.slug === slug);
  if (cities.data && !city) {
    return (
      <Empty icon={PinIcon} title="City not found">
        <Link to="/">Choose another city</Link>
      </Empty>
    );
  }

  return (
    <>
      <nav className="crumbs">
        <Link to="/">Cities</Link>
        <span>/</span>
        <span>{city?.name ?? slug}</span>
      </nav>

      <div className="page-header">
        <div>
          <p className="eyebrow">
            <PinIcon size={14} /> {city?.name ?? slug}
          </p>
          <h1>Now showing</h1>
        </div>
        <label className="search">
          <SearchIcon />
          <input
            type="search"
            placeholder="Search movies"
            defaultValue={search}
            onChange={(event) => setParam("search")(event.target.value.trim())}
            aria-label="Search movies by title"
          />
        </label>
      </div>

      {movies.loading && !movies.data && <PosterGridSkeleton />}
      {movies.error && <ErrorMessage error={movies.error} />}
      {movies.data && movies.data.length === 0 && (
        <Empty icon={FilmIcon} title="No movies found">
          {search ? "Try a different search." : "Nothing is scheduled here right now."}
        </Empty>
      )}
      {movies.data && movies.data.length > 0 && (
        <div className="poster-grid">
          {movies.data.map((movie) => (
            <Link key={movie.id} to={`/movies/${movie.id}${query({ city: slug })}`} className="movie-card">
              <Poster
                title={movie.title}
                certificate={movie.certificate}
                language={movie.language}
                src={movie.poster_url}
              />
              <div className="movie-card-title">{movie.title}</div>
              <div className="movie-card-meta">
                {movie.language} · {formatRuntime(movie.runtime_minutes)}
              </div>
            </Link>
          ))}
        </div>
      )}

      <h2 className="section-title">
        Theatres in {city?.name ?? slug}
        {theatres.data && <span className="count-pill">{theatres.data.length}</span>}
      </h2>
      {theatres.loading && <RowsSkeleton count={2} />}
      {theatres.error && <ErrorMessage error={theatres.error} />}
      {theatres.data && (
        // Airbnb-style: the list on the left, the map on the right (stacked on phones).
        <div className={theatres.data.some(hasLocation) ? "theatres-with-map" : undefined}>
          <div className="theatre-list">
            {theatres.data.map((theatre) => (
              <Link
                key={theatre.id}
                to={`/theatres/${theatre.id}`}
                className={`theatre-card${theatre.id === activeTheatre ? " theatre-card-active" : ""}`}
                onMouseEnter={() => setActiveTheatre(theatre.id)}
                onMouseLeave={() => setActiveTheatre(null)}
                onFocus={() => setActiveTheatre(theatre.id)}
                onBlur={() => setActiveTheatre(null)}
              >
                <span className="theatre-icon">
                  <BuildingIcon />
                </span>
                <span>
                  <span className="theatre-card-name">{theatre.name}</span>
                  <span className="theatre-card-area">{theatre.area}</span>
                </span>
              </Link>
            ))}
          </div>
          <TheatreMap theatres={theatres.data} activeId={activeTheatre} onHover={setActiveTheatre} />
        </div>
      )}
    </>
  );
}
