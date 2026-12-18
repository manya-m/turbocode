import json, datetime, collections, csv
days = collections.defaultdict(set)
for line in open("events.jsonl"):
    try:
        e = json.loads(line); u, ts, ty = e["user"], e["ts"], e["type"]
    except (ValueError, KeyError):
        continue
    if ty == "heartbeat": continue
    d = datetime.datetime.fromisoformat(ts).astimezone(datetime.timezone.utc).date().isoformat()
    days[d].add(u)
exp = [["date", "users"]] + [[d, str(len(days[d]))] for d in sorted(days)]
got = list(csv.reader(open("dau.csv")))
got = [r for r in got if r]
assert got == exp, (got[:4], exp[:4])
