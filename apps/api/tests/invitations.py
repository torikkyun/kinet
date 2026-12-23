from datetime import timedelta
from uuid import UUID

from src.core.db import SessionLocal
from src.core.time import utcnow
from src.modules.workspaces.models import Invitation


def backdate_invitation(user_id, workspace_id, *, seconds):
    """Move the last send time (the uuid7 time of invitation.id) into the past."""
    past_ms = int((utcnow() - timedelta(seconds=seconds)).timestamp() * 1000)
    with SessionLocal() as session:
        invitation = session.get(Invitation, (user_id, workspace_id))
        low_bits = invitation.id.int & ((1 << 80) - 1)
        invitation.id = UUID(int=(past_ms << 80) | low_bits)
        session.commit()
