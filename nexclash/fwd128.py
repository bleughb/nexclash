"""Fantasy World Dizzy 128K - opt-in rework 'v128' of Dean Woodyatt's generic TID build of Fantasy World Dizzy (Jon
Attree, 2026-11-05).

Dean's generic TID builder (nexclash/build.py TidPatch, templates.json 'slot1' hooks, identify.py's profile; untouched,
still his record's build of the 48K snapshot) applied to the game's 128K release, whose interrupt handler plays the AY
music from bank 3 (0x6176 pages it in: CALL 0xC003). The 48K-128K program is one program: identify() finds the same
profile in banks 5, 2 and 0 as in Dean's 48K snapshot, and every patch site holds the same bytes. What this module adds,
and nothing else:
  - the detector and apply() for the 128K snapshot (banks 5 / 2 / 0 patched; bank 0 is paged at 0xC000 in play);
  - the start-up tail and a speed latch in the printer buffer 0x5B00-0x5BFF, which on a 128K machine holds ROM 0's
    paging routines this game never calls: the verifier fails any read or write of it by the game (Dean's 48K build
    used the zeroed buffer the same way); the alt ROM hooks at 0x386E as Dean's, in the whole alt ROM image: the
    build's own complete image 1 (Sinclair's ROM + the hook bytes, in bank 12, as tid128 and Cauldron: no bank 47);
  - a 128K-capable copy of the generic TID verifier (nexclash/verify.py, which is 48K only) that ends the interrupt event
    where the hook hands over to the sound routine 0x6176 (which pages bank 3: both runs are the same from there),
    fails any bank paging inside an event, the alt ROM hook bytes read by the game, and a hook exit at another speed;
  - the hook-speed pass (CODEX-HOOK-SPEED, pace ORIGINAL): the plot site goes to a wrapper that latches the incoming
    speed (NR 7 bits 1:0), runs Dean's plot hook (four sprites' attributes) at 28 MHz and writes the latched speed back
    before it hands over to the game's own plotter, which keeps its own speed (card patch.restore-speed). The other
    four hooks (erase, wipe, ISR hide, box) are one to three NEXTREGs each, shorter than a speed switch: they never
    touch NR 7 and run at the incoming clock;
  - the every-site clock matrix and its negative, a forced 3.5 MHz exit.

    python nexclash.py auto FWD128.z80 --rzx R1 --rzx R2 --no-record
"""
import collections
import copy
import hashlib
import json
import os

from . import build as B
from . import dizzy_series as DS
from . import dizzy_sheets as DSH
from . import sprites as S
from . import tid_box as TB
from . import tid_layer2 as TL
from .identify import identify
from .sprites import patterns_for
from .verify import REGS as CMP        # registers compared (verify.py's: all but R, T, MEMPTR)
from .detectors import fwd128__flat as _flat

SOUND_TICK = 0x6176         # CALL 24950 at 0xF8ED in the game ISR: pages bank 3, CALL 0xC003 (the AY player)
PRINTER = (0x5B00, 0x5C00)  # 128K ROM 0's paging routines: the tail at 0x5B00, the latch at 0x5BFF; game access fails
LATCH = 0x5BFF
DECISIONS = {'engine': 'fwd128', 'base': "Dean's generic TID build (build.TidPatch, templates.json slot1 hooks, identify's "
             "profile)", 'input': 'the 128K release (AY music from bank 3 in the game ISR)',
             'strategy': 'altrom: hooks at 0x386E in alt ROM image 1 (Sinclair\'s ROM + the hook bytes); tail at 0x5B00 '
                         'and the speed latch at 0x5BFF in the printer buffer the game never touches; plot hook at 28 MHz'}


def load_profile(snap):
    return identify(_flat(snap.banks if hasattr(snap, 'banks') else snap.memory.banks))


def _wrap_plot(t_plot):
    """DI, latch NR 7's programmed speed (port 0x243B / 0x253B, bits 1:0), NEXTREG 7,3, JP Dean's plot hook. Keeps
    every register and flag; 4 bytes of stack. 27 bytes."""
    return bytes([0xF3, 0xF5, 0xC5, 0x01, 0x3B, 0x24, 0x3E, 0x07, 0xED, 0x79, 0x04, 0xED, 0x78, 0xE6, 0x03,
                  0x32, LATCH & 0xFF, LATCH >> 8, 0xED, 0x91, 0x07, 0x03, 0xC1, 0xF1, 0xC3, t_plot & 0xFF, t_plot >> 8])


def _wrap_exit(plotter):
    """The latched speed back, then the game's plotter (Dean's hook ended JP plotter). 11 bytes."""
    return bytes([0xF5, 0x3A, LATCH & 0xFF, LATCH >> 8, 0xED, 0x92, 0x07, 0xF1, 0xC3, plotter & 0xFF, plotter >> 8])


EXIT_RESTORE = 1            # offset of LD A,(latch) / NEXTREG 7,A in _wrap_exit (forced35 replaces it)
JP_PLOTTER = 83             # offset of T_PLOT's JP PLOTTER in templates.json slot1 'patch' (fix PLOTTER [84])

# v1.5 (player report 2026-12-20): the upside-down world and the message boxes. The game's 0xF879 reverses the play
# area rows 48-183 in its row table 0x6244 (Australia, after the well: F943 wanted, F942 current); its plotter draws
# Dizzy through that table, so he is upside down there and Dean's plot hook, which places the sprites from the game's Y
# as if the table were plain, showed him upright on the ceiling. Dean's box hook hid Dizzy for every message box, also
# the ones clear of him, where the original keeps him on screen ("when you use items, Dizzy disappears").
V15_ENV = 'NEXCLASH_FWD_V15'   # '1': the v1.5 hooks (reworks v15, v15_enhanced); unset: every older rework unchanged
STORE = 0x5BFD              # the plot's X (game units) at 0x5BFD, Dizzy's top screen row at 0x5BFE: the box hook's test
ROWTAB = 0x6244             # the game's row table (2 bytes a row); row 48's high byte 0x40, 0x57 when 0xF879 reversed it
FLIP_ROW, FLIP_HI = ROWTAB + 2 * 48 + 1, 0x57
BOX_ROWS, BOX_BYTES, BOX_Y = 0xF3A4, 0xF3B0, 0xF3CB   # the box clear 0xF387's row count, width (bytes) and top row
BOX_CODE = bytes.fromhex('3acaf3c604cb3f32acf33acbf3c6105f1600cb23cb12dd214462dd190e00dd6e00dd6601110000190600')


