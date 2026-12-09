import type { JSX } from "react";
import { useState } from "react";
import { motion, useReducedMotion } from "framer-motion";

import { Button, EmptyState, ErrorState, useToast } from "@/components/ui";
import { AuthedImage } from "@/modules/wardrobe/components/AuthedImage";
import { OutfitSheet } from "@/modules/wardrobe/components/OutfitSheet";
import { RankingSummary, ScoreBadge } from "@/modules/wardrobe/components/ScoreBreakdown";
import { HeartButton, Kicker, Swatch, TextAction } from "@/modules/wardrobe/components/primitives";
import { useDaily, useOutfitMutations } from "@/modules/wardrobe/hooks/useWardrobe";
import { outfitPreviewPath } from "@/modules/wardrobe/services/wardrobe.api";
import { localISODate, longDate, outfitTitle } from "@/modules/wardrobe/utils/wardrobe.format";

function greeting(): string {
  const h = new Date().getHours();
  if (h < 5) return "Still up, beautiful?";
  if (h < 12) return "Good morning, beautiful";
  if (h < 17) return "Good afternoon, beautiful";
  return "Good evening, beautiful";
}

export function TodaySection({ onAdd }: { onAdd: () => void }): JSX.Element {
  const reduce = useReducedMotion();
  const { showToast } = useToast();
  const { data, isLoading, isError, refetch } = useDaily();
  const { favorite, wear, unwear, regenerateToday } = useOutfitMutations();
  const [detailOpen, setDetailOpen] = useState(false);

  if (isLoading) {
    return (
      <div className="flex flex-col gap-4" aria-busy="true">
        <div className="h-5 w-48 animate-pulse rounded bg-paper-deep/70" />
        <div className="aspect-[4/5] w-full animate-pulse rounded-[6px] bg-paper-deep/70" />
      </div>
    );
  }
  if (isError || !data) {
    return <ErrorState title="Couldn't choose today's look" description="Please check your connection and try again." onRetry={() => void refetch()} />;
  }

  const outfit = data.outfit;

  if (!outfit) {
    return (
      <div className="flex flex-col gap-2">
        <p className="font-editorial text-2xl italic text-ink-900">{greeting()}</p>
        <EmptyState
          icon={<span className="font-editorial italic">?</span>}
          title="Nothing to suggest just yet"
          description={data.message ?? "Add a few pieces and I'll put today's look together."}
          action={<Button onClick={onAdd}>Add pieces</Button>}
        />
      </div>
    );
  }

  const title = outfitTitle(outfit.items);

  function onWear(): void {
    if (!outfit) return;
    wear.mutate(
      { id: outfit.id, day: localISODate() },
      {
        onSuccess: () => showToast("Logged in your diary", "success"),
        onError: () => showToast("Couldn't log this look", "error"),
      },
    );
  }

  function onUndo(): void {
    unwear.mutate(localISODate(), {
      onSuccess: () => showToast("Removed from today's diary", "success"),
      onError: () => showToast("Couldn't undo that", "error"),
    });
  }

  return (
    <motion.div
      className="flex flex-col gap-5"
      initial={reduce ? false : { opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.45, ease: "easeOut" }}
    >
      <div>
        <p className="font-editorial text-[26px] italic leading-tight text-ink-900">{greeting()}</p>
        <p className="mt-1 text-[13px] text-ink-500">
          {longDate(data.date)}
          {data.weather ? ` · ${data.weather.icon} ${Math.round(data.weather.tempC)}°C, ${data.weather.condition.toLowerCase()}` : ""}
        </p>
      </div>

      <div>
        <Kicker className="mb-2">{data.alreadyWorn ? "What you wore today" : "Your look for today"}</Kicker>
        <div className="relative overflow-hidden rounded-[6px] ring-1 ring-hairline">
          <button type="button" onClick={() => setDetailOpen(true)} aria-label={`View details: ${title}`} className="block w-full outline-none focus-visible:ring-2 focus-visible:ring-blossom-300">
            <AuthedImage path={outfitPreviewPath(outfit.id, 800)} alt={`Today's outfit board: ${title}`} className="aspect-[4/5] w-full" fit="cover" />
          </button>
          <div className="absolute right-2 top-2">
            <HeartButton
              active={outfit.isFavorite}
              busy={favorite.isPending}
              onToggle={() =>
                favorite.mutate(
                  { id: outfit.id, value: !outfit.isFavorite },
                  {
                    onSuccess: (o) => showToast(o.isFavorite ? "Saved to favourites" : "Removed from favourites", "success"),
                    onError: () => showToast("Couldn't update favourites", "error"),
                  },
                )
              }
            />
          </div>
        </div>
      </div>

      <div>
        <div className="flex items-center gap-4">
          <ScoreBadge score={outfit.score} size={64} />
          <div className="min-w-0">
            {outfit.grade ? <Kicker>{outfit.grade}</Kicker> : null}
            <h2 className="mt-0.5 font-editorial text-[21px] font-normal italic leading-snug text-ink-900">{title}</h2>
          </div>
        </div>
        <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5">
          {outfit.items.map((item) => (
            <li key={item.id} className="flex items-center gap-2 text-[13px] text-ink-700">
              <Swatch hex={item.primaryHex} label={item.primaryColor} />
              {item.name}
            </li>
          ))}
        </ul>
        {outfit.explanation ? (
          <p className="mt-4 border-l-2 border-blossom-200 pl-3 text-[14px] leading-relaxed text-ink-700">{outfit.explanation}</p>
        ) : null}
      </div>

      {data.stats && !data.alreadyWorn ? <RankingSummary stats={data.stats} /> : null}

      {data.alreadyWorn ? (
        <div className="flex items-center justify-between rounded-[6px] bg-paper px-4 py-3 ring-1 ring-hairline">
          <p className="font-editorial italic text-ink-700">Logged in your diary ✓</p>
          <TextAction onClick={onUndo} disabled={unwear.isPending}>
            Undo
          </TextAction>
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          <Button fullWidth size="lg" onClick={onWear} isLoading={wear.isPending}>
            Wear this today
          </Button>
          <div className="flex items-center justify-between px-1">
            <TextAction
              onClick={() =>
                regenerateToday.mutate(undefined, { onError: () => showToast("Couldn't find another look", "error") })
              }
              disabled={regenerateToday.isPending}
            >
              {regenerateToday.isPending ? "Choosing…" : "Try another"}
            </TextAction>
            <TextAction onClick={onWear} disabled={wear.isPending}>
              I already wore this
            </TextAction>
            <TextAction onClick={() => setDetailOpen(true)}>Details</TextAction>
          </div>
          {data.skippedCount > 0 ? (
            <p className="text-center text-[12px] text-ink-300">
              {data.skippedCount} look{data.skippedCount === 1 ? "" : "s"} set aside today
            </p>
          ) : null}
        </div>
      )}

      <OutfitSheet outfit={detailOpen ? outfit : null} onClose={() => setDetailOpen(false)} />
    </motion.div>
  );
}
