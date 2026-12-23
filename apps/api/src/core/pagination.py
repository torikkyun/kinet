"""Cursor pagination shared by every list endpoint (docs/api-contract.md)."""

from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Query

from src.core.errors import AppError, ErrorCode

DEFAULT_LIMIT = 50
MAX_LIMIT = 200


@dataclass(frozen=True, slots=True)
class CursorParams:
    cursor: str | None = None
    limit: int = DEFAULT_LIMIT


def cursor_params(
    cursor: str | None = None,
    limit: int = Query(default=DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
) -> CursorParams:
    return CursorParams(cursor=cursor, limit=limit)


CursorDep = Annotated[CursorParams, Depends(cursor_params)]


def parse_cursor_id(cursor: str) -> UUID:
    """Keyset cursors are row UUIDs; anything else is a bad request."""
    try:
        return UUID(cursor)
    except ValueError as exc:
        raise AppError(ErrorCode.BAD_REQUEST) from exc
