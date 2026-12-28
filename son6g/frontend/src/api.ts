import { QueryClient, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { toast } from "sonner";

// ---- shapes, as sent by backend/son/runtime.py ----
export type Mode = "advise" | "guarded" | "full";
export type Kpis = Record<"coverage_pct" | "served_pct" | "immersive_pct" | "ho_fail_pct" | "ping_pong_pct" | "energy_kw" | "throughput_gbps" | "peak_load_pct", number>;
export interface Intent { id: string; kpi: keyof Kpis; label: string; op: ">=" | "<="; target: number; weight: number; unit: string; met: boolean }
export interface Cell {
  id: string; name: string; layer: "macro" | "small"; state: "active" | "asleep" | "down"; load_pct: number; users: number;
  tilt: number; power: number; offset: number; hysteresis: number; pci: number; neighbors_ready: boolean; x: number; y: number; azimuth: number; just_changed: boolean;
}
export interface Forecast { objective_delta: number; delta: Kpis; harm: string[] }
export interface Change {
  change: string; status: string; agent: string; purpose: string; summary: string[]; risk: string; risk_reason: string; reason: string; at_s: number;
  forecast?: Forecast; measured?: { objective_delta: number; kpis: Kpis }; why?: string; verify_in_s?: number;
}
export interface Issue { id: string; severity: "critical" | "major" | "minor"; type: string; cells: string[]; headline: string; likely_cause: string; son_function: string }
export interface LogEntry { id: number; at_s: number; who: string; what: string; kind: string; change: string | null }
export interface Snapshot {
  revision: number; time_s: number; started_s: number; scenario: string; seed: number; mode: Mode; playing: boolean; operators_on: boolean;
  kpis: Kpis; alone: Kpis; health: number; alone_health: number; intents: Intent[]; cells: Cell[];
  users: { x: number[]; y: number[]; served: number[] }; map: { half_m: number; size: number; signal: string };
  series: { t: number; agents: number; alone: number }[]; issues: Issue[]; changes: Change[]; log: LogEntry[];
  claude: { available: boolean; running: boolean; steps: { tool: string; result: string }[]; answer: string; error: string | null };
}
export interface ToolInfo { name: string; group: string; description: string; read_only: boolean; example: object; input_schema: object }
type OnOff = { on: number; off: number };
export interface Benchmark { seeds: number; minutes: number; measured_s: number; results: Record<string, { label: string; changes: Record<string, number> } & Record<"health" | "coverage_pct" | "served_pct" | "immersive_pct" | "ho_fail_pct" | "energy_kw", OnOff>> }
export interface Catalog {
  scenarios: { id: string; label: string; does: string }[]; functions: { id: string; does: string; priority: number }[];
  operators: { name: string; functions: string[] }[]; tools: ToolInfo[]; benchmark: Benchmark | null;
}

// ---- requests ----
export class ApiError extends Error { constructor(public status: number, message: string) { super(message); } }

const KEY = "son-operator-key";
export const operatorKey = {
  get: () => { try { return sessionStorage.getItem(KEY) ?? "local"; } catch { return "local"; } },
  set: (v: string) => { try { sessionStorage.setItem(KEY, v); } catch { /* private mode: ask again next time */ } },
};

async function request<T>(method: string, path: string, body?: unknown, headers: Record<string, string> = {}): Promise<T> {
  let r: Response;
  try {
    r = await fetch(`/api${path}`, { method, headers: { ...(body === undefined ? {} : { "Content-Type": "application/json" }), ...headers }, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new ApiError(0, "The server is not answering. Check that it is running.");
  }
  if (r.status === 204) return undefined as T;
  const data = await r.json().catch(() => null);
  if (!r.ok) throw new ApiError(r.status, typeof data?.detail === "string" ? data.detail : data?.detail?.[0]?.msg ?? `The server answered with ${r.status}.`);
  return data as T;
}

export const callTool = (name: string, args: unknown) => request<Record<string, unknown>>("POST", `/tools/${name}`, args, { "X-Agent-Name": "Console user" });
const operate = (method: string, path: string, body?: unknown) => request<void>(method, `/operator${path}`, body, { "X-Operator-Key": operatorKey.get() });

export const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: 2 } } });

export const useCatalog = () => useQuery({ queryKey: ["catalog"], queryFn: () => request<Catalog>("GET", "/catalog") });
export const useSnapshot = () => useQuery({ queryKey: ["state"], queryFn: () => request<Snapshot>("GET", "/state") });

/** Live updates: the server pushes the full state after every tick, and it lands in the query cache. */
export function useLiveStream() {
  const client = useQueryClient();
  const [connected, setConnected] = useState(true);
  useEffect(() => {
    let source: EventSource | undefined, timer: ReturnType<typeof setTimeout>;
    const open = () => {
      source = new EventSource("/api/stream");
      source.onopen = () => setConnected(true);
      source.onmessage = (e) => client.setQueryData(["state"], JSON.parse(e.data) as Snapshot);
      source.onerror = () => { setConnected(false); if (source?.readyState === EventSource.CLOSED) timer = setTimeout(open, 2000); };
    };
    open();
    return () => { source?.close(); clearTimeout(timer); };
  }, [client]);
  return connected;
}

/** Controls for people. A 401 opens the key dialog. */
export function useOperator() {
  const m = useMutation({
    mutationFn: ({ method, path, body }: { method: string; path: string; body?: unknown }) => operate(method, path, body),
    onError: (e) => {
      if (e instanceof ApiError && e.status === 401) window.dispatchEvent(new Event("son:need-key"));
      else toast.error(e.message);
    },
  });
  const send = (method: string, path: string, body?: unknown, done?: string) => m.mutate({ method, path, body }, { onSuccess: () => { if (done) toast(done); } });
  return {
    pending: m.isPending,
    scenario: (scenario: string, label: string) => send("POST", "/scenario", { scenario }, `Started: ${label}`),
    settings: (s: Partial<Pick<Snapshot, "mode" | "playing" | "operators_on">>) => send("PATCH", "/settings", s),
    goal: (intent: string, target: number, weight: number) => send("PUT", "/goal", { intent, target, weight }, "Goal updated"),
    answer: (change: string, yes: boolean) => send("POST", `/changes/${change}/${yes ? "approve" : "decline"}`, undefined, yes ? `Approved ${change}` : `Declined ${change}`),
    askClaude: (prompt: string) => send("POST", "/claude", { prompt }),
    stopClaude: () => send("DELETE", "/claude"),
  };
}

// ---- words ----
export const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`;
export const words = (id: string) => { const s = id.replace(/_/g, " "); return s.charAt(0).toUpperCase() + s.slice(1); };
export const signed = (v: number) => (v > 0 ? "+" : "") + (Math.round(v * 10) / 10);
export const statusText: Record<string, string> = {
  verifying: "Measuring", verified: "Kept", rolled_back: "Undone", rejected_by_twin: "Stopped by twin", awaiting_approval: "Waiting for you", declined: "Declined", expired: "Expired", applied: "Applied",
};
