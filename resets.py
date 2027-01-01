# Hypixel's daily reset: midnight on Hypixel Server Time, which is US Eastern time (EST / EDT).
# Done by hand: Windows Python ships no time zone database, so zoneinfo can't be used without tzdata.

import calendar
import time

from units import DAY, HOUR

EASTERN_STANDARD = -5 * HOUR     # EST, winter
EASTERN_SUMMER = -4 * HOUR       # EDT, US daylight saving
DST_SWITCH_HOUR = 2              # US clocks change at 02:00 local time


def get_nth_sunday(year, month, n):
    # day of the month of the n-th Sunday
    found = 0
    for day in range(1, 32):
        if calendar.weekday(year, month, day) == calendar.SUNDAY:
            found += 1
            if found == n:
                return day
    return None


def get_eastern_offset(now):
    # seconds to add to UTC for Eastern time at this moment
    year = time.gmtime(now).tm_year
    # summer time: second Sunday of March 02:00 EST until first Sunday of November 02:00 EDT
    start = calendar.timegm((year, 3, get_nth_sunday(year, 3, 2), DST_SWITCH_HOUR, 0, 0)) - EASTERN_STANDARD
    end = calendar.timegm((year, 11, get_nth_sunday(year, 11, 1), DST_SWITCH_HOUR, 0, 0)) - EASTERN_SUMMER
    if start <= now < end:
        return EASTERN_SUMMER
    return EASTERN_STANDARD


def get_next_daily_reset(now=None):
    # real time of the next midnight Eastern
    now = now or time.time()
    local = now + get_eastern_offset(now)
    midnight = (local // DAY + 1) * DAY
    # the offset can change in between (DST days), so use the one that's true at midnight
    guess = midnight - get_eastern_offset(now)
    return midnight - get_eastern_offset(guess)
