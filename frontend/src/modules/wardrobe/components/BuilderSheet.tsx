import type { JSX } from "react";
import { useEffect, useMemo, useState } from "react";

import { BottomSheet, Button, useToast } from "@/components/ui";
import { AuthedImage } from "@/modules/wardrobe/components/AuthedImage";
import { Kicker } from "@/modules/wardrobe/components/primitives";
import { useItems, useOutfitMutations } from "@/modules/wardrobe/hooks/useWardrobe";
import { itemImagePath, selectionPreviewPath } from "@/modules/wardrobe/services/wardrobe.api";
import type { WardrobeCategory } from "@/modules/wardrobe/types/wardrobe.types";
import { CATEGORY_LABELS, localISODate } from "@/modules/wardrobe/utils/wardrobe.format";

const ROWS: WardrobeCategory[] = ["dress", "top", "bottom", "outerwear", "shoes", "accessory"];

/** Pick pieces yourself and see them laid out together before saving the look. */
export function BuilderSheet({ open, onClose }: { open: boolean; onClose: () => void }): JSX.Element {
  const { showToast } = useToast();
  const { data: items } = useItems();
  const { save, wear } = useOutfitMutations();
  const [picked, setPicked] = useState<Partial<Record<WardrobeCategory, number>>>({});

  useEffect(() => {
    if (!open) setPicked({});
  }, [open]);

  const byCategory = useMemo(() => {
    const map: Partial<Record<WardrobeCategory, NonNullable<typeof items>>> = {};
    for (const item of items ?? []) (map[item.category] ??= []).push(item);
    return map;
  }, [items]);

  const ids = Object.values(picked).filter((v): v is number => typeof v === "number");
  const complete = picked.dress !== undefined || (picked.top !== undefined && picked.bottom !== undefined);

  function choose(category: WardrobeCategory, id: number): void {
    setPicked((p) => {
      const next = { ...p };
      if (next[category] === id) {
        delete next[category];
        return next;
      }
      next[category] = id;
      // A dress replaces separates, and the other way round.
      if (category === "dress") {
        delete next.top;
        delete next.bottom;
      } else if (category === "top" || category === "bottom") {
        delete next.dress;
      }
      return next;
    });
  }

  function saveLook(thenWear: boolean): void {
    save.mutate(ids, {
      onSuccess: (outfit) => {
        if (!thenWear) {
          showToast("Look saved", "success");
          onClose();
          return;
        }
        wear.mutate(
          { id: outfit.id, day: localISODate() },
          {
            onSuccess: () => {
              showToast("Logged in today's diary", "success");
              onClose();
            },
            onError: () => showToast("Saved, but couldn't log it", "error"),
          },
        );
      },
      onError: (e) => showToast(e instanceof Error ? e.message : "Couldn't save this look", "error"),
    });
  }

  return (
    <BottomSheet open={open} onClose={onClose} title="Style your own">
      <div className="max-h-[78vh] overflow-y-auto pb-2 pr-2">
        <div className="overflow-hidden rounded-[6px] bg-paper ring-1 ring-hairline">
          {complete ? (
            <AuthedImage path={selectionPreviewPath(ids, 640)} alt="Your outfit board" className="aspect-[4/5] w-full" fit="cover" />
          ) : (
            <div className="flex aspect-[4/5] items-center justify-center px-8 text-center">
              <p className="font-editorial text-lg italic text-ink-500">
                Choose a dress, or a top and a bottom, and your board appears here.
              </p>
            </div>
          )}
        </div>

        <div className="mt-5 flex flex-col gap-5">
          {ROWS.filter((c) => byCategory[c]?.length).map((category) => (
            <div key={category}>
              <Kicker className="mb-2">{CATEGORY_LABELS[category]}</Kicker>
              <div className="-mx-1 flex gap-3 overflow-x-auto px-1 pb-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
                {byCategory[category]!.filter((i) => i.status === "available").map((item) => {
                  const on = picked[category] === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      aria-pressed={on}
                      aria-label={item.name}
                      onClick={() => choose(category, item.id)}
                      className={`aspect-[4/5] w-20 shrink-0 overflow-hidden rounded-[6px] bg-paper outline-none ring-1 transition focus-visible:ring-2 focus-visible:ring-blossom-300 ${on ? "ring-2 ring-ink-900" : "opacity-90 ring-hairline"}`}
                    >
                      <AuthedImage path={itemImagePath(item.id, "thumb")} alt="" className="size-full p-1.5" />
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
          {!items?.length ? <p className="text-[14px] text-ink-500">Add some pieces to your closet first.</p> : null}
        </div>

        <div className="sticky bottom-0 mt-5 flex items-center justify-between gap-3 bg-card pb-1 pt-3">
          <Button variant="secondary" disabled={!complete} isLoading={save.isPending && !wear.isPending} onClick={() => saveLook(false)}>
            Save look
          </Button>
          <Button disabled={!complete} isLoading={wear.isPending} onClick={() => saveLook(true)}>
            Wear today
          </Button>
        </div>
      </div>
    </BottomSheet>
  );
}
