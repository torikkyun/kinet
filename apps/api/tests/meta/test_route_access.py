from fastapi import Depends, FastAPI
from fastapi.routing import APIRoute

from src.main import app
from src.modules.access.deps import ACCESS_MARKER, Can, Public

# FastAPI's own documentation endpoints do not declare application access.
IGNORED_PATHS = {"/docs", "/docs/oauth2-redirect", "/openapi.json", "/redoc"}


def _collect_rules(dependant) -> list:
    rules = []
    for dependency in dependant.dependencies:
        rule = getattr(dependency.call, ACCESS_MARKER, None)
        if rule is not None:
            rules.append(rule)
        rules.extend(_collect_rules(dependency))
    return rules


def _route_rules(route: APIRoute) -> list:
    rules = _collect_rules(route.dependant)
    for dependency in getattr(route, "dependencies", []):
        rule = getattr(dependency.dependency, ACCESS_MARKER, None)
        if rule is not None:
            rules.append(rule)
    return rules


def _route_label(route: APIRoute) -> str:
    methods = ",".join(sorted(route.methods or []))
    return f"{methods} {route.path}"


def route_issues(routes) -> tuple[list[str], list[str]]:
    missing: list[str] = []
    conflicting: list[str] = []
    for route in routes:
        if not isinstance(route, APIRoute) or route.path in IGNORED_PATHS:
            continue
        rules = _route_rules(route)
        if not rules:
            missing.append(_route_label(route))
            continue
        kinds = {rule.kind for rule in rules}
        if "public" in kinds and "can" in kinds:
            conflicting.append(_route_label(route))
    return missing, conflicting


def test_every_route_declares_exactly_one_access_kind():
    missing, conflicting = route_issues(app.routes)

    assert missing == [], f"routes without Can/Public: {missing}"
    assert conflicting == [], f"routes declaring both Public and Can: {conflicting}"


def test_meta_self_test_detects_an_unmarked_route():
    mini = FastAPI()

    @mini.get("/unmarked")
    def unmarked():
        return {"ok": True}

    missing, conflicting = route_issues(mini.routes)

    assert missing == ["GET /unmarked"]
    assert conflicting == []


def test_meta_self_test_detects_public_and_can_together():
    mini = FastAPI()

    @mini.get(
        "/both",
        dependencies=[Depends(Public), Depends(Can("work_item", "read"))],
    )
    def both():
        return {"ok": True}

    missing, conflicting = route_issues(mini.routes)

    assert missing == []
    assert conflicting == ["GET /both"]


def test_meta_self_test_accepts_a_marked_route():
    mini = FastAPI()

    @mini.get("/public", dependencies=[Depends(Public)])
    def public():
        return {"ok": True}

    assert route_issues(mini.routes) == ([], [])
