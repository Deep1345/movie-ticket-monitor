import { useAuth } from "../auth.jsx";

// A protected page (wrapped in <RequireAuth> in main.jsx). Watchlists and alerts join it later.
export default function AccountPage() {
  const { user } = useAuth();
  return (
    <>
      <h1>My account</h1>
      <dl className="details">
        <dt>Username</dt>
        <dd>{user.username}</dd>
        <dt>Email</dt>
        <dd>{user.email || <span className="muted">not set</span>}</dd>
      </dl>
      <p className="muted">Watchlists and alerts will appear here in week 2.</p>
    </>
  );
}
