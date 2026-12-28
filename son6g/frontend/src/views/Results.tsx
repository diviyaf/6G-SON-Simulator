import type { Benchmark, Catalog } from "../api";
import { CopyBlock, Panel } from "../components/ui";

const COLS = [["health", "Health"], ["served_pct", "Served %"], ["immersive_pct", "Immersive %"], ["coverage_pct", "Coverage %"], ["ho_fail_pct", "Handover failures %"], ["energy_kw", "Power kW"]] as const;

export function Results({ catalog }: { catalog: Catalog }) {
  const b = catalog.benchmark;
  if (!b) return <Panel title="No results yet"><p className="mb-3 text-mist">Run the benchmark in the backend folder, then reload this page.</p><CopyBlock text="python -m son.benchmark --seeds 20" label="benchmark command" /></Panel>;
  return <Loaded b={b} />;
}

function Loaded({ b }: { b: Benchmark }) {
  const rows = Object.entries(b.results), cost = Math.max(...rows.map(([, r]) => r.coverage_pct.off - r.coverage_pct.on));
  return (
    <div className="space-y-5">
      <Panel title="Health with agents and without">
        <p className="mb-5 max-w-[75ch] text-mist">Average of the last {b.measured_s} seconds of {b.minutes}-minute runs, over {b.seeds} random networks per situation. The built-in scripted agents ran alone.{cost > 0.1 && ` The price is coverage, which drops by up to ${cost.toFixed(1)} points.`}</p>
        <ul className="grid gap-x-10 gap-y-5 md:grid-cols-2">{rows.map(([k, r]) => (
          <li key={k}><h3 className="mb-1 font-semibold">{r.label}</h3>
            {([["With agents", r.health.on, "bg-sky"], ["Left alone", r.health.off, "bg-[#7f9cb8]"]] as const).map(([l, v, c]) => <div key={l} className="grid grid-cols-[88px_minmax(0,1fr)_44px] items-center gap-3"><span className="text-sm text-mist">{l}</span><div className="h-2.5"><div className={`h-full rounded-r ${c}`} style={{ width: `${v}%` }} /></div><span className="text-right tabular-nums">{v.toFixed(1)}</span></div>)}
          </li>))}</ul>
      </Panel>
      <Panel title="All measures, left alone and with agents">
        <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="All measures"><table className="w-full min-w-[760px] text-left tabular-nums"><thead><tr className="text-sm text-mist"><th className="py-2 pr-4 font-medium">Situation</th>{COLS.map(([k, l]) => <th key={k} className="py-2 pr-4 font-medium">{l}</th>)}</tr></thead>
          <tbody>{rows.map(([k, r]) => <tr key={k} className="border-t border-edge"><th className="py-2.5 pr-4 font-semibold">{r.label}</th>{COLS.map(([c]) => <td key={c} className="py-2.5 pr-4"><span className="text-mist">{r[c].off.toFixed(1)} to</span> {r[c].on.toFixed(1)}</td>)}</tr>)}</tbody></table></div>
      </Panel>
    </div>
  );
}
