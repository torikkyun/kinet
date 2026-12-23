from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response

from src.core.config import settings
from src.core.db import SessionDep
from src.core.errors import error_response, status_for
from src.core.pagination import CursorDep
from src.modules.access.deps import (
    SESSION_COOKIE,
    Authenticated,
    CurrentUserDep,
    Godmode,
    Public,
)
from src.modules.identity import service
from src.modules.identity.rules import COOKIE_PATH
from src.modules.identity.schemas import (
    ActivateRequest,
    ForgotPasswordRequest,
    LoginRequest,
    MeRead,
    PasswordChange,
    ProfileUpdate,
    ResetPasswordRequest,
    SetupCreate,
    SetupStatus,
    UserList,
    UserPatch,
    UserRead,
)

router = APIRouter(prefix="/api/v1", tags=["identity"])


def _set_session_cookie(response: Response, token: str, expires_at: datetime) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        expires=expires_at,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path=COOKIE_PATH,
    )


def _session_token(request: Request) -> str | None:
    return request.cookies.get(SESSION_COOKIE)


@router.get("/setup", response_model=SetupStatus, dependencies=[Depends(Public)])
def get_setup(session: SessionDep) -> SetupStatus:
    return service.setup_status(session)


@router.post(
    "/setup",
    response_model=MeRead,
    status_code=201,
    dependencies=[Depends(Public)],
)
def create_setup(
    payload: SetupCreate, response: Response, session: SessionDep
) -> MeRead:
    user, token, expires_at = service.register_first_godmode(session, payload)
    _set_session_cookie(response, token, expires_at)
    return service.me_read(user)


@router.post("/auth/login", response_model=MeRead, dependencies=[Depends(Public)])
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: SessionDep,
) -> MeRead:
    outcome = service.login(session, payload)
    if isinstance(outcome, service.LoginFailure):
        return error_response(
            request, status=status_for(outcome.code), code=outcome.code
        )
    _set_session_cookie(response, outcome.token, outcome.expires_at)
    return service.me_read(outcome.user)


@router.post("/auth/forgot-password", status_code=204, dependencies=[Depends(Public)])
def forgot_password(payload: ForgotPasswordRequest, session: SessionDep) -> None:
    service.request_password_reset(session, payload)


@router.post("/auth/reset-password", status_code=204, dependencies=[Depends(Public)])
def reset_password(payload: ResetPasswordRequest, session: SessionDep) -> None:
    service.reset_password(session, payload)


@router.post("/auth/activate", response_model=MeRead, dependencies=[Depends(Public)])
def activate(
    payload: ActivateRequest, response: Response, session: SessionDep
) -> MeRead:
    outcome = service.activate(session, payload)
    _set_session_cookie(response, outcome.token, outcome.expires_at)
    return service.me_read(outcome.user)


@router.post("/auth/logout", status_code=204, dependencies=[Depends(Authenticated)])
def logout(
    request: Request,
    response: Response,
    user: CurrentUserDep,
    session: SessionDep,
) -> None:
    service.logout(session, user.id, _session_token(request))
    response.delete_cookie(SESSION_COOKIE, path=COOKIE_PATH)


@router.get("/me", response_model=MeRead, dependencies=[Depends(Authenticated)])
def get_me(user: CurrentUserDep, session: SessionDep) -> MeRead:
    return service.me(session, user.id)


@router.patch("/me", response_model=MeRead, dependencies=[Depends(Authenticated)])
def update_me(
    payload: ProfileUpdate, user: CurrentUserDep, session: SessionDep
) -> MeRead:
    return service.update_profile(session, user.id, payload)


@router.post("/me/password", status_code=204, dependencies=[Depends(Authenticated)])
def change_password(
    payload: PasswordChange,
    request: Request,
    user: CurrentUserDep,
    session: SessionDep,
):
    outcome = service.change_password(
        session, user.id, _session_token(request), payload
    )
    if outcome is not None:
        return error_response(
            request, status=status_for(outcome.code), code=outcome.code
        )


@router.get("/users", response_model=UserList, dependencies=[Depends(Godmode)])
def list_users(pagination: CursorDep, session: SessionDep) -> UserList:
    return service.list_users(session, pagination.cursor, pagination.limit)


@router.patch(
    "/users/{user_id}", response_model=UserRead, dependencies=[Depends(Godmode)]
)
def update_user(
    user_id: UUID,
    payload: UserPatch,
    caller: CurrentUserDep,
    session: SessionDep,
) -> UserRead:
    return service.update_user(session, caller.id, user_id, payload)
