"""Unit tests for work_items.rules: field groups, relations, `can`, key parsing."""

from uuid import uuid4

import pytest

from src.modules.access import policy
from src.modules.access.catalog import Grant
from src.modules.work_items import rules
from src.modules.work_items.schemas import WorkItemUpdate

ME = uuid4()
OTHER = uuid4()


def _grants(*grants: Grant):
    return tuple(grants)


def test_every_work_item_update_field_has_a_group():
    # A field added to WorkItemUpdate without a group fails here.
    assert set(rules.FIELD_GROUP_OF) == set(WorkItemUpdate.model_fields)
    assert set(rules.FIELD_GROUP_OF.values()) <= policy.FIELD_GROUPS
    assert set(rules.FIELD_GROUPS) == policy.FIELD_GROUPS


def test_field_groups_match_the_contract():
    assert rules.FIELD_GROUP_OF["title"] == "content"
    assert rules.FIELD_GROUP_OF["priority"] == "schedule"
    assert rules.FIELD_GROUP_OF["estimate"] == "schedule"
    assert rules.FIELD_GROUP_OF["assignee_id"] == "assignment"
    assert rules.FIELD_GROUP_OF["label_ids"] == "classification"
    assert rules.FIELD_GROUP_OF["parent_key"] == "structure"


@pytest.mark.parametrize(
    ("created_by", "assignee", "expected"),
    [
        (OTHER, ME, ("all", "assigned")),
        (ME, ME, ("all", "own", "assigned")),
        (ME, None, ("all", "own")),
        (OTHER, None, ("all",)),
        (OTHER, OTHER, ("all",)),
    ],
)
def test_relations_follow_who_holds_the_item(created_by, assignee, expected):
    assert rules.item_relations(ME, created_by, assignee) == expected


def test_read_scope_all_reads_any_item():
    grants = _grants(Grant("work_item", "read", "all"))
    assert rules.item_can(grants, ME, (OTHER, None), ()).update == []
    assert rules.item_can(grants, ME, (OTHER, None), (), godmode=False).delete is False


def test_own_scope_covers_only_own_items():
    grants = _grants(
        Grant("work_item", "read", "own"), Grant("work_item", "update", "own")
    )
    assert rules.item_can(grants, ME, (ME, None), []).update == list(rules.FIELD_GROUPS)
    assert rules.item_can(grants, ME, (OTHER, None), []).update == []


def test_update_groups_follow_the_field_groups_granted():
    grants = _grants(
        Grant("work_item", "read", "all"),
        Grant("work_item", "update", "all", ("content", "schedule")),
    )
    can = rules.item_can(grants, ME, (OTHER, None), ())
    assert can.update == ["content", "schedule"]


def test_full_field_groups_list_means_every_group():
    grants = _grants(
        Grant("work_item", "read", "all"),
        Grant("work_item", "update", "all", ()),
    )
    assert rules.item_can(grants, ME, (OTHER, None), ()).update == list(
        rules.FIELD_GROUPS
    )


def test_update_scope_is_checked_per_relation():
    # Assigned to me but created by someone else: `own` update does not apply.
    grants = _grants(
        Grant("work_item", "read", "all"),
        Grant("work_item", "update", "own", ("content",)),
    )
    assert rules.item_can(grants, ME, (OTHER, ME), ()).update == []
    assert rules.item_can(grants, ME, (ME, OTHER), ()).update == ["content"]


def test_structure_appears_in_can_update_when_granted():
    grants = _grants(
        Grant("work_item", "read", "all"),
        Grant("work_item", "update", "all", ("structure",)),
    )
    assert rules.item_can(grants, ME, (OTHER, None), ()).update == ["structure"]


def test_delete_all_with_read_own_does_not_delete_hidden_children():
    grants = _grants(
        Grant("work_item", "read", "own"),
        Grant("work_item", "delete", "all"),
    )
    # The parent is mine; the child belongs to someone else and I cannot read it.
    hidden_child = (OTHER, None)
    assert rules.item_can(grants, ME, (ME, None), [hidden_child]).delete is False
    assert rules.item_can(grants, ME, (ME, None), []).delete is True


def test_delete_all_with_read_all_skips_the_child_check():
    grants = _grants(
        Grant("work_item", "read", "all"),
        Grant("work_item", "delete", "all"),
    )
    assert rules.delete_skips_children(grants)
    assert rules.item_can(grants, ME, (OTHER, None), []).delete is True


def test_delete_needs_every_child_readable_and_deletable():
    grants = _grants(
        Grant("work_item", "read", "own"),
        Grant("work_item", "delete", "own"),
    )
    assert rules.item_can(grants, ME, (ME, None), [(ME, None)]).delete is True
    assert (
        rules.item_can(grants, ME, (ME, None), [(ME, None), (OTHER, None)]).delete
        is False
    )


def test_comment_needs_comment_create_only():
    grants = _grants(
        Grant("work_item", "read", "own"), Grant("comment", "create", "all")
    )
    assert rules.item_can(grants, ME, (OTHER, None), []).comment is True
    assert (
        rules.item_can(
            _grants(Grant("work_item", "read", "own")), ME, (ME, None), []
        ).comment
        is False
    )


def test_archived_allows_nothing_and_godmode_allows_all():
    grants = _grants(
        Grant("work_item", "read", "all"), Grant("work_item", "update", "all")
    )
    archived = rules.item_can(grants, ME, (ME, None), [], archived=True)
    assert (
        archived.update == [] and archived.delete is False and archived.comment is False
    )
    godmode = rules.item_can((), ME, (OTHER, None), [], godmode=True)
    assert godmode.update == list(rules.FIELD_GROUPS)
    assert godmode.delete is True and godmode.comment is True


def test_item_number_needs_the_project_prefix_and_at_most_nine_digits():
    assert rules.item_number("KIN-12", "KIN") == 12
    assert rules.item_number("KIN-012", "KIN") is None
    assert rules.item_number("KIN-1234567890", "KIN") is None
    assert rules.item_number("OTH-1", "KIN") is None
    assert rules.item_number("KIN-1\n", "KIN") is None


def test_search_number_accepts_a_bare_number_or_a_key_of_this_project():
    assert rules.search_number("12", "KIN") == 12
    assert rules.search_number("KIN-12", "KIN") == 12
    assert rules.search_number("OTH-12", "KIN") is None
    assert rules.search_number("1234567890", "KIN") is None
    assert rules.search_number("login", "KIN") is None


def test_escape_like_escapes_wildcards_and_backslash_first():
    assert rules.escape_like(r"a_b%c\d") == r"a\_b\%c\\d"


def test_link_type_is_seen_from_the_item_on_the_url():
    assert rules.link_type_seen_from("blocks", True) == "blocks"
    assert rules.link_type_seen_from("blocks", False) == "blocked_by"
    assert rules.link_type_seen_from("relates", False) == "relates"
