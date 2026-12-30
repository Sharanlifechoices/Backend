from datetime import date, datetime

import pytest

from app.core.scheduling import SLOTS, TIMEZONE, closed_slots, current_blocks, validate_preferred_slot

TUESDAY, FRIDAY, THURSDAY = date(2027, 1, 5), date(2027, 1, 8), date(2027, 1, 7)
EARLIER = datetime(2027, 1, 1, tzinfo=TIMEZONE)


def test_only_tuesday_and_thursday_are_open():
    open_days = [d for d in range(4, 11) if not closed_slots(date(2027, 1, d), EARLIER)]
    assert open_days == [5, 7]
    assert closed_slots(FRIDAY, EARLIER) == set(SLOTS)


def test_times_already_past_today_are_closed():
    assert closed_slots(TUESDAY, datetime(2027, 1, 5, 13, 0, tzinfo=TIMEZONE)) == {"1:00 AM", "3:00 AM", "11:00 AM", "1:00 PM"}


def test_booking_a_closed_day_or_retired_time_is_refused():
    validate_preferred_slot(THURSDAY, "10:00 PM", today=TUESDAY)
    with pytest.raises(ValueError, match="Tuesdays and Thursdays"):
        validate_preferred_slot(FRIDAY, "11:00 AM", today=TUESDAY)
    with pytest.raises(ValueError):
        validate_preferred_slot(THURSDAY, "2:00 PM", today=TUESDAY)


def test_blocks_from_the_old_timetable_no_longer_count():
    assert current_blocks(["11:00 AM", "2:00 PM", "5:00 PM", "7:00 PM", "9:00 PM"]) == []
    assert current_blocks(["11:00 AM"]) == ["11:00 AM"]
