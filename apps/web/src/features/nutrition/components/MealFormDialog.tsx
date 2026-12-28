import { useState } from "react";

import { FixedTimeFormDialog, SwitchField } from "../../../components/ui/FixedTimeFormDialog";
import { createMeal, deleteMeal, type Meal, updateMeal } from "../api/mealsApi";

const newMealTime = {
  title: "",
  byweekday: [1, 2, 3, 4, 5, 6, 7],
  startTime: "",
  durationMinutes: 30,
  notify: true,
};

type MealFormDialogProps = {
  // Null adds a new meal.
  meal: Meal | null;
  onDone: () => void;
  onClose: () => void;
};

export function MealFormDialog({ meal, onDone, onClose }: MealFormDialogProps) {
  const [isOnCalendar, setIsOnCalendar] = useState(meal?.show_on_calendar ?? true);

  return (
    <FixedTimeFormDialog
      noun="meal"
      hint="Set once, checked off each day."
      titlePlaceholder="e.g. Lunch"
      deleteHint="The days you checked it off go with it."
      initial={
        meal
          ? {
              title: meal.title,
              byweekday: meal.byweekday,
              startTime: meal.start_time,
              durationMinutes: meal.duration_minutes,
              notify: meal.notify,
            }
          : newMealTime
      }
      onSave={({ title, byweekday, startTime, durationMinutes, notify }) => {
        const fields = {
          title,
          byweekday,
          start_time: startTime,
          duration_minutes: durationMinutes,
          notify,
          show_on_calendar: isOnCalendar,
        };
        return meal ? updateMeal(meal.id, fields) : createMeal(fields);
      }}
      onDelete={meal ? () => deleteMeal(meal.id) : undefined}
      onDone={onDone}
      onClose={onClose}
    >
      <SwitchField label="Show on the calendar" isOn={isOnCalendar} onChange={setIsOnCalendar} />
    </FixedTimeFormDialog>
  );
}
