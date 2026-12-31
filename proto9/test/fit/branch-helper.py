#!/usr/bin/env python3
# branch-helper.py: what the ab-agents of the fit tree run: it records hook calls, and stands in for hooks, a tool and two model failures.
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


def save(key, value):
    with tempfile.NamedTemporaryFile(dir=root, prefix='.event-', delete=False) as f:
        f.write(value)
    suffix = Path(f.name).name.removeprefix('.event-')
    os.replace(f.name, root / f'{key}.{suffix}')


def wait_file(name):
    end = time.monotonic() + 2
    while not (root / name).exists():
        if time.monotonic() >= end:
            sys.exit(f'fixture: no {name}')
        time.sleep(.02)


mode, folder, *args = sys.argv[1:]
root = Path(folder)
if mode == 'tool' and args == ['tooldef']:
    schema = dict(type='object', properties={'text': {'type': 'string'}}, required=['text'], additionalProperties=False)
    print(json.dumps(dict(name='ab_tool', description='Local fixture tool.', inputSchema=schema)))
    sys.exit(0)

body = sys.stdin.buffer.read()
if mode == 'start':
    event = json.loads(body)
    owner, = args
    assert event['agent'] == owner
    status = subprocess.check_output(['aos', 'req', owner, 'agent', 'status'], timeout=1, text=True)
    save('started', json.dumps(dict(env=os.environ['AOS_HOOK_EVENT'], event=event, status=status)).encode())
elif mode == 'hook':
    label, event, action = args
    assert os.environ['AOS_HOOK_EVENT'] == event, 'wrong hook environment'
    save(label, body)
    if action == 'wait':
        wait_file('emit-release')
        (root / 'emit-done').touch()
    elif action == 'block':
        print('fixture blocked this action')
        sys.exit(1)
    elif action == 'replace':
        print('{"args":{"text":"ignored"}}')
    elif action == 'empty':
        print('   ')
    elif action == 'first':
        print('{"args":{"text":"first"}}')
    elif action == 'second':
        print('{"args":{"number":7}}')
    elif action == 'noisy':
        print('{"args":{"text":"must not count"}}', flush=True)
        print('fixture stderr', file=sys.stderr)
elif mode == 'tool':
    if json.loads(body) == {'text': 'hold'}:
        (root / 'tool-ready').touch()
        wait_file('tool-release')
    save('tool-input', body)
    assert 'agent' not in json.loads(body)
    print(json.dumps(json.loads(body), sort_keys=True, separators=(',', ':')))
elif mode == 'model':
    fake, = args
    req = json.loads(body)
    save('model', body)
    text = req['round'][0]['text']
    if text == 'decl-timeout' and not (root / 'child').exists():
        with subprocess.Popen(['/bin/sleep', '4']) as child:
            stat = Path(f'/proc/{child.pid}/stat').read_text().rsplit(')', 1)[1].split()
            (root / 'child').write_text(f'{child.pid} {stat[19]}\n')
            child.wait()
    if text == 'decl-return-124' and not (root / 'returned-124').exists():
        (root / 'returned-124').touch()
        print('fixture returned 124')
        sys.exit(124)
    result = subprocess.run([fake, '--model', 'fake'], input=body, check=False)
    sys.exit(result.returncode)
else:
    sys.exit(f'fixture: unknown mode {mode}')
