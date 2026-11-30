import type { FeedInfo } from "../types";
import { TYPE_COLORS } from "../types";

const STATUS_COLOR: Record<string, string> = { ok: "#2ecc71", error: "#e74c3c", disabled: "#7f8c8d", skipped: "#f39c12", unknown: "#7f8c8d" };

export default function LayerPanel({
  feeds,
  activeSources,
  onToggle,
  onRun,
  onRefresh,
  canRun,
}: {
  feeds: FeedInfo[];
  activeSources: Set<string>;
  onToggle: (name: string) => void;
  onRun: (name: string) => Promise<void>;
  onRefresh: () => void;
  canRun: boolean;
}) {
  return (
    <div className="panel">
      <div className="panel-head">
        <h2>Data feeds</h2>
        <button className="link" onClick={onRefresh}>Refresh</button>
      </div>
      <ul className="feed-list">
        {feeds.map((f) => (
          <li key={f.name} className="feed-item">
            <label className="feed-row">
              <input type="checkbox" checked={activeSources.has(f.name)} onChange={() => onToggle(f.name)} />
              <span className="dot" style={{ background: TYPE_COLORS[f.type] || "#95a5a6" }} />
              <span className="feed-name">{f.name}</span>
              <span className="health" style={{ color: STATUS_COLOR[f.health?.status ?? "unknown"] }} title={f.health?.last_error ?? f.health?.status}>
                {f.health?.status ?? "unknown"}
              </span>
            </label>
            <div className="feed-meta">
              <span>{f.type}</span>
              <span>{f.stream ? "stream" : `every ${f.schedule_seconds}s`}</span>
              <span>ingested: {f.health?.events_ingested ?? 0}</span>
              {canRun && f.enabled && (
                <button className="link small" onClick={() => onRun(f.name).catch(console.error)}>Run now</button>
              )}
            </div>
          </li>
        ))}
        {feeds.length === 0 && <li className="muted">No feeds discovered.</li>}
      </ul>
    </div>
  );
}
