import { type FormEvent, useId, useRef, useState } from "react";

import { CloseIcon } from "../../../components/ui/CloseIcon";
import { ModalDialog } from "../../../components/ui/ModalDialog";

type RoutineSettingsDialogProps = {
  dayStart: string;
  // Resolves to an error message, or null once saved.
  onSave: (dayStart: string) => Promise<string | null>;
  onClose: () => void;
};

export function RoutineSettingsDialog({ dayStart, onSave, onClose }: RoutineSettingsDialogProps) {
  const titleId = useId();
  const hintId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [value, setValue] = useState(dayStart);
  const [error, setError] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (value === dayStart) {
      onClose();
      return;
    }
    setIsSaving(true);
    setError(null);
    const message = await onSave(value);
    setIsSaving(false);
    if (message) {
      setError(message);
      return;
    }
    onClose();
  };

  return (
    <ModalDialog labelledBy={titleId} initialFocusRef={inputRef} onClose={onClose}>
      <form className="flex flex-col gap-4" onSubmit={(event) => void handleSubmit(event)}>
        <div className="flex items-center gap-3">
          <h2 id={titleId} className="mr-auto text-lg font-semibold">
            Routine settings
          </h2>
          <button
            type="button"
            aria-label="Close routine settings"
            className="grid size-8 place-items-center rounded-[8px] text-ink-soft transition hover:bg-well hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
            onClick={onClose}
          >
            <CloseIcon className="size-4" />
          </button>
        </div>

        <label className="flex flex-col gap-1.5 text-[13px] font-medium text-ink">
          Day starts at
          <input
            ref={inputRef}
            type="time"
            step={60}
            required
            value={value}
            aria-describedby={hintId}
            disabled={isSaving}
            className="w-[140px] rounded-[9px] border border-ink/14 bg-card px-3 py-2 text-sm font-normal text-ink outline-none transition focus:border-accent focus:ring-3 focus:ring-accent/15"
            onChange={(event) => setValue(event.target.value)}
          />
        </label>
        <p id={hintId} className="-mt-2 text-xs leading-[1.45] text-ink-soft">
          Your checkboxes clear at this time each day. Anything checked before it still counts for
          the day before, so a late night stays on the right day.
        </p>

        {error ? (
          <p role="alert" className="rounded-lg bg-danger-soft px-3.5 py-2.5 text-[13px] text-danger">
            {error}
          </p>
        ) : null}

        <div className="flex justify-end gap-2">
          <button
            type="button"
            className="rounded-[9px] border border-ink/14 bg-card px-3.5 py-2 text-[13px] font-medium text-ink-soft transition hover:bg-well hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
            onClick={onClose}
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={isSaving || !value}
            className="rounded-[9px] bg-accent px-3.5 py-2 text-[13px] font-medium text-white transition hover:bg-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-wait disabled:opacity-60"
          >
            {isSaving ? "Saving..." : "Save"}
          </button>
        </div>
      </form>
    </ModalDialog>
  );
}
