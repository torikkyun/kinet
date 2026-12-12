"""Default email templates. Seed inserts these once; godmode edits win.

Variables (escaped as HTML at render time):
  invite: inviter_name, workspace_name, activation_url, expires_at
  password_reset: user_name, reset_url, expires_at
"""

from dataclasses import dataclass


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
