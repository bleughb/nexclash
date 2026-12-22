"""Recording proof: does a person's recording hold the file to process? By content only, never by file name.

    prove(file_path, rzx_path) -> {'hit', 'total', 'need', 'ratio', 'ok', 'line'}
    python -m nexclash.recproof FILE RECORDING      one line; exit 0 proved, 1 not proved, 2 unreadable

The file to process is cut into 256-byte chunks (a snapshot: its RAM from 0x5B00 up, every bank of a 128K one; a tape: every data
block of 256 bytes or more, flag and checksum bytes left out). A chunk with 8 distinct byte values or fewer (fill, blank
screen, zero runs) is left out: it would be found anywhere. The recording's own start snapshot (its first snapshot block)
gives the RAM searched: 0x4000-0xFFFF plus every 128K RAM bank. The proof holds when at least `need` chunks are found:
MIN_CHUNKS, or half the chunks for a small file (at least MIN_SMALL). A recording made on another release (another
publisher's dump, a per-part load of a 128K file) shares only loader and font chunks: seen 9 to 10 of about 150.

Stage A0 (tools/runner.py) runs it before the survey. A failed proof drops the recording and the machine plays the file to
process instead (never an owner question). It reads only the two files given; it looks for nothing else.

Chunks prove most of the code, not every byte. code_diff() compares the code the recording runs with the file, byte by byte,
and splits the differences: bytes the game itself writes (a self-modified operand, a saved pointer, a routine it builds in
RAM) and code the file holds at another place (not yet moved to where it runs) are its state, not a patch; what is left is a patch (a trainer, a POKE) or another edition. probe() runs the first
frames of the recording for it, so another edition is known before the survey.
"""
import os
import sys
import tempfile

CHUNK = 256
MIN_DISTINCT = 9            # byte values a chunk needs to count (8 or fewer: fill or blank, found anywhere)
MIN_CHUNKS = 64             # chunks of the file found in the recording's start RAM for a proof
MIN_SMALL = 8               # a small file (under 2 * MIN_CHUNKS chunks) needs half its chunks, at least this many
TAPE_UNLIKE = 16            # bytes of a tape's chunk that may differ from the RAM where it lies (pokes, variables)
SNAPSHOTS = ('.z80', '.sna', '.szx')
TAPES = ('.tap', '.tzx')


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


def tape_image(path, mem):
    """The tape laid over the recording's RAM `mem` where its own blocks lie -> (the image, how many bytes of it are the tape's).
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
    return bytes(out), len(laid)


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


def need(total):
    return MIN_CHUNKS if total >= 2 * MIN_CHUNKS else max(MIN_SMALL, (total + 1) // 2)


def recording_ram(rzx_path):
    from . import rzx as rzxmod
    with tempfile.TemporaryDirectory() as td:
        out, ext = rzxmod.extract(rzx_path, os.path.join(td, 'start'), 0)
        os.rename(out, out + '.' + ext)
        return snapshot_ram(out + '.' + ext)


def prove(file_path, rzx_path):
    """-> {'hit', 'total', 'need', 'ratio', 'ok', 'line'}. Raises ValueError / OSError when either file cannot be read."""
    cs = file_chunks(file_path)
    ram = recording_ram(rzx_path)
    hit = sum(1 for c in cs if c in ram)
    n = need(len(cs))
    ratio = hit / len(cs) if cs else 0.0
    ok = bool(cs) and hit >= n
    line = ('%d/%d chunks of %s in the recording\'s start RAM (%.0f%%; needs %d): %s' % (
        hit, len(cs), os.path.basename(file_path), 100 * ratio, n,
        'proved, the recording holds the file to process' if ok else 'NOT proved, the recording is of another release'))
    return {'hit': hit, 'total': len(cs), 'need': n, 'ratio': round(ratio, 3), 'ok': ok, 'line': line}


CODE_MAX = 256              # more differing code bytes than this: another edition or packed code, not a patch
PROBE_FRAMES = 1500         # the probe's frames: under a minute, against half an hour of survey
STORES_ED = {0x43, 0x53, 0x63, 0x73}                        # LD (nn),BC / DE / HL / SP


def _flat(snap):
    """A snapshot's RAM as memscan's flat indexes: 0-0xBFFF, then 0xC000-0xFFFF (48K) or the eight banks (128K)."""
    ram = snap.ram(-1)
    return bytes(snap.memory[0:0xC000]) + bytes(ram if len(ram) == 0x20000 else snap.memory[0xC000:0x10000])


def stored(mem, ref, addresses):
    """The addresses an absolute store in the game's code writes (LD (nn),A / HL / BC / DE / SP / IX / IY). The store must stand
    at the same place in both images: a trainer's own, in one of them, says nothing."""
    out = set()
    for nn in addresses:
        for base in (nn, nn - 1):
            if not 0x4000 <= base < 0x10000:
                continue
            w, at = base.to_bytes(2, 'little'), mem.find(base.to_bytes(2, 'little'), 0x4002)
            while at >= 0 and nn not in out:
                p, p2 = mem[at - 1], mem[at - 2]
                n = 1 if p == 0x32 else 2 if p == 0x22 or p2 == 0xED and p in STORES_ED else 0
                if n > nn - base and mem[at - 2:at + 2] == ref[at - 2:at + 2]:
                    out.add(nn)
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


