import { useState } from "react";

import { weekdayForDate } from "../../../lib/calendarTime";
import { type Block, createBlock, deleteBlock, updateBlock } from "../api/blocksApi";

export type BlockDraft = {
  // The block being edited; null for a new one.
  block: Block | null;
  title: string;
  byweekday: number[];
  startTime: string;
  durationMinutes: number;
  notify: boolean;
};

type NewBlockDefaults = {
  scheduledDate: string;
  startTime?: string;
  durationMinutes?: number;
};

export function isBlockDraftComplete(draft: BlockDraft) {
  return draft.title.trim() !== "" && draft.byweekday.length > 0 && draft.startTime !== "";
}

// Create, edit and delete a block from Week.
export function useBlockForm({ onSaved }: { onSaved: () => void }) {
  const [draft, setDraft] = useState<BlockDraft | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [isConfirmingDelete, setIsConfirmingDelete] = useState(false);

  const open = (next: BlockDraft) => {
    setDraft(next);
    setFormError(null);
    setIsConfirmingDelete(false);
  };

  const change = (changes: Partial<BlockDraft>) =>
    setDraft((current) => (current ? { ...current, ...changes } : current));

  // Sends one write; the form closes when it goes through and stays with the error when not.
  const send = async (
    write: () => Promise<{ error?: unknown; response: Response }>,
    fallback: string,
  ) => {
    if (isSaving) {
      return;
    }
    setIsSaving(true);
    setFormError(null);
    try {
      const { error, response } = await write();
      if (!response.ok) {
        setFormError(blockErrorMessage(error, fallback));
        return;
      }
      setDraft(null);
      onSaved();
    } catch {
      setFormError("We couldn't reach Spoons Up. Please try again.");
    } finally {
      setIsSaving(false);
    }
  };

  const save = async () => {
    if (!draft || !isBlockDraftComplete(draft)) {
      return;
    }
    const { block } = draft;
    const fields = {
      title: draft.title.trim(),
      byweekday: draft.byweekday,
      start_time: draft.startTime,
      duration_minutes: draft.durationMinutes,
      notify: draft.notify,
    };
    await send(
      () => (block ? updateBlock(block.id, fields) : createBlock(fields)),
      "We couldn't save this block.",
    );
  };

  const remove = async () => {
    const block = draft?.block;
    if (block) {
      await send(() => deleteBlock(block.id), "We couldn't delete this block.");
    }
  };

  return {
    draft,
    formError,
    isSaving,
    isConfirmingDelete,
    openCreate: ({ scheduledDate, startTime = "", durationMinutes = 60 }: NewBlockDefaults) =>
      open({
        block: null,
        title: "",
        byweekday: [weekdayForDate(scheduledDate)],
        startTime,
        durationMinutes,
        notify: true,
      }),
    openEdit: (block: Block) =>
      open({
        block,
        title: block.title,
        byweekday: block.byweekday,
        startTime: block.start_time,
        durationMinutes: block.duration_minutes,
        notify: block.notify,
      }),
    close: () => {
      if (!isSaving) {
        setDraft(null);
      }
    },
    setTitle: (title: string) => change({ title }),
    toggleWeekday: (weekday: number) =>
      setDraft((current) =>
        current
          ? {
              ...current,
              byweekday: current.byweekday.includes(weekday)
                ? current.byweekday.filter((value) => value !== weekday)
                : [...current.byweekday, weekday].sort((left, right) => left - right),
            }
          : current,
      ),
    setStartTime: (startTime: string) => change({ startTime }),
    setDurationMinutes: (durationMinutes: number) => change({ durationMinutes }),
    setNotify: (notify: boolean) => change({ notify }),
    startDeleting: () => setIsConfirmingDelete(true),
    cancelDeleting: () => setIsConfirmingDelete(false),
    save,
    remove,
  };
}

function blockErrorMessage(error: unknown, fallback: string) {
  if (typeof error !== "object" || error === null) {
    return fallback;
  }
  const value = error as { code?: unknown; message?: unknown; fields?: Record<string, unknown> };
  if (value.code === "not_found") {
    return "This block no longer exists. Reload to see the latest week.";
  }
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
