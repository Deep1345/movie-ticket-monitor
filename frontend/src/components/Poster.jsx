// A movie poster. If the movie has a poster image (`src`), that is shown. Underneath it there is
// always a generated artwork: a gradient picked from the title, so the same title always gets the
// same colours. The artwork shows while the image loads, and stays if there is no image or the
// image fails to load (offline, link gone), so a card never looks broken.

import { useState } from "react";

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

export default function Poster({ title, certificate, language, src, size = "md" }) {
  // "loaded" hides the generated title once the real image is on screen; "failed" removes the <img>.
  const [state, setState] = useState("loading");
  const showImage = src && state !== "failed";

  return (
    <div
      className={`poster poster-${size}${showImage && state === "loaded" ? " poster-has-image" : ""}`}
      style={posterVars(title)}
      aria-hidden="true"
    >
      <div className="poster-shine" />
      <div className="poster-title">{title}</div>
      {language && size !== "sm" && <span className="poster-lang">{language}</span>}
      {showImage && (
        <img
          className="poster-image"
          src={src}
          alt=""
          loading="lazy" // only download posters that are (nearly) on screen
          decoding="async"
          onLoad={() => setState("loaded")}
          onError={() => setState("failed")}
        />
      )}
      {certificate && <span className="poster-cert">{certificate}</span>}
    </div>
  );
}
