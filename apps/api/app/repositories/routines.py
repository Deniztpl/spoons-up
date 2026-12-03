from datetime import date

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.models import RoutineCheck, RoutineItem, RoutineSlot


class RoutineRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_items_since(self, *, user_id: int, since: date) -> list[RoutineItem]:
        """List the user's items still active on or after `since`, deleted ones included."""
        query = (
            select(RoutineItem)
            .where(
                RoutineItem.user_id == user_id,
                or_(RoutineItem.deleted_on.is_(None), RoutineItem.deleted_on > since),
            )
            .order_by(RoutineItem.position, RoutineItem.id)
        )
        return list(self.session.scalars(query))

    def get_active_for_user(self, *, item_id: int, user_id: int) -> RoutineItem | None:
        return self.session.scalar(
            select(RoutineItem).where(
                RoutineItem.id == item_id,
                RoutineItem.user_id == user_id,
                RoutineItem.deleted_on.is_(None),
            )
        )

    def list_active_siblings(
        self,
        *,
        user_id: int,
        slot: RoutineSlot | None,
        parent_id: int | None,
    ) -> list[RoutineItem]:
        """List the active items sharing a slot, or the active sub-items of a parent."""
        query = select(RoutineItem).where(
            RoutineItem.user_id == user_id,
            RoutineItem.deleted_on.is_(None),
        )
        if parent_id is not None:
            query = query.where(RoutineItem.parent_id == parent_id)
        else:
            query = query.where(
                RoutineItem.parent_id.is_(None),
                RoutineItem.slot == (slot.value if slot is not None else None),
            )
        return list(self.session.scalars(query.order_by(RoutineItem.position, RoutineItem.id)))

    def list_checks(
        self,
        *,
        user_id: int,
        from_date: date,
        to_date: date,
    ) -> list[RoutineCheck]:
        query = (
            select(RoutineCheck)
            .join(RoutineItem, RoutineCheck.item_id == RoutineItem.id)
            .where(
                RoutineItem.user_id == user_id,
                RoutineCheck.date >= from_date,
                RoutineCheck.date <= to_date,
            )
        )
        return list(self.session.scalars(query))

    def create_item(
        self,
        *,
        user_id: int,
        parent_id: int | None,
        title: str,
        slot: RoutineSlot | None,
        position: int,
        created_on: date,
    ) -> RoutineItem:
        item = RoutineItem(
            user_id=user_id,
            parent_id=parent_id,
            title=title,
            slot=slot.value if slot is not None else None,
            position=position,
            created_on=created_on,
        )
        self.session.add(item)
        self.session.flush()
        return item

    def update_item(
        self,
        *,
        item: RoutineItem,
        title: str | None,
        slot: RoutineSlot | None,
    ) -> RoutineItem:
        if title is not None:
            item.title = title
        if slot is not None:
            item.slot = slot.value
        self.session.flush()
        return item

    def set_order(self, *, items: list[RoutineItem]) -> None:
        """Number the items 1..n in the given order."""
        for position, item in enumerate(items, start=1):
            item.position = position
        self.session.flush()

    def soft_delete(self, *, items: list[RoutineItem], deleted_on: date) -> None:
        for item in items:
            # An item never ends before it starts; see ck_routine_items_deleted_after_created.
            item.deleted_on = max(deleted_on, item.created_on)
        self.session.flush()

    def create_check(self, *, item_id: int, check_date: date) -> RoutineCheck:
        check = RoutineCheck(item_id=item_id, date=check_date)
        self.session.add(check)
        self.session.flush()
        return check

    def delete_check(self, *, item_id: int, check_date: date) -> None:
        self.session.execute(
            delete(RoutineCheck).where(
                RoutineCheck.item_id == item_id,
                RoutineCheck.date == check_date,
            )
        )
