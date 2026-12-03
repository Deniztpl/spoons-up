import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";

import { RoutinesPage } from "./RoutinesPage";

const onLogout = vi.fn(async () => ({ ok: true as const }));

type Slot = "MORNING" | "NOON" | "EVENING";

type FakeItem = {
  id: string;
  parentId: string | null;
  title: string;
  slot: Slot | null;
  position: number;
  checked: boolean;
};

const TODAY = "2026-12-03";

function item(id: string, title: string, slot: Slot, fields: Partial<FakeItem> = {}): FakeItem {
  return { id, parentId: null, title, slot, position: 1, checked: false, ...fields };
}

function subItem(id: string, title: string, parentId: string, fields: Partial<FakeItem> = {}) {
  return item(id, title, "MORNING", { parentId, slot: null, ...fields });
}

// The 30 days ending yesterday, Nov 3 to Dec 2.
const emptyStats = {
  days: Array.from({ length: 30 }, (_, index) => ({
    date: new Date(Date.UTC(2026, 10, 3 + index)).toISOString().slice(0, 10),
    percent: null as number | null,
  })),
  last_7: null,
  last_30: null,
  slots: (["MORNING", "NOON", "EVENING"] as const).map((slot) => ({
    slot,
    last_7: null,
    last_30: null,
  })),
  items: [],
};

// A small stand-in for the API that keeps its items between requests, the way the server
// orders, numbers and checks them.
function fakeApi(initial: FakeItem[], { stats = emptyStats as object } = {}) {
  const items = initial.map((entry) => ({ ...entry }));
  let dayStart = "02:00";
  let nextId = 900;

  const subItemsOf = (parentId: string) =>
    items.filter((entry) => entry.parentId === parentId).sort((a, b) => a.position - b.position);
  const isDone = (entry: FakeItem) => {
    const subs = subItemsOf(entry.id);
    return subs.length > 0 ? subs.every((sub) => sub.checked) : entry.checked;
  };
  const siblingsOf = (entry: FakeItem) =>
    items
      .filter((other) =>
        entry.parentId ? other.parentId === entry.parentId : !other.parentId && other.slot === entry.slot,
      )
      .sort((a, b) => a.position - b.position);
  const renumber = (list: FakeItem[]) => list.forEach((entry, index) => (entry.position = index + 1));
  const itemBody = (entry: FakeItem) => ({
    id: entry.id,
    parent_id: entry.parentId,
    title: entry.title,
    slot: entry.slot,
    position: entry.position,
    created_on: TODAY,
  });

  return vi.fn(async (request: Request) => {
    const url = new URL(request.url);
    if (request.method === "GET" && url.pathname === "/api/v1/routines") {
      return Response.json({
        date: TODAY,
        day_start: dayStart,
        slots: (["MORNING", "NOON", "EVENING"] as const).map((slot) => {
          const top = items
            .filter((entry) => !entry.parentId && entry.slot === slot)
            .sort((a, b) => a.position - b.position);
          return {
            slot,
            done: top.filter(isDone).length,
            total: top.length,
            items: top.map((entry) => ({
              id: entry.id,
              title: entry.title,
              position: entry.position,
              checked: isDone(entry),
              sub_items: subItemsOf(entry.id).map((sub) => ({
                id: sub.id,
                title: sub.title,
                position: sub.position,
                checked: sub.checked,
              })),
            })),
          };
        }),
        stats,
      });
    }
    if (request.method === "PATCH" && url.pathname === "/api/v1/routines/settings") {
      const body = await request.clone().json();
      dayStart = body.day_start;
      return Response.json({ day_start: dayStart });
    }
    if (request.method === "POST" && url.pathname === "/api/v1/routines/items") {
      const body = await request.clone().json();
      const parent = items.find((entry) => entry.id === body.parent_id);
      if (parent && subItemsOf(parent.id).length === 0) {
        parent.checked = false;
      }
      const row: FakeItem = {
        id: String(nextId++),
        parentId: body.parent_id ?? null,
        title: body.title,
        slot: body.slot ?? null,
        position: 0,
        checked: false,
      };
      row.position = siblingsOf(row).length + 1;
      items.push(row);
      return Response.json(itemBody(row), { status: 201 });
    }

    const [, id, check] = /^\/api\/v1\/routines\/items\/(\d+)(\/check)?$/.exec(url.pathname) ?? [];
    const row = items.find((entry) => entry.id === id);
    if (!row) {
      return Response.json({ code: "not_found", message: "Resource not found" }, { status: 404 });
    }
    if (check && request.method === "POST") {
      const body = await request.clone().json();
      if (body.date !== TODAY) {
        return Response.json(
          {
            code: "validation_error",
            message: "Request body is invalid",
            fields: { date: "Only the current routine date can change" },
          },
          { status: 422 },
        );
      }
      row.checked = true;
      return Response.json(
        { item_id: row.id, date: TODAY, checked_at: "2026-12-03T07:00:00Z" },
        { status: 201 },
      );
    }
    if (check && request.method === "DELETE") {
      row.checked = false;
      return new Response(null, { status: 204 });
    }
    if (request.method === "PATCH") {
      const body = await request.clone().json();
      if (body.title) {
        row.title = body.title;
      }
      if (body.slot && body.slot !== row.slot) {
        renumber(siblingsOf(row).filter((entry) => entry !== row));
        row.slot = body.slot;
        row.position = Number.MAX_SAFE_INTEGER;
      }
      const siblings = siblingsOf(row).filter((entry) => entry !== row);
      const position = Math.min(body.position ?? row.position, siblings.length + 1);
      siblings.splice(position - 1, 0, row);
      renumber(siblings);
      return Response.json(itemBody(row));
    }
    if (request.method === "DELETE") {
      const siblings = siblingsOf(row).filter((entry) => entry !== row);
      items.splice(
        0,
        items.length,
        ...items.filter((entry) => entry !== row && entry.parentId !== row.id),
      );
      renumber(siblings);
      return new Response(null, { status: 204 });
    }
    throw new Error(`Unexpected request: ${request.method} ${url.pathname}`);
  });
}

