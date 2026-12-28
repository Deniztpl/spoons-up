import type { components } from "@spoons-up/api-client";

import { apiClient } from "../../../lib/api";

export type WeekResponse = components["schemas"]["WeekResponse"];
export type WeekTask = components["schemas"]["TodayTaskResponse"];
export type WeekGoalHours = components["schemas"]["WeekGoalHoursResponse"];
// The part of a block that falls on one day.
export type WeekBlock = components["schemas"]["WeekBlockResponse"];
export type WeekMeal = components["schemas"]["WeekMealResponse"];

export async function getWeek(start?: string) {
  return apiClient.GET("/api/v1/week", {
    params: {
      query: start ? { start } : {},
    },
  });
}
