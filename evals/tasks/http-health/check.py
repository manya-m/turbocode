import json, subprocess, time, urllib.request, urllib.error
def get(path):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:18099{path}", timeout=5) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, ""
try:
    s, body = get("/health"); assert s == 200 and json.loads(body) == {"status": "ok", "items": 3}, body
    open("items.txt", "a").write("d\ne\n")
    s, body = get("/health"); assert json.loads(body)["items"] == 5, body
    assert get("/nope")[0] == 404
finally:
    subprocess.run("lsof -ti tcp:18099 | xargs kill -9", shell=True, capture_output=True)
