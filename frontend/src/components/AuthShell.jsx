import Poster from "./Poster.jsx";

// Decorative wall of generated posters beside the login/register forms.
const WALL = [
  "Avengers: Doomsday", "Dune: Part Three", "King", "Ramayana", "Jailer 2", "Vrushakarma",
  "King 100", "Athimanoharam", "Train", "Mr. Bhaarath", "Mayan", "Dune: Part Three",
  "King", "Avengers: Doomsday", "Jailer 2", "Ramayana",
];

export default function AuthShell({ title, subtitle, children }) {
  return (
    <div className="auth-shell">
      <div className="auth-art" aria-hidden="true">
        <div className="poster-wall">
          {/* Titles repeat to fill the wall, so the position is the key (the list never changes). */}
          {WALL.map((name, index) => (
            <Poster key={index} title={name} size="sm" />
          ))}
        </div>
        <div className="auth-art-caption">
          <h2>Your seat, the moment it opens.</h2>
          <p>Watch shows across cities and get alerted when tickets become available.</p>
        </div>
      </div>
      <div className="auth-panel">
        <h1>{title}</h1>
        {subtitle && <p className="muted">{subtitle}</p>}
        {children}
      </div>
    </div>
  );
}
