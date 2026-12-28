import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { NutritionPage } from "./NutritionPage";

const TODAY = "2026-09-24";
const EVERY_DAY = [1, 2, 3, 4, 5, 6, 7];

type StoredMeal = {
  id: string;
  title: string;
  byweekday: number[];
  start_time: string;
  duration_minutes: number;
  show_on_calendar: boolean;
  notify: boolean;
  created_on: string;
};

function meal(id: string, title: string, startTime: string, changes: Partial<StoredMeal> = {}) {
  return {
    id,
    title,
    byweekday: EVERY_DAY,
    start_time: startTime,
    duration_minutes: 30,
    show_on_calendar: true,
    notify: true,
    created_on: "2026-09-01",
    ...changes,
  };
}

function isoWeekday(date: string) {
  return new Date(`${date}T00:00:00Z`).getUTCDay() || 7;
}

// Keeps meals and what was eaten the way the server does, and records every write.
function stubApi(stored: StoredMeal[], eaten: string[] = []) {
  const meals = [...stored];
  const eatenKeys = new Set(eaten);
  // What changes on the server's side while the page is open.
  const server = { today: TODAY, last_7: 86, last_30: 78 };
  const writes: string[] = [];
  const bodies: unknown[] = [];
  // Answers for the next writes, in place of what they would do.
  const failures: Array<Response | Promise<Response>> = [];
  let reads = Promise.resolve();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      const [, id, isCheck] = /^\/api\/v1\/meals(?:\/(\d+))?(\/check)?$/.exec(url.pathname) ?? [];
      if (request.method !== "GET") {
        writes.push(`${request.method} ${url.pathname}${url.search}`);
        const failure = failures.shift();
        if (failure) return failure;
      }
      if (request.method === "GET" && url.pathname === "/api/v1/meals") {
        const { today, last_7, last_30 } = server;
        const date = url.searchParams.get("date") ?? today;
        await reads;
        if (date > today) {
          return Response.json(
            {
              code: "validation_error",
              message: "Request body is invalid",
              fields: { date: "Meals are shown up to today" },
            },
            { status: 422 },
          );
        }
        const isPlanned = (item: StoredMeal) => item.byweekday.includes(isoWeekday(date));
        return Response.json({
          date,
          today,
          meals: meals
            .filter(isPlanned)
            .map((item) => ({ ...item, eaten: eatenKeys.has(`${item.id} ${date}`) })),
          other_meals: meals.filter((item) => !isPlanned(item)),
          last_7,
          last_30,
        });
      }
      if (isCheck && request.method === "POST") {
        const { date } = (await request.json()) as { date: string };
        bodies.push({ date });
        eatenKeys.add(`${id} ${date}`);
        return Response.json({ meal_id: id, date, eaten_at: `${date}T09:30:00Z` }, { status: 201 });
      }
      if (isCheck && request.method === "DELETE") {
        eatenKeys.delete(`${id} ${url.searchParams.get("date")}`);
        return new Response(null, { status: 204 });
      }
      if (request.method === "POST" && url.pathname === "/api/v1/meals") {
        const body = (await request.json()) as StoredMeal;
        bodies.push(body);
        meals.push({ ...body, id: "99", created_on: server.today });
        return Response.json(meals.at(-1), { status: 201 });
      }
      const index = meals.findIndex((item) => item.id === id);
      if (request.method === "PATCH" && index >= 0) {
        const body = (await request.json()) as StoredMeal;
        bodies.push(body);
        meals[index] = { ...meals[index]!, ...body };
        return Response.json(meals[index]);
      }
      if (request.method === "DELETE" && index >= 0) {
        meals.splice(index, 1);
        return new Response(null, { status: 204 });
      }
      throw new Error(`Unexpected request: ${request.method} ${url.pathname}`);
    }),
  );
  // The reads made from now on wait until the returned function is called.
  const holdReads = () => {
    let release = () => {};
    reads = new Promise((resolve) => (release = resolve));
    return () => release();
  };
  return { server, writes, bodies, failures, holdReads };
}

function errorResponse(status: number, body: Record<string, unknown>) {
  return Response.json(body, { status });
}

function setDeviceDate(date: string) {
  vi.useFakeTimers({ toFake: ["Date"], now: new Date(`${date}T08:00:00`) });
}

// The page is looked at again, as when a phone is unlocked in the morning.
function returnToPage() {
  fireEvent(document, new Event("visibilitychange"));
}

function CurrentAddress() {
  const { pathname, search } = useLocation();
  return <output aria-label="Address">{`${pathname}${search}`}</output>;
}

