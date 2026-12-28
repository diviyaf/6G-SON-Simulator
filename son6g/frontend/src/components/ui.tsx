import { type ComponentProps, type ReactNode } from "react";
import { Dialog, Switch as RSwitch, ToggleGroup, Tooltip } from "radix-ui";
import { Check, Copy, X } from "lucide-react";
import { toast } from "sonner";

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

const looks = {
  solid: "bg-sky text-deep font-semibold hover:bg-white",
  line: "border border-control hover:border-sky hover:bg-rise",
  quiet: "text-mist hover:bg-rise hover:text-white",
  onSignal: "bg-[#26000d] text-white font-semibold hover:bg-black",
  onSignalLine: "border border-[#26000d] text-[#26000d] font-semibold hover:bg-[#26000d]/10",
};
export function Button({ look = "line", className, ...p }: ComponentProps<"button"> & { look?: keyof typeof looks }) {
  return <button type="button" {...p} className={cx("inline-flex min-h-10 items-center justify-center gap-2 rounded-lg px-3.5 transition-colors disabled:opacity-50 max-sm:min-h-11", looks[look], className)} />;
}

export function Panel({ title, aside, children, className }: { title?: ReactNode; aside?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cx("min-w-0 rounded-xl bg-sea p-4 sm:p-5", className)}>
      {title && <header className="mb-3 flex flex-wrap items-center justify-between gap-2"><h2 className="text-base font-semibold">{title}</h2>{aside}</header>}
      {children}
    </section>
  );
}

export function Hint({ text, children }: { text: string; children: ReactNode }) {
  return (
    <Tooltip.Root>
      <Tooltip.Trigger asChild>{children}</Tooltip.Trigger>
      <Tooltip.Portal><Tooltip.Content sideOffset={6} className="z-50 max-w-64 rounded-md bg-white px-2.5 py-1.5 text-sm text-deep shadow-lg">{text}<Tooltip.Arrow className="fill-white" /></Tooltip.Content></Tooltip.Portal>
    </Tooltip.Root>
  );
}

export function Segmented<T extends string>({ value, onChange, options, label }: { value: T; onChange: (v: T) => void; options: { value: T; label: string; hint: string }[]; label: string }) {
  return (
    <ToggleGroup.Root type="single" value={value} onValueChange={(v) => v && onChange(v as T)} aria-label={label} className="inline-flex flex-wrap rounded-lg bg-deep p-1">
      {options.map((o) => (
        <Hint key={o.value} text={o.hint}>
          <span className="flex"><ToggleGroup.Item value={o.value} className="min-h-9 rounded-md px-3 text-mist transition-colors hover:text-white data-[state=on]:bg-sky data-[state=on]:font-semibold data-[state=on]:text-deep">{o.label}</ToggleGroup.Item></span>
        </Hint>
      ))}
    </ToggleGroup.Root>
  );
}

export function Switch({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <label className="flex min-h-10 cursor-pointer items-center gap-2.5">
      <RSwitch.Root checked={checked} onCheckedChange={onChange} className="h-6 w-11 shrink-0 rounded-full bg-control transition-colors data-[state=checked]:bg-sky">
        <RSwitch.Thumb className="block size-5 translate-x-0.5 rounded-full bg-white transition-transform data-[state=checked]:translate-x-[22px] data-[state=checked]:bg-deep" />
      </RSwitch.Root>
      {label}
    </label>
  );
}

/** A dialog that slides in from the right, or fills the screen on a phone. */
export function Sheet({ open, onClose, title, description, children }: { open: boolean; onClose: () => void; title: string; description: string; children: ReactNode }) {
  return (
    <Dialog.Root open={open} onOpenChange={(v) => !v && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-black/50" />
        <Dialog.Content className="fixed inset-y-0 right-0 z-50 w-full max-w-md overflow-y-auto bg-sea p-5 shadow-2xl">
          <div className="mb-4 flex items-start justify-between gap-3">
            <div><Dialog.Title className="text-2xl font-light">{title}</Dialog.Title><Dialog.Description className="text-mist">{description}</Dialog.Description></div>
            <Dialog.Close asChild><Button look="quiet" aria-label="Close" className="px-2.5"><X size={20} /></Button></Dialog.Close>
          </div>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function CopyBlock({ text, label }: { text: string; label: string }) {
  const copy = () => navigator.clipboard.writeText(text).then(() => toast("Copied", { icon: <Check size={16} /> }), () => toast.error("Copying is blocked. Select the text instead."));
  return (
    <div className="relative">
      <pre className="overflow-x-auto rounded-lg bg-deep p-4 pr-14 font-mono text-[13px] leading-relaxed" tabIndex={0} aria-label={label}>{text}</pre>
      <Button look="quiet" className="absolute top-1.5 right-1.5 px-2.5" onClick={copy} aria-label={`Copy ${label}`}><Copy size={16} /></Button>
    </div>
  );
}

export const field = "w-full rounded-lg border border-control bg-deep px-3 py-2 text-base focus-visible:outline-2";
