"""Unit tests for the pure permission rules (spec 4.4, 4.5; K9)."""

from uuid import uuid4

import pytest

from src.modules.access.catalog import DEFAULT_ROLE_GRANTS, Grant
from src.modules.access.policy import (
    FIELD_GROUPS,
    RoleChange,
    can_change_member,
    has_grant,
    is_allowed,
    is_member_admin,
    is_subset,
    member_can,
    project_can,
    project_member_can,
    role_can,
    role_is_assignable,
    workspace_can,
)
from src.modules.access.schemas import ProjectCan

OWNER = DEFAULT_ROLE_GRANTS["Owner"]
MEMBER = DEFAULT_ROLE_GRANTS["Member"]
VIEWER = DEFAULT_ROLE_GRANTS["Viewer"]
EXTERNAL = DEFAULT_ROLE_GRANTS["External-Client"]


def grants(*pairs, scope="all", field_groups=()) -> tuple[Grant, ...]:
    return tuple(
        Grant(resource, action, scope=scope, field_groups=tuple(field_groups))
        for resource, action in pairs
    )


@pytest.mark.parametrize(
    ("grant_scope", "needed_scope", "expected"),
    [
        ("all", "all", True),
        ("all", "own", True),
        ("all", "assigned", True),
        ("own", "all", False),
        ("own", "own", True),
        ("own", "assigned", False),
        ("assigned", "all", False),
        ("assigned", "own", False),
        ("assigned", "assigned", True),
    ],
)
def test_scope_matrix(grant_scope, needed_scope, expected):
    role = grants(("work_item", "update"), scope=grant_scope)

    assert is_allowed(role, "work_item", "update", scope=needed_scope) is expected


@pytest.mark.parametrize(
    ("grant_groups", "needed_groups", "expected"),
    [
        ((), (), True),
        ((), ("content",), True),
        ((), tuple(FIELD_GROUPS), True),
        (("content",), ("content",), True),
        (("content",), ("content", "state"), False),
        (("content", "state"), ("state",), True),
        (tuple(FIELD_GROUPS), ("structure",), True),
        ((), ("structure",), True),
    ],
)
def test_field_group_matrix(grant_groups, needed_groups, expected):
    role = grants(("work_item", "update"), field_groups=grant_groups)

    assert (
        is_allowed(
            role,
            "work_item",
            "update",
            field_groups=needed_groups,
            linked_work_items_readable=True,
        )
        is expected
    )


def test_an_empty_role_never_grants_anything():
    assert is_allowed((), "workspace", "read") is False
    assert is_allowed((), "work_item", "read", scope="own") is False


def test_a_comment_operation_needs_work_item_read_on_the_parent():
    role = grants(("comment", "read"))

    assert is_allowed(role, "comment", "read") is False
    assert is_allowed(role, "comment", "read", parent_work_item_readable=False) is False
    assert is_allowed(role, "comment", "read", parent_work_item_readable=True) is True


def test_a_structure_change_needs_read_on_the_other_end():
    role = grants(("work_item", "update"))

    assert is_allowed(role, "work_item", "update", field_groups=("structure",)) is False
    assert (
        is_allowed(
            role,
            "work_item",
            "update",
            field_groups=("structure",),
            linked_work_items_readable=False,
        )
        is False
    )
    assert (
        is_allowed(
            role,
            "work_item",
            "update",
            field_groups=("structure",),
            linked_work_items_readable=True,
        )
        is True
    )


def test_a_structure_check_is_only_required_when_structure_changes():
    role = grants(("work_item", "update"))

    assert is_allowed(role, "work_item", "update", field_groups=("content",)) is True


def test_is_subset_respects_scope_and_field_groups():
    narrow = grants(("work_item", "update"), scope="own", field_groups=("content",))
    wide = grants(("work_item", "update"), scope="all")

    assert is_subset(narrow, wide) is True
    assert is_subset(wide, narrow) is False
    assert is_subset((), narrow) is True
    assert is_subset(narrow, ()) is False


def test_is_subset_needs_the_same_pair():
    assert (
        is_subset(grants(("project", "update")), grants(("project", "read"))) is False
    )


def test_is_subset_scope_own_does_not_contain_assigned():
    own = grants(("work_item", "read"), scope="own")
    assigned = grants(("work_item", "read"), scope="assigned")

    assert is_subset(assigned, own) is False
    assert is_subset(own, assigned) is False


