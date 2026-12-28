## API Contract

Application endpoints use base path `/api/v1`. Every application endpoint except `/auth/register`, `/auth/login` and `/auth/refresh` requires `Authorization: Bearer <access_token>`.

Two deployment endpoints sit outside that base path: `GET /health` and `POST /internal/jobs/hourly`. Both are excluded from OpenAPI so they do not appear in the generated client. Health is unauthenticated; the hourly endpoint authenticates with `X-Cron-Secret`, not a bearer token.

### Conventions

**Error response**

Every error uses the same shape. `code` is stable and machine-readable; `message` is for humans and may change.

```json
{ "code": "email_taken", "message": "Email already registered" }
```

Validation errors carry an extra `fields` object:

```json
{
  "code": "validation_error",
  "message": "Request body is invalid",
  "fields": { "email": "invalid format" }
}
```

Errors are raised as application exception classes and rendered by one handler. Routes never raise `HTTPException` directly.

**IDs**

`bigint` in the database, string in JSON — `"id": "12"`. JavaScript numbers are only safe to 2^53; strings avoid the question entirely and cost nothing.

**Timestamps**

Two different things, don't mix them:

- Instants (`created_at`, `completed_at`, `scheduled_at`) — UTC, ISO-8601 with `Z`: `"2026-09-19T07:30:00Z"`
- Local dates and times (`scheduled_date`, `due_date`, `occurrence_date`, `period_start`, `start_time`, `end_time`) — no timezone, they mean what the user's calendar says: `"2026-09-19"`, `"19:00"`

**Durations**

Hours are the one measure of work. `duration_minutes` on tasks and rules is a whole number of minutes in 15-minute steps from 15 to 1440; any other value is a 422 `validation_error`. A block counts toward nothing, so its `duration_minutes` is any whole number of minutes from 1 to 1440. Goal targets are whole hours, and hours returned by progress and week reads are numbers in quarter hours, such as `12.25`.

**Common errors**

| Status | When |
|---|---|
| 401 | missing, expired or invalid access token |
| 403 | an authenticated or public operation is disabled by configuration |
| 404 | resource does not exist, or belongs to another user |
| 409 | uniqueness conflict, or the resource is not in a state that allows the action |
| 429 | an authentication attempt is temporarily rate limited |
| 422 | request body fails validation |
| 503 | a service the request depends on did not answer |

---

### Operations

These routes are operational controls, not part of the generated `/api/v1` client.

#### GET /health

Unauthenticated. It does not open a database session or perform a database query, so it can report that the API process is alive while Postgres is unavailable.

**200**

```json
{ "status": "ok" }
```

#### POST /internal/jobs/hourly

Called directly on the API's Vercel deployment by cron-job.org every hour. The request has no body.

```http
X-Cron-Secret: <CRON_SECRET>
```

The supplied value is compared with the configured secret using `hmac.compare_digest`. A successful request calls the same idempotent hourly job function as the local Compose scheduler: task generation, freezing closed weeks, then handing the next day's reminders to ntfy.

**204** — the hourly job completed. Reminders that could not be handed over do not change the answer; the next run sends them.

| Error | When |
|---|---|
| 401 `invalid_cron_secret` | `X-Cron-Secret` is missing or does not match |

---

### Auth

The access token and refresh token are returned in the response body. The same refresh token is also set as an httpOnly cookie. Mobile stores the body value in SecureStore; web ignores the body value and uses the cookie. Returning the refresh token in both places weakens the benefit of httpOnly for web and is a deliberate temporary decision while both clients share one auth surface.

Slice 7 keeps this shared response while deploying the web client: web still ignores the body value and uses the cookie. Splitting web and mobile HTTP contracts is deferred to Slice 8, when the mobile client is introduced. Both contracts will continue using the same `AuthService` and business logic after that split.

#### POST /auth/register

```json
{ "email": "deniz@example.com", "password": "...", "timezone": "Europe/Istanbul" }
```

`timezone` is an IANA name read from the browser or device, not asked for. `week_start_day` defaults to 1.

**201**

```json
{ "access_token": "eyJhbGci...", "refresh_token": "8f3a9c2e...", "token_type": "bearer" }
```

| Error | When |
|---|---|
| 403 `registration_closed` | registration is disabled by `REGISTRATION_ENABLED=false` |
| 409 `email_taken` | that email already has an account |
| 422 `validation_error` | bad email format, password too short, unknown timezone |

#### POST /auth/login

```json
{ "email": "deniz@example.com", "password": "..." }
```

**200** — same body as register.

| Error | When |
|---|---|
| 401 `invalid_credentials` | wrong email or password — the same code for both, so the response doesn't reveal which emails exist |
| 429 `too_many_attempts` | five attempt slots for the normalised email were reserved within 15 minutes and its 15-minute lockout has not expired |

The first five attempts reserve their slots before password verification, so concurrent requests cannot bypass the limit. Failed attempts retain `invalid_credentials`; the next attempt is rate limited, even if it carries the correct password. A successful login among the first five clears that email's count. Counts are isolated by normalised email, stored in process memory and cleared when their window expires or the process restarts.

#### POST /auth/refresh

```json
{ "refresh_token": "8f3a9c2e..." }
```

Omitted on web, where the token travels as a cookie.

**200** — a new access token and a new refresh token; the presented one is revoked.

```json
{ "access_token": "eyJhbGci...", "refresh_token": "1d7b4e9a...", "token_type": "bearer" }
```

| Error | When |
|---|---|
| 401 `invalid_token` | unknown, revoked or expired — the client goes back to login |

A revoked token presented again revokes every live token for that user. Same response, so an attacker learns nothing. The exception is a client that never kept the token it was last given: a token rotated less than 2 minutes ago, or one whose replacement has never been used, gets **200** with a new pair instead.

#### POST /auth/logout

```json
{ "refresh_token": "8f3a9c2e..." }
```

**204** — that token is revoked. The access token stays valid until it expires.

Already-invalid tokens also return 204; logout is idempotent.

---

### Profile

Called from the profile screen, not on startup. Nothing else in the app needs the user object — endpoints that depend on `timezone` or `week_start_day` read them server-side.

#### GET /me

**200**

```json
{
  "id": "1",
  "email": "deniz@example.com",
  "timezone": "Europe/Istanbul",
  "week_start_day": 1,
  "created_at": "2026-09-19T07:30:00Z"
}
```

