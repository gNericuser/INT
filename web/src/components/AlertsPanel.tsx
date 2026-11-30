import { useState } from "react";
import type { Api } from "../api";
import type { Alert, AppNotification, FeedInfo } from "../types";

function bboxToPolygon(w: number, s: number, e: number, n: number) {
  return {
    type: "Polygon",
    coordinates: [[[w, s], [e, s], [e, n], [w, n], [w, s]]],
  };
}

export default function AlertsPanel({
  api,
  alerts,
  notifications,
  feeds,
  onChanged,
  onMarkRead,
  canManage,
}: {
  api: Api;
  alerts: Alert[];
  notifications: AppNotification[];
  feeds: FeedInfo[];
  onChanged: () => void;
  onMarkRead: (id: number) => void;
  canManage: boolean;
}) {
  const [name, setName] = useState("");
  const [w, setW] = useState(-10);
  const [s, setS] = useState(35);
  const [e, setE] = useState(10);
  const [n, setN] = useState(55);
  const [keywords, setKeywords] = useState("");
  const [error, setError] = useState<string | null>(null);

  const sources = feeds.map((f) => f.name).join(", ");

  const create = async () => {
    setError(null);
    try {
      await api.createAlert({
        name,
        geometry: bboxToPolygon(w, s, e, n),
        keywords: keywords.split(",").map((k) => k.trim()).filter(Boolean),
        sources: [],
        types: [],
      });
      setName("");
      setKeywords("");
      onChanged();
    } catch (err) {
      setError(String(err));
    }
  };

  return (
    <div className="panel">
      <div className="panel-head"><h2>Alerts</h2></div>
      <ul className="alert-list">
        {alerts.map((a) => (
          <li key={a.id} className="alert-item">
            <span>{a.name}</span>
            <span className="muted small">{a.keywords.join(", ") || "any keyword"}</span>
            {canManage && (
              <button className="link small danger" onClick={async () => { await api.deleteAlert(a.id); onChanged(); }}>delete</button>
            )}
          </li>
        ))}
        {alerts.length === 0 && <li className="muted">No alerts yet.</li>}
      </ul>
      {canManage && (
        <div className="alert-form">
          <h3>New geofence alert</h3>
          <input placeholder="Name" value={name} onChange={(ev) => setName(ev.target.value)} />
          <div className="grid4">
            <input type="number" step="0.1" placeholder="minLon" value={w} onChange={(ev) => setW(Number(ev.target.value))} />
            <input type="number" step="0.1" placeholder="minLat" value={s} onChange={(ev) => setS(Number(ev.target.value))} />
            <input type="number" step="0.1" placeholder="maxLon" value={e} onChange={(ev) => setE(Number(ev.target.value))} />
            <input type="number" step="0.1" placeholder="maxLat" value={n} onChange={(ev) => setN(Number(ev.target.value))} />
          </div>
          <input placeholder="Keywords (comma separated)" value={keywords} onChange={(ev) => setKeywords(ev.target.value)} />
          <p className="muted small">Feeds: {sources}</p>
          {error && <div className="toast error">{error}</div>}
          <button onClick={create} disabled={!name}>Create alert</button>
        </div>
      )}
      <div className="panel-head"><h2>Notifications</h2></div>
      <ul className="notif-list">
        {notifications.slice(0, 30).map((nt) => (
          <li key={nt.id} className={nt.read ? "notif read" : "notif unread"}>
            <span>alert #{nt.alert_id} → event #{nt.event_id}</span>
            <span className="muted small">{new Date(nt.created_at).toLocaleString()}</span>
            {!nt.read && <button className="link small" onClick={() => onMarkRead(nt.id)}>mark read</button>}
          </li>
        ))}
        {notifications.length === 0 && <li className="muted">No notifications.</li>}
      </ul>
    </div>
  );
}
