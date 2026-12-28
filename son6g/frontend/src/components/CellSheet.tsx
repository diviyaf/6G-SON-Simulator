import { useMutation, useQuery } from "@tanstack/react-query";
import { Slider } from "radix-ui";
import { useEffect, useState } from "react";
import { FlaskConical, Send } from "lucide-react";
import { toast } from "sonner";
import { callTool, type Cell, type Forecast, signed, statusText, words } from "../api";
import { Button, Sheet } from "./ui";

interface Setting { now: number; min: number; max: number; max_step: number | null; unit: string }
interface Detail { settings: Record<string, Setting>; issues: string[]; poor_signal_pct: number; handover_fail_pct: number; band_ghz: number; neighbors: { id: string; load_pct: number; state: string }[]; leases: { setting: string; agent: string; for_s: number }[]; error?: string }
const SLIDERS: Record<string, string> = { set_tilt: "Tilt", set_power: "Power", set_offset: "Offset", set_hysteresis: "Handover margin" };

export function CellSheet({ cell, revision, onClose, onSelect }: { cell: Cell | null; revision: number; onClose: () => void; onSelect: (id: string) => void }) {
  return (
    <Sheet open={!!cell} onClose={onClose} title={cell?.name ?? ""} description={cell ? `${cell.id}, ${cell.layer} cell, ${cell.state === "active" ? `${cell.load_pct}% load, ${cell.users} users` : cell.state}` : ""}>
      {cell && <Body key={cell.id} cell={cell} revision={revision} onSelect={onSelect} />}
    </Sheet>
  );
}

function Body({ cell, revision, onSelect }: { cell: Cell; revision: number; onSelect: (id: string) => void }) {
  const { data } = useQuery({ queryKey: ["cell", cell.id, Math.floor(revision / 4)], queryFn: () => callTool("inspect_cell", { cell: cell.id }) as unknown as Promise<Detail>, placeholderData: (d) => d, gcTime: 5000 });
  const [draft, setDraft] = useState<Record<string, number>>({});
  const actions = Object.entries(draft).filter(([k, v]) => data?.settings?.[k] && data.settings[k].now !== v).map(([type, value]) => ({ type, cell: cell.id, value }));
  const signature = JSON.stringify(actions);
  const sim = useMutation({ mutationFn: () => callTool("simulate_change", { actions }) as unknown as Promise<Forecast & { errors?: string[] }>, onError: (e) => toast.error(e.message) });
  const send = useMutation({
    mutationFn: () => callTool("propose_change", { actions, reason: "Set by hand at the console" }) as Promise<{ status: string; errors?: string[]; hint?: string; held_by?: string }>,
    onSuccess: (r) => { const bad = r.errors?.[0] ?? (r.held_by ? `${r.held_by} is working on this cell. Try again soon.` : r.status === "rejected_by_twin" ? "The twin stopped this: it would make the network worse." : null); if (bad) toast.error(bad); else { toast(statusText[r.status] ?? r.status); setDraft({}); } },
    onError: (e) => toast.error(e.message),
  });
  const { reset } = sim;
  useEffect(() => reset(), [signature, reset]);                       // a forecast only fits the settings it was made for
  if (!data?.settings) return <p className="text-mist">{data?.error ?? "Reading the cell."}</p>;
  return (
    <div className="space-y-6">
      {data.issues.length > 0 && <ul className="space-y-1 rounded-lg bg-signal px-4 py-3 text-[#26000d]">{data.issues.map((i) => <li key={i}>{i}</li>)}</ul>}
      <dl className="grid grid-cols-2 gap-3">{([["Poor signal", `${data.poor_signal_pct}%`], ["Handovers failing", `${data.handover_fail_pct}%`], ["Band", `${data.band_ghz} GHz`], ["Cell identity", cell.pci]] as const).map(([k, v]) => <div key={k}><dt className="text-sm text-mist">{k}</dt><dd className="text-xl font-light tabular-nums">{v}</dd></div>)}</dl>
      {cell.state === "active" && (
        <div>
          <h3 className="mb-3 font-semibold">Try a change</h3>
          <div className="space-y-4">
            {Object.entries(SLIDERS).filter(([k]) => data.settings[k]).map(([k, label]) => {
              const s = data.settings[k], step = s.max_step ?? 99, v = draft[k] ?? s.now;
              return (
                <div key={k}>
                  <div className="mb-1 flex justify-between"><span>{label}</span><span className="tabular-nums">{v !== s.now && <span className="text-mist">{s.now} to </span>}{v} {s.unit}</span></div>
                  <Slider.Root value={[v]} min={Math.max(s.min, s.now - step)} max={Math.min(s.max, s.now + step)} step={0.5} onValueChange={([x]) => setDraft((d) => ({ ...d, [k]: x }))} className="relative flex h-7 items-center">
                    <Slider.Track className="h-1.5 grow rounded-full bg-deep"><Slider.Range className="absolute h-1.5 rounded-full bg-sky" /></Slider.Track><Slider.Thumb aria-label={label} className="block size-5 rounded-full bg-white" />
                  </Slider.Root>
                </div>
              );
            })}
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            <Button disabled={!actions.length || sim.isPending} onClick={() => sim.mutate()}><FlaskConical size={17} />{sim.isPending ? "Simulating" : "Try in the twin"}</Button>
            <Button look="solid" disabled={!actions.length || send.isPending} onClick={() => send.mutate()}><Send size={17} />Propose</Button>
          </div>
          {sim.data?.delta && <ForecastTable f={sim.data} />}{sim.data?.errors && <p className="mt-3 text-signal">{sim.data.errors[0]}</p>}
        </div>
      )}
      {data.leases.length > 0 && <p className="text-mist">{data.leases.map((l) => `${l.agent} holds ${l.setting} for ${l.for_s} s`).join(". ")}.</p>}
      <div><h3 className="mb-2 font-semibold">Neighbours</h3><div className="flex flex-wrap gap-2">{data.neighbors.map((n) => <Button key={n.id} onClick={() => onSelect(n.id)}>{n.id} <span className="text-mist">{n.state === "active" ? `${n.load_pct}%` : n.state}</span></Button>)}</div></div>
    </div>
  );
}

const ROWS = [["coverage_pct", "Coverage", " points", 1], ["served_pct", "Users served", " points", 1], ["immersive_pct", "Immersive served", " points", 1], ["ho_fail_pct", "Handover failures", " points", -1], ["energy_kw", "Power draw", " kW", -1]] as const;
export function ForecastTable({ f, title = "Forecast" }: { f: Forecast; title?: string }) {
  return (
    <div className="mt-4 rounded-lg bg-deep p-4">
      <h4 className="mb-2 font-semibold">{title}: goal score {signed(f.objective_delta)}</h4>
      <dl className="space-y-1">{ROWS.map(([k, label, unit, good]) => { const v = f.delta[k]; return <div key={k} className="flex justify-between gap-3"><dt className="text-mist">{label}</dt><dd className="tabular-nums">{signed(v)}{unit}{Math.abs(v) >= 0.1 && <span className={v * good > 0 ? "text-sky" : "text-signal"}> {v * good > 0 ? "better" : "worse"}</span>}</dd></div>; })}</dl>
      {f.harm.map((h) => <p key={h} className="mt-2 text-signal">{words(h)}</p>)}
    </div>
  );
}
