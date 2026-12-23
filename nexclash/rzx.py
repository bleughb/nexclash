"""Minimal RZX writer/reader (snapshot + input-recording segments)."""
from . import sk as _sk
import os
import struct
from skoolkit.rzxplay import parse_rzx, InputRecording
from skoolkit.snapshot import Snapshot


def write_rzx(path, segments, creator='nexclash'):
    """segments: list of (z80_bytes, [(fetch_count, [in values]), ...])."""
    out = bytearray(b'RZX!' + bytes([0, 13]) + struct.pack('<I', 0))
    name = creator.encode()[:19].ljust(20, b'\0')
    out += bytes([0x10]) + struct.pack('<I', 29) + name + struct.pack('<HH', 1, 0)
    for z80, frames in segments:
        out += bytes([0x30]) + struct.pack('<IIII', 17 + len(z80), 0, 0x0030387A, len(z80)) + z80
        data = bytearray()
        for fc, ins in frames:
            data += struct.pack('<HH', fc, len(ins)) + bytes(ins)
        out += bytes([0x80]) + struct.pack('<IIBII', 18 + len(data), len(frames), 0, 0, 0) + data
    open(path, 'wb').write(out)


def read_segments(path):
    """Return a list of (Snapshot, InputRecording) pairs."""
    blocks = parse_rzx(path)
    segs, snap = [], None
    for b in blocks:
        if isinstance(b.obj, Snapshot):
            snap = b.obj
        elif isinstance(b.obj, InputRecording):
            segs.append((snap, b.obj, b.data))
    return segs


def _block_length(d, i, path):
    """Length of the RZX block at i (its 1-byte id and 4-byte length included). A length below that head, or a head
    cut short, is a damaged file: without this check the walk never moves on (merge and strip hung on one)."""
    n = struct.unpack('<I', d[i + 1:i + 5])[0] if i + 5 <= len(d) else 0
    if n < 5:
        raise ValueError('%s: damaged RZX block at offset %d' % (path, i))
    return n


def merge(paths, out):
    """Concatenate the blocks of several RZX files (first file's header)."""
    body = bytearray()
    for p in paths:
        d = open(p, 'rb').read()
        i = 10
        while i < len(d):
            n = _block_length(d, i, p)
            if d[i] != 0x10 or not body:
                body += d[i:i + n]
            i += n
    open(out, 'wb').write(open(paths[0], 'rb').read()[:10] + bytes(body))


def creator(path):
    """The RZX creator name (block 0x10), '' when there is none."""
    d = open(path, 'rb').read(64)
    return d[15:35].split(b'\0')[0].decode('latin-1') if len(d) >= 35 and d[10] == 0x10 else ''


def autosave_snapshots(path):
    """Snapshots after the first that are emulator autosaves (continuations, strip() drops them). The toolkit's
    recorder writes one snapshot per episode, each a different start state: none of those are autosaves."""
    n = sum(1 for b in parse_rzx(path) if isinstance(b.obj, Snapshot))
    return 0 if creator(path) == 'nexclash' else max(n - 1, 0)


def selfcheck():
    """Recorder files keep their episode snapshots; another creator's later snapshots are autosaves."""
    import tempfile
    bad = []
    z80 = bytearray(30 + 49152)
    z80[6] = 0x80                                # v1 header: PC 0x8000, uncompressed
    with tempfile.TemporaryDirectory() as d:
        own = os.path.join(d, 'own.rzx')
        write_rzx(own, [(bytes(z80), [(10, [])]), (bytes(z80), [(10, [])])])
        if creator(own) != 'nexclash' or autosave_snapshots(own) != 0:
            bad.append('recorder episodes counted as autosaves')
        other = os.path.join(d, 'other.rzx')
        write_rzx(other, [(bytes(z80), [(10, [])]), (bytes(z80), [(10, [])])], creator='Fuse')
        if autosave_snapshots(other) != 1:
            bad.append('emulator autosave not counted')
    # A175: keyboard / Kempston reads -> keys; one half-row names keys, several rows at once do not
    if keys_of_read(0x7FFE, 0xFE) != {'SPACE'} or keys_of_read(0xFEFE, 0xFC) != {'CAPS', 'Z'} or keys_of_read(0x00FE, 0xFE) \
            or keys_of_read(0x7FFF, 0xFE) or keys_of_read(0x001F, 0x10) != {'K:FIRE'} or keys_of_read(0x001F, 0xFF):
        bad.append('start keys: port reads decoded wrongly')
    got = key_schedule([(5, {'SPACE'}), (6, {'SPACE'}), (8, {'SPACE'}), (20, {'Q', 'CAPS'}), (40, {'N'})])
    if got != '5-8:SPACE; 20:CAPS+Q; 40:N':
        bad.append('start keys: schedule %r' % got)
    return bad


