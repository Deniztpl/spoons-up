## API Contract — Nutrition

Conventions, the error shape and the common errors are those of the [Goals & Habits contract](../goals-habits/api-contract.md). Every date here is a local date in the user's timezone.

### Meals

A meal object:

```json
{
  "id": "4",
  "title": "Lunch",
  "byweekday": [1, 2, 3, 4, 5, 6, 7],
  "start_time": "12:30",
  "duration_minutes": 30,
  "show_on_calendar": true,
  "notify": true,
  "created_on": "2026-12-28"
}
```

`show_on_calendar` decides whether `GET /week` returns the meal, and `notify` whether its start sends a notification. Neither affects the other.

#### GET /meals

The Meals page: one day and the figures under it.

| Query | Default |
|---|---|
| `date` | today |

**200**

```json
{
  "date": "2026-12-28",
  "today": "2026-12-28",
  "meals": [
    { "id": "4", "title": "Lunch", "start_time": "12:30", "eaten": true, "...": "the other meal fields" }
  ],
  "other_meals": [ ... ],
  "last_7": 86,
  "last_30": 78
}
```

- `meals` — the meal objects the day asks for, with `eaten`, ordered by `start_time`. A day asks for a meal on its weekdays from `created_on` on.
- `other_meals` — the user's remaining meal objects, in the same order.
- `last_7`, `last_30` — eaten meals over the meals asked for in the 7 or 30 days ending yesterday, as whole numbers from 0 to 100; null when there were none. They do not depend on `date`.

| Error | When |
|---|---|
| 422 `validation_error` | `date` is after today, or not a date |

#### POST /meals

```json
{
  "title": "Lunch",
  "byweekday": [1, 2, 3, 4, 5, 6, 7],
  "start_time": "12:30",
  "duration_minutes": 30,
  "show_on_calendar": true,
  "notify": true
}
```

`show_on_calendar` and `notify` default to true; the other fields are required. `created_on` is set to today.

**201** — the created meal.

| Error | When |
|---|---|
| 422 `validation_error` | empty title, no weekday, a repeated or unknown weekday, a `start_time` that is not a local time, or a `duration_minutes` outside 1 to 1440 |

#### PATCH /meals/{id}

Same body, all fields optional.

**200** — the updated meal. Its entries stay, whatever the new weekdays are.

| Error | When |
|---|---|
| 404 `not_found` | no such meal |
| 422 `validation_error` | as on create, or an explicit null |

#### DELETE /meals/{id}

**204** — the meal and all its entries. Not recoverable.

| Error | When |
|---|---|
| 404 `not_found` | no such meal |

#### POST /meals/{id}/check

```json
{ "date": "2026-12-28" }
```

**201**

```json
{ "meal_id": "4", "date": "2026-12-28", "eaten_at": "2026-12-28T09:41:00Z" }
```

| Error | When |
|---|---|
| 404 `not_found` | no such meal |
| 409 `already_checked` | already checked for that day |
| 422 `validation_error` | `date` is after today, or a day that does not ask for the meal |

#### DELETE /meals/{id}/check

| Query | Required |
|---|---|
| `date` | yes |

**204** — the entry is hard-deleted. Deleting one that isn't there also returns 204.

| Error | When |
|---|---|
| 404 `not_found` | no such meal |
