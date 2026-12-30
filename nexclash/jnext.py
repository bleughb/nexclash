"""Headless JNext for the play checks (`python -m nexclash.soak | pace | flicker | looksheet`; docs/CHECKS.md).

The checks run a build and the original in JNext 1.1.104 (`--headless --script`), drive them with the
same input, and read what JNext logs and saves: one line per event of interest, PNG pictures, .jns machine
snapshots (sprite attributes, patterns, palettes, the ULA screen). Nothing here knows a game: game facts
come from an input PROFILE (JSON, below) or the command line. Every check warns and never refuses.

Environment: the JNext binary from $NEXCLASH_JNEXT or PATH; an SD card image (NextZXOS, needed for every
load) from --card or $NEXCLASH_JNEXT_CARD, always opened read-only. HOME is set to a folder under the
check's output (or --jnext-home / $NEXCLASH_JNEXT_HOME), never the user's own: JNext keeps its settings and
the warm-start recording there, and a check must not touch the user's JNext windows or settings.

One emulator at a time across processes: with $NEXCLASH_JNEXT_LOCK naming a file, every launch takes that file
just before JNext starts and gives it back as soon as JNext exits (emulator_lock below; unset: no lock). It holds the
caller's pid and JNext's: a caller that is killed keeps the lock until its JNext has ended. Optional
$NEXCLASH_JNEXT_LOCK_WAIT: the most minutes to wait for it.

Frames: frame 0 is the program's start. A .nex starts on JNext's warm start, frame 500 (checked against the
log on every run: the START line); a .z80 / .sna / .szx at frame 0.

Profile (JSON; every key optional; frames from the program's start; keys as JNext names: a-z 0-9 space
enter sym+X caps+X left right up down, or the toolkit's (SYM, CAPS: jnext_key); Kempston as K:LEFT K:RIGHT K:UP K:DOWN K:FIRE
or J:<hex bits>):
  tap                     [[key, frames down, of every], ...] tapped from play_from on, over the other input
  start / start_orig      [[frame, key, frames held], ...] to reach play (the original's own if it differs)
  play_from / play_from_orig  frame random play begins
  dirs, fire, jump        key choices (a list in dirs = keys held together); p_fire, p_jump (0.35, 0.2)
  first                   keys held from play_from until the probe first runs (pace; a pass that runs only while a key is held)
  update_holds            optional [[zero-based update, [keys], duration], ...] for a scripted pace route
  hold_min, hold_max      frames (or updates) a random input is held (6, 40)
  restart, restart_every  [[key, frames], ...] pressed every N frames (game over -> new game; 600)
  probe                   address executed once per game update (pace, flicker), e.g. "0xA8ED"
  state                   addresses logged at every update (pace: lockstep check), e.g. ["0x6CB6"]
  reach                   some of the state addresses (position, score) the input must change, or pace says
                          "keys did not reach play"; required in a play profile kept in docs/profiles (doccheck)
  waits                   PC spans that are known waits ("0x8DD4-0x8DE0"; soak)
"""
import atexit
import hashlib
import json
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import zipfile

NEX_START = 500                     # JNext 1.1.104 warm start: a --load .nex starts at frame 500
GENERIC = {'name': 'generic', 'start': [[f, k, 4] for f, k in zip(range(100, 500, 25), ['space', 'enter', '0', '1', 's',
           'p', '5', 'K:FIRE', 'space', 'enter', '0', '1', 's', 'p', '5', 'K:FIRE'])],
           'play_from': 520, 'dirs': ['q', 'a', 'o', 'p', 'left', 'right', 'up', 'down', 'K:LEFT', 'K:RIGHT', 'K:UP',
                                      'K:DOWN', ['q', 'o'], ['q', 'p'], ['K:UP', 'K:LEFT'], ['K:UP', 'K:RIGHT']],
           'fire': ['space', 'm', '0', 'K:FIRE'], 'jump': [], 'restart': [['space', 4], ['enter', 4], ['0', 4], ['K:FIRE', 4]],
           'restart_every': 900}
KEMPSTON = {'RIGHT': 0x01, 'LEFT': 0x02, 'DOWN': 0x04, 'UP': 0x08, 'FIRE': 0x10}
PAPER = (32, 32, 288, 224)          # the 256 x 192 paper in JNext's 320 x 256 picture (PNGs are 2x: 640 x 512)


def md5(path):
    return hashlib.md5(open(path, 'rb').read()).hexdigest()


def load_profile(path):
    """A profile file, or the generic one (path None / 'generic')."""
    if not path or path == 'generic':
        return dict(GENERIC)
    p = json.load(open(path))
    p.setdefault('name', os.path.splitext(os.path.basename(path))[0])
    return p


def profile_problems(p):
    """A play profile (start keys and play_from) kept in the repository must name `reach` bytes, all in its `state`
    list: without them a pace run with keys the game never reads measures nothing (lesson
    scripted-keys-must-reach-game; tools/doccheck.py checks docs/profiles). -> [problem]; [] for other profiles."""
    if not (isinstance(p, dict) and isinstance(p.get('start'), list) and 'play_from' in p):
        return []
    state = {num(x) for x in p.get('state', [])}
    reach = [num(x) for x in p.get('reach', [])]
    if not reach:
        return ['no "reach" addresses (bytes such as position or score that the input must change)']
    return ['"reach" 0x%04X is not in "state"' % x for x in reach if x not in state]


def num(v):
    return v if isinstance(v, int) else int(str(v), 0)


def start_frame(prog):
    return NEX_START if prog.lower().endswith('.nex') else 0


def nex_pc(prog):
    """The .nex header's start PC (bytes 14-15), for the START line."""
    with open(prog, 'rb') as f:
        h = f.read(16)
    return h[14] | h[15] << 8 if h[:4] == b'Next' else None


# ---- input ------------------------------------------------------------------------------------------------
def schedule(prof, length, seed=1, orig=False, unit='frame'):
    """Random play after the start keys: [(t, keys, held)]. t / held in frames (unit 'frame') or game updates
    ('update', pace); the same profile, length and seed give the same list for every build."""
    if unit == 'update' and 'update_holds' in prof:
        # Same zero-based hold convention as the generated schedule. A zero
        # duration releases a key carried over from the frame-based start.
        return [(t, keys, held) for t, keys, held in prof['update_holds'] if t < length]
    rnd = random.Random(seed)
    t0 = 0 if unit == 'update' else prof.get('play_from_orig', prof.get('play_from', 0)) if orig else prof.get('play_from', 0)
    dirs, fire, jump = prof.get('dirs', []), prof.get('fire', []), prof.get('jump', [])
    restart, every = prof.get('restart', []), prof.get('restart_every', 600)
    out, t, nxt = [], t0, t0 + every
    while t < length:
        if restart and t >= nxt:
            for k, d in restart:
                out.append((t, [k], d))
                t += d + 4
            nxt = t + every
            continue
        held = rnd.randint(prof.get('hold_min', 6), prof.get('hold_max', 40))
        keys = []
        if dirs and rnd.random() < 0.85:
            d = rnd.choice(dirs)
            keys += d if isinstance(d, list) else [d]
        if fire and rnd.random() < prof.get('p_fire', 0.35):
            keys.append(rnd.choice(fire))
        if jump and rnd.random() < prof.get('p_jump', 0.2):
            keys.append(rnd.choice(jump))
        if keys:
            out.append((t, sorted(set(keys)), held))
        t += held + rnd.randint(0, 4)
    return out


