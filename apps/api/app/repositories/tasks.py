from datetime import date, datetime, time
from decimal import Decimal
from typing import NamedTuple

from sqlalchemy import Select, and_, case, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, aliased

from app.models import Area, Goal, GoalRule, Task, TaskStatus


class StepSummary(NamedTuple):
    title: str
    done: int
    total: int


class TimedTask(NamedTuple):
    id: int
    title: str
    scheduled_date: date
    start_time: time
    end_time: time | None


class TaskRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_active_rules_for_user(self, *, user_id: int) -> list[tuple[Goal, GoalRule]]:
        query = (
            select(Goal, GoalRule)
            .join(GoalRule, GoalRule.goal_id == Goal.id)
            .join(Area, Goal.area_id == Area.id)
            .where(
                Goal.user_id == user_id,
                Area.user_id == user_id,
                Area.archived_at.is_(None),
            )
            .order_by(Goal.id, GoalRule.id)
        )
        return [(goal, rule) for goal, rule in self.session.execute(query)]

    def list_for_today(self, *, user_id: int, target_date: date) -> list[Task]:
        query = (
            self._select_visible_tasks_for_user(user_id=user_id)
            .where(Task.scheduled_date == target_date)
            .order_by(Task.start_time.asc().nulls_last(), Task.id)
        )
        return list(self.session.scalars(query))

    def list_left_behind(self, *, user_id: int, today: date) -> list[Task]:
        """Pending Journal work from earlier days, of any age. Goal work never waits here: the
        hours of a missed session are already free again in its week."""
        query = (
            select(Task)
            .where(
                Task.user_id == user_id,
                Task.goal_id.is_(None),
                Task.status == TaskStatus.PENDING.value,
                Task.scheduled_date < today,
            )
            .order_by(Task.scheduled_date, Task.start_time.asc().nulls_last(), Task.id)
        )
        return list(self.session.scalars(query))

    def list_active_journal_items(self, *, user_id: int) -> list[Task]:
        journal_time = case(
            (Task.due_date.is_not(None), Task.start_time),
            else_=None,
        )
        query = (
            select(Task)
            .where(
                Task.user_id == user_id,
                Task.goal_id.is_(None),
                Task.parent_id.is_(None),
                Task.status == TaskStatus.PENDING.value,
            )
            .order_by(
                Task.due_date.asc().nulls_last(),
                journal_time.asc().nulls_last(),
                Task.created_at,
                Task.id,
            )
        )
        return list(self.session.scalars(query))

    def list_completed_journal_items(self, *, user_id: int) -> list[Task]:
        query = (
            select(Task)
            .where(
                Task.user_id == user_id,
                Task.goal_id.is_(None),
                Task.parent_id.is_(None),
                Task.status == TaskStatus.DONE.value,
            )
            .order_by(Task.completed_at.desc().nulls_last(), Task.id.desc())
        )
        return list(self.session.scalars(query))

    def list_journal_steps(self, *, user_id: int, parent_ids: list[int]) -> list[Task]:
        if not parent_ids:
            return []
        query = (
            select(Task)
            .where(
                Task.user_id == user_id,
                Task.goal_id.is_(None),
                Task.parent_id.in_(parent_ids),
                Task.status.in_([TaskStatus.PENDING.value, TaskStatus.DONE.value]),
            )
            .order_by(Task.created_at, Task.id)
        )
        return list(self.session.scalars(query))

    def list_for_week(
        self,
        *,
        user_id: int,
        week_start: date,
        week_end: date,
    ) -> list[Task]:
        query = (
            self._select_visible_tasks_for_user(user_id=user_id)
            .where(
                Task.scheduled_date >= week_start,
                Task.scheduled_date <= week_end,
            )
            .order_by(
                Task.scheduled_date,
                Task.start_time.asc().nulls_last(),
                Task.id,
            )
        )
        return list(self.session.scalars(query))

    def list_later_tasks(
        self,
        *,
        user_id: int,
        cutoff_date: date,
    ) -> list[Task]:
        query = (
            self._select_visible_tasks_for_user(user_id=user_id)
            .where(
                Task.scheduled_date > cutoff_date,
                or_(
                    Task.occurrence_date.is_(None),
                    Task.scheduled_date != Task.occurrence_date,
                ),
            )
            .order_by(
                Task.scheduled_date,
                Task.start_time.asc().nulls_last(),
                Task.id,
            )
        )
        return list(self.session.scalars(query))

    def list_timed_pending(
        self,
        *,
        user_id: int,
        from_date: date,
        to_date: date,
    ) -> list[TimedTask]:
        """Open tasks with a start time in a date range. Columns rather than tasks, so a title a
        bulk write has just changed is read from the database, not from the session."""
        query = (
            self._select_visible_tasks_for_user(user_id=user_id)
            .where(
                Task.status == TaskStatus.PENDING.value,
                Task.start_time.is_not(None),
                Task.scheduled_date >= from_date,
                Task.scheduled_date <= to_date,
            )
            .with_only_columns(
                Task.id,
                Task.title,
                Task.scheduled_date,
                Task.start_time,
                Task.end_time,
            )
            .order_by(Task.scheduled_date, Task.start_time, Task.id)
        )
        return [TimedTask(*row) for row in self.session.execute(query)]

    def list_step_summaries(
        self,
        *,
        user_id: int,
        task_ids: list[int],
    ) -> dict[int, StepSummary]:
        """Each task's title with its done and total steps, read in one query."""
        if not task_ids:
            return {}
        step = aliased(Task)
        query = (
            select(
                Task.id,
                Task.title,
                func.count(step.id).filter(step.status == TaskStatus.DONE.value),
                func.count(step.id),
            )
            .outerjoin(
                step,
                and_(
                    step.parent_id == Task.id,
                    step.user_id == user_id,
                    step.status.in_([TaskStatus.PENDING.value, TaskStatus.DONE.value]),
                ),
            )
            .where(Task.user_id == user_id, Task.id.in_(task_ids))
            .group_by(Task.id, Task.title)
        )
        return {
            task_id: StepSummary(title=title, done=done, total=total)
            for task_id, title, done, total in self.session.execute(query)
        }

    def sum_done_hours_by_goal(self, *, user_id: int, period_start: date) -> dict[int, Decimal]:
        query = (
            select(Task.goal_id, func.coalesce(func.sum(Task.duration_minutes), 0))
            .where(
                Task.user_id == user_id,
                Task.goal_id.is_not(None),
                Task.period_start == period_start,
                Task.status == TaskStatus.DONE.value,
            )
            .group_by(Task.goal_id)
        )
        return {goal_id: Decimal(minutes) / 60 for goal_id, minutes in self.session.execute(query)}

    def sum_week_hours_by_goal(
        self,
        *,
        user_id: int,
        period_start: date,
        today: date,
    ) -> dict[int, tuple[Decimal, Decimal]]:
        """Each goal's done hours in a week, and its pending hours on today or a later day."""
        done_minutes = func.coalesce(
            func.sum(Task.duration_minutes).filter(Task.status == TaskStatus.DONE.value),
            0,
        )
        planned_minutes = func.coalesce(
            func.sum(Task.duration_minutes).filter(
                Task.status == TaskStatus.PENDING.value,
                Task.scheduled_date >= today,
            ),
            0,
        )
        query = (
            select(Task.goal_id, done_minutes, planned_minutes)
            .where(
                Task.user_id == user_id,
                Task.goal_id.is_not(None),
                Task.period_start == period_start,
            )
            .group_by(Task.goal_id)
        )
        return {
            goal_id: (Decimal(done) / 60, Decimal(planned) / 60)
            for goal_id, done, planned in self.session.execute(query)
        }

    def get_task_and_lock(self, *, task_id: int, user_id: int) -> Task | None:
        return self.session.scalar(
            self._select_visible_tasks_for_user(user_id=user_id)
            .where(Task.id == task_id)
            .with_for_update(of=Task)
        )

    def create(
        self,
        *,
        user_id: int,
        goal_id: int | None,
        parent_id: int | None,
        title: str,
        scheduled_date: date | None,
        due_date: date | None,
        priority: str | None,
        start_time: time | None,
        duration_minutes: int | None,
        end_time: time | None,
        period_start: date | None,
    ) -> Task:
        task = Task(
            user_id=user_id,
            goal_id=goal_id,
            parent_id=parent_id,
            rule_id=None,
            title=title,
            occurrence_date=None,
            scheduled_date=scheduled_date,
            due_date=due_date,
            priority=priority,
            start_time=start_time,
            duration_minutes=duration_minutes,
            end_time=end_time,
            period_start=period_start,
        )
        self.session.add(task)
        self.session.flush()
        return task

    def update(
        self,
        *,
        task: Task,
        title: str,
        scheduled_date: date | None,
        due_date: date | None,
        priority: str | None,
        start_time: time | None,
        duration_minutes: int | None,
        end_time: time | None,
        period_start: date | None,
        update_title: bool,
        update_scheduled_date: bool,
        update_due_date: bool,
        update_priority: bool,
        update_start_time: bool,
        update_duration_minutes: bool,
        update_end_time: bool,
        update_period_start: bool,
    ) -> Task:
        if update_title:
            task.title = title
        if update_scheduled_date:
            task.scheduled_date = scheduled_date
        if update_due_date:
            task.due_date = due_date
        if update_priority:
            task.priority = priority
        if update_start_time:
            task.start_time = start_time
        if update_duration_minutes:
            task.duration_minutes = duration_minutes
        if update_end_time:
            task.end_time = end_time
        if update_period_start:
            task.period_start = period_start
        self.session.flush()
        return task

    def clear_pending_step_plans(self, *, parent_id: int, user_id: int) -> None:
        query = (
            update(Task)
            .where(
                Task.parent_id == parent_id,
                Task.user_id == user_id,
                Task.status == TaskStatus.PENDING.value,
            )
            .values(
                scheduled_date=None,
                period_start=None,
                start_time=None,
                end_time=None,
            )
            .execution_options(synchronize_session=False)
        )
        self.session.execute(query)

    def set_rule(
        self,
        *,
        task: Task,
        rule_id: int | None,
        occurrence_date: date | None,
    ) -> Task:
        task.rule_id = rule_id
        task.occurrence_date = occurrence_date
        self.session.flush()
        return task

    def delete(self, *, task: Task) -> None:
        if task.occurrence_date is None:
            self.session.delete(task)
            return
        task.status = TaskStatus.DELETED.value
        task.completed_at = None
        self.session.flush()

    def hard_delete(self, *, task: Task) -> None:
        self.session.delete(task)
        self.session.flush()

    def complete(self, *, task: Task, completed_at: datetime) -> None:
        if task.status == TaskStatus.DONE.value:
            return
        task.status = TaskStatus.DONE.value
        task.completed_at = completed_at
        self.session.flush()

    def uncomplete(self, *, task: Task) -> None:
        if task.status == TaskStatus.PENDING.value:
            return
        task.status = TaskStatus.PENDING.value
        task.completed_at = None
        self.session.flush()

    def rename_goal_tasks(self, *, goal_id: int, user_id: int, title: str) -> None:
        query = (
            update(Task).where(Task.goal_id == goal_id, Task.user_id == user_id).values(title=title)
        )
        self.session.execute(query)

    def add_generated_tasks(self, *, task_values: list[dict[str, object]]) -> None:
        if not task_values:
            return

        query = insert(Task).values(task_values).on_conflict_do_nothing()
        self.session.execute(query)

    def delete_untouched_pending_tasks_for_rule(
        self,
        *,
        rule_id: int,
        user_id: int,
        from_date: date,
        start_time: time | None,
        duration_minutes: int,
        keep_task_id: int | None = None,
    ) -> None:
        query = delete(Task).where(
            Task.rule_id == rule_id,
            Task.user_id == user_id,
            Task.occurrence_date >= from_date,
            Task.status == TaskStatus.PENDING.value,
            Task.scheduled_date == Task.occurrence_date,
            Task.start_time.is_(None) if start_time is None else Task.start_time == start_time,
            Task.duration_minutes == duration_minutes,
        )
        if keep_task_id is not None:
            query = query.where(Task.id != keep_task_id)
        self.session.execute(query)

    def skip_pending_tasks_for_rule(
        self,
        *,
        rule_id: int,
        user_id: int,
        from_date: date,
        before_date: date,
    ) -> None:
        """Mark a rule's pending tasks on the days from `from_date` up to `before_date` skipped,
        keeping the rows so generation does not bring them back."""
        query = (
            update(Task)
            .where(
                Task.rule_id == rule_id,
                Task.user_id == user_id,
                Task.status == TaskStatus.PENDING.value,
                Task.scheduled_date >= from_date,
                Task.scheduled_date < before_date,
            )
            .values(status=TaskStatus.SKIPPED.value, completed_at=None)
            .execution_options(synchronize_session="fetch")
        )
        self.session.execute(query)

    def skip_rule_occurrences(
        self,
        *,
        rule_id: int,
        user_id: int,
        occurrence_dates: list[date],
    ) -> None:
        """Mark a rule's pending tasks for these dates skipped, keeping the rows so generation
        leaves the dates empty."""
        if not occurrence_dates:
            return
        query = (
            update(Task)
            .where(
                Task.rule_id == rule_id,
                Task.user_id == user_id,
                Task.status == TaskStatus.PENDING.value,
                Task.occurrence_date.in_(occurrence_dates),
            )
            .values(status=TaskStatus.SKIPPED.value, completed_at=None)
            .execution_options(synchronize_session="fetch")
        )
        self.session.execute(query)

    def delete_skipped_tasks_for_rule(
        self,
        *,
        rule_id: int,
        user_id: int,
        from_date: date,
    ) -> None:
        """Remove a rule's skipped tasks from an occurrence date on, so generation adds them
        again. Tasks the user deleted keep their rows and stay away."""
        query = delete(Task).where(
            Task.rule_id == rule_id,
            Task.user_id == user_id,
            Task.occurrence_date >= from_date,
            Task.status == TaskStatus.SKIPPED.value,
        )
        self.session.execute(query)

    def get_rule_occurrence(
        self,
        *,
        rule_id: int,
        user_id: int,
        occurrence_date: date,
    ) -> Task | None:
        return self.session.scalar(
            select(Task).where(
                Task.rule_id == rule_id,
                Task.user_id == user_id,
                Task.occurrence_date == occurrence_date,
            )
        )

    def delete_unfinished_tasks_for_rule(
        self,
        *,
        rule_id: int,
        user_id: int,
        from_date: date,
    ) -> None:
        """Remove a rule's unfinished tasks, deleted and skipped ones included, from an occurrence
        date on; done work stays."""
        query = delete(Task).where(
            Task.rule_id == rule_id,
            Task.user_id == user_id,
            Task.occurrence_date >= from_date,
            Task.status != TaskStatus.DONE.value,
        )
        self.session.execute(query)

    def delete_pending_tasks_for_area(
        self,
        *,
        area_id: int,
        user_id: int,
        from_date: date,
    ) -> None:
        goal_ids = select(Goal.id).where(
            Goal.area_id == area_id,
            Goal.user_id == user_id,
        )
        query = delete(Task).where(
            Task.user_id == user_id,
            Task.goal_id.in_(goal_ids),
            Task.scheduled_date >= from_date,
            Task.status == TaskStatus.PENDING.value,
        )
        self.session.execute(query)

    def _select_visible_tasks_for_user(self, *, user_id: int) -> Select[tuple[Task]]:
        """Select pending and done tasks that are standalone or under an active area."""
        return (
            select(Task)
            .outerjoin(Goal, Task.goal_id == Goal.id)
            .outerjoin(Area, Goal.area_id == Area.id)
            .where(
                Task.user_id == user_id,
                Task.status.in_([TaskStatus.PENDING.value, TaskStatus.DONE.value]),
                or_(
                    Task.goal_id.is_(None),
                    and_(
                        Goal.user_id == user_id,
                        Area.user_id == user_id,
                        Area.archived_at.is_(None),
                    ),
                ),
            )
        )
