import sqlite3
db = sqlite3.connect("shop.db")
exp = db.execute("select c.email from orders o join customers c on c.id=o.customer_id where o.status='paid' "
                 "and o.created_at >= '2024-01-01' and o.created_at < '2025-01-01' group by c.id order by sum(o.amount) desc limit 1").fetchone()[0]
assert open("answer.txt").read().strip() == exp, exp