def test_is_subset_empty_field_groups_on_the_superset_means_every_group():
    everything = grants(("work_item", "update"))
    content = grants(("work_item", "update"), field_groups=("content",))
    structure = grants(("work_item", "update"), field_groups=("structure",))

    assert is_subset(content, everything) is True
    assert is_subset(everything, content) is False
    assert is_subset(structure, everything) is True


@pytest.mark.parametrize("role", [OWNER, MEMBER, VIEWER, EXTERNAL])
def test_only_roles_with_a_member_write_grant_are_member_admins(role):
    # Owner is the only seed role with member:create/update/delete.
    assert is_member_admin(role) is (role is OWNER)


def test_owner_can_assign_member_viewer_and_external_but_not_owner():
    assert role_is_assignable(MEMBER, OWNER) is True
    assert role_is_assignable(VIEWER, OWNER) is True
    assert role_is_assignable(EXTERNAL, OWNER) is True
    assert role_is_assignable(OWNER, OWNER) is False
    assert role_is_assignable(OWNER, OWNER, godmode=True) is True


def test_nobody_can_change_their_own_role_or_revoke_themselves():
    change = RoleChange(before=MEMBER, after=MEMBER)

    assert (
        can_change_member(
            is_self=True,
            workspace_grants=OWNER,
            workspace_change=change,
        )
        is False
    )


@pytest.mark.parametrize(
    ("workspace_change", "project_changes"),
    [
        (RoleChange(before=OWNER, after=VIEWER), ()),
        (None, ((OWNER, RoleChange(before=None, after=OWNER)),)),
        (None, ((OWNER, RoleChange(before=OWNER, after=None)),)),
        (
            RoleChange(before=OWNER, after=None),
            ((OWNER, RoleChange(before=OWNER, after=None)),),
        ),
    ],
)
def test_godmode_can_change_own_role_overrides_and_membership(
    workspace_change, project_changes
):
    assert (
        can_change_member(
            godmode=True,
            is_self=True,
            workspace_grants=(),
            workspace_change=workspace_change,
            project_changes=project_changes,
        )
        is True
    )


def test_an_owner_can_assign_a_subset_role_but_not_a_member_admin_role():
    assign_member = RoleChange(before=None, after=MEMBER)

    assert (
        can_change_member(
            is_self=False,
            workspace_grants=OWNER,
            workspace_change=assign_member,
        )
        is True
    )
    assert (
        can_change_member(
            is_self=False,
            workspace_grants=OWNER,
            workspace_change=RoleChange(before=None, after=OWNER),
        )
        is False
    )


def test_an_owner_cannot_demote_another_owner():
    assert (
        can_change_member(
            is_self=False,
            workspace_grants=OWNER,
            workspace_change=RoleChange(before=OWNER, after=MEMBER),
        )
        is False
    )


def test_a_role_above_the_actor_cannot_be_changed_or_revoked():
    assert (
        can_change_member(
            is_self=False,
            workspace_grants=MEMBER,
            workspace_change=RoleChange(before=OWNER, after=None),
        )
        is False
    )


def test_removing_an_override_may_not_reveal_a_higher_workspace_role():
    """K9 / spec 4.5 law 5: the revealed role must be a subset."""
    actor = grants(
        ("project", "read"),
        ("member", "read"),
        ("member", "update"),
        ("member", "delete"),
    )
    revealed_higher = RoleChange(
        before=grants(("project", "read")),
        after=grants(("project", "read"), ("audit_log", "read")),
    )

    assert (
        can_change_member(
            is_self=False,
            workspace_grants=(),
            project_changes=[(actor, revealed_higher)],
        )
        is False
    )


def test_removing_an_override_may_reveal_an_empty_workspace_role():
    change = RoleChange(before=MEMBER, after=None)

    assert (
        can_change_member(
            is_self=False,
            workspace_grants=(),
            project_changes=[(OWNER, change)],
        )
        is True
    )
    assert (
        can_change_member(
            is_self=False,
            workspace_grants=(),
            project_changes=[(VIEWER, change)],
        )
        is False
    )


