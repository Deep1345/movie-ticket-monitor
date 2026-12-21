import { Link } from "react-router";

import { apiGetAll } from "../api.js";
import { ChevronRightIcon } from "../components/Icons.jsx";
import { Empty, ErrorMessage, RowsSkeleton } from "../components/Status.jsx";
import { useApi } from "../useApi.js";

// Decoration only: a landmark emoji per known city, a film reel for any other.
const CITY_EMOJI = { bengaluru: "🌳", mumbai: "🌊", delhi: "🕌", chennai: "🛕", hyderabad: "🏰", ahmedabad: "🪁" };

// "1 movie", "12 movies".
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

export default function CityPicker() {
  const { data: cities, error, loading } = useApi(() => apiGetAll("/api/cities/"), []);

  return (
    <>
      <section className="hero">
        <div className="hero-glow" />
        <p className="eyebrow">Live showtime tracking</p>
        <h1 className="hero-title">
          Never miss a show <span className="gradient-text">you care about.</span>
        </h1>
        <p className="hero-subtitle">
          Browse movies and showtimes across Indian cities, see seats left at a glance, and get alerted the moment
          tickets open up again.
        </p>
      </section>

      <h2 className="section-title">Choose your city</h2>
      {loading && <RowsSkeleton count={2} />}
      {error && <ErrorMessage error={error} />}
      {cities && cities.length === 0 && (
        <Empty icon="🏙️" title="No cities yet">
          Run <code>python manage.py seed_data</code> to add some.
        </Empty>
      )}
      {cities && (
        <div className="city-grid">
          {cities.map((city) => (
            <Link key={city.id} to={`/cities/${city.slug}`} className="city-card">
              <span className="city-emoji">{CITY_EMOJI[city.slug] ?? "🎬"}</span>
              <span className="city-text">
                <span className="city-name">{city.name}</span>
                {/* Counts come from the API (annotated per city), one per line. */}
                <span className="city-meta">
                  <span>{plural(city.movie_count, "movie")}</span>
                  <span>{plural(city.theatre_count, "theatre")}</span>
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
