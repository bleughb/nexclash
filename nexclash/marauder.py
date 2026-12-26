"""Battlecar Marauder (Hewson Consultants, 1988, 128K) engine 'marauder': every moving figure as hardware sprites, the
ground on the ULA. Facts and design: games/marauder.md; hooks: asm/marauder_hooks.asm; sites: docs/sites/marauder.json
(cards patch.display-atomic-switch, patch.restore-speed).

The game redraws its whole view on the shown screen every update (0xAADB, interrupts off) and draws every object through
one jump (0x9558). e_obj notes a figure and does not draw it, spending the drawer's own time (one update must stay two
frames); e_view runs the view, then shows every noted figure as 4-bit 16 x 16 sprites in one burst; e_clear hides them all.
The patterns are made here, at build time, by the game's own drawers on an empty and a full screen (pictures()): pixel 1
the figure in one fixed colour a kind (FIGPAL, never read from the screen), 2 the paper inside its body, 3 a 1-pixel
outline. The start: the snapshot is the loader's BASIC at its PAUSE; 128K BASIC cannot run on the Next, so the build
starts in a front end that waits for a key over the loading picture and enters the game at its first copy (0xFC04).
The engine brings its own verify and boot check (the generic ones are 48K only).
"""
import collections
import hashlib
import json
import os
import zlib

from . import enginekit, figoutline, hooklib, hwaddr, recolour as rc, runchecks, scenerypaint, seethrough, sitetable, visiblecheck

ENGINE = 'marauder'
T = sitetable.load(ENGINE)
S = T.site
START = S('start.entry')
VIEW, AFTER, COPIER = S('local.view.call'), S('local.view.after'), S('copier.entry')
JUMP, DRAWERS = S('local.object.jump'), S('gfx.table') - 3      # not-address: the first drawer is type 3's
PREPARE, CAR_SHIFT = S('local.missile.prepare'), S('local.car.shift')
CAR_PICS, CAR_BUF, CAR_DRAWN = S('local.car.pictures'), S('local.car.buffer'), S('local.car.drawn')
RECORDS, FIRST, LIST_END, ROWS = S('figure.table'), S('local.object.first'), S('local.object.end'), S('local.rows')
REC_STARTS = range(RECORDS - 14, RECORDS + 242, 16)     # not-address: the 16 records of the page, 16 bytes apart
CLEAR = S('screen.clear')
CLEAR_BODY = CLEAR + 5                  # not-address: past the DI and the store of SP the hook does itself
SHIFTED_END = PREPARE + 0xA1            # not-address: the EI that ends the missile shifter (0x9511)
TAIL, FRONT = S('start.tail'), S('local.front')
COPY, COPIED = S('local.copy.start'), S('local.copy.end')
# The front end, over the loading picture: LD DE,n / .o LD B,0 / .i XOR A / IN A,(0xFE) / CPL / AND 31 / JR NZ,go / DJNZ .i /
# DEC DE / LD A,D / OR E / JR NZ,.o / go: XOR A / JP copy. It waits for any key, as the loader's PAUSE 0, but 3 seconds at most
# (the boot models press none). The game's copy then puts its own bytes over the front end and the start-up tail.
FRONT_WAIT = 900                        # not-address: waits of 256 looks at the keys, 11,800 T each
FRONT_CODE = (b'\x11' + FRONT_WAIT.to_bytes(2, 'little') + bytes.fromhex('0600afdbfe2fe61f200710f61b7ab320efafc3') + COPY.to_bytes(2, 'little'))
ROM_ORG = 0x2800                        # not-address: the alt ROM image's hook origin (asm ROM_ORG)
ALT_PAGE, ALT_BANK = 24, 12             # not-address: alt ROM image 1's 8K pages, their 16K bank
PAT_BANK = 20                           # not-address: the sprite patterns' bank (asm PAT_PAGE = 40)
STATE = 21                              # not-address: z80tonex.STUB_PAGE_HI, the hooks' state page (asm STATE)
V_PTR, V_OLD, PICS, REC = 4, 6, 0x10, 0x100     # not-address: state page offsets (as in the asm)
IMG_LO, IMG_HI, PIECES = 0x200, 0x300, 0x400    # not-address: state page offsets (as in the asm)
IMG_CAR, IMG_MIS = 1, 9                 # not-address: first image numbers of the car and the missile (as in the asm)
BURN_T = 25                             # not-address: T a unit of T_BURN
BANK_N = hwaddr.BANK_SIZE
MAX_CLEARANCE = 64                      # not-address: stack bytes below SP a hook may leave different
SITES_HOOK = {JUMP: 3, VIEW: 3, CLEAR: 3}       # not-address: bytes of game code each hook's JP covers
INTERIORS = {a + k: a for a, n in SITES_HOOK.items() for k in range(1, n)}
PCS = {VIEW, CLEAR} | set(INTERIORS)    # the object jump is met inside each view
# R left out in play (PLAYBOOK 6 exception, games/marauder.md): the game reads R once a game, at its start (0x66BF, the random
# seed), and the HALT of every update steps R with the time waited. e_clear, the hook before that read, hands R back exactly
# (clear_event compares it). F, BC and DE are dead at 0x84B8 (0x8A64 and 0x9470 load both before use):
# DEAD, checked by the whole-pass runs (every REAL_EVERY-th update on to 0x84C2 against the original, every register).
CMP = [i for i in hooklib.CMP_R if i != 15]
DEAD = (1, 2, 3, 4, 5)                  # not-address: register numbers F, B, C, D, E
REAL_EVERY = 16
PASS_END = S('local.view.after') + 10   # not-address: past the calls of 0x8A64 and 0x9470
# The update must keep its two frames: the lightest one waits 69,030 of 70,908 T for its interrupt, the heaviest 7,157 T.
TIME_FAIL = 'the update\'s time is not the original\'s'
T_LOW, T_HIGH = -1500, 3500             # not-address: the most a converted update may be shorter / longer, in T

# The figure kinds: (name, paint key, types, RRRGGGBB). One fixed colour a kind, the sprite palette offset is its place
# here; the same bytes as asm figpal. Change both after a board test (agent-chosen, provisional).
KINDS = (("the player's car", 'car', (0x03,), 0xB6), ("the player's shots", 'shots', (0x09,), 0xFF),
         ('enemy shots', 'enemy_shots', (0x0B,), 0xE0), ('crawlers', 'crawlers', (0x1F,), 0xE3),
         ('tanks', 'tanks', (0x21, 0x23, 0x2D), 0x1C), ('walkers', 'walkers', (0x25, 0x31), 0x1F),
         ('red mines', 'red_mines', (0x29, 0x41), 0xE0), ('magenta mines', 'magenta_mines', (0x2B, 0x43), 0xE3),
         ('green drones', 'green_drones', (0x33, 0x45), 0x1C), ('missiles', 'missiles', (0x35,), 0x1F),
         ('the supply aircraft', 'aircraft', (0x2F, 0x3B), 0xFC), ('its pod', 'pod', (0x39,), 0xFF))
BODY = OUTLINE = 0x00                   # not-address: black
KIND_OF = {t: i for i, k in enumerate(KINDS) for t in k[2]}
FIGPAL = b''.join(bytes([0, k[3], BODY, OUTLINE]) + bytes(12) for k in KINDS) + bytes(16 * (16 - len(KINDS)))
SHADOWED = (0x25, 0x31)                 # not-address: the walkers' type numbers
CAR, MISSILE, POD, RESTORE = 0x03, 0x35, 0x39, 0x3B     # not-address: type numbers
# The pictures of each type the recording showed (any other goes to the game's own drawer).
WALK = (0, 1, 2, 3, 11, 12, 13, 15, 16, 17)
CENSUS = {CAR: range(8), MISSILE: range(16), 0x09: (0, 2, 4, 6), 0x0B: (0, 2, 4, 6), 0x1F: (0, 2, 4, 6, 8, 10, 12, 14),
          0x21: range(4), 0x23: (0, 2, 4), 0x2D: (0, 2, 4), 0x25: range(8),
          0x31: (0, 1, 2, 3, 4, 5, 6, 7, 10, 11, 12, 13, 15, 16, 17, 19, 20, 21, 23, 24, 25), 0x2F: (0,), RESTORE: (0,),
          POD: range(7), 0x29: WALK + (10,), 0x2B: WALK + (10,), 0x33: WALK, 0x41: WALK, 0x43: range(4), 0x45: WALK + (10,)}
