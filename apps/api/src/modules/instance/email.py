"""Default email templates. Seed inserts these once; godmode edits win.

Variables (escaped as HTML at render time):
  invite: inviter_name, workspace_name, activation_url, expires_at
  password_reset: user_name, reset_url, expires_at
"""

import base64
import html
import re
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr
from typing import Mapping

from src.core.errors import AppError, ErrorCode
from src.core.security import decrypt_secret
from src.modules.instance.models import SmtpSettings

SMTP_TIMEOUT_SECONDS = 10
_PLACEHOLDER = re.compile(r"{{\s*(.*?)\s*}}", re.DOTALL)
_VARIABLES = {
    "invite": frozenset(
        {"inviter_name", "workspace_name", "activation_url", "expires_at"}
    ),
    "password_reset": frozenset({"user_name", "reset_url", "expires_at"}),
}


@dataclass(frozen=True, slots=True)
class DefaultTemplate:
    key: str
    locale: str
    subject: str
    body: str


DEFAULT_EMAIL_TEMPLATES: tuple[DefaultTemplate, ...] = (
    DefaultTemplate(
        key="invite",
        locale="vi",
        subject="Mời bạn tham gia {{workspace_name}}",
        body=(
            "<p>Xin chào,</p>"
            "<p>{{inviter_name}} mời bạn tham gia workspace "
            "<strong>{{workspace_name}}</strong>.</p>"
            '<p><a href="{{activation_url}}">Kích hoạt tài khoản</a></p>'
            "<p>Liên kết hết hạn lúc {{expires_at}}.</p>"
        ),
    ),
    DefaultTemplate(
        key="invite",
        locale="en",
        subject="You are invited to {{workspace_name}}",
        body=(
            "<p>Hi,</p>"
            "<p>{{inviter_name}} invited you to the "
            "<strong>{{workspace_name}}</strong> workspace.</p>"
            '<p><a href="{{activation_url}}">Activate your account</a></p>'
            "<p>The link expires at {{expires_at}}.</p>"
        ),
    ),
    DefaultTemplate(
        key="password_reset",
        locale="vi",
        subject="Đặt lại mật khẩu Kinet",
        body=(
            "<p>Xin chào {{user_name}},</p>"
            "<p>Chúng tôi nhận được yêu cầu đặt lại mật khẩu của bạn.</p>"
            '<p><a href="{{reset_url}}">Đặt lại mật khẩu</a></p>'
            "<p>Liên kết hết hạn lúc {{expires_at}}.</p>"
        ),
    ),
    DefaultTemplate(
        key="password_reset",
        locale="en",
        subject="Reset your Kinet password",
        body=(
            "<p>Hi {{user_name}},</p>"
            "<p>We received a request to reset your password.</p>"
            '<p><a href="{{reset_url}}">Reset password</a></p>'
            "<p>The link expires at {{expires_at}}.</p>"
        ),
    ),
)


def validate_template_variables(key: str, subject: str, body: str) -> None:
    allowed = _VARIABLES[key]
    source = subject + body
    placeholders = {placeholder.strip() for placeholder in _PLACEHOLDER.findall(source)}
    malformed = _PLACEHOLDER.sub("", source)
    if "{{" in malformed or "}}" in malformed:
        placeholders.add("malformed")
    unknown = sorted(placeholders - allowed)
    if unknown:
        raise AppError(
            ErrorCode.TEMPLATE_VARIABLE_UNKNOWN, params={"variables": unknown}
        )


def render_template(
    key: str,
    subject: str,
    body: str,
    variables: Mapping[str, object],
) -> tuple[str, str]:
    validate_template_variables(key, subject, body)
    allowed = _VARIABLES[key]
    unknown = sorted(set(variables) - allowed)
    if unknown:
        raise AppError(
            ErrorCode.TEMPLATE_VARIABLE_UNKNOWN, params={"variables": unknown}
        )
    names = {
        placeholder.strip() for placeholder in _PLACEHOLDER.findall(subject + body)
    }
    missing = sorted(names - variables.keys())
    if missing:
        raise AppError(
            ErrorCode.TEMPLATE_VARIABLE_UNKNOWN, params={"variables": missing}
        )

    def substitute(value: str, *, escape_html: bool) -> str:
        def replacement(match: re.Match[str]) -> str:
            rendered = str(variables[match.group(1).strip()])
            return html.escape(rendered, quote=True) if escape_html else rendered

        return _PLACEHOLDER.sub(replacement, value)

    rendered_subject = substitute(subject, escape_html=False)
    if "\r" in rendered_subject or "\n" in rendered_subject:
        raise AppError(ErrorCode.BAD_REQUEST, params={"field": "subject"})
    return rendered_subject, substitute(body, escape_html=True)


def _smtp_error_message(
    error: Exception, username: str | None, password: str | None
) -> str:
    message = str(error) or "SMTP delivery failed"
    if password:
        credentials = {
            password,
            base64.b64encode(password.encode()).decode(),
        }
        if username:
            credentials.add(
                base64.b64encode(f"\0{username}\0{password}".encode()).decode()
            )
        for credential in credentials:
            message = message.replace(credential, "[redacted]")
    return message


def send_smtp(
    smtp: SmtpSettings,
    recipient: str,
    subject: str,
    body: str,
) -> None:
    password = decrypt_secret(smtp.password_enc) if smtp.password_enc else None
    message = EmailMessage()
    message["From"] = formataddr((smtp.from_name, smtp.from_address), charset="utf-8")
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body, subtype="html")

    try:
        if smtp.port == 465:
            connection = smtplib.SMTP_SSL(
                smtp.host,
                smtp.port,
                timeout=SMTP_TIMEOUT_SECONDS,
                context=ssl.create_default_context(),
            )
        else:
            connection = smtplib.SMTP(
                smtp.host, smtp.port, timeout=SMTP_TIMEOUT_SECONDS
            )
        with connection:
            if smtp.port != 465 and smtp.use_tls:
                connection.starttls(context=ssl.create_default_context())
                connection.ehlo()
            if smtp.username and password is not None:
                connection.login(smtp.username, password)
            refused = connection.send_message(message)
            if refused:
                raise smtplib.SMTPRecipientsRefused(refused)
    except (OSError, smtplib.SMTPException, UnicodeError) as exc:
        raise RuntimeError(_smtp_error_message(exc, smtp.username, password)) from None
