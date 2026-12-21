import { useAuth } from "../auth.jsx";
import { TicketIcon } from "../components/Icons.jsx";

// A protected page (wrapped in <RequireAuth> in main.jsx). Watchlists and alerts join it later.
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
          <h3>Watchlists &amp; alerts are coming</h3>
          <p className="muted">
            Soon you'll be able to watch a movie, theatre or format and get a live alert when seats open up, a show
            starts filling fast, or a new showtime appears.
          </p>
        </div>
      </div>
    </>
  );
}
