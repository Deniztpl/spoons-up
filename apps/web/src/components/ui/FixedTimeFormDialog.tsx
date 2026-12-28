import { type FormEvent, type ReactNode, useId, useRef, useState } from "react";

import { CloseIcon } from "./CloseIcon";
import { ModalDialog } from "./ModalDialog";
import { TimeRangeFields } from "./TimeRangeFields";
import { WeekdayPicker } from "./WeekdayPicker";

// Something at the same time on its weekdays, every week.
export type FixedTime = {
  title: string;
  byweekday: number[];
  // Empty until a start is chosen.
  startTime: string;
  durationMinutes: number;
  notify: boolean;
};

type Write = () => Promise<{ error?: unknown; response: Response }>;

type FixedTimeFormDialogProps = {
  // What the form is for, as its headings, buttons and messages name it.
  noun: string;
  hint: string;
  titlePlaceholder: string;
  deleteHint: string;
  initial: FixedTime;
  // More switches under the notification one, kept by the caller.
  children?: ReactNode;
  onSave: (fields: FixedTime) => ReturnType<Write>;
  // Given only for what already exists.
  onDelete?: Write;
  // A save or a delete went through.
  onDone: () => void;
  onClose: () => void;
};

const fieldLabelClassName =
  "text-[10px] font-semibold uppercase tracking-[0.09em] text-ink-soft";
const cancelButtonClassName =
  "rounded-[9px] border border-ink/14 bg-card px-3.5 py-2 text-[13px] font-medium text-ink-soft transition hover:bg-well hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:opacity-60";

