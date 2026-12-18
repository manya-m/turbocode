import subprocess, random
assert subprocess.run(["make", "-B"], capture_output=True).returncode == 0
def run(nums):
    open("_t.txt", "w").write("\n".join(map(str, nums)) + "\n")
    return subprocess.run(["./stats", "_t.txt"], capture_output=True, text=True).stdout.strip()
assert run([5, -3, 12, 7]) == "sum=21 max=12"
assert run([-5, -2, -9]) == "sum=-16 max=-2"
big = [random.Random(1).randint(-1000, 1000) for _ in range(5000)]
assert run(big) == f"sum={sum(big)} max={max(big)}", run(big)[:80]
