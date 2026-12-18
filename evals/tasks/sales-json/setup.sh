#!/usr/bin/env bash
set -e
python3 - <<'EOF'
import random
r = random.Random(3)
rows = ["region,product,amount"]
for i in range(400):
    reg = r.choice(["North", " South", "East ", "West"])
    amt = round(r.uniform(5, 3000), 2)
    s = f'"${amt:,.2f}"' if r.random() < 0.3 else f"{amt}"
    rows.append(f"{reg},{r.choice(['widget','gadget','gizmo'])},{s}")
    if r.random() < 0.05: rows.append("")
open("sales.csv", "w").write("\n".join(rows) + "\n")
EOF
