"""Independent checks side by side, for `selftest.py --tools` / `--tools-ci` (CI and tools/prepush.py).

    python tools/sidecheck.py --selfcheck    planted faults: failing, crashing, hanging and never-collected pieces

The pieces `toolkit` names start at once, N at a time, each in its own process with its output kept in a file of its own.
selftest asks for each result where it used to run that check, so the lines come out whole and in the same order as
before: `side.run(argv)` in place of `subprocess.run(argv)`, `side.call(module.selfcheck)` in place of
`module.selfcheck()`. A check not named runs on the spot, as before: nothing is lost by not naming it, only time.
A failed exit, a crash (raised again in the caller), a time limit, a command that prints nothing or a function that
gives no result is a failure; a named piece that nobody asked for or that never ran is a failure too (`close`).
Each piece gets a temporary folder of its own (TMPDIR / TEMP / TMP).

N = $NEXCLASH_CHECK_WORKERS, else 4; never more than the CPU count. selftest itself is one of the N while it works, so
N - 1 pieces run beside it and N while it waits for one. $NEXCLASH_CHECK_TIMEOUT: seconds for one piece."""
import atexit
import importlib
import io
import locale
import os
import pickle
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKERS, TIMEOUT = 'NEXCLASH_CHECK_WORKERS', 'NEXCLASH_CHECK_TIMEOUT'
CURRENT = None                                   # the Side of the run in hand (toolkit sets it, timed reads it)


def workers():
    n = os.environ.get(WORKERS, '')
    return max(1, min(int(n) if n.isdigit() else 4, os.cpu_count() or 1))


class Piece:
    def __init__(self, key, name, argv, cwd):
        self.key, self.name, self.argv, self.cwd, self.result = key, name, argv, cwd, False
        self.done, self.taken, self.code, self.out, self.value, self.seconds = threading.Event(), False, None, '', None, 0.0


def _key(argv):
    """A command as a lookup key: the arguments after the interpreter."""
    return tuple(str(a) for a in argv[1:])


def _kill(p):
    """The process this piece started, and what that started."""
    try:
        if os.name == 'nt':
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], capture_output=True)
        else:
            os.killpg(p.pid, signal.SIGKILL)
    except OSError:
        pass
    p.kill()


