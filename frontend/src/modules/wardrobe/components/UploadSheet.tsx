import type { DragEvent, JSX } from "react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";

import { BottomSheet, Button, useToast } from "@/components/ui";
import { CandidateEditor, draftFromCandidate } from "@/modules/wardrobe/components/CandidateEditor";
import { CropTool } from "@/modules/wardrobe/components/CropTool";
import { Kicker, TextAction } from "@/modules/wardrobe/components/primitives";
import { WARDROBE_KEYS, useAiStatus } from "@/modules/wardrobe/hooks/useWardrobe";
import { analyzePhoto, createItem, cropCandidate } from "@/modules/wardrobe/services/wardrobe.api";
import type { Analysis, ItemDraft, UploadMode } from "@/modules/wardrobe/types/wardrobe.types";

const MAX_BYTES = 8 * 1024 * 1024;
const MAX_FILES = 12;

type Entry = {
  id: number;
  file: File;
  localUrl: string;
  mode: UploadMode;
  phase: "analyzing" | "ready" | "error";
  error?: string;
  analysis?: Analysis;
  drafts: Record<string, ItemDraft>;
  included: Record<string, boolean>;
};

const MODE_COPY: Record<UploadMode, { title: string; body: string }> = {
  item: {
    title: "One piece of clothing",
    body: "A photo of a single top, bottom, dress, pair of shoes or accessory, ideally on a plain surface.",
  },
  outfit: {
    title: "A photo of me in an outfit",
    body: "A photo of a person wearing clothes. The top and bottom are found and saved as separate pieces.",
  },
};

export interface UploadSheetProps {
  open: boolean;
  onClose: () => void;
  initialMode?: UploadMode | null;
}

