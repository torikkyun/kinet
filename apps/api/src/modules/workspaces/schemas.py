from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    Field,
    StringConstraints,
    model_validator,
)

from src.core.schemas import (
    Email,
    Locale,
    UserStatus,
    reject_control_characters,
    reject_explicit_nulls,
)
from src.modules.access.schemas import MemberCan, OverrideCan, ProjectCan, WorkspaceCan

Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{2,40}$")]
ProjectKey = Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9]{1,9}$")]
WorkspaceName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=120),
    AfterValidator(reject_control_characters),
]
ProjectName = WorkspaceName


def _reject_description_controls(value: str) -> str:
    reject_control_characters(value.replace("\n", "").replace("\t", ""))
    return value


ProjectDescription = Annotated[
    str,
    StringConstraints(max_length=10_000),
    AfterValidator(_reject_description_controls),
]
PersonName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    AfterValidator(reject_control_characters),
]


class WorkspaceCreate(BaseModel):
    name: WorkspaceName
    slug: Slug


class WorkspaceUpdate(BaseModel):
    name: WorkspaceName


class WorkspaceRead(BaseModel):
    id: UUID
    name: str
    slug: str
    archived_at: datetime | None = None
    can: WorkspaceCan = WorkspaceCan()
    created_at: datetime
    updated_at: datetime


class WorkspaceList(BaseModel):
    items: list[WorkspaceRead] = []
    next_cursor: str | None = None


class ProjectCreate(BaseModel):
    key: ProjectKey
    name: ProjectName
    description: ProjectDescription | None = None
    start_date: date | None = None
    target_date: date | None = None


class ProjectUpdate(BaseModel):
    name: ProjectName | None = None
    description: ProjectDescription | None = None
    start_date: date | None = None
    target_date: date | None = None

    @model_validator(mode="after")
    def _no_null_for_required_fields(self) -> "ProjectUpdate":
        reject_explicit_nulls(self, ("name",))
        return self


class ProjectRead(BaseModel):
    id: UUID
    workspace_id: UUID
    key: str
    name: str
    description: str | None = None
    start_date: date | None = None
    target_date: date | None = None
    archived_at: datetime | None = None
    can: ProjectCan = ProjectCan()
    created_at: datetime
    updated_at: datetime


class ProjectList(BaseModel):
    items: list[ProjectRead] = []
    next_cursor: str | None = None


class ProjectRoleGrant(BaseModel):
    project_key: ProjectKey
    role_id: UUID


class MemberInvite(BaseModel):
    email: Email
    name: PersonName | None = None
    locale: Locale | None = None
    # Null role_id means the member only sees projects where they have an override.
    role_id: UUID | None = None
    overrides: list[ProjectRoleGrant] = Field(default=[], max_length=200)


class MemberUpdate(BaseModel):
    # Required (but nullable): an omitted body must not read as "clear the role".
    role_id: UUID | None


class MemberProjectRead(BaseModel):
    """One project of a workspace member, as seen by the caller.

    Only projects the caller can read are listed, otherwise the member list
    would leak project names across projects.
    """

    project_key: str
    project_name: str
    role_id: UUID | None = None
    role_name: str | None = None
    is_override: bool
    has_access: bool
    can: OverrideCan = OverrideCan()


class MemberInviteStatus(BaseModel):
    """Activation email state; only for an `invited` member and a caller with member:create."""

    status: Literal["sending", "sent", "failed"]
    sent_at: datetime | None = None
    expires_at: datetime | None = None


class MemberRead(BaseModel):
    user_id: UUID
    email: str
    name: str
    status: UserStatus
    role_id: UUID | None = None
    role_name: str | None = None
    # Null when there is no pending invite to show. An `active` or `disabled`
    # member was added immediately, so no invite is involved.
    invite: MemberInviteStatus | None = None
    projects: list[MemberProjectRead] = []
    can: MemberCan = MemberCan()


class MemberList(BaseModel):
    items: list[MemberRead] = []
    next_cursor: str | None = None


class OverridePut(BaseModel):
    # The override role is mandatory; only a workspace role may be empty.
    role_id: UUID


class ProjectMemberRead(BaseModel):
    """A person with project access: an override, or a workspace role with project:read."""

    user_id: UUID
    email: str
    name: str
    status: UserStatus
    project_key: str
    # Effective role in the project: the override when present, else the workspace role.
    role_id: UUID
    role_name: str
    is_override: bool
    can: OverrideCan = OverrideCan()


class ProjectMemberList(BaseModel):
    items: list[ProjectMemberRead] = []
    next_cursor: str | None = None