def code_diff(snapshot, rzx, clean, executed, written=()):
    """-> None when there is nothing to compare (no clean dump, or the snapshot is not the recording's embedded start state),
    else ([(addr, snapshot byte, clean byte)] nothing in the game writes, [the same] the game writes or moves itself). executed, written:
    ranges of memscan's flat indexes (a replay's); the game's absolute stores count as writes too, as a replay does not reach
    every one of them. clean may be a tape: its blocks are compared where they lie in RAM (tape_image()). Addresses from 0x10000 up are 128K banks: 0xC000 + bank * 0x4000 + offset."""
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
    diff = [a for a in sorted({a for lo, hi in executed for a in range(max(lo, 0x4000), min(hi + 1, top))}) if mem[a] != ref[a]]
    if not diff:
        return [], []
    own = {a for lo, hi in written for a in range(lo, hi + 1)}
    own |= stored(mem, ref, [a for a in diff if a not in own])
    own |= moved(mem, [a for a in diff if a not in own], b'\0'.join(tape_blocks(clean)) if is_tape(clean) else snapshot_ram(clean))
    rows = [(a, mem[a], ref[a]) for a in diff]
    return [r for r in rows if r[0] not in own], [r for r in rows if r[0] in own]


def other_edition(rest, executed):
    """The differences nothing writes are another edition's, not a patch and not one routine built in RAM before the
    recording starts: more than CODE_MAX and a quarter of the code seen running."""
    return len(rest) > CODE_MAX and 4 * len(rest) >= sum(hi - lo + 1 for lo, hi in executed if lo >= 0x4000)


def probe(snapshot, rzx, clean, frames=PROBE_FRAMES):
    """The code comparison over the recording's first frames, before any survey -> None (nothing to compare) or
    {'frames', 'differ', 'other'}. It ends as soon as it shows another edition; a smaller difference is left to the survey's
    longer replay, which sees more of the game's own writes."""
    from . import memscan, simrun, survey
    if code_diff(snapshot, rzx, clean, []) is None:
        return None
    out = {'frames': 0, 'differ': 0, 'other': False}

    class Decided(Exception):
        pass

    class Probe(memscan.Scanner):
        def look(self, n):
            executed = survey.exec_ranges(self.flags, memscan.EXEC)
            rest = code_diff(snapshot, rzx, clean, executed, written_ranges(self.flags, executed, memscan.WRITE))[0]
            out.update(frames=n, differ=len(rest), other=other_edition(rest, executed))

        def on_frame(self, n):
            if n % 250 == 0:
                self.look(n)
                if out['other']:
                    raise Decided()
    p = Probe(None, [])
    try:
        n = simrun.play_rzx(rzx, p, stop=frames, keep_snapshots='auto')
        p.look(n)
    except Decided:
        pass
    return out