def strip(path, out):
    """Keep the first snapshot and every input block; drop later snapshots (Fuse autosave
    'checkpoints', which need interrupt repair). Replay then continues from the simulated
    state, as rzxplay --flags 4 does."""
    d = open(path, 'rb').read()
    body, i, snaps = bytearray(), 10, 0
    while i < len(d):
        n = _block_length(d, i, path)
        if d[i] == 0x30:
            snaps += 1
            if snaps > 1:
                i += n
                continue
        body += d[i:i + n]
        i += n
    open(out, 'wb').write(d[:10] + bytes(body))
    return max(snaps - 1, 0)                    # a file with no snapshot dropped none (was -1)


def extract(path, out=None, index=0):
    """Write snapshot `index` (0 = the recording's start state) of an RZX to a file: the .z80 when
    the user has only a recording (docs/MAINTAIN.md). Snapshot blocks (0x30) may be zlib-compressed
    (flag bit 1; SPIN, Fuse); encrypted ones (bit 0) are refused. out defaults to <rzx>.<ext>, the
    extension taken from the block (z80 / szx / sna). -> (out path, extension)."""
    import zlib
    d = open(path, 'rb').read()
    i, k = 10, 0
    while i + 5 <= len(d):
        n = struct.unpack('<I', d[i + 1:i + 5])[0]
        if n < 5:
            break
        if d[i] == 0x30:
            if k == index:
                flags = struct.unpack('<I', d[i + 5:i + 9])[0]
                if flags & 1:
                    raise ValueError('%s: snapshot %d is encrypted' % (path, index))
                ext = d[i + 9:i + 13].rstrip(b'\0').decode('ascii', 'replace').lower()
                body = d[i + 17:i + n]
                if flags & 2:
                    body = zlib.decompress(body)
                out = out or os.path.splitext(path)[0] + '.' + ext
                open(out, 'wb').write(body)
                return out, ext
            k += 1
        i += n
    raise ValueError('%s: no snapshot %d (%d in the file)' % (path, index, k))


def extract_z80(path, out, index=0):
    """extract() into a real .z80, whatever the recording holds (an SZX or SNA block is converted): SkoolKit picks the reader by
    the file's extension, so another format's bytes under a .z80 name do not load. -> out."""
    import shutil, tempfile
    from types import SimpleNamespace
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import from_snapshot, get_state
    from skoolkit.snapshot import Snapshot, write_snapshot
    with tempfile.TemporaryDirectory() as td:
        got, ext = extract(path, os.path.join(td, 'start'), index)
        if ext == 'z80':
            shutil.copyfile(got, out)
            return out
        os.rename(got, got + '.' + ext)
        s = Snapshot.get(got + '.' + ext)
        sim = from_snapshot(Simulator, s)
        sim.set_tracer(SimpleNamespace(border=s.border, outfe=s.border, ay=s.ay or [0] * 16, outfffd=s.outfffd or 0))
        write_snapshot(out, *get_state(sim))
    return out


def frame_count(path):
    """The recorded frames of every input recording in `path` (what a whole replay covers)."""
    return sum(len(r.frames) for _, r, _ in read_segments(path))


def info(path):
    segs = read_segments(path)
    frames = sum(len(r.frames) for _, r, _ in segs)
    return '%s: %d segment(s), %d frames (%.1f s at 50Hz)' % (path, len(segs), frames, frames / 50)


