import re, collections
c = collections.Counter()
for line in open("access.log"):
    m = re.match(r'(\S+) .*" (\d{3}) \d+$', line.strip())
    if m and m.group(2).startswith("5"):
        c[m.group(1)] += 1
expected = sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
got = open("top5xx.txt").read().strip().splitlines()
assert got == [f"{ip} {n}" for ip, n in expected], (got, expected)
