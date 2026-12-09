import type { JSX } from "react";
import { useRef } from "react";

import { Field, Pill } from "@/modules/wardrobe/components/primitives";
import { colorName } from "@/modules/wardrobe/services/wardrobe.api";
import type {
  WardrobeCategory,
  ItemDraft,
  WardrobeOccasion,
  WardrobeSeason,
  WardrobeStyle,
} from "@/modules/wardrobe/types/wardrobe.types";
import {
  CATEGORIES,
  CATEGORY_SINGULAR,
  OCCASION_LABELS,
  OCCASIONS,
  PATTERNS,
  SEASONS,
  STYLES,
  capitalize,
} from "@/modules/wardrobe/utils/wardrobe.format";

function toggle<T>(list: T[], value: T): T[] {
  return list.includes(value) ? list.filter((v) => v !== value) : [...list, value];
}

const inputClass =
  "w-full rounded-md border border-hairline bg-white px-3 py-2.5 text-[15px] text-ink-900 outline-none placeholder:text-ink-300 focus:border-blossom-300";

function ColorPick({
  label,
  hex,
  name,
  onChange,
  onClear,
}: {
  label: string;
  hex: string | null;
  name: string | null;
  onChange: (hex: string, name: string) => void;
  onClear?: () => void;
}): JSX.Element {
  const requestId = useRef(0);

  async function handle(next: string): Promise<void> {
    const id = ++requestId.current;
    onChange(next, name ?? "");
    try {
      const resolved = await colorName(next);
      if (id === requestId.current) onChange(next, resolved);
    } catch {
      /* keep the previous name; the colour value itself is already applied */
    }
  }

  return (
    <div className="flex items-center gap-3">
      <label className="relative flex size-10 shrink-0 cursor-pointer items-center justify-center overflow-hidden rounded-full ring-1 ring-ink-900/15">
        <span className="sr-only">{label}</span>
        <input
          type="color"
          value={hex ?? "#d9d2cc"}
          onChange={(e) => void handle(e.target.value)}
          className="absolute -inset-2 size-16 cursor-pointer border-0 bg-transparent p-0"
        />
        {hex ? null : <span className="pointer-events-none text-lg text-ink-500">+</span>}
        {hex ? <span className="pointer-events-none absolute inset-0 rounded-full" style={{ backgroundColor: hex }} /> : null}
      </label>
      <div className="min-w-0 flex-1">
        <p className="text-[15px] text-ink-900">{name ? capitalize(name) : "None"}</p>
        <p className="text-[11px] uppercase tracking-[0.16em] text-ink-300">{hex ?? "tap the circle to add"}</p>
      </div>
      {onClear && hex ? (
        <button type="button" onClick={onClear} className="text-[13px] text-ink-500 underline underline-offset-4">
          Remove
        </button>
      ) : null}
    </div>
  );
}

/** Model suggestions that stay unconfirmed until she taps them. */
function Suggested({
  items,
  chosen,
  onPick,
  labelOf = capitalize,
}: {
  items: [string, number][] | undefined;
  chosen: string[];
  onPick: (value: string) => void;
  labelOf?: (v: string) => string;
}): JSX.Element | null {
  const open = (items ?? []).filter(([v]) => !chosen.includes(v));
  if (open.length === 0) return null;
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-[11px] text-ink-500">The model suggests:</span>
      {open.map(([v, p]) => (
        <button
          key={v}
          type="button"
          onClick={() => onPick(v)}
          className="rounded-full border border-dashed border-ink-300 px-2.5 py-1 text-[12px] text-ink-700 outline-none hover:border-ink-900 focus-visible:ring-2 focus-visible:ring-blossom-300"
          aria-label={`Use ${v}, model confidence ${Math.round(p * 100)} percent`}
        >
          {labelOf(v)} {Math.round(p * 100)}%
        </button>
      ))}
    </div>
  );
}

export interface ItemFormProps {
  draft: ItemDraft;
  onChange: (next: ItemDraft) => void;
  /** Shown above the category row when the category is only a guess. */
  categoryHint?: string | null;
  /** Unconfirmed model suggestions (with probabilities) for the tag rows. */
  suggestions?: {
    category?: [string, number][];
    styles?: [string, number][];
    occasions?: [string, number][];
    seasons?: [string, number][];
  };
}

