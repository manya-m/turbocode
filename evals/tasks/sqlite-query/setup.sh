#!/usr/bin/env bash
set -e
python3 - <<'EOF'
import sqlite3, random
r = random.Random(11)
db = sqlite3.connect("shop.db")
db.executescript("create table customers(id integer primary key, name text, email text);"
                 "create table orders(id integer primary key, customer_id int, amount real, status text, created_at text);")
for i in range(1, 41):
    db.execute("insert into customers values(?,?,?)", (i, f"Customer {i}", f"c{i}@example.com"))
for i in range(3000):
    y = r.choice([2023, 2024, 2024, 2025]); st = r.choice(["paid", "paid", "paid", "refunded", "cancelled"])
    db.execute("insert into orders(customer_id, amount, status, created_at) values(?,?,?,?)",
               (r.randint(1, 40), round(r.uniform(1, 500), 2), st, f"{y}-{r.randint(1,12):02d}-{r.randint(1,28):02d} 12:00:00"))
db.execute("insert into orders(customer_id, amount, status, created_at) values(7, 9000, 'cancelled', '2024-05-05 10:00:00')")
db.execute("insert into orders(customer_id, amount, status, created_at) values(9, 9000, 'paid', '2025-01-01 00:00:00')")
db.commit()
EOF