class Side:
    def __init__(self, n=None, timeout=None):
        self.n = n or workers()
        self.timeout = timeout or int(os.environ.get(TIMEOUT) or 1800)
        self.pieces, self.queue, self.threads, self.running, self.splits = {}, [], [], set(), {}
        self.lock, self.tmp, self.waited, self.closed = threading.Lock(), None, 0.0, False
        self.busy, self.wanted = 0, None            # pieces in hand; the piece the caller is waiting for

    # ------------------------------------------------------------------------------- declaring and running
    def add(self, argv, name=None, cwd=None):
        """A command to run side by side; argv[0] is the interpreter."""
        p = Piece(_key(argv), name or ' '.join(os.path.basename(a) for a in _key(argv)), list(argv), cwd)
        assert p.key not in self.pieces, 'sidecheck: %s named twice' % p.name
        self.pieces[p.key] = p
        self.queue.append(p)
        return p

    def add_call(self, module, func):
        """A function without arguments to run in a process of its own; `call` gives its return value."""
        p = self.add([sys.executable, '--call', module, func], '%s.%s()' % (module, func), ROOT)
        p.result = True
        return p

    def add_split(self, argv, parts, summary):
        """One command run as several pieces: `run(argv)` prints each part's output, then summary % PASS or FAIL."""
        self.splits[_key(argv)] = (parts, summary)
        for part in parts:
            self.add(part)

    def start(self):
        self.tmp = tempfile.mkdtemp(prefix='nexclash_side_')
        atexit.register(self.stop)
        self.threads = [threading.Thread(target=self._work, daemon=True) for _ in range(min(self.n, len(self.queue)))]
        for t in self.threads:
            t.start()
        return self

    def limit(self):
        """How many pieces may run now: one place is the caller's while it is not waiting for a piece."""
        return max(1, self.n - (0 if self.wanted else 1))

    def _work(self):
        while True:
            with self.lock:
                if not self.queue or self.closed:
                    return
                p = None
                if self.busy < self.limit():
                    p = self.wanted if self.wanted in self.queue else self.queue[0]     # the awaited piece first
                    self.queue.remove(p)
                    self.busy += 1
            if p is None:
                time.sleep(0.1)
                continue
            try:
                self._one(p)
            except Exception as e:                  # it could not be run at all: a failure, never a silent gap
                p.code, p.out = 1, p.out + 'FAIL sidecheck: %s could not run: %r\n' % (p.name, e)
            with self.lock:
                self.busy -= 1
            p.done.set()

    def _one(self, p):
        fd, log = tempfile.mkstemp(dir=self.tmp)
        argv, value = p.argv, None
        if p.result:
            value = log + '.value'
            argv = [sys.executable, os.path.abspath(__file__), '--call', p.key[1], p.key[2], value]
        own = tempfile.mkdtemp(dir=self.tmp)        # what the piece writes to the temporary folder stays its own
        t = time.time()
        with os.fdopen(fd, 'wb') as out:
            child = subprocess.Popen(argv, cwd=p.cwd, stdout=out, stderr=subprocess.STDOUT,
                                     start_new_session=os.name != 'nt', env=dict(os.environ, PYTHONUNBUFFERED='1', TMPDIR=own, TEMP=own, TMP=own))
            with self.lock:
                self.running.add(child)
            try:
                code, note = child.wait(self.timeout), ''
            except subprocess.TimeoutExpired:
                _kill(child)
                child.wait()
                code, note = 124, 'FAIL sidecheck: %s still ran after %d s and was stopped\n' % (p.name, self.timeout)
            with self.lock:
                self.running.discard(child)
        p.seconds = time.time() - t
        enc = os.environ.get('PYTHONIOENCODING', '').split(':')[0] or locale.getpreferredencoding(False)
        with open(log, 'rb') as f:
            p.out = f.read().decode(enc, 'replace').replace('\r\n', '\n') + note
        if value and code == 0:
            try:
                with open(value, 'rb') as f:
                    p.value = pickle.load(f)
                if p.value is None:
                    raise EOFError
            except (OSError, EOFError, pickle.PickleError):
                code = 1
                p.out += 'FAIL sidecheck: %s ended without giving its result\n' % p.name
        if code == 0 and not p.result and not p.out.strip():
            code = 1
            p.out = 'FAIL sidecheck: %s printed nothing\n' % p.name
        p.code = code

    # ------------------------------------------------------------------------------- collecting
    def _take(self, p):
        t = time.time()
        self.wanted = p
        while not p.done.wait(0.2):
            if not any(x.is_alive() for x in self.threads) and not p.done.is_set():
                p.code, p.out = 1, 'FAIL sidecheck: %s was never run\n' % p.name
                p.done.set()
        self.wanted = None
        self.waited += time.time() - t
        p.taken = True
        return p

    def run(self, argv, **kw):
        """subprocess.run(argv, **kw), its output printed whole here unless capture_output."""
        if _key(argv) in self.splits:
            parts, summary = self.splits.pop(_key(argv))
            codes = [self.run(part).returncode for part in parts]
            code = next((c for c in codes if c), 0)
            _show(summary % ('FAIL' if code else 'PASS'))
            return subprocess.CompletedProcess(argv, code)
        p = self.pieces.get(_key(argv))
        if p is None or p.taken:
            return subprocess.run(argv, **kw)
        self._take(p)
        if kw.get('capture_output'):
            return subprocess.CompletedProcess(argv, p.code, p.out, '')
        _show(p.out)
        return subprocess.CompletedProcess(argv, p.code)

    def call(self, fn):
        """fn(), run in its own process when it was named; an exception there is raised here."""
        p = self.pieces.get(('--call', fn.__module__, fn.__name__))
        if p is None or p.taken:
            return fn()
        self._take(p)
        _show(p.out)
        if p.code:
            raise RuntimeError('%s failed in its own process (exit %s), see above' % (p.name, p.code))
        return p.value

    def close(self):
        """-> failures: named pieces nobody asked for (their output is printed, nothing is lost)."""
        bad = []
        for p in self.pieces.values():
            if not p.taken:
                self._take(p)
                _show(p.out)
                bad.append('%s ran but its result was never read (exit %s)' % (p.name, p.code))
        for b in bad:
            _show('FAIL sidecheck: %s' % b)
        self.stop()
        return bad

    def stop(self):
        with self.lock:
            self.closed, live = True, list(self.running)
        for child in live:
            _kill(child)
        if self.tmp:
            shutil.rmtree(self.tmp, ignore_errors=True)
            self.tmp = None

    def times(self):
        return [(p.seconds, p.name) for p in self.pieces.values()]


