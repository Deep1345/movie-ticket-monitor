import { Link } from "react-router";

import { apiGetAll } from "../api.js";
import { ChevronRightIcon, PinIcon } from "../components/Icons.jsx";
import { Empty, ErrorMessage, RowsSkeleton } from "../components/Status.jsx";
import { useApi } from "../useApi.js";

// "1 movie", "12 movies".
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

export default function CityPicker() {
  const { data: cities, error, loading } = useApi(() => apiGetAll("/api/cities/"), []);

  return (
    <>
      <section className="intro">
        <h1>Showtimes and seat availability</h1>
        <p className="intro-text">
          Browse what's playing across Indian cities, compare shows by format and price, and get notified when seats
          open up for the shows you're watching.
        </p>
      </section>

      <h2 className="section-title">Select a city</h2>
      {loading && <RowsSkeleton count={2} />}
      {error && <ErrorMessage error={error} />}
      {cities && cities.length === 0 && (
        <Empty icon={PinIcon} title="No cities yet">
          Run <code>python manage.py seed_data</code> to add some.
        </Empty>
      )}
      {cities && (
        <div className="city-grid">
          {cities.map((city) => (
            <Link key={city.id} to={`/cities/${city.slug}`} className="city-card">
              <span className="city-icon">
                <PinIcon size={18} />
              </span>
              <span className="city-text">
                <span className="city-name">{city.name}</span>
                {/* Counts come from the API (annotated per city). */}
                <span className="city-meta">
                  {plural(city.movie_count, "movie")} · {plural(city.theatre_count, "theatre")}
                </span>
              </span>
              <ChevronRightIcon className="icon city-arrow" />
            </Link>
          ))}
        </div>
      )}
    </>
  );
}
