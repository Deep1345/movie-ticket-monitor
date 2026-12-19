import { useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router";

import { useAuth } from "../auth.jsx";
import AuthShell from "../components/AuthShell.jsx";
import { FieldErrors, errorsFrom } from "../components/FormErrors.jsx";

// Only follow "next" links inside this site (never to another website).
export function safeNext(value) {
  return value && value.startsWith("/") && !value.startsWith("//") ? value : "/";
}

export default function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const next = safeNext(searchParams.get("next"));
  const [form, setForm] = useState({ username: "", password: "" });
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to={next} replace />;

  const update = (field) => (event) => setForm({ ...form, [field]: event.target.value });

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setErrors({});
    try {
      await login(form.username, form.password);
      navigate(next, { replace: true });
    } catch (error) {
      setErrors(errorsFrom(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Welcome back" subtitle="Log in to manage your watchlists and alerts.">
    <form className="auth-form" onSubmit={submit}>
      <FieldErrors messages={errors._form} />
      <label className="field">
        Username
        <input autoComplete="username" value={form.username} onChange={update("username")} required />
        <FieldErrors messages={errors.username} />
      </label>
      <label className="field">
        Password
        <input
          type="password"
          autoComplete="current-password"
          value={form.password}
          onChange={update("password")}
          required
        />
        <FieldErrors messages={errors.password} />
      </label>
      <button className="button button-block" type="submit" disabled={busy}>
        {busy ? "Logging in…" : "Log in"}
      </button>
      <p className="muted small">
        No account? <Link to={`/register${next !== "/" ? `?next=${encodeURIComponent(next)}` : ""}`}>Register</Link>
      </p>
    </form>
    </AuthShell>
  );
}
