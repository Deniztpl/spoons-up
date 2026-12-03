from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AlreadyCheckedError, NotFoundError, ValidationAppError
from app.core.periods import get_routine_date
from app.models import RoutineItem, RoutineSlot, User
from app.repositories.routines import RoutineRepository
from app.repositories.users import UserRepository
from app.schemas.routines import (
    CheckRoutineItemRequest,
    CreateRoutineItemRequest,
    RoutineCheckResponse,
    RoutineDayStat,
    RoutineItemResponse,
    RoutineItemStat,
    RoutineItemView,
    RoutineSettingsResponse,
    RoutineSlotStat,
    RoutineSlotView,
    RoutinesResponse,
    RoutineStats,
    RoutineSubItemView,
    UpdateRoutineItemRequest,
    UpdateRoutineSettingsRequest,
)

STATS_DAYS = 30
SHORT_STATS_DAYS = 7
SLOT_ORDER = (RoutineSlot.MORNING, RoutineSlot.NOON, RoutineSlot.EVENING)


class RoutineService:
    def __init__(
        self,
        session: Session,
        routine_repository: RoutineRepository,
        user_repository: UserRepository,
    ) -> None:
        self.session = session
        self.routine_repository = routine_repository
        self.user_repository = user_repository

    def get(self, *, user_id: int) -> RoutinesResponse:
        with self.session.begin():
            user = self._get_user(user_id=user_id)
            today = self._routine_date(user)
            first_day = today - timedelta(days=STATS_DAYS)
            items = self.routine_repository.list_items_since(user_id=user_id, since=first_day)
            checks = self.routine_repository.list_checks(
                user_id=user_id,
                from_date=first_day,
                to_date=today,
            )
            board = _RoutineBoard(items, {(check.item_id, check.date) for check in checks})
            response = RoutinesResponse(
                date=today,
                day_start=user.routine_day_start,
                slots=[board.slot_view(slot, today) for slot in SLOT_ORDER],
                stats=board.stats(today),
            )
        return response

    def create_item(
        self,
        payload: CreateRoutineItemRequest,
        *,
        user_id: int,
    ) -> RoutineItemResponse:
        with self.session.begin():
            user = self._get_user(user_id=user_id)
            today = self._routine_date(user)
            parent_id = int(payload.parent_id) if payload.parent_id is not None else None
            slot = payload.slot
            if parent_id is not None:
                parent = self._get_owned_item(item_id=parent_id, user_id=user_id)
                if parent.parent_id is not None:
                    raise ValidationAppError({"parent_id": "A sub-item cannot hold sub-items"})
                siblings = self.routine_repository.list_active_siblings(
                    user_id=user_id,
                    slot=None,
                    parent_id=parent.id,
                )
                if not siblings:
                    # From its first sub-item on, the parent's state comes from its sub-items.
                    self.routine_repository.delete_check(item_id=parent.id, check_date=today)
            else:
                siblings = self.routine_repository.list_active_siblings(
                    user_id=user_id,
                    slot=slot,
                    parent_id=None,
                )
            item = self.routine_repository.create_item(
                user_id=user_id,
                parent_id=parent_id,
                title=payload.title,
                slot=slot,
                position=max((sibling.position for sibling in siblings), default=0) + 1,
                created_on=today,
            )
            response = RoutineItemResponse.model_validate(item)
        return response

    def update_item(
        self,
        payload: UpdateRoutineItemRequest,
        *,
        item_id: int,
        user_id: int,
    ) -> RoutineItemResponse:
        with self.session.begin():
            item = self._get_owned_item(item_id=item_id, user_id=user_id)
            if payload.slot is not None and item.parent_id is not None:
                raise ValidationAppError({"slot": "A sub-item takes its parent's slot"})

            moving = payload.slot is not None and payload.slot.value != item.slot
            if moving:
                self.routine_repository.set_order(items=self._siblings_without(item))
            self.routine_repository.update_item(item=item, title=payload.title, slot=payload.slot)

            if moving or payload.position is not None:
                siblings = self._siblings_without(item)
                last = len(siblings) + 1
                position = last if payload.position is None else min(payload.position, last)
                siblings.insert(position - 1, item)
                self.routine_repository.set_order(items=siblings)
            response = RoutineItemResponse.model_validate(item)
        return response

    def delete_item(self, *, item_id: int, user_id: int) -> None:
        with self.session.begin():
            user = self._get_user(user_id=user_id)
            today = self._routine_date(user)
            item = self._get_owned_item(item_id=item_id, user_id=user_id)
            sub_items = (
                self.routine_repository.list_active_siblings(
                    user_id=user_id,
                    slot=None,
                    parent_id=item.id,
                )
                if item.parent_id is None
                else []
            )
            self.routine_repository.soft_delete(items=[item, *sub_items], deleted_on=today)
            self.routine_repository.set_order(items=self._siblings_without(item))

    def check(
        self,
        payload: CheckRoutineItemRequest,
        *,
        item_id: int,
        user_id: int,
    ) -> RoutineCheckResponse:
        try:
            with self.session.begin():
                user = self._get_user(user_id=user_id)
                today = self._routine_date(user)
                item = self._get_owned_item(item_id=item_id, user_id=user_id)
                _require_current_date(payload.date, today=today)
                if item.parent_id is None and self.routine_repository.list_active_siblings(
                    user_id=user_id,
                    slot=None,
                    parent_id=item.id,
                ):
                    raise ValidationAppError(
                        {"item_id": "An item with sub-items is checked through them"}
                    )
                check = self.routine_repository.create_check(item_id=item.id, check_date=today)
                response = RoutineCheckResponse.model_validate(check)
        except IntegrityError as exc:
            raise AlreadyCheckedError("Item is already checked for this date") from exc
        return response

    def uncheck(self, *, item_id: int, user_id: int, target_date: date) -> None:
        with self.session.begin():
            user = self._get_user(user_id=user_id)
            today = self._routine_date(user)
            item = self._get_owned_item(item_id=item_id, user_id=user_id)
            _require_current_date(target_date, today=today)
            self.routine_repository.delete_check(item_id=item.id, check_date=today)

    def update_settings(
        self,
        payload: UpdateRoutineSettingsRequest,
        *,
        user_id: int,
    ) -> RoutineSettingsResponse:
        with self.session.begin():
            user = self._get_user(user_id=user_id)
            self.user_repository.set_routine_day_start(
                user=user,
                day_start=time.fromisoformat(payload.day_start),
            )
            response = RoutineSettingsResponse(day_start=user.routine_day_start)
        return response

    def _siblings_without(self, item: RoutineItem) -> list[RoutineItem]:
        siblings = self.routine_repository.list_active_siblings(
            user_id=item.user_id,
            slot=RoutineSlot(item.slot) if item.slot is not None else None,
            parent_id=item.parent_id,
        )
        return [sibling for sibling in siblings if sibling.id != item.id]

    def _get_owned_item(self, *, item_id: int, user_id: int) -> RoutineItem:
        item = self.routine_repository.get_active_for_user(item_id=item_id, user_id=user_id)
        if item is None:
            raise NotFoundError
        return item

    def _get_user(self, *, user_id: int) -> User:
        user = self.user_repository.get_by_id(user_id)
        if user is None:
            raise NotFoundError
        return user

    @staticmethod
    def _routine_date(user: User) -> date:
        local_now = datetime.now(ZoneInfo(user.timezone))
        return get_routine_date(local_now, day_start=user.routine_day_start)


