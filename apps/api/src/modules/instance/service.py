"""Instance configuration and email delivery service."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import and_, or_, select, text
from sqlalchemy.orm import Session

from src.core.config import settings as core_settings
from src.core.errors import AppError, ErrorCode
from src.core.pagination import CursorParams
from src.core.schemas import Locale
from src.core.security import decrypt_secret, encrypt_secret
from src.core.time import utcnow
from src.modules.audit import service as audit
from src.modules.identity.models import AppUser
from src.modules.instance import email
from src.modules.instance.models import EmailTemplate, InstanceSettings, SmtpSettings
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
from src.modules.outbox.models import Outbox

_SMTP_LOCK_KEY = 202_612_150_012


def _settings_view(row: InstanceSettings) -> InstanceSettingsRead:
    return InstanceSettingsRead(timezone=row.timezone)


def get_instance_settings(session: Session) -> InstanceSettingsRead:
    row = session.get(InstanceSettings, 1)
    if row is None:
        raise RuntimeError("Instance settings have not been seeded")
    return _settings_view(row)


def update_instance_settings(
    session: Session, payload: InstanceSettingsUpdate
) -> InstanceSettingsRead:
    row = session.scalar(
        select(InstanceSettings).where(InstanceSettings.id == 1).with_for_update()
    )
    if row is None:
        raise RuntimeError("Instance settings have not been seeded")
    before = {"timezone": row.timezone}
    row.timezone = payload.timezone
    row.updated_at = utcnow()
    after = {"timezone": row.timezone}
    if before != after:
        audit.record(session, "instance_settings", "1", "update", before, after)
    return _settings_view(row)


def _smtp_audit_view(row: SmtpSettings) -> dict[str, object]:
    return {
        "host": row.host,
        "port": row.port,
        "username": row.username,
        "from_address": row.from_address,
        "from_name": row.from_name,
        "use_tls": row.use_tls,
        "has_password": row.password_enc is not None,
    }


def _smtp_view(row: SmtpSettings) -> SmtpSettingsRead:
    return SmtpSettingsRead(**_smtp_audit_view(row))


def get_smtp_settings(session: Session) -> SmtpSettingsRead | None:
    row = session.get(SmtpSettings, 1)
    return _smtp_view(row) if row is not None else None


def smtp_is_configured(session: Session) -> bool:
    return session.get(SmtpSettings, 1) is not None


def update_smtp_settings(
    session: Session, payload: SmtpSettingsUpdate
) -> SmtpSettingsRead:
    # Serialize the first insert as well as updates to the singleton row.
    session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _SMTP_LOCK_KEY})
    row = session.scalar(
        select(SmtpSettings).where(SmtpSettings.id == 1).with_for_update()
    )
    created = row is None
    if not created and row.password_enc is not None:
        moves = (
            payload.host != row.host
            or payload.port != row.port
            or (row.use_tls and not payload.use_tls)
        )
        clears = "password" in payload.model_fields_set and payload.password is None
        # Do not send the stored password to a new server or a plain connection.
        if moves and not payload.password and not clears:
            raise AppError(
                ErrorCode.VALIDATION_FAILED,
                params={
                    "errors": [
                        {"loc": ["body", "password"], "type": "password_required"}
                    ]
                },
            )
    if row is None:
        row = SmtpSettings(
            id=1,
            host=payload.host,
            port=payload.port,
            username=payload.username,
            from_address=payload.from_address,
            from_name=payload.from_name,
            use_tls=payload.use_tls,
        )
        session.add(row)
    before = _smtp_audit_view(row) if not created else None
    previous_password = row.password_enc

    if "password" in payload.model_fields_set and payload.password is None:
        row.password_enc = None
    elif payload.password:
        row.password_enc = encrypt_secret(payload.password)
    row.host = payload.host
    row.port = payload.port
    row.username = payload.username
    row.from_address = payload.from_address
    row.from_name = payload.from_name
    row.use_tls = payload.use_tls
    row.updated_at = utcnow()
    session.flush()

    after = _smtp_audit_view(row)
    if created or before != after or previous_password != row.password_enc:
        audit.record(
            session,
            "smtp_settings",
            "1",
            "create" if created else "update",
            before,
            after,
        )
    return _smtp_view(row)


def test_smtp(session: Session, payload: SmtpTestRequest) -> None:
    row = session.get(SmtpSettings, 1)
    if row is None:
        raise AppError(ErrorCode.SMTP_NOT_CONFIGURED)
    try:
        email.send_smtp(
            row,
            payload.to or row.from_address,
            "Kinet SMTP test",
            "This is a test email from Kinet.",
        )
    except RuntimeError as exc:
        raise AppError(
            ErrorCode.SMTP_SEND_FAILED, params={"message": str(exc)}
        ) from exc


def send_email(
    session: Session,
    template_key: TemplateKey,
    locale: Locale,
    recipient: str,
    variables: dict[str, object],
    secrets: Sequence[str] = (),
) -> None:
    """Render and send a configured template without knowing its business event."""
    smtp = session.get(SmtpSettings, 1)
    if smtp is None:
        raise AppError(ErrorCode.SMTP_NOT_CONFIGURED)
    template = session.get(EmailTemplate, (template_key, locale))
    if template is None:
        raise AppError(ErrorCode.NOT_FOUND)
    subject, body = email.render_template(
        template_key, template.subject, template.body, variables
    )
    try:
        email.send_smtp(smtp, recipient, subject, body)
    except RuntimeError as exc:
        message = str(exc)
        for secret in secrets:
            if secret:
                message = message.replace(secret, "[redacted]")
        raise RuntimeError(message) from None


def _cursor_id(cursor: str) -> UUID:
    try:
        return UUID(cursor)
    except ValueError as exc:
        raise AppError(ErrorCode.BAD_REQUEST) from exc


def _failed_email_read(
    job: Outbox, users: dict[UUID, AppUser], smtp_password: str | None = None
) -> FailedEmailRead:
    payload = job.payload or {}
    raw_user_id = payload.get("user_id")
    if raw_user_id is not None:
        try:
            user = users.get(UUID(str(raw_user_id)))
        except ValueError:
            user = None
        to_email = user.email if user is not None else None
    else:
        raw_email = payload.get("email")
        to_email = raw_email if isinstance(raw_email, str) and raw_email else None
    last_error = job.last_error
    if last_error and smtp_password:
        last_error = last_error.replace(smtp_password, "[redacted]")
    return FailedEmailRead(
        id=job.id,
        kind=job.kind,
        to_email=to_email,
        attempts=job.attempts,
        status=job.status,
        last_error=last_error,
        next_attempt_at=job.next_attempt_at,
        created_at=job.created_at,
    )


def list_failed_emails(session: Session, pagination: CursorParams) -> FailedEmailList:
    statement = select(Outbox).where(
        or_(
            Outbox.status == "failed",
            and_(Outbox.status == "pending", Outbox.attempts > 0),
        )
    )
    if pagination.cursor:
        statement = statement.where(Outbox.id < _cursor_id(pagination.cursor))
    rows = list(
        session.scalars(
            statement.order_by(Outbox.id.desc()).limit(pagination.limit + 1)
        ).all()
    )
    has_more = len(rows) > pagination.limit
    items = rows[: pagination.limit]
    user_ids: set[UUID] = set()
    for row in items:
        raw_user_id = (row.payload or {}).get("user_id")
        if raw_user_id is not None:
            try:
                user_ids.add(UUID(str(raw_user_id)))
            except ValueError:
                continue
    users = (
        {
            user.id: user
            for user in session.scalars(select(AppUser).where(AppUser.id.in_(user_ids)))
        }
        if user_ids
        else {}
    )
    smtp = session.get(SmtpSettings, 1)
    smtp_password = (
        decrypt_secret(smtp.password_enc)
        if smtp is not None and smtp.password_enc
        else None
    )
    return FailedEmailList(
        items=[_failed_email_read(row, users, smtp_password) for row in items],
        next_cursor=str(items[-1].id) if has_more else None,
    )


def retry_failed_email(session: Session, failed_email_id: UUID) -> FailedEmailRead:
    job = session.scalar(
        select(Outbox).where(Outbox.id == failed_email_id).with_for_update()
    )
    if job is None:
        raise AppError(ErrorCode.NOT_FOUND)
    if job.status == "done" or (job.status == "pending" and job.attempts == 0):
        raise AppError(ErrorCode.CONFLICT)
    job.status = "pending"
    job.attempts = 0
    job.next_attempt_at = utcnow()
    job.last_error = None
    payload_user_id = (job.payload or {}).get("user_id")
    users = {}
    if payload_user_id is not None:
        try:
            user_id = UUID(str(payload_user_id))
        except ValueError:
            pass
        else:
            user = session.get(AppUser, user_id)
            if user is not None:
                users[user_id] = user
    smtp = session.get(SmtpSettings, 1)
    smtp_password = (
        decrypt_secret(smtp.password_enc)
        if smtp is not None and smtp.password_enc
        else None
    )
    return _failed_email_read(job, users, smtp_password)


def _template_read(row: EmailTemplate) -> EmailTemplateRead:
    return EmailTemplateRead(
        key=row.key,  # type: ignore[arg-type]
        locale=row.locale,  # type: ignore[arg-type]
        subject=row.subject,
        body=row.body,
        updated_at=row.updated_at,
    )


def list_email_templates(
    session: Session, pagination: CursorParams
) -> EmailTemplateList:
    statement = select(EmailTemplate)
    if pagination.cursor:
        try:
            key, locale = pagination.cursor.split(":", 1)
            if key not in ("invite", "password_reset") or locale not in ("vi", "en"):
                raise ValueError
        except ValueError as exc:
            raise AppError(ErrorCode.BAD_REQUEST) from exc
        statement = statement.where(
            or_(
                EmailTemplate.key > key,
                and_(EmailTemplate.key == key, EmailTemplate.locale > locale),
            )
        )
    rows = list(
        session.scalars(
            statement.order_by(EmailTemplate.key, EmailTemplate.locale).limit(
                pagination.limit + 1
            )
        ).all()
    )
    has_more = len(rows) > pagination.limit
    items = rows[: pagination.limit]
    return EmailTemplateList(
        items=[_template_read(row) for row in items],
        next_cursor=(f"{items[-1].key}:{items[-1].locale}" if has_more else None),
    )


def update_email_template(
    session: Session,
    key: TemplateKey,
    locale: Locale,
    payload: EmailTemplateUpdate,
) -> EmailTemplateRead:
    email.validate_template_variables(key, payload.subject, payload.body)
    row = session.get(EmailTemplate, (key, locale))
    created = row is None
    if row is None:
        row = EmailTemplate(key=key, locale=locale, subject="", body="")
        session.add(row)
    before = {"subject": row.subject, "body": row.body} if not created else None
    row.subject = payload.subject
    row.body = payload.body
    row.updated_at = utcnow()
    session.flush()
    after = {"subject": row.subject, "body": row.body}
    if created or before != after:
        audit.record(
            session,
            "email_template",
            f"{key}:{locale}",
            "create" if created else "update",
            before,
            after,
        )
    return _template_read(row)


def _sample_variables(key: TemplateKey) -> dict[str, object]:
    expires_at = "2026-12-22 12:00 UTC"
    if key == "invite":
        return {
            "inviter_name": "A & B",
            "workspace_name": "Example workspace",
            "activation_url": f"{core_settings.public_url}/activate#token=sample",
            "expires_at": expires_at,
        }
    return {
        "user_name": "A & B",
        "reset_url": f"{core_settings.public_url}/reset#token=sample",
        "expires_at": expires_at,
    }


def preview_email_template(
    session: Session,
    key: TemplateKey,
    locale: Locale,
    payload: EmailTemplatePreviewRequest,
) -> EmailTemplatePreview:
    row = session.get(EmailTemplate, (key, locale))
    if row is None:
        raise AppError(ErrorCode.NOT_FOUND)
    subject = payload.subject if payload.subject is not None else row.subject
    body = payload.body if payload.body is not None else row.body
    rendered_subject, rendered_body = email.render_template(
        key, subject, body, _sample_variables(key)
    )
    return EmailTemplatePreview(subject=rendered_subject, body=rendered_body)
