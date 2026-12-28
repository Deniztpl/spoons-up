import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";

import { AppLayout } from "../../../components/layout/AppLayout";

const TOPIC = "spoons-up-0123456789abcdef";

function settings(changes: Record<string, unknown> = {}) {
  return {
    enabled: true,
    topic: TOPIC,
    subscribe_url: `ntfy://ntfy.sh/${TOPIC}?display=Spoons%20Up`,
    task_reminder_minutes: 5 as number | null,
    has_failed: false,
    ...changes,
  };
}

// Answers the notification requests from one stored state and records every write.
function stubApi(initial: Record<string, unknown>, testStatus = 204) {
  let stored = settings(initial);
  const writes: Array<{ method: string; path: string; body: unknown }> = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname;
      if (path === "/api/v1/notifications/test") {
        writes.push({ method: request.method, path, body: null });
        return testStatus === 204
          ? new Response(null, { status: 204 })
          : Response.json(
              { code: "notifications_unavailable", message: "Not taken" },
              { status: testStatus },
            );
      }
      if (path === "/api/v1/notifications") {
        if (request.method === "PATCH") {
          const body = (await request.json()) as Record<string, unknown>;
          writes.push({ method: request.method, path, body });
          // The server gives the topic out with the first write.
          const { topic, subscribe_url } = settings();
          stored = { ...stored, ...body, topic, subscribe_url };
        }
        return Response.json(stored);
      }
      throw new Error(`Unexpected request: ${request.method} ${path}`);
    }),
  );
  return writes;
}

async function openDialog() {
  const user = userEvent.setup();
  render(
    <MemoryRouter>
      <AppLayout onLogout={async () => ({ ok: true as const })}>Page</AppLayout>
    </MemoryRouter>,
  );
  await user.click(screen.getByRole("button", { name: "Notifications" }));
  return { user, dialog: screen.getByRole("dialog", { name: "Notifications" }) };
}

describe("Notifications dialog", () => {
  it("turns notifications on from the header and shows how to subscribe the phone", async () => {
    const writes = stubApi({ enabled: false, topic: null, subscribe_url: null });
    const { user, dialog } = await openDialog();

    await user.click(await within(dialog).findByRole("button", { name: "Turn on" }));

    expect(await within(dialog).findByRole("link", { name: "Subscribe in ntfy" })).toHaveAttribute(
      "href",
      `ntfy://ntfy.sh/${TOPIC}?display=Spoons%20Up`,
    );
    expect(within(dialog).getByText(TOPIC)).toBeInTheDocument();
    expect(within(dialog).getByLabelText("Task reminder")).toHaveValue("5");
    // A tapped notification opens the address the app is used at.
    expect(writes).toEqual([
      {
        method: "PATCH",
        path: "/api/v1/notifications",
        body: { enabled: true, app_url: window.location.origin },
      },
    ]);

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Notifications" })).toHaveFocus();
  });

  it("changes the task reminder, turns it off and turns notifications off", async () => {
    const writes = stubApi({});
    const { user, dialog } = await openDialog();
    const reminder = await within(dialog).findByLabelText("Task reminder");
    const saved = () =>
      waitFor(() => expect(reminder).toHaveAttribute("aria-disabled", "false"));

    await user.selectOptions(reminder, "15 minutes before");
    // Shown while it is saved, and the control keeps the focus.
    expect(reminder).toHaveValue("15");
    expect(reminder).toBeEnabled();
    await saved();
    expect(reminder).toHaveValue("15");
    await user.selectOptions(reminder, "No reminder for tasks");
    await saved();
    expect(reminder).toHaveValue("off");

    await user.click(within(dialog).getByRole("button", { name: "Turn off" }));
    expect(await within(dialog).findByRole("button", { name: "Turn on" })).toBeInTheDocument();
    expect(writes.map((write) => write.body)).toEqual([
      { task_reminder_minutes: 15 },
      { task_reminder_minutes: null },
      { enabled: false },
    ]);
  });

  it("sends a test and says when it is on its way", async () => {
    const writes = stubApi({});
    const { user, dialog } = await openDialog();

    await user.click(await within(dialog).findByRole("button", { name: "Send a test" }));

    expect(await within(dialog).findByRole("status")).toHaveTextContent(
      "Sent. It should arrive within seconds.",
    );
    expect(writes).toEqual([
      { method: "POST", path: "/api/v1/notifications/test", body: null },
    ]);
  });

  it("says when ntfy refuses a test or some reminders", async () => {
    stubApi({ has_failed: true }, 503);
    const { user, dialog } = await openDialog();

    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "ntfy didn't take every reminder. Spoons Up tries again every hour.",
    );
    await user.click(within(dialog).getByRole("button", { name: "Send a test" }));

    expect(
      await within(dialog).findByText("ntfy didn't take the message. Try again in a few minutes."),
    ).toBeInTheDocument();
  });

  it("goes back to the saved task reminder when a new one is not taken", async () => {
    stubApi({});
    const { user, dialog } = await openDialog();
    const reminder = await within(dialog).findByLabelText("Task reminder");
    vi.mocked(fetch).mockRejectedValueOnce(new TypeError("offline"));

    await user.selectOptions(reminder, "1 hour before");

    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "We couldn't reach Spoons Up. Please try again.",
    );
    expect(reminder).toHaveValue("5");
  });

  it("warns that reminders may still arrive when ntfy missed the turning off", async () => {
    stubApi({ enabled: false, has_failed: true });
    const { dialog } = await openDialog();

    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "reminders it already has may still arrive",
    );
    expect(within(dialog).getByRole("button", { name: "Turn on" })).toBeInTheDocument();
  });

  it("copies the topic, or selects it where the clipboard is out of reach", async () => {
    stubApi({});
    const { user, dialog } = await openDialog();
    const copy = await within(dialog).findByRole("button", { name: "Copy topic" });

    vi.spyOn(navigator.clipboard, "writeText").mockRejectedValueOnce(new Error("denied"));
    await user.click(copy);
    await waitFor(() => expect(window.getSelection()?.toString()).toBe(TOPIC));
    expect(copy).toHaveTextContent("Copy");

    await user.click(copy);
    expect(await within(dialog).findByText("Copied")).toBeInTheDocument();
    expect(await navigator.clipboard.readText()).toBe(TOPIC);
  });

  it("shows why the settings could not be loaded", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("offline");
      }),
    );
    const { dialog } = await openDialog();

    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "We couldn't reach Spoons Up. Please try again.",
    );
  });
});
