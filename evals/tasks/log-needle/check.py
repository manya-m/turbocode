import collections, re
err, info = collections.Counter(), set()
for line in open("server.log"):
    m = re.search(r" (INFO|ERROR) .*req=(\S+)", line)
    if m:
        (err.update([m.group(2)]) if m.group(1) == "ERROR" else info.add(m.group(2)))
best = max((k for k in err if k not in info), key=lambda k: err[k])
assert open("answer.txt").read().strip() == best, best
