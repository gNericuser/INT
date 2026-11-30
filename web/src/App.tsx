import { useCallback, useEffect, useMemo, useState } from "react";
import { useAuth } from "./auth";
import MapView from "./map/MapView";
import Login from "./components/Login";
import TopBar from "./components/TopBar";
import LayerPanel from "./components/LayerPanel";
import FilterBar from "./components/FilterBar";
import EventDetail from "./components/EventDetail";
import AlertsPanel from "./components/AlertsPanel";
import EntitiesPanel from "./components/EntitiesPanel";
import type { Alert, AppNotification, EntityInfo, EventFeature, FeedInfo } from "./types";

type Tab = "layers" | "alerts" | "entities";

export default function App() {
  const { api, user, loading, login, logout } = useAuth();
  const [features, setFeatures] = useState<EventFeature[]>([]);
  const [feeds, setFeeds] = useState<FeedInfo[]>([]);
  const [activeSources, setActiveSources] = useState<Set<string>>(new Set());
  const [typeFilter, setTypeFilter] = useState("");
  const [query, setQuery] = useState("");
  const [hoursBack, setHoursBack] = useState(24);
  const [bbox, setBbox] = useState<string | null>(null);
  const [selected, setSelected] = useState<EventFeature | null>(null);
  const [tab, setTab] = useState<Tab>("layers");
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [notifications, setNotifications] = useState<AppNotification[]>([]);
  const [entities, setEntities] = useState<EntityInfo[]>([]);
  const [error, setError] = useState<string | null>(null);

  const loadFeeds = useCallback(async () => {
    try {
      const f = await api.feeds();
      setFeeds(f);
      setActiveSources((prev) => {
        if (prev.size === 0) return new Set(f.map((x) => x.name));
        return prev;
      });
    } catch (e) {
      setError(String(e));
    }
  }, [api]);

  const loadEvents = useCallback(async () => {
    try {
      const since = hoursBack < 8760 ? new Date(Date.now() - hoursBack * 3600_000).toISOString() : undefined;
      const fc = await api.events({
        bbox: bbox ?? undefined,
        since,
        type: typeFilter || undefined,
        q: query || undefined,
        limit: 5000,
      });
      setFeatures(fc.features as unknown as EventFeature[]);
      setError(null);
    } catch (e) {
      setError(String(e));
    }
  }, [api, bbox, hoursBack, typeFilter, query]);

  useEffect(() => {
    if (user) {
      loadFeeds();
      loadEvents();
    }
  }, [user, loadFeeds, loadEvents]);

  useEffect(() => {
    if (!user) return;
    const es = new EventSource(api.streamUrl());
    es.onmessage = (ev) => {
      try {
        const f = JSON.parse(ev.data) as EventFeature;
        setFeatures((prev) => [f, ...prev].slice(0, 5000));
      } catch { /* ignore malformed frames */ }
    };
    return () => es.close();
  }, [api, user]);

  useEffect(() => {
    if (!user) return;
    const refresh = () => {
      api.alerts().then(setAlerts).catch(() => {});
      api.notifications().then(setNotifications).catch(() => {});
      api.entities().then(setEntities).catch(() => {});
    };
    refresh();
    const t = window.setInterval(refresh, 30_000);
    return () => window.clearInterval(t);
  }, [api, user]);

  const unread = useMemo(() => notifications.filter((n) => !n.read).length, [notifications]);

  const onExport = useCallback(
    async (format: "geojson" | "csv") => {
      const since = hoursBack < 8760 ? new Date(Date.now() - hoursBack * 3600_000).toISOString() : undefined;
      const blob = await api.export(format, { bbox: bbox ?? undefined, since, type: typeFilter || undefined, q: query || undefined });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `osint-events-${Date.now()}.${format === "csv" ? "csv" : "geojson"}`;
      a.click();
      URL.revokeObjectURL(url);
    },
    [api, bbox, hoursBack, typeFilter, query]
  );

  if (loading) return <div className="boot">Loading…</div>;
  if (!user) return <Login onLogin={login} />;

  return (
    <div className="app">
      <TopBar user={user} unread={unread} onLogout={logout} onExport={onExport} onOpenAlerts={() => setTab("alerts")} />
      <div className="main">
        <div className="map-wrap">
          <MapView
            features={features}
            activeSources={activeSources}
            selectedId={(selected?.properties?.id as number) ?? null}
            onBoundsChange={setBbox}
            onSelect={setSelected}
          />
          <FilterBar typeFilter={typeFilter} onTypeChange={setTypeFilter} query={query} onQueryChange={setQuery} hoursBack={hoursBack} onHoursChange={setHoursBack} count={features.length} />
          {selected && <EventDetail feature={selected} api={api} onClose={() => setSelected(null)} />}
          {error && <div className="toast error">{error}</div>}
        </div>
        <aside className="sidebar">
          <div className="tabs">
            <button className={tab === "layers" ? "active" : ""} onClick={() => setTab("layers")}>Feeds</button>
            <button className={tab === "alerts" ? "active" : ""} onClick={() => setTab("alerts")}>
              Alerts{unread > 0 ? ` (${unread})` : ""}
            </button>
            <button className={tab === "entities" ? "active" : ""} onClick={() => setTab("entities")}>Entities</button>
          </div>
          {tab === "layers" && (
            <LayerPanel
              feeds={feeds}
              activeSources={activeSources}
              onToggle={(name) =>
                setActiveSources((prev) => {
                  const next = new Set(prev);
                  if (next.has(name)) next.delete(name);
                  else next.add(name);
                  return next;
                })
              }
              onRun={async (name) => {
                await api.runFeed(name);
                loadFeeds();
              }}
              onRefresh={loadFeeds}
              canRun={user.role === "analyst" || user.role === "admin"}
            />
          )}
          {tab === "alerts" && (
            <AlertsPanel
              api={api}
              alerts={alerts}
              notifications={notifications}
              feeds={feeds}
              onChanged={() => api.alerts().then(setAlerts)}
              onMarkRead={(id) => api.markRead(id).then(() => api.notifications().then(setNotifications))}
              canManage={user.role === "analyst" || user.role === "admin"}
            />
          )}
          {tab === "entities" && <EntitiesPanel entities={entities} onSelectEntity={async (id) => {
            const fc = await api.entityEvents(id);
            setFeatures(fc.features as unknown as EventFeature[]);
          }} />}
        </aside>
      </div>
    </div>
  );
}
