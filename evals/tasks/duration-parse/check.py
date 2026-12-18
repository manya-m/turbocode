import sys
sys.path.insert(0, ".")
from durations import parse_duration as p
ok = {"2d": 172800, "1h30m": 5400, "1h 5m 10s": 3910, "45S": 45, "90": 90, "  3m ": 180, "0s": 0, "1D2H": 93600}
for k, v in ok.items():
    assert p(k) == v, (k, p(k))
for bad in ["", "   ", "1x", "-5m", "1.5h", "5m1h", "1h1h", "h", "1 h x"]:
    try:
        p(bad)
    except ValueError:
        continue
    raise AssertionError(f"no ValueError for {bad!r}")
