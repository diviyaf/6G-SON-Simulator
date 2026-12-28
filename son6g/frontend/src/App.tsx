import { useCallback, useEffect, useState } from "react";
import { Tooltip } from "radix-ui";
import { Toaster } from "sonner";
import { Bot, ChartNoAxesColumn, History, RadioTower, Search, Terminal, WifiOff } from "lucide-react";
import { clock, useCatalog, useLiveStream, useSnapshot } from "./api";
import { CellSheet } from "./components/CellSheet";
import { CommandPalette } from "./components/CommandPalette";
import { KeyDialog } from "./components/KeyDialog";
import { Button, cx } from "./components/ui";
import { Agents } from "./views/Agents";
import { Changes } from "./views/Changes";
import { Operate } from "./views/Operate";
import { Results } from "./views/Results";
import { Tools } from "./views/Tools";

const VIEWS = [{ id: "operate", label: "Operate", icon: RadioTower }, { id: "agents", label: "Agents", icon: Bot }, { id: "changes", label: "Changes", icon: History }, { id: "tools", label: "Tools", icon: Terminal }, { id: "results", label: "Results", icon: ChartNoAxesColumn }];
const fromHash = () => VIEWS.find((v) => `#${v.id}` === location.hash)?.id ?? "operate";

export function App() {
  const connected = useLiveStream(), { data: snap, error } = useSnapshot(), { data: catalog, error: catalogError } = useCatalog();
  const [view, setView] = useState(fromHash), [cellId, setCellId] = useState<string | null>(null), [palette, setPalette] = useState(false);
  useEffect(() => { const f = () => setView(fromHash()); addEventListener("hashchange", f); return () => removeEventListener("hashchange", f); }, []);
  const go = useCallback((v: string) => { location.hash = v; }, []);

  if (!snap || !catalog) {
    const failed = error ?? catalogError;
    return <main className="grid min-h-dvh place-items-center p-6 text-center"><div><h1 className="text-3xl font-light">{failed ? "No connection to the network" : "Connecting to the network"}</h1><p className="mt-2 text-mist">{failed ? `${failed.message} Then reload this page.` : "This takes a moment."}</p></div></main>;
  }
  const waiting = snap.changes.filter((c) => c.status === "awaiting_approval").length;
  return (
    <Tooltip.Provider delayDuration={300}>
      <div className="min-h-dvh md:grid md:grid-cols-[88px_minmax(0,1fr)]">
        <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-30 flex justify-around border-t border-edge bg-sea pb-[env(safe-area-inset-bottom)] md:sticky md:top-0 md:h-dvh md:flex-col md:justify-start md:gap-1 md:border-t-0 md:p-2 md:pt-5">
          {VIEWS.map(({ id, label, icon: Icon }) => (
            <a key={id} href={`#${id}`} aria-current={view === id ? "page" : undefined} className={cx("relative flex min-h-14 grow flex-col items-center justify-center gap-1 rounded-lg px-1 text-[13px] md:min-h-16 md:grow-0", view === id ? "font-semibold text-sky md:bg-rise" : "text-mist hover:text-white")}>
              <Icon size={21} aria-hidden />{label}
              {id === "changes" && waiting > 0 && <span className="absolute top-1.5 right-[calc(50%-24px)] grid size-5 place-items-center rounded-full bg-signal text-xs font-bold text-[#26000d]" aria-label={`${waiting} waiting for you`}>{waiting}</span>}
            </a>
          ))}
        </nav>
        <main className="mx-auto w-full max-w-[1360px] min-w-0 px-4 pt-5 pb-24 md:px-7 md:pb-10">
          <header className="mb-5 flex flex-wrap items-end justify-between gap-3">
            <div><h1 className="text-3xl leading-tight font-light sm:text-4xl">6G self-organizing network</h1><p className="text-mist tabular-nums">Simulated, {clock(snap.time_s)} elapsed. {snap.cells.filter((c) => c.state === "active").length} of {snap.cells.length} cells on air, {snap.users.x.length} users{snap.playing || snap.claude.running ? "" : ". Paused"}</p></div>
            <Button onClick={() => setPalette(true)}><Search size={17} />Search <kbd className="rounded bg-rise px-1.5 font-sans text-sm text-mist max-sm:hidden">Ctrl K</kbd></Button>
          </header>
          {!connected && <p role="status" className="mb-5 flex items-center gap-2 rounded-lg bg-signal px-4 py-2.5 font-semibold text-[#26000d]"><WifiOff size={18} />Lost the live connection. What you see may be old. Reconnecting.</p>}
          {view === "operate" && <Operate snap={snap} catalog={catalog} selected={cellId} onSelect={setCellId} />}
          {view === "agents" && <Agents snap={snap} catalog={catalog} />}
          {view === "changes" && <Changes snap={snap} />}
          {view === "tools" && <Tools catalog={catalog} />}
          {view === "results" && <Results catalog={catalog} />}
        </main>
      </div>
      <CellSheet cell={snap.cells.find((c) => c.id === cellId) ?? null} revision={snap.revision} onClose={() => setCellId(null)} onSelect={setCellId} />
      <CommandPalette open={palette} setOpen={setPalette} catalog={catalog} snap={snap} go={go} openCell={setCellId} views={VIEWS} />
      <KeyDialog />
      <Toaster theme="dark" position="top-center" />
    </Tooltip.Provider>
  );
}
