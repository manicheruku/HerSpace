import type { JSX } from "react";

import { Kicker } from "@/modules/wardrobe/components/primitives";
import type { AttributesUsed, Outfit, RankingStats } from "@/modules/wardrobe/types/wardrobe.types";
import { capitalize } from "@/modules/wardrobe/utils/wardrobe.format";

/** The compatibility score as a thin ring with the number in editorial serif. */
export function ScoreBadge({ score, size = 64 }: { score: number | null; size?: number }): JSX.Element {
  const value = score ?? 0;
  const r = size / 2 - 4;
  const c = 2 * Math.PI * r;
  const tone = value >= 85 ? "var(--color-success)" : value >= 70 ? "var(--color-blossom-500)" : value >= 55 ? "var(--color-warning)" : "var(--color-ink-300)";
  return (
    <div
      className="relative shrink-0"
      style={{ width: size, height: size }}
      role="img"
      aria-label={score === null ? "Not scored yet" : `Compatibility score ${Math.round(value)} out of 100`}
    >
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden="true">
        <circle cx={size / 2} cy={size / 2} r={r} fill="var(--color-paper)" stroke="var(--color-hairline)" strokeWidth="3" />
        {score !== null ? (
          <circle
            cx={size / 2} cy={size / 2} r={r} fill="none" stroke={tone} strokeWidth="3" strokeLinecap="round"
            strokeDasharray={`${(c * value) / 100} ${c}`} transform={`rotate(-90 ${size / 2} ${size / 2})`}
          />
        ) : null}
      </svg>
      <span className="absolute inset-0 flex flex-col items-center justify-center font-editorial leading-none text-ink-900">
        <span style={{ fontSize: size * 0.34 }}>{score === null ? "–" : Math.round(value)}</span>
        <span className="text-[9px] uppercase tracking-[0.14em] text-ink-500">/100</span>
      </span>
    </div>
  );
}

/** One bar per scoring factor: its value, weight and the points it contributed. */
export function FactorBars({ outfit }: { outfit: Outfit }): JSX.Element {
  return (
    <div className="flex flex-col gap-2.5">
      {outfit.factors.map((f) => (
        <div key={f.name}>
          <div className="flex items-baseline justify-between gap-2 text-[12px]">
            <span className="text-ink-700">
              {f.label} <span className="text-ink-300">· {Math.round(f.weight * 100)}%</span>
            </span>
            <span className="tabular-nums text-ink-900">
              {f.available && f.value !== null ? `${Math.round(f.value * 100)}` : "n/a"}
              {f.points !== null ? <span className="text-ink-300"> (+{f.points.toFixed(1)})</span> : null}
            </span>
          </div>
          <div className="mt-1 h-[3px] rounded-full bg-hairline" role="presentation">
            <div
              className="h-full rounded-full bg-ink-900/80"
              style={{ width: `${f.available && f.value !== null ? Math.round(f.value * 100) : 0}%` }}
            />
          </div>
          <p className="mt-0.5 text-[11px] text-ink-500">{f.note}</p>
        </div>
      ))}
      {outfit.adjustments.map((a) => (
        <div key={a.name} className="flex items-baseline justify-between gap-3 text-[12px]">
          <span className="text-ink-700">{capitalize(a.name)}: <span className="text-ink-500">{a.reason}</span></span>
          <span className={`tabular-nums ${a.points < 0 ? "text-danger" : "text-success"}`}>
            {a.points > 0 ? "+" : "−"}{Math.abs(a.points)}
          </span>
        </div>
      ))}
      {outfit.baseScore !== null && outfit.score !== null ? (
        <p className="border-t border-hairline pt-2 text-[12px] text-ink-500">
          {outfit.adjustments.length
            ? `Weighted factors ${outfit.baseScore.toFixed(1)} ${outfit.adjustments.map((a) => `${a.points > 0 ? "+" : "−"} ${Math.abs(a.points)}`).join(" ")} = `
            : "Total "}
          <span className="text-ink-900">{outfit.score.toFixed(1)}</span> out of 100
        </p>
      ) : null}
    </div>
  );
}

/** What the model actually saw in each piece. */
export function AttributeList({ attributes }: { attributes: AttributesUsed[] }): JSX.Element {
  return (
    <ul className="flex flex-col divide-y divide-hairline border-y border-hairline">
      {attributes.map((a) => (
        <li key={a.item_id} className="py-2.5">
          <p className="text-[14px] text-ink-900">{a.name}</p>
          <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-ink-500">
            <span className="flex items-center gap-1.5">
              {a.colors.map((c) => (
                <span key={c.hex} className="inline-flex items-center gap-1">
                  <span className="inline-block size-2.5 rounded-full ring-1 ring-ink-900/15" style={{ backgroundColor: c.hex }} />
                  {c.name} {Math.round(c.share * 100)}%
                </span>
              ))}
            </span>
            <span>{a.pattern}</span>
            {a.garment_type ? <span>{a.garment_type}</span> : null}
            {a.style ? (
              <span>
                {a.style.label} {a.style.confirmed ? "(you)" : `${Math.round(a.style.confidence * 100)}%`}
              </span>
            ) : null}
            {a.occasion ? (
              <span>
                {a.occasion.label} {a.occasion.confirmed ? "(you)" : `${Math.round(a.occasion.confidence * 100)}%`}
              </span>
            ) : null}
            {!a.ai_analysed ? <span className="text-warning">not AI-analysed</span> : null}
          </p>
        </li>
      ))}
    </ul>
  );
}

/** A one-line, factual summary of what the ranking just did. */
export function RankingSummary({ stats, shown }: { stats: RankingStats; shown?: number }): JSX.Element {
  const pieces = [
    stats.tops ? `${stats.tops} top${stats.tops === 1 ? "" : "s"}` : null,
    stats.bottoms ? `${stats.bottoms} bottom${stats.bottoms === 1 ? "" : "s"}` : null,
    stats.dresses ? `${stats.dresses} dress${stats.dresses === 1 ? "" : "es"}` : null,
  ].filter(Boolean).join(" · ");
  const seconds = stats.elapsedMs < 100 ? `${stats.elapsedMs} ms` : `${(stats.elapsedMs / 1000).toFixed(1)} s`;
  return (
    <div className="rounded-[6px] bg-paper px-3 py-2.5 ring-1 ring-hairline">
      <Kicker>How this was ranked</Kicker>
      <p className="mt-1 text-[12px] leading-relaxed text-ink-700">
        Scored {stats.considered} combination{stats.considered === 1 ? "" : "s"} from {pieces}
        {shown !== undefined ? `, showing the best ${shown}` : ""}.{" "}
        {stats.visualUsed
          ? `${stats.shortlisted} best candidates were checked by FashionCLIP (${stats.visualComputed} new, ${stats.visualCached} from cache)`
          : "FashionCLIP wasn't available, so colour, style, pattern and occasion alone were used"}
        . {seconds} on this server.
      </p>
    </div>
  );
}
