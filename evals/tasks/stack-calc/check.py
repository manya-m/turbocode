import sys
sys.path.insert(0, ".")
from calc import run
assert run("1 2 +") == [3]
assert run("7 -2 /") == [-3] and run("-7 2 /") == [-3]
assert run("1 2 swap over dup drop") == [2, 1, 2]
assert run("( comment 99 ) 5") == [5]
assert run(": sq dup * ; 4 SQ") == [16]
assert run(": foo 1 ; : bar foo 2 + ; : foo 10 ; bar foo") == [3, 10]
assert run(": + * ; 3 4 +") == [12]
for prog, exc in [("1 +", IndexError), ("drop", IndexError), ("1 0 /", ZeroDivisionError), ("nope", NameError)]:
    try: run(prog)
    except exc: pass
    else: raise AssertionError(prog)
