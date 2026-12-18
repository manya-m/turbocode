#!/usr/bin/env bash
set -e
python3 - <<'EOF'
import random
r = random.Random(7)
ips = [f"10.0.{r.randint(0,9)}.{r.randint(1,40)}" for _ in range(60)]
codes = [200]*30 + [301, 304, 404, 404, 500, 502, 503, 504]
with open("access.log", "w") as f:
    for i in range(30000):
        ip = r.choice(ips); code = r.choice(codes)
        path = r.choice(["/", "/api/v1/items", "/login", "/static/app.js", "/search?q=500"])
        size = r.randint(100, 9000)
        f.write(f'{ip} - - [12/Dec/2026:10:{i//600%60:02d}:{i%60:02d} +0000] "GET {path} HTTP/1.1" {code} {size}\n')
EOF
