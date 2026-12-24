import { useEffect, useState } from "react";
import { request, token } from "./api.js";
import AssistantPage from "./pages/AssistantPage.jsx";
import DataPage from "./pages/DataPage.jsx";
import ForecastPage from "./pages/ForecastPage.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import NewsPage from "./pages/NewsPage.jsx";
import PricingPage from "./pages/PricingPage.jsx";
import { ROLE_NAMES } from "./roles.js";
import { Brand, Icon } from "./ui.jsx";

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

  if (checking) {
    return <main className="splash" aria-label="Loading"><span className="logo"><Icon name="logo" size={24} /></span></main>;
  }
  if (!user) return <LoginPage onSignIn={setUser} />;

  const Page = PAGES[page][1];
  return (
    <div className="shell">
      <aside className="sidebar">
        <Brand />
        <nav aria-label="Main">
          {Object.entries(PAGES).map(([key, [label]]) => (
            <a key={key} href={`#${key}`} aria-current={key === page ? "page" : undefined}>
              <Icon name={key} />
              {label}
            </a>
          ))}
        </nav>
        <div className="account">
          <span className="avatar" aria-hidden="true">{user.username[0]}</span>
          <div>
            <strong>{user.username}</strong>
            <span className="muted">{ROLE_NAMES[user.role]}</span>
          </div>
          <button className="ghost" title="Sign out" aria-label="Sign out" onClick={() => { token.clear(); setUser(null); }}>
            <Icon name="signOut" />
          </button>
        </div>
      </aside>
      <Page role={user.role} />
    </div>
  );
}
