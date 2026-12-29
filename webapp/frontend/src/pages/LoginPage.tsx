import { useEffect, useState, type FormEvent } from "react";
import { api } from "../lib/api";
import type { LoginResponse } from "../types";
import { BrandMarks } from "../components/Topbar";

export function LoginPage() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    document.title = "Admin Login · Scale Monitor";
  }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await api<LoginResponse>("POST", "/api/login", { username: username.trim(), password });
      window.location.href = "/admin";
    } catch (ex) {
      setError((ex as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-wrap">
      <form className="card login-card" id="loginForm" onSubmit={submit} aria-describedby={error ? "error" : undefined}>
        <div className="login-brand">
          <BrandMarks large />
          <div>
            <h1>Scale Monitor</h1>
            <p>Admin sign in</p>
          </div>
        </div>

        <div className="field">
          <label htmlFor="username">Username</label>
          <input
            id="username" autoComplete="username" required autoFocus
            value={username} onChange={(e) => setUsername(e.target.value)}
            aria-invalid={error ? true : undefined}
          />
        </div>
        <div className="field">
          <label htmlFor="password">Password</label>
          <input
            id="password" type="password" autoComplete="current-password" required
            value={password} onChange={(e) => setPassword(e.target.value)}
            aria-invalid={error ? true : undefined}
          />
        </div>
        <button className="btn-block btn-lg" type="submit" id="loginBtn" disabled={busy} aria-busy={busy}>
          {busy && <span className="spinner" aria-hidden="true" />}
          {busy ? "Signing in…" : "Sign in"}
        </button>
        <div className="error" id="error" role="alert">{error}</div>

        <p className="login-foot">Patients don't need an account. They open their scale by scanning its QR code.</p>
      </form>
    </div>
  );
}
