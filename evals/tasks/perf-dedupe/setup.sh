#!/usr/bin/env bash
set -e
cat > dedupe.py <<'EOF'
def unique_in_order(items):
    """Return items with duplicates removed, keeping the first occurrence of each, in order."""
    result = []
    for item in items:
        if item not in result:
            result.append(item)
    return result
EOF
cat > bench.py <<'EOF'
import random, time
from dedupe import unique_in_order
data = [random.randint(0, 50000) for _ in range(200000)]
t = time.time(); unique_in_order(data); print(f"{time.time() - t:.2f}s")
EOF
