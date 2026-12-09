import type { JSX, ReactNode } from "react";
import { motion, useReducedMotion } from "framer-motion";

/** Small round colour sample. The label is for assistive tech. */
export function Swatch({ hex, label, size = 12 }: { hex: string; label?: string; size?: number }): JSX.Element {
  return (
    <span
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      className="inline-block shrink-0 rounded-full ring-1 ring-ink-900/15"
      style={{ width: size, height: size, backgroundColor: hex }}
    />
  );
}

/** Quiet selectable label: ink-filled when on, hairline outline when off. */
export function Pill({
  selected,
  onClick,
  children,
  disabled,
}: {
  selected?: boolean;
  onClick?: () => void;
  children: ReactNode;
  disabled?: boolean;
}): JSX.Element {
  return (
    <button
      type="button"
      aria-pressed={selected}
      disabled={disabled}
      onClick={onClick}
      className={`shrink-0 whitespace-nowrap rounded-full border px-3.5 py-1.5 text-[13px] leading-none tracking-wide outline-none transition-colors focus-visible:ring-2 focus-visible:ring-blossom-300 disabled:opacity-40 ${
        selected
          ? "border-ink-900 bg-ink-900 text-paper"
          : "border-hairline bg-transparent text-ink-700 hover:border-ink-300"
      }`}
    >
      {children}
    </button>
  );
}

/** Small-caps kicker used above headings, magazine style. */
export function Kicker({ children, className = "" }: { children: ReactNode; className?: string }): JSX.Element {
  return (
    <p className={`text-[11px] font-medium uppercase tracking-[0.22em] text-ink-500 ${className}`}>{children}</p>
  );
}

/** Text link-style action (no box), for secondary actions. */
export function TextAction({
  children,
  onClick,
  disabled,
  tone = "default",
  ariaLabel,
}: {
  children: ReactNode;
  onClick?: () => void;
  disabled?: boolean;
  tone?: "default" | "danger";
  ariaLabel?: string;
}): JSX.Element {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-label={ariaLabel}
      className={`text-[13px] font-medium underline decoration-1 underline-offset-[5px] outline-none transition-opacity hover:opacity-70 focus-visible:ring-2 focus-visible:ring-blossom-300 disabled:opacity-40 ${
        tone === "danger" ? "text-danger" : "text-ink-900"
      }`}
    >
      {children}
    </button>
  );
}

/** Heart toggle for favouriting an outfit. */
export function HeartButton({
  active,
  onToggle,
  busy,
}: {
  active: boolean;
  onToggle: () => void;
  busy?: boolean;
}): JSX.Element {
  const reduce = useReducedMotion();
  return (
    <motion.button
      type="button"
      onClick={onToggle}
      disabled={busy}
      aria-pressed={active}
      aria-label={active ? "Remove from saved looks" : "Save this look"}
      whileTap={reduce ? undefined : { scale: 0.85 }}
      className="flex size-9 items-center justify-center rounded-full bg-paper/85 text-ink-900 outline-none backdrop-blur focus-visible:ring-2 focus-visible:ring-blossom-300"
    >
      <svg width="18" height="18" viewBox="0 0 24 24" fill={active ? "var(--color-blossom-500)" : "none"} stroke={active ? "var(--color-blossom-500)" : "currentColor"} strokeWidth="1.6" aria-hidden="true">
        <path d="M12 20.5s-7.5-4.6-9.2-9.3C1.6 7.9 3.4 5 6.4 5c2 0 3.4 1.1 4.1 2.4h3C14.2 6.1 15.6 5 17.6 5c3 0 4.8 2.9 3.6 6.2-1.7 4.7-9.2 9.3-9.2 9.3z" strokeLinejoin="round" />
      </svg>
    </motion.button>
  );
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }): JSX.Element {
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-[11px] font-medium uppercase tracking-[0.18em] text-ink-500">{label}</span>
        {hint ? <span className="text-[11px] text-ink-300">{hint}</span> : null}
      </div>
      {children}
    </div>
  );
}

export interface TabDef<T extends string> {
  id: T;
  label: string;
}

/** Text tabs with a sliding hairline underline; reads like a magazine contents row. */
export function EditorialTabs<T extends string>({
  tabs,
  active,
  onChange,
  layoutId,
  label,
}: {
  tabs: TabDef<T>[];
  active: T;
  onChange: (id: T) => void;
  layoutId: string;
  label: string;
}): JSX.Element {
  const reduce = useReducedMotion();
  return (
    <div role="tablist" aria-label={label} className="-mx-4 flex gap-5 overflow-x-auto border-b border-hairline px-4 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
      {tabs.map((tab) => {
        const isActive = tab.id === active;
        return (
          <button
            key={tab.id}
            role="tab"
            type="button"
            aria-selected={isActive}
            onClick={() => onChange(tab.id)}
            className={`relative shrink-0 pb-2.5 pt-1 text-[14px] tracking-wide outline-none transition-colors focus-visible:text-blossom-600 ${
              isActive ? "text-ink-900" : "text-ink-500 hover:text-ink-700"
            }`}
          >
            {tab.label}
            {isActive ? (
              <motion.span
                layoutId={layoutId}
                transition={reduce ? { duration: 0 } : { type: "spring", stiffness: 420, damping: 36 }}
                className="absolute inset-x-0 -bottom-px h-[2px] rounded-full bg-ink-900"
              />
            ) : null}
          </button>
        );
      })}
    </div>
  );
}
