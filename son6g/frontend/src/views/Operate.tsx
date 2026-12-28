import { DropdownMenu } from "radix-ui";
import { ChevronDown, Pause, Play } from "lucide-react";
import { type Catalog, type Mode, type Snapshot, useOperator } from "../api";
import { Activity } from "../components/Activity";
import { Approvals } from "../components/Approvals";
import { Goals } from "../components/Goals";
import { HealthChart } from "../components/HealthChart";
import { NetworkMap } from "../components/NetworkMap";
import { Button, Panel, Segmented, Switch } from "../components/ui";

const modes: { value: Mode; label: string; hint: string }[] = [
  { value: "advise", label: "Ask me always", hint: "Every change waits for a person" },
  { value: "guarded", label: "Ask me when risky", hint: "High-risk changes wait for a person" },
  { value: "full", label: "Run alone", hint: "Only goal changes wait. The other checks still apply" },
];

export function Operate({ snap, catalog, selected, onSelect }: { snap: Snapshot; catalog: Catalog; selected: string | null; onSelect: (id: string) => void }) {
  const op = useOperator(), scenario = catalog.scenarios.find((s) => s.id === snap.scenario)!;
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
        <DropdownMenu.Root>
          <DropdownMenu.Trigger asChild><Button>Situation: <b className="font-semibold">{scenario.label}</b><ChevronDown size={17} /></Button></DropdownMenu.Trigger>
          <DropdownMenu.Portal>
            <DropdownMenu.Content align="start" sideOffset={6} collisionPadding={12} className="z-50 w-[min(380px,calc(100vw-24px))] rounded-xl border border-control bg-rise p-1.5 shadow-2xl">
              {catalog.scenarios.map((s) => <DropdownMenu.Item key={s.id} onSelect={() => op.scenario(s.id, s.label)} className="cursor-pointer rounded-lg px-3 py-2 outline-none data-[highlighted]:bg-sea"><div className="font-semibold">{s.label}</div><div className="text-sm text-mist">{s.does}</div></DropdownMenu.Item>)}
            </DropdownMenu.Content>
          </DropdownMenu.Portal>
        </DropdownMenu.Root>
        <div className="flex flex-wrap items-center gap-2"><span className="text-mist">Autonomy</span><Segmented value={snap.mode} onChange={(mode) => op.settings({ mode })} options={modes} label="Autonomy" /></div>
        <Switch checked={snap.operators_on} onChange={(operators_on) => op.settings({ operators_on })} label="Built-in agents" />
        <Button onClick={() => op.settings({ playing: !snap.playing })}>{snap.playing ? <><Pause size={17} />Pause</> : <><Play size={17} />Resume</>}</Button>
      </div>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
        <div>
          <NetworkMap snap={snap} selected={selected} onSelect={onSelect} />
          <p className="mt-2 text-sm text-mist">Lighter ground is better signal. Petals fill with load, and a ring marks a cell that was just changed. Pink dots are people not getting their service.</p>
          <label className="mt-2 flex items-center gap-2 text-sm text-mist">Open a cell
            <select className="min-h-10 rounded-lg border border-control bg-deep px-2 text-base text-white" value={selected ?? ""} onChange={(e) => e.target.value && onSelect(e.target.value)}><option value="">Choose</option>{snap.cells.map((c) => <option key={c.id} value={c.id}>{c.id} {c.name}</option>)}</select>
          </label>
        </div>
        <div className="flex min-w-0 flex-col gap-5">
          <div className="empty:hidden"><Approvals snap={snap} /><Panel title="Goals"><Goals snap={snap} /></Panel></div>
          <Panel title="Activity" className="grow"><Activity snap={snap} /></Panel>
        </div>
      </div>
      <Panel><HealthChart snap={snap} scenario={scenario.label} /></Panel>
    </div>
  );
}
