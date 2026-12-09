import { ApiError, api } from "@/shared/api/client";
import { normalizeServerDate } from "@/shared/utils/datetime";
import type {
  AiStatus,
  Analysis,
  Candidate,
  DailyRecommendation,
  GenerateResult,
  RankingStats,
  UploadMode,
  HistoryEntry,
  ItemDraft,
  Outfit,
  StylePreferences,
  WardrobeCategory,
  WardrobeItem,
  WardrobeOccasion,
  WardrobeSummary,
} from "@/modules/wardrobe/types/wardrobe.types";
import { localISODate } from "@/modules/wardrobe/utils/wardrobe.format";

/* eslint-disable @typescript-eslint/no-explicit-any -- DTOs are mapped immediately below */

function mapItem(d: any): WardrobeItem {
  return {
    id: d.id,
    name: d.name,
    category: d.category,
    primaryColor: d.primary_color,
    primaryHex: d.primary_hex,
    secondaryColor: d.secondary_color,
    secondaryHex: d.secondary_hex,
    pattern: d.pattern,
    styles: d.styles,
    occasions: d.occasions,
    seasons: d.seasons,
    notes: d.notes,
    status: d.status,
    wearCount: d.wear_count,
    lastWornOn: d.last_worn_on,
    hasCutout: d.has_cutout,
    createdAt: normalizeServerDate(d.created_at),
    needsReview: d.needs_review,
    reviewReason: d.review_reason,
    source: d.source,
    aiUsed: d.ai_used,
    aiModel: d.ai_model,
    garmentType: d.garment_type,
    palette: d.palette ?? [],
  };
}

function mapStats(d: any): RankingStats | null {
  if (!d) return null;
  return {
    tops: d.tops, bottoms: d.bottoms, dresses: d.dresses, considered: d.considered,
    shortlisted: d.shortlisted, visualUsed: d.visual_used, visualCached: d.visual_cached,
    visualComputed: d.visual_computed, elapsedMs: d.elapsed_ms, weights: d.weights,
  };
}

function mapOutfit(d: any): Outfit {
  return {
    id: d.id,
    items: d.items.map(mapItem),
    occasion: d.occasion,
    isFavorite: d.is_favorite,
    score: d.score,
    grade: d.grade,
    baseScore: d.base_score,
    factors: d.factors ?? [],
    adjustments: d.adjustments ?? [],
    attributes: d.attributes ?? [],
    explanation: d.explanation,
    scoredOn: d.scored_on,
    coreIds: d.core_ids ?? [],
    timesWorn: d.times_worn,
    lastWornOn: d.last_worn_on,
    createdAt: normalizeServerDate(d.created_at),
  };
}

function mapEntry(d: any): HistoryEntry {
  return { id: d.id, wornOn: d.worn_on, note: d.note, outfit: mapOutfit(d.outfit) };
}

const on = () => `on=${localISODate()}`;

// ---- closet ---------------------------------------------------------------

export async function fetchItems(): Promise<WardrobeItem[]> {
  return (await api.get<any[]>("/wardrobe/items")).map(mapItem);
}

function mapAttr(d: any) {
  return { value: d.value, confidence: d.confidence, needsReview: d.needs_review, alternatives: d.alternatives ?? [] };
}

function mapCandidate(d: any): Candidate {
  return {
    key: d.key, source: d.source, label: d.label, previewDataUrl: d.preview_data_url, hasCutout: d.has_cutout,
    name: d.name, category: mapAttr(d.category), garmentType: mapAttr(d.garment_type), pattern: mapAttr(d.pattern),
    styles: d.styles, occasions: d.occasions, seasons: d.seasons, palette: d.palette,
    needsReview: d.needs_review, warnings: d.warnings, segConfidence: d.seg_confidence,
    aiUsed: d.ai_used, model: d.model, similarItems: d.similar_items ?? [],
  };
}

function mapAnalysis(d: any): Analysis {
  return {
    token: d.token, mode: d.mode, aiStatus: d.ai_status, originalDataUrl: d.original_data_url,
    candidates: d.candidates.map(mapCandidate), notes: d.notes, personDetected: d.person_detected,
    scene: d.scene, timings: d.timings, suggestedMode: d.suggested_mode,
  };
}

