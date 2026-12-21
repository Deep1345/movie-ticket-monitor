// Small location helpers. They live outside TheatreMap.jsx on purpose: pages import these
// straight away, while the map itself (and the Leaflet library) is only downloaded when a map is
// actually shown. See LazyTheatreMap.jsx.

// Only theatres that have coordinates can go on the map.
export function hasLocation(theatre) {
  return theatre.latitude != null && theatre.longitude != null;
}

// A Google Maps "directions to here" link. This URL format needs no API key.
export function directionsUrl(theatre) {
  return `https://www.google.com/maps/dir/?api=1&destination=${theatre.latitude},${theatre.longitude}`;
}
