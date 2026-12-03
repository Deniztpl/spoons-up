import { type KeyboardEvent, type PointerEvent, useState } from "react";

import type { RoutineSlot } from "../../api/routinesApi";
import { slotOptions } from "../../routineSlots";
import { RoutineDeleteConfirmation } from "./RoutineDeleteConfirmation";

type HandleProps = {
  "aria-label": string;
  title: string;
  onPointerDown: (event: PointerEvent<HTMLElement>) => void;
  onPointerMove: (event: PointerEvent<HTMLElement>) => void;
  onPointerUp: () => void;
  onPointerCancel: () => void;
  onKeyDown: (event: KeyboardEvent<HTMLElement>) => void;
};

type RoutineItemEditRowProps = {
  entry: { id: string; title: string };
  // Set on a top-level item, which can move to another slot and take sub-items.
  slot?: RoutineSlot;
  subItemCount?: number;
  isPending: boolean;
  isDragging: boolean;
  handleProps: HandleProps;
  rowRef: (element: HTMLElement | null) => void;
  onRename: (title: string) => Promise<boolean>;
  onMoveToSlot?: (slot: RoutineSlot) => void;
  onAddSubItem?: () => void;
  onDelete: () => Promise<boolean>;
};

const iconButtonClassName =
  "grid size-8 shrink-0 place-items-center rounded-[8px] text-ink-soft transition hover:bg-well hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:opacity-50";

export function RoutineItemEditRow({
  entry,
  slot,
  subItemCount = 0,
  isPending,
  isDragging,
  handleProps,
  rowRef,
  onRename,
  onMoveToSlot,
  onAddSubItem,
  onDelete,
}: RoutineItemEditRowProps) {
  const [draft, setDraft] = useState(entry.title);
  const [isConfirmingDelete, setIsConfirmingDelete] = useState(false);
  const isSubItem = slot === undefined;

  // A blank or unchanged title keeps the saved one.
  const commitTitle = async () => {
    const title = draft.trim();
    if (!title || title === entry.title) {
      setDraft(entry.title);
      return;
    }
    if (!(await onRename(title))) {
      setDraft(entry.title);
    }
  };

  return (
    <div
      ref={rowRef}
      className={`flex flex-col ${isDragging ? "relative z-10 rounded-[10px] bg-card shadow-[0_8px_22px_rgb(28_43_33/0.16)]" : ""}`}
    >
      <div className={`flex min-h-12 items-center gap-1.5 pr-2 ${isSubItem ? "pl-7" : "pl-1.5"}`}>
        <button
          type="button"
          {...handleProps}
          disabled={isPending}
          className={`${iconButtonClassName} cursor-grab touch-none active:cursor-grabbing`}
        >
          <DragHandleIcon />
        </button>
        <input
          value={draft}
          aria-label={isSubItem ? `Sub-item ${entry.title}` : `Item ${entry.title}`}
          disabled={isPending}
          className={`min-w-0 flex-1 rounded-[8px] border border-transparent bg-transparent px-2 py-1.5 text-ink outline-none transition hover:border-ink/10 focus:border-accent focus:bg-card focus:ring-3 focus:ring-accent/15 ${
            isSubItem ? "text-[13.5px]" : "text-sm"
          }`}
          onChange={(event) => setDraft(event.target.value)}
          onBlur={() => void commitTitle()}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.nativeEvent.isComposing) {
              event.preventDefault();
              event.currentTarget.blur();
            } else if (event.key === "Escape") {
              setDraft(entry.title);
              // Blur after the reset lands, so the old title isn't saved.
              const input = event.currentTarget;
              requestAnimationFrame(() => input.blur());
            }
          }}
        />
        {slot && onMoveToSlot ? (
          <select
            value={slot}
            aria-label={`Slot for ${entry.title}`}
            disabled={isPending}
            className="w-[92px] shrink-0 rounded-[8px] border border-ink/14 bg-card px-2 py-1.5 text-[12.5px] text-ink outline-none transition focus:border-accent focus:ring-3 focus:ring-accent/15"
            onChange={(event) => {
              const next = slotOptions.find((option) => option.value === event.target.value);
              if (next && next.value !== slot) {
                onMoveToSlot(next.value);
              }
            }}
          >
            {slotOptions.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        ) : null}
        {onAddSubItem ? (
          <button
            type="button"
            aria-label={`Add a sub-item to ${entry.title}`}
            disabled={isPending}
            className={iconButtonClassName}
            onClick={onAddSubItem}
          >
            <SubItemIcon />
          </button>
        ) : null}
        <button
          type="button"
          aria-label={`Delete ${entry.title}`}
          aria-expanded={isConfirmingDelete}
          disabled={isPending}
          className={`${iconButtonClassName} hover:text-danger`}
          onClick={() => setIsConfirmingDelete((isConfirming) => !isConfirming)}
        >
          <DeleteIcon />
        </button>
      </div>

      {isConfirmingDelete ? (
        <RoutineDeleteConfirmation
          title={entry.title}
          hasSubItems={subItemCount > 0}
          isSaving={isPending}
          onCancel={() => setIsConfirmingDelete(false)}
          onDelete={() => void onDelete()}
        />
      ) : null}
    </div>
  );
}

function DragHandleIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="size-4" fill="currentColor">
      <circle cx="9" cy="6.5" r="1.5" />
      <circle cx="15" cy="6.5" r="1.5" />
      <circle cx="9" cy="12" r="1.5" />
      <circle cx="15" cy="12" r="1.5" />
      <circle cx="9" cy="17.5" r="1.5" />
      <circle cx="15" cy="17.5" r="1.5" />
    </svg>
  );
}

function SubItemIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="size-4" fill="none">
      <path
        d="M6 5v7.5a2.5 2.5 0 0 0 2.5 2.5H18m-3.5-3.5L18 15l-3.5 3.5"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="1.8"
      />
    </svg>
  );
}

function DeleteIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="size-4" fill="none">
      <path
        d="M5 7h14M10 7V5h4v2M7 7l1 12h8l1-12"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="1.8"
      />
    </svg>
  );
}
