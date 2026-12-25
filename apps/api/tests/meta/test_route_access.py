from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.exceptions import DependencyScopeError
from fastapi.routing import APIRoute
from sqlalchemy.orm import Session

from src.core.db import SessionDep, get_session
from src.main import app
from src.modules.access.deps import (
    ACCESS_MARKER,
    Authenticated,
    Can,
    Godmode,
    Public,
    WorkspaceMember,
)
from src.modules.work_items import router as work_items_router

# FastAPI's own documentation endpoints do not declare application access.
IGNORED_PATHS = {"/docs", "/docs/oauth2-redirect", "/openapi.json", "/redoc"}
# /health is the one route allowed to touch the session dependency directly.
SESSION_EXEMPT_PATHS = IGNORED_PATHS | {"/api/v1/health"}

ACCESS_KINDS = {"public", "authenticated", "workspace_member", "godmode", "can"}
SCOPE_CHECKED_RESOURCES = {"work_item", "comment"}


def iter_api_routes(routes) -> list[APIRoute]:
    """Flatten routes; newer FastAPI keeps included routers in a wrapper."""
    found: list[APIRoute] = []
    for route in routes:
        if isinstance(route, APIRoute):
            found.append(route)
            continue
        original = getattr(route, "original_router", None)
        if original is not None:
            found.extend(iter_api_routes(original.routes))
    return found


def _collect_rules(dependant) -> list:
    rules = []
    for dependency in dependant.dependencies:
        rule = getattr(dependency.call, ACCESS_MARKER, None)
        if rule is not None:
            rules.append(rule)
        rules.extend(_collect_rules(dependency))
    return rules


def _route_rules(route: APIRoute) -> list:
    # route.dependencies are already part of route.dependant; scanning both
    # would double-count and hide a route that declares the same rule twice.
    return _collect_rules(route.dependant)


def _route_label(route: APIRoute) -> str:
    methods = ",".join(sorted(route.methods or []))
    return f"{methods} {route.path}"


def scope_issues(routes) -> list[str]:
    """Routes that gate work items or comments without `any_scope=True`.

    Scope `all` would refuse an `own` or `assigned` grant before the service can
    decide per item, so these gates must let any scope through.
    """
    issues: list[str] = []
    for route in iter_api_routes(routes):
        if any(
            rule.kind == "can"
            and rule.resource in SCOPE_CHECKED_RESOURCES
            and not rule.any_scope
            for rule in _route_rules(route)
        ):
            issues.append(_route_label(route))
    return issues


def archived_allowed_routes(routes) -> list[str]:
    """Routes whose gate lets a write through an archived workspace or project."""
    return [
        _route_label(route)
        for route in iter_api_routes(routes)
        if any(
            rule.kind == "can" and rule.allow_archived for rule in _route_rules(route)
        )
    ]


def route_issues(routes) -> tuple[list[str], list[str]]:
    missing: list[str] = []
    conflicting: list[str] = []
    for route in iter_api_routes(routes):
        if route.path in IGNORED_PATHS:
            continue
        rules = _route_rules(route)
        if not rules:
            missing.append(_route_label(route))
        elif len(rules) > 1 or any(rule.kind not in ACCESS_KINDS for rule in rules):
            conflicting.append(_route_label(route))
    return missing, conflicting


def _dependants(dependant):
    for dependency in dependant.dependencies:
        yield dependency
        yield from _dependants(dependency)


def direct_session_issues(routes) -> list[str]:
    """Routes where get_session reaches a dependency without scope="function".

    FastAPI already refuses such a registration (get_session depends on a
    function-scoped generator), so this scan is a second check over the built app.
    `SessionDep` and any dependency that itself declares `SessionDep` create the
    dependency with scope="function", at any depth. A direct `Depends(get_session)`
    (parameter default, Annotated, or nested inside another dependency) leaves the
    scope unset and is rejected. Counting SessionDep parameters would wrongly
    reject a permission dependency that legitimately needs the session.
    """
    issues: list[str] = []
    for route in iter_api_routes(routes):
        if route.path in SESSION_EXEMPT_PATHS:
            continue
        if any(
            dependency.call is get_session and dependency.scope != "function"
            for dependency in _dependants(route.dependant)
        ):
            issues.append(_route_label(route))
    return issues


def test_every_route_declares_exactly_one_access_kind():
    missing, conflicting = route_issues(app.routes)

    assert missing == [], f"routes without an access declaration: {missing}"
    assert conflicting == [], f"routes with an ambiguous access rule: {conflicting}"


def test_every_route_uses_session_dep_not_get_session_directly():
    assert direct_session_issues(app.routes) == []


def test_work_item_and_comment_gates_let_every_scope_through():
    assert scope_issues(app.routes) == []


def test_meta_self_test_flags_work_item_gate_without_any_scope():
    mini = FastAPI()

    @mini.get("/items", dependencies=[Depends(Can("work_item", "read"))])
    def items():
        return {"ok": True}

    @mini.get(
        "/comments",
        dependencies=[Depends(Can("comment", "read", any_scope=True))],
    )
    def comments():
        return {"ok": True}

    @mini.get("/project", dependencies=[Depends(Can("project", "read"))])
    def project():
        return {"ok": True}

    assert scope_issues(mini.routes) == ["GET /items"]


def test_only_the_deleted_work_item_list_is_readable_on_archived_projects():
    # Every route of the work_items module: states, labels, items, comments, assignees.
    module_routes = [
        route
        for route in iter_api_routes(app.routes)
        if route.endpoint.__module__ == work_items_router.__name__
    ]
    assert archived_allowed_routes(module_routes) == [
        "GET /api/v1/workspaces/{workspace_slug}/projects/{project_key}/work-items/deleted"
    ]


