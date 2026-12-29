"""Recording proof: does a person's recording hold the file to process? By content only, never by file name.

    prove(file_path, rzx_path) -> {'hit', 'total', 'need', 'ratio', 'ok', 'line', 'segment', 'frame', 'written', 'parts'}
    python -m nexclash.recproof FILE RECORDING      one line; exit 0 proved, 1 not proved, 2 unreadable
    python -m nexclash.recproof --all FOLDER RECORDING      every snapshot and tape of the folder, the best first

The file to process is cut into 256-byte chunks (a snapshot: its RAM from 0x5B00 up, every bank of a 128K one; a tape: every data
block of 256 bytes or more, flag and checksum bytes left out). A chunk with 8 distinct byte values or fewer (fill, blank
screen, zero runs) is left out: it would be found anywhere. The recording's own start snapshot (its first snapshot block,
else the later block that holds most) gives the RAM searched: 0x4000-0xFFFF plus every 128K RAM bank. The proof holds when at least `need` chunks are found:
MIN_CHUNKS, half the chunks for a small file (at least MIN_SMALL), or for a 128K file's many the same share (SHARE). A
snapshot file taken before the game unpacked itself (a loader's state, a title before it) is run for a while (played())
and counted again: the game it becomes is what the recording holds or does not. A tape whose blocks are not stored as they lie in RAM
is loaded (tape2snap) and counted again. A recording that starts before the game unpacked itself holds long spans of the file but
too few chunks: it is replayed on (REPLAY) and counted there. A recording made on another release (another
publisher's dump, a per-part load of a 128K file) shares only loader and font chunks: seen 9 to 10 of about 150. Another build of
the same game shares its graphics too, seen 71 of 164: under WEAK the code the recording runs must be the file's as well (probe()); a tape can hold it packed, so there the unknown code
must also stand in the file with other addresses (akin()).
Proved past its start (`segment`, `frame`), or one of several `parts` that do not follow on: part() writes the recording from there, and that is the one to use.

Stage A0 (tools/runner.py) runs it before the survey. A failed proof drops the recording and the machine plays the file to
process instead (never an owner question). It reads only the two files given; it looks for nothing else. beside() and --all read the given folder's files too, to name
another that holds far more of the recording: a proof says the file is in it, not that no other title fits it better.

Chunks prove most of the code, not every byte. code_diff() compares the code the recording runs with the file, byte by byte,
and splits the differences: bytes the game itself writes (a self-modified operand, a saved pointer, a routine it builds in
RAM) and code the file holds at another place (not yet moved to where it runs) are its state, not a patch; what is left is a patch (a trainer, a POKE) or another edition. probe() runs the first
frames of the recording for it, so another edition is known before the survey.
"""
import gc
import os
import sys
import tempfile

CHUNK = 256
MIN_DISTINCT = 9            # byte values a chunk needs to count (8 or fewer: fill or blank, found anywhere)
MIN_CHUNKS = 64             # chunks of the file found in the recording's start RAM for a proof
SHARE = 0.43                # of a file with more chunks than a 48K one holds (165)
RUN_FRAMES = 2000           # a file is run this long, a key of RUN_KEYS every 60 frames (N: no trainer), to see the game it becomes
RUN_KEYS = ('ENTER', 'SPACE', '0', 'N', '1', '2', 'S')
MIN_SMALL = 8               # a small file (under 2 * MIN_CHUNKS chunks) needs half its chunks, at least this many
TAPE_UNLIKE = 16            # bytes of a tape's chunk that may differ from the RAM where it lies (pokes, variables)
LOADED_MIN = 64             # bytes of code the tape's blocks do not cover, before its loaded state is compared there
LOADED_UNLIKE = 0.02        # of those, at most this share may differ: else the state is not the game as the recording holds it
BESIDE, BESIDE_MIN = 1.5, 32   # beside(): another file holding this many times the chunks, and this many more, is named
SNAPSHOTS = ('.z80', '.sna', '.szx')
TAPES = ('.tap', '.tzx')
WEAK = 0.75                 # a proof on a smaller share of the chunks holds only when the code the recording runs is the file's too
SPAN = 8                    # chunks in a row found: the recording may start before the rest was unpacked, so it is replayed on
REPLAY = (25, 50, 100, 200, 500, 1000, 2000)       # the frames it is then looked at
SHORT = 3000                # frames: a part shorter than a minute is said to be, perhaps, an intro
AKIN = 0.3                  # a tape's other build: this share of the unknown code stands in the file in short pieces (its operands differ)
CONTINUES = 0.9             # a later snapshot block with this share of the RAM the block before ended with goes on from it


def chunks(data):
    """The 256-byte chunks of data (aligned, the tail left out) with more than 8 distinct byte values."""
    data = bytes(data)
    return [data[k:k + CHUNK] for k in range(0, len(data) - CHUNK + 1, CHUNK) if len(set(data[k:k + CHUNK])) >= MIN_DISTINCT]


def _snapshot(path):
    from skoolkit.snapshot import Snapshot
    return Snapshot.get(path)


def snapshot_ram(path):
    """The RAM a snapshot holds: 0x4000-0xFFFF (the paged-in view) and, for 128K, every RAM bank after it."""
    m = _snapshot(path).memory
    ram = bytes(m[0x4000:0x10000])
    banks = getattr(m, 'banks', None)
    if banks:
        ram += b''.join(bytes(b) for b in banks if b is not None)
    return ram


def is_tape(path):
    with open(path, 'rb') as f:
        return f.read(8).startswith(b'ZXTape!') or path.lower().endswith(TAPES)


def tape_blocks(path):
    """The data blocks of 256 bytes or more, flag and checksum bytes left out."""
    from .tapeclass import read_blocks
    with open(path, 'rb') as f:
        return [bytes(blk[1:-1]) for _, blk in read_blocks(f.read())[1] if len(blk) >= CHUNK]


def tape_image(path, mem, where=None):
    """The tape laid over the recording's RAM `mem` where its own blocks lie -> (the image, how many bytes of it are the tape's).
    where: a set the tape's addresses are added to.
    A block's place is the one half its chunks (4 at least) are found at; a packed block has none, and `mem` stays there."""
    out, laid = bytearray(mem), set()
    for blk in tape_blocks(path):
        places, n = {}, 0
        for k in range(0, len(blk) - CHUNK + 1, CHUNK):
            c = blk[k:k + CHUNK]
            if len(set(c)) >= MIN_DISTINCT:
                n += 1
                at = mem.find(c, 0x4000)
                if at >= 0:
                    places[at - k] = places.get(at - k, 0) + 1
        at = max(places, key=places.get, default=None)
        if at is None or places[at] < max(4, n / 2):
            continue
        for k in range(0, len(blk), CHUNK):                      # a chunk mostly unlike the RAM there is not what was loaded last
            lo, hi = max(0x4000, at + k), min(len(mem), at + k + CHUNK, at + len(blk))
            if lo < hi and sum(a != b for a, b in zip(mem[lo:hi], blk[lo - at:hi - at])) <= TAPE_UNLIKE:
                out[lo:hi] = blk[lo - at:hi - at]
                laid.update(range(lo, hi))
    if where is not None:
        where.update(laid)
    return bytes(out), len(laid)


def from_loaded(mem, path, ref, code):
    """tape_image() compares nothing where the tape's blocks do not lie as they are (packed, or a chunk patched all over). There
    the tape's loaded state, else that state run on (played()), fills in `ref`, but only when it is the same game in the same form:
    at most LOADED_UNLIKE of those bytes differ. A byte the state holds as 0, or among bytes that mostly differ, says nothing."""
    laid = set()
    tape_image(path, mem, laid)
    out = [a for a in code if a not in laid]
    if len(out) < LOADED_MIN:
        return ref
    states = []
    for k, (_, z80) in enumerate(loaded(path)):
        states.append(_state(path, k, z80, False))
        if _unlike(mem, states[-1], out) > LOADED_UNLIKE * len(out):
            states.append(_state(path, k, z80, True))
    st = min((s for s in states if s), key=lambda s: _unlike(mem, s, out), default=None)
    if st is None or _unlike(mem, st, out) > LOADED_UNLIKE * len(out):
        return ref
    full = bytearray(ref)
    for a in out:
        # 24 of the 32 bytes round it the same: a POKE, not a stack or a table the two states hold differently
        if a < len(st) and st[a] != mem[a] and st[a] and sum(x == y for x, y in zip(mem[a - 16:a + 16], st[a - 16:a + 16])) >= 24:
            full[a] = st[a]
    return bytes(full)


