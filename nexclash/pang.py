"""Pang (Ocean, 1990, 128K) - engine 'pang': balls, players, ropes, shots, items and the aeroplane as hardware sprites. Facts and
decisions: games/pang.md; hooks: asm/pang_hooks.asm; places: docs/sites/pang.json (no address stands here); cards
patch.scratch-redirect, patch.display-atomic-switch.

The game draws each picture whole into the screen that is not shown, then flips. The build's plotters read a line table whose every
line is a place in the ROM, so the figures are drawn in full, in their own time, onto nothing; hooks note each one, and right after
the flip that shows the picture they were drawn for they become sprites. The ropes live in the compiled picture itself, one pass
later, and so do their sprites. The pictures come from the user's file: the game's own lines in one fixed colour a figure kind, the
body between them, a black outline of one pixel.

verify() replays the recording twice, on the original and on the patched game. At every hook the original's code and the build's run
from the same state: registers (R too) and memory must be equal at the place where they meet. At every flip, text, step of the wipe
and drawing of the aeroplane the sprite layer must be the one the model draws from the ORIGINAL's own calls and picture bytes, and the
build's screen with it must show the original's picture, pixel for pixel; the colour cells must be equal.
"""
import collections
import copy
import hashlib
import json
import os
import random
import zlib

from . import esxsim, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, visiblecheck
from . import pang_music as pm, pang_painted as pp, recolour as rc

NAME = 'pang'
T = sitetable.load(NAME)
S = T.site
BANK, SCREEN, ATTR = hwaddr.BANK_SIZE, hwaddr.SCREEN, hwaddr.ATTR
COPIER = S('copier.entry')
FLIP, CLEAR, WIPE, STEP, STAGE, PLANE = (S('local.flip.store'), S('screen.clear'), S('local.wipe.start'), S('local.wipe.next'),
                                         S('local.stage.start'), S('local.plane.start'))
TEXTS = tuple(S('local.text.' + n) for n in ('ready', 'time.n1', 'time.n2', 'over.n1', 'over.n2'))
TEXT, COLOURS_OF_WIPE, SETUP, DRAWER = S('local.text.print'), S('local.wipe.colours'), S('local.stage.setup'), S('plotter.write')
NEXT_STEP, WIPED, PLANE_DRAW, PLANE_END = S('local.wipe.step'), S('local.wipe.exit'), S('local.plane.draw'), S('local.plane.exit')
CALL, CALLED = S('local.ball.call'), S('local.ball.call') + 3
BALL_GO, BALL_LINE, BALL_X = S('local.ball.go'), S('local.ball.line'), S('local.ball.x')
HANDLER, OVER, STAGE_NO = S('local.stage.handler'), S('local.stage.over'), S('local.stage.number')
JUMPS = tuple(S('local.ball.jump.n%d' % k) for k in range(4))
DRAWS = tuple(S('local.ball.draw.n%d' % k) for k in range(4))
FIGS = (S('local.player.draw'), S('local.item.draw'))
COLUMN, SHOT, ROPES, SHOTS, CELLS = S('local.figure.column'), S('local.line.shot'), S('local.ropes'), S('local.shots'), S('map.cells')
PLANE_X, PLANE_Y = S('local.plane.x'), S('local.plane.y')
LINES = tuple(S('local.line.' + n) for n in ('ball', 'item', 'shot', 'player'))
BALLS, PLAYERS, ITEMS, TAGS, PLANE_PIC = (S('local.gfx.' + n) for n in ('balls', 'players', 'items', 'tags', 'plane'))
TAIL = S('start.tail')
TAIL_N = 128                                         # not-address: bytes the start-up tail may use
STORES = tuple(S('local.rope.store.n%d' % k) for k in range(1, 9)) + tuple(S('local.plane.store.n%d' % k) for k in (1, 2, 3))
SIZES = ((8, 2), (15, 3), (23, 4), (39, 6))          # not-address: lines, bytes a line of a ball's shifted picture
PLAYER_N, SMALL_N = 144, 48                          # not-address: bytes of a picture
ROM_ORG, DEADPTR, DEADTAB, DEADLINE = 0x2800, 0x38FE, 0x3900, 0x0020     # not-address: places in the ROM copy (asm)
REGS = DEADPTR - 32                                  # not-address: the start-up registers' place
STATE, PAT_BANK, SLOT3 = 21, 20, 11                  # not-address: pages and a bank (asm STATE, PATPAGE, SLOT3)
ALT_PAGE, ALT_BANK = 24, 12                          # not-address: the ROM copy's pages, their bank
PICS, TILES, V_PTR, V_SPD, V_LAST, V_FULL = 0x0600, 0x0800, 0x0120, 0x0125, 0x012B, 0x013D       # not-address: places in the hooks' page (asm)
P_PLAYER, P_TAG, P_ITEM, P_SHOT, P_ROPE2, P_ROPE1, P_PLANE = 4, 36, 40, 56, 57, 58, 59
KINDS = ('player_1', 'player_2', 'ball_1', 'ball_2', 'ball_3', 'ball_4', 'rope', 'shot', 'item', 'plane')      # the palette offsets
INK, INSIDE, RING = 1, 2, 3                          # the pattern values; 4-15 paint
PAL_N = 16                                           # not-address: colours a palette offset has
LOOK = {'player_1': (0xB6, 0), 'player_2': (0x1F, 0), 'rope': (0xFF, 0), 'shot': (0xFF, 0), 'item': (0x1C, 0), 'plane': (0xFF, 0)}
LOOK.update({'ball_%d' % k: (0xFF, 0) for k in (1, 2, 3, 4)})                       # RRRGGGBB: lines, body
YELLOW = {'ball_%d' % k: (0xFC, 0) for k in (1, 2, 3, 4)}                           # the options: colours the original never shows
MAGENTA = {'ball_%d' % k: (0xFF, 0xE7) for k in (1, 2, 3, 4)}
BALLS_MENU = (('Balls yellow', '_yellow.nex', 'bright yellow balls, black inside'),
              ('Balls magenta', '_magenta.nex', 'bright magenta balls with a white rim and shine'))
X0, X1, Y0, Y1 = 8, 248, 8, 152                      # not-address: the game's window
CMP = hooklib.CMP_R                                  # every register, R included: the game takes random numbers from it
SETTLE = 10                                          # not-address: instructions run on past a note before the registers are compared
DEAD = 32                                            # not-address: dead stack below SP
SHOWN = 8                                            # not-address: bit of the paging port: page 7 is shown
FRAME_T, LINE_T, TOP = 70908, 228, 63                # not-address: a 128K frame, a line, the lines above the picture
SAY, MOUTH, SUMS, RIDE, TELL = (S('local.' + n) for n in ('title.say', 'title.mouth', 'bonus.print', 'ending.pass', 'ending.tell'))
OUT = {SAY, MOUTH, SUMS, RIDE, TELL}                 # sites of the painted build only: the pages outside the stages
CLEARED = {0x45: pp.TITLE, 0x33: pp.ENDING}          # not-address: the colours a page's screen is cleared with; 0x0E: map or bonus page
TUNE_CALL, TUNE_LOOK, TUNE_LOUD = (S('local.sound.' + n) for n in ('call', 'look', 'loud'))      # sites of "Atari ST music" only; the last in page 3
MUSIC_BANKS = 41, 42, 43                             # its player, tunes and three of its rings
COLOURS = os.path.join(rc.HERE, 'docs', 'profiles', NAME + '_colours.json')
RECOLOUR = dict(game=NAME, output='sprites', colours=COLOURS, clear=True, note='the figures\' patterns: key kind:picture:line:byte',
                roles=dict(banks=(PAT_BANK,), body=INK, inside=INSIDE, outline=RING, bare={'rope': 'pieces of one line: open above and below'}))
scenery_map = scenerypaint.ula_map
VIS_METHOD = ('the colour cells of the shown screen at every flip, text, step of the wipe and drawing of the aeroplane: the build\'s '
              'against the original\'s')
VIS_ZERO = ('no figure of this game writes a colour: a stage has one ink and one paper for its whole picture and the plotters write '
            'pixels only')


# The tapes (game notes, "Stages without the tape"): five blocks of stages, one for twelve stages, that the game loads to 0xC600 of
# bank 4 behind two prompts. The build keeps all five in the Next's memory and the start copies them from there.
STAGE_BANK = 16                                      # not-address: the first of the four banks that hold the stage blocks
STAGE_AT = ((16, 0), (17, 0), (18, 0), (19, 0), (16, 1))      # not-address: bank and half of block 1 to 5
STAGE_LEN = (7690, 10433, 9069, 9507, 3070)          # not-address: the lengths in the game's own table at 0xC107 of bank 4
TAPE_ASK, TAPE_CALL, TAPE_ASKED, REWIND = S('local.tape.ask'), S('local.tape.call'), S('local.tape.asked'), S('local.tape.rewind')
PACK_PATH = 'C:/GAMES/PANG.NXB'                      # the verifier's
TAPE_WAS = {TAPE_ASK: 'd901', TAPE_CALL: 'dd2100c6cd728bda95c001ebc011c250cd7971cd6b62d28cc0c360c001cfc011c250cd79',
            REWIND: 'd4066e'}                           # the original bytes, as far as the feeder writes over them


def feeder():
    """[(address, original bytes, new bytes)]: the start without its tape. In: A the block's number, DE its length. Slots 0 and 1
    (the ROM, interrupts off here) show the block, LDIR takes it to 0xC600, then the ROM is back. The two prompts of a load and the
    one to rewind before a new game go."""
    skip = lambda a, to: bytes((0x18, to - a - 2))
    page = 2 * STAGE_BANK
    code = bytes((0x87, 0xFE, 10, 0x20, 2, 0x3E, 3, 0xC6, page - 2,                              # A = the page of block A
                  0xED, 0x92, 0x50, 0x3C, 0xED, 0x92, 0x51,                                      # NEXTREG 0x50,A / 0x51,A+1
                  0x42, 0x4B, 0x21, 0, 0, 0x11, 0x00, 0xC6, 0xED, 0xB0,                          # LDIR to 0xC600
                  0xED, 0x91, 0x50, 0xFF, 0xED, 0x91, 0x51, 0xFF))                               # the ROM again
    code += skip(TAPE_CALL + len(code), TAPE_ASKED)
    new = {TAPE_ASK: skip(TAPE_ASK, TAPE_CALL - 14), TAPE_CALL: code, REWIND: bytes(3)}
    return [(a, bytes.fromhex(TAPE_WAS[a]), b) for a, b in new.items()]


def stage_banks(tape):
    """{bank: 16K} with the five stage blocks of a Pang tape, a .tap or a .tzx (its file). They are the last five data blocks: a flag
    byte (0xFF, or the block's number on the original tape), the bytes, a checksum."""
    from . import tapeset
    raw = open(tape, 'rb').read()
    bl = [b for b in tapeset.data_blocks(raw, 'tzx' if raw[:7] == b'ZXTape!' else 'tap')][-5:]
    if [len(b) - 2 for b in bl] != list(STAGE_LEN):
        raise ValueError('%s does not end with the five stage blocks of Pang' % os.path.basename(tape))
    out = {STAGE_BANK + k: bytearray(BANK) for k in range(4)}
    for (bank, half), b in zip(STAGE_AT, bl):
        out[bank][half * BANK // 2:half * BANK // 2 + len(b) - 2] = b[1:-1]
    return {k: bytes(v) for k, v in out.items()}


def fed_start(z80, places=None):
    """The start state (.z80 bytes of the loaded game, nexclash/tapestart.py) with the feeder in place of the tape."""
    import tempfile
    from skoolkit.snapshot import Snapshot
    s = Snapshot.get(str(z80))
    for a, old, new in places or feeder():
        bank = s.memory.banks[4 if a >= 3 * BANK else 2 if a >= 2 * BANK else 5]
        o = a % BANK
        if bytes(bank[o:o + len(old)]) == new[:len(old)]:
            continue
        if bytes(bank[o:o + len(old)]) != old:
            raise ValueError('not the tape routine of Pang at %04X' % a)
        bank[o:o + len(new)] = list(new)
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, 's.z80')
        s.write(p)
        with open(p, 'rb') as f:
            return f.read()