# --- bookmarks: long recordings (a whole playthrough) are cut into short RZX files that start at
# a known point (Dean, 2026-10-19: "it should not be referred to in full"). C simulator replay.
def _replay(path, on_frame=None, stop=None):
    """Replay `path` (SkoolKit rzxplay, C simulator when built). on_frame(frame, memory) after
    every frame (before the frame's interrupt); a true result stops there. stop: stop after that
    many frames (interrupt accepted, as rzxplay --stop). -> (context, remaining RZX blocks)."""
    from types import SimpleNamespace
    import skoolkit.rzxplay as rp
    blocks = parse_rzx(path)
    while blocks and isinstance(blocks[-1].obj, Snapshot):
        blocks.pop()
    ctx = rp.RZXContext(None)

    class Hook:
        def draw(self, scr, frame, border):
            return not (on_frame and on_frame(frame, ctx.simulator.memory))
    if on_frame:
        ctx.screen = Hook()
    for b in blocks:
        if isinstance(b.obj, InputRecording):
            ctx.total_frames += len(b.obj.frames)
    if stop:
        ctx.total_frames = min(stop, ctx.total_frames)
    opts = SimpleNamespace(cmio=False, python=False, quiet=True, stop=stop or 0, force=False)
    while blocks:
        rp.process_block(blocks.pop(0).obj, opts, 0, ctx)
        if ctx.stop:
            break
    return ctx, blocks


# --- start keys (A175): what a recording pressed, read back from its port readings
ROW_KEYS = {0xFE: ('CAPS', 'Z', 'X', 'C', 'V'), 0xFD: ('A', 'S', 'D', 'F', 'G'), 0xFB: ('Q', 'W', 'E', 'R', 'T'),
            0xF7: ('1', '2', '3', '4', '5'), 0xEF: ('0', '9', '8', '7', '6'), 0xDF: ('P', 'O', 'I', 'U', 'Y'),
            0xBF: ('ENTER', 'L', 'K', 'J', 'H'), 0x7F: ('SPACE', 'SYM', 'M', 'N', 'B')}
KEMPSTON_BITS = ('K:RIGHT', 'K:LEFT', 'K:DOWN', 'K:UP', 'K:FIRE')


def keys_of_read(port, value):
    """One IN -> the keys it shows pressed (a set; empty when none or when the read can not name a key). A keyboard read
    (even port) names keys only when its high byte selects ONE half-row; several rows at once say 'a key', not which.
    Kempston (low byte 0x1F): bits 0-4 high."""
    if port & 0xFF == 0x1F:
        return {k for b, k in enumerate(KEMPSTON_BITS) if value != 0xFF and value >> b & 1}
    if port & 1 or (port >> 8) not in ROW_KEYS:
        return set()
    return {k for b, k in enumerate(ROW_KEYS[port >> 8]) if not value >> b & 1}


def key_schedule(frames, gap=2):
    """[(frame, set of keys)] in frame order -> 'a-b:K1+K2; ...' (simrun.parse_keys format, frames 0-based, inclusive).
    The same keys again within `gap` frames are one press (frames where the game read no keyboard say nothing)."""
    out, cur = [], None
    for f, ks in frames:
        k = '+'.join(sorted(ks))
        if cur and cur[2] == k and f <= cur[1] + 1 + gap:
            cur[1] = f
        else:
            if cur and cur[2]:
                out.append(cur)
            cur = [f, f, k]
    if cur and cur[2]:
        out.append(cur)
    return '; '.join('%d-%d:%s' % (a, b, k) if b != a else '%d:%s' % (a, k) for a, b, k in out)


