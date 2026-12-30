"""Tape to snapshot: a .tap / .tzx loaded as the machine would load it, written as a .z80 at the point where the game
has loaded and runs. `python -m nexclash.tape2snap TAPE -o OUT.z80 [--machine auto|48|128]`.

A tape-derived snapshot is FIRST-ROUND input for a game (survey, gate, search), never proof of the whole game: whatever the
tape still holds after this point (later levels, a second side) is not in it, and the sidecar says so.

- load      SkoolKit 10.2's tap2sna simulated LOAD: no emulator window, no typed LOAD (48K: LOAD "" or LOAD ""CODE when the
            first header is Bytes; 128K: ENTER on the menu, whose first item is the Tape Loader), its loader accelerators.
- key probe a still screen with no key read by the program's own code, or a PC in the ROM, may still be a wait: many
            programs let the ROM read the keyboard and watch the system variables. A copy of the state gets one key press
            (answers_key()); a screen that changes proves the wait, and the snapshot written is the one before the press.
- USR 0     a 128K load that ends without a game is tried once more the way a player starts such a tape with USR 0: the 48K BASIC on a
            128K whose banks stay free. The 128 BASIC keeps its paging routines at 0x5B00-0x5BFF; a loader that writes there resets it.
- machine   by content and outcome, never by file name: the TZX hardware-information block (0x33) sets the order, else
            48K then 128K; the best outcome of the tried machines wins. --machine 48|128 tries only that one.
- watch     a per-frame watcher inside the same simulation decides when loading is over, from evidence only: tape position,
            PC, IFF1, screen contents. Where the tape is left and the program waits (BASIC PAUSE, ROM key scan) ENTER is
            pressed, at most 3 times, and recorded in the sidecar.
- run-on    the loaded state runs on frame by frame on nexclash.machine.Machine (no keys) until the evidence shows a running
            program, then it is classified (below) and written.
- format    TAP, TZX, PZX or CSW is decided by the tape's content, not its extension. A CSW, and the TZX blocks 0x18 (CSW recording)
            and 0x19 (generalised data), are first rewritten as data SkoolKit plays (nexclash/pulses.py; `tape_notes` in the sidecar
            says what was done and what was not checked). A block it still cannot play ends the load there (the rest counts as tape
            left); at the very start it is UNSUPPORTED_BLOCK.
- start     a program that measures the beam ONCE as it starts (reads of port 0xFF, the floating bus, by code in RAM, then none for
            100 frames) keeps a simulated clock's value here, not the real machine's. Its state is then taken at the
            loader's own USR call, before the program's first instruction (usr_entry(): proven, or a WARNING and the later state).
            A program that goes on reading it as it runs is left as it is. Not seen: reads made while tape is still left.
RUNNING is proven only by evidence: at most 30% of the last 100 frames in the ROM, no ROM menu or loader text on the screen,
a screen the program drew (loader text alone does not count), and signs of life (the PC in 3+ places, or RAM above the system
variables or the screen still changing, or the program's own key poll). Key poll: the program, not the ROM interrupt routine,
reads port 0xFE with keyboard half-rows selected; with a screen drawn and no tape left that is RUNNING, detail "waits for a
key" (on either machine, DI or EI). A tight loop reading 0xFE for EAR edges (over 500 reads a frame, no half-row selected)
is tape-edge polling: WAITING_FOR_TAPE.
Outcome states: RUNNING, RUNNING_BASIC (a game in BASIC that runs: PC partly or mostly in ROM, but the ROM's own variables
say a line of the program is being run with no error (basic_line()), and the screen holds no report, listing or menu; as good
as RUNNING), RUNNING_ROM (PC mostly in ROM and no such proof: a ROM routine; 30-80% ROM is never RUNNING),
RUNNING_BLANK (RAM code with signs of life, nothing drawn), IDLE_STILL (a screen is drawn, no key is read and nothing moves: a
hung program, or a title waiting without a key read), STUCK_BLANK (nothing drawn, no life), KEY_WAIT_TAPE_LEFT (partial load: tape
remains, a key is waited for), LOADER_STOP (the ROM's report / menu / BASIC listing: loading ended without a game),
WAITING_FOR_TAPE (a loader waits for more tape than there is), STILL_LOADING (a time cap), LOAD_ERROR (tape loading error,
or the load failed), UNSUPPORTED_BLOCK (a TZX block SkoolKit cannot play comes first), NOT_LOADED (no usable tape).
The best outcome of the machines tried wins (RUNNING first), but a second machine only replaces the first machine's result for
a reason, recorded as machine_reason in the sidecar: the first ended in a failure state (load error, loader stop, ROM menu,
waiting for tape, nothing drawn), or the program wrote to the 128K paging port (0x7FFD). A 48K result that looks RUNNING but is
a crash (hollow(): next to no program in RAM, or interrupts off, a still screen and no key read) is no result, and a 48K page
waiting for a key that says 128K is a title, not the game (title_128()): the 128K machine
is tried, and taken when it runs the game. Otherwise the first machine is kept.
Output: OUT.z80 and the sidecar OUT.tape2snap.json (tool, machine and how it was chosen, outcome state, tape sha256, tape
remaining and cut, keys pressed; proven_running is the measured state, complete is false while tape is left): a tape-derived
snapshot is always labelled; a refusal writes it too, with snapshot null. Side files an earlier run left for the same output
name are removed first; an output that is the tape, has a tape extension or is a folder is refused. One line on stdout; the
machine run is deterministic. --time-cap SECONDS (default 300) starts no new attempt after it (one attempt takes up to 150 s).
Exit status: 0 RUNNING or RUNNING_BASIC with no tape left; 1 refused: nothing written (one line: not a tape, empty, an unsupported block first,
no state, a bad output name); 3 WARNING: OUT.z80 written but NOT a game start to use unseen: any other state, or RUNNING with
tape left (or cut), unless --accept-tape-left (a NOTE, exit 0).
SkoolKit: the load drives SkoolKit 10.2's tap2sna internals (check_skoolkit: one-line refusal for another version). The patching
of its module globals is not re-entrant: one load at a time per process."""
import argparse
import hashlib
import json
import os
import re
import sys
import time
import types
from collections import deque

from skoolkit import ROM48, read_bin_file
from . import screentext as ST

TOOL = 'python -m nexclash.tape2snap'
SIDE = ('.tape2snap.json',)
WARN_EXIT = 3                   # written but not proven: see the module docstring
LABEL = 'tape-derived snapshot: first-round input, not proof of the full game'
FPS = 50
UNSUPPORTED = {0x16: 'C64 ROM data', 0x17: 'C64 turbo data', 0x18: 'damaged CSW recording', 0x19: 'damaged generalized data'}
LOADER_LO, LOADER_HI = 0x0550, 0x0610       # ROM LD-BYTES / LD-EDGE area (+ the LD-8-BITS tail)
RUNON_MIN = 250                             # frames after the tape ends before judging (5 s)
RUNON_MAX = 1000                            # extra wait for a blank screen / ROM-only state (20 s)
IDLE_FRAMES = 500                           # tape not ended but not moving for 10 s
PATIENT_FRAMES = 6000                       # the same for a second try: a loader may work this long between two blocks
ALIVE_FRAMES = 500                          # EI + PC in RAM for 10 s while the tape still plays
SIM_CAP_S = 1200                            # simulated seconds cap per attempt
LOADER_INS = 500                            # IN per frame above which a DI program is an edge-polling loader
KEYWAIT_FRAMES = 150                        # tape left, BASIC PAUSE / KEY-SCAN for 3 s: a key is wanted
PAUSE_LO, PAUSE_HI = 0x1F3A, 0x1F55         # ROM PAUSE (HALT loop)
KSCAN_LO, KSCAN_HI = 0x028E, 0x02BF         # ROM KEY-SCAN
KEY = 'ENTER'                               # the one key pressed when a key is waited for (recorded in the sidecar)
MAX_PRESSES = 3
RESET = '\xa9 1982 Sinclair Research Ltd'     # the 48K ROM's screen after a reset
USR0 = 0x10                                 # the paging port after USR 0 in 128 BASIC: the 48K BASIC, bank 0, not locked
WALL_CAP_S = 150                            # wall-clock cap per attempt
TIME_CAP_S = 300                            # wall-clock cap for the whole command (--time-cap): no new attempt after it
TAPE_EXTS = ('.tap', '.tzx', '.pzx', '.csw', '.wav')   # an output with one of these is refused (it could be a tape)
BEAM_PORT = 0xFF                            # low byte: the floating bus (the one the Next answers; not 1F joystick, FD paging / AY, 3B)
BEAM_SPAN = 50                              # a one-time measurement: every read within a second ...
BEAM_QUIET = 100                            # ... and none in the run-on's last two
USR_RETURN = 0x2D2B                         # the ROM's USR leaves this address on the stack and the called one in BC
MENU = ('128 BASIC', 'TAPE LOADER', 'TO CANCEL - PRESS BREAK')   # the ROM's own menu / loader prompt on the screen

LOADERISH = re.compile(r'(PROGRAM:|BYTES:|NUMBER ARRAY:|CHARACTER ARRAY:|START TAPE|PRESS PLAY|TAPE LOADING ERROR|'
                       r'SINCLAIR RESEARCH|AMSTRAD|^\s*\d+ OK|\bOK, ?\d+:\d+|TAPE LOADER|TAPE TESTER|CALCULATOR|'
                       r'128 BASIC|48 BASIC|^\s*[0-9A-Z] [A-Z].*, ?\d+:\d+)', re.I)
REPORT = re.compile(r'^\s*([0-9A-Z]) (.*), ?(\d+):(\d+)\s*$')
LISTING = re.compile(r'^\s*\d{1,4}\s*(REM|LET|PRINT|POKE|LOAD|RANDOMIZE|CLEAR|BORDER|PAPER|INK|CLS|GO TO|GO SUB|IF|FOR|NEXT|'
                     r'DATA|RUN|BEEP|PAUSE|DIM|INPUT|READ|RESTORE|STOP|OUT|SAVE)\b')


# ------------------------------------------------------------------------------------------- static check

def _xor(data):
    x = 0
    for b in data:
        x ^= b
    return x


