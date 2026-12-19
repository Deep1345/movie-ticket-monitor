import Poster from "./Poster.jsx";

// Decorative wall of generated posters beside the login/register forms.
const WALL = [
  "Neon Monsoon", "The Last Ferry", "Silk Route", "Garden City", "Red Earth", "Kaveri Nights",
  "Pixel Warriors", "Coromandel", "Deccan Thunder", "Marine Drive", "Midnight", "Monsoon Letter",
  "Velvet Rain", "Paper Moon", "Iron Tide", "Saffron Sky",
];

export default function AuthShell({ title, subtitle, children }) {
  return (
    <div className="auth-shell">
      <div className="auth-art" aria-hidden="true">
        <div className="poster-wall">
          {WALL.map((name) => (
            <Poster key={name} title={name} size="sm" />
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
