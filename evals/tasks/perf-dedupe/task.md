dedupe.py's unique_in_order() is far too slow on large inputs (run `python3 bench.py`).
Make it fast (under 1 second for 200,000 items) while keeping results identical: it must preserve first-seen
order and must keep working for unhashable items such as lists and dicts.