def delivery_tests(start, tape, neg=True):
    """docs/ENGINE_CONTRACT.md delivery_tests: the fed start and the stage banks alone (the fix off) load every block of stages without
    a tape. For each first stage 0, 12, 24, 36 and 48 the game's own loader (0xC04F) runs on the fed start, and on the start as the tape
    left it with the tape routine answered from the tape's block and fire held: the same memory at its return but for the feeder's own
    bytes and the dead stack, the ROM back in slots 0 and 1, no ROM code and no tape routine reached. A block already in memory loads
    nothing. Negative controls: a feeder one page off, and the start without it. start: the state the tape left (.z80).
    -> Counter, ! = failure"""
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import PC, SP, A, F, D, E, IXh, IXl, IFF
    from skoolkit.snapshot import Snapshot
    import tempfile
    blocks, stages, c = [], stage_banks(tape), collections.Counter()
    for (bank, half), n in zip(STAGE_AT, STAGE_LEN):
        blocks.append(stages[bank][half * BANK // 2:][:n])
    own = {a + k for a, _, b in feeder() for k in range(len(b))} | {TAPE_CALL - 13}
    LOAD, STOP, LAST = 0xC04F, 0x5EF0, 0x6FD9        # not-address: the loader, a return address that is not reached, the block in memory
    TOP_SP, INTO = 0x5EFE, 0xC600                    # not-address: the test's stack, where a block goes

    class Next(hooklib.NextModel):
        def nextreg(self, reg, v):
            if reg in (hwaddr.NR_MMU0, hwaddr.NR_MMU0 + 1):
                k, half = reg - hwaddr.NR_MMU0, BANK // 2
                src = self.low[k * half:][:half] if v == 255 else stages.get(v // 2, bytes(BANK))[(v & 1) * half:][:half]
                self.sim.memory[k * half:(k + 1) * half] = list(src)
            hooklib.NextModel.nextreg(self, reg, v)

    def run(z80, first, fed):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, 's.z80')
            with open(p, 'wb') as f:
                f.write(z80)
            s = Snapshot.get(p)
        mem = list(_rom()) + list(s.memory.banks[5]) + list(s.memory.banks[2]) + list(s.memory.banks[4])
        sim = Simulator(mem)
        R, m = sim.registers, sim.memory
        nx = Next(sim)
        nx.low = bytes(m[:BANK])
        R[SP], R[PC], R[A], R[E], R[IFF] = TOP_SP, LOAD, first, first // 3, 0        # not-address: the table is four bytes a block
        m[TOP_SP], m[TOP_SP + 1] = STOP & 255, STOP >> 8
        for _ in range(400000):
            pc = R[PC]
            if pc == STOP:
                return m, nx
            if pc < BANK:
                return 'ROM', nx
            if pc == 0x8B72:                         # not-address: the tape routine
                if fed:
                    return 'tape', nx
                n = R[D] << 8 | R[E]
                if R[A] != first // 12 + 1 or n != len(blocks[first // 12]):
                    return 'another block', nx
                at = R[IXh] << 8 | R[IXl]
                m[at:at + n] = list(blocks[first // 12])
                R[F] |= 1
                R[PC], R[SP] = m[R[SP]] | m[R[SP] + 1] << 8, R[SP] + 2
            elif pc == 0x7179:                       # not-address: the text routine: the prompts are wiped before the return
                R[PC], R[SP] = m[R[SP]] | m[R[SP] + 1] << 8, R[SP] + 2
            elif pc == 0x626B:                       # not-address: fire is held
                R[F] |= 1
                R[PC], R[SP] = m[R[SP]] | m[R[SP] + 1] << 8, R[SP] + 2
            else:
                sim.run(pc)
        return 'no return', nx

    def same(fed, first):
        a, _ = run(plain, first, False)
        b, nx = run(fed, first, True)
        if isinstance(a, str) or isinstance(b, str):
            return '%s / %s' % (a if isinstance(a, str) else 'loaded', b if isinstance(b, str) else 'loaded')
        bad = [k for k in range(65536) if a[k] != b[k] and k not in own and not 0x5E80 <= k < 0x5F00]      # not-address: the stack
        if bad:
            return 'memory at %04X' % bad[0]
        got = bytes(b[INTO:INTO + len(blocks[first // 12])])
        return None if b[LAST] == first and got == blocks[first // 12] else 'not the block'

    with open(start, 'rb') as f:
        plain = f.read()
    fed = fed_start(start)
    for first in (0, 12, 24, 36, 48):                # not-address: stages
        why = same(fed, first)
        c['block loads%s' % (' differ!: ' + why if why else '')] += 1
    if neg:
        off = fed_start(start, [(a, o, n[:8] + bytes((n[8] + 1,)) + n[9:] if a == TAPE_CALL else n) for a, o, n in feeder()])
        c['controls caught' if same(off, 12) else 'control missed!: a page off'] += 1
        c['controls caught' if same(plain, 12) else 'control missed!: no feeder'] += 1
    return c


def is_pang(snap):
    return T.accepts(snap)


def load_profile():
    return json.load(open(os.path.join(rc.HERE, 'docs', 'profiles', NAME + '.json')))


# ---------------------------------------------------------------------------------------------
# The pictures
# ---------------------------------------------------------------------------------------------

def _peeker(snap):
    """(address, bank at the top) -> byte, from a snapshot's banks."""
    return lambda a, bank=7: snap.banks[5][a - SCREEN] if a < 2 * BANK else snap.banks[2][a - 2 * BANK] if a < 3 * BANK else snap.banks[bank][a - 3 * BANK]


def _w(peek, a, bank=7):
    return peek(a, bank) | peek(a + 1, bank) << 8


def masked(peek, a, h, w, bank=7):
    """A picture of mask and ink bytes in turn -> (ink pixels, pixels the mask clears)."""
    ink, msk = set(), set()
    for y in range(h):
        for x in range(w):
            m, o = peek(a + 2 * (y * w + x), bank), peek(a + 2 * (y * w + x) + 1, bank)
            for b in range(8):
                if o << b & 0x80:
                    ink.add((8 * x + b, y))
                if not m << b & 0x80:
                    msk.add((8 * x + b, y))
    return ink, msk


ROPE_AND = (0x83, 0xC1, 0xC0, 0xC0, 0x81, 0x03, 0x07, 0x07)       # the rope's mask, top to bottom: the ANDs behind the patched stores
ROPE_OR = (0x28, 0x14, 0x0E, 0x1E, 0x3C, 0x78, 0x70, 0x50)        # and the ORs (tests: rope_bytes)
SHOT_ROWS = (0x42, 0xE7, 0xE7, 0x42, 0x42)                        # the shot's five lines, stored whole


def rope_bytes(peek):
    """The game's own AND and OR operands, in front of each store, bottom line first."""
    a = [S('local.rope.store.n%d' % k) for k in range(1, 9)]
    return tuple(peek(x - 3) for x in reversed(a)), tuple(peek(x - 1) for x in reversed(a))


class Picture:
    """One picture: ink, msk (the pixels the game's mask clears), v {(x, y): value}; the place is the plotter's corner."""

    def __init__(self, ink, msk, outline=True, ring=True):
        self.ink, self.msk = frozenset(ink), frozenset(msk)
        body, edge = figoutline.trim(ink, msk)
        self.v = {p: INSIDE for p in body}
        self.v.update({p: INK for p in ink})
        if outline:
            self.v.update({p: RING for p in edge})

    def box(self):
        xs, ys = [x for x, _ in self.v], [y for _, y in self.v]
        return min(xs), min(ys), max(xs), max(ys)


def pictures(peek, outline=True):
    """{(kind, n): (Picture, x, y)}: x, y the corner's place against the note's (8 pixels, the window's corner, not in it)."""
    out = {}
    for k in range(4):
        a = _w(peek, _w(peek, BALLS + 8 * k + 4))
        out['ball_%d' % (k + 1), 0] = Picture(*masked(peek, a, *SIZES[k]), outline=outline)
    for n in range(32):
        out['player', n] = Picture(*masked(peek, PLAYERS + PLAYER_N * n, 24, 3), outline=outline)
    for n in range(4):
        out['tag', n] = Picture(*masked(peek, TAGS + SMALL_N * n, 8, 3), outline=outline)
    for n in range(9):
        out['item', n] = Picture(*masked(peek, ITEMS + SMALL_N * n, 8, 3), outline=outline)
    out['plane', 0] = Picture(*masked(peek, PLANE_PIC, 17, 3, 1), outline=outline)
    ink = {(x, y) for y, b in enumerate(SHOT_ROWS) for x in range(8) if b << x & 0x80}
    p = out['shot', 0] = Picture(ink, ink, outline)
    p.msk = frozenset((x, y) for y in range(5) for x in range(8))
    rows = [(~a & 255, o) for a, o in zip(ROPE_AND, ROPE_OR)]
    ink = {(x, y) for y in range(-16, 32) for x in range(8) if rows[y % 8][1] << x & 0x80}
    msk = {(x, y) for y in range(-16, 32) for x in range(8) if rows[y % 8][0] << x & 0x80} | ink
    long = Picture(ink, msk, outline)
    for n, h in ((2, 16), (1, 8)):
        q = out['rope', n] = copy.copy(long)
        q.ink, q.msk = (frozenset(p for p in s if 0 <= p[1] < h) for s in (long.ink, long.msk))
        q.v = {p: c for p, c in long.v.items() if 0 <= p[1] < h}
    return out


class Layout:
    """The sprite memory's plan: .data the patterns, .page the tables of the hooks' page."""

    def __init__(self, peek, outline=True, cmap=None, paint=None):
        if rope_bytes(peek) != (ROPE_AND, ROPE_OR):
            raise ValueError('another rope')
        self.pics = pictures(peek, outline)
        ent = rc.entries(cmap or {})
        data, tiles, seen = bytearray(), bytearray(), {bytes(128): 255}
        pics = bytearray(8 * 64)
        self.shapes = {}

        def cut(v, x0, y0, cols, rows):
            out = []
            for r in range(rows):
                for c in range(cols):
                    out.append(bytes(v.get((x0 + 16 * c + x, y0 + 16 * r + y), 0) << 4 | v.get((x0 + 16 * c + x + 1, y0 + 16 * r + y), 0)
                                     for y in range(16) for x in range(0, 16, 2)))
            return out

        def add(n, key, pal, dx=8, dy=8):
            q = self.pics[key]
            v = paint.v[key] if paint else self.painted(key, q, ent)
            x0, y0, x1, y1 = q.box()
            cols, rows = (x1 - x0) // 16 + 1, (y1 - y0) // 16 + 1
            shape = frozenset((x - x0, y - y0, c) for (x, y), c in v.items())
            mirror = frozenset((x1 - x, y - y0, c) for (x, y), c in v.items())
            flip = 0
            if shape in self.shapes:
                at = self.shapes[shape]
            elif mirror in self.shapes:
                at, flip = self.shapes[mirror], 8
                x0 -= 16 * cols - 1 - (x1 - x0)
            else:
                at = self.shapes[shape] = len(tiles)
                for t in cut(v, x0, y0, cols, rows):
                    if t not in seen:
                        seen[t] = len(data) // 128
                        data.extend(t)
                    tiles.append(seen[t])
            pics[8 * n:8 * n + 8] = bytes((at, cols, rows, flip, 32 + dx + x0, 32 + dy + y0,
                                          (paint.offset(key) if paint else KINDS.index(pal)) << 4, 0))
        for k in range(4):
            add(k, ('ball_%d' % (k + 1), 0), 'ball_%d' % (k + 1))
        for n in range(32):
            add(P_PLAYER + n, ('player', n), 'player_1')
        for n in range(4):
            add(P_TAG + n, ('tag', n), 'player_%d' % (1 + n // 2))
        for n in range(9):
            add(P_ITEM + n, ('item', n), 'item')
        add(P_SHOT, ('shot', 0), 'shot')
        add(P_ROPE2, ('rope', 2), 'rope', 0, 0)
        add(P_ROPE1, ('rope', 1), 'rope', 0, 0)
        add(P_PLANE, ('plane', 0), 'plane')
        self.used = len(data) // 128
        if self.used > 128 or len(tiles) > 255:
            raise ValueError('%d patterns, %d tiles: the sprite memory holds 128' % (self.used, len(tiles)))
        self.data = bytes(data).ljust(BANK, b'\0')
        page = bytearray(TILES + 256)
        page[PICS:PICS + len(pics)] = pics
        page[TILES:TILES + len(tiles)] = tiles
        self.page = bytes(page)

    @staticmethod
    def painted(key, q, ent):
        """A colour map on a picture: key kind:picture:line:byte -> [check byte, ?, 8 nibbles, see-through mask]."""
        v = dict(q.v)
        if ent:
            for (x, y) in q.v:
                e = ent.get('%s:%d:%d:%d' % (key[0], key[1], y, x // 8)) if x >= 0 and y >= 0 else None
                if e and e[0] == sum(0x80 >> b for b in range(8) if ((x & ~7) + b, y) in q.ink):
                    n = int(e[2][x & 7], 16) if isinstance(e[2], str) else e[2][x & 7]
                    if len(e) > 3 and e[3] & 0x80 >> (x & 7):
                        v.pop((x, y))
                    elif n:
                        v[x, y] = n
        return v


def _gfx(peek):
    d = hashlib.md5()
    for k, q in sorted(pictures(peek).items()):
        d.update(repr((k, sorted(q.ink), sorted(q.msk))).encode())
    return d.hexdigest()


def colour_identity(peek):
    """What a colour map's keys mean and which pictures they belong to (the build leaves the game's graphics as they are)."""
    return dict(schema=1, game=NAME, engine=NAME, keys='kind:picture:line:byte v1', geometry=None, inputs={'graphics': _gfx(peek)})


def nex_peek(nex):
    b = rc.banks(nex)
    return lambda a, bank=7: b[5][a - SCREEN] if a < 2 * BANK else b[2][a - 2 * BANK] if a < 3 * BANK else b[bank][a - 3 * BANK]


def recolour(nex, cmap):
    """A build of this engine with the colour map cmap: the patterns and the picture tables change."""
    banks, peek = rc.banks(nex), nex_peek(nex)
    code, k = bytes.fromhex(load_profile()['hooks']['rom']), STATE // 2
    at = ROM_ORG - 0x2000                            # not-address: the ROM copy's upper half
    if ALT_BANK not in banks or bytes(banks[ALT_BANK][at:at + len(code)]) != code:
        raise ValueError('not a Pang sprite build of this version')
    off = BANK // 2 * (STATE & 1)
    was = bytes(banks[k][off:off + TILES + 256])
    outline = [o for o in (True, False) if Layout(peek, o).page[PICS:TILES] == was[PICS:TILES]]
    new = Layout(peek, outline[0] if outline else True, cmap)
    page = bytearray(banks[k])
    page[off + PICS:off + TILES + 256] = new.page[PICS:]
    out, changed = rc.splice(nex, {k: bytes(page), PAT_BANK: new.data})
    return out, {'banks changed': changed}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint), from its own tables."""
    page = rc.banks(nex)[STATE // 2][BANK // 2 * (STATE & 1):]
    named = [('ball_%d' % (k + 1), 0) for k in range(4)] + [('player', n) for n in range(32)] + [('tag', n) for n in range(4)] + [('item', n) for n in range(9)]
    named = dict(enumerate(named)) | {P_SHOT: ('shot', 0), P_ROPE2: ('rope', 2), P_ROPE1: ('rope', 1), P_PLANE: ('plane', 0)}
    out = {}
    for n, (kind, k) in named.items():
        at, cols, rows = page[PICS + 8 * n:PICS + 8 * n + 3]
        out['%s:%d' % (kind, k)] = (cols, [None if t == 255 else t for t in page[TILES + at:TILES + at + cols * rows]])
    return out


def palette(look=None):
    p = bytearray()
    for k in KINDS:
        a, b = (look or {}).get(k) or LOOK[k]
        p += bytes((0, a, b, 0, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0xE0, 0x1C, 0x1F, 0xFC, 0xFF))
    return bytes(p)


# ---------------------------------------------------------------------------------------------
# The build
# ---------------------------------------------------------------------------------------------

def _rom(k=1):
    from skoolkit import ROM128
    with open(ROM128[k], 'rb') as f:
        return f.read()


def _load_map():
    from . import coloursheet as cs
    p = rc.build_colours_path(COLOURS)
    return cs.load(p) if os.path.exists(p) else {}


class Patch:
    name = 'Pang figures -> hardware sprites (the plotters draw onto the ROM, sprites at the game\'s own flip)'
    uses_printer_buffer = False
    keep_printer_buffer = True                       # the game reads 38 bytes of it

    def __init__(self, prof=None, sprites=True, outline=True, look=None, cmap=None, stages=None, painted=False, pack_page=None, pack=None, music=None, music_room=False):
        self.sprites, self.outline, self.look, self.stages = sprites, outline, look, stages or {}
        self.painted, self.pack_page = painted, pack_page       # "Painted scenery"; the pack reader's page, in every build of a set
        self.pack, self._model = pack, None                     # the pack's bytes: the verifier's card
        self.music, self.music_sites = music, []                # "Atari ST music": pang_music.Music
        self.prof = prof or load_profile()
        h = self.prof['painted_hooks' if painted else 'hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.code = bytes.fromhex(h['rom']) if sprites else b''
        self.stub_extra, self.setup_call = (bytes.fromhex(h['setup']), y['setup']) if sprites else (b'', None)
        if sprites:
            o = y['palette'] - y['setup']
            if self.stub_extra[o:o + len(palette())] != palette():
                raise ValueError('the asm\'s palette is not LOOK')
            self.stub_extra = self.stub_extra[:o] + palette(look) + self.stub_extra[o + len(palette()):]
        self.cmap = cmap if cmap is not None else _load_map()
        self.tail_addr, self.max_tail, self.hook_page_data = TAIL, TAIL_N, b''
        rom = _rom()
        page = bytearray(rom[0x2000:])               # not-address: the ROM's upper half
        if sprites:
            for a, b in ((ROM_ORG, self.code), (DEADPTR, DEADTAB.to_bytes(2, 'little') + DEADLINE.to_bytes(2, 'little') * 256)):
                page[a - 0x2000:a - 0x2000 + len(b)] = b                                 # not-address: the ROM's upper half
            if ROM_ORG + len(self.code) > REGS:
                raise ValueError('the hooks run into the line table')
        self.music_banks = {k: bytes(BANK) for k in MUSIC_BANKS} if music_room and sprites else {}      # a line cannot add banks: every build of its set has them, empty
        if music:                                    # its own places only: it goes with every other line
            m = self.prof['music_hooks']
            self.music_syms = z = {k: int(v, 16) for k, v in m['syms'].items()}
            code = bytes.fromhex(m['mus_rom'])
            if not sprites or z['MU_NIL'] < DEADTAB + 512:       # not-address: the line table
                raise ValueError('no room for the music\'s hook')
            for a, b in ((z['MU_NIL'], bytes(256)), (z['MU_ROM'], code)):        # over the ROM's own keypad code: the game runs none of it
                page[a - 0x2000:a - 0x2000 + len(b)] = b         # not-address: the ROM's upper half
            self.music_banks = {}
            pages, self.music_report = music.pages(z, bytes.fromhex(m['mus']))
            for n, b in enumerate(pages, z['PG_MUS']):
                self.music_banks[n // 2] = self.music_banks.get(n // 2, b'') + b
            self.music_banks = {k: b.ljust(BANK, b'\0') for k, b in self.music_banks.items()}
            if tuple(self.music_banks) != MUSIC_BANKS:
                raise ValueError('the music has other banks: %s' % sorted(self.music_banks))
            self.music_sites = [(a, b'\xCD' + z[e].to_bytes(2, 'little')) for a, e in ((TUNE_CALL, 'mu_tick'), (TUNE_LOOK, 'mu_look'))]
            self.music_sites.append((TUNE_LOUD, bytes((0x26, z['MU_NIL'] >> 8))))      # LD H,n: noughts for the tune's volumes
        self.page, self.altrom, self.altrom_low = bytes(page), (0x2000, 0x4000), (ALT_PAGE + 1, rom[:0x2000])      # not-address: halves of it
        self.slot1 = (ALT_PAGE, REGS)
        self.sites, self.extra_banks = [], {}
        if not sprites:
            return
        w = lambda v: v.to_bytes(2, 'little')
        to = lambda a, e, op: (a, op + w(y[e]))
        new = [(a, b'\x2A' + w(DEADPTR)) for a in LINES] + [(a, b'\xBE') for a in STORES]
        new += [(a, w(y['n_ball%d' % k])) for k, a in enumerate(JUMPS)] + [to(a, 'n_fig', b'\xC3') for a in FIGS]
        new += [to(FLIP, 'e_show', b'\xC3'), to(WIPE, 'e_wipe', b'\xCD'), to(STEP, 'e_step', b'\xC3'), to(CLEAR, 'e_off', b'\xCD'),
                to(STAGE, 'e_new', b'\xCD'), to(CALL, 'e_ball', b'\xCD'), to(PLANE, 'e_plane', b'\xC3')] + [to(a, 'e_text', b'\xCD') for a in TEXTS]
        if painted:
            new += [to(HANDLER, 'e_paint', b'\xCD'), to(OVER, 'e_over', b'\xCD')]
            new += [to(SAY, 'e_say', b'\xCD'), to(MOUTH, 'e_mouth', b'\xCD'), to(SUMS, 'e_bonus', b'\xCD'), to(RIDE, 'e_ride', b'\xC3'), to(TELL, 'e_tell', b'\xCD')]
        self.new = new

    def model(self, pics, peek):
        """What "Painted scenery" must show, from the paintings themselves (pang_painted.Model), or None"""
        if not self.painted:
            return None
        if self._model is None:
            self._model = pp.Model(pp.folder(), pics, peek)
        return self._model

    def make(self, peek):
        self.plan = Layout(peek, self.outline, self.cmap)
        page = bytearray(self.plan.page)
        self.hook_page_data = bytes(page)
        self.extra_banks[PAT_BANK] = self.plan.data

    def apply(self, snap):
        if not snap.is128:
            raise ValueError('Pang is a 128K game')
        bad = T.check(snap)
        if bad:
            raise ValueError('not the Pang dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.extra_banks = {ALT_BANK: self.page + self.altrom_low[1], **self.stages, **self.music_banks}
        if self.pack_page:
            self.extra_banks[pp.PACK_BANK] = self.pack_page.ljust(BANK, b'\0')
        if not self.sprites:
            return
        self.make(_peeker(snap))
        banks = {k: bytearray(snap.banks[k]) for k in (1, 2, 3, 5)}
        self.sites = []
        for a, b in self.new:
            k, o = (5, a - SCREEN) if a < 2 * BANK else (2, a - 2 * BANK) if a < 3 * BANK else (1, a - 3 * BANK)
            self.sites.append((a, bytes(banks[k][o:o + len(b)]), b))
            banks[k][o:o + len(b)] = b
        for a, b in self.music_sites:
            k, o = (3, a - 3 * BANK) if a >= 3 * BANK else (5, a - SCREEN)
            banks[k][o:o + len(b)] = b
        if self.painted:                             # the opening picture's colours: with the start-up, which writes them; the build has it black
            at, o = ATTR - SCREEN, self.syms['p_colours'] - self.syms['setup']
            self.kept = bytes(banks[5][at:at + hwaddr.ATTR_SIZE])
            banks[5][at:at + hwaddr.ATTR_SIZE] = self.start_cells = bytes(hwaddr.ATTR_SIZE)
            self.stub_extra = self.stub_extra[:o] + self.kept + self.stub_extra[o + hwaddr.ATTR_SIZE:]
        for k, b in banks.items():
            snap.banks[k] = bytes(b)


# ---------------------------------------------------------------------------------------------
# The Next side of the build
# ---------------------------------------------------------------------------------------------

class Model(hooklib.NextModel):
    """The Next as the hooks see it: the hooks' page at slot 0, any page at slots 2 to 7, clip windows, palettes, Layer 2, the card."""

    BORDER = 0x02, 1                                 # not-address: the ULA's blue of the border as the machine has it

    def __init__(self, sim, patch, card=None, **kw):
        self.alt = bytes(patch.altrom_low[1]) + patch.page
        self.state = bytearray(patch.hook_page_data.ljust(BANK // 2, b'\0'))
        self.at, self.held, self.pal, self.clip, self.bad = 255, {}, {}, [], []
        half, pats = BANK // 2, patch.extra_banks[PAT_BANK]
        self.pages = {STATE: self.state, 2 * PAT_BANK: bytearray(pats[:half]), 2 * PAT_BANK + 1: bytearray(pats[half:])}
        if patch.pack_page:
            self.pages[pp.PACK_PAGE] = bytearray(patch.pack_page)
        self.card, self.l2on, self.l2clip, self.pals, self.half9 = card, False, [], collections.defaultdict(dict), None
        self.copper, self.cop_at = bytearray(2048), 0
        self.palx, self.rom_sel = 0, 0xC0            # not-address: the alternate ROM's register as the start-up leaves it
        self.plain, self.colours_to = [], collections.Counter()    # Layer 2 on or off: (it is on, the screen has colours); colours written, a palette
        hooklib.NextModel.__init__(self, sim, t_line=LINE_T, lines=311, **kw)
        self.home(7)

    def home(self, bank):
        """The game's own pages, before a hook: bank = the one at slots 6 and 7."""
        self.base = [255, 255, SLOT3 - 1, SLOT3, 4, 5, 2 * bank, 2 * bank + 1]
        self.map = list(self.base)
        for k, v in enumerate(self.base):
            self.nr[hwaddr.NR_MMU0 + k] = v
        self.nr[0x8C], self.nr[0x0A] = self.rom_sel, 0

    def away(self):
        """What a hook has not put back"""
        return ([('slot', k, v) for k, v in enumerate(self.map) if v != self.base[k]] + [('slot 0', self.at)] * (self.at != 255)
                + [('register', r) for r, v in ((0x8C, self.rom_sel), (0x0A, 0)) if self.nr[r] != v])

    def sync(self, v):
        """A page at two slots is one memory: what was written through either is in both."""
        m, half = self.sim.memory, BANK // 2
        at = [j for j in range(2, 8) if self.map[j] == v and v != self.base[j]]
        was = bytes(self.pages.get(v, b''))
        for j in at:
            b = bytes(m[j * half:(j + 1) * half])
            if b != was:
                self.pages[v][:] = b
        for j in at:
            m[j * half:(j + 1) * half] = self.pages[v]

    def slot_to(self, k, v):
        m, half = self.sim.memory, BANK // 2
        self.sync(self.map[k])
        self.sync(v)
        if self.map[k] == v:
            return
        b = bytes(m[k * half:(k + 1) * half])
        if self.map[k] == self.base[k]:
            self.held[k] = b
        else:
            self.pages[self.map[k]][:] = b
        if v == self.base[k]:
            m[k * half:(k + 1) * half] = self.held.pop(k)
        else:
            if v in self.base:
                self.bad.append('page %d at slot %d: the game\'s own' % (v, k))
            m[k * half:(k + 1) * half] = self.pages.setdefault(v, bytearray(b'\x55' * half))      # not-address: what lies there
        self.map[k] = v

    def read_port(self, regs, port):
        if port == 0x253B and self.sel == 0x69:      # not-address: its bit 7: Layer 2 is on
            return self.l2on << 7
        if port == 0x253B and self.sel in (0x41, 0x44):       # not-address: a colour's two registers
            return self.pals[self.nr.get(0x43, 0) >> 4 & 7].get(self.palx, self.BORDER)[self.sel == 0x44]
        return hooklib.NextModel.read_port(self, regs, port)

    def write_port(self, regs, port, value, *x):
        if port == 0x123B:                           # not-address: Layer 2's port
            self.l2on = bool(value & 2)
            if len(self.plain) < 4:
                self.plain.append((self.l2on, any(self.sim.memory[SCREEN + 6144:SCREEN + 6912])))      # not-address: a screen's colour cells
            if value & 5:
                self.bad.append('Layer 2 mapped')
        hooklib.NextModel.write_port(self, regs, port, value, *x)

    def colour(self, v, low):
        self.pals[self.nr.get(0x43, 0) >> 4 & 7][self.palx] = (v, low)
        self.colours_to[self.nr.get(0x43, 0) >> 4 & 7] += 1
        self.palx = self.palx + 1 & 255

    def nextreg(self, reg, v):
        m, half = self.sim.memory, BANK // 2
        if reg == hwaddr.NR_MMU0:
            if self.at == STATE and v != STATE:
                self.state[:] = m[:half]
                m[:half] = self.alt[:half]
            elif v == STATE and self.at != STATE:
                if self.R[26]:
                    self.bad.append('the hooks\' page is in place with interrupts on')
                m[:half] = self.state
            if v not in (STATE, 255):
                self.bad.append('page %d at slot 0' % v)
            self.at = v
        elif hwaddr.NR_MMU0 + 2 <= reg <= hwaddr.NR_MMU0 + 7:
            self.slot_to(reg - hwaddr.NR_MMU0, v)
        elif reg == 0x1C and v & 2:
            self.clip = []
        elif reg == 0x19:
            self.clip.append(v)
        elif reg == 0x40:
            self.palx, self.half9 = v, None
        elif reg == 0x41:
            self.pal[self.palx] = v
            self.colour(v, int(v & 3 != 0))
        elif reg == 0x44:
            if self.half9 is None:
                self.half9 = v
            else:
                self.colour(self.half9, v)
                self.half9 = None
        if reg == 0x61:
            self.cop_at = self.cop_at & 0x700 | v
        elif reg == 0x62:
            self.cop_at = self.cop_at & 0xFF | (v & 7) << 8
        elif reg == 0x60:
            self.copper[self.cop_at] = v
            self.cop_at = self.cop_at + 1 & 0x7FF
        if reg == 0x1C and v & 1:
            self.l2clip = []
        elif reg == 0x18:
            self.l2clip.append(v)
        hooklib.NextModel.nextreg(self, reg, v)


W = 256 + 64                                         # not-address: a line of the layer: 32 pixels left and right of the screen
WINDOW, WHOLE = (X0, X1, Y0, Y1), (0, 256, 0, 192)     # not-address: x from, to, y from, to
CLIPROW = {w: sum(255 << 8 * (W - 1 - 32 - x) for x in range(w[0], w[1])) for w in (WINDOW, WHOLE)}
_ROWS = {}


def _patrow(b, flip, pal):
    """One line of a pattern -> (its 16 pixels as bytes palette * 16 + value, mask)."""
    k = b, flip, pal
    if k not in _ROWS:
        px = [n for q in b for n in (q >> 4, q & 15)]
        if flip:
            px.reverse()
        _ROWS[k] = (int.from_bytes(bytes(pal << 4 | n if n else 0 for n in px), 'big'), int.from_bytes(bytes(255 if n else 0 for n in px), 'big'))
    return _ROWS[k]


def layer(nx):
    """The sprites as shown: 192 lines, a byte a pixel."""
    out, k = [0] * 192, nx.clip
    win = (k[0], k[1] + 1, k[2], k[3] + 1) if len(k) == 4 else None
    if win not in CLIPROW:
        raise ValueError('clip window %s' % k)
    for a in nx.attrs:
        if not a[3] & 0x80:
            continue
        x, y = (a[0] | (a[2] & 1) << 8), a[1] - 32
        k = (a[3] & 63) * 256 + (128 if a[4] & 0x40 else 0)
        sh = 8 * (W - 16 - x)
        if sh < 0:
            continue
        for r in range(max(0, win[2] - y), min(16, win[3] - y)):
            v, m = _patrow(bytes(nx.pattern[k + 8 * r:k + 8 * r + 8]), a[2] & 8, a[2] >> 4)
            if m:
                out[y + r] = out[y + r] & ~(m << sh) | v << sh
    return [r & CLIPROW[win] for r in out]


ROW_AT = [((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2) for y in range(192)]


def screen_rows(scr):
    return [int.from_bytes(scr[a:a + 32], 'big') for a in ROW_AT]


class Show:
    """What must be on show, from the original's own calls: figures, the cells a text covers, the columns the wipe has taken."""

    def __init__(self, pics, paint=None):
        self.frame, self.said = False, b''           # painted frame and panel are on the screen; the last text
        self.ready = False                           # the hook that paints a stage has run for this one: its letters are painted
        self.page = None                             # a painted page outside the stages (pang_painted.Model.outside)
        self.pics, self.cache, self.paint = pics, {}, paint       # paint: pang_painted's Model, "Painted scenery" on
        self.clear()

    def clear(self):
        self.figs, self.cut, self.gone, self.win, self.place, self.text = [], None, 0, WINDOW, None, b''

    def rows(self, key, pal, x, y):
        """-> {line: (value bytes, their mask, bits of ink, bits of body, bits of the game's mask)} at x, y of the screen"""
        k = key, pal, x
        if k not in self.cache:
            q, out, dots = self.pics[key], {}, self.pics[key].v
            if self.paint:
                dots, pal = self.paint.figs.v[key], self.paint.figs.offset(key) + (pal == 1 and key[0] == 'player')
            for (px, py), v in dots.items():
                r = out.setdefault(py, [0, 0, 0, 0, 0])
                s = 8 * (W - 1 - 32 - x - px)
                if s >= 0:
                    r[0] |= (pal << 4 | v) << s
                    r[1] |= 255 << s
                if 0 <= x + px < 256 and v in (INK, INSIDE) and not self.paint:
                    r[2 if v == INK else 3] |= 1 << 255 - x - px
            for px, py in q.msk:
                if 0 <= x + px < 256:
                    out.setdefault(py, [0, 0, 0, 0, 0])[4] |= 1 << 255 - x - px
            self.cache[k] = out
        return self.cache[k]

    def draw(self):
        """-> (the layer, bits: ink, body, any sprite pixel, cleared by a mask only, hidden by a trimmed mask) for 192 lines"""
        lay, ink, body, op, msk, odd = ([0] * 192 for _ in range(6))
        for key, pal, x, y in self.figs:
            for py, (v, m, i, b, g) in self.rows(key, pal, x, y).items():
                r = y + py
                if not self.win[2] <= r < self.win[3]:
                    continue
                o = _bits(m)
                lay[r] = lay[r] & ~m | v
                odd[r] = (odd[r] | (ink[r] | body[r]) & g) & ~o
                ink[r], body[r], op[r], msk[r] = ink[r] & ~o | i, body[r] & ~o | b, op[r] | o, msk[r] | g
            if x > 256 - 24:                         # not-address: the aeroplane at the right edge: the original's last column comes out
                for px, py in self.pics[key].msk:    # at the left edge, a text row lower (below a third's last row: its first); the
                    r = y + py                       # sprite just leaves the screen
                    if x + px > 255 and r < 192:
                        op[r & 0xC7 | r + 8 & 0x38] |= 1 << 255 - (x + px & 255)     # not-address: bits of a line's number
        if self.cut and self.place and self.ready:
            for r, c in enumerate(self.paint.covers(self.text)):
                self._take(c << 256 - self.cut[0] - self.cut[1], TEXT_LINE + r, lay, ink, body, op, msk, odd)
        elif self.cut:
            x, n = self.cut
            c = sum(1 << 255 - p for p in range(x, x + n))
            for r in range(TEXT_LINE, TEXT_LINE + 8):
                self._take(c, r, lay, ink, body, op, msk, odd)
        if self.gone:
            c = int.from_bytes(bytes([255 << 8 - self.gone & 255]) * 32, 'big')
            for r in range(Y0, Y1):
                self._take(c, r, lay, ink, body, op, msk, odd)
        for r in range(192):
            lay[r] &= CLIPROW[self.win]
            for q in (ink, body, op, msk, odd):
                q[r] &= WINROW[self.win]
        return lay, ink, body, op, msk, odd

    @staticmethod
    def _take(c, r, lay, *bits):
        lay[r] &= ~_bytes(c)
        for q in bits:
            q[r] &= ~c


TEXT_LINE = 64                                       # not-address: the texts' first line
WINROW = {w: sum(1 << 255 - x for x in range(w[0], w[1])) for w in CLIPROW}
_B = {}


def _bits(m):
    """A mask of 255s, a byte a pixel -> a bit a pixel of the screen."""
    if m not in _B:
        _B[m] = sum(1 << 255 - x for x in range(256) if m >> 8 * (W - 1 - 32 - x) & 255)
    return _B[m]


def _bytes(c):
    k = 'b', c
    if k not in _B:
        _B[k] = sum(255 << 8 * (W - 1 - 32 - x) for x in range(256) if c >> 255 - x & 1)
    return _B[k]


# ---------------------------------------------------------------------------------------------
# verify
# ---------------------------------------------------------------------------------------------

LOOKS = {a + 3 for a in TEXTS if a != S('local.text.time.n2')} | {PLANE_END, OVER}      # both TIME OVERs, then the stage's end
WATCH = OUT | {HANDLER, CALL, COPIER, FLIP, CLEAR, WIPE, STEP, STAGE, SHOT, BALL_GO, PLANE} | set(FIGS) | set(TEXTS) | LOOKS
KIND = {HANDLER: 'stage painted', OVER: 'stage over', SAY: 'title: the bubble', MOUTH: 'title: the mouth', SUMS: 'bonus page', RIDE: 'ending: a pass',
        TELL: 'ending: a text', FLIP: 'flip', CLEAR: 'screen cleared', WIPE: 'wipe begins', STEP: 'step of the wipe', STAGE: 'stage begins', PLANE: 'aeroplane drawn',
        BALL_GO: 'ball drawn', CALL: 'ball plotter called', FIGS[0]: 'player or tag drawn', FIGS[1]: 'item drawn', **{a: 'text over the window' for a in TEXTS}}


def elsewhere(pc, M):
    """The address is in the upper 16K and another bank than the sites' is there"""
    return pc >= 3 * BANK and M.o7ffd & 7 != 1


def flat64(M):
    return b''.join(bytes(M.memory[i]) for i in range(4))


def shown_screen(M):
    return bytes(M.banks[7 if M.o7ffd & SHOWN else 5][:6912])     # not-address: a screen's bytes


class Original:
    """The original's run: what must be on show at each look, and its screen."""

    def __init__(self, pics, paint=None):
        self.pics, self.looks, self.figs, self.ropes, self.on, self.stray, self.paint = pics, [], [], [], Show(pics, paint), 0, paint
        self.frame, self.page = False, None          # frame and panel are on the screen; a page outside the stages
        self.ready = False                           # Show.ready: a recording can begin before the hook or after it
        self.drawn, self.place = {0: None, SHOWN: None}, None      # the stage and its broken bars, as a screen has them
        self.count, self.texts = collections.Counter(), {0: None, SHOWN: None}        # the cells a text covers, a screen

    def ropes_now(self, m):
        out = []
        for a in range(ROPES, ROPES + 40, 10):
            n, ad = (m[a] & 63) - 1, (m[a + 4] | m[a + 5] << 8) - CELLS
            if n > 0:
                x, y = (ad & 31) * 8, (ad >> 5 & 31) * 8
                out += [(('rope', min(2, n - u)), 6, x, y + 8 * u) for u in range(0, n, 2)]
        return out

    def event(self, pc, sim):
        M, R = sim.memory, sim.registers
        if elsewhere(pc, M):
            return
        self.count[pc] += 1
        if pc in OUT:
            if self.paint and self.page:
                self.outside(pc, M, R)
            if self.paint:
                self.look(pc, M)
            return
        if pc == BALL_GO:
            k = _index(DRAWS, R[6] << 8 | R[7])
            self.figs.append((('ball_%d' % (k + 1), 0), 2 + k, 8 + M[BALL_X], 8 + M[BALL_LINE]))
        elif pc in FIGS:
            sp, x, y = R[12], 8 + (M[COLUMN] * 8 & 255), 8 + R[21]
            if pc == FIGS[1]:
                self.figs.append((('item', (sp - ITEMS) // SMALL_N), 8, x, y))
            elif sp < 2 * BANK:
                n = (sp - TAGS) // SMALL_N
                self.figs.append((('tag', n), n // 2, x, y))
            else:
                self.figs.append((('player', (sp - PLAYERS) // PLAYER_N), int((R[10] << 8 | R[11]) != S('local.players')), x, y))
        elif pc == SHOT:
            a = R[10] << 8 | R[11]
            self.figs.append((('shot', 0), 7, 8 + M[a + 2] * 8, 8 + M[a + 1]))
        elif pc == FLIP:
            self.on.clear()
            self.on.figs = self.ropes + self.figs
            self.on.cut = self.texts[M.o7ffd & SHOWN]
            self.on.text = self.said if self.on.cut else b''      # the texts stand on both screens
            self.ropes, self.figs = self.ropes_now(M), []
            self.place = self.drawn[M.o7ffd & SHOWN]
            self.look(pc, M)
        elif pc == STAGE:
            self.page = None
            self.on.clear()
            self.ropes, self.figs, self.place, self.drawn, self.frame = [], [], None, {0: None, SHOWN: None}, True
        elif pc == CLEAR:
            a, third = R[0], M[STAGE_NO] % 3
            n = CLEARED.get(a) if a != 0x0E else 1 + (M[S('local.panel.players')] & 3 if third else 0)       # not-address: map or bonus page
            self.page = (n, None, None, None, 0, 0) if self.paint and n is not None else None
            self.on.clear()
            self.place, self.drawn, self.frame, self.ready = None, {0: None, SHOWN: None}, False, False
        elif pc in TEXTS:
            a, n, page = R[2] << 8 | R[3], 0, SHOWN if R[4] & 0x80 else 0
            while M[a + n]:
                n += 1
            self.texts[page] = (R[5] & 31) * 8, 8 * n
            self.on.text = self.said = bytes(M[a + k] for k in range(n))
            if M.o7ffd & SHOWN == page:
                self.on.cut = self.texts[page]
        elif pc == HANDLER:
            self.ready = bool(self.paint)
        elif pc == COPIER:
            self.texts[SHOWN & ~M.o7ffd] = None      # the picture is drawn over the text
            self.drawn[SHOWN & ~M.o7ffd] = M[STAGE_NO], pp.broken(M)
        elif pc == STEP:
            if self.page:
                self.page = self.page[:5] + (8 if R[1] & 0x40 else self.page[5] + 1,)
            if R[1] & 0x40:
                self.on.clear()
                self.place = None
            else:
                self.on.gone += 1
            self.look(pc, M)
        elif pc == PLANE_END:
            self.on.clear()
            self.on.win = WHOLE
            self.on.figs = [(('plane', 0), 9, 8 + (M[PLANE_X] & 0xFE), 8 + M[PLANE_Y])]
            self.look(pc, M)
        elif pc in LOOKS:
            self.look(pc, M)

    def outside(self, pc, M, R):
        """What the game puts on a page outside the stages: texts where it is about to print them, a mouth, a pass of the ending"""
        n, say, mouth, two, passes, gone = self.page

        def lines(a, count, size):
            return tuple(bytes(M[a + size * k + x] for x in range(size)).split(b'\0')[0] for k in range(count))
        if pc == SAY:
            say = lines(R[6] << 8 | R[7], 3, 19)     # not-address: bytes of a line
        elif pc == MOUTH:
            mouth = ((R[6] << 8 | R[7]) - S('local.title.mouths')) // SMALL_N
        elif pc == SUMS:
            two = lines(S('local.bonus.time'), 1, 24) + lines(S('local.bonus.next'), 1, 28)      # not-address: more than their bytes
        elif pc == TELL:
            two = lines(R[2] << 8 | R[3], 2, 29)     # not-address: bytes of a line
        else:
            passes += 1
        self.page = n, say, mouth, two, passes, gone

    def look(self, pc, M):
        q = self.on
        self.looks.append((pc, list(q.figs), q.cut, q.gone, zlib.compress(shown_screen(M), 1), q.win, self.place, q.text, self.frame, self.page,
                           self.ready))


def _index(seq, v):
    return seq.index(v)


class Build:
    """The build's hooks, run at the sites of the patched game's replay from the same state as the original's code."""

    def __init__(self, patch, opening=False):
        """opening: the painted opening picture stays, as the start-up leaves it; else the reader has taken it away: a recording begins behind it"""
        from .sk import rw_simulator
        self.patch, self.y, sim = patch, patch.syms, rw_simulator()
        self.o, self.b = sim(bytearray(65536), {}), sim(bytearray(65536), {})
        self.o.set_tracer(self)
        self.card = esxsim.Card({PACK_PATH: patch.pack}) if patch.pack else None
        self.nx = Model(self.b, patch, self.card)
        if patch.painted:
            at = pp.PACK_PAGE, 1024                  # not-address: the path's place in the reader's page: the loader writes it
            self.nx.pages[at[0]][at[1]:at[1] + len(PACK_PATH) + 1] = PACK_PATH.encode() + b'\0'
        self.sites = {a: b for a, _o, b in patch.sites}
        self.b.memory[:BANK] = self.nx.alt
        self.rom = bytes(self.nx.alt)
        self.orig = {a: bytes(o) for a, o, _b in patch.sites}
        self.extra, self.hooks_t, self.worst = 0, collections.Counter(), collections.Counter()
        self.setup()
        if patch.painted and not opening:
            self.away()

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, *a):
        pass

    def setup(self):
        """The loader stub's call: palette, clip window, sprites on."""
        m, R, p = self.b.memory, self.b.registers, self.patch
        at, stop = p.setup_call, 0xDFF0              # not-address: a place no code of the stub has
        m[at:at + len(p.stub_extra)] = p.stub_extra
        if p.painted:
            m[ATTR:ATTR + 768] = p.start_cells       # not-address: cells of a screen
        R[12], R[24], R[26] = 0xDFE0, at, 0          # not-address: the stub's stack, in its own page
        m[0xDFE0], m[0xDFE1] = stop & 255, stop >> 8        # not-address: the same stack
        while R[24] != stop:
            self.step(R, m)
        self.nx.R = R
        self.start_colours = bytes(m[ATTR:ATTR + 768]) if p.painted else b''      # not-address: cells of a screen
        self.start_faults = p._model.start(self.nx) if p.painted and p._model else []
        self.start_bad = self.nx.away() + list(self.nx.bad) + (self.card.bad if self.card else [])
        self.nx.pal9 = dict(self.nx.pals[2])

    def away(self):
        """The reader's own job for a stage behind a page: Layer 2 off, the frame's colours"""
        R, nx, stop = self.b.registers, self.nx, 0xDFF0       # not-address: as in setup
        nx.nextreg(hwaddr.NR_MMU0 + 7, pp.PACK_PAGE)
        nx.nextreg(hwaddr.NR_MMU0, STATE)
        m = self.b.memory
        R[12], R[24], R[4], R[26] = 0xDFE0, 0xFFFD, 3, 0       # not-address: the stub's stack, the reader's way in, D: its job
        m[0xDFE0], m[0xDFE1] = stop & 255, stop >> 8        # not-address: the same stack
        while R[24] != stop:
            self.step(R, m)
        nx.nextreg(hwaddr.NR_MMU0, 255)
        nx.nextreg(hwaddr.NR_MMU0 + 7, nx.base[7])

    def step(self, R, m):
        if R[24] == 8 and self.card and self.nx.nr.get(0x0A, 0) & 0x10:      # not-address: RST 8 with the card's ROM paged in on it
            self.card.rst8(R, m, self.nx.nr)
        else:
            self.b.opcodes[m[R[24]]]()

    def setup_ok(self):
        want = palette(self.patch.look)
        n = self.nx
        if self.start_bad:
            return False
        if self.patch.painted:
            return not self.start_faults and self.start_colours == self.patch.kept
        return ([n.pal.get(i) for i in range(len(want))] == list(want) and n.clip == [X0, X1 - 1, Y0, Y1 - 1] and n.nr.get(0x15) == 1
                and n.nr.get(0x4B) == 0)

    def both(self, pc, sim, speed=0):
        """The site's code of the original and the build's -> [differences]"""
        leave = speed
        if pc == BALL_GO:                            # e_ball came here at 28 MHz; the note gives the speed of the pass back
            speed, leave = 3, self.nx.state[V_SPD] & 3
        M, o, b, f = sim.memory, self.o, self.b, []
        mem, R0 = flat64(M), list(sim.registers)
        sp, site = R0[12], pc
        ends = {FLIP: (mem[sp] | mem[sp + 1] << 8,), WIPE: (COLOURS_OF_WIPE,), STEP: (NEXT_STEP, WIPED), CLEAR: (CLEAR + 3,), STAGE: (SETUP,),
                HANDLER: (HANDLER + 3,), OVER: (OVER + 3,), SAY: (SAY + 3,), MOUTH: (MOUTH + 3,), RIDE: (S('local.ending.car'),),
                TELL: (TELL + 3,), PLANE: (PLANE_DRAW,), BALL_GO: DRAWS, CALL: (CALLED,), FIGS[0]: (DRAWER,), FIGS[1]: (DRAWER,)}.get(pc) or (TEXT,)
        o.memory[:] = mem
        o.memory[:BANK] = self.rom
        b.memory[BANK:] = mem[BANK:]
        for a, new in self.sites.items():
            if a < 3 * BANK or M.o7ffd & 7 == 1:
                b.memory[a:a + len(new)] = new
                o.memory[a:a + len(new)] = self.orig[a]
        t = []
        for s in (o, b):
            R = s.registers
            keep = R[25]
            R[:len(R0)] = R0
            R[25] = keep
            if s is b:
                self.nx.home(M.o7ffd & 7)
                self.nx.t_last = keep
                self.nx.set_speed(speed)
                t0 = self.nx.now()
                if pc == BALL_GO:
                    v = self.y['n_ball%d' % DRAWS.index(R0[6] << 8 | R0[7])]
                    R[6], R[7] = v >> 8, v & 255
            n, m, ops = 0, s.memory, s.opcodes
            while True:
                if s is b and R[24] == 8:            # not-address: RST 8
                    self.step(R, m)
                else:
                    ops[m[R[24]]]()
                n += 1
                if R[24] in ends:
                    break
                if n > (9000000 if pc in (HANDLER, CLEAR) else 400000):        # not-address: instruction budget
                    return ['%s did not come back' % ('the build' if s is b else 'the original')]
            t.append(self.nx.now() - t0 if s is b else (R[25] - keep) / (1, 2, 4, 8)[speed])
            if pc in (BALL_GO, CALL) or pc in FIGS:
                for n in range(SETTLE):              # the notes leave A, F and B, which the drawing code sets before it reads them
                    ops[m[R[24]]]()
                if s is b and pc != CALL and R[2] >= BANK >> 8:
                    f.append('the figure is drawn onto the screen')
        more = t[1] - t[0]
        self.extra += more
        self.worst[KIND[pc]] = max(self.worst[KIND[pc]], int(more))
        self.hooks_t[KIND[pc]] += int(more)
        ro, rb = o.registers, b.registers
        d = [k for k in CMP if ro[k] != rb[k] and not (pc == CALL and k in (18, 19, 22, 23))]        # BC', HL': the last place drawn to and its line in the table
        if d:
            f.append('registers %s' % [(k, '%02X/%02X' % (ro[k], rb[k])) for k in d][:6])
        if self.nx.nr[7] & 3 != leave:
            f.append('the speed is not given back')
        if self.nx.away() or self.nx.bad:
            f.append('a page is not given back: %s' % (self.nx.bad + self.nx.away())[:2])
            self.nx.nextreg(hwaddr.NR_MMU0, 255)
            for k in range(2, 8):
                self.nx.slot_to(k, self.nx.base[k])
            del self.nx.bad[:]
        if self.card and self.card.bad:
            f.append('the card: %s' % self.card.bad[:1])
            del self.card.bad[:]
        if pc == CALL:                               # the figure drawn onto the ROM; the original's on the screen (compare() looks at that)
            b.memory[DEADLINE:DEADLINE + 64] = self.rom[DEADLINE:DEADLINE + 64]          # not-address: columns
        if b.memory[:BANK] != self.rom:
            f.append('a write into the ROM copy: it would be lost on the machine')
            b.memory[:BANK] = self.rom
        x, z = bytes(o.memory[BANK:]), bytearray(b.memory[BANK:])
        for a, new in self.sites.items():
            if z[a - BANK:a - BANK + len(new)] == new:
                z[a - BANK:a - BANK + len(new)] = self.orig[a] if a < 3 * BANK or M.o7ffd & 7 == 1 else x[a - BANK:a - BANK + len(new)]
        if pc == CALL:
            for k in (0, 3 * BANK - BANK, S('local.ball.sp') - BANK):       # both screens; the drawing's kept SP, 4 lower in the build
                n = 2 if k == S('local.ball.sp') - BANK else 6144     # not-address: a screen's bytes
                z[k:k + n] = x[k:k + n]
        s = ro[12]
        z[s - DEAD - BANK:s - BANK] = x[s - DEAD - BANK:s - BANK]
        if z != x:
            f.append('memory differs: %s' % ' '.join('%04X' % (k + BANK) for k in range(len(x)) if x[k] != z[k])[:60])
        if self.nx.state[V_FULL]:
            f.append('no sprite or pattern left for a figure')
            self.nx.state[V_FULL] = 0
        return f


def compare(nx, on, scr, now, c):
    """The sprite layer against the model, and the build's screen with it against the original's -> [faults]"""
    f = []
    lay, ink, body, op, msk, odd = on.draw()
    if on.paint:
        on.paint.car(on.page, lay, W)
    got = layer(nx)
    if got != lay:
        y = next(y for y in range(192) if got[y] != lay[y])
        d = got[y] ^ lay[y]
        x = next(x for x in range(W) if d >> 8 * (W - 1 - x) & 255) - 32
        f.append('the sprites are not the model\'s: line %d, column %d: %02X, wanted %02X' % (
            y, x, got[y] >> 8 * (W - 33 - x) & 255, lay[y] >> 8 * (W - 33 - x) & 255))
    if on.paint:
        f += on.paint.compare(nx, on, scr, c)
    if scr[6144:] != now[6144:]:                     # not-address: the colour cells
        f.append('a colour cell differs')
    c['visible colour cells checked'] += 768         # not-address: cells of a screen
    O, B = screen_rows(scr), screen_rows(now)
    for y in range(192):
        bad = (ink[y] & ~O[y] | body[y] & O[y]) & ~odd[y] | (O[y] ^ B[y]) & ~op[y] & ~msk[y] | msk[y] & ~op[y] & O[y]
        if bad:
            f.append('a pixel differs from the original\'s: line %d, column %d (ink wanted %d, seen %d)' % (
                y, 255 - bad.bit_length() + 1, bool(ink[y] & bad), bool(O[y] & bad)))
            break
        c['figure pixels compared'] += (op[y] if on.paint else ink[y] | body[y]).bit_count()
        c['pixels a figure\'s black box hid, scenery now (report)'] += (msk[y] & ~op[y]).bit_count()
    return f


def data_patches(patch, M):
    """What the replay of the patched game runs with: the changed operands and stores; the hooks run beside it."""
    for a, _old, new in patch.sites:
        if a in LINES or a in STORES:
            b, o = (5, a - SCREEN) if a < 2 * BANK else (2, a - 2 * BANK) if a < 3 * BANK else (1, a - 3 * BANK)
            M.banks[b][o:o + len(new)] = new
    M.roms[1][DEADPTR:DEADTAB + 512] = patch.page[DEADPTR - 0x2000:DEADTAB + 512 - 0x2000]       # not-address: the ROM's upper half


class Twin:
    """The patched game's run beside the original's looks."""

    def __init__(self, patch, orig, c, ex, speed=None):
        self.build, self.orig, self.c, self.ex, self.k = Build(patch), orig, c, ex, 0
        self.on, self.pass_t, self.speed, self.frame, self.skip = Show(orig.pics, orig.paint), 0, speed, 0, 0
        if not self.build.setup_ok():
            self.fail('the start-up set another palette or window', *self.build.start_faults[:3])

    def fail(self, why, *info):
        self.c[why.split(':')[0] + '!'] += 1
        if len(self.ex) < 24 and sum(1 for e in self.ex if e[0][:24] == why[:24]) < 3:
            self.ex.append((why, self.frame) + info)

    def event(self, pc, sim):
        c, b, M = self.c, self.build, sim.memory
        if elsewhere(pc, M):
            return
        if pc == SHOT and M[M[pc + 1] | M[pc + 2] << 8] | M[(M[pc + 1] | M[pc + 2] << 8) + 1] << 8 != DEADTAB:
            self.fail('a shot is drawn onto the screen')
        if pc in KIND and (pc not in OUT | {HANDLER, OVER} or b.patch.painted):
            c['event: ' + KIND[pc]] += 1
            was = b.extra
            if pc == FLIP:
                t = sim.registers[25]
            for w in b.both(pc, sim, (self.speed or (lambda: 0))()):
                self.fail('%s: %s' % (KIND[pc], w))
            if pc == FLIP and any(M[a] == 0x77 for a in STORES[:8]):       # not-address: LD (HL),A
                self.fail('ropes are written into the picture')
            if pc == FLIP:
                more = b.extra - was
                c['T a pass\'s hooks take, worst (report)'] = max(c['T a pass\'s hooks take, worst (report)'], int(self.pass_t + more))
                self.pass_t = 0
                if t < FRAME_T // 8 and t + more > TOP * LINE_T:       # not-address: a flip right after the interrupt
                    self.fail('sprites written while the beam shows the picture', int(t + more))
                c['sprites set, last line of the beam (report)'] = max(c['sprites set, last line of the beam (report)'],
                                                                       int((t + more) / LINE_T) if t < FRAME_T // 8 else 0)
            elif pc == BALL_GO or pc in FIGS:
                self.pass_t += b.extra - was
            c['most sprites (report)'] = max(c['most sprites (report)'], b.nx.state[V_LAST])
            if pc == CLEAR and any(a[3] & 0x80 for a in b.nx.attrs):
                self.fail('sprites left on after the clear')
        if pc in LOOKS or pc in (FLIP, STEP) or pc in OUT and self.on.paint:
            if self.k >= len(self.orig.looks):
                return
            want = self.orig.looks[self.k]
            self.k += 1
            if want[0] != pc:
                return self.fail('the patched game took another way', '%04X' % pc, '%04X' % want[0])
            if self.k <= self.skip:
                return
            self.on.figs, self.on.cut, self.on.gone, self.on.win, self.on.place, self.on.text, self.on.frame, self.on.page, self.on.ready = (
                *want[1:4], *want[5:])
            for w in compare(b.nx, self.on, zlib.decompress(want[4]), shown_screen(M), c):
                self.fail('%s: %s' % (KIND.get(pc) or 'look', w))
            c['pictures compared'] += 1
            c['figures shown'] += len(want[1])
            c['figures of player 2'] += sum(1 for q in want[1] if q[1] == 1)


def interiors(patch):
    return {a + k for a, old, _new in patch.sites if a not in JUMPS for k in range(1, len(old))}


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """-> (Counter, examples[, states]); failures end in '!'."""
    from skoolkit.rzxplay import parse_rzx
    c, ex, states, inside = collections.Counter(), [], [], interiors(patch)
    if not patch.sites:
        raise ValueError('verify needs an applied patch')
    first = parse_rzx(rzx_path)[0].obj
    ram = first.ram(-1)
    peek = _banks_peek([ram[k * BANK:(k + 1) * BANK] for k in range(8)])
    pics = pictures(peek, patch.outline)
    o, fr = Original(pics, patch.model(pics, peek)), [0]

    def on_pc(pc, sim):
        if pc in inside and not elsewhere(pc, sim.memory):
            c['jump into a patched instruction!'] += 1
            return
        o.event(pc, sim)
        if collect and pc == FLIP and len(o.on.figs) > 2 and not o.ropes and sim.registers[12] and fr[0] > 700 * (len(states) + 1) and len(states) < collect:     # not-address: frames
            states.append(capture(sim))

    def frame(_sim):
        fr[0] += 1
    n, err = replay(rzx_path, WATCH | inside, on_pc, stop, frame)
    if err:
        c['the recording does not replay!'] += 1
        ex.append(str(err)[:100])
    tw, new = Twin(patch, o, c, ex), [True]

    def on_pc2(pc, sim):
        if pc in WATCH:
            tw.event(pc, sim)

    def prepare(sim):
        data_patches(patch, sim.memory)

    def frame2(_sim):
        tw.frame += 1
        if progress and tw.frame % 1000 == 0:
            progress(tw.frame, c)
        if sum(v for k, v in c.items() if k.endswith('!')) > 60:
            raise _Enough
    try:
        n2, err = replay(rzx_path, WATCH, on_pc2, stop, frame2, prepare)
        if err:
            c['the patched game does not replay!'] += 1
            ex.append(str(err)[:100])
        elif n2 != n or tw.k != len(o.looks):
            c['the patched game showed another number of pictures!'] += 1
    except _Enough:
        pass
    c['frames'] = tw.frame
    if not c['pictures compared'] or not c['pixels of the painting compared' if patch.painted else 'figure pixels compared']:
        c['nothing verified!'] += 1
    for k, v in tw.build.worst.items():
        c['T more than the original, worst: %s (report)' % k] = v
        c['T more than the original, mean: %s (report)' % k] = tw.build.hooks_t[k] // max(1, c['event: ' + k])
    return (c, ex, states) if collect else (c, ex)


class _Enough(Exception):
    pass


def replay(path, pcs, on_pc, stop=None, frame=None, prepare=None):
    """rzx.trace for a changed game: prepare(simulator) runs before the first instruction. -> (frames, None or the desync message)"""
    import types
    from skoolkit import SkoolKitError, rzxplay as rp
    from . import sk
    blocks = rp.parse_rzx(path)
    while blocks and not isinstance(blocks[-1].obj, rp.InputRecording):
        blocks.pop()
    ctx = rp.RZXContext(None)
    total = sum(len(b.obj.frames) for b in blocks if isinstance(b.obj, rp.InputRecording))
    ctx.total_frames = min(stop or total, total)
    ctx.tracefile = types.SimpleNamespace(write=lambda s: None)
    todo = [prepare]

    def hook(_tf, context, _fc, pc):
        if todo:
            (todo.pop() or (lambda sim: None))(context.simulator)
        if pc in pcs:
            on_pc(pc, context.simulator)
    if frame:
        ctx.screen = types.SimpleNamespace(draw=lambda *a: (frame(ctx.simulator), True)[1])
    opts = types.SimpleNamespace(cmio=False, python=False, quiet=True, stop=stop or 0, force=False)
    try:
        with sk.replay_hook(hook):
            for b in blocks:
                rp.process_block(b.obj, opts, 0, ctx)
                if ctx.stop:
                    break
    except SkoolKitError as e:
        return ctx.frame_count, str(e)
    return ctx.frame_count, None


def _banks_peek(banks):
    return lambda a, bank=7: banks[5][a - SCREEN] if a < 2 * BANK else banks[2][a - 2 * BANK] if a < 3 * BANK else banks[bank][a - 3 * BANK]


def capture(sim):
    M = sim.memory
    return [bytes(b) for b in M.banks], M.o7ffd, list(sim.registers)


# ---------------------------------------------------------------------------------------------
# Forced scenes: what the recording does not reach, played by both games from one state of it
# ---------------------------------------------------------------------------------------------

KEYS = {'SPACE': (0x7FFE, 1), 'ENTER': (0xBFFE, 1)}  # not-address: half-row port, bit
RIGHT, LEFT, DOWN, UP, FIRE = 1, 2, 4, 8, 16         # Kempston
QUIET = 2                                            # not-address: flips before the build's notes are complete


class Player:
    """The ports: a key schedule {frame: (Kempston bits, key names[, (address, value), ...])}, held to the next entry; what is behind the
    keys is written into the game's memory at that frame."""

    def __init__(self, sched, M):
        self.sched, self.M, self.now = sched, M, (0, ())

    def frame(self, n):
        self.now = self.sched.get(n, self.now)
        for a, v in self.now[2:] if n in self.sched else ():
            self.M[a] = v

    def read_port(self, regs, port):
        if port & 1:
            return self.now[0] if port & 0xE0 == 0 else 255
        v = 255
        for k in self.now[1]:
            p, bit = KEYS[k] if k in KEYS else k
            if not port >> 8 & ~p >> 8 & 255:        # the half-row's line is low
                v &= ~bit
        return v

    def write_port(self, regs, port, value, *a):
        if port & 0x8002 == 0:                       # not-address: the paging port's decoding
            self.M.out7ffd(value)


def play(state, pokes, sched, frames, on_pc, prepare=None, frame=None, watch=WATCH):
    """Run a state for so many frames, 128K timing without memory waits; on_pc(pc, simulator) before the watched instructions."""
    from skoolkit import CSimulator
    from skoolkit.pagingtracer import Memory
    from skoolkit.simulator import Simulator
    from . import sk
    banks, o7, regs = state
    M = Memory([bytearray(b) for b in banks], o7)
    M.convert()
    sim = (CSimulator or Simulator)(M, config={'frame_duration': FRAME_T, 'int_active': 0})
    R = sim.registers
    for k in range(min(len(R), len(regs))):
        R[k] = regs[k]
    P = Player(sched, M)
    sim.set_tracer(P)
    for a, v in pokes:
        M[a] = v
    if prepare:
        prepare(sim)

    def hook(_n, pc):
        if pc in watch:
            on_pc(pc, sim)
    end = FRAME_T
    for n in range(frames):
        P.frame(n)
        while R[25] < end:
            pc = sk.exec_frame(sim, 32, None, hook)
        end += FRAME_T
        while R[26]:
            if M[pc] == 0x76:                        # not-address: HALT
                R[24] = R[24] + 1 & 0xFFFF
                pc = 0
            if sim.accept_interrupt(R, M, pc) is not False:
                break
            pc = sk.exec_frame(sim, 1, None, hook)
        if frame:
            frame(n)
    return sim


def randomly(seed, frames, two=False):
    """Keys held for a while, now and then; two: player 2 joins and plays on the first Sinclair stick."""
    r, out, n = random.Random(seed), {}, 0
    if two:
        out[0], n = (0, ('SPACE',)), 12
        out[n] = (0, ())
    while n < frames:
        k = r.choice((LEFT, RIGHT, UP, DOWN)) | (FIRE if r.random() < .5 else 0)
        rows = []
        if two:
            for bit in (16, 8, 4, 2, 1):
                if r.random() < .3:
                    rows += [(0xEFFE, bit), (0xF7FE, bit), (0xDFFE, bit), (0xFBFE, bit)]      # not-address: half-row ports
            if r.random() < .5:
                rows.append((0x7FFE, 1))             # not-address: a half-row port
        out[n] = (k, tuple(rows))
        n += r.randrange(4, 30)
    return out


HIT = 0x9E                                           # not-address: a player's record, first byte: hit
SCENES = {
    'lost life': ([(S('local.players'), HIT), (S('local.lives'), 1)], {0: (0, ())}, 620),
    'game over': ([(S('local.players'), HIT), (S('local.lives'), 0)], {0: (0, ())}, 620),
    'time over': ([(S('local.clock'), 0), (S('local.clock') + 1, 2)], {0: (0, ()), 20: (LEFT, ()), 60: (RIGHT, ())}, 560),
    'pause': ([], {0: (0, ()), 10: (0, ('ENTER',)), 16: (0, ()), 90: (0, ('ENTER',)), 96: (0, ())}, 160),
    'two players': ([], randomly(7, 700, True), 700),
    'one player, random keys': ([], randomly(3, 700), 700),
}
# only for "Painted scenery": what is on show after a stage's start, and the pages outside the stages
BROKEN, JOINS, ALONE_2, ALONE_1 = 'bars break', 'player 2 joins a new stage', 'player 1\'s last life, player 2 goes on', 'player 2\'s last life, player 1 goes on'
TITLE, SUM_1, SUM_2, SUM_BOTH, END = 'title, map, a second game', 'bonus page, player 1', 'bonus page, player 2', 'bonus page, both players', 'the ending, the title'
LATE = ('the last digits of a stage', 'the last digits of a stage, a pass later')
WHO, LIVES, HITS = S('local.panel.players'), S('local.lives'), S('local.players')
NO_BALLS = tuple((S('local.ball.records') + 8 * k, 0) for k in range(24))      # not-address: 24 records of 8 bytes
A_SCORE = tuple((S('local.score.new') + k, 0x11) for k in range(3)) + ((S('local.score.is'), 255),)      # not-address: a 1 on each of six digits


def _sums(who, one, two, *more):
    """A stage is over with these players and lives: the bonus page, fire, the next stage"""
    return ([(WHO, who), (LIVES, one), (LIVES + 1, two), (STAGE_NO, 12), *NO_BALLS, *more], {0: (0, ()), 330: (FIRE, ('SPACE',)), 350: (0, ())}, 640)


SCENES_PAINTED = {
    **SCENES,
    BROKEN: ([], randomly(7, 460), 460),
    JOINS: ([(HITS, HIT), (LIVES, 1)], {0: (0, ()), 560: (0, ('SPACE',)), 572: (0, ())}, 700),
    ALONE_2: ([], {**randomly(5, 760, True), 40: (0, (), (HITS, HIT), (LIVES, 0), (LIVES + 1, 3))}, 760),
    ALONE_1: ([], {**randomly(5, 760, True), 40: (0, (), (HITS + 22, HIT), (LIVES, 3), (LIVES + 1, 0))}, 760),       # not-address: a player's record: 22 bytes
    TITLE: ([(HITS, HIT), (LIVES, 0)], {0: (0, ()), 560: (FIRE, ()), 580: (0, ()), 700: (FIRE, ()), 720: (0, ())}, 1000),      # up to the second game's tape
    SUM_1: _sums(1, 3, 0),
    SUM_2: _sums(6, 0, 3),
    SUM_BOTH: _sums(7, 3, 3),
    END: ([(STAGE_NO, 50), (S('local.ending.next'), 3), *NO_BALLS], {0: (0, ())}, 1000),
    LATE[0]: ([(HITS, HIT), (LIVES, 1)], {0: (0, ()), 560: (0, (), *A_SCORE, *NO_BALLS)}, 700),
    LATE[1]: ([(HITS, HIT), (LIVES, 1)], {0: (0, ()), 562: (0, (), *A_SCORE, *NO_BALLS)}, 700),
}
SEEN = {TITLE: ('title: the bubble', 'title: the mouth', 'aeroplane drawn', 'stage begins'), SUM_1: ('bonus page', 'stage painted'),
        SUM_2: ('bonus page', 'stage painted'), SUM_BOTH: ('bonus page', 'stage painted'), END: ('ending: a pass', 'ending: a text', 'title: the bubble'),
        ALONE_1: ('stage painted',), ALONE_2: ('stage painted',), LATE[0]: ('stage over', 'stage painted'), LATE[1]: ('stage over', 'stage painted')}


def scene(patch, state, name, speed=None, frames=None, c=None):
    """Both games through one forced scene. -> (Counter, examples)"""
    pokes, sched, n = SCENES_PAINTED[name]
    n = frames or n
    c, ex = collections.Counter() if c is None else c, []
    peek = _banks_peek(state[0])
    pics = pictures(peek, patch.outline)
    o = Original(pics, patch.model(pics, peek))
    play(state, pokes, sched, n, o.event)
    tw = Twin(patch, o, c, ex, speed)
    tw.skip = QUIET

    def tick(k):
        tw.frame = k
    play(state, pokes, sched, n, tw.event, lambda sim: data_patches(patch, sim.memory), tick)
    if tw.k != len(o.looks):
        tw.fail('another number of pictures', tw.k, len(o.looks))
    for a, w in KIND.items():
        if a != HANDLER or patch.painted:
            c['event: ' + w] += 0
    return c, ex


def unit_tests(patch, states, full=True):
    """The forced scenes, the hooks entered at every processor speed. -> Counter; failures end in '!'."""
    out = direct_cases(patch, states)
    for k, name in enumerate(SCENES_PAINTED if patch.painted else SCENES):
        st = states[k % len(states)] if name in SCENES else states[0]
        count = [k]

        def speed():
            count[0] += 1
            return count[0] % 4
        c, ex = scene(patch, st, name, speed)
        bad = {q: v for q, v in c.items() if q.endswith('!')}
        out['%s%s' % (name, '!' if bad or not c['pictures compared'] else '')] += c['pictures compared'] or 1
        for e in ex[:3]:
            out['  %s: %s' % (name, str(e)[:200])] += 1
        if name == 'game over' and not (c['event: text over the window'] and c['event: step of the wipe'] and c['event: screen cleared']):
            out['game over did not come!'] += 1
        if name == 'lost life' and not (c['event: step of the wipe'] and c['event: stage begins']):
            out['the lost life did not come!'] += 1
        if name in ('two players', JOINS) and not c['figures of player 2']:
            out['player 2 did not come!'] += 1
        if patch.painted and name in ('lost life', BROKEN, JOINS) and not c['pictures with the painting']:
            out['%s: the painting did not come!' % name] += 1
        for e in SEEN.get(name, ()) if patch.painted else ():
            if not c['event: ' + e]:
                out['%s: %s did not come!' % (name, e)] += 1
        if name == BROKEN and not c['pictures with a broken bar']:
            out['no bar broke!'] += 1
    return out


class _At:
    """A machine to enter a hook with: a captured state, one place, a few registers."""

    def __init__(self, state, pc, sp=None, bank=None):
        from skoolkit.pagingtracer import Memory
        self.memory = Memory([bytearray(b) for b in state[0]], state[1] if bank is None else state[1] & ~7 | bank)
        self.memory.convert()
        self.registers = list(state[2])
        self.registers[24] = pc
        if sp:
            self.registers[12] = sp


def direct_cases(patch, states):
    """The hooks of places the forced scenes do not reach: the aeroplane at every place, a clear with every sprite on, a stage's start with
    the pattern memory spoilt."""
    peek = _banks_peek(states[0][0])
    out, pics = collections.Counter(), pictures(peek, patch.outline)
    b, on = Build(patch), Show(pics, patch.model(pics, peek))
    if patch.painted:
        out.update(painted_cases(patch, states[0], b))
    on.win, bad = WHOLE, []
    for k, x in enumerate(range(94, 236)):           # not-address: the recording's own places
        q = _At(states[0], PLANE, PLANE_PIC, 1)
        q.memory[PLANE_X], q.memory[PLANE_Y] = x, y = x, 12 + 109 * (k % 3) // 2     # not-address: lines
        bad += b.both(PLANE, q, k % 4)
        on.figs = [(('plane', 0), 9, 8 + (x & 0xFE), 8 + y)]
        if layer(b.nx) != on.draw()[0]:
            bad.append('the aeroplane is not where the model has it')
    out['aeroplane' + ('!' if bad else '')] += k + 1
    out['  aeroplane: %s' % bad[:1]] += 1 if bad else 0
    bad = []
    for k in range(4):
        b.nx.attrs[:] = [[40, 60, 0, 0xC0, 0x80] for _ in range(128)]      # not-address: any place
        b.nx.l2on = patch.painted
        bad += b.both(CLEAR, _At(states[0], CLEAR), k)
        if any(a[3] & 0x80 for a in b.nx.attrs):
            bad.append('sprites left on')
        if b.nx.l2on:
            bad.append('Layer 2 left on')
    out['every sprite off at a clear' + ('!' if bad else '')] += 4
    out['  clear: %s' % bad[:1]] += 1 if bad else 0
    bad = []
    for k in range(4):
        b.nx.pattern[:] = b'\x55' * len(b.nx.pattern)
        bad += b.both(STAGE, _At(states[0], STAGE), k)
        n, sent = 128 * patch.plan.used, patch.extra_banks[PAT_BANK]
        if patch.painted:                            # the pack's: two pages of them
            n, sent = len(b.nx.pattern), b''.join(bytes(b.nx.pages[2 * PAT_BANK + k]) for k in range(2))
        if b.nx.pattern[:n] != sent[:n]:
            bad.append('patterns missing')
        if b.nx.clip != [X0, X1 - 1, Y0, Y1 - 1]:
            bad.append('another window')
    out['patterns sent for a stage' + ('!' if bad else '')] += 4
    out['  stage: %s' % bad[:1]] += 1 if bad else 0
    return +out


def painted_cases(patch, state, b):
    """All 51 pictures with this state's bars and ladders; then a pack with one damaged entry: the game's own picture must be to be seen
    in the window, or the whole screen the game's own."""
    out, bad, model = collections.Counter(), [], patch._model
    q = _At(state, HANDLER)
    lists = (*pp.broken(q.memory)[:2], frozenset())       # at a stage's start every bar is there
    window = lambda nx: [bytes(nx.pages[pp.L_SHOW + (y >> 5)][(y & 31) * 256 + X0:(y & 31) * 256 + X1]) for y in range(Y0, Y1)]
    for n in range(pp.STAGES):
        q.memory[STAGE_NO] = n
        bad += b.both(STAGE, _At(state, STAGE), n % 4) + b.both(HANDLER, q, n % 4)
        if window(b.nx) != model.canvas(n, *lists):
            bad.append('stage %d: another picture' % (n + 1))
    out['pictures of the stages' + ('!' if bad else '')] += pp.STAGES
    out['  stages: %s' % bad[:2]] += 1 if bad else 0
    for n, (a, stage, who) in enumerate(((0x45, 5, 1), (0x0E, 9, 1), (0x0E, 13, 1), (0x0E, 14, 6), (0x0E, 13, 7), (0x33, 51, 1))):      # not-address: the clears
        for whole in (True, False):
            p = copy.copy(patch)
            if not whole:
                p.pack = pp.damaged(patch.pack, 4, n)
            d, z, bad = Build(p), _At(state, CLEAR), []
            z.registers[0], z.memory[STAGE_NO], z.memory[WHO] = a, stage, who
            for speed in range(4 if whole else 1):
                bad += d.both(CLEAR, z, speed)
                if whole:
                    bad += model.compare_page(d.nx, (n, None, None, None, 0, 0), out)
            if not whole and (d.nx.l2on or d.nx.pals[0].get(17, d.nx.BORDER) != d.nx.BORDER):      # not-address: the border's blue
                bad.append('the game\'s page is hidden')
            what = '%s: %s%s' % ('page' if whole else 'damaged', pp.OUTSIDE[n], '!' if bad else '')
            out[what] += 1
            out['  %s: %s' % (what, bad[:2])] += 1 if bad else 0
    for what, change in (('the opening picture, then the title', None), ('damaged: opening', lambda p: pp.damaged(p, 4, pp.OPENING)),
                         ('the opening picture, a damaged title', lambda p: pp.damaged(p, 4, pp.TITLE))):
        p, z, bad = copy.copy(patch), _At(state, CLEAR), []
        p.pack = change(patch.pack) if change else patch.pack
        z.registers[0], z.memory[STAGE_NO] = 0x45, 5           # not-address: the title's clear
        d = Build(p, opening=True)
        bad += model.start(d.nx, what != 'damaged: opening') + d.start_bad + ['the game\'s colours are not back'] * (d.start_colours != patch.kept)
        was, n = [bytes(d.nx.pages.get(pp.L_OPEN + k, b'')) for k in range(6)], d.nx.colours_to[5]
        bad += d.both(CLEAR, z)
        if what == 'the opening picture, a damaged title':
            if d.nx.l2on or d.nx.pals[0].get(17, d.nx.BORDER) != d.nx.BORDER:      # not-address: the border's blue
                bad.append('the game\'s title is hidden')
        else:
            bad += model.compare_page(d.nx, (pp.TITLE, None, None, None, 0, 0), out)
        if not change and (was != [bytes(d.nx.pages[pp.L_OPEN + k]) for k in range(6)] or d.nx.colours_to[5] != n + 256):
            bad.append('the opening picture does not stay until the title is there')
        out[what + ('!' if bad else '')] += 1
        out['  %s: %s' % (what, bad[:2])] += 1 if bad else 0
    del out['pictures of the painted pages']
    for kind, number, what in ((0, 12, 'the place'), (2, 0, 'the bars'), (1, 0, 'the panel'), (3, 0, 'the figures')):
        bad, p = [], copy.copy(patch)
        p.pack, p._model = pp.damaged(patch.pack, kind, number), None
        d = Build(p)
        q.memory[STAGE_NO] = 12                      # not-address: stage 13
        bad += d.both(STAGE, _At(state, STAGE)) + d.both(HANDLER, q)
        see, key = window(d.nx) if kind != 1 else None, bytes((pp.CLEAR,)) * (X1 - X0)
        if kind == 1 and d.nx.l2on:
            bad.append('Layer 2 is on without a panel')
        if kind in (0, 2) and any(r != key for r in see):
            bad.append('the game\'s picture is hidden')
        if kind == 3 and see != model.canvas(12, *lists):
            bad.append('another picture')
        out['damaged: %s%s' % (what, '!' if bad else '')] += 1
        out['  damaged: %s' % bad[:2]] += 1 if bad else 0
    return +out


DIRECT = 'direct'


# ---- broken builds ------------------------------------------------------------------------------------------------------

def _without(patch, *addrs):
    q = copy.copy(patch)
    q.sites = [s if s[0] not in addrs else (s[0], s[1], s[1]) for s in patch.sites]
    return q


def _code(patch, sym, old, new, n=0):
    """The n-th run of the bytes old behind a label of the hook code becomes new."""
    q, page = copy.copy(patch), bytearray(patch.page)
    at = patch.syms[sym] - 0x2000                    # not-address: the ROM copy's upper half
    for _ in range(n + 1):
        k = page.index(old, at)
        at = k + 1
    page[k:k + len(new)] = new
    q.page = bytes(page)
    return q


def _start(patch, old, new):
    """The start-up's bytes old behind p_setup become new"""
    q, at = copy.copy(patch), patch.syms['p_setup'] - patch.syms['setup']
    k = patch.stub_extra.index(old, at)
    q.stub_extra = patch.stub_extra[:k] + new + patch.stub_extra[k + len(old):]
    return q


def _seen(patch):
    """The build has the game's opening picture with its colours"""
    q = copy.copy(patch)
    q.start_cells = patch.kept
    return q


def _reader(patch, sym, old, new, n=0):
    """The same as _code in the pack reader's page"""
    q, at = copy.copy(patch), int(load_profile()['pack_hooks']['syms'][sym], 16) - pp.PACK_BASE
    for _ in range(n + 1):
        k = patch.pack_page.index(old, at)
        at = k + 1
    q.pack_page = patch.pack_page[:k] + new + patch.pack_page[k + len(old):]
    return q


def _stopped(patch, sym):
    """A part of the hooks that does nothing: RET at its label"""
    q, page = copy.copy(patch), bytearray(patch.page)
    page[patch.syms[sym] - 0x2000] = 0xC9            # not-address: the ROM copy's upper half
    q.page = bytes(page)
    return q


def _pack(patch, change, *a):
    q = copy.copy(patch)
    q.pack = change(patch.pack, *a)
    return q


def painted_negatives(patch, peek):
    """The same for "Painted scenery": each part of the painting left out or wrong"""
    other, bars, over = _pack(patch, pp.swapped, 0), _pack(patch, pp.swapped, 2), 'game over'
    back = b'\x16\x03\xCD', b'\x16\x02\xCD'          # LD D,J_BACK: J_DARK
    return [('a broken bar stays in the painting', _stopped(patch, 'p_gone'), BROKEN),
            ('the wipe leaves the painting', _stopped(patch, 'p_step'), LATE),
            ('the title is wiped in other columns', _code(patch, 'p_step', b'\xE6\x07', b'\xE6\x03'), TITLE),
            ('the letters stay after the text', _stopped(patch, 'p_heal'), 'lost life'),
            ('the numbers of the panel stand still', _stopped(patch, 'p_panel'), 'lost life'),
            ('a wrong digit in the panel', _code(patch, 'p_panel', b'\xE6\x0F\xC6', b'\xE6\x07\xC6'), 'lost life'),
            ('HIT FIRE stays when player 2 plays', _stopped(patch, 'p_join'), JOINS),
            ('the picture never comes on', _stopped(patch, 'p_show'), 'lost life'),
            ('Layer 2 left on after a clear', _stopped(patch, 'p_layer'), DIRECT),
            ('a wrong figure colour', _pack(patch, pp.figures_changed, 'colours'), 'lost life'),
            ('mirrored players not turned', _pack(patch, pp.figures_changed, 'turned'), 'one player, random keys'),
            ('another stage\'s place', other, 'lost life'),
            ('the bars of another time of day', bars, 'lost life'),
            ('no painted letters', _without(patch, *TEXTS), over),
            ('the last digits of a stage are not drawn', _without(patch, OVER), LATE),
            ('the bubble stays empty', _without(patch, SAY), TITLE),
            ('the mouth stays closed', _without(patch, MOUTH), TITLE),
            ('no sums on the bonus page', _without(patch, SUMS), SUM_1),
            ('the ending stands still', _without(patch, RIDE), END),
            ('no words in the ending', _without(patch, TELL), END),
            ('a page\'s colours stay for the frame', _code(patch, 'p_frame', *back), SUM_1),
            ('another page', _pack(patch, pp.swapped, 4), SUM_1),
            ('the game\'s opening picture before the painted one', _seen(patch), DIRECT),
            ('the game\'s colours do not all come back', _start(patch, b'\x01\x00\x03\xED\xB0', b'\x01\xFF\x02\xED\xB0'), DIRECT),      # LD BC,768: 767
            ('the opening picture goes before the title is there', _reader(patch, 'outside', b'\xFE\x07', b'\xFE\x08'), DIRECT),
            ('the start-up spoils the opening picture\'s colours', _reader(patch, 'panel', b'\xB7\xCC', b'\xB7\xCD'), DIRECT)]      # OR A; CALL Z: CALL NN


def negative_patches(patch, peek):
    """[(name, broken patch, the scene that must show it, or some of them)]"""
    if patch.painted:
        return painted_negatives(patch, peek)
    y = patch.syms
    flips = bytearray(patch.hook_page_data)
    for n in range(P_PLAYER, P_PLAYER + 32):
        flips[PICS + 8 * n + 3] = 0
    turned = copy.copy(patch)
    turned.hook_page_data = bytes(flips)
    plain = copy.copy(patch)
    lay = Layout(peek, False, patch.cmap)
    plain.hook_page_data, plain.extra_banks = lay.page, {**patch.extra_banks, PAT_BANK: lay.data}
    setup = bytearray(patch.stub_extra)
    setup[y['palette'] - y['setup'] + INK] ^= 0x03
    colour = copy.copy(patch)
    colour.stub_extra = bytes(setup)
    play_, over = 'one player, random keys', 'game over'
    return [('balls still drawn on the ULA', _without(patch, LINES[0]), play_),
            ('players still drawn on the ULA', _without(patch, LINES[3]), play_),
            ('ropes left in the picture', _without(patch, *STORES[:8]), play_),
            ('sprites left on after a clear', _without(patch, CLEAR), DIRECT),
            ('a text does not cover the figures', _without(patch, *TEXTS), over),
            ('the wipe leaves the figures', _without(patch, STEP), over),
            ('patterns not sent again for a new stage', _without(patch, STAGE), DIRECT),
            ('no aeroplane', _without(patch, PLANE), DIRECT),
            ('mirrored players not turned', turned, play_),
            ('outline missing', plain, play_),
            ('a wrong figure colour', colour, play_),
            ('player 2 in player 1\'s colour', _code(patch, 'n_fig', b'\xE6\x10', b'\xE6\x00'), 'two players'),
            ('R not given back', _code(patch, 'e_show', b'\xED\x4F', b'\x00\x00'), play_),
            ('the wipe\'s columns not turned to the sprite\'s place', _code(patch, 'e_step', b'\xE6\x07', b'\xE6\x00'), over)]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def boot_check(nex, z80, patch):
    """Boot the .nex through its start-up, with and without NEXLOAD: at the snapshot's PC every register and every RAM byte is the
    snapshot's own (patched bytes included), the start-up tail apart; the other banks, the pictures and the hooks' page are in place."""
    from . import nextboot, z80tonex as zt
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(str(z80))
        p = copy.deepcopy(patch)
        p.apply(s)
        try:
            st = nextboot.boot(str(nex), s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game', str(e)[:120]))
            continue
        R, mem = st['R'], st['mem']
        got = [R[k] for k in range(12)] + [R[12]] + [R[k] for k in range(16, 24)] + [R[14], R[27], R[26]]
        want = [s.a, s.f, s.bc >> 8, s.bc & 255, s.de >> 8, s.de & 255, s.hl >> 8, s.hl & 255, s.ix >> 8, s.ix & 255, s.iy >> 8, s.iy & 255,
                s.sp, s.a_, s.f_, s.bc_ >> 8, s.bc_ & 255, s.de_ >> 8, s.de_ & 255, s.hl_ >> 8, s.hl_ & 255, s.i, s.im, s.iff1]
        if got != want:
            bad.append((nexload, 'registers', [(k, a, b) for k, (a, b) in enumerate(zip(got, want)) if a != b][:4]))
        ram = bytearray(s.banks[5] + s.banks[2] + s.banks[s.port7ffd & 7])
        if p.painted:
            ram[ATTR - BANK:ATTR - BANK + 768] = p.kept       # not-address: cells of a screen
        diffs = [a for a in range(BANK, 4 * BANK) if mem[a] != ram[a - BANK] and not TAIL <= a < TAIL + TAIL_N and not s.sp - 8 <= a < s.sp]
        if diffs:
            bad.append((nexload, 'RAM differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
        half = BANK // 2
        for b, d in list(s.banks.items()) + list(p.extra_banks.items()):
            if b == 5 and p.painted and any(rc.banks(open(nex, 'rb').read())[5][ATTR - SCREEN:][:768]):       # not-address: the colour cells
                bad.append((nexload, 'the build shows the game\'s opening picture'))
            if b == ALT_BANK:                        # the start-up's registers lie in front of the line table
                k = REGS - 0x2000                    # not-address: the ROM copy's upper half
                if any(bytes(st['pages'][ALT_PAGE][q]) != p.page[q] for q in (slice(0, k), slice(k + 32, half))):
                    bad.append((nexload, 'the ROM copy is not in place'))
            elif b == pp.PACK_BANK and p.painted:    # the reader has run once, without a pack: its variables and its stack have changed
                if pp.outside_variables(bytes(st['pages'][pp.PACK_PAGE])) != pp.outside_variables(d[:half]):
                    bad.append((nexload, 'the pack reader is not in place'))
            elif b not in (5, 2, s.port7ffd & 7) and any(k in st['pages'] and bytes(st['pages'][k]) != bytes(d[(k & 1) * half:][:half]) for k in (2 * b, 2 * b + 1)):
                bad.append((nexload, 'bank %d is not in place' % b))
        if p.sprites and bytes(st['pages'][STATE][:len(p.hook_page_data)]) != p.hook_page_data:
            bad.append((nexload, 'the hooks\' page is not in place'))
    return bad


BUILDS = (('Plain', '.nex', dict(sprites=False)), ('Sprites', '_sprites.nex', {}),
          ('Yellow', '_yellow.nex', dict(look=YELLOW)), ('Magenta', '_magenta.nex', dict(look=MAGENTA)))


def st_music():
    """The Atari ST version's tunes ($NEXCLASH_MUSIC), or None"""
    at = pm.folder()
    return pm.Music(os.path.join(at, pm.FILE)) if at else None


def painted_pack(z80):
    """The picture pack from the paintings ($NEXCLASH_PAINTINGS) -> (its bytes, its entries, the painted Layout), or None"""
    from .z80tonex import Z80Snapshot
    paint = pp.folder()
    if not paint:
        return None
    peek = _peeker(Z80Snapshot(str(z80)))
    data, made, _figs, plan = pp.picture_pack(paint, pictures(peek), lambda figs: Layout(peek, paint=figs))
    return data, made, plan


def build(z80, out, name, say=print, stages=None):
    """-> (all well, the default build's Patch, the picture pack or None)"""
    from . import z80tonex as zt
    ok, first, pack, builds, page, music = True, None, painted_pack(z80), BUILDS, None, st_music()
    if pack:
        page = pp.reader_page(load_profile()['pack_hooks'], os.environ.get('NEXCLASH_PACK_PATH') or None)
        builds += (('Painted', '_painted.nex', dict(painted=True)),)
        with open(os.path.join(str(out), name + '.nxb'), 'wb') as f:
            f.write(pack[0])
        say('Pack      : %s.nxb  %d bytes, %d entries, places of %d to %d bytes, %d patterns' % (
            name, len(pack[0]), len(pack[1]), min(m['length'] for m in pack[1] if m['kind'] == 0), max(m['length'] for m in pack[1] if m['kind'] == 0),
            pack[2].used))
    if music:
        builds += (('Music', '_music.nex', dict(music=music)),)
    for label, end, how in builds:
        how = dict(how, stages=stages, pack_page=page if label != 'Plain' else None, pack=pack and pack[0], music_room=bool(music))
        p = Patch(**how)
        path = os.path.join(str(out), name + end)
        zt.convert(str(z80), path, TAIL, True, quiet=True, patch=p, keep_printer_buffer=True)
        bad = boot_check(path, z80, Patch(**how))
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path), hashlib.md5(open(path, 'rb').read()).hexdigest(),
                                        'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        ok = ok and not bad
        first = p if label == 'Sprites' else first
    toggles = {}                                     # the outline's on/off option: figpaint, from the patterns
    for menu, end, what in BALLS_MENU:
        toggles[menu] = {'logic': False, 'what': what + '; the default build has bright white ones, black inside', 'default': name + end, 'loading': None, 'colours': {}}
    if pack:
        toggles[pp.TOGGLE] = {'logic': False, 'what': 'the places, bars, ladders and figures painted, from the .nxb beside the patch',
                              'default': name + '_painted.nex', 'loading': None, 'colours': {}}
    if music:
        toggles[pm.TOGGLE] = {'logic': False, 'what': 'the tunes of the Atari ST version on the second AY in place of the game\'s own; its effects stay',
                              'default': name + '_music.nex', 'loading': None, 'colours': {}}
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    build.music = music
    return ok, first, pack


def _proof(patch, r, which, peek, stop, first, controls, say):
    """One build over one recording, its forced scenes, its broken builds -> all well"""
    c, ex, states = verify(patch, r, stop=stop, collect=3)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not states:
        fails['no state for the forced scenes'] = 1
    if patch.painted and not c['pictures with the painting']:
        fails['no picture with the painting'] = 1
    u = unit_tests(patch, states) if states else collections.Counter()
    fails.update({k: v for k, v in u.items() if k.endswith('!')})
    outcome = {}
    for nm, q, where in negative_patches(patch, peek):
        if not states:
            outcome[nm] = None
            continue
        if where == DIRECT:
            outcome[nm] = any(x.endswith('!') for x in direct_cases(q, states))
            continue
        outcome[nm] = None
        for w, st in [(w, st) for w in ((where,) if isinstance(where, str) else where) for st in states]:
            nc, _ = scene(q, st, w, frames=300 if w.startswith(('one', 'two')) else None)     # not-address: frames
            if nc['pictures compared']:
                outcome[nm] = any(x.endswith('!') for x in nc)
            if outcome[nm]:
                break
    was = {which + k: None if fails else v for k, v in outcome.items()}      # the build itself fails: its controls do not count
    controls.update(runchecks.over_windows([controls, was]))
    missed = [k for k, v in outcome.items() if not v]
    if missed:
        fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
    if first:
        v = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible colour cells checked'], 0 if not fails else 1, 0, VIS_ZERO)
        if v.get('status') == 'fail':
            fails['visible colour cells: %s' % v.get('why')] = 1
    if which:
        say('Build     : %s' % which.rstrip(': '))
    say('Unit      : %d pictures of forced scenes (%s); negative controls: %d of %d caught' % (
        sum(v for k, v in u.items() if not k.startswith('  ')), ', '.join('%s %d' % q for q in sorted(u.items()) if not q[0].startswith('  ')),
        len(outcome) - len(missed), len(outcome)))
    for k in sorted(u):
        if k.startswith('  '):
            say('          %s' % k[:240])
    say('Visible   : method: %s; %d cells checked, 0 with a figure\'s colour in the build, 0 in the original (%s)' % (
        VIS_METHOD, c['visible colour cells checked'], VIS_ZERO))
    say('Verify    : %s  %d frames, %d pictures, %d figures, %d figure pixels -> %s' % (
        os.path.basename(str(r)), c['frames'], c['pictures compared'], c['figures shown'], c['figure pixels compared'],
        'IDENTICAL' if not fails else 'FAILED %s' % str(fails)[:600]))
    for k in sorted(c):
        if not k.endswith('!') and k not in ('frames', 'pictures compared', 'figures shown', 'figure pixels compared'):
            say('            %s: %d' % (k, c[k]))
    for e in ex[:12]:
        say('            %s' % str(e)[:300])
    return not fails


def auto_music(music, z80, recordings, stop, stages, page, say):
    """"Atari ST music": its bytes beside every other line, then the recordings (pang_music_check.py)"""
    from . import pang_music_check as mc
    from .z80tonex import Z80Snapshot

    def banks(**how):
        s, p = Z80Snapshot(str(z80)), Patch(stages=stages, pack_page=page, music_room=True, **how)
        p.apply(s)
        return {**s.banks, **p.extra_banks}
    table = S('local.tune.places')
    if bytes(Z80Snapshot(str(z80)).banks[4][table - 3 * BANK:][:len(pm.PLACES)]) != bytes(pm.PLACES):
        raise ValueError('the game has another table of places')
    kinds = [('the default', {}), ('Balls yellow', dict(look=YELLOW)), ('Balls magenta', dict(look=MAGENTA)), ('No figure outlines', dict(outline=False))]
    kinds += [(pp.TOGGLE, dict(painted=True))] if page else []
    bad = mc.apart([(n, banks(**how), banks(music=music, **how)) for n, how in kinds])
    say('Music     : its bytes beside %d other lines -> %s' % (len(kinds) - 1, bad or 'the same, and none of theirs'))
    p = Patch(music=music, stages=stages, pack_page=page)
    p.apply(Z80Snapshot(str(z80)))
    return all([mc.report(p, r, say, stop, not i) for i, r in enumerate(recordings)]) and not bad


def auto(a, z80, name, out, say):
    from .z80tonex import Z80Snapshot
    say('Game      : %s' % name)
    say('Engine    : %s (figures drawn onto the ROM; sprites set at the game\'s own flip)' % NAME)
    stages = None
    if getattr(a, 'tape', None):
        stages = stage_banks(a.tape[0])
        z80, given = os.path.join(str(out), name + '_start.z80'), z80
        with open(z80, 'wb') as f:
            f.write(fed_start(given))
        a.tape = []
        say('Stages    : %d bytes in banks %d-%d; the start %s copies them, no tape and no prompts' % (
            sum(STAGE_LEN), STAGE_BANK, STAGE_BANK + 3, os.path.basename(z80)))
    ok, patch, pack = build(z80, out, name, say, stages)
    if pack:
        from . import nxb
        a.nxc_pack = nxb.declare(pack[0], pack[1], pp.TOGGLE, pp.PACK_BANK, path=os.environ.get('NEXCLASH_PACK_PATH') or None,
                                 rebuild='NEXCLASH_PAINTINGS=<folder of the paintings> python nexclash.py auto <game>.z80 writes <game>.nxb beside the builds')
    say('Patterns  : %d of 128 in the sprite memory from the start; the rest for figures cut by a text or a wipe' % patch.plan.used)
    proofs = [('', patch)]
    if pack:
        painted = Patch(painted=True, stages=stages, pack_page=patch.pack_page, pack=pack[0])
        painted.apply(Z80Snapshot(str(z80)))
        proofs.append((pp.TOGGLE + ': ', painted))
    peek, controls = _peeker(Z80Snapshot(str(z80))), {}
    for i, r in enumerate(list(a.rzx or [])):
        for which, q in proofs:
            ok = _proof(q, r, which, peek, getattr(a, 'quick', None), i == 0 and not which, controls, say) and ok
    if build.music:
        ok = auto_music(build.music, z80, list(a.rzx or []), getattr(a, 'quick', None), stages, patch.pack_page, say) and ok
    if a.rzx:
        runchecks.negatives(runchecks.RUN, controls)
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
