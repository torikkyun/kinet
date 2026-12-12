"""Cursor pagination shared by every list endpoint (docs/api-contract.md)."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Query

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
