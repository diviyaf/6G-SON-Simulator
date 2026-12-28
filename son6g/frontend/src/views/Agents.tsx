import { useState } from "react";
import { Bot, LoaderCircle, Square } from "lucide-react";
import { type Catalog, type Snapshot, useOperator, words } from "../api";
import { Button, CopyBlock, cx, field, Panel } from "../components/ui";

const PATH = [["Limits", "Range, step size and valid cells. Errors say how to fix the call."], ["Lease", "Two agents cannot fight over one setting. Healing outranks saving power."], ["Digital twin", "The near future is replayed with and without the change. Harm stops it."], ["Person", "High-risk changes and any change of goal wait for you."], ["Apply", "All actions together, logged with the agent's reason."], ["Verify", "Measured after 50 seconds. If things got clearly worse and undoing would help, it is undone."]];

export function Agents({ snap, catalog }: { snap: Snapshot; catalog: Catalog }) {
  const op = useOperator(), c = snap.claude;
  const [prompt, setPrompt] = useState("Find out what is wrong with the network, fix what you safely can, and tell me what you changed and why.");
  const mcp = JSON.stringify({ mcpServers: { "6g-son": { type: "http", url: `${location.port === "5173" ? "http://localhost:8000" : location.origin}/mcp`, headers: { "X-Agent-Name": "My agent" } } } }, null, 2);
  return (
    <div className="space-y-5">
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <Panel title="Put Claude in charge">
          <p className="mb-3 text-mist">Claude gets the same tools and the same limits as every other agent. The built-in agents stand back while it works.</p>
          <label>What should it do?<textarea rows={3} className={cx(field, "mt-1")} value={prompt} maxLength={4000} onChange={(e) => setPrompt(e.target.value)} /></label>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            {c.running ? <Button onClick={op.stopClaude}><Square size={15} />Stop</Button> : <Button look="solid" disabled={!c.available || !prompt.trim() || op.pending} onClick={() => op.askClaude(prompt)}><Bot size={18} />Hand over</Button>}
            {c.running && <span className="flex items-center gap-2 text-mist"><LoaderCircle size={17} className="animate-spin" />Working</span>}
            {!c.available && <span className="text-mist">Set ANTHROPIC_API_KEY on the server to turn this on.</span>}
          </div>
          {c.steps.length > 0 && <ol className="mt-4 max-h-64 overflow-y-auto" tabIndex={0} aria-label="What Claude did">{c.steps.map((s, i) => <li key={i} className="border-b border-edge py-1.5 wrap-anywhere"><code className="font-mono text-[13px] text-sky">{s.tool}</code> <span className="text-mist">{s.result}</span></li>)}</ol>}
          <div aria-live="polite">{c.answer && <p className="mt-4 whitespace-pre-wrap">{c.answer}</p>}{c.error && <p className="mt-4 text-signal">{c.error}</p>}</div>
        </Panel>
        <Panel title="Connect your own agent">
          <p className="mb-3 text-mist">Any MCP client can join this live network. Give each agent its own name, so that leases can tell them apart.</p>
          <CopyBlock text={mcp} label="MCP settings" />
          <p className="mt-3 text-mist">For plain HTTP, post to <code className="font-mono text-[13px] text-white">/api/tools/get_network_brief</code>. The full reference is at <a className="text-sky underline" href="/docs">/docs</a>.</p>
        </Panel>
      </div>
      <Panel title="Every change takes the same path">
        <ol className="grid gap-0.5 sm:grid-cols-2 lg:grid-cols-6">{PATH.map(([t, d], i) => <li key={t} className={cx("p-3.5", i === 3 ? "bg-signal text-[#26000d]" : "bg-rise")}><b>{t}</b><p className={cx("mt-1 text-sm", i !== 3 && "text-mist")}>{d}</p></li>)}</ol>
      </Panel>
      <Panel title="Self-organizing functions">
        <ul className="divide-y divide-edge">{[...catalog.functions].sort((a, b) => b.priority - a.priority).map((f) => <li key={f.id} className="grid gap-x-4 py-2.5 sm:grid-cols-[200px_minmax(0,1fr)_180px]"><b className="font-semibold">{words(f.id)}</b><span className="text-mist">{f.does}</span><span className="sm:text-right">Run by {catalog.operators.find((o) => o.functions.includes(f.id))?.name}</span></li>)}</ul>
      </Panel>
    </div>
  );
}