def static_check(raw):
    """The tape's blocks, from its bytes. -> dict; `verdict` is NOT_A_TAPE / UNSUPPORTED_FORMAT when it cannot be played."""
    from skoolkit.tape import parse_pzx, parse_tap, parse_tzx, TapeError
    kind = 'tzx' if raw[:8] == b'ZXTape!\x1a' else 'pzx' if raw[:4] == b'PZXT' else 'tap'
    res = {'kind': kind, 'size': len(raw), 'blocks': 0, 'data_blocks': 0, 'bad_checksum': [], 'unsupported': [],
           'error': None, 'hardware': [], 'blocks_after_stop': 0, 'direct': 0, 'verdict': None, 'verdict_class': None,
           'stop48': [], 'data_before_cut': 0}
    try:
        if kind == 'tzx':
            tape = parse_tzx(raw, info=True, timings=False)
        else:
            tape = parse_pzx(raw) if kind == 'pzx' else parse_tap(raw)
    except IndexError:                                  # SkoolKit's PZX reader on a block shorter than its own counts
        res['error'] = 'damaged %s' % kind.upper()
        res['verdict'] = 'NOT_A_TAPE'
        return res
    except TapeError as e:
        res['error'] = str(e)
        res['verdict'] = 'NOT_A_TAPE'
        return res
    res['error'] = tape.error
    stop_seen = False
    for k, b in enumerate(tape.blocks):
        bid = b.block_id if kind == 'tzx' else 0x10
        if kind == 'pzx':
            if b.block_id == 'STOP':
                stop_seen = stop_seen or not b.block_data[0] & 1
                if b.block_data[0] & 1:
                    res['stop48'].append(b.number)
            nxt = tape.blocks[k + 1].block_id if k + 1 < len(tape.blocks) else ''
            if b.block_id == 'PULS' and nxt != 'DATA' and len(b.timings.pulses) > 100:
                res['direct'] += 1                      # a recorded signal, not a pilot
            bid = 0x10 if b.standard else 0x14
        res['blocks'] += 1
        if bid in UNSUPPORTED:
            if not res['unsupported']:
                res['data_before_cut'] = res['data_blocks'] + res['direct']
            res['unsupported'].append((b.number, '%02X' % bid))
        if bid == 0x2A and kind == 'tzx':
            res['stop48'].append(b.number)
        if bid == 0x33 and kind == 'tzx':
            # info lines: '- Type: Computer', '  Name: ZX Spectrum 48K Plus', '  Info: Runs on ...'
            lines = [x.strip() for x in b.info]
            for i in range(0, len(lines) - 2, 3):
                res['hardware'].append((lines[i].split(':', 1)[1].strip(), lines[i + 1].split(':', 1)[1].strip(),
                                        lines[i + 2].split(':', 1)[1].strip()))
        if bid == 0x20 and kind == 'tzx' and 'Stop the tape' in (b.name or ''):
            stop_seen = True
        data = b.data
        if data:
            res['data_blocks'] += 1
            if stop_seen:
                res['blocks_after_stop'] += 1
            if bid in (0x10, 0x11) and _xor(data) != 0:
                res['bad_checksum'].append(b.number)
        elif bid == 0x15:
            res['direct'] += 1
    res['verdict_class'] = ('TRUNCATED' if res['error'] else 'EMPTY' if not res['data_blocks'] and not res['direct'] else
                            'UNSUPPORTED' if res['unsupported'] and not res['data_blocks'] else 'OK')
    return res


# ------------------------------------------------------------------------------------------- machine choice

def machine_order(st):
    """-> (order, source), from the tape's content only: the TZX hardware block (0x33), else the ladder 48 -> 128."""
    runs, uses, no = set(), set(), set()
    for typ, name, info in st.get('hardware') or []:
        if typ != 'Computer':
            continue
        m = '128' if '128K' in name else '48' if ('48K' in name or '16K' in name) else None
        if not m:
            continue
        if info.startswith('Does not run'):
            no.add(m)
        elif info.startswith('Uses special'):
            uses.add(m)
        else:
            runs.add(m)
    if st.get('hardware') and (runs or uses or no):
        if '48' in no or ('128' in uses and '48' not in uses):
            return ['128', '48'], 'content:0x33'
        if '48' in uses or '48' in runs:
            return ['48', '128'], 'content:0x33'
        if '128' in runs:
            return ['128', '48'], 'content:0x33'
    return ['48', '128'], 'ladder'


def pre_int(regs, mem):
    """(pc, iff) as they were before the interrupt the simulator has just accepted (if it has): SkoolKit and the
    Machine accept the frame interrupt before returning control, so a sample taken then sits at 0x0038 / the IM 2
    handler with IFF1 reset. The interrupted PC is the word on the stack."""
    from skoolkit.simutils import PC, IFF, IM, I, SP
    pc, iff = regs[PC], regs[IFF]
    if not iff:
        im = regs[IM]
        if im == 2:
            v = regs[I] * 256 + 255
            tgt = mem[v] | mem[(v + 1) & 0xFFFF] << 8
        else:
            tgt = 0x38
        if pc == tgt:
            sp = regs[SP]
            return mem[sp] | mem[(sp + 1) & 0xFFFF] << 8, 1
    return pc, iff


# ------------------------------------------------------------------------------------------- phase 1: simulated load

class Watch:
    """Per-frame watcher during tap2sna's simulated LOAD, called through its screen-draw hook (once per frame).
    tap2sna itself stops when the tape has ended (PC in RAM / custom loader / 1 s after); the watcher stops earlier
    only when the tape has NOT ended but the program evidently no longer needs it, or at the caps."""

    def __init__(self, wall_cap=WALL_CAP_S, idle=IDLE_FRAMES):
        self.wall_cap, self.idle = wall_cap, idle
        self.gave_up = False                # stopped because the tape stood still, not because the program waits for a key
        self.tracer = None
        self.frames = 0
        self.t0 = time.time()
        self.hist = deque(maxlen=ALIVE_FRAMES + 10)   # (pc, iff)
        self.last_edge = -1
        self.last_edge_frame = 0
        self.reason = None
        self.timeout = False
        self.key_wait = False

    def draw(self, scr, frame, border):
        tr = self.tracer
        if isinstance(border, list) and len(border) > 4:
            del border[:-1]
        if tr is None:                      # 128K menu typing phase (KeyboardTracer)
            return True
        self.frames += 1
        f = self.frames
        pc, iff = pre_int(tr.simulator.registers, tr.simulator.memory)
        self.hist.append((pc, iff))
        st = tr.state
        if st[1] != self.last_edge:
            self.last_edge, self.last_edge_frame = st[1], f
        if f % 25:
            return True
        if not st[2]:
            idle = f - self.last_edge_frame
            if idle >= KEYWAIT_FRAMES:
                w = list(self.hist)[-KEYWAIT_FRAMES:]
                pause = sum(1 for p, i in w if PAUSE_LO <= p < PAUSE_HI and i) / len(w)
                kscan = sum(1 for p, i in w if KSCAN_LO <= p < KSCAN_HI) / len(w)
                if pause >= 0.9 or kscan >= 0.5:
                    self.key_wait = True
                    return self._stop('tape left, program waits for a key (%s) for %d frames'
                                      % ('BASIC PAUSE' if pause >= 0.9 else 'ROM KEY-SCAN', idle))
            if idle >= self.idle:
                w = list(self.hist)[-100:]
                loader = sum(1 for p, i in w if LOADER_LO <= p < LOADER_HI) / len(w)
                if loader < 0.5:
                    romei = sum(1 for p, i in w if p < 0x4000 and i) / len(w)
                    if romei >= 0.9:
                        self.key_wait = True
                        return self._stop('tape left, program idle in ROM with interrupts on for %d frames '
                                          '(INPUT/editor wait)' % idle)
                    self.gave_up = True
                    return self._stop('tape not ended, idle %d frames: the program no longer reads it' % idle)
            if len(self.hist) >= ALIVE_FRAMES:
                w = list(self.hist)[-ALIVE_FRAMES:]
                ei = sum(1 for p, i in w if i) / len(w)
                ram = sum(1 for p, i in w if p >= 0x4000) / len(w)
                if ei >= 0.98 and ram >= 0.8 and not _blank(_screen_of(tr)):
                    return self._stop('tape still playing, program alive: EI %.0f%%, PC in RAM %.0f%% over %d frames'
                                      % (ei * 100, ram * 100, ALIVE_FRAMES))
        if f > SIM_CAP_S * FPS:
            return self._stop('simulated time cap %d s' % SIM_CAP_S, True)
        if time.time() - self.t0 > self.wall_cap:
            return self._stop('wall-clock cap %d s' % self.wall_cap, True)
        return True

    def _stop(self, reason, timeout=False):
        self.reason, self.timeout = reason, timeout
        return False


def _screen_of(tr):
    mem = tr.simulator.memory
    if len(mem) == 0x20000:
        return bytes(mem.banks[7 if tr.out7ffd & 8 else 5][:6912])
    return bytes(mem[16384:23296])


def _blank(scr):
    return sum(1 for b in scr[:6144] if b) < 40


def check_skoolkit():
    """The SkoolKit 10.2 internals this module drives, checked once: a clear one-line refusal instead of a traceback."""
    import skoolkit
    from skoolkit import tap2sna as T2S, loadtracer as LTM
    miss = [n for n in ('_set_sim_load_config', '_get_tape_blocks', 'sim_load', 'get_screen', 'LoadTracer', 'write_line')
            if not hasattr(T2S, n)] + [n for n in ('write_line', 'write', 'LoadTracer') if not hasattr(LTM, n)]
    if getattr(skoolkit, 'VERSION', None) != '10.2' or miss:
        raise RuntimeError('tape2snap drives SkoolKit 10.2 tap2sna internals; this SkoolKit is %s%s: pip install -r requirements.txt'
                           % (getattr(skoolkit, 'VERSION', '?'), ' (missing %s)' % ', '.join(miss) if miss else ''))


