"""Finish proof: a finished game is checked without its recording (owner, 2026-12-19: "future games can use recordings
to be developed, but once finished alternate methods of checking must be done"). Recordings stay on the owner's PC.

Made once at B3 (hand-in), while the person's recording is still at hand:
    python -m nexclash.finproof make GAME [--reference DIR] [--work DIR] [--states N] [--frames N] [--total N]
  1 sites: the bytes the conversion changes in the game's code (each non-plain build against the snapshot, contiguous
    runs merged), less the screen; a site is reached when the original runs code in it;
  2 one replay of each recording notes, per frame, the sites reached, the keys held (decoded from the port reads: a
    single-row keyboard read names its keys; a multi-row read's unexplained bit goes to the first row it selects;
    Kempston 0x1F) and room entries (more than a quarter of the play-area attributes changed, as recorder.py);
  3 windows (a start at a room entry or every half window) are chosen greedily by new sites reached, at most
    LIMITS states, frames each, total frames (up to CAP when LIMITS miss a site; a proof short of a site the
    recording reaches is not made); the window that reaches most goes first (an engine's negative controls
    often replay only the first frames);
  4 each chosen state is saved (.z80), all of them in one solid pack <reference>/<game>_finish_proof.tar.xz (game-derived
    data for the reference repo, like New Zealand Story's start states; the states share most of their RAM, so the
    pack is about an eighth of the .z80 files), and the window's keys become a short script ("wait 3, O+SPACE 12");
  5 the machine (nexclash/machine.py) plays each state with its script: the frames become made-up recordings (one
    per state) in the run folder (never stored), the state digests every EVERY frames are written down (`hashes`),
    and the verify recipe runs on them (selftest reverify): it must PASS; its check statuses and counts become `expect`.
The record keeps `finish_proof` (top level: not a recipe or verify field, so adding one makes nothing due):
    {made, from: [{name, md5}], build: {output: md5}, limits, sites: {recording, proof, of},
     pack: {name, md5, path, bytes}, states: [{name, md5, from, at, frames, keys, hashes}],
     expect: {checks: {check: [status, count]}, report: {counter: [numbers]}}}
No byte of a recording is stored: states are snapshots, keys a script, expectations digests and counts.

Verification (selftest.py --game GAME --verify), in this order:
    finish proof whose pack is in the reference folder -> its states (each its MD5) -> the made-up recordings (a
      state digest that differs = the machine model changed: FAIL); the verify recipe runs on them (unit cases and negative controls run as
      always); every `expect` check must end pass and count at least as much (compare());
    a proof is stale for other output MD5s or another recording than it was made from, and incomplete when it
      reaches fewer sites than the recording (stale()): never replayed, the recordings are used instead;
    else the recordings, when held locally;  else SKIP with a WARN (the rebuild still runs, nothing is stamped).
`--recording` makes selftest take the recordings even when a proof exists (development).

    python -m nexclash.finproof selfcheck    made-up program, no game data (selftest --tools-ci runs it)
    python -m nexclash.finproof show GAME    the record's finish proof: states, frames, sizes
"""
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile

LIMITS = {'states': 6, 'frames': 500, 'total': 2400}
CAP = {'states': 12, 'total': 4800}     # when LIMITS cannot reach every site the recording reaches: at most this
EVERY = 100                     # frames between state digests
PLAY = (0x1800 + 96, 0x1800 + 672)    # attribute rows 3-20 inside a 6912-byte screen (recorder.PLAY_ATTRS)
ROOM = 0.25                     # more than this share of play-area cells changed: a room entry
HASH = 12                       # hex digits of a state digest


# ------------------------------------------------------------------------------------------------ sites
def site_ranges(orig, built, lo=0x5B00, gap=3):
    """orig / built: {address: byte} or bytes-likes from 0x4000 (64K - 0x4000 long). -> [(lo, hi)] (hi exclusive) of
    the changed bytes from `lo` up, runs closer than `gap` merged."""
    out = []
    for a in range(lo, 0x10000):
        if orig[a - 0x4000] != built[a - 0x4000]:
            if out and a - out[-1][1] < gap:
                out[-1][1] = a + 1
            else:
                out.append([a, a + 1])
    return [tuple(r) for r in out]


def _snap_image(z80):
    """The 48K view 0x4000-0xFFFF of a snapshot (128K: banks 5, 2 and the one paged at 0xC000)."""
    from skoolkit.snapshot import Snapshot
    s = Snapshot.get(z80)
    if len(s.ram(-1)) == 49152:
        return bytes(s.ram(-1))
    b = s.memory.banks
    return bytes(b[5]) + bytes(b[2]) + bytes(b[s.out7ffd & 7])


def _nex_image(nex, page=0):
    from .nextboot import load_nex
    banks = load_nex(nex)[0]
    return b''.join(bytes(banks.get(n, bytes(16384))) for n in (5, 2, page))


