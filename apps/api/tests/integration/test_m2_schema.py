import uuid
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from src.core.db import SessionLocal
from src.core.time import utcnow
from src.infra.db.base import SQLModel
from src.modules.identity.models import AppUser
from src.modules.work_items.models import (
    Comment,
    Label,
    State,
    WorkItem,
    WorkItemLabel,
    WorkItemLink,
)
from src.modules.workspaces.models import Project, Workspace

WORK_ITEM_TABLES = (
    "state",
    "label",
    "work_item",
    "work_item_label",
    "work_item_link",
    "comment",
)


def _project(workspace: Workspace, key: str) -> Project:
    return Project(workspace_id=workspace.id, key=key, name=key)


def _graph(session) -> SimpleNamespace:
    """Two projects in one workspace, each with a state and a label named "Bug"."""
    user = AppUser(email="owner@example.com", name="Owner")
    workspace = Workspace(slug="acme", name="ACME")
    session.add_all([user, workspace])
    session.flush()
    project = _project(workspace, "KIN")
    other = _project(workspace, "OPS")
    session.add_all([project, other])
    session.flush()
    state = State(project_id=project.id, name="Todo", category="unstarted", position=1)
    other_state = State(
        project_id=other.id, name="Todo", category="unstarted", position=1
    )
    label = Label(project_id=project.id, name="Bug", color="red")
    other_label = Label(project_id=other.id, name="Bug", color="red")
    session.add_all([state, other_state, label, other_label])
    session.commit()
    return SimpleNamespace(
        user=user,
        project=project,
        other=other,
        state=state,
        other_state=other_state,
        label=label,
        other_label=other_label,
    )


def _item(graph, number: int = 1, **fields) -> WorkItem:
    values = {
        "project_id": graph.project.id,
        "number": number,
        "title": f"Item {number}",
        "state_id": graph.state.id,
        "created_by_id": graph.user.id,
    }
    return WorkItem(**(values | fields))


def _rejected(session, obj, constraint: str) -> None:
    session.add(obj)
    with pytest.raises(IntegrityError, match=constraint):
        session.commit()
    session.rollback()


def test_kinet_app_writes_work_items_but_never_deletes_them(owner_engine, app_engine):
    with owner_engine.connect() as connection:
        privileges = {
            table: {
                action: connection.execute(
                    text("SELECT has_table_privilege('kinet_app', :table, :action)"),
                    {"table": table, "action": action},
                ).scalar_one()
                for action in ("SELECT", "INSERT", "UPDATE", "DELETE")
            }
            for table in WORK_ITEM_TABLES
        }
    assert all(
        privileges[table][action]
        for table in WORK_ITEM_TABLES
        for action in ("SELECT", "INSERT", "UPDATE")
    )
    assert privileges["work_item"]["DELETE"] is False
    assert all(
        privileges[table]["DELETE"]
        for table in WORK_ITEM_TABLES
        if table != "work_item"
    )

    with SessionLocal() as session:
        graph = _graph(session)
        item = _item(graph)
        session.add(item)
        session.commit()

    with pytest.raises(DBAPIError, match="permission denied"):
        with app_engine.begin() as connection:
            connection.execute(text("DELETE FROM work_item"))


def test_kinet_app_deletes_the_other_work_item_tables(app_engine):
    with SessionLocal() as session:
        graph = _graph(session)
        first = _item(graph, 1)
        second = _item(graph, 2)
        unused = State(
            project_id=graph.project.id,
            name="Done",
            category="completed",
            position=2,
        )
        session.add_all([first, second, unused])
        session.flush()
        session.add_all(
            [
                WorkItemLabel(
                    work_item_id=first.id,
                    label_id=graph.label.id,
                    project_id=graph.project.id,
                ),
                WorkItemLink(
                    project_id=graph.project.id,
                    source_id=first.id,
                    target_id=second.id,
                    type="blocks",
                ),
                Comment(work_item_id=first.id, author_id=graph.user.id, body="hi"),
            ]
        )
        session.commit()
        unused_id, label_id = unused.id, graph.label.id

    with app_engine.begin() as connection:
        connection.execute(text("DELETE FROM comment"))
        connection.execute(text("DELETE FROM work_item_link"))
        connection.execute(text("DELETE FROM work_item_label"))
        connection.execute(text("DELETE FROM label WHERE id = :id"), {"id": label_id})
        connection.execute(text("DELETE FROM state WHERE id = :id"), {"id": unused_id})


