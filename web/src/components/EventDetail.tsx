import { useEffect, useState } from "react";
import type { Api } from "../api";
import type { EventCollection, EventFeature } from "../types";
import { SEVERITY_COLORS, TYPE_COLORS } from "../types";

const SKIP_KEYS = new Set(["id", "source", "type", "observed_at", "title", "description", "severity", "risk_score", "confidence", "external_id", "raw_ref", "license", "fetched_at", "entity_id"]);

export default function EventDetail({ feature, api, onClose }: { feature: EventFeature; api: Api; onClose: () => void }) {
  const p = feature.properties ?? ({} as EventFeature["properties"]);
  const [entityCount, setEntityCount] = useState<number | null>(null);
  const [entityEvents, setEntityEvents] = useState<EventCollection | null>(null);

  useEffect(() => {
    setEntityCount(null);
    setEntityEvents(null);
    const eid = p.entity_id as number | null | undefined;
    if (eid) api.entityEvents(eid).then((fc) => setEntityCount(fc.features.length)).catch(() => {});
  }, [feature, api, p.entity_id]);

  return (
    <div className="detail">
      <div className="detail-head">
        <span className="dot" style={{ background: TYPE_COLORS[p.type as string] || "#95a5a6" }} />
        <strong>{String(p.title ?? "Event")}</strong>
        <button className="link" onClick={onClose}>✕</button>
      </div>
      <div className="detail-body">
        <div className="kv"><span>source</span><b>{String(p.source)}</b></div>
        <div className="kv"><span>type</span><b>{String(p.type)}</b></div>
        <div className="kv"><span>observed</span><b>{String(p.observed_at)}</b></div>
        <div className="kv"><span>severity</span><b style={{ color: SEVERITY_COLORS[String(p.severity)] || "#fff" }}>{String(p.severity ?? "-")}</b></div>
        <div className="kv"><span>risk</span><b>{String(p.risk_score ?? "-")}</b></div>
        <div className="kv"><span>confidence</span><b>{String(p.confidence ?? "-")}</b></div>
        {p.description && <p className="desc">{String(p.description)}</p>}
        {Object.entries(p).filter(([k]) => !SKIP_KEYS.has(k)).map(([k, v]) => (
          <div className="kv" key={k}><span>{k}</span><b>{typeof v === "object" ? JSON.stringify(v) : String(v)}</b></div>
        ))}
        {p.raw_ref && (
          <div className="kv">
            <span>source</span>
            <a href={String(p.raw_ref)} target="_blank" rel="noreferrer">open original ↗</a>
          </div>
        )}
        {p.license && <div className="kv"><span>license</span><b>{String(p.license)}</b></div>}
        {entityCount !== null && (
          <button className="link" onClick={() => api.entityEvents(Number(p.entity_id)).then(setEntityEvents)}>
            {entityCount} event(s) for this entity
          </button>
        )}
        {entityEvents && <div className="muted small">{entityEvents.features.map((f) => String(f.properties?.title)).slice(0, 10).join(" · ")}</div>}
      </div>
    </div>
  );
}
