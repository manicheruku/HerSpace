import type { JSX } from "react";
import { useState } from "react";

import { EmptyState, ErrorState, useToast } from "@/components/ui";
import { OutfitCard } from "@/modules/wardrobe/components/OutfitCard";
import { OutfitSheet } from "@/modules/wardrobe/components/OutfitSheet";
import { useOutfitMutations, useOutfits } from "@/modules/wardrobe/hooks/useWardrobe";
import type { Outfit } from "@/modules/wardrobe/types/wardrobe.types";

export function SavedSection(): JSX.Element {
  const { showToast } = useToast();
  const { data, isLoading, isError, refetch } = useOutfits(true);
  const { favorite } = useOutfitMutations();
  const [opened, setOpened] = useState<Outfit | null>(null);

  if (isLoading) {
    return (
      <div className="grid grid-cols-2 gap-4" aria-busy="true">
        {[0, 1].map((i) => (
          <div key={i} className="aspect-[4/5] animate-pulse rounded-[6px] bg-paper-deep/70" />
        ))}
      </div>
    );
  }
  if (isError) return <ErrorState title="Couldn't load your favourites" onRetry={() => void refetch()} />;
  if (!data || data.length === 0) {
    return (
      <EmptyState
        icon={<span className="font-editorial italic">♡</span>}
        title="No favourites yet"
        description="Tap the heart on any look you love and it will live here."
      />
    );
  }

  return (
    <>
      <div className="grid grid-cols-2 gap-x-4 gap-y-7">
        {data.map((outfit, i) => (
          <OutfitCard
            key={outfit.id}
            outfit={outfit}
            index={i}
            onOpen={setOpened}
            favoriteBusy={favorite.isPending}
            onToggleFavorite={(o) =>
              favorite.mutate(
                { id: o.id, value: !o.isFavorite },
                { onError: () => showToast("Couldn't update favourites", "error") },
              )
            }
          />
        ))}
      </div>
      <OutfitSheet outfit={opened} onClose={() => setOpened(null)} onChange={setOpened} />
    </>
  );
}
