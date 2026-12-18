import { FORMATS, formatDay, nextDays } from "../format.js";

// Date chips: "All dates" plus the next 7 days. value = "" or "YYYY-MM-DD".
export function DateChips({ value, onChange }) {
  const days = nextDays(7);
  return (
    <div className="chips" role="group" aria-label="Date">
      <button type="button" className={value ? "chip" : "chip active"} onClick={() => onChange("")}>
        All dates
      </button>
      {days.map((day, index) => (
        <button
          key={day}
          type="button"
          className={value === day ? "chip active" : "chip"}
          onClick={() => onChange(day)}
        >
          {index === 0 ? "Today" : index === 1 ? "Tomorrow" : formatDay(day)}
        </button>
      ))}
    </div>
  );
}

export function FormatSelect({ value, onChange }) {
  return (
    <label className="field">
      Format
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