def _wrap_fix():
    """Dean's plot hook ends here (registers the game's: E = X, L = Y + 1), before the speed restore: keep the X and the
    top screen row for the box hook; in the upside-down world (row 48's table entry is row 183's) put the four
    sprites where the plotter's table draws Dizzy, Y-mirrored: frame row j at screen row 263 - L - j, so the bottom
    patterns (sprites 2, 3) at Y 264 - L and the top ones (0, 1) at 280 - L, X and X8 as Dean's. 112 bytes."""
    sx, st = STORE, STORE + 1
    head = bytes([0xF5, 0xC5, 0xD5, 0xE5, 0x7B, 0x32, sx & 255, sx >> 8,
                  0x3A, FLIP_ROW & 255, FLIP_ROW >> 8, 0xFE, FLIP_HI])
    plain = bytes([0x7D, 0xD6, 0x20, 0x32, st & 255, st >> 8])
    flip = bytearray([0x3E, 0xE8, 0x95, 0x32, st & 255, st >> 8, 0x4D,
                      0x6B, 0x26, 0x00, 0x29, 0x29, 0x11, 0x20, 0x00, 0x19,     # HL = 4X + 32 (the left sprites' X)
                      0x7C, 0xF6, 0x04, 0x57,                                    # D = left X8 | Y mirror
                      0x7D, 0xC6, 0x10, 0x7C, 0xCE, 0x00, 0xF6, 0x04, 0x5F,     # E = right X8 | Y mirror
                      0x3E, 0x08, 0x91, 0x47, 0x3E, 0x18, 0x91, 0x4F])          # B = 264 - L, C = 280 - L
    for n, y, a2 in ((0, 0x79, 0x7A), (1, 0x79, 0x7B), (2, 0x78, 0x7B), (3, 0x78, 0x7A)):
        flip += bytes([0xED, 0x91, 0x34, n, y, 0xED, 0x92, 0x36, a2, 0xED, 0x92, 0x37])
    return head + bytes([0x28, len(plain) + 2]) + plain + bytes([0x18, len(flip)]) + bytes(flip) + \
        bytes([0xE1, 0xD1, 0xC1, 0xF1])


def _wrap_box(org, box_cont, box_var):
    """The box clear's first instruction (LD A,(box_var)), then the box clear: sprites off only when the box's cleared
    bytes (its rows through the row table, its byte columns) meet the 32 x 32 sprite box of the last plot, as the
    original's box covers Dizzy only there. 125 bytes at org."""
    sx, st = STORE, STORE + 1
    ypix = org + 103
    c = [0xC5, 0xD5, 0xE5, 0x3A, BOX_Y & 255, BOX_Y >> 8, 0xC6, 0x10, 0x6F, 0x26, 0x00, 0x29,
                   0x11, ROWTAB & 255, ROWTAB >> 8, 0x19, 0xE5, 0xCD, ypix & 255, ypix >> 8, 0x47, 0xE1,
                   0x3A, BOX_ROWS & 255, BOX_ROWS >> 8, 0x3D, 0x5F, 0x16, 0x00, 0xEB, 0x29, 0x19,
                   0xCD, ypix & 255, ypix >> 8, 0x4F,                  # B, C = the box's first and last screen rows
                   0x78, 0xB9, 0x38, 0x02, 0x41, 0x4F,                 # B = top, C = bottom
                   0x3A, st & 255, st >> 8, 0x57,                      # D = Dizzy's top row
                   0x79, 0xBA, 0x38, None,                             # bottom < D: clear
                   0x7A, 0xC6, 0x1F, 0xB8, 0x38, None,                 # D + 31 < top: clear
                   0x3A, box_var & 255, box_var >> 8, 0xC6, 0x04, 0xCB, 0x3F, 0x47,   # B = the box's first byte column
                   0x3A, sx & 255, sx >> 8, 0x5F, 0xCB, 0x3F, 0x57,    # D = Dizzy's first byte column
                   0x7B, 0xE6, 0x01, 0xC6, 0x03, 0x82,                 # A = his last
                   0xB8, 0x38, None,                                   # last < B: clear
                   0x3A, BOX_BYTES & 255, BOX_BYTES >> 8, 0x3D, 0x80, 0x38, 0x03,   # the box's last column (past 255: met)
                   0xBA, 0x38, None,                                   # box last < D: clear
                   0xED, 0x91, 0x15, 0x00,                             # met: sprites off (Dean's T_BOX)
                   0xE1, 0xD1, 0xC1, 0x3A, box_var & 255, box_var >> 8, 0xC3, box_cont & 255, box_cont >> 8]
    keep = len(c) - 9
    for i, b in enumerate(c):
        if b is None:
            c[i] = keep - (i + 1)
    assert len(c) == 103
    return bytes(c) + bytes([0x5E, 0x23, 0x56, 0x7B, 0xE6, 0xE0, 0x0F, 0x0F, 0x5F, 0x7A, 0xE6, 0x07, 0xB3, 0x5F,
                0x7A, 0xE6, 0x18, 0x07, 0x07, 0x07, 0xB3, 0xC9])   # ypix: (HL) a screen address -> A its row


