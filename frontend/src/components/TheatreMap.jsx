// An interactive map of theatres, drawn with Leaflet (react-leaflet is its React wrapper).
//
// How a web map works: the map is a grid of small square images ("tiles"). As you pan and zoom,
// Leaflet downloads the tiles for the visible area from a tile server. We use OpenStreetMap's
// own tile server: free, no API key, but it asks for the attribution shown in the map's corner
// and is meant for light use (fine for this project; a busy site would use a paid provider).
// OpenStreetMap only has a light style, so the dark theme inverts the tile images with a CSS
// filter (see "Maps" in styles.css). The pins are not inverted.
//
// The pins are Airbnb-style "pills" made of plain HTML (Leaflet's divIcon), so CSS can style them.

import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useMemo } from "react";
import { MapContainer, Marker, Popup, TileLayer, useMap } from "react-leaflet";
import { Link } from "react-router";

import { directionsUrl, hasLocation } from "../location.js";

// {z} = zoom level, {x}/{y} = which tile. Leaflet fills these in for each tile it needs.
const TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

// Short label for a pin: the chain name ("PVR", "INOX", "Cinepolis"), or the first word.
function pinLabel(name) {
  return name.split(" ")[0];
}

// divIcon takes an HTML *string*, so we must escape the name ourselves. (React escapes text
// automatically, but this string never goes through React.)
function escapeHtml(text) {
  return text.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

function pinIcon(theatre, active) {
  return L.divIcon({
    className: "map-pin-wrapper", // replaces Leaflet's default white square
    html: `<span class="map-pin${active ? " map-pin-active" : ""}">${escapeHtml(
      active ? theatre.name : pinLabel(theatre.name),
    )}</span>`,
    iconSize: null, // let CSS decide the size
  });
}

// Zooms and pans the map so every pin is visible. It's a child component because useMap()
// only works inside <MapContainer>.
function FitToPins({ theatres }) {
  const map = useMap();
  // A string key, so the effect only re-runs when the actual set of points changes.
  const key = theatres.map((t) => `${t.latitude},${t.longitude}`).join(";");

  useEffect(() => {
    if (theatres.length === 0) return;
    if (theatres.length === 1) {
      map.setView([theatres[0].latitude, theatres[0].longitude], 15);
    } else {
      map.fitBounds(
        theatres.map((t) => [t.latitude, t.longitude]),
        { padding: [40, 40] },
      );
    }
    // `key` stands in for `theatres` here: same points, same key, so no needless re-zoom.
  }, [map, key]);

  return null;
}

function TheatrePin({ theatre, active, onHover, showLink }) {
  // Rebuild the icon only when the theatre or its active state changes.
  const icon = useMemo(() => pinIcon(theatre, active), [theatre, active]);

  return (
    <Marker
      position={[theatre.latitude, theatre.longitude]}
      icon={icon}
      zIndexOffset={active ? 1000 : 0} // the active pin sits on top of its neighbours
      eventHandlers={{
        mouseover: () => onHover?.(theatre.id),
        mouseout: () => onHover?.(null),
      }}
      title={theatre.name} // tooltip, and the name screen readers announce
    >
      {/* react-leaflet renders the popup's children with React, so <Link> works inside it. */}
      <Popup>
        <div className="map-popup">
          <strong>{theatre.name}</strong>
          <span>{theatre.area}</span>
          <div className="map-popup-links">
            {showLink && <Link to={`/theatres/${theatre.id}`}>Showtimes →</Link>}
            <a href={directionsUrl(theatre)} target="_blank" rel="noreferrer">
              Directions ↗
            </a>
          </div>
        </div>
      </Popup>
    </Marker>
  );
}

/**
 * Props:
 * - theatres: theatre objects from the API (ones without coordinates are skipped)
 * - activeId / onHover: which theatre is highlighted, shared with the list next to the map
 * - showLinks: show a "Showtimes" link in each popup (off on the theatre's own page)
 * - className: extra CSS class, e.g. to set the height
 */
export default function TheatreMap({ theatres, activeId = null, onHover, showLinks = true, className = "" }) {
  const located = theatres.filter(hasLocation);

  if (located.length === 0) return null;

  return (
    <MapContainer
      className={`theatre-map ${className}`}
      // A starting view; FitToPins immediately replaces it.
      center={[located[0].latitude, located[0].longitude]}
      zoom={12}
      // The page scrolls with the mouse wheel; zooming the map instead would trap the user.
      // Zoom with the +/- buttons, double-click or pinch.
      scrollWheelZoom={false}
    >
      {/*
        referrerPolicy: OpenStreetMap's tile servers BLOCK browser requests that don't say which
        website they come from (the "Referer" header): they send an "Access blocked" picture
        instead of the map. Our server tells browsers "Referrer-Policy: same-origin" (Django's
        safe default), which hides our address from every other site, OpenStreetMap included.
        This overrides it for the map tiles only: send just our site's address
        (e.g. https://movie-ticket-monitor.onrender.com/), never the page path.
      */}
      <TileLayer
        url={TILE_URL}
        attribution={ATTRIBUTION}
        maxZoom={19}
        referrerPolicy="strict-origin-when-cross-origin"
      />
      <FitToPins theatres={located} />
      {located.map((theatre) => (
        <TheatrePin
          key={theatre.id}
          theatre={theatre}
          active={theatre.id === activeId}
          onHover={onHover}
          showLink={showLinks}
        />
      ))}
    </MapContainer>
  );
}
