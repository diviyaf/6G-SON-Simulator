import { AnimatePresence, motion } from "motion/react";
import { signed, type Snapshot, useOperator } from "../api";
import { Button } from "./ui";

export function Approvals({ snap }: { snap: Snapshot }) {
  const op = useOperator(), waiting = snap.changes.filter((c) => c.status === "awaiting_approval").reverse();
  return (
    <div aria-live="polite">
      <AnimatePresence initial={false}>
        {waiting.slice(0, 3).map((c) => (
          <motion.article key={c.change} initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} transition={{ duration: 0.22 }} className="overflow-hidden">
            <div className="mb-3 rounded-xl bg-signal p-4 text-[#26000d]">
              <h3 className="font-bold">{c.agent} needs your yes: {c.summary.join("; ")}</h3>
              <p className="mt-1">{c.reason.replace(/[.\s]*$/, ".")} Held because {c.risk === "high" ? `it ${c.risk_reason}` : "you asked to see every change"}.{c.forecast && ` Forecast: served ${signed(c.forecast.delta.served_pct)} points, power ${signed(c.forecast.delta.energy_kw)} kW.`}</p>
              <div className="mt-3 flex gap-2"><Button look="onSignal" disabled={op.pending} onClick={() => op.answer(c.change, true)}>Approve</Button><Button look="onSignalLine" disabled={op.pending} onClick={() => op.answer(c.change, false)}>Decline</Button></div>
            </div>
          </motion.article>
        ))}
      </AnimatePresence>
      {waiting.length > 3 && <p className="mb-3 text-sm text-mist">{waiting.length - 3} more waiting. See Changes.</p>}
    </div>
  );
}
