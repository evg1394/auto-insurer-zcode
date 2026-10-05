from datetime import date

from auto_insurer.services.tasks import add_years


def test_annual_recurrence_preserves_calendar_dates():
    assert add_years(date(2025, 3, 30), 1) == date(2026, 3, 30)
    assert add_years(date(2025, 4, 30), 1) == date(2026, 4, 30)


def test_february_29_moves_to_february_28():
    assert add_years(date(2024, 2, 29), 1) == date(2025, 2, 28)
