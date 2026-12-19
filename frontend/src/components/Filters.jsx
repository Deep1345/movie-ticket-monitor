import { FORMATS, nextDays } from "../format.js";

const weekday = new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", weekday: "short" });
const dayNum = new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", day: "numeric" });
const month = new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", month: "short" });
const atNoon = (key) => new Date(`${key}T12:00:00+05:30`);

// Booking-app style date strip: "All" plus the next 7 days. value = "" or "YYYY-MM-DD".
export function DateChips({ value, onChange }) {
  const days = nextDays(7);
  return (
    <div className="date-strip" role="group" aria-label="Choose a date">
      <button
        type="button"
        className={value ? "date-chip" : "date-chip active"}
        aria-pressed={!value}
        onClick={() => onChange("")}
      >
        <span className="date-chip-top">Any</span>
        <span className="date-chip-day">All</span>
        <span className="date-chip-bottom">dates</span>
      </button>
      {days.map((day, index) => (
        <button
          key={day}
          type="button"
          className={value === day ? "date-chip active" : "date-chip"}
          aria-pressed={value === day}
          onClick={() => onChange(day)}
        >
          <span className="date-chip-top">{index === 0 ? "Today" : weekday.format(atNoon(day))}</span>
          <span className="date-chip-day">{dayNum.format(atNoon(day))}</span>
          <span className="date-chip-bottom">{month.format(atNoon(day))}</span>
        </button>
      ))}
    </div>
  );
}

export function FormatSelect({ value, onChange }) {
  return (
    <label className="select-field">
      <span>Format</span>
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        <option value="">Any format</option>
        {FORMATS.map((format) => (
          <option key={format.value} value={format.value}>
            {format.label}
          </option>
        ))}
      </select>
    </label>
  );
}

// Reads/writes one URL query parameter, so filters live in the URL (shareable, back button works).
export function useParamSetter(searchParams, setSearchParams) {
  return (name) => (value) => {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(name, value);
    else next.delete(name);
    setSearchParams(next, { replace: true });
  };
}
