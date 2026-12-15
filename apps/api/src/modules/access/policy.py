"""Pure permission rules (project spec 4.4 and 4.5). This module never touches
the database: callers pass role grants as plain sequences.

A grant is anything exposing `resource`, `action`, `scope` and `field_groups`:
`access.models.RoleGrant` rows and the seed `access.catalog.Grant` values both
qualify. An empty `field_groups` means every field group (spec M1 3.3).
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
    """Spec 4.4 steps 3-7: find the grant, then check its scope and limits.

    `parent_work_item_readable` is the `work_item:read` result on the parent and
    is mandatory for every comment operation. `linked_work_items_readable` is the
    same result for the work item at the other end of a structure change and is
    mandatory when `structure` is one of the changed groups. Both default to
    None, which denies: a caller must prove the extra read.

    M2 callers must pass `scope` and `field_groups` explicitly. For
    `work_item:update`, pass every changed field group: the default empty set
    means "no group has to be checked", which allows any grant. An item that is
    both `own` and `assigned` is not covered by one scope check because the two
    scopes do not contain each other; call once per relation. `Can` is not a
    substitute for item/comment routes: it only checks scope `all`.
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


def is_subset(subset: Iterable[GrantLike], superset: Iterable[GrantLike]) -> bool:
    """Spec 4.5 law 1: every grant of `subset` is covered by `superset`."""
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
    """Spec 4.5 law 3: such a role may only be assigned (or removed) by godmode."""
    return any(
        grant.resource == "member" and grant.action in _MEMBER_ADMIN_ACTIONS
        for grant in grants
    )


@dataclass(frozen=True, slots=True)
class RoleChange:
    """The role effective before and after one membership change.

    Both sides are checked (laws 1 and 2). Removing an override passes the
    workspace role it reveals as `after`; law 5 only adds that role, it does not
    exempt the override being removed.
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
    """Spec 4.5 laws 1-6 in one place (K9).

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


# --- `can` blocks (spec M1 3.6); all pure, shared by every endpoint. ---------


def _permits(grants: Iterable[GrantLike], resource: str, action: str) -> bool:
    return is_allowed(grants, resource, action)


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
    member_readable = godmode or _permits(grants, "member", "read")
    return WorkspaceCan(
        read=godmode or _permits(grants, "workspace", "read"),
        # The route gate hides an unreadable workspace as 404, so `can` needs
        # the read grant as well (R2).
        update=writable
        and (
            godmode
            or _permits(grants, "workspace", "read")
            and _permits(grants, "workspace", "update")
        ),
        archive=godmode,
        create_project=writable and (godmode or _permits(grants, "project", "create")),
        read_members=member_readable,
        create_member=writable and (godmode or _permits(grants, "member", "create")),
        update_member=writable
        and member_readable
        and (godmode or _permits(grants, "member", "update")),
        delete_member=member_readable
        and (godmode or _permits(grants, "member", "delete")),
        read_roles=godmode or _permits(grants, "role", "read"),
        manage_roles=writable and godmode,
        read_audit=(
            godmode
            or _permits(grants, "audit_log", "read")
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
    if not (godmode or _permits(grants, "project", "read")):
        return ProjectCan()
    writable = not archived and not workspace_archived
    member_readable = godmode or _permits(grants, "member", "read")
    return ProjectCan(
        update=writable and (godmode or _permits(grants, "project", "update")),
        archive=(godmode or _permits(grants, "project", "delete"))
        and (archived or not workspace_archived),
        read_members=member_readable,
        update_members=writable
        and member_readable
        and (godmode or _permits(grants, "member", "update")),
        read_audit=godmode
        or (
            _permits(grants, "audit_log", "read")
            and _permits(grants, "project", "read")
        ),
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
    in an archived workspace (spec M1 3.2), so `delete` is not masked."""
    writable = not workspace_archived
    if godmode:
        return MemberCan(
            update=writable,
            delete=True,
            resend_invite=writable and is_invited,
        )

    can_read_members = _permits(actor_workspace_grants, "member", "read")
    return MemberCan(
        update=(
            writable
            and can_read_members
            and _permits(actor_workspace_grants, "member", "update")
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
            and _permits(actor_workspace_grants, "member", "delete")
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
            and can_read_members
            and _permits(actor_workspace_grants, "member", "create")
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
    be subsets (laws 2 and 5)."""
    writable = not archived and not workspace_archived
    if godmode:
        return OverrideCan(
            update=writable,
            delete=writable and member_override_grants is not None,
        )

    can_read_members = _permits(actor_project_grants, "member", "read")
    return OverrideCan(
        update=(
            writable
            and can_read_members
            and _permits(actor_project_grants, "member", "update")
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
            and _permits(actor_project_grants, "member", "delete")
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
    """Role CRUD is godmode-only (A-05), so every key follows the flag."""
    allowed = godmode and not archived
    return RoleCan(update=allowed, delete=allowed, clone=allowed)


def role_is_assignable(
    role_grants: Iterable[GrantLike],
    actor_grants: Iterable[GrantLike],
    *,
    godmode: bool = False,
) -> bool:
    """Spec 4.5 laws 1 and 3, used by the assignable-role list."""
    if godmode:
        return True
    return not is_member_admin(role_grants) and is_subset(role_grants, actor_grants)
