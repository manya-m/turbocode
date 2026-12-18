import os, subprocess, tempfile
d = tempfile.mkdtemp()
os.makedirs(f"{d}/sub dir/deep")
for p in ["a.JPG", "b.jpeg", "sub dir/c d.Jpeg", "sub dir/deep/e.JPEG", "keep.png", "x.jpg", "x.jpeg", "notes.txt.jpg"]:
    open(f"{d}/{p}", "w").write(p)
r = subprocess.run(["./normalize.sh", d], capture_output=True, text=True)
files = sorted(os.path.relpath(os.path.join(a, f), d) for a, _, fs in os.walk(d) for f in fs)
assert files == sorted(["a.jpg", "b.jpg", "sub dir/c d.jpg", "sub dir/deep/e.jpg", "keep.png", "x.jpg", "x.jpeg", "notes.txt.jpg"]), files
assert open(f"{d}/x.jpg").read() == "x.jpg" and "skip:" in r.stdout and "x.jpeg" in r.stdout
