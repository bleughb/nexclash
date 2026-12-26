"""What a whole-repo check read out of one file, remembered between runs (tools/doccheck.py, rulecheck.py, learncheck.py).

Every check parses every engine; at thousands of games that is most of its time, and nearly all files are as they were. An
answer is kept under the hash of everything it was made from: the caller's key holds the file's whole text, and the store's name
holds the hash of the code that makes the answers and the Python version. So a changed file, checker or Python is read again;
nothing is kept by date or by name. Kept in the temp folder as JSON, never in the repository. NEXCLASH_NO_CACHE=1 reads everything
afresh (a CI machine starts empty and does so anyway)."""
import atexit
import hashlib
import json
import os
import sys
import tempfile

DIR = os.path.join(tempfile.gettempdir(), 'nexclash_facts')


def digest(*parts):
    h = hashlib.sha256()
    for p in parts:
        b = p if isinstance(p, bytes) else str(p).encode('utf-8', 'surrogatepass')
        h.update(b'%d:' % len(b) + b)
    return h.hexdigest()


class Store:
    """Answers of one kind. code: the files whose code makes them. get(make, *key parts) -> make()'s JSON value."""

    def __init__(self, name, *code, folder=None):
        self.off = bool(os.environ.get('NEXCLASH_NO_CACHE'))
        self.path = None
        self.old, self.used, self.made = {}, {}, 0
        if self.off:
            return
        tag = digest(sys.version, *[open(p, 'rb').read() for p in (__file__,) + code])[:16]
        self.path = os.path.join(folder or DIR, '%s-%s.json' % (name, tag))
        try:
            with open(self.path, encoding='utf-8') as f:
                d = json.load(f)
            self.old = d if isinstance(d, dict) else {}
        except (OSError, ValueError):               # none yet, or cut short: made again
            pass
        atexit.register(self.save)

    def get(self, make, *key):
        k = digest(*key)
        if k in self.used:
            return self.used[k]
        if k in self.old:
            v = self.old[k]
        else:
            v = json.loads(json.dumps(make()))       # the same shapes whether made now or read back
            self.made += 1
        self.used[k] = v
        return v

    def save(self):
        """Write what this run used (what it did not use is of files gone or changed). A run that made nothing writes nothing."""
        if self.off or not self.made:
            return
        self.made = 0
        tmp = '%s.%d.tmp' % (self.path, os.getpid())
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(self.used, f)
            os.replace(tmp, self.path)
        except OSError:                             # no room, or another run holds it: the next run makes them again
            if os.path.exists(tmp):
                os.remove(tmp)


def selfcheck():
    bad = []
    with tempfile.TemporaryDirectory() as t:
        code, calls = os.path.join(t, 'code.py'), []
        open(code, 'w').write('1')
        def ask(text):
            s = Store('x', code, folder=t)
            atexit.unregister(s.save)
            v = s.get(lambda: calls.append(text) or {'n': (len(text),)}, 'k', text)
            s.save()
            return v
        saved = os.environ.pop('NEXCLASH_NO_CACHE', None)
        try:
            if [ask('ab'), ask('ab')] != [{'n': [2]}] * 2 or calls != ['ab']:
                bad.append('an unchanged file is read again, or differs when read back')
            ask('abc')
            if calls != ['ab', 'abc']:
                bad.append('a changed file is not read again')
            open(code, 'w').write('2')
            ask('abc')
            if calls != ['ab', 'abc', 'abc']:
                bad.append('a changed checker keeps old answers')
            for p in os.listdir(t):
                if p.endswith('.json'):
                    open(os.path.join(t, p), 'w').write('{"cut')
            if ask('abc') != {'n': [3]}:
                bad.append('a damaged store is not made again')
            os.environ['NEXCLASH_NO_CACHE'] = '1'
            n = len(calls)
            ask('abc')
            if len(calls) != n + 1:
                bad.append('NEXCLASH_NO_CACHE=1 does not read afresh')
        finally:
            os.environ.pop('NEXCLASH_NO_CACHE', None)
            if saved is not None:
                os.environ['NEXCLASH_NO_CACHE'] = saved
    return bad


if __name__ == '__main__':
    b = selfcheck()
    print('\n'.join(['factcache selfcheck: ' + ('FAIL' if b else 'PASS')] + b))
    sys.exit(bool(b))