#### PATCH /me

Both fields optional; send only what changes.

```json
{ "timezone": "Europe/Berlin", "week_start_day": 7 }
```

**200** — the updated user, same shape as GET.

| Error | When |
|---|---|
| 422 `validation_error` | unknown IANA timezone, or `week_start_day` outside 1-7 |

Changing `week_start_day` mid-week shifts the boundary under tasks that already carry a `period_start` computed from the old value, so the open week's quota stops matching. Unresolved — decide in slice 3.

---

### Areas

An area object:

```json
{
  "id": "3",
  "name": "SWE",
  "color": "SLATE",
  "archived_at": null,
  "unarchived_at": null,
  "created_at": "2026-09-01T09:00:00Z"
}
```

`color` is one of `SLATE`, `GREEN`, `BROWN`, `STEEL`, `CLAY`, `PLUM`, `TEAL` and `ROSE`. The server picks it when the area is created — at random among the colours the user's areas use least, archived ones included — and it does not change. The client maps each name to its own shades.

#### GET /areas

| Query | Default |
|---|---|
| `include_archived` | `false` |

**200**

```json
{ "areas": [ { "id": "3", "name": "SWE", "color": "SLATE", "archived_at": null, "unarchived_at": null, "created_at": "..." } ] }
```

Ordered by `created_at`.

#### POST /areas

```json
{ "name": "Finance" }
```

**201** — the created area.

| Error | When |
|---|---|
| 409 `area_name_taken` | the user already has an area with that name |
| 422 `validation_error` | empty name, or longer than 60 characters |

#### GET /areas/{id}

**200** — the area.

#### PATCH /areas/{id}

```json
{ "name": "Software" }
```

**200** — the updated area. Only `name` is editable; archiving has its own endpoint.

#### POST /areas/{id}/archive

```json
{ "archived": true }
```

**200** — the updated area. `archived: true` sets `archived_at` to now; `archived: false` clears it and sets `unarchived_at` to now.

Archiving stops task generation for every goal under the area, hides it and everything under it from the active lists, and removes its future pending tasks and their reminders. The habits, goals and rules themselves are untouched, so restoring brings them back as they were.

Restoring does not bring back the removed tasks. Generation resumes from today forward, so the archived days stay empty. Past weeks are untouched; `archived_at` and `unarchived_at` tell each week which days the area was active.

Areas are the only thing that archives. Habits and goals have delete only.

#### DELETE /areas/{id}

**204** — the area and everything under it: habits with their entries, goals with their rules and tasks. Its `period_results` rows stay, so past weeks keep reading correctly. Not recoverable.

Active and archived areas can both be deleted. The client asks for confirmation with a strong warning that the area's habits and goals go with it, along with their tasks and check-off history, and offers archive as the reversible way to put an area down. Frozen weekly results in `period_results` remain readable in Growth.

---

### Habits

A habit object:

```json
{
  "id": "12",
  "area_id": "3",
  "title": "Read",
  "mode": "DAILY",
  "created_at": "2026-09-01T09:00:00Z"
}
```

`mode` is `DAILY` or `WEEKLY`.

#### GET /habits

| Query | Default |
|---|---|
| `area_id` | all areas |

Habits in an archived area are not returned.

**200**

```json
{ "habits": [ { "id": "12", "area_id": "3", "title": "Read", "mode": "DAILY", "created_at": "..." } ] }
```

#### POST /habits

```json
{ "area_id": "3", "title": "Read", "mode": "DAILY" }
```

**201** — the created habit.

| Error | When |
|---|---|
| 404 `not_found` | no such area, or it belongs to another user |
| 422 `validation_error` | empty title, or `mode` not `DAILY`/`WEEKLY` |

#### PATCH /habits/{id}

```json
{ "title": "Read 20 pages", "mode": "WEEKLY", "area_id": "4" }
```

All fields optional.

**200** — the updated habit.

Changing `mode` does not touch existing entries: each one carries its own `period_type`, so old rows stay readable at the granularity they were written with.

#### DELETE /habits/{id}

**204** — the habit and all its entries. Its `period_results` rows stay, so past weeks keep reading correctly. The day-level history goes with the entries. Not recoverable.

Habits do not archive. Dropping one is a delete.

#### POST /habits/{id}/check

```json
{ "date": "2026-09-19" }
```

The date the user is checking off. For a `WEEKLY` habit any date in the week works — the server resolves it to that week's `period_start`.

**201**

```json
{ "habit_id": "12", "period_type": "DAY", "period_start": "2026-09-19", "completed_at": "2026-09-19T07:30:00Z" }
```

| Error | When |
|---|---|
| 404 `not_found` | no such habit |
| 409 `already_checked` | already checked off for that period |

#### DELETE /habits/{id}/check

| Query | Required |
|---|---|
| `date` | yes |

**204** — the entry is hard-deleted. Undo leaves no trace; a missing row means not done.

Deleting an entry that isn't there also returns 204.

---

### Goals

A goal object, with its rules embedded:

```json
{
  "id": "7",
  "area_id": "3",
  "title": "Music",
  "weekly_target": 20,
  "created_at": "2026-09-01T09:00:00Z",
  "rules": [
    { "id": "21", "byweekday": [1, 3, 5], "start_time": "19:00", "duration_minutes": 240 }
  ]
}
```

`weekly_target` is measured in whole hours. It is null for goals the user schedules ad hoc — those have no quota, so they never fail a week. A week's `done` is the hours of the goal's completed tasks, in quarter hours, so it can be 12.25 against a target of 20.

`byweekday` is 1 (Monday) to 7 (Sunday), independent of the user's `week_start_day`.

#### GET /goals

| Query | Default |
|---|---|
| `area_id` | all areas |

Goals in an archived area are not returned.

**200**

```json
{ "goals": [ ... ] }
```

Rules are included on each goal. An empty list means the goal has no repeating schedule; it can still receive ad-hoc tasks.

#### POST /goals

```json
{ "area_id": "3", "title": "Music", "weekly_target": 20 }
```

**201** — the created goal, `rules` empty. Rules are added separately; a goal without rules generates nothing.

| Error | When |
|---|---|
| 404 `not_found` | no such area |
| 422 `validation_error` | empty title, or `weekly_target` below 1 |

