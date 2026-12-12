from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from src.core.errors import register_exception_handlers
from src.modules.access.deps import (
    Authenticated,
    Can,
    Godmode,
    GodmodeRoleAdmin,
    Public,
    WorkspaceMember,
    access_rule_of,
)


def test_access_markers_carry_the_rule_kind():
    assert access_rule_of(Public).kind == "public"
    assert access_rule_of(Authenticated).kind == "authenticated"
    assert access_rule_of(WorkspaceMember).kind == "workspace_member"
    assert access_rule_of(Godmode).kind == "godmode"
    # The role-edit variant is still a godmode declaration to the meta test.
    assert access_rule_of(GodmodeRoleAdmin).kind == "godmode"

    can_rule = access_rule_of(Can("work_item", "read"))
    assert can_rule is not None
    assert (can_rule.kind, can_rule.resource, can_rule.action) == (
        "can",
        "work_item",
        "read",
    )


def test_every_dependency_denies_without_a_session_before_any_db_lookup():
    app = FastAPI()
    register_exception_handlers(app)

    for path, dependency in (
        ("/authenticated", Authenticated),
        ("/workspace-member", WorkspaceMember),
        ("/godmode", Godmode),
        ("/role-admin", GodmodeRoleAdmin),
        ("/can", Can("workspace", "read")),
    ):

        def handler():
            return {"ok": True}

        app.add_api_route(
            path, handler, methods=["GET"], dependencies=[Depends(dependency)]
        )

    with TestClient(app) as client:
        for path in (
            "/authenticated",
            "/workspace-member",
            "/godmode",
            "/role-admin",
            "/can",
        ):
            response = client.get(path)
            assert response.status_code == 401
            assert response.json()["error"]["code"] == "UNAUTHENTICATED"
