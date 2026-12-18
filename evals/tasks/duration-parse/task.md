Implement parse_duration(s) in durations.py. It converts a duration string to an integer number of seconds:
- units d, h, m, s (case-insensitive), e.g. "2d", "1h30m", "1h 5m 10s", "45S"
- a bare number means seconds, e.g. "90" -> 90
- surrounding whitespace is allowed; each unit may appear at most once, in the order d, h, m, s
- anything else (empty string, unknown unit, negative numbers, "1.5h", "5m1h", "1h1h") raises ValueError
