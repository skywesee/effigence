export type Period = "today" | "24h" | "week" | "month" | "all"

export interface Live {
  timestamp: string; temperature: number; humidity: number; light: number; motion: number
  relay: string; raw_current: number; acs_offset_a: number
  socket_w: number; light_w: number; watts: number; light_on: boolean
  model_daily_kwh: number; decision: string; brain_online: boolean; model: string | null
}
export interface Totals { kwh: number; cost: number; co2: number; trees?: number; peak_w?: number; hours?: number; buckets?: number }
export interface PredictionLite {
  model: string; daily_kwh: number; daily_cost: number; daily_co2: number
  per_hour_kwh: number; monthly_cost: number; decision: string; occupied: boolean
}
export interface Overview {
  period: Period; live: Live; eco: number; message: string
  measured: Required<Totals>; modelled: Totals & { daily_kwh: number }
  tariff: number; emission_factor: number; peak_now: boolean; peak_lo: number; peak_hi: number
  prediction: PredictionLite
  coverage: { first: string | null; last: string | null; buckets: number; kwh_all_time: number; seconds_measured: number }
  rollup_error: string | null
}
export interface Point {
  t: string; kwh: number; avg_w: number; max_w: number
  temp: number | null; humidity: number | null; light: number | null; occupied: number | null
  seconds: number; cost: number; co2: number; cum_kwh: number; cum_cost: number
}
export interface HistoryRow {
  bucket: string; kwh: number; avg_w: number; max_w: number; samples: number; seconds: number
  offset_a: number; avg_temp: number | null; avg_humidity: number | null; avg_light: number | null
  occupied_frac: number | null; relay_on_frac: number | null; baseline_shift: number
  cost: number; co2: number
}
export interface EventRow { timestamp: string; room: string; decision: string; occupied: boolean; message: string; kwh: number }
export interface DeviceUsage { id: string; name: string; category: string; watts: number; metered: boolean; note: string; cost_hr: number; co2_hr: number }
export interface EcoCheck { id: string; label: string; cost: number; failed: boolean; detail: string }
export interface Milestone { id: string; label: string; note: string; value: number; target: number; progress: number; earned: boolean }
export interface Eco {
  score: number; band: string; checks: EcoCheck[]
  history: { day: string; label: string; score: number; intervals: number }[]
  stats: { total_kwh: number; hours: number; intervals: number; days: number
           clean_intervals: number; waste_intervals: number; clean_pct: number; first_seen: string | null }
  milestones: Milestone[]; earned: number; peak_hours: [number, number]; history_note: string
}
export interface AssistantReply {
  intent: string; matched: string | null; question: string
  reply: string; prompts: { id: string; q: string }[]; understood: boolean
}
export interface QRow {
  motion: number; bin: number; known: boolean; prefers: "ON" | "OFF" | null
  q_off: number | null; q_on: number | null; confidence: "high" | "medium" | "low" | "new"
}
export interface Comfort {
  config: { light_on_threshold: number; temp_min_c: number; temp_max_c: number; humidity_max: number }
  acts: Record<string, boolean>
  now: { temperature: number; humidity: number; light: number; light_bin: number; occupied: boolean; light_is_on: boolean; updated: string }
  state: "cold" | "comfortable" | "warm"; note: string; humid: boolean
  rule: { action: string; why: string }
  agent: { current: QRow; learned: QRow[]; states_seen: number; states_total: number }
  light_bin_size: number
}
export interface Room { id: string; name: string }
export interface Device {
  id: string; name: string; room_id: string; category: string
  watts: number; quantity: number; essential: boolean
  room_name?: string; live_w?: number | null; metered?: boolean; state?: string
}
export interface HomeState { rooms: (Room & { devices: Device[] })[]; devices: Device[]; unassigned: Device[] }
export interface CatalogItem { name: string; label: string; category: string; watts: number; essential: boolean }
export interface Stats {
  period: Period; tariff: number
  by_hour: { hour: number; label: string; kwh: number; cost: number; avg_w: number; max_w: number; occupied: number; relay_on: number }[]
  by_day: { day: string; label: string; kwh: number; cost: number; avg_w: number; max_w: number; hours: number; temp: number | null }[]
  histogram: { range: string; intervals: number }[]
}
export interface Settings {
  home_name: string; tariff: number | null; tariff_effective: number; default_tariff: number
  notify: { tips: boolean; milestones: boolean }; rooms: string[]
}

async function j<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, init)
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || `HTTP ${r.status}`)
  return r.json()
}

export const api = {
  status: () => j<Live & { eco: number; rollup_error: string | null }>(`/api/status`),
  overview: (p: Period) => j<Overview>(`/api/overview?period=${p}`),
  series: (p: Period, g = "auto") => j<{ points: Point[] }>(`/api/series?period=${p}&granularity=${g}`),
  hourProfile: (p: Period) => j<{ hours: { hour: number; kwh: number; avg_w: number; occupied: number }[] }>(`/api/hour-profile?period=${p}`),
  history: (limit = 100, offset = 0) => j<{ rows: HistoryRow[]; total: number }>(`/api/history?limit=${limit}&offset=${offset}`),
  events: () => j<EventRow[]>(`/api/events`),
  devices: () => j<DeviceUsage[]>(`/api/devices-usage`),
  settings: () => j<Settings>(`/api/settings`),
  saveSettings: (patch: Record<string, unknown>) =>
    j<Settings>(`/api/settings`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(patch) }),
  predictions: (p: Period) => j<{ points: { t: string; kwh: number; lo: number; hi: number; cost: number; occupied: number; n: number }[] }>(`/api/predictions?period=${p}`),
  rooms: () => j<Room[]>(`/api/rooms`),
  addRoom: (name: string) => j<Room>(`/api/rooms`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name }) }),
  renameRoom: (id: string, name: string) => j<Room>(`/api/rooms/${id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name }) }),
  deleteRoom: (id: string) => j<{ ok: boolean; devices_removed: number }>(`/api/rooms/${id}`, { method: "DELETE" }),
  home: () => j<HomeState>(`/api/home`),
  devicesList: () => j<Device[]>(`/api/devices`),
  addDevice: (d: Partial<Device>) => j<Device>(`/api/devices`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(d) }),
  updateDevice: (id: string, d: Partial<Device>) => j<Device>(`/api/devices/${id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(d) }),
  deleteDevice: (id: string) => j<{ ok: boolean }>(`/api/devices/${id}`, { method: "DELETE" }),
  catalog: () => j<CatalogItem[]>(`/api/catalog`),
  eco: () => j<Eco>(`/api/eco`),
  ask: (q: string) => j<AssistantReply>(`/api/assistant?q=${encodeURIComponent(q)}`),
  askIntent: (intent: string) => j<AssistantReply>(`/api/assistant?intent=${intent}`),
  comfort: () => j<Comfort>(`/api/comfort`),
  saveComfort: (p: Record<string, number>) => j<Comfort>(`/api/comfort`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(p) }),
  stats: (p: Period) => j<Stats>(`/api/stats?period=${p}`),
  rebuild: () => j<{ ok: boolean; buckets: number }>(`/api/rebuild`, { method: "POST" }),
}
