import { useState } from "react";
import { send, token } from "../api.js";
import { Brand, ErrorAlert, Icon } from "../ui.jsx";

export default function LoginPage({ onSignIn }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const { token: value, ...user } = await send("/api/auth/login", { username, password });
      token.set(value);
      onSignIn(user);
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  }

  return (
    <main className="login">
      <section className="hero">
        <Brand />
        <div>
          <h2>Know what to stock, and what to charge.</h2>
          <ul>
            <li><Icon name="forecast" /> Demand forecasts for the next 7, 14 and 28 days</li>
            <li><Icon name="pricing" /> Price recommendations within your margin limits</li>
            <li><Icon name="news" /> Market news rated by likely impact</li>
          </ul>
        </div>
        <small>Inventory forecasting and pricing intelligence</small>
      </section>
      <div className="signin">
        <form onSubmit={submit}>
          <h1>Welcome back</h1>
          <p>Sign in to your RetailIQ account.</p>
          <label>
            Username
            <input autoComplete="username" required autoFocus value={username} onChange={(e) => setUsername(e.target.value)} />
          </label>
          <label>
            Password
            <input type="password" autoComplete="current-password" required value={password}
              onChange={(e) => setPassword(e.target.value)} />
          </label>
          <ErrorAlert>{error}</ErrorAlert>
          <button className="primary" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        </form>
      </div>
    </main>
  );
}
