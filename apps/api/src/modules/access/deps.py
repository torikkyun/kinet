from dataclasses import dataclass

from src.core.errors import AppError, ErrorCode

ACCESS_MARKER = "__kinet_access_rule__"


@dataclass(frozen=True, slots=True)
class AccessRule:
    kind: str
    resource: str | None = None
    action: str | None = None


def _mark(function, rule: AccessRule):
    setattr(function, ACCESS_MARKER, rule)
    return function


def access_rule_of(function) -> AccessRule | None:
    return getattr(function, ACCESS_MARKER, None)


def Public() -> None:
    """Route dependency: the endpoint is reachable without a session."""
    return None


_mark(Public, AccessRule("public"))


def Authenticated() -> None:
    """Route dependency: a valid session of an active user is required.

    TODO(M1 slice 2): load the session cookie and set the actor. Until then
    there is no valid session, so deny exactly like a missing session.
    """
    raise AppError(ErrorCode.UNAUTHENTICATED)


_mark(Authenticated, AccessRule("authenticated"))


def WorkspaceMember() -> None:
    """Route dependency: membership (or godmode) in the workspace on the URL.

    TODO(M1 slice 2): resolve the workspace from the path and return 404 when
    the caller has no membership.
    """
    raise AppError(ErrorCode.UNAUTHENTICATED)


_mark(WorkspaceMember, AccessRule("workspace_member"))


def Godmode() -> None:
    """Route dependency: the caller must be godmode.

    TODO(M1 slice 2): check the session user's godmode flag.
    """
    raise AppError(ErrorCode.UNAUTHENTICATED)


_mark(Godmode, AccessRule("godmode"))


def Can(resource: str, action: str):
    """Route dependency factory: `dependencies=[Depends(Can("work_item", "read"))]`.

    TODO(M1): replace the body with modules/access/policy.py. Until the real
    policy exists every guarded route denies, as the plan requires.
    """

    def dependency() -> None:
        raise AppError(ErrorCode.FORBIDDEN)

    dependency.__name__ = f"can_{resource}_{action}"
    return _mark(dependency, AccessRule("can", resource, action))
