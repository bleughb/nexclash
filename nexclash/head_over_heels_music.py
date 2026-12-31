"""Head Over Heels, "Atari ST music": the two tunes of the Atari ST version (Keith Tinman, 1989) on the Next's second AY.

The music is not in this repository. The file head_over_heels_st.ymt beside the colour data is the kept trace of the SNDH archive's Head_Over_Heels.sndh;
it is made once, with psgplay (nexclash/ymtune.py):

    python3 -m nexclash.head_over_heels_music trace PSGPLAY Head_Over_Heels.sndh FOLDER/head_over_heels_st.ymt

add() puts the line into a build of either kind. The player (asm/head_over_heels_music.asm) has page 88, the frames have pages 82 to 87, 512 a page as
they are; the game's sound driver has 12 bytes of its writer changed and goes on as ever. check() runs that driver beside the original's.

Which tune plays where: the ST's first tune for the driver's 0xC3, the theme, and its second for 0xC1, the start of a game. The Amiga version, whose program
has the driver's numbers still, plays the same two pieces for these two numbers. For the driver's other tunes the ST's file has none: they stay."""
import hashlib
import json
import struct
from pathlib import Path

from . import enginekit, ymtune, z80n

TOGGLE = 'Atari ST music'
FILE, MAGIC = 'head_over_heels_st.ymt', b'YMT1'
SNDH_MD5 = '27963017fde26a89ec2e14af5d4e8229'
SITE, OLD = 0xC000, bytes.fromhex('2123c516005e23cd11c0147a')      # not-address: bank 1
CODE, ROW = 0x0100, 16
LOOP, ROUND = 345, 2304         # the theme's frame that comes again, and after how many
JINGLE = 126                    # the other tune's frames, the last ones silent
THEME, START = 0xC3, 0xC1       # the driver's numbers
FAST = 6.5                      # 28 MHz against 3.5 MHz with the memory's waits, measured


def make_trace(psgplay, sndh, out):
    if hashlib.md5(Path(sndh).read_bytes()).hexdigest() != SNDH_MD5:
        raise ValueError("not the SNDH archive's Head_Over_Heels.sndh")
    head, blob = {}, bytearray()
    for tune, frames in ((1, LOOP + 2 * ROUND), (2, 200)):
        rows = ymtune.trace(psgplay, sndh, tune, frames)
        head[tune] = [len(blob), len(rows)]
        blob += b''.join(rows)
    text = json.dumps(head).encode()
    Path(out).write_bytes(MAGIC + struct.pack('<I', len(text)) + text + blob)


class Music:
    """frame(tune, n): the second AY's registers 0 to 10 in frame n of tune 1 (the theme) or 2 (the start of a game)"""

    def __init__(self, path):
        raw = Path(path).read_bytes()
        if raw[:4] != MAGIC:
            raise ValueError('%s: not a trace of this module' % path)
        n = 8 + struct.unpack_from('<I', raw, 4)[0]
        self.tunes = {}
        for k, (at, m) in json.loads(raw[8:n]).items():
            rows = [raw[n + at + 14 * i:n + at + 14 * i + 14] for i in range(m)]
            self.tunes[int(k)] = ymtune.canon(ymtune.ym_to_ay(rows))
        theme, jingle = self.tunes[1], self.tunes[2]
        if any(theme[i] != theme[i + ROUND] for i in range(LOOP, LOOP + ROUND)):
            raise ValueError('the theme does not go round after %d frames' % ROUND)
        if any(any(a[8:11]) for a in jingle[JINGLE - 1:]):
            raise ValueError("the second tune's last frame is not silent")
        self.frames = theme[:LOOP + ROUND] + jingle[:JINGLE]
        self.start = LOOP + ROUND

    def at(self, tune, n):
        if tune == 1:
            return n if n < LOOP + ROUND else LOOP + (n - LOOP) % ROUND
        return self.start + min(n, JINGLE - 1)

    def frame(self, tune, n):
        return self.frames[self.at(tune, n)]


def player(music, poke=None):
    hooks = enginekit.load_profile('head_over_heels')['music_hooks']
    syms = {k: int(v, 16) for k, v in hooks['syms'].items()}
    page = bytearray(8192)
    code = bytes.fromhex(hooks['mus'])
    page[CODE:CODE + len(code)] = code
    for label, value in (('mu_loop', LOOP), ('mu_start', music.start), ('mu_end', len(music.frames))):
        page[syms[label]:syms[label] + 2] = value.to_bytes(2, 'little')
    for old, new in (poke or {}).items():       # planted faults
        if page.count(old) != 1:
            raise ValueError('a planted fault does not fit: %s' % old.hex())
        i = page.index(old)
        page[i:i + len(new)] = new
    return bytes(page), syms


def stub(syms):
    page = syms['PG_MUS']
    return bytes((0xED, 0x91, 0x50, page, 0xCD)) + syms['mu_go'].to_bytes(2, 'little') + bytes((0xED, 0x91, 0x50, 0xFF, 0xC9))