def run_load(name, data, machine, limit=None, presses=None, wall_cap=WALL_CAP_S, idle=IDLE_FRAMES, usr0=False):
    """Phase 1: tap2sna's simulated LOAD (in process; SkoolKit 10.2's tap2sna internals) -> dict with the watcher. usr0: its 48K
    start (the ROM's LOAD, no 128 menu) on a 128K's memory, the 48K BASIC paged in and the paging not locked."""
    from skoolkit import tap2sna as T2S
    from skoolkit import loadtracer as LTM
    from skoolkit.config import get_config
    from skoolkit.loadtracer import LoadTracer
    from skoolkit.pagingtracer import Memory
    from skoolkit.tape import TapeError
    w = Watch(wall_cap, idle)

    class LT(LoadTracer):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            w.tracer = self

        def run(self, border, out7ffd, *a):
            super().run(border, USR0 if usr0 and not out7ffd else out7ffd, *a)

    def on_128(cls, memory, *a, **k):
        m = Memory(out7ffd=USR0)
        for i in range(0x4000, 0x10000):
            m[i] = memory[i]
        return old[0](cls, m, *a, **k)

    opts = types.SimpleNamespace(sim_load_config=['machine=%s' % ('48' if usr0 else machine), 'timeout=%d' % (SIM_CAP_S + 60), 'in-flags=0'],
                                 press=['%d:%s' % kv for kv in sorted((presses or {}).items())], tape_analysis=False,
                                 screen=1, start=None, ram_ops=[], reg=[], state=[], sim_load=True)
    T2S._set_sim_load_config(opts)
    old = (T2S.from_memory, T2S.get_screen, T2S.LoadTracer, T2S.write_line, LTM.write_line, LTM.write)
    log = []
    T2S.get_screen = lambda *a, **k: types.SimpleNamespace(draw=w.draw)
    T2S.LoadTracer = LT
    T2S.from_memory = on_128 if usr0 else old[0]
    LTM.write_line = T2S.write_line = lambda s: log.append(s)
    LTM.write = lambda s: None
    res = {'machine': machine, 'log': log, 'watch': w}
    t0 = time.time()
    so = sys.stdout
    sys.stdout = open(os.devnull, 'w')
    blocks = []
    try:
        tape_blocks = T2S._get_tape_blocks([(name, data)], True, 1, limit or 0, (), machine == '48')
        blocks = [b for b in tape_blocks if b.timings]
        if not blocks:
            raise TapeError('Tape is empty')
        T2S.sim_load(blocks, opts, get_config('tap2sna'))
    except TapeError as e:
        res['error'] = 'TapeError: %s' % e
    except Exception as e:
        res['error'] = '%s: %s' % (type(e).__name__, e)
    finally:
        T2S.from_memory, T2S.get_screen, T2S.LoadTracer, T2S.write_line, LTM.write_line, LTM.write = old
        sys.stdout.close()
        sys.stdout = so
    res['seconds'] = round(time.time() - t0, 2)
    tr = w.tracer
    if tr is not None:
        try:
            st = tr.state
            res['tape_ended'] = bool(st[2])
            res['custom_loader'] = bool(st[5])
            res['blocks_on_tape'] = len(tr.blocks)
            res['blocks_consumed'] = len(tr.blocks) if st[2] else sum(1 for b in tr.blocks if b.end <= st[1])
            tot = sum(len(b.data) for b in tr.blocks)
            done = tot if st[2] else sum(len(b.data) for b in tr.blocks if b.end <= st[1])
            res['data_read'] = done
            res['data_share_read'] = round(done / tot, 3) if tot else None
            res['stop'] = w.reason or (log[-1] if log else '')
            if w.key_wait:
                cands = [b for b in blocks if b.data or (b.timings and b.timings.data)]
                bi = tr.block_index
                res['press_block'] = cands[bi].number if bi < len(cands) else None
        except Exception as e:
            w.tracer = None
            res['error'] = 'SkoolKit load tracer not as expected (%s: %s)' % (type(e).__name__, e)
    return res


# ------------------------------------------------------------------------------------------- phase 2: run-on

def runon(z80_in, min_frames, max_frames, typed=None):
    """Phase 2: the loaded state run frame by frame on nexclash.machine.Machine, no keys, until the evidence says the
    program runs (PC mostly in RAM, screen not blank) after min_frames, or max_frames. -> (machine, facts)."""
    from .machine import Machine
    from skoolkit.simutils import PC

    class Probe(Machine):
        """Notes the ULA-port reads made by code in RAM (the program's own key poll: the ROM interrupt routine runs in the
        ROM and is not counted) with the port's high byte, and any write that decodes as 128K paging (A15 and A1 low)."""
        ula_ram, paged, beam, now = [], False, set(), 0

        def read_port(self, registers, port):
            if port & 1 == 0 and registers[PC] >= 0x4000:
                self.ula_ram.append(port >> 8)
            if port & 0xFF == BEAM_PORT and registers[PC] >= 0x4000:
                self.beam.add(self.now)
            return super().read_port(registers, port)

        def write_port(self, registers, port, value, offset=0):
            if port & 0x8002 == 0:
                self.paged = True
            return super().write_port(registers, port, value, offset)
    m = Probe(z80_in)
    m.ula_ram, m.beam = [], set()
    kreads, khi = [], []
    pcs, iffs, hashes, ins = [], [], [], []
    seen = set()
    reason = None
    press_left, held = MAX_PRESSES, 0
    f = 0
    while f < max_frames:
        f += 1
        m.ula_ram, m.now = [], f
        _, got = m.frame(frozenset([KEY]) if held > 0 else frozenset())
        kreads.append(len(m.ula_ram))
        khi.append(set(m.ula_ram))
        ins.append(len(got))
        held -= 1
        pc, iff = pre_int(m.sim.registers, m.sim.memory)
        pcs.append(pc)
        iffs.append(iff)
        if f == 100:
            ram0 = bytes(m.view(0x5D00, 0x10000))      # above the system variables / printer buffer
        if f % 25 == 0:
            scr = m.display_view(0x4000, 0x5B00)
            h = hashlib.md5(scr).hexdigest()[:12]
            hashes.append(h)
            seen.add(h)
            if f >= min_frames:
                w = pcs[-100:]
                ram = sum(1 for p in w if p >= 0x4000) / len(w)
                pause = sum(1 for p in w if PAUSE_LO <= p < PAUSE_HI) / len(w)
                if pause >= 0.9 and press_left and typed is not None:
                    # BASIC PAUSE after the tape ended: one key, then the run-on starts again
                    press_left -= 1
                    held = 3
                    typed.append('%s at run-on frame %d (BASIC PAUSE after the tape ended)' % (KEY, f))
                    max_frames = f + min_frames + RUNON_MAX
                    min_frames = f + min_frames
                    continue
                if ram >= 0.5 and not _blank(scr):
                    reason = 'run-on %d frames: PC in RAM %.0f%%, screen %s' % (f, ram * 100, _settle(hashes))
                    break
    if reason is None:
        reason = 'run-on %d frames (max)' % max_frames
    # more than a few bytes: the 128K ROM keeps a 4-byte counter near the stack
    ram_changed = f > 100 and sum(1 for x, y in zip(ram0, bytes(m.view(0x5D00, 0x10000))) if x != y) > 8
    return m, {'frames': len(pcs), 'beam': beam_once(m.beam, len(pcs)), 'ram_changed': ram_changed, 'paged128': m.paged,
               'key_reads_pf': sum(kreads[-50:]) / max(1, len(kreads[-50:])), 'key_hi': set().union(*khi[-50:]) if khi else set(), 'pcs': pcs, 'iffs': iffs, 'ins_per_frame': sum(ins[-50:]) / max(1, len(ins[-50:])),
               'hashes': hashes, 'distinct_screens': len(seen), 'reason': reason}


def beam_once(reads, frames):
    """The run-on frames with floating-bus reads -> the first frame of a one-time measurement (every read within BEAM_SPAN frames, none
    in the last BEAM_QUIET), or None: no read at all, or a program that keeps reading it."""
    if not reads or max(reads) - min(reads) >= BEAM_SPAN or frames - max(reads) < BEAM_QUIET:
        return None
    return min(reads)


def usr_entry(z80_in, frames):
    """The state in z80_in (tape ended) run on without keys, instruction by instruction, for at most `frames` frames, up to the first
    call of machine code by the ROM's USR: the PC in RAM, the same address in BC and USR_RETURN on the stack, the 48K ROM paged in.
    -> (address, the state there as .z80 bytes), or None: the program was started some other way (a custom loader)."""
    from .machine import Machine
    from . import sk
    from skoolkit.simutils import PC, SP, B, C, T, IFF
    m = Machine(z80_in)
    regs, mem = m.sim.registers, m.sim.memory

    class Stop(Exception):
        pass
    last = [regs[PC]]

    def step(_, pc):
        sp = regs[SP]
        if (pc >= 0x4000 and regs[B] * 256 + regs[C] == pc and mem[sp] | mem[(sp + 1) & 0xFFFF] << 8 == USR_RETURN
                and (not m.is128 or m.out7ffd & 0x10)):
            raise Stop(pc)
        if regs[T] >= m.frame_t:
            raise Stop(None)
        last[0] = pc
    for _ in range(frames):
        try:
            sk.exec_frame(m.sim, 65535, None, step)
        except Stop as e:
            if e.args[0] is not None:
                return e.args[0], m.z80_bytes()
        regs[T] = 0                                     # the frame's end, as Machine.frame has it
        if regs[IFF]:
            if mem[last[0]] == 0x76:
                regs[PC] = (regs[PC] + 1) % 65536
            m.sim.accept_interrupt(regs, mem, 0)
    return None


def _settle(hashes):
    last = hashes[-5:]
    if len(last) < 2:
        return 'unknown'
    if len(set(last)) == 1:
        return 'settled'
    return 'animated(%d of %d differ)' % (len(set(last)), len(last))


def read_text(m):
    """The screen's text lines (nexclash.screentext), [] when it cannot be read."""
    scr = m.display_view(0x4000, 0x5B00)
    ram = m.view(0x5B00, 0x10000)
    rom = bytes(read_bin_file(ROM48)[0x3D00:0x4000])
    chars = ram[0x5C36 - 0x5B00] | ram[0x5C37 - 0x5B00] << 8
    try:
        return ST.read(scr, rom, ram, 0x5B00, chars).lines
    except Exception as e:
        return ['<reader error %s>' % e]


# ------------------------------------------------------------------------------------------- classify

def _alive(p2):
    """Evidence of life over the run-on: the PC (sampled once a frame, before the interrupt) visits 3+ places, the RAM above
    the system variables changes, the program itself polls the keyboard (_keypoll), or the screen still changes at the end.
    A program that only sits (DI + JR $, an EI + HALT loop that draws nothing) shows none of them. Port reads by the ROM's
    own interrupt routine (a keyboard scan every frame) are not counted."""
    return (len(set(p2['pcs'][-100:])) >= 3 or p2['ram_changed'] or _keypoll(p2)
            or _settle(p2['hashes']) not in ('settled', 'unknown'))


def _keypoll(p2):
    """The program itself reads the keyboard port (code in RAM, in the last 50 frames): a wait for a key. A tight loop
    sampling the port at LOADER_INS reads a frame or more is a tape-edge poll, not a key poll, when no key row is selected
    (high byte 0xFF), only the SPACE row is (0x7F), or the tape has more blocks (a loader sampling EAR); any other row mask
    or a slower poll is keys."""
    rate, hi = p2['key_reads_pf'], p2['key_hi']
    if rate <= 0 or hi <= {0xFF}:
        return False
    if rate >= LOADER_INS and p2.get('tape_left'):         # a tight poll while the tape has more: a loader sampling EAR
        return False
    return not (rate >= LOADER_INS and hi <= {0x7F, 0xFF})


