#!/usr/bin/env bash
set -e
python3 - <<'EOF'
import json, random, datetime
r = random.Random(9)
lines = []
for i in range(5000):
    off = r.choice([-8, -5, 0, 1, 5.5, 9])
    tz = datetime.timezone(datetime.timedelta(hours=off))
    t = datetime.datetime(2026, 11, 1, tzinfo=datetime.timezone.utc) + datetime.timedelta(minutes=r.randint(0, 60*24*6))
    ev = {"user": f"u{r.randint(1, 300)}", "ts": t.astimezone(tz).isoformat(), "type": r.choice(["click", "view", "heartbeat", "heartbeat"])}
    lines.append(json.dumps(ev))
    if r.random() < 0.02: lines.append('{"user": "broken", "ts": ')
    if r.random() < 0.02: lines.append(json.dumps({"user": "u1", "type": "click"}))
open("events.jsonl", "w").write("\n".join(lines) + "\n")
EOF
