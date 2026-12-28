// Local calendar times as "HH:MM" and the minutes since midnight they stand for.
export const DAY_MINUTES = 24 * 60;

// The ISO weekday of a "YYYY-MM-DD" date: 1 is Monday, 7 is Sunday.
export function weekdayForDate(date: string) {
  return new Date(`${date}T00:00:00Z`).getUTCDay() || 7;
}

const weekdayNames = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

// "Every day", or the short names of the ISO weekdays: "Mon, Wed".
export function weekdaysLabel(byweekday: number[]) {
  return byweekday.length === 7
    ? "Every day"
    : byweekday.map((weekday) => weekdayNames[weekday - 1]).join(", ");
}

export function addDays(date: string, amount: number) {
  const day = new Date(`${date}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() + amount);
  return day.toISOString().slice(0, 10);
}

export function timeToMinutes(value: string) {
  return Number(value.slice(0, 2)) * 60 + Number(value.slice(3, 5));
}

export function minutesToTime(value: number) {
  const minutes = ((value % DAY_MINUTES) + DAY_MINUTES) % DAY_MINUTES;
  return `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
}

// Wraps past midnight the way the API computes a task's end time.
export function endTime(startTime: string | null, durationMinutes: number | null) {
  if (startTime === null || durationMinutes === null) {
    return null;
  }
  return minutesToTime(timeToMinutes(startTime) + durationMinutes);
}

// The minutes from a start to the next time the clock shows the end, so an end at or before the
// start is on the following day.
export function minutesUntil(startTime: string, end: string) {
  const minutes = timeToMinutes(end) - timeToMinutes(startTime);
  return minutes > 0 ? minutes : minutes + DAY_MINUTES;
}
