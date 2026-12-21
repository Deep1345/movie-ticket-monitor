import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router";

import { useAuth } from "../auth.jsx";
import { useTheme } from "../theme.js";
import { LogOutIcon, MoonIcon, SunIcon } from "./Icons.jsx";

function ThemeToggle() {
  const { theme, toggle } = useTheme();
  const next = theme === "dark" ? "light" : "dark";
  return (
    <button type="button" className="icon-button" onClick={toggle} aria-label={`Switch to ${next} theme`} title={`Switch to ${next} theme`}>
      {theme === "dark" ? <SunIcon /> : <MoonIcon />}
    </button>
  );
}

function UserMenu() {
  const { user, loading, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  if (loading) return <div className="user-menu-placeholder" />;
  if (!user) {
    const onAuthPage = ["/login", "/register"].includes(location.pathname);
    const next = onAuthPage ? "" : `?next=${encodeURIComponent(location.pathname + location.search)}`;
    return (
      <div className="user-menu">
        <Link to={`/login${next}`} className="button button-ghost">
          Log in
        </Link>
        <Link to={`/register${next}`} className="button">
          Sign up
        </Link>
      </div>
    );
  }

  async function handleLogout() {
    await logout();
    navigate("/");
  }

  return (
    <div className="user-menu">
      <NavLink to="/watchlists" className="header-link">
        Watchlists
      </NavLink>
      <NavLink to="/account" className="user-chip">
        <span className="avatar">{(user.first_name || user.username).slice(0, 1).toUpperCase()}</span>
        <span className="user-name">{user.first_name || user.username}</span>
      </NavLink>
      <button type="button" className="icon-button" onClick={handleLogout} aria-label="Log out" title="Log out">
        <LogOutIcon />
      </button>
    </div>
  );
}

export default function Layout() {
  const location = useLocation();
  return (
    <>
      <header className="site-header">
        <div className="header-inner">
          <Link to="/" className="brand">
            <span className="brand-mark">▶</span>
            <span className="brand-text">
              Ticket<strong>Monitor</strong>
            </span>
          </Link>
          <span className="synthetic-label" title="Real cinemas and films; showtimes, prices and seats are simulated">
            Simulated shows
          </span>
          <div className="header-spacer" />
          <ThemeToggle />
          <UserMenu />
        </div>
      </header>
      {/* key = path, so each page fades in when you navigate */}
      <main className="page" key={location.pathname}>
        <Outlet />
      </main>
      <footer className="site-footer">
        Real cinemas and films · Showtimes, prices and seats are simulated, not bookable · Built for learning Django, DRF & React
      </footer>
    </>
  );
}
