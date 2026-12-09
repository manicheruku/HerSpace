export type WardrobeCategory = "top" | "bottom" | "dress" | "outerwear" | "shoes" | "accessory";
export type WardrobePattern = "solid" | "striped" | "checked" | "floral" | "printed" | "textured";
export type WardrobeStyle =
  | "casual" | "minimal" | "elegant" | "formal" | "sporty" | "traditional" | "boho" | "street" | "romantic";
export type WardrobeOccasion = "casual" | "office" | "party" | "traditional" | "date" | "travel";
export type WardrobeSeason = "spring" | "summer" | "autumn" | "winter";
export type ItemStatus = "available" | "laundry" | "unavailable";

export interface WardrobeItem {
  id: number;
  name: string;
  category: WardrobeCategory;
  primaryColor: string;
  primaryHex: string;
  secondaryColor: string | null;
  secondaryHex: string | null;
  pattern: WardrobePattern;
  styles: WardrobeStyle[];
  occasions: WardrobeOccasion[];
  seasons: WardrobeSeason[];
  notes: string | null;
  status: ItemStatus;
  wearCount: number;
  lastWornOn: string | null;
  hasCutout: boolean;
  createdAt: string;
  needsReview: boolean;
  reviewReason: string | null;
  source: "item_photo" | "outfit_photo_extract" | "manual_crop";
  aiUsed: boolean;
  aiModel: string | null;
  garmentType: string | null;
  palette: PaletteColor[];
}

export interface PaletteColor {
  hex: string;
  name: string;
  share: number;
}

/** Editable fields shared by the upload review and the item editor. */
export interface ItemDraft {
  name: string;
  category: WardrobeCategory | null;
  primaryColor: string;
  primaryHex: string;
  secondaryColor: string | null;
  secondaryHex: string | null;
  pattern: WardrobePattern;
  styles: WardrobeStyle[];
  occasions: WardrobeOccasion[];
  seasons: WardrobeSeason[];
  notes: string;
}

/** One model-proposed attribute with its real confidence (0-1). */
export interface AttrField {
  value: string | null;
  confidence: number;
  needsReview: boolean;
  alternatives: [string, number][];
}

/** A garment proposed for review: from a single photo, an outfit photo, or a manual crop. */
export interface Candidate {
  key: string;
  source: "item_photo" | "outfit_photo_extract" | "manual_crop";
  label: string;
  previewDataUrl: string;
  hasCutout: boolean;
  name: string;
  category: AttrField;
  garmentType: AttrField;
  pattern: AttrField;
  styles: [string, number][];
  occasions: [string, number][];
  seasons: [string, number][];
  palette: PaletteColor[];
  needsReview: boolean;
  warnings: string[];
  segConfidence: number | null;
  aiUsed: boolean;
  model: string | null;
  similarItems: { id: number; name: string; similarity: number }[];
}

export type UploadMode = "item" | "outfit";

export interface Analysis {
  token: string;
  mode: UploadMode;
  aiStatus: "ready" | "unavailable";
  originalDataUrl: string | null;
  candidates: Candidate[];
  notes: string[];
  personDetected: boolean;
  scene: Record<string, number>;
  timings: Record<string, number>;
  suggestedMode: UploadMode | null;
}

export interface AiStatus {
  available: boolean;
  loaded: boolean;
  loading: boolean;
  device: string;
  models: Record<string, string>;
  reason: string | null;
}

export interface ScoreFactor {
  name: "color" | "visual" | "style" | "pattern" | "occasion";
  label: string;
  available: boolean;
  value: number | null;
  weight: number;
  points: number | null;
  note: string;
}

export interface ScoreAdjustment {
  name: string;
  points: number;
  reason: string;
}

export interface AttributesUsed {
  item_id: number;
  name: string;
  category: string;
  garment_type: string | null;
  colors: { name: string; hex: string; share: number }[];
  pattern: string;
  style: { label: string; confidence: number; confirmed: boolean } | null;
  occasion: { label: string; confidence: number; confirmed: boolean } | null;
  ai_analysed: boolean;
}

export interface Outfit {
  id: number;
  items: WardrobeItem[];
  occasion: WardrobeOccasion | null;
  isFavorite: boolean;
  /** Compatibility out of 100, computed by the scoring engine. */
  score: number | null;
  grade: string | null;
  baseScore: number | null;
  factors: ScoreFactor[];
  adjustments: ScoreAdjustment[];
  attributes: AttributesUsed[];
  explanation: string | null;
  scoredOn: string | null;
  coreIds: number[];
  timesWorn: number;
  lastWornOn: string | null;
  createdAt: string;
}

export interface HistoryEntry {
  id: number;
  wornOn: string;
  note: string | null;
  outfit: Outfit;
}

export interface RankingStats {
  tops: number;
  bottoms: number;
  dresses: number;
  considered: number;
  shortlisted: number;
  visualUsed: boolean;
  visualCached: number;
  visualComputed: number;
  elapsedMs: number;
  weights: Record<string, number>;
}

export interface DailyRecommendation {
  date: string;
  outfit: Outfit | null;
  runnersUp: number;
  stats: RankingStats | null;
  alreadyWorn: boolean;
  weather: { tempC: number; condition: string; icon: string; city: string } | null;
  message: string | null;
  skippedCount: number;
}

export interface GenerateResult {
  outfits: Outfit[];
  message: string | null;
  stats: RankingStats | null;
}

export interface StylePreferences {
  favoriteStyles: WardrobeStyle[];
  favoriteColors: string[];
  avoidedColors: string[];
}

export interface WardrobeSummary {
  itemCount: number;
  outfitCount: number;
  favoriteCount: number;
  wornToday: boolean;
  byCategory: Partial<Record<WardrobeCategory, number>>;
  lastAdded: string | null;
}
