import { type FormEvent, useId, useRef } from "react";

import { CloseIcon } from "../../../components/ui/CloseIcon";
import { DurationField } from "../../../components/ui/DurationField";
import { ModalDialog } from "../../../components/ui/ModalDialog";
import type { Area } from "../../areas/api/areasApi";
import type { Goal } from "../../goals/api/goalsApi";
import type { QuickLogDraft } from "../hooks/useQuickLog";

type QuickLogDialogProps = {
  draft: QuickLogDraft;
  areas: Area[] | null;
  goals: Goal[] | null;
  optionsError: string | null;
  error: string | null;
  isSaving: boolean;
  onGoalChange: (goalId: string) => void;
  onDurationChange: (durationMinutes: number | null) => void;
  onSubmit: () => void;
  onClose: () => void;
};

const fieldLabelClassName =
  "text-[10px] font-semibold uppercase tracking-[0.09em] text-ink-soft";
const fieldClassName =
  "w-full rounded-lg border border-ink/14 bg-card px-[11px] py-[9px] text-sm text-ink outline-none transition placeholder:text-ink-soft focus:border-accent focus:ring-3 focus:ring-accent/15";
const secondaryButtonClassName =
  "rounded-[9px] border border-ink/14 bg-card px-3.5 py-2 text-[13px] font-medium text-ink-soft transition hover:bg-well hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:opacity-60";

// Goal work already done, logged on today: which goal and how long, with nothing to plan.
export function QuickLogDialog({
  draft,
  areas,
  goals,
  optionsError,
  error,
  isSaving,
  onGoalChange,
  onDurationChange,
  onSubmit,
  onClose,
}: QuickLogDialogProps) {
  const headingId = useId();
  const goalFieldId = useId();
  const durationLabelId = useId();
  const goalSelectRef = useRef<HTMLSelectElement>(null);
  const canLog = draft.goalId !== "" && draft.durationMinutes !== null;
  const areaNames = new Map(areas?.map((area) => [area.id, area.name]));

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (canLog && !isSaving) {
      onSubmit();
    }
  };

  return (
    <ModalDialog labelledBy={headingId} initialFocusRef={goalSelectRef} onClose={onClose}>
      <div className="flex items-start gap-2.5">
        <div className="flex min-w-0 flex-1 items-center gap-2">
          <h2 id={headingId} className="text-lg font-semibold">
            Log work
          </h2>
          <span className="rounded-[5px] bg-accent/12 px-[7px] py-[3px] text-[10px] font-medium uppercase tracking-[0.06em] text-accent">
            Done today
          </span>
        </div>
        <button
          type="button"
          aria-label="Close"
          disabled={isSaving}
          className="grid size-[30px] place-items-center rounded-lg text-ink-soft transition hover:bg-well hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:opacity-60"
          onClick={onClose}
        >
          <CloseIcon className="size-[18px]" />
        </button>
      </div>

      <form className="flex flex-col gap-4" onSubmit={handleSubmit}>
        <div className="flex flex-col gap-1.5">
          <label htmlFor={goalFieldId} className={fieldLabelClassName}>
            Goal
          </label>
          {/* The select takes the first focus, so it stays enabled while the goals load. */}
          <select
            ref={goalSelectRef}
            id={goalFieldId}
            value={draft.goalId}
            className={fieldClassName}
            onChange={(event) => onGoalChange(event.target.value)}
          >
            <option value="" disabled>
              {areas === null || goals === null ? "Loading goals…" : "Choose a goal"}
            </option>
            {goals?.map((goal) => (
              <option key={goal.id} value={goal.id}>
                {areaNames.get(goal.area_id)} - {goal.title}
              </option>
            ))}
          </select>
          {goals?.length === 0 ? (
            <p className="text-xs text-ink-soft">Add a goal to an area first.</p>
          ) : null}
        </div>

        <div className="flex flex-col gap-1.5">
          <span id={durationLabelId} className={fieldLabelClassName}>
            Duration
          </span>
          <DurationField
            labelledBy={durationLabelId}
            value={draft.durationMinutes}
            onChange={onDurationChange}
          />
        </div>

        {optionsError ? (
          <p role="alert" className="text-[13px] text-danger">
            {optionsError}
          </p>
        ) : null}
        {error ? (
          <p role="alert" className="text-[13px] text-danger">
            {error}
          </p>
        ) : null}

        <div className="flex items-center justify-end gap-2 pt-1">
          <button
            type="button"
            disabled={isSaving}
            className={secondaryButtonClassName}
            onClick={onClose}
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={!canLog || isSaving}
            className={`rounded-[9px] px-4 py-[9px] text-[13px] font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent ${
              canLog
                ? "bg-accent text-white hover:bg-accent-strong disabled:cursor-wait disabled:opacity-60"
                : "cursor-not-allowed bg-well text-ink-soft"
            }`}
          >
            {isSaving ? "Logging…" : "Log"}
          </button>
        </div>
      </form>
    </ModalDialog>
  );
}
