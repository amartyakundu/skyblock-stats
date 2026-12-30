# Time and money units, so a number reads as what it is (5 * MINUTE, not 300).
# Nothing imported here: any file can use it

# time, in seconds
MINUTE = 60
HOUR = 60 * MINUTE
DAY = 24 * HOUR

# Qt timers count in milliseconds
MS_PER_SECOND = 1000
MINUTE_MS = MINUTE * MS_PER_SECOND
HOUR_MS = HOUR * MS_PER_SECOND

# coins
THOUSAND = 1_000
MILLION = 1_000_000
BILLION = 1_000_000_000