#### GET /goals/{id}

**200** — the goal with its rules.

#### PATCH /goals/{id}

```json
{ "title": "Music", "weekly_target": 16, "area_id": "4" }
```

All fields optional. Send `weekly_target: null` to drop the quota.

**200** — the updated goal.

Lowering `weekly_target` takes effect on the open week immediately. Closed weeks in `period_results` keep the target they were judged against.

A new `title` also renames every task of the goal, done ones included, since a goal-linked task always shows its goal's title. Closed weeks in `period_results` keep the title they closed with.

#### DELETE /goals/{id}

**204** — the goal, its rules, all its tasks and their reminders. Its `period_results` rows stay, so past weeks keep reading correctly. Old calendars lose the goal's tasks.

Goals do not archive. Dropping one is a delete.

---

### Goal rules

A rule is a pre-fill for generation, not a contract. `byweekday` and `duration_minutes` are required; `start_time` is a nullable template. Editing a rule can replace untouched `PENDING` tasks, but never rewrites tasks the user completed, moved or retimed.

#### POST /goals/{id}/rules

```json
{ "byweekday": [1, 3, 5], "start_time": "19:00", "duration_minutes": 240 }
```

**201**

```json
{ "id": "21", "goal_id": "7", "byweekday": [1, 3, 5], "start_time": "19:00", "duration_minutes": 240 }
```

The rule adds its tasks from today through the current window in the same request, copying its time and duration. Without a `start_time` the tasks are untimed: on their day, with their hours, at no set time.

A goal can hold several rules at once — `{Mon, Wed, Fri} 19:00` alongside `{Mon, Tue} 07:00`. A four-hour rule still generates one task per occurrence; two different times on the same day still use two rules.

In the shared Today/Week task form, Repeat requires a goal. With Repeat off the client calls `POST /tasks`; with it on the client calls this endpoint instead and includes the form date's weekday, so the rule supplies the occurrence rather than creating a duplicate ad-hoc task. The task form shows only weekdays in its schedule section; full schedule values remain editable from the goal. When editing an existing task, the form turns Repeat on and off through `POST` and `DELETE /tasks/{id}/repeat`.

| Error | When |
|---|---|
| 404 `not_found` | no such goal |
| 422 `validation_error` | empty or out-of-range `byweekday`, or a missing or invalid `duration_minutes` (see **Durations**) |

#### PATCH /rules/{id}

```json
{ "byweekday": [1, 4], "start_time": "20:00", "duration_minutes": 90 }
```

All fields optional. Send null for `start_time` to clear it; `byweekday` and `duration_minutes` cannot be null, and `byweekday` cannot be empty.

**200** — the updated rule. Its untouched `PENDING` tasks — still on their occurrence date with the rule's previous time and duration — are removed from the open week forward, including days before today. New tasks are added from today forward only and carry the updated values, so a newly selected weekday earlier in the open week stays empty. `DONE` tasks and tasks the user moved or retimed are kept unchanged; closed weeks are untouched.

#### DELETE /rules/{id}

**204** — the rule, and its untouched pending tasks from the open week forward. Tasks already done, tasks the user moved or retimed, and everything in closed weeks stay and keep counting toward their weeks.

---

### Tasks

A task object:

```json
{
  "id": "481",
  "goal_id": "7",
  "rule_id": "21",
  "parent_id": null,
  "title": "Music",
  "occurrence_date": "2026-09-16",
  "scheduled_date": "2026-09-17",
  "due_date": null,
  "priority": null,
  "start_time": "19:00",
  "duration_minutes": 240,
  "end_time": "23:00",
  "period_start": "2026-09-14",
  "status": "PENDING",
  "completed_at": null
}
```

The task's identity and calendar fields mean different things:

- `occurrence_date` — the date the rule produced. Never changes while the task belongs to its rule. Null for ad-hoc tasks. Only `POST` and `DELETE /tasks/{id}/repeat` set or clear it.
- `scheduled_date` — where the task sits now. This is what Today and Week draw. It may be null only on Journal work.
- `due_date` — the optional deadline or event date of a top-level Journal item. Steps and goal tasks never have one.
- `priority` — the optional `HIGH`, `MEDIUM` or `LOW` of a top-level Journal item. Steps and goal tasks never have one.
- `period_start` — the week the task counts toward. It is null exactly while `scheduled_date` is null. On a goal task it is always the week `scheduled_date` falls in, so moving the task to another week moves it too. On Journal work it is fixed when the task is first scheduled: moving the task does not change it, and scheduling it again after it was cleared derives a new value.
- `parent_id` — the top-level Journal item that owns this step. Null on goal tasks and top-level Journal items. Nesting stops at one level.
- `start_time` and `duration_minutes` — independent. `start_time` is nullable. `duration_minutes` is the task's size (see **Durations**): required on goal tasks, where a completed task adds it to its goal's week, and nullable on Journal work. `end_time` is present only when both time and duration exist.

There is no `GET /tasks`. Scheduled tasks are read through `/today` and `/week`; the Journal aggregate is read through `/journal`.

#### POST /tasks

Ad-hoc goal work, a top-level Journal item, or a Journal step created by the user rather than a rule.

```json
{
  "title": "Dentist",
  "scheduled_date": "2026-09-22",
  "start_time": "14:00",
  "duration_minutes": 45,
  "goal_id": null
}
```

`goal_id` is optional. When present, `title` must be omitted; the server verifies the goal through its active area and copies its title. Without a goal, `title` is required and the task is standalone. `start_time` is optional.

For a goal task, `scheduled_date` and `duration_minutes` are required and `due_date` and `parent_id` must be omitted. For Journal work `duration_minutes` is optional.

For a top-level Journal item, `goal_id` and `parent_id` are null and `scheduled_date` is optional. `due_date` and `priority` are accepted only here. When it is supplied, the server sets `scheduled_date` to the same date regardless of whether the client also supplied a schedule. Journal creates from Today and Week instead supply `scheduled_date` with no `due_date`.

A step create supplies only `parent_id` and `title`:

```json
{ "parent_id": "490", "title": "Prepare the slides" }
```

The parent must belong to the user and be a goal-less top-level task. A step cannot have a goal, parent of its own, due date, schedule, time or duration at creation. Those plan fields, except `due_date`, may be added later with `PATCH /tasks/{id}`.

