import { DAY_MINUTES, endTime, minutesUntil, timeToMinutes } from "../../lib/calendarTime";
import { formatDuration } from "../../lib/duration";

type TimeRangeFieldsProps = {
  // Empty until a start is chosen.
  startTime: string;
  durationMinutes: number;
  onStartTimeChange: (startTime: string) => void;
  onDurationChange: (durationMinutes: number) => void;
};

const fieldLabelClassName =
  "text-[10px] font-semibold uppercase tracking-[0.09em] text-ink-soft";
const fieldClassName =
  "h-10 w-full rounded-lg border border-ink/14 bg-card px-[11px] text-sm text-ink outline-none transition focus:border-accent focus:ring-3 focus:ring-accent/15 disabled:cursor-not-allowed disabled:bg-well disabled:text-ink-soft";

// A start and an end for something that takes the same time every day it repeats. Moving the
// start moves the end with it, and an end before the start falls on the next day.
export function TimeRangeFields({
  startTime,
  durationMinutes,
  onStartTimeChange,
  onDurationChange,
}: TimeRangeFieldsProps) {
  const endsNextDay =
    startTime !== "" && timeToMinutes(startTime) + durationMinutes > DAY_MINUTES;

  return (
    <div className="flex flex-col gap-1.5">
      <div className="grid grid-cols-2 gap-2.5">
        <label className="flex min-w-0 flex-col gap-1.5">
          <span className={fieldLabelClassName}>Start time</span>
          <input
            type="time"
            required
            value={startTime}
            className={fieldClassName}
            onChange={(event) => onStartTimeChange(event.target.value)}
          />
        </label>
        <label className="flex min-w-0 flex-col gap-1.5">
          <span className={fieldLabelClassName}>End time</span>
          <input
            type="time"
            required
            disabled={startTime === ""}
            value={endTime(startTime || null, durationMinutes) ?? ""}
            className={fieldClassName}
            onChange={(event) => {
              if (event.target.value) {
                onDurationChange(minutesUntil(startTime, event.target.value));
              }
            }}
          />
        </label>
      </div>
      <p className="text-[11.5px] text-ink-soft tabular-nums">
        {formatDuration(durationMinutes)}
        {endsNextDay ? ", ends the next day" : ""}
      </p>
    </div>
  );
}