// Adds, edits and deletes a block or a meal: a title, weekdays, a start and an end.
export function FixedTimeFormDialog({
  noun,
  hint,
  titlePlaceholder,
  deleteHint,
  initial,
  children,
  onSave,
  onDelete,
  onDone,
  onClose,
}: FixedTimeFormDialogProps) {
  const headingId = useId();
  const titleInputId = useId();
  const titleInputRef = useRef<HTMLInputElement>(null);
  const [draft, setDraft] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [isConfirmingDelete, setIsConfirmingDelete] = useState(false);
  const isEditing = onDelete !== undefined;
  const title = draft.title.trim();
  const canSave = title !== "" && draft.byweekday.length > 0 && draft.startTime !== "";

  const change = (changes: Partial<FixedTime>) =>
    setDraft((current) => ({ ...current, ...changes }));

  // The form stays open with the error when a write does not go through.
  const send = async (write: Write, fallback: string) => {
    setIsSaving(true);
    setError(null);
    try {
      const { error: writeError, response } = await write();
      if (response.ok) {
        onDone();
        return;
      }
      setError(errorMessage(writeError, noun, fallback));
    } catch {
      setError("We couldn't reach Spoons Up. Please try again.");
    }
    setIsSaving(false);
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (canSave && !isSaving) {
      void send(() => onSave({ ...draft, title }), `We couldn't save this ${noun}.`);
    }
  };

  const handleClose = () => {
    if (!isSaving) {
      onClose();
    }
  };

  return (
    <ModalDialog labelledBy={headingId} initialFocusRef={titleInputRef} onClose={handleClose}>
      <div className="flex items-start gap-2.5">
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <h2 id={headingId} className="text-lg font-semibold">
            {isEditing ? `Edit ${noun}` : `New ${noun}`}
          </h2>
          <p className="text-[13px] text-ink-soft">{hint}</p>
        </div>
        <button
          type="button"
          aria-label="Close"
          disabled={isSaving}
          className="grid size-[30px] place-items-center rounded-lg text-ink-soft transition hover:bg-well hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:opacity-60"
          onClick={handleClose}
        >
          <CloseIcon className="size-[18px]" />
        </button>
      </div>

      <form className="flex flex-col gap-4" onSubmit={handleSubmit}>
        <div className="flex flex-col gap-1.5">
          <label htmlFor={titleInputId} className={fieldLabelClassName}>
            Title
          </label>
          <input
            ref={titleInputRef}
            id={titleInputId}
            required
            value={draft.title}
            placeholder={titlePlaceholder}
            className="w-full rounded-lg border border-ink/14 bg-card px-[11px] py-[9px] text-sm text-ink outline-none transition placeholder:text-ink-soft focus:border-accent focus:ring-3 focus:ring-accent/15"
            onChange={(event) => change({ title: event.target.value })}
          />
        </div>

        <fieldset className="flex flex-col">
          <legend className={`${fieldLabelClassName} mb-1.5`}>Days</legend>
          <WeekdayPicker
            selected={draft.byweekday}
            onToggle={(weekday) =>
              change({
                byweekday: draft.byweekday.includes(weekday)
                  ? draft.byweekday.filter((value) => value !== weekday)
                  : [...draft.byweekday, weekday].sort((left, right) => left - right),
              })
            }
          />
        </fieldset>

        <TimeRangeFields
          startTime={draft.startTime}
          durationMinutes={draft.durationMinutes}
          onStartTimeChange={(startTime) => change({ startTime })}
          onDurationChange={(durationMinutes) => change({ durationMinutes })}
        />

        <div className="flex flex-col gap-2">
          <SwitchField
            label="Notify me when it starts"
            isOn={draft.notify}
            onChange={(notify) => change({ notify })}
          />
          {children}
        </div>

        {error ? (
          <p role="alert" className="text-[13px] text-danger">
            {error}
          </p>
        ) : null}

        {isConfirmingDelete && onDelete ? (
          <div
            role="group"
            aria-label={`Confirm ${noun} deletion`}
            className="flex flex-col gap-2.5 rounded-[10px] border border-danger/30 bg-danger-soft px-3.5 py-[13px]"
          >
            <p className="text-[13.5px] font-medium">Delete “{initial.title}”?</p>
            <p className="text-xs leading-[1.45] text-ink-soft">{deleteHint}</p>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                disabled={isSaving}
                className={cancelButtonClassName}
                onClick={() => setIsConfirmingDelete(false)}
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={isSaving}
                className="rounded-[9px] bg-danger px-3.5 py-2 text-[13px] font-medium text-white transition hover:bg-danger/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-danger disabled:cursor-wait disabled:opacity-60"
                onClick={() => void send(onDelete, `We couldn't delete this ${noun}.`)}
              >
                {isSaving ? "Deleting…" : `Delete ${noun}`}
              </button>
            </div>
          </div>
        ) : (
          <div className="flex items-center gap-2 pt-1">
            {isEditing ? (
              <button
                type="button"
                disabled={isSaving}
                className="-ml-1.5 rounded-lg px-1.5 py-2 text-[13px] font-medium text-danger transition hover:bg-danger-soft focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-danger disabled:opacity-60"
                onClick={() => setIsConfirmingDelete(true)}
              >
                Delete
              </button>
            ) : null}
            <span className="flex-1" />
            <button
              type="button"
              disabled={isSaving}
              className={cancelButtonClassName}
              onClick={handleClose}
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={!canSave || isSaving}
              className={`rounded-[9px] px-4 py-[9px] text-[13px] font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent ${
                canSave
                  ? "bg-accent text-white hover:bg-accent-strong disabled:cursor-wait disabled:opacity-60"
                  : "cursor-not-allowed bg-well text-ink-soft"
              }`}
            >
              {isSaving ? "Saving…" : isEditing ? "Save" : "Add"}
            </button>
          </div>
        )}
      </form>
    </ModalDialog>
  );
}

export function SwitchField({
  label,
  isOn,
  onChange,
}: {
  label: string;
  isOn: boolean;
  onChange: (isOn: boolean) => void;
}) {
  return (
    <label className="flex cursor-pointer items-center gap-2.5 rounded-[9px] border border-ink/14 bg-card px-3 py-2.5">
      <input
        type="checkbox"
        checked={isOn}
        className="size-4 accent-accent"
        onChange={(event) => onChange(event.target.checked)}
      />
      <span className="text-[13px] font-medium text-ink">{label}</span>
    </label>
  );
}

function errorMessage(error: unknown, noun: string, fallback: string) {
  if (typeof error !== "object" || error === null) {
    return fallback;
  }
  const value = error as { code?: unknown; message?: unknown; fields?: Record<string, unknown> };
  if (value.code === "not_found") {
    return `This ${noun} no longer exists. Reload to see the latest.`;
  }
  if (value.code === "validation_error") {
    const fieldMessage = Object.values(value.fields ?? {}).find(
      (message) => typeof message === "string",
    );
    if (typeof fieldMessage === "string") {
      return fieldMessage;
    }
  }
  return typeof value.message === "string" ? value.message : fallback;
}