def _state(path, k, z80, run, cache={}):
    """The flat RAM of the tape's loaded state `k`, run: played on (played()). Kept: probe() asks again every few seconds."""
    key = os.path.abspath(path), os.path.getsize(path), os.path.getmtime(path), k, run
    if key not in cache:
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, 'loaded.z80')
            with open(p, 'wb') as f:
                f.write(z80)
            cache[key] = played(p) if run else _flat(_snapshot(p))
    return cache[key]


def _unlike(mem, state, addresses):
    """How many of these bytes differ (one the state does not hold counts as differing)."""
    return sum(a >= len(state) or mem[a] != state[a] for a in addresses)


def tape_laid(snapshot, path):
    """How many bytes of the tape lie in the snapshot's RAM as they are on it (0: packed, nothing to compare)."""
    return tape_image(path, _flat(_snapshot(snapshot)))[1]


def file_chunks(path):
    """The chunks of the file to process: a snapshot by its RAM from 0x5B00 (past the screen and system variables; 128K: the
    banks not paged in too, as the recording's RAM is searched in every bank), a tape by
    its data blocks. The format is read from the content first (a TZX signature), then the extension."""
    if is_tape(path):
        return [c for blk in tape_blocks(path) for c in chunks(blk)]
    s = _snapshot(path)
    ram, out = s.ram(-1), chunks(bytes(s.memory[0x5B00:0x10000]))
    if len(ram) == 0x20000:
        paged = (s.out7ffd or 0) & 7
        for b in {0, 1, 3, 4, 6, 7} - {paged}:
            out += chunks(bytes(ram[b * 0x4000:(b + 1) * 0x4000]))
    return out


