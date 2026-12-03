import { type FormEvent, type KeyboardEvent, type RefObject, useState } from "react";

import { CloseIcon } from "../../../../components/ui/CloseIcon";
import type { RoutineSlot } from "../../api/routinesApi";
import { slotLabel } from "../../routineSlots";

type Parent = { id: string; title: string };

type RoutineItemAddFormProps = {
  slot: RoutineSlot;
  inputRef: RefObject<HTMLInputElement | null>;
  // The item new lines go under, or null for top-level items.
  parent: Parent | null;
  // The item Tab indents under: the last top-level item of the slot.
  lastItem: Parent | null;
  onParentChange: (parentId: string | null) => void;
  onAdd: (title: string, place: { slot: RoutineSlot } | { parentId: string }) => Promise<boolean>;
};

export function RoutineItemAddForm({
  slot,
  inputRef,
  parent,
  lastItem,
  onParentChange,
  onAdd,
}: RoutineItemAddFormProps) {
  const [title, setTitle] = useState("");
  const [isSaving, setIsSaving] = useState(false);
  const label = parent ? `Add a sub-item to ${parent.title}` : `Add to ${slotLabel(slot)}`;

  // The entry stays ready, and stays indented, for the next line.
  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmed = title.trim();
    if (!trimmed || isSaving) {
      return;
    }
    setIsSaving(true);
    const added = await onAdd(trimmed, parent ? { parentId: parent.id } : { slot });
    setIsSaving(false);
    if (added) {
      setTitle("");
    }
    inputRef.current?.focus();
  };

  // Tab indents the line under the item above; Shift+Tab brings it back out.
  const handleKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key !== "Tab") {
      return;
    }
    if (!event.shiftKey && !parent && lastItem) {
      event.preventDefault();
      onParentChange(lastItem.id);
    } else if (event.shiftKey && parent) {
      event.preventDefault();
      onParentChange(null);
    }
  };

  return (
    <form
      className={`flex flex-col gap-1.5 border-line py-2.5 pr-2 not-first:border-t ${parent ? "pl-9" : "pl-3"}`}
      onSubmit={(event) => void handleSubmit(event)}
    >
      {parent ? (
        <span className="flex items-center gap-1 text-[11.5px] text-ink-soft">
          Under {parent.title}
          <button
            type="button"
            aria-label={`Stop adding under ${parent.title}`}
            className="grid size-5 place-items-center rounded-md text-muted transition hover:bg-track hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
            onClick={() => {
              onParentChange(null);
              inputRef.current?.focus();
            }}
          >
            <CloseIcon className="size-3" />
          </button>
        </span>
      ) : null}
      <div className="flex items-center gap-2">
        <input
          ref={inputRef}
          value={title}
          aria-label={label}
          placeholder={parent ? "Add a sub-item" : `Add to ${slotLabel(slot)}`}
          // Read-only rather than disabled while saving, so the entry keeps focus for the next line.
          readOnly={isSaving}
          className="min-w-0 flex-1 rounded-[9px] border border-ink/14 bg-card px-3 py-2 text-sm text-ink outline-none transition placeholder:text-muted focus:border-accent focus:ring-3 focus:ring-accent/15"
          onChange={(event) => setTitle(event.target.value)}
          onKeyDown={handleKeyDown}
        />
        <button
          type="submit"
          disabled={isSaving || !title.trim()}
          className="shrink-0 rounded-[9px] bg-accent px-3.5 py-2 text-[13px] font-medium text-white transition hover:bg-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-not-allowed disabled:opacity-50"
        >
          Add
        </button>
      </div>
    </form>
  );
}
