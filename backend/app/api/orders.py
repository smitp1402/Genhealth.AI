"""CRUD routes for orders."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.envelope import ApiResponse, Meta, ok
from app.db import get_session
from app.orders.models import Order
from app.orders.repository import OrderRepository
from app.orders.schemas import OrderCreate, OrderOut, OrderUpdate
from app.orders.service import apply_update, build_order, confirm_review

MAX_PAGE_SIZE = 100
DEFAULT_PAGE_SIZE = 20

router = APIRouter(prefix="/api/orders", tags=["orders"])


# scope="function": the transaction is committed before the response is sent, so a client
# that reads the order right after creating it always finds it.
def get_repository(
    session: Annotated[Session, Depends(get_session, scope="function")],
) -> OrderRepository:
    return OrderRepository(session)


Repository = Annotated[OrderRepository, Depends(get_repository)]


def _find_or_404(repository: OrderRepository, order_id: uuid.UUID) -> Order:
    order = repository.find_by_id(order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    return order


@router.post("", response_model=ApiResponse[OrderOut], status_code=status.HTTP_201_CREATED)
def create_order(payload: OrderCreate, repository: Repository) -> ApiResponse[OrderOut]:
    """Create an order by hand. Missing fields make the order `incomplete`."""
    order = repository.save(build_order(payload))
    return ok(OrderOut.model_validate(order))


@router.get("", response_model=ApiResponse[list[OrderOut]])
def list_orders(
    repository: Repository,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
) -> ApiResponse[list[OrderOut]]:
    """List orders, newest first."""
    orders, total = repository.find_all(page=page, limit=limit)
    return ok(
        [OrderOut.model_validate(order) for order in orders],
        meta=Meta(total=total, page=page, limit=limit),
    )


@router.get("/{order_id}", response_model=ApiResponse[OrderOut])
def get_order(order_id: uuid.UUID, repository: Repository) -> ApiResponse[OrderOut]:
    return ok(OrderOut.model_validate(_find_or_404(repository, order_id)))


@router.patch("/{order_id}", response_model=ApiResponse[OrderOut])
def update_order(
    order_id: uuid.UUID, payload: OrderUpdate, repository: Repository
) -> ApiResponse[OrderOut]:
    """Correct fields. Only the fields in the body change; the status is computed again."""
    order = apply_update(_find_or_404(repository, order_id), payload)
    return ok(OrderOut.model_validate(repository.save(order)))


@router.post("/{order_id}/confirm", response_model=ApiResponse[OrderOut])
def confirm_order(order_id: uuid.UUID, repository: Repository) -> ApiResponse[OrderOut]:
    """Mark the order as checked by a person. Failed checks stay failed."""
    order = confirm_review(_find_or_404(repository, order_id))
    return ok(OrderOut.model_validate(repository.save(order)))


@router.delete("/{order_id}", response_model=ApiResponse[dict[str, str]])
def delete_order(order_id: uuid.UUID, repository: Repository) -> ApiResponse[dict[str, str]]:
    repository.delete(_find_or_404(repository, order_id))
    return ok({"id": str(order_id)})
