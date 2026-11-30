import { useEffect, useState } from "react";
import { EVENT_TYPES } from "../types";

export default function FilterBar({
  typeFilter,
  onTypeChange,
  query,
  onQueryChange,
  hoursBack,
  onHoursChange,
  count,
}: {
  typeFilter: string;
  onTypeChange: (t: string) => void;
  query: string;
  onQueryChange: (q: string) => void;
  hoursBack: number;
  onHoursChange: (h: number) => void;
  count: number;
}) {
  const [draft, setDraft] = useState(query);
  useEffect(() => setDraft(query), [query]);
  useEffect(() => {
    const t = window.setTimeout(() => onQueryChange(draft), 400);
    return () => window.clearTimeout(t);
  }, [draft, onQueryChange]);

  return (
    <div className="filterbar">
      <input className="search" placeholder="Search title/description…" value={draft} onChange={(e) => setDraft(e.target.value)} />
      <select value={typeFilter} onChange={(e) => onTypeChange(e.target.value)}>
        <option value="">All types</option>
        {EVENT_TYPES.map((t) => (
          <option key={t} value={t}>{t}</option>
        ))}
      </select>
      <label className="slider">
        <span>Last {hoursBack}h</span>
        <input type="range" min={1} max={168} value={hoursBack} onChange={(e) => onHoursChange(Number(e.target.value))} />
      </label>
      <span className="count">{count} events</span>
    </div>
  );
}
