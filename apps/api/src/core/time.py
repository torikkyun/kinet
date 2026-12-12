from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo


def utcnow() -> datetime:
    """Current instant in UTC, the storage timezone for every timestamp."""
    return datetime.now(UTC)


def parse_timezone(tz: str | ZoneInfo) -> ZoneInfo:
    return tz if isinstance(tz, ZoneInfo) else ZoneInfo(tz)


def today(tz: str | ZoneInfo, *, now: datetime | None = None) -> date:
    """The current date in the instance timezone."""
    moment = now if now is not None else datetime.now(UTC)
    return moment.astimezone(parse_timezone(tz)).date()


def start_of_week(day: date) -> date:
    """Monday of the week that contains `day` (weeks start on Monday)."""
    return day - timedelta(days=day.weekday())


def week_start(tz: str | ZoneInfo, *, now: datetime | None = None) -> date:
    """Monday of the current week in the instance timezone."""
    return start_of_week(today(tz, now=now))
