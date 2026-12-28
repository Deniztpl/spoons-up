# Design — Spoons Up

Personal task and habit tracking app. Areas group what you're trying to be consistent at; habits and goals live under them; weekly results roll up to the area. Journal holds goal-less work independently of areas. Routines are daily checklists that stand apart from both. Blocks are fixed times that only sit on the calendar. Meals are the Nutrition domain and have their own [design](../nutrition/design.md); Week can show them.

---

## Behaviour

**Auth** — email and password, JWT access tokens valid 15 minutes. Identity comes from the token; authenticated requests touch the user row only to refresh `last_seen_at` and, after a dormant period, restore the generated task window. `user_id` never appears in a URL; sub-resources carry their own id but queries still filter on `user_id`, so someone else's row is a 404.

**Refresh tokens** — random string valid 30 days, only its sha256 hash stored. The presented token is revoked and a new one issued on every refresh. A revoked token presented again revokes every live row for that user, with two exceptions, both for a client that never kept the token it was last given. First, a token revoked by rotation and presented again within 2 minutes (`REFRESH_REUSE_GRACE_SECONDS`) gets a new pair instead. That is the client retrying a refresh whose response it never received — a dropped connection or a proxy timeout after the server had already rotated — and treating it as a replay signed the user out after every such network error. Second, past the 2 minutes, a token whose replacement has never been used gets a new pair too, and the unused replacement is revoked. A phone browser can lose the cookie a rotation sent it — the response lands while the page is being suspended, or the OS kills the browser before the cookie reaches disk — and comes back minutes later with the token before; treating that as a replay signed the user out whenever the phone sat idle. Supabase Auth makes the same exception for the parent of a session's active token. The cost: a stolen token whose replacement is still unused opens a session, but only until the real client's next refresh, which presents the revoked replacement and so revokes every live row. Once the replacement has been used, the token before it is a replay as before. The recovery moves the presented token's `revoked_at` to now and points its `replaced_by_id` at the new token, so a second tab presenting the same token at the same moment lands inside the 2-minute grace instead of revoking the first tab's new token. Rotation records the replacement in `replaced_by_id`; a token revoked by logout or by replay detection has none, so it never gets the grace or the recovery. Replay detection clears `replaced_by_id` on all of the user's rows, and logout clears it on the token the logged-out one replaced, so neither can be undone by a recently rotated token. The client serialises refreshes behind a single in-flight promise; the server reads the row `FOR UPDATE`. Only a refresh the server answers with a 4xx signs the web client out. A network failure, a timeout or a 5xx is retried a few times, because it says nothing about the cookie; if the API stays unreachable, startup shows a retry screen instead of the login form and an active session keeps its state.

**Session ending** — logout revokes that row, a password change revokes all of them. Login inserts a row without touching existing ones, so several devices stay signed in. Refresh tokens live in SecureStore on mobile and an httpOnly cookie on web; the access token is held in memory.

**Registration gate** — registration is enabled by default for local development and the first production signup. Production turns `REGISTRATION_ENABLED` off after the owner account exists. While it is off, `POST /auth/register` returns `403 registration_closed`; existing users can still log in, refresh and log out.

**Login throttling** — login attempts are reserved by normalised email in process memory before the password hash is checked, so parallel requests cannot all pass the limit check. The first five attempts inside 15 minutes may perform password verification and failed ones keep the same `invalid_credentials` response; after the fifth reservation, every later attempt for that email is refused for 15 minutes with `429 too_many_attempts`, even when the password is correct. A successful login among the first five clears the count. Other emails are independent. A process restart clears the counters, and production runs one API process, so no distributed rate-limit store is needed for this single-user deployment.

**Deployment topology** — production uses a static Vite build on Vercel, the FastAPI app as a Vercel Function in its own Vercel project (root `apps/api`, region `fra1`) and Supabase's SSL Session pooler for Postgres only. The browser calls relative `/api/v1` URLs; the web project rewrites `/api/:path*` to the API project, so the refresh cookie remains first-party. The cookie has no fixed `Domain` and is `Secure` in production. API configuration comes from environment variables and contains no localhost fallback. Each function instance keeps a small connection pool (2 plus 3 overflow), because every connection holds a Session pooler connection. Supabase Auth, API and Storage are not used. The API Dockerfile now serves local Compose only.

**Migrations** — Vercel runs nothing before a deployment goes live, so production migrations run from the manual `Migrate production database` GitHub Action, which reads the Session pooler URL from the `DATABASE_URL` repository secret. A change that adds a migration is merged, the Action is run, and only then is the change used. Migrations stay compatible with the code already running, since the new deployment can go live before the Action runs.

**Production operations** — `GET /health` is unauthenticated, does not acquire a database session and is excluded from OpenAPI. `POST /internal/jobs/hourly` is also excluded from OpenAPI and accepts only an `X-Cron-Secret` value that matches `CRON_SECRET` using a constant-time comparison. cron-job.org calls the API project directly every hour; Vercel Cron cannot, because the Hobby plan runs crons at most once a day. No keep-alive call is needed: a Vercel Function has no sleeping server to wake, so `/health` is for diagnostics only. The web rewrite is not part of the operational path.

**Areas** — user-defined top-level buckets (SWE, Finance, Social). Habits and goals belong to one; Journal tasks sit outside them. An area's weekly progress is derived from the requirements under it; see **Weekly progress**.

**Area colours** — each area gets a colour from an eight-colour palette when it is created, at random among the colours the user's areas use least, so areas stay apart until the palette runs out. Its goals, habits and tasks are drawn in that colour; Journal tasks keep the accent. Goals and habits tell apart by shape and weight instead: a goal is a square with a solid fill, a habit a circle with a light fill and an outline. On Today a habit row is outlined and lightly striped in its area colour, where a goal task card has a flat tint. Progress bars and day squares keep the accent.

**Habits** — behaviours you check off. No scheduling, no duration, no moving. `DAILY` is one checkbox per day, `WEEKLY` one per week on any day. No quota, no fixed weekdays.

