import type { JSX } from "react";
import { useEffect, useState } from "react";

import { BottomSheet, Button, useToast } from "@/components/ui";
import { AuthedImage } from "@/modules/wardrobe/components/AuthedImage";
import { AttributeList, FactorBars, ScoreBadge } from "@/modules/wardrobe/components/ScoreBreakdown";
import { HeartButton, Kicker, Swatch, TextAction } from "@/modules/wardrobe/components/primitives";
import { useOutfitMutations } from "@/modules/wardrobe/hooks/useWardrobe";
import { outfitPreviewPath } from "@/modules/wardrobe/services/wardrobe.api";
import type { Outfit } from "@/modules/wardrobe/types/wardrobe.types";
import {
  CATEGORY_SINGULAR,
  localISODate,
  longDate,
  outfitTitle,
} from "@/modules/wardrobe/utils/wardrobe.format";

export interface OutfitSheetProps {
  outfit: Outfit | null;
  onClose: () => void;
  /** Called after the outfit's favourite state changes so the parent can refresh its copy. */
  onChange?: (outfit: Outfit) => void;
}

/** Full-size look: board, pieces, the reasoning, and the diary/favourite actions. */
export function OutfitSheet({ outfit, onClose, onChange }: OutfitSheetProps): JSX.Element {
  const { showToast } = useToast();
  const { favorite, wear } = useOutfitMutations();
  const [day, setDay] = useState(localISODate());
  const [note, setNote] = useState("");
  const [showLog, setShowLog] = useState(false);

  useEffect(() => {
    setDay(localISODate());
    setNote("");
    setShowLog(false);
  }, [outfit?.id]);

  function toggleFavorite(): void {
    if (!outfit) return;
    favorite.mutate(
      { id: outfit.id, value: !outfit.isFavorite },
      {
        onSuccess: (updated) => {
          onChange?.(updated);
          showToast(updated.isFavorite ? "Saved to favourites" : "Removed from favourites", "success");
        },
        onError: () => showToast("Couldn't update favourites", "error"),
      },
    );
  }

  function logWorn(target: string = day): void {
    if (!outfit) return;
    wear.mutate(
      { id: outfit.id, day: target, note: note.trim() || undefined },
      {
        onSuccess: () => {
          showToast(target === localISODate() ? "Added to today's diary" : `Added to ${longDate(target)}`, "success");
          onClose();
        },
        onError: () => showToast("Couldn't log this look", "error"),
      },
    );
  }

  return (
    <BottomSheet open={outfit !== null} onClose={onClose} title={outfit ? outfitTitle(outfit.items) : undefined}>
      {outfit ? (
        <div className="max-h-[76vh] overflow-y-auto pb-2 pr-2">
          <div className="relative overflow-hidden rounded-[6px] ring-1 ring-hairline">
            <AuthedImage path={outfitPreviewPath(outfit.id, 800)} alt={`Outfit board: ${outfitTitle(outfit.items)}`} className="aspect-[4/5] w-full" fit="cover" />
            <div className="absolute right-2 top-2">
              <HeartButton active={outfit.isFavorite} busy={favorite.isPending} onToggle={toggleFavorite} />
            </div>
          </div>
          <p className="mt-2 text-center text-[11px] italic text-ink-500">
            A flat-lay of your own pieces, not a try-on.
          </p>

          {outfit.score !== null ? (
            <div className="mt-4 flex items-center gap-4">
              <ScoreBadge score={outfit.score} size={64} />
              <div>
                <Kicker>{outfit.grade}</Kicker>
                <p className="mt-0.5 text-[12px] text-ink-500">
                  {outfit.scoredOn ? `Scored ${outfit.scoredOn}` : ""}
                </p>
              </div>
            </div>
          ) : null}

          {outfit.explanation ? (
            <div className="mt-4">
              <Kicker>Why this works</Kicker>
              <p className="mt-1.5 font-editorial text-[16px] italic leading-relaxed text-ink-700">{outfit.explanation}</p>
            </div>
          ) : null}

          {outfit.factors.length ? (
            <div className="mt-5">
              <Kicker className="mb-2">How the score was calculated</Kicker>
              <FactorBars outfit={outfit} />
            </div>
          ) : null}
          {outfit.attributes.length ? (
            <div className="mt-5">
              <Kicker className="mb-2">What the model saw</Kicker>
              <AttributeList attributes={outfit.attributes} />
            </div>
          ) : null}

          <ul className="mt-5 divide-y divide-hairline border-y border-hairline">
            {outfit.items.map((item) => (
              <li key={item.id} className="flex items-center gap-3 py-2.5">
                <Swatch hex={item.primaryHex} label={item.primaryColor} size={14} />
                <span className="flex-1 text-[15px] text-ink-900">{item.name}</span>
                <span className="text-[11px] uppercase tracking-[0.16em] text-ink-500">{CATEGORY_SINGULAR[item.category]}</span>
              </li>
            ))}
          </ul>

          <p className="mt-3 text-[13px] text-ink-500">
            {outfit.timesWorn > 0
              ? `Worn ${outfit.timesWorn} time${outfit.timesWorn === 1 ? "" : "s"}${outfit.lastWornOn ? `, last on ${longDate(outfit.lastWornOn)}` : ""}.`
              : "You haven't worn this combination yet."}
          </p>

          {showLog ? (
            <div className="mt-4 flex flex-col gap-3 rounded-[6px] bg-paper p-3 ring-1 ring-hairline">
              <label className="flex flex-col gap-1 text-[11px] uppercase tracking-[0.18em] text-ink-500">
                Day
                <input
                  type="date"
                  value={day}
                  max={localISODate()}
                  onChange={(e) => setDay(e.target.value || localISODate())}
                  className="rounded-md border border-hairline bg-white px-3 py-2 text-[15px] normal-case tracking-normal text-ink-900 outline-none focus:border-blossom-300"
                />
              </label>
              <label className="flex flex-col gap-1 text-[11px] uppercase tracking-[0.18em] text-ink-500">
                A note, if you like
                <input
                  value={note}
                  maxLength={200}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="Brunch with friends"
                  className="rounded-md border border-hairline bg-white px-3 py-2 text-[15px] normal-case tracking-normal text-ink-900 outline-none focus:border-blossom-300"
                />
              </label>
              <Button fullWidth isLoading={wear.isPending} onClick={() => logWorn()}>
                Add to my diary
              </Button>
            </div>
          ) : (
            <div className="mt-5 flex items-center justify-between gap-3">
              <Button onClick={() => logWorn(localISODate())} isLoading={wear.isPending}>
                Wear this today
              </Button>
              <TextAction onClick={() => setShowLog(true)}>Log another day</TextAction>
            </div>
          )}
        </div>
      ) : null}
    </BottomSheet>
  );
}