class _RoutineBoard:
    """The user's items and checks, read day by day."""

    def __init__(self, items: list[RoutineItem], checked: set[tuple[int, date]]) -> None:
        self.top_level = [item for item in items if item.parent_id is None]
        self.sub_items: dict[int, list[RoutineItem]] = defaultdict(list)
        for item in items:
            if item.parent_id is not None:
                self.sub_items[item.parent_id].append(item)
        self.checked = checked

    def slot_view(self, slot: RoutineSlot, today: date) -> RoutineSlotView:
        items = [
            self._item_view(item, today)
            for item in self.top_level
            if item.slot == slot.value and _is_active(item, today)
        ]
        return RoutineSlotView(
            slot=slot,
            done=sum(1 for item in items if item.checked),
            total=len(items),
            items=items,
        )

    def stats(self, today: date) -> RoutineStats:
        days = [today - timedelta(days=offset) for offset in range(STATS_DAYS, 0, -1)]
        recent = days[-SHORT_STATS_DAYS:]
        current = [item for item in self.top_level if item.deleted_on is None]
        return RoutineStats(
            days=[
                RoutineDayStat(date=day, percent=self._percent(self.top_level, [day]))
                for day in days
            ],
            last_7=self._percent(self.top_level, recent),
            last_30=self._percent(self.top_level, days),
            slots=[
                RoutineSlotStat(
                    slot=slot,
                    last_7=self._percent(self._in_slot(slot), recent),
                    last_30=self._percent(self._in_slot(slot), days),
                )
                for slot in SLOT_ORDER
            ],
            items=[
                RoutineItemStat(
                    id=str(item.id),
                    title=item.title,
                    slot=RoutineSlot(item.slot),
                    last_7=self._percent([item], recent),
                    last_30=self._percent([item], days),
                )
                for slot in SLOT_ORDER
                for item in current
                if item.slot == slot.value
            ],
        )

    def _item_view(self, item: RoutineItem, today: date) -> RoutineItemView:
        sub_items = [
            RoutineSubItemView(
                id=str(sub_item.id),
                title=sub_item.title,
                position=sub_item.position,
                checked=(sub_item.id, today) in self.checked,
            )
            for sub_item in self._active_sub_items(item, today)
        ]
        return RoutineItemView(
            id=str(item.id),
            title=item.title,
            position=item.position,
            checked=self._is_done(item, today),
            sub_items=sub_items,
        )

    def _in_slot(self, slot: RoutineSlot) -> list[RoutineItem]:
        """Top-level items whose current slot is `slot`."""
        return [item for item in self.top_level if item.slot == slot.value]

    def _active_sub_items(self, item: RoutineItem, day: date) -> list[RoutineItem]:
        return [sub_item for sub_item in self.sub_items[item.id] if _is_active(sub_item, day)]

    def _is_done(self, item: RoutineItem, day: date) -> bool:
        sub_items = self._active_sub_items(item, day)
        if sub_items:
            return all((sub_item.id, day) in self.checked for sub_item in sub_items)
        return (item.id, day) in self.checked

    def _percent(self, items: list[RoutineItem], days: Iterable[date]) -> int | None:
        """Checked item-days over active item-days, or None when nothing was active."""
        done = total = 0
        for day in days:
            for item in items:
                if _is_active(item, day):
                    total += 1
                    done += self._is_done(item, day)
        if total == 0:
            return None
        ratio = Decimal(done) * 100 / Decimal(total)
        return int(ratio.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _is_active(item: RoutineItem, day: date) -> bool:
    return item.created_on <= day and (item.deleted_on is None or day < item.deleted_on)


def _require_current_date(target_date: date, *, today: date) -> None:
    if target_date != today:
        raise ValidationAppError({"date": "Only the current routine date can change"})
