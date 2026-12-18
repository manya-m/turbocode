import sys, time
sys.path.insert(0, ".")
from cache import TTLCache
t = [0.0]; clock = lambda: t[0]
c = TTLCache(2, 10, clock=clock)
c.put("a", 1); c.put("b", 2); assert c.get("a") == 1
c.put("c", 3); assert c.get("b") is None and c.get("a") == 1 and c.get("c") == 3
t[0] = 5; c.put("a", 11); t[0] = 12
assert c.get("c") is None and c.get("a") == 11 and len(c) == 1
t[0] = 100; assert len(c) == 0 and c.get("a", "dflt") == "dflt"
c.put("x", 1); t[0] = 105; c.put("y", 2); t[0] = 111; c.put("z", 3)
assert c.get("y") == 2 and c.get("z") == 3 and len(c) == 2
for bad in [(0, 1), (1, 0), (-1, 5)]:
    try: TTLCache(*bad, clock=clock)
    except ValueError: pass
    else: raise AssertionError(bad)
big = TTLCache(1000, 1e9); s = time.time()
for i in range(200000):
    big.put(i % 5000, i); big.get((i * 7) % 5000)
assert time.time() - s < 3 and len(big) == 1000
