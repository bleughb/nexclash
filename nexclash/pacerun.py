"""`python -m nexclash.pacerun ORIGINAL.z80 BUILD.nex [--sites S.json] [--at ADDR] [--frames 1500] [--keys K,K]` - pace report.

A build can pass every check and still be slow. This runs the original snapshot and the built .nex side by side in the
toolkit's own simulator for the same number of 50 Hz frames and counts the game's passes (executions of one address,
normally the hooked site the game reaches once a game update: its screen copy or main loop) in each.

Model, the same for both runs: Z80 T-states from SkoolKit's simulator; the frame is 69,888 T at 3.5 MHz (the Next in
48K timing); an interrupt is accepted while IFF1 is set within its first 32 T; HALT sleeps to the next interrupt.
The .nex is booted by the Next model (nextboot.boot) to the snapshot's PC and then runs on with every Z80N instruction
(z80n.install); time advances by the NR 7 CPU speed in force at each instruction (3.5 / 7 / 14 / 28 MHz: 8 / 4 / 2 / 1
master cycles a T), so a hook that switches to 28 MHz costs an eighth. NR 0x1E / 0x1F read the modelled beam.
Memory waits: measure() runs both sides on sk.contended_simulator (the 48K's in the original, the Next's own rule in the build: 3.5 MHz, pages 10
and 11, NextReg 8 bit 6 = 0); other callers of run() get them by passing such a simulator. `--time ADDR` gives what one routine of
the original (48K or 128K) takes with and without waits: the figure a pad or a pace window is sized with.
Read waits: at 28 MHz core 3.02 (and the emulator meter) waits one clock on every memory read, core 3.03 on none: measure() runs the build
with them, and once more without where that can matter (reads_matter()): the slower figure is the ratio, the other stands beside it (mem_reads(); page 14, which never waits, is not told apart).
The zxnDMA runs (nexclash/dma.py SimDMA: data, port writes, its time);
what that does not model of it makes the build's run unmeasured. Not modelled: 128K snapshots (refused: the emulator meter measures them; the dry run
runs a 128K original for its pass counts only, original_sim allow128).

Reported: passes in both runs and their ratio, with keys held and without; busy (not halted) time a pass; time
in each hook (instructions run from slot 0/1 RAM, credited to the entry from game code they belong to; game
code a hook calls is not hook time), at which speeds; and with a deficit a correction plan (where the time goes, which techniques apply,
whether to hand it on). A report, never a failure: the B2 runner step prints it and writes FOLDER/pace/PACE.txt.
"""
import argparse
import collections
import json
import os
import re
import sys

from . import dma, floatbus
from .reboot import Reboot
from .common import PACE_MIN     # below it the correction plan says to hand it on with the plan

FRAME_T = 69888              # T a frame at 3.5 MHz (48K timing: 312 lines of 224 T)
LINE_T = 224
INT_T = 32                   # T the /INT line is held
INT_LINE = 248               # the frame interrupt's video line as NR 0x1E / 0x1F count it (0 = the first ULA pixel row; 48K)
MULT = (8, 4, 2, 1)          # master (28 MHz) cycles a T at NR 7 speed 0, 1, 2, 3
SPEEDS = ('3.5', '7', '14', '28')
DEFICIT = 0.98               # converted / original passes below this: a deficit (2 %, the toolkit's pace tolerance)
FAST = 1.02                  # above this: the build runs the game faster than the original (the same tolerance)
SWITCH_T = 60               # 3.5 MHz T a hook spends to save NR 7, set 28 MHz and restore it (A165)
FRAMES = 1500
LEAD_CAP = 9000              # frames the pace window may wait for the original's first hooked pass (an intro, a demo: A225)
KEYS = 'K:LEFT,K:FIRE'       # the keys-held run's default: a direction and fire on the Kempston port
RETS = (0xC9, 0xC0, 0xC8, 0xD0, 0xD8, 0xE0, 0xE8, 0xF0, 0xF8)
DMA_PORTS = (0x6B, 0x0B)     # zxnDMA / MB02 DMA port low bytes


BURST = 0.1                  # share of the passes that follow another at once: more, and the address runs per figure, not per loop
TURN = 100                   # frames: opposite directions among the held keys take turns, this long each
OPPOSED = (('K:LEFT', 'K:RIGHT'), ('K:UP', 'K:DOWN'), ('O', 'P'), ('Q', 'A'), ('Z', 'X'), ('5', '8'), ('6', '7'))
LIVES = re.compile(r'\b(GAME OVER|LIVES|LIFE|VIDAS?|VIES|LEBEN|VITE)\b', re.I)


POLLS = 8                    # raster-line reads by a hook at 28 MHz a pass, more than these: the build waits there (hlib_pace)


class Refused(ValueError):
    pass


class BadKey(ValueError):
    """A held key that cannot be read (held_keys)."""


TAP_FORM = 'KEY/DOWN:EVERY, e.g. P/6:90 = 6 frames down in every 90'
TAPPED = re.compile(r'^([^/]+)/(\d+):(\d+)$')


def _read_tables():
    """Memory reads (opcode fetches, operands, data) of each instruction without a prefix, and of each ED one (both ED fetches in)."""
    main = [1] * 256
    for op in (0x01, 0x11, 0x21, 0x31, 0x22, 0x2A, 0x32, 0x3A, 0xC3, 0xCD):
        main[op] += 2
    for op in range(0xC2, 0x100, 8):                             # JP cc / CALL cc read their address, taken or not
        main[op] += 2
        main[op + 2] += 2
    for op in list(range(0x06, 0x40, 8)) + list(range(0xC6, 0x100, 8)) + [0x10, 0x18, 0x20, 0x28, 0x30, 0x38, 0xD3, 0xDB]:
        main[op] += 1
    for op in [o for o in range(0x46, 0xC0, 8) if o & 0xF8 != 0x70] + [0x34, 0x35, 0x0A, 0x1A, 0x3A]:
        main[op] += 1
    for op in (0x2A, 0xC1, 0xD1, 0xE1, 0xF1, 0xC9, 0xE3):
        main[op] += 2
    ed = [2] * 256
    for op in range(0x43, 0x80, 8):                              # LD (nn),rr / LD rr,(nn)
        ed[op] += 4 if op & 8 else 2
    for op in range(0x45, 0x80, 8):                              # RETN, RETI
        ed[op] += 2
    for op in (0x67, 0x6F, 0xA0, 0xA8, 0xA1, 0xA9, 0xA3, 0xAB, 0xA4, 0xAC, 0xA5, 0x90, 0x27, 0x92,      # RRD .. OUTD, Z80N's
               0xB0, 0xB8, 0xB1, 0xB9, 0xB3, 0xBB, 0xB4, 0xBC, 0xB7):
        ed[op] += 1
    for op in (0x34, 0x35, 0x36, 0x8A, 0x91):
        ed[op] += 2
    return main, ed


READS, READS_ED = _read_tables()
IX_OPS = {0x09, 0x19, 0x29, 0x39, 0x21, 0x22, 0x23, 0x2A, 0x2B, 0x24, 0x25, 0x26, 0x2C, 0x2D, 0x2E, 0x34, 0x35, 0x36, 0xE1, 0xE3, 0xE5, 0xE9, 0xF9} | {
    o for o in range(0x40, 0xC0) if o != 0x76 and (o & 7 in (4, 5, 6) or o < 0x80 and o >> 3 & 7 in (4, 5, 6))}


def mem_reads(mem, pc):
    """How many times the instruction at pc reads memory: a RET cc as if not taken, a repeating block instruction for one round."""
    op = mem[pc]
    if op == 0xCB:
        return 3 if mem[(pc + 1) & 0xFFFF] & 7 == 6 else 2
    if op == 0xED:
        return READS_ED[mem[(pc + 1) & 0xFFFF]]
    if op in (0xDD, 0xFD):
        op = mem[(pc + 1) & 0xFFFF]
        if op == 0xCB:
            return 5
        if op not in IX_OPS:                                     # a prefix without effect: the simulator runs the rest by itself
            return 1
        return 1 + READS[op] + (op in (0x34, 0x35, 0x36) or 0x70 <= op < 0x78 or 0x40 <= op < 0xC0 and op & 7 == 6)
    return READS[op]


def addr(text):
    """A notes or command-line address: 0xA432, A432, $A432, #A432, A432h (hex); five digits up to 65535 are decimal.
    Words after it are a comment ('0xA432 (the main loop)'). -> int; ValueError when it is none of these."""
    t = str(text or '').strip().split()
    t = t[0].rstrip(',;.') if t else ''
    m = re.match(r'^(?:0x|\$|#)?([0-9A-Fa-f]{1,4})$', t) or re.match(r'^([0-9A-Fa-f]{1,4})[hH]$', t)
    if m:
        return int(m.group(1), 16)
    if re.match(r'^\d{5}$', t) and int(t) <= 0xFFFF:
        return int(t)
    raise ValueError('not an address: %r (write it as 0xA432 or A432)' % (text,))


def held_keys(keys):
    """The one reader of held keys (the notes' `Pace keys`, --keys), for the dry run, the pace, the divergence check, the look and
    the emulator meter: 'K:LEFT, K:UP' or a list -> ['K:LEFT', 'K:UP'], spaces and case aside. None or no key at all -> None:
    the caller then holds KEYS (default_held). 'P A O Q' (the commas forgotten) is read as four keys when each word is one. A key
    may be tapped instead of held (TAP_FORM; tap()); BadKey for a tap
    that cannot be read, for a key given twice and tapped, or for one whose opposite direction is held too."""
    ks = [w for k in (keys.split(',') if isinstance(keys, str) else keys or ()) if k.strip() for w in _words(k.strip().upper())]
    if any('/' in k for k in ks):
        names = [tap(k)[0] if '/' in k else k for k in ks]
        for k in ks:
            if '/' not in k:
                continue
            key = tap(k)[0]
            other = [o for x, y in OPPOSED for a, o in ((x, y), (y, x)) if a == key and o in names]
            if other or names.count(key) > 1:
                raise BadKey('tapped key %s: %s is in the held keys too; give it once, without its opposite (%s)' % (
                    k, other[0] if other else key, TAP_FORM))
    return ks or None


def _words(token):
    """'P A O Q' -> its four keys; anything with a word in it that is no key stays one token, which is then refused by name."""
    words = token.split()
    try:
        key_ports([tap(w)[0] if '/' in w else w for w in words])
    except ValueError:
        return [token]
    return words


def tap(token):
    """'P/6:90' -> ('P', 6, 90): down the first 6 frames of every 90, counted from the frame the held keys begin."""
    m = TAPPED.match(token)
    if m:
        key, down, every = m.group(1).strip(), int(m.group(2)), int(m.group(3))
        try:
            key_ports([key])
        except Refused:
            pass
        else:
            if 0 < down < every:
                return key, down, every
    raise BadKey('tapped key %r: write %s (a known key, DOWN at least 1 and less than EVERY)' % (token, TAP_FORM))


def tapped(keys, t):
    """The keys down t frames after the held keys began: plain ones, and tapped ones in their DOWN frames."""
    if not any('/' in k for k in keys):
        return keys
    out = []
    for k in keys:
        key, down, every = tap(k) if '/' in k else (k, 1, 1)
        if t % every < down:
            out.append(key)
    return out


def default_held(keys):
    """held_keys(keys), or the default held keys when none are given."""
    return held_keys(keys) or KEYS.split(',')


def turns(keys):
    """Held keys -> [keys] with no two opposite directions: one list, or two that take turns (O and P held together move
    nobody, and the run sat in one place)."""
    a, b = list(keys), list(keys)
    for x, y in OPPOSED:
        if x in keys and y in keys:
            a, b = [k for k in a if k != y], [k for k in b if k != x]
    return [a] if a == b else [a, b]


