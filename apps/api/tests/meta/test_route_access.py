import inspect
from typing import Annotated

from fastapi import Depends, FastAPI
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

# FastAPI's own documentation endpoints do not declare application access.
IGNORED_PATHS = {"/docs", "/docs/oauth2-redirect", "/openapi.json", "/redoc"}
# /health is the one route allowed to touch the session dependency directly.
SESSION_EXEMPT_PATHS = IGNORED_PATHS | {"/api/v1/health"}

ACCESS_KINDS = {"public", "authenticated", "workspace_member", "godmode", "can"}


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


def _session_dep_params(route: APIRoute) -> int:
    return sum(
        1
        for parameter in inspect.signature(route.endpoint).parameters.values()
        if parameter.annotation is SessionDep
    )


def direct_session_issues(routes) -> list[str]:
    """Routes taking get_session outside a `SessionDep` parameter (or wrong scope).

    `SessionDep` already carries `scope="function"`, so a dependency created any
    other way (parameter default, Annotated, route dependencies) is a direct use
    even when it reaches the same function.
    """
    issues: list[str] = []
    for route in iter_api_routes(routes):
        if route.path in SESSION_EXEMPT_PATHS:
            continue
        session_deps = [
            dependency
            for dependency in _dependants(route.dependant)
            if dependency.call is get_session
        ]
        allowed = _session_dep_params(route)
        if len(session_deps) != allowed or any(
            dependency.scope != "function" for dependency in session_deps
        ):
            issues.append(_route_label(route))
    return issues


def test_every_route_declares_exactly_one_access_kind():
    missing, conflicting = route_issues(app.routes)

    assert missing == [], f"routes without an access declaration: {missing}"
    assert conflicting == [], f"routes with an ambiguous access rule: {conflicting}"


def test_every_route_uses_session_dep_not_get_session_directly():
    assert direct_session_issues(app.routes) == []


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


def test_meta_self_test_flags_every_direct_get_session_form():
    def by_default(session: Session = Depends(get_session)):
        return {"ok": True}

    def by_annotation(session: Annotated[Session, Depends(get_session)]):
        return {"ok": True}

    def by_annotation_with_scope(
        session: Annotated[Session, Depends(get_session, scope="function")],
    ):
        return {"ok": True}

    def session_dep_route(session: SessionDep):
        return {"ok": True}

    declared = FastAPI()
    declared.get("/by-default", dependencies=[Depends(Public)])(by_default)
    declared.get("/by-annotation", dependencies=[Depends(Public)])(by_annotation)
    declared.get("/by-annotation-scope", dependencies=[Depends(Public)])(
        by_annotation_with_scope
    )

    route_dependency = FastAPI()
    route_dependency.get(
        "/route-dependency",
        dependencies=[Depends(Public), Depends(get_session)],
    )(lambda: {"ok": True})

    via_dep = FastAPI()
    via_dep.get("/via-dep", dependencies=[Depends(Public)])(session_dep_route)

    assert direct_session_issues(declared.routes) == [
        "GET /by-default",
        "GET /by-annotation",
        "GET /by-annotation-scope",
    ]
    assert direct_session_issues(route_dependency.routes) == ["GET /route-dependency"]
    assert direct_session_issues(via_dep.routes) == []
