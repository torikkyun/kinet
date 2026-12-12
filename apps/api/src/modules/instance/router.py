from uuid import UUID

from fastapi import APIRouter, Depends

from src.core.errors import AppError, ErrorCode
from src.core.pagination import CursorDep
from src.core.schemas import Locale
from src.modules.access.deps import Godmode
from src.modules.instance.schemas import (
    EmailTemplateList,
    EmailTemplatePreview,
    EmailTemplatePreviewRequest,
    EmailTemplateRead,
    EmailTemplateUpdate,
    FailedEmailList,
    FailedEmailRead,
    InstanceSettingsRead,
    InstanceSettingsUpdate,
    SmtpSettingsRead,
    SmtpSettingsUpdate,
    SmtpTestRequest,
    TemplateKey,
)

router = APIRouter(prefix="/api/v1", tags=["instance"])

_TEMPLATE = "/instance/email-templates/{key}/{locale}"


@router.get(
    "/instance/settings",
    response_model=InstanceSettingsRead,
    dependencies=[Depends(Godmode)],
)
def get_instance_settings() -> InstanceSettingsRead:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.patch(
    "/instance/settings",
    response_model=InstanceSettingsRead,
    dependencies=[Depends(Godmode)],
)
def update_instance_settings(
    payload: InstanceSettingsUpdate,
) -> InstanceSettingsRead:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.get(
    "/instance/smtp",
    response_model=SmtpSettingsRead | None,
    dependencies=[Depends(Godmode)],
)
def get_smtp_settings() -> SmtpSettingsRead | None:
    # Null means the instance has not configured SMTP yet.
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.put(
    "/instance/smtp", response_model=SmtpSettingsRead, dependencies=[Depends(Godmode)]
)
def update_smtp_settings(payload: SmtpSettingsUpdate) -> SmtpSettingsRead:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.post("/instance/smtp/test", status_code=204, dependencies=[Depends(Godmode)])
def test_smtp(payload: SmtpTestRequest) -> None:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.get(
    "/instance/failed-emails",
    response_model=FailedEmailList,
    dependencies=[Depends(Godmode)],
)
def list_failed_emails(pagination: CursorDep) -> FailedEmailList:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.post(
    "/instance/failed-emails/{failed_email_id}/retry",
    response_model=FailedEmailRead,
    status_code=202,
    dependencies=[Depends(Godmode)],
)
def retry_failed_email(failed_email_id: UUID) -> FailedEmailRead:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.get(
    "/instance/email-templates",
    response_model=EmailTemplateList,
    dependencies=[Depends(Godmode)],
)
def list_email_templates(pagination: CursorDep) -> EmailTemplateList:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.put(
    _TEMPLATE,
    response_model=EmailTemplateRead,
    dependencies=[Depends(Godmode)],
)
def update_email_template(
    key: TemplateKey, locale: Locale, payload: EmailTemplateUpdate
) -> EmailTemplateRead:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)


@router.post(
    _TEMPLATE + "/preview",
    response_model=EmailTemplatePreview,
    dependencies=[Depends(Godmode)],
)
def preview_email_template(
    key: TemplateKey,
    locale: Locale,
    payload: EmailTemplatePreviewRequest,
) -> EmailTemplatePreview:
    raise AppError(ErrorCode.NOT_IMPLEMENTED)
