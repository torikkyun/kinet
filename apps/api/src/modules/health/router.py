from fastapi import APIRouter, Depends, Response

from src.modules.access.deps import Public
from src.modules.health.schemas import HealthStatus
from src.modules.health.service import database_is_up

router = APIRouter(prefix="/api/v1", tags=["system"])


@router.get(
    "/health",
    response_model=HealthStatus,
    dependencies=[Depends(Public)],
)
def health(response: Response) -> HealthStatus:
    if database_is_up():
        return HealthStatus(status="ok")
    response.status_code = 503
    return HealthStatus(status="unavailable")