def start_keys(path, stop=3000):
    """The keys a recording pressed in its first `stop` frames, as a start schedule (simrun.parse_keys format), from the
    port readings the replay feeds to keyboard and Kempston INs. -> (schedule, frames replayed)."""
    import skoolkit.rzxplay as rp
    per = {}
    old = rp.RZXTracer.read_port

    def read_port(self, registers, port):
        v = old(self, registers, port)
        ks = keys_of_read(port, v)
        if ks:
            per.setdefault(self.context.frame_count, set()).update(ks)
        return v
    rp.RZXTracer.read_port = read_port
    try:
        ctx, _ = _replay(path, stop=stop)
    finally:
        rp.RZXTracer.read_port = old
    return key_schedule(sorted(per.items())), ctx.frame_count


def scan(path, on_frame):
    """Call on_frame(frame, memory) after every frame of the whole recording; -> frames replayed.
    Raises SkoolKitError (with the frame) where the recording desyncs."""
    ctx, _ = _replay(path, on_frame)
    return ctx.frame_count


def cut(path, start, frames, out):
    """Write `out`: an RZX starting at frame `start` of `path` (the machine state there as its
    snapshot) with the next `frames` frames (fewer at the end of the recording). -> frames written."""
    import skoolkit.rzxplay as rp
    ctx, _ = _replay(path, stop=start) if start else _replay(path, stop=1)
    if not start:
        raise ValueError('start must be >= 1 (use the recording itself from frame 0)')
    tr = ctx.simulator.tracer
    tr.frames = tr.frames[:tr.frame_index + frames]
    n = len(tr.frames) - tr.frame_index
    rp.write_rzx(out, ctx, [])
    return n


def trace(path, pcs, on_pc, stop=None, rom=None, on_frame_end=None):
    """Replay `path` with the C simulator (rzxplay; ~400 frames/s with a hook) and call
    on_pc(pc, simulator) before every instruction whose address is in `pcs`. A recording that
    desyncs does not stop the caller: -> (frames replayed, None or the desync message).
    on_frame_end(simulator), if given, observes the completed frame before rzxplay resets its clock.
    rom: {address: bytes} written into the simulator's ROM before the first instruction (a recording
    of a game whose ROM differs from Sinclair's, such as Quazatron's Centred-view reference)."""
    import skoolkit.rzxplay as rp
    from types import SimpleNamespace
    from skoolkit import SkoolKitError
    blocks = parse_rzx(path)
    while blocks and isinstance(blocks[-1].obj, Snapshot):
        blocks.pop()
    ctx = rp.RZXContext(None)
    for b in blocks:
        if isinstance(b.obj, InputRecording):
            ctx.total_frames += len(b.obj.frames)
    if stop:
        ctx.total_frames = min(stop, ctx.total_frames)

    class Sink:
        def write(self, s):
            pass
    if on_frame_end:
        class FrameClock:
            def draw(self, screen, frame, border):
                on_frame_end(ctx.simulator)
                return True
        ctx.screen = FrameClock()
    ctx.tracefile = Sink()
    pcs = frozenset(pcs)

    fresh = [rom]

    def hook(tf, context, fc, pc):
        if fresh[0]:
            for a, b in fresh[0].items():
                context.simulator.memory[a:a + len(b)] = b
            fresh[0] = None
        if pc in pcs:
            on_pc(pc, context.simulator)
    _hk = _sk.replay_hook(hook).__enter__()
    err = None
    try:
        opts = SimpleNamespace(cmio=False, python=False, quiet=True, stop=stop or 0, force=False)
        while blocks:
            rp.process_block(blocks.pop(0).obj, opts, 0, ctx)
            if ctx.stop:
                break
    except SkoolKitError as e:
        err = str(e)
    finally:
        _hk.__exit__()
    return ctx.frame_count, err


if __name__ == '__main__':
    import sys
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == 'keys':      # python -m nexclash.rzx keys REC.rzx [--stop N]
        sched, n = start_keys(a[1], int(a[a.index('--stop') + 1]) if '--stop' in a else 3000)
        print('start keys (frames 0-%d): %s' % (n - 1, sched or 'none read'))
        print('(as a key schedule: --keys "%s"; the game\'s reads, not the person\'s exact presses)' % sched)
    else:
        sys.exit('usage: python -m nexclash.rzx keys REC.rzx [--stop N]')
