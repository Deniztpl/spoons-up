import { CheckIcon } from "../../../components/ui/CheckIcon";
import type { RoutineSlotView } from "../api/routinesApi";
import { slotLabel } from "../routineSlots";

type RoutineEntry = { id: string; title: string; checked: boolean };

type RoutineChecklistProps = {
  slots: RoutineSlotView[];
  pendingIds: string[];
  onToggle: (entry: RoutineEntry) => void;
};

export function RoutineChecklist({ slots, pendingIds, onToggle }: RoutineChecklistProps) {
  return (
    <div className="flex flex-col gap-6">
      {slots.map((slot) => {
        const headingId = `routine-${slot.slot.toLowerCase()}-heading`;
        return (
          <section key={slot.slot} aria-labelledby={headingId} className="flex flex-col gap-2">
            <h2
              id={headingId}
              className="px-1 text-[11px] font-semibold uppercase tracking-[0.09em] text-ink-soft"
            >
              {slotLabel(slot.slot)}
            </h2>
            {slot.items.length === 0 ? (
              <p className="rounded-xl border border-dashed border-ink/16 px-4 py-4 text-[13px] text-ink-soft">
                Nothing here yet.
              </p>
            ) : (
              <ul
                aria-labelledby={headingId}
                className="overflow-hidden rounded-xl border border-ink/10 bg-card shadow-[0_1px_2px_rgb(28_43_33/0.04)]"
              >
                {slot.items.map((item) =>
                  item.sub_items.length === 0 ? (
                    <li key={item.id} className="border-t border-line first:border-t-0">
                      <RoutineCheckRow
                        entry={item}
                        isPending={pendingIds.includes(item.id)}
                        onToggle={onToggle}
                      />
                    </li>
                  ) : (
                    <li key={item.id} className="border-t border-line pb-1.5 first:border-t-0">
                      {/* A parent is done through its sub-items, so it shows its state but
                          takes no tap of its own. */}
                      <div className="flex min-h-11 items-center gap-3 px-4 pt-1.5">
                        <span
                          aria-hidden="true"
                          className={`grid size-[18px] shrink-0 place-items-center rounded-[5px] border-[1.5px] text-white ${
                            item.checked ? "border-accent bg-accent" : "border-ink-soft/50 bg-well"
                          }`}
                        >
                          {item.checked ? <CheckIcon /> : null}
                        </span>
                        <span
                          className={`min-w-0 flex-1 truncate text-sm font-medium ${
                            item.checked ? "text-ink-soft line-through" : "text-ink"
                          }`}
                        >
                          {item.title}
                        </span>
                        <span className="text-[11.5px] text-ink-soft tabular-nums">
                          <span aria-hidden="true">
                            {item.sub_items.filter((sub) => sub.checked).length}/
                            {item.sub_items.length}
                          </span>
                          <span className="sr-only">
                            {item.checked
                              ? "done"
                              : `${item.sub_items.filter((sub) => sub.checked).length} of ${item.sub_items.length} done`}
                          </span>
                        </span>
                      </div>
                      <ul aria-label={`${item.title} sub-items`} className="pl-8">
                        {item.sub_items.map((subItem) => (
                          <li key={subItem.id}>
                            <RoutineCheckRow
                              entry={subItem}
                              isPending={pendingIds.includes(subItem.id)}
                              isSubItem
                              onToggle={onToggle}
                            />
                          </li>
                        ))}
                      </ul>
                    </li>
                  ),
                )}
              </ul>
            )}
          </section>
        );
      })}
    </div>
  );
}

function RoutineCheckRow({
  entry,
  isPending,
  isSubItem = false,
  onToggle,
}: {
  entry: RoutineEntry;
  isPending: boolean;
  isSubItem?: boolean;
  onToggle: (entry: RoutineEntry) => void;
}) {
  return (
    <label
      className={`flex items-center gap-3 px-4 transition hover:bg-well ${
        isSubItem ? "min-h-10 rounded-l-[9px]" : "min-h-12"
      } ${isPending ? "cursor-wait" : "cursor-pointer"}`}
    >
      <input
        type="checkbox"
        checked={entry.checked}
        disabled={isPending}
        className="peer sr-only"
        onChange={() => onToggle(entry)}
      />
      <span
        aria-hidden="true"
        className={`grid shrink-0 place-items-center border-[1.5px] border-ink-soft text-white peer-checked:border-accent peer-checked:bg-accent peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-accent ${
          isSubItem ? "size-[15px] rounded-full" : "size-[18px] rounded-[5px]"
        }`}
      >
        {entry.checked ? <CheckIcon className={isSubItem ? "size-2" : "size-2.5"} /> : null}
      </span>
      <span
        className={`min-w-0 flex-1 truncate ${isSubItem ? "text-[13.5px]" : "text-sm"} ${
          entry.checked ? "text-ink-soft line-through" : "text-ink"
        }`}
      >
        {entry.title}
      </span>
    </label>
  );
}
