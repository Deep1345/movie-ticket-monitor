import { Link } from "react-router";

import { apiGetAll } from "../api.js";
import { Empty, ErrorMessage, Loading } from "../components/Status.jsx";
import { useApi } from "../useApi.js";

export default function CityPicker() {
  const { data: cities, error, loading } = useApi(() => apiGetAll("/api/cities/"), []);

  return (
    <>
      <h1>Choose your city</h1>
      {loading && <Loading />}
      {error && <ErrorMessage error={error} />}
      {cities && cities.length === 0 && <Empty>No cities yet. Run the seed_data command.</Empty>}
      {cities && (
        <div className="grid">
          {cities.map((city) => (
            <Link key={city.id} to={`/cities/${city.slug}`} className="card city-card">
              <span className="city-name">{city.name}</span>
            </Link>
          ))}
        </div>
      )}
    </>
  );
}