A non-null `scheduled_date`, including one derived from `due_date`, cannot be earlier than today in the user's timezone. There is no upper bound. `start_time` requires a scheduled date.

**201** — the created task. `rule_id` and `occurrence_date` are null. `period_start` is derived when `scheduled_date` is non-null and otherwise stays null. `end_time` is derived only when both `start_time` and `duration_minutes` are present.

| Error | When |
|---|---|
| 404 `not_found` | no such goal or parent, including one owned by another user |
| 422 `validation_error` | an invalid goal/Journal/step field combination; a non-null schedule before today; a time without a schedule; missing Journal title; a title supplied for a goal task; a goal task without `duration_minutes`; nested steps; or an invalid `duration_minutes` |

#### POST /tasks/log

Quick Log: goal work already done, recorded without planning it first.

```json
{ "goal_id": "7", "duration_minutes": 90 }
```

Both fields are required. The server verifies the goal through its active area and, in one transaction, creates an ad-hoc task of that goal on the user's today and completes it.

**201** — the created task with `status: "DONE"` and `completed_at` set. `title` comes from the goal; `scheduled_date` is today in the user's timezone and `period_start` its week; `rule_id`, `occurrence_date`, `start_time` and `end_time` are null. Its hours count toward the goal's `done` at once, and it is unchecked, edited or deleted like any other task.

| Error | When |
|---|---|
| 404 `not_found` | no such goal, including one owned by another user or under an archived area |
| 422 `validation_error` | a missing or malformed `goal_id`, or a missing or invalid `duration_minutes` (see **Durations**) |

#### PATCH /tasks/{id}

```json
{
  "title": "...",
  "scheduled_date": "2026-09-24",
  "due_date": "2026-10-18",
  "start_time": "20:00",
  "duration_minutes": 30
}
```

All fields are optional. Send null for `start_time` or `duration_minutes` to clear it; a goal task's duration cannot be cleared. `title` is editable only on Journal work. `goal_id`, `parent_id`, `rule_id` and `occurrence_date` are never editable here.

`priority` is editable only on a top-level Journal item; send null to remove it.

`due_date` is editable only on a top-level Journal item and may be null. Supplying a date also sets `scheduled_date` to it. Supplying `due_date: null` clears `scheduled_date`, `period_start`, `start_time` and `end_time` so the item leaves Today and Week; its duration remains as optional size information. If `due_date` is absent, planning and moving through `scheduled_date` never changes the saved due date.

Supplying a date for a previously unscheduled Journal item or step derives `period_start`. Further moves of Journal work keep it fixed. Moving a goal task derives `period_start` again from its new `scheduled_date`, so the task counts toward the week it now sits in. A goal task always remains scheduled. A task update never changes its rule; the client patches the linked rule separately when schedule days are edited, or uses `PATCH /tasks/{id}/repeat` for Week's This and following.

When supplied, `scheduled_date` cannot be earlier than today in the user's timezone. There is no upper bound.

**200** — the updated task. `occurrence_date` never changes here. `period_start` follows the rules above.

With notifications on, a task's reminder follows its title and its time: clearing the time cancels it, and adding one creates it. See **Notifications**.

| Error | When |
|---|---|
| 422 `validation_error` | a supplied or due-derived schedule is before today; a time would remain without a schedule; `due_date` or `priority` is used on a goal task or step; `priority` is not `HIGH`, `MEDIUM` or `LOW`; a goal task would become unscheduled or lose its duration; or an invalid `duration_minutes` |

#### DELETE /tasks/{id}

| Query | Default |
|---|---|
| `scope` | `task` |

**204**

With `scope=task`, a rule-generated task (`occurrence_date` set) is soft-deleted to `status = DELETED`, so the next run doesn't add it back. Ad-hoc goal tasks and Journal tasks (`occurrence_date` null) are hard-deleted, since nothing would recreate them. Deleting a top-level Journal item cascades to every step.

`scope=repeat` is Week's This and following. The task is hard-deleted, every unfinished task of its rule from the task's `occurrence_date` on goes with it — moved and retimed ones included — and the rule is deleted, so nothing is generated again. Earlier tasks and done tasks stay and no longer repeat. One transaction.

Either way the reminders of deleted tasks are cancelled.

| Error | When |
|---|---|
| 404 `not_found` | no such task, or it sits under an archived area |
| 422 `validation_error` | `scope` is not `task` or `repeat`, or `scope=repeat` on a task that does not repeat (`rule_id`) |

#### POST /tasks/{id}/check

No body.

**200** — the task with `status: "DONE"` and `completed_at` set.

Completing a task already done is a no-op and returns the task unchanged.

When the task is a top-level Journal item with pending steps, the client confirms first. In the same completion transaction the server leaves those steps `PENDING` but clears their `scheduled_date`, `period_start`, `start_time` and `end_time`, so they leave Today, Week and Left behind. Completed steps and every step's duration are untouched. Completing all steps never completes their parent automatically.

#### DELETE /tasks/{id}/check

**200** — the task back at `status: "PENDING"`, `completed_at` null. Reopening a top-level Journal item does not restore plans cleared when it was completed.

#### POST /tasks/{id}/repeat

Repeat on, from the edit form of a goal task that has no schedule.

```json
{ "byweekday": [4, 6] }
```

**200** — the task, now with `rule_id` set and `occurrence_date` equal to its current `scheduled_date`. A new rule on the task's goal copies the task's `start_time` and `duration_minutes`, then adds its tasks from today through the current window like `POST /goals/{id}/rules`. The task stands in for the rule's occurrence on its own date, so no duplicate is generated there.

| Error | When |
|---|---|
| 404 `not_found` | no such task, or it sits under an archived area |
| 422 `validation_error` | the task is standalone (`goal_id`), already repeats (`rule_id`), or `byweekday` is empty, out of range or misses the task's own weekday |

#### PATCH /tasks/{id}/repeat

This and following, after a task that belongs to a rule is moved or resized on Week.

```json
{ "scheduled_date": "2026-10-09", "start_time": "10:00", "duration_minutes": 240 }
```

All three fields are required; `start_time` is null for the untimed row. `scheduled_date` is where the task was dropped and cannot be before today.