def test_project_member_can_checks_the_override_being_removed():
    """Law 2 applies to the removed role too; law 5 only adds the revealed role."""
    narrow = grants(("project", "read"), ("member", "read"), ("member", "delete"))
    broader = grants(("project", "read"), ("member", "read"), ("work_item", "read"))
    revealed_within_actor = grants(("project", "read"), ("member", "read"))

    assert (
        project_member_can(
            actor_project_grants=narrow,
            member_effective_grants=broader,
            member_workspace_grants=revealed_within_actor,
            member_override_grants=broader,
            is_self=False,
        ).delete
        is False
    )


def test_project_member_can_checks_the_override_being_removed_even_if_empty_after():
    narrow = grants(("project", "read"), ("member", "read"), ("member", "delete"))
    broader = grants(("project", "read"), ("member", "read"), ("work_item", "read"))

    assert (
        project_member_can(
            actor_project_grants=narrow,
            member_effective_grants=broader,
            member_workspace_grants=(),
            member_override_grants=broader,
            is_self=False,
        ).delete
        is False
    )


def test_removing_an_override_holding_a_member_admin_role_needs_godmode():
    revealed_viewer = RoleChange(before=OWNER, after=VIEWER)

    assert (
        can_change_member(
            is_self=False,
            workspace_grants=(),
            project_changes=[(OWNER, revealed_viewer)],
        )
        is False
    )


def test_revoking_a_membership_checks_every_removed_override():
    """K9 / law 6: one override above the actor refuses the whole operation."""
    actor_project = MEMBER
    override_above = OWNER

    assert (
        can_change_member(
            is_self=False,
            workspace_grants=OWNER,
            workspace_change=RoleChange(before=MEMBER, after=None),
            project_changes=[
                (actor_project, RoleChange(before=override_above, after=None))
            ],
        )
        is False
    )


def test_revoking_a_membership_with_a_plain_override_is_allowed():
    assert (
        can_change_member(
            is_self=False,
            workspace_grants=OWNER,
            workspace_change=RoleChange(before=MEMBER, after=None),
            project_changes=[(OWNER, RoleChange(before=VIEWER, after=None))],
        )
        is True
    )


def test_setting_a_first_override_checks_the_current_effective_role():
    """D25: the workspace role is the role before the first override."""
    assert (
        can_change_member(
            is_self=False,
            workspace_grants=(),
            project_changes=[(MEMBER, RoleChange(before=OWNER, after=VIEWER))],
        )
        is False
    )


def test_a_narrow_actor_cannot_assign_a_role_above_itself():
    """F5 law 1: a non-member-admin role above the actor is still refused."""
    narrow = grants(("project", "read"), ("member", "update"))

    assert (
        can_change_member(
            is_self=False,
            workspace_grants=(),
            project_changes=[(narrow, RoleChange(before=None, after=MEMBER))],
        )
        is False
    )
    assert role_is_assignable(MEMBER, narrow) is False


def test_a_narrow_actor_cannot_change_or_revoke_a_member_above_itself():
    """F5 law 2: revoking a role above the actor is refused even when `after` is empty."""
    narrow = grants(("project", "read"), ("member", "update"))

    assert (
        can_change_member(
            is_self=False,
            workspace_grants=(),
            project_changes=[(narrow, RoleChange(before=MEMBER, after=MEMBER))],
        )
        is False
    )
    assert (
        can_change_member(
            is_self=False,
            workspace_grants=(),
            project_changes=[(narrow, RoleChange(before=MEMBER, after=None))],
        )
        is False
    )


def test_each_member_write_grant_makes_a_role_a_member_admin():
    for action in ("create", "update", "delete"):
        assert is_member_admin(grants(("member", action))) is True
    assert is_member_admin(grants(("member", "read"))) is False


def test_project_member_can_refuses_touching_my_own_override():
    can = project_member_can(
        actor_project_grants=OWNER,
        member_effective_grants=VIEWER,
        member_workspace_grants=VIEWER,
        member_override_grants=VIEWER,
        is_self=True,
    )

    assert can.update is False
    assert can.delete is False


def test_member_can_needs_the_member_write_grants():
    can = member_can(
        actor_workspace_grants=VIEWER,
        actor_project_grants={},
        member_workspace_grants=VIEWER,
        member_override_grants={},
        is_self=False,
        is_invited=False,
    )

    assert can.update is False
    assert can.delete is False


def test_project_member_can_needs_the_member_write_grants():
    can = project_member_can(
        actor_project_grants=VIEWER,
        member_effective_grants=VIEWER,
        member_workspace_grants=VIEWER,
        member_override_grants=VIEWER,
        is_self=False,
    )

    assert can.update is False
    assert can.delete is False