# ------------------------------------------------------------------------------------- what selftest runs side by side
# The slowest first: this is the start order only, the report order is selftest's. A check not named here runs inside
# selftest as before; the time table at the end of the run shows when one has grown slow enough to be named.
LONGEST_FIRST = ('nexclash.designcheck.selfcheck()', 'sidecheck.sdsave_check()', 'runner.py --selfcheck --part core',
                 'runner.py --selfcheck --part divergence', 'nexclash.hooklib.selfcheck()', 'nexclash.figkit.selfcheck()',
                 'nexclash.survey.selfcheck()', 'nexclash.discover.selfcheck()', 'nexclash.records.selfcheck()')
# (CI run of 2027-01-02, seconds: 514 502 496 394 165 124 115 94 88. The run ends sooner when none of the long ones starts late.)
CALLS_FIRST = (('nexclash.survey', 'selfcheck'),)
CALLS_NEXT = (('sidecheck', 'sdsave_check'), ('sidecheck', 'sdhw_check'), ('nexclash.hooklib', 'selfcheck'), ('nexclash.screentext', 'selfcheck'),
              ('nexclash.figkit', 'selfcheck'), ('nexclash.discover', 'selfcheck'),
              ('nexclash.designcheck', 'selfcheck'), ('nexclash.records', 'selfcheck'), ('nexclash.liveness', 'selfcheck'),
              ('nexclash.standcheck', 'selfcheck'), ('nexclash.ymtune', 'selfcheck'))
CALLS_LATER = (('nexclash.jnext', 'selfcheck'), ('nexclash.tapeclass', 'selfcheck'), ('nexclash.tape2snap', 'selfcheck'),
               ('nexclash.formats', 'selfcheck'), ('nexclash.search', 'selfcheck'), ('nexclash.nxbreader', 'selfcheck'),
               ('nexclash.dma_check', 'selfcheck'), ('nexclash.hookdiff', 'selfcheck'),
               ('nexclash.dma_simcheck', 'selfcheck'),
               ('nexclash.looppace', 'selfcheck'), ('nexclash.playstate', 'selfcheck'), ('nexclash.designsim', 'selfcheck'), ('nexclash.saveblocks', 'selfcheck'), ('nexclash.rom48', 'selfcheck'), ('nexclash.startshift', 'selfcheck'), ('nexclash.longrec', 'selfcheck'), ('deadcheck', 'selfcheck'), ('nexclash.laterparts', 'selfcheck'))


