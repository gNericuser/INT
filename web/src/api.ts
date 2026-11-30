import type { Alert, AppNotification, EntityInfo, EventCollection, FeedInfo, Me } from "./types";

const BASE = import.meta.env.VITE_API_URL || "";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export class Api {
  token: string | null = null;

  constructor(token: string | null = null) {
    this.token = token ?? localStorage.getItem("osint_token");
  }

  setToken(token: string | null) {
    this.token = token;
    if (token) localStorage.setItem("osint_token", token);
    else localStorage.removeItem("osint_token");
  }

  private async req<T>(path: string, opts: RequestInit = {}): Promise<T> {
    const headers: Record<string, string> = { "Content-Type": "application/json", ...(opts.headers as Record<string, string>) };
    if (this.token) headers["Authorization"] = `Bearer ${this.token}`;
    const resp = await fetch(`${BASE}${path}`, { ...opts, headers });
    if (resp.status === 401) throw new ApiError(401, "unauthorized");
    if (!resp.ok) {
      let detail = resp.statusText;
      try {
        detail = (await resp.json()).detail ?? detail;
      } catch { /* keep statusText */ }
      throw new ApiError(resp.status, String(detail));
    }
    if (resp.status === 204) return undefined as T;
    return resp.json() as Promise<T>;
  }

  login(username: string, password: string): Promise<{ access_token: string; username: string; role: string }> {
    return this.req("/api/auth/login", { method: "POST", body: JSON.stringify({ username, password }) });
  }

  me(): Promise<Me> {
    return this.req("/api/auth/me");
  }

  events(params: { bbox?: string; since?: string; until?: string; source?: string; type?: string; q?: string; limit?: number }): Promise<EventCollection> {
    const qs = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) if (v) qs.set(k, String(v));
    return this.req(`/api/events?${qs.toString()}`);
  }

  feeds(): Promise<FeedInfo[]> {
    return this.req("/api/feeds");
  }

  runFeed(name: string): Promise<Record<string, unknown>> {
    return this.req(`/api/feeds/${name}/run`, { method: "POST" });
  }

  alerts(): Promise<Alert[]> {
    return this.req("/api/alerts");
  }

  createAlert(body: { name: string; geometry: unknown; keywords: string[]; sources: string[]; types: string[] }): Promise<Alert> {
    return this.req("/api/alerts", { method: "POST", body: JSON.stringify(body) });
  }

  deleteAlert(id: number): Promise<void> {
    return this.req(`/api/alerts/${id}`, { method: "DELETE" });
  }

  notifications(): Promise<AppNotification[]> {
    return this.req("/api/notifications");
  }

  markRead(id: number): Promise<void> {
    return this.req(`/api/notifications/${id}/read`, { method: "POST" });
  }

  entities(): Promise<EntityInfo[]> {
    return this.req("/api/entities?limit=200");
  }

  entityEvents(id: number): Promise<EventCollection> {
    return this.req(`/api/entities/${id}/events`);
  }

  streamUrl(): string {
    const qs = this.token ? `?token=${encodeURIComponent(this.token)}` : "";
    return `${BASE}/api/events/stream${qs}`;
  }

  async export(format: "geojson" | "csv", params: { bbox?: string; since?: string; until?: string; source?: string; type?: string; q?: string }): Promise<Blob> {
    const qs = new URLSearchParams({ format });
    for (const [k, v] of Object.entries(params)) if (v) qs.set(k, v);
    const resp = await fetch(`${BASE}/api/events/export?${qs.toString()}`, {
      headers: this.token ? { Authorization: `Bearer ${this.token}` } : {},
    });
    if (!resp.ok) throw new ApiError(resp.status, "export failed");
    return resp.blob();
  }
}
