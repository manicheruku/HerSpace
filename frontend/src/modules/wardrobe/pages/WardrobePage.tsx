import type { JSX } from "react";
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { UploadSheet } from "@/modules/wardrobe/components/UploadSheet";
import type { UploadMode } from "@/modules/wardrobe/types/wardrobe.types";
import { EditorialTabs, Kicker } from "@/modules/wardrobe/components/primitives";
import { ClosetSection } from "@/modules/wardrobe/pages/ClosetSection";
import { DiarySection } from "@/modules/wardrobe/pages/DiarySection";
import { IdeasSection } from "@/modules/wardrobe/pages/IdeasSection";
import { SavedSection } from "@/modules/wardrobe/pages/SavedSection";
import { TodaySection } from "@/modules/wardrobe/pages/TodaySection";

const TABS = [
  { id: "today", label: "Today" },
  { id: "closet", label: "Closet" },
  { id: "ideas", label: "Ideas" },
  { id: "diary", label: "Calendar" },
  { id: "saved", label: "Favourites" },
] as const;

type TabId = (typeof TABS)[number]["id"];

const PANEL_LABELS: Record<TabId, string> = {
  today: "Today's look",
  closet: "My closet",
  ideas: "Outfit ideas",
  diary: "Outfit calendar",
  saved: "Favourites",
};

function isTab(value: string | null): value is TabId {
  return TABS.some((t) => t.id === value);
}

export function WardrobePage(): JSX.Element {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const raw = params.get("tab");
  const tab: TabId = isTab(raw) ? raw : "today";
  const [uploadOpen, setUploadOpen] = useState(false);

  const [uploadMode, setUploadMode] = useState<UploadMode | null>(null);
  const openUpload = (mode?: UploadMode) => {
    setUploadMode(mode ?? null);
    setUploadOpen(true);
  };

  return (
    <div className="flex flex-col gap-5 pb-8">
      <div className="flex flex-col gap-3 px-1">
        <button
          type="button"
          onClick={() => navigate("/explore")}
          className="flex items-center gap-1 self-start text-sm text-ink-500 transition hover:text-ink-700"
        >
          <span aria-hidden="true">‹</span> Explore
        </button>
        <header>
          <Kicker>My Wardrobe</Kicker>
          <h1 className="mt-1 font-editorial text-[34px] font-normal leading-[1.05] tracking-tight text-ink-900">
            What shall I <em className="text-blossom-600">wear</em> today?
          </h1>
        </header>
      </div>

      <EditorialTabs
        tabs={[...TABS]}
        active={tab}
        onChange={(id) => setParams({ tab: id }, { replace: true })}
        layoutId="wardrobe-tab"
        label="Wardrobe sections"
      />

      <div role="tabpanel" aria-label={PANEL_LABELS[tab]}>
        {tab === "today" ? <TodaySection onAdd={openUpload} /> : null}
        {tab === "closet" ? <ClosetSection onAdd={openUpload} /> : null}
        {tab === "ideas" ? <IdeasSection onAdd={openUpload} /> : null}
        {tab === "diary" ? <DiarySection /> : null}
        {tab === "saved" ? <SavedSection /> : null}
      </div>

      <UploadSheet open={uploadOpen} initialMode={uploadMode} onClose={() => setUploadOpen(false)} />
    </div>
  );
}
