import { Dialog } from "radix-ui";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { operatorKey } from "../api";
import { Button, cx, field } from "./ui";

/** Opens when the server refuses a control because the operator key is missing or wrong. */
export function KeyDialog() {
  const [open, setOpen] = useState(false), [key, setKey] = useState("");
  useEffect(() => { const f = () => setOpen(true); addEventListener("son:need-key", f); return () => removeEventListener("son:need-key", f); }, []);
  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-black/50" />
        <Dialog.Content className="fixed top-1/4 left-1/2 z-50 w-[min(420px,calc(100vw-24px))] -translate-x-1/2 rounded-xl bg-rise p-5 shadow-2xl">
          <Dialog.Title className="text-xl font-light">Operator key needed</Dialog.Title>
          <Dialog.Description className="mt-1 mb-4 text-mist">Approvals, goals and settings are for people. The key is the server's SON_OPERATOR_KEY, and this tab remembers it.</Dialog.Description>
          <form onSubmit={(e) => { e.preventDefault(); operatorKey.set(key); setKey(""); setOpen(false); toast("Key saved. Try your action again."); }}>
            <label>Key<input className={cx(field, "mt-1")} type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} /></label>
            <div className="mt-4 flex justify-end gap-2"><Dialog.Close asChild><Button>Cancel</Button></Dialog.Close><Button type="submit" look="solid" disabled={!key}>Save key</Button></div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
