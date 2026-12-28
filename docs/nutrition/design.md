# Design — Nutrition

Meals at their times: a notification when one is due, and a check when it is eaten. What is on the plate stays outside the app.

---

## Behaviour

**Meals** — a meal is set up once: a title, its weekdays, a start and an end. It then comes back every week until it is deleted, with no end date and no one-off meal. A meal with another time on some days, such as a later breakfast at the weekend, is a second meal. Its length only decides how tall it is on the calendar, so it can be any number of minutes up to 24 hours, as for a block.

**A type of its own** — a meal is not a habit: a habit belongs to an area and counts toward its week, and meals would mix with the area's percentage. It is not a task either: a goal task counts hours, and a missed Journal task waits in Left behind, where every skipped snack would pile up. It is not a block, because a block is never checked. The structure is a habit's, though: one row holds the schedule, and one row per eaten day records the check. No rows are generated ahead.

**Entries are sparse** — a row exists only for a day the meal was eaten. No row means not eaten, and undo is a hard delete. A meal is checked at most once a day, only on a day that asks for it, and only up to today: on one of its weekdays, once the meal had been added, in the user's timezone. A check goes to the day on screen, even when midnight has passed since it was opened.

**The Meals page** — Nutrition is a domain of its own in the header's selector, with one page. It lists the day's meals in order of time with a check that takes one tap, how many of them are eaten, and the settings of each behind its pencil. Meals the shown day does not ask for are listed below, so every meal can be edited from any day. The arrows go back to earlier days without a limit and forward to today, because a night snack is often checked after midnight, when the date has already turned. The date is in the address, so a notification opens the day it was for.

**Show on the calendar** — each meal decides whether Week draws it. Main meals are worth seeing there; a five-minute snack is not, and is checked on the Meals page. A meal on Week is checked with the same record, so either screen shows what the other did. Week draws it in the columns of the timed tasks, side by side with what it overlaps, with a round box and a meal icon; a very short one counts as a quarter hour there, so what starts right after it does not cover it. A phone lists the day's meals above its tasks. It is not dragged, resized or edited there, and a day that has not come cannot be checked. Hiding a meal from the calendar does not touch its notification.

**Notification** — a meal notifies at its start unless its switch is off, through the same mechanism as tasks and blocks; see **Notifications** in the [Goals & Habits design](../goals-habits/design.md). It uses ntfy's high priority, which is delivered at once but does not ring on: a meal should not sound an alarm at work. A meal already checked for the day sends nothing, and checking it before its time cancels the reminder.

**Percentages** — the page shows how much of the last 7 and 30 days was eaten: checked meals over the meals those days asked for. They end at yesterday, because today is not over, and a meal counts from the day it was added. They follow the meals as they are now: changing a meal's weekdays changes which past days asked for it, and deleting a meal takes its days along.

**Exclusions** — no menu, recipes, calories, amounts, notes or suggestions: the menu lives in the user's own notes, where it is quicker to change. No skipped or missed state, no reordering, no slots, and no link to an area, a habit or Today.

---

## Schema

```mermaid
erDiagram
    users ||--o{ meals : has
    meals ||--o{ meal_entries : logs

    meals {
        bigint id PK
        bigint user_id FK
        text title
        smallint_array byweekday
        time start_time
        int duration_minutes
        boolean show_on_calendar
        boolean notify
        date created_on
    }

    meal_entries {
        bigint id PK
        bigint meal_id FK
        date date
        timestamptz eaten_at
    }
```

#### meals

| column | type | note |
|---|---|---|
| id | bigint | PK |
| user_id | bigint | FK -> users |
| title | text | |
| byweekday | smallint[] | ISO weekdays, e.g. {1,2,3,4,5,6,7} |
| start_time | time | |
| duration_minutes | int | 1 to 1440, any minute |
| show_on_calendar | boolean | default true; whether Week draws it |
| notify | boolean | default true; whether its start notifies |
| created_on | date | the user's local date when it was added |

```sql
CHECK (cardinality(byweekday) BETWEEN 1 AND 7)
CHECK (byweekday <@ ARRAY[1, 2, 3, 4, 5, 6, 7]::smallint[])
CHECK (duration_minutes BETWEEN 1 AND 1440)

CREATE INDEX ON meals (user_id);
```

#### meal_entries

| column | type | note |
|---|---|---|
| id | bigint | PK |
| meal_id | bigint | FK -> meals `ON DELETE CASCADE` |
| date | date | the local day the meal was for |
| eaten_at | timestamptz | when it was checked |

```sql
UNIQUE (meal_id, date)
```
