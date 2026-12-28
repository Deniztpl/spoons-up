import { useEffect, useState } from "react";

import { useOnReturn } from "../../../lib/useOnReturn";
import { checkMeal, type DayMeal, getMeals, type Meals, uncheckMeal } from "../api/mealsApi";
import { mealErrorMessage } from "../mealError";

const UNREACHABLE = "We couldn't reach Spoons Up. Please try again.";

// Another read during the same visit.
type Reread = {
  visit: string;
  // The address's day or, after a check, the checked one: "today" may have moved on since.
  day: string | null;
  // Nobody asked for it, so a failure is not worth a message.
  isQuiet: boolean;
};

// One day's meals and checking them off: the day in the address, or today when it has none.
// A visit is one entry of the browser's history.
export function useMeals(address: string | null, visit: string) {
  const [meals, setMeals] = useState<Meals | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<{ message: string; isQuiet: boolean } | null>(null);
  const [actionError, setActionError] = useState<{ message: string; day: string } | null>(null);
  const [pendingIds, setPendingIds] = useState<string[]>([]);
  const [reread, setReread] = useState<Reread | null>(null);
  const requestedDay = reread?.visit === visit ? reread.day : address;

  // Load the day, and again after each change; a newer read replaces an older one.
  useEffect(() => {
    let cancelled = false;

    async function load() {
      const isQuiet = reread?.visit === visit && reread.isQuiet;
      setIsLoading(true);
      setLoadError(null);
      try {
        const { data, error } = await getMeals(requestedDay ?? undefined);
        if (cancelled) return;
        if (data) {
          setMeals(data);
          // It leaves with the day it happened on.
          setActionError((current) => (current?.day === data.date ? current : null));
        } else {
          const message = mealErrorMessage(error, "We couldn't load your meals.");
          setLoadError({ message, isQuiet });
        }
      } catch {
        if (!cancelled) setLoadError({ message: UNREACHABLE, isQuiet });
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }

    void load();
    return () => {
      cancelled = true;
    };
  }, [requestedDay, visit, reread]);

  useOnReturn((isNewDay) => {
    // Yesterday's list still says today, so no tap may reach it.
    if (isNewDay) setMeals(null);
    setReread({ visit, day: address, isQuiet: true });
  });

  const toggle = async (meal: DayMeal) => {
    if (!meals || pendingIds.includes(meal.id)) return;
    const day = meals.date;
    setPendingIds((current) => [...current, meal.id]);
    setActionError(null);
    try {
      const { error, response } = meal.eaten
        ? await uncheckMeal(meal.id, day)
        : await checkMeal(meal.id, day);
      if (response.ok) {
        // The mark shows at once; the percentages follow with the next read.
        setMeals((current) =>
          current?.date === day
            ? {
                ...current,
                meals: current.meals.map((item) =>
                  item.id === meal.id ? { ...item, eaten: !meal.eaten } : item,
                ),
              }
            : current,
        );
      } else {
        const message = mealErrorMessage(error, `We couldn't update ${meal.title}.`);
        setActionError({ message, day });
      }
      // After an error too: the meal may have been checked or changed on another screen.
      setReread({ visit, day, isQuiet: false });
    } catch {
      setActionError({ message: UNREACHABLE, day });
    } finally {
      setPendingIds((current) => current.filter((id) => id !== meal.id));
    }
  };

  // Until the requested day is read, the meals are another day's.
  const day = requestedDay ?? meals?.today ?? null;
  const isRequestedDay = meals !== null && meals.date === day;

  return {
    // After a failure another day's meals must not stand in for the requested ones.
    meals: loadError && !isRequestedDay ? null : meals,
    day,
    isLoading,
    loadError: loadError && !(loadError.isQuiet && isRequestedDay) ? loadError.message : null,
    actionError: actionError?.message ?? null,
    pendingIds,
    reload: () => setReread({ visit, day: requestedDay, isQuiet: false }),
    toggle,
  };
}
