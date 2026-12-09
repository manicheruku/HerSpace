import type { JSX } from "react";
import { useMemo, useState } from "react";

import { BottomSheet, Button, ErrorState, useToast } from "@/components/ui";
import { AuthedImage } from "@/modules/wardrobe/components/AuthedImage";
import { Kicker, Swatch, TextAction } from "@/modules/wardrobe/components/primitives";
import { useHistory, useOutfitMutations, useOutfits } from "@/modules/wardrobe/hooks/useWardrobe";
import { outfitPreviewPath } from "@/modules/wardrobe/services/wardrobe.api";
import type { HistoryEntry } from "@/modules/wardrobe/types/wardrobe.types";
import { localISODate, longDate, outfitTitle } from "@/modules/wardrobe/utils/wardrobe.format";

const WEEKDAYS = ["M", "T", "W", "T", "F", "S", "S"];

function iso(y: number, m: number, d: number): string {
  return localISODate(new Date(y, m, d));
}

export function DiarySection(): JSX.Element {
  const { showToast } = useToast();
  const today = localISODate();
  const now = new Date();
  const [cursor, setCursor] = useState({ y: now.getFullYear(), m: now.getMonth() });
  const [day, setDay] = useState<string | null>(null);

  const first = new Date(cursor.y, cursor.m, 1);
  const daysInMonth = new Date(cursor.y, cursor.m + 1, 0).getDate();
  const lead = (first.getDay() + 6) % 7; // Monday-first
  const from = iso(cursor.y, cursor.m, 1);
  const to = iso(cursor.y, cursor.m, daysInMonth);
  const { data, isLoading, isError, refetch } = useHistory(from, to);

  const byDay = useMemo(() => new Map((data ?? []).map((e) => [e.wornOn, e])), [data]);
  const entry = day ? (byDay.get(day) ?? null) : null;
  const atCurrentMonth = cursor.y === now.getFullYear() && cursor.m === now.getMonth();

  function shift(delta: number): void {
    setCursor((c) => {
      const d = new Date(c.y, c.m + delta, 1);
      return { y: d.getFullYear(), m: d.getMonth() };
    });
  }

  return (
    <div className="flex flex-col gap-5">
      <div className="flex items-end justify-between">
        <div>
          <Kicker>{cursor.y}</Kicker>
          <h2 className="font-editorial text-[26px] italic leading-tight text-ink-900">
            {first.toLocaleDateString(undefined, { month: "long" })}
          </h2>
        </div>
        <div className="flex items-center gap-1">
          <button type="button" onClick={() => shift(-1)} aria-label="Previous month" className="flex size-9 items-center justify-center rounded-full text-xl text-ink-700 outline-none hover:bg-paper-deep/60 focus-visible:ring-2 focus-visible:ring-blossom-300">
            ‹
          </button>
          <button type="button" onClick={() => shift(1)} disabled={atCurrentMonth} aria-label="Next month" className="flex size-9 items-center justify-center rounded-full text-xl text-ink-700 outline-none hover:bg-paper-deep/60 focus-visible:ring-2 focus-visible:ring-blossom-300 disabled:opacity-30">
            ›
          </button>
        </div>
      </div>

      {isError ? (
        <ErrorState title="Couldn't open your diary" onRetry={() => void refetch()} />
      ) : (
        <>
          <div className="grid grid-cols-7 gap-1.5 text-center" role="grid" aria-label="Outfit diary" aria-busy={isLoading}>
            {WEEKDAYS.map((w, i) => (
              <span key={i} className="pb-1 text-[10px] uppercase tracking-[0.18em] text-ink-300" role="columnheader">
                {w}
              </span>
            ))}
            {Array.from({ length: lead }).map((_, i) => (
              <span key={`lead-${i}`} />
            ))}
            {Array.from({ length: daysInMonth }).map((_, i) => {
              const d = i + 1;
              const key = iso(cursor.y, cursor.m, d);
              const e = byDay.get(key);
              const future = key > today;
              const isToday = key === today;
              return (
                <button
                  key={key}
                  type="button"
                  role="gridcell"
                  disabled={future}
                  onClick={() => setDay(key)}
                  aria-label={`${longDate(key)}${e ? `: ${outfitTitle(e.outfit.items)}` : future ? "" : ", nothing logged"}`}
                  className={`relative aspect-[4/5] overflow-hidden rounded-[4px] outline-none transition focus-visible:ring-2 focus-visible:ring-blossom-300 ${
                    e ? "ring-1 ring-hairline" : future ? "opacity-30" : "bg-paper/70 ring-1 ring-hairline/60 hover:bg-paper"
                  } ${isToday ? "ring-2 ring-ink-900" : ""}`}
                >
                  {e ? (
                    <AuthedImage path={outfitPreviewPath(e.outfit.id, 240)} alt="" className="size-full" fit="cover" />
                  ) : null}
                  <span
                    className={`absolute left-1 top-0.5 font-editorial text-[11px] ${e ? "rounded bg-paper/80 px-1 text-ink-900" : "text-ink-500"}`}
                  >
                    {d}
                  </span>
                </button>
              );
            })}
          </div>
          <p className="text-center font-editorial text-[14px] italic text-ink-500">
            {isLoading
              ? "Opening the pages…"
              : (data?.length ?? 0) === 0
                ? "Nothing logged this month yet. Wear a look and it will appear here."
                : `${data!.length} look${data!.length === 1 ? "" : "s"} this month`}
          </p>
        </>
      )}

      <DaySheet
        day={day}
        today={today}
        entry={entry}
        onClose={() => setDay(null)}
        onDone={(message) => {
          showToast(message, "success");
          setDay(null);
        }}
      />
    </div>
  );
}

