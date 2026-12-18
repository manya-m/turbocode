#!/usr/bin/env bash
set -e
python3 - <<'EOF'
import random
r = random.Random(5)
ids = [f"r{r.randint(100000, 999999)}" for _ in range(3000)]
with open("server.log", "w") as f:
    for i in range(250000):
        lvl = r.choice(["INFO"] * 6 + ["WARN", "ERROR", "DEBUG"])
        f.write(f"2026-12-01T00:{i//3600%60:02d}:{i%60:02d} {lvl} svc={r.choice(['api','db','auth'])} req={r.choice(ids)} msg=event {i}\n")
    for k in range(40):
        f.write(f"2026-12-01T01:00:{k%60:02d} ERROR svc=db req=r000777 msg=timeout\n")
    for k in range(45):
        f.write(f"2026-12-01T01:01:{k%60:02d} ERROR svc=db req=r000888 msg=timeout\n")
    f.write("2026-12-01T01:02:00 INFO svc=db req=r000888 msg=recovered\n")
EOF
