import asyncio
from collections.abc import AsyncIterator, Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from src.core.config import settings

# QueuePool capacity. Session-holding requests stop one connection below it so
# /health, which connects straight from the engine instead of taking a slot,
# always finds a free connection.
DATABASE_POOL_SIZE = 5
DATABASE_MAX_OVERFLOW = 10
MAX_CONCURRENT_REQUESTS = DATABASE_POOL_SIZE + DATABASE_MAX_OVERFLOW - 1

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    hide_parameters=True,
    pool_size=DATABASE_POOL_SIZE,
    max_overflow=DATABASE_MAX_OVERFLOW,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

_slots: asyncio.Semaphore | None = None
_slots_loop: asyncio.AbstractEventLoop | None = None


def _slots_for_running_loop() -> asyncio.Semaphore:
    # A Semaphore binds to the loop where it first waits, and the test client
    # runs the app on a fresh loop per client, so rebuild it when the loop
    # changes instead of raising "bound to a different event loop".
    global _slots, _slots_loop
    loop = asyncio.get_running_loop()
    if _slots is None or _slots_loop is not loop:
        _slots_loop = loop
        _slots = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)
    return _slots


async def limit_connections() -> AsyncIterator[None]:
    """Wait for a free slot and hold it for as long as a session is checked out.

    Async so a request waiting for a slot parks on the event loop instead of
    taking a thread from FastAPI's 40-thread pool; otherwise enough waiters
    leave no thread to release a connection (S1). FastAPI reads the whole
    request body before it runs dependencies, so a client stalled inside its
    body holds no slot.
    """
    async with _slots_for_running_loop():
        yield


def get_session(
    _: Annotated[None, Depends(limit_connections, scope="function")],
) -> Iterator[Session]:
    """One transaction per request: commit once at the end, roll back on error.

    Services only `session.add()`; they never commit. This is what makes a
    mutation and its audit rows atomic.
    """
    session = SessionLocal()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    else:
        try:
            session.commit()
        except Exception:
            session.rollback()
            raise
    finally:
        session.close()


# `scope="function"` makes FastAPI run the commit/rollback *before* the response
# is sent, so a commit failure becomes a 500 instead of a client-visible 2xx.
# Every route that touches the database must take `SessionDep`.
SessionDep = Annotated[Session, Depends(get_session, scope="function")]
