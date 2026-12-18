import { Link, Outlet, useLocation, useNavigate } from "react-router";

import { useAuth } from "../auth.jsx";

function UserMenu() {
  const { user, loading, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  if (loading) return null;
  if (!user) {
    const onAuthPage = ["/login", "/register"].includes(location.pathname);
    const next = onAuthPage ? "" : `?next=${encodeURIComponent(location.pathname + location.search)}`;
    return (
      <nav className="user-menu">
        <Link to={`/login${next}`}>Log in</Link>
        <Link to={`/register${next}`} className="button small">
          Register
        </Link>
      </nav>
    );
  }

  async function handleLogout() {
    await logout();
    navigate("/");
  }

  return (
    <nav className="user-menu">
      <Link to="/account">👤 {user.username}</Link>
      <button type="button" className="link-button" onClick={handleLogout}>
        Log out
      </button>
    </nav>
  );
}

export default function Layout() {
  return (
    <>
      <header className="site-header">
        <div className="header-left">
          <Link to="/" className="brand">
            🎬 Movie Ticket Monitor
          </Link>
          <span className="synthetic-label" title="All cinemas, movies and showtimes are generated test data">
            Synthetic data
          </span>
        </div>
        <UserMenu />
      </header>
      <main className="page">
        <Outlet />
      </main>
    </>
  );
}