class FwdPatch128(B.TidPatch):
    name = 'Fantasy World Dizzy 128K: Dizzy hardware sprite (Dean\'s generic TID build; plot hook at 28 MHz)'

    def __init__(self, prof, fix=None, cut=None):
        super().__init__(prof, 'altrom', 0x5B00)
        self.fix = os.environ.get(V15_ENV) == '1' if fix is None else fix   # off: the v1.4 layout, byte-identical
        self.cut = self.fix and TB.on() if cut is None else cut    # v1.6: a window takes exactly its own bytes (tid_box.py)
        self.uses_printer_buffer = False
        if bytes(self.code[JP_PLOTTER:JP_PLOTTER + 3]) != b'\xC3' + B._w(prof['plotter']):
            raise ValueError("Dean's slot1 template: T_PLOT does not end JP plotter at offset %d" % JP_PLOTTER)

    def apply(self, snap):
        if not snap.is128:
            raise ValueError('this rework is for the 128K release')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        ram0 = bytes(ram)
        orig = [(a, old) for a, old, new in self.sites]
        for a, old in orig:
            cur = bytes(ram[a - 0x4000:a - 0x4000 + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %d (%s, expected %s)' % (a, cur.hex(), old.hex()))
        self.max_tail = (STORE if self.fix else LATCH) - 0x5B00
        if self.fix and bytes(ram[self.prof['box'] - 0x4000:self.prof['box'] - 0x4000 + len(BOX_CODE)]) != BOX_CODE:
            raise ValueError('the box clear at %d is not the one the box hook reads (rows, width, top row)' % self.prof['box'])
        pats, table, n = patterns_for(lambda a: ram[a - 0x4000], self.prof['frame_table'], self.prof['frame_base'])
        self.frames = S.read_frames(lambda a: ram[a - 0x4000])
        self.colours = DS.tid_build(self.frames, DS.tid_raws(lambda a: ram[a - 0x4000], self.prof['frame_table'],
                                                             self.prof['frame_base']))   # the series' Enhanced Dizzy
        if self.colours:
            pats, table, n = self.colours['pats'], self.colours['table'], self.colours['n']
        self.num_patterns = n
        self.table = table
        org = B.T['slot1']['org']
        w_plot = org + len(self.code) + len(table)
        fix = _wrap_fix() if self.fix else b''
        w_exit = w_plot + 27 + len(fix)
        w_box = w_exit + 11
        code = bytearray(self.code)
        code[JP_PLOTTER + 1:JP_PLOTTER + 3] = B._w(w_plot + 27)     # Dean's T_PLOT ends in the fix (v1.5), the restore
        self.code = bytes(code)
        self.w_plot, self.w_exit = w_plot, w_exit
        self.box_syms = self.box_area = None
        if self.cut:                                                # v1.6: at the start of the image
            wb, self.box_syms = TB.blob('fwd', 0x2000, self.prof, n)
            self.box_area = (0x2000, 0x2000 + len(wb))
            w_box = self.box_syms['box']
        self.wrap = _wrap_plot(self.box_syms['note'] if self.cut else self.syms['T_PLOT']) + fix + _wrap_exit(self.prof['plotter'])
        if self.fix and not self.cut:
            self.wrap += _wrap_box(w_box, self.prof['box_cont'], self.prof['box_var'])
        site, box = self.prof['plot_site'], self.prof['box'] if self.fix else None
        self.sites = [(a, old, (bytes([new[0]]) + B._w(w_plot)) if a == site else
                       (b'\xC3' + B._w(w_box)) if a == box else new) for a, old, new in self.sites]
        for a, old, new in self.sites:
            ram[a - 0x4000:a - 0x4000 + len(new)] = new
        self.page, regblock, self.altrom = B.altrom_image(B.rom48(), org, self.code + table + self.wrap)
        if self.cut:
            self.page = wb + self.page[len(wb):]
        self.hooks = self.altrom                                      # (lo, hi): the hook bytes in the image
        self.altrom = (0x2000, 0x4000)                                # the build's own complete image 1 (as tid128,
        self.altrom_low = (B.T['slot1']['page'] + 1, B.rom48()[0:0x2000])   # Cauldron): no bank 47, so a loading
        self.slot1 = (B.T['slot1']['page'], regblock)                 # screen's stub bank can follow bank 12
        snap.banks[5] = bytes(ram[0:16384])
        snap.banks[2] = bytes(ram[16384:32768])
        snap.banks[0] = bytes(ram[32768:49152])
        pats = pats + bytes(-len(pats) % 256)
        if len(pats) < 8192:
            pats = pats + bytes(8192 - len(pats))
        setup = bytearray(B.SETUP)
        setup[B.SETUP_NBLOCKS2_OFF] = (len(pats) - 8192) // 256
        self.stub_extra, self.setup_call = DS.finish_setup(bytes(setup), self.setup_call, self.colours)
        self.extra_banks = {11: pats, 12: self.page + self.altrom_low[1]}
        self.l2 = None
        if self.colours and TL.enabled():                             # Enhanced + every graphic on Layer 2
            TL.apply(self, snap, 'fwd', lambda a: ram0[a - 0x4000], DS.source())


# ---------------------------------------------------------------------------------------------
# The verifier: nexclash/verify.py for a 128K recording
# ---------------------------------------------------------------------------------------------

def verify(prof, patch, rzx_path, stop=None, collect=0):
    """Differential test at every patched routine (plot site, eraser, wipe, ISR hide call, box): the original and the
    patched code from the same real state; registers, memory, the patched-screen model and the sprite pixels against the
    undo buffer, the exit speed. collect: states kept per kind (clock matrix). -> dict."""
    import skoolkit.rzxplay as rzxplay
    from skoolkit.simulator import Simulator
    from .verify import _M, REGS
    from .analyse import classify, apply_write
    U = prof['undo_buffer']
    lo, hi = prof['plotter'], prof['eraser'] + 53
    sites = [(a, new) for a, old, new in patch.sites]
    excl = set()
    for a, new in sites:
        excl.update(range(a, a + len(new)))
    excl.update(range(PRINTER[0], PRINTER[1]))
    page = list(patch.page)
    hook = [0] * 8192
    pats = DS.kinds(patch, patch.extra_banks[11])     # ink / black per pixel (Enhanced: from the frames)
    cut = patch.cut
    A, Bm = _M(True, hook), TB.machine(patch, []) if cut else _M(False, hook)
    A.mem.lo, A.mem.hi = lo, hi
    st = {'P': None, 'applied': 0, 'nr15': 0, 'attrs': {}, 'synced': False}
    stats = collections.Counter()
    log = []
    states = []
    paged = [0]
    for m in (A, Bm):
        _count_paging(m, paged)

    def sprite_px(m):
        return _sprite_px(m, m.pat if cut else pats)

    def check(kind, snap, R, pc):
        pre_vis, pre_attrs = st['nr15'] & 1, st['attrs']
        ret_pc, ret_sp = _ret(kind, snap, R)
        if kind == 'isr' and not st['applied']:
            stats['isr: hide path (Dizzy erased, not yet plotted)'] += 1
            if st['nr15'] & 1:
                stats['isr: hide path with Dizzy still shown (the hook hides him)'] += 1
        regs, P0 = list(R), list(st['P'])
        if collect and stats['collected ' + kind] < collect:
            stats['collected ' + kind] += 1
            states.append((kind, pc, list(snap), regs, P0, st['applied'], st['nr15'],
                           {k: list(v) for k, v in st['attrs'].items()}) + ((st.get('p24'),) if cut else ()))
        A.load(snap, regs)
        A.mem.P = list(P0)
        Bm.load(snap, regs)
        _patched(Bm, sites, page, st['applied'], P0, st['nr15'], st['attrs'], st.get('store'), st.get('p24'))
        was = TB.shown(Bm) if cut and kind == 'box' and st['applied'] else {}
        p0 = paged[0]
        A.run(ret_pc, ret_sp)
        Bm.run(ret_pc, ret_sp)
        if paged[0] != p0:
            stats['BANK PAGED INSIDE AN EVENT (' + kind + ')'] += 1
        bad = [i for i in REGS if A.R[i] != Bm.R[i]]
        dead = range(ret_sp - 40, ret_sp)
        md = [a for a in range(0x5800, 65536) if A.mem[a] != Bm.mem[a] and a not in excl and a not in dead]
        sd = [a for a in range(0x4000, 0x5800) if Bm.mem[a] != A.mem.P[a - 0x4000]]
        if bad or md or sd:
            if not bad and not sd and all(U <= a < U + 4 + 4 * 32 for a in md) and kind == 'plot' \
                    and any(snap[a] != P0[a - 0x4000] for a in range(0x4000, 0x5800)):
                stats['plot: undo buffer differs (original ghost pixels, harmless)'] += 1
            else:
                stats[kind + ' MISMATCH'] += 1
                if len(log) < 6:
                    log.append((kind, pc, 'regs', bad, 'mem', md[:6], 'screen', sd[:6]))
        else:
            stats[kind + ' ok'] += 1
        if Bm.nr.get(7, 0) & 3 != 0:
            stats[kind + ' EXIT SPEED MISMATCH'] += 1
        st['applied'] = Bm.nr.get(0x7F, 0)
        st['nr15'] = Bm.nr.get(0x15, 0)
        st['attrs'] = {k: list(v) for k, v in Bm.attrs.items()}
        if patch.fix:
            st['store'] = list(Bm.mem[STORE:STORE + 2])
        if cut:
            st['p24'] = Bm.p24
            if Bm.romw or Bm.badpat or Bm.mmu != [0xFF, 0xFF]:
                stats[kind + ' MISMATCH (ROM view, pattern places or slots)'] += 1
        vis = bool(st['nr15'] & 1)
        if kind == 'plot':
            stats['sprite pixel-perfect' if _plot_px_ok(A, Bm, U, pats) else 'SPRITE PIXEL MISMATCH'] += 1
        elif kind == 'box' and cut:                    # against the original's own window code and screen (tid_box.py)
            stats[TB.judge(was, Bm, TB.written(snap, regs, 'fwd'), A.mem[0x4000:0x5800], A.mem.P, snap[0x4000:0x5800])] += 1
        elif kind == 'box':
            stats[_box_verdict(snap, Bm, pre_vis, pre_attrs, pats)] += 1
        elif kind == 'wipe':
            stats[kind + (' hides sprite' if not vis else ' LEAVES SPRITE VISIBLE')] += 1
        elif kind == 'isr' and not st['applied'] and vis:
            stats['ISR: SPRITE VISIBLE WHILE ERASED'] += 1

    ev = {prof['plot_site']: 'plot', prof['eraser']: 'erase', prof['wipe']: 'wipe', prof['isr_hide_call']: 'isr',
          prof['box']: 'box'}
    hooks_lo, hooks_hi = patch.hooks
    REG = [None]
    last = [None]

    def install(memory):
        base = type(memory)
        MG, MS = base.__getitem__, base.__setitem__

        class W(base):
            def __getitem__(s, a):
                R = REG[0]
                if type(a) is int and R is not None:
                    pc = R[24]
                    if a in ev and pc == a and last[0] != (a, R[25]):
                        last[0] = (a, R[25])
                        if ev[a] == 'wipe' and not st['synced']:
                            st['synced'] = True
                            st['P'] = [MG(s, x) for x in range(0x4000, 0x5800)]
                            st['applied'] = 0
                        if st['synced']:
                            check(ev[a], [MG(s, x) for x in range(65536)], R, a)
                    if PRINTER[0] <= a < PRINTER[1]:
                        stats['PRINTER BUFFER READ BY THE GAME (0x5B00-0x5BFF: the tail, the latch)'] += 1
                        if len(log) < 6:
                            log.append(('printer read', hex(a), 'pc', hex(pc)))
                    elif hooks_lo <= a < hooks_hi or cut and patch.box_area[0] <= a < patch.box_area[1]:
                        stats['ALT ROM HOOK BYTES READ BY THE GAME'] += 1
                        if len(log) < 6:
                            log.append(('hook range read', hex(a), 'pc', hex(pc)))
                return MG(s, a)

            def __setitem__(s, a, v):
                R = REG[0]
                if R is not None and type(a) is int:
                    if st['synced'] and 0x4000 <= a < 0x5800 and not (lo <= R[24] < hi):
                        apply_write(st['P'], a, MG(s, a), v, classify(_code_list(s, MG, R[24]), R[24]))
                    if PRINTER[0] <= a < PRINTER[1]:
                        stats['PRINTER BUFFER WRITTEN BY THE GAME (0x5B00-0x5BFF: the tail, the latch)'] += 1
                        if len(log) < 6:
                            log.append(('printer write', hex(a), 'pc', hex(R[24])))
                    if a in excl and not PRINTER[0] <= a < PRINTER[1]:
                        stats['PATCH SITE WRITTEN BY THE GAME'] += 1
                        if len(log) < 6:
                            log.append(('site write', hex(a), 'pc', hex(R[24])))
                MS(s, a, v)
        memory.__class__ = W
        return memory

    class S(Simulator):
        def __init__(self, memory, registers=None, state=None, config=None):
            super().__init__(install(memory), registers, state, config)
            REG[0] = self.registers
            st['synced'] = False

    old = (rzxplay.Simulator, rzxplay.CSimulator)
    rzxplay.Simulator = S
    rzxplay.CSimulator = None
    args = ['--python', '--quiet', '--no-screen', '--fps', '0'] + (['--stop', str(stop)] if stop else [])
    try:
        rzxplay.main(args + [rzx_path])
    except SystemExit:
        pass
    finally:
        rzxplay.Simulator, rzxplay.CSimulator = old
    REG[0] = None
    failed = any(('MISMATCH' in k or 'VISIBLE' in k or 'BY THE GAME' in k or 'PAGED' in k) for k in stats)
    return {'passed': not failed and stats['plot ok'] > 0, 'stats': dict(stats), 'examples': log, 'states': states}


def _count_paging(m, paged):
    """Wrap a verify._M's port tracer: a write to 0x7FFD (bank paging) counts in paged[0]."""
    tr = m.sim.tracer
    wp = tr.write_port

    class T2:
        def read_port(s, regs, port):
            return tr.read_port(regs, port)

        def write_port(s, regs, port, value, *x):
            if port & 0x8002 == 0:
                paged[0] += 1
            return wp(regs, port, value, *x)
    m.sim.set_tracer(T2())


def _ret(kind, snap, R):
    if kind == 'isr':
        return SOUND_TICK, R[12] - 2          # where the original CALL lands; the hook JPs there
    return snap[R[12]] | snap[R[12] + 1] << 8, R[12] + 2      # JP plotter / CALLed eraser, wipe, box: their RET


_CODE = [0] * 65536


def _code_list(mem, get, pc):
    """analyse.classify reads the writer's code (pc - 24 .. pc) from a plain list: those bytes of the paged view."""
    for x in range(pc - 24, pc + 1):
        _CODE[x & 0xFFFF] = get(mem, x & 0xFFFF)
    return _CODE


def _patched(Bm, sites, page, applied, P0, nr15, attrs, store=None, p24=None):
    for a, new in sites:
        list.__setitem__(Bm.mem, slice(a, a + len(new)), list(new))
    list.__setitem__(Bm.mem, slice(0x2000, 0x4000), page)
    if hasattr(Bm, 'cut'):                      # v1.6 (tid_box.machine)
        Bm.put(p24, page)
    Bm.nr[0x7F] = applied
    list.__setitem__(Bm.mem, slice(0x4000, 0x5800), P0)
    Bm.nr[0x15] = nr15
    Bm.attrs = collections.defaultdict(lambda: [0] * 5, {k: list(v) for k, v in attrs.items()})
    if store is not None:                       # the plot hook's X and top row (printer buffer: the patched run's own)
        list.__setitem__(Bm.mem, slice(STORE, STORE + 2), list(store))
    return Bm


def _sprite_px(m, pats):
    """The four sprites' opaque pixels {(x, y): colour}, with the X and Y mirror bits (attribute 2 bits 3, 2)."""
    out = {}
    if not (m.nr.get(0x15, 0) & 1):
        return out
    for sp in range(4):
        a = m.attrs[sp]
        if not a[3] & 0x80:
            continue
        x = a[0] | ((a[2] & 1) << 8)
        y = a[1]
        xm, ym = a[2] & 8, a[2] & 4
        p = ((a[3] & 0x3F) << 1) | ((a[4] >> 6) & 1)
        pat = pats[p * 128:(p + 1) * 128]
        for yy in range(16):
            for xx in range(16):
                sx, sy = (15 - xx) if xm else xx, (15 - yy) if ym else yy
                b = pat[sy * 8 + sx // 2]
                c = (b >> 4) if sx % 2 == 0 else (b & 15)
                if c:
                    out[(x + xx - 32, y + yy - 32)] = c
    return out


def _undo_px(mem, U):
    """The original plot's pixels {screen byte: bits} from its undo buffer (rows through the row table it used)."""
    col, h, ptr = mem[U], mem[U + 1], mem[U + 2] | mem[U + 3] << 8
    d = {}
    for r in range(h):
        row = mem[ptr + 2 * r] | mem[ptr + 2 * r + 1] << 8
        for k in range(4):
            v = mem[U + 4 + 4 * r + k]
            if v:
                d[row + col + k] = d.get(row + col + k, 0) ^ v
    return d


def _saddr(x, y):
    return 0x4000 | ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)


def _plot_px_ok(A, Bm, U, pats):
    """Every pixel the original plot drew is a sprite pixel, and every sprite pixel is the original's (ink on a set bit,
    black on a clear one)."""
    from .verify import _ypix
    sp = _sprite_px(Bm, pats)
    for a, v in _undo_px(A.mem, U).items():
        y, x0 = _ypix(a), (a & 31) * 8
        for bit in range(8):
            if (v >> (7 - bit)) & 1 and (x0 + bit, y) not in sp:
                return False
    for (x, y), c in sp.items():
        if not (0 <= x < 256 and 0 <= y < 192) or c == 9 or \
                ((A.mem[_saddr(x, y)] >> (7 - (x & 7))) & 1) != (1 if c == 2 else 0):
            return False
    return True


def _box_cells(mem):
    """The screen bytes the box clear 0xF387 zeroes: its rows through the row table, its byte columns."""
    r0, n = (mem[BOX_Y] + 16) & 255, mem[BOX_ROWS] or 256
    c0, w = ((mem[BOX_Y - 1] + 4) & 255) >> 1, mem[BOX_BYTES] or 256
    out = set()
    for i in range(n):
        t = ROWTAB + 2 * (r0 + i)
        a = (mem[t] | mem[t + 1] << 8) + c0
        out.update((a + j) & 0xFFFF for j in range(w))
    return out


def _rect_cells(attrs):
    """The screen bytes under the last plot's 32 x 32 sprite box (all four sprites' 16 x 16 places, shown or not: the
    box hook's rule, as it keeps only X and the top row)."""
    out = set()
    for sp in range(4):
        a = attrs.get(sp, [0] * 5)
        x, y = (a[0] | ((a[2] & 1) << 8)) - 32, a[1] - 32
        out.update(_saddr(x + xx, y + yy) for yy in range(16) for xx in range(16)
                   if 0 <= x + xx < 256 and 0 <= y + yy < 192)
    return out


def _box_verdict(snap, Bm, pre_vis, pre_attrs, pats):
    """A box over Dizzy hides him (the original's box covers him there); a box clear of his sprite box keeps him."""
    cells = _box_cells(snap)
    if Bm.nr.get(0x15, 0) & 1:
        if any(_saddr(x, y) in cells for x, y in _sprite_px(Bm, pats) if 0 <= x < 256 and 0 <= y < 192):
            return 'box LEAVES SPRITE VISIBLE over the box'
        return 'box keeps sprite (clear of the box)' if pre_vis else 'box: sprites already off'
    if pre_vis and not (_rect_cells(pre_attrs) & cells):
        return 'box hide MISMATCH (Dizzy clear of the box: the original keeps him)'
    return 'box hides sprite' if pre_vis else 'box: sprites already off'


# ---------------------------------------------------------------------------------------------
# The every-site clock matrix, on states the replays captured
# ---------------------------------------------------------------------------------------------

def clock_matrix(patch, states):
    """Each hook (plot, erase, wipe, ISR hide, box) from a captured state, entered at NR 7 = 0-3: the exit speed must
    be the incoming one and the result the same."""
    from .hooklib import every_site
    from .verify import _M, REGS
    sites = [(a, new) for a, old, new in patch.sites]
    page = list(patch.page)
    by = {}
    for s in states:
        by.setdefault(s[1], s)

    def run(site, clock):
        kind, pc, snap, regs, P0, applied, nr15, attrs = by[site][:8]
        ret_pc, ret_sp = _ret(kind, snap, regs)
        Bm = TB.machine(patch, []) if patch.cut else _M(False, [0] * 8192)
        Bm.load(snap, regs)
        _patched(Bm, sites, page, applied, P0, nr15, attrs, None, *by[site][8:])
        Bm.nr[7] = clock
        Bm.run(ret_pc, ret_sp)
        m = bytearray(Bm.mem[0x4000:0x10000])
        m[LATCH - 0x4000] = 0                       # the latch holds the incoming speed by design
        if patch.cut:                               # so does the window hook's dead stack
            m[ret_sp - 40 - 0x4000:ret_sp - 0x4000] = bytes(40)
        mem = hashlib.md5(bytes(m) + (bytes(Bm.p24) if patch.cut else b'')).hexdigest()
        nr = tuple(sorted((k, v) for k, v in Bm.nr.items() if k != 7))
        return Bm.nr.get(7, 0) & 3, (tuple(Bm.R[i] for i in REGS), mem, nr,
                                     tuple(sorted((k, tuple(v)) for k, v in Bm.attrs.items())))
    return every_site(sorted(by), run)


def forced35(patch):
    """The plot wrapper's restore (LD A,(latch) / NEXTREG 7,A) replaced by NEXTREG 7,0 / NOP / NOP: a broken build."""
    n = copy.copy(patch)
    pg = bytearray(patch.page)
    i = patch.w_exit - 0x2000 + EXIT_RESTORE
    if pg[i] != 0x3A or pg[i + 3:i + 6] != b'\xED\x92\x07':
        raise ValueError('wrapper layout')
    pg[i:i + 6] = b'\xED\x91\x07\x00\x00\x00'
    n.page = bytes(pg)
    return n


def unit_tests(patch, states):
    """The paths a replay checks only from its own clock: every hook site from a captured state at all four incoming
    clocks (clock_matrix), and its negative control, a forced 3.5 MHz exit, which must fail. -> Counter."""
    cm, rows = clock_matrix(patch, states)
    c = collections.Counter({'clock cases': cm['cases']})
    for k, v in cm.items():
        if k.endswith('!'):
            c[k] += v
    cn, _ = clock_matrix(forced35(patch), states)
    caught = sum(v for k, v in cn.items() if k.endswith('!'))
    c['negative control forced 3.5 MHz exit caught' if caught else 'negative control forced 3.5 MHz exit not caught!'] += caught or 1
    return c


FLIP = 0xF879               # the game's row-table reversal (its own code runs on the captured state)


def _run_from(m, pc, regs, ret_pc, ret_sp):
    m.R[:] = regs
    m.R[24] = pc
    m.run(ret_pc, ret_sp)


def _world(snap, regs, flip):
    """The memory as it is, or with the row table reversed by the game's own 0xF879 (the upside-down world)."""
    if not flip:
        return list(snap)
    from .verify import _M
    m = _M(False, [0] * 8192)
    m.load(snap, regs)
    sp = (regs[12] - 64) & 0xFFFF
    list.__setitem__(m.mem, slice(sp, sp + 2), [0, 0])       # RET to 0
    r = list(regs)
    r[12] = sp
    _run_from(m, FLIP, r, 0, (sp + 2) & 0xFFFF)
    mem = list(m.mem)
    if (mem[FLIP_ROW], mem[0xF942] & 1) != (FLIP_HI, 1):
        raise ValueError('0xF879 did not reverse the row table')
    return mem


def plot_at(patch, s, x, y, flip):
    """The patched plot from a captured plot state at another place and in either world (tid_box.cases) -> the machine."""
    mem = _world(s[2], s[3], flip)
    r = list(s[3])
    r[5], r[7] = x, y
    m = TB.machine(patch, [])
    m.load(mem, r)
    _patched(m, [(a, new) for a, old, new in patch.sites], list(patch.page), s[5], s[4], s[6], s[7])
    m.run(*_ret('plot', mem, r))
    return m


def v15_cases(prof, patch, states):
    """The paths no recording reaches (the replays stay in the castle): from each captured plot state, the game's own
    0xF879 reverses the row table (the upside-down world) and the original plotter draws Dizzy at several X and Y
    through it, against the patched plot's sprites (every pixel, both ways); from each captured box state, a sprite
    plotted clear of the box (kept) and over it (hidden), in both worlds. -> Counter (keys ending '!' fail)."""
    from .verify import _M
    U = prof['undo_buffer']
    sites = [(a, new) for a, old, new in patch.sites]
    page = list(patch.page)
    pats = DS.kinds(patch, patch.extra_banks[11])
    c = collections.Counter()
    plots = [s for s in states if s[0] == 'plot']
    boxes = [] if patch.cut else [s for s in states if s[0] == 'box']     # v1.6: tid_box.cases

    def plot(s, e, l, flip):
        _, _, snap, regs, P0, applied, nr15, attrs = s[:8]
        mem = _world(snap, regs, flip)
        r = list(regs)
        r[5], r[7] = e, l
        ret_pc, ret_sp = _ret('plot', mem, r)
        A, Bm = _M(False, [0] * 8192), TB.machine(patch, []) if patch.cut else _M(False, [0] * 8192)
        A.load(mem, r)
        Bm.load(mem, r)
        _patched(Bm, sites, page, applied, P0, nr15, attrs)
        A.run(ret_pc, ret_sp)
        Bm.run(ret_pc, ret_sp)
        return A, Bm

    for s in plots:
        for flip in (False, True):
            for e in (6, 30, 54):                        # 54: the right sprites past x 255 (X8)
                for l in (88, 132, 176):                 # his 32 rows inside the reversed band 48-183
                    A, Bm = plot(s, e, l, flip)
                    ok = _plot_px_ok(A, Bm, U, pats)
                    c['%s plot pixel-perfect' % ('upside-down' if flip else 'plain') if ok else
                      '%s PLOT SPRITE PIXEL MISMATCH!' % ('UPSIDE-DOWN' if flip else 'PLAIN')] += 1
    for b in boxes:
        snap, regs, P0 = b[2], b[3], b[4]
        cells = _box_cells(snap)
        ret_pc, ret_sp = _ret('box', snap, regs)
        for flip in (False, True):
            got = {'clear of': 0, 'over': 0}
            for e in range(2, 58, 4):
                for l in range(64, 184, 8):
                    _, Pm = plot(plots[0], e, l, flip)
                    at = {k: list(v) for k, v in Pm.attrs.items()}
                    want = 'over' if _rect_cells(at) & cells else 'clear of'
                    if got[want] >= 3:
                        continue
                    got[want] += 1
                    Bm = _M(False, [0] * 8192)
                    Bm.load(snap, regs)
                    _patched(Bm, sites, page, 1, P0, 1, at, list(Pm.mem[STORE:STORE + 2]) if patch.fix else None)
                    Bm.run(ret_pc, ret_sp)
                    v = _box_verdict(snap, Bm, 1, at, pats)
                    good = v == ('box keeps sprite (clear of the box)' if want == 'clear of' else 'box hides sprite')
                    c['box %s Dizzy (%s world): %s%s' % (want, 'upside-down' if flip else 'plain',
                                                           v, '' if good else '!')] += 1
    return c


def v15_negative(prof, z80):
    """The v1.4 layout of the same build (Dean's plot and box hooks unchanged) on v15_cases: it must fail."""
    from . import z80tonex as zt
    old = FwdPatch128(prof, fix=False)
    old.apply(zt.Z80Snapshot(z80))
    return old


def negatives(patch):
    """Broken builds the verifier must catch: the patterns' nibbles swapped, the hook frame table rotated, the ISR hook
    that never hides an erased Dizzy (caught only if a recording interrupts between an erase and its plot), the wipe
    hook that never hides him. The forced 3.5 MHz exit is the clock matrix's negative (a replay enters at 3.5 MHz)."""
    out = {}
    n = copy.copy(patch)
    b = bytearray(patch.extra_banks[11])
    for i in range(len(b)):
        b[i] = ((b[i] & 15) << 4) | (b[i] >> 4)
    n.extra_banks = dict(patch.extra_banks)
    n.extra_banks[11] = bytes(b)
    out['pattern nibbles swapped'] = n
    n = copy.copy(patch)
    pg = bytearray(patch.page)
    a = patch.syms['table'] - 0x2000
    e = a + len(patch.table)
    tab = pg[a:e]
    pg[a:e] = tab[8:] + tab[:8]
    n.page = bytes(pg)
    out['hook frame table rotated'] = n
    n = copy.copy(patch)
    pg = bytearray(patch.page)
    i = patch.syms['T_ISR'] - 0x2000
    j = bytes(pg[i:i + 32]).index(b'\xED\x91\x15\x00')       # T_ISR: NEXTREG 0x15,0 (sprites off) when not applied
    pg[i + j:i + j + 4] = b'\x00\x00\x00\x00'
    n.page = bytes(pg)
    out['ISR hook never hides Dizzy'] = n
    n = copy.copy(patch)
    pg = bytearray(patch.page)
    i = patch.syms['T_WIPE'] - 0x2000
    j = bytes(pg[i:i + 16]).index(b'\xED\x91\x15\x00')      # T_WIPE: NEXTREG 0x15,0 (sprites off)
    pg[i + j:i + j + 4] = b'\x00\x00\x00\x00'
    n.page = bytes(pg)
    out['wipe hook never hides Dizzy'] = n
    if patch.cut:
        out['box hook leaves Dizzy whole'] = TB.idle(patch)
    return out


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    from .nextboot import check as boot_check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    say('Game      : %s' % name)
    say('Engine    : fwd128 (Fantasy World Dizzy 128K: Dean\'s generic TID build on the 128K release; whole alt ROM '
        'image; plot hook at 28 MHz)')
    DS.resolve(z80)
    s = zt.Z80Snapshot(z80)
    prof = load_profile(s)
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, 0x5B00, True, quiet=True)
    bad = boot_check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s  (tail 0x%04X)' % (os.path.basename(plain), md5(plain), 'OK' if not bad else
                                                        'MISMATCH %s' % str(bad[:3])[:300], conv[1]))
    patch = FwdPatch128(prof)
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, None, True, quiet=True, patch=patch)
    bad2 = boot_check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s  (%d patterns; tail 0x%04X-0x%04X; hooks 0x%04X-0x%04X)' % (
        os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:300], patch.num_patterns,
        conv[1], conv[1] + len(conv[2]) - 1, patch.hooks[0], patch.hooks[1] - 1))
    ok = not bad and not bad2
    ok = DS.report(say, patch.frames, patch.colours, patch.extra_banks[11], patch.table) and ok
    if patch.l2:
        TL.report(say, patch.l2)
    json.dump(DECISIONS, open(os.path.join(out, name + '_decisions.json'), 'w'))
    if getattr(a, 'decisions', None):
        say('Result    : %s (rebuild from stored decisions, no verification)' % ('PASSED' if ok else 'FAILED'))
        return ok
    states = []
    total = collections.Counter()
    for r in a.rzx or []:
        v = verify(prof, patch, r, stop=getattr(a, 'quick', None), collect=2)
        states += v['states']
        s_ = {k: x for k, x in v['stats'].items() if not k.startswith('collected')}
        total.update(s_)
        ok = ok and v['passed']
        say('Verify    : %s  %s -> %s %s' % (os.path.basename(r), ', '.join('%s %d' % kv for kv in sorted(s_.items())),
                                            'IDENTICAL' if v['passed'] else 'FAILED', str(v['examples'])[:300]))
    if a.rzx:
        miss = [k for k in ('plot ok', 'erase ok', 'wipe ok', 'isr ok', 'box ok') if not total[k]]
        say('Coverage  : every hook ran: %s' % ('yes' if not miss else 'NO, never: %s' % ', '.join(miss)))
        ok = ok and not miss
        neg = negatives(patch)
        caught = 0
        for what, n in neg.items():
            for r in a.rzx:                     # each recording in turn until one catches it (the ISR hook hides a
                v = verify(prof, n, r, stop=getattr(a, 'quick', None))   # shown Dizzy only in some: walk2's 4 times)
                det = not v['passed']
                if det:
                    break
            caught += det
            say('Negative  : %s -> %s %s' % (what, 'DETECTED on %s' % os.path.basename(r) if det else 'NOT DETECTED!',
                                            {k.replace('MISMATCH', 'difference'): x for k, x in v['stats'].items()
                                             if 'MISMATCH' in k or 'VISIBLE' in k}))
            # 'difference' (as tid128.py): a report holding MISMATCH fails the run (nexclash.py _finish, userflow, nxcout,
            # selftest), and these are the broken build's counters, wanted: auto exited 1 with Result PASSED
        ok = ok and caught == len(neg)
        if states:
            u = unit_tests(patch, states)
            say('Unit      : %s -> %s' % (', '.join('%s %d' % kv for kv in sorted(u.items())),
                                         'PASS' if not any(k.endswith('!') for k in u) else 'FAIL'))
            cm, rows = clock_matrix(patch, states)
            cn, _ = clock_matrix(forced35(patch), states)
            badc = {k: x for k, x in cm.items() if k.endswith('!')}
            c2 = sum(x for k, x in cn.items() if k.endswith('!'))
            sts = sorted({r['site'] for r in rows})
            ok = ok and not badc and c2 > 0
            say('Clocks    : every-site matrix, %d hook sites (%s) x 4 incoming clocks = %d cases: exit speed = the '
                'incoming one, result the same at every clock -> %s; negative "forced 3.5 MHz exit" (the plot wrapper\'s '
                'restore) caught at %d cases -> %s' % (len(sts), ', '.join('0x%04X' % x for x in sts), cm['cases'],
                                                                 'PASS' if not badc else 'FAIL %s' % badc, c2,
                                                                 'DETECTED' if c2 else 'NOT DETECTED!'))
        if states and patch.fix:
            v = v15_cases(prof, patch, states)
            vn = v15_cases(prof, v15_negative(prof, z80), states)
            bad15 = {k: x for k, x in v.items() if k.endswith('!')}
            nf = sum(x for k, x in vn.items() if k.startswith('UPSIDE-DOWN') and k.endswith('!'))
            nb = sum(x for k, x in vn.items() if k.startswith('box clear') and k.endswith('!'))
            ok = ok and not bad15 and nf > 0 and (nb > 0 or patch.cut)
            if patch.cut:
                ok = TB.cases_line(say, patch, states, 'fwd', lambda s, x, y, k: plot_at(patch, s, x, y, k),
                                   lambda snap, regs: [_world(snap, regs, False), _world(snap, regs, True)]) and ok
                nb = 'none tried: the Windows line'
            say('Unit v1.5 : %s -> %s; negative "the v1.4 hooks": upside-down plot caught at %d cases, box clear of '
                'Dizzy caught at %s cases -> %s' % (', '.join('%s %d' % kv for kv in sorted(v.items())),
                                                    'PASS' if not bad15 else 'FAIL', nf, nb,
                                                    'DETECTED' if nf and nb else 'NOT DETECTED!'))
    if patch.l2 and a.rzx:                                         # the Layer 2 colour surface (tid_layer2)
        ok = TL.check(say, patch, a.rzx, getattr(a, 'quick', None)) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