**200** — the task, or for a weekly schedule the session on the drop day. A task the drop skipped comes back with `status` `SKIPPED`.

A rule with a single weekday moves to the drop day, in one transaction: an open task is removed, the rule's untouched pending tasks go from the task's `occurrence_date` on, the rule takes the drop's weekday, `start_time` and `duration_minutes`, its `SKIPPED` tasks from the drop day on are removed, tasks are added from today through the window, and dates of the new weekday from today up to the drop day are marked `SKIPPED` so no week gains a second session. The session on the drop day is a new occurrence of the rule; no task's `occurrence_date` changes.

Any other rule keeps its days and nothing is placed on the drop day. In one transaction:

1. The schedule starts again on the drop day: the rule's `SKIPPED` tasks from that day on are removed, so generation adds them again. `DELETED` tasks stay.
2. A drop on a later day than the task's `scheduled_date` skips the rule's pending tasks scheduled from the task's day up to, but not including, the drop day, the task included: they become `SKIPPED`, so generation does not bring them back. A drop on the same or an earlier day skips nothing.
3. The rule's untouched pending tasks are removed from the drop day on, as `PATCH /rules/{id}` does; earlier ones keep their time and duration.
4. The rule takes the new `start_time` and `duration_minutes`. Its `byweekday` never changes here; a schedule's days change only through `PATCH /rules/{id}`.
5. A task that was not skipped stays on its own day with the new time and duration.
6. Tasks are added from today through the current window. Dates before the drop day still hold their tasks, so only the drop day on takes the new values.

Done tasks are never skipped, and tasks the user moved or retimed keep their own values. Closed weeks are untouched.

| Error | When |
|---|---|
| 404 `not_found` | no such task, or it sits under an archived area |
| 422 `validation_error` | the task does not repeat (`rule_id`), a field is missing, `scheduled_date` is before today, or an invalid `duration_minutes` |

#### DELETE /tasks/{id}/repeat

Repeat off, from the edit form of a repeating task.

**200** — the task, kept as an ad-hoc task with `rule_id` and `occurrence_date` null. Its rule is deleted as `DELETE /rules/{id}` does: the rule's untouched pending tasks from the open week forward go with it, while tasks already done, tasks the user moved and closed weeks stay.

| Error | When |
|---|---|
| 404 `not_found` | no such task, or it sits under an archived area |
| 422 `validation_error` | the task does not repeat (`rule_id`) |

---

### Blocks

Fixed times that repeat every week and are only shown on the calendar.

A block object:

```json
{
  "id": "9",
  "title": "Sleep",
  "byweekday": [1, 2, 3, 4, 5, 6, 7],
  "start_time": "23:30",
  "duration_minutes": 480,
  "notify": true,
  "created_at": "2026-12-28T07:30:00Z"
}
```

`byweekday` holds the ISO weekdays the block starts on, in order. A block that runs past midnight continues into the next day. `notify` says whether its start sends a notification. There is no `GET /blocks`; blocks are read through `/week`.

#### POST /blocks

```json
{ "title": "Sleep", "byweekday": [1, 2, 3, 4, 5, 6, 7], "start_time": "23:30", "duration_minutes": 480, "notify": true }
```

All fields except `notify`, which defaults to true, are required.

**201** — the created block.

| Error | When |
|---|---|
| 422 `validation_error` | empty title, no weekday, a repeated or unknown weekday, a `start_time` that is not a local time, or a `duration_minutes` outside 1 to 1440 |

#### PATCH /blocks/{id}

Same body, all fields optional. The change shows in every week at once.

**200** — the updated block.

| Error | When |
|---|---|
| 404 `not_found` | no such block |
| 422 `validation_error` | as on create, or an explicit null |

#### DELETE /blocks/{id}

**204** — the block leaves every week.

| Error | When |
|---|---|
| 404 `not_found` | no such block |

---

### Routines

Daily checklists, standalone: nothing here reads or writes areas, habits, goals, tasks or `period_results`. Every date in this section is a routine date — the user's local time minus `routine_day_start` (default 02:00) — so `GET /routines` at 00:30 still returns the previous date.

A routine item object:

```json
{
  "id": "24",
  "parent_id": null,
  "title": "Skincare",
  "slot": "EVENING",
  "position": 1,
  "created_on": "2026-12-01"
}
```

`slot` is `MORNING`, `NOON` or `EVENING` on a top-level item and null on a sub-item, which takes its parent's. `position` is the item's 1-based place among its siblings: the items of its slot, or the sub-items of its parent.

#### GET /routines

The Routines page: the current day's checklist and the stats under it. Like the views below, it takes its shape from its screen.

**200**

```json
{
  "date": "2026-12-03",
  "day_start": "02:00",
  "slots": [
    {
      "slot": "MORNING",
      "done": 2,
      "total": 3,
      "items": [
        { "id": "21", "title": "Brush teeth", "position": 1, "checked": true, "sub_items": [] }
      ]
    },
    { "slot": "NOON", "done": 0, "total": 0, "items": [] },
    {
      "slot": "EVENING",
      "done": 0,
      "total": 2,
      "items": [
        {
          "id": "24",
          "title": "Skincare",
          "position": 1,
          "checked": false,
          "sub_items": [
            { "id": "25", "title": "Cleanse", "position": 1, "checked": true },
            { "id": "26", "title": "Moisturize", "position": 2, "checked": false }
          ]
        }
      ]
    }
  ],
  "stats": {
    "days": [
      { "date": "2026-11-03", "percent": null },
      { "date": "2026-12-02", "percent": 80 }
    ],
    "last_7": 86,
    "last_30": 78,
    "slots": [
      { "slot": "MORNING", "last_7": 95, "last_30": 90 }
    ],
    "items": [
      { "id": "21", "title": "Brush teeth", "slot": "MORNING", "last_7": 100, "last_30": 97 }
    ]
  }
}
```