def _loader_residue(lines, scr):
    """The screen holds only what the ROM printed while loading (Program: / Bytes: lines, a menu): a few hundred pixel
    bytes, every text line loader text. The program has drawn nothing of its own."""
    return bool(lines) and all(LOADERISH.search(x) for x in lines) and sum(1 for b in scr[:6144] if b) < 600


def basic_line(mem):
    """The line a BASIC program is running (mem: the bytes from 0x5B00), by the ROM's own variables: no error (ERR_NR), and PPC
    names a line that is in the program area. -> line number, or None."""
    def word(a):
        return mem[a - 0x5B00] | mem[a - 0x5AFF] << 8
    ppc, a, end = word(0x5C45), word(0x5C53), word(0x5C4B)      # PPC, PROG, VARS
    if mem[0x5C3A - 0x5B00] != 0xFF or not 0x5C00 < a < end:
        return None
    while a + 4 <= end:
        if mem[a - 0x5B00] * 256 + mem[a - 0x5AFF] == ppc:
            return ppc
        a += 4 + word(a + 2)
    return None


PROBE_KEYS = ('ENTER', 'SPACE', '1', '0', 'K', 'S', 'Y')


def answers_key(m, tmp):
    """Does the program in machine `m` (left as it is) answer a key press? Each key on its own copy, held 10 frames, then 150
    frames; compared with a copy that gets no key. -> the key that changed the screen, or None."""
    from .machine import Machine
    with open(tmp, 'wb') as f:
        f.write(m.z80_bytes())

    def screen(keys):
        c = Machine(tmp)
        for f in range(160):
            c.frame(keys if f < 10 else frozenset())
        return bytes(c.display_view(0x4000, 0x5B00))
    try:
        still = screen(frozenset())
        return next((k for k in PROBE_KEYS if screen(frozenset([k])) != still), None)
    finally:
        os.remove(tmp)


def classify(p1, p2, lines, scr):
    """-> (state, detail). p1: phase-1 facts; p2: run-on facts or None. RUNNING needs evidence: RAM code (at most 30% of
    the last 100 frames in the ROM), a screen the program has drawn, and signs of life (_alive)."""
    if p2 is None:
        e = p1.get('error') or 'no load started'
        return 'LOAD_ERROR', e
    p2 = dict(p2, tape_left=(p1.get('blocks_consumed') or 0) < (p1.get('blocks_on_tape') or 0))
    text = ' | '.join(lines)
    up = text.upper()
    pcs, iffs = p2['pcs'][-100:], p2['iffs'][-100:]
    n = max(1, len(pcs))
    in_rom = sum(1 for p in pcs if p < 0x4000) / n
    in_rom_ei = sum(1 for p, i in zip(pcs, iffs) if p < 0x4000 and i) / n
    in_loader = sum(1 for p in pcs if LOADER_LO <= p < LOADER_HI) / n
    di = sum(1 for i in iffs if not i) / n
    settle = _settle(p2['hashes'])
    blank = _blank(scr) or _loader_residue(lines, scr)
    alive = _alive(p2)
    w = p1['watch']
    if w.timeout or 'timed out' in (p1.get('stop') or ''):
        hint = '' if in_loader > 0.5 else ('; the PC is not in the ROM loader: perhaps a title or menu (music with '
                                            'interrupts off, waiting for a held key), not a load: look at the screen')
        return 'STILL_LOADING', '%s; PC in ROM loader %.0f%%, DI %.0f%%%s' % (w.reason, in_loader * 100, di * 100, hint)
    if 'TAPE LOADING ERROR' in up:
        return 'LOAD_ERROR', 'screen: Tape loading error'
    if in_loader > 0.5:
        return 'WAITING_FOR_TAPE', 'PC in ROM loader %.0f%% after the tape' % (in_loader * 100)
    if any(k in up for k in MENU):
        return 'LOADER_STOP', 'the ROM menu / loader prompt is on the screen (PC in ROM %.0f%%); text: %s' % (in_rom * 100, text[:80])
    if in_rom > 0.8:
        if in_rom_ei < 0.5 and alive and not blank:
            return 'RUNNING', 'PC in ROM %.0f%% with interrupts off: a ROM routine called by the program; %s' % (in_rom * 100, settle)
        if (any(REPORT.match(x) for x in lines) or 'SINCLAIR RESEARCH' in up or 'AMSTRAD' in up
                or any(LISTING.match(x) for x in lines) or blank):
            return 'LOADER_STOP', 'PC in ROM %.0f%%; text: %s' % (in_rom * 100, text[:80] or '(none)')
        if p2.get('basic') is not None:
            return 'RUNNING_BASIC', 'a BASIC program at line %d, PC in ROM %.0f%%' % (p2['basic'], in_rom * 100)
        return 'RUNNING_ROM', 'PC in ROM %.0f%% (BASIC program?); text: %s' % (in_rom * 100, text[:80] or '(none; picture on screen)')
    if in_rom > 0.3:                # mixed ROM / RAM: a BASIC program or a ROM menu, not a machine-code game
        if any(REPORT.match(x) for x in lines) or blank or (lines and all(LOADERISH.search(x) for x in lines)):
            return 'LOADER_STOP', 'PC in ROM %.0f%%, loader text only: %s' % (in_rom * 100, text[:80] or '(none)')
        if p2.get('basic') is not None and not any(LISTING.match(x) for x in lines):
            return 'RUNNING_BASIC', 'a BASIC program at line %d, PC in ROM %.0f%%' % (p2['basic'], in_rom * 100)
        return 'RUNNING_ROM', 'PC in ROM %.0f%% (BASIC program with machine code?); text: %s' % (in_rom * 100, text[:80] or '(none)')
    if di > 0.95 and settle == 'settled' and p2['ins_per_frame'] >= LOADER_INS and not _keypoll(p2):
        return 'WAITING_FOR_TAPE', ('PC in RAM, DI, still screen, %d port reads per frame: a custom loader waiting for '
                                    'edges after the tape' % p2['ins_per_frame'])
    if blank:
        if alive:
            return 'RUNNING_BLANK', 'PC in RAM, nothing drawn but the program shows life, %s' % settle
        return 'STUCK_BLANK', 'PC in RAM, nothing drawn (blank or loader text only), PC in %d place(s), %s' % (
            len(set(p2['pcs'][-100:])), settle)
    if not alive:
        return 'IDLE_STILL', 'PC in RAM, DI %.0f%%, screen drawn but nothing moves: PC in %d place(s), %s' % (
            di * 100, len(set(p2['pcs'][-100:])), settle)
    return 'RUNNING', 'PC in RAM %.0f%%, DI %.0f%%, %s%s' % ((1 - in_rom) * 100, di * 100, settle,
                                                          ', waits for a key (the program reads the keyboard port)'
                                                          if _keypoll(p2) else '')


GOOD = ('RUNNING', 'RUNNING_BASIC')
# states in which the first machine did not get a game going: only then may the other machine's result replace it
FIRST_MACHINE_FAILED = ('LOAD_ERROR', 'LOADER_STOP', 'WAITING_FOR_TAPE', 'STILL_LOADING', 'STUCK_BLANK', 'UNSUPPORTED_BLOCK',
                        'RUNNING_ROM')
USR0_AFTER = ('LOAD_ERROR', 'LOADER_STOP', 'STUCK_BLANK', 'RUNNING_ROM')          # a 128K load that ended so is tried with USR 0
RANK = {'KEY_WAIT_TAPE_LEFT': 4, 'RUNNING': 9, 'RUNNING_BASIC': 8, 'RUNNING_ROM': 7, 'RUNNING_BLANK': 5, 'IDLE_STILL': 5, 'LOADER_STOP': 4,
        'WAITING_FOR_TAPE': 3, 'STILL_LOADING': 3, 'STUCK_BLANK': 2, 'LOAD_ERROR': 1, 'UNSUPPORTED_BLOCK': 0}
ADVICE = {
    'KEY_WAIT_TAPE_LEFT': 'partial load: the program waits for a key with tape left (a menu, a level or side prompt)',
    'LOADER_STOP': 'loading ended at the ROM (report, menu or BASIC listing), no game running',
    'WAITING_FOR_TAPE': 'a loader waits for more tape than the load gave it',
    'LOAD_ERROR': 'the load failed (tape loading error or a simulator failure)',
    'STUCK_BLANK': 'nothing drawn by the program and nothing moves',
    'IDLE_STILL': 'a screen is drawn and the program is idle: it reads no keys, its PC sits in one or two places and the screen is still (a title waiting without a key read looks like this, so does a hung program): look at it',
    'RUNNING_BLANK': 'RAM code runs but the program has drawn nothing',
    'RUNNING_ROM': 'PC is in the ROM and no BASIC program line is being run: a ROM routine that no program waits in',
    'STILL_LOADING': 'a time cap ended the load before it finished',
    'UNSUPPORTED_BLOCK': 'the tape starts with a block SkoolKit cannot play'}


HOLLOW = 16                 # 256-byte pieces of program in RAM: fewer after a 48K load, and it holds no game


def hollow(att):
    """Is a 48K RUNNING state a crash rather than a game? A 128K tape loaded on a 48K machine: its banks went nowhere, so RAM
    holds next to nothing, or the program sits with interrupts off on a still screen and reads no key. -> why, or None."""
    if att['machine'] != '48' or att['class'] != 'RUNNING':
        return None
    if att.get('pieces', HOLLOW) < HOLLOW and (att.get('data_read') or 0) >= 4 * HOLLOW * 256:      # (a small program is no crash)
        return 'the 48K attempt left next to no program in RAM (%d pieces of 256 bytes)' % att['pieces']
    return 'the 48K attempt hangs: interrupts off, a still screen, no key read' if att.get('dead') else None


SAYS_128 = re.compile(r'(?<![\w.,])128 ?KB?\b', re.I)
SAYS_48 = re.compile(r'(?<![\w.,])(16|48) ?K', re.I)


def title_128(att):
    """A 48K state that only waits for a key on a title page which says 128K and names no 48K (a 128K release whose first
    page a 48K shows as well): the 128K is tried. -> why, or None."""
    text = ' '.join(att.get('text') or [])
    if att['machine'] != '48' or att['class'] != 'RUNNING' or 'waits for a key' not in att.get('detail', ''):
        return None
    if SAYS_128.search(text) and not SAYS_48.search(text):
        return 'the 48K attempt waits at a page that says 128K'
    return None


