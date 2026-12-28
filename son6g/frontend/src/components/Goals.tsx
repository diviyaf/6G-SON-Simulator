import { useState } from "react";
import { Popover, Slider } from "radix-ui";
import { SlidersHorizontal } from "lucide-react";
import { type Intent, type Snapshot, useOperator } from "../api";
import { Button, cx, field } from "./ui";

/** Where a value sits between "far off" and "well past", with the target at 70% of the bar. */
function place(i: Intent, v: number) {
  const span = i.op === ">=" ? (100 - i.target) / 0.3 || 1 : i.target / 0.7;
  const at = i.op === ">=" ? 0.7 + (v - i.target) / span : v / span;
  return Math.max(0.02, Math.min(1, at)) * 100;
}

export function Goals({ snap }: { snap: Snapshot }) {
  return (
    <ul className="divide-y divide-edge">
      {snap.intents.map((i) => (
        <li key={i.id} className="grid grid-cols-[minmax(0,1fr)_auto_auto] items-center gap-x-3 py-2.5 first:pt-0 last:pb-0">
          <div>
            <div>{i.label}</div>
            <div className="text-sm text-mist">{i.met ? "Met" : "Missed"}. Left alone: {snap.alone[i.kpi].toFixed(1)}</div>
          </div>
          <div className={cx("text-[26px] leading-none font-light tabular-nums", !i.met && "text-signal")}>{snap.kpis[i.kpi].toFixed(1)}<span className="text-base">{i.unit}</span></div>
          <GoalEditor intent={i} />
          <div className="relative col-span-3 mt-2 h-1.5 rounded-full bg-deep" aria-hidden>
            <div className={cx("h-full rounded-full transition-[width] duration-500", i.met ? "bg-sky" : "bg-signal")} style={{ width: `${place(i, snap.kpis[i.kpi])}%` }} />
            <div className="absolute -top-1 h-3.5 w-0.5 bg-white" style={{ left: "70%" }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

function GoalEditor({ intent }: { intent: Intent }) {
  const op = useOperator();
  const [open, setOpen] = useState(false), [target, setTarget] = useState(""), [weight, setWeight] = useState(1);
  const show = (v: boolean) => { if (v) { setTarget(String(intent.target)); setWeight(intent.weight); } setOpen(v); };
  return (
    <Popover.Root open={open} onOpenChange={show}>
      <Popover.Trigger asChild>
        <Button look="quiet" className="px-2.5 text-sm tabular-nums" aria-label={`Change the goal for ${intent.label}, now ${intent.op === ">=" ? "at least" : "at most"} ${intent.target}`}>{intent.op === ">=" ? "min" : "max"} {intent.target}<SlidersHorizontal size={15} /></Button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content align="end" sideOffset={6} collisionPadding={12} className="z-50 w-72 rounded-xl border border-control bg-rise p-4 shadow-2xl">
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); if (target.trim() && Number.isFinite(+target)) { op.goal(intent.id, +target, weight); setOpen(false); } }}>
            <label className="block">{intent.label}: {intent.op === ">=" ? "at least" : "at most"}{intent.unit === "%" ? " (%)" : ` (${intent.unit.trim()})`}<input className={cx(field, "mt-1")} type="number" step="any" value={target} onChange={(e) => setTarget(e.target.value)} /></label>
            <div>
              <div className="mb-2 flex justify-between"><span>Importance</span><span className="tabular-nums">{weight}</span></div>
              <Slider.Root value={[weight]} onValueChange={([v]) => setWeight(v)} min={0} max={5} step={1} className="relative flex h-6 items-center">
                <Slider.Track className="h-1.5 grow rounded-full bg-deep"><Slider.Range className="absolute h-1.5 rounded-full bg-sky" /></Slider.Track>
                <Slider.Thumb aria-label="Importance" className="block size-5 rounded-full bg-white" />
              </Slider.Root>
            </div>
            <Button type="submit" look="solid" className="w-full">Save goal</Button>
          </form>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
