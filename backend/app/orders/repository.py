"""The only code that reads and writes orders. Every query is limited to one owner."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.orders.models import Order


class OrderRepository:
    def __init__(self, session: Session, owner_id: uuid.UUID) -> None:
        self._session = session
        self._owner_id = owner_id

    def find_all(self, *, page: int, limit: int) -> tuple[list[Order], int]:
        mine = Order.owner_id == self._owner_id
        total = self._session.scalar(select(func.count()).select_from(Order).where(mine)) or 0
        rows = self._session.scalars(
            select(Order)
            .where(mine)
            .order_by(Order.created_at.desc(), Order.id)
            .offset((page - 1) * limit)
            .limit(limit)
        ).all()
        return list(rows), total

    def find_by_id(self, order_id: uuid.UUID) -> Order | None:
        """Another user's order is reported as not found, the same as one that does not exist."""
        return self._session.scalar(
            select(Order).where(Order.id == order_id, Order.owner_id == self._owner_id)
        )

    def save(self, order: Order) -> Order:
        """Insert a new order for this owner, or write the changes of one they already own."""
        if order.owner_id is None:
            order.owner_id = self._owner_id
        elif order.owner_id != self._owner_id:
            raise PermissionError("An order can only be saved by its owner.")
        self._session.add(order)
        self._session.flush()
        self._session.refresh(order)
        return order

    def delete(self, order: Order) -> None:
        if order.owner_id != self._owner_id:
            raise PermissionError("An order can only be deleted by its owner.")
        self._session.delete(order)
        self._session.flush()
