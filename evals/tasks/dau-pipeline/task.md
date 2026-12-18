events.jsonl has one JSON object per line: {"user": str, "ts": ISO-8601 timestamp with a UTC offset, "type": str}.
Some lines are malformed (invalid JSON or missing fields): skip them. Compute daily active users: for each UTC
calendar date, the number of distinct users with at least one event whose type is not "heartbeat".
Write dau.csv with header "date,users" and one row per date (YYYY-MM-DD) in ascending date order.