**Habit entries are sparse** — a row exists only when the user checks off. No row means not done; there is no MISSED or SKIPPED status. Undo is a hard delete.

**Habit mode is editable** — each entry carries its own `period_type`, so switching `DAILY` and `WEEKLY` leaves old rows readable at their original granularity.

**Daily, weekly and left-behind views** — the today screen holds all three. Daily shows the day's timed tasks ordered by start time, then untimed tasks, above the `DAILY` habits; weekly shows `WEEKLY` habits alone. Left behind shows unfinished Journal work from earlier days and is hidden when empty. One endpoint returns all three views' data. Quota progress lives in the area view.

**Hours are the unit** — time is the only measure of work. A task's duration is its size, a goal's weekly target is a number of hours, and its progress is the hours of its completed tasks; there is no other unit of size. Hours are a plan to aim for, not a time sheet: a checked task counts its duration, and a week can go past its target.

**Goals** — weekly quotas ("20 hours of music a week"), user-entered. `weekly_target` is a whole number of hours and is nullable for goals scheduled ad hoc. A goal's weekly `done` is `COALESCE(SUM(duration_minutes), 0) / 60` across its completed tasks, not the number of task rows. Durations move in 15-minute steps, so `done` can be 12.25 against a target of 20.

**Goal rules** — schedules shown under a goal. A goal starts without one and can hold several. Weekdays and duration are required; start time is an optional template. All three are copied to generated tasks. Weekdays are pre-fill, not a contract — once a task exists the rule stops binding it.

**Changing a rule redraws unfinished work** — untouched `PENDING` tasks that rule produced, still on their occurrence date with the rule's time and duration, are removed from the open week forward, including days before today. `DONE` tasks stay, and so do tasks the user moved (`scheduled_date` differs from `occurrence_date`) or retimed, because those were the user's decisions. New tasks are generated from today forward only, so newly selected weekdays earlier in the open week stay empty. Closed weeks are never touched. The week's quota is a count, not a set of days, so a task done on Monday still counts after the rule moves the rest to Sunday.

**Tasks** — concrete work that may or may not currently sit on a local date. Start time is optional. Duration is required on goal tasks and optional on Journal work; it moves in 15-minute steps from 15 minutes to 24 hours. `end_time` exists only when both time and duration exist. Changing one task changes only that task, not its rule, unless Week's This and following is chosen. Goal tasks have `goal_id` set, always have a `scheduled_date`, and take their title from the goal. Journal tasks have no goal and keep their user-entered title. Renaming a goal renames all of its tasks, done ones included; closed weeks keep the old title in `period_results`.

**Journal** — every goal-less task is a Journal task, wherever it was created. Journal uses the existing `tasks` table; there is no Journal entity, `in_journal` flag or second task table. The Journal page shows open top-level Journal items and completed top-level items with their steps. It is one ungrouped list: active items with a due date come first by date, time and creation order, followed by undated items in creation order. That due-date order is the default; the active list can instead be sorted by date added, newest first, or by priority — High, Medium, Low, then none — with ties kept in the default order. The choice is not remembered between visits. Completed items are always newest-completed first. A row has a checkbox, title, due date and time when present, and a progress bar and fraction when it has steps. The displayed date is `due_date`, never the possibly different `scheduled_date`; an overdue due date is red but does not otherwise change the item. Completed rows show their completion date instead. A top-level item can carry an optional priority — High, Medium or Low — shown as a red, amber or green tag in its own column at the end of the row, after the due date; the column appears only while a row in the list has a priority, and steps and goal tasks never have one. The page has Active and Completed counts, a new-item action, and one detail component for viewing, editing and creating an item. The detail owns title, optional due date and time, optional priority, the step checklist with inline add and remove actions, Complete or Reopen, and Delete. Title, due date, time and priority are saved together with Save, or discarded; steps, completion and deletion are written as they happen, and a step that fails to save stays in the detail to retry. Areas, area progress and Growth do not include Journal work.

**Journal dates** — `due_date` is an optional deadline or event date set only from the Journal. Setting or changing it also puts the item on that same `scheduled_date`; clearing it removes the item from its day. Planning actions in Today and Week change only `scheduled_date` and never change `due_date`. The time shown beside a due date is the task's `start_time`, not a separate due time, and is available in the Journal only while a due date is set. A task can therefore be due later but planned for today. `period_start` is derived when an unscheduled task is first put on a day, stays fixed while it is moved, and becomes null again when it is unscheduled. Journal durations remain optional and count toward no quota.

**Journal steps** — a step is a Journal task whose `parent_id` points to a goal-less top-level task. Nesting is one level only. Steps are created in the Journal with a title and no date, time or duration; they receive planning values only when put on a day. They never have a `due_date`. Progress is completed steps over all steps. A top-level item with steps is not selectable for ad-hoc planning from the Journal picker; its open steps are selected individually. Its own calendar day, when any, comes from its due date.

**Completing Journal work** — checking a Journal task anywhere marks the same task `DONE`. A completed top-level item leaves the active Journal list but stays checked on any day where it is scheduled. Completing every step does not complete its item. Completing a top-level item with open steps first asks, with the actual count, “2 steps are not complete. Finish anyway?” Confirmation leaves those steps pending but clears their schedule, period and time so they leave Today, Week and Left behind. Reopening the item does not restore the cleared plans. Deleting a top-level item hard-deletes it and cascades to its steps.

**Goal and Journal entry** — goals are created under areas and start without a schedule. Repeat reveals one or more schedules. Today and Week use two separate task components rather than a shared `No goal` choice. `+ Goal` requires an `Area - Goal`, takes its title from that goal and retains Repeat. `+ Journal` can create a titled Journal task or select an existing open item without steps; an item with steps drills into only its open steps. There is no search and no `New / Journal` tab. Time and duration belong to the plan section. Today fixes the date to today; Week allows today or later with no upper bound. A task already on a day is edited in one form for both kinds, the way goal tasks always were: a goal task shows its goal and Repeat, a Journal task its title, and both change date, time and duration or delete the task.

