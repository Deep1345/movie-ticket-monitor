import { Link, Navigate, NavLink, Outlet, useLocation, useNavigate } from "react-router";

import { useAuth } from "../auth.jsx";
import { useTheme } from "../theme.js";
import { useUnread, UnreadProvider } from "../unread.jsx";
import { BellIcon, LogOutIcon, MoonIcon, SunIcon, TicketIcon } from "./Icons.jsx";

function ThemeToggle() {
  const { theme, toggle } = useTheme();
  const next = theme === "dark" ? "light" : "dark";
  return (
    <button type="button" className="icon-button" onClick={toggle} aria-label={`Switch to ${next} theme`} title={`Switch to ${next} theme`}>
      {theme === "dark" ? <SunIcon /> : <MoonIcon />}
    </button>
  );
}

// The bell in the header: links to the Alerts page, with the number of unread alerts on it.
function AlertsBell() {
  const { count } = useUnread();
  const label = count ? `Alerts, ${count} unread` : "Alerts";
  return (
    <NavLink to="/alerts" className="icon-button bell" aria-label={label} title={label}>
      <BellIcon />
      {count > 0 && <span className="badge">{count > 99 ? "99+" : count}</span>}
    </NavLink>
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
          Sign in
        </Link>
        <Link to={`/register${next}`} className="button">
          Create account
        </Link>
      </div>
    );
  }

  async function handleLogout() {
    await logout();
    navigate("/");
  }

  const initial = (user.first_name || user.username).slice(0, 1).toUpperCase();
  const name = user.first_name || user.username;

  return (
    <div className="user-menu">
      {/* Managers have no watchlists, so no alerts and no account settings: just their name. */}
      {user.is_theatre_manager ? (
        <span className="user-chip">
          <span className="avatar">{initial}</span>
          <span className="user-name">{name}</span>
          <span className="pill">Manager</span>
        </span>
      ) : (
        <>
          <AlertsBell />
          <NavLink to="/account" className="user-chip">
            <span className="avatar">{initial}</span>
            <span className="user-name">{name}</span>
          </NavLink>
        </>
      )}
      <button type="button" className="icon-button" onClick={handleLogout} aria-label="Log out" title="Log out">
        <LogOutIcon />
      </button>
    </div>
  );
}

export default function Layout() {
  const location = useLocation();
  const { user } = useAuth();
  // A theatre manager account is only for managing shows (Day 14b): every other page sends it
  // to /manage. Normal users and visitors see the site as before.
  const isManager = Boolean(user?.is_theatre_manager);
  const managerElsewhere = isManager && !location.pathname.startsWith("/manage");
  return (
    <UnreadProvider>
      <header className="site-header">
        <div className="header-inner">
          <Link to={isManager ? "/manage" : "/"} className="brand">
            <span className="brand-mark">
              <TicketIcon size={16} />
            </span>
            <span className="brand-text">TicketMonitor</span>
          </Link>
          <nav className="main-nav" aria-label="Main">
            {isManager ? (
              <NavLink to="/manage" className="header-link">
                Manage
              </NavLink>
            ) : (
              <>
                <NavLink to="/" end className="header-link">
                  Cities
                </NavLink>
                {user && (
                  <NavLink to="/watchlists" className="header-link">
                    Watchlists
                  </NavLink>
                )}
              </>
            )}
          </nav>
          <div className="header-spacer" />
          <ThemeToggle />
          <UserMenu />
        </div>
      </header>
      {/* key = path, so each page fades in when you navigate */}
      <main className="page" key={location.pathname}>
        {managerElsewhere ? <Navigate to="/manage" replace /> : <Outlet />}
      </main>
      <footer className="site-footer">
        <div className="footer-inner">
          <span>© {new Date().getFullYear()} TicketMonitor</span>
          <span className="muted">Showtimes and seat availability across India</span>
        </div>
      </footer>
    </UnreadProvider>
  );
}