# Pictures the game shifts into its buffers at 0xF400 while a level runs: (type, picture) -> (the picture it is made
# from, pixels to the right). Read off the recording (every one is compared with the game's own draw in verify).
_W = {10: (0, 0), 11: (1, 2), 12: (2, 4), 13: (3, 6), 15: (3, 2), 16: (2, 4), 17: (1, 6)}
SHIFT = {(t, p): v for t in (0x29, 0x2B, 0x33, 0x41, 0x45) for p, v in _W.items() if p in CENSUS[t]}
SHIFT.update({(0x1F, p): v for p, v in {2: (0, 2), 4: (0, 4), 6: (0, 6), 12: (8, 2), 14: (8, 6)}.items()})
SHIFT.update({(0x31, p): v for p, v in {10: (0, 0), 11: (1, 2), 12: (2, 4), 13: (3, 6), 15: (4, 2), 16: (6, 4), 17: (7, 6),
                                        19: (7, 2), 20: (6, 4), 21: (4, 6), 23: (3, 2), 24: (1, 2), 25: (0, 6)}.items()})
POD_LIMIT = 72                          # not-address: the pod's drawer draws nothing from this y down (0x8DC5 CP 68)

COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', ENGINE + '_colours.json')
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=(PAT_BANK,), body=1, inside=2, outline=3),
            'note': 'one fixed colour a figure kind (RRRGGGBB for all eight pixels): %s' % ', '.join(k[1] for k in KINDS)}
PAINT_KEYS = {k[1]: 16 * i + 1 for i, k in enumerate(KINDS)}        # not-address: places in FIGPAL
STUB_BANK, SETUP_AT = 10, 0x1000        # not-address: the loader stub's bank, the setup code's place in it
scenery_map = scenerypaint.ula_map      # the view is redrawn on the screen every update: the screen's cells are its map


def figpal(cmap=None):
    """FIGPAL with a colour map's figure kinds changed."""
    pal = bytearray(FIGPAL)
    for k, e in (cmap or {}).items():
        if k not in PAINT_KEYS:
            raise ValueError('no figure kind %r (kinds: %s)' % (k, ', '.join(PAINT_KEYS)))
        c = set(e[2])
        if len(c) != 1 or not 0 <= min(c) <= 255:
            raise ValueError('%s: one colour (0-255) for the whole figure, got %s' % (k, sorted(c)))
        if min(c):                      # 0: the default
            pal[PAINT_KEYS[k]] = min(c)
    return bytes(pal)


def load_colours():
    """The build's colour map ({} = FIGPAL)."""
    from . import coloursheet
    return coloursheet.load(rc.build_colours_path(COLOURS))


def colour_identity(peek):
    """What a paint file's keys mean: the figure kinds of the drawers whose unpatched code and tables these bytes are."""
    d = hashlib.md5()
    for k in sorted(T.sites):
        if T.expected(k) and S(k) not in SITES_HOOK:
            d.update(bytes(peek(S(k) + i) for i in range(len(T.expected(k)))))
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'figure kind, one RRRGGGBB colour (1)',
            'inputs': d.hexdigest(), 'geometry': None}


def paint_figures(nex):
    """The pictures of a build (figpaint): each image of the state page, its pieces' patterns and places."""
    page = rc.banks(nex)[STUB_BANK][hwaddr.BANK_SIZE // 2:]
    signed, out = lambda v: (v + 128 & 255) - 128, {}
    for i in range(1, 256):
        a = page[IMG_LO + i] | page[IMG_HI + i] << 8
        if a < PIECES or not page[a]:
            continue
        pieces = [(signed(tx), signed(ty), (hi & 63) << 1 | lo >> 6 & 1) for tx, ty, hi, lo in
                  (page[a + 4 + 4 * k:a + 8 + 4 * k] for k in range(page[a]))]
        out['%s:%d' % (KINDS[page[a + 2] >> 4][1], i)] = ('at', pieces)
    return out


def recolour(nex, cmap):
    """A sprite build with the figure kinds' colours of cmap ({}: the defaults)."""
    b = rc.banks(nex)
    prof = load_profile()['hooks']
    setup = bytes.fromhex(prof['setup'])
    k = int(prof['syms']['figpal'], 16) - int(prof['syms']['setup'], 16)
    if STUB_BANK not in b or PAT_BANK not in b:
        raise ValueError('not a Battlecar Marauder sprite build (banks %d and %d)' % (STUB_BANK, PAT_BANK))
    new = bytearray(b[STUB_BANK])
    have = bytearray(new[SETUP_AT:SETUP_AT + len(setup)])
    have[k:k + len(FIGPAL)] = FIGPAL
    if bytes(have) != setup:
        raise ValueError('not this version\'s Battlecar Marauder sprite build (its start-up code differs)')
    new[SETUP_AT + k:SETUP_AT + k + len(FIGPAL)] = figpal(cmap)
    out, changed = rc.splice(nex, {STUB_BANK: bytes(new)})
    return out, {'banks changed': changed}


def load_profile():
    return enginekit.load_profile(ENGINE)


class _View:
    """A 64K view the sites table reads (the converter's snapshot carries no machine field)."""
    machine = '128K'

    def __init__(self, flat):
        self.memory = bytes(hwaddr.SCREEN) + bytes(flat)
        self.banks = [None] * 8
        for i, b in enumerate((5, 2, 0)):
            self.banks[b] = bytes(flat[i * BANK_N:(i + 1) * BANK_N])


def flat_of(snap):
    return bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0])


def is_marauder(snap):
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if getattr(snap, 'port7ffd', 0) & 7:
            return False
        snap = _View(flat_of(snap))
    return T.accepts(snap)


# ---- the start state: the loader run to the game start ------------------------------------------------------------------

def start_state(z80, out_path, max_frames=400):
    """The loader snapshot (BASIC at its PAUSE) run with SPACE held in frames 30-34 to the game start, then on through the
    build's front end (same key) and the game's first copy to COPIED: that state is written as a .z80, the build's start state.
    -> (frame, changed bytes of the loading picture, addresses that differ from the game's own way there, front end left out)."""
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import from_snapshot, get_state
    from skoolkit.snapshot import Snapshot, write_snapshot
    s = Snapshot.get(z80)
    sim = from_snapshot(Simulator, s, config={'int_active': 0})
    mem, R, ops = sim.memory, sim.registers, sim.opcodes
    pic = [mem[a] for a in range(hwaddr.SCREEN, hwaddr.SCREEN + hwaddr.SCREEN_SIZE + hwaddr.ATTR_SIZE)]
    frame_t = 70908                             # not-address: a 128K frame
    held = [False]

    class Tr:
        border, outfe, outfffd, ay = s.border, s.border, 0, [0] * 16
        out7ffd = mem.o7ffd

        def read_port(self, regs, port):
            return 0xFE if held[0] and port & 1 == 0 and not port & 0x8000 else 0xFF     # not-address: SPACE's row

        def write_port(self, regs, port, value, offset=0):
            if port & 1 == 0:
                self.border = self.outfe = value & 7
            if port & 0x8002 == 0 and not self.out7ffd & 32:                             # not-address: port 0x7FFD
                mem.out7ffd(value)
                self.out7ffd = value
    sim.set_tracer(Tr())

    def on_to(pc):
        while R[24] != pc:
            ops[mem[R[24]]]()
        return bytes(mem[a] for a in range(hwaddr.SCREEN, 0x10000))
    for f in range(max_frames):
        held[0] = 30 <= f < 35
        while R[25] < frame_t:
            if R[24] == START:
                diff = sum(1 for i, v in enumerate(pic) if mem[hwaddr.SCREEN + i] != v)
                game = on_to(COPIED)                # the game's own way
                regs = list(R)
                for i, v in enumerate(FRONT_CODE):
                    mem[FRONT + i] = v
                R[24], held[0] = FRONT, True
                mine = on_to(COPIED)                # the build's: from the front end, a key down
                other = [hwaddr.SCREEN + i for i, (x, y) in enumerate(zip(game, mine)) if x != y]
                other += [k for k in range(2, 28) if k not in (15, 25) and regs[k] != R[k]]     # A, F, R, T aside
                ram, regs, state, machine = get_state(sim)
                write_snapshot(out_path, ram, regs, state, machine)
                return f, diff, other
            ops[mem[R[24]]]()
        R[25] -= frame_t
        if R[26]:
            if mem[R[24]] == 0x76:                                                       # not-address: HALT
                R[24] = (R[24] + 1) & 0xFFFF
            sim.accept_interrupt(R, mem, 0)
    raise ValueError('the loader did not reach the game start in %d frames' % max_frames)


# ---- the pictures: the game's own drawers on an empty and a full screen --------------------------------------------------

