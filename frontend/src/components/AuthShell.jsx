import { Link } from "react-router";

import { TicketIcon } from "./Icons.jsx";

// A centred card for the sign-in and registration forms.
export default function AuthShell({ title, subtitle, children }) {
  return (
    <div className="auth-shell">
      <Link to="/" className="auth-brand">
        <span className="brand-mark">
          <TicketIcon size={16} />
        </span>
        TicketMonitor
      </Link>
      <div className="auth-panel">
        <h1>{title}</h1>
        {subtitle && <p className="muted">{subtitle}</p>}
        {children}
      </div>
    </div>
  );
}