export async function analyzePhoto(file: File, mode: UploadMode): Promise<Analysis> {
  const form = new FormData();
  form.append("file", file);
  form.append("mode", mode);
  return mapAnalysis(await api.post<any>("/wardrobe/items/analyze", form));
}

/** Analyse a rectangle (fractions of the photo) the user drew around a garment. */
export async function cropCandidate(token: string, box: [number, number, number, number]): Promise<Analysis> {
  return mapAnalysis(await api.post<any>(`/wardrobe/items/analyze/${token}/crop`, { box }));
}

export async function fetchAiStatus(warm = false): Promise<AiStatus> {
  return await api.get<AiStatus>(`/wardrobe/ai/status?warm=${warm}`);
}

export async function reanalyzeItems(): Promise<{ analysed: number; already_analysed: number }> {
  return await api.post("/wardrobe/items/reanalyze");
}

/**
 * Save a reviewed garment. The server reuses the analysis it already ran (no second model
 * call). If that session has expired (HTTP 410) the original file is sent instead.
 */
export async function createItem(
  draft: ItemDraft,
  ref: { token: string; key: string },
  fallbackFile?: File,
): Promise<WardrobeItem> {
  const build = (withFile: boolean) => {
    const form = new FormData();
    if (withFile && fallbackFile) form.append("file", fallbackFile);
    else {
      form.append("token", ref.token);
      form.append("candidate_key", ref.key);
    }
    form.append("name", draft.name.trim());
    form.append("category", draft.category ?? "");
    form.append("primary_color", draft.primaryColor);
    form.append("primary_hex", draft.primaryHex);
    if (draft.secondaryHex && draft.secondaryColor) {
      form.append("secondary_color", draft.secondaryColor);
      form.append("secondary_hex", draft.secondaryHex);
    }
    form.append("pattern", draft.pattern);
    form.append("styles", draft.styles.join(","));
    form.append("occasions", draft.occasions.join(","));
    form.append("seasons", draft.seasons.join(","));
    if (draft.notes.trim()) form.append("notes", draft.notes.trim());
    return form;
  };
  try {
    return mapItem(await api.post<any>("/wardrobe/items", build(false)));
  } catch (err) {
    if (err instanceof ApiError && err.status === 410 && fallbackFile) {
      return mapItem(await api.post<any>("/wardrobe/items", build(true)));
    }
    throw err;
  }
}

export async function updateItem(id: number, patch: Partial<ItemDraft> & { status?: string }): Promise<WardrobeItem> {
  const body: Record<string, unknown> = {};
  if (patch.name !== undefined) body.name = patch.name.trim();
  if (patch.category) body.category = patch.category;
  if (patch.primaryColor !== undefined) body.primary_color = patch.primaryColor;
  if (patch.primaryHex !== undefined) body.primary_hex = patch.primaryHex;
  if (patch.secondaryColor !== undefined) body.secondary_color = patch.secondaryColor ?? "";
  if (patch.secondaryHex !== undefined) body.secondary_hex = patch.secondaryHex;
  if (patch.pattern !== undefined) body.pattern = patch.pattern;
  if (patch.styles !== undefined) body.styles = patch.styles;
  if (patch.occasions !== undefined) body.occasions = patch.occasions;
  if (patch.seasons !== undefined) body.seasons = patch.seasons;
  if (patch.notes !== undefined) body.notes = patch.notes;
  if (patch.status !== undefined) body.status = patch.status;
  return mapItem(await api.put<any>(`/wardrobe/items/${id}`, body));
}

export async function deleteItem(id: number): Promise<void> {
  await api.delete<void>(`/wardrobe/items/${id}`);
}

export async function colorName(hex: string): Promise<string> {
  return (await api.get<{ name: string }>(`/wardrobe/color-name?hex=${encodeURIComponent(hex)}`)).name;
}

// ---- images (authenticated, so fetched as blobs) --------------------------

export const itemImagePath = (id: number, size: "thumb" | "full") =>
  `/wardrobe/items/${id}/image?size=${size}`;
