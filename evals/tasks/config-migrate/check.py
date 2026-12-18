import json
got = json.load(open("config.json"))
exp = {"server": {"host": "0.0.0.0", "port": 8080, "debug": True, "allowed_hosts_list": ["a.com", "b.com", "c.com"]},
       "database": {"url": "postgres://u:p@db:5432/app", "pool": 10, "ssl": False, "replicas_list": [], "timeout": "3.5"}}
assert got == exp, got