- `date` — the current routine date. The client sends it back with check writes.
- `day_start` — `users.routine_day_start`, shown in the settings behind the gear button.
- `slots` — always three entries in the order Morning, Noon, Evening, holding the items active on `date` in `position` order with their sub-items nested; the client hides Noon while it has no items. A parent's `checked` is derived: true when every one of its sub-items is checked. `done` and `total` count top-level items and feed the header.
- `stats.days` — 30 entries ending at yesterday, oldest first. A day's `percent` is its checked top-level items over the top-level items active that day, and null when no item was active.
- `last_7`, `last_30` — checked top-level item-days over active top-level item-days across the 7 or 30 days ending yesterday; null when there were none.
- `stats.slots`, `stats.items` — the same two figures per slot, using each item's current slot, and per current top-level item over the days it was active. They feed the collapsed Details section.

Percentages are whole numbers from 0 to 100. The current day never enters `stats`.

#### POST /routines/items

```json
{ "title": "Brush teeth", "slot": "MORNING" }
```

A sub-item names its parent instead of a slot:

```json
{ "title": "Cleanse", "parent_id": "24" }
```

The item goes last in its slot or under its parent, with `created_on` set to the current routine date. Adding the first sub-item to a parent removes the parent's own check for the current date; from then on its state comes from its sub-items.

**201** — the created item.

| Error | When |
|---|---|
| 404 `not_found` | no such parent, it is deleted, or it belongs to another user |
| 422 `validation_error` | empty title, both or neither of `slot` and `parent_id`, an unknown slot, or a parent that is itself a sub-item |

#### PATCH /routines/items/{id}

```json
{ "title": "Skincare routine", "slot": "MORNING", "position": 2 }
```

All fields optional. `slot` moves a top-level item to another slot, last unless `position` is also given. `position` moves the item among its siblings, which shift to make room; a value past the end means last.

**200** — the updated item.

| Error | When |
|---|---|
| 404 `not_found` | no such item, or it is deleted |
| 422 `validation_error` | empty title, an unknown slot, `slot` on a sub-item, or `position` below 1 |

#### DELETE /routines/items/{id}

**204** — `deleted_on` is set to the current routine date on the item and its sub-items, and the remaining siblings close the gap. The item leaves `GET /routines` and stops counting from that date; its checks stay, so earlier days keep their percentages. There is no restore.

| Error | When |
|---|---|
| 404 `not_found` | no such item, or it is already deleted |

#### POST /routines/items/{id}/check

```json
{ "date": "2026-12-03" }
```

`date` must be the current routine date, as `GET /routines` returned it; a page left open across the turn gets a 422 and reloads.

**201**

```json
{ "item_id": "21", "date": "2026-12-03", "checked_at": "2026-12-03T05:10:00Z" }
```

| Error | When |
|---|---|
| 404 `not_found` | no such item, or it is deleted |
| 409 `already_checked` | already checked for that date |
| 422 `validation_error` | `date` is not the current routine date, or the item has active sub-items |

#### DELETE /routines/items/{id}/check

| Query | Required |
|---|---|
| `date` | yes, the current routine date |

**204** — the check is hard-deleted. Deleting a check that isn't there also returns 204.

| Error | When |
|---|---|
| 404 `not_found` | no such item, or it is deleted |
| 422 `validation_error` | `date` is not the current routine date |

#### PATCH /routines/settings

```json
{ "day_start": "03:00" }
```

Sent from the settings behind the gear button on the Routines page. `day_start` is stored as `users.routine_day_start` and moves only the Routines day. A change takes effect at once, and checks keep the date they were written with.

**200**

```json
{ "day_start": "03:00" }
```

| Error | When |
|---|---|
| 422 `validation_error` | `day_start` is not an `HH:MM` time |

---

### Views

These aggregate reads take their shape from their screens. `/journal` returns the complete Journal list, `/today` returns all three Today views, and `/week` returns the two reachable calendar weeks plus its later summary.

None adds anything. Tasks are on screen because a user write, rule write or the daily job put them there. The reads only return what exists — except for a user returning after the daily job stopped running for them, whose generated window is added once before the first read.

#### GET /journal

The Journal page: every non-deleted, goal-less, top-level task, split into `active` (`PENDING`) and `completed` (`DONE`) lists with its steps. Steps are nested under their item and never appear at the top level. It is not paginated in this slice.

**200**

```json
{
  "today": "2026-09-24",
  "active": [
    {
      "id": "490",
      "title": "Conference",
      "due_date": "2026-10-02",
      "priority": "HIGH",
      "scheduled_date": "2026-10-02",
      "start_time": "10:00",
      "duration_minutes": null,
      "end_time": null,
      "status": "PENDING",
      "completed_at": null,
      "created_at": "2026-09-20T09:15:00Z",
      "progress": { "done": 2, "total": 4 },
      "steps": [
        {
          "id": "491",
          "parent_id": "490",
          "title": "Prepare the slides",
          "scheduled_date": "2026-09-30",
          "start_time": "14:00",
          "duration_minutes": 60,
          "end_time": "15:00",
          "status": "DONE",
          "completed_at": "2026-09-29T12:00:00Z"
        }
      ]
    }
  ],
  "completed": []
}
```

`today` is derived in the user's timezone so the client can mark overdue dates without relying on the browser timezone. Counts in the Active and Completed switch are the two arrays' lengths; the response does not duplicate them.

Active items with `due_date` come first, ordered by due date, non-null time before null time, creation time and id. Undated items follow in creation order. Completed items are ordered by `completed_at` descending, then id descending. This is the Journal's default order; the client can re-sort the active list by `created_at` or `priority` without another request. Steps stay in their creation order. `progress` is always present and counts `DONE` steps over all steps, including `0 / 0` for an item without steps.

An active item with steps remains in this response after every step is complete; the user still completes the item explicitly. A completed item can contain pending steps because completing the parent does not check them.

#### GET /today

The Today screen: a daily view with habits and the day's tasks, a weekly view with weekly habits, and a conditional Left behind view. One request returns all of their data; the client switches between them.

| Query | Default |
|---|---|
| `date` | today in the user's timezone |

**200**

```json
{
  "date": "2026-09-19",
  "week_start": "2026-09-14",
  "week_end": "2026-09-20",
  "daily_habits": [
    { "id": "12", "title": "Read", "area_id": "3", "done": true }
  ],
  "weekly_habits": [
    { "id": "15", "title": "Call home", "area_id": "5", "done": false }
  ],
  "tasks": [
    {
      "id": "481",
      "goal_id": "7",
      "rule_id": "21",
      "parent_id": null,
      "title": "Music",
      "start_time": "19:00",
      "duration_minutes": 240,
      "end_time": "23:00",
      "status": "PENDING",
      "scheduled_date": "2026-09-19",
      "occurrence_date": "2026-09-16",
      "period_start": "2026-09-14",
      "step_progress": null,
      "parent": null
    }
  ],
  "left_behind": {
    "count": 1,
    "items": [
      {
        "id": "520",
        "title": "Pay the invoice",
        "parent_id": null,
        "scheduled_date": "2026-09-17",
        "start_time": "14:00"
      }
    ]
  }
}
```