# One key-name table for every pace path (A224): the simulator and the dry run take the toolkit's names (nexclash.simrun
# ROWS: CAPS SYM SPACE ENTER A-Z 0-9, Kempston K:*), the emulator meter JNext's. JNext has no bare `caps` / `sym` ("unknown
# key `sym`"): Caps Shift and Symbol Shift alone are matrix positions. Every key a script presses goes through jnext_key().
TOOLKIT_KEYS = {'CAPS': '0,0', 'SHIFT': '0,0', 'SYM': '7,1', 'SYMBOL': '7,1', 'SPACE': 'space', 'ENTER': 'enter'}
JNEXT_KEY = re.compile(r'^(?:[a-z0-9.,;:]|enter|return|space|up|down|left|right|(?:sym|caps)\+[a-z0-9.,;:]|[0-7],[0-4]'
                       r'|ext:[a-z]+)$')     # JNext's `press` names (its USAGE: --delayed-keypress KEY, row,col, ext:name)


def jnext_key(name):
    """A key name (the toolkit's, any case, or JNext's own) -> the name a JNext script presses; ValueError when JNext has no
    such key. Kempston K:<dir> / J:<hex bits> pass through (they become `joystick 1 N`)."""
    k = str(name).strip()
    u = k.upper()
    if u.startswith('K:'):
        if u[2:] not in KEMPSTON:
            raise ValueError('the emulator meter has no Kempston %r (K:%s)' % (k, ' K:'.join(KEMPSTON)))
        return u
    if u.startswith('J:'):
        int(k[2:], 16)
        return k
    j = TOOLKIT_KEYS.get(u, k.lower())
    if not JNEXT_KEY.match(j):
        raise ValueError('the emulator meter (JNext) cannot press %r: keys are a-z 0-9 SPACE ENTER CAPS SYM, sym+X / caps+X, '
                         'K:%s' % (k, ' K:'.join(KEMPSTON)))
    return j


def tap_check(keys):
    """Held keys with a tap among them (pacerun.held_keys): ValueError when a script cannot press them so (a tapped
    joystick key writes the whole joystick, so no other joystick key can be held beside it)."""
    pads = [k for k in keys if k.upper().startswith(('K:', 'J:'))]
    if len(pads) > 1 and any('/' in k for k in pads):
        raise ValueError('the emulator meter cannot tap a joystick key while another is held (%s)' % ', '.join(pads))


def _split(keys):
    j, kk = 0, []
    for k in keys:
        u = k.upper()
        if u.startswith('K:'):
            j |= KEMPSTON[u[2:]]
        elif u.startswith('J:'):
            j |= int(k[2:], 16)
        else:
            kk.append(jnext_key(k))
    return kk, j


def down(keys):
    kk, j = _split(keys)
    return ''.join('  press "%s"\n' % k for k in kk) + ('  joystick 1 %d\n' % j if j else '')


def up(keys):
    kk, j = _split(keys)
    return ''.join('  release "%s"\n' % k for k in kk) + ('  joystick 1 0\n' if j else '')


class Script:
    """A .jds script; frames are given from the program's start (`off` added)."""

    def __init__(self, off):
        self.off, self.vars, self.rules = off, [], []

    def var(self, name, v=0):
        self.vars.append('var %s = %d\n' % (name, v))

    def at(self, frame, body, when=None):
        self.rules.append('on frame %d%s do\n%send\n' % (frame + self.off, ' when %s' % when if when else '', body))

    def rule(self, text):
        self.rules.append(text if text.endswith('\n') else text + '\n')

    def hold(self, frame, keys, held, when=None):
        self.at(frame, down(keys), when)
        self.at(frame + held, up(keys), when)

    def start_keys(self, prof, orig=False, when=None):
        for f, k, d in prof.get('start_orig', prof.get('start', [])) if orig else prof.get('start', []):
            self.hold(f, [k], d, when)
        play = prof.get('play_from_orig', prof.get('play_from', 0)) if orig else prof.get('play_from', 0)
        for k, held, every in prof.get('tap', []):       # counted in frames from play_from, as the simulator's
            p = play + self.off
            for at, body in ((0, down([k])), (held, up([k]))):
                self.rule('on frame when FRAME >= %d and (FRAME - %d) %% %d == %d%s do\n%send\n' % (
                    p + at, p, every, at, ' and %s' % when if when else '', body))

    def frame_input(self, sched, when=None):
        for t, keys, held in sched:
            self.hold(t, keys, held, when)

    def update_input(self, sched, probe, counter='u', guard=''):
        """Input keyed to game updates: two builds of different pace see the same keys at the same update."""
        when = guard + ' and' if guard else ' when'
        for t, keys, held in sched:
            self.rule('on execute %d%s %s == %d do\n%send\n' % (probe, when, counter, t + 1, down(keys)))
            self.rule('on execute %d%s %s == %d do\n%send\n' % (probe, when, counter, t + 1 + held, up(keys)))

    def start_line(self, prog):
        pc = nex_pc(prog)
        if pc is not None:
            self.rule('on execute %d once do\n  log "START F=${FRAME}"\nend\n' % pc)

    def exit_at(self, frame):
        self.at(frame + 3, '  exit 0\n')

    def text(self):
        return ''.join(self.vars) + ''.join(self.rules)


# The game's interrupt routine, as the CPU takes it: the IM 1 vector or the word at the IM 2 vector (bus 0xFF), its JR / JP steps
# followed; logged when it changes (irqcause.handlers() reads it back). Its executions are counted by entry_rules(), so that a hook that
# takes a held-off interrupt later, by entering the routine itself, shows.
_HOP = ('  if mem[h] == 0x18 then\n    set h = (h + 2 + mem[(h + 1) & 0xFFFF] - ((mem[(h + 1) & 0xFFFF] >> 7) << 8)) & 0xFFFF\n  end\n'
        '  if mem[h] == 0xC3 then\n    set h = mem[(h + 1) & 0xFFFF] | (mem[(h + 2) & 0xFFFF] << 8)\n  end\n')
VECTOR = ('var nh = 0\nvar h = 0\nvar hv = -1\n'
          'on interrupt do\n  set h = 56\n  if IM == 2 then\n    set h = mem[(I << 8) | 255] | (mem[((I << 8) + 256) & 0xFFFF] << 8)\n  end\n'
          + _HOP + _HOP + '  if h != hv then\n    set hv = h\n    log "VEC V=${hv}"\n  end\nend\n')
SCENE_AT = tuple(0x5800 + (131 * i + 5) % 768 for i in range(48)) + tuple(0x4000 + (977 * i + 33) % 6144 for i in range(48))
SCENE = ''.join(' G%d=${mem[%d]}' % (i, a) for i, a in enumerate(SCENE_AT))     # screen bytes: are two runs in one scene?

