import { useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router";

import { useAuth } from "../auth.jsx";
import AuthShell from "../components/AuthShell.jsx";
import { FieldErrors, errorsFrom } from "../components/FormErrors.jsx";
import { safeNext } from "./LoginPage.jsx";

export default function RegisterPage() {
  const { user, register } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const next = safeNext(searchParams.get("next"));
  const [form, setForm] = useState({ first_name: "", username: "", email: "", password: "" });
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to={next} replace />;

  const update = (field) => (event) => setForm({ ...form, [field]: event.target.value });

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setErrors({});
    try {
      await register(form);
      navigate(next, { replace: true });
    } catch (error) {
      setErrors(errorsFrom(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Create your account" subtitle="Track showtimes and get notified when seats open up.">
    <form className="auth-form" onSubmit={submit}>
      <FieldErrors messages={errors._form} />
      <label className="field">
        First name (optional)
        <input autoComplete="given-name" value={form.first_name} onChange={update("first_name")} maxLength={150} />
        <FieldErrors messages={errors.first_name} />
      </label>
      <label className="field">
        Username
        <input autoComplete="username" value={form.username} onChange={update("username")} required />
        <FieldErrors messages={errors.username} />
      </label>
      <label className="field">
        Email (optional)
        <input type="email" autoComplete="email" value={form.email} onChange={update("email")} />
        <FieldErrors messages={errors.email} />
      </label>
      <label className="field">
        Password
        <input
          type="password"
          autoComplete="new-password"
          value={form.password}
          onChange={update("password")}
          required
        />
        <FieldErrors messages={errors.password} />
      </label>
      <button className="button button-block" type="submit" disabled={busy}>
        {busy ? "Creating account…" : "Create account"}
      </button>
      <p className="muted small">
        Already have an account? <Link to={`/login${next !== "/" ? `?next=${encodeURIComponent(next)}` : ""}`}>Sign in</Link>
      </p>
    </form>
    </AuthShell>
  );
}