`done` is derived: an entry exists for that period. `daily_habits` resolves against the date; `weekly_habits` against the week that date falls in.

`week_start` and `week_end` bound the week `date` falls in, using the user's `week_start_day`. The weekly view labels itself with them, so the client never computes a week boundary. To check off or undo a habit shown here, the client sends this response's `date`; the server resolves it to the habit's day or week.

Timed tasks are ordered by `start_time`, followed by untimed tasks; `DELETED` and `SKIPPED` are excluded. Anything under an archived area is excluded.

The scheduled task shape is shared by `/today`, `/week` and `later_tasks`. A top-level Journal item with steps has `step_progress: { "done": 1, "total": 3 }`. A scheduled step instead has `parent_id` and:

```json
{
  "id": "490",
  "title": "Change the bicycle tire",
  "step_progress": { "done": 1, "total": 3 }
}
```

in `parent`; its own `step_progress` is null. Goal tasks and Journal items without steps have both fields null. This context lets a step card show its parent's title and progress and lets the client confirm before completing a parent with open steps without another read.

`left_behind` belongs to this screen and is returned here rather than through a separate endpoint. `count` always equals the number of items. It holds every pending goal-less task with a non-null `scheduled_date` before the user's actual local today, including steps, with no age limit, even if the optional `date` query asks for another day. Goal tasks are never included: a goal task left on an elapsed day drops out of `planned` in `GET /week`, so its hours already read as not planned there.

Rows are ordered by `scheduled_date`, non-null time before null time, then id. The client hides the view when `count` is zero. `Move to today` patches only `scheduled_date`; it never changes a Journal due date or `period_start`.

#### GET /week

The calendar screen: seven days side by side. It can show the user's current week and the two weeks after it; the client offers no navigation before the current week or beyond the third.

| Query | Default |
|---|---|
| `start` | the current week's `period_start` |

Any date inside these three weeks works — the server resolves it to `period_start`. A past week or a week after the third is rejected. The boundary uses today and `week_start_day` in the user's timezone.

**200**

```json
{
  "period_start": "2026-09-14",
  "today": "2026-09-14",
  "days": [
    {
      "date": "2026-09-14",
      "tasks": [ ... ],
      "blocks": [
        { "block_id": "9", "title": "Sleep", "start_time": "00:00", "duration_minutes": 450 },
        { "block_id": "9", "title": "Sleep", "start_time": "23:30", "duration_minutes": 30 }
      ],
      "meals": [
        { "meal_id": "4", "title": "Lunch", "start_time": "12:30", "duration_minutes": 30, "eaten": true }
      ]
    },
    { "date": "2026-09-15", "tasks": [], "blocks": [ ... ], "meals": [ ... ] }
  ],
  "later_tasks": {
    "count": 2,
    "items": [ ... ]
  },
  "goals": [
    { "goal_id": "7", "area_id": "3", "title": "Music", "target": 20, "done": 8, "planned": 8 }
  ],
  "blocks": [ ... ]
}
```

`days` always holds seven entries in order, so the client draws columns without knowing `week_start_day`. Task objects are the same shape as in `/today`. `today` is the user's date at the time of the read: earlier days have elapsed, and a later day's meals cannot be checked yet.

A day's `blocks` are the parts of the user's blocks that fall on it, ordered by `start_time`. The server cuts a block at midnight, so a block that runs past it has one part on the day it starts and one from `00:00` on the next day, and the first day of the week carries the end of a block that began the day before the shown week. The top-level `blocks` holds the block objects themselves, which the client opens in the block form.

A day's `meals` are the meals it asks for that have `show_on_calendar`, ordered by `start_time`. They are checked with `POST` and `DELETE /meals/{id}/check`; see the [Nutrition contract](../nutrition/api-contract.md).

`goals` feeds the hours panel for the shown week: one entry per goal with a `weekly_target` in an active area, ordered by area and then goal creation, as on the Areas screen. All three values are hours (see **Durations**):

- `target` — the goal's `weekly_target`.
- `done` — the hours of its `DONE` tasks whose `period_start` is the shown week, as in `/progress`.
- `planned` — the hours of its `PENDING` tasks whose `period_start` is the shown week and whose `scheduled_date` is today or later, by day rather than by time, so work still open earlier today counts. Pending work left on an elapsed day is not planned, so its hours are free to plan again.

`done` and `planned` never overlap. The client derives the hours not planned as `max(target - done - planned, 0)` and shows anything past the target as extra. Because both follow `period_start`, which moves with a goal task, a task moved into the following week counts there and leaves the week it came from.

`later_tasks` makes tasks after the third week's end visible without letting the calendar navigate there. `count` and `items` come from this one read, and `count` always equals the number of items. Items are ordered by `scheduled_date`, then timed tasks by `start_time`, then untimed tasks. They are full task objects, the same shape as in `days`, so the client can open one in the task form to edit or delete it.

The list includes non-deleted ad-hoc tasks (`occurrence_date` is null) and rule-generated tasks the user moved there (`scheduled_date != occurrence_date`). Untouched occurrences generated automatically by rules are excluded. The normal visibility rule still applies: tasks under an archived area are excluded.

Today and Week have separate Goal and Journal task components. On Today the date is today and disabled. On Week it is editable with today as its minimum and no maximum. Drawing a range on a today-or-future slot, double-clicking one or the header add action first asks for Goal, Journal or Block, then opens that component with the proposed date, time and duration. Elapsed slots in the current week remain visible and pending tasks on them may be dragged or edited to today or later, but a past slot never accepts creation, a paste or a drop.

