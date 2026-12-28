import { useEffect, useState } from "react";

import {
  getNotifications,
  type NotificationChanges,
  type Notifications,
  sendTestNotification,
  updateNotifications,
} from "../api/notificationsApi";

const UNREACHABLE = "We couldn't reach Spoons Up. Please try again.";

// The signed-in user's phone notifications, read when the dialog opens.
export function useNotifications() {
  const [notifications, setNotifications] = useState<Notifications | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [isTestSent, setIsTestSent] = useState(false);
  // The lead being saved, shown at once; undefined while none is.
  const [savingMinutes, setSavingMinutes] = useState<number | null>();

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        const { data, error: loadError } = await getNotifications();
        if (cancelled) return;
        if (data) {
          setNotifications(data);
        } else {
          setError(errorMessage(loadError, "We couldn't load your notifications."));
        }
      } catch {
        if (!cancelled) setError(UNREACHABLE);
      }
    }

    void load();
    return () => {
      cancelled = true;
    };
  }, []);

  const run = async (request: () => Promise<string | null>) => {
    if (isSaving) return;
    setIsSaving(true);
    setError(null);
    setIsTestSent(false);
    try {
      setError(await request());
    } catch {
      setError(UNREACHABLE);
    } finally {
      setIsSaving(false);
    }
  };

  const change = (changes: NotificationChanges) =>
    run(async () => {
      const { data, error: saveError } = await updateNotifications(changes);
      if (!data) {
        return errorMessage(saveError, "We couldn't save your notifications.");
      }
      setNotifications(data);
      return null;
    });

  const setTaskReminderMinutes = async (minutes: number | null) => {
    if (isSaving) return;
    setSavingMinutes(minutes);
    await change({ task_reminder_minutes: minutes });
    setSavingMinutes(undefined);
  };

  return {
    notifications,
    error,
    isSaving,
    isTestSent,
    taskReminderMinutes:
      savingMinutes === undefined ? notifications?.task_reminder_minutes : savingMinutes,
    // A tapped notification opens this address.
    turnOn: () => change({ enabled: true, app_url: window.location.origin }),
    turnOff: () => change({ enabled: false }),
    setTaskReminderMinutes,
    sendTest: () =>
      run(async () => {
        const { response, error: sendError } = await sendTestNotification();
        if (!response.ok) {
          return errorMessage(sendError, "We couldn't send a test.");
        }
        setIsTestSent(true);
        return null;
      }),
  };
}

function errorMessage(error: unknown, fallback: string) {
  if (typeof error !== "object" || error === null) {
    return fallback;
  }
  const value = error as { code?: unknown; message?: unknown };
  if (value.code === "notifications_unavailable") {
    return "ntfy didn't take the message. Try again in a few minutes.";
  }
  return typeof value.message === "string" ? value.message : fallback;
}
