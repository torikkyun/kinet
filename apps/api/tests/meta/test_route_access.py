from fastapi.routing import APIRoute

from src.main import app
from src.modules.access.deps import ACCESS_MARKER

# FastAPI's own documentation endpoints do not declare application access.
IGNORED_PATHS = {"/docs", "/docs/oauth2-redirect", "/openapi.json", "/redoc"}


def _is_marked(callable_) -> bool:
    return getattr(callable_, ACCESS_MARKER, None) is not None


def _dependant_is_marked(dependant) -> bool:
    for dependency in dependant.dependencies:
        if _is_marked(dependency.call):
            return True
        if _dependant_is_marked(dependency):
            return True
    return False


def _route_is_marked(route: APIRoute) -> bool:
    if _dependant_is_marked(route.dependant):
        return True
    return any(
        _is_marked(dependency.dependency)
        for dependency in getattr(route, "dependencies", [])
    )


def test_every_route_declares_can_or_public():
    missing = []
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        if route.path in IGNORED_PATHS:
            continue
        if not _route_is_marked(route):
            methods = ",".join(sorted(route.methods or []))
            missing.append(f"{methods} {route.path}")

    assert missing == [], (
        "Every route must declare Depends(Can(resource, action)) or Depends(Public); "
        f"missing: {missing}"
    )
