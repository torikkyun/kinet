from uuid import UUID

from fastapi import APIRouter, Depends

from src.core.errors import AppError, ErrorCode
from src.core.pagination import CursorDep
from src.modules.access.deps import Authenticated, Godmode, Public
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


@router.get("/setup", response_model=SetupStatus, dependencies=[Depends(Public)])
def get_setup() -> SetupStatus:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.post(
    "/setup",
    response_model=MeRead,
    status_code=201,
    dependencies=[Depends(Public)],
)
def create_setup(payload: SetupCreate) -> MeRead:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.post("/auth/login", response_model=MeRead, dependencies=[Depends(Public)])
def login(payload: LoginRequest) -> MeRead:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.post("/auth/forgot-password", status_code=204, dependencies=[Depends(Public)])
def forgot_password(payload: ForgotPasswordRequest) -> None:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.post("/auth/reset-password", status_code=204, dependencies=[Depends(Public)])
def reset_password(payload: ResetPasswordRequest) -> None:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.post("/auth/activate", response_model=MeRead, dependencies=[Depends(Public)])
def activate(payload: ActivateRequest) -> MeRead:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.post("/auth/logout", status_code=204, dependencies=[Depends(Authenticated)])
def logout() -> None:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.get("/me", response_model=MeRead, dependencies=[Depends(Authenticated)])
def get_me() -> MeRead:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.patch("/me", response_model=MeRead, dependencies=[Depends(Authenticated)])
def update_me(payload: ProfileUpdate) -> MeRead:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.post("/me/password", status_code=204, dependencies=[Depends(Authenticated)])
def change_password(payload: PasswordChange) -> None:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.get("/users", response_model=UserList, dependencies=[Depends(Godmode)])
def list_users(pagination: CursorDep) -> UserList:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.patch(
    "/users/{user_id}", response_model=UserRead, dependencies=[Depends(Godmode)]
)
def update_user(user_id: UUID, payload: UserPatch) -> UserRead:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)
