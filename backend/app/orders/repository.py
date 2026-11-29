"""The only code that reads and writes orders."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.orders.models import Order


class OrderRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def find_all(self, *, page: int, limit: int) -> tuple[list[Order], int]:
        total = self._session.scalar(select(func.count()).select_from(Order)) or 0
        rows = self._session.scalars(
            select(Order)
            .order_by(Order.created_at.desc(), Order.id)
            .offset((page - 1) * limit)
            .limit(limit)
        ).all()
        return list(rows), total

    def find_by_id(self, order_id: uuid.UUID) -> Order | None:
        return self._session.get(Order, order_id)

    def save(self, order: Order) -> Order:
        """Insert a new order or write the changes of an existing one."""
        self._session.add(order)
        self._session.flush()
        self._session.refresh(order)
        return order

    def delete(self, order: Order) -> None:
        self._session.delete(order)
        self._session.flush()