/** Add clothes: choose a mode, let the vision model analyse the photo, review, then save. */
export function UploadSheet({ open, onClose, initialMode = null }: UploadSheetProps): JSX.Element {
  const { showToast } = useToast();
  const qc = useQueryClient();
  const ai = useAiStatus(open);
  const [mode, setMode] = useState<UploadMode | null>(null);
  const [entries, setEntries] = useState<Entry[]>([]);
  const [current, setCurrent] = useState(0);
  const [saving, setSaving] = useState(false);
  const [cropping, setCropping] = useState(false);
  const [cropBusy, setCropBusy] = useState(false);
  const [saved, setSaved] = useState(0);
  const [dragging, setDragging] = useState(false);
  const counter = useRef(0);
  const galleryRef = useRef<HTMLInputElement>(null);
  const cameraRef = useRef<HTMLInputElement>(null);
  const entriesRef = useRef<Entry[]>([]);
  entriesRef.current = entries;

  const reset = useCallback(() => {
    entriesRef.current.forEach((e) => URL.revokeObjectURL(e.localUrl));
    setEntries([]);
    setMode(null);
    setCurrent(0);
    setSaved(0);
    setSaving(false);
    setCropping(false);
  }, []);

  useEffect(() => {
    if (!open) reset();
    else if (initialMode) setMode(initialMode);
  }, [open, reset, initialMode]);
  useEffect(() => () => entriesRef.current.forEach((e) => URL.revokeObjectURL(e.localUrl)), []);

  const patch = (id: number, change: Partial<Entry>) =>
    setEntries((list) => list.map((e) => (e.id === id ? { ...e, ...change } : e)));

  function applyAnalysis(entry: Pick<Entry, "drafts" | "included">, analysis: Analysis) {
    const drafts = { ...entry.drafts };
    const included = { ...entry.included };
    for (const c of analysis.candidates) {
      if (!drafts[c.key]) drafts[c.key] = draftFromCandidate(c);
      if (included[c.key] === undefined) included[c.key] = true;
    }
    return { analysis, drafts, included };
  }

  async function analyse(entry: Entry, asMode: UploadMode = entry.mode): Promise<void> {
    patch(entry.id, { phase: "analyzing", mode: asMode, error: undefined, analysis: undefined, drafts: {}, included: {} });
    try {
      const analysis = await analyzePhoto(entry.file, asMode);
      patch(entry.id, { phase: "ready", ...applyAnalysis({ drafts: {}, included: {} }, analysis) });
    } catch (err) {
      patch(entry.id, { phase: "error", error: err instanceof Error ? err.message : "Couldn't analyse this photo." });
    }
  }

  function addFiles(files: FileList | File[], chosen: UploadMode): void {
    const list = Array.from(files).slice(0, chosen === "outfit" ? 1 : MAX_FILES);
    const incoming: Entry[] = [];
    for (const file of list) {
      const id = ++counter.current;
      const base = { id, file, localUrl: URL.createObjectURL(file), mode: chosen, drafts: {}, included: {} };
      if (!file.type.startsWith("image/")) incoming.push({ ...base, phase: "error", error: "That isn't an image." });
      else if (file.size > MAX_BYTES) incoming.push({ ...base, phase: "error", error: "Over 8 MB, try a smaller photo." });
      else incoming.push({ ...base, phase: "analyzing" });
    }
    if (!incoming.length) return;
    setEntries((l) => [...l, ...incoming]);
    // The model runs one image at a time on the server, so analyse in sequence.
    const queue = incoming.filter((e) => e.phase === "analyzing");
    void (async () => {
      for (const e of queue) await analyse(e);
    })();
  }

  function onDrop(event: DragEvent<HTMLDivElement>): void {
    event.preventDefault();
    setDragging(false);
    if (mode) addFiles(event.dataTransfer.files, mode);
  }

  const entry = entries[current];
  const isLast = current >= entries.length - 1;
  const chosen = entry?.analysis?.candidates.filter((c) => entry.included[c.key]) ?? [];
  const saveable = chosen.filter((c) => {
    const d = entry?.drafts[c.key];
    return d && d.name.trim() && d.category;
  });
  const blocked = chosen.length - saveable.length;

  function advance(n: number): void {
    const total = saved + n;
    if (isLast) {
      if (total > 0) showToast(total === 1 ? "Added to your closet" : `${total} pieces added`, "success");
      onClose();
    } else {
      setSaved(total);
      setCurrent((c) => c + 1);
      setCropping(false);
    }
  }

  async function saveEntry(): Promise<void> {
    if (!entry?.analysis || blocked > 0 || saveable.length === 0) return;
    setSaving(true);
    let done = 0;
    try {
      for (const c of saveable) {
        await createItem(entry.drafts[c.key], { token: entry.analysis.token, key: c.key }, entry.file);
        done++;
      }
      await qc.invalidateQueries({ queryKey: WARDROBE_KEYS.all });
      advance(done);
    } catch (err) {
      if (done > 0) await qc.invalidateQueries({ queryKey: WARDROBE_KEYS.all });
      showToast(err instanceof Error ? err.message : "Couldn't save", "error");
    } finally {
      setSaving(false);
    }
  }

  async function onCrop(box: [number, number, number, number]): Promise<void> {
    if (!entry?.analysis) return;
    setCropBusy(true);
    try {
      const analysis = await cropCandidate(entry.analysis.token, box);
      // Keep the original photo for further crops (the crop response doesn't repeat it).
      const merged = { ...analysis, originalDataUrl: entry.analysis.originalDataUrl };
      patch(entry.id, applyAnalysis(entry, merged));
      setCropping(false);
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Couldn't analyse that selection", "error");
    } finally {
      setCropBusy(false);
    }
  }

  const picker = (m: UploadMode) => (
    <div
      onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
      onDragLeave={() => setDragging(false)}
      onDrop={onDrop}
      className={`flex flex-col items-center gap-3 rounded-[6px] border border-dashed px-5 py-9 text-center transition-colors ${dragging ? "border-blossom-400 bg-blossom-50" : "border-ink-300 bg-paper"}`}
    >
      <p className="font-editorial text-xl italic text-ink-900">{MODE_COPY[m].title}</p>
      <p className="max-w-[30ch] text-[13px] text-ink-500">{MODE_COPY[m].body}</p>
      <div className="mt-1 flex flex-wrap justify-center gap-3">
        <Button onClick={() => cameraRef.current?.click()}>Take a photo</Button>
        <Button variant="secondary" onClick={() => galleryRef.current?.click()}>
          {m === "item" ? "Choose photos" : "Choose a photo"}
        </Button>
      </div>
      <p className="text-[12px] text-ink-300">JPEG, PNG or WebP, up to 8 MB. Drop files here too.</p>
    </div>
  );

  const aiLine = ai.data
    ? ai.data.available
      ? ai.data.loaded
        ? `${ai.data.models.vision} ready (${ai.data.device.toUpperCase()})`
        : ai.data.loading
          ? "Loading the AI model, first use only…"
          : "AI model will load on first photo"
      : `AI analysis unavailable: ${ai.data.reason ?? "not installed"}. You can still add pieces by hand.`
    : null;

  let body: JSX.Element;
  if (mode === null) {
    body = (
      <div className="flex flex-col gap-4">
        <p className="text-[13px] text-ink-500">What are you adding?</p>
        {(["item", "outfit"] as const).map((m) => (
          <button
            key={m}
            type="button"
            onClick={() => setMode(m)}
            className="flex flex-col gap-1 rounded-[6px] bg-paper p-4 text-left outline-none ring-1 ring-hairline transition hover:ring-ink-300 focus-visible:ring-2 focus-visible:ring-blossom-300"
          >
            <span className="font-editorial text-[19px] italic text-ink-900">{MODE_COPY[m].title}</span>
            <span className="text-[13px] text-ink-500">{MODE_COPY[m].body}</span>
          </button>
        ))}
        {aiLine ? <p className="text-center text-[12px] text-ink-300">{aiLine}</p> : null}
      </div>
    );
  } else if (entries.length === 0) {
    body = (
      <div className="flex flex-col gap-4">
        {picker(mode)}
        <div className="flex items-center justify-between">
          <TextAction onClick={() => setMode(null)}>Change type</TextAction>
          {aiLine ? <span className="text-[12px] text-ink-300">{aiLine}</span> : null}
        </div>
      </div>
    );
  } else if (cropping && entry?.analysis?.originalDataUrl) {
    body = <CropTool src={entry.analysis.originalDataUrl} busy={cropBusy} onConfirm={(b) => void onCrop(b)} onCancel={() => setCropping(false)} />;
  } else {
    body = (
      <div className="flex flex-col gap-4">
        <div className="flex items-baseline justify-between">
          <Kicker>
            {entry.mode === "outfit" ? "Outfit photo" : "Photo"} {Math.min(current + 1, entries.length)} of {entries.length}
          </Kicker>
          {entry.mode === "item" ? <TextAction onClick={() => galleryRef.current?.click()}>Add more</TextAction> : null}
        </div>

        {entry.phase === "analyzing" ? (
          <div className="flex flex-col items-center gap-3 rounded-[6px] bg-paper px-4 py-10 text-center" role="status" aria-live="polite">
            <img src={entry.localUrl} alt="" className="h-44 w-auto rounded-md object-contain opacity-70" />
            <span className="size-5 animate-spin rounded-full border-2 border-ink-100 border-t-ink-900" aria-hidden="true" />
            <p className="font-editorial italic text-ink-700">
              {entry.mode === "outfit"
                ? "Finding each garment, then analysing it with FashionCLIP…"
                : "Analysing this photo with FashionCLIP…"}
            </p>
            {aiLine ? <p className="text-[12px] text-ink-300">{aiLine}</p> : null}
          </div>
        ) : null}

        {entry.phase === "error" ? (
          <div className="flex flex-col items-center gap-3 rounded-[6px] bg-paper px-4 py-10 text-center" role="alert">
            <img src={entry.localUrl} alt="" className="h-28 w-auto rounded-md object-contain opacity-50" />
            <p className="text-[14px] text-ink-700">{entry.error}</p>
            <div className="flex gap-4">
              {entry.error && !entry.error.includes("8 MB") && !entry.error.includes("image") ? (
                <TextAction onClick={() => void analyse(entry)}>Try again</TextAction>
              ) : null}
              <TextAction onClick={() => advance(0)}>{isLast ? "Done" : "Skip this one"}</TextAction>
            </div>
          </div>
        ) : null}

        {entry.phase === "ready" && entry.analysis ? (
          <>
            {entry.analysis.suggestedMode === "outfit" && entry.mode === "item" ? (
              <div className="flex flex-col gap-2 rounded-[6px] bg-blossom-50 p-3 text-[13px] text-ink-900 ring-1 ring-blossom-200">
                <p>This looks like a photo of a person wearing an outfit, not a single piece.</p>
                <Button size="sm" onClick={() => void analyse(entry, "outfit")}>
                  Split it into top and bottom
                </Button>
              </div>
            ) : null}

            {entry.analysis.notes.map((n) => (
              <p key={n} className="rounded-[4px] bg-warning/10 px-3 py-2 text-[12px] text-ink-700" role="status">{n}</p>
            ))}

            <p className="text-[12px] text-ink-500">
              {entry.analysis.aiStatus === "ready"
                ? `Analysed in ${((entry.analysis.timings.total_ms ?? 0) / 1000).toFixed(1)} s on this server. Check what was found, then save.`
                : "The AI model isn't available, so please fill in the details yourself."}
            </p>

            {entry.analysis.candidates.map((c, i) => (
              <CandidateEditor
                key={c.key}
                candidate={c}
                draft={entry.drafts[c.key]}
                onChange={(d) => patch(entry.id, { drafts: { ...entry.drafts, [c.key]: d } })}
                included={entry.included[c.key]}
                onIncludedChange={entry.mode === "outfit" ? (v) => patch(entry.id, { included: { ...entry.included, [c.key]: v } }) : undefined}
                defaultOpen={entry.mode === "item" || i === 0}
              />
            ))}

            {entry.mode === "outfit" ? (
              <div className="rounded-[6px] bg-paper p-3 text-[13px] text-ink-700 ring-1 ring-hairline">
                {entry.analysis.candidates.length === 0 ? "No garments were found automatically. " : "Missing a piece, or a cut looks off? "}
                {entry.analysis.originalDataUrl ? (
                  <TextAction onClick={() => setCropping(true)}>Draw a box around it</TextAction>
                ) : null}
              </div>
            ) : null}

            <div className="sticky bottom-0 -mx-1 flex items-center justify-between gap-3 bg-card px-1 pb-1 pt-3">
              <TextAction onClick={() => advance(0)} disabled={saving}>{isLast ? "Cancel" : "Skip photo"}</TextAction>
              <Button onClick={() => void saveEntry()} isLoading={saving} disabled={saveable.length === 0 || blocked > 0}>
                {saveable.length > 1 ? `Save ${saveable.length} pieces` : "Save piece"}
              </Button>
            </div>
            {blocked > 0 ? <p className="text-center text-[12px] text-warning">Choose a category for every piece you're saving.</p> : null}
          </>
        ) : null}
      </div>
    );
  }

  return (
    <BottomSheet open={open} onClose={onClose} title={entries.length === 0 ? "Add to your closet" : undefined}>
      <div className="max-h-[82vh] overflow-y-auto pb-2 pr-2">{body}</div>
      <input
        ref={galleryRef} type="file" accept="image/jpeg,image/png,image/webp" multiple={mode === "item"} hidden
        onChange={(e) => { if (e.target.files && mode) addFiles(e.target.files, mode); e.target.value = ""; }}
      />
      <input
        ref={cameraRef} type="file" accept="image/*" capture="environment" hidden
        onChange={(e) => { if (e.target.files && mode) addFiles(e.target.files, mode); e.target.value = ""; }}
      />
    </BottomSheet>
  );
}
