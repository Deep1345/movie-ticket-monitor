import { Link } from "react-router";

import { useAuth } from "../auth.jsx";
import { TicketIcon } from "../components/Icons.jsx";

// A protected page (wrapped in <RequireAuth> in main.jsx). Alerts join it later.
export default function AccountPage() {
  const { user } = useAuth();
  return (
    <>
      <section className="profile-card">
        <span className="avatar avatar-lg">{(user.first_name || user.username).slice(0, 1).toUpperCase()}</span>
        <div>
          <h1>{user.first_name || user.username}</h1>
          {/* With a first name as the heading, still show the username so people know what to log in with. */}
          <p className="muted">
            {user.first_name ? `@${user.username} · ` : ""}
            {user.email || "No email set"}
          </p>
        </div>
      </section>
      <div className="coming-soon">
        <TicketIcon size={28} />
        <div>
          <h3>Your watchlists</h3>
          <p className="muted">
            Watch a movie, theatre or format. Live alerts, when seats open up, a show starts filling fast or a new
            showtime appears, are coming soon.
          </p>
          <p>
            <Link to="/watchlists" className="button button-small">
              Manage watchlists
            </Link>
          </p>
        </div>
      </div>
    </>
  );
}
