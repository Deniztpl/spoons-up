import { type ReactNode, useEffect, useId, useRef, useState } from "react";

import { CloseIcon } from "../../../components/ui/CloseIcon";
import { ModalDialog } from "../../../components/ui/ModalDialog";
import { useNotifications } from "../hooks/useNotifications";

const NTFY_APP_URL = "https://docs.ntfy.sh/subscribe/phone/";
const OFF = "off";
const reminderOptions = [
  { value: "0", label: "At the start" },
  { value: "5", label: "5 minutes before" },
  { value: "10", label: "10 minutes before" },
  { value: "15", label: "15 minutes before" },
  { value: "30", label: "30 minutes before" },
  { value: "60", label: "1 hour before" },
  { value: OFF, label: "No reminder for tasks" },
];
const secondaryButtonClassName =
  "rounded-[9px] border border-ink/14 bg-card px-3.5 py-2 text-[13px] font-medium text-ink transition hover:bg-well focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent aria-disabled:cursor-wait aria-disabled:opacity-60";

// Phone notifications: turning them on, subscribing the phone through ntfy and the task reminder.
// While one change is saved the controls ignore the next, but stay enabled: a disabled one loses
// the focus, and Escape would no longer reach the dialog.
export function NotificationsDialog({ onClose }: { onClose: () => void }) {
  const headingId = useId();
  const reminderId = useId();
  const closeButtonRef = useRef<HTMLButtonElement>(null);
  const state = useNotifications();
  const { notifications, isSaving } = state;
  const isEnabled = notifications?.enabled;

  // Turning them on or off takes the pressed button away; keep the focus in the dialog.
  useEffect(() => {
    if (document.activeElement === document.body) {
      closeButtonRef.current?.focus();
    }
  }, [isEnabled]);

  return (
    <ModalDialog labelledBy={headingId} initialFocusRef={closeButtonRef} onClose={onClose}>
      <div className="flex items-start gap-2.5">
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <h2 id={headingId} className="text-lg font-semibold">
            Notifications
          </h2>
          <p className="text-[13px] text-ink-soft">
            Before a timed task, and when a block or a meal starts.
          </p>
        </div>
        <button
          ref={closeButtonRef}
          type="button"
          aria-label="Close"
          className="grid size-[30px] place-items-center rounded-lg text-ink-soft transition hover:bg-well hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
          onClick={onClose}
        >
          <CloseIcon className="size-[18px]" />
        </button>
      </div>

      {notifications === null && !state.error ? (
        <p role="status" className="text-[13px] text-ink-soft">
          Loading notifications…
        </p>
      ) : null}

      {notifications && !notifications.enabled ? (
        <div className="flex flex-col items-start gap-3">
          {notifications.has_failed ? (
            <Problem>
              ntfy didn't answer, so reminders it already has may still arrive. Spoons Up tries
              again every hour.
            </Problem>
          ) : null}
          <p className="text-[13px] leading-[1.5] text-ink-soft">
            They reach your phone through ntfy, a free app.
          </p>
          <button
            type="button"
            aria-disabled={isSaving}
            className="rounded-[9px] bg-accent px-4 py-[9px] text-[13px] font-medium text-white transition hover:bg-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent aria-disabled:cursor-wait aria-disabled:opacity-60"
            onClick={() => void state.turnOn()}
          >
            {isSaving ? "Turning on…" : "Turn on"}
          </button>
        </div>
      ) : null}

      {notifications?.enabled ? (
        <>
          {notifications.has_failed ? (
            <Problem>ntfy didn't take every reminder. Spoons Up tries again every hour.</Problem>
          ) : null}

          <ol className="flex flex-col gap-3 text-[13px] leading-[1.5]">
            <Step number={1}>
              Install the{" "}
              <a
                href={NTFY_APP_URL}
                target="_blank"
                rel="noreferrer"
                className="font-medium text-accent underline underline-offset-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
              >
                ntfy app
              </a>{" "}
              on your phone.
            </Step>
            <Step number={2}>
              <span>On that phone, tap the button, or add the topic in the app.</span>
              <span className="mt-1.5 flex flex-wrap items-center gap-2">
                <a
                  href={notifications.subscribe_url ?? undefined}
                  className="rounded-[9px] bg-accent px-3.5 py-2 text-[13px] font-medium text-white transition hover:bg-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
                >
                  Subscribe in ntfy
                </a>
                <CopyTopic topic={notifications.topic ?? ""} />
              </span>
            </Step>
            <Step number={3}>
              In the ntfy settings, turn on “Keep alerting for highest priority” to have tasks and
              blocks ring until you dismiss them. If notifications come late, enable instant
              delivery for the topic.
            </Step>
          </ol>

          <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
            <button
              type="button"
              aria-disabled={isSaving}
              className={secondaryButtonClassName}
              onClick={() => void state.sendTest()}
            >
              Send a test
            </button>
            {state.isTestSent ? (
              <p role="status" className="text-[13px] text-ink-soft">
                Sent. It should arrive within seconds.
              </p>
            ) : null}
          </div>

          <div className="flex flex-col gap-1.5">
            <label
              htmlFor={reminderId}
              className="text-[10px] font-semibold uppercase tracking-[0.09em] text-ink-soft"
            >
              Task reminder
            </label>
            <select
              id={reminderId}
              value={state.taskReminderMinutes ?? OFF}
              aria-disabled={isSaving}
              className="h-10 w-full rounded-lg border border-ink/14 bg-card px-[11px] text-sm text-ink outline-none transition focus:border-accent focus:ring-3 focus:ring-accent/15 aria-disabled:cursor-wait"
              onChange={(event) =>
                void state.setTaskReminderMinutes(
                  event.target.value === OFF ? null : Number(event.target.value),
                )
              }
            >
              {reminderOptions.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>
        </>
      ) : null}

      {state.error ? (
        <p role="alert" className="text-[13px] text-danger">
          {state.error}
        </p>
      ) : null}

      {notifications?.enabled ? (
        <button
          type="button"
          aria-disabled={isSaving}
          className="-ml-1.5 self-start rounded-lg px-1.5 py-2 text-[13px] font-medium text-danger transition hover:bg-danger-soft focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-danger aria-disabled:cursor-wait aria-disabled:opacity-60"
          onClick={() => void state.turnOff()}
        >
          Turn off
        </button>
      ) : null}
    </ModalDialog>
  );
}

function Problem({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="rounded-lg bg-danger-soft px-3.5 py-2.5 text-[13px] text-danger">
      {children}
    </p>
  );
}

function Step({ number, children }: { number: number; children: ReactNode }) {
  return (
    <li className="flex gap-2.5">
      <span
        aria-hidden="true"
        className="grid size-5 shrink-0 place-items-center rounded-full bg-well text-[11px] font-semibold text-ink-soft tabular-nums"
      >
        {number}
      </span>
      <span className="flex min-w-0 flex-1 flex-col">
        <span>{children}</span>
      </span>
    </li>
  );
}

// The topic is all another device needs. Whoever has it can read the notifications.
function CopyTopic({ topic }: { topic: string }) {
  const topicRef = useRef<HTMLElement>(null);
  const [isCopied, setIsCopied] = useState(false);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(topic);
      setIsCopied(true);
    } catch {
      // Without the clipboard, leave the topic selected to be copied by hand.
      if (topicRef.current) window.getSelection()?.selectAllChildren(topicRef.current);
    }
  };

  return (
    <span className="flex min-w-0 max-w-full items-center rounded-[9px] border border-ink/14 bg-card pl-3 text-ink-soft">
      <code ref={topicRef} className="min-w-0 select-all truncate font-mono text-[11px]">
        {topic}
      </code>
      <button
        type="button"
        aria-label="Copy topic"
        className="shrink-0 rounded-[9px] px-3 py-2 text-[12px] font-medium transition hover:bg-well hover:text-ink focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-accent"
        onClick={() => void copy()}
      >
        {isCopied ? "Copied" : "Copy"}
      </button>
    </span>
  );
}