Task fields follow the screen that owns the decision:

| Screen | Date | Time | Duration |
|---|---|---|---|
| Journal, new item or item detail | optional due date | optional only with a due date | no |
| Journal, new step | no | no | no |
| Today, Goal or Journal plan | today, fixed | optional | goal: required, one hour to start; Journal: optional |
| Week, Goal or Journal plan | today or later | optional | goal: required, one hour to start; Journal: optional |
| Today, Log | today, fixed | no | required, one hour to start |

Duration is assigned only while planning or logging work on a day. One duration control serves the task, Journal, Log and schedule forms: a stepper in 15-minute steps up to 24 hours, as tall as the time field beside it, with 30 min, 1 h, 2 h and 4 h shortcuts in an even row under it. Under the time field the form says where the work ends, such as Ends 21:00, or Untimed when it has no time. A Journal duration is a size indicator and never contributes to an area quota. There is no progress slider, continue-tomorrow action or remove-from-plan action in this slice.

**Today Journal entry** — the Today header has separate `+ Goal` and `+ Journal` actions, followed by `Log` (see **Quick Log**). The Journal picker starts with `+ New task`, then shows the first five rows ordered overdue, dated and undated, with `Show all (N)` when more exist. Choosing an existing item or step updates that task instead of creating another row. Steps render as normal full-width task cards ordered with everything else; a step card carries its parent's title and step progress as secondary text.

**Quick Log** — work already done is logged without planning it first. The Today header's `Log` action takes an `Area - Goal` and a duration, one hour to start, and creates an untimed ad-hoc task of that goal on today, already done, in one request. From then on it is ordinary goal work: its hours count toward the goal's week through `period_start`, it shows checked on Today and in Week's untimed row, and it is unchecked, edited or deleted like any task. Logging is for today only, because an earlier day can sit in a week that is already frozen, where the hours would count nowhere. Journal work is not logged; it carries no hours.

**Journal exclusions** — the Journal list has no overdue/today/upcoming groups, progress slider, continue-tomorrow action, search or undo toast; a checked item moves to Completed and is reopened there. Planning has no leave-in-Journal or remove-from-plan action. Goal and Journal creation do not become tabs inside one shared form. Completing a parent never auto-completes its open steps.

**Left behind** — Today adds a third view after Daily and Weekly, visible only when it has rows. It contains every pending goal-less task whose `scheduled_date` is before today, with no age limit. Rows are oldest first and show their original date and time and only `Move to today`; moving changes `scheduled_date` alone. Journal work can appear both here and in the Journal picker. Goal work never appears here: a goal task left undone on an elapsed day stays on its day, and the week hours panel already counts its hours as not planned again. Listing it as well would show the same gap twice and turn a weekly quota into a debt of particular sessions. Missed hours are planned again from the panel, or by moving the task on Week.

**Week scope and task entry** — Week has three destinations: the user's current week and the two weeks after it. It never navigates into a past week or beyond the third. The header add action, drawing a range on an empty today-or-future slot and double-clicking one first ask for Goal, Journal or Block, then open the corresponding component with the proposed date, start time and duration; the header action proposes today only. Elapsed slots remain visible and their pending tasks can be moved to today or later, but they are not creation, paste or drop targets. A task with no `scheduled_date` never appears. Week and the Meals page read themselves again when they come back into view or online, because a phone can keep a page open past midnight and today decides what can be moved, created and checked. On a new day they show nothing until the read arrives, so that no tap lands on yesterday.

**Editing on Week** — the seven-column calendar is edited in place, in 15-minute steps; the phone's day list keeps opening a task's form on tap. A task is dragged to another day or time, or between the untimed row and the timeline, and its bottom edge drags its duration, never below 15 minutes; while dragging it shows its new time range and duration. Pressing on an empty today-or-future slot and dragging draws a new task's range; double-clicking one proposes an hour. A change shows at once and saves in the background; a failed save puts the task back with the error. Pending work on an elapsed day can still move to today or later, and a done task there can change its duration but not move.

**Week selection and shortcuts** — a click selects a task, a double-click or Enter opens its form, and Escape clears the selection. A click on an empty today-or-future slot sets the paste spot: that 15-minute slot, or untimed work on that day in the untimed row. Ctrl/Cmd+C copies the selected task inside the page, not to the system clipboard, and Ctrl/Cmd+V creates the copy at the paste spot with the same duration: a goal task becomes a new ad-hoc task of its goal even when it repeats, a Journal task a new top-level item with only its title and duration. Steps are not copied, alone or with their item. Delete or Backspace asks to confirm; Enter deletes and Escape cancels. Shortcuts are ignored while a dialog or text field has focus, and a checkbox still checks with one click.

**Repeating tasks on Week** — moving, resizing or deleting a rule's task asks Only this or This and following, as Notion Calendar does; Enter picks Only this and Escape puts the task back. A resize on an elapsed day changes only that task, without asking. This and following starts the schedule again on the drop day: from that day on it runs at the new start time and duration and sessions an earlier move skipped there come back, while sessions before it keep theirs. The type of schedule follows from its weekdays, so nothing more is stored. A weekly schedule with one day moves to the drop day: the session lands there, later weeks follow, and days of the new weekday before the drop day stay empty so no week gains a second session. A daily schedule or one with several days keeps its days, which change only in the goal's schedule, and nothing is placed on the drop day: a drop on a later day skips this week's open sessions from the task up to, but not including, the drop day, and a drop on the same or an earlier day skips nothing and leaves the task on its own day with the new time. Finished work is never skipped or moved, and a session deleted with Only this never comes back. With Mon, Wed, Fri at 17:00 and a drop at 15:00: Monday to Tuesday leaves Wednesday and Friday at 15:00; Wednesday to Thursday leaves Monday at 17:00 and Friday at 15:00; Monday to Saturday skips the whole week; Friday to Tuesday leaves Monday at 17:00 and puts Wednesday and Friday at 15:00; Monday to Thursday and then Friday back to Monday brings Monday back; later weeks run Mon, Wed, Fri at 15:00. This and following on delete removes the task and the schedule's later open sessions and ends the schedule; earlier sessions and finished work stay and no longer repeat.