def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def line_of(addr):
    h, l = addr >> 8 & 0xFF, addr & 0xFF
    return (h & 7) | (l >> 2 & 0x38) | ((h & 0x18) << 3)


def _addr(y):
    return hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2


def _call(mem, pc, end=None, hl=0, de=0, b=0, slot='x'):
    """Run the game's code at pc on a copy of mem until it returns (or reaches end). -> the simulator, its T from 0."""
    from .simpool import machine
    sim = machine(_rw(), mem, None, slot, copy=True)
    r, m = sim.registers, sim.memory
    for i in range(24):
        r[i] = 0
    sp, ret = 0xF9F0, FRONT                     # not-address: the game's own stack area; a return nobody runs
    r[12], r[25], r[26], r[24] = sp, 0, 0, pc
    r[6], r[7], r[4], r[5], r[2], r[8], r[10] = hl >> 8, hl & 255, de >> 8, de & 255, b, 0xFD, 0xFA   # not-address: IX, IY as in play
    m[sp:sp + 2] = ret.to_bytes(2, 'little')
    ops, n = sim.opcodes, 0
    while r[24] != ret and r[24] != end:
        ops[m[r[24]]]()
        n += 1
        if n > 60000:                           # not-address: instruction budget
            raise ValueError('the drawer at %04X does not return' % pc)
    return sim


PX, PY = 40, 40                                 # not-address: the place the pictures are drawn at, in the record's units


def draw(mem, rec, y, slot='x'):
    """The drawer of the record at rec on an empty and on a full screen. -> ({ink pixels}, {mask pixels cleared}, T): (x, line)."""
    t = mem[rec + 1]
    out = []
    for fill in (0, 255):
        m = bytearray(mem)
        m[hwaddr.SCREEN:hwaddr.ATTR] = bytes([fill]) * (hwaddr.ATTR - hwaddr.SCREEN)
        sim = _call(m, JUMP, hl=mem[DRAWERS + t] | mem[DRAWERS + t + 1] << 8, de=rec + 1, b=y, slot=slot)
        out.append(bytes(sim.memory[hwaddr.SCREEN:hwaddr.ATTR]))
        tt = sim.registers[25]
    ink, msk = set(), set()
    for i, (v0, v1) in enumerate(zip(*out)):
        if v0 or v1 != 255:
            line, c = line_of(hwaddr.SCREEN + i), (i & 31) * 8
            for k in range(8):
                if v0 & 0x80 >> k:
                    ink.add((c + k, line))
                elif not v1 & 0x80 >> k:
                    msk.add((c + k, line))
    return ink, msk, tt


def base_x(t, x):
    """The screen x the hook gives a record's x (asm figure): to the pixel, by whole cells, or the pod's own unit."""
    if t == POD:
        return x & 0xF8
    return 2 * (x if t in (CAR, MISSILE) else x & 0xFC) - 16


def _rel(t, px, x, y):
    bx = base_x(t, x)
    return {(a - bx, b - 2 * y) for a, b in px}


def game_memory(snap_flat):
    """The memory the drawers run in: the start state's RAM and the row table the game builds at start-up (0xFC00)."""
    m = bytearray(hwaddr.SCREEN) + bytearray(snap_flat)
    for n in range(128):
        y = 2 * n
        a = _addr(y) if y < 192 else 0          # below the screen: rows that enter at the top, never drawn here
        m[ROWS + y:ROWS + y + 2] = a.to_bytes(2, 'little')
    return m


def pictures(snap_flat):
    """{(type, picture): (ink, mask, T)} of CENSUS: pixels from (base_x, 2 * y), T = the drawer's time with the jump."""
    m0 = game_memory(snap_flat)
    rec = RECORDS + 2
    out = {}
    for t, ps in CENSUS.items():
        for p in ps:
            m = bytearray(m0)
            m[FIRST], m[LIST_END] = rec & 255, rec - 1 & 255          # one record: its link is the list's end
            m[rec:rec + 7] = bytes([PY, t, p, 0, PX, 0, PX])
            if t == CAR:
                g = m[CAR_PICS + 2 * p] | m[CAR_PICS + 2 * p + 1] << 8
                m[CAR_BUF:CAR_BUF + 108] = m[g:g + 108]                                     # not-address: 18 rows of 6 bytes
            elif t == MISSILE:
                m = bytearray(_call(m, PREPARE, SHIFTED_END).memory)
            ink, msk, tt = draw(m, rec, PY) if t != RESTORE else (set(), set(), 0)
            if t == RESTORE:                    # puts three colour cells back: only its time
                tt = 15 + _call(m, m[DRAWERS + t] | m[DRAWERS + t + 1] << 8).registers[25]  # not-address: T of the jump
            out[t, p] = (_rel(t, ink, PX, PY), _rel(t, msk, PX, PY), tt)
    for (t, p), (q, dx) in SHIFT.items():
        i, k, _ = out[t, q]
        out[t, p] = ({(a + dx, b) for a, b in i}, {(a + dx, b) for a, b in k}, out[t, p][2])
    return out


def solid(ink, msk, outline=True, shadow=False):
    """{(x, y): 1 figure / 2 the paper inside its body / 3 outline}: the game's own mask without its surround (figoutline).
    shadow: the figure throws a shadow, a blank patch of its mask beside it (the walkers): the trimming takes it for surround in
    some poses and not in others, so the patch, less its own 1-pixel edge, is always part of the body."""
    body, edge = figoutline.trim(ink, msk) if ink or msk else (set(), set())
    if shadow:
        near = {(x + a, y + b) for x, y in ink for a in (-1, 0, 1) for b in (-1, 0, 1)}
        blank = set(msk) - near
        body = body | {(x, y) for x, y in blank if all((x + a, y + b) in blank for a, b in figoutline.NEAR4)}
        edge = figoutline.outline(body)
    d = {q: 1 if q in ink else 2 for q in body}
    if outline:
        d.update(dict.fromkeys(edge, 3))
    return d


