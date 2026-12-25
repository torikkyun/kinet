import unicodedata
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    Field,
    StringConstraints,
    model_validator,
)

from src.core.schemas import (
    reject_control_characters,
    reject_description_controls,
    reject_explicit_nulls,
)
from src.modules.access.schemas import FieldGroup

# The number has at most 9 digits: the column is a 32-bit integer.
ItemKey = Annotated[
    str, StringConstraints(pattern=r"^[A-Z][A-Z0-9]{1,9}-[1-9][0-9]{0,8}$")
]
AssigneeFilter = UUID | Literal["none"]
StateCategory = Literal["backlog", "unstarted", "started", "completed", "canceled"]
LabelColor = Literal[
    "gray", "red", "orange", "yellow", "green", "blue", "purple", "pink"
]
Priority = Literal["none", "low", "medium", "high", "urgent"]
LinkType = Literal["blocks", "blocked_by", "relates"]


def _normalize_name(value: object) -> object:
    # NFC, so the same visible name typed in two Unicode forms is one name.
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value)
    return value


StateName = Annotated[
    str,
    # Pydantic runs this before-validator first, so names are NFC-normalised before the length check.
    StringConstraints(strip_whitespace=True, min_length=1, max_length=50),
    BeforeValidator(_normalize_name),
    AfterValidator(reject_control_characters),
]
LabelName = StateName
Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=255),
    BeforeValidator(_normalize_name),
    AfterValidator(reject_control_characters),
]
Description = Annotated[
    str,
    StringConstraints(max_length=50_000),
    AfterValidator(reject_description_controls),
]


def _not_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("body may not be blank")
    return value


CommentBody = Annotated[
    str,
    StringConstraints(min_length=1, max_length=20_000),
    AfterValidator(reject_description_controls),
    AfterValidator(_not_blank),
]
Estimate = Annotated[
    Decimal,
    Field(ge=0, le=Decimal("999999.99"), max_digits=8, decimal_places=2),
]


def _reject_duplicate_ids(ids: list[UUID]) -> list[UUID]:
    if len(set(ids)) != len(ids):
        raise ValueError("ids must be unique")
    return ids


LabelIds = Annotated[
    list[UUID],
    Field(max_length=50),
    AfterValidator(_reject_duplicate_ids),
]


def _check_date_order(start: date | None, due: date | None) -> None:
    if start is not None and due is not None and due < start:
        raise ValueError("due_date is before start_date")


class StateRead(BaseModel):
    id: UUID
    name: str
    category: StateCategory
    position: int


class StateCreate(BaseModel):
    name: StateName
    category: StateCategory


class StateUpdate(BaseModel):
    name: StateName


class StateOrder(BaseModel):
    state_ids: list[UUID] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def _unique(self) -> "StateOrder":
        if len(set(self.state_ids)) != len(self.state_ids):
            raise ValueError("state_ids must be unique")
        return self


class StateList(BaseModel):
    items: list[StateRead] = []
    next_cursor: str | None = None


class LabelRead(BaseModel):
    id: UUID
    name: str
    color: LabelColor


class LabelCreate(BaseModel):
    name: LabelName
    color: LabelColor


class LabelUpdate(BaseModel):
    name: LabelName | None = None
    color: LabelColor | None = None

    @model_validator(mode="after")
    def _no_null_for_required_fields(self) -> "LabelUpdate":
        reject_explicit_nulls(self, ("name", "color"))
        return self


class LabelList(BaseModel):
    items: list[LabelRead] = []
    next_cursor: str | None = None


class WorkItemUser(BaseModel):
    id: UUID
    name: str


class WorkItemAssignee(WorkItemUser):
    # False when the person can no longer take work: disabled, left the
    # workspace, or without project:read.
    available: bool


class AssigneeList(BaseModel):
    items: list[WorkItemUser] = []
    next_cursor: str | None = None


class WorkItemRef(BaseModel):
    id: UUID
    key: str
    title: str
    state: StateRead


class WorkItemLinkCreate(BaseModel):
    type: LinkType
    target_key: ItemKey


class WorkItemLinkRead(BaseModel):
    id: UUID
    type: LinkType
    item: WorkItemRef


class WorkItemCan(BaseModel):
    update: list[FieldGroup] = []
    delete: bool = False
    comment: bool = False


class CommentCan(BaseModel):
    update: bool = False
    delete: bool = False


class WorkItemSummary(BaseModel):
    id: UUID
    key: str
    number: int
    title: str
    state: StateRead
    priority: Priority
    assignee: WorkItemAssignee | None = None
    labels: list[LabelRead] = []
    parent: WorkItemRef | None = None
    start_date: date | None = None
    due_date: date | None = None
    estimate: float | None = None
    created_by: WorkItemUser
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None
    can: WorkItemCan = WorkItemCan()


class WorkItemRead(WorkItemSummary):
    description: str | None = None
    children: list[WorkItemRef] = []
    links: list[WorkItemLinkRead] = []


class WorkItemList(BaseModel):
    items: list[WorkItemSummary] = []
    next_cursor: str | None = None


class WorkItemCreate(BaseModel):
    title: Title
    description: Description | None = None
    state_id: UUID | None = None
    priority: Priority = "none"
    assignee_id: UUID | None = None
    parent_key: ItemKey | None = None
    start_date: date | None = None
    due_date: date | None = None
    estimate: Estimate | None = None
    label_ids: LabelIds = []

    @model_validator(mode="after")
    def _dates_in_order(self) -> "WorkItemCreate":
        _check_date_order(self.start_date, self.due_date)
        return self


class WorkItemUpdate(BaseModel):
    title: Title | None = None
    description: Description | None = None
    state_id: UUID | None = None
    priority: Priority | None = None
    assignee_id: UUID | None = None
    parent_key: ItemKey | None = None
    start_date: date | None = None
    due_date: date | None = None
    estimate: Estimate | None = None
    label_ids: LabelIds | None = None

    @model_validator(mode="after")
    def _required_fields_are_not_null(self) -> "WorkItemUpdate":
        reject_explicit_nulls(self, ("title", "state_id", "priority", "label_ids"))
        _check_date_order(self.start_date, self.due_date)
        return self


class WorkItemDeletedRead(BaseModel):
    id: UUID
    key: str
    title: str
    deleted_at: datetime


class WorkItemDeletedList(BaseModel):
    items: list[WorkItemDeletedRead] = []
    next_cursor: str | None = None


class CommentRead(BaseModel):
    id: UUID
    body: str
    author: WorkItemUser
    created_at: datetime
    edited_at: datetime | None = None
    can: CommentCan = CommentCan()


class CommentCreate(BaseModel):
    body: CommentBody


class CommentUpdate(BaseModel):
    body: CommentBody


class CommentList(BaseModel):
    items: list[CommentRead] = []
    next_cursor: str | None = None
