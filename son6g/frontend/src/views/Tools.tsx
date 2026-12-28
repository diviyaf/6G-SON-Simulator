import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Play } from "lucide-react";
import { callTool, type Catalog } from "../api";
import { Button, cx, field, Panel } from "../components/ui";

export function Tools({ catalog }: { catalog: Catalog }) {
  const [name, setName] = useState("get_network_brief"), [args, setArgs] = useState("{}"), [bad, setBad] = useState("");
  const tool = catalog.tools.find((t) => t.name === name)!;
  const call = useMutation({ mutationFn: (a: unknown) => callTool(name, a) });
  const pick = (n: string) => { setName(n); setArgs(JSON.stringify(catalog.tools.find((t) => t.name === n)!.example, null, 2)); setBad(""); call.reset(); };
  const run = () => { try { const a = JSON.parse(args || "{}"); setBad(""); call.mutate(a); } catch (e) { setBad(`This is not valid JSON: ${(e as Error).message}`); } };
  return (
    <div className="grid items-start gap-5 lg:grid-cols-[300px_minmax(0,1fr)]">
      <Panel title="Tools">
        <ul className="-mx-2">{catalog.tools.map((t) => <li key={t.name}><button type="button" aria-pressed={t.name === name} onClick={() => pick(t.name)} className={cx("flex min-h-11 w-full items-center justify-between gap-2 rounded-lg px-2.5 text-left font-mono text-[13px]", t.name === name ? "bg-sky text-deep" : "hover:bg-rise")}>{t.name}<span className={cx("font-sans text-sm", t.name !== name && "text-mist")}>{t.group}</span></button></li>)}</ul>
      </Panel>
      <Panel title={<code className="font-mono">{name}</code>} aside={<span className="text-sm text-mist">{tool.read_only ? "Reads only" : "Can change the network"}</span>}>
        <p className="mb-4 max-w-[70ch] text-mist">{tool.description}</p>
        <label>Arguments (JSON)<textarea rows={6} spellCheck={false} className={cx(field, "mt-1 font-mono")} value={args} onChange={(e) => setArgs(e.target.value)} /></label>
        <Button look="solid" className="mt-3" onClick={run} disabled={call.isPending}><Play size={16} />Call tool</Button>
        <div aria-live="polite">
          {(bad || call.error) && <p className="mt-3 text-signal">{bad || call.error?.message}</p>}
          {call.data && <pre tabIndex={0} aria-label="Answer" className="mt-4 max-h-[460px] overflow-auto rounded-lg bg-deep p-4 font-mono text-[13px] leading-relaxed whitespace-pre-wrap wrap-anywhere">{JSON.stringify(call.data, null, 2)}</pre>}
        </div>
      </Panel>
    </div>
  );
}
