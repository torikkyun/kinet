from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from src.core.time import start_of_week, today, week_start


def test_start_of_week_is_monday():
    # 2026-12-14 is a Monday.
    assert start_of_week(date(2026, 12, 14)) == date(2026, 12, 14)
    assert start_of_week(date(2026, 12, 16)) == date(2026, 12, 14)
    assert start_of_week(date(2026, 12, 20)) == date(2026, 12, 14)


def test_today_follows_the_requested_timezone():
    instant = datetime(2026, 12, 14, 0, 30, tzinfo=UTC)

    assert today("Pacific/Kiritimati", now=instant) == date(2026, 12, 14)
    assert today("Pacific/Pago_Pago", now=instant) == date(2026, 12, 13)
    assert today(ZoneInfo("Asia/Ho_Chi_Minh"), now=instant) == date(2026, 12, 14)


def test_week_start_follows_the_requested_timezone():
    instant = datetime(2026, 12, 14, 0, 30, tzinfo=UTC)

    # Pago Pago is still Sunday 2026-12-13 there, so its week started on the 7th.
    assert week_start("Pacific/Pago_Pago", now=instant) == date(2026, 12, 7)
    assert week_start("Asia/Ho_Chi_Minh", now=instant) == date(2026, 12, 14)
