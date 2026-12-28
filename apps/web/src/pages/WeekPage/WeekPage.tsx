import { useId, useState } from "react";

import { AppLayout } from "../../components/layout/AppLayout";
import { useAreaLookup } from "../../features/areas/hooks/useAreaLookup";
import type { AuthActionResult } from "../../features/auth/AuthContext";
import { BlockFormDialog } from "../../features/blocks/components/BlockFormDialog";
import { useBlockForm } from "../../features/blocks/hooks/useBlockForm";
import { JournalTaskDialog } from "../../features/journal/components/JournalTaskDialog";
import { OpenStepsDialog } from "../../features/journal/components/OpenStepsDialog";
import { useJournalTaskForm } from "../../features/journal/hooks/useJournalTaskForm";
import { TaskDeleteDialog } from "../../features/tasks/components/TaskDeleteDialog";
import { TaskFormDialog } from "../../features/tasks/components/TaskFormDialog";
import { type NewTaskDefaults, useTaskForm } from "../../features/tasks/hooks/useTaskForm";
import type { WeekTask } from "../../features/week/api/weekApi";
import { LaterTasksDialog } from "../../features/week/components/LaterTasksDialog";
import {
  type NewTaskKind,
  NewTaskKindDialog,
} from "../../features/week/components/NewTaskKindDialog";
import { RepeatScopeDialog } from "../../features/week/components/RepeatScopeDialog";
import { HOUR_HEIGHT, WeekCalendar } from "../../features/week/components/WeekCalendar";
import { GoalDragChip, WeekHoursPanel } from "../../features/week/components/WeekHoursPanel";
import { useCalendarInteraction } from "../../features/week/hooks/useCalendarInteraction";
import {
  LAST_WEEK_OFFSET,
  type TaskPlacement,
  useWeek,
} from "../../features/week/hooks/useWeek";

const weekFormat = new Intl.DateTimeFormat("en", { month: "short", day: "numeric" });
const hoursPanelKey = "spoons-up:week-hours-panel";

