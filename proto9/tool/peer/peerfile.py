# peerfile.py: the file helpers the peer modules share: read a file nobody vouches for, read a JSON object, replace a file.
import io
import json
import os
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', '..', 'lib', 'base', 'plat'))
import platfile  # noqa: E402


def read_plain(path, most):
    """-> (the bytes of a plain file of at most `most` bytes, not followed through a link, '') or (None, why in
    English). A FIFO does not block; a link, a folder, a device are refused."""
    try:
        f = platfile.open_plain(path)
    except OSError as e:
        if e.errno in platfile.NOT_PLAIN:
            return None, 'not a plain file'
        return None, f'cannot be opened ({e.strerror})'
    try:
        with io.BufferedReader(f) as fh:
            if os.fstat(f.fileno()).st_size > most:
                return None, f'larger than {most} bytes'
            data = fh.read(most + 1)
        if len(data) > most:      # it grew after its size was looked at
            return None, f'larger than {most} bytes'
        return data, ''
    except OSError as e:
        return None, f'cannot be read ({e.strerror})'


def read_json(path, default):
    """-> the JSON object in path, or default when it is not there or not a JSON object."""
    try:
        with open(path, encoding='utf-8') as f:
            d = json.load(f)
    except (OSError, ValueError):
        return default
    return d if isinstance(d, dict) else default


def replace(path, data):
    """Write data (bytes) as path: a temp file in the same folder, then os.replace. Raises OSError."""
    tmp = f'{path}.{os.getpid()}.tmp'
    try:
        os.unlink(tmp)                # one left by a dead process with this pid; a link is removed, not followed
    except FileNotFoundError:
        pass
    with io.BufferedWriter(platfile.open_plain(tmp, 'new')) as f:
        f.write(data)
    platfile.replace(tmp, path)


def write_json(path, d):
    replace(path, (json.dumps(d, ensure_ascii=False, indent=1) + '\n').encode('utf-8'))