def test_meta_self_test_flags_allow_archived_on_a_write():
    mini = FastAPI()

    @mini.patch(
        "/items/{item_key}",
        dependencies=[Depends(Can("work_item", "update", allow_archived=True))],
    )
    def update_item(item_key: str):
        return {"ok": True}

    @mini.get(
        "/items/deleted",
        dependencies=[Depends(Can("work_item", "delete", allow_archived=True))],
    )
    def deleted():
        return {"ok": True}

    assert archived_allowed_routes(mini.routes) == [
        "PATCH /items/{item_key}",
        "GET /items/deleted",
    ]


def test_every_json_route_declares_a_response_model():
    missing = []
    for route in iter_api_routes(app.routes):
        if route.path in IGNORED_PATHS or route.path.endswith(".csv"):
            continue
        if route.status_code == 204:
            continue
        if route.response_model is None:
            missing.append(_route_label(route))
    assert missing == [], f"routes without response_model: {missing}"


def test_meta_self_test_detects_an_unmarked_route():
    mini = FastAPI()

    @mini.get("/unmarked")
    def unmarked():
        return {"ok": True}

    assert route_issues(mini.routes) == (["GET /unmarked"], [])


def test_meta_self_test_detects_public_and_can_together():
    mini = FastAPI()

    @mini.get(
        "/both",
        dependencies=[Depends(Public), Depends(Can("work_item", "read"))],
    )
    def both():
        return {"ok": True}

    assert route_issues(mini.routes) == ([], ["GET /both"])


def test_meta_self_test_detects_two_non_can_kinds():
    mini = FastAPI()

    @mini.get(
        "/two",
        dependencies=[Depends(Authenticated), Depends(Godmode)],
    )
    def two():
        return {"ok": True}

    assert route_issues(mini.routes) == ([], ["GET /two"])


def test_meta_self_test_accepts_a_marked_route():
    mini = FastAPI()

    @mini.get("/public", dependencies=[Depends(Public)])
    def public():
        return {"ok": True}

    assert route_issues(mini.routes) == ([], [])


def test_meta_self_test_accepts_all_five_access_kinds():
    mini = FastAPI()

    @mini.get("/public", dependencies=[Depends(Public)])
    def public():
        return {"ok": True}

    @mini.get("/authenticated", dependencies=[Depends(Authenticated)])
    def authenticated():
        return {"ok": True}

    @mini.get("/workspace-member", dependencies=[Depends(WorkspaceMember)])
    def workspace_member():
        return {"ok": True}

    @mini.get("/godmode", dependencies=[Depends(Godmode)])
    def godmode():
        return {"ok": True}

    @mini.get("/can", dependencies=[Depends(Can("workspace", "read"))])
    def can():
        return {"ok": True}

    assert route_issues(mini.routes) == ([], [])


def test_meta_self_test_flags_two_can_rules_on_one_route():
    mini = FastAPI()

    @mini.get(
        "/two-cans",
        dependencies=[
            Depends(Can("workspace", "read")),
            Depends(Can("project", "read")),
        ],
    )
    def two_cans():
        return {"ok": True}

    assert route_issues(mini.routes) == ([], ["GET /two-cans"])


def test_direct_depends_get_session_is_rejected_when_the_route_is_registered():
    # get_session depends on the connection-slot dependency with scope="function"
    # (core/db.py), so FastAPI itself refuses a get_session registered without
    # that scope: a "request"-scoped generator cannot depend on a "function"
    # one. The meta check below stays as a second line of defence.
    def by_default(session: Session = Depends(get_session)):
        return {"ok": True}

    def by_annotation(session: Annotated[Session, Depends(get_session)]):
        return {"ok": True}

    def nested_bad(session: Session = Depends(get_session)):
        return None

    def session_dep_route(session: SessionDep):
        return {"ok": True}

    with pytest.raises(DependencyScopeError):
        FastAPI().get("/by-default", dependencies=[Depends(Public)])(by_default)
    with pytest.raises(DependencyScopeError):
        FastAPI().get("/by-annotation", dependencies=[Depends(Public)])(by_annotation)
    with pytest.raises(DependencyScopeError):
        FastAPI().get(
            "/route-dependency",
            dependencies=[Depends(Public), Depends(get_session)],
        )(lambda: {"ok": True})
    with pytest.raises(DependencyScopeError):
        FastAPI().get("/nested", dependencies=[Depends(Public), Depends(nested_bad)])(
            lambda: {"ok": True}
        )

    via_dep = FastAPI()
    via_dep.get("/via-dep", dependencies=[Depends(Public)])(session_dep_route)
    assert direct_session_issues(via_dep.routes) == []


def test_meta_self_test_allows_session_dep_through_a_route_dependency():
    def permission_dependency(session: SessionDep):
        return None

    def endpoint_with_session(session: SessionDep):
        return {"ok": True}

    with_endpoint_session = FastAPI()
    with_endpoint_session.get(
        "/with-endpoint-session",
        dependencies=[Depends(permission_dependency)],
    )(endpoint_with_session)

    without_endpoint_session = FastAPI()
    without_endpoint_session.get(
        "/without-endpoint-session",
        dependencies=[Depends(permission_dependency)],
    )(lambda: {"ok": True})

    assert direct_session_issues(with_endpoint_session.routes) == []
    assert direct_session_issues(without_endpoint_session.routes) == []
