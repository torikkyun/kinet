from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from src.core.db import engine


def database_is_up() -> bool:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False
