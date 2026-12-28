import { useEffect, useEffectEvent, useRef, useState } from "react";

import { addDays, endTime } from "../../../lib/calendarTime";
import { useOnReturn } from "../../../lib/useOnReturn";
import { checkMeal, uncheckMeal } from "../../nutrition/api/mealsApi";
import { mealErrorMessage } from "../../nutrition/mealError";
import {
  changeRepeat,
  checkTask,
  createTask,
  deleteTask,
  uncheckTask,
  updateTask,
} from "../../tasks/api/tasksApi";
import { getWeek, type WeekMeal, type WeekResponse, type WeekTask } from "../api/weekApi";

// Week reaches the current week and the two after it, as far as rules generate tasks.
export const LAST_WEEK_OFFSET = 2;

// Where a task sits on the calendar: its day, its time (null for untimed) and its hours.
export type TaskPlacement = {
  scheduled_date?: string;
  start_time?: string | null;
  duration_minutes?: number;
};

function errorMessage(error: unknown, fallback: string) {
  if (
    error &&
    typeof error === "object" &&
    "message" in error &&
    typeof error.message === "string"
  ) {
    return error.message;
  }
  return fallback;
}

export function useWeek() {
  const [week, setWeek] = useState<WeekResponse | null>(null);
  const todayDate = week?.today ?? null;
  // Weeks after the current one: 0 is this week, LAST_WEEK_OFFSET the last one shown.
  const weekOffset = week ? weeksAhead(week) : 0;
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [pendingTaskIds, setPendingTaskIds] = useState<Set<string>>(new Set());
  const [pendingMealKeys, setPendingMealKeys] = useState<Set<string>>(new Set());
  const requestIdRef = useRef(0);
  // A date in the week on screen and in the one last asked for, so a reload does not undo a
  // change of week under way. Null is the current week, and undefined none yet.
  const shownStartRef = useRef<string | null>(undefined);
  const requestedStartRef = useRef<string | null>(null);
  // Tasks shown ahead of the server, moved or (null) being deleted. A read does not undo them.
  const aheadRef = useRef(new Map<string, WeekTask | null>());

  function showWeek(read: WeekResponse) {
    // The week may have turned since it was asked for, so its own dates say which one it is.
    const start = weeksAhead(read) === 0 ? null : read.period_start;
    shownStartRef.current = start;
    requestedStartRef.current = start;
    setWeek(
      [...aheadRef.current].reduce(
        (shown, [id, task]) => (task ? withTask(shown, task) : withoutTask(shown, id)),
        read,
      ),
    );
    setLoadError(null);
  }

  // Reads the week that holds a date, or the current one. Nobody asked for a quiet read, so its
  // failure is not worth a message while that week is on screen.
  async function loadWeek(start: string | null, { isQuiet = false } = {}) {
    const requestId = ++requestIdRef.current;
    requestedStartRef.current = start;
    const fail = (message: string) => {
      const isOnScreen = shownStartRef.current === start;
      // A week that did not open is not the one to read again.
      requestedStartRef.current = shownStartRef.current ?? null;
      if (!isQuiet || !isOnScreen) setLoadError(message);
    };
    try {
      const { data, error } = await getWeek(start ?? undefined);
      if (requestId !== requestIdRef.current) return;

      if (error || !data) {
        fail(errorMessage(error, "Week could not be loaded."));
      } else {
        showWeek(data);
      }
    } catch {
      if (requestId === requestIdRef.current) {
        fail("We couldn't reach Spoons Up. Please try again.");
      }
    } finally {
      if (requestId === requestIdRef.current) setIsLoading(false);
    }
  }

  const loadFirstWeek = useEffectEvent(() => loadWeek(null));

  useEffect(() => {
    void loadFirstWeek();
    return () => {
      requestIdRef.current += 1;
    };
  }, []);

  function openWeek(offset: number) {
    if (!week || offset < 0 || offset > LAST_WEEK_OFFSET) return;
    setIsLoading(true);
    void loadWeek(offset === 0 ? null : addDays(week.today, 7 * offset));
  }

  function reload() {
    return loadWeek(requestedStartRef.current);
  }

  useOnReturn((isNewDay) => {
    if (isNewDay) {
      // Yesterday still stands there as today, so no tap may reach it.
      setWeek(null);
      shownStartRef.current = undefined;
    }
    void loadWeek(requestedStartRef.current, { isQuiet: true });
  });

  async function toggleTask(task: WeekTask) {
    if (pendingTaskIds.has(task.id)) return;

    setActionError(null);
    setPendingTaskIds((current) => new Set(current).add(task.id));

    try {
      const { data, error } =
        task.status === "DONE" ? await uncheckTask(task.id) : await checkTask(task.id);

      if (error || !data) {
        setActionError(errorMessage(error, "Task could not be updated."));
      } else {
        setWeek((current) =>
          current
            ? {
                ...current,
                days: current.days.map((day) => ({
                  ...day,
                  tasks: day.tasks.map((item) =>
                    item.id === task.id
                      ? { ...item, status: data.status === "DONE" ? "DONE" : "PENDING" }
                      : item,
                  ),
                })),
              }
            : current,
        );
      }
    } catch {
      setActionError("We couldn't reach Spoons Up. Please try again.");
    } finally {
      setPendingTaskIds((current) => {
        const next = new Set(current);
        next.delete(task.id);
        return next;
      });
    }
  }

  // The same record the Nutrition page checks off.
  async function toggleMeal(meal: WeekMeal, date: string) {
    const key = mealKey(meal, date);
    if (pendingMealKeys.has(key)) return;

    setActionError(null);
    setPendingMealKeys((current) => new Set(current).add(key));
    try {
      const { error, response } = meal.eaten
        ? await uncheckMeal(meal.meal_id, date)
        : await checkMeal(meal.meal_id, date);
      if (response.ok) {
        setWeek((current) =>
          current ? withMeal(current, date, { ...meal, eaten: !meal.eaten }) : current,
        );
      } else {
        setActionError(mealErrorMessage(error, `We couldn't update ${meal.title}.`));
      }
      // Replaces a read from before the check that is still on its way. After an error too: the
      // meal may have been checked or changed on another screen.
      void reload();
    } catch {
      setActionError("We couldn't reach Spoons Up. Please try again.");
    } finally {
      setPendingMealKeys((current) => {
        const next = new Set(current);
        next.delete(key);
        return next;
      });
    }
  }

  // Shows a task at a new place before anything is saved, while Week asks how far it reaches.
  function previewPlacement(task: WeekTask, placement: TaskPlacement) {
    aheadRef.current.set(task.id, placedTask(task, placement));
    setWeek((current) => (current ? withTask(current, placedTask(task, placement)) : current));
  }

  function restoreTask(task: WeekTask) {
    aheadRef.current.delete(task.id);
    setWeek((current) => (current ? withTask(current, task) : current));
  }

  // The task takes its new place at once; a failed save puts it back where it was. With
  // `repeat` (This and following) the server decides where its sessions end up: the task stays
  // where it was until the week is read again.
  async function placeTask(
    task: WeekTask,
    placement: TaskPlacement,
    scope: "task" | "repeat" = "task",
  ) {
    if (pendingTaskIds.has(task.id)) return;

    const placed = placedTask(task, placement);
    setActionError(null);
    setPendingTaskIds((current) => new Set(current).add(task.id));
    aheadRef.current.set(task.id, scope === "repeat" ? task : placed);
    setWeek((current) =>
      current ? withTask(current, scope === "repeat" ? task : placed) : current,
    );

    try {
      const { error } =
        scope === "repeat"
          ? await changeRepeat(task.id, {
              scheduled_date: placed.scheduled_date,
              start_time: placed.start_time,
              duration_minutes: placed.duration_minutes ?? 60,
            })
          : await updateTask(task.id, placement);
      aheadRef.current.delete(task.id);
      if (error) {
        setWeek((current) => (current ? withTask(current, task) : current));
        setActionError(errorMessage(error, "Task could not be moved."));
      } else {
        // A move can change other numbers, such as the week's hours, so read the week again.
        await reload();
      }
    } catch {
      aheadRef.current.delete(task.id);
      setWeek((current) => (current ? withTask(current, task) : current));
      setActionError("We couldn't reach Spoons Up. Please try again.");
    } finally {
      setPendingTaskIds((current) => {
        const next = new Set(current);
        next.delete(task.id);
        return next;
      });
    }
  }

  // A copy is new work at the spot with the same hours: goal work stays with its goal and does
  // not repeat; Journal work becomes a new item with only its title.
  async function pasteTask(task: WeekTask, spot: { date: string; startTime: string | null }) {
    setActionError(null);
    try {
      const { data, error } = await createTask({
        ...(task.goal_id ? { goal_id: task.goal_id } : { title: task.title }),
        scheduled_date: spot.date,
        start_time: spot.startTime,
        duration_minutes: task.duration_minutes,
      });
      if (!data) {
        setActionError(errorMessage(error, "Task could not be pasted."));
        return;
      }
      await reload();
    } catch {
      setActionError("We couldn't reach Spoons Up. Please try again.");
    }
  }

  // The task leaves the calendar at once; a failed delete puts it back.
  async function removeTask(task: WeekTask, scope: "task" | "repeat" = "task") {
    if (pendingTaskIds.has(task.id)) return;

    setActionError(null);
    setPendingTaskIds((current) => new Set(current).add(task.id));
    aheadRef.current.set(task.id, null);
    setWeek((current) => (current ? withoutTask(current, task.id) : current));

    try {
      const { error, response } = await deleteTask(task.id, scope);
      aheadRef.current.delete(task.id);
      if (response.status !== 204) {
        setWeek((current) => (current ? withTask(current, task) : current));
        setActionError(errorMessage(error, "Task could not be deleted."));
      } else {
        await reload();
      }
    } catch {
      aheadRef.current.delete(task.id);
      setWeek((current) => (current ? withTask(current, task) : current));
      setActionError("We couldn't reach Spoons Up. Please try again.");
    } finally {
      setPendingTaskIds((current) => {
        const next = new Set(current);
        next.delete(task.id);
        return next;
      });
    }
  }

  return {
    week,
    todayDate,
    weekOffset,
    isLoading,
    loadError,
    actionError,
    pendingTaskIds,
    pendingMealKeys,
    showCurrentWeek: () => openWeek(0),
    showPreviousWeek: () => openWeek(weekOffset - 1),
    showNextWeek: () => openWeek(weekOffset + 1),
    reload,
    toggleTask,
    toggleMeal,
    previewPlacement,
    restoreTask,
    placeTask,
    pasteTask,
    removeTask,
  };

}

