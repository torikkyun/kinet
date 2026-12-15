from datetime import timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.security import generate_token, hash_token
from src.core.time import utcnow
from src.modules.identity.models import AppUser
from src.modules.instance.service import get_instance_settings, send_email
from src.modules.outbox.service import register_handler
from src.modules.workspaces.models import Invitation, Workspace


@register_handler("invite")
def handle_invite(session: Session, payload: dict[str, Any]) -> None:
    user_id = UUID(payload["user_id"])
    invitation_id = UUID(payload["invitation_id"])
    user = session.scalar(
        select(AppUser)
        .where(AppUser.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if user is None or user.status != "invited":
        return
    invitation = session.scalar(
        select(Invitation)
        .where(
            Invitation.id == invitation_id,
            Invitation.user_id == user_id,
            Invitation.used_at.is_(None),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if invitation is None:
        return
    workspace = session.get(Workspace, invitation.workspace_id)
    inviter = session.get(AppUser, invitation.invited_by_id)
    assert workspace is not None and inviter is not None
    token = generate_token()
    invitation.token_hash = hash_token(token)
    invitation.expires_at = utcnow() + timedelta(days=7)
    session.flush()
    timezone = ZoneInfo(get_instance_settings(session).timezone)
    try:
        send_email(
            session,
            "invite",
            invitation.locale,
            user.email,
            {
                "inviter_name": inviter.name,
                "workspace_name": workspace.name,
                "activation_url": f"{settings.public_url}/activate#token={token}",
                "expires_at": invitation.expires_at.astimezone(timezone).strftime(
                    "%Y-%m-%d %H:%M %Z"
                ),
            },
        )
    except RuntimeError as exc:
        raise RuntimeError(str(exc).replace(token, "[redacted]")) from None
