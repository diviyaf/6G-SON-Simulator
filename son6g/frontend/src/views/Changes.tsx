import { useMutation } from "@tanstack/react-query";
import { Accordion } from "radix-ui";
import { useState } from "react";
import { ChevronDown, Undo2 } from "lucide-react";
import { toast } from "sonner";
import { callTool, type Change, clock, signed, type Snapshot, statusText, useOperator, words } from "../api";
import { ForecastTable } from "../components/CellSheet";
import { Button, cx, field, Panel } from "../components/ui";

const tone = (s: string) => (s === "awaiting_approval" ? "bg-signal text-[#26000d]" : s === "verified" || s === "applied" ? "bg-sky text-deep" : "border border-control text-mist");

export function Changes({ snap }: { snap: Snapshot }) {
  const [search, setSearch] = useState(""), [status, setStatus] = useState("");
  const seen = [...new Set(snap.changes.map((c) => c.status))], q = search.toLowerCase();
  const rows = snap.changes.filter((c) => (!status || c.status === status) && (!q || `${c.change} ${c.agent} ${c.summary.join(" ")} ${c.reason}`.toLowerCase().includes(q)));
  return (
    <Panel title="Changes" aside={<div className="grid gap-2 max-sm:w-full sm:grid-cols-[210px_180px]"><input className={field} placeholder="Search" aria-label="Search changes" value={search} onChange={(e) => setSearch(e.target.value)} /><select className={field} aria-label="Filter by status" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">All statuses</option>{seen.map((s) => <option key={s} value={s}>{statusText[s] ?? s}</option>)}</select></div>}>
      {rows.length === 0 && <p className="py-6 text-mist">{snap.changes.length ? "No change matches." : "No agent has proposed a change yet."}</p>}
      <Accordion.Root type="multiple" className="divide-y divide-edge">
        {rows.map((c) => (
          <Accordion.Item key={c.change} value={c.change}>
            <Accordion.Header><Accordion.Trigger className="group grid w-full grid-cols-[minmax(0,1fr)_auto_20px] items-center gap-x-3 gap-y-0.5 py-3 text-left md:grid-cols-[56px_100px_minmax(0,1fr)_auto_20px]">
              <span className="text-mist tabular-nums max-md:hidden">{clock(c.at_s)}</span><b className="truncate font-semibold max-md:hidden">{c.agent}</b>
              <span className="truncate"><span className="text-mist md:hidden">{c.agent}: </span>{c.summary[0]}{c.summary.length > 1 && <span className="text-mist"> and {c.summary.length - 1} more</span>}</span>
              <span className={cx("rounded-full px-2.5 py-0.5 text-sm font-medium", tone(c.status))}>{statusText[c.status] ?? c.status}</span>
              <ChevronDown size={18} className="text-mist transition-transform group-data-[state=open]:rotate-180" />
            </Accordion.Trigger></Accordion.Header>
            <Accordion.Content className="pb-5"><Detail c={c} /></Accordion.Content>
          </Accordion.Item>
        ))}
      </Accordion.Root>
    </Panel>
  );
}

function Detail({ c }: { c: Change }) {
  const op = useOperator();
  const undo = useMutation({ mutationFn: () => callTool("rollback_change", { change: c.change, reason: "Undone at the console" }), onSuccess: (r) => { if (r.error) toast.error(String(r.error)); else toast(`Undid ${c.change}`); }, onError: (e) => toast.error(e.message) });
  return (
    <div className="grid gap-5 md:grid-cols-2">
      <div className="space-y-2">
        <p>{c.reason}</p><ul className="list-disc pl-5 text-mist">{c.summary.map((s) => <li key={s}>{s}</li>)}</ul>
        <p className="text-mist">{c.change}, {words(c.purpose).toLowerCase()}. Risk is {c.risk}: {c.risk_reason}.</p>
        {c.why && <p>{words(c.why)}.</p>}
        {c.measured && <p>Goal score after 50 seconds: <b>{signed(c.measured.objective_delta)}</b> against the forecast without the change. Traffic also moves this number.</p>}
        <div className="flex gap-2 pt-1">
          {c.status === "awaiting_approval" && <><Button look="solid" onClick={() => op.answer(c.change, true)}>Approve</Button><Button onClick={() => op.answer(c.change, false)}>Decline</Button></>}
          {["verifying", "verified"].includes(c.status) && <Button disabled={undo.isPending} onClick={() => undo.mutate()}><Undo2 size={17} />Undo</Button>}
        </div>
      </div>
      {c.forecast && <div className="-mt-4"><ForecastTable f={c.forecast} title="Twin forecast" /></div>}
    </div>
  );
}
