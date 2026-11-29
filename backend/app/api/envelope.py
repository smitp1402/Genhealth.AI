"""One response shape for every API reply."""

from pydantic import BaseModel


class Meta(BaseModel):
    total: int
    page: int
    limit: int


class ApiResponse[T](BaseModel):
    success: bool
    data: T | None = None
    error: str | None = None
    meta: Meta | None = None


def ok[T](data: T, meta: Meta | None = None) -> ApiResponse[T]:
    return ApiResponse[T](success=True, data=data, meta=meta)


def fail(message: str) -> ApiResponse[None]:
    return ApiResponse[None](success=False, error=message)
