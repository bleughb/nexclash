"""Barbarian: The Ultimate Warrior (Palace Software, 48K) - engine 'barbarian_the_ultimate_warrior': every figure as
hardware sprites. Facts and decisions: games/barbarian_the_ultimate_warrior.md; hooks:
asm/barbarian_the_ultimate_warrior_hooks.asm; places: docs/sites/barbarian_the_ultimate_warrior.json.

The game composes a frame in a back buffer (SITE buffer.base, 32 bytes a row): it restores clean scenery into it, draws
the figures through ONE piece plotter (an actor's pieces by CALL, the object and floor pieces by JP), then the copier
shows it. The hook at the plotter's entry runs the game's own plotter twice on scratch copies of the buffer in the
Next page at MMU slot 1: plane 0 (0x00 before the call) takes the ink, plane 1 (0xFF) takes ink plus the bits the piece
leaves alone, so for every call the original's buffer result is (buffer AND plane 1) OR plane 0 and the live buffer keeps
the scenery. The hook at the copier's entry shows plane 0 as 16 x 16 sprites (a palette bank a figure type: the player,
the opponent, the third actor, the objects), takes the figures' paper out of the buffer and clears the planes.

The verify replays the recording on the original and runs the hooks from the same state at every plot and every copier
call: registers, memory, ports and the CPU speed against the original's code; the algebra (original result = (buffer AND
F) OR Z with Z and F the original plotter's results on an all-0x00 and an all-0xFF buffer); the planes against the
original code run on the planes; the owner map; and at the copier the sprites against plane 0 on the screen (the
copier's row table), the paper removal against a model of the live buffer, and the picture the player gets (the ULA
plus the sprites) against the original's buffer.
"""
import collections
import copy
import os

from . import barbarian_music as bm
from . import barbarian_painted as bp
from . import hwaddr, runchecks, sitetable
from .detectors import is_barbarian_the_ultimate_warrior      # noqa: F401  (the registry's detector)
from .hooklib import CMP
from .z80tonex import rom48

NAME = 'barbarian_the_ultimate_warrior'
T = sitetable.load(NAME)
S = T.site
PLOT, COPY = S('plotter.entry'), S('copier.entry')
BASE, ROWTAB, SPSAVE = S('buffer.base'), S('local.copier.row_table'), S('local.copier.sp_save')
SCRATCH = S('local.plot.scratch')
ACTOR_CALL, RECS, RECSZ = S('local.actor.plot_call'), S('local.actor.records'), S('local.actor.record_size')
PAGE = 24                   # Next page at MMU slot 1 for the whole game (bank 12's first half); bank 12's second half: slot 0 while a hook runs
CODE_ORG = 0x3800           # hook code in the page
NIBTAB = 0x3D00             # not-address: the page's layout (asm: PLANE0 ... REGBLOCK)
STATE = 0x3D20
OWNER = 0x3D40
V_N, V_SHOWN, V_ENTRY = 0x3D27, 0x3D28, 0x3D21
RESTORE = 0x3E00
REGBLOCK = 0x3F00
FIGCODE = 0x0400            # not-address: in the page of slot 0: "Enhanced colours" (asm: shared)
F_FIG, F_PNT, F_MUS = 0x3DFD, 0x3DFE, 0x3DFF       # the flags of the menu's lines in the slot-1 page
ROM_BANK = 23               # a copy of the ROM: its first page is at slot 0 for the whole game, with room in it for the G+H menu's way in
MUSIC_BANK = 11             # "Atari ST music": the player and the tunes (asm: shared: MUSPG)
Y_WAYS = 0x3400             # and "Painted scenery"'s ways in (asm: shared: Y_WIPE)
PLANE0, PLANE1, PSIZE = 0x2000, 0x2C00, 0xC00
NOWNER = 70                 # not-address: 5 tile rows x 14 tile columns
FIRSTROW, ROWSHOWN = 4, 80  # not-address: the buffer rows the copier shows
TAIL_ADDR = hwaddr.PRINTER_BUFFER
PLOT_SPAN = (0x8FB5, 0x9172)    # not-address: the plotter and its helpers (writers of the buffer that are figures)
DEAD = 200                  # not-address: stack bytes below SP a hook may leave different
TYPES = ('player', 'opponent', 'third actor', 'objects')
COLOURS = ('bright yellow (the player)', 'magenta (the opponent)', 'bright cyan (the third actor)',
           'white (objects: weapons, the floor piece, flying parts)')
RGB332 = (0xFC, 0xE3, 0x1F, 0xFF)
SITES = {PLOT: (0xC3, 'h_plot', PLOT + 4, 'plot'), COPY: (0xC3, 'h_copy', COPY + 4, 'copy')}
EXEC_PCS = set()


def load_profile():
    from . import enginekit
    return enginekit.load_profile(NAME)


def restore_tail(p, s):
    """The start-up tail puts the snapshot's bytes back before the game starts (as Jack the Nipper's): the tail jumps to
    code in the slot-1 page, which copies a backup over the tail and runs the tail's register restore again."""
    from . import z80tonex as zt
    tail, _, restore, _ = zt.build_tail(s, p.tail_addr, p.slot1, False)
    entry = RESTORE + len(tail)
    slot0 = b'\xED\x91' + bytes((hwaddr.NR_MMU0, 2 * ROM_BANK)) if p.rom_copy else b''
    code = (b'\xF3' + slot0 + b'\x21' + zt.w16(RESTORE) + b'\x11' + zt.w16(p.tail_addr) + b'\x01' + zt.w16(len(tail)) + b'\xED\xB0'
            + tail[restore:])
    end = entry + len(code)
    if end > REGBLOCK:
        raise ValueError('tail restore 0x%04X-0x%04X runs into the register block' % (RESTORE, end))
    page = bytearray(p.page)
    page[RESTORE - 0x2000:entry - 0x2000] = bytes(s.read(p.tail_addr + i) for i in range(len(tail)))
    page[entry - 0x2000:end - 0x2000] = code
    p.page = bytes(page)
    p.original_pc, p.tail_restore_bytes, s.pc = s.pc, len(tail), entry


