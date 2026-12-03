import type { RoutineSlot, RoutineSlotView } from "./api/routinesApi";

export const slotOptions: { value: RoutineSlot; label: string }[] = [
  { value: "MORNING", label: "Morning" },
  { value: "NOON", label: "Noon" },
  { value: "EVENING", label: "Evening" },
];

export function slotLabel(slot: RoutineSlot) {
  return slotOptions.find((option) => option.value === slot)?.label ?? slot;
}

// Morning and Evening always show; Noon only while it has items.
export function visibleSlots(slots: RoutineSlotView[]) {
  return slots.filter((slot) => slot.slot !== "NOON" || slot.items.length > 0);
}
