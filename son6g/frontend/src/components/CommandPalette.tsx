import { Command } from "cmdk";
import { useEffect } from "react";
import type { Catalog, Mode, Snapshot } from "../api";
import { useOperator } from "../api";

const modes: [Mode, string][] = [["advise", "Ask me always"], ["guarded", "Ask me when risky"], ["full", "Run alone"]];
const item = "flex min-h-11 cursor-pointer items-center justify-between gap-3 rounded-lg px-3 data-[selected=true]:bg-rise";

export function CommandPalette({ open, setOpen, catalog, snap, go, openCell, views }: { open: boolean; setOpen: (v: boolean) => void; catalog: Catalog; snap: Snapshot; go: (v: string) => void; openCell: (id: string) => void; views: { id: string; label: string }[] }) {
  const op = useOperator();
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key.toLowerCase() === "k" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); setOpen(!open); } };
    addEventListener("keydown", onKey); return () => removeEventListener("keydown", onKey);
  }, [open, setOpen]);
  const run = (f: () => void) => () => { setOpen(false); f(); };
  return (
    <Command.Dialog open={open} onOpenChange={setOpen} label="Commands" overlayClassName="fixed inset-0 z-40 bg-black/50"
      contentClassName="fixed top-[12vh] left-1/2 z-50 w-[min(600px,calc(100vw-24px))] -translate-x-1/2 overflow-hidden rounded-xl border border-control bg-sea shadow-2xl">
      <Command.Input placeholder="Search cells, situations and actions" className="w-full border-b border-edge bg-transparent px-4 py-3.5 text-base outline-none placeholder:text-mist" />
      <Command.List className="max-h-[55vh] overflow-y-auto p-2 [&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:pt-3 [&_[cmdk-group-heading]]:pb-1 [&_[cmdk-group-heading]]:text-sm [&_[cmdk-group-heading]]:text-mist">
        <Command.Empty className="p-4 text-mist">Nothing matches.</Command.Empty>
        <Command.Group heading="Go to">{views.map((v) => <Command.Item key={v.id} value={`go ${v.label}`} onSelect={run(() => go(v.id))} className={item}>{v.label}</Command.Item>)}</Command.Group>
        <Command.Group heading="Start a situation">{catalog.scenarios.map((s) => <Command.Item key={s.id} value={`start ${s.label}`} onSelect={run(() => op.scenario(s.id, s.label))} className={item}>{s.label}<span className="truncate text-sm text-mist">{s.does}</span></Command.Item>)}</Command.Group>
        <Command.Group heading="Control">
          <Command.Item value="pause resume" onSelect={run(() => op.settings({ playing: !snap.playing }))} className={item}>{snap.playing ? "Pause the network" : "Resume the network"}</Command.Item>
          <Command.Item value="built-in agents" onSelect={run(() => op.settings({ operators_on: !snap.operators_on }))} className={item}>Turn built-in agents {snap.operators_on ? "off" : "on"}</Command.Item>
          {modes.map(([m, label]) => <Command.Item key={m} value={`autonomy ${label}`} onSelect={run(() => op.settings({ mode: m }))} className={item}>Autonomy: {label}</Command.Item>)}
        </Command.Group>
        <Command.Group heading="Open a cell">{snap.cells.map((c) => <Command.Item key={c.id} value={`cell ${c.id} ${c.name}`} onSelect={run(() => { go("operate"); openCell(c.id); })} className={item}>{c.id} {c.name}<span className="text-sm text-mist">{c.state === "active" ? `${c.load_pct}% load` : c.state}</span></Command.Item>)}</Command.Group>
      </Command.List>
    </Command.Dialog>
  );
}