def replaces(best, att):
    """Does `att` (a try on the same or another machine) replace the best so far? On the same machine (a key press retry)
    the higher rank wins. The other machine's result needs a reason from the first one: it ended in a failure state or its
    program wrote to the 128K paging port. A non-failure state (a title that idles, a key wait with tape left) is kept: the
    other machine's difference would be sampling luck. -> (bool, why)."""
    why = hollow(best)
    if why and att['machine'] != best['machine'] and att['class'] == 'RUNNING' and att.get('pieces', 0) >= HOLLOW and not att.get('dead'):
        return True, why
    why = title_128(best)
    if why and att['machine'] == '128' and att['class'] == 'RUNNING' and not att.get('dead'):
        return True, why
    if RANK.get(att['class'], 0) <= RANK.get(best['class'], 0):
        return False, None
    if att['machine'] == best['machine']:
        return True, None
    if best['class'] in FIRST_MACHINE_FAILED:
        return True, 'the %sK attempt ended in %s' % (best['machine'], best['class'])
    if best.get('paged128'):
        return True, 'the program wrote to the 128K paging port on %sK' % best['machine']
    return False, None


# ------------------------------------------------------------------------------------------- one tape

def _done(att):
    """A result that needs no further try: a running program; a BASIC one only with the tape read to its end (with tape left it
    may be the loader's own BASIC, so the longer and the other-machine tries are still made)."""
    return att['class'] == 'RUNNING' or att['class'] == 'RUNNING_BASIC' and bool(att.get('tape_ended'))


def beam_start(att, z1, tape_ended):
    """A one-time beam measurement was seen in the run-on (att['beam']): the state at the program's true start goes into att['entry'],
    and att['start'] says which state was taken and why."""
    what = 'the program measures the beam once as it starts (it reads the floating bus, port 0x..FF, from run-on frame %d on, then no more), ' \
           'and the simulated machine\'s clock is not the Next\'s' % att['beam']
    got = usr_entry(z1, att['beam']) if tape_ended and not att['typed'] else None
    if got:
        att['entry'] = got[1]
        att['start'] = {'taken_at': 'entry', 'address': got[0], 'text': 'start state taken at the loader\'s USR call, 0x%04X, before the '
                        'program\'s first instruction: %s' % (got[0], what)}
    else:
        att['start'] = {'taken_at': 'running', 'address': None, 'text': '%s: the state was taken after that and keeps the value measured '
                        'here, wrong on a real machine; where the loader starts the program could not be proven, so give a snapshot '
                        'saved before its first instruction' % what}


def attempt(name, data, machine, limit, tmpdir, tag, presses=None, wall_cap=WALL_CAP_S, idle=IDLE_FRAMES, usr0=False):
    from skoolkit.snapshot import write_snapshot
    from skoolkit.simutils import get_state, PC, IFF, T
    p1 = run_load(name, data, machine, limit, presses, wall_cap, idle, usr0)
    w = p1['watch']
    att = {'machine': machine, 'usr0': usr0, 'load_frames': w.frames, 'stop': p1.get('stop'), 'error': p1.get('error'),
           'presses': dict(presses or {}), 'press_block': p1.get('press_block'), 'typed': [], 'gave_up': w.gave_up}
    for k in ('tape_ended', 'custom_loader', 'blocks_on_tape', 'blocks_consumed', 'data_share_read', 'data_read'):
        att[k] = p1.get(k)
    if w.tracer is None or (p1.get('error') and not w.reason):
        cls, det = classify(p1, None, [], b'')
        att.update({'class': cls, 'detail': det})
        return att, None
    sim = w.tracer.simulator
    ram, regs, state, mach = get_state(sim, False)
    state = state + ['tstates=%d' % (sim.registers[T] % sim.frame_duration)]
    z1 = os.path.join(tmpdir, '%s.p1_%s.z80' % (tag, machine))
    write_snapshot(z1, ram, regs, state, mach)
    if p1.get('tape_ended') and not w.timeout:
        mn, mx = RUNON_MIN, RUNON_MIN + RUNON_MAX
    else:
        mn, mx = 125, 250                       # tape left: long enough to see whether the program lives
    try:
        m, p2 = runon(z1, mn, mx, att['typed'])
    except Exception as e:
        att.update({'class': 'LOAD_ERROR', 'detail': 'run-on failed: %s: %s' % (type(e).__name__, e)})
        return att, None
    att['beam'] = p2['beam']
    if att['beam'] is not None:
        beam_start(att, z1, p1.get('tape_ended'))
    lines = read_text(m)
    scr = m.display_view(0x4000, 0x5B00)
    p2['basic'] = basic_line(m.view(0x5B00, 0x10000))
    cls, det = classify(p1, p2, lines, scr)
    if cls in ('IDLE_STILL', 'RUNNING_BLANK', 'RUNNING_ROM'):
        key = answers_key(m, os.path.join(tmpdir, '%s.probe_%s.z80' % (tag, machine)))
        if key:
            cls, det = 'RUNNING', '%s; it waits for a key that the ROM reads for it (the screen changes when %s is pressed)' % (det, key)
    reset = ' '.join(lines).split() == RESET.split()         # nothing but the ROM's own line: the machine started again, no key goes on from there
    if p1.get('press_block') and not any(REPORT.search(x) for x in lines) and not reset:
        cls, det = 'KEY_WAIT_TAPE_LEFT', 'program waits for a key before block %s of the tape; %s' % (p1['press_block'], det)
    att.update({'class': cls, 'detail': det, 'runon_frames': p2['frames'], 'runon_reason': p2['reason'],
                'pieces': sum(len(set(m.sim.memory[a + i] for i in range(256))) > 8 for a in range(0x5B00, 0x10000, 256)),
                'dead': cls == 'RUNNING' and not _keypoll(p2) and 'DI 100%' in det and det.endswith('settled'),
                'text': lines[:8], 'paged128': p2['paged128'], 'pc': m.sim.registers[PC], 'iff': m.sim.registers[IFF], 'z80_machine': mach})
    return att, m


def convert(tape_path, out_z80, machine='auto', time_cap=TIME_CAP_S, entry=True):
    """-> the result dict (see sidecar()); the snapshot is written to out_z80 when a state was reached. entry=False: always the
    running program, unpacked, never the state at its first instruction (beam_start())."""
    t0 = time.time()
    deadline = t0 + time_cap
    from . import formats, pulses
    data = raw = read_bin_file(tape_path)
    name = os.path.basename(tape_path)
    try:
        _, data, notes = pulses.normal(data)
        st = static_check(data)
    except formats.FormatError as e:
        notes, st = [], dict(static_check(b''), error=str(e), verdict='NOT_A_TAPE')
    order, source = machine_order(st)
    if machine != 'auto':
        order, source = [machine], 'forced'
    info = {'tape': name, 'sha256': hashlib.sha256(raw).hexdigest(), 'tape_notes': notes, 'machine_source': source, 'machine_order': order,
            'tape_blocks': st['blocks'], 'hardware_blocks': st['hardware'], 'bad_checksum_blocks': st['bad_checksum'],
            'z80': None, 'keys_pressed': [], 'outcome': None, 'detail': None, 'machine': None, 'tape_cut': None}
    if st['verdict'] in ('NOT_A_TAPE', 'UNSUPPORTED_FORMAT') or st['verdict_class'] == 'EMPTY':
        info.update(outcome='NOT_LOADED', detail=st['error'] or st['verdict'] or 'no data blocks', seconds=round(time.time() - t0, 2))
        info.update(_remaining(st, None, None, None))
        return info
    limit = None
    if st['unsupported']:
        blk, bid = st['unsupported'][0]
        if not st['data_before_cut']:
            info.update(outcome='UNSUPPORTED_BLOCK', seconds=round(time.time() - t0, 2),
                        detail='block %d is TZX 0x%s (%s) and nothing playable comes before it' % (blk, bid, UNSUPPORTED[int(bid, 16)]))
            info.update(_remaining(st, None, None, None))
            return info
        limit = blk
        info['tape_cut'] = 'tape cut before block %d (unsupported TZX 0x%s, %s): the rest is not played' % (
            blk, bid, UNSUPPORTED[int(bid, 16)])
    fname = 'tape.' + st['kind']                 # SkoolKit picks the reader by extension: the detected format decides
    tmpdir = os.path.dirname(os.path.abspath(out_z80))
    tag = os.path.splitext(os.path.basename(out_z80))[0]
    os.makedirs(tmpdir, exist_ok=True)
    best, tried, capped = None, [], False
    reason = {'forced': 'forced by --machine', 'content:0x33': 'the hardware block of the tape'}.get(source, 'first machine of the ladder')
    routes = [(mch, False) for mch in order]
    while routes:
        (mch, usr0), presses, idle = routes.pop(0), {}, IDLE_FRAMES
        while True:
            if best is not None and time.time() > deadline:
                capped = True
                break
            att, mach = attempt(fname, data, mch, limit, tmpdir, tag, presses, max(1.0, min(WALL_CAP_S, deadline - time.time())), idle, usr0)
            tried.append([mch + (' USR 0' if usr0 else ''), att['class']])
            if best is None:
                best = (att, mach)
            else:
                yes, why = replaces(best[0], att)
                if yes:
                    was, best = best[0], (att, mach)
                    reason = 'the 128 BASIC route ended in %s; loaded with USR 0' % was['class'] if usr0 and was['machine'] == mch else why or reason
                elif att['machine'] != best[0]['machine'] and RANK.get(att['class'], 0) > RANK.get(best[0]['class'], 0):
                    reason = 'kept the %sK attempt (%s is not a failure state)' % (best[0]['machine'], best[0]['class'])
            n = att.get('press_block')
            if n and n not in presses and len(presses) < MAX_PRESSES:
                presses = dict(presses)
                presses[n] = KEY
                continue
            if att.get('gave_up') and not _done(att) and idle == IDLE_FRAMES:
                idle = PATIENT_FRAMES             # no game runs and the tape was not read on: it may only have been slow
                continue
            break
        if mch == '128' and not usr0 and att['class'] in USR0_AFTER:
            routes.insert(0, (mch, True))
        if capped or _done(best[0]) and not hollow(best[0]) and not title_128(best[0]):
            break
    for mch in order:
        p = os.path.join(tmpdir, '%s.p1_%s.z80' % (tag, mch))
        if os.path.exists(p):
            os.remove(p)
    att, m = best
    info.update(outcome=att['class'], detail=att['detail'], machine=att['machine'], machine_reason=reason, tried=tried, time_cap_reached=capped,
                keys_pressed=['%s when the tape reached block %d (program waited for a key with tape left)' % (k, n)
                              for n, k in sorted(att.get('presses', {}).items())] + att.get('typed', []),
                finished_because='%s; %s' % (att.get('stop'), att.get('runon_reason')), text=att.get('text', []))
    info.update(_remaining(st, att, info['tape_cut'], att['machine']))
    if m is not None:
        with open(out_z80, 'wb') as f:
            f.write(entry and att.get('entry') or m.z80_bytes())
        if att.get('start') and entry:
            info['start'] = att['start']
        info['z80'] = os.path.basename(out_z80)
    info['seconds'] = round(time.time() - t0, 2)
    return info


