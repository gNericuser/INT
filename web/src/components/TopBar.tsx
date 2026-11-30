import type { Me } from "../types";

export default function TopBar({
  user,
  unread,
  onLogout,
  onExport,
  onOpenAlerts,
}: {
  user: Me;
  unread: number;
  onLogout: () => void;
  onExport: (format: "geojson" | "csv") => void;
  onOpenAlerts: () => void;
}) {
  return (
    <header className="topbar">
      <div className="brand">🌍 OSINT Fusion</div>
      <div className="spacer" />
      <button className="link" onClick={onOpenAlerts} title="Notifications">
        🔔{unread > 0 ? <span className="badge">{unread}</span> : null}
      </button>
      <button className="link" onClick={() => onExport("geojson")}>Export GeoJSON</button>
      <button className="link" onClick={() => onExport("csv")}>Export CSV</button>
      <span className="user">
        {user.username} <span className={`role role-${user.role}`}>{user.role}</span>
      </span>
      <button className="link" onClick={onLogout}>Sign out</button>
    </header>
  );
}
