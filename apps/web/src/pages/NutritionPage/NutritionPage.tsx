import { useState } from "react";
import { useLocation, useSearchParams } from "react-router";

import { AppLayout } from "../../components/layout/AppLayout";
import type { AuthActionResult } from "../../features/auth/AuthContext";
import type { Meal } from "../../features/nutrition/api/mealsApi";
import { MealFormDialog } from "../../features/nutrition/components/MealFormDialog";
import { MealList, OtherMealList } from "../../features/nutrition/components/MealList";
import { useMeals } from "../../features/nutrition/hooks/useMeals";
import { addDays } from "../../lib/calendarTime";

const dayFormat = new Intl.DateTimeFormat("en", {
  weekday: "short",
  month: "short",
  day: "numeric",
  timeZone: "UTC",
});
const dayButtonClassName =
  "grid size-9 place-items-center rounded-lg border border-ink/14 bg-card text-ink-soft transition enabled:hover:bg-well enabled:hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-default disabled:border-ink/7 disabled:text-muted-light";

// The day's meals. The date sits in the address, so a tapped notification opens its own day.
export function NutritionPage({
  onLogout,
}: {
  onLogout: () => Promise<AuthActionResult>;
}) {
  const [searchParams, setSearchParams] = useSearchParams();
  const address = searchParams.get("date");
  const { key: visit } = useLocation();
  const state = useMeals(address, visit);
  // "new" adds a meal; a meal opens its settings.
  const [openMeal, setOpenMeal] = useState<Meal | "new" | null>(null);
  const { meals, day } = state;
  const hasNoMeals = meals !== null && meals.meals.length + meals.other_meals.length === 0;

  // The arrows go by the requested day, so two quick presses move two days.
  const moveBy = (days: number) => {
    if (!meals || !day) return;
    const date = addDays(day, days);
    setSearchParams(date === meals.today ? {} : { date });
  };

  return (
    <AppLayout onLogout={onLogout}>
      <div className="flex flex-1 justify-center px-4 py-6 sm:px-8 sm:py-8 lg:px-[34px] lg:pt-[34px]">
        <div className="flex w-full max-w-[560px] flex-col gap-5">
          <div className="flex items-center gap-2">
            <h1 className="mr-auto text-[32px] font-semibold leading-tight tracking-[-0.02em]">
              Meals
            </h1>
            <button
              type="button"
              className="inline-flex h-9 items-center gap-1 rounded-[9px] border border-ink/14 bg-card px-3.5 text-[13px] font-medium text-ink transition hover:bg-well focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
              onClick={() => setOpenMeal("new")}
            >
              <span aria-hidden="true">+</span>
              Add meal
            </button>
          </div>

          {state.loadError ? (
            <div role="alert" className="rounded-lg bg-danger-soft px-4 py-3 text-danger">
              {state.loadError}
              <button
                type="button"
                className="ml-2 font-medium underline underline-offset-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-danger"
                onClick={() => (address === null ? state.reload() : setSearchParams({}))}
              >
                {address === null ? "Try again" : "Show today"}
              </button>
            </div>
          ) : null}

          {state.actionError ? (
            <p role="alert" className="rounded-lg bg-danger-soft px-4 py-3 text-[13px] text-danger">
              {state.actionError}
            </p>
          ) : null}

          {meals === null && state.isLoading ? (
            <p role="status" className="text-ink-soft">
              Loading meals…
            </p>
          ) : null}

          {hasNoMeals ? (
            <div className="flex flex-col items-center gap-1.5 rounded-xl border border-dashed border-ink/16 px-6 py-10 text-center">
              <p className="text-sm font-medium">No meals yet</p>
              <p className="text-[13px] text-ink-soft">
                Give each meal its time and days once, then check it off as you eat.
              </p>
            </div>
          ) : null}

          {meals && !hasNoMeals ? (
            <>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  aria-label="Previous day"
                  className={dayButtonClassName}
                  onClick={() => moveBy(-1)}
                >
                  <ChevronIcon direction="left" />
                </button>
                <button
                  type="button"
                  aria-label="Next day"
                  disabled={day === null || day >= meals.today}
                  className={dayButtonClassName}
                  onClick={() => moveBy(1)}
                >
                  <ChevronIcon direction="right" />
                </button>
                <p aria-live="polite" className="ml-1 min-w-0 flex-1 truncate text-sm font-medium">
                  {dayLabel(meals.date, meals.today)}
                </p>
                {meals.meals.length > 0 ? (
                  <span className="shrink-0 text-[13px] text-ink-soft tabular-nums">
                    <span className="font-semibold text-ink">
                      {meals.meals.filter((meal) => meal.eaten).length}/{meals.meals.length}
                    </span>{" "}
                    eaten
                  </span>
                ) : null}
              </div>

              {/* Another day's until the requested one is read, so a tap must not check it. */}
              <div
                inert={meals.date !== day}
                className={`flex flex-col gap-5 transition-opacity ${meals.date !== day ? "opacity-50" : ""}`}
              >
                {meals.meals.length > 0 ? (
                  <MealList
                    meals={meals.meals}
                    pendingIds={state.pendingIds}
                    onToggle={(meal) => void state.toggle(meal)}
                    onEdit={setOpenMeal}
                  />
                ) : (
                  <p className="py-4 text-center text-[13px] text-ink-soft">
                    No meals on this day.
                  </p>
                )}

                {meals.last_30 !== null ? (
                  <p className="flex gap-4 text-[13px] text-ink-soft">
                    <Percentage label="Last 7 days" value={meals.last_7} />
                    <Percentage label="Last 30 days" value={meals.last_30} />
                  </p>
                ) : null}

                {meals.other_meals.length > 0 ? (
                  <OtherMealList meals={meals.other_meals} onEdit={setOpenMeal} />
                ) : null}
              </div>
            </>
          ) : null}
        </div>
      </div>

      {openMeal ? (
        <MealFormDialog
          meal={openMeal === "new" ? null : openMeal}
          onDone={() => {
            setOpenMeal(null);
            state.reload();
          }}
          onClose={() => setOpenMeal(null)}
        />
      ) : null}
    </AppLayout>
  );
}

function Percentage({ label, value }: { label: string; value: number | null }) {
  return (
    <span>
      {label}{" "}
      <span className="font-semibold text-ink tabular-nums">
        {value === null ? "–" : `${value}%`}
      </span>
    </span>
  );
}

function dayLabel(date: string, today: string) {
  const day = dayFormat.format(new Date(`${date}T00:00:00Z`));
  if (date === today) return `Today · ${day}`;
  return date === addDays(today, -1) ? `Yesterday · ${day}` : day;
}

function ChevronIcon({ direction }: { direction: "left" | "right" }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 20 20" className="size-3.5" fill="none">
      <path
        d={direction === "left" ? "m12 5-5 5 5 5" : "m8 5 5 5-5 5"}
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="1.8"
      />
    </svg>
  );
}
