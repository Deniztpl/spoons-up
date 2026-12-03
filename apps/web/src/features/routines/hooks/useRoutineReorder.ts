import { type KeyboardEvent, type PointerEvent, useRef, useState } from "react";

type Reorderable = { id: string; title: string };

type Drag = { id: string; order: string[]; isDropped: boolean };

// Reorders a list by dragging a handle, or with the arrow keys on it. `onMove` takes the item's
// new 1-based position and resolves once the list has been read back.
export function useRoutineReorder<T extends Reorderable>(
  items: T[],
  onMove: (item: T, position: number) => Promise<boolean>,
) {
  const rowElements = useRef(new Map<string, HTMLElement>());
  const [drag, setDrag] = useState<Drag | null>(null);

  // While dragging, rows follow the preview order; a row that left the list meanwhile drops out.
  const byId = new Map(items.map((item) => [item.id, item]));
  const ordered =
    drag && drag.order.length === items.length && drag.order.every((id) => byId.has(id))
      ? drag.order.map((id) => byId.get(id)!)
      : items;

  const rowRef = (id: string) => (element: HTMLElement | null) => {
    if (element) {
      rowElements.current.set(id, element);
    } else {
      rowElements.current.delete(id);
    }
  };

  const handleProps = (item: T) => ({
    "aria-label": `Move ${item.title}`,
    title: "Drag, or use the arrow keys, to reorder",
    onPointerDown: (event: PointerEvent<HTMLElement>) => {
      if (event.button !== 0 || drag) {
        return;
      }
      event.preventDefault();
      event.currentTarget.setPointerCapture?.(event.pointerId);
      setDrag({ id: item.id, order: items.map((entry) => entry.id), isDropped: false });
    },
    onPointerMove: (event: PointerEvent<HTMLElement>) => {
      const pointerY = event.clientY;
      setDrag((current) => {
        if (!current || current.id !== item.id || current.isDropped) {
          return current;
        }
        // The dragged row goes before the first other row whose middle is below the pointer.
        const others = current.order.filter((id) => id !== item.id);
        const index = others.findIndex((id) => {
          const box = rowElements.current.get(id)?.getBoundingClientRect();
          return box !== undefined && pointerY < box.top + box.height / 2;
        });
        const order = [...others];
        order.splice(index === -1 ? others.length : index, 0, item.id);
        return order.every((id, position) => id === current.order[position])
          ? current
          : { ...current, order };
      });
    },
    onPointerUp: async () => {
      if (!drag || drag.id !== item.id || drag.isDropped) {
        return;
      }
      const position = drag.order.indexOf(item.id) + 1;
      if (position === items.findIndex((entry) => entry.id === item.id) + 1) {
        setDrag(null);
        return;
      }
      // Hold the dropped order until the list is read back, so the row doesn't jump back.
      setDrag({ ...drag, isDropped: true });
      await onMove(item, position);
      setDrag(null);
    },
    onPointerCancel: () => {
      if (drag && !drag.isDropped) {
        setDrag(null);
      }
    },
    onKeyDown: (event: KeyboardEvent<HTMLElement>) => {
      const index = items.findIndex((entry) => entry.id === item.id);
      if (event.key === "ArrowUp" && index > 0) {
        event.preventDefault();
        void onMove(item, index);
      } else if (event.key === "ArrowDown" && index < items.length - 1) {
        event.preventDefault();
        void onMove(item, index + 2);
      }
    },
  });

  return { ordered, draggingId: drag?.id ?? null, rowRef, handleProps };
}
