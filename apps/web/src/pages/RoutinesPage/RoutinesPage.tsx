import { useState } from "react";

import { AppLayout } from "../../components/layout/AppLayout";
import type { AuthActionResult } from "../../features/auth/AuthContext";
import { RoutineChecklist } from "../../features/routines/components/RoutineChecklist";
import { RoutineEditor } from "../../features/routines/components/RoutineEditor/RoutineEditor";
import { RoutineSettingsDialog } from "../../features/routines/components/RoutineSettingsDialog";
import { RoutineStatsPanel } from "../../features/routines/components/RoutineStatsPanel";
import { useRoutines } from "../../features/routines/hooks/useRoutines";
import { slotLabel, visibleSlots } from "../../features/routines/routineSlots";

export function RoutinesPage({
  onLogout,
}: {
  onLogout: () => Promise<AuthActionResult>;
}) {
  const state = useRoutines();
  const { routines } = state;
  const [isEditing, setIsEditing] = useState(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const shownSlots = routines ? visibleSlots(routines.slots) : [];
  const isEmpty = routines !== null && routines.slots.every((slot) => slot.items.length === 0);

  return (
    <AppLayout onLogout={onLogout}>
      <div className="flex flex-1 justify-center px-4 py-6 sm:px-8 sm:py-8 lg:px-[34px] lg:pt-[34px]">
        <div className="flex w-full max-w-[560px] flex-col gap-5">
          <div className="flex flex-col gap-1.5">
            <div className="flex items-center gap-2">
              <h1 className="mr-auto text-[32px] font-semibold leading-tight tracking-[-0.02em]">
                Routines
              </h1>
              <button
                type="button"
                aria-label="Routine settings"
                disabled={!routines}
                className="grid size-9 place-items-center rounded-[9px] border border-ink/14 bg-card text-accent transition hover:bg-well focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:opacity-50"
                onClick={() => setIsSettingsOpen(true)}
              >
                <SettingsIcon />
              </button>
              <button
                type="button"
                aria-pressed={isEditing}
                disabled={!routines}
                className={`rounded-[9px] px-3.5 py-2 text-[13px] font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:opacity-50 ${
                  isEditing
                    ? "bg-accent text-white hover:bg-accent-strong"
                    : "border border-ink/14 bg-card text-ink hover:bg-well"
                }`}
                onClick={() => setIsEditing((editing) => !editing)}
              >
                {isEditing ? "Done" : "Edit"}
              </button>
            </div>
            {routines && !isEditing && !isEmpty ? (
              <p className="text-[13px] text-ink-soft tabular-nums">
                {shownSlots.map((slot, index) => (
                  <span key={slot.slot}>
                    {index > 0 ? <span aria-hidden="true"> · </span> : null}
                    {slotLabel(slot.slot)}{" "}
                    <span className="font-semibold text-ink">
                      {slot.done}/{slot.total}
                    </span>
                  </span>
                ))}
              </p>
            ) : null}
          </div>

          {state.isLoading ? (
            <p role="status" className="text-ink-soft">
              Loading routines…
            </p>
          ) : null}

          {state.loadError ? (
            <p role="alert" className="rounded-lg bg-danger-soft px-4 py-3 text-danger">
              {state.loadError}
            </p>
          ) : null}

          {state.actionError ? (
            <p role="alert" className="rounded-lg bg-danger-soft px-4 py-3 text-[13px] text-danger">
              {state.actionError}
            </p>
          ) : null}

          {routines && isEditing ? (
            <RoutineEditor
              slots={routines.slots}
              pendingIds={state.pendingIds}
              onAdd={state.addItem}
              onRename={state.renameItem}
              onMove={state.moveItem}
              onMoveToSlot={state.moveItemToSlot}
              onDelete={state.deleteItem}
            />
          ) : null}

          {routines && !isEditing && isEmpty ? (
            <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-ink/16 px-6 py-10 text-center">
              <p className="text-[13px] text-ink-soft">No routine items yet.</p>
              <button
                type="button"
                className="rounded-[9px] bg-accent px-3.5 py-2 text-[13px] font-medium text-white transition hover:bg-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
                onClick={() => setIsEditing(true)}
              >
                Add items
              </button>
            </div>
          ) : null}

          {routines && !isEditing && !isEmpty ? (
            <>
              <RoutineChecklist
                slots={shownSlots}
                pendingIds={state.pendingIds}
                onToggle={state.toggle}
              />
              <RoutineStatsPanel stats={routines.stats} />
            </>
          ) : null}
        </div>
      </div>

      {isSettingsOpen && routines ? (
        <RoutineSettingsDialog
          dayStart={routines.day_start}
          onSave={state.saveDayStart}
          onClose={() => setIsSettingsOpen(false)}
        />
      ) : null}
    </AppLayout>
  );
}

function SettingsIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="size-[18px]" fill="none">
      <circle cx="12" cy="12" r="2.6" stroke="currentColor" strokeWidth="1.6" />
      <circle cx="12" cy="12" r="6.2" stroke="currentColor" strokeWidth="1.6" />
      <path
        d="M12 3.4v2.4M12 18.2v2.4M3.4 12h2.4M18.2 12h2.4M5.9 5.9l1.7 1.7M16.4 16.4l1.7 1.7M5.9 18.1l1.7-1.7M16.4 7.6l1.7-1.7"
        stroke="currentColor"
        strokeLinecap="round"
        strokeWidth="1.6"
      />
    </svg>
  );
}