// 0 for the week that holds today, 1 for the one after it. The server sets where weeks start.
function weeksAhead({ today, period_start }: WeekResponse) {
  const days = (Date.parse(period_start) - Date.parse(today)) / (24 * 60 * 60 * 1000);
  return Math.max(0, Math.ceil(days / 7));
}

// A meal can be waiting on one day and free on another.
export function mealKey(meal: WeekMeal, date: string) {
  return `${meal.meal_id}-${date}`;
}

function withMeal(week: WeekResponse, date: string, meal: WeekMeal): WeekResponse {
  return {
    ...week,
    days: week.days.map((day) =>
      day.date === date
        ? {
            ...day,
            meals: day.meals.map((item) => (item.meal_id === meal.meal_id ? meal : item)),
          }
        : day,
    ),
  };
}

function placedTask(task: WeekTask, placement: TaskPlacement): WeekTask {
  const placed = { ...task, ...placement };
  return { ...placed, end_time: endTime(placed.start_time, placed.duration_minutes) };
}

function withoutTask(week: WeekResponse, taskId: string): WeekResponse {
  return {
    ...week,
    days: week.days.map((day) => ({
      ...day,
      tasks: day.tasks.filter((item) => item.id !== taskId),
    })),
  };
}

// The week with the task shown on its own day, wherever it was before.
function withTask(week: WeekResponse, task: WeekTask): WeekResponse {
  return {
    ...week,
    days: week.days.map((day) => {
      const others = day.tasks.filter((item) => item.id !== task.id);
      return { ...day, tasks: day.date === task.scheduled_date ? [...others, task] : others };
    }),
  };
}
