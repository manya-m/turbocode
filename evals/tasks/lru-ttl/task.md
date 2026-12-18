Implement class TTLCache in cache.py:
- TTLCache(capacity: int, ttl: float, clock=time.monotonic): `clock` is a zero-argument function returning seconds
- get(key, default=None): return the value if present and not expired, else default. A successful get makes the key
  most-recently-used. Expired entries are treated as absent (and removed).
- put(key, value): insert/update (resets that key's expiry and makes it most-recently-used). If this pushes the
  number of live (unexpired) entries above capacity, evict the least-recently-used live entry.
- __len__: number of live (unexpired) entries.
- capacity <= 0 or ttl <= 0 raises ValueError.
All operations must be O(1) amortised (it will be tested with 200,000 operations).
