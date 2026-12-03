import type { RoutineItem, RoutineSubItem } from "../../api/routinesApi";
import { useRoutineReorder } from "../../hooks/useRoutineReorder";
import { RoutineItemEditRow } from "./RoutineItemEditRow";

type RoutineSubItemEditListProps = {
  parent: RoutineItem;
  pendingIds: string[];
  onRename: (entry: RoutineSubItem, title: string) => Promise<boolean>;
  onMove: (entry: RoutineSubItem, position: number) => Promise<boolean>;
  onDelete: (entry: RoutineSubItem) => Promise<boolean>;
};

export function RoutineSubItemEditList({
  parent,
  pendingIds,
  onRename,
  onMove,
  onDelete,
}: RoutineSubItemEditListProps) {
  const reorder = useRoutineReorder(parent.sub_items, onMove);

  return (
    <ul aria-label={`${parent.title} sub-items`}>
      {reorder.ordered.map((subItem) => (
        <li key={subItem.id}>
          <RoutineItemEditRow
            entry={subItem}
            isPending={pendingIds.includes(subItem.id)}
            isDragging={reorder.draggingId === subItem.id}
            handleProps={reorder.handleProps(subItem)}
            rowRef={reorder.rowRef(subItem.id)}
            onRename={(title) => onRename(subItem, title)}
            onDelete={() => onDelete(subItem)}
          />
        </li>
      ))}
    </ul>
  );
}
