import random, sys, time
sys.path.insert(0, ".")
from dedupe import unique_in_order
assert unique_in_order([3, 1, 3, 2, 1]) == [3, 1, 2]
assert unique_in_order([[1], [2], [1], {"a": 1}, {"a": 1}, 1, 1.0, True]) == [[1], [2], {"a": 1}, 1]
assert unique_in_order("abracadabra") == list("abrcd")
data = [random.randint(0, 50000) for _ in range(200000)]
t = time.time(); out = unique_in_order(data); el = time.time() - t
assert el < 1.0, el
seen = set(); exp = [x for x in data if not (x in seen or seen.add(x))]
assert out == exp
