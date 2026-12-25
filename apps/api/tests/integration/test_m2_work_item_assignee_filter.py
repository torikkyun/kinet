"""M2 slice 3 part C: `assignee` and `assignee_unavailable` combine with OR (spec 3.3).

Both name the assignee, so asking for either finds the items that match it.
Every other filter still combines with AND, and a hidden item never shows up.
"""

from uuid import uuid4

from tests.integration import test_m2_work_item_reads as reads

world = reads.world  # pytest fixture from the reads module


def _add_item_for_own(db_session, world):
    """KIN-6: created by the owner, assigned to `own` (available, owner sees it)."""
    project = reads._project(db_session, world)
    reads._item(
        db_session,
        project,
        reads._state(db_session, world, "Todo"),
        6,
        creator=reads._user(db_session, world, "owner"),
        title="Own assigned",
        assignee=reads._user(db_session, world, "own"),
    )
    db_session.commit()


def _disable(db_session, world, name):
    reads._user(db_session, world, name).status = "disabled"
    db_session.commit()


def _get(client, world, **params):
    return client.get(reads._base(world), params=params)


def test_either_filter_alone_finds_its_items(client, world, db_session):
    _add_item_for_own(db_session, world)
    reads._as(client, world, "owner")
    own = str(world.people["own"])
    assert reads._keys(_get(client, world, assignee=own)) == ["KIN-6"]
    assert reads._keys(_get(client, world, assignee_unavailable="true")) == []
    _disable(db_session, world, "assigned")
    assert reads._keys(_get(client, world, assignee_unavailable="true")) == ["KIN-2"]


def test_both_filters_find_the_union(client, world, db_session):
    _add_item_for_own(db_session, world)
    _disable(db_session, world, "assigned")
    reads._as(client, world, "owner")
    own = str(world.people["own"])
    response = _get(client, world, assignee=own, assignee_unavailable="true")
    # KIN-6 is assigned to `own`; KIN-2 is unavailable. AND would give nothing.
    assert reads._keys(response) == ["KIN-6", "KIN-2"]


def test_none_with_unavailable_finds_unassigned_and_unavailable(
    client, world, db_session
):
    _disable(db_session, world, "assigned")
    reads._as(client, world, "owner")
    response = _get(client, world, assignee="none", assignee_unavailable="true")
    # KIN-1, KIN-3 and KIN-4 have no assignee; KIN-2 is unavailable; KIN-5 is deleted.
    assert reads._keys(response) == ["KIN-4", "KIN-3", "KIN-2", "KIN-1"]


def test_other_filters_still_combine_with_and(client, world, db_session):
    _add_item_for_own(db_session, world)
    _disable(db_session, world, "assigned")
    reads._as(client, world, "owner")
    own = str(world.people["own"])
    # Only KIN-1 has the Bug label, and it matches neither assignee condition.
    response = _get(
        client,
        world,
        assignee=own,
        assignee_unavailable="true",
        label=str(world.label_id),
    )
    assert reads._keys(response) == []


def test_a_hidden_item_never_shows_through_the_or(client, world, db_session):
    _disable(db_session, world, "assigned")
    reads._as(client, world, "own")
    # `own` reads KIN-1 and KIN-4 only. KIN-2 (unavailable, hidden from `own`)
    # and KIN-3 (unassigned, hidden) must not appear.
    response = _get(
        client,
        world,
        assignee=str(world.people["assigned"]),
        assignee_unavailable="true",
    )
    assert reads._keys(response) == []
    response = _get(client, world, assignee="none", assignee_unavailable="true")
    assert reads._keys(response) == ["KIN-4", "KIN-1"]


def test_unknown_assignee_with_unavailable_still_finds_unavailable(
    client, world, db_session
):
    _disable(db_session, world, "assigned")
    reads._as(client, world, "owner")
    response = _get(
        client,
        world,
        assignee=str(uuid4()),
        assignee_unavailable="true",
    )
    assert reads._keys(response) == ["KIN-2"]
