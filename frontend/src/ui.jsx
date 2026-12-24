const PATHS = {
  logo: "M5 20v-6M12 20V4M19 20v-10",
  forecast: "M3 17l6-6 4 4 8-8M15 7h6v6",
  pricing: "M20.6 13.4l-7.2 7.2a2 2 0 0 1-2.8 0L2 12V2h10l8.6 8.6a2 2 0 0 1 0 2.8zM7 7h.01",
  news: "M4 4h13v15a2 2 0 0 0 2 2H5a1 1 0 0 1-1-1zM17 9h3v10a2 2 0 0 1-2 2M8 8h5M8 12h5M8 16h5",
  assistant: "M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2zM8 10h.01M12 10h.01M16 10h.01",
  data: "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3",
  signOut: "M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9",
  download: "M12 3v12M7 10l5 5 5-5M4 21h16",
  upload: "M12 16V4M7 9l5-5 5 5M4 20h16",
  refresh: "M21 12a9 9 0 1 1-2.6-6.4M21 3v6h-6",
  check: "M20 6L9 17l-5-5",
  alert: "M12 9v4M12 17h.01M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z",
  info: "M12 16v-4M12 8h.01M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z",
  send: "M22 2L11 13M22 2l-7 20-4-9-9-4z",
};

export function Icon({ name, size = 18 }) {
  return (
    <svg className="icon" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth={name === "logo" ? 3 : 1.9} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}

export function Brand() {
  return (
    <div className="brand">
      <span className="logo"><Icon name="logo" /></span>
      RetailIQ
    </div>
  );
}

export function PageHeader({ title, subtitle, children }) {
  return (
    <header className="page-header">
      <div>
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {children}
    </header>
  );
}

export function ErrorAlert({ children }) {
  if (!children) return null;
  return (
    <div className="alert error" role="alert">
      <Icon name="alert" />
      <span>{children}</span>
    </div>
  );
}

export function Empty({ icon, children }) {
  return (
    <div className="card empty">
      <Icon name={icon} size={28} />
      <p>{children}</p>
    </div>
  );
}

export function Loading() {
  return (
    <div role="status" aria-label="Loading">
      <div className="skeleton" />
      <div className="skeleton tall" style={{ marginTop: 20 }} />
    </div>
  );
}
