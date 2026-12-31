#!/usr/bin/python3
"""replay.py: a small model server that gives back the answers of a record, so that a program can be checked without a model.

    replay.py TRACE.json [PORT]     prints the URL to give as --url, and serves until it is stopped
A question is the same when the text of its last message is the same. Answers of one question come in the order of the record, the last one again and again.
A question the record does not have gets the answer UNKNOWN and is noted."""
import collections, http.server, json, sys, threading

def calls(trace):
    """The model calls of the agents in a trace.json, in order."""
    return [x for x in trace["step 3"]["practice, in order"] if x["do"] == "model call"]

def serve(trace, port=0):
    """-> the server, already serving in a thread. server.url is its address, server.log has one (question, known) for each call."""
    saved = collections.defaultdict(list)
    for x in calls(trace): saved[x["asked"]].append(x["answered"])
    lock = threading.Lock()

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *x): pass
        def send(self, x):
            b = json.dumps(x).encode(); self.send_response(200); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_GET(self): self.send({"data": [{"id": "replay"}]})
        def do_POST(self):
            d = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); c = d["messages"][-1]["content"]
            q = c if isinstance(c, str) else "".join(x.get("text", "") for x in c)
            with lock:
                got = saved.get(q); a = None if not got else got.pop(0) if len(got) > 1 else got[0]
                server.log.append((q, a is not None))
            # "OK" and "SKIP": the two test questions of quiet-log start
            if a is None: a = "OK" if q == "Say OK in one word." else "SKIP" if "First line: everything is fine\n" in q else "UNKNOWN"
            self.send({"id": "x", "object": "chat.completion", "model": d.get("model"),
                       "usage": {"prompt_tokens": 5, "completion_tokens": 1, "total_tokens": 6},
                       "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": a}}]})

    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
    server.url, server.log = f"http://127.0.0.1:{server.server_address[1]}/v1/chat/completions", []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server

if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit(__doc__)
    print(serve(json.load(open(sys.argv[1])), int(sys.argv[2]) if len(sys.argv) > 2 else 0).url, flush=True)
    threading.Event().wait()