def _remaining(st, att, cut, machine):
    """The tape remaining after the point the snapshot was taken (a cut at an unsupported block counts as left)."""
    more = []
    if cut:
        more.append(cut)
    if machine == '48' and st['stop48']:
        more.append('stop-if-48K block %d: SkoolKit stops a 48K load there, the rest of the tape is not played'
                    % st['stop48'][0])
    if st['blocks_after_stop']:
        more.append('%d data block(s) after a stop-the-tape block' % st['blocks_after_stop'])
    c, n = (att or {}).get('blocks_consumed'), (att or {}).get('blocks_on_tape')
    if c is not None and c < n:
        more.append('%d of %d timed blocks consumed' % (c, n))
    return {'tape_remaining': {'blocks_consumed': c, 'blocks_on_tape': n, 'data_share_read': (att or {}).get('data_share_read'),
                               'more': '; '.join(more) or None}}


def sidecar(info, argv=None, accepted=False):
    """The small object written beside the snapshot: how it was made. A tape-derived snapshot is always labelled.
    proven_running is the measured state; complete is false while tape is left (or cut): the snapshot is then only
    where the load stopped."""
    rem = info['tape_remaining']
    keys = ['TAPE' if a == info['tape'] else os.path.basename(a) for a in (argv or [])]
    side = {'tool': ' '.join([TOOL] + keys), 'label': LABEL, 'tape': info['tape'], 'tape_sha256': info['sha256'],
            'snapshot': info['z80'], 'machine': info['machine'], 'machine_source': info['machine_source'], 'machine_reason': info.get('machine_reason'),
            'tried': info.get('tried'), 'outcome': info['outcome'], 'proven_running': info['outcome'] in GOOD,
            'complete': not rem['more'], 'accept_tape_left': accepted, 'detail': info['detail'],
            'tape_remaining': rem, 'time_cap_reached': info.get('time_cap_reached', False),
            'keys_pressed': info['keys_pressed'], 'tape_notes': info['tape_notes'], 'text': info.get('text', [])}
    if info.get('start'):
        side['start'] = info['start']
    return side


def main(argv=None):
    """python -m nexclash.tape2snap TAPE.(tap|tzx|pzx|csw) -o OUT.z80 [--machine auto|48|128] (see the module docstring)."""
    ap = argparse.ArgumentParser(prog=TOOL, description=__doc__.split('\n')[0])
    ap.add_argument('tape')
    ap.add_argument('-o', '--out', help='the snapshot to write (default: the tape name with .z80, in this folder)')
    ap.add_argument('--machine', default='auto', choices=('auto', '48', '128'),
                    help='auto: by the tape\'s hardware block, else 48K then 128K, best outcome wins')
    ap.add_argument('--time-cap', type=float, default=TIME_CAP_S, metavar='SECONDS',
                    help='wall-clock cap for the whole command, default %d: no new attempt starts after it (one attempt '
                         'may take up to %d s)' % (TIME_CAP_S, WALL_CAP_S))
    ap.add_argument('--accept-tape-left', action='store_true',
                    help='exit 0 for a RUNNING snapshot although tape is left (trailing blocks known to be harmless)')
    a = ap.parse_args(argv)
    try:
        check_skoolkit()
    except RuntimeError as e:
        print('tape2snap: %s' % e)
        return 1
    if not os.path.isfile(a.tape):
        print('tape2snap: no such tape: %s' % a.tape)
        return 1
    out = a.out or os.path.splitext(os.path.basename(a.tape))[0] + '.z80'
    if os.path.realpath(out) == os.path.realpath(a.tape) or os.path.splitext(out)[1].lower() in TAPE_EXTS:
        print('tape2snap: refused: the output %s is the tape or has a tape extension; give a .z80 name' % out)
        return 1
    if os.path.isdir(out):
        print('tape2snap: refused: the output %s is a folder; give a .z80 file name' % out)
        return 1
    base = os.path.splitext(out)[0]
    try:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        for ext in SIDE + ('.z80',):
            if os.path.exists(base + ext) and (ext != '.z80' or base + ext == out):
                os.remove(base + ext)
        info = convert(a.tape, out, a.machine, a.time_cap)
        side = sidecar(info, sys.argv[1:] if argv is None else argv, a.accept_tape_left)
        with open(base + '.tape2snap.json', 'w') as f:
            json.dump(side, f, indent=1)
            f.write('\n')
    except OSError as e:
        print('tape2snap: refused: cannot write %s: %s' % (out, e))
        return 1
    line = 'tape2snap: %s: %s on %s (%s) in %.1fs: %s' % (info['tape'], info['outcome'], info['machine'] or '-',
                                                          info['machine_source'], info['seconds'], info['detail'])
    print(line)
    if not info['z80']:
        print('tape2snap: no snapshot written (%s)' % info['outcome'])
        return 1
    if info.get('start'):
        print('%s: %s' % ('NOTE' if info['start']['taken_at'] == 'entry' else 'WARNING', info['start']['text']), file=sys.stderr)
    more = info['tape_remaining']['more']
    if info['outcome'] in GOOD:
        if not more:
            return 0
        if a.accept_tape_left:
            print('NOTE: tape left after this point (%s): first-round input only' % more, file=sys.stderr)
            return 0
        print('WARNING: RUNNING but tape is left (%s); %s written is where the load stopped, not a complete game start: '
              'look at it, or give --accept-tape-left if the rest is harmless (%s)' % (more, info['z80'], LABEL), file=sys.stderr)
        return WARN_EXIT
    print('WARNING: %s: %s; %s written but NOT a proven running game%s - look at it before use (%s)'
          % (info['outcome'], ADVICE.get(info['outcome'], ''), info['z80'], ' (tape left: %s)' % more if more else '',
             LABEL), file=sys.stderr)
    return WARN_EXIT


# ------------------------------------------------------------------------------------------- self check (made-up tapes)

def _block(data):
    return len(data + b'\0').to_bytes(2, 'little') + data + bytes([_xor(data)])


def _tap(blocks):
    """TAP bytes from (flag, payload) pairs."""
    return b''.join(_block(bytes([f]) + p) for f, p in blocks)


def _header(kind, name, length, p1=0, p2=0):
    return bytes([kind]) + name.ljust(10).encode() + length.to_bytes(2, 'little') + p1.to_bytes(2, 'little') + \
        p2.to_bytes(2, 'little')


def _num(n):
    return b'\x0e\x00\x00' + n.to_bytes(2, 'little') + b'\x00'          # the ROM's 5-byte form of a small integer


def _basic_loader():
    """10 CLEAR 32767: LOAD ""CODE: RANDOMIZE USR 32768 (autostart at line 10)."""
    line = (b'\xfd' + b'32767' + _num(32767) + b':\xef""\xaf:\xf9\xc0' + b'32768' + _num(32768) + b'\r')
    return (10).to_bytes(2, 'big') + len(line).to_bytes(2, 'little') + line


def _tape(code, tail=b''):
    """A made-up game tape: BASIC loader, then the code at 0x8000 (a HALT loop with interrupts on after it fills the
    screen), then `tail` (more blocks)."""
    prog = _basic_loader()
    return _tap([(0, _header(0, 'loader', len(prog), 10, len(prog))), (0xFF, prog),
                 (0, _header(3, 'code', len(code), 0x8000, 0x8000)), (0xFF, code)]) + tail


# LD HL,4000: LD B,0 / fill: LD (HL),AA: INC HL: DJNZ (256 bitmap bytes); then loop: EI, HALT, LD HL,4000, INC (HL), JR loop
# (the program draws and keeps changing the screen: signs of life)
FILL = bytes([0x21, 0x00, 0x40, 0x06, 0x00, 0x36, 0xAA, 0x23, 0x10, 0xFB])
CODE = FILL + bytes([0xFB, 0x76, 0x21, 0x00, 0x40, 0x34, 0x18, 0xF8])


def _tzx(tap):
    """The same blocks as a TZX (standard speed data blocks)."""
    out, i = b'ZXTape!\x1a\x01\x14', 0
    while i < len(tap):
        n = tap[i] | tap[i + 1] << 8
        out += b'\x10\xe8\x03' + tap[i:i + 2 + n]
        i += 2 + n
    return out


MEASURE = bytes.fromhex('F301FFFF2100901610ED78772315 20F9'.replace(' ', ''))     # DI; 16 reads of port FFFF -> 0x9000