**Week hours panel** — a right-hand panel, toggled from a top-right button, shows each goal with a weekly target for the shown week, grouped by area in its colour. Its target splits into three parts on one bar: done, planned and not planned. Done is the hours of its completed tasks in that week (`period_start`); planned is the hours of its pending tasks of that week on today or a later day, so undone work on an elapsed day drops out and its hours become not planned again; not planned is the target minus done and planned, never below zero. Hours beyond the target show as extra, such as +2h. The panel starts open where the sidebar shows and closed on narrower screens, then remembers the choice on the device; on a phone the button opens the same rows above the day list. A row can be dragged onto a today-or-future slot or a day's untimed row: a chip follows the pointer off the calendar and the slot shows where the task would go. Dropping opens the Goal component with that goal chosen, the day, the slot's time and an hour, as a double-click does; nothing is created until it is saved.

**Blocks** — fixed time that only sits on the calendar, such as sleep or office hours. A block is not a task: it has no checkbox, status or history, it never appears in Today, Journal or Left behind, and its hours count toward no goal, area or week. It belongs to no goal, area or Journal item. It repeats every week on its chosen weekdays until it is deleted, with no end date and no one-off block; other hours at the weekend are a second block. Work to be checked off is a Goal or Journal task, and time that should only be seen is a block.

**Blocks on Week** — Week draws every block faintly behind the tasks, straight from its one row. No rows are generated for its days, so a change shows in every week at once, on elapsed days too. A block that runs past midnight is cut there: each day shows its own part, and the first day of the week opens with the end of a block that began the evening before. Blocks let the pointer through, so the slots under them still take a drawn range, a double-click, a drop and a paste; only a block's title opens its form, and a block is not dragged or resized. The title stays in view while its block is scrolled past. A block a task covers completely has no title to click; it opens from a day without that task, with the keyboard, or from the phone's list. A phone lists the day's blocks above its tasks. The form has a start and an end instead of a duration: moving the start keeps the length, and an end at or before the start falls on the next day. The length can be any number of minutes up to 24 hours, because nothing counts it in quarter hours. A switch, on by default, decides whether the start notifies; see **Notifications**.

**Tasks beyond Week** — manually placed tasks after the end of Week's third week remain visible even though the calendar cannot navigate there. `GET /week` returns their count and complete task list. A Journal item whose due date schedules it after that week is included. Choosing a later task opens it in that edit form; creating work no longer offers the shared `No goal` choice from earlier slices. Ad-hoc tasks and moved rule occurrences are included; untouched generated occurrences are not.

**Repeat from a task** — Repeat is available only in the Goal component. With Repeat off it creates an ad-hoc goal task; with it on it creates a rule and lets that rule generate the occurrences. The form shows only the rule's weekdays because time and duration already sit in the task fields. Editing the task never edits the rule; editing its schedule patches the linked rule and uses the existing regeneration behaviour.

**Repeat on and off while editing** — turning Repeat on for an ad-hoc goal task creates a rule from the task's time and duration, and the task becomes that rule's occurrence on its current date, so generation never adds a second task there. The chosen weekdays must include the task's own weekday. Turning Repeat off on a repeating task ends its schedule: the task is kept as an ad-hoc task, and the rule is deleted exactly as a rule delete does, taking its untouched pending tasks from the open week forward. These two conversions are the only writes that change a task's `occurrence_date`; while a task belongs to a rule it never changes.

**Task generation** — `add_tasks(user_id, from, to)` expands a user's rules into task rows for a date range, copying nullable schedule values. Reads never generate; a task is on screen because a write or the daily job put it there. Idempotent through `INSERT ... ON CONFLICT DO NOTHING` on `(goal_id, rule_id, occurrence_date)`, so no bookkeeping table is needed.

**Two triggers, no lazy reads** — a write that creates or changes a rule adds its current-window tasks in the same request. The hourly maintenance job advances a rolling window of 21 days using each user's own timezone, so tasks can exist without the app being opened. Locally the Compose scheduler invokes it through system cron; in production cron-job.org calls `POST /internal/jobs/hourly`. Both entrypoints call the same idempotent job function. Nothing else calls `add_tasks`.

**Dormant users are skipped** — the daily job only runs for users seen in the last 30 days; `users.last_seen_at` is refreshed on each authenticated request. Someone away longer has no window being written for them. Their first request back adds the window before anything is read, so they see a full calendar immediately and nothing was generated in the meantime.

**Generated window** — rule occurrences are generated 21 days ahead, today included, so Week's third week is filled even when today is the first day of the current week; rules do not populate dates beyond that window until it advances. Manually created tasks and tasks the user moves have no upper date limit, so they can exist later and appear in Week's `later_tasks` summary.

**Occurrence identity** — `occurrence_date` records the date a rule produced and never changes while the task belongs to that rule; only Repeat on and off while editing set or clear it. `scheduled_date` is where the user actually put it.

**Postpone** — `scheduled_date` moves and `occurrence_date` stays fixed. A goal task's `period_start` moves with it to the week it now sits in, so a task dragged to next Monday counts toward next week, and the week it left gets those hours back as not planned. Keeping the old week would credit work done next week to a week that is frozen by then, where it would count nowhere. Journal work keeps the `period_start` it was first scheduled with (see **Journal dates**); it counts toward no quota.

**No scheduling in the past** — a non-null `scheduled_date` is compared with today in the user's timezone. `POST /tasks`, a `PATCH /tasks/{id}` that supplies it, and a due-date write that derives it reject an earlier date with `422 validation_error`; future dates have no upper bound. An existing item becomes overdue naturally as time passes.

