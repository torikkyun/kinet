import unicodedata
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    StringConstraints,
    model_validator,
)

from src.core.schemas import (
    reject_control_characters,
    reject_description_controls,
    reject_explicit_nulls,
)

Scope = Literal["all", "own", "assigned"]
FieldGroup = Literal[
    "content", "state", "schedule", "assignment", "classification", "structure"
]


def _normalize_role_name(value: object) -> object:
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value).strip()
    return value


RoleName = Annotated[
    str,
    BeforeValidator(_normalize_role_name),
    StringConstraints(strip_whitespace=True, min_length=1, max_length=80),
    AfterValidator(reject_control_characters),
]
RoleDescription = Annotated[
    str,
    StringConstraints(max_length=10_000),
    AfterValidator(reject_description_controls),
]


class WorkspaceCan(BaseModel):
    """spec M1 3.6: every write key is false once the workspace is archived."""

    read: bool = False
    update: bool = False
    archive: bool = False
    create_project: bool = False
    read_members: bool = False
    create_member: bool = False
    update_member: bool = False
    delete_member: bool = False
    read_roles: bool = False
    manage_roles: bool = False
    read_audit: bool = False


class ProjectCan(BaseModel):
    update: bool = False
    archive: bool = False
    read_members: bool = False
    update_members: bool = False
    read_audit: bool = False
    read_work_items: bool = False
    create_work_item: bool = False
    assign_work_item: bool = False
    read_deleted_work_items: bool = False
    read_states: bool = False
    read_labels: bool = False
    create_state: bool = False
    update_state: bool = False
    delete_state: bool = False
    create_label: bool = False
    update_label: bool = False
    delete_label: bool = False


class MemberCan(BaseModel):
    update: bool = False
    delete: bool = False
    resend_invite: bool = False


class OverrideCan(BaseModel):
    update: bool = False
    delete: bool = False


class RoleCan(BaseModel):
    update: bool = False
    delete: bool = False
    clone: bool = False


class RoleGrantRead(BaseModel):
    resource: str
    action: str
    scope: Scope = "all"
    field_groups: list[FieldGroup] = []


class RoleGrantInput(BaseModel):
    resource: Annotated[str, StringConstraints(min_length=1, max_length=50)]
    action: Annotated[str, StringConstraints(min_length=1, max_length=50)]
    scope: Scope = "all"
    # Empty means every group; sending all six groups is stored as [].
    field_groups: list[FieldGroup] = []


class RoleCreate(BaseModel):
    name: RoleName
    description: RoleDescription | None = None


class RoleUpdate(BaseModel):
    name: RoleName | None = None
    description: RoleDescription | None = None

    @model_validator(mode="after")
    def _no_null_for_required_fields(self) -> "RoleUpdate":
        reject_explicit_nulls(self, ("name",))
        return self


class RoleClone(BaseModel):
    # Empty means the server appends " (bản sao)" to the source name.
    name: RoleName | None = None


class RoleGrantsUpdate(BaseModel):
    grants: list[RoleGrantInput]


class RoleRead(BaseModel):
    id: UUID
    name: str
    description: str | None = None
    grants: list[RoleGrantRead] = []
    # Live usage counts; override_count covers the whole workspace.
    workspace_member_count: int = 0
    override_count: int = 0
    # True when a grant contains member:create/update/delete.
    is_member_admin: bool = False
    can: RoleCan = RoleCan()
    created_at: datetime
    updated_at: datetime


class RoleList(BaseModel):
    items: list[RoleRead] = []
    next_cursor: str | None = None


class AssignableRoleRead(BaseModel):
    id: UUID
    name: str
    description: str | None = None


class AssignableRoleList(BaseModel):
    items: list[AssignableRoleRead] = []
    next_cursor: str | None = None


class PermissionCatalogRead(BaseModel):
    resource: str
    action: str
    scopes: list[str] = []
    has_field_groups: bool = False


class PermissionCatalogList(BaseModel):
    items: list[PermissionCatalogRead] = []
    next_cursor: str | None = None
