import subprocess, sys
sys.path.insert(0, ".")
from inventory import total_value, apply_discount
assert subprocess.run(["shasum", "-c", ".orig_hash"], capture_output=True).returncode == 0, "test file modified"
assert total_value([]) == 0
assert total_value([{"price": 2, "qty": 3}, {"price": 1.5, "qty": 2}]) == 9
assert apply_discount(100, 25) == 75
assert apply_discount(19.99, 10) == 17.99
assert apply_discount(50, 150) == 0
