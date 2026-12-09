import type { JSX } from "react";
import { useEffect, useState } from "react";

import { BottomSheet, Button, useToast } from "@/components/ui";
import { AuthedImage } from "@/modules/wardrobe/components/AuthedImage";
import { ItemForm } from "@/modules/wardrobe/components/ItemForm";
import { Field, Kicker, Pill, TextAction } from "@/modules/wardrobe/components/primitives";
import { useItemMutations } from "@/modules/wardrobe/hooks/useWardrobe";
import { itemImagePath } from "@/modules/wardrobe/services/wardrobe.api";
import type { ItemDraft, ItemStatus, WardrobeItem } from "@/modules/wardrobe/types/wardrobe.types";
import { longDate } from "@/modules/wardrobe/utils/wardrobe.format";

const STATUS_LABELS: Record<ItemStatus, string> = {
  available: "Ready to wear",
  laundry: "In the wash",
  unavailable: "Set aside",
};

function toDraft(item: WardrobeItem): ItemDraft {
  return {
    name: item.name,
    category: item.category,
    primaryColor: item.primaryColor,
    primaryHex: item.primaryHex,
    secondaryColor: item.secondaryColor,
    secondaryHex: item.secondaryHex,
    pattern: item.pattern,
    styles: item.styles,
    occasions: item.occasions,
    seasons: item.seasons,
    notes: item.notes ?? "",
  };
}

export interface ItemSheetProps {
  item: WardrobeItem | null;
  onClose: () => void;
  /** Open the upload flow in outfit-photo mode (for items that are really person photos). */
  onReadd?: () => void;
}

export function ItemSheet({ item, onClose, onReadd }: ItemSheetProps): JSX.Element {
  const { showToast } = useToast();
  const { update, remove } = useItemMutations();
  const [draft, setDraft] = useState<ItemDraft | null>(null);
  const [status, setStatus] = useState<ItemStatus>("available");
  const [confirmDelete, setConfirmDelete] = useState(false);

  useEffect(() => {
    setDraft(item ? toDraft(item) : null);
    setStatus(item?.status ?? "available");
    setConfirmDelete(false);
  }, [item]);

  function save(): void {
    if (!item || !draft || !draft.name.trim() || !draft.category) return;
    update.mutate(
      { id: item.id, patch: { ...draft, status } },
      {
        onSuccess: () => {
          showToast("Saved", "success");
          onClose();
        },
        onError: () => showToast("Couldn't save changes", "error"),
      },
    );
  }

  function destroy(): void {
    if (!item) return;
    remove.mutate(item.id, {
      onSuccess: () => {
        showToast("Removed from your closet", "success");
        onClose();
      },
      onError: () => showToast("Couldn't remove this piece", "error"),
    });
  }

  return (
    <BottomSheet open={item !== null} onClose={onClose}>
      {item && draft ? (
        <div className="max-h-[82vh] overflow-y-auto pb-2 pr-2">
          <div className="flex justify-center rounded-[6px] bg-paper py-4 ring-1 ring-hairline">
            <AuthedImage path={itemImagePath(item.id, "full")} alt={item.name} className="h-64 w-full" />
          </div>
          <p className="mt-3 text-center text-[12px] text-ink-500">
            {item.wearCount > 0
              ? `Worn ${item.wearCount} time${item.wearCount === 1 ? "" : "s"}${item.lastWornOn ? `, last on ${longDate(item.lastWornOn)}` : ""}`
              : "Not worn yet"}
          </p>

          {item.needsReview ? (
            <div className="mt-4 flex flex-col gap-2 rounded-[6px] bg-warning/10 p-3 text-[13px] text-ink-700" role="alert">
              <p>{item.reviewReason ?? "Please check these details."}</p>
              {onReadd && item.reviewReason?.includes("outfit-photo") ? (
                <TextAction onClick={onReadd}>Add an outfit photo instead</TextAction>
              ) : null}
            </div>
          ) : null}
          {item.aiUsed ? (
            <p className="mt-3 text-center text-[11px] text-ink-300">
              Analysed by {item.aiModel}{item.garmentType ? ` · reads as ${item.garmentType}` : ""}
            </p>
          ) : (
            <p className="mt-3 text-center text-[11px] text-warning">Not analysed by the AI model yet.</p>
          )}

          <div className="mt-5 flex flex-col gap-5">
            <Field label="Availability">
              <div className="flex flex-wrap gap-2" role="group" aria-label="Availability">
                {(Object.keys(STATUS_LABELS) as ItemStatus[]).map((s) => (
                  <Pill key={s} selected={status === s} onClick={() => setStatus(s)}>
                    {STATUS_LABELS[s]}
                  </Pill>
                ))}
              </div>
              {status !== "available" ? (
                <p className="text-[12px] text-ink-500">It won't be suggested in outfits until it's ready to wear again.</p>
              ) : null}
            </Field>
            <ItemForm draft={draft} onChange={setDraft} />
          </div>

          <div className="sticky bottom-0 mt-6 flex items-center justify-between gap-3 bg-card pb-1 pt-3">
            {confirmDelete ? (
              <div className="flex items-center gap-3">
                <Kicker>Remove for good?</Kicker>
                <TextAction tone="danger" onClick={destroy} disabled={remove.isPending}>
                  Yes, remove
                </TextAction>
                <TextAction onClick={() => setConfirmDelete(false)}>Keep</TextAction>
              </div>
            ) : (
              <TextAction tone="danger" onClick={() => setConfirmDelete(true)}>
                Remove piece
              </TextAction>
            )}
            <Button onClick={save} isLoading={update.isPending} disabled={!draft.name.trim() || !draft.category}>
              Save changes
            </Button>
          </div>
        </div>
      ) : null}
    </BottomSheet>
  );
}