COUNTERS = ('var nint = 0\nvar nay = 0\nvar nbp = 0\nvar t28 = 0\nvar ts = 0\nvar ndi = 0\nvar li = 0\nvar mg = 0\n'
            'on interrupt do\n  set nint = nint + 1\n  if li != 0 and CYCLE - li > mg then\n    set mg = CYCLE - li\n  end\n'
            '  set li = CYCLE\nend\n'
            'on io_write mask 0xC002 value 0x8000 do\n  set nay = nay + 1\nend\n'
            'on io_write 0xFE do\n  set nbp = nbp + 1\nend\n'
            'on nextreg 7 do\n  if VALUE != 0 and ts == 0 then\n    set ts = CYCLE\n  end\n'
            '  if VALUE == 0 and ts != 0 then\n    set t28 = t28 + (CYCLE - ts)\n    set ts = 0\n  end\nend\n')


def counters(di_lines=()):
    """Running totals: interrupts taken, AY data writes (port 0xBFFD), port 0xFE writes, master cycles spent
    with NR 7 non-zero (hook time: every engine switches to 28 MHz on hook entry), samples of IFF1 = 0
    at the given scanlines (time with interrupts held off) and the longest gap between two interrupts taken
    (MG, master cycles; a caller resets mg to window it)."""
    s = VECTOR + COUNTERS
    for ln in di_lines:
        s += 'on scanline %d do\n  if IFF1 == 0 then\n    set ndi = ndi + 1\n  end\nend\n' % ln
    return s


CNT = 'INT=${nint} NH=${nh} AY=${nay} BP=${nbp} T28=${t28} DI=${ndi} MG=${mg}'


def entry_rules(addrs):
    """Count the executions of these interrupt routines in `nh` (one in the ROM: only while the ROM is paged)."""
    return ''.join('on execute %d%s do\n  set nh = nh + 1\nend\n' % (a, ' when mmu[0] == 0xFF' if a < 0x4000 else '') for a in addrs)


# ---- running -----------------------------------------------------------------------------------------------
def binary():
    b = os.environ.get('NEXCLASH_JNEXT') or shutil.which('jnext')
    if not b:
        raise SystemExit('JNext not found: put jnext on PATH or set NEXCLASH_JNEXT (docs/CHECKS.md)')
    return b


def card(path=None):
    c = path or os.environ.get('NEXCLASH_JNEXT_CARD')
    if not c or not os.path.isfile(c):
        raise SystemExit('no SD card image: --card CARD.img or NEXCLASH_JNEXT_CARD (NextZXOS card; opened read-only)')
    return os.path.abspath(c)


# ---- one emulator at a time ($NEXCLASH_JNEXT_LOCK) --------------------------------------------------------
# Helpers that share one machine once held a lock by hand around a whole check, verifies that never start the
# emulator included: 9 to 150 minutes of waiting per game, and a forgotten lock stayed. Here the lock is held only
# while the emulator process runs. The file is made with O_CREAT|O_EXCL (atomic on Windows too). Its lines:
#   PID HOST START-TIME PURPOSE     the caller (the only line of an older toolkit's lock)
#   holder BORN                     when that process was created (_process), so a pid used again is not taken for it
#   emulator PID BORN               added as soon as the emulator has started
#   done                            the caller let go while its emulator still ran
# The lock is stale only when the caller AND its emulator are gone: a caller that was killed leaves JNext running with
# the card image open. A caller gone without an emulator line may have been killed between starting JNext and writing
# its pid: such a lock stands START_GRACE seconds. A stale one is broken under a second O_EXCL file (PATH.break) so two
# waiters cannot both break it and then both hold it. Nothing here ends a process: an emulator left alone ends at its
# own frame limit.
_HELD = {}                                  # path -> our own text (released at exit if a caller never waited)
_HELD_GUARD = threading.Lock()
START_GRACE = 600.0


def _process(pid):
    """None when no process has this pid on this host (or it has ended), else its creation time as one word; '-' when
    that cannot be read."""
    if os.name == 'nt':                     # os.kill(pid, 0) would end the process on Windows
        import ctypes
        k = ctypes.WinDLL('kernel32', use_last_error=True)
        k.OpenProcess.restype = ctypes.c_void_p
        h = k.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return '-' if ctypes.get_last_error() == 5 else None          # access denied: it exists
        h = ctypes.c_void_p(h)
        try:
            code = ctypes.c_ulong()
            if k.GetExitCodeProcess(h, ctypes.byref(code)) and code.value != 259:       # STILL_ACTIVE
                return None
            t = [ctypes.c_ulonglong() for _ in range(4)]
            return str(t[0].value) if k.GetProcessTimes(h, *[ctypes.byref(x) for x in t]) else '-'
        finally:
            k.CloseHandle(h)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return None
    except PermissionError:
        pass
    try:
        with open('/proc/%d/stat' % pid) as f:
            st = f.read().rpartition(')')[2].split()       # the name before it may hold spaces
        return None if st[0] in 'ZX' else st[19]            # a zombie has ended; field 22: start time
    except (OSError, IndexError):
        pass
    try:                                    # no /proc (macOS)
        out = subprocess.run(['ps', '-o', 'stat=,lstart=', '-p', str(pid)], capture_output=True, text=True,
                             timeout=10).stdout.split()
    except (OSError, subprocess.SubprocessError):
        return '-'
    if not out:
        return '-'
    return None if out[0].startswith('Z') else '_'.join(out[1:]) or '-'


def _runs(pid, born='-'):
    """The process recorded as pid + creation time still runs (a pid taken by a later process does not count; an
    unknown creation time counts as the same)."""
    now = _process(pid)
    return now is not None and ('-' in (now, born) or now == born)


