import type { RoutineSlot, RoutineSlotView } from "../../api/routinesApi";
import { RoutineSlotEditor } from "./RoutineSlotEditor";

type RoutineEntry = { id: string; title: string };

type RoutineEditorProps = {
  slots: RoutineSlotView[];
  pendingIds: string[];
  onAdd: (title: string, place: { slot: RoutineSlot } | { parentId: string }) => Promise<boolean>;
  onRename: (entry: RoutineEntry, title: string) => Promise<boolean>;
  onMove: (entry: RoutineEntry, position: number) => Promise<boolean>;
  onMoveToSlot: (entry: RoutineEntry, slot: RoutineSlot) => Promise<boolean>;
  onDelete: (entry: RoutineEntry) => Promise<boolean>;
};

// Edit mode: every slot, Noon included, so items can be added anywhere.
export function RoutineEditor({ slots, ...actions }: RoutineEditorProps) {
  return (
    <div className="flex flex-col gap-6">
      <p className="text-[12.5px] leading-[1.5] text-ink-soft">
        Drag the handle to reorder. While adding, Tab puts the line under the item above and
        Shift+Tab brings it back.
      </p>
      {slots.map((slot) => (
        <RoutineSlotEditor key={slot.slot} slot={slot} {...actions} />
      ))}
    </div>
  );
}