def add(patch, path, poke=None, on=True):
    """The line into a build's patch object. on False: only its banks, empty"""
    music = Music(path)
    page, syms = player(music, poke)
    first = syms['PG_DATA']
    data = b''.join(a + bytes(ROW - len(a)) for a in music.frames)
    last = first + (len(data) + 8191) // 8192
    if last > syms['PG_MUS']:
        raise ValueError('the tunes need the pages %d to %d' % (first, last - 1))
    whole = data.ljust((syms['PG_MUS'] - first) * 8192, b'\0') + page + bytes(8192)
    for i in range(len(whole) // 16384):
        if first // 2 + i in patch.extra_banks:
            raise ValueError('bank %d is taken' % (first // 2 + i))
        patch.extra_banks[first // 2 + i] = whole[i * 16384:(i + 1) * 16384] if on else bytes(16384)
    if not on:
        return patch
    patch.music, patch.music_page, patch.music_data, before = music, page, whole, patch.apply

    def apply(snap):
        before(snap)
        bank = bytearray(snap.banks[1])
        if bytes(bank[:len(OLD)]) != OLD:
            raise ValueError('unexpected code at the sound driver\'s writer')
        bank[:len(OLD)] = stub(syms)
        snap.banks[1] = bytes(bank)
    patch.apply = apply
    return patch


class Driver:
    """The sound bank with the game's own memory below it, as the interrupt sees it. With a player: the Next's side of it too."""

    def __init__(self, banks, patch=None):
        from .sk import _rw_simulator
        ram = {5: bytearray(banks[5]), 2: bytearray(banks[2]), 1: bytearray(banks[1])}
        self.pages = {10: ram[5][:8192], 11: ram[5][8192:], 4: ram[2][:8192], 5: ram[2][8192:], 2: ram[1][:8192], 3: ram[1][8192:]}
        self.rom = bytes(16384)
        self.map = [255, 255, 10, 11, 4, 5, 2, 3]
        self.nr, self.sel, self.fast = {7: 0, 8: 0x1A}, 0x1E, 0.0
        self.chip, self.ay, self.reg, self.held, self.writes = 0, [[0] * 16, [0] * 16], 0, False, 0
        if patch:
            for i in range(len(patch.music_data) // 8192):
                self.pages[82 + i] = bytearray(patch.music_data[i * 8192:(i + 1) * 8192])
            self.pages[2][:len(OLD)] = stub(player(patch.music)[1])
        self.sim = _rw_simulator()(self, config={'int_active': 0})
        self.r = self.sim.registers
        self.sim.set_tracer(self)
        z80n.install(self.sim, self.nextreg)

    def __len__(self):
        return 65536

    def __getitem__(self, a):
        page = self.map[a >> 13]
        return self.rom[a] if page == 255 else self.pages[page][a & 8191]

    def __setitem__(self, a, v):
        page = self.map[a >> 13]
        if page != 255:
            self.pages[page][a & 8191] = v

    def nextreg(self, n, v):
        if n == 7:
            self.turn()
        self.nr[n] = v
        if 0x50 <= n <= 0x57:
            self.map[n - 0x50] = v

    def turn(self):
        now = self.r[25]
        self.fast += (now - self.since) / (FAST if self.nr[7] else 1)
        self.since = now

    def read_port(self, r, port):
        if port == 0x243B:
            return self.sel
        if port == 0x253B:
            return self.nr.get(self.sel, 0)
        return 0xEF if self.held and port == 0xBFFE else 0xFF

    def write_port(self, r, port, v, *rest):
        if port == 0x243B:
            self.sel = v
        elif port & 0xC002 == 0xC000:
            if v >= 0xFC:
                self.chip = 0xFF - v
            else:
                self.reg = v & 15
        elif port & 0xC002 == 0x8000:
            self.ay[self.chip][self.reg] = v
            self.writes += 1

    def call(self, address, number=0):
        """-> (the time at 3.5 MHz, R's steps)"""
        self.r[12], self.r[24], self.r[2] = 0xFFE0, address, number       # not-address: a stack in the bank, as the game's may be
        self[0xFFE0], self[0xFFE1] = 0x00, 0x50
        self.fast, self.since, before = 0.0, self.r[25], self.r[15]
        while self.r[24] != 0x5000:
            self.sim.opcodes[self[self.r[24]]]()
        self.turn()
        return self.fast, (self.r[15] - before) & 127


def check(patch, banks, sequence, holds=(), collect=None):
    """The driver and the driver with the player side by side: sequence = the numbers started before each frame. -> (counts, failures)"""
    a, b, bad, counts = Driver(banks), Driver(banks, patch), [], {'frames': 0, 'theme': 0, 'start': 0, 'others': 0}
    playing, n, times = 0, 0, []
    stack = set(range(0xFFC0, 0xFFE2))                                     # not-address
    b.nr[7] = a.nr[7]
    for f, numbers in enumerate(sequence):
        for x in numbers:
            a.call(0xC216, x), b.call(0xC216, x)                           # not-address: the driver's start
        b.held = f in holds
        b.ay[1] = b.ay[1] if f else [0] * 16
        ta, ra = a.call(0xC035)                                            # not-address: the driver's frame
        tb, rb = b.call(0xC035)                                            # not-address
        times.append(tb - ta)
        voice = a[0xC4D6] | a[0xC4D7] << 8                                 # not-address
        now = {0xC6A9: 1, 0xC868: 2}.get(voice, 0) if a[0x964B] == 0x80 else 0      # not-address
        if now != playing:
            playing, n = now, 0
        want = list(a.ay[0][:11])
        if now:
            want[8:11] = 0, 0, 0
        if b.ay[0][:11] != want:
            bad.append((f, 'the first AY', b.ay[0][:11], want))
        if not now or b.held:
            if any(b.ay[1][8:11]):
                bad.append((f, 'the second AY is not silent'))
        else:
            if bytes(b.ay[1][:11]) != patch.music.frame(now, n):
                bad.append((f, 'the second AY', now, n))
            n += 1
        if ra != rb:
            bad.append((f, 'R', ra, rb))
        if b.sel != 0x1E or b.map != [255, 255, 10, 11, 4, 5, 2, 3] or b.nr[7] or b.chip or not b.nr[8] & 2 or b.nr[8] & 0x80:
            bad.append((f, 'the state of the Next', b.sel, b.map, b.nr[7], b.nr[8]))
        if a.r[8:12] != b.r[8:12] or a.r[12] != b.r[12]:
            bad.append((f, 'IX, IY, SP'))
        counts['frames'] += 1
        counts[('others', 'theme', 'start')[now]] += 1
        if f % 50 == 0 or numbers:
            for p, base in ((10, 0x4000), (11, 0x6000), (4, 0x8000), (5, 0xA000), (2, 0xC000), (3, 0xE000)):
                diff = [base + i for i, (x, y) in enumerate(zip(a.pages[p], b.pages[p])) if x != y] if a.pages[p] != b.pages[p] else []
                diff = [x for x in diff if x not in stack and not 0xC000 <= x < 0xC00C]       # not-address: the writer
                if diff:
                    bad.append((f, 'memory', [hex(x) for x in diff[:6]]))
        if len(bad) > 8:
            break
    if collect is not None:
        collect.extend(times)
    counts['time'] = '%+.0f..%+.0f T' % (min(times), max(times))
    if max(map(abs, times)) > 60:
        bad.append(('time', min(times), max(times)))
    return counts, bad


FAULTS = {              # what is planted: (bytes of the player, others) -> the sign it must be caught by
    'the theme is not known': ('015739', '015639', 'the first AY'),
    'the first AY plays on': ('7BB72803', '7BB71803', 'the first AY'),
    'the round goes back a frame too far': (LOOP.to_bytes(2, 'little').hex(), (LOOP - 1).to_bytes(2, 'little').hex(), 'the second AY'),
    'R is not made good': ('C614E67F', 'C613E67F', 'R'),
    'H is not looked at': ('3EBFDBFEE610', '3E7FDBFEE610', 'the second AY is not silent'),
    'the delay is short': ('115E00', '110100', 'time'),
}


def checks(source, path, recordings=(), say=print):
    """All of it: a made-up order of tunes with every change there is, the recordings' own, the planted faults. -> all is well"""
    from .head_over_heels import OriginalPatch
    from .z80tonex import Z80Snapshot
    snap = Z80Snapshot(str(source))
    banks = {b: bytes(snap.banks[b]) for b in range(8)}
    made = [(0xC0,)] + [()] * 9
    for number, frames in ((THEME, LOOP + ROUND + 100), (0xC0, 10), (START, 200), (0xC2, 160), (THEME, 40), (START, 150), (0x88, 20), (0x47, 30),
                           (0xC5, 140), (0xC4, 40), (0xC6, 100), (THEME, 30), (0xC7, 60), (0xC8, 90)):
        made += [(number,)] + [()] * frames
    ok = True
    for name, order in [('a made-up order', made)] + [(Path(r).name, recorded(r)) for r in recordings]:
        counts, bad = check(add(OriginalPatch(), path), banks, order, holds=range(300, 330) if order is made else ())
        ok &= not bad
        say(f'Music     : {name}: {counts} {bad[:2]}')
    for fault, (old, new, sign) in FAULTS.items():
        broken = add(OriginalPatch(), path, {bytes.fromhex(old): bytes.fromhex(new)})
        _, bad = check(broken, banks, made, holds=range(300, 330))
        caught = bool(bad) and sign in bad[0]
        ok &= caught
        say(f'Negative  : music, {fault}: ' + ('DETECTED' if caught else f'FAILED {bad[:1]}'))
    return ok


def recorded(rzx_path, stop=None):
    """The numbers the game starts before each interrupt of a recording"""
    from . import rzx
    out, now = [], []

    def event(pc, sim):
        if pc == 0x9684:
            now.append(sim.registers[2])
        else:
            out.append(tuple(now))
            now.clear()
    frames, desync = rzx.trace(str(rzx_path), {0x9684, 0x7376}, event, stop=stop)
    if desync:
        raise ValueError(desync)
    return out


if __name__ == '__main__':
    import sys
    if len(sys.argv) == 5 and sys.argv[1] == 'trace':
        make_trace(*sys.argv[2:])
    else:
        sys.exit(__doc__)