def toolkit(src=''):
    """-> the started Side of `selftest.py --tools` / `--tools-ci` (src: the reference folder, or '')."""
    tool = lambda name, *a: [sys.executable, os.path.join(ROOT, 'tools', name + '.py')] + list(a)
    mod = lambda name, *a: [sys.executable, '-m', 'nexclash.' + name] + list(a)
    sys.path[0:0] = [ROOT, os.path.join(ROOT, 'tools')]
    import runner
    from nexclash import nxcout
    try:
        nxcout.zx0_dir()          # built into one shared cache on a fresh machine: once here, before pieces can collide
    except (RuntimeError, OSError):
        pass                      # the .nxc checks report it
    s = Side()
    for m, f in CALLS_FIRST:
        s.add_call(m, f)
    # the survey and the player's key effects are also two of the runner's parts: run once, at selftest's own lines
    shared = ('survey', 'discover')
    s.add_split(tool('runner', '--selfcheck'), [tool('runner', '--selfcheck', '--part', p) for p in runner.SELFCHECK_PARTS
                                                if p not in shared], 'runner selfcheck: %s')
    for m, f in CALLS_NEXT:
        s.add_call(m, f)
    s.add(tool('workflow_check'))
    for name in ('group_merge', 'nxc_release', 'ownfiles', 'release_check', 'stage_close', 'stoplog'):
        s.add(tool(name, '--selfcheck'))
    for m, f in CALLS_LATER:
        s.add_call(m, f)
    s.add(tool('gen_sites', '--selfcheck', *(['--reference', src] if src else [])))
    s.add([sys.executable, '-W', 'ignore', os.path.join(ROOT, 'tools', 'merge_safety_check.py')])
    s.add(mod('loopcheck', '--selfcheck'), cwd=ROOT)
    s.add(mod('loopcheck', 'rules'), cwd=ROOT)
    s.add(mod('handback', '--selfcheck'), cwd=ROOT)
    for name in ('tiercheck', 'prepush', 'depcheck', 'export_ingredients', 'marks', 'speedtest', 'playtest',
                 'asm2profile', 'dmalint', 'sidecheck', 'alphacheck'):
        s.add(tool(name, '--selfcheck'))
    s.add(tool('marks', 'list', '--counts'))
    s.add(tool('stagecheck', '--selfcheck'))
    s.add(tool('stagecheck'))
    names = [p.name for p in s.queue]
    assert all(n in names for n in LONGEST_FIRST), 'sidecheck: LONGEST_FIRST names no piece: %s' % (set(LONGEST_FIRST) - set(names))
    s.queue = longest_first(s.queue)
    global CURRENT
    CURRENT = s
    return s.start()


def longest_first(queue, names=LONGEST_FIRST):
    """The start order: the named pieces first, in that order, the others as they were added."""
    return sorted(queue, key=lambda p: names.index(p.name) if p.name in names else len(names))


def sdsave_check():
    """selftest's SD save check, first of two independent parts: the module on the Next model."""
    from nexclash import sdsave
    return sdsave.selfcheck(quiet=True)


def sdhw_check():
    """The second: the hardware test program."""
    from nexclash import sdsave
    with tempfile.TemporaryDirectory() as d:
        return sdsave.hwtest(d, quiet=True)


def _show(text):
    if text:
        sys.stdout.write(text if text.endswith('\n') else text + '\n')
        sys.stdout.flush()


# ------------------------------------------------------------------------------------- the time table
class Clock:
    """Times what runs in the calling process: the seconds between its verdict lines, less the time it waited for a
    piece. So a new slow check shows in the table although nobody named it."""
    def __init__(self, out, side=lambda: None):
        self.out, self.side, self.buf, self.last, self.waited, self.rows = out, side, '', time.time(), 0.0, []

    def write(self, s):
        self.buf += s
        while '\n' in self.buf:
            line, self.buf = self.buf.split('\n', 1)
            if line.startswith(('OK ', 'FAIL ', 'NOTE ')) or 'selfcheck:' in line:
                now, waited = time.time(), getattr(self.side(), 'waited', 0.0)
                self.rows.append((max(0.0, now - self.last - max(0.0, waited - self.waited)), line[:90]))
                self.last, self.waited = now, waited
        return self.out.write(s)

    def __getattr__(self, name):
        return getattr(self.out, name)