function DaySheet({
  day,
  today,
  entry,
  onClose,
  onDone,
}: {
  day: string | null;
  today: string;
  entry: HistoryEntry | null;
  onClose: () => void;
  onDone: (message: string) => void;
}): JSX.Element {
  const { showToast } = useToast();
  const { wear, unwear } = useOutfitMutations();
  const outfits = useOutfits(false);
  const [pick, setPick] = useState<number | null>(null);
  const [note, setNote] = useState("");

  function log(): void {
    if (!day || pick === null) return;
    wear.mutate(
      { id: pick, day, note: note.trim() || undefined },
      {
        onSuccess: () => {
          setPick(null);
          setNote("");
          onDone("Added to your diary");
        },
        onError: () => showToast("Couldn't add this look", "error"),
      },
    );
  }

  return (
    <BottomSheet open={day !== null} onClose={onClose} title={day ? longDate(day) : undefined}>
      <div className="max-h-[76vh] overflow-y-auto pb-2 pr-2">
        {entry ? (
          <div className="flex flex-col gap-4">
            <div className="overflow-hidden rounded-[6px] ring-1 ring-hairline">
              <AuthedImage path={outfitPreviewPath(entry.outfit.id, 800)} alt={`Outfit worn: ${outfitTitle(entry.outfit.items)}`} className="aspect-[4/5] w-full" fit="cover" />
            </div>
            <p className="font-editorial text-[18px] italic text-ink-900">{outfitTitle(entry.outfit.items)}</p>
            {entry.note ? <p className="border-l-2 border-blossom-200 pl-3 text-[14px] text-ink-700">{entry.note}</p> : null}
            <ul className="flex flex-wrap gap-x-5 gap-y-1.5">
              {entry.outfit.items.map((i) => (
                <li key={i.id} className="flex items-center gap-2 text-[13px] text-ink-700">
                  <Swatch hex={i.primaryHex} label={i.primaryColor} />
                  {i.name}
                </li>
              ))}
            </ul>
            <div className="flex justify-end">
              <TextAction
                tone="danger"
                disabled={unwear.isPending}
                onClick={() =>
                  day &&
                  unwear.mutate(day, {
                    onSuccess: () => onDone("Removed from your diary"),
                    onError: () => showToast("Couldn't remove it", "error"),
                  })
                }
              >
                Remove from diary
              </TextAction>
            </div>
          </div>
        ) : day && day <= today ? (
          <div className="flex flex-col gap-4">
            <p className="text-[14px] text-ink-500">Nothing logged for this day. Choose a look you wore:</p>
            {outfits.isLoading ? (
              <div className="h-28 animate-pulse rounded bg-paper-deep/70" />
            ) : (outfits.data ?? []).length === 0 ? (
              <p className="rounded-[6px] bg-paper p-4 text-center font-editorial italic text-ink-500">
                No looks yet. Try Ideas or Today's look first, then log it here.
              </p>
            ) : (
              <div className="-mx-1 flex gap-3 overflow-x-auto px-1 pb-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
                {(outfits.data ?? []).map((o) => (
                  <button
                    key={o.id}
                    type="button"
                    aria-pressed={pick === o.id}
                    aria-label={outfitTitle(o.items)}
                    onClick={() => setPick(o.id)}
                    className={`aspect-[4/5] w-24 shrink-0 overflow-hidden rounded-[6px] outline-none ring-1 focus-visible:ring-2 focus-visible:ring-blossom-300 ${pick === o.id ? "ring-2 ring-ink-900" : "ring-hairline"}`}
                  >
                    <AuthedImage path={outfitPreviewPath(o.id, 240)} alt="" className="size-full" fit="cover" />
                  </button>
                ))}
              </div>
            )}
            <input
              value={note}
              maxLength={200}
              onChange={(e) => setNote(e.target.value)}
              placeholder="A note, if you like"
              aria-label="Note"
              className="rounded-md border border-hairline bg-white px-3 py-2.5 text-[15px] text-ink-900 outline-none placeholder:text-ink-300 focus:border-blossom-300"
            />
            <Button fullWidth disabled={pick === null} isLoading={wear.isPending} onClick={log}>
              Add to my diary
            </Button>
          </div>
        ) : null}
      </div>
    </BottomSheet>
  );
}
