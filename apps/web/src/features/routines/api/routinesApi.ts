import type { components } from "@spoons-up/api-client";

import { apiClient } from "../../../lib/api";

export type Routines = components["schemas"]["RoutinesResponse"];
export type RoutineSlot = components["schemas"]["RoutineSlot"];
export type RoutineSlotView = components["schemas"]["RoutineSlotView"];
export type RoutineItem = components["schemas"]["RoutineItemView"];
export type RoutineSubItem = components["schemas"]["RoutineSubItemView"];
export type RoutineStats = components["schemas"]["RoutineStats"];

export function getRoutines() {
  return apiClient.GET("/api/v1/routines");
}

export function createRoutineItem(title: string, place: { slot: RoutineSlot } | { parentId: string }) {
  return apiClient.POST("/api/v1/routines/items", {
    body: "slot" in place ? { title, slot: place.slot } : { title, parent_id: place.parentId },
  });
}

export function updateRoutineItem(
  itemId: string,
  changes: { title?: string; slot?: RoutineSlot; position?: number },
) {
  return apiClient.PATCH("/api/v1/routines/items/{item_id}", {
    params: { path: { item_id: itemId } },
    body: changes,
  });
}

export function deleteRoutineItem(itemId: string) {
  return apiClient.DELETE("/api/v1/routines/items/{item_id}", {
    params: { path: { item_id: itemId } },
  });
}

export function checkRoutineItem(itemId: string, date: string) {
  return apiClient.POST("/api/v1/routines/items/{item_id}/check", {
    params: { path: { item_id: itemId } },
    body: { date },
  });
}

export function uncheckRoutineItem(itemId: string, date: string) {
  return apiClient.DELETE("/api/v1/routines/items/{item_id}/check", {
    params: { path: { item_id: itemId }, query: { date } },
  });
}

export function updateRoutineSettings(dayStart: string) {
  return apiClient.PATCH("/api/v1/routines/settings", {
    body: { day_start: dayStart },
  });
}