function requestsTo(api: ReturnType<typeof fakeApi>, method: string, pathname: string) {
  return api.mock.calls
    .map(([request]) => request)
    .filter((request) => request.method === method && new URL(request.url).pathname === pathname);
}

async function lastBodyOf(api: ReturnType<typeof fakeApi>, method: string, pathname: string) {
  const requests = requestsTo(api, method, pathname);
  return requests.at(-1)!.clone().json();
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/routines"]}>
      <RoutinesPage onLogout={onLogout} />
    </MemoryRouter>,
  );
}

async function startEditing(user: ReturnType<typeof userEvent.setup>) {
  const edit = screen.getByRole("button", { name: "Edit" });
  await waitFor(() => expect(edit).toBeEnabled());
  await user.click(edit);
}

describe("Routines page", () => {
  it("shows today's checklist with slot counts, sub-items and the stats", async () => {
    vi.stubGlobal(
      "fetch",
      fakeApi(
        [
          item("10", "Water", "MORNING", { checked: true }),
          item("11", "Make bed", "MORNING", { position: 2 }),
          item("20", "Skincare", "EVENING"),
          subItem("21", "Cleanse", "20", { checked: true }),
          subItem("22", "Moisturize", "20", { position: 2 }),
        ],
        {
          stats: {
            ...emptyStats,
            days: emptyStats.days.map((day, index) =>
              index === 29 ? { ...day, percent: 80 } : day,
            ),
            last_7: 86,
            last_30: 78,
            items: [
              { id: "10", title: "Water", slot: "MORNING", last_7: 100, last_30: 97 },
              { id: "11", title: "Make bed", slot: "MORNING", last_7: 57, last_30: 60 },
            ],
          },
        },
      ),
    );
    const user = userEvent.setup();
    renderPage();

    expect(screen.getByRole("status")).toHaveTextContent("Loading routines…");
    const morning = await screen.findByRole("list", { name: "Morning" });
    expect(screen.getByText(/Morning/, { selector: "p > span" })).toHaveTextContent("Morning 1/2");
    expect(screen.getByText(/Evening/, { selector: "p > span" })).toHaveTextContent("Evening 0/1");
    expect(within(morning).getByRole("checkbox", { name: "Water" })).toBeChecked();
    expect(within(morning).getByRole("checkbox", { name: "Make bed" })).not.toBeChecked();
    expect(screen.queryByRole("heading", { name: "Noon" })).not.toBeInTheDocument();

    const evening = screen.getByRole("list", { name: "Evening" });
    expect(within(evening).queryByRole("checkbox", { name: "Skincare" })).not.toBeInTheDocument();
    expect(within(evening).getByText("1 of 2 done")).toBeInTheDocument();
    const subItems = within(evening).getByRole("list", { name: "Skincare sub-items" });
    expect(within(subItems).getByRole("checkbox", { name: "Cleanse" })).toBeChecked();
    expect(within(subItems).getByRole("checkbox", { name: "Moisturize" })).not.toBeChecked();

    const days = screen.getByRole("list", { name: "Daily completion" });
    expect(within(days).getAllByRole("listitem")).toHaveLength(30);
    expect(within(days).getByLabelText("Dec 2: 80%")).toBeInTheDocument();
    expect(within(days).getByLabelText("Nov 3: no items")).toBeInTheDocument();
    expect(screen.getByText("86%")).toBeInTheDocument();
    expect(screen.getByText("78%")).toBeInTheDocument();

    expect(screen.queryByRole("table", { name: "By item" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Details" }));
    const byItem = screen.getByRole("table", { name: "By item" });
    expect(within(byItem).getByRole("row", { name: "Make bed 57% 60%" })).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "By slot" })).toBeInTheDocument();

    const sidebar = screen.getByRole("complementary", { name: "Page navigation" });
    expect(within(sidebar).getByRole("link", { name: "Routines" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("checks a parent through its sub-items and sends today's routine date", async () => {
    const api = fakeApi([
      item("20", "Skincare", "EVENING"),
      subItem("21", "Cleanse", "20", { checked: true }),
      subItem("22", "Moisturize", "20", { position: 2 }),
    ]);
    vi.stubGlobal("fetch", api);
    const user = userEvent.setup();
    renderPage();

    const moisturize = await screen.findByRole("checkbox", { name: "Moisturize" });
    await user.click(moisturize);

    await waitFor(() => expect(screen.getByRole("checkbox", { name: "Moisturize" })).toBeChecked());
    expect(await lastBodyOf(api, "POST", "/api/v1/routines/items/22/check")).toEqual({
      date: TODAY,
    });
    expect(screen.getByText("done")).toBeInTheDocument();
    expect(screen.getByText(/Evening/, { selector: "p > span" })).toHaveTextContent("Evening 1/1");

    await user.click(screen.getByRole("checkbox", { name: "Cleanse" }));
    await waitFor(() => expect(screen.getByRole("checkbox", { name: "Cleanse" })).not.toBeChecked());
    const [uncheck] = requestsTo(api, "DELETE", "/api/v1/routines/items/21/check");
    expect(new URL(uncheck!.url).searchParams.get("date")).toBe(TODAY);
  });

  it("shows Noon only while it has items", async () => {
    vi.stubGlobal(
      "fetch",
      fakeApi([item("10", "Water", "MORNING"), item("30", "Walk", "NOON")]),
    );
    renderPage();

    const noon = await screen.findByRole("list", { name: "Noon" });
    expect(within(noon).getByRole("checkbox", { name: "Walk" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Evening" })).toBeInTheDocument();
    expect(screen.getByText("Nothing here yet.")).toBeInTheDocument();
  });

  it("offers to add items when there are none", async () => {
    vi.stubGlobal("fetch", fakeApi([]));
    const user = userEvent.setup();
    renderPage();

    expect(await screen.findByText("No routine items yet.")).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Daily completion" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Add items" }));

    expect(screen.getByRole("button", { name: "Done" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("textbox", { name: "Add to Morning" })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Add to Noon" })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Add to Evening" })).toBeInTheDocument();
  });

  it("adds items and sub-items in Edit mode, with Tab to indent and Shift+Tab to outdent", async () => {
    const api = fakeApi([item("10", "Water", "MORNING")]);
    vi.stubGlobal("fetch", api);
    const user = userEvent.setup();
    renderPage();
    await startEditing(user);

    const morningEntry = screen.getByRole("textbox", { name: "Add to Morning" });
    await user.type(morningEntry, "Stretch{Enter}");
    expect(await screen.findByRole("textbox", { name: "Item Stretch" })).toBeInTheDocument();
    expect(await lastBodyOf(api, "POST", "/api/v1/routines/items")).toEqual({
      title: "Stretch",
      slot: "MORNING",
    });
    await waitFor(() => expect(morningEntry).toHaveValue(""));
    await waitFor(() => expect(morningEntry).toHaveFocus());

    await user.keyboard("{Tab}");
    const subEntry = screen.getByRole("textbox", { name: "Add a sub-item to Stretch" });
    expect(subEntry).toHaveFocus();
    await user.type(subEntry, "Neck{Enter}");
    expect(await screen.findByRole("textbox", { name: "Sub-item Neck" })).toBeInTheDocument();
    expect(await lastBodyOf(api, "POST", "/api/v1/routines/items")).toEqual({
      title: "Neck",
      parent_id: "900",
    });
    await waitFor(() => expect(subEntry).toHaveFocus());

    await user.keyboard("{Shift>}{Tab}{/Shift}");
    expect(screen.getByRole("textbox", { name: "Add to Morning" })).toHaveFocus();

    // On a phone, the row's button picks the parent instead of Tab.
    await user.click(screen.getByRole("button", { name: "Add a sub-item to Water" }));
    const waterEntry = screen.getByRole("textbox", { name: "Add a sub-item to Water" });
    expect(waterEntry).toHaveFocus();
    await user.type(waterEntry, "Lemon{Enter}");
    expect(await screen.findByRole("textbox", { name: "Sub-item Lemon" })).toBeInTheDocument();
    expect(await lastBodyOf(api, "POST", "/api/v1/routines/items")).toEqual({
      title: "Lemon",
      parent_id: "10",
    });
    await user.click(screen.getByRole("button", { name: "Stop adding under Water" }));
    expect(screen.getByRole("textbox", { name: "Add to Morning" })).toHaveFocus();
  });

  it("renames, reorders, moves and deletes items in Edit mode", async () => {
    const api = fakeApi([
      item("10", "Water", "MORNING"),
      item("11", "Make bed", "MORNING", { position: 2 }),
      item("20", "Skincare", "EVENING"),
      subItem("21", "Cleanse", "20"),
    ]);
    vi.stubGlobal("fetch", api);
    const user = userEvent.setup();
    renderPage();
    await startEditing(user);

    const water = screen.getByRole("textbox", { name: "Item Water" });
    await user.clear(water);
    await user.type(water, "Warm water{Enter}");
    expect(await screen.findByRole("textbox", { name: "Item Warm water" })).toBeInTheDocument();
    expect(await lastBodyOf(api, "PATCH", "/api/v1/routines/items/10")).toEqual({
      title: "Warm water",
    });

    screen.getByRole("button", { name: "Move Warm water" }).focus();
    await user.keyboard("{ArrowDown}");
    await waitFor(async () =>
      expect(await lastBodyOf(api, "PATCH", "/api/v1/routines/items/10")).toEqual({ position: 2 }),
    );
    const morning = screen.getByRole("list", { name: "Morning" });
    await waitFor(() =>
      expect(
        within(morning)
          .getAllByRole("textbox")
          .map((input) => (input as HTMLInputElement).value),
      ).toEqual(["Make bed", "Warm water"]),
    );

    await user.selectOptions(screen.getByRole("combobox", { name: "Slot for Make bed" }), "EVENING");
    expect(await lastBodyOf(api, "PATCH", "/api/v1/routines/items/11")).toEqual({
      slot: "EVENING",
    });
    const evening = await screen.findByRole("list", { name: "Evening" });
    await waitFor(() =>
      expect(within(evening).getByRole("textbox", { name: "Item Make bed" })).toBeInTheDocument(),
    );

    await user.click(screen.getByRole("button", { name: "Delete Skincare" }));
    const confirmation = screen.getByRole("group", { name: "Confirm deleting Skincare" });
    expect(confirmation).toHaveTextContent("Its sub-items go with it.");
    await user.click(within(confirmation).getByRole("button", { name: "Delete" }));
    await waitFor(() =>
      expect(screen.queryByRole("textbox", { name: "Item Skincare" })).not.toBeInTheDocument(),
    );
    expect(requestsTo(api, "DELETE", "/api/v1/routines/items/20")).toHaveLength(1);
    expect(screen.queryByRole("textbox", { name: "Sub-item Cleanse" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Done" }));
    expect(await screen.findByRole("checkbox", { name: "Make bed" })).toBeInTheDocument();
  });

  it("saves the day start from the settings behind the gear", async () => {
    const api = fakeApi([item("10", "Water", "MORNING")]);
    vi.stubGlobal("fetch", api);
    const user = userEvent.setup();
    renderPage();

    const gear = screen.getByRole("button", { name: "Routine settings" });
    await waitFor(() => expect(gear).toBeEnabled());
    await user.click(gear);
    const dialog = screen.getByRole("dialog", { name: "Routine settings" });
    const dayStart = within(dialog).getByLabelText("Day starts at");
    expect(dayStart).toHaveValue("02:00");
    expect(dayStart).toHaveFocus();

    fireEvent.change(dayStart, { target: { value: "04:00" } });
    await user.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(screen.queryByRole("dialog", { name: "Routine settings" })).not.toBeInTheDocument(),
    );
    expect(await lastBodyOf(api, "PATCH", "/api/v1/routines/settings")).toEqual({
      day_start: "04:00",
    });

    await user.click(screen.getByRole("button", { name: "Routine settings" }));
    expect(within(screen.getByRole("dialog")).getByLabelText("Day starts at")).toHaveValue("04:00");
  });

  it("reads the page again when a new day started under an open page", async () => {
    const api = fakeApi([item("10", "Water", "MORNING")]);
    // The server has already turned the day the page was read on.
    api.mockImplementationOnce(async () =>
      Response.json({
        date: "2026-12-02",
        day_start: "02:00",
        slots: [
          {
            slot: "MORNING",
            done: 0,
            total: 1,
            items: [{ id: "10", title: "Water", position: 1, checked: false, sub_items: [] }],
          },
          { slot: "NOON", done: 0, total: 0, items: [] },
          { slot: "EVENING", done: 0, total: 0, items: [] },
        ],
        stats: emptyStats,
      }),
    );
    vi.stubGlobal("fetch", api);
    const user = userEvent.setup();
    renderPage();

    await user.click(await screen.findByRole("checkbox", { name: "Water" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "A new day has started, so your list was refreshed.",
    );
    await waitFor(() => expect(requestsTo(api, "GET", "/api/v1/routines")).toHaveLength(2));
    expect(screen.getByRole("checkbox", { name: "Water" })).not.toBeChecked();
  });

  it("shows an error when the routines can't be loaded", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("Failed to fetch");
      }),
    );
    renderPage();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "We couldn't reach Spoons Up. Please try again.",
    );
    expect(screen.getByRole("button", { name: "Edit" })).toBeDisabled();
  });
});
