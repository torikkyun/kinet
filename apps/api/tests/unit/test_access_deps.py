from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from src.core.errors import register_exception_handlers
from src.modules.access.deps import Can, Public, access_rule_of


def test_public_and_can_carry_access_markers():
    public_rule = access_rule_of(Public)
    can_rule = access_rule_of(Can("work_item", "read"))

    assert public_rule is not None and public_rule.kind == "public"
    assert can_rule is not None
    assert (can_rule.kind, can_rule.resource, can_rule.action) == (
        "can",
        "work_item",
        "read",
    )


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
