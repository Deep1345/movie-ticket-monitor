// Loads the map code only when a map is about to be shown.
//
// lazy() + import() tell Vite to put TheatreMap.jsx and Leaflet in a separate JavaScript file.
// Pages without a map (city picker, login, movie page) never download it. While it downloads,
// <Suspense> shows the fallback: an empty box the same size as the map, so nothing jumps.

import { lazy, Suspense } from "react";

const TheatreMap = lazy(() => import("./TheatreMap.jsx"));

export default function LazyTheatreMap(props) {
  return (
    <Suspense fallback={<div className={`theatre-map skeleton ${props.className ?? ""}`} />}>
      <TheatreMap {...props} />
    </Suspense>
  );
}
