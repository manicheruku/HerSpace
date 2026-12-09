import type { JSX } from "react";
import { useState } from "react";

import { ItemForm } from "@/modules/wardrobe/components/ItemForm";
import { Kicker, Swatch } from "@/modules/wardrobe/components/primitives";
import type { Candidate, ItemDraft } from "@/modules/wardrobe/types/wardrobe.types";
import { CATEGORY_SINGULAR, capitalize } from "@/modules/wardrobe/utils/wardrobe.format";
import type { WardrobeCategory } from "@/modules/wardrobe/types/wardrobe.types";

/** Starting values for the review form. Uncertain attributes are left for her to choose. */
export function draftFromCandidate(c: Candidate): ItemDraft {
  const primary = c.palette[0];
  const second = c.palette[1] && c.palette[1].share >= 0.14 ? c.palette[1] : null;
  return {
    name: c.name,
    // Never pre-pick a category the model isn't sure about.
    category: c.category.value && !c.category.needsReview && c.aiUsed ? (c.category.value as WardrobeCategory) : null,
    primaryColor: primary?.name ?? "grey",
    primaryHex: primary?.hex ?? "#999999",
    secondaryColor: second?.name ?? null,
    secondaryHex: second?.hex ?? null,
    pattern: (c.pattern.value as ItemDraft["pattern"]) ?? "solid",
    // Styles/occasions/seasons stay unconfirmed: the model's distribution is kept and used.
    styles: [],
    occasions: [],
    seasons: [],
    notes: "",
  };
}

function Confidence({
  label, value, confidence, check, note,
}: { label: string; value: string | null; confidence: number; check: boolean; note?: string }): JSX.Element {
  return (
    <div className="flex items-center gap-2 text-[12px]">
      <span className="w-[4.6rem] shrink-0 text-[10px] uppercase tracking-[0.1em] text-ink-500">{label}</span>
      <span className="w-[4.5rem] shrink-0 truncate text-ink-900">{value ? capitalize(value) : "Unknown"}</span>
      <span className="h-[3px] flex-1 rounded-full bg-hairline" role="presentation">
        <span
          className={`block h-full rounded-full ${check ? "bg-warning" : "bg-ink-900/80"}`}
          style={{ width: `${Math.round(confidence * 100)}%` }}
        />
      </span>
      <span className={`shrink-0 text-right tabular-nums w-14 ${check ? "text-warning" : "text-ink-500"}`}>
        {note ?? (value ? `${Math.round(confidence * 100)}%${check ? " ?" : ""}` : "–")}
      </span>
    </div>
  );
}

export interface CandidateEditorProps {
  candidate: Candidate;
  draft: ItemDraft;
  onChange: (d: ItemDraft) => void;
  /** Outfit-photo mode lets each extracted garment be left out. */
  included?: boolean;
  onIncludedChange?: (v: boolean) => void;
  defaultOpen?: boolean;
}