def build_tables(pics, outline=True, solidf=solid):
    """-> (state page, 0x400 look-up bytes of the hook pages, pattern bank)."""
    keys = [(CAR, p) for p in CENSUS[CAR]] + [(MISSILE, p) for p in CENSUS[MISSILE]]
    keys += [k for k in sorted(pics) if k[0] not in (CAR, MISSILE)]
    if len(keys) > 255:
        raise ValueError('%d images' % len(keys))
    page = bytearray(PIECES)
    page[V_PTR:V_PTR + 2] = REC.to_bytes(2, 'little')
    page[PICS:PICS + 16] = b'\xff' * 16
    pats, blobs = {}, {}
    row, lim, idx, burn = bytearray(256), bytearray(256), bytearray(256), bytearray(256)
    at = 0
    for t in sorted(CENSUS):
        n = max(CENSUS[t]) + 1
        if at + n > 256:
            raise ValueError('the picture index is full')
        row[t], lim[t] = at, n
        for p in CENSUS[t]:
            idx[at + p] = 1 + keys.index((t, p))
        at += n
    for i, (t, p) in enumerate(keys, 1):
        ink, msk, tt = pics[t, p]
        whole = solidf(ink, msk, True, t in SHADOWED)           # the tiles are the same with and without the outline
        shown = solidf(ink, msk, outline, t in SHADOWED)
        blob = bytearray([0, 2 if t == POD else 1 if t in (CAR, MISSILE) else 0, KIND_OF[t] << 4,
                          POD_LIMIT if t == POD else 192])     # not-address: count, x rule, palette offset, y limit
        if whole:
            x0, y0 = min(a for a, b in whole), min(b for a, b in whole)
            x1, y1 = max(a for a, b in whole), max(b for a, b in whole)
            for ty in range(y0, y1 + 1, 16):
                for tx in range(x0, x1 + 1, 16):
                    if not any((a, b) in whole for a in range(tx, tx + 16) for b in range(ty, ty + 16)):
                        continue
                    full, pat = (bytes(d.get((tx + 2 * k, ty + j), 0) << 4 | d.get((tx + 2 * k + 1, ty + j), 0)
                                       for j in range(16) for k in range(8)) for d in (whole, shown))
                    n = pats.setdefault(full, (len(pats), pat))[0]
                    blob += bytes([tx & 255, ty & 255, 0xC0 | n >> 1, 0x80 | (n & 1) << 6])
                    blob[0] += 1
        a = blobs.get(bytes(blob))
        if a is None:
            a = blobs[bytes(blob)] = len(page)
            page += blob
        page[IMG_LO + i], page[IMG_HI + i] = a & 255, a >> 8
        burn[i] = max(2, min(255, 1 + -(-(tt - HOOK_T - (VIEW_T if t == CAR else 0)) // BURN_T)))
    if len(pats) > 128 or len(page) > 0x2000:
        raise ValueError('%d patterns, %d state bytes' % (len(pats), len(page)))
    bank = bytearray(BANK_N)
    for n, pat in pats.values():
        bank[n * 128:n * 128 + 128] = pat
    return bytes(page), bytes(row + lim + idx + burn), bytes(bank)


HOOK_T, VIEW_T = 480, 350                       # not-address: T of a figure in the hooks (e_obj + its share of e_view); e_view's own (off the car's)


class Patch:
    name = 'Battlecar Marauder: every moving figure -> hardware sprites, each drawer\'s time kept (alt ROM hooks)'

    def __init__(self, hooks=True, rom_code=None, outline=True, original=False, cmap=None, clear=True, break_page=None, solidf=solid):
        self.hooks, self.outline, self.original, self.clear = hooks, outline, original, clear
        self.break_page, self.solidf = break_page, solidf       # negative controls only
        self.prof = load_profile() if hooks else None
        self.rom_code = (rom_code or bytes.fromhex(self.prof['hooks']['rom'])) if hooks else b''
        self.syms = {k: int(v, 16) for k, v in self.prof['hooks']['syms'].items()} if hooks else {}
        self.stub_extra = bytes.fromhex(self.prof['hooks']['setup']) if hooks else b''
        self.setup_call = self.syms['setup'] if hooks else None
        self.pal = FIGPAL
        if hooks:
            self.pal = figpal(load_colours() if cmap is None else cmap)
            o = self.syms['figpal'] - self.syms['setup']
            if self.stub_extra[o:o + len(FIGPAL)] != FIGPAL:
                raise ValueError('asm figpal differs from FIGPAL (the fixed colours)')
            self.stub_extra = self.stub_extra[:o] + self.pal + self.stub_extra[o + len(FIGPAL):]
            if ROM_ORG + len(self.rom_code) > 0x3D00:
                raise ValueError('ROM hooks too long')
        self.hook_page_data = b''               # apply() makes it from the snapshot's own graphics
        self.uses_printer_buffer = False
        self.tail_addr = TAIL
        self.max_tail = 0x80                    # not-address: the tail place's size
        self.altrom = (0x2000, 0x4000)          # not-address: size, mask or offset
        from skoolkit import ROM128
        self.rom = open(ROM128[1], 'rb').read()
        self.altrom_low = (ALT_PAGE + 1, self.rom[:8192])
        self.slot1 = (ALT_PAGE, ROM_ORG + max(1, len(self.rom_code)))
        self.pics, self.sites, self.extra_banks = {}, [], {}
        self._page()

    def _page(self, tables=b''):
        code = tables + self.rom_code[len(tables):]
        page = bytearray(self.rom[0x2000:0x4000])       # not-address: size, mask or offset
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
        self.page = bytes(page)

    def hook_sites(self, ram):
        s = self.syms
        j = lambda t: b'\xC3' + t.to_bytes(2, 'little')
        want = [(JUMP, j(s['e_obj'])), (VIEW, j(s['e_view']))] + ([(CLEAR, j(s['e_clear']))] if self.clear else [])
        return [(a, bytes(ram[a - BANK_N:a - BANK_N + len(n)]), n) for a, n in want]

    def apply(self, snap):
        if snap.is128 and snap.port7ffd & 7:
            raise ValueError('Battlecar Marauder entry must have bank 0 paged at C000')
        ram = bytearray(flat_of(snap))
        bad = T.check(_View(ram))
        if bad:
            raise ValueError('not the Battlecar Marauder dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        if self.hooks:
            self.pics = pictures(ram)
            data, tables, pats = build_tables(self.pics, self.outline, self.solidf)
            if self.original:                   # no type is a figure: every object goes to the game's drawer
                tables = tables[:0x100] + bytes(0x100) + tables[0x200:]        # not-address: the T_LIM page
            if self.break_page:
                data, tables = self.break_page(bytearray(data), bytearray(tables))
            self.hook_page_data = bytes(data)
            self._page(bytes(tables))
            self.extra_banks[PAT_BANK] = pats
            self.sites = self.hook_sites(ram)
            for a, old, new in self.sites:
                ram[a - BANK_N:a - BANK_N + len(new)] = new
        ram[FRONT - BANK_N:FRONT - BANK_N + len(FRONT_CODE)] = FRONT_CODE   # the game's first copy covers it again
        snap.pc = FRONT
        snap.banks[5] = bytes(ram[:BANK_N])
        snap.banks[2] = bytes(ram[BANK_N:2 * BANK_N])
        snap.banks[0] = bytes(ram[2 * BANK_N:])
        self.extra_banks[ALT_BANK] = self.page + self.altrom_low[1]


class PlainPatch(Patch):
    name = 'Battlecar Marauder plain conversion'

    def __init__(self):
        Patch.__init__(self, hooks=False)


# ---- machines for one update --------------------------------------------------------------------------------------------

def alt_of(patch):
    alt = bytearray(0x4000)                     # not-address: size, mask or offset
    alt[:0x2000] = patch.altrom_low[1]
    alt[0x2000:0x4000] = patch.page             # not-address: size, mask or offset
    return alt


class Ns:
    """The Next side that lasts from update to update: sprite attributes, pattern RAM, NextReg 7, the state page."""

    def __init__(self, patch):
        self.attrs = [[0] * 5 for _ in range(128)]
        self.pattern = bytearray(patch.extra_banks[PAT_BANK])       # as setup sends them (boot_check runs it)
        self.nr = {7: 0}
        self.state = bytearray(8192)
        self.state[:len(patch.hook_page_data)] = patch.hook_page_data

    def copy(self):
        q = Ns.__new__(Ns)
        q.attrs = [list(a) for a in self.attrs]
        q.pattern, q.nr, q.state = bytearray(self.pattern), dict(self.nr), bytearray(self.state)
        return q


class _Nm(hooklib.NextModel):
    """NextModel plus MMU 0: NextReg 0x50 = STATE maps the state page over 0x0000-0x1FFF, 0xFF gives the alt ROM back."""

    def __init__(self, sim, ns, alt, **kw):
        self.ns, self.alt, self.mapped, self.badmap, self.palw = ns, alt, False, 0, 0
        hooklib.NextModel.__init__(self, sim, **kw)

    def nextreg(self, reg, v):
        m = self.sim.memory
        if reg in (0x40, 0x41, 0x43, 0x44):
            self.palw += 1                      # the colours are set once at start-up (setup), never while playing
        if reg == 0x50:
            if v == STATE and not self.mapped:
                m[0:0x2000] = self.ns.state
                self.mapped = True
            elif v == 0xFF and self.mapped:
                self.ns.state[:] = m[0:0x2000]
                m[0:0x2000] = self.alt[:0x2000]
                self.mapped = False
            else:
                self.badmap += 1
        hooklib.NextModel.nextreg(self, reg, v)


def flat64(M):
    """The 64K address space of the replay's paging memory (4 slots)."""
    return bytearray(b''.join(bytes(M.memory[i]) for i in range(4)))


def patched_mem(patch, mem, alt):
    p = bytearray(mem)
    p[0:hwaddr.SCREEN] = alt
    for a, old, new in patch.sites:
        p[a:a + len(new)] = new
    return p


def _run(sim, stop, limit=400000):   # not-address: instruction budget
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not stop(R):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def reference(mem, R, end, skip=True):
    """The original's update from R (at the view's CALL) to end, every CENSUS figure left out at the object jump (skip).
    -> (simulator, [(record address, y)] the figures in draw order)."""
    from .simpool import machine
    sim = machine(_rw(), mem, list(R), 'o', copy=True)
    r, m, ops = sim.registers, sim.memory, sim.opcodes
    sp0, figs, n = R[12], [], 0
    while r[24] != end or r[12] != sp0:
        if skip and r[24] == JUMP:
            rec = (r[4] << 8 | r[5]) - 1
            if m[rec + 2] in CENSUS.get(m[rec + 1], ()):
                figs.append((rec, r[2]))
                r[24] = m[r[12]] | m[r[12] + 1] << 8        # back to the drawer's caller, nothing drawn
                r[12] += 2
                continue
        ops[m[r[24]]]()
        n += 1
        if n > 400000:                                      # not-address: instruction budget
            return None, figs
    return sim, figs


class Shapes:
    """The game's own picture and time of each figure, drawn by its drawer, kept by everything they depend on."""

    def __init__(self):
        self.pix, self.time = {}, {}

    def crc(self, mem, t, rec):
        if t == CAR:
            return zlib.crc32(mem[CAR_BUF:CAR_BUF + 108])
        if t == MISSILE:
            a = CAR_BUF + mem[rec + 3]
            return zlib.crc32(mem[a:a + 24])
        return zlib.crc32(mem[0xF400:0xF9A0]) if (t, mem[rec + 2]) in SHIFT else 0      # not-address: the shift buffers

    def get(self, mem, rec, y):
        """-> (ink, mask) from (base_x, 2 y), T at the figure's own place."""
        t, p, x = mem[rec + 1], mem[rec + 2], mem[rec + 4]
        if t == RESTORE:
            return (set(), set()), 15 + 84                 # not-address: T of the jump and of the three cells' LDIR
        k = (t, p, x & 7, self.crc(mem, t, rec))
        if k not in self.pix:
            m = bytearray(mem)
            m[rec + 4] = x1 = PX + (x & 7)
            ink, msk, _ = draw(m, rec, PY)
            self.pix[k] = _rel(t, ink, x1, PY), _rel(t, msk, x1, PY)
        kt = (t, p, x, y if y > 60 else PY, k[3])          # not-address: above the clip every row costs the same
        if kt not in self.time:
            self.time[kt] = draw(mem, rec, y)[2]
        return self.pix[k], self.time[kt]


def _in_view(x, y):
    return 16 <= x < 240 and 0 <= y < 144       # not-address: the sprite clip window = the view


def place(shape, t, x, y, out, kind, pal):
    """A figure's solid picture {(dx, dy): 1 / 2 / 3} at its record's place into out {(x, line): RRRGGGBB}."""
    bx, by = base_x(t, x), 2 * y if y < 192 else 2 * y - 512     # not-address: 192-255 enter at the top
    if t == POD and POD_LIMIT <= y < 192:
        return
    for (a, b), v in shape.items():
        q = ((bx + a + 32) % 512 - 32, by + b)  # not-address: the sprite x has 9 bits
        if _in_view(*q):
            out[q] = pal[16 * kind + v]


def sprite_pixels(ns, pal=FIGPAL):
    """{(x, line): RRRGGGBB} the visible 4-bit sprites show in the view, higher sprite numbers on top."""
    out = {}
    for a in ns.attrs:
        if not a[3] & 0x80:
            continue
        X, Y = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8
        four = a[3] & 0x40 and a[4] & 0x80
        base, off = ((a[3] & 63) << 1 | a[4] >> 6 & 1) * 128, 16 * (a[2] >> 4)
        for j in range(16):
            for i in range(16):
                q = (X + i) % 512 - 32, (Y + j) % 512 - 32
                if not _in_view(*q):
                    continue
                b = ns.pattern[base + j * 8 + (i >> 1)]
                v = b >> 4 if not i & 1 else b & 15
                if not four:
                    out[q] = -1                 # an 8-bit sprite is never built
                elif v:
                    out[q] = pal[off + v]
    return out


def shown(ns):
    return sum(1 for a in ns.attrs if a[3] & 0x80)


def _diffs(x, y, lo, step=256):
    """Addresses lo..0xFFFF where x and y differ (compared a block at a time)."""
    out = []
    for b in range(lo, 0x10000, step):
        if x[b:b + step] != y[b:b + step]:
            out += [a for a in range(b, b + step) if x[a] != y[a]]
    return out


def _sites(patch):
    return {a + i for a, old, new in patch.sites for i in range(len(new))}


def expected(patch, mem, figs, shapes, was, c):
    """What the sprites of an update must show. mem: the update's start state; was: the records' types at the last
    update's end. -> ({(x, line): colour}, T the original's drawers take, {(type, picture)} seen as the game has them)."""
    out, tt, same = {}, 0, set()
    pic_of = {}
    for rec, y in figs:
        t, p, x = mem[rec + 1], mem[rec + 2], mem[rec + 4]
        (ink, msk), dt = shapes.get(mem, rec, y)
        tt += dt
        if t == MISSILE and was.get(rec) != MISSILE:
            c['missiles before their first shift (the game draws an old buffer, the build nothing)'] += 1
            continue
        if (t, p) in SHIFT:
            mine = patch.pics[t, p]
            if (ink, msk) != mine[:2]:
                c['draws from a shift buffer that holds another picture (the build shows the right one)'] += 1
                pic_of.setdefault((t, p), 0)
                ink, msk = mine[:2]
            else:
                same.add((t, p))
        key = 'solid', patch.outline, t in SHADOWED, frozenset(ink), frozenset(msk)
        shape = shapes.pix.get(key)
        if shape is None:
            shape = shapes.pix[key] = solid(ink, msk, patch.outline, t in SHADOWED)
        place(shape, t, x, y, out, KIND_OF[t], patch.pal)
    return out, tt, same


def update_event(patch, mem, R, ns, alt, shapes, was, c, speed=0, real=False):
    """One update from the view's CALL: the original without its figures (reference) and the patched game from the same
    state. -> (failures, {type records at the end}, dict of measures)."""
    from .simpool import machine
    f, info = [], {}
    so, figs = reference(mem, R, AFTER, not patch.original)
    if so is None:
        return ['original did not reach the update\'s end'], {}, info
    oa, ro = bytes(so.memory), list(so.registers)
    pb = patched_mem(patch, mem, alt)
    sp = machine(_rw(), pb, list(R), 'p', copy=True)
    ns.nr[7] = speed
    nm = _Nm(sp, ns, alt, speed=speed, t_line=228, lines=311)
    nm.attrs, nm.pattern, nm.nr = ns.attrs, ns.pattern, ns.nr
    t0, sp0 = nm.now(), R[12]
    try:
        if not _run(sp, lambda r: r[24] == AFTER and r[12] == sp0):
            return ['patched did not reach the update\'s end'], {}, info
    except Exception as e:                      # a model failure is a failure of the case
        return ['patched code raised %s' % str(e)[:80]], {}, info
    t_new = nm.now() - t0
    rp, pa = list(sp.registers), bytes(sp.memory)
    want, t_fig, same = expected(patch, mem, figs, shapes, was, c)
    got = sprite_pixels(ns, patch.pal)
    mult = (1.0, 2.0, 4.0, nm.fast)[speed]
    t_old = (ro[25] - R[25] + t_fig) / mult
    info.update(figs=len(figs), t_old=t_old, t_new=t_new, sprites=shown(ns), pixels=len(set(want) | set(got)), same=same, want=want)
    diff = [k for k in CMP + [24] if ro[k] != rp[k] and k not in DEAD]
    if diff:
        f.append(('registers differ', diff, [ro[k] for k in diff], [rp[k] for k in diff]))
    if nm.mapped or nm.badmap:
        f.append(('state page left mapped or a stray MMU 0 write', nm.mapped, nm.badmap))
    if nm.palw:
        f.append('a sprite colour changed in play')
    if ns.nr[7] != speed:
        f.append(('speed not restored', ns.nr[7], speed))
    keep = bytes(oa[r + 2] if oa[r + 1] == MISSILE else 0xFF for r in REC_STARTS)
    if not patch.original and bytes(ns.state[PICS:PICS + 16]) != keep:
        f.append('a missile\'s direction not kept for the next update')
    sites = _sites(patch)
    md = [a for a in _diffs(oa, pa, hwaddr.SCREEN) if not 0 < (sp0 - a) & 0xFFFF <= MAX_CLEARANCE and a not in sites]
    A0, A1 = hwaddr.ATTR, hwaddr.ATTR + hwaddr.ATTR_SIZE
    info['cells'] = sum(1 for a in md if A0 <= a < A1)
    if md:
        f.append(('memory or screen differs', len(md), ['%04X' % a for a in md[:4]]))
    bad = [q for q in set(want) | set(got) if want.get(q) != got.get(q)]
    cbad = sum(1 for q in bad if q in want and q in got)
    if cbad:
        f.append(('a figure\'s colour is not its kind\'s fixed colour', cbad, len(bad)))
    if len(bad) > cbad:
        f.append(('sprite pixels differ from the figures (shape, outline or place)', len(bad) - cbad, len(want)))
    if speed == 0 and not T_LOW <= t_new - t_old <= T_HIGH:
        f.append((TIME_FAIL, int(t_new - t_old), len(figs)))
    if real:                                    # the original itself, figures and all, on through the two shifters
        s1 = machine(_rw(), mem, list(R), 'o', copy=True)
        s1.registers[25] = 0
        mid = [None]

        def at_end(r):
            if r[24] == AFTER and r[12] == sp0 and mid[0] is None:
                mid[0] = r[25], bytes(s1.memory[hwaddr.SCREEN:A1])
            return r[24] == PASS_END and r[12] == sp0
        if not _run(s1, at_end) or not _run(sp, lambda r: r[24] == PASS_END and r[12] == sp0):
            return f + ['the update\'s last part did not end'], {}, info
        info['real'] = True
        info['orig_cells'] = {a - A0 for a in range(A0, A1) if mid[0][1][a - hwaddr.SCREEN] != oa[a]}
        if abs(mid[0][0] - (ro[25] - R[25] + t_fig)) > 100 * max(1, len(figs)):   # not-address: T a figure
            f.append(('the drawers\' times do not add up to the original\'s update', mid[0][0], ro[25] - R[25] + t_fig))
        a1, a2 = list(s1.registers), list(sp.registers)
        diff = [k for k in CMP + [24] if a1[k] != a2[k]]
        if diff:
            f.append(('registers differ after the shifters', diff, [a1[k] for k in diff], [a2[k] for k in diff]))
        md = [a for a in _diffs(bytes(s1.memory), bytes(sp.memory), A1) if not 0 < (sp0 - a) & 0xFFFF <= MAX_CLEARANCE and a not in sites]
        if [a for a in md if a not in OPERANDS]:
            f.append(('memory differs after the shifters', len(md), ['%04X' % a for a in md[:6]]))
    was2 = {r: oa[r + 1] for r in REC_STARTS}
    return f, was2, info


# What only the drawers left out write: the operands they save SP in, and the aircraft's three saved colour cells.
OPERANDS = {S('local.drawer.%s' % n) + i for n in ('sp_a', 'sp_b', 'sp_c', 'sp_d', 'sp_e', 'sp_f', 'cells') for i in (0, 1)}
OPERANDS |= {S('local.drawer.saved') + i for i in range(3)}


def clear_event(patch, mem, R, ns, alt, speed=0):
    """The screen clear's entry, original and patched, to its first PUSH part. -> failures."""
    from .simpool import machine
    f = []
    so = machine(_rw(), mem, list(R), 'o', copy=True)
    sp = machine(_rw(), patched_mem(patch, mem, alt), list(R), 'p', copy=True)
    ns.nr[7] = speed
    nm = _Nm(sp, ns, alt, speed=speed, t_line=228, lines=311)
    nm.attrs, nm.pattern, nm.nr = ns.attrs, ns.pattern, ns.nr
    end = lambda r: r[24] == CLEAR_BODY
    if not _run(so, end) or not _run(sp, end):
        return ['the clear did not reach its body']
    diff = [k for k in list(hooklib.CMP_R) + [24] if so.registers[k] != sp.registers[k]]
    if diff:
        f.append(('registers differ', diff))
    if nm.mapped or nm.badmap or ns.nr[7] != speed:
        f.append('state page left mapped or speed not restored')
    sites = _sites(patch)
    md = [a for a in _diffs(bytes(so.memory), bytes(sp.memory), hwaddr.SCREEN)
          if not 0 < (R[12] - a) & 0xFFFF <= MAX_CLEARANCE and a not in sites]
    if md:
        f.append(('memory differs', len(md), ['%04X' % a for a in md[:4]]))
    if shown(ns):
        f.append('sprites left on over the clear')
    return f


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original (C simulator); at every update run the original without its figures and the patched game from the
    same state: registers (R left out, see CMP), memory, screen and colour cells must be equal, the sprites must show the
    figures as the game's own drawers make them, the time must stay the original's. -> (Counter, examples[, states])."""
    from . import rzx as RZ
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt, ns, shapes = alt_of(patch), Ns(patch), Shapes()
    states, hits = [], collections.Counter()
    st = {'frame': 0, 'was': {}, 'lo': 10 ** 9, 'hi': -10 ** 9, 'sum': 0, 'seen': set(), 'same': set(), 'kinds': set()}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def on_pc(pc, sim):
        hits[pc] += 1
        if pc in INTERIORS:
            return
        R, mem = list(sim.registers), flat64(sim.memory)
        if pc == CLEAR:
            c['clears'] += 1
            if collect and c['collected clears'] < collect:
                c['collected clears'] += 1
                states.append(('clear', R, bytes(mem), ns.copy(), {}))
            fl = clear_event(patch, mem, R, ns, alt)
        else:
            c['updates'] += 1
            before = ns.copy() if collect else None
            was = st['was']
            fl, st['was'], info = update_event(patch, mem, R, ns, alt, shapes, was, c, real=c['updates'] % REAL_EVERY == 1)
            if info:
                n = info['figs']
                c['figures'] += n
                c['sprite pixels compared'] += info['pixels']
                c['most sprites'] = max(c['most sprites'], info['sprites'])
                c['updates run whole against the original'] += int(info.get('real', False))
                d = info['t_new'] - info['t_old']
                st['lo'], st['hi'], st['sum'] = min(st['lo'], d), max(st['hi'], d), st['sum'] + d
                st['same'] |= info['same']
                c['visible colour cells checked'] += len({(y >> 3) * 32 + (x >> 3) for x, y in info['want']})
                c['visible colour cells holding a figure colour'] += info['cells']
                c['visible colour cells the original paints'] += len(info.get('orig_cells', ()))
                if collect and n and c['collected updates'] < 8 * collect and n > c['collected figures most']:
                    c['collected updates'] += 1
                    c['collected figures most'] = n
                    states.append(('view', R, bytes(mem), before, was))
        for k in fl:
            fail('%s: %s' % ('clear' if pc == CLEAR else 'update', k[0] if isinstance(k, tuple) else k), k[1:] if isinstance(k, tuple) else ())

    def frame_end(sim):
        st['frame'] += 1
    fc, err = RZ.trace(rzx_path, PCS, on_pc, stop=stop, on_frame_end=frame_end)
    if err:
        c['replay stopped: %s!' % err] += 1
    for a, b in INTERIORS.items():
        if b != JUMP and hits[a]:               # both sites are one instruction (or two) no jump enters
            if not (b == CLEAR and hits[a] <= hits[CLEAR]):
                c['jump into a patched instruction (%X)!' % a] += 1
    c['frames'] = fc
    if c['updates']:
        c['update T over the original: mean'] = int(st['sum'] / c['updates'])
        c['update T over the original: least'] = int(st['lo'])
        c['update T over the original: most'] = int(st['hi'])
    c['shifted pictures equal to the game\'s'] = len(st['same'])
    ex2 = dict(ex)
    if progress:
        progress(fc, c)
    return (c, ex2, states) if collect else (c, ex2)


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

def one_record(mem, t, p, x, y, slot=0x18):
    """A state at the view's CALL whose object list is one record: type t, picture p, at (x, y), as the shifters leave it."""
    m = bytearray(mem)
    rec = RECORDS + 2
    m[FIRST], m[LIST_END] = rec & 255, rec - 1 & 255
    m[rec:rec + 7] = bytes([y, t, p, 0, x, 0, x])
    if t == CAR:
        g = m[CAR_PICS + 2 * p] | m[CAR_PICS + 2 * p + 1] << 8
        m[CAR_BUF:CAR_BUF + 108] = m[g:g + 108]             # not-address: 18 rows of 6 bytes
        m[CAR_DRAWN], m[rec + 2] = p, (p + 1) % 8           # the record already holds the next heading
        m[rec + 4] = m[rec + 6] = x & 0xFC                  # the car buffer unshifted
    elif t == MISSILE:
        m = bytearray(_call(m, PREPARE, SHIFTED_END).memory)
        m[rec + 2] = (p + 1) % 16                           # as above, the next direction
    m[S('local.object.current')], m[S('local.object.current') + 1] = rec & 255, rec >> 8
    return m, rec


def picture_cases(patch, state, every=1):
    """Every picture of CENSUS alone in the list, at places over the view and across its edges, at the four speeds."""
    c = collections.Counter()
    _kind, R, mem, _ns, _was = state
    alt, shapes = alt_of(patch), Shapes()
    places = ((40, 40), (61, 57), (10, 78), (118, 250), (83, 5), (20, 66))
    n = 0
    for t, ps in CENSUS.items():
        for p in ps:
            n += 1
            if n % every:
                continue
            x, y = places[n % len(places)]
            m, rec = one_record(mem, t, p, x, y)
            ns = Ns(patch)
            for i in range(8):                              # sprites of an earlier update to hide
                ns.attrs[i][:] = [100, 100, 0, 0xC0, 0x80]
            ns.state[V_OLD] = 8
            ns.state[PICS + (rec & 255) // 16] = p if t == MISSILE else 0xFF
            c['picture cases'] += 1
            fl, _w, _i = update_event(patch, m, list(R), ns, alt, shapes, {rec: t}, collections.Counter(), speed=n % 4)
            if 72 <= y < 192:                               # cut by the view's end: the time is all, half or none of it
                fl = [k for k in fl if k[0] != TIME_FAIL]
            for k in fl:
                c['picture %02X.%d: %s!' % (t, p, k[0] if isinstance(k, tuple) else k)] += 1
    return c


def setup_case(patch):
    """The start-up code run once: the sprite memory, the palette, the clip window, all sprites off. -> failures."""
    from .simpool import machine
    code, org = patch.stub_extra, patch.syms['setup']
    m = bytearray(65536)
    m[org:org + len(code)] = code
    pats, pal, clip, last, f = patch.extra_banks[PAT_BANK], [], [], {}, []
    sim = machine(_rw(), m, None, 'x', copy=True)
    nm = hooklib.NextModel(sim)
    base = nm.nextreg

    def nextreg(reg, v):
        if reg == 0x50 and v != 0xFF:                       # not-address: NextReg 0x50, MMU slot 0
            k = v - 2 * PAT_BANK
            sim.memory[0:0x2000] = pats[k * 0x2000:(k + 1) * 0x2000]
        elif reg == 0x41:
            pal.append(v)
        elif reg == 0x19:
            clip.append(v)
        last[reg] = v
        base(reg, v)
    from . import z80n
    z80n.install(sim, nextreg)
    nm.attrs = [[0, 0, 0, 0xC0, 0] for _ in range(128)]
    r = sim.registers
    r[12], r[24] = 0xBFF0, org                              # not-address: a stack for the case
    if not _run(sim, lambda q: q[24] == 0, 2000000):        # not-address: instruction budget
        return ['the start-up code does not return']
    if bytes(nm.pattern) != bytes(pats):
        f.append('the sprite memory is not the pattern bank')
    if bytes(pal) != patch.pal:
        f.append('the sprite palette is not the build\'s')
    if clip != [16, 239, 0, 143] or last.get(0x15) != 1 or last.get(0x50) != 0xFF or any(a[3] & 0x80 for a in nm.attrs):
        f.append('clip window, sprite switch, page or hidden sprites wrong')
    return f


def unit_tests(patch, states, neg=None, every=1):
    """The collected updates again at the four speeds, the clears with sprites shown, every picture alone, the start-up code."""
    c = collections.Counter()
    alt = alt_of(patch)
    views = [s for s in states if s[0] == 'view']
    for _k, R, mem, ns0, was in views:
        shapes = Shapes()
        for speed in hooklib.CLOCKS:
            fl, _w, _i = update_event(patch, bytearray(mem), R, ns0.copy(), alt, shapes, was, collections.Counter(), speed=speed)
            c['cases'] += 1
            for k in fl:
                c['update at speed %d: %s!' % (speed, k[0] if isinstance(k, tuple) else k)] += 1

    def run(pc, st, speed):
        _k, R, mem, ns0, _w = st
        ns, R = ns0.copy(), list(R)
        R[24] = pc
        for i in range(16):
            ns.attrs[i][:] = [100, 100, 0, 0xC0, 0x80]
        ns.state[V_OLD] = 16
        fl = clear_event(patch, bytearray(mem), R, ns, alt, speed)
        return [k[0] if isinstance(k, tuple) else k for k in fl], [i for i, a in enumerate(ns.attrs) if a[3] & 0x80]
    h = hooklib.hide_cases([s for s in states if s[0] == 'clear'] or views[:1], {CLEAR: 'clear'}, run)
    c.update(h)
    c['hide cases'] = sum(v for k, v in h.items() if k.endswith(' ok') or k.endswith(' FAIL!'))
    if views:
        c.update(picture_cases(patch, views[0], every))
    for k in setup_case(patch):
        c[k + '!'] += 1
    return c


def _pieces(data):
    """(place of a picture's head, place of each of its pieces) of a state page."""
    for a in sorted({data[IMG_LO + i] | data[IMG_HI + i] << 8 for i in range(1, 256)} - {0}):
        yield a, [a + 4 + 4 * k for k in range(data[a])]


def _never_shown(data, tables):
    for _a, ps in _pieces(data):
        for q in ps:
            data[q + 2] &= 0x7F                             # not-address: attribute 3 bit 7, visible
    return data, tables


def _other_colour(data, tables):
    for a, _ps in _pieces(data):
        data[a + 2] ^= 0x10                                 # not-address: the next kind's palette offset
    return data, tables


def _no_burn(data, tables):
    tables[0x300:0x400] = b'\x02' * 256                     # not-address: the T_BURN page
    return data, tables


def _diagonal(ink, msk, outline=True, shadow=False):
    d = solid(ink, msk, outline, shadow)
    for x, y in [q for q, v in d.items() if v != 3]:
        for dx, dy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            d.setdefault((x + dx, y + dy), 3)
    return d


def _two_pixels(ink, msk, outline=True, shadow=False):
    d = solid(ink, msk, outline, shadow)
    for x, y in [q for q, v in d.items() if v == 3]:
        for dx in (-1, 1):
            d.setdefault((x + dx, y), 3)
    return d


def _holes_filled(ink, msk, outline=True, shadow=False):
    d = solid(ink, msk, outline, shadow)
    for y in {b for _a, b in d}:
        row = [a for a, b in d if b == y]
        for x in range(min(row), max(row)):
            d.setdefault((x, y), 2)
    return d


NEGATIVES = ('sprites never shown', 'figure in another kind\'s colour', 'the drawers\' time not given back',
             'left-over sprites not hidden', 'car in its next heading', 'missile direction not kept', 'speed left at 28 MHz',
             'R not handed back at the clear', 'diagonal outline pixel', '2-px outline', 'mask hole filled', 'sprites left on over the screen clear')


def negative_patches(patch):
    def rom(old, new):
        code = patch.prof['hooks']['rom']
        code = bytes.fromhex(code)
        if code.count(old) != 1:
            raise ValueError('negative control: %s found %d times' % (old.hex(), code.count(old)))
        return code.replace(old, new)
    drawn = CAR_DRAWN.to_bytes(2, 'little')
    nxt = (RECORDS + 4).to_bytes(2, 'little')
    make = {'sprites never shown': lambda: Patch(break_page=_never_shown),
            'figure in another kind\'s colour': lambda: Patch(break_page=_other_colour),
            'the drawers\' time not given back': lambda: Patch(break_page=_no_burn),
            'left-over sprites not hidden': lambda: Patch(rom_code=rom(b'\x3A\x06\x00\x91', b'\x3A\x06\x00\xAF')),
            'car in its next heading': lambda: Patch(rom_code=rom(b'\x3A' + drawn, b'\x3A' + nxt)),
            'missile direction not kept': lambda: Patch(rom_code=rom(b'\x3E\xFF\x20\x01\x7E', b'\x3E\xFF\x18\x01\x7E')),
            'speed left at 28 MHz': lambda: Patch(rom_code=rom(b'\xED\x92\x07', b'\x00\x00\x00')),
            'R not handed back at the clear': lambda: Patch(rom_code=rom(b'\xD6\x07\xAC', b'\xD6\x06\xAC')),
            'diagonal outline pixel': lambda: Patch(solidf=_diagonal), '2-px outline': lambda: Patch(solidf=_two_pixels),
            'mask hole filled': lambda: Patch(solidf=_holes_filled),
            'sprites left on over the screen clear': lambda: Patch(clear=False)}
    return [(n, make[n]()) for n in NEGATIVES]


def _applied(p, z80):
    from . import z80tonex as zt
    p.apply(zt.Z80Snapshot(z80))
    return p


def boot_check(nex, z80, patch=None):
    """Boot the .nex through the stub, the tail, the front end (no key: its wait runs out) and the game's first copy, with and
    without NEXLOAD: every register and every RAM byte 0x4000-0xFFFF is the start state's own there (patched sites included),
    the front end's and the tail's bytes too. Then the front end alone: any key ends its wait."""
    import copy
    from . import z80tonex as zt, nextboot
    from .simpool import machine
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(z80)
        under = flat_of(s)[FRONT - BANK_N:FRONT - BANK_N + len(FRONT_CODE)]
        p = copy.deepcopy(patch)
        p.apply(s)
        try:
            st = nextboot.boot(nex, COPIED, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game start', str(e)[:120]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda h, l: R[h] * 256 + R[l]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11), "BC'": w(18, 19),
               "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26]}
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1}
        bad += [(nexload, 'register at the game start', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = bytearray(flat_of(s))
        ram[FRONT - BANK_N:FRONT - BANK_N + len(FRONT_CODE)] = under
        diffs = [a for a in range(hwaddr.SCREEN, 0x10000) if mem[a] != ram[a - hwaddr.SCREEN]]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
        if p.hooks and any(st['pages'].get(2 * PAT_BANK + k, b'') != p.extra_banks[PAT_BANK][k * 0x2000:(k + 1) * 0x2000] for k in (0, 1)):
            bad.append((nexload, 'the pattern bank is not in place'))
        if p.hooks and bytes(st['pages'][STATE][:len(p.hook_page_data)]) != p.hook_page_data:
            bad.append((nexload, 'the state page is not in place'))
    m = bytearray(hwaddr.SCREEN) + bytearray(flat_of(s))
    for key in (0xFF, 0xFE, 0xEF, 0xBF):                    # nothing, two keys, the EAR line alone
        sim = machine(_rw(), m, None, 'x', copy=True)

        class Keys:
            def read_port(self, regs, port):
                return key

            def write_port(self, regs, port, value, *x):
                pass
        sim.set_tracer(Keys())
        sim.registers[24] = FRONT
        if _run(sim, lambda r: r[24] == COPY, 2000) != (key in (0xFE, 0xEF)):               # not-address: instructions
            bad.append(('the front end is wrong for port value', key))
    return bad


def rom_paths(a, out, name, runtime, say):
    """The generic check of every ROM byte the game uses in the recordings, and of the start-up tail, against the start state
    (nextboot.rom_paths; the file to process stands in BASIC, a place no build boots to). -> passed"""
    import glob
    from . import nextboot
    nexes = sorted(glob.glob(os.path.join(glob.escape(out), glob.escape(name) + '*.nex')))
    res = nextboot.rom_paths(nexes, list(a.rzx), stop=getattr(a, 'quick', None), z80=runtime)
    status, why, cov = runchecks.rom_paths(res, list(a.rzx), nexes)
    runchecks.add(runchecks.RUN, 'rom_paths', status, why, coverage=cov)
    say('ROM paths : ROM model %s: %s' % (nextboot.rom_model(), status))
    for n in nexes:
        for x in res[n][1]:
            say('            ' + x)
    return status == 'pass'


VIS_METHOD = ('at every update of the replay: the colour cells of the converted build after the update against the original '
              'run without its figures (any difference would be a figure\'s colour on the screen); cells checked = the cells '
              'each update\'s sprites show in; original = the cells the whole original paints for a figure, every %dth update' % REAL_EVERY)
VIS_ZERO = ('the figure drawers write pixels only: each figure takes the colours of the ground cells it crosses; the supply '
            'aircraft alone paints three cells (0xB1A5) and did not fly in the frames replayed')


def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    from skoolkit.snapshot import Snapshot
    say('Game      : %s' % name)
    say('Engine    : %s (car, shots, enemies, aircraft -> 4-bit sprites in one fixed colour a kind with a 1-pixel outline; ground, emplacements, explosions, HUD on the ULA)' % ENGINE)
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    ok = True
    if Snapshot.get(z80).pc < hwaddr.SCREEN:
        start = os.path.join(out, name + '_start.z80')
        f, diff, other = start_state(z80, start)
        ok = not diff and not other
        say('Start     : the loader (BASIC at PAUSE) run to the game start 0x%04X in frame %d, %d bytes of the loading picture changed; the '
            'front end (a key, or 3 seconds, over that picture) and the game\'s first copy give the game\'s own state at 0x%04X: %s -> %s '
            '(no 128K BASIC on the Next)' % (START, f, diff, COPIED, 'yes' if not other else 'NO %s' % other[:6], os.path.basename(start)))
        z80 = start
    plain = os.path.join(out, name + '.nex')
    pp = PlainPatch()
    zt.convert(z80, plain, TAIL, True, quiet=True, patch=pp)
    bad = boot_check(plain, z80, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, TAIL, True, quiet=True, patch=patch)
    bad2 = boot_check(spr, z80, patch)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    ok = ok and not bad and not bad2
    toggles, options = {}, []
    for mod, suffix, kw in ((seethrough, 'original', {'original': True}),):
        f = os.path.join(out, '%s_%s.nex' % (name, suffix))
        p = Patch(**kw)
        zt.convert(z80, f, TAIL, True, quiet=True, patch=p)
        bad3 = boot_check(f, z80, p)
        same = os.path.getsize(f) == os.path.getsize(spr)
        ok = ok and not bad3 and same
        say('Toggle    : "%s"  %s  %s  boot %s' % (mod.MENU, os.path.basename(f), md5(f), 'OK' if not bad3 and same else 'MISMATCH %s' % str(bad3[:3])[:200]))
        toggles.update(mod.toggle(os.path.basename(f)))
        options.append((mod.MENU, p))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump(dict(default=os.path.basename(spr), plain=os.path.basename(plain), colours={}, toggles=toggles, other=[]), f, indent=1)
    outcomes = {}
    quick = getattr(a, 'quick', None)
    for r in list(a.rzx or []):
        cc, ex, states = verify(patch, r, stop=quick, collect=2)
        fails = {k: v for k, v in cc.items() if k.endswith('!')}
        ok = ok and not fails and cc['updates'] > 0
        say('Verify    : %s  %d frames; updates %d, figures %d, clears %d; %d sprite pixels compared; most sprites %d -> %s' % (
            os.path.basename(r), cc['frames'], cc['updates'], cc['figures'], cc['clears'], cc['sprite pixels compared'], cc['most sprites'],
            'IDENTICAL' if not fails and cc['updates'] else 'FAILED %s' % (fails or 'no update reached')))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:200]))
        say('            update time over the original: mean %d T, least %d, most %d (an update takes two frames of 70908 T); %d updates run '
            'whole against the original' % (cc['update T over the original: mean'], cc['update T over the original: least'],
                                            cc['update T over the original: most'], cc['updates run whole against the original']))
        say('            shifted pictures equal to the game\'s: %d of %d; draws from a shift buffer that held another picture: %d; '
            'missiles before their first shift: %d' % (
                cc['shifted pictures equal to the game\'s'], len(SHIFT),
                cc['draws from a shift buffer that holds another picture (the build shows the right one)'],
                cc['missiles before their first shift (the game draws an old buffer, the build nothing)']))
        vis = (cc['visible colour cells checked'], cc['visible colour cells holding a figure colour'], cc['visible colour cells the original paints'])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, vis[0], vis[1], vis[2], '' if vis[2] else VIS_ZERO)
        ok = ok and vc.get('status') != 'fail'
        say('Visible   : method %s; cells checked %d; still a figure colour %d; original %d (%s)' % (
            VIS_METHOD, vis[0], vis[1], vis[2], VIS_ZERO if not vis[2] else 'figure-coloured cells'))
        u = unit_tests(patch, states)
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = ok and not uf and u['cases'] > 0
        say('Unit      : %d cases (collected updates x 4 speeds), %d hide cases, %d picture cases (every picture alone) -> %s' % (
            u['cases'], u['hide cases'], u['picture cases'], 'PASS' if not uf else 'FAIL %s' % str(uf)[:400]))
        for menu, p in options:
            co, _ = verify(_applied(p, z80), r, stop=min(quick or 1500, 1500))
            cf = {k: v for k, v in co.items() if k.endswith('!')}
            ok = ok and not cf and co['updates'] > 0
            say('Option    : %s: %d frames, %d updates, %d sprite pixels -> %s' % (
                menu, co['frames'], co['updates'], co['sprite pixels compared'], 'IDENTICAL' if not cf else 'FAILED %s' % cf))
        for n, p in negative_patches(patch):
            _applied(p, z80)
            nc, _ = verify(p, r, stop=min(quick or 1100, 1100))
            k = sum(v for kk, v in nc.items() if kk.endswith('!'))
            k += sum(v for kk, v in unit_tests(p, states[:3], every=5).items() if kk.endswith('!'))
            got = bool(k) if nc['updates'] else None
            outcomes[n] = True if outcomes.get(n) or got else got if outcomes.get(n) is None else outcomes[n]
            say('Negative  : %s: %d failures -> %s' % (n, k, 'caught' if k else 'MISSED' if outcomes[n] is not None else 'never reached'))
    if a.rzx:
        runchecks.negatives(runchecks.RUN, outcomes)
        ok = rom_paths(a, out, name, z80, say) and ok
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    ok = ok and all(outcomes.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
