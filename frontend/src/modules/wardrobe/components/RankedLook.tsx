import type { JSX } from "react";
import { useState } from "react";
import { motion, useReducedMotion } from "framer-motion";

import { Button } from "@/components/ui";
import { AuthedImage } from "@/modules/wardrobe/components/AuthedImage";
import { AttributeList, FactorBars, ScoreBadge } from "@/modules/wardrobe/components/ScoreBreakdown";
import { HeartButton, Kicker, Swatch, TextAction } from "@/modules/wardrobe/components/primitives";
import { itemImagePath, outfitPreviewPath } from "@/modules/wardrobe/services/wardrobe.api";
import type { Outfit, WardrobeItem } from "@/modules/wardrobe/types/wardrobe.types";
import { CATEGORY_SINGULAR, outfitTitle } from "@/modules/wardrobe/utils/wardrobe.format";

function Piece({ item }: { item: WardrobeItem }): JSX.Element {
  return (
    <div className="flex min-w-0 flex-1 items-center gap-2.5">
      <div className="h-16 w-12 shrink-0 overflow-hidden rounded-[4px] bg-paper ring-1 ring-hairline">
        <AuthedImage path={itemImagePath(item.id, "thumb")} alt="" className="size-full p-1" />
      </div>
      <div className="min-w-0">
        <p className="text-[10px] uppercase tracking-[0.16em] text-ink-500">{CATEGORY_SINGULAR[item.category]}</p>
        <p className="truncate text-[13px] text-ink-900">{item.name}</p>
        <p className="flex items-center gap-1.5 text-[11px] text-ink-500">
          <Swatch hex={item.primaryHex} label={item.primaryColor} size={9} />
          {item.primaryColor}
        </p>
      </div>
    </div>
  );
}

export interface RankedLookProps {
  outfit: Outfit;
  rank: number;
  onToggleFavorite: (o: Outfit) => void;
  onWear: (o: Outfit) => void;
  onTryAnother: () => void;
  canTryAnother: boolean;
  busy?: { favorite?: boolean; wear?: boolean };
}

/** A ranked recommendation: score, the actual pieces, the reasoning and the evidence. */
export function RankedLook({ outfit, rank, onToggleFavorite, onWear, onTryAnother, canTryAnother, busy }: RankedLookProps): JSX.Element {
  const reduce = useReducedMotion();
  const [showScore, setShowScore] = useState(false);
  const [showAttrs, setShowAttrs] = useState(false);
  const core = outfit.items.filter((i) => outfit.coreIds.includes(i.id));
  const extras = outfit.items.filter((i) => !outfit.coreIds.includes(i.id));

  return (
    <motion.article
      layout={!reduce}
      initial={reduce ? false : { opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      exit={reduce ? undefined : { opacity: 0, y: -8 }}
      transition={{ duration: 0.35, ease: "easeOut" }}
      className="flex flex-col gap-4 border-t border-hairline pt-5 first:border-t-0 first:pt-0"
      aria-label={`Rank ${rank}: ${outfitTitle(outfit.items)}, ${Math.round(outfit.score ?? 0)} out of 100`}
    >
      <header className="flex items-center gap-4">
        <ScoreBadge score={outfit.score} size={66} />
        <div className="min-w-0">
          <Kicker>N° {rank}{outfit.grade ? ` · ${outfit.grade}` : ""}</Kicker>
          <h3 className="mt-0.5 font-editorial text-[19px] font-normal italic leading-snug text-ink-900">
            {core.map((c) => c.name).join(" with ")}
          </h3>
        </div>
      </header>

      <div className="relative overflow-hidden rounded-[6px] ring-1 ring-hairline">
        <AuthedImage path={outfitPreviewPath(outfit.id, 640)} alt={`Outfit board: ${outfitTitle(outfit.items)}`} className="aspect-[4/5] w-full" fit="cover" />
        <div className="absolute right-2 top-2">
          <HeartButton active={outfit.isFavorite} busy={busy?.favorite} onToggle={() => onToggleFavorite(outfit)} />
        </div>
      </div>

      <div className="flex gap-3">
        {core.map((i) => (
          <Piece key={i.id} item={i} />
        ))}
      </div>
      {extras.length ? (
        <p className="text-[12px] text-ink-500">Finished with {extras.map((e) => e.name.toLowerCase()).join(" and ")}.</p>
      ) : null}

      {outfit.explanation ? <p className="border-l-2 border-blossom-200 pl-3 text-[14px] leading-relaxed text-ink-700">{outfit.explanation}</p> : null}

      <div className="flex flex-col gap-2">
        <button type="button" onClick={() => setShowScore((v) => !v)} aria-expanded={showScore} className="self-start text-[13px] text-ink-900 underline underline-offset-[5px]">
          {showScore ? "Hide score breakdown" : "How the score was calculated"}
        </button>
        {showScore ? <FactorBars outfit={outfit} /> : null}
        <button type="button" onClick={() => setShowAttrs((v) => !v)} aria-expanded={showAttrs} className="self-start text-[13px] text-ink-900 underline underline-offset-[5px]">
          {showAttrs ? "Hide what the model saw" : "What the model saw in each piece"}
        </button>
        {showAttrs ? <AttributeList attributes={outfit.attributes} /> : null}
      </div>

      <div className="flex items-center justify-between gap-3">
        <Button onClick={() => onWear(outfit)} isLoading={busy?.wear}>Wear today</Button>
        <TextAction onClick={onTryAnother} disabled={!canTryAnother}>
          {canTryAnother ? "Try another" : "No more options"}
        </TextAction>
      </div>
    </motion.article>
  );
}