def _read(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return None


def _parse(text):
    """Lock text -> dict(pid, host, born, emulator (pid, born) or None, done, new), or None when unreadable."""
    ls = (text or '').splitlines()
    f = ls[0].split() if ls else []
    if len(f) < 3 or not f[0].isdigit():
        return None
    d = dict(pid=int(f[0]), host=f[1], born='-', emulator=None, done=False, new=False)
    for ln in ls[1:]:
        w = ln.split()
        if w[:1] == ['holder'] and len(w) == 2:
            d['born'], d['new'] = w[1], True
        elif w[:1] == ['emulator'] and len(w) == 3 and w[1].isdigit():
            d['emulator'] = int(w[1]), w[2]
        elif w == ['done']:
            d['done'] = True
    return d


def _state(text, path):
    """(stale, note): stale = the caller and its emulator are gone, or an empty / unreadable file older than a minute (a
    writer that died between making the file and writing it); note = why a lock without its caller still stands."""
    d = _parse(text)
    try:
        age = time.time() - os.path.getmtime(path)
    except OSError:
        return False, ''
    if d is None:
        return age > 60, ''
    if d['host'] != socket.gethostname():
        return False, ''
    if not d['done'] and _runs(d['pid'], d['born']):
        return False, ''
    if d['emulator']:
        if _runs(*d['emulator']):
            return False, ', which is gone; its emulator (pid %d) still runs' % d['emulator'][0]
        return True, ''
    if d['new'] and not d['done'] and age <= START_GRACE:
        return False, ', which is gone; its emulator may have started (the lock stands %.0f min)' % (START_GRACE / 60)
    return True, ''                         # an older toolkit's lock names no emulator: its pid is all there is


def _who(text):
    return ((text or '').splitlines() or [''])[0].strip()


def _try_create(path, line):
    for i in range(40):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            break
        except FileExistsError:
            return False
        except PermissionError:             # Windows: a file just removed that another process still has open
            if os.name != 'nt' or i == 39:
                raise
            time.sleep(0.05)
    with os.fdopen(fd, 'w') as f:
        f.write(line)
    return True


def _remove(path):
    """Remove a lock file; True when it is gone. Windows refuses while a waiter is reading it: try again."""
    for _ in range(40):
        try:
            os.remove(path)
            return True
        except FileNotFoundError:
            return True
        except OSError:
            time.sleep(0.05)
    return False


def _add(path, line, text):
    """Append one line to our own lock file (never another holder's; the file is never absent or half written)."""
    if not (_read(path) or '').startswith(line):
        return False
    try:
        with open(path, 'r+') as f:
            f.seek(0, os.SEEK_END)
            f.write(text)
        return True
    except OSError:
        return False


def _break(path, seen, say):
    """Remove a stale lock if it still holds the text seen; only one waiter at a time may do this."""
    brk = path + '.break'
    if not _try_create(brk, '%d %s' % (os.getpid(), socket.gethostname())):
        try:                                # a breaker that died mid-break
            if time.time() - os.path.getmtime(brk) > 30:
                os.remove(brk)
        except OSError:
            pass
        return
    try:
        if _read(path) == seen and _remove(path):
            say('emulator lock %s: broke a stale lock (%s): no process it names still runs here' % (
                path, _who(seen) or 'empty'))
    finally:
        _remove(brk)


def acquire_lock(path, purpose, max_wait=None, poll=1.0, every=60.0, say=None):
    """Take the lock file at path -> our text. Waits, with a line every `every` seconds that names the holder.
    max_wait (seconds; None = for ever): SystemExit when reached."""
    say = say or (lambda m: print(m, file=sys.stderr, flush=True))
    path = os.path.abspath(path)
    line = '%d %s %s %s\nholder %s\n' % (os.getpid(), socket.gethostname(), time.strftime('%Y-%m-%dT%H:%M:%S'),
                                         ' '.join(str(purpose).split()) or 'jnext', _process(os.getpid()) or '-')
    t0 = time.time()
    told = t0
    while True:
        if _try_create(path, line):
            with _HELD_GUARD:
                _HELD[path] = line
            return line
        seen = _read(path)
        stale, note = _state(seen, path) if seen is not None else (False, '')
        if stale:
            _break(path, seen, say)
            if _read(path) != seen:
                continue                    # gone, or another's by now: try at once
        now = time.time()
        if max_wait is not None and now - t0 >= max_wait:
            raise SystemExit('emulator lock %s: still held by "%s"%s after %.0f min (the most set by '
                             '$NEXCLASH_JNEXT_LOCK_WAIT); not started: %s' % (
                                 path, _who(seen), note, (now - t0) / 60, purpose))
        if now - told >= every:
            told = now
            say('emulator lock %s: waiting %.0f min for "%s"%s' % (path, (now - t0) / 60, _who(seen), note))
        time.sleep(poll)


def record_emulator(path, line, pid):
    """Write the started emulator's pid into our lock: from now on the lock stands until that process is gone too."""
    if not _add(os.path.abspath(path), line, 'emulator %d %s\n' % (pid, _process(pid) or '-')):
        print('emulator lock %s: could not record the emulator (pid %d)' % (path, pid), file=sys.stderr, flush=True)


def release_lock(path, line):
    """Give our lock back (never another holder's). While its emulator still runs (a caller that ends without waiting for
    it) the file stays, marked done: the next waiter breaks it when the emulator has gone."""
    path = os.path.abspath(path)
    with _HELD_GUARD:
        if _HELD.get(path) != line:
            return
        del _HELD[path]
    text = _read(path) or ''
    if not text.startswith(line):
        return
    emu = _parse(text)['emulator']
    if (emu and _runs(*emu)) or not _remove(path):
        _add(path, line, 'done\n')


def _release_all():
    for path, line in list(_HELD.items()):
        release_lock(path, line)


atexit.register(_release_all)               # a caller that never waited still lets go at exit


class emulator_lock:
    """`with emulator_lock(purpose):` around starting AND waiting for one emulator process. No-op without
    $NEXCLASH_JNEXT_LOCK."""

    def __init__(self, purpose, path=None, max_wait=None):
        self.path = path or os.environ.get('NEXCLASH_JNEXT_LOCK') or None
        w = os.environ.get('NEXCLASH_JNEXT_LOCK_WAIT')
        self.max_wait = max_wait if max_wait is not None else (float(w) * 60 if w else None)
        self.purpose, self.line = purpose, None

    def __enter__(self):
        if self.path:
            self.line = acquire_lock(self.path, self.purpose, self.max_wait)
        return self

    def started(self, pid):
        """The emulator has started: call this at once, so that the lock outlives a caller that is killed."""
        if self.line:
            record_emulator(self.path, self.line, pid)

    def release(self):
        if self.line:
            release_lock(self.path, self.line)
            self.line = None

    def __exit__(self, *exc):
        self.release()


class _LockedPopen(subprocess.Popen):
    """A Popen that writes its pid into the emulator lock, and gives the lock back once the process has exited (wait /
    poll), or if it never started."""

    def __init__(self, cmd, lock, **kw):
        self._emulock = lock
        try:
            super().__init__(cmd, **kw)
        except BaseException:
            lock.release()
            raise
        lock.started(self.pid)

    def _done(self):
        if self.returncode is not None:
            self._emulock.release()

    def wait(self, timeout=None):
        try:
            return super().wait(timeout)
        finally:
            self._done()

    def poll(self):
        try:
            return super().poll()
        finally:
            self._done()


def run_locked(purpose, cmd, timeout=None, **kw):
    """subprocess.run for one emulator, under the lock -> its return code; our own child is ended on a timeout."""
    p = _LockedPopen(cmd, emulator_lock(purpose).__enter__(), **kw)
    try:
        return p.wait(timeout)
    except BaseException:
        p.kill()
        p.wait()
        raise


def launch(prog, script, d, frames, card_img, home=None, extra=()):
    """Start one headless run in folder d (run.jds, run.log); returns the Popen. frames = from the start."""
    os.makedirs(d, exist_ok=True)
    home = os.path.abspath(home or os.environ.get('NEXCLASH_JNEXT_HOME') or os.path.join(d, '..', '.jnext_home'))
    os.makedirs(home, exist_ok=True)
    tmp = os.path.join(home, 'tmp')
    os.makedirs(tmp, exist_ok=True)
    open(os.path.join(d, 'run.jds'), 'w').write(script)
    cmd = [binary(), '--headless', '--silent', '--sdcard', card_img, '--sdcard-readonly', '--load', os.path.abspath(prog),
           '--script', 'run.jds', '--delayed-automatic-exit-frames', str(frames + start_frame(prog) + 400),
           '--log-file', 'run.log'] + list(extra)
    env = dict(os.environ, HOME=home, TMPDIR=tmp)
    lock = emulator_lock('jnext %s' % os.path.basename(prog)).__enter__()     # held until the process exits
    return _LockedPopen(cmd, lock, cwd=d, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL)


def run_all(jobs, timeout=7200):
    """jobs: [(prog, script, d, frames, card, home[, more arguments])] run one after the other -> [return codes]. Never at once: every
    run opens the SD card image, and JNext 1.4 refuses an image another jnext has open, even read-only, so a second
    run started beside the first never ran (the pace meter's build run)."""
    out = []
    for j in jobs:
        p = launch(*j)
        try:
            out.append(p.wait(timeout=timeout))
        except subprocess.TimeoutExpired:
            p.kill()                        # our own child, by PID
            p.wait()
            out.append('timeout')
    return out


LINE = re.compile(r'\] (\w+) ((?:\w+=-?\d+ ?)+)\s*\[client')


def records(log, tags=None):
    """Script log lines `TAG k=v ...` (decimal values) -> [(tag, {k: v})], in order."""
    out = []
    for ln in open(log, errors='replace'):
        m = LINE.search(ln)
        if m and (tags is None or m.group(1) in tags):
            out.append((m.group(1), {k: int(v) for k, v in (kv.split('=') for kv in m.group(2).split())}))
    return out


def unwrap(rows, keys=('C', 'T28')):
    """JNext script arithmetic is 32-bit signed: CYCLE (the 28 MHz clock) wraps after about 76 s. Rows in
    order -> the same rows with those counters made monotonic."""
    for k in keys:
        add, last = 0, None
        for r in rows:
            if k not in r:
                continue
            v = r[k] + add
            if last is not None and v < last - (1 << 30):
                add += 1 << 32
                v += 1 << 32
            r[k] = last = v
    return rows


def check_start(log, prog):
    """'' or a warning: the .nex did not start at the frame the schedule assumed."""
    st = [r['F'] for t, r in records(log, ('START',))]
    if prog.lower().endswith('.nex') and st and st[0] != NEX_START:
        return 'WARNING: %s started at frame %d, not %d: inputs are offset' % (os.path.basename(prog), st[0], NEX_START)
    return ''


def errors(log):
    return [ln.strip()[:160] for ln in open(log, errors='replace') if '[error]' in ln][:5]


# ---- machine state (.jns) ---------------------------------------------------------------------------------
from .coloursheet import rgb333     # one definition (the Dizzy 1 sheet uses it too)


def bulk():
    """tools/bulkmode.py: its Layer 2 reader, screen comparison and figure parts are used here, not written a second time."""
    d = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools')
    if d not in sys.path:
        sys.path.append(d)
    import bulkmode
    return bulkmode


NEXT_RAM = 0x40000                      # mem/ram.bin of the Next model: 8K page 0 starts here (below: ROMs, DivMMC); other models: at 0


def layer2_of(l2, pal, ram):
    """A snapshot's Layer 2 state (state/layer2.json, state/palette.json, the Next model's RAM) -> tools/bulkmode.py Layer2Layer: {(x, y): rgb} of the
    pixels on show over the paper, empty while Layer 2 is off."""
    bank = l2['active_bank']
    at = lambda k: NEXT_RAM + k * 8192
    st = {'nr': {0x12: bank, 0x14: pal.get('global_transparency', 0xE3), 0x16: l2['scroll_x'], 0x17: l2['scroll_y'],
                 0x70: l2['resolution'] << 4 | l2['palette_offset']}, 'ports': {0x123B: 2 if l2['enabled'] else 0},
          'pages': {k: ram[at(k):at(k + 1)] for k in range(2 * bank, 2 * bank + 6) if at(k + 1) <= len(ram)}}
    tap = bulk().Layer2Tap(st)
    p, base = bytes.fromhex(pal['layer2_rgb333']), 512 if pal.get('active_l2_second') else 0
    tap.pal9 = [p[base + 2 * i] | p[base + 2 * i + 1] << 8 for i in range(256)]
    tap.clip = [l2['clip_x1'], l2['clip_x2'], l2['clip_y1'], l2['clip_y2']]
    return tap.layer()


class Frame:
    """One JNext .jns snapshot: the sprite layer (rendered), Layer 2, the ULA screen bytes and palettes."""

    def __init__(self, path):
        z = zipfile.ZipFile(path)
        self.path = path
        self.spr = json.loads(z.read('state/sprites.json'))
        self.pal = json.loads(z.read('state/palette.json'))
        self.ren = json.loads(z.read('state/renderer.json'))
        self.patterns = z.read('mem/sprite-patterns.bin')
        vram = z.read('mem/bank5-vram.bin')
        shadow = self.ren.get('shadow_screen_en') and 'mem/bank7-bram.bin' in z.namelist()
        self.ula = (z.read('mem/bank7-bram.bin') if shadow else vram)[:6912]
        man = json.loads(z.read('manifest.json')) if 'manifest.json' in z.namelist() else {}
        self.next = man.get('model', {}).get('machine', 'next') == 'next'
        if not self.next:                           # a .z80 played on a 48K / 128K model: its screen is in RAM, bank5-vram stays empty
            mmu = json.loads(z.read('state/mmu.json'))
            at = 0x4000 * (7 if mmu.get('port_7ffd', 0) & 8 else 5)
            self.ula = z.read('mem/ram.bin')[at:at + 6912]
        self.attrs = bytes.fromhex(self.spr['attributes'])
        p = bytes.fromhex(self.pal['sprite_rgb333'])
        base = 512 if self.pal.get('active_spr_second') else 0
        self.spal = [rgb333(p[base + 2 * i] | p[base + 2 * i + 1] << 8) for i in range(256)]
        u = bytes.fromhex(self.pal['ula_rgb333'])
        base = 512 if self.pal.get('active_ula_second') else 0
        self.upal = [rgb333(u[base + 2 * i] | u[base + 2 * i + 1] << 8) for i in range(256)]
        self.transp = self.pal.get('sprite_transparency', 0xE3)
        self.on = self.spr.get('sprites_visible', True) and self.ren.get('sprite_en', True)

    def sprites(self):
        """Visible sprites: [dict(n, x, y, w, h, px={(dx, dy): rgb}, anchor, sig)] in display coordinates
        (paper top-left = (32, 32)). Anchors, composite and unified relatives, 4- and 8-bit patterns, mirror,
        rotate and scale; not handled: the clip window beyond the paper, collision, priorities."""
        out, anc = [], None
        a = self.attrs
        for n in range(128):
            b0, b1, b2, b3 = a[5 * n:5 * n + 4]
            b4 = a[5 * n + 4] if b3 & 0x40 else 0
            rel = b3 & 0x40 and (b4 & 0xC0) == 0x40
            if not rel:
                h4 = bool(b4 & 0x80)
                anc = dict(n=n, x=b0 | (b2 & 1) << 8, y=b1 | (b4 & 1) << 8, vis=bool(b3 & 0x80), pat=b3 & 0x3F,
                           h4=h4, n6=b4 >> 6 & 1 if h4 else 0, pal=b2 >> 4, xm=b2 >> 3 & 1, ym=b2 >> 2 & 1,
                           rot=b2 >> 1 & 1, sx=1 << (b4 >> 3 & 3), sy=1 << (b4 >> 1 & 3), uni=bool(b4 & 0x20))
                s = dict(anc)
            else:
                if anc is None:
                    continue
                dx, dy = b0 - 256 if b0 > 127 else b0, b1 - 256 if b1 > 127 else b1
                xm, ym, rot = b2 >> 3 & 1, b2 >> 2 & 1, b2 >> 1 & 1
                sx, sy = 1 << (b4 >> 3 & 3), 1 << (b4 >> 1 & 3)
                if anc['uni']:
                    if anc['rot']:
                        dx, dy = -dy, dx
                    if anc['xm']:
                        dx = -dx
                    if anc['ym']:
                        dy = -dy
                    dx, dy = dx * anc['sx'], dy * anc['sy']
                    xm, ym, rot = xm ^ anc['xm'], ym ^ anc['ym'], rot ^ anc['rot']
                    sx, sy = anc['sx'], anc['sy']
                s = dict(n=n, x=(anc['x'] + dx) & 0x1FF, y=(anc['y'] + dy) & 0x1FF, vis=anc['vis'] and bool(b3 & 0x80),
                         pat=((anc['pat'] if b4 & 1 else 0) + (b3 & 0x3F)) & 0x3F, h4=anc['h4'],
                         n6=b4 >> 5 & 1 if anc['h4'] else 0, pal=((anc['pal'] if b2 & 1 else 0) + (b2 >> 4)) & 15,
                         xm=xm, ym=ym, rot=rot, sx=sx, sy=sy)
            if not s['vis']:
                continue
            px = self._pixels(s)
            if not px:
                continue
            s['anchor'] = anc['n']
            s['px'] = px
            s['w'], s['h'] = 16 * s['sx'], 16 * s['sy']
            s['sig'] = hashlib.md5(repr(sorted(px.items())).encode()).hexdigest()[:12]
            out.append(s)
        return out

    def _pixels(self, s):
        if s['h4']:
            off = (s['pat'] << 1 | s['n6']) * 128
            raw = self.patterns[off:off + 128]
            idx = [v for b in raw for v in (b >> 4, b & 15)]
            tr = self.transp & 15
            col = lambda v: None if v == tr else self.spal[(s['pal'] << 4 | v) & 255]
        else:
            off = s['pat'] * 256
            idx = list(self.patterns[off:off + 256])
            col = lambda v: None if v == self.transp else self.spal[(v + (s['pal'] << 4)) & 255]
        px = {}
        for i, v in enumerate(idx):
            c = col(v)
            if c is None:
                continue
            x, y = i & 15, i >> 4
            if s['rot']:
                x, y = 15 - y, x
            if s['xm']:
                x = 15 - x
            if s['ym']:
                y = 15 - y
            for yy in range(s['sy']):
                for xx in range(s['sx']):
                    px[(x * s['sx'] + xx, y * s['sy'] + yy)] = c
        return px

    def layer(self, sprites=None):
        """{(x, y): rgb} of the sprite layer over the paper (later sprites on top, as the Next draws them
        with zero_on_top off), paper coordinates 0-255 x 0-191."""
        out = {}
        if not self.on:
            return out
        x0, y0, x1, y1 = PAPER
        for s in (self.sprites() if sprites is None else sprites):
            for (dx, dy), c in s['px'].items():
                x, y = (s['x'] + dx) & 0x1FF, (s['y'] + dy) & 0x1FF
                if x0 <= x < x1 and y0 <= y < y1:
                    out[(x - x0, y - y0)] = c
        return out

    def layer2(self):
        """Layer 2 on show (layer2_of); empty on another model than the Next."""
        z = zipfile.ZipFile(self.path)
        if not self.next or 'state/layer2.json' not in z.namelist():
            return {}
        l2 = json.loads(z.read('state/layer2.json'))
        return layer2_of(l2, self.pal, z.read('mem/ram.bin')) if l2['enabled'] else {}

    def figures(self):
        """Sprites joined into figures: an anchor with its relatives, then figures whose boxes touch."""
        groups = {}
        for s in self.sprites():
            groups.setdefault(s['anchor'], []).append(s)
        figs = []
        for ss in groups.values():
            px = {}
            for s in ss:
                for (dx, dy), c in s['px'].items():
                    px[((s['x'] + dx) & 0x1FF, (s['y'] + dy) & 0x1FF)] = c
            figs.append(px)
        merged = True
        while merged:
            merged = False
            for i in range(len(figs)):
                for j in range(i + 1, len(figs)):
                    if _touch(figs[i], figs[j]):
                        figs[i].update(figs.pop(j))
                        merged = True
                        break
                if merged:
                    break
        return figs

    def attr_rgb(self, cell):
        """(ink, paper) colours of an attribute cell from the ULA palette (bright: entries 8-15 / 24-31)."""
        a = self.ula[6144 + cell]
        br = 8 if a & 0x40 else 0
        return self.upal[(a & 7) + br], self.upal[16 + (a >> 3 & 7) + br]


def _touch(a, b):
    if not a or not b:
        return False
    ax = [p[0] for p in a]
    ay = [p[1] for p in a]
    bx = [p[0] for p in b]
    by = [p[1] for p in b]
    if min(ax) > max(bx) + 1 or min(bx) > max(ax) + 1 or min(ay) > max(by) + 1 or min(by) > max(ay) + 1:
        return False
    sb = set(b)
    return any((x + dx, y + dy) in sb for x, y in a for dx in (-1, 0, 1) for dy in (-1, 0, 1))


def attr_score(a, b):
    """Share of the 768 attribute cells equal in two ULA screens (0-1)."""
    return sum(1 for i in range(6144, 6912) if a[i] == b[i]) / 768.0


def png_paper(path):
    """The paper area of a JNext PNG (640 x 512 = 2x), as a 256 x 192 RGB image."""
    from PIL import Image
    im = Image.open(path).convert('RGB')
    s = im.width // 320
    x0, y0, x1, y1 = PAPER
    return im.crop((x0 * s, y0 * s, x1 * s, y1 * s)).resize((256, 192), Image.NEAREST)


def contact(paths, out, cols=6, label=True):
    """A contact sheet of JNext PNGs (half size, file names on them)."""
    from PIL import Image, ImageDraw
    paths = [p for p in paths if p and os.path.exists(p)]
    if not paths:
        return None
    ims = [Image.open(p).convert('RGB') for p in paths]
    w, h = ims[0].width // 2, ims[0].height // 2
    sheet = Image.new('RGB', (w * min(cols, len(ims)), h * ((len(ims) + cols - 1) // cols)))
    for i, (p, im) in enumerate(zip(paths, ims)):
        im = im.resize((w, h))
        if label:
            ImageDraw.Draw(im).text((3, 3), os.path.basename(os.path.dirname(p)) + '/' + os.path.basename(p), fill=(255, 255, 0))
        sheet.paste(im, ((i % cols) * w, (i // cols) * h))
    sheet.save(out)
    return out


def result_block(lines, path=None):
    """Print the result block (the lines a proof record quotes) and keep a copy in path."""
    txt = '\n'.join(lines)
    print(txt)
    if path:
        open(path, 'w').write(txt + '\n')
    return txt



# ---- selftest --tools -------------------------------------------------------------------------------------
HOLDER = """import subprocess, sys, time
from nexclash import jnext
p = jnext._LockedPopen([sys.executable, '-c', 'import time; time.sleep(60)'], jnext.emulator_lock('holder', sys.argv[1]).__enter__(),
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
print(p.pid, flush=True)
time.sleep(float(sys.argv[2]))
"""


def _orphan_selfcheck(lk):
    """The caller gone while its emulator runs (stand-in processes; each is ended by its own pid here, never by the lock):
    killed, or ended without waiting. Then a caller killed before it wrote the emulator's pid, and pids used again."""
    import signal
    bad, said = [], []

    def refused(what, needle):
        try:
            release_lock(lk, acquire_lock(lk, 'thief', max_wait=0.1, poll=0.02, say=said.append))
            bad.append('took the lock: ' + what)
        except SystemExit as e:
            if needle not in str(e):
                bad.append((what + ': the message does not say why', str(e)))

    def taken(what):
        try:
            release_lock(lk, acquire_lock(lk, 'next', max_wait=10, poll=0.02, say=said.append))
        except SystemExit as e:
            bad.append((what, str(e)))
            os.remove(lk)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for what, stay in (('caller killed, emulator alive', '60'), ('caller ended without waiting, emulator alive', '0')):
        h = subprocess.Popen([sys.executable, '-c', HOLDER, lk, stay], cwd=root, stdout=subprocess.PIPE, text=True)
        emu = int(h.stdout.readline() or 0)
        if not emu:
            bad.append((what, 'the stand-in did not start'))
            continue
        if stay != '0':
            refused('caller and emulator alive', 'holder')
            h.kill()
        h.wait()
        h.stdout.close()
        refused(what, 'its emulator (pid %d) still runs' % emu)
        if _process(emu) is None:
            bad.append((what, 'the emulator was ended'))
        else:
            os.kill(emu, signal.SIGTERM)
        taken(what + ': not broken once the emulator had gone too')
    me, gone, host = os.getpid(), subprocess.Popen([sys.executable, '-c', 'pass']), socket.gethostname()
    gone.wait()
    born = _process(me)
    head = '%d ' + host + ' 2000-01-01T00:00:00 x\nholder %s\n'

    def put(text, age=0):
        with open(lk, 'w') as f:
            f.write(text)
        os.utime(lk, (time.time() - age,) * 2)
    put(head % (gone.pid, '1'))
    refused('caller killed before it wrote the emulator pid', 'may have started')
    put(head % (gone.pid, '1'), START_GRACE + 60)
    taken('the start grace never ends')
    put(head % (gone.pid, '1') + 'emulator %d %s\n' % (me, born))
    refused('emulator alive', 'still runs')
    if born != '-':                             # a live pid that now belongs to a later process
        put(head % (me, '1'), START_GRACE + 60)
        taken("a reused caller's pid held the lock")
        put(head % (gone.pid, '1') + 'emulator %d 1\n' % me)
        taken("a reused emulator's pid held the lock")
    return bad


def lock_selfcheck():
    """$NEXCLASH_JNEXT_LOCK on a temporary file: acquire / release, a second waiter, a stale pid broken, released
    when the emulator call raises; negatives: two holders at once, a live holder broken. -> failures."""
    import tempfile
    bad = []
    quiet = []
    with tempfile.TemporaryDirectory() as t:
        lk = os.path.join(t, 'JNEXT.lock')
        a = acquire_lock(lk, 'first', say=quiet.append)
        if _read(lk) != a or a.split()[0] != str(os.getpid()) or a.split()[3] != 'first':
            bad.append(('lock line', a, _read(lk)))
        try:                                            # negative: a second holder while the first holds
            acquire_lock(lk, 'second', max_wait=0, poll=0.01, say=quiet.append)
            bad.append('two holders at once')
        except SystemExit as e:
            if 'first' not in str(e):
                bad.append(('max wait message does not name the holder', str(e)))
        release_lock(lk, 'not ours\n')                  # never removes another holder's lock
        if not os.path.exists(lk):
            bad.append('released a lock that was not ours')
        got = []
        w = threading.Thread(target=lambda: got.append(acquire_lock(lk, 'waiter', poll=0.01, every=0.05,
                                                                       say=quiet.append)))
        w.start()
        time.sleep(0.2)
        if got:
            bad.append('the waiter took a held lock')
        if not any('first' in m for m in quiet):
            bad.append(('no progress line naming the holder', quiet))
        release_lock(lk, a)
        w.join(5)
        if not got or _read(lk) != got[0]:
            bad.append(('second waiter did not get the lock after release', got))
        else:
            release_lock(lk, got[0])
        if os.path.exists(lk):
            bad.append('lock left after release')
        q = subprocess.Popen([sys.executable, '-c', 'pass'])   # a pid that has just ended
        q.wait()
        with open(lk, 'w') as f:
            f.write('%d %s 2000-01-01T00:00:00 gone\n' % (q.pid, socket.gethostname()))
        quiet.clear()
        try:
            b = acquire_lock(lk, 'after stale', max_wait=5, poll=0.01, say=quiet.append)
            release_lock(lk, b)
            if not any('stale' in m for m in quiet):
                bad.append(('breaking a stale lock was not logged', quiet))
        except SystemExit as e:
            bad.append(('stale pid not broken', str(e)))
        with open(lk, 'w') as f:                        # negative: a live holder (this process) is never broken
            f.write('%d %s 2000-01-01T00:00:00 live\n' % (os.getpid(), socket.gethostname()))
        try:
            acquire_lock(lk, 'thief', max_wait=0.1, poll=0.01, say=quiet.append)
            bad.append('broke a live holder')
        except SystemExit:
            pass
        os.remove(lk)
        bad += _orphan_selfcheck(lk)
        wins = []                                       # negative: racing threads, exactly one holds
        go = threading.Event()

        def race(i):
            go.wait()
            try:
                wins.append(acquire_lock(lk, 'race %d' % i, max_wait=0, say=quiet.append))
            except SystemExit:
                pass
        ts = [threading.Thread(target=race, args=(i,)) for i in range(8)]
        for x in ts:
            x.start()
        go.set()
        for x in ts:
            x.join(5)
        if len(wins) != 1:
            bad.append(('racing acquirers, holders:', len(wins)))
        for x in wins:
            release_lock(lk, x)
        keep = os.environ.get('NEXCLASH_JNEXT_LOCK'), os.environ.get('NEXCLASH_JNEXT')
        os.environ['NEXCLASH_JNEXT_LOCK'] = lk
        os.environ['NEXCLASH_JNEXT'] = os.path.join(t, 'no_such_emulator')
        try:
            try:                                        # the emulator call raises: the lock is given back
                launch(os.path.join(t, 'g.nex'), '', os.path.join(t, 'run'), 10, os.path.join(t, 'c.img'))
                bad.append('launch of a missing emulator did not raise')
            except OSError:
                pass
            if os.path.exists(lk):
                bad.append('lock kept after the emulator call raised')
            with emulator_lock('real process') as el:   # held while the process runs, gone after wait()
                p = _LockedPopen([sys.executable, '-c', 'import time; time.sleep(0.3)'], el)
                if _read(lk) is None:
                    bad.append('lock not held while the emulator runs')
                p.wait()
                if os.path.exists(lk):
                    bad.append('lock kept after the emulator exited')
            del os.environ['NEXCLASH_JNEXT_LOCK']       # unset: no lock file at all
            with emulator_lock('unset'):
                if os.path.exists(lk):
                    bad.append('a lock file with $NEXCLASH_JNEXT_LOCK unset')
        finally:
            for k, v in zip(('NEXCLASH_JNEXT_LOCK', 'NEXCLASH_JNEXT'), keep):
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
    return bad


def selfcheck():
    """Each play check's detectors on synthetic data: [(name, failures)]."""
    from . import soak, pace, flicker, looksheet
    bad = []
    s = Script(500)
    s.start_keys({'start': [[5, 'space', 2]], 'play_from': 60, 'tap': [['p', 6, 90]]})
    want = ('on frame when FRAME >= 560 and (FRAME - 560) % 90 == 0 do\n  press "p"\nend\n'
            'on frame when FRAME >= 566 and (FRAME - 560) % 90 == 6 do\n  release "p"\nend\n')
    if not s.text().endswith(want):
        bad.append(('tapped key', s.text()))
    try:
        tap_check(['K:LEFT', 'K:FIRE/6:90'])
        bad.append(('tapped key', 'a joystick tap beside a held joystick key was taken'))
    except ValueError:
        tap_check(['K:FIRE/6:90', 'O'])
    rows = unwrap([dict(C=v) for v in (2 ** 31 - 10, -2 ** 31 + 5, -2 ** 31 + 50)])
    if [r['C'] for r in rows] != [2 ** 31 - 10, 2 ** 31 + 5, 2 ** 31 + 50]:
        bad.append(('unwrap', rows))
    running, seen = [], []                     # run_all: one JNext at a time (they all open the one card image)

    class Fake:
        def __init__(self, *j):
            seen.append(len(running))
            running.append(self)

        def wait(self, timeout=None):
            running.remove(self)
            return 0
    keep = globals()['launch']
    globals()['launch'] = Fake
    try:
        rcs = run_all([('a',), ('b',), ('c',)])
    finally:
        globals()['launch'] = keep
    if rcs != [0, 0, 0] or seen != [0, 0, 0]:
        bad.append(('run_all started a run while another was running', seen, rcs))
    s = schedule(GENERIC, 3000, 7)
    if s != schedule(GENERIC, 3000, 7) or not s or s[0][0] < GENERIC['play_from']:
        bad.append('schedule not repeatable')
    if down(['q', 'K:FIRE', 'K:UP']) != '  press "q"\n  joystick 1 24\n':
        bad.append(('keys', down(['q', 'K:FIRE', 'K:UP'])))
    # A224: every toolkit key name (the simulator's) is one JNext can press; SYM / CAPS alone are matrix positions
    from .simrun import KEYNAMES
    for k in sorted(KEYNAMES):
        try:
            jnext_key(k)
        except ValueError as e:
            bad.append(('a simulator key the meter cannot press', k, str(e)))
    if down(['SYM', 'CAPS', 'sym+m', 'ENTER']) != '  press "7,1"\n  press "0,0"\n  press "sym+m"\n  press "enter"\n' \
            or up(['SYM']) != '  release "7,1"\n':
        bad.append(('SYM / CAPS keys', down(['SYM', 'CAPS', 'sym+m', 'ENTER'])))
    for k in ('sym+', 'f1', 'K:JUMP', 'caps+shift'):          # negatives: names JNext refuses are refused here, not in the run
        try:
            jnext_key(k)
            bad.append(('a key JNext cannot press was accepted', k))
        except ValueError:
            pass
    play = dict(start=[[100, 'space', 4]], play_from=520, state=['0x6CB6', 0x6CB7], reach=['0x6CB6'])
    for label, p, n in (('reach in state', play, 0), ('no reach', dict(play, reach=[]), 1),
                        ('reach not in state', dict(play, reach=['0x7000']), 1),
                        ('not a play profile', {'hooks': {}, 'start': {'pc': 1}}, 0)):
        if len(profile_problems(p)) != n:
            bad.append(('profile_problems ' + label, profile_problems(p)))
    return [('play checks: jnext runner (32-bit cycle unwrap, repeatable input, keys, play profiles name "reach")', bad),
            ('emulator lock ($NEXCLASH_JNEXT_LOCK): held only while JNext runs, a second waiter, stale pid broken, '
             'given back when the launch raises; never two holders, never a live holder broken, nor one whose emulator '
             'still runs', lock_selfcheck()),
            ('soak: still-picture and tight-loop detectors (synthetic)', soak.selfcheck()),
            ('pace: penalty by update windows, quiet / busy thirds, lockstep, keys that never change a "reach" byte, '
             'a duplicate probe hit around an interrupt (synthetic)', pace.selfcheck()),
            ('flicker: out of step, vanished figure, one-frame attribute change; figures on Layer 2 off for one frame or ten alternate ones, the '
             'original doing the same, no figure in either layer = proves nothing (synthetic)', flicker.selfcheck()),
            ('looksheet: straight cut, drawn line, vanishing colour, white rim, a figure on Layer 2, no figure at all (synthetic)', looksheet.selfcheck())]


def live_check(z80, work):
    """JNext end to end on a reference game: the original against itself must pace at exactly 0% in
    lockstep and soak with the same pictures. -> (name, ok, info), or None without JNext and a card."""
    import contextlib
    import io as _io
    try:
        binary()
        card()
    except SystemExit:
        return None
    from . import soak, pace
    out = os.path.join(work, 'play')
    with contextlib.redirect_stdout(_io.StringIO()):
        pace.main([z80, '--original', z80, '--probe', '40092', '--updates', '100', '--window', '10',
                   '-o', os.path.join(out, 'pace')])
        soak.main([z80, '--original', z80, '--minutes', '0.5', '--static', '5', '-o', os.path.join(out, 'soak')])
    p = json.load(open(os.path.join(out, 'pace', 'pace.json')))['result'] or {}
    k = json.load(open(os.path.join(out, 'soak', 'soak.json')))
    pen = p.get('phases', [[None, {}]])[0][1].get('penalty')
    same = k['build']['distinct'] == k['original']['distinct'] > 10 and not k['build']['static'] and not k['build']['loops']
    return ('play checks in JNext: Chuckie Egg against itself paces at 0.00% over 100 updates (probe 40092) '
            'and soaks 0.5 min with the same pictures', pen == 0.0 and same, (pen, k['build']['distinct'], k['original']['distinct']))