Week's direct edits use the task endpoints: a move or resize is `PATCH /tasks/{id}` with `scheduled_date`, `start_time` and `duration_minutes` (only `duration_minutes` for a resize on an elapsed day), or `PATCH /tasks/{id}/repeat` for This and following; a paste is `POST /tasks`, and a goal dropped from the hours panel opens the Goal component, which saves with `POST /tasks`; a delete is `DELETE /tasks/{id}`, with `scope=repeat` for This and following. The client shows each change before the response arrives and reads the week again afterwards, since a rule change redraws other tasks.

Tasks with a null `scheduled_date` are absent. A Journal item put after the third week by its due date or a planning action participates in `later_tasks` like any other manually placed task. A top-level item with steps is not selectable from the Journal planning component; its open steps are selected individually.

Habits are not in this response — the calendar shows scheduled work, blocks and meals only.

| Error | When |
|---|---|
| 422 `validation_error` | `start` resolves to a past week or a week after the third |

---

### Results

Weekly progress per area. Two reads share one per-area shape and one calculation: `/progress` is the open week, computed live; `/growth` is closed weeks, read from `period_results`. Neither writes.

An area object:

```json
{
  "area_id": "3",
  "name": "Coding",
  "percent": 63,
  "days": [
    { "date": "2026-09-28", "done": true },
    { "date": "2026-09-29", "done": false }
  ],
  "requirements": [
    { "ref_type": "GOAL", "ref_id": "7", "title": "Music", "target": 20, "done": 12.25 },
    { "ref_type": "HABIT", "ref_id": "12", "title": "Read", "target": 7, "done": 6 }
  ]
}
```

- `requirements` — the area's goals and habits that were active on at least one day of the week. Active days run from `max(period_start, created_at, area.unarchived_at)` to `min(week_end, area.archived_at)`. A `DAILY` habit's `target` is that day count and its `done` the checked days; a `WEEKLY` habit's `target` is 1. A goal's `target` is its full `weekly_target` in hours, even when it was active for only part of the week, and its `done` is `COALESCE(SUM(duration_minutes), 0) / 60` across its completed tasks whose `period_start` is the week, so `done` can be fractional. Weeks frozen while goals were measured in blocks return their block numbers unchanged, read as hours. Goals with no `weekly_target` are left out. A requirement counts as met when `done >= target`.
- `percent` — every requirement counts equally: each contributes `min(done / target, 1)`, and the area's percent is their average, from 0 to 100, rounded to a whole number.
- `days` — always seven entries in week order, with dates resolved on the server. A day is `done` when the area had at least one `DAILY` habit active that day and every one of them was checked. Goals and `WEEKLY` habits do not affect it, and later days of the open week are not done yet.

Only active areas with at least one requirement that week appear. Archived and deleted areas are left out.

#### GET /progress

The open week — the Areas screen's rows and panel, and Today's week panel.

**200**

```json
{
  "period_start": "2026-09-28",
  "period_end": "2026-10-04",
  "percent": 41,
  "areas": [ ... ]
}
```

Computed live from raw rows, so it moves as tasks and habits are checked. The week's `percent` is the average of its areas' percents; it is null when no area has a requirement.

#### GET /growth

Closed weeks — the Growth screen.

| Query | Default |
|---|---|
| `weeks` | 12 |
| `before` | — |

Counts back from the last closed week, newest first, `weeks` at a time, and stops at the week the user signed up. `weeks` is between 1 and 52. `before` continues from an earlier page: only weeks that start before it are returned, so the client passes the oldest `period_start` it already has. `has_more` says whether older weeks remain.

**200**

```json
{
  "weeks": [
    {
      "period_start": "2026-09-21",
      "period_end": "2026-09-27",
      "percent": 55,
      "areas": [ ... ]
    }
  ],
  "has_more": true
}
```

`requirements` come from `period_results` and never change: `title`, `target` and `done` were snapshotted when the week closed, so a week still reads correctly after a habit or goal is renamed, retargeted or deleted. `days` are read from habit entries, so a deleted habit's squares go with it. A week with no results carries an empty `areas` list and a null `percent`.

Closed weeks are snapshotted by the scheduled job at the week turn in the user's timezone; a closed week it missed is written on its next run, and a user's first run reaches back to their signup week.

| Error | When |
|---|---|
| 422 `validation_error` | `weeks` is below 1 or above 52, or `before` is not a date |

---

### Notifications

Phone notifications through ntfy. There are no reminder endpoints: reminders follow the tasks, blocks and meals, and every write to areas, goals, rules, tasks, blocks and meals updates what ntfy holds before it answers.

A notifications object:

```json
{
  "enabled": true,
  "topic": "spoons-up-3f0c9d1e8b7a4c5d9e6f1a2b3c4d5e6f",
  "subscribe_url": "ntfy://ntfy.sh/spoons-up-3f0c9d1e8b7a4c5d9e6f1a2b3c4d5e6f?display=Spoons%20Up",
  "task_reminder_minutes": 5,
  "has_failed": false
}
```

- `topic` — the user's ntfy topic. It is created with the first change and stays the same after that. Whoever has it can read the notifications.
- `subscribe_url` — opens the ntfy app on the phone and subscribes to the topic.
- `task_reminder_minutes` — how long before its start a task notifies: 0 to 60, or null for no task reminders.
- `has_failed` — ntfy did not confirm every change at the last attempt: some reminders may be missing, or still arrive after notifications were turned off. The next write or hourly run tries again.

#### GET /notifications

**200** — the notifications object. Before the first change `enabled` is false, `topic` and `subscribe_url` are null and `task_reminder_minutes` is 5.

#### PATCH /notifications

```json
{ "enabled": true, "app_url": "https://spoons-up.example" }
```

All fields optional: `enabled`, `task_reminder_minutes` and `app_url`, the origin a tapped notification opens, which the client sends when it turns notifications on. Turning them on hands over the reminders of the next 24 hours; turning them off cancels every one ntfy holds.

**200** — the notifications object after the change, with `has_failed` for the reminders it sent.

| Error | When |
|---|---|
| 422 `validation_error` | `task_reminder_minutes` outside 0 to 60, an `app_url` that is not an `http` or `https` origin, or null for `enabled` or `app_url` |

#### POST /notifications/test

Sends one notification at once, with the priority of a task's reminder. No body.

**204** — ntfy took it.

| Error | When |
|---|---|
| 409 `notifications_off` | notifications are turned off |
| 503 `notifications_unavailable` | ntfy could not be reached or refused the message |
