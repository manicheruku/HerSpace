import { useNavigate } from "react-router-dom";

import { AuthedImage } from "@/modules/wardrobe/components/AuthedImage";
import { useDaily } from "@/modules/wardrobe/hooks/useWardrobe";
import { outfitPreviewPath } from "@/modules/wardrobe/services/wardrobe.api";
import { outfitTitle } from "@/modules/wardrobe/utils/wardrobe.format";

/** Compact "today's look" teaser on the Today page; opens My Wardrobe. */
export function TodaysLookCard() {
  const navigate = useNavigate();
  const { data, isLoading, isError } = useDaily();

  if (isError) return null; // The wardrobe is optional here; never block the Today page.

  const outfit = data?.outfit ?? null;
  const open = () => navigate("/wardrobe");

  return (
    <button
      type="button"
      onClick={open}
      aria-label="Open My Wardrobe"
      className="flex w-full items-center gap-4 rounded-[var(--radius-card)] bg-paper p-3 text-left shadow-[var(--shadow-card)] ring-1 ring-hairline outline-none transition focus-visible:ring-2 focus-visible:ring-blossom-300"
    >
      <div className="h-28 w-[5.6rem] shrink-0 overflow-hidden rounded-[6px] bg-paper-deep/60">
        {outfit ? (
          <AuthedImage path={outfitPreviewPath(outfit.id, 240)} alt="" className="size-full" fit="cover" />
        ) : isLoading ? (
          <div className="size-full animate-pulse bg-paper-deep/70" />
        ) : (
          <div className="flex size-full items-center justify-center font-editorial text-2xl italic text-ink-300">?</div>
        )}
      </div>
      <div className="min-w-0 flex-1">
        <p className="text-[11px] font-medium uppercase tracking-[0.22em] text-ink-500">
          {data?.alreadyWorn ? "You wore" : "Your look for today"}
        </p>
        {outfit ? (
          <p className="mt-1 line-clamp-3 font-editorial text-[17px] italic leading-snug text-ink-900">{outfitTitle(outfit.items)}</p>
        ) : (
          <p className="mt-1 font-editorial text-[16px] italic leading-snug text-ink-700">
            {isLoading ? "Choosing something lovely…" : (data?.message ?? "Add pieces to your closet to get daily looks.")}
          </p>
        )}
        <p className="mt-2 text-[13px] text-ink-900 underline decoration-1 underline-offset-[5px]">
          {outfit ? "See the look" : "Open My Wardrobe"}
        </p>
      </div>
    </button>
  );
}
