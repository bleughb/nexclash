"""OverSpec, driven without a window: load a program, run frames, hold keys, take pictures, read memory.

$NEXCLASH_OVERSPEC names the program, else `overspec` on PATH. Each Machine has a data folder of its own, so a run never touches the
player's settings or saves, and stops only the process it started.
"""
import base64
import io
import json
import os
import re
import shutil
import subprocess


def program(path=None):
    """The OverSpec program, or None."""
    p = path or os.environ.get('NEXCLASH_OVERSPEC') or shutil.which('overspec')
    return os.path.abspath(p) if p and os.path.isfile(p) else None


def key_names(text):
    """'caps+5' -> ['caps', '5']; '' or '-' -> no key."""
    return [k for k in text.lower().split('+') if k and k != '-']


class Machine:
    def __init__(self, data, path=None):
        exe = program(path)
        if not exe:
            raise OSError('OverSpec not found: set NEXCLASH_OVERSPEC to the program, or put it on PATH')
        os.makedirs(data, exist_ok=True)
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        self.p = subprocess.Popen([exe, '--mcp', '--headless', '--cold', '--data-dir', os.path.abspath(data)], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=flags)
        self.n = 0
        self._ask('initialize', {'protocolVersion': '2024-11-05', 'capabilities': {}, 'clientInfo': {'name': 'nexclash', 'version': '1'}})
        self._send({'jsonrpc': '2.0', 'method': 'notifications/initialized'})

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def _send(self, message):
        self.p.stdin.write((json.dumps(message) + '\n').encode())
        self.p.stdin.flush()

    def _ask(self, method, params):
        self.n += 1
        self._send({'jsonrpc': '2.0', 'id': self.n, 'method': method, 'params': params})
        for line in iter(self.p.stdout.readline, b''):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get('id') == self.n:
                if 'error' in r:
                    raise RuntimeError('OverSpec: %s' % r['error'])
                return r['result']
        raise RuntimeError('OverSpec ended')

    def call(self, tool, **a):
        """One command -> its content parts."""
        r = self._ask('tools/call', {'name': tool, 'arguments': a})
        parts = r.get('content', [])
        if r.get('isError'):
            raise RuntimeError('OverSpec %s: %s' % (tool, ' '.join(c.get('text', '') for c in parts)))
        return parts

    def text(self, tool, **a):
        return '\n'.join(c['text'] for c in self.call(tool, **a) if c.get('type') == 'text')

    def load(self, path):
        """Load a program and wait before its first frame."""
        self.text('load', path=os.path.abspath(path), paused=True)

    def run(self, frames, keys=''):
        """Run frames, with the keys held ('o', 'caps+5') or the joystick ('k:left+k:fire')."""
        k = key_names(keys)
        if k and all(x.startswith('k:') for x in k):
            self.text('joystick', directions=[x[2:] for x in k], frames=frames)
        elif k:
            self.text('keys', keys=k, frames=frames)
        else:
            self.text('run', frames=frames)

    def picture(self):
        """What the player sees, 320 by 240."""
        from PIL import Image
        data = next(c['data'] for c in self.call('screenshot') if c.get('type') == 'image')
        return Image.open(io.BytesIO(base64.b64decode(data))).convert('RGB')

    def register(self, number):
        return int(self.text('nextreg', register=number).split('=')[1].strip().lstrip('$')[:2], 16)

    def sprites_shown(self):
        return bool(self.register(0x15) & 1 and re.search(r' shown\b', self.text('sprites')))

    def own_figures(self):
        """Does the program show anything the original cannot: a sprite, or Layer 2?"""
        return bool(self.register(0x69) & 0x80 or self.sprites_shown())

    def memory(self, address, length):
        out = b''
        while length > 0:
            n = min(4096, length)
            out += bytes.fromhex(re.sub('[^0-9a-fA-F]', '', self.text('read_memory', address=address, length=n)))
            address, length = address + n, length - n
        return out

    def close(self):
        if self.p.poll() is None:
            self.p.kill()
        self.p.wait(10)