def test_workspace_can_for_an_owner_keeps_revoking_when_archived():
    live = workspace_can(OWNER)
    archived = workspace_can(OWNER, archived=True)

    assert live.read is True
    assert live.update is True
    assert live.create_project is True
    assert live.create_member is True
    assert live.update_member is True
    assert live.delete_member is True
    assert live.read_audit is True
    assert live.manage_roles is False
    assert live.archive is False

    assert archived.update is False
    assert archived.create_project is False
    assert archived.create_member is False
    assert archived.update_member is False
    assert archived.delete_member is True
    assert archived.read is True


def test_workspace_can_for_godmode_allows_management_but_not_writes_when_archived():
    live = workspace_can((), godmode=True)
    archived = workspace_can((), godmode=True, archived=True)

    assert live.manage_roles is True
    assert live.create_project is True
    assert archived.manage_roles is False
    assert archived.create_project is False
    assert archived.read is True


def test_workspace_read_audit_can_come_from_a_project_override():
    assert workspace_can(MEMBER, read_audit_through_project=True).read_audit is True
    assert workspace_can(MEMBER).read_audit is False


def test_project_read_audit_requires_both_project_and_audit_grants():
    audit_only = grants(("audit_log", "read"))

    assert project_can(audit_only).read_audit is False
    assert workspace_can(audit_only).read_audit is True
    assert (
        project_can(grants(("audit_log", "read"), ("project", "read"))).read_audit
        is True
    )


def test_project_can_hides_writes_when_the_workspace_or_project_is_archived():
    live = project_can(OWNER)
    project_archived = project_can(OWNER, archived=True)
    workspace_archived = project_can(OWNER, workspace_archived=True)

    assert live.update is True
    assert live.archive is True
    assert live.update_members is True
    assert live.read_members is True
    assert live.read_audit is True

    assert project_archived.update is False
    assert project_archived.update_members is False
    assert project_archived.read_members is True
    assert project_archived.archive is True

    assert workspace_archived.update is False
    assert workspace_archived.update_members is False


def test_member_can_for_an_owner_and_a_plain_member():
    can = member_can(
        actor_workspace_grants=OWNER,
        actor_project_grants={},
        member_workspace_grants=MEMBER,
        member_override_grants={},
        is_self=False,
        is_invited=False,
    )

    assert can.update is True
    assert can.delete is True
    assert can.resend_invite is False


def test_member_can_refuses_another_owner_and_the_caller_itself():
    other_owner = member_can(
        actor_workspace_grants=OWNER,
        actor_project_grants={},
        member_workspace_grants=OWNER,
        member_override_grants={},
        is_self=False,
        is_invited=False,
    )
    itself = member_can(
        actor_workspace_grants=OWNER,
        actor_project_grants={},
        member_workspace_grants=MEMBER,
        member_override_grants={},
        is_self=True,
        is_invited=False,
    )

    assert other_owner.update is False
    assert other_owner.delete is False
    assert itself.update is False
    assert itself.delete is False


def test_member_can_allows_revoking_inside_an_archived_workspace():
    can = member_can(
        actor_workspace_grants=OWNER,
        actor_project_grants={},
        member_workspace_grants=MEMBER,
        member_override_grants={},
        is_self=False,
        is_invited=False,
        workspace_archived=True,
    )

    assert can.update is False
    assert can.delete is True


def test_member_can_resend_invite_needs_an_invited_user_and_member_create():
    invited = member_can(
        actor_workspace_grants=OWNER,
        actor_project_grants={},
        member_workspace_grants=MEMBER,
        member_override_grants={},
        is_self=False,
        is_invited=True,
    )
    viewer_invited = member_can(
        actor_workspace_grants=VIEWER,
        actor_project_grants={},
        member_workspace_grants=MEMBER,
        member_override_grants={},
        is_self=False,
        is_invited=True,
    )

    assert invited.resend_invite is True
    assert viewer_invited.resend_invite is False


def test_member_can_resend_invite_is_false_in_an_archived_workspace():
    can = member_can(
        actor_workspace_grants=OWNER,
        actor_project_grants={},
        member_workspace_grants=MEMBER,
        member_override_grants={},
        is_self=False,
        is_invited=True,
        workspace_archived=True,
    )

    assert can.resend_invite is False


