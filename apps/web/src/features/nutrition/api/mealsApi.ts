import type { components } from "@spoons-up/api-client";

import { apiClient } from "../../../lib/api";

export type Meals = components["schemas"]["MealsResponse"];
export type Meal = components["schemas"]["MealResponse"];
export type DayMeal = components["schemas"]["DayMealResponse"];
export type MealFields = components["schemas"]["CreateMealRequest"];

// The meals of a day, today unless a date is given.
export function getMeals(date?: string) {
  return apiClient.GET("/api/v1/meals", { params: { query: { date } } });
}

export function createMeal(fields: MealFields) {
  return apiClient.POST("/api/v1/meals", { body: fields });
}

export function updateMeal(mealId: string, fields: MealFields) {
  return apiClient.PATCH("/api/v1/meals/{meal_id}", {
    params: { path: { meal_id: mealId } },
    body: fields,
  });
}

export function deleteMeal(mealId: string) {
  return apiClient.DELETE("/api/v1/meals/{meal_id}", {
    params: { path: { meal_id: mealId } },
  });
}

export function checkMeal(mealId: string, date: string) {
  return apiClient.POST("/api/v1/meals/{meal_id}/check", {
    params: { path: { meal_id: mealId } },
    body: { date },
  });
}

export function uncheckMeal(mealId: string, date: string) {
  return apiClient.DELETE("/api/v1/meals/{meal_id}/check", {
    params: { path: { meal_id: mealId }, query: { date } },
  });
}
