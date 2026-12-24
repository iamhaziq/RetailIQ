import { useEffect, useState } from "react";
import { request, token } from "./api.js";
import AssistantPage from "./pages/AssistantPage.jsx";
import DataPage from "./pages/DataPage.jsx";
import ForecastPage from "./pages/ForecastPage.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import NewsPage from "./pages/NewsPage.jsx";
import PricingPage from "./pages/PricingPage.jsx";
import { ROLE_NAMES } from "./roles.js";

const PAGES = {
  forecast: ["Forecast", ForecastPage],
  pricing: ["Pricing", PricingPage],
  news: ["News", NewsPage],
  assistant: ["Assistant", AssistantPage],
  data: ["Data", DataPage],
};

const current = () => (PAGES[location.hash.slice(1)] ? location.hash.slice(1) : "forecast");

export default function App() {
  const [page, setPage] = useState(current);
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(() => Boolean(token.get()));

  useEffect(() => {
    const change = () => setPage(current());
    const signedOut = () => setUser(null);
    addEventListener("hashchange", change);
    addEventListener("signed-out", signedOut);
    if (token.get()) {
      request("/api/auth/me").then(setUser).catch(() => {}).finally(() => setChecking(false));
    }
    return () => {
      removeEventListener("hashchange", change);
      removeEventListener("signed-out", signedOut);
    };
  }, []);

  if (checking) return <main>Loading…</main>;
  if (!user) return <LoginPage onSignIn={setUser} />;

  const Page = PAGES[page][1];
  return (
    <>
      <nav aria-label="Main">
        <strong>RetailIQ</strong>
        {Object.entries(PAGES).map(([key, [label]]) => (
          <a key={key} href={`#${key}`} aria-current={key === page ? "page" : undefined}>{label}</a>
        ))}
        <span className="who muted">{user.username} · {ROLE_NAMES[user.role]}</span>
        <button onClick={() => { token.clear(); setUser(null); }}>Sign out</button>
      </nav>
      <Page role={user.role} />
    </>
  );
}