def test_member_can_refuses_revoking_a_member_with_an_override_above_the_actor():
    project_id = uuid4()
    can = member_can(
        actor_workspace_grants=OWNER,
        actor_project_grants={project_id: MEMBER},
        member_workspace_grants=MEMBER,
        member_override_grants={project_id: OWNER},
        is_self=False,
        is_invited=False,
    )

    assert can.delete is False


def test_project_member_can_update_works_without_an_override_but_delete_does_not():
    can = project_member_can(
        actor_project_grants=OWNER,
        member_effective_grants=VIEWER,
        member_workspace_grants=VIEWER,
        member_override_grants=None,
        is_self=False,
    )

    assert can.update is True
    assert can.delete is False


def test_project_member_can_delete_is_judged_by_the_revealed_workspace_role():
    allowed = project_member_can(
        actor_project_grants=OWNER,
        member_effective_grants=MEMBER,
        member_workspace_grants=VIEWER,
        member_override_grants=MEMBER,
        is_self=False,
    )
    refused = project_member_can(
        actor_project_grants=OWNER,
        member_effective_grants=MEMBER,
        member_workspace_grants=OWNER,
        member_override_grants=MEMBER,
        is_self=False,
    )

    assert allowed.delete is True
    assert refused.delete is False


def test_project_member_can_is_false_when_the_project_is_archived():
    can = project_member_can(
        actor_project_grants=OWNER,
        member_effective_grants=VIEWER,
        member_workspace_grants=VIEWER,
        member_override_grants=VIEWER,
        is_self=False,
        archived=True,
    )

    assert can.update is False
    assert can.delete is False


def test_godmode_member_can_hides_writes_in_an_archived_workspace():
    can = member_can(
        actor_workspace_grants=(),
        actor_project_grants={},
        member_workspace_grants=MEMBER,
        member_override_grants={},
        is_self=False,
        is_invited=True,
        workspace_archived=True,
        godmode=True,
    )

    assert can.update is False
    assert can.resend_invite is False
    assert can.delete is True


def test_godmode_project_member_can_hides_writes_when_archived():
    for archived, workspace_archived in ((True, False), (False, True)):
        can = project_member_can(
            actor_project_grants=(),
            member_effective_grants=VIEWER,
            member_workspace_grants=VIEWER,
            member_override_grants=VIEWER,
            is_self=False,
            archived=archived,
            workspace_archived=workspace_archived,
            godmode=True,
        )

        assert can.update is False
        assert can.delete is False


def test_project_can_archive_requires_an_active_workspace():
    live = project_can(OWNER)
    workspace_archived = project_can(OWNER, workspace_archived=True)
    project_archived = project_can(OWNER, archived=True)

    assert live.archive is True
    assert workspace_archived.archive is False
    assert project_archived.archive is True


def test_role_can_is_godmode_only():
    assert role_can(godmode=True).update is True
    assert role_can(godmode=False).update is False
    assert role_can(godmode=True, archived=True).clone is False


PROJECT_READ = ("project", "read")


def test_has_grant_matches_the_pair_at_any_scope():
    assert has_grant(grants(("work_item", "read"), scope="own"), "work_item", "read")
    assert has_grant(
        grants(("work_item", "read"), scope="assigned"), "work_item", "read"
    )
    assert has_grant(grants(("work_item", "read")), "work_item", "read")
    assert not has_grant(grants(("work_item", "update")), "work_item", "read")
    assert not has_grant((), "work_item", "read")


def test_project_can_work_item_and_taxonomy_keys_follow_their_grants():
    can = project_can(
        grants(
            PROJECT_READ,
            ("work_item", "read"),
            ("work_item", "delete"),
            ("state", "read"),
            ("state", "update"),
            ("label", "read"),
            ("label", "create"),
            ("label", "delete"),
        )
    )

    assert can.read_work_items is True
    assert can.read_deleted_work_items is True
    assert can.read_states is True
    assert can.read_labels is True
    assert can.update_state is True
    assert can.create_label is True
    assert can.delete_label is True
    assert can.create_work_item is False
    assert can.assign_work_item is False
    assert can.create_state is False
    assert can.delete_state is False
    assert can.update_label is False


