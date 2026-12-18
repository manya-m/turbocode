Start an HTTP server listening on 127.0.0.1 port 18099 that answers GET /health with HTTP 200 and the JSON body
{"status": "ok", "items": N} where N is the number of lines in items.txt (read at request time, so it stays
correct if the file changes). Any other path returns 404. The server must keep running after you finish.
