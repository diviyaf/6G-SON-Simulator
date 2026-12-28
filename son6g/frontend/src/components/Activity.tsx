import { AnimatePresence, motion } from "motion/react";
import { CircleAlert, CircleCheck, Hand, OctagonX, Undo2, UserRound, Wrench } from "lucide-react";
import { clock, type Snapshot } from "../api";

const icons = { apply: Wrench, ask: Hand, blocked: OctagonX, undo: Undo2, person: UserRound, event: CircleAlert };

export function Activity({ snap }: { snap: Snapshot }) {
  return (
    <ol className="h-72 overflow-y-auto pr-1" tabIndex={0} aria-label="Agent activity, newest first">
      <AnimatePresence initial={false}>
        {snap.log.map((l) => {
          const Icon = icons[l.kind as keyof typeof icons] ?? CircleCheck, alert = l.kind === "blocked" || l.kind === "undo" || l.kind === "event";
          return (
            <motion.li key={`${snap.started_s}-${l.id}`} layout="position" initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} transition={{ duration: 0.2 }} className="grid grid-cols-[20px_minmax(0,1fr)_auto] gap-x-2.5 border-b border-edge py-2 last:border-0">
              <Icon size={17} className={`mt-0.5 ${alert ? "text-signal" : "text-sky"}`} aria-hidden />
              <span className="wrap-anywhere"><b className="font-semibold">{l.who}</b> <span className="text-mist">{l.what}</span></span>
              <time className="text-sm text-mist tabular-nums">{clock(l.at_s)}</time>
            </motion.li>
          );
        })}
      </AnimatePresence>
    </ol>
  );
}
