import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { clock, type Snapshot } from "../api";

export function HealthChart({ snap, scenario }: { snap: Snapshot; scenario: string }) {
  const s = snap.series, data = s.map((p, i) => { const w = s.slice(Math.max(0, i - 3), i + 1); const avg = (k: "agents" | "alone") => w.reduce((a, x) => a + x[k], 0) / w.length; return { t: p.t, agents: avg("agents"), alone: avg("alone") }; });
  const end = data[data.length - 1] ?? { agents: snap.health, alone: snap.alone_health };
  return (
    <>
      <div className="mb-3 flex flex-wrap items-end gap-x-10 gap-y-2">
        <Figure value={end.agents} label="Health with agents" dot="bg-sky" /><Figure value={end.alone} label="Same network, left alone" dot="bg-[#7f9cb8]" />
        <p className="max-w-[48ch] text-sm text-mist">Both copies get the same users, traffic and faults. Health is how close all goals are to being met, out of 100.</p>
      </div>
      <div className="h-56" role="img" aria-label={`Health over time. With agents ${Math.round(end.agents)}, left alone ${Math.round(end.alone)}.`}>
        <ResponsiveContainer>
          <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: -18 }}>
            <CartesianGrid vertical={false} stroke="#1f4468" />
            <XAxis dataKey="t" type="number" domain={["dataMin", (max: number) => Math.max(max, (s[0]?.t ?? 0) + 390)]} tickFormatter={clock} stroke="#b3cae0" tick={{ fontSize: 13 }} tickLine={false} axisLine={false} />
            <YAxis domain={[0, 100]} ticks={[0, 50, 100]} stroke="#b3cae0" tick={{ fontSize: 13 }} tickLine={false} axisLine={false} />
            <Tooltip isAnimationActive={false} labelFormatter={(t) => clock(Number(t))} formatter={(v) => Math.round(Number(v))} contentStyle={{ background: "#fff", border: 0, borderRadius: 6, color: "#071b30" }} itemStyle={{ color: "#071b30" }} />
            {snap.started_s >= (s[0]?.t ?? 0) && <ReferenceLine x={snap.started_s} stroke="#b3cae0" strokeDasharray="3 3" label={{ value: scenario, position: "insideBottomLeft", fill: "#b3cae0", fontSize: 13 }} />}
            <Line name="Left alone" dataKey="alone" stroke="#7f9cb8" strokeWidth={2} dot={false} isAnimationActive={false} />
            <Line name="With agents" dataKey="agents" stroke="#8fd3ff" strokeWidth={3} dot={false} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </>
  );
}
const Figure = ({ value, label, dot }: { value: number; label: string; dot: string }) => (
  <div><div className="text-5xl leading-none font-light tabular-nums">{Math.round(value)}</div><div className="mt-1 flex items-center gap-2"><span className={`h-1 w-4 rounded ${dot}`} aria-hidden />{label}</div></div>
);