class _PagePatch:
    """What both builds share: the slot-1 page, the tail restore."""
    stub_extra = b''
    setup_call = None
    hook_page_data = b''
    uses_printer_buffer = True
    started = False                         # the boot checks set it: memory as the game finds it, not as the build has it
    rom_copy = False                        # slot 0 has the copy of the ROM (ROM_BANK) while the game runs
    keep_printer_buffer = True              # the game reads 253 bytes of the printer buffer
    tail_addr = TAIL_ADDR

    def __init__(self, code=b''):
        page = bytearray(8192)
        page[PLANE1 - 0x2000:PLANE1 - 0x2000 + PSIZE] = b'\xFF' * PSIZE        # plane 1 reads 0xFF before a call
        page[CODE_ORG - 0x2000:CODE_ORG - 0x2000 + len(code)] = code
        self.page = bytes(page)
        self.slot1 = (PAGE, REGBLOCK)
        self.sites, self.low, self.more = [], bytes(8192), {}       # the sites, bank 12's second half, the banks of the lines that are on

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Barbarian patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:hwaddr.BANK_SIZE]), bytes(ram[hwaddr.BANK_SIZE:2 * hwaddr.BANK_SIZE]), bytes(ram[2 * hwaddr.BANK_SIZE:])
        restore_tail(self, snap)
        self.extra_banks = {PAGE // 2: self.page + self.low, **self.more}


class PlainPatch(_PagePatch):
    """The plain .nex: no hooks; the slot-1 page holds only the tail restore."""
    name = 'Barbarian plain conversion'
    rom_copy = True                         # the game reads bytes of the ROM as data (site local.answer.offset), and the Next's own has others there

    def __init__(self):
        super().__init__()
        self.more = {ROM_BANK: bytes(rom48())}


class Patch(_PagePatch):
    """The clash fix; figures: the painted ones (barbarian_painted.Figures), "Enhanced colours"; painted: "Painted scenery", which goes with them;
    pack_path: a test build's, for a loader that does not write it; music: "Atari ST music" (barbarian_music.Music); room: banks of the lines that are off, listed empty: a line cannot add banks"""
    name = 'Barbarian figures -> hardware sprites (slot-1 page, two-plane scratch redirect)'
    rom_copy = True

    def apply(self, snap):
        if self.painted:            # the opening screen's colours: with the start-up, which writes them; the build has that screen black
            at, o = hwaddr.ATTR - hwaddr.SCREEN, int(self.prof['pack_hooks']['syms']['j_cells'], 16) - 0xE000        # not-address: slot 7
            bank = bytearray(snap.banks[5])
            self.reader[o:o + hwaddr.ATTR_SIZE] = bank[at:at + hwaddr.ATTR_SIZE]
            if self.started:        # what the start-up leaves when there is no pack
                self.page = self.page[:F_PNT - 0x2000] + b'\0' + self.page[F_PNT - 0x1FFF:]
            else:
                bank[at:at + hwaddr.ATTR_SIZE] = bytes(hwaddr.ATTR_SIZE)
                snap.banks[5] = bytes(bank)
            self.more[bp.PACK_BANK] = bytes(self.reader) + self.paint
        super().apply(snap)

    def __init__(self, prof=None, figures=None, painted=False, pack_path=None, room=(), music=None):
        self.prof, self.figures, self.painted, self.music = prof or load_profile(), figures, painted, music
        if painted and not figures:
            raise ValueError('the painted scenery goes with the painted figures')
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        if self.syms['h_plot'] != CODE_ORG:
            raise ValueError('hook code assembled at 0x%04X, not 0x%04X' % (self.syms['h_plot'], CODE_ORG))
        self.code = bytes.fromhex(h['page'])
        super().__init__(self.code)
        self.more = {ROM_BANK: bytes(rom48()), **{k: bytes(hwaddr.BANK_SIZE) for k in room}}
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = self.syms['setup']
        self.low = bytes.fromhex(h['low']).ljust(8192, b'\0')
        jump = lambda site, op, at: (S(site), T.expected(site)[:3], bytes((op,)) + at.to_bytes(2, 'little'))
        self.sites = [jump('plotter.entry', 0xC3, self.syms['h_plot']), jump('copier.entry', 0xC3, self.syms['h_copy'])]
        wipes = [jump('local.clear.line', 0xC3, self.syms['b_line']), jump('local.clear.short', 0xC3, self.syms['b_short']),
                 jump('local.scene.colours', 0xC3, self.syms['b_row'])]
        self.sites += wipes
        if figures:
            g = self.prof['figures_hooks']
            y = self.fig_syms = figure_syms(self.prof)
            ways, code = bytes.fromhex(g['ways']), bytes.fromhex(g['figs'])[:y['packs'] - FIGCODE]
            page, low = bytearray(self.page), bytearray(self.low)
            page[:len(ways)] = ways
            state = bytes.fromhex(g['state'])
            page[y['state'] - 0x2000:y['state'] - 0x2000 + len(state)] = state
            page[F_FIG - 0x2000] = 1
            low[FIGCODE:FIGCODE + len(code)] = code
            low[y['packs']:y['packs'] + len(figures.tables)] = figures.tables
            self.page, self.low = bytes(page), bytes(low)
            self.more.update({bp.FIG_PAGE // 2 + k: figures.packed[k * hwaddr.BANK_SIZE:(k + 1) * hwaddr.BANK_SIZE].ljust(hwaddr.BANK_SIZE, b'\0')
                              for k in range(bp.FIG_PAGES // 2)})
            # the plotter is the game's own again: the figures go on being drawn into its buffer, which this line never shows
            self.sites = [jump('copier.entry', 0xC3, y['x_copy']), jump('local.actor.picture', 0xC3, y['x_act']),
                          jump('local.actor.pieces', 0xCD, y['x_draw']),
                          jump('local.object.draw', 0xC3, y['x_obj']), jump('local.star.print', 0xCD, y['x_star'])] + wipes
        if painted:
            g = self.prof['painted_hooks']
            y = {k: int(v, 16) for k, v in g['syms'].items()}
            page, ways = bytearray(self.page), bytes.fromhex(g['yways'])
            page[Y_WAYS - 0x2000:Y_WAYS - 0x2000 + len(ways)] = ways
            page[F_PNT - 0x2000] = 1
            self.page = bytes(page)
            self.reader = bp.reader_page(self.prof['pack_hooks'], pack_path)
            self.paint = bytes.fromhex(g['paint']).ljust(8192, b'\0')
            self.sites += [jump(n, op, y[e]) for n, op, e in (
                ('local.text.print', 0xC3, 'y_text'), ('local.clear.cells', 0xCD, 'y_cells'), ('local.clear.cells22', 0xCD, 'y_cells'),
                ('local.fade.in', 0xC3, 'y_in'), ('local.fade.out', 0xCD, 'y_out'), ('local.windows', 0xC3, 'y_windows'),
                ('local.serpent.picture', 0xC3, 'y_serpent'))]
        if music:                   # bytes and sites of its own only: it goes with every other line
            g = self.prof['music_hooks']
            z = self.music_syms = {k: int(v, 16) for k, v in g['syms'].items()}
            page, low = bytearray(self.page), bytearray(self.low)
            for at, part in (('Z_WAYS', 'zways'), ('Z_MORE', 'zmore'), ('Z_LAST', 'zlast')):
                b, o = bytes.fromhex(g[part]), z[at] - 0x2000
                if any(page[o:o + len(b)]):
                    raise ValueError('no room for the music\'s hooks at %04X' % z[at])
                page[o:o + len(b)] = b
            page[F_MUS - 0x2000] = 1
            o = z['hlib_pace_wait']         # LD B,A / LD A,(the window's flag): z_wait does them
            if low[o:o + 4] != bytes((0x47, 0x3A, 0xAA, 0x3D)):
                raise ValueError('the pace\'s wait begins with other bytes: %s' % low[o:o + 4].hex())
            low[o:o + 3] = bytes((0xC3,)) + z['z_wait'].to_bytes(2, 'little')
            self.page, self.low = bytes(page), bytes(low)
            self.more[MUSIC_BANK], self.music_left = music.pages(z, bytes.fromhex(g['mus']))
            self.sites += [jump(n, op, z[e]) for n, op, e in (
                ('main.loop', 0xC3, 'z_halt'), ('local.delay.outer', 0xC3, 'z_delay'), ('local.key.down', 0xC3, 'z_keys'),
                ('local.beep.play', 0xC3, 'z_beep'), ('local.tune.menu', 0xCD, 'z_menu'), ('local.tune.end', 0xCD, 'z_menu'),
                ('local.page.first', 0xCD, 'z_page'), ('local.pause.begin', 0xCD, 'z_pause'), ('local.beep.rise', 0xCD, 'z_rise'))]
            self.sites.append((S('local.beep.up'), T.expected('local.beep.up')[:2], b'\x3E\x08'))      # the effects under the tune: MIC, not EAR


def figure_syms(prof=None):
    return {k: int(v, 16) for k, v in (prof or load_profile())['figures_hooks']['syms'].items()}


def painted_pack():
    """The picture pack from the paintings ($NEXCLASH_PAINTINGS) -> (its bytes, its entries, the Scenery), or None"""
    from . import nxc, nxcout
    paint = bp.folder()
    if not paint:
        return None
    nxc.ZX0_DIR = nxcout.zx0_dir()
    return bp.picture_pack(paint, nxc.zx0)


def painted_figures(z80, prof=None):
    """The painted figures ($NEXCLASH_PAINTINGS) for "Enhanced colours", or None"""
    from . import nxc, nxcout
    from .z80tonex import Z80Snapshot
    paint = bp.folder()
    if not paint:
        return None
    nxc.ZX0_DIR = nxcout.zx0_dir()
    return bp.Figures(paint, Z80Snapshot(str(z80)).read, figure_syms(prof), nxc.zx0)


def st_music():
    """The tunes from the kept trace ($NEXCLASH_MUSIC) for "Atari ST music", or None"""
    d = bm.folder()
    return bm.Music(os.path.join(d, bm.FILE)) if d else None


def build(z80, out, name, say=print):
    """Both builds with their boot checks. -> (ok, patch)"""
    import hashlib
    from . import z80tonex as zt
    from .enginekit import restored_boot_check
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    bad = []
    patch = None
    figures, pack, room = painted_figures(z80), painted_pack(), ()
    if figures:
        room = (bp.PACK_BANK, *range(bp.FIG_PAGE // 2, (bp.FIG_PAGE + bp.FIG_PAGES) // 2))
        with open(os.path.join(out, name + '.nxb'), 'wb') as f:
            f.write(pack[0])
        say('Figures   : %d different tiles, %d bytes packed, at most %d a figure' % (len(figures.tiles.at), len(figures.packed), figures.most))
        say('Pack      : %s.nxb  %d bytes, %d entries' % (name, len(pack[0]), len(pack[1])))
    music = st_music()
    if music:
        room += (MUSIC_BANK,)
    path = os.environ.get('NEXCLASH_PACK_PATH') or None
    builds = [('Plain', PlainPatch(), ''), ('Sprites', Patch(room=room), '_sprites')]
    if figures:
        builds += [('Enhanced', Patch(figures=figures, room=room), '_enhanced'),
                   ('Painted', Patch(figures=figures, painted=True, pack_path=path, room=room), '_painted')]
    if music:
        builds.append(('Music', Patch(music=music, room=room), '_music'))
    for label, p, suffix in builds:
        path = os.path.join(out, name + suffix + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=p, keep_printer_buffer=True)
        p.started = True
        b = check(path, z80, p, (conv[1], conv[1] + len(conv[2])))
        b += restored_boot_check(path, z80, p) + restored_boot_check(path, z80, p, nexload=True)
        say('%-10s: %s  %s  boot %s  (tail 0x%04X, %d bytes, put back)' % (
            label, os.path.basename(path), md5(path), 'OK' if not b else 'MISMATCH %s' % str(b[:3])[:200],
            conv[1], len(conv[2])))
        bad += b
        patch = p if label == 'Sprites' else patch
    return not bad, patch


# ---------------------------------------------------------------------------------------------
# The Next's side: registers, sprite attributes and patterns
# ---------------------------------------------------------------------------------------------

class NextState:
    def __init__(self):
        self.nr = {}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(hwaddr.BANK_SIZE)
        self.patp = 0
        self.ports = []
        self.sel = 0

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val

    def port(self, port, val):
        if port & 0xFF == 0x5B:
            self.pat[self.patp % hwaddr.BANK_SIZE] = val
            self.patp += 1
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = val
        else:
            self.ports.append((port & 0xFF, val))

    def visible(self, i):
        return bool(self.attr[i][3] & 0x80)

    def pixels(self, i, out=None):
        """Ink pixels of a visible 4-bit sprite in ULA coordinates, inside the 256 x 192 screen (the sprite clip window)."""
        out = set() if out is None else out
        a0, a1, a2, a3, a4 = self.attr[i]
        if not a3 & 0x80:
            return out
        if not (a3 & 0x40 and a4 & 0x80):
            out.add('not a 4-bit sprite')
            return out
        x = a0 + (a2 & 1) * 256 - 32
        y = a1 + (a4 & 1) * 256 - 32
        base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
        for j in range(16):
            p = base + j * 8
            for k in range(8):
                b = self.pat[p + k]
                if b:
                    for xx, v in ((x + 2 * k, b >> 4), (x + 2 * k + 1, b & 15)):
                        if v and 0 <= xx < 256 and 0 <= y + j < 192:
                            out.add((xx, y + j))
        return out


class _Ports:
    def __init__(self, ns=None, ports=None):
        self.ns, self.ports = ns, ports

    def read_port(self, regs, port):
        if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA:   # NR 7 reads back the programmed speed (bits 1:0)
            return self.ns.nr.get(getattr(self.ns, 'sel', 0), 0)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


# ---------------------------------------------------------------------------------------------
# Memory views the machines run on
# ---------------------------------------------------------------------------------------------

def _below_sp(a, sp):
    """Whether a is within DEAD bytes below SP or the two bytes at it (the stack wraps at the top of memory)."""
    d = (sp - a) & 0xFFFF
    return d <= DEAD or d >= 0xFFFE  # not-address: the two bytes at SP, as offsets mod 64K


def in_buf(a):
    return BASE <= a < BASE + PSIZE


class _O:
    """The original: the replay's memory, writes kept in ov (RAM only)."""

    def __init__(self, get, fill=None):
        self.get, self.ov, self.fill = get, {}, fill

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        if self.fill is not None and in_buf(a):
            return self.fill(a)
        return self.get(a)

    def __setitem__(self, a, v):
        if a >= hwaddr.SCREEN:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _P(_O):
    """The patched build: its page at 0x2000-0x3FFF (RAM, kept across the replay), the sites' new bytes; the buffer
    may read from a model (fill)."""

    def __init__(self, get, vpage, psite, fill=None):
        _O.__init__(self, get, fill)
        self.page, self.psite, self.pw, self.err, self.R = vpage, psite, {}, [], None

    def __getitem__(self, a):
        if 0x2000 <= a < hwaddr.SCREEN:
            return self.page[a - 0x2000]
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        if v is not None:
            return v
        return _O.__getitem__(self, a)

    def __setitem__(self, a, v):
        if 0x2000 <= a < hwaddr.SCREEN:
            self.page[a - 0x2000] = v
            self.pw[a] = v
        elif a < 0x2000:
            self.err.append(('write to the ROM area', a))
        else:
            if a in self.psite:
                self.err.append(('wrote a patch site', a))
            self.ov[a] = v


def _psite(patch):
    return {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def _run_to(sim, ret, sp, limit=300000, record=False):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not (R[24] == ret and R[12] == sp):
        pc = R[24]
        if record and 0x2000 <= pc < hwaddr.SCREEN:
            EXEC_PCS.add(pc)
        ops[mem[pc]]()
        n += 1
        if n > limit:
            return False
    return True


# ---------------------------------------------------------------------------------------------
# The slot-1 page's stores in the simulator (SkoolKit drops writes below 0x4000); the forms the hooks use
# ---------------------------------------------------------------------------------------------

def _writable_slot1(sim, store):
    """SkoolKit drops every write below 0x4000 (its opcodes test addr > 0x3FFF); on the Next slot 1 is this build's
    RAM page. Wrap the store opcodes the draw uses so a write into 0x2000-0x3FFF reaches the page: LD (HL),r,
    LD (HL),n, LD (DE),A, LD (BC),A, LD (IY+d),r / n. The hooks' own stores (LD (nn),A / rr, PUSH on the hook stack, LD (IX+d)) go
    through other opcodes: wrapped too where a hook uses them (_hook_stores)."""
    R, mem, ops = sim.registers, sim.memory, sim.opcodes

    def wrap(table, op, target, value):
        fn = table[op]

        def g():
            a = target()
            if 0x2000 <= a < hwaddr.SCREEN:
                v = value()
                fn()
                store(a, v)
            else:
                fn()
        table[op] = g
    hl = lambda: R[6] << 8 | R[7]
    for op, ri in {0x70: 2, 0x71: 3, 0x72: 4, 0x73: 5, 0x74: 6, 0x75: 7, 0x77: 0}.items():
        wrap(ops, op, hl, lambda ri=ri: R[ri])
    wrap(ops, 0x36, hl, lambda: mem[(R[24] + 1) & 0xFFFF])
    wrap(ops, 0x12, lambda: R[4] << 8 | R[5], lambda: R[0])
    wrap(ops, 0x02, lambda: R[2] << 8 | R[3], lambda: R[0])
    iyd = lambda: ((R[10] << 8 | R[11]) + ((mem[(R[24] + 2) & 0xFFFF] ^ 0x80) - 0x80)) & 0xFFFF
    fd = sim.after_FD                       # LD (IY+d),r / n: Jack the Nipper II's blits address the buffer through IY
    for op, ri in {0x70: 2, 0x71: 3, 0x72: 4, 0x73: 5, 0x74: 6, 0x75: 7, 0x77: 0}.items():
        wrap(fd, op, iyd, lambda ri=ri: R[ri])
    wrap(fd, 0x36, iyd, lambda: mem[(R[24] + 3) & 0xFFFF])
    _hook_stores(sim, store)


def _hook_stores(sim, store):
    """The stores the hook code makes in its page (state and stack): run each instruction, then write what the Next
    would have written, for the forms the hooks use: LD (nn),A; LD (nn),HL; LD (nn),rr (ED); LD (nn),SP (ED 73);
    PUSH rr, PUSH IX / IY, CALL and CALL cc (to the hook stack); LD (IX+d),r / n. A form missed here leaves the page short of a byte and the
    sprite check fails."""
    R, mem, ops, ed = sim.registers, sim.memory, sim.opcodes, sim.after_ED

    def pre(table, op, writes):
        fn = table[op]

        def g():
            ws = [(a, v) for a, v in writes() if 0x2000 <= a < hwaddr.SCREEN]
            fn()
            for a, v in ws:
                store(a, v)
        table[op] = g
    nn = lambda: mem[(R[24] + 1) & 0xFFFF] | mem[(R[24] + 2) & 0xFFFF] << 8
    nn_ed = lambda: mem[(R[24] + 2) & 0xFFFF] | mem[(R[24] + 3) & 0xFFFF] << 8
    pre(ops, 0x32, lambda: [(nn(), R[0])])
    pre(ops, 0x22, lambda: [(nn(), R[7]), ((nn() + 1) & 0xFFFF, R[6])])
    for op, (hi, lo) in {0x43: (2, 3), 0x53: (4, 5), 0x63: (6, 7)}.items():
        pre(ed, op, lambda hi=hi, lo=lo: [(nn_ed(), R[lo]), ((nn_ed() + 1) & 0xFFFF, R[hi])])
    pre(ed, 0x73, lambda: [(nn_ed(), R[12] & 255), ((nn_ed() + 1) & 0xFFFF, R[12] >> 8)])
    sp2 = lambda hi, lo: [((R[12] - 1) & 0xFFFF, R[hi]), ((R[12] - 2) & 0xFFFF, R[lo])]
    for op, (hi, lo) in {0xC5: (2, 3), 0xD5: (4, 5), 0xE5: (6, 7), 0xF5: (0, 1)}.items():
        pre(ops, op, lambda hi=hi, lo=lo: sp2(hi, lo))
    ret_to = lambda n: (R[24] + n) & 0xFFFF
    pre(ops, 0xCD, lambda: [((R[12] - 1) & 0xFFFF, ret_to(3) >> 8), ((R[12] - 2) & 0xFFFF, ret_to(3) & 255)])
    taken = {0xC4: lambda f: not f & 0x40, 0xCC: lambda f: f & 0x40, 0xD4: lambda f: not f & 1, 0xDC: lambda f: f & 1,
             0xE4: lambda f: not f & 4, 0xEC: lambda f: f & 4, 0xF4: lambda f: not f & 0x80, 0xFC: lambda f: f & 0x80}
    for op, cc in taken.items():            # CALL cc: the return address only when the call is taken
        pre(ops, op, lambda cc=cc: [((R[12] - 1) & 0xFFFF, ret_to(3) >> 8), ((R[12] - 2) & 0xFFFF, ret_to(3) & 255)]
            if cc(R[1]) else [])
    dd = sim.after_DD
    pre(dd, 0xE5, lambda: [((R[12] - 1) & 0xFFFF, R[8]), ((R[12] - 2) & 0xFFFF, R[9])])     # PUSH IX
    pre(sim.after_FD, 0xE5, lambda: [((R[12] - 1) & 0xFFFF, R[10]), ((R[12] - 2) & 0xFFFF, R[11])])     # PUSH IY
    ixd = lambda: ((R[8] << 8 | R[9]) + ((mem[(R[24] + 2) & 0xFFFF] ^ 0x80) - 0x80)) & 0xFFFF
    for op, ri in {0x70: 2, 0x71: 3, 0x72: 4, 0x73: 5, 0x74: 6, 0x75: 7, 0x77: 0}.items():
        pre(dd, op, lambda ri=ri: [(ixd(), R[ri])])
    pre(dd, 0x36, lambda: [(ixd(), mem[(R[24] + 3) & 0xFFFF])])


# Memory-writing instructions by prefix, and those _writable_slot1 / _hook_stores model for the slot-1 page.
_W_MAIN = {0x02, 0x12, 0x22, 0x32, 0x34, 0x35, 0x36, 0x70, 0x71, 0x72, 0x73, 0x74, 0x75, 0x77, 0xE3,
           0xC4, 0xCC, 0xD4, 0xDC, 0xE4, 0xEC, 0xF4, 0xFC, 0xCD, 0xC5, 0xD5, 0xE5, 0xF5,
           0xC7, 0xCF, 0xD7, 0xDF, 0xE7, 0xEF, 0xF7, 0xFF}
_W_ED = {0x43, 0x53, 0x63, 0x73, 0x67, 0x6F, 0xA0, 0xA8, 0xB0, 0xB8, 0xA2, 0xAA, 0xB2, 0xBA}
_W_XY = {0x22, 0x34, 0x35, 0x36, 0x70, 0x71, 0x72, 0x73, 0x74, 0x75, 0x77, 0xE3, 0xE5}
_M_MAIN = {0x02, 0x12, 0x22, 0x32, 0x36, 0x70, 0x71, 0x72, 0x73, 0x74, 0x75, 0x77,
           0xC4, 0xCC, 0xD4, 0xDC, 0xE4, 0xEC, 0xF4, 0xFC, 0xCD, 0xC5, 0xD5, 0xE5, 0xF5}
_M_ED = {0x43, 0x53, 0x63, 0x73}
_M_DD = {0x36, 0x70, 0x71, 0x72, 0x73, 0x74, 0x75, 0x77, 0xE5}
_M_FD = {0x36, 0x70, 0x71, 0x72, 0x73, 0x74, 0x75, 0x77, 0xE5}


def _store_form_problems(get, pcs):
    """Hook-page instructions that write memory in a form the slot-1 model does not carry into the page (SkoolKit
    would drop the write silently): [(pc, bytes)]. get(addr) -> byte; pcs: the executed PCs (EXEC_PCS)."""
    out = []
    for pc in sorted(pcs):
        b0, b1, b3 = get(pc), get((pc + 1) & 0xFFFF), get((pc + 3) & 0xFFFF)
        if b0 == 0xCB:
            w, m = (b1 & 7) == 6 and not 0x40 <= b1 < 0x80, False
        elif b0 == 0xED:
            w, m = b1 in _W_ED, b1 in _M_ED
        elif b0 in (0xDD, 0xFD):
            if b1 == 0xCB:
                w, m = not 0x40 <= b3 < 0x80, False
            else:
                w, m = b1 in _W_XY, b1 in (_M_DD if b0 == 0xDD else _M_FD)
        else:
            w, m = b0 in _W_MAIN, b0 in _M_MAIN
        if w and not m:
            out.append(('%04X' % pc, bytes(get((pc + k) & 0xFFFF) for k in range(4)).hex()))
    return out


def _patched_sim(p, ns, speed_note=None):
    from skoolkit.simulator import Simulator
    from .z80n import install
    sim = Simulator(p, {})
    p.R = sim.registers
    _writable_slot1(sim, p.__setitem__)
    install(sim, ns.nextreg)
    sim.set_tracer(_Ports(ns=ns))
    return sim


def tile_of(a):
    """The owner-map tile of a buffer address, or None outside the shown rows and columns."""
    row, col = (a - BASE) >> 5, (a - BASE) & 31
    if not FIRSTROW <= row < FIRSTROW + ROWSHOWN or not 2 <= col <= 29:
        return None
    return ((row - FIRSTROW) >> 4) * 14 + ((col - 2) >> 1)


def type_of(get, sp, iy):
    """The figure type of a plot call, from the game: the actor call's record (IY), else objects."""
    ret = get(sp) | get(sp + 1) << 8
    if ret == ACTOR_CALL + 3 and iy >> 8 == RECS >> 8 and 0 <= (iy & 255) - (RECS & 255) < 3 * RECSZ:
        k, r = divmod((iy & 255) - (RECS & 255), RECSZ)
        if r == 0:
            return k
    return 3


# ---------------------------------------------------------------------------------------------
# One plot event
# ---------------------------------------------------------------------------------------------

def plot_event(patch, R, get, vpage, ns, psite, full=True):
    """The original plotter and the patched hook from the same state R at the plotter's entry. The patched machine's page
    (vpage) and the Next side (ns) carry on. -> (failures, info Counter)"""
    from .simpool import machine
    Sim = _rw()
    fl, info = [], collections.Counter()
    sp0 = R[12]
    ret = get(sp0) | get(sp0 + 1) << 8
    o = _O(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=[]))
    if not _run_to(so, ret, (sp0 + 2) & 0xFFFF):
        return ['original did not return'], info
    pre0 = bytes(vpage[PLANE0 - 0x2000:PLANE0 - 0x2000 + PSIZE])
    pre1 = bytes(vpage[PLANE1 - 0x2000:PLANE1 - 0x2000 + PSIZE])
    own0 = bytes(vpage[OWNER - 0x2000:OWNER - 0x2000 + NOWNER])
    p = _P(get, vpage, psite)
    sp = _patched_sim(p, ns)
    sp.registers[:] = list(R)
    speed = ns.nr.get(7, 0)
    n0 = len(ns.ports)
    iy, ir = (R[10], R[11]), R[13]
    t0 = sp.registers[25]
    try:
        ok = _run_to(sp, ret, (sp0 + 2) & 0xFFFF, record=True)
    except Exception as x:
        return ['hook crashed: %s' % str(x)[:80]], info
    if not ok:
        return ['hook did not return'], info
    Rp, Ro = sp.registers, so.registers
    info['hook T'] = Rp[25] - t0 - (Ro[25] - R[25])
    if (Rp[10], Rp[11]) != iy or Rp[13] != ir:
        fl.append('IY or I changed')
    for e in p.err:
        fl.append('%s %04X' % e)
    diff = [i for i in CMP if Ro[i] != Rp[i]]
    for i in diff:
        info['register %d differs' % i] += 1
    if diff and full:
        key = (ret, tuple(diff))
        k = _DEADN[key]
        _DEADN[key] += 1
        if k < 25 or k % 40 == 0:      # a register the plotter leaves different must be dead at the caller: proved on a sample
            if _dead_regs(get, o.ov, Ro, Rp, diff):
                info['register difference dead (proved)'] += 1
            else:
                fl.append('registers %s differ and are read later' % diff)
    if ns.nr.get(7, 0) != speed:
        fl.append('speed not restored')
    if len(ns.ports) != n0:
        fl.append('port writes %s' % ns.ports[n0:][:3])
        del ns.ports[n0:]
    for a, v in p.ov.items():
        if in_buf(a):
            fl.append('the hook wrote the live buffer %04X' % a)
            break
    top = Rp[12]
    for a in set(o.ov) | set(p.ov):
        if in_buf(a) or SCRATCH <= a < SCRATCH + 3 or _below_sp(a, top):
            continue
        if o.ov.get(a, get(a)) != p.ov.get(a, get(a)):
            fl.append('memory %04X: original %02X, patched %02X' % (a, o.ov.get(a, get(a)), p.ov.get(a, get(a))))
            break
    if any(a >= BASE + PSIZE for a in o.ov if BASE + PSIZE <= a < BASE + 0x1200):  # not-address: how far past the planes to look
        fl.append('the plot reaches beyond the planes')
    for r in (Ro[6] << 8 | Ro[7],):
        if r != (Rp[6] << 8 | Rp[7]):
            pass
    if not full:
        return fl, info
    # the algebra: original result == (buffer AND F) OR Z, Z and F the plotter's results on an all-0x00 / all-0xFF buffer
    Z, F = _fill_run(R, get, ret, sp0, 0x00), _fill_run(R, get, ret, sp0, 0xFF)
    if Z is None or F is None:
        fl.append('fill run did not finish')
        return fl, info
    for a in set(Z) | set(F) | {a for a in o.ov if in_buf(a)}:
        want = (get(a) & F.get(a, 0xFF)) | Z.get(a, 0)
        if o.ov.get(a, get(a)) != want:
            fl.append('algebra %04X: original %02X, (b AND F) OR Z %02X' % (a, o.ov.get(a, get(a)), want))
            break
    info['algebra bytes'] += len(set(Z) | set(F))
    # the planes: the original plotter run on the planes' own contents
    for pre, base, plane in ((pre0, PLANE0, 0), (pre1, PLANE1, 1)):
        W = _fill_run(R, get, ret, sp0, None, fill=lambda a, pre=pre: pre[a - BASE])
        if W is None:
            fl.append('plane run did not finish')
            continue
        now = vpage[base - 0x2000:base - 0x2000 + PSIZE]
        want = bytearray(pre)
        for a, v in W.items():
            want[a - BASE] = v
        if bytes(now) != bytes(want):
            k = next(i for i in range(PSIZE) if now[i] != want[i])
            fl.append('plane %d byte %03X: patched %02X, the plotter on the plane %02X' % (plane, k, now[k], want[k]))
    # the owner map: every tile the figure's ink reaches names the call's figure type
    typ = type_of(get, sp0, R[10] << 8 | R[11])
    tiles = {tile_of(a) for a, v in Z.items() if v}
    tiles.discard(None)
    bad = [t for t in tiles if vpage[OWNER - 0x2000 + t] != typ + 1]
    if bad:
        fl.append('tile %d owner %d, expected %d' % (bad[0], vpage[OWNER - 0x2000 + bad[0]], typ + 1))
    info['ink tiles checked'] += len(tiles)
    info['type %d' % typ] += 1
    info['calls with ink'] += bool(any(Z.values()))
    row_hi = max([(a - BASE) >> 5 for a in Z] or [0])
    info['highest row'] = max(info['highest row'], row_hi)
    return fl, info


_DEADN = collections.Counter()
DEAD_RUN = 400000           # not-address: instructions a dead-register run may take


def _dead_regs(get, writes, ro, rp, diff, n=DEAD_RUN):
    """Whether the registers in diff (index list) are dead after the plot: the original machine run on from its return
    state, once as it is and once with those registers as the patched run left them, in lockstep. They are dead when every
    register agrees again (overwritten) and memory agrees too (stack bytes below SP apart), with both machines on the
    same PC at every step on the way. A different path, or no agreement within n instructions: live."""
    from skoolkit.simulator import Simulator
    mem = bytearray(get(a) for a in range(65536))
    for a, v in writes.items():
        mem[a] = v
    sims = []
    for patched in (False, True):
        r = list(ro)
        if patched:
            for i in diff:
                r[i] = rp[i]
        sim = Simulator(bytearray(mem), {})
        sim.registers[:] = r
        sims.append(sim)
    A, B = sims
    ra, rb = A.registers, B.registers
    for _ in range(n):
        A.opcodes[A.memory[ra[24]]]()
        B.opcodes[B.memory[rb[24]]]()
        if ra[24] != rb[24]:
            return False
        if all(ra[i] == rb[i] for i in CMP):
            if A.memory == B.memory:
                return True
            sp = ra[12]
            return all(0 < (sp - a) & 0xFFFF <= 0x100 for a in range(65536) if A.memory[a] != B.memory[a])
    return False


def _fill_run(R, get, ret, sp0, value, fill=None):
    """The original plotter from R on a buffer that reads `value` (or fill(a)): -> its buffer writes, or None."""
    from .simpool import machine
    Sim = _rw()
    f = fill or (lambda a: value)
    o = _O(get, f)
    s = machine(Sim, o, list(R), 'z')
    s.set_tracer(_Ports(ports=[]))
    if not _run_to(s, ret, (sp0 + 2) & 0xFFFF):
        return None
    return {a: v for a, v in o.ov.items() if in_buf(a)}


# ---------------------------------------------------------------------------------------------
# One copier event
# ---------------------------------------------------------------------------------------------

def row_dest(get, r):
    """(screen x byte, screen y) of the buffer row r (4 to 92) from the copier's table."""
    d = get(ROWTAB + 2 * (r - FIRSTROW)) | get(ROWTAB + 2 * (r - FIRSTROW) + 1) << 8
    return d & 31, ((d >> 5) & 0xC0) | ((d >> 8) & 7) | ((d >> 2) & 0x38)


def model_pixels(plane0, get, rows=None):
    """The screen pixels of plane 0 in the copied rows and columns."""
    out = set()
    for r in range(FIRSTROW, FIRSTROW + ROWSHOWN):
        x0, y = row_dest(get, r)
        for c in range(2, 30):
            b = plane0[(r << 5) + c]
            if b:
                for k in range(8):
                    if b >> (7 - k) & 1:
                        out.add(((x0 + c - 2) * 8 + k, y))
    return out


def copy_event(patch, R, get, vpage, ns, psite, pb):
    """The copier hook from the state R at the copier's entry, on the patched machine's buffer model pb (bytearray of
    PSIZE). -> (failures, info, new model buffer)"""
    from .simpool import machine
    Sim = _rw()
    fl, info = [], collections.Counter()
    sp0 = R[12]
    o = _O(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=[]))
    if not _run_to(so, COPY + 4, sp0):
        return ['original did not reach the resume point'], info, pb
    p0 = bytes(vpage[PLANE0 - 0x2000:PLANE0 - 0x2000 + PSIZE])
    p1 = bytes(vpage[PLANE1 - 0x2000:PLANE1 - 0x2000 + PSIZE])
    own = bytes(vpage[OWNER - 0x2000:OWNER - 0x2000 + NOWNER])
    shown0 = vpage[V_SHOWN - 0x2000]
    before = [list(a) for a in ns.attr]
    p = _P(get, vpage, psite, fill=lambda a: pb[a - BASE])
    sp = _patched_sim(p, ns)
    sp.registers[:] = list(R)
    speed = ns.nr.get(7, 0)
    n0 = len(ns.ports)
    iy, ir = (R[10], R[11]), R[13]
    t0 = sp.registers[25]
    try:
        ok = _run_to(sp, COPY + 4, sp0, limit=3000000, record=True)
    except Exception as x:
        return ['hook crashed: %s' % str(x)[:80]], info, pb
    if not ok:
        return ['hook did not reach the resume point'], info, pb
    Rp, Ro = sp.registers, so.registers
    info['hook T'] = Rp[25] - t0 - (Ro[25] - R[25])
    if (Rp[10], Rp[11]) != iy or Rp[13] != ir:
        fl.append('IY or I changed')
    for e in p.err:
        fl.append('%s %04X' % e)
    for i in CMP:
        if Ro[i] != Rp[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, Ro[i], Rp[i]))
    if ns.nr.get(7, 0) != speed:
        fl.append('speed not restored')
    if len(ns.ports) != n0:
        fl.append('port writes %s' % ns.ports[n0:][:3])
        del ns.ports[n0:]
    top = Rp[12]
    for a in set(o.ov) | set(p.ov):
        if in_buf(a) or _below_sp(a, top):
            continue
        if o.ov.get(a, get(a)) != p.ov.get(a, get(a)):
            fl.append('memory %04X: original %02X, patched %02X' % (a, o.ov.get(a, get(a)), p.ov.get(a, get(a))))
            break
    # the buffer: the model AND plane 1 over the copied rows and columns, nothing else
    new = bytearray(pb)
    for r in range(FIRSTROW, FIRSTROW + ROWSHOWN):
        for c in range(2, 30):
            new[(r << 5) + c] &= p1[(r << 5) + c]
    got = bytearray(pb)
    for a, v in p.ov.items():
        if in_buf(a):
            got[a - BASE] = v
    if got != new:
        k = next(i for i in range(PSIZE) if got[i] != new[i])
        fl.append('buffer byte %03X after the hook: %02X, model %02X' % (k, got[k], new[k]))
    # the planes and the owner map are clean again
    if bytes(vpage[PLANE0 - 0x2000:PLANE0 - 0x2000 + PSIZE]) != bytes(PSIZE):
        fl.append('plane 0 not cleared')
    if bytes(vpage[PLANE1 - 0x2000:PLANE1 - 0x2000 + PSIZE]) != b'\xFF' * PSIZE:
        fl.append('plane 1 not reset')
    if any(vpage[OWNER - 0x2000:OWNER - 0x2000 + NOWNER]):
        fl.append('owner map not cleared')
    # the sprites: exactly plane 0's pixels on the screen, tile by tile with the owner's palette bank
    want = model_pixels(p0, get)
    got_px = set()
    n = vpage[V_SHOWN - 0x2000]
    for i in range(128):
        if i < n:
            if not ns.visible(i):
                fl.append('sprite %d not shown' % i)
            else:
                ns.pixels(i, got_px)
        elif ns.visible(i):
            fl.append('sprite %d left shown' % i)
            break
    if got_px != want:
        fl.append('sprites != plane 0 (missing %s, extra %s)' % (sorted(want - got_px)[:3], sorted(got_px - want, key=str)[:3]))
    info['sprite pixels'] += len(want)
    info['sprites'] += n
    tiles = []                         # the tiles with ink, in the hook's scan order
    for tr in range(6):
        for tc in range(14):
            r0 = FIRSTROW + 16 * tr
            if any(p0[((r0 + j) << 5) + 2 + 2 * tc + k] for j in range(min(16, FIRSTROW + ROWSHOWN - r0)) for k in (0, 1)):
                tiles.append(tr * 14 + tc)
    if len(tiles) != n:
        fl.append('%d sprites for %d tiles with ink' % (n, len(tiles)))
    else:
        for i, t in enumerate(tiles):
            pal = (own[t] - 1 if own[t] else 3) + 1
            if ns.attr[i][2] >> 4 != pal:
                fl.append('sprite %d palette offset %d, expected %d' % (i, ns.attr[i][2] >> 4, pal))
                break
            info['tile owner type %d' % (pal - 1)] += 1
    # the picture: the ULA (the model buffer AND plane 1) with the ink on top is the original's buffer
    diff = 0
    for r in range(FIRSTROW, FIRSTROW + ROWSHOWN):
        for c in range(2, 30):
            a = (r << 5) + c
            if get(BASE + a) != (new[a] | p0[a]):
                diff += 1
    info['picture bytes compared'] += ROWSHOWN * 28
    info['picture bytes different'] += diff
    return fl, info, new


# ---------------------------------------------------------------------------------------------
# The replay
# ---------------------------------------------------------------------------------------------

FULL_FRAMES = 600           # not-address: plot events checked in full up to here, every SAMPLE-th after
SAMPLE = 5


def verify(patch, rzx_path, stop=None, collect=0, progress=None, sample=SAMPLE):
    """Replay the RZX on the original; an event at every plot and every copier call. -> (Counter, examples[, states])"""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    psite = _psite(patch)
    vpage = bytearray(patch.page)
    states = []

    class H:
        def __init__(h):
            h.R = h.mem = None
            h.frame = 0
            h.ns = NextState()
            h.pb = None
            h.frame_t = 0
            h.k = 0
            h.write_filter = None
            h.warm = 2

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            c['segments'] += 1
            if h.pb is None:
                h.pb = bytearray(h.get(BASE + i) for i in range(PSIZE))

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            if h.frame_t:
                c['frame hook T max'] = max(c['frame hook T max'], h.frame_t)
                h.frame_t = 0
            if progress and n % 500 == 0:
                progress(n, c)

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def get(h, a):
            m = h.mem
            return m.m[a] if hasattr(m, 'm') else m[a]

        def on_write(h, a, v, pc, mem):
            if a in psite:
                h.fail('game wrote a patch site', (a,))
            elif in_buf(a):
                if not PLOT_SPAN[0] <= pc < PLOT_SPAN[1] + 4:
                    h.pb[a - BASE] = v

        def before(h, pc):
            if pc == PLOT:
                h.plot()
            elif pc == COPY:
                h.copy()

        def acc(h, fl, info, kind):
            c['hook T (28 MHz, patched minus original)'] += info.pop('hook T', 0) if 'hook T' in info else 0
            h.frame_t += 0
            for k, v in info.items():
                if k == 'highest row':
                    c[k] = max(c[k], v)
                else:
                    c[k] += v
            for k in fl:
                h.fail('%s: %s' % (kind, k))

        def plot(h):
            R, get = h.R, h.get
            c['plot'] += 1
            h.k += 1
            full = h.frame < FULL_FRAMES or h.k % sample == 0
            if not (BASE >> 8 <= R[6] < (BASE + PSIZE) >> 8):
                c['plot outside the buffer'] += 1
            fl, info = plot_event(patch, R, get, vpage, h.ns, psite, full)
            t = info.get('hook T', 0)
            c['hook T (28 MHz, patched minus original)'] += t
            h.frame_t += t
            info.pop('hook T', None)
            for k, v in info.items():
                if k == 'highest row':
                    c[k] = max(c[k], v)
                else:
                    c[k] += v
            c['plot full checks'] += full
            for k in fl:
                h.fail('plot: ' + k)
            if collect and len(states) < collect and h.k % 97 == 1:
                states.append(('plot', list(R), bytes(get(a) for a in range(65536))))

        def copy(h):
            R, get = h.R, h.get
            c['copy'] += 1
            fl, info, new = copy_event(patch, R, get, vpage, h.ns, psite, h.pb)
            t = info.pop('hook T', 0)
            c['hook T (28 MHz, patched minus original)'] += t
            h.frame_t += t
            c['copy hook T max'] = max(c['copy hook T max'], t)
            if h.frame < h.warm:
                info.pop('picture bytes different', None)
                info.pop('picture bytes compared', None)
            for k, v in info.items():
                c[k] += v
            for k in fl:
                h.fail('copy: ' + k)
            h.pb = new
            if collect and sum(1 for s in states if s[0] == 'copy') < 2 and c['sprites'] and c['copy'] % 50 == 0:
                states.append(('copy', list(R), bytes(get(a) for a in range(65536))))

    h = H()
    h.write_filter = set(range(BASE, BASE + PSIZE)) | set(psite)
    c['frames'] = play_rzx(rzx_path, h, stop=stop, keep_snapshots=True)
    pr = store_form_problems(vpage)
    if pr:
        c['hook stores the page model drops!'] += 1
        ex['page stores'].append(pr[:3])
    return (c, dict(ex), states) if collect else (c, dict(ex))


def store_form_problems(vpage):
    return _store_form_problems(lambda a: vpage[a - 0x2000] if 0x2000 <= a < hwaddr.SCREEN else 0, EXEC_PCS)


# ---------------------------------------------------------------------------------------------
# Unit cases: positions and speeds the recording does not reach; the hooks on synthetic planes
# ---------------------------------------------------------------------------------------------

def _mem_get(mem):
    return mem.__getitem__


def unit_tests(patch, states):
    import random
    c = collections.Counter()
    psite = _psite(patch)
    rnd = random.Random(17)
    plots = [s for s in states if s[0] == 'plot']
    copies = [s for s in states if s[0] == 'copy']
    pos = ((4, 2), (4, 29), (20, 10), (60, 26), (70, 2), (72, 20), (0, 0), (2, 30))
    for si, (_k, R, mem) in enumerate(plots):
        for row, col in pos:
            m = bytearray(mem)
            R2 = list(R)
            a = BASE + (row << 5) + col
            R2[6], R2[7] = a >> 8, a & 255
            R2[24] = PLOT
            for i in range(PSIZE):                      # a scenery of noise under the figure
                m[BASE + i] = rnd.randrange(256)
            vpage = bytearray(patch.page)
            ns = NextState()
            ns.nr[7] = (si + row) % 4
            fl, info = plot_event(patch, R2, m.__getitem__, vpage, ns, psite)
            if info.get('highest row', 0) >= 94 or info.get('algebra bytes', 1) == 0:
                c['plot case (edge, not run)'] += 1
                continue
            c['plot case' + (' FAIL!' if fl else ' ok')] += 1
            if fl and c['  example'] < 6:
                c['  example'] += 1
                c['  plot case %d row %d col %d: %s' % (si, row, col, fl[:2])] += 1
    for si, (_k, R, mem) in enumerate(copies):
        for speed in range(4):
            for dens in (0, 1, 2):
                vpage = bytearray(patch.page)
                p0 = bytearray(PSIZE)
                p1 = bytearray(b'\xFF' * PSIZE)
                if dens:
                    for _ in range(40 * dens):
                        r = rnd.randrange(4, 84)
                        col = rnd.randrange(0, 32)
                        p0[(r << 5) + col] = rnd.randrange(1, 256)
                    for i in range(PSIZE):
                        p1[i] = p0[i] | rnd.choice((0xFF, 0xFF, 0, rnd.randrange(256)))
                    for t in range(NOWNER):
                        vpage[OWNER - 0x2000 + t] = rnd.randrange(1, 5)
                vpage[PLANE0 - 0x2000:PLANE0 - 0x2000 + PSIZE] = p0
                vpage[PLANE1 - 0x2000:PLANE1 - 0x2000 + PSIZE] = p1
                vpage[V_SHOWN - 0x2000] = 3 * speed
                ns = NextState()
                ns.nr[7] = speed
                for i in range(128):
                    ns.attr[i] = [9, 9, 0, 0xC0 | (i & 63), 0x80] if i < 3 * speed else [0] * 5
                pb = bytearray(rnd.randrange(256) for _ in range(PSIZE))
                m = bytearray(mem)
                for i in range(PSIZE):
                    m[BASE + i] = pb[i]
                R2 = list(R)
                R2[24] = COPY
                fl, info, _new = copy_event(patch, R2, m.__getitem__, vpage, ns, psite, pb)
                fl = [f for f in fl if not f.startswith('sprites != plane 0') or True]
                c['copy case' + (' FAIL!' if fl else ' ok')] += 1
                if fl and c['  example'] < 6:
                    c['  example'] += 1
                    c['  copy case %d speed %d dens %d: %s' % (si, speed, dens, fl[:2])] += 1
    # the asm's palette banks are the Python table
    cols = patch.stub_extra[patch.syms['colours'] - patch.syms['setup']:][:4]
    pal = patch.code[patch.syms['typepal'] - CODE_ORG:][:4]
    c['palette table' + (' ok' if tuple(cols) == RGB332 and tuple(pal) == (0x10, 0x20, 0x30, 0x40) else ' FAIL!')] += 1
    return c


def _broken(patch, sym, new, off=0):
    q = copy.copy(patch)
    a = patch.syms[sym] - CODE_ORG + off
    code = bytearray(patch.code)
    code[a:a + len(new)] = new
    q.code = bytes(code)
    page = bytearray(patch.page)
    page[CODE_ORG - 0x2000:CODE_ORG - 0x2000 + len(code)] = code
    q.page = bytes(page)
    return q


def negative_patches(patch):
    no_plot = copy.copy(patch)
    no_plot.sites = [s for s in patch.sites if s[0] != PLOT]
    no_copy = copy.copy(patch)
    no_copy.sites = [s for s in patch.sites if s[0] != COPY]
    return [('plane 0 shifted one page wrong', _broken(patch, 'neg_h0', b'\xD6\x3D', 1)),
            ('plane 1 plotted onto plane 0', _broken(patch, 'neg_h1', b'\xD6\x3E', 1)),
            ('registers not restored between the two runs', _broken(patch, 'restore_regs', b'\xC9')),
            ('hook leaves the CPU at 28 MHz (plot)', _broken(patch, 'neg_spd', b'\x00\x00\x00', 4)),
            ('hook leaves the CPU at 28 MHz (copier)', _broken(patch, 'neg_spc', b'\x00\x00\x00', 4)),
            ('sprites one row low', _broken(patch, 'neg_y', b'\xC6\x21')),
            ('sprites 8 pixels right', _broken(patch, 'neg_x', b'\x11\x28\x00')),
            ('plane 0 cleared to a pattern', _broken(patch, 'neg_pl0', b'\x21\x01\x00')),
            ('plane 1 cleared to 0', _broken(patch, 'neg_pl1', b'\x21\x00\x00')),
            ('paper left in the buffer', _broken(patch, 'neg_and', b'\x00')),
            ('unused sprites left shown', _broken(patch, 'neg_hide', b'\xED\x91\x38\x80')),
            ('wrong palette bank for the opponent', _broken(patch, 'typepal', b'\x30', 1)),
            ('ink lost in the pattern table', _broken(patch, 'nibtab', b'\x00\x00', 2)),
            ('plot site not applied', no_plot),
            ('copier site not applied', no_copy)]


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (one plotter run twice on two scratch planes, the figures as sprites over the game\'s scenery)' % NAME)
    ok, patch = build(str(z80), str(out), name, say)
    say('Colours   : %s' % '; '.join(COLOURS))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=14)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['plot full checks'] or not c['sprite pixels']:
            fails['no figure plotted: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        negs = negative_patches(patch)
        missed = []
        for nm, q in negs:
            nc = verify(q, r, stop=min(quick or 700, 700))[0]
            if not any(k.endswith('!') for k in nc) and not any(k.endswith('FAIL!') for k in unit_tests(q, states[::2][:6])):
                missed.append(nm)
        runchecks.negatives(runchecks.RUN, {nm: nm not in missed for nm, _q in negs})
        runchecks.measured(runchecks.RUN, 'plot and copier events compared with the original', c['plot'] + c['copy'], sum(
            v for k, v in c.items() if k.endswith('!')))
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(negs) - len(missed), len(negs)))
        fr = max(c['frames'], 1)
        say('Pace      : hook time per frame mean %.0f T at 28 MHz (about %.0f T at 3.5 MHz), worst frame %d T; frame 69888 T' % (
            c['hook T (28 MHz, patched minus original)'] / fr, c['hook T (28 MHz, patched minus original)'] / fr / 8,
            c['frame hook T max']))
        say('Picture   : %d of %d bytes of the copied buffer differ from the original (the original draws later effects over a figure)' % (
            c['picture bytes different'], c['picture bytes compared']))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d plots (%d checked in full), %d copier calls, %d sprites, %d sprite pixels compared, '
            'highest buffer row %d -> %s' % (
                os.path.basename(str(r)), c['frames'], c['plot'], c['plot full checks'], c['copy'], c['sprites'],
                c['sprite pixels'], c['highest row'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:240]))
        regs = {k: v for k, v in c.items() if k.startswith('register ')}
        if regs:
            say('Registers : differ after the plot (not compared as failures): %s' % regs)
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
