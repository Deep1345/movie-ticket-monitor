import { formatLabel, formatPrice, formatTime } from "../format.js";
import { StatusBadge } from "./Status.jsx";

export default function ShowtimeChip({ showtime }) {
  const closed = showtime.status === "cancelled" || showtime.status === "sold_out";
  return (
    <div className={`showtime status-${showtime.status}`}>
      <div className="showtime-time">{formatTime(showtime.start_time)}</div>
      <div className="showtime-meta">
        {formatLabel(showtime.format)} · {showtime.language} · {formatPrice(showtime.price)}
      </div>
      <div className="showtime-status">
        <StatusBadge status={showtime.status} />
        {!closed && <span className="muted small">{showtime.seats_left} seats</span>}
      </div>
    </div>
  );
}
