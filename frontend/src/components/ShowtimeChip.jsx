import { formatLabel, formatPrice, formatTime } from "../format.js";
import { StatusBadge } from "./Status.jsx";

export default function ShowtimeChip({ showtime }) {
  const closed = showtime.status === "cancelled" || showtime.status === "sold_out";
  return (
    <div
      className={`showtime status-${showtime.status}`}
      title={`${formatTime(showtime.start_time)} · ${formatLabel(showtime.format)} · ${showtime.language}`}
    >
      <div className="showtime-top">
        <span className="showtime-time">{formatTime(showtime.start_time)}</span>
        <span className="showtime-format">{formatLabel(showtime.format)}</span>
      </div>
      <div className="showtime-meta">
        {showtime.language} · {formatPrice(showtime.price)}
      </div>
      <div className="showtime-bottom">
        <StatusBadge status={showtime.status} />
        {!closed && <span className="seats">{showtime.seats_left} left</span>}
      </div>
    </div>
  );
}