**Delete** — when the user deletes a task, a rule-generated one soft deletes (`status = DELETED`) so generation doesn't bring it back, and an ad-hoc goal task or Journal task hard deletes. A session This and following skips is kept the same way as `SKIPPED`: generation leaves it out too, but a later This and following dropped on or before its day brings it back, which never happens to a deleted one. Deleting a top-level Journal item cascades to its steps. Deleting with Week's This and following hard deletes the task and the rule's later unfinished tasks and deletes the rule, since nothing should generate them again. Removals the system does itself — a rule change, an area archive — are hard deletes, so the same occurrence can be generated again later.

**Extra tasks** — the user can add goal work beyond a rule (`rule_id` and `occurrence_date` NULL), and can add unlimited Journal work outside goals. Both sit outside the generated-task unique index. An ad-hoc goal task contributes its duration through `period_start`; Journal work has no goal quota.

**Catch-up on return** — past dormant time is not generated. The first authenticated request after more than 30 days restores only the current 21-day window; older empty dates stay empty.

**Frozen history** — when a week closes, each requirement's `target` and `done` are snapshotted to `period_results`. The scheduled job writes it at the week turn in the user's own timezone, and a closed week it missed is written on its next run; a user's first run reaches back to their signup week. Each week is frozen once, tracked by `users.last_frozen_week`; reads never write. Weeks frozen while goals were measured in blocks keep their numbers and read them as hours, one block to one hour.

**Weekly target follows active days** — a requirement is judged only on the days it was actually active that week. A `DAILY` habit's target is the number of days between `max(week_start, created_at, area.unarchived_at)` and `min(week_end, area.archived_at)`, so a habit added on Wednesday needs 5 of 5, not 7 of 7. `WEEKLY` habits stay 1 as long as one day was active. Goals keep their full `weekly_target` even when active for only part of a week, and goals with no `weekly_target` are not requirements. A requirement with no active day in a week gets no `period_results` row and the week reads empty for it. The area's two timestamps cannot express more than one archive cycle inside a week; the last one wins.

**Live current week** — the open week is computed from raw rows, so changing a quota mid-week takes effect immediately.

**Weekly progress** — every requirement in an area counts equally toward the area's percent. A goal contributes its done hours over `weekly_target`, a `DAILY` habit its checked days over its active days, and a `WEEKLY` habit 1 or 0; each is capped at 100%. The area's percent is the average of its requirements, and a week's percent is the average of its areas. There is no pass or fail: requirements that reach their target are shown as met counts, such as goals 2/3.

**Day squares** — each area shows its week as seven squares. A day is done when the area had at least one `DAILY` habit active that day and every one of them was checked. Goals and `WEEKLY` habits do not affect the squares. Squares are read from habit entries, for closed weeks too, so a deleted habit's squares go with it.

**Progress and Growth** — the Areas screen and Today's week panel show the open week, computed live. Growth shows closed weeks from `period_results`, newest first, 12 at a time, back to the signup week. Both use the same per-area shape and calculation; they differ only in the week they read and where it comes from.

**Only areas archive** — an area is a long-running commitment worth putting down and picking up, so it has `archived_at` and `unarchived_at`. Habits and goals don't: a habit is either tracked or dropped, and dropping one usually means replacing it. They have delete and nothing else.

**Archiving an area touches only the area row** — its habits, goals and rules are untouched; they simply stop being reachable while the area is archived, so restoring brings them all back as they were. Archiving removes the area's future pending tasks and their reminders; restoring does not bring them back, and generation resumes from today forward.

**Delete is hard everywhere** — deleting a habit removes its entries, deleting a goal removes its rules, tasks and reminders, deleting an area removes everything under it. `period_results` rows are never deleted, not even with their area, whose deletion only clears the row's `area_id`: they carry a snapshotted `title` and a `ref_id` that is not a foreign key, so past weeks keep reading after the thing they describe is gone. What is lost is the detail below the week — a deleted habit's day squares, a deleted goal's tasks on old calendars. Routine items are the exception; see **Routine delete is soft**.

**Areas delete from either state** — an active area can be deleted without archiving it first. The client confirms with a strong warning that the area's habits and goals go with it, along with their tasks and check-off history, and points to archive as the reversible way to put an area down.

**Routines** — daily checklists on their own page in the Goals & Habits sidebar. They stand apart from areas, goals, habits, tasks, Journal and Today, and never touch area progress, `period_results` or Growth. Items sit in three fixed slots — Morning, Noon and Evening — chosen when an item is added; Morning and Evening always show, Noon only while it has items. An item is a title and nothing else, and every item applies every day. Items are ordered by dragging within their slot.

**Routine sub-items** — an item can hold sub-items one level deep. On desktop, Tab while adding indents the new line under the item above and Shift+Tab outdents it; on a phone, Edit mode has an add-sub-item action. An existing item never changes level. Sub-items take their parent's slot. An item with sub-items is never checked directly: it is complete on a day when every sub-item active that day is checked. When its last sub-item is deleted, it becomes checkable on its own again.

**Routine day** — a routine date turns at `users.routine_day_start`, 02:00 by default, instead of midnight: it is the date of the user's local time minus that offset, so a check at 00:30 belongs to the previous date. Nothing resets the boxes; a new routine date simply has no check rows. The offset applies to Routines only — Today, Week, tasks, habits and period math keep midnight. Only the current routine date can be checked or unchecked; earlier dates are read-only and appear only in the stats. Changing the setting takes effect at once, and checks keep the date they were written with.

**Routine progress** — a day's completion is its checked top-level items over the top-level items active that day; sub-items never count on their own. An item is active from `created_on` up to, but not including, `deleted_on`, so adding an item never lowers earlier days and deleting one never rewrites them. Days with no active item are left out rather than read as 0%. The page header shows today's counts per slot, such as Morning 4/6 · Evening 1/5. Below the checklist, a 30-day strip has one square per day shaded by its completion, with 7-day and 30-day percentages beside it; per-slot and per-item percentages sit in a collapsed Details section, and per-slot figures use each item's current slot. The strip and percentages end at yesterday, because today is not over; today appears only in the header.