def burst_share(clocks):
    """The share of the passes (their clocks) that follow the one before within a third of a usual pass: 0 for an address run
    once a game loop, high for one run once a figure (speedtest.bursts, the same rule). Under 20 passes: 0, nothing to tell."""
    gaps = [b - a for a, b in zip(clocks, clocks[1:])]
    if len(gaps) < 20:
        return 0.0
    usual = sorted(gaps)[len(gaps) * 9 // 10]
    return sum(g < 0.3 * usual for g in gaps) / len(gaps)


def steadier(sim, frames, sched, phase, lead, loops, prefer=(), st=None):
    """An address that marks the game's loop better than a bursty one: the free run again with every address's clocks, of
    those that ran about once a loop the steadiest (pace.steadiest), a hooked site before others. -> address or None."""
    from .pace import steadiest
    frame, hits, most = [0], {}, int(loops * 1.3) + 1

    def on_pc(pc, t):
        if pc >= 0x4000 and frame[0] >= lead:
            got = hits.get(pc)
            if got is None:
                hits[pc] = got = []
            if len(got) <= most:
                got.append((frame[0] * FRAME_T + t) * 8)

    def on_frame(f, _counts):
        frame[0] = f
    run(sim, lead + frames, keys=sched, st=st, phase=phase, on_pc=on_pc, on_frame=on_frame)
    ok = {a: c for a, c in hits.items() if 0.7 * loops <= len(c) <= most and burst_share(c) <= BURST}
    best = steadiest(ok)
    return next((a for a in best if a in prefer), best[0] if best else None)


def burst_words(pc, share, better):
    return ('WARNING: the pass address 0x%04X comes in bursts (%d %% of its passes follow another at once): it runs once a figure, not '
            'once a game loop, and its count says little of the pace%s' % (pc, round(100 * share), '; a steadier one: `- Pace pass: 0x%04X`'
            % better if better is not None else '; no steadier address was found in this run'))


def slowest(orig, conv):
    """The slowest stretch of the pass clocks of the two runs, pass by pass -> (ratio, first pass, last pass, original's clock at
    its start), or None with too few passes. The mean over the window hides a slow scene."""
    n = min(len(orig), len(conv))
    w = max(10, n // 20)
    got = [((orig[k + w] - orig[k]) / (conv[k + w] - conv[k]), k + 1, k + w + 1, orig[k])
           for k in range(0, n - w, w) if conv[k + w] > conv[k]]
    return min(got) if got else None


def first_read(sim, st, phase, cap):
    """The frame of a run's first keyboard read with no key held, None in `cap` frames."""
    frame, seen = [0], []

    def on_frame(f, _counts):
        frame[0] = f
        return bool(seen)
    run(sim, cap, keys=[], st=st, phase=phase, on_key=lambda: seen or seen.append(frame[0]), on_frame=on_frame)
    return seen[0] if seen else None


def start_delay(orig, build, phase, start):
    """Frames by which the start keys must come later in BOTH runs, because the build's long start-up swallows the first one:
    it reads no key until the press is over, the original did. orig, build: functions -> (sim, st); start: schedule text.
    -> (frames, the schedule text moved by them)."""
    from .simrun import parse_keys
    parsed = sorted(parse_keys(start), key=lambda p: p[0])
    if not parsed:
        return 0, start
    end = parsed[0][1] if parsed[0][1] is not None else parsed[0][0]
    late = first_read(*build(), phase, LEAD_CAP)
    if late is None or late <= end:
        return 0, start
    early = first_read(*orig(), phase, late)
    if early is None or early > end or early >= late:
        return 0, start
    d = late - early
    return d, '; '.join('%d-%d:%s' % (a + d, (b if b is not None else a) + d, '+'.join(sorted(k))) for a, b, k in parsed)


def key_ports(keys):
    """['SPACE', 'K:FIRE', ...] -> ({half-row port high byte: bits low}, Kempston byte). SHIFT = CAPS."""
    from .simrun import ROWS, KEMPSTON
    low, k = collections.Counter(), 0
    for key in keys:
        key = 'CAPS' if key == 'SHIFT' else key
        if '/' in key:
            raise Refused('%r is a tapped key: this run holds its keys all the time and cannot tap (give it without /)' % key)
        if key in KEMPSTON:
            k |= KEMPSTON[key]
            continue
        for hi, names in ROWS.items():
            if key in names:
                low[hi] |= 1 << names.index(key)
                break
        else:
            raise Refused('unknown key %r (Spectrum key names as in nexclash/simrun.py ROWS, or K:UP/DOWN/LEFT/RIGHT/FIRE)' % key)
    return dict(low), k


class Ports:
    """Keyboard (port 0xFE: every half-row whose address bit is low), Kempston (0x1F), the beam (NR 0x1E / 0x1F read
    through 0x253B), the floating bus (nexclash/floatbus.py; mem: the machine's memory, None: no bus) and DMA use, over an inner
    tracer (the Next model's ports; None for the original). The bus follows this clock's 48K frame, for a 128K game too."""

    def __init__(self, inner, keys, clock, st=None, mem=None, on_key=None):
        self.inner, self.st, self.clock, self.mem, self.on_key = inner, st, clock, mem, on_key
        self.dma = self.polls = 0
        self.hold(keys)

    def hold(self, keys):
        self.rows, self.kemp = key_ports(keys)

    def read_port(self, regs, port):
        if port & 0xFF == 0xFE:
            if self.on_key is not None:
                self.on_key()
            v, hi = 0xFF, port >> 8
            for row, bits in self.rows.items():
                if not hi & (row ^ 0xFF):          # the row's one address bit is low: selected
                    v &= ~bits & 0xFF
            return v
        if self.st is not None and port == 0x253B and self.st.get('sel') in (0x1E, 0x1F):
            if regs is not None and regs[24] < 0x4000 and self.st.get('nr', {}).get(7, 0) & 3 == 3:      # hook code asking for the line at 28 MHz
                self.polls += 1
            line = (self.clock() // LINE_T + INT_LINE) % 312      # the clock counts from the interrupt
            return (line >> 8) & 1 if self.st['sel'] == 0x1E else line & 0xFF
        if port & 0xFF == 0x1F:
            return self.kemp
        if port & 0xFF in DMA_PORTS and self.st is not None and self.st.get('zxndma') is not None:
            return self.st['zxndma'].read(port)
        if port & 1 and self.mem is not None:
            bus = (floatbus.read(regs, port, self.mem, self.clock()) if self.st is None else
                   floatbus.next_read(regs, port, self.mem, self.st, self.clock()))
            if bus is not None:
                return bus
        if self.inner is not None:
            return self.inner.read_port(regs, port)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if port & 0xFF in DMA_PORTS:
            self.dma += 1
        if self.inner is not None:
            return self.inner.write_port(regs, port, value, *x)


def snapshot_of(z80):
    from skoolkit.snapshot import Snapshot
    return Snapshot.get(str(z80))


class Paging128:
    """The original 128K machine's 7FFD paging (bank at 0xC000, ROM select, the lock bit) and its sound chip's registers,
    which read back (0xFFFD; snap: the snapshot's own), for run()'s Ports. A game may keep a mark there (Tai-Pan:
    register 15 holds 0xE5, anything else restarts the machine)."""

    def __init__(self, mem, value, snap=None):
        self.mem, self.value = mem, value
        self.sel = getattr(snap, 'outfffd', 0) or 0
        self.ay = list(getattr(snap, 'ay', None) or [0] * 16)

    def read_port(self, regs, port):
        return self.ay[self.sel] if port & 0xC002 == 0xC000 and self.sel < 16 else 0xFF

    def write_port(self, regs, port, value, *x):
        if port & 0xC002 == 0xC000:
            self.sel = value
        elif port & 0xC002 == 0x8000 and self.sel < 16:
            self.ay[self.sel] = value
        if port & 0x8002 == 0 and not self.value & 0x20:
            self.mem.out7ffd(value)
            self.value = value


def original_sim(z80, allow128=False, contended=False):
    """The original snapshot in SkoolKit's simulator. 128K: refused for a pace ratio (its 70,908 T frame and contention are
    not modelled: the emulator meter measures it); allow128 runs it with its 7FFD paging on run()'s 48K frame, for game
    progress only (the dry run's pass counts, the look's before pictures). contended: a 48K's memory waits on run()'s clock."""
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import from_snapshot
    snap = snapshot_of(z80)
    if len(snap.ram(-1)) > 49152:
        if not allow128:
            raise Refused('%s: a 128K snapshot; the pace ratio comes from the emulator meter (the 128K frame and contention '
                          'are not modelled here)' % os.path.basename(str(z80)))
        sim = from_snapshot(Simulator, snap)
        sim.set_tracer(Paging128(sim.memory, snap.out7ffd, snap))
        return sim, snap
    if contended:
        from .sk import contended_simulator
        Simulator = contended_simulator()
    return from_snapshot(Simulator, snap), snap


def converted_sim(nex, pc, tail=True, sysrom=None, contended=False):
    """nextboot.booted_sim(), with the writes and interrupts a ROM swallows noted (watch_rom)."""
    from . import nextboot
    sim, st = nextboot.booted_sim(nex, pc, tail, sysrom, contended, dma=True)
    watch_rom(sim, st)
    return sim, st


ROM_WRITES = 200             # lost writes kept a run


def watch_rom(sim, st):
    """Note every write of a hook that a ROM swallows: st['rom_writes'] {(PC, address): (value, the byte that stays)}, the first at each.
    A hook in the alternate ROM that keeps a variable beside itself never changes it on the machine; a verifier whose area is RAM
    passes it (Fist II: R, a speed and the time account wrong). A write of the byte that is there already changes nothing, what the
    game's own code writes there is the original's, and below 0x2000 only the build's own bytes count: a hook that does the game's drawing also
    does its writes through a null pointer (Bubble Bobble, 0x0002-0x0015). And every interrupt whose routine in NextZXOS's ROM
    calls 0x386E while something else stands there, {('interrupt', page in slot 1): (times, where it came)}: a page of the build (Marsport 1.0), or 0xFF, an
    alternate ROM filled from the Next's own with other bytes there (Match Day 1.0: a hang from the start). Sinclair's routine does not leave slot 0. The
    first is seen on either ROM, the second only with NextZXOS's ($NEXCLASH_NEXT_ROM). With Layer 2 write-over on (port 0x123B) the write goes to Layer 2 (Elite)."""
    own, hook, R, mem, got = game_page(st), default_hook_code(), sim.registers, sim.memory, {}
    mine = lambda a: a >= 0x2000 or hook(a, st)                # noqa: E731

    def lost(a, v):
        pc = R[24]
        if len(got) < ROM_WRITES and not st.get('l2_over') and (pc, a) not in got and (hook(pc, st) if pc < 0x4000 else not own(pc)) and mine(a) and mem[a] != v:
            got[(pc, a)] = (v, mem[a])
    from . import z80tonex
    st['rom_writes'], st['on_lost'] = got, lost
    call, (keys, jump) = sim.opcodes[0xCD], z80tonex.ROM3_KEYS

    def called():
        # the interrupt routine's CALL at 0x004A: NextZXOS's goes to 0x386E (JP 0x02BF there). With the Next's own ROM in slot 0 a page of the build
        # in slot 1 stands in its way; an alternate ROM filled from the Next's own has the same CALL, and hooks or nothing there (Match Day 1.0)
        # A page that holds the same JP is as good as the ROM .
        if R[24] == 0x004A and st['mmu'][0] == 0xFF and (st['mmu'][1] != 0xFF and not st['nr'].get(0x8C, 0) & 0x80 or mem[0x4B] | mem[0x4C] << 8 == keys) and (
                bytes(mem[keys + i] for i in range(3)) != jump):
            key = ('interrupt', st['mmu'][1])
            sp = R[12] + 8                                     # AF, HL, BC and DE lie above the return address
            n, at = got.get(key, (0, mem[sp & 0xFFFF] | mem[(sp + 1) & 0xFFFF] << 8))
            got[key] = n + 1, at
        call()
    sim.opcodes[0xCD] = called
    return got


def note_pages(st, at, before, now):
    """An interrupt came at `at`, inside a hook, and is over: the pages it changed are noted in st['rom_writes'], {('pages', slot): (times, at, page
    before, page now)}. The hook runs on in another page, or on the ROM. A game's own routine that writes port 0x7FFD does that on the Next: the write
    puts the ROM back into slots 0 and 1 and the paged bank into 6 and 7 (Thunderbirds 1.0; its music lies in another bank)."""
    for k, (a, b) in enumerate(zip(before, now)):
        if a != b:
            n, *first = st['rom_writes'].get(('pages', k), (0, at, a, b))
            st['rom_writes'][('pages', k)] = (n + 1, *first)


def rom_writes_text(got):
    """One line for watch_rom()'s notes, None for none."""
    if not got:
        return None
    turned = sorted((k[1],) + v for k, v in got.items() if k[0] == 'pages')
    if turned:
        slot, n, at, was, now = turned[0]
        rest = rom_writes_text({k: v for k, v in got.items() if k[0] != 'pages'})
        return ('an interrupt inside a hook changes the hook\'s pages: slot %d had page %d and has %s when it returns (%d times, first at 0x%04X): the game\'s routine writes port 0x7FFD, '
                'which sets slots 0, 1, 6 and 7 on the machine (put the page back when the routine returns, keep the hooks out of these slots, or interrupts off for a short hook)' % (
                    slot, was, 'the ROM' if now == 0xFF else 'page %d' % now, n, at)) + ('; ' + rest if rest else '')
    ints = sorted((page, n, at) for (what, page), (n, at) in got.items() if what == 'interrupt')
    got = {k: v for k, v in got.items() if k[0] != 'interrupt'}
    text = ints and ('an interrupt runs the ROM\'s routine while %s (%d times, first at 0x%04X): NextZXOS\'s ROM calls 0x386E there, a crash on '
                     'the machine (bring Sinclair\'s ROM: patch.altrom, or keep interrupts off while a page is there)' % (
                         'the build\'s page %d stands in slot 1' % ints[0][0] if ints[0][0] != 0xFF else 'the build\'s own ROM has no such routine at 0x386E',
                         sum(n for _, n, _ in ints), ints[0][2]))
    if not got:
        return text or None
    at = sorted({a for _, a in got})
    (pc, a), (v, was) = sorted(got.items())[0]
    return (text + '; ' if text else '') + ('a hook writes into ROM, the write is lost on the machine: %d address(es) from 0x%04X to 0x%04X, first by the hook code at 0x%04X: 0x%02X to '
            '0x%04X, which stays 0x%02X (keep a hook\'s variables in RAM: a page of its own or the game\'s free bytes)' % (len(at), at[0], at[-1], pc, v, a, was))


def schedule(start, keys, warm):
    """start: '5-9:SPACE; 40-44:ENTER' (simrun.parse_keys: 0-based frames, inclusive); keys: held from frame `warm` on.
    A tapped key (tap()) is down in its frames only, counted from `warm`.
    -> [(first, last or None, keys)]"""
    from .simrun import parse_keys
    out = [(a, b, sorted(k)) for a, b, k in parse_keys(start)]
    held = held_keys(keys)
    for key, down, every in [tap(k) for k in held or () if '/' in k]:       # a tapped key: its own rows, over the plain ones
        out += [(warm + i * every, warm + i * every + down - 1, [key]) for i in range((LEAD_CAP + 4 * FRAMES) // every)]
    held = [k for k in held or () if '/' not in k]
    if held:
        sets = turns(held)
        last = warm
        if len(sets) > 1:
            out += [(warm + i * TURN, warm + i * TURN + TURN - 1, sets[i & 1]) for i in range((LEAD_CAP + 4 * FRAMES) // TURN)]
            last = out[-1][1] + 1
        out.append((last, None, sets[0]))
    return out


def alt_code(img, rom=None, gap=16):
    """The addresses of an alt ROM image that hold the build's own bytes: where it differs from Sinclair's 48K ROM, gaps
    of up to `gap` bytes filled (a hook's bytes that happen to equal the ROM's stay inside it). -> set"""
    if rom is None:
        from .build import rom48
        rom = rom48()
    diff = [a for a in range(min(len(img), len(rom), 0x4000)) if img[a] != rom[a]]
    out = set()
    for a, b in zip(diff, diff[1:] + [None]):
        out.add(a)
        if b is not None and b - a <= gap:
            out.update(range(a, b))
    return out


def default_hook_code(rom=None):
    """hook_code for run(): slot 0/1 mapped to RAM, or the alt ROM (NR 0x8C reads it: MMU 0xFF) where its image holds the
    build's bytes (alt_code). -> fn(pc, st)"""
    cache = {}

    def hook_code(pc, s):
        if s is None or pc >= 0x4000:
            return False
        if s['mmu'][pc >> 13] != 0xFF:
            return True
        alt = s.get('alt')
        if not alt or s['nr'].get(0x8C, 0) & 0xC0 != 0x80:
            return False
        n = (s.get('p7ffd', 0) >> 4) & 1                  # the image the ROM select picks (nextboot.boot's romn() & 1)
        if n not in cache:
            cache[n] = alt_code(alt[n], rom)
        return pc in cache[n]
    return hook_code


def game_page(st):
    """The test a pass at a watched address must meet: -> fn(pc), True when the slot holding pc maps the game's own page.
    The game's page is the one mapped there now (call it at the start state), or for slots 6/7 the 128K bank the game's
    0x7FFD paging selects. A hook that maps its state page into a slot during each call can have its own code at the
    `Pace pass` address: that is no game pass (it gave a fake 17x pace ratio and a divergence stopped mid-hook). st None
    (the original, no hook pages): every pass counts."""
    if st is None:
        return lambda pc: True
    base = list(st['mmu'])

    def own(pc):
        s = pc >> 13
        m = st['mmu'][s]
        return m == base[s] or s >= 6 and m == 2 * (st.get('p7ffd', 0) & 7) + s - 6
    return own


def run(sim, frames, watch=(), keys=(), st=None, phase=0, hook_code=None, warm=0, on_frame=None, read_waits=False, on_pc=None, on_int=None, times=None, on_key=None):
    """Free-run sim for warm + `frames` interrupts; passes and time are counted after the first `warm` frames. keys: a
    schedule (schedule()) or a list held throughout. watch: addresses whose executions are counted while their slot maps
    the game's own page (game_page: never a hook page's code at the same address). st: the Next model's state
    (NR 7 speed, MMU) or None (the original at 3.5 MHz). hook_code(pc, st) -> True for hook code below 0x4000 (default: slot 0/1
    mapped to RAM, or the build's bytes in the alt ROM); above it, code in any page that is not the game's own there (game_page) is hook
    code (Sir Fred's page at slot 6 ran as game code, its hook time counted nowhere). on_frame(frame, counts) at each frame's end (before its interrupt);
    True stops the run; it may append rows to a schedule list, read from the next frame on (the bulk look presses the start
    keys again). read_waits: at 28 MHz one clock more for each memory read (core 3.02). on_pc(pc, T since the interrupt) before each
    instruction, on_int(pc) at each interrupt taken (nexclash/beamlog.py). -> dict(counts, busy, idle, hooks {entry: [calls, cycles,
    cycles by speed]}, dma, frames, reads28: the memory reads made at 28 MHz, trap: a reboot.Reboot).
    LD A,I / LD A,R read P/V = 0 (the IFF2 quirk) exactly when this loop takes an interrupt right after them, on this
    loop's clock: skoolkit's own test uses its T counter, which the Next model's speeds and the phase do not follow."""
    R, mem, ops = sim.registers, sim.memory, sim.opcodes
    frame_c = FRAME_T * 8
    cyc = [phase % FRAME_T * 8]
    sched = keys if keys and isinstance(keys[0], tuple) else [(0, None, list(keys))]
    held = lambda f: sorted({k for a, b, ks in sched if a <= f and (b is None or f <= b) for k in ks})
    ports = Ports(sim.tracer, held(0), lambda: cyc[0] // 8 % FRAME_T, st, mem, on_key)
    sim.set_tracer(ports)
    watch = set(watch)
    counts, hooks = collections.Counter(), {}
    nr = st['nr'] if st is not None else {}
    mmu = st['mmu'] if st is not None else None
    late = floatbus.NEXT_WAITS - 14335 if st is not None else 0     # sk.contended_simulator's first wait is the 48K's, at 14335
    ula = sim if hasattr(sim, 'waits') else None                   # sk.contended_simulator: the ULA's waits go on the clock
    if ula is not None:
        ula.mmu = mmu
    own = game_page(st)
    if hook_code is None:
        hook_code = default_hook_code()
    busy = idle = reads28 = 0
    lost = [0, 0]                                                  # interrupts that found interrupts off; of those, in a hook
    inside, was_hook, was_ret = None, False, False                 # [entry, sp at entry]; the last instruction was hook code
    cut = []                                                       # interrupts taken inside a hook: (return address, SP, the pages, where)
    frame, next_int, total = 0, frame_c, warm + frames
    nxt = [next_int]
    trap = Reboot()
    eds = sim.after_ED
    kept = {k: eds[k] for k in (0x57, 0x5F)}

    def ld_a_ir(orig):
        def func():
            orig()
            if R[26]:                                    # ends at cyc + 9 T at this speed: an interrupt taken then reads 0
                end = cyc[0] + 9 * MULT[nr.get(7, 0) & 3]
                R[1] = R[1] & 0xFB | (0 if end >= nxt[0] else 0x04)
        return func
    for k, f in kept.items():
        eds[k] = ld_a_ir(f)
    try:
        while frame < total:
            pc = R[24]
            if trap.last is None or not 0 < pc - trap.last <= 4:                # a jump
                if pc == 0 and mmu is not None and mmu[0] != 0xFF:
                    trap.last = None                                          # a page of the build's own in slot 0
                trap.step(pc, R[12], mem.__getitem__, frame, st.get('p7ffd') if st is not None else getattr(mem, 'o7ffd', None))
            else:
                trap.last = pc
            if on_pc is not None:
                on_pc(pc, cyc[0] // 8 % FRAME_T)
            if cut and pc == cut[-1][0] and R[12] == cut[-1][1]:            # the interrupt that came inside a hook is over
                _, _, before, at = cut.pop()
                note_pages(st, at, before, mmu)
            if frame == warm and warm:
                counts.clear(); hooks.clear(); busy = idle = reads28 = 0
                lost[:] = 0, 0
                ports.polls = 0
                if times is not None:
                    times.clear()
                warm = 0
            if pc in watch and own(pc):
                counts[pc] += 1
                if times is not None:
                    times.setdefault(pc, []).append(cyc[0])
            in_hook = mmu is not None and (hook_code(pc, st) if pc < 0x4000 else not own(pc))    # above it: a page of the build's own
            if in_hook and not was_hook and not (inside is not None and was_ret):
                inside = [pc, R[12]]                                # a new entry (not a return from code it called)
                hooks.setdefault(pc, [0, 0, [0, 0, 0, 0]])[0] += 1
            was_hook = in_hook
            op = mem[pc]
            was_ret = op in RETS or op == 0xED and mem[(pc + 1) % 65536] in (0x45, 0x4D)
            if mem[pc] == 0x76 and R[26]:                    # HALT, interrupts on: asleep until the next one
                idle += next_int - cyc[0]
                cyc[0] = next_int
                R[24] = (pc + 1) % 65536
            else:
                t0 = R[25]
                n = mem_reads(mem, pc) if mmu is not None and nr.get(7, 0) & 3 == 3 else 0     # before it runs: it may change the pages
                held0 = st.get('dma_t', 0) if st is not None else 0
                if ula is not None:
                    ula.waits, ula.clock = 0, 0 if nr.get(7, 0) & 3 or nr.get(8, 0) & 0x40 else (cyc[0] // 8 - late) % FRAME_T
                ops[mem[pc]]()
                sp = nr.get(7, 0) & 3
                dc = (R[25] - t0) * MULT[sp]
                if ula is not None:
                    dc += ula.waits * 8
                if n and sp == 3:
                    own_t = R[25] - t0 - (st.get('dma_t', 0) - held0)            # the instruction's own, a DMA block aside
                    if op & 0xC7 == 0xC0 and own_t > 5:                          # a RET cc that was taken
                        n += 2
                    elif op == 0xED and own_t > 21:                              # a block move run as one step (fast_ldir)
                        n *= (own_t + 5) // 21
                    reads28 += n
                    if read_waits:
                        dc += n
                cyc[0] += dc
                busy += dc
                if in_hook:                                     # setdefault: a hook may span the warm-up's end,
                    h = hooks.setdefault(inside[0], [0, 0, [0, 0, 0, 0]])   # which clears hooks mid-call
                    h[1] += dc
                    h[2][sp] += dc
            if cyc[0] >= next_int:
                frame += 1
                start, next_int = next_int, next_int + frame_c
                nxt[0] = next_int
                ports.hold(held(frame))
                if on_frame is not None and on_frame(frame, counts):
                    total = frame
                if not R[26]:                                  # IFF off as it comes: lost (the pulse's 32 T are not waited for)
                    lost[0] += 1
                    lost[1] += bool(in_hook)
                if R[26] and in_hook and 'rom_writes' in st:
                    cut[:] = [c for c in cut if c[1] > R[12]] + [(R[24], R[12], list(mmu), R[24])]
                if R[26]:
                    trap.last = None
                    if on_int is not None:
                        on_int(R[24])
                if R[26] and cyc[0] < start + INT_T * 8:
                    sim.accept_interrupt(R, mem, pc)
                    cyc[0] += (13 if R[27] != 2 else 19) * 8
                elif R[26]:                                    # an instruction ran past the /INT window: take it late
                    sim.accept_interrupt(R, mem, pc)            # (fast_ldir runs a block move as one step)
    finally:
        eds[0x57], eds[0x5F] = kept[0x57], kept[0x5F]
    why = dma.not_modelled(st, ports.dma)
    d = st.get('zxndma') if st is not None else None
    return {'counts': counts, 'busy': busy, 'idle': idle, 'hooks': hooks, 'dma': (ports.dma or 1) if why else 0, 'dma_why': why,
            'dma_run': (d.jobs, d.bytes, d.t) if d is not None and d.jobs else None, 'frames': frames, 'reads28': reads28, 'trap': trap,
            'polls': ports.polls, 'lost': tuple(lost)}


def first_use(sim, addrs, frames, keys=(), phase=0):
    """The ORIGINAL run free (sim: original_sim; keys: a schedule) for up to `frames` frames:
    {address: ('runs' | 'reads', frame)} for those of addrs it runs or reads before it writes them. It ends with the first
    frame that shows one (one is enough)."""
    left, used, frame = set(addrs), {}, [0]
    base = type(sim.memory)

    class Watched(base):
        def __getitem__(self, a):
            if a.__class__ is int and a in left:
                left.discard(a)
                used[a] = ('runs' if a == sim.registers[24] else 'reads', frame[0])
            return base.__getitem__(self, a)

        def __setitem__(self, a, v):
            if a.__class__ is int:
                left.discard(a)
            base.__setitem__(self, a, v)

    if base is list:
        sim.memory = Watched(sim.memory)
        sim.create_opcodes()                # the opcodes hold the memory they were made with
    else:
        sim.memory.__class__ = Watched      # a 128K machine's paged memory

    def end(f, _counts):
        frame[0] = f + 1
        return bool(used) or not left
    run(sim, frames, keys=keys, phase=phase, on_frame=end)
    return used


def first_use_selfcheck():
    """A made-up program: it reads one byte before writing it, writes another first, and calls into a third."""
    from skoolkit.simulator import Simulator
    mem = [0] * 65536
    code = bytes((0x3A, 0x10, 0x5B, 0x32, 0x11, 0x5B, 0x3A, 0x11, 0x5B, 0xCD, 0x20, 0x5B, 0x18, 0xFE))
    mem[0x8000:0x8000 + len(code)] = code
    mem[0x5B20] = 0xC9
    sim = Simulator(mem, {'PC': 0x8000, 'SP': 0xF000}, {'iff': 0})
    got = first_use(sim, (0x5B10, 0x5B11, 0x5B20, 0x5B30), 2)
    want = {0x5B10: ('reads', 0), 0x5B20: ('runs', 0)}
    return [] if got == want else ['first_use self-check: %r, expected %r' % (got, want)]


def patched_sites(sites, snap, st):
    """Sites (docs/sites/<slug>.json entries with an addr) whose bytes the booted build changed: the hooked ones."""
    out = []
    for s in sites:
        a = s.get('addr')
        if a is None:
            continue
        a = int(str(a), 0)
        if a >= 0x4000 and any(st['mem'][(a + i) % 65536] != snap.ram(-1)[(a + i - 0x4000) % 49152] for i in range(3)):
            out.append((a, s.get('name', '0x%04X' % a)))
    return out


def pick_pass(cands, counts, frames):
    """The pass address: of the candidates, the one the ORIGINAL ran most often while at most once a frame. -> addr or None."""
    ok = [(counts.get(a, 0), -i, a) for i, a in enumerate(cands) if 0 < counts.get(a, 0) <= frames]
    return max(ok)[2] if ok else None                 # a tie: the site listed first


SCHEDULE = re.compile(r'^\s*\d+\s*(?:-\s*\d*\s*)?:')     # '5-9:SPACE' (a frame range first), not 'K:FIRE then 0'


def start_keys(text, gap=35, hold=5, first=5):
    """'SPACE then ENTER' (discover's "start"), 'K:FIRE then 0' (Kempston names) or '5-9:SPACE; 40-44:ENTER' -> the
    schedule string."""
    text = (text or '').strip()
    if not text or SCHEDULE.match(text):
        return text
    keys = [k.strip().upper() for k in text.replace(',', ' then ').split(' then ') if k.strip()]
    out, at = [], first
    for k in keys:
        if re.match(r'WAIT \d+$', k):            # a start wait in frames (discover.given_start)
            at += int(k.split()[1])
            continue
        out.append('%d-%d:%s' % (at, at + hold - 1, '+'.join(k.split())))
        at += gap
    return '; '.join(out)


START_FORM = '`SPACE then ENTER` or `5-9:SPACE; 40-44:ENTER` (first and last frame, a `;` between the presses, nothing after the keys)'


def read_keys(start, keys):
    """The start and the held keys (None: KEYS) as every step reads them -> (schedule text, its presses, held keys). ValueError, which names
    the notes line, for what the simulator or the emulator meter cannot press (A224)."""
    from .jnext import jnext_key, tap_check
    from .simrun import parse_keys
    try:
        text = start_keys(start)
        parsed = parse_keys(text)
        for k in sorted({k for _, _, ks in parsed for k in ks}):
            jnext_key(k)
    except ValueError as e:
        raise ValueError('`Pace start`: %s. Write %s' % (e, START_FORM))
    try:
        held = default_held(keys) if keys is None else held_keys(keys) or []
        names = [tap(k)[0] if '/' in k else k for k in held]
        key_ports(names)
        for k in names:
            jnext_key(k)
        tap_check(held)
    except ValueError as e:                              # Refused too: an unknown key name
        raise ValueError('`Pace keys`: %s. Write the keys with commas, and nothing after them: `O, P, SPACE`' % e)
    return text, parsed, held


def first_pass(z80, cands, sched, phase, cap=None, contended=False):
    """The frame of the original's first pass of any candidate under this schedule (A225: the pace window starts there, so an
    intro or demo longer than the window is not counted as 0 passes); 0 when one runs in the first frame, None when none runs
    in `cap` frames (the window then starts at frame 0, as before, and the report says not measured)."""
    if not cands:
        return None
    got, cap = [], LEAD_CAP if cap is None else cap

    def seen(f, counts):
        if any(counts.get(c) for c in cands):
            got.append(f - 1)                       # counts so far ran in frame f - 1 (on_frame comes at a frame's end)
            return True
    run(original_sim(z80, contended=contended)[0], cap, cands, sched, phase=phase, on_frame=seen)
    return got[0] if got else None


def reads_matter(o, c, cands):
    """Is the build's run without the read waits worth its time? Only when they can make a deficit or hide a build that is too fast: without
    them it can gain no more than their share of its busy time."""
    if not c['reads28'] or not o['counts']:
        return False
    p = pick_pass(cands, o['counts'], o['frames']) if len(cands) > 1 else cands[0]
    ratio = c['counts'].get(p, 0) / max(1, o['counts'].get(p, 0))
    return ratio < DEFICIT or ratio * c['busy'] / max(1, c['busy'] - c['reads28']) > FAST


def measure(z80, nex, sites=(), at=None, frames=FRAMES, keysets=((), None), syms=None, start=''):
    """-> report dict. keysets: key lists; None = the default held keys (KEYS). start: start_keys() text, pressed the
    same frames in both runs; held keys begin when it ends."""
    _, snap = original_sim(z80)
    phase = snap.tstates
    sim0, st0 = converted_sim(nex, snap.pc, contended=True)
    found = patched_sites(sites, snap, st0)
    names = {a: n for a, n in found}
    cands = [at] if at is not None else [a for a, _ in found]
    start = start_keys(start)
    from .simrun import parse_keys
    delay, start = start_delay(lambda: (original_sim(z80, contended=True)[0], None),
                               lambda: converted_sim(nex, snap.pc, contended=True), phase, start)
    after = max([(b if b is not None else a) + 1 for a, b, _ in parse_keys(start)] or [0])
    res = {'frames': frames, 'runs': [], 'sites': ['%s 0x%04X' % (n, a) for a, n in found], 'syms': syms or {},
           'start': start, 'delay': delay}
    clocks = []                                                # per key set: the pass clocks of the original and the build
    for keys in keysets:
        keys = default_held(keys) if keys is None else held_keys(keys) or []
        sched = schedule(start, keys, after)
        plain = first_pass(z80, cands, sched, phase)
        for waits in (True, False):                        # start keys that miss their menu on the slower machine: both sides without waits, and said
            lead = plain and first_pass(z80, cands, sched, phase, cap=plain * 3 // 2 + 600, contended=True) if waits else plain
            if waits and lead is None:
                continue
            to = {}
            o = run(original_sim(z80, contended=waits)[0], frames, cands, sched, phase=phase, warm=lead or 0, times=to)
            if any(o['counts'].values()):
                break
        res.setdefault('lead', []).append(lead)
        if res['runs'] or not waits:
            sim0, st0 = converted_sim(nex, snap.pc, contended=waits)
        tc = {}
        c = run(sim0, frames, cands, sched, st=st0, phase=phase, warm=lead or 0, read_waits=True, times=tc)
        clocks.append((to, tc, sched, lead or 0, waits))
        fast = c
        if reads_matter(o, c, cands):                      # once more as core 3.03 runs it: no read waits at 28 MHz
            sim0, st0 = converted_sim(nex, snap.pc, contended=waits)
            fast = run(sim0, frames, cands, sched, st=st0, phase=phase, warm=lead or 0)
        res['runs'].append({'keys': keys, 'orig': o, 'conv': c, 'conv303': fast, 'waits': waits})
    o0 = res['runs'][0]['orig']['counts']
    p = at if at is not None else pick_pass(cands, o0, frames)
    res['pass'] = p
    res['pass_name'] = names.get(p, 'given' if at is not None else None)
    if p is None:
        return res
    for r, (to, tc, sched, lead, waits) in zip(res['runs'], clocks):
        r['slowest'] = slowest(to.get(p, []), tc.get(p, []))
    to, _, sched, lead, waits = clocks[0]
    share = burst_share(to.get(p, []))
    if share > BURST:
        loops = len(to[p]) * (1 - share)
        res['burst'] = share, steadier(original_sim(z80, contended=waits)[0], frames, sched, phase, lead, loops, set(cands))
    # no HALT in the original's pass and a build that waits at 28 MHz to give the time back: this model reads that too kindly
    o, c = res['runs'][0]['orig'], res['runs'][0]['conv']
    res['free28'] = free_waits(o, c, p)
    return res


def free_waits(orig, conv, p):
    """A free-running game (no HALT time in the original) whose build polls the raster line from a hook at 28 MHz, more than
    POLLS times a pass: time given back by waiting. Counted delay loops are not seen."""
    return orig['idle'] * 50 < orig['busy'] + orig['idle'] and conv.get('polls', 0) > POLLS * max(1, conv['counts'].get(p, 0))


def own_loops(mem, sites, ran, at=None):
    """The loops of a game with a HALT of their own that reach a hooked site and are not the loop of the pass address `at`: scenes, messages, a
    second game part. The pace is measured on one loop only; a hook's time can cost such a scene its pace unseen (La Corona Encantada: the pass at 1.00,
    a talking scene at 0.91). Read from the code (nexclash/codescan.py), not run: the sites' own code backwards over every CALL and JP to it.
    mem: 64K of the original; sites: hooked addresses; ran: 64K flags of what the recording ran (loopcheck.ran_flags of the survey): code
    it never reached is not listed, and data that looks like code neither. -> [(loop's first address, its HALT, the hooked site it reaches)]"""
    from . import codescan as cs
    body, target = {}, {}

    def walk(e):                                           # the routine's instructions that ran: falling through and by its jumps
        got, todo = {}, [e]
        while todo and len(got) < 400:
            a = todo.pop() & 0xFFFF
            if a in got or a < 0x4000 or not ran[a]:
                continue
            got[a] = b = bytes(mem[a + i & 0xFFFF] for i in range(cs.length(mem, a)))
            t = cs._jump(mem, a, b[0])
            todo += [] if t is None else [t]
            if b[0] not in (0xC9, 0x18, 0xC3, 0xE9) and b not in (b'\xED\x45', b'\xED\x4D', b'\xDD\xE9', b'\xFD\xE9'):
                todo.append(a + len(b))
        return got

    def of(e):                                             # one routine: {address: bytes}, every CALL target in it
        if e not in body:
            body[e] = walk(e)
            target[e] = {b[1] | b[2] << 8 for b in body[e].values() if len(b) == 3 and (b[0] == 0xCD or b[0] & 0xC7 == 0xC4)}
        return body[e]
    entries = {mem[a + 1] | mem[a + 2] << 8 for a in range(0x4000, 0xFFFD) if mem[a] in (0xCD, 0xC3) or mem[a] & 0xC7 == 0xC4}
    entries = {e for e in entries if e >= 0x4000 and ran[e]}
    draws, halts = {}, {}                                  # entry: the hooked site it runs into; entry: the HALT it runs into
    for e in entries:
        for a, b in of(e).items():
            if a in sites and at != a:
                draws.setdefault(e, a)
            if b == b'\x76':
                halts.setdefault(e, a)
    for kind in (draws, halts):
        for _ in range(4):                                 # four calls deep
            more = {e: next(kind[t] for t in target[e] if t in kind) for e in entries if e not in kind and any(t in kind for t in target[e])}
            if not more:
                break
            kind.update(more)
    out = {}                                               # by HALT: loops that share one wait are one scene
    for e in sorted(entries):
        code = body[e]
        for a, b in code.items():                          # a jump back closes a loop
            t = cs._jump(mem, a, b[0])
            if t is None or t > a or t not in code:
                continue
            inside = {x: y for x, y in code.items() if t <= x <= a}
            calls = [y[1] | y[2] << 8 for x, y in sorted(inside.items()) if len(y) == 3 and (y[0] == 0xCD or y[0] & 0xC7 == 0xC4)]
            draw = next((x for x in inside if x in sites and x != at), None) or next((draws[c] for c in calls if c in draws), None)
            halt = next((x for x, y in inside.items() if y == b'\x76'), None) or next((halts[c] for c in calls if c in halts), None)
            main = at is not None and (at in inside or any(at in of(c) or at == c for c in calls if c >= 0x4000))
            if draw and halt and not main:
                out.setdefault(halt, (t, halt, draw))
    return sorted(out.values())


LOOP_KEY = 'Pace loop'


def loops_open(mem, sites, ran, at, notes):
    """The line that asks for the pace of every other loop (own_loops), or None: each needs `- Pace loop: 0x924E: 0.9871 <how measured>` (the
    HALT's address; the figure is held to PACE_MIN) or `- Pace loop: 0x924E: not measured: <why its pace cannot suffer>` in the notes."""
    said = {int(m.group(1), 16): m.group(2).strip() for m in re.finditer(r'(?mi)^\s*[-*]\s*%s:\s*0x([0-9a-f]{4})\s*:\s*(.+)$' % LOOP_KEY, notes or '')}
    ask = []
    for loop, halt, site in own_loops(mem, sites, ran, at):
        text = said.get(halt, '')
        m = re.match(r'(\d\.\d+)\s+\S', text)
        if m and float(m.group(1)) < PACE_MIN:
            return 'pace: the loop with its HALT at 0x%04X runs at %s of the original, below the %.2f minimum: make its hooks faster' % (halt, m.group(1), PACE_MIN)
        if not m and not (text.lower().startswith('not measured:') and len(text.split()) >= 6):
            ask.append('0x%04X (loop at 0x%04X, draws through the hook at 0x%04X)' % (halt, loop, site))
    return ask and ('pace: measured on the loop of the pass address only; the recording also ran %d loop(s) with a HALT of their own that draw through a hook: %s. '
                    'Measure each (`python -m nexclash.looppace` works all of them out from the recording; or `python -m nexclash.pace` with an address in that loop as the probe and start keys that lead there), then write `- %s: 0xHALT: '
                    '0.9871 <how>`, or `- %s: 0xHALT: not measured: <why its pace cannot suffer>`' % (len(ask), '; '.join(ask), LOOP_KEY, LOOP_KEY)) or None


HOOK_PAGE = 25               # the selfchecks' hook state page (any page that is not the game's)
DRY_FRAMES = 600             # frames after the start keys the dry run watches
DRY_EVERY = 8               # the pass must run at least once every this many frames on average, and in the last quarter


def routine_times(z80, entry, start='', keys=(), calls=6, phases=8, frames=LEAD_CAP):
    """T of the original's routine at `entry` (left by a RET): [(plain T, [T with memory waits at each of `phases` places of the beam])] for its first
    `calls` calls under these keys, interrupts off. 48K and 128K: SkoolKit's own CMIOSimulator, the 128K with its frame and its odd banks."""
    import copy
    from skoolkit.cmiosimulator import CMIOSimulator
    from skoolkit.simulator import Simulator
    from .simrun import parse_keys
    sim, snap = original_sim(z80, allow128=True)
    R, op, got = sim.registers, sim.memory[entry], []
    was = sim.opcodes[op]

    def seen():
        if R[24] == entry and len(got) < calls:
            got.append((copy.deepcopy(sim.memory), list(R)))
        was()
    sim.opcodes[op] = seen
    after = max([(b if b is not None else a) + 1 for a, b, _ in parse_keys(start_keys(start))] or [0])
    run(sim, frames, keys=schedule(start_keys(start), list(keys), after), phase=snap.tstates, on_frame=lambda f, c: len(got) >= calls)
    big = len(sim.memory) == 0x20000
    frame = 70908 if big else FRAME_T

    def one(cls, mem, regs, at):
        s = cls(copy.deepcopy(mem), config={'frame_duration': frame, 'int_active': 36 if big else INT_T})
        s.registers[:len(regs)] = regs
        q, m = s.registers, s.memory
        q[25], q[26] = at, 0
        sp = q[12]
        ret = m[sp] | m[(sp + 1) & 0xFFFF] << 8
        while q[24] != ret or q[12] != (sp + 2) & 0xFFFF:
            if q[25] - at > 20 * frame:
                raise Refused('0x%04X does not return within 20 frames' % entry)
            s.opcodes[m[q[24]]]()
        return q[25] - at
    return [(one(Simulator, m, g, 0), [one(CMIOSimulator, m, g, frame * k // phases) for k in range(phases)]) for m, g in got]


def site_addrs(sites):
    """Addresses of docs/sites/<slug>.json entries (the dry run's pass candidates without a `Pace pass`)."""
    out = []
    for x in sites or ():
        try:
            out.append(int(str(x['addr']), 0))
        except (KeyError, TypeError, ValueError):
            pass
    return sorted(set(out))


def screen_png(scr):
    """A 6912-byte ULA screen -> PNG bytes, 512x384. Written here: this file is one of games' dependencies, and the
    picture tools (looksbs) bring a development-only module with them."""
    import struct
    import zlib
    pal = bytes((255 if i & 8 else 205) * (i >> b & 1) for i in range(16) for b in (1, 2, 0))
    rows = bytearray()
    for y in range(192):
        a = ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2)
        row = bytearray(1)                                      # filter: none
        for x in range(32):
            at, bits = scr[6144 + y // 8 * 32 + x], scr[a + x]
            for k in range(8):
                row += bytes([(at >> 3 & 8) | (at & 7 if bits & (0x80 >> k) else at >> 3 & 7)]) * 2
        rows += row * 2

    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 512, 384, 8, 3, 0, 0, 0)) + chunk(b'PLTE', pal)
            + chunk(b'IDAT', zlib.compress(bytes(rows))) + chunk(b'IEND', b''))


def screen_note(sim, folder, who):
    """The screen the run ended on, saved in folder -> words for the fault line ('' without a folder)."""
    if not folder:
        return ''
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, 'dryrun_%s.png' % who)
    with open(path, 'wb') as f:
        f.write(screen_png(bytes(sim.memory[0x4000 + i] for i in range(6912))))
    return '. The screen it ended on: %s' % path


def sat_range(pcs, gap=32):
    """pcs: the PC at frame ends. -> (lo, hi, how many) of the stretch of code (addresses at most gap apart) they fell in
    most, None: none."""
    runs = []
    for a in sorted(pcs):
        if runs and a - runs[-1][1] <= gap:
            runs[-1][1:] = [a, runs[-1][2] + 1]
        else:
            runs.append([a, a, 1])
    return tuple(max(runs, key=lambda r: r[2])) if runs else None


def screen_text(mem, font=None):
    """The words on the screen in the ROM's font (or the one CHARS points at, in RAM): rows with 3 or more readable
    characters, inverse cells too. font: the 768 bytes of characters 32-127 (None: the 48K ROM's). '' when none."""
    if font is None:
        try:
            from .build import rom48
            font = bytes(rom48()[0x3D00:0x4000])
        except (OSError, ImportError, ValueError, SystemExit):
            font = b''
    fonts, chars = [font], mem[0x5C36] + 256 * mem[0x5C37] + 256
    if 0x5C00 <= chars <= 0xFD00:
        fonts.append(bytes(mem[chars + i] for i in range(768)))
    glyphs = {}
    for f in fonts:
        for i in range(1, len(f) // 8):                        # 0 is the space
            g = bytes(f[8 * i:8 * i + 8])
            if any(g) and any(x != 255 for x in g):
                glyphs.setdefault(g, chr(32 + i))
                glyphs.setdefault(bytes(x ^ 255 for x in g), chr(32 + i))
    out = []
    for row in range(24):
        a = 0x4000 + ((row & 0x18) << 8) + ((row & 7) << 5)
        line = ''.join(glyphs.get(bytes(mem[a + col + 256 * y] for y in range(8)), ' ') for col in range(32))
        if sum(c.isalnum() for c in line) >= 3:
            out.append(' '.join(line.split()))
    return ' / '.join(out)


def where_note(sim, pcs):
    """Where a run that did not pass sat -> words for the fault line: the code it was in at most frame ends of the last
    quarter, and the text its screen shows where the font is readable."""
    at = sat_range(pcs)
    said = '. It sat in 0x%04X-0x%04X (%d of %d frame ends)' % (at[0], at[1], at[2], len(pcs)) if at else ''
    text = screen_text(sim.memory)
    return said + ('; the screen reads "%s"' % text[:200] if text else '; no text readable on the screen')


def life_note(seen):
    """(frame, the screen's words) of a lives or game over page, or None -> the words for a fault line."""
    if seen:
        return '. A life was lost or the game ended: at frame %d the screen read "%s"' % seen
    return '. No lives or game over page was seen on the way (only the ROM\'s font can be read)'


def dry_run(z80, nex=None, start='', keys=None, at=None, cands=(), frames=DRY_FRAMES, shots=None, orig=None):
    """The pace inputs tried before any pace or picture check: the start keys, then the held keys (None: KEYS), on the
    original snapshot and, given one, on the build, in the simulator. The pass address (at, else the candidate the original
    ran most while at most once a frame) must run at least once every DRY_EVERY frames from its first pass on (a lead-in
    after the start keys, a demo or a level intro, is not held against it), and in the last quarter. A 128K original runs
    with its paging for the pass counts (original_sim allow128); refused there, the build alone is run.
    -> (problems, lines); problems are fixable (keys, address, a build that stalls). Refused: a 128K snapshot without both.
    orig: a .nex that stands for the original (a tape game's plain build, the notes' `Pace original`).
    A problem says where the run sat (where_note()); shots: a folder; it then saves and names the screen the run ended on."""
    lines = []
    try:
        text, parsed, held = read_keys(start, keys)
    except ValueError as e:
        return ['the keys: %s' % e], lines
    after = max([(b if b is not None else a) + 1 for a, b, _ in parsed] or [0])
    cands = [at] if at is not None else sorted(set(cands))
    if not cands:
        return ['no pass address: write `- Pace pass: 0xADDR` (code the game runs once a pass: its main loop or screen '
                'copy)'], lines
    ost = None
    try:
        if orig and str(orig).endswith('.nex'):
            snap = snapshot_of(z80)
            osim, ost = converted_sim(orig, snap.pc)
        else:
            osim, snap = original_sim(z80, allow128=True)
    except Refused:
        if not nex or at is None:                        # 128K: only the build can run, and it needs the pass address
            raise
        osim, snap = None, snapshot_of(z80)
    if nex and osim is not None and not str(orig).endswith('.nex'):
        delay, text = start_delay(lambda: (original_sim(z80, allow128=True)[0], None),
                                  lambda: converted_sim(nex, snap.pc), snap.tstates, text)
        if delay:
            after += delay
            lines.append('  the start keys come %d frames later in both runs: the build\'s start-up reads no key before then and '
                         'swallowed the first one' % delay)
    sched = schedule(text, held, after)
    last = after + frames - max(1, frames // 4)
    died = {}                                               # simulator object -> the first lives / game over page seen

    def side(sim, st, phase, times=None):
        first, mark, pcs = {}, {}, []

        def seen(f, counts):
            if f > after and not f % 25 and sim not in died:
                page = screen_text(sim.memory)
                if page.count(' / ') < 4 and LIVES.search(page):
                    died[sim] = f, page[:80]
            if f >= last:
                pcs.append(sim.registers[24])
            for c in cands:
                if counts.get(c) and c not in first:
                    first[c] = f
            if f == last:
                mark.update(counts)
        r = run(sim, frames, cands, sched, st=st, phase=phase, warm=after, on_frame=seen, times=times)
        return r['counts'], first, mark, pcs
    where = 'in %d frames after the start keys (frame %d on)' % (frames, after)

    def judge(who, counts, first, mark):
        n, late = counts.get(p, 0), counts.get(p, 0) - mark.get(p, 0)
        hint = ('. A key the game wants let go and pressed again: tap it (%s)' % TAP_FORM
                if who == 'original' and n and not late and held and not any('/' in k for k in held) else '')
        want = max(1, (frames - max(0, first.get(p, after) - after)) // DRY_EVERY)
        lines.append('  %-9s %4d passes of 0x%04X (want %d or more from the first), first at frame %s, %d in the last quarter' % (
            who + ':', n, p, want, first.get(p, '-'), late))
        if not n:
            return ['%s: 0x%04X never ran %s: the keys do not reach play, or it is not code the game runs once a pass. '
                    'Fix `- Pace start:` (keys that leave the title and any screens after it) or `- Pace pass:`' % (who, p, where)]
        if n < want:
            return ['%s: 0x%04X ran only %d times %s (want %d: once every %d frames from its first pass): it is not the main '
                    'loop, or the game waits on a screen the keys do not leave' % (who, p, n, where, want, DRY_EVERY) + hint]
        if not late:
            return ['%s: 0x%04X stopped running before the last quarter: the game left play (game over, a screen waiting for '
                    'a key); change `- Pace start:` / `- Pace keys:`' % (who, p) + hint]
        return []
    probs = []
    if osim is None:
        p = at
        lines.append('Dry run: start keys %s (held keys %s from frame %d), %d frames after them, pass 0x%04X; the original is '
                     '128K (not modelled): the build alone' % (text or 'none', ','.join(held) or 'none', after, frames, p))
    else:
        oclocks = {}
        oc, ofirst, omark, opcs = side(osim, ost, snap.tstates, oclocks)
        p = at if at is not None else pick_pass(cands, oc, frames)
        lines.append('Dry run: start keys %s (held keys %s from frame %d), %d frames after them, pass %s' % (
            text or 'none', ','.join(held) or 'none', after, frames, '0x%04X' % p if p is not None else 'none'))
        if p is None:
            return ['no candidate site ran at most once a frame and at all in the original %s: write `- Pace pass: 0xADDR`, '
                    'and check `- Pace start:` reaches play' % where], lines
        probs = [x + where_note(osim, opcs) + life_note(died.get(osim)) + screen_note(osim, shots, 'original')
                 for x in judge('original', oc, ofirst, omark)]
        share = burst_share(oclocks.get(p, []))
        if share > BURST:
            fresh = converted_sim(orig, snap.pc) if ost is not None else (original_sim(z80, allow128=True)[0], None)
            lines.append('  ' + burst_words(p, share, steadier(fresh[0], frames, sched, snap.tstates, after,
                                                              len(oclocks[p]) * (1 - share), set(cands), fresh[1])))
    if nex and not probs:
        bsim, st = converted_sim(nex, snap.pc)
        bc, bfirst, bmark, bpcs = side(bsim, st, snap.tstates)
        bad = judge('build', bc, bfirst, bmark)
        if bad and osim is not None:
            bad = [b + ' (the original runs it: the build stalls or differs; fix the build)' for b in bad]
        elif bad:
            bad = [b + ' (the original is 128K and not run: the keys or the build)' for b in bad]
        probs += [b + where_note(bsim, bpcs) + life_note(died.get(bsim)) + screen_note(bsim, shots, 'build') for b in bad]
    return probs, lines


def _name(a, syms):
    for k, v in (syms or {}).items():        # a profile's syms are bare hex (asm2profile: '393B'), a test's 0x...
        if int(str(v), 0 if str(v).lower().startswith('0x') else 16) == a:
            return '%s 0x%04X' % (k, a)
    return 'hook at 0x%04X' % a


def switch_saves(calls, by):
    """A hook running below 28 MHz gains from switching to 28 MHz only when the time it would save a call is more than the
    switch itself (SWITCH_T: save NR 7, set, restore). by: its T at each speed in 28 MHz T (8 to a 3.5 MHz T)."""
    saved = sum(by[i] / 8 * (1 - float(SPEEDS[i]) / 28) for i in range(3))
    return saved > SWITCH_T * max(calls, 1)


def techniques(hooks_t, slow=True):
    """The known techniques for where the time goes (the lesson cards and docs the plan names). slow: some hook time is
    below 28 MHz (else the 28 MHz item is left out: it would not help)."""
    return (['the hook at 28 MHz throughout (NR 7 = 3 on entry, restored on exit): a lower speed costs 2-8 times as much'] if slow else []) + [
        'do less: visit only the bytes the figures reached this pass (mark the columns the plotter really drew; a box '
        'predicted from the position can be wrong at the edges); a masked figure still needs its buffer cut-out there, or the '
        'scenery shows through its paper (`python tools/knowledge.py lessons spans`)',
        'the DMA only for plain copies and fills, never for AND / OR mask work; the report counts an ordinary zxnDMA transfer, '
        'not the extended commands (docs/DDMA.md; `python tools/knowledge.py lessons dma`)',
        'the game routine the hook hands on to (its copier, its plotter) at 28 MHz too, with a pace window (hlib_pace) of '
        'that routine\'s original time around the hook and the routine: the window takes up the hook\'s own work '
        '(`python tools/knowledge.py lessons window`)',
        'a pace limiter only after that, never to hide a deficit (`python tools/knowledge.py lessons pace`)']


def lost_lines(res):
    """The early warning for lost interrupts: a run where the build misses more than the original. The emulator meter judges (pace.irq_judge)."""
    out = []
    for r in res['runs']:
        o, c = r['orig'].get('lost', (0, 0)), r['conv'].get('lost', (0, 0))
        if c[0] - o[0] > 2 + o[0] // 10:
            out.append('  WARNING: %s: the build finds interrupts off at %d of %d frame interrupts (%d of them in a hook), the original at %d: a game '
                       'that counts them runs behind. No DI in the hooks (hlib_r_isr, asm/lib/hlib_r.asm)' % (
                           ', '.join(r['keys']) or 'no keys', c[0], res['frames'], c[1], o[0]))
    return out


def lines(res):
    """The report's lines; the plan with a deficit."""
    out, fr, p = [], res['frames'], res['pass']
    if p is None:
        out.append('Pace: not measured: no pass address (no hooked site the original ran at most once a frame in %d '
                   'frames%s; give one with --at ADDR)' % (fr, ', nor any in its first %d frames' % LEAD_CAP
                                                            if None in (res.get('lead') or ()) else ''))
        return out, None
    lead = [x for x in res.get('lead') or () if x]
    out.append('Pace: passes of 0x%04X (%s) in %d frames%s%s; the toolkit\'s simulator (%s memory waits, NR 7 speed switches '
               'and the read waits of 28 MHz counted): compare the ratios, not the counts' % (
                   p, res['pass_name'], fr, ' from the original\'s first hooked pass (frame %s)' % '/'.join(map(str, lead))
                   if lead else '', ', start keys %s' % res['start'] if res.get('start') else '',
                   'with' if all(r.get('waits') for r in res['runs']) else 'WITHOUT the'))
    if res.get('delay'):
        out.append('  the start keys come %d frames later in both runs: the build\'s start-up reads no key before then and swallowed '
                   'the first one' % res['delay'])
    if res.get('burst'):
        out.append('  ' + burst_words(p, *res['burst']))
    if res.get('free28'):
        out.append('  the pass has no HALT and the build waits at 28 MHz: this model can read such a build too kindly (seen: 1.00 in this '
                   'model, 0.91 on the emulator): the emulator meter\'s figure judges it')
    worst = best = None
    for r in res['runs']:
        for who, side in (('the original', r['orig']), ('the build', r['conv'])):
            if side.get('trap') and side['trap'].found:
                out += ['  %s, %s:' % (', '.join(r['keys']) or 'no keys', who)] + ['  ' + x for x in side['trap'].lines()]
        o, c = r['orig']['counts'].get(p, 0), r['conv']['counts'].get(p, 0)
        if c and r['conv']['dma']:
            out.append('  %s: the build used the DMA (%d port writes) in a way that is not modelled%s, so this run is '
                       'NOT a measurement' % (', '.join(r['keys']) or 'no keys', r['conv']['dma'],
                                              ': %s' % r['conv']['dma_why'] if r['conv'].get('dma_why') else ''))
            continue
        ratio = c / o if o else None
        fast = r.get('conv303') or r['conv']
        c3 = fast['counts'].get(p, 0)
        if ratio is not None:
            worst = ratio if worst is None else min(worst, ratio)
            best = max(best or 0, ratio, c3 / o)
        bo, bc = r['orig']['busy'] / 8 / max(o, 1), r['conv']['busy'] / 8 / max(c, 1)
        out.append('  %-22s original %4d, converted %4d: %s; busy T a pass (3.5 MHz T) original %d, converted %d%s' % (
            (', '.join(r['keys']) or 'no keys') + ':', o, c, '%.4f' % ratio if ratio is not None else 'no passes', bo, bc,
            '; without the read waits (core 3.03) converted %d: %.4f' % (c3, c3 / o) if o and fast is not r['conv'] else ''))
        if r.get('slowest'):
            s = r['slowest']
            out.append('  %-22s slowest stretch: passes %d-%d (about frame %d): %.4f of the original\'s speed there, pass by pass (the '
                       'two runs may show other scenes)' % ('', s[1], s[2], s[3] // (FRAME_T * 8), s[0]))
        if r['conv'].get('dma_run'):
            out.append('  %-22s DMA (modelled, its time in the counts): %d transfers, %d bytes, %d T since the start' % (
                ('', ) + r['conv']['dma_run']))
    out += lost_lines(res)
    if worst is None:
        out.append('Pace: not measured (no passes in the original, or the DMA ran)')
        return out, None
    if worst >= DEFICIT:
        out.append('Pace: no deficit (worst ratio %.2f; below %.2f is reported)' % (worst, DEFICIT))
        if best > FAST:
            out.append('Pace: FASTER than the original (ratio %.2f, over %.2f): the game runs fast; hold it to the original\'s time '
                       'with a pace window round the code that got faster (`python tools/knowledge.py lessons window`)' % (best, FAST))
        return out, worst
    r = min((x for x in res['runs'] if x['orig']['counts'].get(p)), key=lambda x: x['conv']['counts'].get(p, 0) / x['orig']['counts'][p])
    c, o = r['conv'], r['orig']
    nc = max(c['counts'].get(p, 0), 1)
    out.append('Pace: DEFICIT %.0f %% (ratio %.2f). Not a failure: a correction plan follows.' % ((1 - worst) * 100, worst))
    out.append('Correction plan (run %s):' % (', '.join(r['keys']) or 'no keys'))
    extra = (c['busy'] - o['busy'] * nc / max(o['counts'].get(p, 1), 1)) / 8 / nc
    out.append('  1. where the time goes: busy T a pass +%d over the original; by hook (calls, T a pass in 3.5 MHz T, share at each speed):' % extra)
    ranked = sorted(c['hooks'].items(), key=lambda kv: -kv[1][1])
    shown = [h for h in ranked if h[1][1] * 100 >= ranked[0][1][1]][:6]      # hooks under 1 % of the busiest are counted, not listed
    for a, (n, cy, by) in shown:
        out.append('     %-26s %6d calls, %7d T a pass, %s' % (_name(a, res['syms']), n, cy / 8 / nc, ', '.join(
            '%s MHz %d%%' % (SPEEDS[i], 100 * by[i] // max(cy, 1)) for i in range(4) if by[i])))
    if len(shown) < len(ranked):
        out.append('     (%d more hook(s), each under 1 %% of the busiest)' % (len(ranked) - len(shown)))
    slow = [a for a, (n, cy, by) in c['hooks'].items() if (by[0] + by[1] + by[2]) / 8 / nc > 0.05 * max(extra, 1)
            and switch_saves(n, by)]
    top = max(c['hooks'].items(), key=lambda kv: kv[1][1], default=None)
    say = []
    if slow:
        say.append('FIRST: %s spend over 5 %% of the deficit below 28 MHz' % ', '.join(_name(a, res['syms']) for a in slow))
    if top and top[1][2][3] * 10 >= top[1][1] * 9 and top[1][1] / 8 / nc > 0.5 * max(extra, 1):
        say.append('%s already runs at 28 MHz and takes most of the time: its work must shrink (do less), or the game routine it '
                   'hands on to run at 28 MHz inside a pace window' % _name(top[0], res['syms']))
    if not c['hooks']:
        say.append('no hook time: the cost is in game code the build changed, or in waits')
    out.append('  2. techniques that apply%s' % (': ' + '; '.join(say) + '.' if say else ':'))
    for t in techniques(c['hooks'], bool(slow) or not top or (top[1][2][3] * 10 < top[1][1] * 9 and switch_saves(top[1][0], top[1][2]))):
        out.append('     - ' + t)
    out.append('  3. hand on: %s' % (
        'yes (a deficit over %d %% is a hook rewrite): give this plan to a model docs/stage_models.json lists as passing B1. '
        'Below the minimum B2 asks for faster hooks, then parks the game' % round((1 - PACE_MIN) * 100) if worst < PACE_MIN else
        'not needed: a small deficit; note it as an owed item and fix it while the hooks are open'))
    return out, worst


def _rom_writes_check():
    """watch_rom() on the boot's own model: a hook in the alternate ROM at 0x0800 that writes 0x2810 while it is ROM is noted;
    not the byte already there, not with a RAM page mapped there, not the game's own code writing there. -> failures"""
    from . import z80tonex
    import tempfile
    from . import nextboot
    if nextboot.next_rom():                              # the cases count on Sinclair's bytes, also in a run that is given the Next's ROM
        keep, nextboot.NEXT_ROM, env = nextboot.NEXT_ROM, None, os.environ.pop('NEXCLASH_NEXT_ROM', None)
        try:
            return _rom_writes_check()
        finally:
            nextboot.NEXT_ROM = keep
            if env is not None:
                os.environ['NEXCLASH_NEXT_ROM'] = env
    bad, hdr = [], bytearray(512)
    hdr[0:8] = b'NextV1.2'
    hdr[12:16] = bytes((0xF0, 0xBF, 0x00, 0xC0))             # SP 0xBFF0, PC 0xC000
    hdr[18 + 10] = 1
    hdr[139] = 10
    write = '321028'                                          # LD (0x2810),A
    for name, hook, game, want in (('a hook\'s variable in ROM', '3E5A' + write, '', {(0x0802, 0x2810): (0x5A, 0x30)}),
                                   ('the same byte', '3E30' + write, '', {}),
                                   ('a RAM page there', '3E5A' 'ED915118' + write + 'ED9151FF', '', {}),
                                   ('Layer 2 there', '013B12' '3E13' 'ED79' '3E03' 'ED79' '3E11' 'ED79' '3E5A' + write, '', {}),
                                   ('Layer 2 no more', '013B12' '3E01' 'ED79' 'AF' 'ED79' '3E5A' + write, '', {(0x080C, 0x2810): (0x5A, 0x30)}),
                                   ('a null pointer\'s write', '3E5A' '320500', '', {}),
                                   ('the hook\'s own byte below 0x2000', '3E5A3C' '320108', '', {(0x0803, 0x0801): (0x5B, 0x5A)}),
                                   ('the game\'s own write', '3E5A', write, {})):
        hook, game = bytes.fromhex(hook + 'C9'), bytes.fromhex(game or '000000')
        code = bytes.fromhex('ED918E03' 'ED918CC0' '210000' '110000' '010040' 'EDB0' '2140C0' '110008' '012000' 'EDB0' 'ED918C80' '00' 'CD0008') + game + b'\x00'   # the ROM's copy, the hook; stop at 0xC022, then the call
        fd, nex = tempfile.mkstemp(suffix='.nex')
        os.write(fd, bytes(hdr) + (code.ljust(64, b'\0') + hook).ljust(16384, b'\0'))
        os.close(fd)
        try:
            sim, st = converted_sim(nex, 0xC022, tail=False)
            R = sim.registers
            while R[24] != 0xC029:
                sim.opcodes[sim.memory[R[24]]]()
            if st['rom_writes'] != want or bool(want) != bool(rom_writes_text(st['rom_writes'])):
                bad.append('rom writes, %s: %r, want %r' % (name, st['rom_writes'], want))
        except RuntimeError as e:
            bad.append('rom writes, %s: %s' % (name, e))
        finally:
            os.remove(nex)
    # an interrupt (RST 0x38 does the same) in the ROM's routine: a page of the build in slot 1 and no ROM of its own is noted, with its place;
    # with the ROM in slot 1, with a page in slot 2 alone, or with a ROM of the build's own it is not
    for name, before, want in (('a page in slot 1', 'ED915118', {('interrupt', 24): (1, 0xC010)}), ('the ROM there', 'ED9151FF', {}), ('a page in slot 2', 'ED915218', {}), ('a page with the ROM\'s JP', 'ED915118', {}),
                               ('a page, and a ROM of its own', 'ED915118' 'ED918C80', {}), ('that ROM like NextZXOS\'s, nothing at 0x386E', 'ED918C80', {('interrupt', 255): (1, 0xC010)})):
        code = bytes.fromhex('ED918E03' + before + '00' * (11 - len(before) // 2) + 'FF' + '00' * 8)          # ROM 3 first
        fd, nex = tempfile.mkstemp(suffix='.nex')
        os.write(fd, bytes(hdr) + code.ljust(16384, b'\0'))
        os.close(fd)
        try:
            sim, st = converted_sim(nex, 0xC00F, tail=False)
            R = sim.registers
            if 'JP' in name:
                for i, v in enumerate(z80tonex.ROM3_KEYS[1]):
                    sim.memory[z80tonex.ROM3_KEYS[0] + i] = v
            if 'own' in name or 'nothing' in name:              # the routine as Sinclair's has it, and as NextZXOS's
                st['alt'][1][0x38:0x4D] = bytes.fromhex('F5E5C5D5' + '00' * 14 + ('CD6E38' if 'nothing' in name else 'CDBF02'))
            for _ in range(40):                                # as far as the CALL: what comes then hangs on the ROM
                if R[24] == 0x004D or R[24] >= 0xC010:
                    break
                sim.opcodes[sim.memory[R[24]]]()
            if st['rom_writes'] != want or bool(want) != ('calls 0x386E' in str(rom_writes_text(st['rom_writes']))):
                bad.append('an interrupt with %s: %r, want %r' % (name, st['rom_writes'], want))
        except RuntimeError as e:
            bad.append('an interrupt with %s: %s' % (name, e))
        finally:
            os.remove(nex)
    return bad


def _pages_check():
    """An interrupt inside a hook whose routine writes port 0x7FFD: the hook's page is gone from slot 1 when it returns, and is noted; not when the
    routine writes nothing or puts the page back, nor with interrupts off, nor where the interrupt finds the game's own code. -> failures"""
    import tempfile
    bad, hdr = [], bytearray(512)
    hdr[0:8] = b'NextV1.2'
    hdr[12:16] = bytes((0xF0, 0xBF, 0x00, 0xC0))             # SP 0xBFF0, PC 0xC000
    hdr[18 + 10] = 1
    hdr[139] = 10
    page = 'ED915118'                                         # NEXTREG $51,24
    out = 'C501FD7F3E10ED79C1'                                # PUSH BC / LD BC,0x7FFD / LD A,0x10 / OUT (C),A / POP BC
    for name, start, iff, body, want in (('the port written', 0x2100, 1, out, 1), ('nothing written', 0x2100, 1, '', 0), ('the page put back', 0x2100, 1, out + page, 0),
                                         ('interrupts off', 0x2100, 0, out, 0), ('in the game\'s code', 0xBC00, 1, out, 0)):
        fd, nex = tempfile.mkstemp(suffix='.nex')
        os.write(fd, bytes(hdr) + bytes.fromhex('ED918E03' + page + '00').ljust(16384, b'\0'))
        os.close(fd)
        try:
            sim, st = converted_sim(nex, 0xC008, tail=False)
            R, mem = sim.registers, sim.memory
            for a, code in ((0x2100, b'\x3C\x18\xFD'), (0xBC00, b'\x3C\x18\xFD'), (0xBE00, b'\xBD' * 257), (0xBDBD, bytes.fromhex('F5' + body + 'F1FBED4D'))):
                for i, v in enumerate(code):                  # INC A / JR to it; the IM 2 table; PUSH AF ... POP AF / EI / RETI
                    mem[a + i] = v
            R[14], R[24], R[26], R[27] = 0xBE, start, iff, 2
            try:
                run(sim, 2, st=st)
            except Exception:                                 # noqa: BLE001 - behind the fault anything may run
                pass
            got = st['rom_writes'].get(('pages', 1))
            text = str(rom_writes_text(st['rom_writes']))
            if (bool(got) and got[2:] == (24, 0xFF)) != bool(want) or ('slot 1 had page 24 and has the ROM' in text) != bool(want):
                bad.append('an interrupt inside a hook, %s: %r, %s' % (name, got, text))
        finally:
            os.remove(nex)
    return bad


def selfcheck():
    """-> failures. A synthetic 48K program (no game data): a main loop that HALTs, counts a pass and burns time; the
    'converted' copy calls a hook in slot 1 RAM that burns more, at 3.5 MHz then at 28 MHz."""
    from skoolkit.simulator import Simulator
    from . import irqcause
    bad = irqcause.selfcheck()

    def prog(extra, speed, at=0x2000):
        # 8000: EI / HALT / CALL 9000 / JR 8000 ; 9000: (pass) LD B,n / DJNZ $ / CALL hook? / RET
        m = [0] * 65536
        m[0x38] = 0xFB; m[0x39] = 0xC9                          # EI / RET at 0x38 (IM 1)
        m[0x8000:0x8006] = [0xFB, 0x76, 0xCD, 0x00, 0x90, 0x18]
        m[0x8006] = 0xF9                                        # JR 8000 (-7)
        m[0x9000:0x9004] = [0x06, 200, 0x10, 0xFE]              # LD B,200 / DJNZ $  (~2,600 T)
        k = 0x9004
        for _ in range(30):                                     # 30 x that: ~78,000 T, a bit over a frame
            m[k:k + 4] = [0x06, 200, 0x10, 0xFE]
            k += 4
        if extra:
            m[k:k + 3] = [0xCD, at & 0xFF, at >> 8]             # CALL the hook (0x2000: slot 1 RAM)
            k += 3
        m[k] = 0xC9
        h = [0xED, 0x91, 7, speed]                              # NEXTREG 7,speed
        for _ in range(extra):
            h += [0x06, 250, 0x10, 0xFE]
        h += [0xED, 0x91, 7, 0, 0xC9]
        m[at:at + len(h)] = h
        return m

    def go(extra, speed, keys=(), at=0x2000, st=None, hook_code=None):
        m = prog(extra, speed, at)
        sim = Simulator(m, {'PC': 0x8000, 'SP': 0xFF00}, {'im': 1, 'iff': 0})
        st = st or {'nr': {}, 'mmu': [0xFF, 20, 10, 11, 4, 5, 0, 1], 'sel': 0}
        from skoolkit.simulator import R2

        def nn():
            R = sim.registers
            st['nr'][m[(R[24] + 2) % 65536]] = m[(R[24] + 3) % 65536]
            R[15] = R2[R[15]]; R[24] = (R[24] + 4) % 65536
        sim.after_ED[0x91] = nn
        return run(sim, 200, [0x9000], keys, st=st, hook_code=hook_code)

    base = go(0, 0)['counts'][0x9000]
    slow = go(25, 0)
    fast = go(25, 3)
    if not 95 <= base <= 101:
        bad.append('pacerun: the plain loop made %d passes in 200 frames, want ~100 (one pass every 2 frames)' % base)
    if not slow['counts'][0x9000] < base:
        bad.append('pacerun: a 3.5 MHz hook did not slow the passes (%d vs %d)' % (slow['counts'][0x9000], base))
    if fast['counts'][0x9000] != base:
        bad.append('pacerun: the same hook at 28 MHz should keep the pace (%d vs %d)' % (fast['counts'][0x9000], base))
    h = slow['hooks'].get(0x2000)
    if not h or abs(h[0] - slow['counts'][0x9000]) > 1 or h[2][0] == 0:
        bad.append('pacerun: the hook was not timed at its entry (%r)' % (h,))
    if fast['hooks'].get(0x2000, [0, 0, [0, 0, 0, 0]])[2][3] == 0:
        bad.append('pacerun: the 28 MHz hook time was not counted at speed 3')
    if _name(0x393B, {'a': '3921', 'commit': '393B'}) != 'commit 0x393B':   # profile syms are bare hex (nether_earth)
        bad.append('pacerun: a bare-hex profile sym was not named')
    # the report: a deficit gives the plan, no deficit none; a DMA run is no measurement
    mk = lambda o, c, dma=0: {'frames': 200, 'pass': 0x9000, 'pass_name': 'loop', 'syms': {'h_slow': '0x2000'}, 'runs': [
        {'keys': [], 'orig': dict(o, counts={0x9000: o['counts'][0x9000]}), 'conv': dict(c, dma=dma)}]}
    orig0 = go(0, 0)
    ln, w = lines(mk(orig0, slow))
    txt = '\n'.join(ln)
    if not (w is not None and w < DEFICIT and 'DEFICIT' in txt and 'FIRST: h_slow 0x2000' in txt and 'below 28 MHz' in txt
            and 'hand on: yes' in txt and 'DDMA.md' in txt):
        bad.append('pacerun: a slow hook gave no plan: %s' % txt[:300])
    # field test (a finished trial's build): hooks of a few T each filled the list, and the 28 MHz advice was printed for a
    # hook already at 28 MHz; now hooks under 1 % of the busiest are counted on one line, the 28 MHz item only when it helps
    tiny = dict(slow, hooks={**slow['hooks'], 0x2100: (1, 8, [8, 0, 0, 0])})
    txt2 = '\n'.join(lines(mk(orig0, tiny))[0])
    if '28 MHz throughout' not in txt or '(1 more hook(s), each under 1 %' not in txt2 or 'hook at 0x2100' in txt2:
        bad.append('pacerun: small hooks or the 28 MHz item: %s' % txt2[:400])
    cheap = dict(slow, hooks={0x2000: (1000, 8 * 30 * 1000, [8 * 30 * 1000, 0, 0, 0])})   # 30 T a call at 3.5 MHz: less than a switch
    if switch_saves(1000, cheap['hooks'][0x2000][2]) or not switch_saves(1, [8 * 400, 0, 0, 0]) or \
            'FIRST:' in '\n'.join(lines(mk(orig0, cheap))[0]) or '28 MHz throughout' in '\n'.join(lines(mk(orig0, cheap))[0]):
        bad.append('pacerun (A165): 28 MHz throughout planned for a hook cheaper than its own speed switch: %s' % lines(mk(orig0, cheap))[0])
    ln, w = lines(mk(orig0, go(200, 3)))                   # a big hook at 28 MHz: shrink its work, not its clock
    if not (w is not None and w < DEFICIT and 'already runs at 28 MHz' in '\n'.join(ln) and 'FIRST' not in '\n'.join(ln)
            and '28 MHz throughout' not in '\n'.join(ln)):
        bad.append('pacerun: a slow 28 MHz hook was not named as the work to shrink: %s' % ln)
    ln, w = lines(mk(orig0, fast))
    if 'no deficit' not in '\n'.join(ln) or 'Correction plan' in '\n'.join(ln) or 'FASTER' in '\n'.join(ln):
        bad.append('pacerun: an even pace printed a plan: %s' % ln)
    # T14 (a trial build taken from 0.79 to 1.05, then held to 1.02 by a window): a build faster than the original is said
    # so; the plan's do-less item keeps a masked figure's cut-out, its DMA item is for plain copies only, and the game
    # routine a 28 MHz hook hands on to is named with a pace window
    ln, w = lines(mk(slow, orig0))
    if 'FASTER' not in '\n'.join(ln) or 'Correction plan' in '\n'.join(ln):
        bad.append('pacerun: a build faster than the original was not said: %s' % ln)
    if not ('need no cut-out' not in txt and 'still needs its buffer cut-out' in txt and 'never for AND / OR mask' in txt
            and 'hands on to' in txt and 'pace window' in txt):
        bad.append('pacerun: the plan text was not the corrected one: %s' % txt[:600])
    big = '\n'.join(lines(mk(orig0, go(200, 3)))[0])
    if 'hands on to run at 28 MHz inside a pace window' not in big or '(DMA, do less)' in big:
        bad.append('pacerun: a 28 MHz hook did not name the routine it hands on to: %s' % big[:400])
    ln, w = lines(mk(orig0, slow, dma=3))
    if w is not None or 'NOT a measurement' not in '\n'.join(ln):
        bad.append('pacerun: a DMA build was given a number: %s' % ln)
    # a hook in the alt ROM (NR 0x8C reads it, MMU 0xFF): seen on a build whose hooks live there, the per-hook list was empty
    alt = prog(25, 0, at=0x1000)[:0x4000]
    rom = list(prog(0, 0)[:0x4000])
    ast = lambda on: {'nr': {0x8C: 0x80 if on else 0}, 'mmu': [0xFF, 0xFF, 10, 11, 4, 5, 0, 1], 'sel': 0, 'p7ffd': 0,
                      'alt': [bytearray(alt), bytearray(alt)]}
    got = go(25, 0, at=0x1000, st=ast(True), hook_code=default_hook_code(rom))
    h = got['hooks'].get(0x1000)
    if not h or abs(h[0] - got['counts'][0x9000]) > 1 or set(got['hooks']) != {0x1000}:
        bad.append('pacerun: a hook in the alt ROM was not timed (%r)' % (got['hooks'],))
    if go(25, 0, at=0x1000, st=ast(False), hook_code=default_hook_code(rom))['hooks']:
        bad.append('pacerun: the standard ROM (NR 0x8C off) was counted as hook code')
    # LD A,I / LD A,R: P/V reads 0 only when this loop takes an interrupt right after it. Seen on a build at 1.00 that the
    # report put at 0.03: a hook read LD A,I twice, skoolkit's own clock said "interrupt" both times, the hook left DI.
    # Here skoolkit's own test is forced to say "interrupt" at every read; the report's clock must decide instead.
    def ldai(code):
        m = [0] * 65536
        m[0x38], m[0x39] = 0xFB, 0xC9
        m[0x8000:0x8000 + len(code)] = code
        sim = Simulator(m, {'PC': 0x8000, 'SP': 0xFF00, 'HL': 0xA000}, {'im': 1, 'iff': 0})
        sim.int_active = 10 ** 9
        run(sim, 100, (), ())
        return m[0xA000] + 256 * m[0xA001]
    # EI / LD A,I / JP PE,ok / LD A,I / JP PE,ok / INC (HL) / ok: JR the first LD A,I
    twice = ldai([0xFB, 0xED, 0x57, 0xEA, 0x0C, 0x80, 0xED, 0x57, 0xEA, 0x0C, 0x80, 0x34, 0x18, 0xF3])
    # EI / LD A,I / JP PE,loop / INC (HL) / JR loop: every "off" read, at most one an interrupt
    once = ldai([0xFB, 0xED, 0x5F, 0xEA, 0x01, 0x80, 0x34, 0x18, 0xF8])
    if twice or not 0 < once <= 101:
        bad.append('pacerun: LD A,I read "interrupts off" %d times twice in a row (want 0) and %d times once (want 1-100 '
                   'in 100 frames): its P/V is not on the interrupt clock' % (twice, once))
    # the notes' addresses and Kempston start keys
    if [addr(x) for x in ('0xA432', 'A432', '$a432', '#A432', 'A432h', '0xA432 (main loop)', '40000')] != [0xA432] * 6 + [40000]:
        bad.append('pacerun: addresses without 0x not read')
    for x in ('A43G', '70000', ''):
        try:
            addr(x)
            bad.append('pacerun: %r read as an address' % x)
        except ValueError:
            pass
    if start_keys('K:FIRE then 0') != '5-9:K:FIRE; 40-44:0' or start_keys('5-9:K:FIRE') != '5-9:K:FIRE':
        bad.append('pacerun: Kempston start keys: %r' % start_keys('K:FIRE then 0'))
    # the dry run: a game that waits for SPACE, then passes once a frame (EI / wait: LD BC,0x7FFE / IN A,(C) / RRA /
    # JR C,wait / loop: EI / HALT / CALL 0x9000 / JR loop; 0x9000: RET)
    def waiter(z80, **_):
        m = [0] * 65536
        m[0x38], m[0x39] = 0xFB, 0xC9
        m[0x8000:0x8010] = [0xFB, 0x01, 0xFE, 0x7F, 0xED, 0x78, 0x1F, 0x38, 0xF8, 0xFB, 0x76, 0xCD, 0x00, 0x90, 0x18, 0xF9]
        m[0x9000] = 0xC9
        return Simulator(m, {'PC': 0x8000, 'SP': 0xFF00}, {'im': 1, 'iff': 0}), type('S', (), {'tstates': 0, 'pc': 0x8000})()
    from .build import rom48
    font = bytes(rom48()[0x3D00:0x4000])
    m = [0] * 65536
    for col, ch in enumerate('PRESS KEY 1'):                       # third row, the last word in inverse
        for y in range(8):
            m[0x4040 + col + 256 * y] = font[8 * (ord(ch) - 32) + y] ^ (255 if col > 5 else 0)
    if screen_text(m, font) != 'PRESS KEY 1' or screen_text([0] * 65536, font):
        bad.append('pacerun (X1): screen text read %r' % screen_text(m, font))
    if sat_range([0x8001, 0x8006, 0x8004, 0x38, 0x9000]) != (0x8001, 0x8006, 3) or sat_range([]) is not None:
        bad.append('pacerun (X1): the range sat in: %r' % (sat_range([0x8001, 0x8006, 0x8004, 0x38, 0x9000]),))
    keep = keep_orig = globals()['original_sim']
    globals()['original_sim'] = waiter
    try:
        ok, _ = dry_run('x.z80', None, 'SPACE', [], 0x9000, frames=80)
        none, _ = dry_run('x.z80', None, '', [], 0x9000, frames=80)
        wrong, _ = dry_run('x.z80', None, 'SPACE', [], 0x9001, frames=80)
        picked, ln = dry_run('x.z80', None, 'SPACE', [], None, [0x9000, 0x8001], frames=80)
        badkey, _ = dry_run('x.z80', None, 'K:FIRE then FOO', [], 0x9000, frames=80)
        import tempfile
        with tempfile.TemporaryDirectory() as d:          # a failed pass says which screen it sat on
            stuck, _ = dry_run('x.z80', None, '', [], 0x9000, frames=80, shots=d)
            if not stuck or 'dryrun_original.png' not in stuck[0] or not os.path.isfile(os.path.join(d, 'dryrun_original.png')):
                bad.append('pacerun: a failed dry run names no screen: %r' % stuck)
            elif 'It sat in 0x800' not in stuck[0]:                  # X1: the SPACE wait at 0x8001-0x8008
                bad.append('pacerun (X1): a failed dry run does not say where the game sat: %r' % stuck[0])
    finally:
        globals()['original_sim'] = keep
    if ok or not none or 'never ran' not in none[0] or not wrong or picked or '0x9000' not in ln[0] or 'FOO' not in ''.join(badkey):
        bad.append('pacerun: dry run: %r %r %r %r %r' % (ok, none, wrong, picked, badkey))
    # a 128K original (not modelled): the build alone is run when there is one and a pass address; the want counts from
    # the first pass (a lead-in after the start keys is not held against it). Seen: the build was never dry-run, and the
    # right keys still fell short by the game's 370-frame lead-in.
    def lead(n):                                         # waits n frames (HALTs) after SPACE, then passes once a frame
        def make(z80, *_, **__):
            sim, hdr = waiter(z80)
            sim.memory[0x8009:0x8013] = [0x06, n, 0xFB, 0x76, 0x10, 0xFC, 0xFB, 0x76, 0xCD, 0x00]
            sim.memory[0x8013:0x8016] = [0x90, 0x18, 0xF9]
            return sim, hdr
        return make

    def refused(z80, **_):
        raise Refused('a 128K snapshot')
    saved = {k: globals()[k] for k in ('original_sim', 'converted_sim', 'snapshot_of')}
    try:
        globals()['original_sim'] = lead(110)               # 9 passes in 120 frames: short of 120 / 8, enough from the first
        late, late_ln = dry_run('x.z80', None, 'SPACE', [], 0x9000, frames=120)
        globals().update(original_sim=refused, snapshot_of=lambda z80: waiter(z80)[1])
        globals()['converted_sim'] = lambda nex, pc: (waiter(nex)[0], None)
        k128, ln128 = dry_run('x.z80', 'x.nex', 'SPACE', [], 0x9000, frames=80)
        k128_none, _ = dry_run('x.z80', 'x.nex', '', [], 0x9000, frames=80)
        try:
            dry_run('x.z80', None, 'SPACE', [], 0x9000, frames=80)
            no_build = 'not refused'
        except Refused:
            no_build = None
    finally:
        globals().update(saved)
    if late or k128 or 'the build alone' not in ln128[0] or not k128_none or 'build: 0x9000 never ran' not in k128_none[0] \
            or no_build:
        bad.append('pacerun: dry run, lead-in / 128K build side: %r %r %r %r %r' % (late or late_ln, k128, ln128[:1], k128_none, no_build))
    # A225: the pace window starts at the original's first hooked pass: a 250-frame lead-in after SPACE is longer than this
    # 100-frame window (from frame 0 it saw no pass: "not measured"); with no pass inside the cap it stays not measured
    saved = {k: globals()[k] for k in ('original_sim', 'converted_sim', 'LEAD_CAP')}
    try:
        globals().update(original_sim=lead(250), converted_sim=lambda nex, pc, **_: (lead(250)(nex)[0], None))
        lr = measure('x.z80', 'x.nex', (), 0x9000, 100, ((),), start='SPACE')
        lln, lw = lines(lr)
        globals()['LEAD_CAP'] = 200
        cr = measure('x.z80', 'x.nex', (), 0x9000, 100, ((),), start='SPACE')
        cln, cw = lines(cr)
    finally:
        globals().update(saved)
    if not (lr['lead'][0] and 250 <= lr['lead'][0] <= 270) or lw != 1.0 or 'first hooked pass (frame %d)' % lr['lead'][0] not in lln[0] \
            or cr['lead'] != [None] or cw is not None:
        bad.append('pacerun (A225): the window did not start at the first pass, or the cap was not kept: %r %r %r / %r %r' % (
            lr.get('lead'), lw, lln[:2], cr.get('lead'), cw))
    # A224: the dry run refuses a key the emulator meter cannot press (one key table: nexclash.jnext.jnext_key)
    from . import jnext as _J
    keep = dict(_J.TOOLKIT_KEYS)
    globals()['original_sim'] = waiter
    try:
        _J.TOOLKIT_KEYS.pop('SYM')
        nosym, _ = dry_run('x.z80', None, 'SYM', [], 0x9000, frames=40)
    finally:
        _J.TOOLKIT_KEYS.clear(); _J.TOOLKIT_KEYS.update(keep)
        globals()['original_sim'] = keep_orig
    if not nosym or 'cannot press' not in nosym[0]:
        bad.append('pacerun (A224): the dry run passed a key the emulator meter cannot press: %r' % nosym)
    # a 128K original's paging (the dry run and the look run it): a 7FFD write pages the bank at 0xC000 until the lock bit
    from skoolkit.pagingtracer import Memory
    m128 = Memory([[b] * 0x4000 for b in range(8)], 0x10)
    pg = Paging128(m128, 0x10)
    pg.write_port(None, 0x7FFD, 0x13)
    paged = m128[0xC000]
    pg.write_port(None, 0x7FFD, 0x34)
    pg.write_port(None, 0x7FFD, 0x16)
    if (paged, m128[0xC000], pg.read_port(None, 0x7FFD)) != (3, 4, 0xFF):
        bad.append('pacerun: 128K paging: bank %d then %d after the lock' % (paged, m128[0xC000]))
    # the sound chip's registers read back, the snapshot's own before any write, in the original and in the build's model
    from types import SimpleNamespace
    from .nextboot import NextPorts
    pg = Paging128(m128, 0x10, SimpleNamespace(outfffd=15, ay=[0] * 15 + [0xE5]))
    got = [pg.read_port(None, 0xFFFD)]
    pg.write_port(None, 0xFFFD, 7)
    pg.write_port(None, 0xBFFD, 0x38)
    got.append(pg.read_port(None, 0xFFFD))
    nx = NextPorts({'ports': {}, 'p7ffd': 0x20, 'sel': 0}, None)
    got.append(nx.read_port(None, 0xFFFD))                            # nothing written yet: an empty port
    nx.write_port(None, 0xFFFD, 15)
    nx.write_port(None, 0xBFFD, 0xE5)
    got.append(nx.read_port(None, 0xFFFD))
    if got != [0xE5, 0x38, 0xFF, 0xE5]:
        bad.append('pacerun: the sound chip does not read back: %s' % got)
    # the keyboard: a held key reads low only on its own half-row
    p = Ports(None, ['SPACE', 'K:FIRE'], lambda: 0)
    if p.read_port(None, 0x7FFE) != 0xFE or p.read_port(None, 0xFEFE) != 0xFF or p.read_port(None, 0x00FE) != 0xFE \
            or p.read_port(None, 0x001F) != 0x10:
        bad.append('pacerun: key ports wrong: %02X %02X %02X %02X' % (p.read_port(None, 0x7FFE), p.read_port(None, 0xFEFE),
                                                                     p.read_port(None, 0x00FE), p.read_port(None, 0x001F)))
    # one reader of held keys: a space after a comma, lower case, an empty line, a list (brian_bloodaxe: `K:LEFT, K:UP` passed the
    # dry run and failed the look as an unknown key)
    want_ = ['K:LEFT', 'K:UP']
    if [held_keys(x) for x in ('K:LEFT, K:UP', 'k:left,K:UP ,', [' K:LEFT', 'K:UP'], '', ' , ', None, [])] != [want_] * 3 + [None] * 4 \
            or default_held('') != KEYS.split(',') or schedule('5-9:0', ['K:LEFT', ' K:UP'], 20)[-1] != (20, None, want_):
        bad.append('pacerun: held keys: %r, %r' % (held_keys('K:LEFT, K:UP'), schedule('5-9:0', ['K:LEFT', ' K:UP'], 20)))
    bad += _tap_check() + _words_check()
    beam = Ports(None, [], lambda: bt[0], {'sel': 0x1F})
    got = []
    for bt in ([0], [63 * LINE_T], [64 * LINE_T], [(64 + 247) * LINE_T]):
        beam.st['sel'] = 0x1E
        hi = beam.read_port(None, 0x253B)
        beam.st['sel'] = 0x1F
        got.append(hi << 8 | beam.read_port(None, 0x253B))
    if got != [INT_LINE, 311, 0, 247]:                    # hooks compare the line with 248 (cyclone, scooby_doo, rainbow)
        bad.append('pacerun: video line base: %r (the interrupt at line %d, the first pixel row 0)' % (got, INT_LINE))
    bad += _meter_check()
    bad += _hook_page_check()
    bad += _read_waits_check()
    bad += _rom_writes_check() + _pages_check() + _loops_check() + _waits_check() + _lost_check()
    return bad


def _tap_check():
    """Tapped keys: the frames they are down in, with plain and opposite keys; bad forms refused with the right one; plain
    keys give the schedules they always gave."""
    from .simrun import held_at
    bad = []
    rows = [(a, b, set(k)) for a, b, k in schedule('5-9:0', ['SPACE', 'p/6:90'], 20)]
    got = [''.join(sorted(held_at(rows, f))) for f in (19, 20, 25, 26, 109, 110, 115, 116, 20 + 90 * 100)]
    if got != ['', 'PSPACE', 'PSPACE', 'SPACE', 'SPACE', 'PSPACE', 'PSPACE', 'SPACE', 'PSPACE']:
        bad.append('pacerun: tapped key frames: %r' % got)
    rows = [(a, b, set(k)) for a, b, k in schedule('', ['O', 'P', 'M/2:5'], 0)]
    got = [''.join(sorted(held_at(rows, f))) for f in (0, 2, 5, TURN, TURN + 2)]
    if got != ['MO', 'O', 'MO', 'MP', 'P']:
        bad.append('pacerun: a tapped key beside opposite keys: %r' % got)
    if tapped(['A', 'K:FIRE/1:3'], 0) != ['A', 'K:FIRE'] or tapped(['A', 'K:FIRE/1:3'], 1) != ['A']:
        bad.append('pacerun: tapped(): %r' % tapped(['A', 'K:FIRE/1:3'], 1))
    if schedule('5-9:0', ['SPACE', 'K:UP'], 20) != [(5, 9, ['0']), (20, None, ['SPACE', 'K:UP'])] \
            or len(schedule('', ['O', 'P'], 0)) != (LEAD_CAP + 4 * FRAMES) // TURN + 1 or schedule('', [], 0) != []:
        bad.append('pacerun: plain keys no longer give the schedule they gave')
    for x in ('P/0:90', 'P/90:90', 'P/91:90', 'NOPE/6:90', 'P/6', 'P/:9', '/6:90', 'P,P/6:90', 'O,P/6:90', 'P/6:90,P/2:9'):
        try:
            held_keys(x)
            bad.append('pacerun: tapped key %r was taken' % x)
        except BadKey as e:
            if TAP_FORM not in str(e):
                bad.append('pacerun: tapped key %r: the message shows no form: %s' % (x, e))
    try:
        key_ports(['P/6:90'])
        bad.append('pacerun: a tapped key was held')
    except Refused:
        pass
    return bad


def _words_check():
    """The notes' pace lines without a run: a forgotten comma is read; a word that is no key, and a start line whose presses are not parted,
    are refused, each with its line's name and form."""
    bad = []
    got = [held_keys(x) for x in ('p a o q', 'P Q/6:90, SPACE', 'P then Q', '6 7 8 9 0')]
    if got != [['P', 'A', 'O', 'Q'], ['P', 'Q/6:90', 'SPACE'], ['P THEN Q'], ['6', '7', '8', '9', '0']]:
        bad.append('pacerun: held keys without commas: %r' % got)
    if read_keys('SPACE then 0', 'O P')[0::2] != ('5-9:SPACE; 40-44:0', ['O', 'P']) or read_keys('', None)[2] != KEYS.split(','):
        bad.append('pacerun: read_keys: %r' % (read_keys('SPACE then 0', 'O P'),))
    for start, keys, line in (('5-9:SPACE 340-348:ENTER', 'O', 'Pace start'), ('30-60:ENTER (held 10 frames)', 'O', 'Pace start'), ('5:ENTER 94:ENTER', 'O', 'Pace start'),
                              ('NONE', 'O', 'Pace start'), ('SPACE', 'the recording\'s keys', 'Pace keys'), ('SPACE', 'O and P', 'Pace keys'), ('SPACE', 'O,P/6:90', 'Pace keys')):
        try:
            read_keys(start, keys)
            bad.append('pacerun: %r / %r were read as keys' % (start, keys))
        except ValueError as e:
            if not str(e).startswith('`%s`: ' % line) or 'Write' not in str(e):
                bad.append('pacerun: %r / %r: the message names no line or form: %s' % (start, keys, e))
    return bad


def _meter_check():
    """Made-up 48K programs: opposite keys take turns; a bursty pass address is named with a steadier one, a steady one is not;
    a build whose start-up reads no key gets the start keys later; a lives page is read; the slowest stretch is found."""
    from skoolkit.simulator import Simulator
    bad = []
    got = schedule('5-9:0', ['O', 'P', 'SPACE'], 20)
    if [k for _, _, k in got[1:3]] != [['O', 'SPACE'], ['P', 'SPACE']] or any('O' in k and 'P' in k for _, _, k in got) \
            or len(schedule('5-9:0', ['O', 'SPACE'], 20)) != 2:
        bad.append('pacerun: opposite keys were held together: %r' % got[:4])
    # 8000: EI / HALT / HALT / CALL draw / CALL fig x3 / JR 8000; fig (0x9100) is the bursty address, draw (0x9000) the steady one
    mem = [0] * 65536
    mem[0x38], mem[0x39] = 0xFB, 0xC9
    mem[0x8000:0x8011] = [0xFB, 0x76, 0x76, 0xCD, 0x00, 0x90, 0xCD, 0x00, 0x91, 0xCD, 0x00, 0x91, 0xCD, 0x00, 0x91, 0x18, 0xEF]
    mem[0x9000], mem[0x9100] = 0xC9, 0xC9
    new = lambda: Simulator(list(mem), {'PC': 0x8000, 'SP': 0xFF00}, {'im': 1, 'iff': 0})   # noqa: E731
    times = {}
    run(new(), 100, (0x9000, 0x9100), times=times)
    steady, bursty = burst_share(times[0x9000]), burst_share(times[0x9100])
    better = steadier(new(), 100, [], 0, 0, len(times[0x9100]) * (1 - bursty), {0x9000})
    if steady > BURST or bursty <= BURST or better != 0x9000 or '0x9000' not in burst_words(0x9100, bursty, better):
        bad.append('pacerun: bursts %.2f steady, %.2f bursty, steadier %r' % (steady, bursty, better))
    # the slowest stretch: passes of 10 clocks, one stretch of 20 in the build
    orig = [10 * i for i in range(200)]
    conv = [10 * i + 10 * max(0, min(i - 100, 10)) for i in range(200)]
    s = slowest(orig, conv)
    if not s or s[:3] != (0.5, 101, 111) or slowest(orig, orig)[0] != 1.0:
        bad.append('pacerun: the slowest stretch: %r' % (s,))
    # a start-up: n HALTs with no key read, then the wait for SPACE
    def startup(n):
        m = [0] * 65536
        m[0x38], m[0x39] = 0xFB, 0xC9
        m[0x8000:0x8008] = [0x06, n or 1, 0xFB, 0x76, 0x10, 0xFC, 0x01, 0xFE]
        m[0x8008:0x800F] = [0x7F, 0xED, 0x78, 0x1F, 0x38, 0xF7, 0xC9]
        return Simulator(m, {'PC': 0x8000, 'SP': 0xFF00}, {'im': 1, 'iff': 0}), None
    d, moved = start_delay(lambda: startup(0), lambda: startup(120), 0, '5-9:SPACE; 40-44:ENTER')
    same = start_delay(lambda: startup(0), lambda: startup(3), 0, '5-9:SPACE')
    if not 110 <= d <= 130 or not moved.startswith('%d-%d:SPACE' % (5 + d, 9 + d)) or same != (0, '5-9:SPACE'):
        bad.append('pacerun: a long start-up swallowed the first key: %r %r %r' % (d, moved, same))
    side = {'counts': {0x9000: 100}, 'busy': 800, 'idle': 0, 'hooks': {}, 'dma': 0}
    said = '\n'.join(lines({'frames': 100, 'pass': 0x9000, 'pass_name': 'loop', 'syms': {}, 'delay': 115, 'free28': True, 'burst': (0.6, 0x8000),
                            'runs': [{'keys': [], 'orig': side, 'conv': side, 'slowest': (0.5, 101, 111, 0)}]})[0])
    if not all(w in said for w in ('115 frames later', 'comes in bursts', '0x8000', 'too kindly', 'slowest stretch: passes 101-111')):
        bad.append('pacerun: the report does not say what the run found: %s' % said)
    free = {'idle': 0, 'busy': 800}
    got = [free_waits(free, {'polls': 900, 'counts': {1: 100}}, 1), free_waits(free, {'polls': 100, 'counts': {1: 100}}, 1),
           free_waits({'idle': 400, 'busy': 800}, {'polls': 900, 'counts': {1: 100}}, 1)]
    mem = [0] * 65536
    mem[0x2000:0x2008] = [0x01, 0x3B, 0x25, 0xED, 0x78, 0x18, 0xFC, 0]           # a hook polling the line
    polled = run(Simulator(mem, {'PC': 0x2000, 'SP': 0xFF00}, {'iff': 0}), 2, st={'nr': {7: 3}, 'mmu': [20, 21, 10, 11, 4, 5, 0, 1], 'sel': 0x1F})['polls']
    if got != [True, False, False] or polled < 100:
        bad.append('pacerun: a free-running build that waits at 28 MHz: %r, %d polls' % (got, polled))
    if 'life was lost' not in life_note((300, 'LIVES 2')) or not LIVES.search('VIDAS: 2') or LIVES.search('ALIVE'):
        bad.append('pacerun: the lives page words')
    return bad


def hook_page_sim(hook, page=HOOK_PAGE):
    """A synthetic Next build for the pass-page tests (pacerun's and divergence's selfchecks): a game loop (EI / HALT /
    CALL 0xA000, the pass / [CALL the hook] / JR loop) with its pass routine at 0xA000 (slot 5, page 5: LD B,50 / DJNZ $ /
    RET); with hook, a 28 MHz hook in slot 1 maps `page` into slot 5 and runs code at 0xA000 three times (a hook state
    page whose code lands on the pass address), then maps page 5 back. -> (sim, st)"""
    from skoolkit.simulator import Simulator, R2
    m = [0] * 65536
    m[0x38], m[0x39] = 0xFB, 0xC9
    m[0x8000:0x8008] = [0xFB, 0x76, 0xCD, 0x00, 0xA0, 0x00, 0x00, 0x00]
    if hook:
        m[0x8005:0x8008] = [0xCD, 0x00, 0x20]
    m[0x8008:0x800A] = [0x18, 0xF6]                              # JR 0x8000
    m[0xA000:0xA005] = [0x06, 50, 0x10, 0xFE, 0xC9]
    h = [0xED, 0x91, 7, 3, 0xED, 0x91, 0x55, page] + [0xCD, 0x00, 0xA0] * 3 + [0xED, 0x91, 0x55, 5, 0xED, 0x91, 7, 0, 0xC9]
    m[0x2000:0x2000 + len(h)] = h
    sim = Simulator(m, {'PC': 0x8000, 'SP': 0xFF00}, {'im': 1, 'iff': 0})
    st = {'nr': {}, 'mmu': [0xFF, 20, 10, 11, 4, 5, 0, 1], 'sel': 0, 'p7ffd': 0x30}

    def nn():                                                    # NEXTREG n,v: NR 7 speed, NR 0x50-0x57 the MMU
        R = sim.registers
        r, v = m[(R[24] + 2) % 65536], m[(R[24] + 3) % 65536]
        st['nr'][r] = v
        if 0x50 <= r <= 0x57:
            st['mmu'][r - 0x50] = v
        R[15] = R2[R[15]]
        R[24] = (R[24] + 4) % 65536
    sim.after_ED[0x91] = nn
    return sim, st


def _read_waits_check():
    """The read waits of 28 MHz: known instructions, against what a board and the emulator were measured at (docs/kb/hardware/emulator/
    board-vs-emulators.md: a NOP 5 for 4 clocks, a write's instruction one more, LDIR 24 for 21 a byte); then a loop that spends a set time in a
    hook: only at 28 MHz, only when asked, and the report keeps the slower figure and names the other."""
    from skoolkit.simulator import Simulator
    bad = []
    for code, want in (((0,), 1), ((0x77,), 1), ((0x7E,), 2), ((0x36, 1), 2), ((0xED, 0xB0), 3), ((0xCD, 0, 0x90), 3), ((0x2A, 0, 0x90), 5), ((0xC9,), 3),
                       ((0xC0,), 1), ((0xE1,), 3), ((0xE5,), 1), ((0xCB, 0x46), 3), ((0xCB, 0x40), 2), ((0xDD, 0x7E, 1), 4), ((0xDD, 0x70, 1), 3),
                       ((0xDD, 0x36, 1, 2), 4), ((0xDD, 0xCB, 1, 0x46), 5), ((0xDD, 0x44), 2), ((0xDD, 0), 1), ((0xED, 0x4B, 0, 0x90), 6),
                       ((0xED, 0x91, 7, 3), 4), ((0xED, 0xA3), 3), ((0x3A, 0, 0x90), 4), ((0x32, 0, 0x90), 3), ((0x10, 0xFE), 2)):
        got = mem_reads(list(code) + [0] * 4, 0)
        if got != want:
            bad.append('pacerun: %s reads memory %d times, not %d' % (' '.join('%02X' % x for x in code), got, want))

    def go(speed, waits, code=(0x21, 0, 0x98, 0x11, 0, 0xA0, 0x01, 0, 8, 0xED, 0xB0, 0xC9), frames=30):
        mem = [0] * 65536                                      # DI / loop: CALL 0x2000 / JR loop; the hook copies 2,048 bytes
        mem[0x8000:0x8005], mem[0x2000:0x2000 + len(code)] = [0xCD, 0, 0x20, 0x18, 0xFB], code
        st = {'nr': {7: speed}, 'mmu': [0xFF, 20, 10, 11, 4, 5, 0, 1]}
        return run(Simulator(mem, {'PC': 0x8000, 'SP': 0xFF00}, {'iff': 0}), frames, (0x8000,), st=st, read_waits=waits)
    n = {(s, w): go(s, w) for s in (0, 3) for w in (False, True)}
    c = {k: v['counts'][0x8000] for k, v in n.items()}
    if c[0, True] != c[0, False] or n[0, True]['reads28'] or abs(c[3, True] / c[3, False] - 21 / 24) > 0.002:
        bad.append('pacerun: read waits: passes %r (at 3.5 MHz the same, at 28 MHz 21 / 24)' % c)
    ret = go(3, True, (0xC0, 0xC8), 1)                         # RET NZ, taken: CALL 17 + RET 11 + JR 12 T and 3 + 3 + 2 reads
    if abs(ret['busy'] / max(1, ret['reads28']) - 48 / 8) > 0.01:
        bad.append('pacerun: a RET cc that is taken: %d clocks, %d reads' % (ret['busy'], ret['reads28']))
    slow, fast = n[3, True], n[3, False]
    res = {'frames': 30, 'pass': 0x8000, 'pass_name': 'loop', 'syms': {}, 'runs': [{'keys': [], 'orig': fast, 'conv': slow, 'conv303': fast}]}
    text, worst = lines(res)
    if worst >= DEFICIT or 'core 3.03) converted %d: 1.0000' % c[3, False] not in text[1] or 'DEFICIT' not in text[2]:
        bad.append('pacerun: the two figures of a build at 28 MHz: %s' % text[:3])
    if [reads_matter(fast, x, [0x8000]) for x in (slow, fast, n[0, True])] != [True, True, False] or reads_matter(fast, dict(fast, reads28=fast['busy'] // 100), [0x8000]):
        bad.append('pacerun: when the run without read waits is made')
    return bad


def _lost_check():
    """run(): a loop with interrupts off loses every one of 10 frames' interrupts, a waiting loop none; lost_lines() warns for the build only."""
    from skoolkit.simulator import Simulator

    def lost(code, iff):
        mem = [0] * 65536
        mem[0x8000:0x8000 + len(code)] = code
        mem[0x38:0x3A] = [0xFB, 0xC9]
        s = Simulator(mem, {'PC': 0x8000, 'SP': 0xFF00}, {'im': 1, 'iff': iff})
        return run(s, 10, hook_code=lambda pc, st: False)['lost']
    held, taken = lost([0x18, 0xFE], 0), lost([0xFB, 0x76, 0x18, 0xFD], 1)
    of = lambda o, c: lost_lines({'frames': 10, 'runs': [{'keys': [], 'orig': {'lost': o}, 'conv': {'lost': c}}]})
    good = held == (10, 0) and taken == (0, 0) and of((0, 0), held) and not of(held, held) and not of((0, 0), (2, 2))
    return [] if good else [('lost interrupts', held, taken)]


def _waits_check():
    """run() with a contended simulator: a loop that copies 2,048 bytes to the screen makes the passes SkoolKit's own contended machine makes (fewer
    than without waits); at 28 MHz, with NextReg 8 bit 6 set, or copying elsewhere, nothing waits."""
    from skoolkit.cmiosimulator import CMIOSimulator
    from skoolkit.simulator import Simulator
    from .sk import contended_simulator
    cls, F = contended_simulator(), 20

    def passes(kind, dst, nr=None):
        mem = [0] * 65536
        mem[0x8000:0x800D] = [0x21, 0, 0x98, 0x11, dst & 255, dst >> 8, 0x01, 0, 8, 0xED, 0xB0, 0x18, 0xF3]
        s = kind(mem, {'PC': 0x8000}, config={'frame_duration': FRAME_T, 'int_active': INT_T})
        s.registers[26] = 0
        if kind is CMIOSimulator:                          # the reference: its own clock
            n = 0
            while s.registers[25] < F * FRAME_T:
                n += s.registers[24] == 0x8000 and mem[0x8000] == 0x21
                s.opcodes[s.memory[s.registers[24]]]()
            return n
        st = None if nr is None else {'nr': nr, 'mmu': [0xFF, 0xFF, 10, 11, 4, 5, 0, 1], 'mem': mem}
        return run(s, F, (0x8000,), st=st, hook_code=lambda pc, st: False)['counts'][0x8000]
    plain, real, ours = passes(Simulator, 0x4800), passes(CMIOSimulator, 0x4800), passes(cls, 0x4800)
    bad = [] if ours == real < plain else [('memory waits: copies in 20 frames without / SkoolKit / ours', plain, real, ours)]
    got = [passes(cls, 0xA000), passes(cls, 0x4800, {8: 0x40}), passes(cls, 0x4800, {}), passes(cls, 0x4800, {7: 3})]
    if got != [plain, plain, real, passes(Simulator, 0x4800, {7: 3})]:
        bad.append(('memory waits where none are, or none on the Next at 3.5 MHz', plain, real, got))
    return bad


def _loops_check():
    """own_loops() and loops_open(): the main loop calls the hooked plotter and waits; a scene has a HALT in a loop of its own round the same
    plotter; a menu waits and draws nothing; the same scene bytes stand where nothing ran."""
    mem = [0] * 65536

    def put(a, *b):
        mem[a:a + len(b)] = b
    put(0x8000, 0xCD, 0x00, 0x90, 0x76, 0xCD, 0x00, 0x83, 0x18, 0xF7)          # main: CALL plotter, HALT, CALL scene, JR back
    scene = (0xCD, 0x10, 0x90, 0xCD, 0x00, 0x90, 0x10, 0xF8, 0xC9)             # CALL wait, CALL plotter, DJNZ back, RET
    put(0x8300, *scene)
    put(0x8400, 0x76, 0x10, 0xFD, 0xC9)                                        # menu: HALT, DJNZ back, RET
    put(0x8500, *scene)
    put(0x8600, 0xC3, 0x00, 0x80, 0xCD, 0x00, 0x84, 0xCD, 0x00, 0x85)
    put(0x9000, 0x3E, 0x01, 0xC9)                                              # the plotter, hooked at 0x9000
    put(0x9010, 0x76, 0xC9)
    ran = bytearray(65536)
    for a, n in ((0x8000, 9), (0x8300, 9), (0x8400, 4), (0x9000, 3), (0x9010, 2)):
        ran[a:a + n] = b'\x01' * n
    bad, got = [], own_loops(mem, {0x9000}, ran, 0x8000)
    if got != [(0x8300, 0x9010, 0x9000)]:
        bad.append(('a scene with its own HALT', got))
    said = lambda line: loops_open(mem, {0x9000}, ran, 0x8000, '- Pace pass: 0x8000\n' + line)    # noqa: E731
    asked, ok, slow, why, short = (said(x) for x in ('', '- Pace loop: 0x9010: 0.9871 emulator, 400 updates\n', '- Pace loop: 0x9010: 0.9100 emulator\n',
                                                     '- Pace loop: 0x9010: not measured: it only waits for a key\n', '- Pace loop: 0x9010: not measured: fine\n'))
    if '0x9010 (loop at 0x8300' not in (asked or '') or ok or 'below the 0.96' not in (slow or '') or why or not short:
        bad.append(('the notes answer for a loop', asked, ok, slow, why, short))
    return bad


def _hook_page_check():
    """A pass at the `Pace pass` address counts only with the game's own page at its slot (avalon B2: hook page code at
    0xD476 gave a 17x ratio). -> failures"""
    bad = []
    orig = run(hook_page_sim(False)[0], 100, [0xA000])['counts'][0xA000]
    sim, st = hook_page_sim(True)
    built = run(sim, 100, [0xA000], st=st)['counts'][0xA000]
    raw = run(hook_page_sim(True)[0], 100, [0xA000])['counts'][0xA000]      # no Next state: every PC counted (the old way)
    if not 90 <= orig <= 101 or built != orig or raw < 3 * orig:
        bad.append('pacerun: hook page code at the pass address: build %d passes, original %d (want equal), %d by PC alone '
                   '(want 4x: the case runs the hook page there)' % (built, orig, raw))
    sim, st = hook_page_sim(True)                                 # the hook's code in its page at slot 5 is hook time, one call a frame
    got = run(sim, 100, [0xA000], st=st)['hooks']
    sim, st = hook_page_sim(True, page=5)
    less = run(sim, 100, [0xA000], st=st)['hooks']                # the same hook calling the game's own code there: not the hook's time
    if set(got) != {0x2000} or not 90 <= got[0x2000][0] <= 101 or 0x2000 not in less or got[0x2000][1] < 3 * less[0x2000][1]:
        bad.append('pacerun: hook code in a page over game memory: %r, the game\'s own page there: %r' % (got, less))
    sim, st = hook_page_sim(True, page=5)                         # negative: the game's own page there still counts
    mine = run(sim, 100, [0xA000], st=st)['counts'][0xA000]
    if mine != raw:
        bad.append('pacerun: passes at the address with the game page mapped not all counted: %d, want %d' % (mine, raw))
    st = {'mmu': [0xFF, 0xFF, 10, 11, 4, 5, 0, 1], 'p7ffd': 0}       # 128K: the game pages bank 3 at 0xC000 (MMU 6/7)
    own = game_page(st)
    st['p7ffd'], st['mmu'][6:8] = 3, [6, 7]
    yes = own(0xD000) and own(0xF000) and own(0x8000)
    st['mmu'][6] = HOOK_PAGE
    if not yes or own(0xD000) or not own(0x8000) or not game_page(None)(0xD000):
        bad.append('pacerun: the game page test: a 7FFD bank in slot 6/7 not counted, or a hook page counted')
    return bad


def report(z80, nex, sites_json=None, at=None, frames=FRAMES, keys=None, profile=None, start=''):
    sites = json.load(open(sites_json)).get('sites', []) if sites_json and os.path.exists(sites_json) else []
    syms = {}
    if profile and os.path.exists(profile):
        h = json.load(open(profile)).get('hooks') or {}
        syms = h.get('syms', {}) if isinstance(h, dict) else {}
    held = held_keys(keys)
    res = measure(z80, nex, sites, at, frames, ((), held), syms, start)
    ln, worst = lines(res)
    return ln, worst, res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('z80', nargs='?')
    ap.add_argument('nex', nargs='?')
    ap.add_argument('--sites', help='docs/sites/<slug>.json: the hooked sites are the pass candidates')
    ap.add_argument('--profile', help='docs/profiles/<slug>.json: hook names')
    ap.add_argument('--at', type=addr, help='the pass address, 0xA432 or A432 (default: picked from the hooked sites)')
    ap.add_argument('--frames', type=int, help='frames (default %d; a dry run %d after the start keys)' % (FRAMES, DRY_FRAMES))
    ap.add_argument('--keys', help='keys held in the second run, comma separated (default %s); KEY/6:90 taps one' % KEYS)
    ap.add_argument('--start', default='', help="keys that start the game, the same frames in both runs: 'SPACE then ENTER' "
                    "or '5-9:SPACE; 40-44:ENTER' (0-based frames)")
    ap.add_argument('--dry-run', action='store_true', help='try the start keys, held keys and pass address first (the build is '
                    'optional): the pass must run often after the start keys; exit 1 with the reason when not')
    ap.add_argument('--time', type=addr, metavar='ADDR', help='T of this routine of the original with and without memory waits (48K or 128K; needs ORIGINAL only)')
    ap.add_argument('--selfcheck', action='store_true')
    a = ap.parse_args(argv)
    if a.selfcheck:
        b = selfcheck()
        for x in b:
            print(x)
        print('pacerun selfcheck: %s' % ('FAIL' if b else 'PASS'))
        return 1 if b else 0
    try:
        held_keys(a.keys)
    except BadKey as e:
        ap.error(str(e))
    if a.time is not None:
        got = routine_times(a.z80, a.time, a.start, held_keys(a.keys) or ())
        for plain, waits in got:
            print('0x%04X: %d T without memory waits, %d to %d T with them by the beam\'s place (%.2f to %.2f times)' % (
                a.time, plain, min(waits), max(waits), min(waits) / plain, max(waits) / plain))
        return 0 if got else print('0x%04X never ran: the start keys?' % a.time) or 1
    if a.dry_run:
        if not a.z80:
            ap.error('ORIGINAL.z80 is needed')
        sites = json.load(open(a.sites)).get('sites', []) if a.sites and os.path.exists(a.sites) else []
        try:
            probs, ln = dry_run(a.z80, a.nex, a.start, held_keys(a.keys), a.at, site_addrs(sites),
                                a.frames or DRY_FRAMES)
        except Refused as e:
            print('Dry run: not run: %s' % e)
            return 0
        print('\n'.join(ln + ['DRY RUN FAIL: ' + p for p in probs] + ([] if probs else ['DRY RUN PASS'])))
        return 1 if probs else 0
    if not (a.z80 and a.nex):
        ap.error('ORIGINAL.z80 and BUILD.nex are needed')
    try:
        ln, _, _ = report(a.z80, a.nex, a.sites, a.at, a.frames or FRAMES, a.keys, a.profile, a.start)
    except Refused as e:
        print('Pace: not measured: %s' % e)
        return 0
    print('\n'.join(ln))
    return 0


if __name__ == '__main__':
    sys.exit(main())
