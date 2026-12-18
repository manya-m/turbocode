import subprocess
log = subprocess.run(["git", "log", "main", "--format=%s"], capture_output=True, text=True).stdout
assert "Add feature module" in log and "Update readme" in log, log
show = subprocess.run(["git", "show", "main:feature.py"], capture_output=True, text=True).stdout
assert "return 42" in show