def planted(folder):
    """A small game that writes its own code (a counted operand, a routine built in RAM), a recording of it in play, and
    files to compare -> paths and ranges: fresh (the file before play), loader (its long routine not yet moved to where it
    runs), copy (the recording's start state),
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

    def file(name, edits=(), shift=0, at=0x9000):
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
        write_snapshot(p, list(m), ['PC=32769', 'SP=65000'], ['iff=0'])
        return p
    built = [(0xA000 + k, b) for k, b in enumerate(small)] + [(0x8002, 77)]     # the state in play
    out = {'fresh': file('fresh.z80'), 'start': file('start.z80', built), 'cheat': file('cheat.z80', built + [(0x9100, 0)]),
           'edition': file('edition.z80', shift=1),
           'loader': file('loader.z80', at=0xA800)}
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
    rnd = random.Random(7)
    with tempfile.TemporaryDirectory() as t:
        def z80(name, ram):
            write_snapshot(os.path.join(t, name), list(ram), ['PC=32768', 'SP=65000'], [])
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
        if need(10) != MIN_SMALL or need(40) != 20 or need(500) != MIN_CHUNKS:
            bad.append('recproof: the small-file rule is wrong')
        os.makedirs(os.path.join(t, 'planted'))
        g = planted(os.path.join(t, 'planted'))
        ran = g['executed'], g['written']
        rest, own = code_diff(g['start'], g['rzx'], g['fresh'], *ran)
        if rest or len(own) != 44:
            bad.append('recproof: bytes the game writes itself were taken for a patch: %d, own %d' % (len(rest), len(own)))
        rest, own = code_diff(g['start'], g['rzx'], g['fresh'], ran[0])       # no replay list: the store in the code still tells
        if len(rest) != 43 or [x[0] for x in own] != [0x8002]:
            bad.append('recproof: the target of an absolute store was not found: %d, own %d' % (len(rest), len(own)))
        a, b = (_flat(_snapshot(g[k])) for k in ('start', 'fresh'))
        t1 = a[:0xB900] + bytes.fromhex('af320091') + a[0xB904:]                  # a trainer's own store, in one image only
        if stored(a, b, [0x8002, 0x9100]) != {0x8002} or stored(t1, b, [0x9100]) or stored(t1, t1, [0x9100]) != {0x9100}:
            bad.append('recproof: the absolute stores are read wrong')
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
        big = random.Random(3).randbytes(0x20000)      # 128K: the banks not paged in count too
        write_snapshot(os.path.join(t, 'big.z80'), [list(big[k:k + 0x4000]) for k in range(0, 0x20000, 0x4000)], ['PC=32768'], ['7ffd=16'], '128K')
        if len(file_chunks(os.path.join(t, 'big.z80'))) != 0x20000 // CHUNK - 27:
            bad.append('recproof: a 128K file: %d chunks' % len(file_chunks(os.path.join(t, 'big.z80'))))
        for name, want in (('fresh', False), ('loader', False), ('edition', True)):
            p = probe(g['start'], g['rzx'], g[name])
            if not p or p['other'] is not want or want and p['differ'] < 1000 or not want and p['differ']:
                bad.append('recproof: the early comparison with %s: %r' % (name, p))
        if probe(g['fresh'], g['rzx'], g['edition']) is not None:
            bad.append('recproof: a snapshot that is not the recording\'s start state was compared')
    return bad


def main(argv=None):
    a = sys.argv[1:] if argv is None else argv
    if a == ['--selfcheck']:
        bad = selfcheck()
        print('\n'.join(bad) or 'recproof selfcheck: PASS')
        return 1 if bad else 0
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