# ---------------------------------------------------------------------------------------------
# The Enhanced set's painting sheet and recolour (nexclash/dizzy_sheets.py; docs/COLOURS.md RECOLOUR). Its colours come
# from Treasure Island Dizzy's colour source, so the build's map is read back from the build, never committed.
# ---------------------------------------------------------------------------------------------
TID_SPEC = {'title': 'Fantasy World Dizzy', 'frames': ('tid', 57183, 57261, 39),
            'table': (12, B.T['slot1']['syms']['table'] - 0x2000), 'pats': 11,
            'count': (10, 0x1000 + B.SETUP_NBLOCKS2_OFF), 'palette': None, 'encoder': 'series', 'identity': 'dizzy_series',
            'inputs': '12b0ce95d667309de054a00c3c2e5e15',  # Dizzy's frames (MD5): another game or version is refused
            'fixed': ('5310bebaac6826f57f272d2c98d2897f', {12: []})}  # the hook bank, its table zeroed
# The v1.4 Enhanced build (rework v14_enhanced) colours every object image too (nexclash/tid_layer2.py): its hook bank
# also holds the colour stubs, and its object images' colours are in their own banks; v13_enhanced's builds still read.
TID_SPEC_L2 = dict(TID_SPEC, fixed=('26b4d0b453226754a49256bd7f6f1b1a', {12: []}))
# v1.5 (rework v15_enhanced): the same hook bank plus the upside-down plot and the box test (V15_ENV); the v1.4 builds
# still read.
TID_SPEC_L2_V15 = dict(TID_SPEC, fixed=('b09b0e5e7ebd9ba9a7c8160cfed3262f', {12: []}))
# The v1.6 Enhanced build (rework v16_enhanced): the same banks, its hook bank also holds the window hook (tid_box.py), which
# keeps pattern places 124-127 for itself.
TID_SPEC_L2_V16 = dict(TID_SPEC, fixed=('1fad909648b0d4fbb28574ebb31159e1', {12: []}), most=TB.FREE)
RECOLOUR = {'game': 'fantasy_world_dizzy', 'rework': 'v16_enhanced', 'rework_outputs': ('sprites',), 'outputs': (),
            'colours': 'docs/profiles/fantasy_world_dizzy_colours.json', 'clear': False, 'note': DSH.NOTE,
            'default_hint': DSH.HINT}