def played(path, cache={}):
    """The flat RAM (_flat()) of a snapshot file after RUN_FRAMES with RUN_KEYS pressed in turn: a file saved before the game unpacks
    or moves itself then holds its running code. b'' for a tape, or a file the simulator cannot run."""
    if is_tape(path):
        return b''
    key = os.path.abspath(path), os.path.getsize(path), os.path.getmtime(path)
    if key not in cache:
        from . import simrun

        class Last:
            sim = None

            def on_sim(self, sim):
                self.sim = sim

            def before(self, pc):
                pass
        last = Last()
        keys = ','.join('%d-%d:%s' % (20 + 60 * k, 26 + 60 * k, RUN_KEYS[k % len(RUN_KEYS)]) for k in range(RUN_FRAMES // 60))
        try:
            simrun.run(path, None, last, frames=RUN_FRAMES, keys=keys)
            m = last.sim.memory
            banks = getattr(m, 'banks', None)
            top = b''.join(map(bytes, banks)) if banks and banks[0] is not None else bytes(m[a] for a in range(0xC000, 0x10000))
            cache[key] = bytes(m[a] for a in range(0xC000)) + top
        except Exception:      # noqa: BLE001 - a second look: without it the file's own RAM decides
            cache[key] = b''
    return cache[key]


def flat_chunks(flat):
    """file_chunks() of a flat RAM: 0x5B00-0xBFFF, then every bank from 0xC000 up but 5 and 2, seen already."""
    top = range(0xC000, len(flat), 0x4000)
    return chunks(flat[0x5B00:0xC000]) + [c for k, a in enumerate(top) if len(top) == 1 or k not in (2, 5) for c in chunks(flat[a:a + 0x4000])]


def need(total):
    if total > 165:
        return int(total * SHARE + .5)
    return MIN_CHUNKS if total >= 2 * MIN_CHUNKS else max(MIN_SMALL, (total + 1) // 2)


def need_of_tape(total, ram):
    """need() of a tape that holds more than fits in the RAM (levels loaded later): of what the recording's RAM can hold."""
    held = len(chunks(ram[:0xC000]) if len(ram) <= 0x18000 else {*chunks(ram)})
    return min(need(total), max(MIN_CHUNKS, need(held))) if total > held else need(total)


def start_file(rzx_path, folder, index=0):
    """The recording's snapshot block `index` written into folder, with its extension -> path."""
    from . import rzx as rzxmod
    out, ext = rzxmod.extract(rzx_path, os.path.join(folder, 'start%d' % index), index)
    gc.collect()                                  # PyPy closes (and writes out) a dropped file only here; Windows moves no open file
    os.replace(out, out + '.' + ext)
    return out + '.' + ext


def start_z80(rzx_path, out):
    """The recording's start state as a .z80, whatever kind of snapshot it holds -> out (rzx.extract_z80, for every interpreter)."""
    from types import SimpleNamespace
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import from_snapshot, get_state
    from skoolkit.snapshot import Snapshot, write_snapshot
    with tempfile.TemporaryDirectory() as td:
        got = start_file(rzx_path, td)
        if got.endswith('.z80'):
            with open(got, 'rb') as f, open(out, 'wb') as g:
                g.write(f.read())
            return out
        s = Snapshot.get(got)
        sim = from_snapshot(Simulator, s)
        sim.set_tracer(SimpleNamespace(border=s.border, outfe=s.border, ay=s.ay or [0] * 16, outfffd=s.outfffd or 0))
        write_snapshot(out, *get_state(sim))
    return out


def recording_ram(rzx_path, index=0):
    with tempfile.TemporaryDirectory() as td:
        return snapshot_ram(start_file(rzx_path, td, index))


def _segments(rzx_path):
    """-> (the bytes before the first snapshot block, [the bytes of each snapshot block and what follows it])."""
    from . import rzx as rzxmod
    with open(rzx_path, 'rb') as f:
        d = f.read()
    head, segs, i = bytearray(d[:10]), [], 10
    while i < len(d):
        n = rzxmod._block_length(d, i, rzx_path)
        if d[i] == 0x30:
            segs.append(bytearray())
        (segs[-1] if segs else head).extend(d[i:i + n])
        i += n
    return bytes(head), [bytes(x) for x in segs]


def _sim_ram(m):
    """A simulator's RAM in snapshot_ram()'s order."""
    banks = getattr(m, 'banks', None)
    return bytes(m[a] for a in range(0x4000, 0x10000)) + (b''.join(map(bytes, banks)) if banks and banks[0] is not None else b'')


class Moving:
    """How much of a stretch of a recording looks like play, from its shown screen every STEP frames: `score` = the looks at which
    something small changed (a figure moves; not a still menu, not a picture being drawn), `cells` = the character cells where it did
    (a cursor or a flashing line stays in a few)."""
    STEP, SMALL, LARGE = 4, 3, 1200              # frames; bitmap bytes that changed since the last look

    def __init__(self, stop=None):
        self.stop, self.last, self.score, self.looks, self.cells = stop, None, 0, 0, set()

    def __call__(self, n, m):
        if n % self.STEP or self.stop and n >= self.stop:
            return
        banks = getattr(m, 'banks', None)
        now = bytes(banks[7 if getattr(m, 'o7ffd', 0) & 8 else 5][:6144]) if banks and banks[5] is not None else bytes(m[0x4000:0x5800])
        if self.last is not None:
            self.looks += 1
            if now != self.last:
                diff, was = [], self.last
                for r in range(0, 6144, 32):              # row by row: most rows are alike, and this runs thousands of times
                    if now[r:r + 32] != was[r:r + 32]:
                        diff += [i for i in range(r, r + 32) if now[i] != was[i]]
                        if len(diff) > self.LARGE:
                            break
                if self.SMALL <= len(diff) <= self.LARGE:
                    self.score += 1
                    self.cells.update(i & 0x18FF for i in diff)
        self.last = now

    def play(self):
        """The score, 0 when what moved stayed in under PLACES cells or moved in under a fifth of the looks."""
        return self.score if len(self.cells) >= PLACES and self.score * 5 >= self.looks else 0


PLACES = 60                 # character cells (of 768) in which something must have moved before a part counts as play
CLEARLY = 1.5               # a later part is taken for the survey when its play is this many times the first part's


def _replayed(rzx_path, frames, watch=None):
    """{frames played: RAM} of a recording; where it loses sync, those before it. watch(frame, memory): called at every frame."""
    from . import rzx as rzxmod
    out, last = {}, max(frames)

    def look(n, m):                               # rzx.scan counts from 0
        if watch:
            watch(n, m)
        if n + 1 in frames:
            out[n + 1] = _sim_ram(m)
        return n + 1 >= last
    try:
        rzxmod.scan(rzx_path, look)
    except Exception:          # noqa: BLE001 - SkoolKitError: the frames before it still count
        pass
    return out


def parts(rzx_path, watch=None):
    """[(first block, the block after its last, frames)]: the stretches of a recording that replay without a break. A later snapshot
    block is an emulator's autosave when its RAM is what the replay holds there; else (a tape loaded in between) it is a new start,
    and a replay that strips it loses sync there. The toolkit's own recorder starts every episode anew: one part.
    watch(block): a frame watcher for that block's replay, or None (play_parts())."""
    from . import rzx as rzxmod
    head, segs = _segments(rzx_path)
    out = []
    with tempfile.TemporaryDirectory() as td:
        one, counts = os.path.join(td, 'one.rzx'), []
        for k, s in enumerate(segs):
            with open(one, 'wb') as f:
                f.write(head + s)
            counts.append(rzxmod.frame_count(one))
        if rzxmod.creator(rzx_path) == 'nexclash' or len(segs) < 2:
            return [(0, len(segs), sum(counts))]
        for k in range(len(segs)):
            goes_on = False
            if k:
                with open(one, 'wb') as f:
                    f.write(head + segs[k - 1])
                end = _replayed(one, (counts[k - 1],), watch and watch(k - 1)).get(counts[k - 1])
                try:
                    ram = recording_ram(rzx_path, k)
                except Exception:      # noqa: BLE001 - an unreadable block starts nothing
                    ram = b''
                goes_on = bool(end and ram) and sum(x == y for x, y in zip(end, ram)) >= CONTINUES * min(len(end), len(ram))
            if goes_on or k and not counts[k]:
                out[-1] = (out[-1][0], k + 1, out[-1][2] + counts[k])
            else:
                out.append((k, k + 1, counts[k]))
    return out


def play_parts(rzx_path, stop=None):
    """[{'segment', 'frames', 'moving', 'cells', 'play'}] for each part of a recording (parts()), measured over at most `stop` frames of
    it, from the replay parts() makes anyway; the last block, which that never replays, is replayed when it could still win."""
    seen = {}
    pieces = parts(rzx_path, lambda k: seen.setdefault(k, Moving(stop)))
    if len(pieces) < 2:
        return []
    head, segs = _segments(rzx_path)
    k = len(segs) - 1
    best = max((m.play() for m in seen.values()), default=0)
    if k not in seen and min(pieces[-1][2], stop or pieces[-1][2]) // Moving.STEP > best * PREFER:
        with tempfile.TemporaryDirectory() as td:
            one = os.path.join(td, 'one.rzx')
            with open(one, 'wb') as f:
                f.write(head + segs[k])
            _replayed(one, (min(stop or 1 << 30, pieces[-1][2]),), seen.setdefault(k, Moving(stop)))
    out = []
    for a, b, n in pieces:
        ms = [seen[j] for j in range(a, b) if j in seen]
        out.append({'segment': a, 'frames': n, 'moving': sum(m.score for m in ms) * Moving.STEP,
                    'cells': len(set().union(*(m.cells for m in ms))) if ms else 0, 'play': sum(m.play() for m in ms) * Moving.STEP})
    return out


PREFER = 0.8                # of the parts with this share of the most play, the first is taken
LEAST = 1000                # frames of play (20 s) a later part needs: less can be an intro or an ending


def best_part(measured):
    """The index in play_parts() of the part to survey: the first one unless a later one holds clearly more play."""
    most = max(p['play'] for p in measured)
    if most < LEAST or most <= CLEARLY * measured[0]['play']:
        return 0
    return next(i for i, p in enumerate(measured) if p['play'] >= PREFER * most)


def part(rzx_path, out, segment=0, frame=0):
    """Write the recording from snapshot block `segment` (0 = the first), `frame` frames on, to `out` -> out: the blocks of its
    part (parts()), never one that starts anew."""
    import skoolkit.rzxplay as rp
    from . import rzx as rzxmod
    head, segs = _segments(rzx_path)
    keep = segs[segment:next(b for a, b, _ in parts(rzx_path) if a <= segment < b)]
    with tempfile.TemporaryDirectory() as td:
        one = os.path.join(td, 'one.rzx')
        if not frame:
            with open(out, 'wb') as f:
                f.write(head + b''.join(keep))
            return out
        with open(one, 'wb') as f:
            f.write(head + b''.join(keep))
        ctx, rest = rzxmod._replay(one, stop=frame)
        rp.write_rzx(out, ctx, rest)
    return out


def written_before(rzx_path, segment, frame):
    """[[lo, hi]] (flat) of the RAM the game wrote in the frames part() leaves out: its own state, never a patch."""
    from . import memscan, simrun
    head, segs = _segments(rzx_path)
    sc = memscan.Scanner(None, [])
    with tempfile.TemporaryDirectory() as td:
        one = os.path.join(td, 'one.rzx')
        with open(one, 'wb') as f:
            f.write(head + segs[segment])
        simrun.play_rzx(one, sc, stop=frame)
    return written_ranges(sc.flags, [[0x4000, len(sc.flags) - 1]], memscan.WRITE)


def loaded(path, cache={}):
    """[(machine, the bytes of a .z80)] a tape gives when it is loaded as each machine loads it; [] when it does not load."""
    key = os.path.abspath(path), os.path.getsize(path), os.path.getmtime(path)
    if key not in cache:
        from . import tape2snap
        cache[key] = []
        for machine in ('48', '128'):
            with tempfile.TemporaryDirectory() as td:
                out = os.path.join(td, 'loaded.z80')
                try:
                    if tape2snap.convert(path, out, machine, entry=False)['z80']:
                        with open(out, 'rb') as f:
                            cache[key].append((machine, f.read()))
                except Exception:      # noqa: BLE001 - a second look: without it the tape's own blocks decide
                    pass
    return cache[key]


def _found(cs, ram):
    """-> (chunks found in ram, the longest row of them)."""
    hit = row = best = 0
    for c in cs:
        row = row + 1 if c in ram else 0
        hit, best = hit + (row > 0), max(best, row)
    return hit, best


def rank(paths, rzx_path):
    """[(prove() result, path)] of the files that can be read, the one that holds most of the recording first."""
    out = []
    for p in paths:
        try:
            out.append((prove(p, rzx_path), p))
        except Exception:      # noqa: BLE001 - an unreadable file holds nothing
            continue
    return sorted(out, key=lambda x: (x[0]['ok'], x[0]['hit'], x[0]['ratio']), reverse=True)


def files_in(folder):
    """The snapshots and tapes of a folder."""
    return [os.path.join(folder, f) for f in sorted(os.listdir(folder)) if f.lower().endswith(SNAPSHOTS + TAPES)
            and os.path.isfile(os.path.join(folder, f))]


def beside(file_path, rzx_path, result):
    """'' or a warning: another file in the file's own folder holds far more of the recording than the proved `result`, so the
    recording may play that other title. A copy of the recording's own start state says nothing and is left out."""
    start, others = recording_ram(rzx_path), []
    for p in files_in(os.path.dirname(os.path.abspath(file_path))):
        try:
            if not os.path.samefile(p, file_path) and (is_tape(p) or snapshot_ram(p) != start):
                others.append(p)
        except Exception:      # noqa: BLE001 - an unreadable file holds nothing
            continue
    for r, p in rank(others, rzx_path)[:1]:
        if r['ok'] and r['hit'] >= BESIDE * result['hit'] and r['hit'] - result['hit'] >= BESIDE_MIN:
            return ('WARNING: %s, beside the file to process, holds far more of this recording (%d chunks against %d): see which '
                    'title the recording plays (`--all FOLDER RECORDING` lists every file)' % (os.path.basename(p), r['hit'], result['hit']))
    return ''


def prove(file_path, rzx_path):
    """-> {'hit', 'total', 'need', 'ratio', 'ok', 'line', 'segment', 'frame'}; segment (0 = the first) and frame say from where
    the recording holds the file (part()). Raises ValueError / OSError when either file cannot be read."""
    with tempfile.TemporaryDirectory() as td:
        return _prove(file_path, rzx_path, td)


def _prove(file_path, rzx_path, folder):
    cs, starts, tape = file_chunks(file_path), [recording_ram(rzx_path)], is_tape(file_path)
    forms = [('', file_path, cs)]                                # (what was counted, the file its code is compared with, chunks)

    def look(form, segment, ram, frame=0):
        what, code, c = form
        hit, row = _found(c, ram)
        n = need_of_tape(len(c), ram) if tape and code == file_path else need(len(c))
        return {'what': what, 'code': code, 'hit': hit, 'total': len(c), 'need': n, 'row': row, 'segment': segment,
                'frame': frame, 'ok': bool(c) and hit >= n}

    def best(rows):
        """The most of the file; the same: the earliest."""
        return max(rows, key=lambda r: (r['ok'], r['hit'] / max(1, r['total']), -r['segment'], -r['frame']))

    def load():
        for machine, z80 in loaded(file_path) if tape and len(forms) == 1 else ():
            p = os.path.join(folder, 'loaded%s.z80' % machine)
            with open(p, 'wb') as f:
                f.write(z80)
            forms.append((', loaded as a %sK machine loads it,' % machine, p, file_chunks(p)))
    first = got = look(forms[0], 0, starts[0])
    if not got['ok']:                             # a file saved before its game unpacked itself: the game it becomes
        run = flat_chunks(played(file_path))
        if run:
            forms.append((', run for %d frames,' % RUN_FRAMES, file_path, run))
        load()
        got = best([look(f, 0, starts[0]) for f in forms])
    if not got['ok']:                             # a recording of several parts: the one that holds most of the file
        for k in range(1, len(_segments(rzx_path)[1])):
            try:
                starts.append(recording_ram(rzx_path, k))
            except Exception:  # noqa: BLE001 - an unreadable later block holds nothing
                starts.append(b'')
        got = best([look(f, k, r) for f in forms for k, r in enumerate(starts)])
    if not got['ok'] and got['row'] >= SPAN and not start_file(rzx_path, folder, got['segment']).endswith('.sna'):      # (no .sna: SkoolKit cannot cut it) it starts before its game unpacked itself: replayed on
        one, (head, segs) = os.path.join(folder, 'one.rzx'), _segments(rzx_path)
        with open(one, 'wb') as f:
            f.write(head + segs[got['segment']])
        got = best([got] + [look(f, got['segment'], r, n) for n, r in _replayed(one, REPLAY).items() for f in forms])
    if not got['ok']:
        got = first
    pieces = parts(rzx_path) if got['ok'] else []
    if len(pieces) > 1 and not got['frame']:      # several starts of the same program: the longest (a first one is often an intro)
        same = [(n, -k) for k, _, n in pieces for r in [look((got['what'], got['code'], next(f[2] for f in forms if f[0] == got['what'])), k,
                                                             recording_ram(rzx_path, k))] if r['ok'] and r['hit'] >= 0.9 * got['hit']]
        if same:
            k = -max(same)[1]
            starts += [b''] * (k + 1 - len(starts))
            starts[k] = recording_ram(rzx_path, k)
            got = look((got['what'], got['code'], next(f[2] for f in forms if f[0] == got['what'])), k, starts[k])
    other, before = None, written_before(rzx_path, got['segment'], got['frame']) if got['ok'] and got['frame'] else []
    if got['ok'] and got['hit'] < WEAK * got['total']:           # graphics alone can be that many: the code it runs decides
        load()                                    # a tape's blocks are laid only where they are alike: its loaded state is compared
        if tape and got['code'] == file_path and not got['frame']:        # (a load as the wrong machine holds next to nothing: the fuller one)
            full = max([look(f, got['segment'], starts[got['segment']]) for f in forms if f[1] != file_path], key=lambda r: r['hit'], default=got)
            got = full if full['ok'] else dict(got, code=full['code'])
        at = part(rzx_path, os.path.join(folder, 'part.rzx'), got['segment'], got['frame']) if got['segment'] or got['frame'] or len(pieces) > 1 else rzx_path
        code = probe(start_file(at, folder), at, got['code'], also=b'\0'.join(tape_blocks(file_path)) if tape else None, written=before)
        # a tape's code can be packed until play: unknown code is another build's only when the file holds it in pieces
        other = code if code and code['other'] and (not tape or code['akin'] >= AKIN) else None
    hit, total, ratio = got['hit'], got['total'], got['hit'] / got['total'] if got['total'] else 0.0
    where = 'start RAM' if not (got['segment'] or got['frame'] or len(pieces) > 1) else 'RAM at frame %d of segment %d of %d' % (
        got['frame'], got['segment'] + 1, len(_segments(rzx_path)[1]))
    ok = got['ok'] and not other
    line = ('%d/%d chunks of %s%s in the recording\'s %s (%.0f%%; needs %d): %s' % (
        hit, total, os.path.basename(file_path), got['what'], where, 100 * ratio, got['need'],
        'proved, the recording holds the file to process' if ok else
        'NOT proved, the recording is of another build: in its first %d frames %d code bytes that nothing in the game writes differ from '
        'the file' % (other['frames'], other['differ']) if other else 'NOT proved, the recording is of another release'))
    if ok and len(pieces) > 1:
        frames, whole = next(n for a, b, n in pieces if a <= got['segment'] < b), sum(n for _, _, n in pieces)
        if frames < SHORT and 2 * frames < whole:
            line += ('. WARNING: that part is only %d of the recording\'s %d frames, perhaps a menu or an intro; the other parts hold too '
                     'little of this file (levels loaded in between?): its play is not covered' % (frames, whole))
    return {'hit': hit, 'total': total, 'need': got['need'], 'ratio': round(ratio, 3), 'ok': ok, 'line': line,
            'segment': got['segment'], 'frame': got['frame'], 'written': before, 'parts': len(pieces)}


CODE_MAX = 256              # more differing code bytes than this: another edition or packed code, not a patch
BLOCK_MAX = 0x4000           # differences within this span are one block (one_block())
PROBE_FRAMES = 1500         # the probe's frames: under a minute, against half an hour of survey
STORES_ED = {0x43, 0x53, 0x63, 0x73}                        # LD (nn),BC / DE / HL / SP


def _flat(snap):
    """A snapshot's RAM as memscan's flat indexes: 0-0xBFFF, then 0xC000-0xFFFF (48K) or the eight banks (128K)."""
    ram = snap.ram(-1)
    return bytes(snap.memory[0:0xC000]) + bytes(ram if len(ram) == 0x20000 else snap.memory[0xC000:0x10000])


def stored(mem, ref, addresses):
    """The addresses (flat) an absolute store in the game's code writes (LD (nn),A / HL / BC / DE / SP / IX / IY). The store must
    stand at the same place in both images: a trainer's own, in one of them, says nothing. An address in a 128K bank takes a
    store in that bank, or below 0xC000."""
    out = set()
    for a in addresses:
        bank = (a - 0xC000) // 0x4000 if a >= 0xC000 else None
        cpu = a if bank is None else 0xC000 + (a - 0xC000) % 0x4000
        for back in (0, 1):
            if cpu - back < 0x4000:
                continue
            w = (cpu - back).to_bytes(2, 'little')
            at = mem.find(w, 0x4002)
            while at >= 0 and a not in out:
                p, p2 = mem[at - 1], mem[at - 2]
                n = 1 if p == 0x32 else 2 if p == 0x22 or p2 == 0xED and p in STORES_ED else 0
                if n > back and mem[at - 2:at + 2] == ref[at - 2:at + 2] and (at < 0xC000 or bank is None or (at - 0xC000) // 0x4000 == bank):
                    out.add(a)
                at = mem.find(w, at + 1)
    return out


def written_ranges(flags, executed, bit):
    """[[lo, hi]] of the bytes inside the executed ranges whose flag has `bit` (memscan WRITE)."""
    out = []
    for lo, hi in executed:
        for a in range(lo, min(hi + 1, len(flags))):
            if flags[a] & bit:
                if out and out[-1][1] == a - 1:
                    out[-1][1] = a
                else:
                    out.append([a, a])
    return out


def moved(mem, addresses, ram, size=64):
    """The addresses whose code the file holds elsewhere: inside `size` running bytes found whole in its RAM. Another edition's
    code is not (seen: at most a third of it): its operands name other addresses; nor is a patched byte."""
    held, out = {ram[k:k + size] for k in range(len(ram) - size + 1)}, set()
    for a in addresses:
        if a not in out:
            for lo in range(max(0, a - size + 1), a + 1):
                w = mem[lo:lo + size]
                if w in held and len(set(w)) >= MIN_DISTINCT:
                    out.update(range(lo, lo + size))
                    break
    return out


def _among(mem, later, a):
    """The byte stands in code, not in a fill: 24 of the 32 bytes round it are the same in both, or those right beside it hold 4
    values or more. A file that crashed or cleared its RAM when it was run holds zeros, and a POKE is often a zero."""
    lo = max(0, a - 16)
    m, n = mem[lo:lo + 32], later[lo:lo + 32]
    return sum(x == y for x, y in zip(m, n)) >= 24 or len(set(later[max(0, a - 4):a + 5])) >= 4


def akin(mem, addresses, ram, size=6, sample=300):
    """The share of these code bytes that stand in `ram` as another build's: `size` bytes in a row found, and 20 of the 32 round
    them the same there too (the addresses in the instructions differ, their order does not). Packed code holds such short
    pieces as well, but not in place among its neighbours."""
    addresses = addresses[::max(1, len(addresses) // sample)]
    good = 0
    for a in addresses:
        near = mem[a - 16:a + 16]
        for lo in range(a - size + 1, a + 1):
            w, at = mem[lo:lo + size], -1
            for _ in range(8 if len(set(w)) >= 4 else 0):        # (the first places are enough: a common piece says nothing)
                at = ram.find(w, at + 1)
                if at < 0 or sum(x == y for x, y in zip(near, ram[max(0, at + a - lo - 16):at + a - lo + 16])) >= 20:
                    break
            if at >= 0 and sum(x == y for x, y in zip(near, ram[max(0, at + a - lo - 16):at + a - lo + 16])) >= 20:
                good += 1
                break
    return good / max(1, len(addresses))


def code_diff(snapshot, rzx, clean, executed, written=(), run=True, also=None):
    """-> None when there is nothing to compare (no clean dump, or the snapshot is not the recording's embedded start state),
    else ([(addr, snapshot byte, clean byte)] nothing in the game writes, [the same] the game writes or moves itself). executed, written:
    ranges of memscan's flat indexes (a replay's); the game's absolute stores count as writes too, as a replay does not reach
    every one of them. clean may be a tape: its blocks are compared where they lie in RAM (tape_image()). run: what is left is looked for
    in the file's game once it runs (played()) too. also: more bytes the file holds (a loaded tape's blocks). Addresses from 0x10000 up are 128K banks: 0xC000 + bank * 0x4000 + offset."""
    from . import rzx as rzxmod
    from skoolkit.snapshot import Snapshot
    if not (clean and rzx and os.path.isfile(clean) and os.path.isfile(rzx)):
        return None
    with tempfile.TemporaryDirectory() as td:
        try:
            path, ext = rzxmod.extract(rzx, os.path.join(td, 'start'), 0)
            os.rename(path, path + '.' + ext)
            emb = Snapshot.get(path + '.' + ext).memory[0x4000:0x10000]
        except (ValueError, OSError, IndexError):
            return None
    s = Snapshot.get(snapshot)
    if bytes(s.memory[0x4000:0x10000]) != bytes(emb):
        return None
    mem = _flat(s)
    ref = tape_image(clean, mem)[0] if is_tape(clean) else _flat(Snapshot.get(clean))
    top = min(len(mem), len(ref))
    code = sorted({a for lo, hi in executed for a in range(max(lo, 0x4000), min(hi + 1, top))})
    if is_tape(clean):
        ref = from_loaded(mem, clean, ref, code)
    diff = [a for a in code if mem[a] != ref[a]]
    if not diff:
        return [], []
    own = {a for lo, hi in written for a in range(lo, hi + 1)}
    own |= stored(mem, ref, [a for a in diff if a not in own])
    own |= moved(mem, [a for a in diff if a not in own], (b'\0'.join(tape_blocks(clean)) if is_tape(clean) else snapshot_ram(clean)) + b'\0' + (also or b''))
    left = [a for a in diff if a not in own]
    if run and left:
        later = played(clean)
        own |= {a for a in left if a < len(later) and later[a] == mem[a] and _among(mem, later, a)}
        own |= stored(mem, later, [a for a in left if a not in own]) if later else set()      # a store the file held packed
    rows = [(a, mem[a], ref[a]) for a in diff]
    return [r for r in rows if r[0] not in own], [r for r in rows if r[0] in own]


def one_block(rest, executed):
    """'' or a sentence: the differences nothing writes lie together in one block, too many for a patch, and the rest of the code is
    the same. A level or scenario the game loads or unpacks later looks so, when the file's state stands at its menu."""
    if len(rest) <= CODE_MAX:
        return ''
    at = sorted(r[0] for r in rest)
    cut = len(at) // 100                                  # a variable or two elsewhere says nothing
    lo, hi = at[cut], at[len(at) - 1 - cut]
    ran = sum(min(h, 0x3FFFF) - max(l, 0x4000) + 1 for l, h in executed if h >= 0x4000)
    if hi - lo >= BLOCK_MAX or 4 * len(rest) >= ran:
        return ''
    return ('%d of the %d differing bytes lie in one block, 0x%04X-0x%04X: if the game loads a level there, give a state '
            'with that level loaded (the recording\'s own start state shows which)' % (sum(lo <= a <= hi for a in at), len(rest), lo, hi))


def other_edition(rest, executed):
    """The differences nothing writes are another edition's, not a patch and not one routine built in RAM before the
    recording starts: more than CODE_MAX and a quarter of the code seen running."""
    return len(rest) > CODE_MAX and 4 * len(rest) >= sum(hi - lo + 1 for lo, hi in executed if lo >= 0x4000)


def probe(snapshot, rzx, clean, frames=PROBE_FRAMES, also=None, written=()):
    """The code comparison over the recording's first frames, before any survey -> None (nothing to compare) or
    {'frames', 'differ', 'other'}. It ends as soon as it shows another edition; a smaller difference is left to the survey's
    longer replay, which sees more of the game's own writes. also: more bytes the file holds (code_diff()); 'akin' then says
    how much of the unknown code the file holds in pieces. written: ranges the game wrote before this recording starts."""
    from . import memscan, simrun, survey
    if code_diff(snapshot, rzx, clean, []) is None:
        return None
    out = {'frames': 0, 'differ': 0, 'other': False}

    class Decided(Exception):
        pass

    class Probe(memscan.Scanner):
        def look(self, n, run=False):
            executed = survey.exec_ranges(self.flags, memscan.EXEC)
            rest = code_diff(snapshot, rzx, clean, executed, written_ranges(self.flags, executed, memscan.WRITE) + list(written), run, also)[0]
            if other_edition(rest, executed) and not run:        # said only after the file itself was run
                return self.look(n, run=True)
            out.update(frames=n, differ=len(rest), other=other_edition(rest, executed))
            if also is not None and out['other']:
                out['akin'] = akin(_flat(_snapshot(snapshot)), [r[0] for r in rest], snapshot_ram(clean) + b'\0' + also
                                   if not is_tape(clean) else also)

        def on_frame(self, n):
            if n % 250 == 0:
                self.look(n)
                if out['other']:
                    raise Decided()
    p = Probe(None, [])
    try:
        n = simrun.play_rzx(rzx, p, stop=frames, keep_snapshots='auto')
        p.look(n, run=True)
    except Decided:
        pass
    return out


def planted(folder):
    """A small game that writes its own code (a counted operand, a routine built in RAM), a recording of it in play, and
    files to compare -> paths and ranges: fresh (the file before play), loader (its long routine not yet moved to where it
    runs), crunched (the same routine packed: the file unpacks it when it is run), copy (the recording's start state),
    edition (every routine moved by one byte), cheat (the start state with one POKE)."""
    import random
    import shutil
    from skoolkit.snapshot import write_snapshot
    from . import rzx as rzxmod, survey, memscan, simrun
    rnd = random.Random(9)
    ram = bytearray(0xC000)
    ram[0x7000:0xB000] = bytes(rnd.randrange(256) for _ in range(0x4000))                 # data, the same in every file
    ops = [bytes(rnd.choice((0x04, 0x0C, 0x14, 0x1C, 0x80, 0x81, 0xA8, 0xB1, 0x07, 0x2F)) for _ in range(6)) for _ in range(170)]

    def routine(shift):                           # each LD A,(nn) names an address of this edition
        return b''.join(o + b'\x3A' + (0xB000 + 3 * k - shift).to_bytes(2, 'little') for k, o in enumerate(ops)) + b'\xC9'
    small = ops[0] * 7 + b'\x00' * 5 + b'\xC9'
    main = bytes.fromhex('f3 3e00 3c 320280 210088 1100a0 013000 edb0 cd00a0 cd0090 c30180')     # 0x8001 LD A,n: n is rewritten

    def file(name, edits=(), shift=0, at=0x9000, pc=0x8001):
        m = bytearray(ram)
        m[0x4000:0x4000 + len(main)] = main
        m[0x4800:0x4830] = small                                                            # copied to 0xA000 every pass
        body = routine(shift)
        m[0x5000:0x5000 + len(body)] = bytes(len(body))
        m[at - 0x4000 - shift:at - 0x4000 - shift + len(body)] = body
        m[0x6000:0x6030] = bytes(48)
        for a, v in edits:
            m[a - 0x4000] = v
        p = os.path.join(folder, name)
        write_snapshot(p, list(m), ['PC=%d' % pc, 'SP=65000'], ['iff=0'])
        return p
    built = [(0xA000 + k, b) for k, b in enumerate(small)] + [(0x8002, 77)]     # the state in play
    out = {'fresh': file('fresh.z80'), 'start': file('start.z80', built), 'cheat': file('cheat.z80', built + [(0x9100, 0)]),
           'edition': file('edition.z80', shift=1),
           'loader': file('loader.z80', at=0xA800)}
    raw = routine(0)                              # LD HL,B400; LD DE,9000; loop: LD A,(HL); XOR 55; LD (DE),A; INC HL; INC DE; LD A,D; CP ..; JR NZ; JP 8001
    end = 0x9000 + (len(raw) + 255) // 256 * 256
    unpack = bytes.fromhex('f3 2100b4 110090 7e ee55 12 23 13 7a fe%02x 20f5 c30180' % (end >> 8))
    crunched = bytes(b ^ 0x55 for b in raw.ljust(end - 0x9000, b'\0'))
    out['crunched'] = file('crunched.z80', list(enumerate(bytes(len(raw)), 0x9000)) + list(enumerate(crunched, 0xB400)) + list(enumerate(unpack, 0xBE00)), pc=0xBE00)
    out['copy'] = shutil.copy(out['start'], os.path.join(folder, 'copy.z80'))
    for key, start in (('rzx', 'start'), ('rzx_cheat', 'cheat')):
        out[key] = os.path.join(folder, key + '.rzx')
        rzxmod.write_rzx(out[key], [(open(out[start], 'rb').read(), [(2000, [])] * 6)])
    sc = memscan.Scanner(None, [])
    simrun.play_rzx(out['rzx'], sc)
    out['executed'] = survey.exec_ranges(sc.flags, memscan.EXEC)
    out['written'] = written_ranges(sc.flags, out['executed'], memscan.WRITE)
    return out


def selfcheck():
    """Planted files only: a recording of the file proves; one of another release does not; a blank file proves nothing."""
    import random
    from skoolkit.snapshot import write_snapshot
    from . import rzx as rzxmod
    bad = []
    rnd, frames = random.Random(7), globals()['RUN_FRAMES']
    globals()['RUN_FRAMES'] = 120                    # the planted games unpack at once
    with tempfile.TemporaryDirectory() as t:
        def z80(name, ram, state=()):
            write_snapshot(os.path.join(t, name), list(ram), ['PC=32768', 'SP=65000'], list(state))
            return os.path.join(t, name)

        def rec(name, snap):
            p = os.path.join(t, name)
            rzxmod.write_rzx(p, [(open(snap, 'rb').read(), [(100, [])])])
            return p
        game = bytearray(0xC000)
        game[0x1B00:] = bytes(rnd.randrange(256) for _ in range(0xC000 - 0x1B00))
        other = bytearray(game)
        other[0x1B00:0xA000] = bytes(rnd.randrange(256) for _ in range(0xA000 - 0x1B00))    # same tail (font, loader), new code
        played = bytearray(game)
        played[0x6000:0x6400] = bytes(rnd.randrange(256) for _ in range(0x400))           # a few variables moved on in play
        f = z80('file.z80', game)
        r_same, r_other = rec('same.rzx', z80('played.z80', played)), rec('other.rzx', z80('other.z80', other))
        a, b = prove(f, r_same), prove(f, r_other)
        if not (a['ok'] and a['hit'] >= MIN_CHUNKS and a['total'] == 165):
            bad.append('recproof: a recording of the file was not proved: %s' % a['line'])
        if b['ok'] or b['hit'] >= MIN_CHUNKS:
            bad.append('recproof: a recording of another release was proved: %s' % b['line'])
        c = prove(z80('blank.z80', bytearray(0xC000)), r_same)
        if c['ok'] or c['total']:
            bad.append('recproof: a blank file proved something: %s' % c['line'])
        tap = os.path.join(t, 'file.tap')                           # a tape: its data block's chunks, flag and checksum left out
        body = bytes([0xFF]) + bytes(game[0x1B00:0x5B00]) + bytes([0])
        open(tap, 'wb').write(len(body).to_bytes(2, 'little') + body)
        d = prove(tap, r_same)
        if not (d['ok'] and d['total'] == 64):
            bad.append('recproof: a tape of the file was not proved: %s' % d['line'])
        level = [(0xB600 + k, 1, 2) for k in range(1000)] + [(0x6000, 1, 2)] * 3
        spread = [(0x6000 + 20 * k, 1, 2) for k in range(1000)]
        if '0xB607-0xB9DD' not in one_block(level, [[0x6000, 0xDFFF]]) or one_block(spread, [[0x6000, 0xDFFF]]) \
                or one_block(level[:200], [[0x6000, 0xDFFF]]) or one_block(level, [[0xB600, 0xB9FF]]):
            bad.append('recproof: one block of differences is told wrongly')
        if need(10) != MIN_SMALL or need(40) != 20 or need(150) != MIN_CHUNKS or need(500) != 215:
            bad.append('recproof: the small-file rule is wrong')
        os.makedirs(os.path.join(t, 'planted'))
        g = planted(os.path.join(t, 'planted'))
        ran = g['executed'], g['written']
        rest, own = code_diff(g['start'], g['rzx'], g['fresh'], *ran)
        if rest or len(own) != 44:
            bad.append('recproof: bytes the game writes itself were taken for a patch: %d, own %d' % (len(rest), len(own)))
        rest, own = code_diff(g['start'], g['rzx'], g['fresh'], ran[0], run=False)       # no replay list: the store in the code still tells
        if len(rest) != 43 or [x[0] for x in own] != [0x8002]:
            bad.append('recproof: the target of an absolute store was not found: %d, own %d' % (len(rest), len(own)))
        a, b = (_flat(_snapshot(g[k])) for k in ('start', 'fresh'))
        t1 = a[:0xB900] + bytes.fromhex('af320091') + a[0xB904:]                  # a trainer's own store, in one image only
        if stored(a, b, [0x8002, 0x9100]) != {0x8002} or stored(t1, b, [0x9100]) or stored(t1, t1, [0x9100]) != {0x9100}:
            bad.append('recproof: the absolute stores are read wrong')
        b4 = bytearray(0xC000 + 8 * 0x4000)                            # LD (0xC018),HL in bank 4 writes bank 4's, not bank 3's
        b4[0x1D0D0:0x1D0D3] = bytes.fromhex('2218c0')
        if stored(bytes(b4), bytes(b4), [0x1C018, 0x1C019, 0x18018]) != {0x1C018, 0x1C019}:
            bad.append('recproof: a store in a 128K bank is read wrong')
        rest, own = code_diff(g['cheat'], g['rzx_cheat'], g['fresh'], *ran)
        if [x[0] for x in rest] != [0x9100] or len(own) != 44:
            bad.append('recproof: a POKE in code the game never writes was not caught: %r' % rest[:4])
        rest, own = code_diff(g['start'], g['rzx'], g['loader'], *ran)
        if rest or len(own) < 1000:
            bad.append('recproof: code the file holds at another place was taken for a patch: %d, own %d' % (len(rest), len(own)))
        tape = os.path.join(t, 'planted', 'game.tap')                             # a tape: its block compared where it lies in RAM
        body = b'\xFF' + _flat(_snapshot(g['fresh']))[0x8000:0xE000] + b'\0'
        open(tape, 'wb').write(len(body).to_bytes(2, 'little') + body)
        for snap, rz, want in (('start', 'rzx', []), ('cheat', 'rzx_cheat', [0x9100])):
            rest, own = code_diff(g[snap], g[rz], tape, *ran)
            if [x[0] for x in rest] != want or [x[0] for x in own] != [0x8002]:
                bad.append('recproof: %s against a tape: %r, own %d' % (snap, rest[:4], len(own)))
        packed = os.path.join(t, 'planted', 'packed.tap')
        body = b'\xFF' + random.Random(4).randbytes(0x3000) + b'\0'
        open(packed, 'wb').write(len(body).to_bytes(2, 'little') + body)
        if tape_image(packed, _flat(_snapshot(g['start'])))[1] or code_diff(g['cheat'], g['rzx_cheat'], packed, *ran) != ([], []):
            bad.append('recproof: a packed tape was compared')
        from .tape2snap import _tape, _block                        # its code packed on tape: compared as it loads
        loader = bytes.fromhex('f3 210001 0600 10fe 2b 7c b5 20f7 37 3eff dd210090 110050 cd5605 f3 210090 010050 7e ee55 77 23 '
                               '0b 78 b1 20f6 c30090')
        own_tape = os.path.join(t, 'planted', 'own.tap')
        with open(own_tape, 'wb') as fh:
            fh.write(_tape(loader, _block(b'\xFF' + bytes(b ^ 0x55 for b in _flat(_snapshot(g['fresh']))[0x9000:0xE000]))))
        for snap, rz, want in (('start', 'rzx', []), ('cheat', 'rzx_cheat', [0x9100])):
            q = code_diff(g[snap], g[rz], own_tape, [[0x9000, 0x95FA]])
            if not q or [x[0] for x in q[0]] != want:
                bad.append('recproof: %s against its packed tape: %r' % (snap, q and q[0][:4]))
        big = random.Random(3).randbytes(0x20000)      # 128K: the banks not paged in count too
        write_snapshot(os.path.join(t, 'big.z80'), [list(big[k:k + 0x4000]) for k in range(0, 0x20000, 0x4000)], ['PC=32768'], ['7ffd=16'], '128K')
        if len(file_chunks(os.path.join(t, 'big.z80'))) != 0x20000 // CHUNK - 27:
            bad.append('recproof: a 128K file: %d chunks' % len(file_chunks(os.path.join(t, 'big.z80'))))
        # 128K, another bank paged in at 0xC000 on each side: the code that ran in bank 4 is compared with the file's bank 4
        banks = [bytes(big[k:k + 0x4000]) for k in range(0, 0x20000, 0x4000)]
        poked = list(banks)
        poked[4] = banks[4][:0x100] + bytes([banks[4][0x100] ^ 0xFF]) + banks[4][0x101:]

        def z128(name, bs, page):
            write_snapshot(os.path.join(t, name), [list(b) for b in bs], ['PC=32768'], ['7ffd=%d' % page], '128K')
            return os.path.join(t, name)
        at = 0xC000 + 4 * 0x4000
        for name, bs, want in (('same128', banks, []), ('poked128', poked, [at + 0x100])):
            s = z128(name + '.z80', bs, 0x14)
            q = code_diff(s, rec(name + '.rzx', s), z128('file128.z80', banks, 0x10), [[at, at + 0x1FF]])
            if not q or [x[0] for x in q[0]] != want or q[1]:
                bad.append('recproof: 128K banks, %s: %r' % (name, q and q[0][:4]))
        rest, _ = code_diff(g['start'], g['rzx'], g['crunched'], *ran, run=False)
        late, _ = code_diff(g['start'], g['rzx'], g['crunched'], *ran)
        if len(rest) < 1000 or late:                              # a file saved before it unpacks: told only by running it
            bad.append('recproof: a file that unpacks itself: %d differ, %d once it is run' % (len(rest), len(late)))
        blank = os.path.join(t, 'planted', 'clears.z80')             # a file that clears its code when it is run hides no zero POKE
        ram = bytearray(_flat(_snapshot(g['fresh']))[0x4000:0x10000])
        ram[0x7F00:0x7F0D] = bytes.fromhex('f3 210090 110190 01ff0f 75 edb0')
        ram[0x7F0D:0x7F0F] = b'\x18\xFE'
        write_snapshot(blank, list(ram), ['PC=%d' % 0xBF00, 'SP=65000'], ['iff=0'])
        rest, _ = code_diff(g['cheat'], g['rzx_cheat'], blank, *ran)
        if [x[0] for x in rest if x[0] >= 0x9000 and x[0] < 0xA000] != [0x9100]:
            bad.append('recproof: a zero POKE hidden by a file that clears its RAM: %r' % rest[:4])
        # 128K: a file with a fifth of its chunks in the recording (shared data) is another one; most of them, the same
        r128 = rec('r128.rzx', os.path.join(t, 'big.z80'))
        rnd2 = random.Random(8)
        for keep, want in ((1, False), (6, True)):
            other = [big[k * 0x4000:(k + 1) * 0x4000] if k in (1, 3, 4, 6, 7, 0)[:keep] else rnd2.randbytes(0x4000) for k in range(8)]
            write_snapshot(os.path.join(t, 'o128.z80'), [list(b) for b in other], ['PC=32768'], ['7ffd=16'], '128K')
            p = prove(os.path.join(t, 'o128.z80'), r128)
            if p['ok'] is not want or not p['hit']:
                bad.append('recproof: a 128K file with %d of its banks in the recording: %s' % (keep, p['line']))
        # another build shares the graphics (64 chunks) but runs other code: refused; the files the recording is of still prove
        for name, want in (('fresh', True), ('edition', False)):
            ram = bytearray(_flat(_snapshot(g[name]))[0x4000:0x10000])
            ram[0x1B00:0x4000] = rnd2.randbytes(0x2500)              # what the recording does not hold (another level): under WEAK
            p = prove(z80(name + '_level.z80', ram), g['rzx'])
            if p['ok'] is not want or p['hit'] < p['need'] or p['ratio'] >= WEAK or not want and 'another build' not in p['line']:
                bad.append('recproof: a recording against %s: %s' % (name, p['line']))
        # several parts, each its own start: the one that holds the file is named, and part() writes the recording from there
        rival, z_o = snapshot_ram(os.path.join(t, 'other.z80')), open(os.path.join(t, 'other.z80'), 'rb').read()
        still = bytearray(game)                                     # a copy that runs on the spot: its next block goes on from it
        still[0x4000:0x4002] = b'\x18\xFE'
        z_s = open(z80('still.z80', still, ['iff=0']), 'rb').read()
        several = os.path.join(t, 'several.rzx')
        rzxmod.write_rzx(several, [(z_o, [(100, [])]), (z_s, [(100, [])] * 4), (z_s, [(100, [])] * 3), (z_o, [(100, [])])], creator='Fuse')
        p = prove(z80('still2.z80', still), several)
        cutted = part(several, os.path.join(t, 'cut.rzx'), p['segment'], p['frame'])
        if not p['ok'] or p['segment'] != 1 or p['frame'] or 'segment 2 of 4' not in p['line'] or not prove(z80('still3.z80', still), cutted)['ok'] \
                or rzxmod.frame_count(cutted) != 7:
            bad.append('recproof: a recording of several parts: %s, %d frames kept' % (p['line'], rzxmod.frame_count(cutted)))
        rzxmod.write_rzx(several, [(z_s, [(100, [])] * 3), (z_o, [(100, [])] * 50)], creator='Fuse')       # only the intro holds it: said
        p = prove(z80('still6.z80', still), several)
        if not p['ok'] or p['segment'] or 'only 3 of the recording\'s 53 frames' not in p['line']:
            bad.append('recproof: only a short part holds the file: %s' % p['line'])
        # the first part holds the file too but is short (an intro): the longest is taken; true autosaves stay one part
        z_n = bytearray(still)
        z_n[0x1B00:0x3500] = rnd2.randbytes(0x1A00)                  # the same program with another level loaded
        z_n = open(z80('next.z80', z_n, ['iff=0']), 'rb').read()
        rzxmod.write_rzx(several, [(z_n, [(100, [])] * 2), (z_s, [(100, [])] * 9)], creator='Fuse')
        p = prove(z80('still4.z80', still), several)
        q = prove(z80('next4.z80', _flat(_snapshot(os.path.join(t, 'next.z80')))[0x4000:0x10000]), several)
        if (p['segment'], p['parts'], q['segment'], q['parts']) != (1, 2, 0, 2) or parts(several) != [(0, 1, 2), (1, 2, 9)]:
            bad.append('recproof: the longest of several parts: %s; %s; %r' % (p['line'], q['line'], parts(several)))
        rzxmod.write_rzx(several, [(z_s, [(100, [])] * 4), (z_s, [(100, [])] * 3)], creator='Fuse')
        p = prove(z80('still5.z80', still), several)
        if parts(several) != [(0, 2, 7)] or p['parts'] != 1 or 'start RAM' not in p['line']:
            bad.append('recproof: autosaves taken for new starts: %r, %s' % (parts(several), p['line']))
        os.makedirs(os.path.join(t, 'two'))                        # a title that shares a third of the game, beside the game itself
        share = bytearray(rival)
        share[0x1B00:0x5B00] = game[0x1B00:0x5B00]
        part_file, whole_file = z80(os.path.join('two', 'sequel.z80'), share), z80(os.path.join('two', 'game.z80'), game)
        a, b = prove(part_file, r_same), prove(whole_file, r_same)
        if not a['ok'] or 'game.z80' not in beside(part_file, r_same, a) or beside(whole_file, r_same, b) \
                or rank(files_in(os.path.join(t, 'two')), r_same)[0][1] != whole_file:
            bad.append('recproof: the better file beside a proved one: %r' % beside(part_file, r_same, a))
        rzxmod.write_rzx(several, [(z_o, [(100, [])])] * 3, creator='Fuse')
        if prove(f, several)['ok']:
            bad.append('recproof: a recording of several parts of another release was proved')
        # a tape with levels the RAM never holds together: what the recording can hold counts, and another release still fails
        levels = os.path.join(t, 'levels.tap')
        with open(levels, 'wb') as fh:
            for body in (bytes(game[0x1B00:]), random.Random(21).randbytes(0xA000), random.Random(22).randbytes(0xA000)):
                fh.write((len(body) + 2).to_bytes(2, 'little') + b'\xFF' + body + b'\0')
        a, b = prove(levels, r_same), prove(levels, r_other)
        if not a['ok'] or a['total'] != 485 or b['ok']:
            bad.append('recproof: a tape with levels loaded later: %s; another release: %s' % (a['line'], b['line']))
        # a tape's other build is told from its packed code: 200 instructions with other addresses, against pieces in another order
        ins = [bytes(rnd2.randrange(1, 200) for _ in range(5)) for _ in range(200)]
        one, two = (b''.join(x + bytes([0xCD, k & 0xFF, hi]) for k, x in enumerate(ins)) for hi in (0x81, 0x92))
        packed = b''.join(x + rnd2.randbytes(9) for x in ins)
        addr = range(16, len(one) - 16)
        if akin(one, addr, two) < 0.8 or akin(one, addr, packed) > 0.1:
            bad.append('recproof: another build told by its code: %.2f, packed code %.2f' % (akin(one, addr, two), akin(one, addr, packed)))
        # a recording that starts before the game unpacked its code (0x8800 up, XOR 55): proved where it has, with the frame named
        turn = bytes.fromhex('f3 210088 110068 7e ee55 77 23 1b 7a b3 20f6 18fe')
        plain = bytearray(game)
        plain[0x4000:0x4002] = b'\x18\xFE'                              # the file is the game after it: it runs on the spot
        for name, base, want in (('packed', plain, True), ('packed_other', rival, False)):
            ram = bytearray(base)
            ram[0x4000:0x4000 + len(turn)] = turn
            ram[0x4800:0xB000] = bytes(b ^ 0x55 for b in ram[0x4800:0xB000])
            rz = os.path.join(t, name + '.rzx')
            rzxmod.write_rzx(rz, [(open(z80(name + '_s.z80', ram), 'rb').read(), [(6000, [])] * 200)])
            p = prove(z80('plain.z80', plain), rz)
            if p['ok'] is not want or want and not p['frame']:
                bad.append('recproof: a recording from before the game unpacked itself, %s: %s' % (name, p['line']))
            if want:
                cutted = part(rz, os.path.join(t, 'cut2.rzx'), p['segment'], p['frame'])
                q = prove(z80('plain.z80', plain), cutted)
                own = p['written']
                if not any(lo <= 0x8800 and hi >= 0xEFFF for lo, hi in own) or any(lo <= 0x7000 <= hi for lo, hi in own):
                    bad.append('recproof: what the game wrote before the cut: %r' % own[:6])
                if not q['ok'] or q['frame'] or q['written'] or rzxmod.frame_count(cutted) != 200 - p['frame']:
                    bad.append('recproof: the recording cut at frame %d: %s' % (p['frame'], q['line']))
        # a tape whose own loader works for 14 s, then loads and unpacks the game: its blocks prove nothing, its loaded state does
        from .tape2snap import CODE, _tape, _block
        ram = bytearray(game)
        ram[0x5000:0x5000 + len(CODE)] = CODE
        loader = bytes.fromhex('f3 210001 0600 10fe 2b 7c b5 20f7 37 3eff dd210090 110050 cd5605 f3 210090 010050 7e ee55 77 23 0b 78 b1 20f6 c30090')
        tape = os.path.join(t, 'own_loader.tap')
        open(tape, 'wb').write(_tape(loader, _block(b'\xFF' + bytes(b ^ 0x55 for b in ram[0x5000:0xA000]))))
        for name, base, want in (('unpacked', ram, True), ('unpacked_other', rival, False)):
            p = prove(tape, rec(name + '.rzx', z80(name + '_s.z80', base)))
            if p['ok'] is not want or want and 'loaded as a' not in p['line']:
                bad.append('recproof: a tape with its own loader, %s: %s' % (name, p['line']))
        for name, want in (('fresh', False), ('loader', False), ('crunched', False), ('edition', True)):
            p = probe(g['start'], g['rzx'], g[name])
            if not p or p['other'] is not want or want and p['differ'] < 1000 or not want and p['differ']:
                bad.append('recproof: the early comparison with %s: %r' % (name, p))
        if probe(g['fresh'], g['rzx'], g['edition']) is not None:
            bad.append('recproof: a snapshot that is not the recording\'s start state was compared')
    globals()['RUN_FRAMES'] = frames
    return bad


def main(argv=None):
    a = sys.argv[1:] if argv is None else argv
    if a == ['--selfcheck']:
        bad = selfcheck()
        print('\n'.join(bad) or 'recproof selfcheck: PASS')
        return 1 if bad else 0
    if len(a) == 3 and a[0] == '--all':
        rows = rank(files_in(a[1]), a[2])
        for r, p in rows:
            print(r['line'])
        return 0 if rows and rows[0][0]['ok'] else 1
    if len(a) != 2:
        print(__doc__.split('\n\n')[0])
        return 2
    try:
        r = prove(a[0], a[1])
    except (OSError, ValueError, IndexError) as e:
        print('recproof: cannot read: %s' % e)
        return 2
    print(r['line'])
    return 0 if r['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
