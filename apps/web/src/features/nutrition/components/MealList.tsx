import { CheckIcon } from "../../../components/ui/CheckIcon";
import { weekdaysLabel } from "../../../lib/calendarTime";
import type { DayMeal, Meal } from "../api/mealsApi";

// The day's meals: a tap checks one off, and the pencil opens its settings.
export function MealList({
  meals,
  pendingIds,
  onToggle,
  onEdit,
}: {
  meals: DayMeal[];
  pendingIds: string[];
  onToggle: (meal: DayMeal) => void;
  onEdit: (meal: DayMeal) => void;
}) {
  return (
    <ul
      aria-label="Meals of the day"
      className="divide-y divide-ink/8 overflow-hidden rounded-xl border border-ink/10 bg-card shadow-[0_1px_2px_rgb(28_43_33/0.04)]"
    >
      {meals.map((meal) => {
        const isPending = pendingIds.includes(meal.id);
        return (
          <li key={meal.id} className="flex items-center pr-2">
            <label
              className={`flex min-h-12 min-w-0 flex-1 items-center gap-3 px-4 transition hover:bg-well ${
                isPending ? "cursor-wait" : "cursor-pointer"
              }`}
            >
              <input
                type="checkbox"
                checked={meal.eaten}
                disabled={isPending}
                className="peer sr-only"
                onChange={() => onToggle(meal)}
              />
              <span
                aria-hidden="true"
                className="grid size-[18px] shrink-0 place-items-center rounded-[5px] border-[1.5px] border-ink-soft text-white peer-checked:border-accent peer-checked:bg-accent peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-accent"
              >
                {meal.eaten ? <CheckIcon className="size-2.5" /> : null}
              </span>
              <span
                className={`min-w-0 flex-1 truncate text-sm ${
                  meal.eaten ? "text-ink-soft line-through" : "text-ink"
                }`}
              >
                {meal.title}
              </span>
              <span className="shrink-0 text-[12px] text-ink-soft tabular-nums">
                {meal.start_time}
              </span>
            </label>
            <EditMealButton meal={meal} onEdit={onEdit} />
          </li>
        );
      })}
    </ul>
  );
}

// Meals the shown day does not ask for, listed so they can still be edited.
export function OtherMealList({ meals, onEdit }: { meals: Meal[]; onEdit: (meal: Meal) => void }) {
  return (
    <section aria-labelledby="other-meals-heading" className="flex flex-col gap-1.5">
      <h2
        id="other-meals-heading"
        className="text-[10px] font-semibold uppercase tracking-[0.09em] text-ink-soft"
      >
        Not on this day
      </h2>
      <ul className="flex flex-col">
        {meals.map((meal) => (
          <li key={meal.id} className="flex min-h-10 items-center gap-3 pl-4 pr-2 text-ink-soft">
            <span className="min-w-0 flex-1 truncate text-[13.5px]">{meal.title}</span>
            <span className="shrink-0 text-[12px] tabular-nums">
              {weekdaysLabel(meal.byweekday)} · {meal.start_time}
            </span>
            <EditMealButton meal={meal} onEdit={onEdit} />
          </li>
        ))}
      </ul>
    </section>
  );
}

function EditMealButton<T extends Meal>({ meal, onEdit }: { meal: T; onEdit: (meal: T) => void }) {
  return (
    <button
      type="button"
      aria-label={`Edit ${meal.title}`}
      className="grid size-9 shrink-0 place-items-center rounded-lg text-ink-soft transition hover:bg-well hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
      onClick={() => onEdit(meal)}
    >
      <svg aria-hidden="true" viewBox="0 0 20 20" className="size-4" fill="none">
        <path
          d="m4.5 15.5.7-3 7.6-7.6a1.4 1.4 0 0 1 2 0l.3.3a1.4 1.4 0 0 1 0 2l-7.6 7.6-3 .7Z"
          stroke="currentColor"
          strokeLinejoin="round"
          strokeWidth="1.5"
        />
      </svg>
    </button>
  );
}
