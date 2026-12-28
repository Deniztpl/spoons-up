import { type FormEvent, useId, useRef } from "react";

import { CloseIcon } from "../../../components/ui/CloseIcon";
import { ModalDialog } from "../../../components/ui/ModalDialog";
import { TimeRangeFields } from "../../../components/ui/TimeRangeFields";
import { WeekdayPicker } from "../../../components/ui/WeekdayPicker";
import { type BlockDraft, isBlockDraftComplete } from "../hooks/useBlockForm";
import { BlockDeleteConfirmation } from "./BlockDeleteConfirmation";

type BlockFormDialogProps = {
  draft: BlockDraft;
  error: string | null;
  isSaving: boolean;
  isConfirmingDelete: boolean;
  onTitleChange: (title: string) => void;
  onWeekdayToggle: (weekday: number) => void;
  onStartTimeChange: (startTime: string) => void;
  onDurationChange: (durationMinutes: number) => void;
  onNotifyChange: (notify: boolean) => void;
  onSubmit: () => void;
  onClose: () => void;
  onStartDeleting: () => void;
  onCancelDeleting: () => void;
  onDelete: () => void;
};

const fieldLabelClassName =
  "text-[10px] font-semibold uppercase tracking-[0.09em] text-ink-soft";

// A block's title, weekdays and time, and whether its start notifies. Nothing to plan or check.
export function BlockFormDialog({
  draft,
  error,
  isSaving,
  isConfirmingDelete,
  onTitleChange,
  onWeekdayToggle,
  onStartTimeChange,
  onDurationChange,
  onNotifyChange,
  onSubmit,
  onClose,
  onStartDeleting,
  onCancelDeleting,
  onDelete,
}: BlockFormDialogProps) {
  const headingId = useId();
  const titleInputId = useId();
  const titleInputRef = useRef<HTMLInputElement>(null);
  const isEditing = draft.block !== null;
  const canSave = isBlockDraftComplete(draft);

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (canSave && !isSaving) {
      onSubmit();
    }
  };

  return (
    <ModalDialog labelledBy={headingId} initialFocusRef={titleInputRef} onClose={onClose}>
      <div className="flex items-start gap-2.5">
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <h2 id={headingId} className="text-lg font-semibold">
            {isEditing ? "Edit block" : "New block"}
          </h2>
          <p className="text-[13px] text-ink-soft">Shown every week, with nothing to check off.</p>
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
          <label htmlFor={titleInputId} className={fieldLabelClassName}>
            Title
          </label>
          <input
            ref={titleInputRef}
            id={titleInputId}
            required
            value={draft.title}
            placeholder="e.g. Sleep"
            className="w-full rounded-lg border border-ink/14 bg-card px-[11px] py-[9px] text-sm text-ink outline-none transition placeholder:text-ink-soft focus:border-accent focus:ring-3 focus:ring-accent/15"
            onChange={(event) => onTitleChange(event.target.value)}
          />
        </div>

        <fieldset className="flex flex-col">
          <legend className={`${fieldLabelClassName} mb-1.5`}>Days</legend>
          <WeekdayPicker selected={draft.byweekday} onToggle={onWeekdayToggle} />
        </fieldset>

        <TimeRangeFields
          startTime={draft.startTime}
          durationMinutes={draft.durationMinutes}
          onStartTimeChange={onStartTimeChange}
          onDurationChange={onDurationChange}
        />

        <label className="flex cursor-pointer items-center gap-2.5 rounded-[9px] border border-ink/14 bg-card px-3 py-2.5">
          <input
            type="checkbox"
            checked={draft.notify}
            className="size-4 accent-accent"
            onChange={(event) => onNotifyChange(event.target.checked)}
          />
          <span className="text-[13px] font-medium text-ink">Notify me when it starts</span>
        </label>

        {error ? (
          <p role="alert" className="text-[13px] text-danger">
            {error}
          </p>
        ) : null}

        {isConfirmingDelete && draft.block ? (
          <BlockDeleteConfirmation
            blockTitle={draft.block.title}
            isSaving={isSaving}
            onCancel={onCancelDeleting}
            onDelete={onDelete}
          />
        ) : (
          <div className="flex items-center gap-2 pt-1">
            {isEditing ? (
              <button
                type="button"
                disabled={isSaving}
                className="-ml-1.5 rounded-lg px-1.5 py-2 text-[13px] font-medium text-danger transition hover:bg-danger-soft focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-danger disabled:opacity-60"
                onClick={onStartDeleting}
              >
                Delete
              </button>
            ) : null}
            <span className="flex-1" />
            <button
              type="button"
              disabled={isSaving}
              className="rounded-[9px] border border-ink/14 bg-card px-3.5 py-2 text-[13px] font-medium text-ink-soft transition hover:bg-well hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:opacity-60"
              onClick={onClose}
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