/** One garment under review: what the model saw (with real confidences) and the editable form. */
export function CandidateEditor({
  candidate: c, draft, onChange, included = true, onIncludedChange, defaultOpen = true,
}: CandidateEditorProps): JSX.Element {
  const [open, setOpen] = useState(defaultOpen || c.needsReview);
  const extracted = c.source === "outfit_photo_extract" && c.aiUsed;
  const modelsReading = c.category.alternatives[0];
  const catHint = !c.aiUsed
    ? "AI unavailable, please choose"
    : extracted
      ? c.category.needsReview && modelsReading
        ? `Body position says ${c.category.value}; the model reads ${modelsReading[0]} ${Math.round(modelsReading[1] * 100)}%`
        : `Body position: ${c.category.value}`
      : c.category.needsReview
        ? `Not sure (${c.category.value} ${Math.round(c.category.confidence * 100)}%), please choose`
        : `Model: ${c.category.value} ${Math.round(c.category.confidence * 100)}%`;
  const catSuggestions: [string, number][] = [
    ...(extracted && c.category.value ? ([[c.category.value, c.segConfidence ?? 1]] as [string, number][]) : []),
    ...c.category.alternatives,
    ...(!extracted && c.category.value ? ([[c.category.value, c.category.confidence]] as [string, number][]) : []),
  ];

  return (
    <section
      className={`rounded-[6px] bg-card ring-1 ${included ? "ring-hairline" : "opacity-50 ring-hairline"}`}
      aria-label={`${c.label} review`}
    >
      <div className="flex items-start gap-3 p-3">
        <img src={c.previewDataUrl} alt={`Extracted ${c.label}`} className="h-28 w-24 shrink-0 rounded-[4px] bg-paper object-contain p-1 ring-1 ring-hairline" />
        <div className="min-w-0 flex-1">
          <div className="flex items-center justify-between gap-2">
            <Kicker>{c.label}</Kicker>
            {onIncludedChange ? (
              <label className="flex items-center gap-1.5 text-[12px] text-ink-700">
                <input type="checkbox" checked={included} onChange={(e) => onIncludedChange(e.target.checked)} className="size-4 accent-blossom-500" />
                Save
              </label>
            ) : null}
          </div>
          {c.aiUsed ? (
            <div className="mt-2 flex flex-col gap-1.5">
              {extracted ? (
                <Confidence
                  label="Category" value={c.category.value} confidence={c.segConfidence ?? 0} check={c.category.needsReview}
                  note={`model ${Math.round(c.category.confidence * 100)}%`}
                />
              ) : (
                <Confidence label="Category" value={c.category.value} confidence={c.category.confidence} check={c.category.needsReview} />
              )}
              <Confidence label="Type" value={c.garmentType.value} confidence={c.garmentType.confidence} check={c.garmentType.needsReview} />
              <Confidence label="Pattern" value={c.pattern.value} confidence={c.pattern.confidence} check={c.pattern.needsReview} />
            </div>
          ) : (
            <p className="mt-2 text-[12px] text-warning">The AI model wasn't available. Only colours were read.</p>
          )}
          <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-ink-700">
            {c.palette.map((p) => (
              <span key={p.hex} className="inline-flex items-center gap-1.5">
                <Swatch hex={p.hex} label={p.name} />
                {p.name} {Math.round(p.share * 100)}%
              </span>
            ))}
          </p>
        </div>
      </div>

      {c.segConfidence !== null || c.model ? (
        <p className="px-3 pb-1 text-[11px] text-ink-300">
          {c.source === "outfit_photo_extract" && c.segConfidence !== null ? `Segmentation ${Math.round(c.segConfidence * 100)}% sure · ` : ""}
          {c.source === "manual_crop" ? "Your selection · " : ""}
          {c.model ? `Read by ${c.model}` : ""}
        </p>
      ) : null}

      {c.warnings.length ? (
        <ul className="mx-3 mb-2 flex flex-col gap-1 rounded-[4px] bg-warning/10 px-3 py-2 text-[12px] text-ink-700" role="alert">
          {c.warnings.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      ) : null}

      {c.similarItems.length ? (
        <p className="mx-3 mb-2 rounded-[4px] bg-paper px-3 py-2 text-[12px] text-ink-700 ring-1 ring-hairline">
          This looks very similar to “{c.similarItems[0].name}” already in your closet ({Math.round(c.similarItems[0].similarity * 100)}% visual match).
        </p>
      ) : null}

      {included ? (
        <div className="border-t border-hairline px-3 pb-4 pt-3">
          <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} className="text-[13px] text-ink-900 underline underline-offset-[5px]">
            {open ? "Hide details" : "Review & edit details"}
          </button>
          {open ? (
            <div className="mt-4">
              <ItemForm
                draft={draft}
                onChange={onChange}
                categoryHint={catHint}
                suggestions={{ category: catSuggestions, styles: c.styles, occasions: c.occasions, seasons: c.seasons }}
              />
              {draft.category === null ? (
                <p className="mt-3 text-[12px] text-warning">Choose a category ({Object.values(CATEGORY_SINGULAR).join(", ")}) to save this piece.</p>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
