exp = "Dave O'Neil: 86.3\nAlice Smith: 87.5\n"
rows = [("Alice Smith", 87.5), ("Bob Jones", 75.0), ("Dave O'Neil", 86.33333), ("Eve Adams", 85.0), ("Frank Lee", 60.0)]
rows.sort(key=lambda r: (-r[1], r[0]))
lines = [f"{n}: {a:.1f}" for n, a in rows] + [f"CLASS AVERAGE: {sum(a for _, a in rows) / len(rows):.1f}"]
got = open("report.txt").read()
want = "\n".join(lines) + "\n"
alt = want.replace("Dave O'Neil", "Dave O'neil")
assert got in (want, alt), repr(got)