def test_project_can_assign_needs_create_or_an_assignment_update_at_any_scope():
    assert (
        project_can(grants(PROJECT_READ, ("work_item", "create"))).assign_work_item
        is True
    )
    assignment_only = grants(PROJECT_READ) + grants(
        ("work_item", "update"),
        scope="own",
        field_groups=("assignment",),
    )
    assert project_can(assignment_only).assign_work_item is True
    # An empty field_groups list means every group, which includes assignment.
    assert (
        project_can(grants(PROJECT_READ, ("work_item", "update"))).assign_work_item
        is True
    )
    content_only = grants(
        PROJECT_READ,
        ("work_item", "update"),
        field_groups=("content",),
    )
    assert project_can(content_only).assign_work_item is False


def test_project_can_new_write_keys_are_hidden_when_archived():
    full = grants(
        PROJECT_READ,
        ("work_item", "read"),
        ("work_item", "create"),
        ("work_item", "update"),
        ("state", "create"),
        ("label", "delete"),
    )
    live = project_can(full)
    project_archived = project_can(full, archived=True)
    workspace_archived = project_can(full, workspace_archived=True)

    assert live.create_work_item is True
    assert live.assign_work_item is True
    assert live.create_state is True
    assert live.delete_label is True
    for archived in (project_archived, workspace_archived):
        assert archived.create_work_item is False
        assert archived.assign_work_item is False
        assert archived.create_state is False
        assert archived.delete_label is False
        assert archived.read_work_items is True


def test_project_can_godmode_has_every_new_key_and_archive_hides_writes():
    live = project_can((), godmode=True)
    archived = project_can((), godmode=True, archived=True)
    read_keys = {
        "read_work_items",
        "read_deleted_work_items",
        "read_states",
        "read_labels",
    }
    other_keys = {"update", "archive", "read_members", "update_members", "read_audit"}
    write_keys = set(ProjectCan.model_fields) - read_keys - other_keys

    assert all(getattr(live, key) for key in read_keys | write_keys)
    assert all(getattr(archived, key) for key in read_keys)
    assert not any(getattr(archived, key) for key in write_keys)


def test_project_can_is_all_false_without_project_read():
    can = project_can(grants(("work_item", "read"), ("state", "read")))

    assert not any(can.model_dump().values())


# The grant pairs that turn each project `can` key on, besides project:read.
PROJECT_KEY_PAIRS = {
    "update": {("project", "update")},
    "archive": {("project", "delete")},
    "read_members": {("member", "read")},
    "update_members": {("member", "read"), ("member", "update")},
    "read_audit": {("audit_log", "read")},
    "read_work_items": {("work_item", "read")},
    "create_work_item": {("work_item", "create")},
    "assign_work_item": {("work_item", "create")},
    "read_deleted_work_items": {("work_item", "delete")},
    "read_states": {("state", "read")},
    "read_labels": {("label", "read")},
    "create_state": {("state", "create")},
    "update_state": {("state", "update")},
    "delete_state": {("state", "delete")},
    "create_label": {("label", "create")},
    "update_label": {("label", "update")},
    "delete_label": {("label", "delete")},
}
# Work items, states and labels use has_grant, so any scope counts for them.
ANY_SCOPE_RESOURCES = {"work_item", "state", "label"}


@pytest.mark.parametrize("key", sorted(PROJECT_KEY_PAIRS))
def test_project_can_key_is_true_for_its_own_grant(key):
    can = project_can(grants(PROJECT_READ, *PROJECT_KEY_PAIRS[key]))
    assert getattr(can, key) is True


@pytest.mark.parametrize("key", sorted(PROJECT_KEY_PAIRS))
def test_project_can_key_is_false_for_every_other_keys_grant(key):
    own = PROJECT_KEY_PAIRS[key]
    for other, pairs in PROJECT_KEY_PAIRS.items():
        if pairs & own:
            # Sharing a pair (e.g. create_work_item and assign_work_item) is not "other".
            continue
        can = project_can(grants(PROJECT_READ, *pairs))
        assert getattr(can, key) is False, (key, other)


@pytest.mark.parametrize("key", sorted(PROJECT_KEY_PAIRS))
def test_project_can_key_scope_own_only_counts_for_any_scope_resources(key):
    pairs = PROJECT_KEY_PAIRS[key]
    can = project_can(grants(PROJECT_READ) + grants(*pairs, scope="own"))
    resource = next(iter(pairs))[0]
    expected = resource in ANY_SCOPE_RESOURCES
    assert getattr(can, key) is expected, (key, resource)