def build_sites(z80, nexes):
    """Union of the site ranges of each build against the snapshot -> sorted [(lo, hi)]."""
    from skoolkit.snapshot import Snapshot
    page = Snapshot.get(z80).out7ffd & 7 if len(Snapshot.get(z80).ram(-1)) != 49152 else 0
    orig = _snap_image(z80)
    addrs = set()
    for n in nexes:
        for lo, hi in site_ranges(orig, _nex_image(n, page)):
            addrs.update(range(lo, hi))
    for a in sorted(addrs):                     # a JP / CALL whose operand alone changed (a hook): its opcode runs
        if a - 1 not in addrs and a - 0x4000 >= 1 and orig[a - 0x4001] in ABS3:
            addrs.add(a - 1)
    out = []
    for a in sorted(addrs):
        if out and a == out[-1][1]:
            out[-1][1] = a + 1
        else:
            out.append([a, a + 1])
    return [tuple(r) for r in out]


ABS3 = frozenset((0xC2, 0xC3, 0xC4, 0xCA, 0xCC, 0xCD, 0xD2, 0xD4, 0xDA, 0xDC, 0xE2, 0xE4, 0xEA, 0xEC, 0xF2, 0xF4,
                  0xFA, 0xFC))     # JP cc / JP / CALL cc / CALL nn: an operand-only change is reached when the opcode runs


def _site_of(ranges):
    return {a: i for i, (lo, hi) in enumerate(ranges) for a in range(lo, hi)}


# ------------------------------------------------------------------------------------------------ keys
def held_from_reads(reads, prev=frozenset()):
    """One frame's port reads [(port, value)] -> the inputs held (machine.py names). prev: last frame's, to explain a
    multi-row read's bit by a key still held."""
    from .machine import ROWS, KEMPSTON
    held = set()
    multi = []
    for port, v in reads:
        if port & 1 == 0:
            rows = [r for r in ROWS if (port >> 8) & (r ^ 0xFF) == 0]
            bits = ~v & 0x1F
            if len(rows) == 1:
                held |= {ROWS[rows[0]][b] for b in range(5) if bits >> b & 1}
            elif rows and bits:
                multi.append((rows, bits))
        elif port & 0xFF == 0x1F and v & 0xE0 == 0:         # a Kempston read (0xFF: no interface, nothing held)
            held |= {k for k, m in KEMPSTON.items() if v & m}
    for rows, bits in multi:
        for b in range(5):
            if bits >> b & 1 and not any(ROWS[r][b] in held | set(prev) for r in rows):
                held.add(ROWS[rows[0]][b])
    return frozenset(held)


def script(helds):
    """Per-frame held sets -> a recorder script ("wait 3, O+SPACE 12"; recorder.parse_script reads it)."""
    steps = []
    for h in helds:
        if steps and steps[-1][0] == h:
            steps[-1][1] += 1
        else:
            steps.append([h, 1])
    return ', '.join(('wait %d' % n) if not h else '%s %d' % ('+'.join(sorted(h)), n) for h, n in steps)


def steps_of(text):
    """A script -> [(held, frames)] with no added release frames (recorder.play adds two)."""
    from .recorder import parse_script
    return parse_script(text) if text.strip() else []


# ------------------------------------------------------------------------------------------------ the recording
def _differ(a, b):
    return sum(1 for x, y in zip(a, b) if x != y) > ROOM * len(a)


def scan(rzx_path, ranges):
    """One replay of a recording -> per frame: (sites reached, keys held, room entry, screen digest, room number).
    C simulator; the port reads are logged by a tracer over SkoolKit's."""
    from types import SimpleNamespace
    import skoolkit.rzxplay as rp
    from skoolkit.snapshot import Snapshot
    from skoolkit.rzxplay import parse_rzx, InputRecording
    amap = _site_of(ranges)
    addrs = set(amap)
    log, out, room, known = [], [], [None, 0], []
    base = rp.RZXTracer

    class Tracer(base):
        def read_port(self, registers, port):
            v = base.read_port(self, registers, port)
            log.append((port, v))
            return v
    blocks = parse_rzx(rzx_path)
    while blocks and isinstance(blocks[-1].obj, Snapshot):
        blocks.pop()
    ctx = rp.RZXContext(None)
    ctx.exec_map = set()

    class Screen:
        def draw(self, scr, frame, border):
            hits = frozenset(amap[a] for a in ctx.exec_map & addrs)
            ctx.exec_map.clear()
            prev = out[-1][1] if out else frozenset()
            held = held_from_reads(log, prev)
            del log[:]
            att = bytes(scr[PLAY[0]:PLAY[1]])
            new = room[0] is None or _differ(att, room[0])
            if new:                             # a room entry: a room seen before, or a new one
                room[:] = [att, next((i for i, k in enumerate(known) if not _differ(att, k)), len(known))]
                if room[1] == len(known):
                    known.append(att)
            out.append((hits, held, new, hashlib.sha1(bytes(scr)).hexdigest()[:HASH], room[1]))
            return True
    ctx.screen = Screen()
    for b in blocks:
        if isinstance(b.obj, InputRecording):
            ctx.total_frames += len(b.obj.frames)
    opts = SimpleNamespace(cmio=False, python=False, quiet=True, stop=0, force=False)
    rp.RZXTracer = Tracer
    try:
        while blocks:
            rp.process_block(blocks.pop(0).obj, opts, 0, ctx)
            if ctx.stop:
                break
    finally:
        rp.RZXTracer = base
    return out


