import type { JSX } from "react";
import { useMemo, useState } from "react";
import { motion, useReducedMotion } from "framer-motion";

import { Button, EmptyState, ErrorState, useToast } from "@/components/ui";
import { AuthedImage } from "@/modules/wardrobe/components/AuthedImage";
import { ItemSheet } from "@/modules/wardrobe/components/ItemSheet";
import { Pill, Swatch } from "@/modules/wardrobe/components/primitives";
import { WARDROBE_KEYS, useAiStatus, useItems } from "@/modules/wardrobe/hooks/useWardrobe";
import { useQueryClient } from "@tanstack/react-query";
import { itemImagePath, reanalyzeItems } from "@/modules/wardrobe/services/wardrobe.api";
import type { UploadMode, WardrobeCategory, WardrobeItem } from "@/modules/wardrobe/types/wardrobe.types";
import { CATEGORIES, CATEGORY_LABELS, capitalize } from "@/modules/wardrobe/utils/wardrobe.format";

export function ClosetSection({ onAdd }: { onAdd: (mode?: UploadMode) => void }): JSX.Element {
  const reduce = useReducedMotion();
  const { data: items, isLoading, isError, refetch } = useItems();
  const [category, setCategory] = useState<WardrobeCategory | "all">("all");
  const [selected, setSelected] = useState<WardrobeItem | null>(null);
  const ai = useAiStatus(false);
  const qc = useQueryClient();
  const { showToast } = useToast();
  const [analysing, setAnalysing] = useState(false);
  const legacy = (items ?? []).filter((i) => !i.aiUsed).length;

  async function analyseOlder(): Promise<void> {
    setAnalysing(true);
    try {
      const r = await reanalyzeItems();
      await qc.invalidateQueries({ queryKey: WARDROBE_KEYS.all });
      showToast(`Analysed ${r.analysed} piece${r.analysed === 1 ? "" : "s"} with FashionCLIP`, "success");
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Couldn't analyse your older pieces", "error");
    } finally {
      setAnalysing(false);
    }
  }

  const counts = useMemo(() => {
    const c: Partial<Record<WardrobeCategory, number>> = {};
    for (const item of items ?? []) c[item.category] = (c[item.category] ?? 0) + 1;
    return c;
  }, [items]);

  const visible = useMemo(
    () => (items ?? []).filter((i) => category === "all" || i.category === category),
    [items, category],
  );

  if (isLoading) {
    return (
      <div className="grid grid-cols-2 gap-x-4 gap-y-6" aria-busy="true">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="aspect-[4/5] animate-pulse rounded-[6px] bg-paper-deep/70" />
        ))}
      </div>
    );
  }
  if (isError) {
    return <ErrorState title="Couldn't open your closet" description="Please check your connection and try again." onRetry={() => void refetch()} />;
  }
  if (!items || items.length === 0) {
    return (
      <EmptyState
        icon={<span className="font-editorial italic">N°&nbsp;1</span>}
        title="Your closet is waiting"
        description="Photograph the pieces you already own. HerSpace reads their colours and starts pairing them for you."
        action={<Button onClick={() => onAdd()}>Add your first piece</Button>}
      />
    );
  }

  return (
    <div className="flex flex-col gap-5">
      <div className="flex items-baseline justify-between">
        <p className="font-editorial text-[15px] italic text-ink-500">
          {items.length} piece{items.length === 1 ? "" : "s"}
        </p>
        <Button size="sm" onClick={() => onAdd()}>
          Add pieces
        </Button>
      </div>

      {legacy > 0 && ai.data?.available ? (
        <div className="flex items-center justify-between gap-3 rounded-[6px] bg-paper px-3 py-2.5 ring-1 ring-hairline">
          <p className="text-[12px] text-ink-700">
            {legacy} piece{legacy === 1 ? " was" : "s were"} added before AI analysis, so outfits can't use their visual details yet.
          </p>
          <Button size="sm" variant="secondary" isLoading={analysing} onClick={() => void analyseOlder()}>
            Analyse
          </Button>
        </div>
      ) : null}

      <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden" role="group" aria-label="Filter by category">
        <Pill selected={category === "all"} onClick={() => setCategory("all")}>
          All
        </Pill>
        {CATEGORIES.filter((c) => counts[c]).map((c) => (
          <Pill key={c} selected={category === c} onClick={() => setCategory(c)}>
            {CATEGORY_LABELS[c]} · {counts[c]}
          </Pill>
        ))}
      </div>

      <div className="grid grid-cols-2 gap-x-4 gap-y-6">
        {visible.map((item, index) => (
          <motion.button
            key={item.id}
            type="button"
            onClick={() => setSelected(item)}
            aria-label={`${item.name}, ${item.primaryColor} ${item.category}. Open details`}
            initial={reduce ? false : { opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={reduce ? { duration: 0 } : { delay: Math.min(index, 10) * 0.035, duration: 0.35, ease: "easeOut" }}
            className="group text-left outline-none"
          >
            <div className="relative flex aspect-[4/5] items-center justify-center overflow-hidden rounded-[6px] bg-paper ring-1 ring-hairline transition-shadow group-focus-visible:ring-2 group-focus-visible:ring-blossom-300 group-hover:shadow-[var(--shadow-card)]">
              <AuthedImage path={itemImagePath(item.id, "thumb")} alt="" className="size-full p-3" />
              {item.needsReview ? (
                <span className="absolute right-2 top-2 rounded-full bg-warning px-2 py-0.5 text-[10px] uppercase tracking-[0.14em] text-white">
                  Check
                </span>
              ) : null}
              {item.status !== "available" ? (
                <span className="absolute left-2 top-2 rounded-full bg-ink-900/80 px-2 py-0.5 text-[10px] uppercase tracking-[0.14em] text-paper">
                  {item.status === "laundry" ? "In the wash" : "Set aside"}
                </span>
              ) : null}
            </div>
            <div className="mt-2 flex items-center gap-2 px-0.5">
              <Swatch hex={item.primaryHex} label={item.primaryColor} />
              <p className="truncate text-[14px] text-ink-900">{item.name}</p>
            </div>
            <p className="px-0.5 text-[11px] uppercase tracking-[0.16em] text-ink-500">
              {capitalize(item.category === "outerwear" ? "layer" : item.category)}
              {item.wearCount > 0 ? ` · worn ${item.wearCount}×` : ""}
            </p>
          </motion.button>
        ))}
      </div>

      {visible.length === 0 ? <p className="py-6 text-center text-[14px] text-ink-500">Nothing in this category yet.</p> : null}

      <ItemSheet item={selected} onClose={() => setSelected(null)} onReadd={() => { setSelected(null); onAdd("outfit"); }} />
    </div>
  );
}