/** All editable garment metadata. Used for upload review and for editing saved pieces. */
export function ItemForm({ draft, onChange, categoryHint, suggestions }: ItemFormProps): JSX.Element {
  const set = (patch: Partial<ItemDraft>) => onChange({ ...draft, ...patch });

  return (
    <div className="flex flex-col gap-5">
      <Field label="Name">
        <input
          className={inputClass}
          value={draft.name}
          maxLength={120}
          onChange={(e) => set({ name: e.target.value })}
          placeholder="Cream oversized shirt"
          aria-label="Item name"
        />
      </Field>

      <Field label="Category" hint={categoryHint ?? undefined}>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Category">
          {CATEGORIES.map((c) => (
            <Pill key={c} selected={draft.category === c} onClick={() => set({ category: c })}>
              {CATEGORY_SINGULAR[c]}
            </Pill>
          ))}
        </div>
        <Suggested
          items={suggestions?.category?.filter(([, p]) => p >= 0.25)}
          chosen={draft.category ? [draft.category] : []}
          onPick={(v) => set({ category: v as WardrobeCategory })}
          labelOf={(v) => CATEGORY_SINGULAR[v as WardrobeCategory] ?? v}
        />
      </Field>

      <Field label="Colours" hint="Auto-detected, tap to correct">
        <div className="flex flex-col gap-3">
          <ColorPick
            label="Main colour"
            hex={draft.primaryHex}
            name={draft.primaryColor}
            onChange={(hex, name) => set({ primaryHex: hex, primaryColor: name || draft.primaryColor })}
          />
          <ColorPick
            label="Second colour"
            hex={draft.secondaryHex}
            name={draft.secondaryColor}
            onChange={(hex, name) => set({ secondaryHex: hex, secondaryColor: name || "colour" })}
            onClear={() => set({ secondaryHex: null, secondaryColor: null })}
          />
        </div>
      </Field>

      <Field label="Pattern">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Pattern">
          {PATTERNS.map((p) => (
            <Pill key={p} selected={draft.pattern === p} onClick={() => set({ pattern: p })}>
              {capitalize(p)}
            </Pill>
          ))}
        </div>
      </Field>

      <Field label="Style" hint="Pick any that fit">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Style">
          {STYLES.map((s: WardrobeStyle) => (
            <Pill key={s} selected={draft.styles.includes(s)} onClick={() => set({ styles: toggle(draft.styles, s) })}>
              {capitalize(s)}
            </Pill>
          ))}
        </div>
        <Suggested items={suggestions?.styles} chosen={draft.styles} onPick={(v) => set({ styles: [...draft.styles, v as WardrobeStyle] })} />
      </Field>

      <Field label="Occasions" hint="Leave empty to use the model's reading">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Occasions">
          {OCCASIONS.map((o: WardrobeOccasion) => (
            <Pill key={o} selected={draft.occasions.includes(o)} onClick={() => set({ occasions: toggle(draft.occasions, o) })}>
              {OCCASION_LABELS[o]}
            </Pill>
          ))}
        </div>
        <Suggested items={suggestions?.occasions} chosen={draft.occasions} onPick={(v) => set({ occasions: [...draft.occasions, v as WardrobeOccasion] })} />
      </Field>

      <Field label="Seasons" hint="Left empty, all year">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Seasons">
          {SEASONS.map((s: WardrobeSeason) => (
            <Pill key={s} selected={draft.seasons.includes(s)} onClick={() => set({ seasons: toggle(draft.seasons, s) })}>
              {capitalize(s)}
            </Pill>
          ))}
        </div>
        <Suggested items={suggestions?.seasons} chosen={draft.seasons} onPick={(v) => set({ seasons: [...draft.seasons, v as WardrobeSeason] })} />
      </Field>

      <Field label="Notes">
        <textarea
          className={`${inputClass} min-h-[72px] resize-none`}
          value={draft.notes}
          maxLength={1000}
          onChange={(e) => set({ notes: e.target.value })}
          placeholder="Fits small, dry clean only…"
          aria-label="Notes"
        />
      </Field>
    </div>
  );
}