def choose(frames, limits=None):
    """frames: scan() of one recording (or several, as [(name, frames)]) -> [(name, start, length)] chosen greedily by
    new sites, then new rooms, most first; starts at room entries and every half window, frame 1 on (rzx.cut needs
    >= 1)."""
    lim = dict(LIMITS, **(limits or {}))
    if frames and not isinstance(frames[0][0], str):
        frames = [('', frames)]
    w = lim['frames']
    cands = []
    for name, fr in frames:
        starts = {s for s in range(1, len(fr), max(1, w // 2))} | {i for i, f in enumerate(fr) if f[2] and i >= 1}
        for s in sorted(starts):
            n = min(w, len(fr) - s)
            if n > 0:
                cov = frozenset().union(*(f[0] for f in fr[s:s + n]))
                rooms = frozenset((name, f[4]) for f in fr[s:s + n])
                cands.append((name, s, n, cov, rooms))
    got, seen, chosen, total = set(), set(), [], 0
    while len(chosen) < lim['states'] and total < lim['total']:
        best = max(cands, key=lambda c: (len(c[3] - got), len(c[4] - seen), -c[1]), default=None)
        if best is None or not (best[3] - got or best[4] - seen):
            break
        n = min(best[2], lim['total'] - total)
        chosen.append((best[0], best[1], n))
        got |= best[3]
        seen |= best[4]
        total += n
        cands = [c for c in cands if not (c[0] == best[0] and c[1] < best[1] + n and best[1] < c[1] + c[2])]
    return chosen


# ------------------------------------------------------------------------------------------------ the machine run
def _digest(m):
    regs = m.sim.registers
    h = hashlib.sha1(m.ram_state() + m.display_view(0x4000, 0x5B00) + bytes([regs[24] & 255, regs[24] >> 8,
                                                                            regs[12] & 255, regs[12] >> 8]))
    return h.hexdigest()[:HASH]


def play(state, keys, frames=None, every=EVERY):
    """Play a state (.z80 path) with a script -> (frames [(fetches, ins)], digests every `every` frames, PCs run).
    frames: stop after that many (the script's length by default)."""
    from .machine import Machine
    m = Machine(state)
    m.cov = set()
    out, digests = [], []
    for held, n in steps_of(keys):
        for _ in range(n):
            if frames is not None and len(out) >= frames:
                break
            out.append(m.frame(held))
            if len(out) % every == 0:
                digests.append(_digest(m))
    while frames is not None and len(out) < frames:
        out.append(m.frame(frozenset()))
        if len(out) % every == 0:
            digests.append(_digest(m))
    return out, digests, m.cov


def synthesize(states, folder, out_dir):
    """The made-up recordings of a finish proof: each state (record entry; its file under `folder`) played with its
    keys, one file each (out_dir/finish_proof_<k>.rzx: engines' replays take one segment per file). -> (paths,
    problems: a digest that differs = the machine plays the proof differently now)."""
    from .rzx import write_rzx
    paths, bad = [], []
    for k, st in enumerate(states, 1):
        p = os.path.join(folder, st['name'])
        fr, dg, _ = play(p, st['keys'], st['frames'])
        if dg != st['hashes']:
            k = next((i for i, (a, b) in enumerate(zip(dg, st['hashes'])) if a != b), min(len(dg), len(st['hashes'])))
            bad.append('%s: state digest at frame %d is %s, the proof says %s (the machine plays it differently)' % (
                st['name'], (k + 1) * EVERY, (dg[k:k + 1] or ['none'])[0], (st['hashes'][k:k + 1] or ['none'])[0]))
        paths.append(os.path.join(out_dir, 'finish_proof_%d.rzx' % k))
        write_rzx(paths[-1], [(open(p, 'rb').read(), fr)])
    return paths, bad


# ------------------------------------------------------------------------------------------------ expectations
_NUM = re.compile(r'(?<![\w.])\d+(?![\w.])')
_LABEL = re.compile(r'^([A-Za-z][\w ]*?)\s*: ')


def report_counters(text):
    """The counters a run report prints, whatever the engine's wording: each labelled line (Verify / Units / ROM paths
    ...) and its indented continuation lines, cut at , ; and ->, each piece with numbers keyed by its words (numbers as
    #); lines holding an MD5 or a hex address left out -> {"Label: words # words": [numbers]}."""
    out, label = {}, None
    for line in (text or '').splitlines():
        m = _LABEL.match(line)
        if m:
            label = m.group(1).strip()
        elif not line.startswith(' '):
            label = None
        if label is None or re.search(r'\b[0-9a-f]{32}\b', line):
            continue
        body = re.sub(r'(?<=\d),(?=\d{3}\b)', '', line[m.end():] if m else line)
        for piece in re.split(r'[,;]|->', body):
            nums = [int(n) for n in _NUM.findall(piece)]
            if not nums or re.search(r'0x[0-9A-Fa-f]', piece):
                continue
            k = '%s: %s' % (label, ' '.join(_NUM.sub('#', piece).split()))
            old = out.get(k)
            out[k] = [a + b for a, b in zip(old, nums)] if old and len(old) == len(nums) else nums
    return out


def expect_of(checks, report=None):
    """A run's check status (runchecks.read) and report text -> {checks: {check: [status, count]} of the required
    checks, report: report_counters()}."""
    return {'checks': {c['check']: [c['status'], (c.get('coverage') or {}).get('count')]
                       for c in checks['checks'] if c['required']},
            'report': report_counters(report)}


def compare(expect, checks, report=None):
    """-> problems: an expected check missing or not ending as it did (pass stays pass), a check or report counter
    counting less than when the proof was made (coverage lost)."""
    from . import runchecks
    if checks is None:
        return ['no check status from the finish-proof run']
    now = expect_of(checks, report)
    bad = []
    for name, (status, count) in sorted(expect['checks'].items()):
        if name not in now['checks']:
            bad.append('%s: not run (the proof expects %s)' % (name, status))
            continue
        st, n = now['checks'][name]
        if st != status and not (status in runchecks.DONE and st == 'pass'):
            bad.append('%s: %s, the proof expects %s' % (name, st, status))
        if count is not None and (n or 0) < count:
            bad.append('%s: %d counted, the proof expects at least %d (coverage lost)' % (name, n or 0, count))
    for k, n in sorted(expect.get('report', {}).items()):
        got = now['report'].get(k)
        if got is None or len(got) != len(n) or any(a < b for a, b in zip(got, n)):
            bad.append('report "%s": %s, the proof expects at least %s (coverage lost)' % (k, got, n))
    return bad


def stale(rec):
    """Why the record's finish proof may not stand for this build -> reason or None. A proof is valid only for the
    output MD5s and recordings it was made from, and only when it reaches every site the recording reaches."""
    fp = rec.get('finish_proof')
    if not fp:
        return None
    now = {k: o.get('md5') for k, o in (rec.get('outputs') or {}).items()}
    if fp.get('build') != now:
        return 'finish proof stale: made for other outputs (%s); remake with finproof make' % ', '.join(
            sorted(k for k in set(now) | set(fp.get('build') or {}) if now.get(k) != (fp.get('build') or {}).get(k)))
    held = {it.get('name'): it.get('md5') for it in (rec.get('inputs') or {}).get('recordings') or []}
    if any(held.get(f['name']) != f['md5'] for f in fp.get('from') or []):
        return 'finish proof stale: made from another recording; remake with finproof make'
    st = fp.get('sites') or {}
    if st.get('proof', 0) < st.get('recording', 0):
        return 'finish proof incomplete: reaches %s of the %s site(s) the recording reaches; remake with finproof make' % (
            st.get('proof'), st.get('recording'))
    return None


def choice(rec, proof_ready, recordings_held, use_recording=False):
    """How a verification replays: 'proof' | 'recording' | 'skip' (+ why). The rule in the module docstring; a stale
    or incomplete proof (stale()) is never replayed."""
    fp = rec.get('finish_proof')
    bad = stale(rec)
    if fp and proof_ready and not use_recording and not bad:
        return 'proof', 'finish proof (%d states, %d frames)' % (len(fp['states']), sum(s['frames'] for s in fp['states']))
    why = bad or ('finish proof states not in the reference folder' if fp else 'no finish proof')
    if recordings_held:
        return 'recording', '--recording' if fp and use_recording else why
    return 'skip', why + ' and the recording is not held locally'


def proof_files(rec):
    """The finish proof's reference file (the state pack) as record inputs ({name, md5, path})."""
    pk = (rec.get('finish_proof') or {}).get('pack')
    return [{k: pk[k] for k in ('name', 'md5', 'path')}] if pk else []


def pack(paths, out):
    """The states as one solid .tar.xz (about 8x smaller than the .z80 files: the states share most of their RAM).
    Same bytes in -> same pack: no times, owners or modes."""
    import io
    import lzma
    import tarfile
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w', format=tarfile.USTAR_FORMAT) as t:
        for p in sorted(paths, key=os.path.basename):
            data = open(p, 'rb').read()
            ti = tarfile.TarInfo(os.path.basename(p))
            ti.size, ti.mtime, ti.mode = len(data), 0, 0o644
            t.addfile(ti, io.BytesIO(data))
    open(out, 'wb').write(lzma.compress(buf.getvalue(), preset=9 | lzma.PRESET_EXTREME))


def unpack(fp, folder):
    """The pack's states into `folder` (the pack staged there) -> problems (a state missing or not its MD5)."""
    import io
    import lzma
    import tarfile
    pk = fp.get('pack') or {}
    p = os.path.join(folder, pk.get('name', ''))
    if not pk or not os.path.isfile(p):
        return ['the finish proof pack %s is not staged' % pk.get('name')]
    if hashlib.md5(open(p, 'rb').read()).hexdigest() != pk.get('md5'):
        return ['pack MD5 mismatch: %s is not the pack the proof was made with' % pk['name']]
    with tarfile.open(fileobj=io.BytesIO(lzma.decompress(open(p, 'rb').read()))) as t:
        got = {m.name: t.extractfile(m).read() for m in t.getmembers() if m.isfile()}
    bad = []
    for st in fp['states']:
        data = got.get(st['name'])
        if data is None or hashlib.md5(data).hexdigest() != st['md5']:
            bad.append('%s: %s in the pack' % (st['name'], 'missing' if data is None else 'not the MD5 the proof says'))
        else:
            open(os.path.join(folder, st['name']), 'wb').write(data)
    return bad


# ------------------------------------------------------------------------------------------------ make
def _md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def make(name, src, work, limits=None, log=print):
    """B3: the finish proof of record `name` from its recordings in `src`. Writes the states into src, the record's
    finish_proof, and returns (record entry, problems)."""
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import selftest as ST
    from . import records as R, runchecks
    from .rzx import cut, extract
    from .machine import Machine
    lim = dict(LIMITS, **(limits or {}))
    rec = R.load(name)
    v = rec.get('verify') or {}
    rz = list(v.get('rzx', []))
    if not rz:
        return None, ['%s: the verify recipe names no recording: nothing to make a finish proof from' % name]
    d, why = ST.stage(rec, src, work, verify=True)
    if d is None:
        return None, [why]
    if rec.get('_gone') or rec.get('_notheld'):
        return None, ['the recording must be held locally to make a finish proof; not in the reference folder: %s' %
                      ', '.join(rec.get('_gone', []) + rec.get('_notheld', []))]
    lines = []
    if ST.rebuild(rec, d, lines):
        return None, ['rebuild failed: ' + '; '.join(lines[-5:])]
    z80 = os.path.join(d, rec['inputs']['snapshot']['name'])
    nexes = [os.path.join(d, 'rebuild', o['file']) for k, o in rec['outputs'].items() if k != 'plain']
    ranges = build_sites(z80, [n for n in nexes if os.path.isfile(n)])
    log('finproof: %d site(s) the builds change in the game code' % len(ranges))
    scans = []
    for r in rz:
        fr = scan(os.path.join(d, r), ranges)
        reach = frozenset().union(*(f[0] for f in fr)) if fr else frozenset()
        log('finproof: %s: %d frames, %d site(s) reached, %d room entries' % (r, len(fr), len(reach),
                                                                              sum(1 for f in fr if f[2])))
        scans.append((r, fr))
    rec_reach = frozenset().union(*(f[0] for _, fr in scans for f in fr))
    chosen = choose(scans, lim)
    win = lambda ch: frozenset().union(*(f[0] for r, s, n in ch for f in dict(scans)[r][s:s + n]))
    if win(chosen) != rec_reach:
        lim = dict(lim, **{k: max(lim[k], v) for k, v in CAP.items()})
        chosen = choose(scans, lim)
        log('finproof: the limits reach %d of %d site(s): up to %d states, %d frames' % (
            len(win(choose(scans, dict(LIMITS, **(limits or {}))))), len(rec_reach), lim['states'], lim['total']))
    ref = rec.get('reference') or name
    states, proof_reach, tmp = [], set(), os.path.join(d, 'finish_proof')
    os.makedirs(tmp, exist_ok=True)
    ref_dir = tmp
    amap = _site_of(ranges)
    for k, (r, s, n) in enumerate(chosen, 1):
        fr = dict(scans)[r]
        cz = os.path.join(tmp, 'cut%d.rzx' % k)
        cut(os.path.join(d, r), s, 1, cz)
        sp, _ = extract(cz)
        fname = '%s_fp%d.z80' % (name, k)
        out = os.path.join(ref_dir, fname)
        open(out, 'wb').write(Machine(sp).z80_bytes())
        keys = script([f[1] for f in fr[s:s + n]])
        frames, digests, cov = play(out, keys, n)
        got = {amap[a] for a in cov if a in amap}
        proof_reach |= got
        states.append({'name': fname, 'md5': _md5(out),
                       'from': r, 'at': s, 'frames': n, 'keys': keys, 'hashes': digests})
        log('finproof: state %d: %s frame %d, %d frames, %d site(s) (recording window %d), %d bytes, script %d chars' % (
            k, r, s, n, len(got), len(frozenset().union(*(f[0] for f in fr[s:s + n]))), os.path.getsize(out), len(keys)))
    if not rec_reach <= proof_reach:
        return None, ['the proof reaches %d of the %d site(s) the recording reaches (%d states, %d frames): not made; '
                      'a longer --total / --states, or a recording window the machine plays the same' % (
                          len(proof_reach & rec_reach), len(rec_reach), len(states), sum(x['frames'] for x in states))]
    pname = '%s_finish_proof.tar.xz' % name
    pk_path = os.path.join(src, ref, pname)
    pack([os.path.join(tmp, st['name']) for st in states], pk_path)
    pk = {'name': pname, 'md5': _md5(pk_path), 'path': '%s/%s' % (ref, pname), 'bytes': os.path.getsize(pk_path)}
    chk = os.path.join(tmp, 'check')
    os.makedirs(chk, exist_ok=True)
    import shutil
    shutil.copy(pk_path, chk)
    bad = unpack({'pack': pk, 'states': states}, chk)
    synth, bad = synthesize(states, chk, d) if not bad else ([], bad)
    if bad:
        return None, bad
    vl = []
    fails = ST.reverify(rec, d, vl, replay=synth)
    log('\n'.join(vl))
    ck = runchecks.read(os.path.join(d, 'verify'), ST._snapname(rec))
    if fails or ck is None or rec.get('_incomplete'):
        return None, ['the verify recipe on the finish proof did not pass: %s' % '; '.join(
            [x for x in vl if x.startswith(('FAIL', 'INCOMPLETE'))][:5] or ['no check status'])]
    fp = {'made': __import__('datetime').date.today().isoformat(),
          'from': [{'name': r, 'md5': it['md5']} for r in rz for it in rec['inputs']['recordings'] if it['name'] == r],
          'build': {k: o['md5'] for k, o in rec['outputs'].items()},
          'limits': lim, 'sites': {'recording': len(rec_reach), 'proof': len(proof_reach), 'of': len(ranges)},
          'pack': pk, 'states': states, 'expect': expect_of(ck, ST._report(os.path.join(d, 'verify'), ST._snapname(rec)))}
    r0 = R.load(name)
    r0['finish_proof'] = fp
    R.save(r0)
    log('finproof: written: %s (%d states, %d frames; %s %d bytes, %d as .z80 files; sites %d of the %d the recording '
        'reaches)' % (name, len(states), sum(s['frames'] for s in states), pk['path'], pk['bytes'],
                      sum(os.path.getsize(os.path.join(tmp, s['name'])) for s in states), len(proof_reach), len(rec_reach)))
    return fp, []


def show(name):
    from . import recstore
    fp = recstore.load(name).get('finish_proof')
    if not fp:
        return ['%s: no finish proof' % name]
    out = ['%s: finish proof made %s from %s; sites %s' % (name, fp['made'], ', '.join(f['name'] for f in fp['from']),
                                                           fp['sites'])]
    if fp.get('pack'):
        out.append('  pack %s: %d bytes' % (fp['pack']['path'], fp['pack'].get('bytes', 0)))
    for s in fp['states']:
        out.append('  %s  %s frame %d, %d frames, script %d chars' % (s['name'], s['from'], s['at'], s['frames'], len(s['keys'])))
    out.append('  expect: %s; %d report counters' % (', '.join('%s %s/%s' % (k, v[0], v[1]) for k, v in
                                                              sorted(fp['expect']['checks'].items())), len(fp['expect']['report'])))
    out.append('  record part: %d bytes of JSON' % len(json.dumps(fp, separators=(',', ':'))))
    return out


# ------------------------------------------------------------------------------------------------ selfcheck
# A made-up 48K program at 0x8000: IM 2 (an EI; RETI handler), then each frame HALT, read the Q row (port FBFE); Q
# held -> CALL 0x8100 (site 1: INC (0x9000)); read the P row (DFFE); P held -> CALL 0x8200 (site 2: the play-area
# attributes filled, a room entry; INC (0x9001)); loop.
_PROG = 'F3 3EBE ED47 ED5E FB 76 01FEFB ED78 E601 CC0081 01FEDF ED78 E601 CC0082 18E9'
_SITE1 = '210090 34 C9'
_SITE2 = '216058 116158 013F02 3638 EDB0 210190 34 C9'


def _selfcheck_files(t):
    from skoolkit.snapshot import write_snapshot
    ram = [0] * 49152
    for a, h in ((0x8000, _PROG), (0x8100, _SITE1), (0x8200, _SITE2), (0xBDBD, 'FB ED4D')):
        b = bytes.fromhex(h.replace(' ', ''))
        ram[a - 0x4000:a - 0x4000 + len(b)] = list(b)
    ram[0xBE00 - 0x4000:0xBF01 - 0x4000] = [0xBD] * 257
    z = os.path.join(t, 'game.z80')
    write_snapshot(z, ram, ('pc=32768', 'sp=65000'), ('iff=0',), '48K')
    built = bytearray(ram)
    built[0x4100:0x4103] = [0xC3, 0x00, 0xA0]           # the "build": JP hooks at both sites
    built[0x4200:0x4203] = [0xC3, 0x10, 0xA0]
    return z, bytes(ram), bytes(built)


def selfcheck():
    """No game data. -> failures. Sites from a made-up build; keys decoded from a made-up recording replay the same
    frames; windows reach both sites; a changed state, script or machine is caught; compare() and choice() rules."""
    from .rzx import write_rzx
    from .machine import Machine
    bad = []
    t = tempfile.mkdtemp(prefix='nexclash_finproof_')
    try:
        z, orig, built = _selfcheck_files(t)
        rng = site_ranges(orig, built)
        if rng != [(0x8100, 0x8103), (0x8200, 0x8203)]:
            bad.append('sites: %s, want 8100-8102 and 8200-8202' % rng)
        # the "person's recording": quiet, Q held at 300-319, quiet, P (+ A, a row never read) at 900-904
        m = Machine(z)
        frames = []
        for i in range(1200):
            frames.append(m.frame(frozenset(['Q']) if 300 <= i < 320 else frozenset(['P', 'A']) if 900 <= i < 905
                                  else frozenset()))
        rec = os.path.join(t, 'person.rzx')
        write_rzx(rec, [(open(z, 'rb').read(), frames)])
        sc = scan(rec, rng)
        if len(sc) != 1200:
            bad.append('scan: %d frames, want 1200' % len(sc))
        dec = [f[1] for f in sc]
        if dec[300] != frozenset(['Q']) or dec[901] != frozenset(['P']) or dec[0]:
            bad.append('keys: frame 300 %s (Q), 901 %s (P: A never read), 0 %s (none)' % (
                sorted(dec[300]), sorted(dec[901]), sorted(dec[0])))
        if held_from_reads([(0x00FE, 0xFE)]) != frozenset(['SHIFT']) or held_from_reads([(0x1F, 0xFF)]) or \
                held_from_reads([(0x1F, 0x11)]) != frozenset(['K:RIGHT', 'K:FIRE']):
            bad.append('keys: multi-row / Kempston decoding')
        rooms = [i for i, f in enumerate(sc) if f[2]]
        if rooms[:1] != [0] or not any(900 <= i <= 902 for i in rooms):
            bad.append('room entries at %s, want 0 and 900' % rooms[:5])
        r1, r2 = [i for i, f in enumerate(sc) if 0 in f[0]], [i for i, f in enumerate(sc) if 1 in f[0]]
        if r1[:1] != [300] or not r2 or not 900 <= r2[0] <= 901:
            bad.append('scan sites: site 1 from %s (want 300), site 2 from %s (want 900)' % (r1[:1], r2[:1]))
        ch = choose([('person.rzx', sc)], {'frames': 200, 'states': 4, 'total': 1000})
        if len(ch) != 2 or not any(s <= 300 < s + n for _, s, n in ch) or not any(s <= 900 < s + n for _, s, n in ch):
            bad.append('choose: %s, want two windows, over frames 300 and 900' % ch)
        one = choose([('person.rzx', sc)], {'frames': 50, 'states': 1, 'total': 50})
        if len(one) != 1 or one[0][2] > 50:
            bad.append('choose: limits not kept: %s' % one)
        # replay: the decoded keys from the start state give the person's frames exactly
        txt = script(dec[:600])
        if steps_of(txt) and sum(n for _, n in steps_of(txt)) != 600:
            bad.append('script: %d frames, want 600' % sum(n for _, n in steps_of(txt)))
        fr, dg, cov = play(z, txt, 600)
        if [f[0] for f in fr] != [f[0] for f in frames[:600]]:
            bad.append('play: the decoded keys do not give the recording\'s frames')
        if not any(0x8100 <= a < 0x8103 for a in cov):
            bad.append('play: site 1 not reached')
        st = [{'name': 'game.z80', 'keys': txt, 'frames': 600, 'hashes': dg}]
        out = os.path.join(t, 'finish_proof_1.rzx')
        if synthesize(st, t, t)[1]:
            bad.append('synthesize: the proof does not replay to its own digests')
        if scan(out, rng)[310][0] != frozenset([0]):
            bad.append('synthesize: the made-up recording does not reach site 1 where the person\'s did')
        # negative controls: a changed script, a changed state, a lost digest
        for what, s2 in (('script', dict(st[0], keys=txt.replace('Q 20', 'Q 19, wait 1'))),
                         ('digest list', dict(st[0], hashes=dg[:-1]))):
            if not synthesize([s2], t, t)[1]:
                bad.append('negative: a changed %s replays clean' % what)
        sp = os.path.join(t, 'spoilt.z80')
        r2 = bytearray(orig)
        r2[0x5000 - 0x4000] = 1
        from skoolkit.snapshot import write_snapshot
        write_snapshot(sp, list(r2), ('pc=32768', 'sp=65000'), ('iff=0',), '48K')
        if not synthesize([dict(st[0], name='spoilt.z80')], t, t)[1]:
            bad.append('negative: a changed state replays clean')
        # the pack: same bytes -> same pack; its states come back with their MD5s; a swapped state is caught
        u = os.path.join(t, 'u')
        os.makedirs(u)
        pack([z, sp], os.path.join(u, 'p.tar.xz'))
        pk = {'name': 'p.tar.xz', 'md5': _md5(os.path.join(u, 'p.tar.xz'))}
        pack([sp, z], os.path.join(t, 'p2.tar.xz'))
        if _md5(os.path.join(t, 'p2.tar.xz')) != pk['md5']:
            bad.append('pack: the same states give a different pack')
        if unpack({'pack': pk, 'states': [dict(st[0], md5=_md5(z))]}, u) or _md5(os.path.join(u, 'game.z80')) != _md5(z):
            bad.append('unpack: the state does not come back')
        if not unpack({'pack': pk, 'states': [dict(st[0], md5=_md5(sp))]}, u):
            bad.append('negative: unpack takes a state that is not the MD5 the proof says')
        if 'pack MD5 mismatch' not in ' '.join(unpack({'pack': dict(pk, md5='0' * 32), 'states': []}, u)):
            bad.append('negative: a pack that is not the MD5 the proof says is unpacked')
        # compare(): pass stays pass, counts never fall; choice(): proof, recording, skip
        rep = ('Units     : plot hook ok 320; negative controls: 8 of 8 caught\nVerify    : finish_proof.rzx 2400 frames, 1,200 '
               'plots -> IDENTICAL\nPlain     : x.nex 6ba376a3ec32d7ed6991766e3c3c8233 7 frames\nROM paths : 655 ROM bytes used\n'
               '            a.nex: 2400 frames\n')
        exp = {'checks': {'replay': ['pass', 10], 'negative controls': ['pass', 8], 'boot': ['not applicable', None]},
               'report': report_counters(rep)}
        if exp['report'] != {'Units: plot hook ok #': [320], 'Units: negative controls: # of # caught': [8, 8],
                             'Verify: finish_proof.rzx # frames': [2400], 'Verify: # plots': [1200],
                             'ROM paths: # ROM bytes used': [655], 'ROM paths: a.nex: # frames': [2400]}:
            bad.append('report counters: %s' % exp['report'])
        ck = {'checks': [dict(check='replay', status='pass', required=True, coverage={'count': 12}),
                         dict(check='negative controls', status='pass', required=True, coverage={'count': 8}),
                         dict(check='boot', status='pass', required=True, coverage={})]}
        if compare(exp, ck, rep):
            bad.append('compare: a run as good as expected fails: %s' % compare(exp, ck, rep))
        if len(compare(exp, ck, rep.replace('1,200 plots', '1,199 plots'))) != 1:
            bad.append('compare: a report counter that fell passes')
        ck['checks'][0]['coverage']['count'] = 9
        ck['checks'][1]['status'] = 'incomplete'
        if len(compare(exp, ck, rep)) != 2 or len(compare(exp, {'checks': []}, rep)) != 3 or not compare(exp, None):
            bad.append('compare: lost coverage, an incomplete check or a missing one passes')
        r = {'outputs': {'plain': {'md5': 'a'}}, 'inputs': {'recordings': [{'name': 'p.rzx', 'md5': 'b'}]},
             'finish_proof': {'states': st, 'build': {'plain': 'a'}, 'from': [{'name': 'p.rzx', 'md5': 'b'}],
                              'sites': {'recording': 2, 'proof': 2, 'of': 2}}}
        # negative controls: a proof made for another build, from another recording, or short of a site is not replayed
        fpv = r['finish_proof']
        for what, r2 in (('build', dict(r, outputs={'plain': {'md5': 'c'}})),
                         ('recording', dict(r, inputs={'recordings': [{'name': 'p.rzx', 'md5': 'c'}]})),
                         ('partial', dict(r, finish_proof=dict(fpv, sites={'recording': 2, 'proof': 1, 'of': 2})))):
            if [choice(r2, True, True)[0], choice(r2, True, False)[0]] != ['recording', 'skip'] or not stale(r2):
                bad.append('negative: a proof for another %s is replayed' % what)
        if stale(r) or 'stale' not in stale(dict(r, outputs={'plain': {'md5': 'c'}})):
            bad.append('stale(): %s' % stale(r))
        if len(choose([('person.rzx', sc)], dict({'frames': 200}, **CAP))) != 2:
            bad.append('choose: the cap does not reach both sites')
        want = [((r, True, True, False), 'proof'), ((r, True, True, True), 'recording'), ((r, False, True, False), 'recording'),
                ((r, False, False, False), 'skip'), (({}, False, True, False), 'recording'), (({}, False, False, False), 'skip')]
        got = [choice(*a)[0] for a, _ in want]
        if got != [w for _, w in want]:
            bad.append('choice: %s, want %s' % (got, [w for _, w in want]))
    finally:
        shutil.rmtree(t, ignore_errors=True)
    return bad


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(prog='python -m nexclash.finproof', description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    mk = sub.add_parser('make')
    mk.add_argument('game')
    mk.add_argument('--reference', default=None)
    mk.add_argument('--work', default=None)
    for k in LIMITS:
        mk.add_argument('--' + k, type=int, default=LIMITS[k])
    sh = sub.add_parser('show')
    sh.add_argument('game')
    sub.add_parser('selfcheck')
    a = ap.parse_args(argv)
    if a.cmd == 'selfcheck':
        bad = selfcheck()
        print('\n'.join(bad) or 'finproof selfcheck: OK')
        return 1 if bad else 0
    if a.cmd == 'show':
        print('\n'.join(show(a.game)))
        return 0
    from . import common
    src = a.reference or common.reference_dir()
    if not os.path.isdir(src):
        print('finproof: no reference folder (set NEXCLASH_REFERENCE or pass --reference)')
        return 1
    work = tempfile.mkdtemp(prefix='nexclash_finproof_', dir=a.work)
    fp, bad = make(a.game, src, work, {k: getattr(a, k) for k in LIMITS})
    print('\n'.join('FAIL ' + b for b in bad) or 'finish proof: written (%s)' % a.game)
    print('run folder: %s' % work)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
