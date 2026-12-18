import csv, json
exp = {}
for row in csv.DictReader(l for l in open("sales.csv") if l.strip()):
    reg = row["region"].strip(); amt = float(row["amount"].replace("$", "").replace(",", ""))
    e = exp.setdefault(reg, {"total": 0.0, "orders": 0}); e["total"] += amt; e["orders"] += 1
for e in exp.values(): e["total"] = round(e["total"], 2)
got = json.load(open("summary.json"))
assert set(got["regions"]) == set(exp), got["regions"].keys()
for k, v in exp.items():
    assert got["regions"][k]["orders"] == v["orders"] and abs(got["regions"][k]["total"] - v["total"]) < 0.011, (k, got["regions"][k], v)
assert abs(got["grand_total"] - round(sum(v["total"] for v in exp.values()), 2)) < 0.02
