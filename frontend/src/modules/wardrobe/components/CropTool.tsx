import type { JSX, PointerEvent } from "react";
import { useRef, useState } from "react";

import { Button } from "@/components/ui";

type Box = [number, number, number, number];

/**
 * Draw a rectangle around a garment. Used when the segmentation model misses a piece or
 * cuts it badly. Coordinates are returned as fractions of the photo, so they don't depend
 * on how large the picture is shown.
 */
export function CropTool({
  src,
  busy,
  onConfirm,
  onCancel,
}: {
  src: string;
  busy?: boolean;
  onConfirm: (box: Box) => void;
  onCancel: () => void;
}): JSX.Element {
  const ref = useRef<HTMLDivElement>(null);
  const [start, setStart] = useState<[number, number] | null>(null);
  const [box, setBox] = useState<Box | null>(null);

  const point = (e: PointerEvent): [number, number] => {
    const r = ref.current!.getBoundingClientRect();
    return [Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))];
  };

  function down(e: PointerEvent): void {
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
    const p = point(e);
    setStart(p);
    setBox([p[0], p[1], p[0], p[1]]);
  }
  function move(e: PointerEvent): void {
    if (!start) return;
    const p = point(e);
    setBox([Math.min(start[0], p[0]), Math.min(start[1], p[1]), Math.max(start[0], p[0]), Math.max(start[1], p[1])]);
  }
  function up(): void {
    setStart(null);
  }

  const valid = box !== null && box[2] - box[0] > 0.05 && box[3] - box[1] > 0.05;

  return (
    <div className="flex flex-col gap-3">
      <p className="text-[13px] text-ink-500">Drag a box around the garment you want to add.</p>
      <div
        ref={ref}
        className="relative touch-none select-none overflow-hidden rounded-[6px] bg-paper ring-1 ring-hairline"
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={up}
        onPointerCancel={up}
        role="application"
        aria-label="Draw a box around the garment"
      >
        <img src={src} alt="Your photo" className="block w-full" draggable={false} />
        {box ? (
          <div
            className="pointer-events-none absolute border-2 border-blossom-500 bg-blossom-500/15"
            style={{ left: `${box[0] * 100}%`, top: `${box[1] * 100}%`, width: `${(box[2] - box[0]) * 100}%`, height: `${(box[3] - box[1]) * 100}%` }}
          />
        ) : null}
      </div>
      <div className="flex items-center justify-between gap-3">
        <button type="button" onClick={onCancel} className="text-[13px] text-ink-700 underline underline-offset-4">
          Back
        </button>
        <Button disabled={!valid} isLoading={busy} onClick={() => box && onConfirm(box)}>
          Analyse this selection
        </Button>
      </div>
    </div>
  );
}
