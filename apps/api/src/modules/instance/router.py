from uuid import UUID

from fastapi import APIRouter, Depends

from src.core.db import SessionDep
from src.core.pagination import CursorDep
from src.core.schemas import Locale
from src.modules.access.deps import Godmode
from src.modules.instance import service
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
def get_instance_settings(session: SessionDep) -> InstanceSettingsRead:
    return service.get_instance_settings(session)


@router.patch(
    "/instance/settings",
    response_model=InstanceSettingsRead,
    dependencies=[Depends(Godmode)],
)
def update_instance_settings(
    payload: InstanceSettingsUpdate, session: SessionDep
) -> InstanceSettingsRead:
    return service.update_instance_settings(session, payload)


@router.get(
    "/instance/smtp",
    response_model=SmtpSettingsRead | None,
    dependencies=[Depends(Godmode)],
)
def get_smtp_settings(session: SessionDep) -> SmtpSettingsRead | None:
    return service.get_smtp_settings(session)


@router.put(
    "/instance/smtp", response_model=SmtpSettingsRead, dependencies=[Depends(Godmode)]
)
def update_smtp_settings(
    payload: SmtpSettingsUpdate, session: SessionDep
) -> SmtpSettingsRead:
    return service.update_smtp_settings(session, payload)


@router.post("/instance/smtp/test", status_code=204, dependencies=[Depends(Godmode)])
def test_smtp(payload: SmtpTestRequest, session: SessionDep) -> None:
    service.test_smtp(session, payload)


@router.get(
    "/instance/failed-emails",
    response_model=FailedEmailList,
    dependencies=[Depends(Godmode)],
)
def list_failed_emails(pagination: CursorDep, session: SessionDep) -> FailedEmailList:
    return service.list_failed_emails(session, pagination)


@router.post(
    "/instance/failed-emails/{failed_email_id}/retry",
    response_model=FailedEmailRead,
    status_code=202,
    dependencies=[Depends(Godmode)],
)
def retry_failed_email(failed_email_id: UUID, session: SessionDep) -> FailedEmailRead:
    return service.retry_failed_email(session, failed_email_id)


@router.get(
    "/instance/email-templates",
    response_model=EmailTemplateList,
    dependencies=[Depends(Godmode)],
)
def list_email_templates(
    pagination: CursorDep, session: SessionDep
) -> EmailTemplateList:
    return service.list_email_templates(session, pagination)


@router.put(
    _TEMPLATE,
    response_model=EmailTemplateRead,
    dependencies=[Depends(Godmode)],
)
def update_email_template(
    key: TemplateKey,
    locale: Locale,
    payload: EmailTemplateUpdate,
    session: SessionDep,
) -> EmailTemplateRead:
    return service.update_email_template(session, key, locale, payload)


@router.post(
    _TEMPLATE + "/preview",
    response_model=EmailTemplatePreview,
    dependencies=[Depends(Godmode)],
)
def preview_email_template(
    key: TemplateKey,
    locale: Locale,
    payload: EmailTemplatePreviewRequest,
    session: SessionDep,
) -> EmailTemplatePreview:
    return service.preview_email_template(session, key, locale, payload)
