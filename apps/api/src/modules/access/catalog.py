"""Seed data for the permission model (spec M1 2.1 and 2.2).

The catalog is data, not logic: adding a resource (agent, repository) means
adding a row here, not changing the grant structure.
"""

from dataclasses import dataclass

_ALL = ("all",)
_SCOPED = ("all", "own", "assigned")


@dataclass(frozen=True, slots=True)
class CatalogEntry:
    resource: str
    action: str
    scopes: tuple[str, ...]
    has_field_groups: bool = False


@dataclass(frozen=True, slots=True)
class Grant:
    resource: str
    action: str
    scope: str = "all"
    # Empty means every field group, which is what the seed roles intend.
    field_groups: tuple[str, ...] = ()


PERMISSION_CATALOG: tuple[CatalogEntry, ...] = (
    CatalogEntry("workspace", "read", _ALL),
    CatalogEntry("workspace", "update", _ALL),
    CatalogEntry("project", "create", _ALL),
    CatalogEntry("project", "read", _ALL),
    CatalogEntry("project", "update", _ALL),
    CatalogEntry("project", "delete", _ALL),
    CatalogEntry("member", "read", _ALL),
    CatalogEntry("member", "create", _ALL),
    CatalogEntry("member", "update", _ALL),
    CatalogEntry("member", "delete", _ALL),
    CatalogEntry("role", "read", _ALL),
    CatalogEntry("audit_log", "read", _ALL),
    CatalogEntry("work_item", "read", _SCOPED),
    CatalogEntry("work_item", "create", _ALL),
    CatalogEntry("work_item", "update", _SCOPED, has_field_groups=True),
    CatalogEntry("work_item", "delete", _SCOPED),
    CatalogEntry("comment", "read", _SCOPED),
    CatalogEntry("comment", "create", _ALL),
    CatalogEntry("comment", "update", _SCOPED),
    CatalogEntry("comment", "delete", _SCOPED),
    CatalogEntry("state", "read", _ALL),
    CatalogEntry("state", "create", _ALL),
    CatalogEntry("state", "update", _ALL),
    CatalogEntry("state", "delete", _ALL),
    CatalogEntry("label", "read", _ALL),
    CatalogEntry("label", "create", _ALL),
    CatalogEntry("label", "update", _ALL),
    CatalogEntry("label", "delete", _ALL),
    CatalogEntry("timeline", "read", _ALL),
    CatalogEntry("dashboard", "read", _ALL),
    CatalogEntry("dashboard", "create", _ALL),
    CatalogEntry("dashboard", "update", _ALL),
    CatalogEntry("dashboard", "delete", _ALL),
)


def _read_grants(*resources: str) -> tuple[Grant, ...]:
    return tuple(Grant(resource, "read") for resource in resources)


DEFAULT_ROLE_GRANTS: dict[str, tuple[Grant, ...]] = {
    "Owner": tuple(Grant(entry.resource, entry.action) for entry in PERMISSION_CATALOG),
    "Member": (
        Grant("work_item", "read"),
        Grant("work_item", "create"),
        Grant("work_item", "update"),
        Grant("work_item", "delete"),
        Grant("comment", "read"),
        Grant("comment", "create"),
        Grant("comment", "update", scope="own"),
        Grant("comment", "delete", scope="own"),
        Grant("label", "read"),
        Grant("label", "create"),
        Grant("label", "update"),
        Grant("label", "delete"),
        *_read_grants(
            "workspace",
            "project",
            "member",
            "role",
            "state",
            "timeline",
            "dashboard",
        ),
    ),
    "Viewer": _read_grants(
        "workspace",
        "project",
        "member",
        "role",
        "work_item",
        "comment",
        "state",
        "label",
        "timeline",
        "dashboard",
    ),
    "External-Client": (
        *_read_grants("workspace", "project", "state", "label"),
        Grant("work_item", "read"),
        Grant("comment", "read"),
        Grant("comment", "create"),
    ),
}
