import { useRef, useState } from "react";

import type { RoutineSlot, RoutineSlotView } from "../../api/routinesApi";
import { useRoutineReorder } from "../../hooks/useRoutineReorder";
import { slotLabel } from "../../routineSlots";
import { RoutineItemAddForm } from "./RoutineItemAddForm";
import { RoutineItemEditRow } from "./RoutineItemEditRow";
import { RoutineSubItemEditList } from "./RoutineSubItemEditList";

type RoutineEntry = { id: string; title: string };

type RoutineSlotEditorProps = {
  slot: RoutineSlotView;
  pendingIds: string[];
  onAdd: (title: string, place: { slot: RoutineSlot } | { parentId: string }) => Promise<boolean>;
  onRename: (entry: RoutineEntry, title: string) => Promise<boolean>;
  onMove: (entry: RoutineEntry, position: number) => Promise<boolean>;
  onMoveToSlot: (entry: RoutineEntry, slot: RoutineSlot) => Promise<boolean>;
  onDelete: (entry: RoutineEntry) => Promise<boolean>;
};

export function RoutineSlotEditor({
  slot,
  pendingIds,
  onAdd,
  onRename,
  onMove,
  onMoveToSlot,
  onDelete,
}: RoutineSlotEditorProps) {
  const [parentId, setParentId] = useState<string | null>(null);
  const addInputRef = useRef<HTMLInputElement>(null);
  const reorder = useRoutineReorder(slot.items, onMove);
  const headingId = `routine-edit-${slot.slot.toLowerCase()}-heading`;
  // A parent that was deleted or moved away no longer takes new lines.
  const parent = slot.items.find((item) => item.id === parentId) ?? null;
  const lastItem = slot.items.at(-1) ?? null;

  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-2">
      <h2
        id={headingId}
        className="px-1 text-[11px] font-semibold uppercase tracking-[0.09em] text-ink-soft"
      >
        {slotLabel(slot.slot)}
      </h2>
      <div className="rounded-xl border border-ink/10 bg-card shadow-[0_1px_2px_rgb(28_43_33/0.04)]">
        {slot.items.length > 0 ? (
          <ul aria-labelledby={headingId}>
            {reorder.ordered.map((item) => (
              <li key={item.id} className="border-t border-line first:border-t-0">
                <RoutineItemEditRow
                  entry={item}
                  slot={slot.slot}
                  subItemCount={item.sub_items.length}
                  isPending={pendingIds.includes(item.id)}
                  isDragging={reorder.draggingId === item.id}
                  handleProps={reorder.handleProps(item)}
                  rowRef={reorder.rowRef(item.id)}
                  onRename={(title) => onRename(item, title)}
                  onMoveToSlot={(next) => void onMoveToSlot(item, next)}
                  onAddSubItem={() => {
                    setParentId(item.id);
                    addInputRef.current?.focus();
                  }}
                  onDelete={() => onDelete(item)}
                />
                {item.sub_items.length > 0 ? (
                  <RoutineSubItemEditList
                    parent={item}
                    pendingIds={pendingIds}
                    onRename={onRename}
                    onMove={onMove}
                    onDelete={onDelete}
                  />
                ) : null}
              </li>
            ))}
          </ul>
        ) : null}
        <RoutineItemAddForm
          slot={slot.slot}
          inputRef={addInputRef}
          parent={parent}
          lastItem={lastItem}
          onParentChange={setParentId}
          onAdd={onAdd}
        />
      </div>
    </section>
  );
}