def _beam_check(d):
    """A program that measures the beam once as it starts gives its state at the loader's USR call, on both machines, through this
    command and `nexclash.py load`; one that reads the floating bus every frame, or never, gives the running state and says nothing;
    one whose loader jumps to it keeps the running state with a WARNING. -> failures"""
    from skoolkit.snapshot import Snapshot
    from . import startstate as S
    bad = []
    once = MEASURE + CODE
    poll = FILL + bytes([0xFB, 0x76, 0xDB, 0xFF, 0x32, 0x00, 0x90, 0x21, 0x00, 0x40, 0x34, 0x18, 0xF3])      # every frame: IN A,(FF)
    part = bytes(0x10) + once                                                       # headerless at 0x9100, run at 0x9110 by a JP
    jump = bytes.fromhex('DD210091 11%s 3EFF 37 CD5605 C31091' % len(part).to_bytes(2, 'little').hex())
    tapes = {'once': _tape(once), 'poll': _tape(poll), 'none': _tape(CODE), 'jumped to': _tape(jump, _tap([(0xFF, part)]))}
    for name, want in (('once', 'entry'), ('poll', None), ('none', None), ('jumped to', 'running')):
        for mch in ('48', '128'):
            p = os.path.join(d, 'beam.tap')
            with open(p, 'wb') as f:
                f.write(tapes[name])
            z = {}
            for entry in (True, False):
                o = os.path.join(d, 'beam%d.z80' % entry)
                info = convert(p, o, mch, entry=entry)
                z[entry] = info, open(o, 'rb').read(), Snapshot.get(o)
            (info, new, s), (plain, old, _) = z[True], z[False]
            got = (info.get('start') or {}).get('taken_at')
            at = s.pc, s.sp, bytes(s.ram(-1))[:0xC000] if mch == '48' else b''
            if got != want or info['outcome'] != 'RUNNING' or (new != old) is not (want == 'entry') or plain.get('start'):
                bad.append('beam %s %s: %s %s, state %s the running one' % (name, mch, got, info['outcome'], 'not' if new != old else 'is'))
            elif want == 'entry' and (at[0] != 0x8000 or not s.iff1 or mch == '48' and (
                    any(at[2][0x5000:0x5010]) or at[2][at[1] - 0x4000:at[1] - 0x3FFE] != USR_RETURN.to_bytes(2, 'little'))):
                bad.append('beam %s %s: not at the first instruction (PC %04X)' % (name, mch, at[0]))
            r = S.load(p, os.path.join(d, 'beaml.z80'), machine=mch)
            said = [x for x in S.lines(r) if 'measures the beam once' in x]
            if (r['status'] != S.OK or open(r['snapshot'], 'rb').read() != new or (r.get('start') or {}).get('taken_at') != want
                    or [x.split(':')[0] for x in said] != {'entry': ['NOTE'], 'running': ['WARNING']}.get(want, [])):
                bad.append('beam %s %s: load gives %s %s' % (name, mch, r.get('start'), said))
    rules = [(set(), 250, None), ({1}, 250, 1), ({3, 40}, 250, 3), ({1, 60}, 250, None), ({160}, 250, None), (set(range(1, 251)), 250, None)]
    if any(beam_once(a, n) != w for a, n, w in rules):
        bad.append('beam rules: %s' % [beam_once(a, n) for a, n, _ in rules])
    return bad


