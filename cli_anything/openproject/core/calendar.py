"""Calendar and non-working day management for OpenProject.

All functions return new dicts (immutable pattern).
"""

from __future__ import annotations

import datetime

from cli_anything.openproject.core.session import Session


def list_non_working_days(
    session: Session,
    year: int | None = None,
) -> list[dict]:
    """List non-working days (holidays)."""
    days = session.api.list_non_working_days(year=year)
    return [_summarize_non_working_day(d) for d in days]


def get_working_days_between(
    session: Session,
    start_date: str,
    end_date: str,
) -> dict:
    """Calculate working days between two dates, excluding non-working days.

    Returns a summary dict with the count and date range.
    """
    start = datetime.date.fromisoformat(start_date)
    end = datetime.date.fromisoformat(end_date)

    if end < start:
        return {
            "start_date": start_date,
            "end_date": end_date,
            "total_days": 0,
            "working_days": 0,
            "non_working_days_excluded": 0,
            "weekends_excluded": 0,
        }

    # Fetch non-working days that overlap this range
    # Get years covered
    years = set(range(start.year, end.year + 1))
    holiday_dates: set[datetime.date] = set()
    for yr in years:
        nwd = session.api.list_non_working_days(year=yr)
        for d in nwd:
            date_str = d.get("date")
            if date_str:
                hd = datetime.date.fromisoformat(date_str)
                if start <= hd <= end:
                    holiday_dates.add(hd)

    total_days = 0
    weekends = 0
    holidays_on_weekdays = 0
    working = 0
    current = start
    while current <= end:
        total_days += 1
        is_weekend = current.weekday() >= 5  # Sat=5, Sun=6
        is_holiday = current in holiday_dates
        if is_weekend:
            weekends += 1
        elif is_holiday:
            holidays_on_weekdays += 1
        else:
            working += 1
        current = current + datetime.timedelta(days=1)

    return {
        "start_date": start_date,
        "end_date": end_date,
        "total_days": total_days,
        "working_days": working,
        "non_working_days_excluded": holidays_on_weekdays,
        "weekends_excluded": weekends,
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _summarize_non_working_day(d: dict) -> dict:
    """Extract key fields from a non-working day."""
    return {
        "date": d.get("date"),
        "name": d.get("name"),
    }
