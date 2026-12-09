import type { JSX } from "react";
import { motion, useReducedMotion } from "framer-motion";

import { AuthedImage } from "@/modules/wardrobe/components/AuthedImage";
import { HeartButton } from "@/modules/wardrobe/components/primitives";
import { outfitPreviewPath } from "@/modules/wardrobe/services/wardrobe.api";
import type { Outfit } from "@/modules/wardrobe/types/wardrobe.types";
import { OCCASION_LABELS, outfitTitle } from "@/modules/wardrobe/utils/wardrobe.format";

export interface OutfitCardProps {
  outfit: Outfit;
  index?: number;
  onOpen: (outfit: Outfit) => void;
  onToggleFavorite: (outfit: Outfit) => void;
  favoriteBusy?: boolean;
}

/** An outfit board with a one-line caption: the unit of the Ideas and Saved grids. */
export function OutfitCard({ outfit, index = 0, onOpen, onToggleFavorite, favoriteBusy }: OutfitCardProps): JSX.Element {
  const reduce = useReducedMotion();
  const title = outfitTitle(outfit.items);
  return (
    <motion.article
      initial={reduce ? false : { opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={reduce ? { duration: 0 } : { delay: Math.min(index, 8) * 0.05, duration: 0.4, ease: "easeOut" }}
      className="relative"
    >
      <button
        type="button"
        onClick={() => onOpen(outfit)}
        aria-label={`Open look: ${title}`}
        className="block w-full overflow-hidden rounded-[6px] bg-paper text-left outline-none ring-1 ring-hairline focus-visible:ring-2 focus-visible:ring-blossom-300"
      >
        <AuthedImage path={outfitPreviewPath(outfit.id, 480)} alt={`Outfit board: ${title}`} className="aspect-[4/5] w-full" fit="cover" />
      </button>
      <div className="absolute right-1.5 top-1.5">
        <HeartButton active={outfit.isFavorite} busy={favoriteBusy} onToggle={() => onToggleFavorite(outfit)} />
      </div>
      <div className="mt-2 px-0.5">
        <p className="line-clamp-2 font-editorial text-[15px] italic leading-snug text-ink-900">{title}</p>
        <p className="mt-0.5 text-[11px] uppercase tracking-[0.16em] text-ink-500">
          {outfit.score !== null ? `${Math.round(outfit.score)}/100 · ` : ""}{outfit.occasion ? OCCASION_LABELS[outfit.occasion] : outfit.timesWorn > 0 ? `Worn ${outfit.timesWorn}×` : "Not worn yet"}
        </p>
      </div>
    </motion.article>
  );
}
