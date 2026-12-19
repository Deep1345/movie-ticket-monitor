// A generated "poster" for a movie. The API has no images, so each title gets its own
// deterministic gradient artwork: the same title always produces the same poster.

function hashString(text) {
  let hash = 0;
  for (const char of text) hash = (hash * 31 + char.codePointAt(0)) >>> 0;
  return hash;
}

// CSS custom properties consumed by .poster and .hero-backdrop in styles.css.
export function posterVars(title) {
  const hash = hashString(title || "?");
  const hueA = hash % 360;
  const hueB = (hueA + 40 + ((hash >> 9) % 80)) % 360;
  const angle = 140 + ((hash >> 3) % 60);
  return { "--poster-a": `${hueA}`, "--poster-b": `${hueB}`, "--poster-angle": `${angle}deg` };
}

export default function Poster({ title, certificate, language, size = "md" }) {
  return (
    <div className={`poster poster-${size}`} style={posterVars(title)} aria-hidden="true">
      <div className="poster-shine" />
      {certificate && <span className="poster-cert">{certificate}</span>}
      <div className="poster-title">{title}</div>
      {language && size !== "sm" && <span className="poster-lang">{language}</span>}
    </div>
  );
}