export const outfitPreviewPath = (id: number, w = 800) => `/wardrobe/outfits/${id}/preview?w=${w}`;
export const selectionPreviewPath = (ids: number[], w = 800) =>
  `/wardrobe/preview?item_ids=${[...ids].sort((a, b) => a - b).join(",")}&w=${w}`;

export const fetchImageBlob = (path: string) => api.get<Blob>(path, { responseType: "blob" });

// ---- outfits --------------------------------------------------------------

export async function generateOutfits(input: {
  occasion: WardrobeOccasion | null;
  excludeItemIds: number[];
  seed: number;
  limit?: number;
}): Promise<GenerateResult> {
  const d = await api.post<any>(`/wardrobe/outfits/generate?${on()}`, {
    occasion: input.occasion,
    exclude_item_ids: input.excludeItemIds,
    seed: input.seed,
    limit: input.limit ?? 12,
  });
  return { outfits: d.outfits.map(mapOutfit), message: d.message, stats: mapStats(d.stats) };
}

export async function fetchOutfits(favorites: boolean): Promise<Outfit[]> {
  return (await api.get<any[]>(`/wardrobe/outfits?favorites=${favorites}&${on()}`)).map(mapOutfit);
}

export async function saveOutfit(itemIds: number[]): Promise<Outfit> {
  return mapOutfit(await api.post<any>("/wardrobe/outfits", { item_ids: itemIds }));
}

export async function setFavorite(id: number, favorite: boolean): Promise<Outfit> {
  return mapOutfit(await api.post<any>(`/wardrobe/outfits/${id}/favorite`, { favorite }));
}

export async function markWorn(id: number, wornOn: string, note?: string): Promise<HistoryEntry> {
  return mapEntry(await api.post<any>(`/wardrobe/outfits/${id}/mark-worn`, { worn_on: wornOn, note: note || null }));
}

export async function unmarkWorn(day: string): Promise<void> {
  await api.delete<void>(`/wardrobe/history/${day}`);
}

export async function fetchHistory(from: string, to: string): Promise<HistoryEntry[]> {
  return (await api.get<any[]>(`/wardrobe/history?from=${from}&to=${to}`)).map(mapEntry);
}

// ---- daily ----------------------------------------------------------------

function mapDaily(d: any): DailyRecommendation {
  return {
    date: d.date,
    outfit: d.outfit ? mapOutfit(d.outfit) : null,
    runnersUp: d.runners_up ?? 0,
    stats: mapStats(d.stats),
    alreadyWorn: d.already_worn,
    weather: d.weather
      ? { tempC: d.weather.temp_c, condition: d.weather.condition, icon: d.weather.icon, city: d.weather.city }
      : null,
    message: d.message,
    skippedCount: d.skipped_count,
  };
}

export async function fetchDaily(): Promise<DailyRecommendation> {
  return mapDaily(await api.get<any>(`/wardrobe/daily-recommendation?${on()}`));
}

export async function regenerateDaily(): Promise<DailyRecommendation> {
  return mapDaily(await api.post<any>(`/wardrobe/daily-recommendation/regenerate?${on()}`));
}

// ---- preferences & summary -------------------------------------------------

export async function fetchPreferences(): Promise<StylePreferences> {
  const d = await api.get<any>("/wardrobe/preferences");
  return { favoriteStyles: d.favorite_styles, favoriteColors: d.favorite_colors, avoidedColors: d.avoided_colors };
}

export async function savePreferences(p: StylePreferences): Promise<StylePreferences> {
  await api.put("/wardrobe/preferences", {
    favorite_styles: p.favoriteStyles,
    favorite_colors: p.favoriteColors,
    avoided_colors: p.avoidedColors,
  });
  return p;
}

export async function fetchSummary(): Promise<WardrobeSummary> {
  const d = await api.get<any>(`/wardrobe/summary?${on()}`);
  return {
    itemCount: d.item_count,
    outfitCount: d.outfit_count,
    favoriteCount: d.favorite_count,
    wornToday: d.worn_today,
    byCategory: d.by_category as Partial<Record<WardrobeCategory, number>>,
    lastAdded: d.last_added ? normalizeServerDate(d.last_added) : null,
  };
}
