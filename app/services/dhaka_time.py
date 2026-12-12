"""Asia/Dhaka local-date helpers.

All date *comparisons* in crop-plan / daily-actions logic use the
Dhaka local date, never the server (UTC) date. The server clock can
be a day behind Dhaka in the evening (UTC+6), which previously made
a plan sown "today" in Dhaka report days_since_sowing = -1.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

DHAKA_TZ = ZoneInfo("Asia/Dhaka")


def dhaka_today(now_utc: datetime | None = None) -> date:
    """Return today's calendar date in Asia/Dhaka.

    ``now_utc`` is injectable for tests (defaults to the real UTC now);
    naive datetimes are treated as UTC.
    """
    if now_utc is None:
        now_utc = datetime.now(timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    return now_utc.astimezone(DHAKA_TZ).date()


def dhaka_today_iso(now_utc: datetime | None = None) -> str:
    return dhaka_today(now_utc).isoformat()
