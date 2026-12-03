import { useId, useState } from "react";

import type { RoutineStats } from "../api/routinesApi";
import { slotLabel } from "../routineSlots";

const dayFormat = new Intl.DateTimeFormat("en", { month: "short", day: "numeric", timeZone: "UTC" });

function formatPercent(percent: number | null) {
  return percent === null ? "–" : `${percent}%`;
}

function dayDescription(day: { date: string; percent: number | null }) {
  const label = dayFormat.format(new Date(`${day.date}T00:00:00Z`));
  return day.percent === null ? `${label}: no items` : `${label}: ${day.percent}%`;
}

export function RoutineStatsPanel({ stats }: { stats: RoutineStats }) {
  const [isShowingDetails, setIsShowingDetails] = useState(false);
  const headingId = useId();
  const detailsId = useId();

  return (
    <section
      aria-labelledby={headingId}
      className="flex flex-col gap-3 rounded-xl border border-ink/10 bg-card px-4 py-4 shadow-[0_1px_2px_rgb(28_43_33/0.04)]"
    >
      <h2 id={headingId} className="text-[13px] font-semibold text-ink">
        Last 30 days
      </h2>

      {/* One square per day, oldest first, shaded by how much of that day's routine was done. */}
      <ol aria-label="Daily completion" className="grid grid-cols-[repeat(30,minmax(0,1fr))] gap-[3px]">
        {stats.days.map((day) => (
          <li
            key={day.date}
            aria-label={dayDescription(day)}
            title={dayDescription(day)}
            className={`aspect-square rounded-[3px] ${
              day.percent === null ? "border border-dashed border-ink/16" : ""
            }`}
            style={
              day.percent === null
                ? undefined
                : {
                    background: `color-mix(in oklch, var(--color-accent) ${day.percent}%, var(--color-track))`,
                  }
            }
          />
        ))}
      </ol>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-[13px] text-ink-soft">
        <span>
          7 days{" "}
          <span className="font-semibold text-ink tabular-nums">{formatPercent(stats.last_7)}</span>
        </span>
        <span>
          30 days{" "}
          <span className="font-semibold text-ink tabular-nums">{formatPercent(stats.last_30)}</span>
        </span>
        <button
          type="button"
          aria-expanded={isShowingDetails}
          aria-controls={detailsId}
          className="ml-auto rounded-[8px] px-2 py-1 text-[12.5px] font-medium text-accent transition hover:bg-well focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
          onClick={() => setIsShowingDetails((isShowing) => !isShowing)}
        >
          Details
        </button>
      </div>

      {isShowingDetails ? (
        <div id={detailsId} className="flex flex-col gap-4 border-t border-line pt-3">
          <table className="w-full text-[13px]">
            <caption className="pb-1.5 text-left text-xs text-ink-soft">By slot</caption>
            <thead>
              <tr className="text-[11.5px] text-ink-soft">
                <th scope="col" className="pb-1 text-left font-normal">
                  <span className="sr-only">Slot</span>
                </th>
                <th scope="col" className="w-16 pb-1 text-right font-normal">
                  7 days
                </th>
                <th scope="col" className="w-16 pb-1 text-right font-normal">
                  30 days
                </th>
              </tr>
            </thead>
            <tbody>
              {stats.slots.map((slot) => (
                <tr key={slot.slot} className="border-t border-line">
                  <th scope="row" className="py-1.5 text-left font-normal text-ink">
                    {slotLabel(slot.slot)}
                  </th>
                  <td className="w-16 py-1.5 text-right tabular-nums">{formatPercent(slot.last_7)}</td>
                  <td className="w-16 py-1.5 text-right tabular-nums">{formatPercent(slot.last_30)}</td>
                </tr>
              ))}
            </tbody>
          </table>

          {stats.items.length > 0 ? (
            <table className="w-full text-[13px]">
              <caption className="pb-1.5 text-left text-xs text-ink-soft">By item</caption>
              <thead>
                <tr className="text-[11.5px] text-ink-soft">
                  <th scope="col" className="pb-1 text-left font-normal">
                    <span className="sr-only">Item</span>
                  </th>
                  <th scope="col" className="w-16 pb-1 text-right font-normal">
                    7 days
                  </th>
                  <th scope="col" className="w-16 pb-1 text-right font-normal">
                    30 days
                  </th>
                </tr>
              </thead>
              <tbody>
                {stats.items.map((item) => (
                  <tr key={item.id} className="border-t border-line">
                    <th scope="row" className="py-1.5 text-left font-normal text-ink">
                      {item.title}
                    </th>
                    <td className="py-1.5 text-right tabular-nums">{formatPercent(item.last_7)}</td>
                    <td className="py-1.5 text-right tabular-nums">{formatPercent(item.last_30)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