**Routine edit mode and settings** — the daily screen is checkboxes and numbers, and a checkbox ticks or unticks with one tap. Renaming, deleting, reordering, moving a top-level item to another slot and adding sub-items on a phone sit behind an Edit button. A gear button beside it opens the routine settings, which hold the day start.

**Routine delete is soft** — deleting an item sets `deleted_on` to the current routine date on it and on its sub-items. It leaves the page and stops counting from that date, and its checks stay, so earlier days keep their percentages. Unlike habits, Routines have no snapshot such as `period_results`; their history is read from the item rows themselves, so the rows have to stay. There is no archive screen and no restore.

**Routine exclusions** — no weekdays, times, durations, notes, reminders or custom slots; no yesterday, calendar or day-by-day view; no link to an area, habit or Today; no restoring a deleted item.

**Notifications** — what has a time can notify the phone: a task before it starts, and a block or a meal when it starts. Every open Goal or Journal task with a start time is included, five minutes ahead by default; one setting moves the lead for all tasks, from the start itself to an hour before, or turns task reminders off. A task planned or moved too late for its lead is announced at its start instead. One that has been announced is not announced again, unless its time or the lead changes. A block and a meal each have their own switch. Untimed work, finished, skipped and deleted tasks, tasks under an archived area and meals already eaten that day send nothing. Notifications are off until the user turns them on from the bell in the header.