def table(side, clock, total):
    rows = [(s, 'own process  ' + n) for s, n in (side.times() if side else [])]
    rows += [(s, 'in selftest  ' + n) for s, n in clock.rows]
    print('TIMES: %.0f s in all, %d piece(s) at a time beside selftest; the slowest ten:' % (total, side.n if side else 0))
    for s, n in sorted(rows, reverse=True)[:10]:
        print('TIMES: %6.1f s  %s' % (s, n))


def timed(check):
    """check() with the lines it prints timed; its pieces are stopped and the slowest ten printed when it ends."""
    def run():
        global CURRENT
        CURRENT, t, out = None, time.time(), sys.stdout
        clock = sys.stdout = Clock(out, lambda: CURRENT)
        try:
            return check()
        finally:
            sys.stdout = out
            if CURRENT:
                CURRENT.stop()
            table(CURRENT, clock, time.time() - t)
    return run


# ------------------------------------------------------------------------------------- the child and the self-check
def _child(module, func, out):
    sys.path[0:1] = [ROOT, os.path.join(ROOT, 'tools')]
    value = getattr(importlib.import_module(module), func)()
    with open(out, 'wb') as f:
        pickle.dump(value, f)
    return 0


def _planted_value():
    print('a line from the call')
    return [('name', ['one']), ('other', [])]


def _planted_nothing():
    return None


def _planted_raise():
    raise KeyError('planted')


