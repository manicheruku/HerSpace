import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  deleteItem,
  fetchAiStatus,
  fetchDaily,
  fetchHistory,
  fetchItems,
  fetchOutfits,
  fetchPreferences,
  fetchSummary,
  generateOutfits,
  markWorn,
  regenerateDaily,
  savePreferences,
  saveOutfit,
  setFavorite,
  unmarkWorn,
  updateItem,
} from "@/modules/wardrobe/services/wardrobe.api";
import type { StylePreferences, WardrobeOccasion } from "@/modules/wardrobe/types/wardrobe.types";

export const WARDROBE_KEYS = {
  all: ["wardrobe"] as const,
  items: ["wardrobe", "items"] as const,
  outfits: (favorites: boolean) => ["wardrobe", "outfits", favorites] as const,
  daily: ["wardrobe", "daily"] as const,
  history: (from: string, to: string) => ["wardrobe", "history", from, to] as const,
  prefs: ["wardrobe", "prefs"] as const,
  summary: ["wardrobe", "summary"] as const,
};

/** Local vision-model status. Passing ``warm`` asks the server to start loading it now. */
export function useAiStatus(warm = false) {
  return useQuery({
    queryKey: ["wardrobe", "ai", warm],
    queryFn: () => fetchAiStatus(warm),
    refetchInterval: (q) => (q.state.data?.loading ? 2000 : false),
    staleTime: 15_000,
  });
}

export function useItems() {
  return useQuery({ queryKey: WARDROBE_KEYS.items, queryFn: fetchItems });
}

export function useOutfits(favorites: boolean) {
  return useQuery({ queryKey: WARDROBE_KEYS.outfits(favorites), queryFn: () => fetchOutfits(favorites) });
}

export function useDaily() {
  return useQuery({ queryKey: WARDROBE_KEYS.daily, queryFn: fetchDaily, staleTime: 60_000 });
}

export function useHistory(from: string, to: string) {
  return useQuery({ queryKey: WARDROBE_KEYS.history(from, to), queryFn: () => fetchHistory(from, to) });
}

export function usePreferences() {
  return useQuery({ queryKey: WARDROBE_KEYS.prefs, queryFn: fetchPreferences });
}

export function useWardrobeSummary() {
  return useQuery({ queryKey: WARDROBE_KEYS.summary, queryFn: fetchSummary, staleTime: 30_000 });
}

/** Everything that depends on the closet or diary state is refreshed together. */
function useRefreshAll() {
  const qc = useQueryClient();
  return () => qc.invalidateQueries({ queryKey: WARDROBE_KEYS.all });
}

export function useItemMutations() {
  const qc = useQueryClient();
  const refresh = useRefreshAll();
  const update = useMutation({
    mutationFn: ({ id, patch }: { id: number; patch: Parameters<typeof updateItem>[1] }) => updateItem(id, patch),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: (id: number) => deleteItem(id),
    onSuccess: () => {
      // Boards that contained the piece are stale now.
      qc.removeQueries({ queryKey: ["wardrobe-img"] });
      return refresh();
    },
  });
  return { update, remove };
}

export function useOutfitMutations() {
  const refresh = useRefreshAll();
  const favorite = useMutation({
    mutationFn: ({ id, value }: { id: number; value: boolean }) => setFavorite(id, value),
    onSuccess: refresh,
  });
  const wear = useMutation({
    mutationFn: ({ id, day, note }: { id: number; day: string; note?: string }) => markWorn(id, day, note),
    onSuccess: refresh,
  });
  const unwear = useMutation({ mutationFn: (day: string) => unmarkWorn(day), onSuccess: refresh });
  const save = useMutation({ mutationFn: (ids: number[]) => saveOutfit(ids), onSuccess: refresh });
  const regenerateToday = useMutation({ mutationFn: regenerateDaily, onSuccess: refresh });
  return { favorite, wear, unwear, save, regenerateToday };
}

export function useGenerate() {
  return useMutation({
    mutationFn: (input: { occasion: WardrobeOccasion | null; excludeItemIds: number[]; seed: number }) =>
      generateOutfits(input),
  });
}

export function usePreferenceMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (p: StylePreferences) => savePreferences(p),
    onSuccess: (p) => qc.setQueryData(WARDROBE_KEYS.prefs, p),
  });
}
