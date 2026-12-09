import type {
  WardrobeCategory,
  WardrobeItem,
  WardrobeOccasion,
  WardrobeSeason,
  WardrobeStyle,
} from "@/modules/wardrobe/types/wardrobe.types";

/** The user's *local* calendar date as YYYY-MM-DD (not UTC). */
export function localISODate(d: Date = new Date()): string {
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${m}-${day}`;
}

export function parseISODate(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}

export function longDate(iso: string): string {
  return parseISODate(iso).toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" });
}

export const CATEGORY_LABELS: Record<WardrobeCategory, string> = {
  top: "Tops",
  bottom: "Bottoms",
  dress: "Dresses",
  outerwear: "Outerwear",
  shoes: "Shoes",
  accessory: "Accessories",
};

export const CATEGORY_SINGULAR: Record<WardrobeCategory, string> = {
  top: "Top",
  bottom: "Bottom",
  dress: "Dress",
  outerwear: "Layer",
  shoes: "Shoes",
  accessory: "Accessory",
};

export const CATEGORIES = Object.keys(CATEGORY_LABELS) as WardrobeCategory[];

export const STYLES: WardrobeStyle[] = [
  "casual", "minimal", "elegant", "formal", "sporty", "traditional", "boho", "street", "romantic",
];
export const OCCASIONS: WardrobeOccasion[] = ["casual", "office", "party", "traditional", "date", "travel"];
export const OCCASION_LABELS: Record<WardrobeOccasion, string> = {
  casual: "Casual",
  office: "Office",
  party: "Party",
  traditional: "Traditional",
  date: "Date night",
  travel: "Travel",
};
export const SEASONS: WardrobeSeason[] = ["spring", "summer", "autumn", "winter"];
export const PATTERNS = ["solid", "striped", "checked", "floral", "printed", "textured"] as const;

export const capitalize = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** "Cream shirt, black trousers and white sneakers" */
export function outfitTitle(items: WardrobeItem[]): string {
  const names = items
    .filter((i) => i.category !== "accessory")
    .map((i) => i.name);
  if (names.length <= 1) return names[0] ?? "";
  return `${names.slice(0, -1).join(", ")} & ${names[names.length - 1]}`;
}