def _l2_spec(nex):
    """The Layer 2 Enhanced spec whose hook bank this build holds (v1.6 or v1.5, else v1.4: its error names the mismatch)."""
    for spec in (TID_SPEC_L2_V16, TID_SPEC_L2_V15):
        try:
            DSH.Tid(nex, spec)
            return spec
        except ValueError:
            continue
    return TID_SPEC_L2


def recolour(nex, cmap):
    """The Enhanced build + a colour map -> (new .nex, info): Dizzy's patterns (bank 11), table and upload count; on a
    v1.4 to v1.6 build also the object images' colour banks."""
    if TL.is_l2(nex, 'fwd'):
        return DSH.l2_recolour(nex, _l2_spec(nex), 'fwd', cmap)
    return DSH.Tid(nex, TID_SPEC).recolour(cmap)


def colour_identity(peek):
    return DSH.tid_identity(DSH.tid_frames(peek, *TID_SPEC['frames'])[2], TID_SPEC['identity'], TL.is_l2_peek(peek, 'fwd'))


def default_map_for_nex(nex):
    if TL.is_l2(nex, 'fwd'):
        return DSH.l2_spec_map(nex, _l2_spec(nex), 'fwd')
    return DSH.Tid(nex, TID_SPEC).build_map()


def check_sheet(nex, layout):
    DSH.Tid(nex, _l2_spec(nex) if TL.is_l2(nex, 'fwd') else TID_SPEC).check_sheet(layout)
