import type { JSX } from "react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence } from "framer-motion";

import { BottomSheet, Button, EmptyState, ErrorState, useToast } from "@/components/ui";
import { AuthedImage } from "@/modules/wardrobe/components/AuthedImage";
import { BuilderSheet } from "@/modules/wardrobe/components/BuilderSheet";
import { RankedLook } from "@/modules/wardrobe/components/RankedLook";
import { RankingSummary } from "@/modules/wardrobe/components/ScoreBreakdown";
import { Pill, TextAction } from "@/modules/wardrobe/components/primitives";
import { useAiStatus, useGenerate, useItems, useOutfitMutations } from "@/modules/wardrobe/hooks/useWardrobe";
import { itemImagePath } from "@/modules/wardrobe/services/wardrobe.api";
import type { Outfit, RankingStats, WardrobeOccasion } from "@/modules/wardrobe/types/wardrobe.types";
import { OCCASION_LABELS, OCCASIONS, localISODate } from "@/modules/wardrobe/utils/wardrobe.format";

const VISIBLE = 4;

export function IdeasSection({ onAdd }: { onAdd: () => void }): JSX.Element {
  const { showToast } = useToast();
  const items = useItems();
  const ai = useAiStatus(true);
  const generate = useGenerate();
  const { favorite, wear } = useOutfitMutations();

  const [occasion, setOccasion] = useState<WardrobeOccasion | null>(null);
  const [excluded, setExcluded] = useState<number[]>([]);
  const [seed, setSeed] = useState(0);
  const [ranked, setRanked] = useState<Outfit[]>([]);
  const [slots, setSlots] = useState<number[]>([]); // indexes into `ranked` currently shown
  const [stats, setStats] = useState<RankingStats | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [excludeOpen, setExcludeOpen] = useState(false);
  const [builderOpen, setBuilderOpen] = useState(false);
  const requestId = useRef(0);

  const itemCount = items.data?.length ?? 0;

  const run = useCallback(() => {
    const id = ++requestId.current;
    generate.mutate(
      { occasion, excludeItemIds: excluded, seed },
      {
        onSuccess: (res) => {
          if (id !== requestId.current) return;
          setRanked(res.outfits);
          setSlots(res.outfits.slice(0, VISIBLE).map((_, i) => i));
          setStats(res.stats);
          setMessage(res.message);
        },
      },
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `generate` changes identity every render
  }, [occasion, excluded, seed]);

  useEffect(() => {
    if (itemCount > 0) run();
  }, [run, itemCount]);

  const shown = useMemo(() => slots.map((i) => ranked[i]).filter(Boolean), [slots, ranked]);
  const nextUnseen = useMemo(() => {
    const used = new Set(slots);
    return ranked.findIndex((_, i) => !used.has(i));
  }, [slots, ranked]);

  function tryAnother(slotPos: number): void {
    if (nextUnseen < 0) return;
    setSlots((s) => s.map((v, i) => (i === slotPos ? nextUnseen : v)));
  }

  function patchOutfit(updated: Outfit): void {
    setRanked((r) => r.map((o) => (o.id === updated.id ? { ...o, isFavorite: updated.isFavorite } : o)));
  }

  function toggleFavorite(outfit: Outfit): void {
    favorite.mutate(
      { id: outfit.id, value: !outfit.isFavorite },
      {
        onSuccess: (u) => {
          patchOutfit(u);
          showToast(u.isFavorite ? "Saved to favourites" : "Removed from favourites", "success");
        },
        onError: () => showToast("Couldn't update favourites", "error"),
      },
    );
  }

  function wearToday(outfit: Outfit): void {
    wear.mutate(
      { id: outfit.id, day: localISODate() },
      {
        onSuccess: () => showToast("Logged in today's diary", "success"),
        onError: () => showToast("Couldn't log this look", "error"),
      },
    );
  }

  if (items.isLoading) return <div className="aspect-[4/5] w-full animate-pulse rounded-[6px] bg-paper-deep/70" aria-busy="true" />;
  if (items.isError) return <ErrorState title="Couldn't load your closet" onRetry={() => void items.refetch()} />;
  if (itemCount === 0) {
    return (
      <EmptyState
        icon={<span className="font-editorial italic">✶</span>}
        title="Ideas start with your closet"
        description="Add a few tops and bottoms and I'll rank every combination."
        action={<Button onClick={onAdd}>Add pieces</Button>}
      />
    );
  }

  return (
    <div className="flex flex-col gap-5">
      <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden" role="group" aria-label="Occasion">
        <Pill selected={occasion === null} onClick={() => setOccasion(null)}>Anything</Pill>
        {OCCASIONS.map((o) => (
          <Pill key={o} selected={occasion === o} onClick={() => setOccasion(o)}>{OCCASION_LABELS[o]}</Pill>
        ))}
      </div>

      <div className="flex items-center justify-between">
        <TextAction onClick={() => setExcludeOpen(true)}>{excluded.length ? `Leaving out ${excluded.length}` : "Leave pieces out"}</TextAction>
        <TextAction onClick={() => setBuilderOpen(true)}>Style your own</TextAction>
        <TextAction onClick={() => setSeed((s) => s + 1)} disabled={generate.isPending}>Re-rank</TextAction>
      </div>

      {generate.isPending ? (
        <div className="flex flex-col gap-3" role="status" aria-live="polite">
          <p className="font-editorial italic text-ink-700">
            {ai.data?.loading && !ai.data.loaded
              ? "Loading the AI model (first use only), then ranking your combinations…"
              : "Ranking your outfit combinations…"}
          </p>
          {ranked.length === 0 ? <div className="aspect-[4/5] animate-pulse rounded-[6px] bg-paper-deep/70" /> : null}
        </div>
      ) : stats ? (
        <RankingSummary stats={stats} shown={shown.length} />
      ) : null}

      {generate.isError ? (
        <ErrorState title="Couldn't rank your looks" onRetry={run} />
      ) : shown.length === 0 && !generate.isPending ? (
        <EmptyState
          icon={<span className="font-editorial italic">…</span>}
          title="No good pairings yet"
          description={message ?? "Nothing pairs well with those choices."}
          action={<Button size="sm" onClick={onAdd}>Add pieces</Button>}
        />
      ) : (
        <div className={`flex flex-col gap-6 transition-opacity ${generate.isPending ? "opacity-50" : ""}`}>
          <p className="text-center text-[11px] italic text-ink-500">
            Boards are flat-lays of your own photos, not a try-on.
          </p>
          <AnimatePresence initial={false} mode="popLayout">
            {shown.map((outfit, pos) => (
              <RankedLook
                key={outfit.id}
                outfit={outfit}
                rank={ranked.indexOf(outfit) + 1}
                onToggleFavorite={toggleFavorite}
                onWear={wearToday}
                onTryAnother={() => tryAnother(pos)}
                canTryAnother={nextUnseen >= 0}
                busy={{ favorite: favorite.isPending, wear: wear.isPending }}
              />
            ))}
          </AnimatePresence>
        </div>
      )}

      <BuilderSheet open={builderOpen} onClose={() => setBuilderOpen(false)} />

      <BottomSheet open={excludeOpen} onClose={() => setExcludeOpen(false)} title="Leave out of these ideas">
        <div className="max-h-[60vh] overflow-y-auto pr-2">
          <p className="mb-3 text-[13px] text-ink-500">Tap anything you don't feel like wearing right now.</p>
          <div className="grid grid-cols-3 gap-3">
            {(items.data ?? []).map((item) => {
              const out = excluded.includes(item.id);
              return (
                <button
                  key={item.id}
                  type="button"
                  aria-pressed={out}
                  aria-label={`${out ? "Include" : "Leave out"} ${item.name}`}
                  onClick={() => setExcluded((ex) => (out ? ex.filter((x) => x !== item.id) : [...ex, item.id]))}
                  className={`relative aspect-[4/5] overflow-hidden rounded-[6px] bg-paper ring-1 outline-none focus-visible:ring-2 focus-visible:ring-blossom-300 ${out ? "opacity-40 ring-ink-900" : "ring-hairline"}`}
                >
                  <AuthedImage path={itemImagePath(item.id, "thumb")} alt="" className="size-full p-2" />
                  {out ? <span className="absolute inset-0 flex items-center justify-center text-2xl text-ink-900">✕</span> : null}
                </button>
              );
            })}
          </div>
          <div className="mt-4 flex items-center justify-between">
            <TextAction onClick={() => setExcluded([])} disabled={excluded.length === 0}>Clear</TextAction>
            <Button onClick={() => setExcludeOpen(false)}>Done</Button>
          </div>
        </div>
      </BottomSheet>
    </div>
  );
}
