import type { EntityInfo } from "../types";

export default function EntitiesPanel({ entities, onSelectEntity }: { entities: EntityInfo[]; onSelectEntity: (id: number) => void }) {
  return (
    <div className="panel">
      <div className="panel-head"><h2>Entities</h2></div>
      <ul className="entity-list">
        {entities.map((e) => (
          <li key={e.id}>
            <button className="entity-row" onClick={() => onSelectEntity(e.id)}>
              <span className="kind">{e.kind}</span>
              <span className="name">{e.name ?? e.entity_key}</span>
              <span className="muted small">{e.event_count} events</span>
            </button>
          </li>
        ))}
        {entities.length === 0 && <li className="muted">No entities yet.</li>}
      </ul>
    </div>
  );
}