function renderPage(address = "/nutrition") {
  const onLogout = async () => ({ ok: true as const });
  render(
    <MemoryRouter initialEntries={[address]}>
      <Routes>
        <Route path="/nutrition" element={<NutritionPage onLogout={onLogout} />} />
        <Route path="*" element={<p>Another page</p>} />
      </Routes>
      <CurrentAddress />
    </MemoryRouter>,
  );
  return userEvent.setup();
}

const address = () => screen.getByRole("status", { name: "Address" }).textContent;

describe("Nutrition page", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("checks a meal off for today and back", async () => {
    const api = stubApi([meal("1", "Breakfast", "08:00"), meal("2", "Lunch", "12:30")], [
      `1 ${TODAY}`,
    ]);
    const user = renderPage();

    const list = await screen.findByRole("list", { name: "Meals of the day" });
    expect(screen.getByText("Today · Thu, Sep 24")).toBeInTheDocument();
    expect(screen.getByText("1/2")).toBeInTheDocument();
    expect(within(list).getByRole("checkbox", { name: /Breakfast/ })).toBeChecked();
    expect(screen.getByText("86%")).toBeInTheDocument();
    expect(screen.getByText("78%")).toBeInTheDocument();

    const lunch = within(list).getByRole("checkbox", { name: /Lunch/ });
    await user.click(lunch);
    await waitFor(() => expect(lunch).toBeChecked());
    expect(screen.getByText("2/2")).toBeInTheDocument();
    await waitFor(() => expect(lunch).toBeEnabled());
    await user.click(lunch);
    await waitFor(() => expect(lunch).not.toBeChecked());

    expect(api.bodies).toEqual([{ date: TODAY }]);
    expect(api.writes).toEqual([
      "POST /api/v1/meals/2/check",
      `DELETE /api/v1/meals/2/check?date=${TODAY}`,
    ]);
  });

  it("opens the day in the address and moves between days up to today", async () => {
    const api = stubApi([meal("1", "Night snack", "22:30")]);
    const user = renderPage("/nutrition?date=2026-09-22");

    expect(await screen.findByText("Tue, Sep 22")).toBeInTheDocument();
    // A past day's check changes the percentages.
    api.server.last_7 = 100;
    await user.click(screen.getByRole("checkbox", { name: /Night snack/ }));
    expect(await screen.findByText("100%")).toBeInTheDocument();
    expect(api.bodies).toEqual([{ date: "2026-09-22" }]);

    await user.click(screen.getByRole("button", { name: "Next day" }));
    expect(await screen.findByText("Yesterday · Wed, Sep 23")).toBeInTheDocument();
    expect(address()).toBe("/nutrition?date=2026-09-23");
    expect(screen.getByRole("checkbox", { name: /Night snack/ })).not.toBeChecked();

    await user.click(screen.getByRole("button", { name: "Next day" }));
    expect(await screen.findByText("Today · Thu, Sep 24")).toBeInTheDocument();
    expect(address()).toBe("/nutrition");
    expect(screen.getByRole("button", { name: "Next day" })).toBeDisabled();

    // Two quick presses move two days, before either day has been read.
    const previousDay = screen.getByRole("button", { name: "Previous day" });
    await user.dblClick(previousDay);
    expect(address()).toBe("/nutrition?date=2026-09-22");
    expect(await screen.findByText("Tue, Sep 22")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: /Night snack/ })).toBeChecked();
  });

  it("shows the day asked for last when an earlier answer arrives after it", async () => {
    const api = stubApi([meal("1", "Lunch", "12:30")]);
    const user = renderPage();
    const previousDay = await screen.findByRole("button", { name: "Previous day" });

    const releaseWednesday = api.holdReads();
    await user.click(previousDay);
    const releaseTuesday = api.holdReads();
    await user.click(previousDay);
    releaseTuesday();
    expect(await screen.findByText("Tue, Sep 22")).toBeInTheDocument();

    await act(async () => releaseWednesday());
    expect(screen.getByText("Tue, Sep 22")).toBeInTheDocument();
  });

  it("stays on the checked day when midnight has passed since it was opened", async () => {
    const api = stubApi([meal("1", "Night snack", "23:50")]);
    const user = renderPage();
    const snack = await screen.findByRole("checkbox", { name: /Night snack/ });

    api.server.today = "2026-09-25";
    await user.click(snack);

    expect(await screen.findByText("Yesterday · Thu, Sep 24")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: /Night snack/ })).toBeChecked();
    expect(api.bodies).toEqual([{ date: "2026-09-24" }]);

    // Saving its settings stays there as well.
    await user.click(screen.getByRole("button", { name: "Edit Night snack" }));
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(screen.getByText("Yesterday · Thu, Sep 24")).toBeInTheDocument();

    const nextDay = screen.getByRole("button", { name: "Next day" });
    await user.click(nextDay);
    expect(await screen.findByText("Today · Fri, Sep 25")).toBeInTheDocument();
    expect(address()).toBe("/nutrition");
    expect(screen.getByRole("checkbox", { name: /Night snack/ })).not.toBeChecked();

    // The checked day does not come back in place of today.
    await user.dblClick(screen.getByRole("button", { name: "Previous day" }));
    expect(await screen.findByText("Wed, Sep 23")).toBeInTheDocument();
    await user.dblClick(nextDay);
    expect(await screen.findByText("Today · Fri, Sep 25")).toBeInTheDocument();
  });

  it("reads the day again when it is looked at again, and says nothing when that fails", async () => {
    const api = stubApi([meal("1", "Lunch", "12:30")]);
    const user = renderPage();
    const lunch = await screen.findByRole("checkbox", { name: /Lunch/ });

    vi.mocked(fetch).mockRejectedValueOnce(new TypeError("offline"));
    await act(async () => returnToPage());
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(lunch).toBeInTheDocument();

    // The next day opened is not taken for the one that failed.
    const release = api.holdReads();
    await user.click(screen.getByRole("button", { name: "Previous day" }));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Previous day" })).toBeInTheDocument();
    release();
    expect(await screen.findByText("Yesterday · Wed, Sep 23")).toBeInTheDocument();
  });

  it("takes yesterday's list away on a new morning until today is read", async () => {
    setDeviceDate(TODAY);
    const api = stubApi([meal("1", "Breakfast", "08:00")], [`1 ${TODAY}`]);
    const user = renderPage();
    expect(await screen.findByRole("checkbox", { name: /Breakfast/ })).toBeChecked();

    // A phone is often offline for a moment after it is unlocked.
    setDeviceDate("2026-09-25");
    api.server.today = "2026-09-25";
    vi.mocked(fetch).mockRejectedValueOnce(new TypeError("offline"));
    returnToPage();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("We couldn't reach Spoons Up.");

    vi.mocked(fetch).mockRejectedValueOnce(new TypeError("offline"));
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("We couldn't reach Spoons Up.");

    fireEvent(window, new Event("online"));
    expect(await screen.findByText("Today · Fri, Sep 25")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: /Breakfast/ })).not.toBeChecked();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("drops another day's meals when the requested day cannot be read, but not its own", async () => {
    stubApi([meal("1", "Lunch", "12:30")]);
    const user = renderPage();
    await screen.findByRole("checkbox", { name: /Lunch/ });

    vi.mocked(fetch).mockRejectedValueOnce(new TypeError("offline"));
    await user.click(screen.getByRole("button", { name: "Previous day" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("We couldn't reach Spoons Up.");
    expect(screen.queryByRole("list", { name: "Meals of the day" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Show today" }));
    const lunch = await screen.findByRole("checkbox", { name: /Lunch/ });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();

    // The check is saved, and only the read after it fails.
    const api = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation(async (input, init) =>
      (input as Request).method === "GET"
        ? errorResponse(500, { code: "internal_error", message: "Internal server error" })
        : api(input, init),
    );
    await user.click(lunch);
    expect(await screen.findByRole("alert")).toHaveTextContent("Internal server error");
    expect(screen.getByRole("checkbox", { name: /Lunch/ })).toBeChecked();
  });

  it("lets no tap check the day before while the next one is read", async () => {
    const api = stubApi([meal("1", "Lunch", "12:30")]);
    const user = renderPage();
    const list = await screen.findByRole("list", { name: "Meals of the day" });
    expect(list.closest("[inert]")).toBeNull();

    const release = api.holdReads();
    await user.click(screen.getByRole("button", { name: "Previous day" }));
    expect(screen.getByText("Today · Thu, Sep 24")).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Meals of the day" }).closest("[inert]")).not.toBeNull();

    release();
    expect(await screen.findByText("Yesterday · Wed, Sep 23")).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Meals of the day" }).closest("[inert]")).toBeNull();
  });

  it("adds a meal once with its time and days, and keeps the form open when that fails", async () => {
    const api = stubApi([]);
    const user = renderPage();

    expect(await screen.findByText("No meals yet")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Add meal" }));
    const dialog = screen.getByRole("dialog", { name: "New meal" });
    const add = within(dialog).getByRole("button", { name: "Add" });
    await user.type(within(dialog).getByLabelText("Title"), "Snack");
    expect(add).toBeDisabled();
    await user.type(within(dialog).getByLabelText("Start time"), "16:00");
    expect(within(dialog).getByLabelText("End time")).toHaveValue("16:30");
    await user.click(within(dialog).getByRole("button", { name: "Sunday" }));
    await user.click(within(dialog).getByRole("checkbox", { name: "Show on the calendar" }));

    // It cannot be closed before the answer is there.
    let answer: (response: Response) => void = () => {};
    api.failures.push(new Promise<Response>((resolve) => (answer = resolve)));
    await user.click(add);
    await user.click(dialog.parentElement!);
    expect(dialog).toBeInTheDocument();
    answer(errorResponse(500, { code: "internal_error", message: "Internal server error" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Internal server error");
    await user.click(add);

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(await screen.findByRole("checkbox", { name: /Snack/ })).toBeInTheDocument();
    expect(api.bodies).toEqual([
      {
        title: "Snack",
        byweekday: [1, 2, 3, 4, 5, 6],
        start_time: "16:00",
        duration_minutes: 30,
        show_on_calendar: false,
        notify: true,
      },
    ]);
  });

  it("lists the other days' meals so they can be edited, and deletes one after asking", async () => {
    const api = stubApi([
      meal("1", "Lunch", "12:30"),
      meal("2", "Brunch", "10:00", { byweekday: [6, 7], show_on_calendar: false }),
    ]);
    const user = renderPage();

    expect(await screen.findByText("Sat, Sun · 10:00")).toBeInTheDocument();
    expect(screen.queryByRole("checkbox", { name: /Brunch/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Edit Brunch" }));
    let dialog = screen.getByRole("dialog", { name: "Edit meal" });
    expect(
      within(dialog).getByRole("checkbox", { name: "Show on the calendar" }),
    ).not.toBeChecked();
    await user.click(within(dialog).getByRole("button", { name: "Thursday" }));
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("checkbox", { name: /Brunch/ })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Edit Lunch" }));
    dialog = screen.getByRole("dialog", { name: "Edit meal" });
    await user.click(within(dialog).getByRole("button", { name: "Delete" }));
    expect(dialog).toHaveTextContent("The days you checked it off go with it.");
    await user.click(within(dialog).getByRole("button", { name: "Delete meal" }));
    await waitFor(() =>
      expect(screen.queryByRole("checkbox", { name: /Lunch/ })).not.toBeInTheDocument(),
    );
    expect(api.writes).toEqual(["PATCH /api/v1/meals/2", "DELETE /api/v1/meals/1"]);
  });

  it("reads the day again when a check is refused", async () => {
    const api = stubApi([meal("1", "Lunch", "12:30")]);
    const user = renderPage();
    const lunch = await screen.findByRole("checkbox", { name: /Lunch/ });

    api.failures.push(
      errorResponse(409, {
        code: "already_checked",
        message: "Meal is already checked for this day",
      }),
    );
    const readsBefore = vi.mocked(fetch).mock.calls.length;
    await user.click(lunch);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Meal is already checked for this day",
    );
    // The refused write, then a new read.
    await waitFor(() => expect(vi.mocked(fetch).mock.calls.length).toBe(readsBefore + 2));

    // The message leaves with that day.
    await user.click(screen.getByRole("button", { name: "Previous day" }));
    expect(await screen.findByText("Yesterday · Wed, Sep 23")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Next day" }));
    expect(await screen.findByText("Today · Thu, Sep 24")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("offers today when the address asks for a day that has not come", async () => {
    stubApi([meal("1", "Lunch", "12:30")]);
    const user = renderPage("/nutrition?date=2026-09-30");

    expect(await screen.findByRole("alert")).toHaveTextContent("Meals are shown up to today");
    await user.click(screen.getByRole("button", { name: "Show today" }));
    expect(await screen.findByRole("checkbox", { name: /Lunch/ })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows its own pages in the sidebar and leaves through the domain selector", async () => {
    stubApi([]);
    const user = renderPage();

    expect(screen.getByLabelText("Domain")).toHaveValue("nutrition");
    const pages = screen.getByRole("navigation", { name: "Nutrition pages" });
    expect(within(pages).getAllByRole("link").map((link) => link.textContent)).toEqual(["Meals"]);

    await user.selectOptions(screen.getByLabelText("Domain"), "goals-and-habits");
    expect(address()).toBe("/today");
  });
});