export function WeekPage({
  onLogout,
}: {
  onLogout: () => Promise<AuthActionResult>;
}) {
  const weekState = useWeek();
  const areaLookup = useAreaLookup();
  const taskForm = useTaskForm({
    onSaved: weekState.reload,
    onDeleted: weekState.reload,
  });
  const journalForm = useJournalTaskForm({ onSaved: weekState.reload });
  const blockForm = useBlockForm({ onSaved: weekState.reload });
  const [isLaterOpen, setIsLaterOpen] = useState(false);
  // A slot or the add button first asks what to add: a Goal or Journal task, or a block.
  const [newTask, setNewTask] = useState<NewTaskDefaults | null>(null);
  const [confirmingTask, setConfirmingTask] = useState<WeekTask | null>(null);
  const [deletingTask, setDeletingTask] = useState<WeekTask | null>(null);
  // A change to a repeating task waits here until Only this or This and following is chosen.
  const [scopeChoice, setScopeChoice] = useState<
    | { action: "change"; task: WeekTask; placement: TaskPlacement }
    | { action: "delete"; task: WeekTask }
    | null
  >(null);
  const [isHoursOpen, setIsHoursOpen] = useState(initialHoursOpen);
  const hoursPanelId = useId();
  const { week, todayDate } = weekState;

  // A repeating task shows its new place while Week asks how far the change reaches. Resizing
  // one on an elapsed day changes only that task.
  const placeTask = (task: WeekTask, placement: TaskPlacement) => {
    const isElapsedResize =
      todayDate !== null &&
      task.scheduled_date < todayDate &&
      placement.scheduled_date === undefined &&
      placement.start_time === undefined;
    if (task.rule_id === null || isElapsedResize) {
      void weekState.placeTask(task, placement);
      return;
    }
    weekState.previewPlacement(task, placement);
    setScopeChoice({ action: "change", task, placement });
  };

  // The calendar and the hours panel share one pointer interaction: a goal picked up in the
  // panel is dropped on the calendar, which opens the Goal form with that goal chosen.
  const pointer = useCalendarInteraction(
    { onPlace: placeTask, onDraw: setNewTask, onAdd: taskForm.openCreate },
    HOUR_HEIGHT,
  );
  const draggedGoal = pointer.interaction?.kind === "add" ? pointer.interaction : null;

  const requestDelete = (task: WeekTask) => {
    if (task.rule_id === null) {
      setDeletingTask(task);
    } else {
      setScopeChoice({ action: "delete", task });
    }
  };

  const chooseScope = (scope: "task" | "repeat") => {
    if (!scopeChoice) return;
    setScopeChoice(null);
    if (scopeChoice.action === "change") {
      void weekState.placeTask(scopeChoice.task, scopeChoice.placement, scope);
    } else {
      void weekState.removeTask(scopeChoice.task, scope);
    }
  };

  const toggleHours = () => {
    const next = !isHoursOpen;
    setIsHoursOpen(next);
    try {
      localStorage.setItem(hoursPanelKey, next ? "open" : "closed");
    } catch {
      // The panel still toggles; it just will not be remembered.
    }
  };

  const openNewTask = (kind: NewTaskKind) => {
    if (!newTask) return;
    setNewTask(null);
    if (kind === "goal") {
      taskForm.openCreate(newTask);
    } else if (kind === "journal") {
      journalForm.open(newTask);
    } else {
      blockForm.openCreate(newTask);
    }
  };

  const openBlock = (blockId: string) => {
    const block = week?.blocks.find((item) => item.id === blockId);
    if (block) blockForm.openEdit(block);
  };

  // Checking work moves hours between done and planned, a step and its item show each other's
  // progress, and finishing an item takes its open steps off the calendar: read the week again.
  const toggleTask = async (task: WeekTask) => {
    await weekState.toggleTask(task);
    weekState.reload();
  };

  // Finishing an item with open steps asks first.
  const requestToggle = (task: WeekTask) => {
    const openSteps = task.step_progress ? task.step_progress.total - task.step_progress.done : 0;
    if (task.status !== "DONE" && openSteps > 0) {
      setConfirmingTask(task);
      return;
    }
    void toggleTask(task);
  };

  return (
    <AppLayout onLogout={onLogout}>
      {/* From md up the page is exactly the viewport below the header, so the calendar scrolls inside it. */}
      <div className="flex min-w-0 flex-1 flex-col px-4 pt-5 sm:px-6 md:h-[calc(100vh-3.5rem)] md:flex-none md:overflow-hidden lg:px-7 lg:pt-[30px]">
        <header className="mb-4 flex flex-wrap items-center gap-x-3.5 gap-y-3">
          <h1 className="mr-auto text-[32px] font-semibold leading-tight tracking-[-0.02em] sm:mr-0">
            Week
          </h1>

          <div className="order-3 flex w-full items-center justify-between gap-3.5 sm:order-none sm:w-auto sm:justify-start">
            <div className="flex items-center gap-1">
              <button
                type="button"
                aria-label="Previous week"
                disabled={weekState.weekOffset === 0 || !todayDate || weekState.isLoading}
                className="grid size-[30px] place-items-center rounded-lg border border-ink/14 bg-card text-ink-soft transition enabled:hover:bg-well enabled:hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-default disabled:border-ink/7 disabled:text-muted-light"
                onClick={weekState.showPreviousWeek}
              >
                <ChevronIcon direction="left" />
              </button>
              <span className="min-w-[108px] text-center text-sm font-medium tabular-nums">
                {week ? weekLabel(week.days.map((day) => day.date)) : "Loading…"}
              </span>
              <button
                type="button"
                aria-label="Next week"
                disabled={
                  weekState.weekOffset === LAST_WEEK_OFFSET || !todayDate || weekState.isLoading
                }
                className="grid size-[30px] place-items-center rounded-lg border border-ink/14 bg-card text-ink-soft transition enabled:hover:bg-well enabled:hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-default disabled:border-ink/7 disabled:text-muted-light"
                onClick={weekState.showNextWeek}
              >
                <ChevronIcon direction="right" />
              </button>
            </div>

            <button
              type="button"
              disabled={weekState.weekOffset === 0 || weekState.isLoading}
              className="h-8 rounded-lg border border-accent/35 bg-card px-3 text-[12.5px] font-medium text-accent transition enabled:hover:bg-well focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-default disabled:border-ink/8 disabled:text-muted-light"
              onClick={weekState.showCurrentWeek}
            >
              Today
            </button>
          </div>

          <span aria-hidden="true" className="hidden flex-1 sm:block" />

          {week && week.later_tasks.count > 0 ? (
            <button
              type="button"
              aria-label={`${week.later_tasks.count} later ${week.later_tasks.count === 1 ? "task" : "tasks"}`}
              className="inline-flex h-8 items-center gap-[7px] rounded-lg border border-ink/14 bg-card pl-3 pr-2 text-[12.5px] font-medium text-ink-soft transition hover:bg-well hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
              onClick={() => setIsLaterOpen(true)}
            >
              Later
              <span className="grid h-[18px] min-w-[18px] place-items-center rounded-full bg-track px-[5px] text-[11px] font-semibold text-ink tabular-nums">
                {week.later_tasks.count}
              </span>
            </button>
          ) : null}

          <button
            type="button"
            disabled={!todayDate}
            className="inline-flex h-8 items-center gap-1 whitespace-nowrap rounded-lg border border-accent bg-accent px-3.5 text-[13px] font-medium text-white transition hover:border-accent-strong hover:bg-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-not-allowed disabled:opacity-50"
            onClick={() => {
              if (todayDate) setNewTask({ scheduledDate: todayDate });
            }}
          >
            <span aria-hidden="true">+</span>
            Add task
          </button>

          <button
            type="button"
            aria-expanded={isHoursOpen}
            aria-controls={isHoursOpen ? hoursPanelId : undefined}
            className={`h-8 rounded-lg border px-3 text-[12.5px] font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent ${
              isHoursOpen
                ? "border-ink/20 bg-well text-ink"
                : "border-ink/14 bg-card text-ink-soft hover:bg-well hover:text-ink"
            }`}
            onClick={toggleHours}
          >
            Hours
          </button>
        </header>

        {weekState.loadError ? (
          <p role="alert" className="mb-3 rounded-lg bg-danger-soft px-4 py-3 text-danger">
            {weekState.loadError}
          </p>
        ) : null}

        {weekState.actionError ? (
          <p role="alert" className="mb-3 rounded-lg bg-danger-soft px-4 py-3 text-[13px] text-danger">
            {weekState.actionError}
          </p>
        ) : null}

        {week && todayDate ? (
          // On a phone the panel sits above the day list; from md up it is a column on the right.
          <div className="flex min-h-0 flex-1 flex-col md:flex-row">
            <WeekCalendar
              week={week}
              todayDate={todayDate}
              areaByGoalId={areaLookup.areaByGoalId}
              pendingTaskIds={weekState.pendingTaskIds}
              pointer={pointer}
              onCreate={setNewTask}
              onEdit={taskForm.openEdit}
              onToggle={requestToggle}
              onPaste={(task, spot) => void weekState.pasteTask(task, spot)}
              onRequestDelete={requestDelete}
              onEditBlock={openBlock}
            />
            {isHoursOpen ? (
              <WeekHoursPanel
                id={hoursPanelId}
                goals={week.goals}
                areaById={areaLookup.areaById}
                onPressGoal={pointer.pressGoal}
              />
            ) : null}
          </div>
        ) : weekState.isLoading ? (
          <div role="status" className="grid flex-1 place-items-center text-ink-soft">
            Loading week…
          </div>
        ) : null}
      </div>

      {draggedGoal && draggedGoal.target === null ? (
        <GoalDragChip
          title={draggedGoal.goal.title}
          area={areaLookup.areaByGoalId.get(draggedGoal.goal.goalId)}
          x={draggedGoal.x}
          y={draggedGoal.y}
        />
      ) : null}

      {taskForm.draft && todayDate ? (
        <TaskFormDialog
          draft={taskForm.draft}
          dateMode="editable"
          minimumScheduledDate={todayDate}
          areas={taskForm.areas}
          goals={taskForm.goals}
          optionsError={taskForm.optionsError}
          error={taskForm.formError}
          isSaving={taskForm.isSaving}
          isConfirmingDelete={taskForm.isConfirmingDelete}
          onGoalChange={taskForm.setGoalId}
          onTitleChange={taskForm.setTitle}
          onScheduledDateChange={taskForm.setScheduledDate}
          onStartTimeChange={taskForm.setStartTime}
          onDurationChange={taskForm.setDurationMinutes}
          onRepeatChange={taskForm.setRepeating}
          onWeekdayToggle={taskForm.toggleWeekday}
          onSubmit={() => void taskForm.saveTask()}
          onClose={taskForm.closeForm}
          onStartDeleting={taskForm.startDeleting}
          onCancelDeleting={taskForm.cancelDeleting}
          onDelete={() => void taskForm.deleteTask()}
        />
      ) : null}

      {isLaterOpen && week ? (
        <LaterTasksDialog
          tasks={week.later_tasks.items}
          onSelect={(task) => {
            setIsLaterOpen(false);
            taskForm.openEdit(task);
          }}
          onClose={() => setIsLaterOpen(false)}
        />
      ) : null}

      {newTask ? (
        <NewTaskKindDialog
          scheduledDate={newTask.scheduledDate}
          startTime={newTask.startTime}
          durationMinutes={newTask.durationMinutes}
          onChoose={openNewTask}
          onClose={() => setNewTask(null)}
        />
      ) : null}

      {journalForm.draft && todayDate ? (
        <JournalTaskDialog
          draft={journalForm.draft}
          dateMode="editable"
          today={todayDate}
          items={journalForm.items}
          loadError={journalForm.loadError}
          error={journalForm.formError}
          isSaving={journalForm.isSaving}
          onChoose={journalForm.choose}
          onNewTitleChange={journalForm.setNewTitle}
          onScheduledDateChange={journalForm.setScheduledDate}
          onStartTimeChange={journalForm.setStartTime}
          onDurationChange={journalForm.setDurationMinutes}
          onSubmit={() => void journalForm.save()}
          onClose={journalForm.close}
        />
      ) : null}

      {blockForm.draft ? (
        <BlockFormDialog
          draft={blockForm.draft}
          error={blockForm.formError}
          isSaving={blockForm.isSaving}
          isConfirmingDelete={blockForm.isConfirmingDelete}
          onTitleChange={blockForm.setTitle}
          onWeekdayToggle={blockForm.toggleWeekday}
          onStartTimeChange={blockForm.setStartTime}
          onDurationChange={blockForm.setDurationMinutes}
          onNotifyChange={blockForm.setNotify}
          onSubmit={() => void blockForm.save()}
          onClose={blockForm.close}
          onStartDeleting={blockForm.startDeleting}
          onCancelDeleting={blockForm.cancelDeleting}
          onDelete={() => void blockForm.remove()}
        />
      ) : null}

      {scopeChoice ? (
        <RepeatScopeDialog
          title={scopeChoice.task.title}
          action={scopeChoice.action}
          onOnlyThis={() => chooseScope("task")}
          onFollowing={() => chooseScope("repeat")}
          onCancel={() => {
            setScopeChoice(null);
            if (scopeChoice.action === "change") weekState.restoreTask(scopeChoice.task);
          }}
        />
      ) : null}

      {deletingTask ? (
        <TaskDeleteDialog
          title={deletingTask.title}
          isGoalLinked={deletingTask.goal_id !== null}
          stepCount={deletingTask.step_progress?.total ?? 0}
          onCancel={() => setDeletingTask(null)}
          onDelete={() => {
            setDeletingTask(null);
            void weekState.removeTask(deletingTask);
          }}
        />
      ) : null}

      {confirmingTask?.step_progress ? (
        <OpenStepsDialog
          title={confirmingTask.title}
          openCount={confirmingTask.step_progress.total - confirmingTask.step_progress.done}
          onCancel={() => setConfirmingTask(null)}
          onConfirm={() => {
            setConfirmingTask(null);
            void toggleTask(confirmingTask);
          }}
        />
      ) : null}
    </AppLayout>
  );
}

// A remembered choice wins; otherwise the panel is open where the sidebar shows (Tailwind lg).
function initialHoursOpen() {
  try {
    const saved = localStorage.getItem(hoursPanelKey);
    if (saved === "open" || saved === "closed") {
      return saved === "open";
    }
  } catch {
    // Without storage the width decides.
  }
  return window.innerWidth >= 1024;
}

function weekLabel(dates: string[]) {
  const first = dates[0];
  const last = dates.at(-1);
  if (!first || !last) return "";
  return weekFormat.formatRange(localDate(first), localDate(last));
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

function localDate(value: string) {
  return new Date(
    Number(value.slice(0, 4)),
    Number(value.slice(5, 7)) - 1,
    Number(value.slice(8, 10)),
  );
}
