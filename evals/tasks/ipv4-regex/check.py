import re
rx = re.compile(open("regex.txt").read().strip())
good = ["ip 192.168.0.1 ok", "0.0.0.0", "255.255.255.255", "x=10.0.0.12;", "(8.8.8.8)", "1.2.3.4 and 999.1.1.1", "host:172.16.254.1:80"]
bad = ["256.1.1.1", "01.2.3.4", "1.2.3", "1.2.3.4.5", "a1.2.3.4", "1.2.3.4b", "1.02.3.4", "300.300.300.300", "1..2.3.4", "11.2.3.4567"]
for g in good: assert rx.search(g), ("should match", g)
for b in bad: assert not rx.search(b), ("should not match", b)
