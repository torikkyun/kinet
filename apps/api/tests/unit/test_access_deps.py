from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from src.core.errors import register_exception_handlers
from src.modules.access.deps import (
    Authenticated,
    Can,
    Godmode,
    Public,
    WorkspaceMember,
    access_rule_of,
)


def test_access_markers_carry_the_rule_kind():
    assert access_rule_of(Public).kind == "public"
    assert access_rule_of(Authenticated).kind == "authenticated"
    assert access_rule_of(WorkspaceMember).kind == "workspace_member"
    assert access_rule_of(Godmode).kind == "godmode"

    can_rule = access_rule_of(Can("work_item", "read"))
    assert can_rule is not None
    assert (can_rule.kind, can_rule.resource, can_rule.action) == (
        "can",
        "work_item",
        "read",
    )


def test_new_dependencies_deny_with_unauthenticated_until_slice_two():
    app = FastAPI()
    register_exception_handlers(app)

    for path, dependency in (
        ("/authenticated", Authenticated),
        ("/workspace-member", WorkspaceMember),
        ("/godmode", Godmode),
    ):

        def handler():
            return {"ok": True}

        app.add_api_route(
            path, handler, methods=["GET"], dependencies=[Depends(dependency)]
        )

    with TestClient(app) as client:
        for path in ("/authenticated", "/workspace-member", "/godmode"):
            response = client.get(path)
            assert response.status_code == 401
            assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_can_denies_until_the_real_policy_lands():
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/guarded", dependencies=[Depends(Can("work_item", "read"))])
    def guarded():
        return {"ok": True}

    with TestClient(app) as client:
        response = client.get("/guarded")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
