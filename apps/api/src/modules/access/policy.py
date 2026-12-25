"""Pure permission rules. This module never touches the database: callers pass
role grants as plain sequences.

A grant is anything exposing `resource`, `action`, `scope` and `field_groups`:
`access.models.RoleGrant` rows and the seed `access.catalog.Grant` values both
qualify. An empty `field_groups` means every field group.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from src.modules.access.schemas import (
    MemberCan,
    OverrideCan,
    ProjectCan,
    RoleCan,
    WorkspaceCan,
)

FIELD_GROUPS = frozenset(
    {
        "content",
        "state",
        "schedule",
        "assignment",
        "classification",
        "structure",
    }
)
_MEMBER_ADMIN_ACTIONS = frozenset({"create", "update", "delete"})


class GrantLike(Protocol):
    resource: str
    action: str
    scope: str
    field_groups: Iterable[str]


def _scope_covers(grant_scope: str, needed_scope: str) -> bool:
    """`all` covers every scope; `own` and `assigned` cover only themselves."""
    return grant_scope == "all" or grant_scope == needed_scope


def _required_field_groups(grant: GrantLike) -> frozenset[str]:
    groups = frozenset(grant.field_groups or ())
    return groups or FIELD_GROUPS


def _covers_field_groups(grant: GrantLike, needed: Iterable[str]) -> bool:
    wanted = frozenset(needed)
    if not wanted:
        return True
    return _required_field_groups(grant) >= wanted


def is_allowed(
    grants: Iterable[GrantLike],
    resource: str,
    action: str,
    *,
    scope: str = "all",
    field_groups: Iterable[str] = (),
    parent_work_item_readable: bool | None = None,
    linked_work_items_readable: bool | None = None,
) -> bool:
    """Find the grant, then check its scope and limits.

    `parent_work_item_readable` is the `work_item:read` result on the parent and
    is mandatory for every comment operation. `linked_work_items_readable` is the
    same result for the work item at the other end of a structure change and is
    mandatory when `structure` is one of the changed groups. Both default to
    None, which denies: a caller must prove the extra read.

    Work item and comment callers must pass `scope` and `field_groups`
    explicitly. For `work_item:update`, pass every changed field group: the
    default empty set means "no group has to be checked", which allows any
    grant. An item that is both `own` and `assigned` is not covered by one
    scope check because the two scopes do not contain each other; call once per
    relation. `Can` is not a substitute for item/comment routes: it only checks
    scope `all` unless the route passes `any_scope=True`.
    """
    if resource == "comment" and parent_work_item_readable is not True:
        return False

    needed_groups = (
        frozenset(field_groups)
        if (resource, action) == ("work_item", "update")
        else frozenset()
    )
    if "structure" in needed_groups and linked_work_items_readable is not True:
        return False

    return any(
        grant.resource == resource
        and grant.action == action
        and _scope_covers(grant.scope, scope)
        and _covers_field_groups(grant, needed_groups)
        for grant in grants
    )


def has_grant(grants: Iterable[GrantLike], resource: str, action: str) -> bool:
    """A grant of this pair exists at some scope. Only for the `Can(any_scope=True)`
    gate and the project `can` flags; it is not the final decision."""
    return any(
        grant.resource == resource and grant.action == action for grant in grants
    )


def is_subset(subset: Iterable[GrantLike], superset: Iterable[GrantLike]) -> bool:
    """Every grant of `subset` is covered by `superset`."""
    covering_by_pair = {(grant.resource, grant.action): grant for grant in superset}
    for grant in subset:
        covering = covering_by_pair.get((grant.resource, grant.action))
        if covering is None:
            return False
        if not _scope_covers(covering.scope, grant.scope):
            return False
        if not _covers_field_groups(covering, _required_field_groups(grant)):
            return False
    return True


def is_member_admin(grants: Iterable[GrantLike]) -> bool:
    """A member-admin role may only be assigned or removed by godmode."""
    return any(
        grant.resource == "member" and grant.action in _MEMBER_ADMIN_ACTIONS
        for grant in grants
    )


@dataclass(frozen=True, slots=True)
class RoleChange:
    """The role effective before and after one membership change.

    Both sides are checked. Removing an override passes the workspace role it
    reveals as `after`; that role is checked too, and the override being removed
    is still checked as `before`.
    """

    before: Iterable[GrantLike] | None = None
    after: Iterable[GrantLike] | None = None


def can_change_member(
    *,
    is_self: bool,
    workspace_grants: Iterable[GrantLike],
    workspace_change: RoleChange | None = None,
    project_changes: Iterable[tuple[Iterable[GrantLike], RoleChange]] = (),
    godmode: bool = False,
) -> bool:
    """The role-change rules in one place.

    `workspace_grants` is the actor's workspace role. Each project change pairs
    the actor's effective grants in that project with the before/after role
    there. Godmode bypasses both the role-subset and self-modification checks.
    """
    if godmode:
        return True
    if is_self:
        return False
    if workspace_change is not None and not _scope_change_allowed(
        workspace_grants, workspace_change
    ):
        return False
    return all(
        _scope_change_allowed(actor_grants, change)
        for actor_grants, change in project_changes
    )


def _scope_change_allowed(
    actor_grants: Iterable[GrantLike], change: RoleChange
) -> bool:
    before = tuple(change.before or ())
    after = tuple(change.after or ())
    if not is_subset(before, actor_grants):
        return False
    if not is_subset(after, actor_grants):
        return False
    return not (is_member_admin(before) or is_member_admin(after))


# --- `can` blocks: all pure, shared by every endpoint. ---------------------


def workspace_can(
    grants: Iterable[GrantLike],
    *,
    archived: bool = False,
    godmode: bool = False,
    read_audit_through_project: bool = False,
) -> WorkspaceCan:
    """Workspace writes are hidden once archived; revoking membership stays.

    `archive` keeps the permission because the same grant unarchives.
    """
    writable = not archived
    member_readable = godmode or is_allowed(grants, "member", "read")
    return WorkspaceCan(
        read=godmode or is_allowed(grants, "workspace", "read"),
        # The route gate hides an unreadable workspace as 404, so `can` needs
        # the read grant as well.
        update=writable
        and (
            godmode
            or is_allowed(grants, "workspace", "read")
            and is_allowed(grants, "workspace", "update")
        ),
        archive=godmode,
        create_project=writable
        and (godmode or is_allowed(grants, "project", "create")),
        read_members=member_readable,
        create_member=writable and (godmode or is_allowed(grants, "member", "create")),
        update_member=writable
        and member_readable
        and (godmode or is_allowed(grants, "member", "update")),
        delete_member=member_readable
        and (godmode or is_allowed(grants, "member", "delete")),
        read_roles=godmode or is_allowed(grants, "role", "read"),
        manage_roles=writable and godmode,
        read_audit=(
            godmode
            or is_allowed(grants, "audit_log", "read")
            or read_audit_through_project
        ),
    )


def project_can(
    grants: Iterable[GrantLike],
    *,
    archived: bool = False,
    workspace_archived: bool = False,
    godmode: bool = False,
) -> ProjectCan:
    if not (godmode or is_allowed(grants, "project", "read")):
        return ProjectCan()
    writable = not archived and not workspace_archived
    member_readable = godmode or is_allowed(grants, "member", "read")

    def granted(resource: str, action: str) -> bool:
        return godmode or has_grant(grants, resource, action)

    def can_assign() -> bool:
        return granted("work_item", "create") or any(
            grant.resource == "work_item"
            and grant.action == "update"
            and _covers_field_groups(grant, ("assignment",))
            for grant in grants
        )

    return ProjectCan(
        update=writable and (godmode or is_allowed(grants, "project", "update")),
        archive=(godmode or is_allowed(grants, "project", "delete"))
        and (archived or not workspace_archived),
        read_members=member_readable,
        update_members=writable
        and member_readable
        and (godmode or is_allowed(grants, "member", "update")),
        read_audit=godmode
        or (
            is_allowed(grants, "audit_log", "read")
            and is_allowed(grants, "project", "read")
        ),
        read_work_items=granted("work_item", "read"),
        create_work_item=writable and granted("work_item", "create"),
        assign_work_item=writable and can_assign(),
        read_deleted_work_items=granted("work_item", "delete"),
        read_states=granted("state", "read"),
        read_labels=granted("label", "read"),
        create_state=writable and granted("state", "create"),
        update_state=writable and granted("state", "update"),
        delete_state=writable and granted("state", "delete"),
        create_label=writable and granted("label", "create"),
        update_label=writable and granted("label", "update"),
        delete_label=writable and granted("label", "delete"),
    )


def member_can(
    *,
    actor_workspace_grants: Iterable[GrantLike],
    actor_project_grants: Mapping[UUID, Iterable[GrantLike]],
    member_workspace_grants: Iterable[GrantLike],
    member_override_grants: Mapping[UUID, Iterable[GrantLike]],
    is_self: bool,
    is_invited: bool,
    workspace_archived: bool = False,
    godmode: bool = False,
) -> MemberCan:
    """`can` of a workspace member row. Revoking the membership is allowed even
    in an archived workspace, so `delete` is not masked."""
    writable = not workspace_archived
    if godmode:
        return MemberCan(
            update=writable,
            delete=True,
            resend_invite=writable and is_invited,
        )

    can_read_members = is_allowed(actor_workspace_grants, "member", "read")
    return MemberCan(
        update=(
            writable
            and can_read_members
            and is_allowed(actor_workspace_grants, "member", "update")
            and can_change_member(
                is_self=is_self,
                workspace_grants=actor_workspace_grants,
                workspace_change=RoleChange(
                    before=member_workspace_grants,
                    after=member_workspace_grants,
                ),
            )
        ),
        delete=(
            can_read_members
            and is_allowed(actor_workspace_grants, "member", "delete")
            and can_change_member(
                is_self=is_self,
                workspace_grants=actor_workspace_grants,
                workspace_change=RoleChange(before=member_workspace_grants, after=None),
                project_changes=[
                    (
                        actor_project_grants.get(project_id, ()),
                        RoleChange(before=grants, after=None),
                    )
                    for project_id, grants in member_override_grants.items()
                ],
            )
        ),
        resend_invite=(
            writable
            and is_invited
            and is_allowed(actor_workspace_grants, "member", "create")
            and can_read_members
        ),
    )


def project_member_can(
    *,
    actor_project_grants: Iterable[GrantLike],
    member_effective_grants: Iterable[GrantLike],
    member_workspace_grants: Iterable[GrantLike],
    member_override_grants: Iterable[GrantLike] | None,
    is_self: bool,
    archived: bool = False,
    workspace_archived: bool = False,
    godmode: bool = False,
) -> OverrideCan:
    """`can` of one project row of a member. `delete` is false without an
    override; both the override removed and the workspace role it reveals must
    be covered by the actor's grants."""
    writable = not archived and not workspace_archived
    if godmode:
        return OverrideCan(
            update=writable,
            delete=writable and member_override_grants is not None,
        )

    can_read_members = is_allowed(actor_project_grants, "member", "read")
    return OverrideCan(
        update=(
            writable
            and can_read_members
            and is_allowed(actor_project_grants, "member", "update")
            and can_change_member(
                is_self=is_self,
                workspace_grants=(),
                project_changes=[
                    (
                        actor_project_grants,
                        RoleChange(
                            before=member_effective_grants,
                            after=member_effective_grants,
                        ),
                    )
                ],
            )
        ),
        delete=(
            writable
            and can_read_members
            and member_override_grants is not None
            and is_allowed(actor_project_grants, "member", "delete")
            and can_change_member(
                is_self=is_self,
                workspace_grants=(),
                project_changes=[
                    (
                        actor_project_grants,
                        RoleChange(
                            before=member_override_grants,
                            after=member_workspace_grants,
                        ),
                    )
                ],
            )
        ),
    )


def role_can(*, godmode: bool, archived: bool = False) -> RoleCan:
    """Role CRUD is godmode-only, so every key follows the flag."""
    allowed = godmode and not archived
    return RoleCan(update=allowed, delete=allowed, clone=allowed)


def role_is_assignable(
    role_grants: Iterable[GrantLike],
    actor_grants: Iterable[GrantLike],
    *,
    godmode: bool = False,
) -> bool:
    """Used by the assignable-role list: a role must be covered by the actor and
    must not be member-admin."""
    if godmode:
        return True
    return not is_member_admin(role_grants) and is_subset(role_grants, actor_grants)
