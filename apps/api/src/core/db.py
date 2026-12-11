from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from src.core.config import settings

engine = create_engine(
    settings.database_url, pool_pre_ping=True, hide_parameters=True
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_session() -> Iterator[Session]:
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
