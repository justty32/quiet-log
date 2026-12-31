#!/usr/bin/env python3
"""llm.py: the fake upstream of the tests: answers any POST like an OpenAI chat completion ("echo: <last words>"); usage: llm.py PORTFILE LOGFILE."""
import http.server, json, os, re, sys, time

PORT, LOG = sys.argv[1:3]


class One(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        try:
            doc = json.loads(raw)
        except ValueError:
            doc = {}
        with open(LOG, 'a') as fh:      # one write a line: calls side by side do not mix
            fh.write(json.dumps({'path': self.path, 'auth': self.headers.get('Authorization'), 'body': doc}) + '\n')
        said = (doc.get('messages') or [{}])[-1].get('content') or ''
        if isinstance(said, list):
            said = ' '.join(p.get('text', '') for p in said)
        slow, bad = re.search(r'\bslow ([\d.]+)', said), re.search(r'\bfail (\d{3})\b', said)
        if slow:
            time.sleep(float(slow[1]))
        out = {'error': {'message': f'refused {self.headers.get("Authorization")}'}} if bad else {
            'id': 'x', 'object': 'chat.completion', 'model': doc.get('model'), 'usage': {'prompt_tokens': 5, 'completion_tokens': 2, 'total_tokens': 7},
            'choices': [{'index': 0, 'finish_reason': 'stop', 'message': {'role': 'assistant', 'content': 'echo: ' + said}}]}
        body = json.dumps(out).encode()
        self.send_response(int(bad[1]) if bad else 200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), One)
with open(PORT + '.tmp', 'w') as fh:
    fh.write(str(srv.server_port))
os.rename(PORT + '.tmp', PORT)
srv.serve_forever()