**Delivery through ntfy** — reminders reach the phone through [ntfy](https://ntfy.sh), a push service with its own phone app, so they need no mobile app of ours, no device tokens and no push credentials. Each user has one random topic, and a phone subscribes to it once through an `ntfy://` link. Whoever knows a topic can read it, so it is long, shown only to its user and never logged. Titles pass through the ntfy server; `NTFY_BASE_URL` can name a self-hosted one instead of ntfy.sh, version 2.16 or later, since older ones cannot cancel a waiting message. ntfy.sh allows each IP address 250 messages a day, and a Vercel Function shares its address with strangers, so it can refuse one now and then; handing reminders over up to a day ahead leaves many hourly runs to try again. Only an account with a paid plan has a limit of its own, which the optional `NTFY_TOKEN` then uses. Reminders for tasks and blocks use ntfy's highest priority, the only one its app can keep ringing until it is dismissed. Meals use the next one, which still reaches a sleeping phone at once but sounds only once.

**ntfy keeps the time** — a Vercel Function ends with its response and cannot wait for a reminder's time, and a cron call every minute would run it 1,440 times a day for a handful of reminders. A reminder is therefore handed to ntfy ahead of its time, and ntfy delivers it to the minute. `ReminderService.sync` is the only place that does this: it works out the reminders of the next 24 hours, compares them with the `reminders` rows, which record what ntfy holds, and publishes, replaces or cancels the difference. A row is written before its request and completed by the answer, so a request that ntfy may have carried out without its answer arriving is made again. A cancel within seconds of its message is made twice, because ntfy.sh stores messages in batches and a cancel can overtake one. It runs after every write that can change them, before the response is sent, and as the last step of the hourly job, which brings in what has entered the window. With a whole day handed over, hours of missed runs lose nothing.

**Reminder identity** — a reminder's key is its kind, id, start in UTC and minutes before it, such as `task-481-20261228170000-5`, and is also its ntfy sequence ID. Publishing a key ntfy still holds replaces the waiting message, so a renamed task is announced by its new name. A new time is a new key: the ntfy app updates a notification it is still showing without a sound, so a moved task that kept its key could pass unheard.

**A reminder never fails anything else** — a write is committed before its sync starts, and an error in the sync is logged, not returned. A sync stops at the first message ntfy refuses, and the next one goes on from there; until then the notifications dialog says that some are missing. Requests to ntfy time out after three seconds, and writes that waited their turn behind a sync that failed do not try again themselves, so an unreachable server slows a write by a few seconds and the delays do not add up. In the hourly job neither one user's failure nor a failure of the whole step fails the job, because cron-job.org disables a job that keeps failing. Like generation, the job skips users who have been away for 30 days; their reminders come back with their first write or the next hourly run.

**Timezone-correct everywhere** — `scheduled_date`, `due_date` and an optional `start_time` are stored local; `users.timezone` holds an IANA name so DST is handled. The worker derives each user's today from their own timezone. Reminder times are converted to UTC each time they are worked out, so a clock change moves them with the local time.

**Configurable week start** — `users.week_start_day` decides where the week boundary falls, and `period_start` is computed from it rather than assuming ISO Monday.

---

## Open questions

**week\_start\_day changed mid-week** — tasks already generated carry a `period_start` computed from the old boundary. After the change the open week's quota looks at a different range and stops matching them. Options: apply the change from the next week, recompute `period_start` for the open week's tasks, or only allow the change at a week boundary. Decide in slice 3.

---

## Schema

### ER Diagram

```mermaid
erDiagram
    users ||--o{ areas : has
    users ||--o{ habits : has
    users ||--o{ goals : has
    users ||--o{ tasks : has
    users ||--o{ blocks : has
    users ||--o{ meals : has
    users ||--o| notification_settings : has
    users ||--o{ reminders : has
    users ||--o{ period_results : has
    users ||--o{ refresh_tokens : has
    users ||--o{ routine_items : has

    areas ||--o{ habits : contains
    areas ||--o{ goals : contains
    areas ||--o{ period_results : scored_in

    habits ||--o{ habit_entries : logs

    goals ||--o{ goal_rules : defines
    goals ||--o{ tasks : generates
    goal_rules ||--o{ tasks : produces
    tasks ||--o{ tasks : contains_steps

    routine_items ||--o{ routine_items : contains_sub_items
    routine_items ||--o{ routine_checks : logs

    users {
        bigint id PK
        text email
        text password_hash
        text timezone
        smallint week_start_day
        time routine_day_start
        timestamptz last_seen_at
        date last_frozen_week
        timestamptz created_at
    }

    refresh_tokens {
        bigint id PK
        bigint user_id FK
        text token_hash
        timestamptz expires_at
        timestamptz revoked_at
        timestamptz created_at
    }

    areas {
        bigint id PK
        bigint user_id FK
        text name
        text color
        timestamptz archived_at
        timestamptz unarchived_at
        timestamptz created_at
    }

    habits {
        bigint id PK
        bigint user_id FK
        bigint area_id FK
        text title
        text mode
        timestamptz created_at
    }

    habit_entries {
        bigint id PK
        bigint habit_id FK
        text period_type
        date period_start
        timestamptz completed_at
    }

    goals {
        bigint id PK
        bigint user_id FK
        bigint area_id FK
        text title
        int weekly_target
        timestamptz created_at
    }

    goal_rules {
        bigint id PK
        bigint goal_id FK
        smallint_array byweekday
        time start_time
        int duration_minutes
    }

    tasks {
        bigint id PK
        bigint user_id FK
        bigint goal_id FK
        bigint rule_id FK
        bigint parent_id FK
        text title
        date occurrence_date
        date scheduled_date
        date due_date
        text priority
        time start_time
        int duration_minutes
        time end_time
        date period_start
        text status
        timestamptz completed_at
        timestamptz created_at
    }

    blocks {
        bigint id PK
        bigint user_id FK
        text title
        smallint_array byweekday
        time start_time
        int duration_minutes
        boolean notify
        timestamptz created_at
    }

    period_results {
        bigint id PK
        bigint user_id FK
        bigint area_id FK
        date period_start
        text ref_type
        bigint ref_id
        text title
        int target
        numeric done
    }

    notification_settings {
        bigint user_id PK
        boolean enabled
        text topic
        text app_url
        smallint task_reminder_minutes
        timestamptz failed_at
        timestamptz created_at
    }

    reminders {
        bigint id PK
        bigint user_id FK
        text key
        timestamptz scheduled_at
        jsonb payload
        timestamptz created_at
    }

    routine_items {
        bigint id PK
        bigint user_id FK
        bigint parent_id FK
        text title
        text slot
        int position
        date created_on
        date deleted_on
    }

    routine_checks {
        bigint id PK
        bigint item_id FK
        date date
        timestamptz checked_at
    }
```

### Tables

#### users

| column | type | note |
|---|---|---|
| id | bigint | PK |
| email | text | unique |
| password_hash | text | |
| timezone | text | IANA, e.g. Europe/Istanbul |
| week_start_day | smallint | 1 = Monday |
| routine_day_start | time | default 02:00; when the routine date turns, used by Routines only |
| last_seen_at | timestamptz | refreshed on each authenticated request; the daily job skips users who have been away |
| last_frozen_week | date | nullable; start of the latest week whose results are frozen |
| created_at | timestamptz | |

#### refresh_tokens

| column | type | note |
|---|---|---|
| id | bigint | PK |
| user_id | bigint | FK -> users |
| token_hash | text | unique, sha256 of the token |
| expires_at | timestamptz | issued_at + 30 days |
| revoked_at | timestamptz | nullable |
| replaced_by_id | bigint | nullable, FK -> refresh_tokens, ON DELETE SET NULL; set only by rotation |
| created_at | timestamptz | |

```sql
CREATE INDEX ON refresh_tokens (user_id) WHERE revoked_at IS NULL;
```

#### areas

| column | type | note |
|---|---|---|
| id | bigint | PK |
| user_id | bigint | FK -> users |
| name | text | |
| color | text | one of the eight palette names, picked at creation |
| archived_at | timestamptz | nullable |
| unarchived_at | timestamptz | nullable, when the area last came back from the archive |
| created_at | timestamptz | |

#### habits

| column | type | note |
|---|---|---|
| id | bigint | PK |
| user_id | bigint | FK -> users |
| area_id | bigint | FK -> areas |
| title | text | |
| mode | text | DAILY \| WEEKLY |
| created_at | timestamptz | |

#### habit_entries

| column | type | note |
|---|---|---|
| id | bigint | PK |
| habit_id | bigint | FK -> habits |
| period_type | text | DAY \| WEEK |
| period_start | date | first day of the week when WEEK |
| completed_at | timestamptz | |

```sql
UNIQUE (habit_id, period_type, period_start)
```

#### goals

| column | type | note |
|---|---|---|
| id | bigint | PK |
| user_id | bigint | FK -> users |
| area_id | bigint | FK -> areas |
| title | text | |
| weekly_target | int | nullable, whole hours |
| created_at | timestamptz | |

#### goal_rules

| column | type | note |
|---|---|---|
| id | bigint | PK |
| goal_id | bigint | FK -> goals |
| byweekday | smallint[] | e.g. {1,3,5} |
| start_time | time | nullable |
| duration_minutes | int | 15-minute steps up to 1440; copied to each generated task |

#### tasks

| column | type | note |
|---|---|---|
| id | bigint | PK |
| user_id | bigint | FK -> users |
| goal_id | bigint | FK -> goals, nullable |
| rule_id | bigint | FK -> goal_rules, nullable |
| parent_id | bigint | nullable, self-FK -> tasks `ON DELETE CASCADE`; set only on a Journal step |
| title | text | |
| occurrence_date | date | nullable, the date the rule produced |
| scheduled_date | date | nullable only for Journal work; where the task currently appears in Today and Week |
| due_date | date | nullable, only on a top-level Journal item; setting it also sets `scheduled_date` |
| priority | text | nullable, HIGH \| MEDIUM \| LOW, only on a top-level Journal item |
| start_time | time | nullable |
| duration_minutes | int | 15-minute steps up to 1440; required on goal tasks, where it is the contribution to the goal's weekly target; nullable on Journal work |
| end_time | time | nullable, start_time + duration_minutes when both exist |
| period_start | date | nullable exactly when `scheduled_date` is null; on goal tasks the week `scheduled_date` falls in, moving with the task; on Journal work fixed when first scheduled |
| status | text | PENDING \| DONE \| DELETED \| SKIPPED |
| completed_at | timestamptz | nullable |
| created_at | timestamptz | |

```sql
CREATE UNIQUE INDEX ON tasks (goal_id, rule_id, occurrence_date)
WHERE occurrence_date IS NOT NULL;

CREATE INDEX ON tasks (parent_id)
WHERE parent_id IS NOT NULL;
```

Task shape constraints:

```sql
CHECK (goal_id IS NULL OR scheduled_date IS NOT NULL)
CHECK ((scheduled_date IS NULL) = (period_start IS NULL))
CHECK (start_time IS NULL OR scheduled_date IS NOT NULL)
CHECK (due_date IS NULL OR (goal_id IS NULL AND parent_id IS NULL))
CHECK (parent_id IS NULL OR goal_id IS NULL)
CHECK (priority IS NULL OR priority IN ('HIGH', 'MEDIUM', 'LOW'))
CHECK (priority IS NULL OR (goal_id IS NULL AND parent_id IS NULL))
CHECK (goal_id IS NULL OR duration_minutes IS NOT NULL)
```

The service additionally verifies that a parent belongs to the same user, is goal-less and top-level, and never lets a step receive another step. A step has only a title when created; a later planning write may give it schedule fields.

Duration does not change occurrence identity: a four-hour occurrence is still one task row. Separate times on the same day still require separate rules.

`goal_rules.duration_minutes` is `NOT NULL`, and both tables carry the same check, so a goal's hours always come in whole quarters:

```sql
CHECK (duration_minutes BETWEEN 15 AND 1440 AND duration_minutes % 15 = 0)
```

#### blocks

| column | type | note |
|---|---|---|
| id | bigint | PK |
| user_id | bigint | FK -> users |
| title | text | |
| byweekday | smallint[] | the weekdays it starts on, e.g. {1,2,3,4,5} |
| start_time | time | |
| duration_minutes | int | 1 to 1440, any minute; past midnight the block runs into the next day |
| notify | boolean | default true; whether its start notifies |
| created_at | timestamptz | |

```sql
CHECK (cardinality(byweekday) BETWEEN 1 AND 7)
CHECK (byweekday <@ ARRAY[1, 2, 3, 4, 5, 6, 7]::smallint[])
CHECK (duration_minutes BETWEEN 1 AND 1440)

CREATE INDEX ON blocks (user_id);
```

#### period_results

| column | type | note |
|---|---|---|
| id | bigint | PK |
| user_id | bigint | FK -> users |
| area_id | bigint | nullable, FK -> areas `ON DELETE SET NULL` |
| period_start | date | |
| ref_type | text | HABIT \| GOAL |
| ref_id | bigint | habits.id or goals.id — not a foreign key |
| title | text | snapshot of the habit or goal title |
| target | int | days or weeks for habits, hours for goals |
| done | numeric(6,2) | goal rows snapshot `COALESCE(SUM(tasks.duration_minutes), 0) / 60` for completed tasks, so it can be fractional; rows frozen before hours hold blocks, read as hours |

```sql
UNIQUE (ref_type, ref_id, period_start)
```

#### notification_settings

No row until notifications are first changed.

| column | type | note |
|---|---|---|
| user_id | bigint | PK, FK -> users |
| enabled | boolean | |
| topic | text | unique, random; kept while notifications are off, so the phone stays subscribed |
| app_url | text | nullable; the web client's origin, which a tapped notification opens |
| task_reminder_minutes | smallint | nullable, 0 to 60, default 5; null sends none for tasks |
| failed_at | timestamptz | nullable; set while ntfy has not taken every reminder it should hold |
| created_at | timestamptz | |

#### reminders

One row per reminder handed to ntfy, deleted when it is cancelled or an hour after its time. Until then a delivered one keeps its task, which starts at most an hour later, from being announced twice.

| column | type | note |
|---|---|---|
| id | bigint | PK |
| user_id | bigint | FK -> users |
| key | text | kind, id, UTC start and minutes before it; the ntfy sequence ID |
| scheduled_at | timestamptz | UTC, when ntfy delivers it |
| payload | jsonb | nullable; title, message, priority and link as ntfy has them, null while a request is unanswered |
| sent_at | timestamptz | when it was last handed to ntfy |

```sql
UNIQUE (user_id, key)
```

#### routine_items

| column | type | note |
|---|---|---|
| id | bigint | PK |
| user_id | bigint | FK -> users |
| parent_id | bigint | nullable, self-FK -> routine_items `ON DELETE CASCADE`; set only on a sub-item |
| title | text | |
| slot | text | MORNING \| NOON \| EVENING on a top-level item; null on a sub-item, which takes its parent's |
| position | int | order within the slot, or within the parent for a sub-item |
| created_on | date | routine date the item was added |
| deleted_on | date | nullable, routine date the item was deleted |

```sql
CHECK ((parent_id IS NULL) = (slot IS NOT NULL))
CHECK (slot IS NULL OR slot IN ('MORNING', 'NOON', 'EVENING'))
CHECK (deleted_on IS NULL OR deleted_on >= created_on)

CREATE INDEX ON routine_items (user_id) WHERE deleted_on IS NULL;
CREATE INDEX ON routine_items (parent_id) WHERE parent_id IS NOT NULL;
```

The service additionally verifies that a parent belongs to the same user, is top-level and is not deleted, so nesting stays one level deep. Rows are never hard-deleted by the user; see **Routine delete is soft**.

#### routine_checks

| column | type | note |
|---|---|---|
| id | bigint | PK |
| item_id | bigint | FK -> routine_items |
| date | date | the routine date that was checked |
| checked_at | timestamptz | |

```sql
UNIQUE (item_id, date)
```

A row is written only for an item without sub-items active on that date; a parent's state is derived from its sub-items. Unchecking is a hard delete, as with habit entries.
