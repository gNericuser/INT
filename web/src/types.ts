import type { Feature, FeatureCollection, Geometry } from "geojson";

export type EventFeature = Feature<Geometry, Record<string, unknown> & {
  id?: number;
  source: string;
  type: string;
  observed_at: string;
  title: string;
  description?: string | null;
  severity?: string;
  risk_score?: number;
  confidence?: number;
  external_id?: string | null;
  raw_ref?: string | null;
  license?: string | null;
  entity_id?: number | null;
}>;

export type EventCollection = FeatureCollection<Geometry, EventFeature["properties"]>;

export interface FeedInfo {
  name: string;
  type: string;
  enabled: boolean;
  schedule_seconds: number;
  url: string | null;
  stream: boolean;
  rate_limit_rps: number;
  license: string | null;
  health: {
    status: string;
    last_run: string | null;
    last_success: string | null;
    last_error: string | null;
    events_ingested: number;
  } | null;
}

export interface Alert {
  id: number;
  name: string;
  geometry: unknown;
  keywords: string[];
  sources: string[];
  types: string[];
  active: boolean;
  created_at: string;
}

export interface AppNotification {
  id: number;
  alert_id: number | null;
  event_id: number | null;
  read: boolean;
  created_at: string;
}

export interface EntityInfo {
  id: number;
  kind: string;
  entity_key: string;
  name: string | null;
  event_count: number;
  first_seen: string;
  last_seen: string;
}

export interface Me {
  username: string;
  role: string;
}

export const EVENT_TYPES = [
  "earthquake",
  "wildfire",
  "aircraft",
  "vessel",
  "news",
  "weather_alert",
  "threat_intel",
  "poi",
  "other",
];

export const TYPE_COLORS: Record<string, string> = {
  earthquake: "#e74c3c",
  wildfire: "#e67e22",
  aircraft: "#3498db",
  vessel: "#9b59b6",
  news: "#f1c40f",
  weather_alert: "#1abc9c",
  threat_intel: "#e91e63",
  poi: "#2ecc71",
  other: "#95a5a6",
};

export const SEVERITY_COLORS: Record<string, string> = {
  low: "#7f8c8d",
  medium: "#f39c12",
  high: "#e67e22",
  critical: "#c0392b",
};