def test_items_cannot_reference_another_projects_state_label_parent_or_link():
    with SessionLocal() as session:
        graph = _graph(session)
        other_item = WorkItem(
            project_id=graph.other.id,
            number=1,
            title="Other",
            state_id=graph.other_state.id,
            created_by_id=graph.user.id,
        )
        item = _item(graph, 1)
        session.add_all([other_item, item])
        session.commit()

        _rejected(
            session,
            _item(graph, 2, state_id=graph.other_state.id),
            "fk_work_item_state",
        )
        _rejected(
            session,
            WorkItemLabel(
                work_item_id=item.id,
                label_id=graph.other_label.id,
                project_id=graph.project.id,
            ),
            "fk_work_item_label_label",
        )
        _rejected(
            session,
            WorkItemLabel(
                work_item_id=other_item.id,
                label_id=graph.label.id,
                project_id=graph.project.id,
            ),
            "fk_work_item_label_work_item",
        )
        _rejected(
            session,
            _item(graph, 2, parent_id=other_item.id),
            "fk_work_item_parent",
        )
        _rejected(
            session,
            WorkItemLink(
                project_id=graph.project.id,
                source_id=other_item.id,
                target_id=item.id,
                type="blocks",
            ),
            "fk_work_item_link_source",
        )
        _rejected(
            session,
            WorkItemLink(
                project_id=graph.project.id,
                source_id=item.id,
                target_id=other_item.id,
                type="blocks",
            ),
            "fk_work_item_link_target",
        )


def test_state_and_label_names_are_unique_per_project_ignoring_case(app_engine):
    with SessionLocal() as session:
        graph = _graph(session)
        _rejected(
            session,
            State(
                project_id=graph.project.id,
                name="TODO",
                category="started",
                position=2,
            ),
            "ux_state_project_lower_name",
        )
        _rejected(
            session,
            Label(project_id=graph.project.id, name="bug", color="blue"),
            "ux_label_project_lower_name",
        )
        # _graph already commits the same names in the other project.


def test_state_category_and_label_color_checks_reject_unknown_values():
    with SessionLocal() as session:
        graph = _graph(session)
        _rejected(
            session,
            State(
                project_id=graph.project.id,
                name="Done",
                category="done",
                position=2,
            ),
            "ck_state_category",
        )
        _rejected(
            session,
            Label(project_id=graph.project.id, name="Teal", color="teal"),
            "ck_label_color",
        )


@pytest.mark.parametrize(
    ("fields", "constraint"),
    [
        ({"priority": "someday"}, "ck_work_item_priority"),
        ({"number": 0}, "ck_work_item_number_positive"),
        ({"estimate": Decimal("-0.01")}, "ck_work_item_estimate_range"),
        (
            {"start_date": date(2026, 5, 2), "due_date": date(2026, 5, 1)},
            "ck_work_item_due_after_start",
        ),
        ({"deleted_at": utcnow()}, "ck_work_item_deletion_pair"),
        ({"deletion_id": uuid.uuid7()}, "ck_work_item_deletion_pair"),
    ],
)
def test_work_item_checks_reject_invalid_values(fields, constraint):
    with SessionLocal() as session:
        graph = _graph(session)
        _rejected(session, _item(graph, **fields), constraint)


def test_work_item_rejects_being_its_own_parent():
    with SessionLocal() as session:
        graph = _graph(session)
        item = _item(graph)
        item.parent_id = item.id
        _rejected(session, item, "ck_work_item_parent_not_self")


def test_work_item_number_is_unique_per_project():
    with SessionLocal() as session:
        graph = _graph(session)
        session.add(_item(graph, 1))
        session.commit()
        _rejected(session, _item(graph, 1), "uq_work_item_project_number")
        session.add(
            WorkItem(
                project_id=graph.other.id,
                number=1,
                title="Other",
                state_id=graph.other_state.id,
                created_by_id=graph.user.id,
            )
        )
        session.commit()


def test_link_checks_and_uniqueness():
    with SessionLocal() as session:
        graph = _graph(session)
        first = _item(graph, 1)
        second = _item(graph, 2)
        session.add_all([first, second])
        session.commit()
        low, high = sorted([first.id, second.id])

        def link(source, target, kind="blocks"):
            return WorkItemLink(
                project_id=graph.project.id,
                source_id=source,
                target_id=target,
                type=kind,
            )

        _rejected(
            session, link(first.id, second.id, "follows"), "ck_work_item_link_type"
        )
        _rejected(session, link(first.id, first.id), "ck_work_item_link_not_self")
        _rejected(
            session, link(high, low, "relates"), "ck_work_item_link_relates_order"
        )

        session.add(link(low, high, "relates"))
        session.commit()
        _rejected(
            session, link(low, high, "relates"), "uq_work_item_link_source_target_type"
        )


def test_deleting_a_label_removes_its_links_but_keeps_the_item():
    with SessionLocal() as session:
        graph = _graph(session)
        item = _item(graph)
        session.add(item)
        session.flush()
        session.add(
            WorkItemLabel(
                work_item_id=item.id,
                label_id=graph.label.id,
                project_id=graph.project.id,
            )
        )
        session.commit()

        session.delete(graph.label)
        session.commit()

        assert session.get(WorkItem, item.id) is not None
        assert session.query(WorkItemLabel).count() == 0


def test_a_state_in_use_cannot_be_deleted():
    with SessionLocal() as session:
        graph = _graph(session)
        session.add(_item(graph))
        session.commit()

        session.delete(graph.state)
        with pytest.raises(IntegrityError, match="fk_work_item_state"):
            session.commit()


def test_models_match_the_migrations(owner_engine):
    with owner_engine.connect() as connection:
        context = MigrationContext.configure(connection)
        differences = compare_metadata(context, SQLModel.metadata)
    assert differences == []
