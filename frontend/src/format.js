// Display helpers. All dates and times are shown in Indian time.
const TZ = "Asia/Kolkata";

const timeFormat = new Intl.DateTimeFormat("en-IN", { timeZone: TZ, hour: "numeric", minute: "2-digit" });
const dayFormat = new Intl.DateTimeFormat("en-IN", { timeZone: TZ, weekday: "short", day: "numeric", month: "short" });
const keyFormat = new Intl.DateTimeFormat("en-CA", { timeZone: TZ }); // gives YYYY-MM-DD

export const formatTime = (iso) => timeFormat.format(new Date(iso));

// "2026-12-19T19:45:00+05:30" -> "2026-12-19" (the Indian calendar day)
export const dayKey = (iso) => keyFormat.format(new Date(iso));

// "2026-12-19" -> "Sat, 19 Dec"
// "2026-12-24" -> "24 Dec 2026" (a calendar date, e.g. a release date).
const fullDateFormat = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" });
export const formatDate = (key) => fullDateFormat.format(new Date(`${key}T12:00:00+05:30`));
export const formatDay = (key) => dayFormat.format(new Date(`${key}T12:00:00+05:30`));

export const todayKey = () => keyFormat.format(new Date());

// The next `count` Indian calendar days, as YYYY-MM-DD keys, starting today.
export function nextDays(count) {
  const start = new Date(`${todayKey()}T12:00:00+05:30`);
  return Array.from({ length: count }, (_, index) =>
    keyFormat.format(new Date(start.getTime() + index * 24 * 60 * 60 * 1000)),
  );
}

export const formatPrice = (price) => `₹${Number(price).toLocaleString("en-IN")}`;

export const FORMATS = [
  { value: "2D", label: "2D" },
  { value: "3D", label: "3D" },
  { value: "IMAX_2D", label: "IMAX 2D" },
  { value: "IMAX_3D", label: "IMAX 3D" },
  { value: "4DX", label: "4DX" },
];
export const formatLabel = (value) => FORMATS.find((f) => f.value === value)?.label ?? value;

export const STATUS_LABELS = {
  available: "Available",
  filling_fast: "Filling fast",
  sold_out: "Sold out",
  cancelled: "Cancelled",
};

export const formatRuntime = (minutes) => `${Math.floor(minutes / 60)}h ${minutes % 60}m`;

// Groups items by key, keeping first-seen order: [[key, items], ...]
export function groupBy(items, keyOf) {
  const groups = new Map();
  for (const item of items) {
    const key = keyOf(item);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(item);
  }
  return [...groups.entries()];
}

// The changes a watchlist can alert about (backend: watchlists/models.py EventType).
export const EVENT_TYPES = [
  { value: "new_movie_in_city", label: "Movie arrives in the city" },
  { value: "new_showtime", label: "New showtime" },
  { value: "seats_available", label: "Seats available again" },
  { value: "filling_fast", label: "Filling fast" },
  { value: "sold_out", label: "Sold out" },
  { value: "cancelled", label: "Cancelled" },
];
export const eventTypeLabel = (value) => EVENT_TYPES.find((e) => e.value === value)?.label ?? value;

// "just now", "5 min ago", "3 hr ago", "2 days ago"; older than a week: "21 Dec".
const relative = new Intl.RelativeTimeFormat("en", { numeric: "auto", style: "short" });
export function timeAgo(iso) {
  const seconds = Math.round((new Date(iso).getTime() - Date.now()) / 1000);
  const abs = Math.abs(seconds);
  if (abs < 45) return "just now";
  if (abs < 3600) return relative.format(Math.round(seconds / 60), "minute");
  if (abs < 86400) return relative.format(Math.round(seconds / 3600), "hour");
  if (abs < 7 * 86400) return relative.format(Math.round(seconds / 86400), "day");
  return dayFormat.format(new Date(iso));
}
