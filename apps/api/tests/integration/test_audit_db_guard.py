import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError


def _insert_audit_row(owner_engine) -> uuid.UUID:
    row_id = uuid.uuid7()
    with owner_engine.begin() as connection:
        connection.execute(
            text(
                """
                INSERT INTO audit_log
                    (id, occurred_at, actor_type, resource_type, action, changes)
                VALUES
                    (:id, now(), 'system', 'test_resource', 'create', '{}'::jsonb)
                """
            ),
            {"id": row_id},
        )
    return row_id


def test_audit_log_rejects_unknown_actor_type(app_engine):
    with pytest.raises(DBAPIError):
        with app_engine.begin() as connection:
            connection.execute(
                text(
                    """
                    INSERT INTO audit_log
                        (id, occurred_at, actor_type, resource_type, action, changes)
                    VALUES
                        (:id, now(), 'robot', 'test_resource', 'create', '{}'::jsonb)
                    """
                ),
                {"id": uuid.uuid7()},
            )


def test_outbox_rejects_unknown_status(app_engine):
    with pytest.raises(DBAPIError):
        with app_engine.begin() as connection:
            connection.execute(
                text(
                    """
                    INSERT INTO outbox
                        (id, kind, payload, status, attempts, next_attempt_at, created_at)
                    VALUES
                        (:id, 'test.kind', '{}'::jsonb, 'weird', 0, now(), now())
                    """
                ),
                {"id": uuid.uuid7()},
            )


def test_kinet_app_cannot_update_or_delete_audit_log(owner_engine, app_engine):
    row_id = _insert_audit_row(owner_engine)

    with pytest.raises(DBAPIError):
        with app_engine.begin() as connection:
            connection.execute(
                text("UPDATE audit_log SET action = 'tampered' WHERE id = :id"),
                {"id": row_id},
            )

    with pytest.raises(DBAPIError):
        with app_engine.begin() as connection:
            connection.execute(
                text("DELETE FROM audit_log WHERE id = :id"), {"id": row_id}
            )

    with owner_engine.begin() as connection:
        action = connection.execute(
            text("SELECT action FROM audit_log WHERE id = :id"), {"id": row_id}
        ).scalar_one()
    assert action == "create"


def test_kinet_app_can_delete_outbox_but_not_change_audit_log(owner_engine):
    with owner_engine.connect() as connection:
        privileges = connection.execute(
            text(
                "SELECT has_table_privilege('kinet_app', 'outbox', 'DELETE'), "
                "has_table_privilege('kinet_app', 'audit_log', 'DELETE'), "
                "has_table_privilege('kinet_app', 'audit_log', 'UPDATE'), "
                "has_table_privilege('kinet_app', 'audit_log', 'TRUNCATE')"
            )
        ).one()
    assert tuple(privileges) == (True, False, False, False)


def test_kinet_app_cannot_truncate_audit_log(app_engine):
    with pytest.raises(DBAPIError):
        with app_engine.begin() as connection:
            connection.execute(text("TRUNCATE audit_log"))


def test_trigger_blocks_owner_truncate(owner_engine):
    with pytest.raises(DBAPIError) as truncate_error:
        with owner_engine.begin() as connection:
            connection.execute(text("TRUNCATE audit_log"))
    assert "append-only" in str(truncate_error.value)


def test_trigger_blocks_owner_update_and_delete(owner_engine):
    row_id = _insert_audit_row(owner_engine)

    with pytest.raises(DBAPIError) as update_error:
        with owner_engine.begin() as connection:
            connection.execute(
                text("UPDATE audit_log SET action = 'tampered' WHERE id = :id"),
                {"id": row_id},
            )
    assert "append-only" in str(update_error.value)

    with pytest.raises(DBAPIError) as delete_error:
        with owner_engine.begin() as connection:
            connection.execute(
                text("DELETE FROM audit_log WHERE id = :id"), {"id": row_id}
            )
    assert "append-only" in str(delete_error.value)
