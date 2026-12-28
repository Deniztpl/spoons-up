// What went wrong with a read or a check, in words for the page that asked.
export function mealErrorMessage(error: unknown, fallback: string) {
  if (typeof error !== "object" || error === null) {
    return fallback;
  }
  const value = error as { code?: unknown; message?: unknown; fields?: Record<string, unknown> };
  if (value.code === "not_found") {
    return "This meal no longer exists.";
  }
  if (value.code === "validation_error" && typeof value.fields?.date === "string") {
    return value.fields.date;
  }
  return typeof value.message === "string" ? value.message : fallback;
}
