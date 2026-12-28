// ISO weekdays: 1 is Monday, 7 is Sunday.
const weekdays = [
  { value: 1, letter: "M", name: "Monday" },
  { value: 2, letter: "T", name: "Tuesday" },
  { value: 3, letter: "W", name: "Wednesday" },
  { value: 4, letter: "T", name: "Thursday" },
  { value: 5, letter: "F", name: "Friday" },
  { value: 6, letter: "S", name: "Saturday" },
  { value: 7, letter: "S", name: "Sunday" },
];

export function WeekdayPicker({
  selected,
  requiredWeekday,
  onToggle,
}: {
  selected: number[];
  requiredWeekday?: number;
  onToggle: (weekday: number) => void;
}) {
  return (
    <div className="grid grid-cols-7 gap-1">
      {weekdays.map((day) => {
        const isRequired = day.value === requiredWeekday;
        const isSelected = selected.includes(day.value);
        return (
          <button
            key={day.value}
            type="button"
            aria-label={isRequired ? `${day.name}, task date` : day.name}
            aria-pressed={isSelected}
            disabled={isRequired}
            className={`h-8 rounded-[7px] border text-[11.5px] font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent ${
              isSelected
                ? "border-accent bg-accent text-white"
                : "border-ink/12 bg-card text-ink-soft hover:text-ink"
            } disabled:cursor-default`}
            onClick={() => onToggle(day.value)}
          >
            {day.letter}
          </button>
        );
      })}
    </div>
  );
}