def selfcheck():
    """Made-up tapes (no game data), the real simulated load. A loader + code tape reaches RUNNING with a labelled sidecar
    (exit 0); RUNNING with tape left, or cut at an unsupported block, exits 3 unless --accept-tape-left; a BASIC GO TO loop,
    DI + JR $, an EI + HALT loop that draws nothing and a drawn but frozen screen are never RUNNING; a wrong checksum, a
    BASIC-only tape and junk are a WARNING (3) or a refusal (1); output named like the tape, a folder or in a missing
    folder are clean refusals; TZX / TAP content decides the format, not the extension; the machine comes from the
    hardware block only; --time-cap stops the ladder. -> failures."""
    import io
    import tempfile
    import types
    bad = []
    p2 = dict(iffs=[0] * 100, hashes=[1, 1], ram_changed=False, key_reads_pf=0, key_hi=set(), ins_per_frame=0)
    for pc, want in ((0x9000, True), (0x05E0, False)):          # a time cap: the hint only when the PC is out of the loader
        st, det = classify(dict(watch=types.SimpleNamespace(timeout=True, reason='timed out')), dict(p2, pcs=[pc] * 100),
                           [], bytes(6912))
        if st != 'STILL_LOADING' or ('not in the ROM loader' in det) != want:
            bad.append('time cap at PC %04X: %s %s' % (pc, st, det))
    good = _tape(CODE)
    flip = bytearray(good)
    flip[-3] ^= 0x55                                            # a byte inside the code block: its checksum fails
    prog = bytes([0, 10, 4, 0, 0xF1, ord('a'), ord('='), ord('1'), 0x0D])     # 10 LET a=1 (never run, no autostart)
    basic = _tap([(0, _header(0, 'prog', len(prog), 0x8000, len(prog))), (0xFF, prog)])
    line = b'\xec10' + _num(10) + b'\r'                          # 10 GO TO 10, autostart at line 10
    goto = (10).to_bytes(2, 'big') + len(line).to_bytes(2, 'little') + line
    tail = _tap([(0, _header(3, 'next', 4, 0xC000, 0)), (0xFF, b'abcd')])
    gototape = _tap([(0, _header(0, 'loop', len(goto), 10, len(goto))), (0xFF, goto)]) + tail
    tzx = b'ZXTape!\x1a\x01\x14' + bytes([0x33, 1, 0, 3, 0])     # hardware block: Computer 3 = ZX Spectrum 128K, runs
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        bad += _beam_check(d)

        def run(name, raw, *args, out=None):
            p = os.path.join(d, name)
            with open(p, 'wb') as f:
                f.write(raw)
            o = out or os.path.join(d, os.path.splitext(name)[0] + '_out.z80')
            so, se = sys.stdout, sys.stderr
            sys.stdout, sys.stderr = io.StringIO(), io.StringIO()
            try:
                rc = main([p, '-o', o] + list(args))
                err = sys.stdout.getvalue() + sys.stderr.getvalue()
            except BaseException as e:                          # a traceback is a failure of its own
                rc, err = 'raised %s: %s' % (type(e).__name__, e), ''
            finally:
                sys.stdout, sys.stderr = so, se
            side = o[:-4] + '.tape2snap.json'
            return rc, err, os.path.exists(o), (json.load(open(side)) if os.path.exists(side) else None), o

        def never_running(k, name, raw, *args):
            rc, err, wrote, sc, _ = run(name, raw, *args)
            if rc != WARN_EXIT or sc is None or sc['proven_running'] or sc['outcome'] == 'RUNNING' or 'WARNING' not in err:
                bad.append('%s: rc %s %s %s' % (k, rc, err[-200:], sc and (sc['outcome'], sc['tried'])))
            return sc
        rc, err, wrote, sc, out = run('(128K) game.tap', good)          # the file name must not matter
        if (rc != 0 or not wrote or sc is None or sc['outcome'] != 'RUNNING' or not sc['proven_running'] or sc['machine'] != '48'
                or sc['machine_source'] != 'ladder' or sc['tape_sha256'] != hashlib.sha256(good).hexdigest()
                or sc['label'] != LABEL or sc['snapshot'] != os.path.basename(out) or not sc['complete']
                or sc['tape_remaining']['more'] or sc['keys_pressed'] or 'WARNING' in err):
            bad.append('good tape: rc %s %s %s' % (rc, err[:200], sc))
        elif wrote:
            from skoolkit.snapshot import Snapshot
            s = Snapshot.get(out)
            if s.ram(0)[0x8000 - 0x4000:0x8000 - 0x4000 + len(CODE)] != list(CODE):
                bad.append('good tape: the code is not in the snapshot')
        more = _tape(CODE, tail)                                        # (11) RUNNING with tape left
        rc, err, wrote, sc, _ = run('more.tap', more, '--machine', '128')
        if (rc != WARN_EXIT or sc is None or sc['machine_source'] != 'forced' or sc['machine'] != '128' or not sc['proven_running']
                or sc['complete'] or not sc['tape_remaining']['more'] or 'WARNING' not in err or not wrote):
            bad.append('tape left: rc %s %s' % (rc, sc))
        rc, err, wrote, sc, _ = run('more2.tap', more, '--accept-tape-left')
        if rc != 0 or sc is None or sc['complete'] or not sc['accept_tape_left'] or 'NOTE' not in err:
            bad.append('accept tape left: rc %s %s' % (rc, sc))
        for k, ext in (('tzx as .tap', 'x.tap'), ('tap as .tzx', 'x.tzx')):          # (6) content decides the format
            rc, err, wrote, sc, _ = run(ext, _tzx(good) if 'tzx as' in k else good)
            if rc != 0 or sc is None or sc['outcome'] != 'RUNNING':
                bad.append('%s: rc %s %s' % (k, rc, err[-200:]))
        from . import formats, pulses
        edges = pulses.made_edges(formats.tap_blocks(good))
        turbo = [v * 3 // 4 for v in edges]                              # too fast for the ROM: the load must fail, never run
        body = b'\xff' + CODE + bytes([_xor(b'\xff' + CODE)])
        g19 = _tzx(good)[:-(len(body) + 5)] + pulses.made_generalised(body)
        for k, ext, raw, want in (('csw', 'c.csw', pulses.made_csw(edges), True), ('pzx', 'p.pzx', pulses.pzx(edges), True),
                                  ('csw at another speed', 't.csw', pulses.made_csw(turbo), False), ('generalised data', 'g.tzx', g19, True)):
            rc, err, wrote, sc, _ = run(ext, raw)
            if (rc == 0) is not want or (want and (sc is None or sc['outcome'] != 'RUNNING')) or 'raised' in str(rc):
                bad.append('%s: rc %s %s %s' % (k, rc, err[-200:], sc and sc['tape_notes']))
        sc = never_running('GO TO loop (1)', 'goto.tap', gototape)           # (1) not RUNNING on either machine
        if sc is not None and [t[0] for t in sc['tried']].count('128') == 0 and sc['outcome'] != 'LOADER_STOP':
            bad.append('GO TO loop: the 128K attempt was not made: %s' % sc['tried'])
        sc = never_running('DI JR $ (2)', 'di.tap', _tape(bytes([0xF3, 0x18, 0xFE])))
        sc is not None and sc['outcome'] != 'STUCK_BLANK' and bad.append('DI JR $: %s' % sc['outcome'])
        sc = never_running('frozen screen (2)', 'fz.tap', _tape(FILL + bytes([0xF3, 0x18, 0xFE])))
        sc is not None and sc['outcome'] != 'IDLE_STILL' and bad.append('frozen: %s' % sc['outcome'])
        sc = never_running('EI HALT nothing drawn (2)', 'bh.tap', _tape(bytes([0xFB, 0x76, 0x18, 0xFD])))
        sc is not None and sc['outcome'] != 'STUCK_BLANK' and bad.append('EI HALT: %s' % sc['outcome'])
        rc, err, wrote, sc, _ = run('sum.tap', bytes(flip))
        if rc == 0 or sc is None or sc['proven_running'] or sc['outcome'] == 'RUNNING' or (wrote and 'WARNING' not in err) \
                or (not wrote and rc != 1):
            bad.append('wrong checksum: rc %s %s %s' % (rc, err[:200], sc))
        never_running('BASIC only', 'basic.tap', basic)
        # a game in BASIC that draws and waits for a key is a start (exit 0); one that ends with STOP is not
        for name, last, want in (('basgame.tap', b'\xfa\xa6=""\xcb\xec20' + _num(20), True), ('basstop.tap', b'\xe2', False)):
            text = b''.join((n).to_bytes(2, 'big') + (len(t) + 1).to_bytes(2, 'little') + t + b'\r'
                            for n, t in ((10, b'\xf5"A GAME IN BASIC ABCDEFGHIJKLMNOP"'), (20, last)))
            raw = _tap([(0, _header(0, 'game', len(text), 10, len(text))), (0xFF, text)])
            rc, err, wrote, sc, _ = run(name, raw)
            if (rc == 0) is not want or sc is None or (sc['outcome'] == 'RUNNING_BASIC') is not want or sc['proven_running'] is not want:
                bad.append('%s: rc %s %s' % (name, rc, sc and (sc['outcome'], sc['detail'], sc['tried'])))
        rc, err, wrote, sc, _ = run('junk.tap', b'\x05\x00abc')
        if rc != 1 or wrote or (sc is not None and sc['snapshot']):
            bad.append('junk: rc %s %s' % (rc, sc))
        rc, err, wrote, sc, _ = run('empty.tzx', b'ZXTape!\x1a\x01\x14')
        if rc != 1 or wrote:
            bad.append('empty tzx: rc %s' % rc)
        cut = b'\x16' + (8).to_bytes(4, 'little') + bytes(8)            # (5) a TZX 0x16 block after the game
        rc, err, wrote, sc, _ = run('cut.tzx', _tzx(good) + cut + _tzx(good)[10:])
        if rc != WARN_EXIT or sc is None or sc['complete'] or 'tape cut' not in (sc['tape_remaining']['more'] or '') or not wrote:
            bad.append('cut tape: rc %s %s' % (rc, sc and sc['tape_remaining']))
        rc, err, wrote, sc, _ = run('stop48.tzx', _tzx(good) + b'\x2a' + bytes(4) + _tzx(good)[10:])
        if rc != WARN_EXIT or sc is None or sc['complete'] or 'stop-if-48K' not in (sc['tape_remaining']['more'] or ''):
            bad.append('stop if 48K: rc %s %s' % (rc, sc and sc['tape_remaining']))
        rc, err, wrote, sc, _ = run('first.tzx', b'ZXTape!\x1a\x01\x14' + b'\x19' + (14).to_bytes(4, 'little') + bytes(14)
                                    + _tzx(good)[10:])               # (7) unsupported block first
        if rc != 1 or wrote or sc is None or sc['outcome'] != 'UNSUPPORTED_BLOCK':
            bad.append('unsupported first: rc %s %s' % (rc, sc and sc['outcome']))
        rc, err, wrote, sc, _ = run('cap.tap', basic, '--time-cap', '0.01')   # (8) the ladder stops at the cap
        if sc is None or len(sc['tried']) != 1 or not sc['time_cap_reached']:
            bad.append('time cap: %s' % (sc and (sc['tried'], sc['time_cap_reached'])))
        # (3) (4) output names
        rc, err, wrote, sc, _ = run('e.tap', b'\x05\x00abc', out=os.path.join(d, 'nodir', 'sub', 'x.z80'))
        if rc != 1 or 'Traceback' in err:
            bad.append('missing output folder: %s %s' % (rc, err[-200:]))
        os.makedirs(os.path.join(d, 'adir.z80'))
        rc, err, wrote, sc, _ = run('f.tap', good, out=os.path.join(d, 'adir.z80'))
        if rc != 1 or not os.path.isdir(os.path.join(d, 'adir.z80')):
            bad.append('output is a folder: %s %s' % (rc, err[-200:]))
        same = os.path.join(d, 'same.tap')
        rc, err, wrote, sc, _ = run('same.tap', good, out=same)
        if rc != 1 or open(same, 'rb').read() != good:
            bad.append('output is the tape: rc %s' % rc)
        rc, err, wrote, sc, _ = run('g.tap', good, out=os.path.join(d, 'other.TZX'))
        if rc != 1 or wrote:
            bad.append('output with a tape extension: rc %s' % rc)
        # a title waiting for a key: the program's own key poll is a usable state, on either machine, with or without HALT
        halt_poll = FILL + bytes([0xFB, 0x76, 0x3E, 0xFD, 0xDB, 0xFE, 0x18, 0xF8])     # EI; loop: HALT; LD A,FD; IN A,(FE); JR
        busy_poll = FILL + bytes([0xFB, 0x3E, 0xFD, 0xDB, 0xFE, 0x18, 0xFA])           # EI; loop: LD A,FD; IN A,(FE); JR
        di_poll = FILL + bytes([0xF3, 0x3E, 0xFD, 0xDB, 0xFE, 0x18, 0xFA])             # the same with interrupts off
        for k, code, args in (('EI HALT key poll', halt_poll, ()), ('busy EI key poll 48K', busy_poll, ('--machine', '48')),
                              ('busy EI key poll 128K', busy_poll, ('--machine', '128')), ('DI key poll', di_poll, ())):
            rc, err, wrote, sc, _ = run('k.tap', _tape(code), *args)
            if (rc != 0 or sc is None or sc['outcome'] != 'RUNNING' or not sc['proven_running']
                    or 'waits for a key' not in sc['detail'] or not sc['machine_reason']):
                bad.append('%s: rc %s %s' % (k, rc, sc and (sc['outcome'], sc['detail'])))
        # the ROM's interrupt routine reads the keyboard and the program watches FLAGS: still until a key comes
        rom_poll = FILL + bytes.fromhex('FDCB01AE FB 76 FDCB016E 28F9 210050 36FF 18FE'.replace(' ', ''))
        rc, err, wrote, sc, _ = run('r.tap', _tape(rom_poll))
        if rc != 0 or sc is None or sc['outcome'] != 'RUNNING' or 'waits for a key' not in sc['detail']:
            bad.append('key read by the ROM: rc %s %s' % (rc, sc and (sc['outcome'], sc['detail'])))
        # machine code that waits in a ROM routine, with no BASIC line to show for it
        rom_scan = FILL + bytes.fromhex('21FEFF 22455C FB CD8E02 1C 28FA 210050 36FF 18FE'.replace(' ', ''))
        rc, err, wrote, sc, _ = run('s.tap', _tape(rom_scan))
        if rc != 0 or sc is None or sc['outcome'] != 'RUNNING' or 'waits for a key' not in sc['detail']:
            bad.append('key scan in the ROM: rc %s %s' % (rc, sc and (sc['outcome'], sc['detail'])))
        rc, err, wrote, sc, _ = run('t.tap', _tape(FILL + bytes([0xF3, 0x3E, 0x7F, 0xDB, 0xFE, 0x18, 0xFA])))   # EAR-edge style poll
        if rc != WARN_EXIT or sc is None or sc['outcome'] != 'WAITING_FOR_TAPE':
            bad.append('DI tape-edge poll: rc %s %s' % (rc, sc and sc['outcome']))
        rc, err, wrote, sc, _ = run('b.tap', _tape(busy_poll))          # a 48K tape stays 48K and says why
        if sc is None or sc['machine'] != '48' or [t[0] for t in sc['tried']] != ['48'] or 'first machine' not in sc['machine_reason']:
            bad.append('48K tape: %r' % ((sc and (sc['machine'], sc['tried'], sc['machine_reason'])),))
        # a 128K loader that writes over the 128 BASIC's paging routines (0x5B00) resets there; with USR 0 it runs, and its banks still page
        line = b'\xfd32767' + _num(32767) + b':\xef""\xaf:\xef""\xaf:\xf9\xc032768' + _num(32768) + b'\r'
        line = (10).to_bytes(2, 'big') + len(line).to_bytes(2, 'little') + line
        banks = bytes.fromhex('01FD7F3E11ED793E553200C03E10ED793A00C0FE5528FE') + CODE       # bank 1 gets 0x55; bank 0 must not have it
        raw = _tap([(0, _header(0, 'loader', len(line), 10, len(line))), (0xFF, line), (0, _header(3, 'over', 256, 0x5B00, 0x8000)), (0xFF, bytes(256)),
                    (0, _header(3, 'code', len(banks), 0x8000, 0x8000)), (0xFF, banks)])
        rc, err, wrote, sc, out = run('usr0.tap', raw, '--machine', '128')
        if (rc != 0 or sc is None or list(dict.fromkeys(t[0] for t in sc['tried'])) != ['128', '128 USR 0'] or sc['machine'] != '128' or 'USR 0' not in sc['machine_reason']
                or len(Snapshot.get(out).ram(-1)) != 0x20000):
            bad.append('128K loader over 0x5B00: rc %s %s' % (rc, sc and (sc['tried'], sc['detail'])))
        a48 = {'class': 'IDLE_STILL', 'machine': '48'}
        rules = [(replaces(a48, {'class': 'RUNNING', 'machine': '128'})[0], False),       # sampling luck: keep the first machine
                 (replaces(dict(a48, **{'class': 'LOADER_STOP'}), {'class': 'RUNNING', 'machine': '128'})[0], True),
                 (replaces(dict(a48, paged128=True), {'class': 'RUNNING', 'machine': '128'})[0], True),
                 (replaces({'class': 'KEY_WAIT_TAPE_LEFT', 'machine': '48'}, {'class': 'RUNNING', 'machine': '128'})[0], False),
                 (replaces(a48, {'class': 'RUNNING', 'machine': '48'})[0], True)]
        # a 48K RUNNING that is a crash gives way to a 128K game, never to another crash; a full one, or a small dead 128K, stays
        full = {'class': 'RUNNING', 'machine': '48', 'pieces': 160}
        game128 = {'class': 'RUNNING', 'machine': '128', 'pieces': 160}
        empty = dict(full, pieces=3, data_read=60000)
        rules += [(replaces(empty, game128)[0], True), (replaces(dict(empty, data_read=3000), game128)[0], False), (replaces(dict(full, dead=True), game128)[0], True),
                  (replaces(full, game128)[0], False), (replaces(dict(full, dead=True), dict(game128, dead=True))[0], False),
                  (replaces(empty, dict(game128, pieces=3))[0], False)]
        # a title page that says 128K gives way to the 128K; one that names both, or a game in play, stays on the first machine
        title = {'class': 'RUNNING', 'machine': '48', 'detail': 'x, waits for a key', 'text': ['GAME  (128kB REMIX)']}
        rules += [(replaces(title, game128)[0], True), (replaces(dict(title, text=['48K/128K']), game128)[0], False),
                  (replaces(dict(title, detail='x, animated'), game128)[0], False), (replaces(dict(title, text=['1280 KM']), game128)[0], False),
                  (replaces(title, dict(game128, dead=True))[0], False)]
        if any(got is not want for got, want in rules):
            bad.append('machine replacement rules: %s' % [g for g, w in rules])
        st = static_check(tzx)
        if machine_order(st) != (['128', '48'], 'content:0x33') or machine_order(static_check(good)) != (['48', '128'], 'ladder'):
            bad.append('machine order: %s %s' % (st['hardware'], machine_order(st)))
    return bad


if __name__ == '__main__':
    sys.exit(main())