def selfcheck():
    bad = []
    want = lambda ok, why: None if ok else bad.append(why)
    made = [Piece(n, n, [], None) for n in ('a', 'b', 'c', 'd')]
    want([p.name for p in longest_first(made, ('c', 'b'))] == ['c', 'b', 'a', 'd'], 'the start order is not the longest first')
    py = lambda code: [sys.executable, '-c', code]
    ok_ = py('print("fine")')
    fail = py('import sys; print("planted"); print("to stderr", file=sys.stderr, flush=True); sys.exit(3)')
    crash, died = py('raise RuntimeError("planted crash")'), py('import os; os._exit(70)')
    hang = py('import time; print("before the hang", flush=True); time.sleep(120)')
    slow, forgotten = py('import time; time.sleep(1); print("slow")'), py('print("nobody reads me")')
    silent = py('pass')
    where = 'import tempfile; open(tempfile.gettempdir() + "/same_name", "x"); print(tempfile.gettempdir())'

    def named(name):                                # a function as `call` sees it, in the child's module name
        f = lambda: None
        f.__module__, f.__name__ = 'sidecheck', name
        return f
    saved, sys.stdout = sys.stdout, io.StringIO()
    try:
        for n in (1, 4):
            s = Side(n, timeout=60)
            for argv in (slow, ok_, fail, crash, died, forgotten):
                s.add(argv)
            s.add_call('sidecheck', '_planted_value')
            s.add_call('sidecheck', '_planted_raise')
            s.start()
            at = sys.stdout.tell()
            codes = [s.run(a).returncode for a in (slow, ok_, fail, crash, died)]
            text = sys.stdout.getvalue()[at:]
            want(codes[:3] == [0, 0, 3] and codes[3] not in (0, None) and codes[4] == 70, 'N=%d exit codes: %s' % (n, codes))
            order = [text.find(x) for x in ('slow', 'fine', 'planted', 'to stderr', 'planted crash')]
            want(-1 not in order and order == sorted(order), 'N=%d output not whole and in the order asked: %s' % (n, order))
            want(s.call(named('_planted_value')) == [('name', ['one']), ('other', [])] and 'a line from the call' in sys.stdout.getvalue(),
                 'N=%d the value or the output of a call is not handed back' % n)
            try:
                s.call(named('_planted_raise'))
                bad.append('N=%d a call that raised went through' % n)
            except RuntimeError:
                want('KeyError' in sys.stdout.getvalue(), 'N=%d a raising call shows no traceback' % n)
            left = s.close()
            want(len(left) == 1 and 'never read' in left[0] and 'nobody reads me' in sys.stdout.getvalue(),
                 'N=%d a piece nobody asked for is not a failure: %s' % (n, left))
        s = Side(2)
        s.add_split(py('whole'), [ok_, fail], 'the whole: %s')
        s.start()
        at = sys.stdout.tell()
        code = s.run(py('whole')).returncode
        text = sys.stdout.getvalue()[at:]
        want(code == 3 and 'fine' in text and 'the whole: FAIL' in text and not s.close(), 'a split command does not fail with its failing part')
        s = Side(2)
        a, b, c = s.add(py(where)), s.add(py(where + ' ')), s.add(silent)
        s.add_call('sidecheck', '_planted_nothing')
        s.start()
        one, two = s.run(a.argv, capture_output=True), s.run(b.argv, capture_output=True)
        want(one.returncode == 0 and two.returncode == 0 and one.stdout != two.stdout,
             'two pieces share a temporary folder: %r %r' % (one.stdout, two.stdout))
        r = s.run(silent, capture_output=True)
        want(r.returncode and 'printed nothing' in r.stdout, 'a piece that printed nothing passed')
        try:
            s.call(named('_planted_nothing'))
            bad.append('a call that gave no result went through')
        except RuntimeError:
            want('without giving its result' in sys.stdout.getvalue(), 'a call with no result says nothing')
        s.close()
        s = Side(4)
        for i in range(8):
            s.add(py('import time; time.sleep(0.5); print(%d)' % i))
        s.start()
        most = 0
        while s.queue:
            most = max(most, s.busy)
            time.sleep(0.05)
        want(most == 3, '4 places: %d pieces ran beside a working caller, want 3' % most)
        s.close()
        s = Side(2, timeout=5)
        s.add(hang)
        s.start()
        t = time.time()
        r = s.run(hang, capture_output=True)
        want(r.returncode and 'was stopped' in r.stdout and 'before the hang' in r.stdout and time.time() - t < 60,
             'a hanging piece is not stopped and failed: %s %r' % (r.returncode, r.stdout))
        want(not s.close(), 'a collected piece reported as never read')
        s = Side(1)
        s.add(ok_)
        s.queue.clear()                             # planted: the piece is named but never run
        s.start()
        r = s.run(ok_, capture_output=True)
        want(r.returncode and 'never run' in r.stdout, 'a piece that never ran passed')
        s.close()
        s = Side(1)
        s.start()
        want(s.run(py('raise SystemExit(5)')).returncode == 5 and s.call(_planted_value), 'an unnamed piece is not run on the spot')
        s.close()
        keep = os.environ.pop(WORKERS, None)
        try:
            cores = os.cpu_count() or 1
            want(workers() == min(4, cores), 'default workers: %d' % workers())
            os.environ[WORKERS] = '1'
            want(workers() == 1, '$%s not taken' % WORKERS)
            os.environ[WORKERS] = str(cores + 7)
            want(workers() == cores, 'more places than cores: %d' % workers())
        finally:
            os.environ.pop(WORKERS, None)
            if keep is not None:
                os.environ[WORKERS] = keep
        c = Clock(io.StringIO())
        c.write('OK   planted line\nplain\n')
        want(len(c.rows) == 1, 'the clock times %d lines, want 1' % len(c.rows))
    finally:
        sys.stdout = saved
    for b in bad:
        print('FAIL sidecheck selfcheck: %s' % b)
    print('sidecheck selfcheck: %s' % ('OK' if not bad else 'FAILED'))
    return 1 if bad else 0


if __name__ == '__main__':
    if sys.argv[1:2] == ['--call']:
        sys.exit(_child(*sys.argv[2:5]))
    if sys.argv[1:] == ['--selfcheck']:
        sys.exit(selfcheck())
    sys.exit(__doc__)
