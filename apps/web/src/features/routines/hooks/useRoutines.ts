import { useEffect, useRef, useState } from "react";

import {
  checkRoutineItem,
  createRoutineItem,
  deleteRoutineItem,
  getRoutines,
  type RoutineSlot,
  type Routines,
  uncheckRoutineItem,
  updateRoutineItem,
  updateRoutineSettings,
} from "../api/routinesApi";

type Change = () => Promise<{ error?: unknown; response: Response }>;

type RoutineEntry = { id: string; title: string };

export function useRoutines() {
  const [routines, setRoutines] = useState<Routines | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [loadCount, setLoadCount] = useState(0);
  const [actionError, setActionError] = useState<string | null>(null);
  const [pendingIds, setPendingIds] = useState<string[]>([]);
  // Callers waiting for the next read to land.
  const reloadWaiters = useRef<(() => void)[]>([]);

  // Load the page, and again after each change; a newer read replaces an older one.
  useEffect(() => {
    let cancelled = false;

    async function loadRoutines() {
      try {
        const { data, error } = await getRoutines();
        if (cancelled) {
          return;
        }
        if (!data) {
          setLoadError(routineErrorMessage(error, "We couldn't load your routines."));
          return;
        }
        setRoutines(data);
        setLoadError(null);
      } catch {
        if (!cancelled) {
          setLoadError("We couldn't reach Spoons Up. Please try again.");
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false);
          const waiters = reloadWaiters.current;
          reloadWaiters.current = [];
          waiters.forEach((resolve) => resolve());
        }
      }
    }

    void loadRoutines();
    return () => {
      cancelled = true;
    };
  }, [loadCount]);

  // Resolves once a read started after this call has landed.
  const reload = () =>
    new Promise<void>((resolve) => {
      reloadWaiters.current.push(() => resolve());
      setLoadCount((count) => count + 1);
    });

  // Sends one change and reads the page again. Resolves to whether the change went through.
  const runChange = async (key: string | null, change: Change, fallback: string) => {
    if (key !== null && pendingIds.includes(key)) {
      return false;
    }
    if (key !== null) {
      setPendingIds((current) => [...current, key]);
    }
    setActionError(null);
    try {
      const { error, response } = await change();
      if (!response.ok) {
        setActionError(routineErrorMessage(error, fallback));
        // The day turned or the item is gone: show the page as it is now.
        if (isStaleDate(error) || errorCode(error) === "not_found") {
          await reload();
        }
        return false;
      }
      await reload();
      return true;
    } catch {
      setActionError("We couldn't reach Spoons Up. Please try again.");
      return false;
    } finally {
      if (key !== null) {
        setPendingIds((current) => current.filter((id) => id !== key));
      }
    }
  };

  const toggle = (entry: RoutineEntry & { checked: boolean }) => {
    if (!routines) {
      return;
    }
    const date = routines.date;
    void runChange(
      entry.id,
      () =>
        entry.checked ? uncheckRoutineItem(entry.id, date) : checkRoutineItem(entry.id, date),
      entry.checked ? `We couldn't uncheck ${entry.title}.` : `We couldn't check ${entry.title}.`,
    );
  };

  const addItem = (title: string, place: { slot: RoutineSlot } | { parentId: string }) =>
    runChange(null, () => createRoutineItem(title, place), `We couldn't add ${title}.`);

  const renameItem = (entry: RoutineEntry, title: string) =>
    runChange(entry.id, () => updateRoutineItem(entry.id, { title }), `We couldn't rename ${entry.title}.`);

  const moveItem = (entry: RoutineEntry, position: number) =>
    runChange(entry.id, () => updateRoutineItem(entry.id, { position }), `We couldn't move ${entry.title}.`);

  const moveItemToSlot = (entry: RoutineEntry, slot: RoutineSlot) =>
    runChange(entry.id, () => updateRoutineItem(entry.id, { slot }), `We couldn't move ${entry.title}.`);

  const deleteItem = (entry: RoutineEntry) =>
    runChange(entry.id, () => deleteRoutineItem(entry.id), `We couldn't delete ${entry.title}.`);

  // Resolves to an error message, or null once the new day start is saved and read back.
  const saveDayStart = async (dayStart: string) => {
    try {
      const { data, error } = await updateRoutineSettings(dayStart);
      if (!data) {
        return routineErrorMessage(error, "We couldn't save the day start.");
      }
      await reload();
      return null;
    } catch {
      return "We couldn't reach Spoons Up. Please try again.";
    }
  };

  return {
    routines,
    isLoading,
    loadError,
    actionError,
    pendingIds,
    toggle,
    addItem,
    renameItem,
    moveItem,
    moveItemToSlot,
    deleteItem,
    saveDayStart,
  };
}

function errorCode(error: unknown) {
  return typeof error === "object" && error !== null ? (error as { code?: unknown }).code : undefined;
}

function isStaleDate(error: unknown) {
  if (errorCode(error) !== "validation_error") {
    return false;
  }
  const fields = (error as { fields?: Record<string, unknown> }).fields;
  return typeof fields?.date === "string";
}

export function routineErrorMessage(error: unknown, fallback: string) {
  if (isStaleDate(error)) {
    return "A new day has started, so your list was refreshed.";
  }
  if (errorCode(error) === "not_found") {
    return "This item no longer exists. Your list was refreshed.";
  }
  if (typeof error !== "object" || error === null) {
    return fallback;
  }
  const value = error as { code?: unknown; message?: unknown; fields?: Record<string, unknown> };
  if (value.code === "validation_error") {
    const fieldMessage = Object.values(value.fields ?? {}).find(
      (message) => typeof message === "string",
    );
    if (typeof fieldMessage === "string") {
      return fieldMessage;
    }
  }
  return typeof value.message === "string" ? value.message : fallback;
}
