import { useRef, useState } from "react";

import { listActiveAreas, type Area } from "../../areas/api/areasApi";
import { listGoals, type Goal } from "../../goals/api/goalsApi";
import { logTask } from "../api/tasksApi";
import { taskErrorMessage } from "./useTaskForm";

export type QuickLogDraft = {
  goalId: string;
  durationMinutes: number | null;
};

// Quick Log: goal work already done, logged on today with a goal and its hours.
export function useQuickLog({ onLogged }: { onLogged: () => void }) {
  const [draft, setDraft] = useState<QuickLogDraft | null>(null);
  const [areas, setAreas] = useState<Area[] | null>(null);
  const [goals, setGoals] = useState<Goal[] | null>(null);
  const [optionsError, setOptionsError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const formRequest = useRef(0);

  const loadOptions = async (request: number) => {
    try {
      const [areaResult, goalResult] = await Promise.all([listActiveAreas(), listGoals()]);
      if (request !== formRequest.current) {
        return;
      }
      if (!areaResult.data) {
        setOptionsError(taskErrorMessage(areaResult.error, "We couldn't load your areas."));
        return;
      }
      if (!goalResult.data) {
        setOptionsError(taskErrorMessage(goalResult.error, "We couldn't load your goals."));
        return;
      }
      setAreas(areaResult.data.areas);
      setGoals(goalResult.data.goals);
    } catch {
      if (request === formRequest.current) {
        setOptionsError("We couldn't reach Spoons Up. Please try again.");
      }
    }
  };

  const open = () => {
    formRequest.current += 1;
    // An hour to start, as for any new goal work.
    setDraft({ goalId: "", durationMinutes: 60 });
    setAreas(null);
    setGoals(null);
    setOptionsError(null);
    setFormError(null);
    void loadOptions(formRequest.current);
  };

  const closeDraft = () => {
    formRequest.current += 1;
    setDraft(null);
  };

  const save = async () => {
    if (!draft || isSaving || draft.goalId === "" || draft.durationMinutes === null) {
      return;
    }
    setIsSaving(true);
    setFormError(null);
    try {
      const { data, error } = await logTask({
        goal_id: draft.goalId,
        duration_minutes: draft.durationMinutes,
      });
      if (!data) {
        setFormError(taskErrorMessage(error, "We couldn't log this work."));
        return;
      }
      closeDraft();
      onLogged();
    } catch {
      setFormError("We couldn't reach Spoons Up. Please try again.");
    } finally {
      setIsSaving(false);
    }
  };

  return {
    draft,
    areas,
    goals,
    optionsError,
    formError,
    isSaving,
    open,
    close: () => {
      if (!isSaving) {
        closeDraft();
      }
    },
    save,
    setGoalId: (goalId: string) =>
      setDraft((current) => (current ? { ...current, goalId } : current)),
    setDurationMinutes: (durationMinutes: number | null) =>
      setDraft((current) => (current ? { ...current, durationMinutes } : current)),
  };
}
