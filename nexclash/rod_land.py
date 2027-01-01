"""Rod-Land (Storm, 1991, 128K) engine 'rod_land': every figure as hardware sprites, the four bosses on Layer 2, over the game's
own two screens. Facts and design: games/rod_land.md; hooks: asm/rod_land_hooks.asm; pictures: nexclash/rod_land_art.py; sites:
docs/sites/rod_land.json.

A pass of the game waits for the interrupt, shows the screen it drew last, puts the other one's cells back and draws every figure
there from its record. The build takes the figure calls out (e_list), the boss and crocodile boxes (e_boss, e_crocs), shows the
sprites where the game changes the screens (e_show) and dissolves them with the scene (e_fade, e_step). The hooks stand in the
alt ROM image; interrupts are off in play, so they page what they need in slots 0, 2 and 3 and put the game's pages back.

The engine brings its own verify and boot check: at every hook the original and the patched code run from one state with real
paging, and at every change of screens the whole play area is composed (the build's own cells, Layer 2, sprites) and compared
dot by dot with the original's.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, rod_land_art as art, rod_land_music as rm, rod_land_painted as pp, runchecks, sitetable, visiblecheck

ENGINE = 'rod_land'
T = sitetable.load(ENGINE)
S = T.site
LIST, LIST_END = S('local.figures.start'), S('local.figures.done')
FLIP, FLIP_END = S('local.pass.flipped'), S('local.pass.music')
BOSS, BOSS_END = S('local.boss.call'), S('local.boss.after')
CROC, CROC_END = S('local.crocs.start'), S('local.crocs.done')
NEW, NEXT, LOAD = S('local.scene.end'), S('local.scene.next'), S('local.scene.load')
FADE, STEP, STEP_END = S('local.dissolve.call'), S('local.dissolve.next') + 1, S('local.dissolve.draw')
FADE_END = FADE + 3                     # not-address: past the CALL
STV, TAIL, SCENE = S('local.hook.state'), S('start.tail'), S('local.data.scene.number')
SHOWN = S('local.screen.shown') + 1     # the operand: bit 3 of 7FFD, the screen on show
NSTATE = 48                             # not-address: hook RAM bytes at STV (asm V_* offsets)
V_BAD, V_NOW = 7, 34                    # not-address: offsets in the hook RAM (asm V_BAD, V_SHOWN)
ROM_ORG = 0x2800                        # not-address: the alt ROM image's hook origin (asm ROM_ORG)
ALT_PAGE, ALT_BANK = 24, 12             # not-address: alt ROM image 1's 8K pages, their 16K bank
WORK, TAB, PATPAGE, BOSSBANK, CROCPAGE, L2A, L2B, FADEPAGE = 26, 27, 28, 24, 66, 36, 39, 84     # not-address: pages and banks (asm)
MAXTILES = 1280                         # not-address: asm NTILES
W_L2S, W_DIRTY, W_LS, W_L = 0x1018, 0x104C, 0x1005, 0x1004     # not-address: offsets in the work page (asm W_*)
PAGE, BANK_N, LINES = 0x2000, hwaddr.BANK_SIZE, 176            # not-address: sizes, lines of the play area
MAX_CLEARANCE = 64                      # not-address: stack bytes below SP a hook may leave different
SITES_HOOK = {LIST: 3, FLIP: 3, BOSS: 3, CROC: 3, NEW: 4, FADE: 3, STEP: 3}     # not-address: bytes of game code each hook displaces
INTERIORS = {a + k: a for a, n in SITES_HOOK.items() for k in range(1, n)}
KIND = {LIST: 'l', FLIP: 'c', BOSS: 'b', CROC: 'k', NEW: 'n', FADE: 'f', STEP: 's', FADE_END: 'e'}
EXITS = {'l': (LIST_END,), 'c': (FLIP_END,), 'b': (BOSS_END,), 'k': (CROC_END,), 'n': (NEXT, LOAD), 'f': (STEP_END,), 's': (STEP_END,), 'e': (FADE_END,)}
PCS = set(KIND) | set(INTERIORS)
CMP = list(hooklib.CMP_R)
# registers that differ after a hook and no code reads before it writes them (dead_registers() proves it at every pass of the
# replay); R after the dissolve's HALTs is a matter of time, not of the code
DEAD = {'l': (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 16, 17, 18, 19, 20, 21, 22, 23), 'k': (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 16, 17), 'b': (0, 1, 2, 3, 4, 5, 6, 7, 16, 17, 18, 19, 20, 21, 22, 23),
        'c': (), 'n': (), 'f': (0, 1, 4, 5, 6, 7, 15), 's': (0, 1, 4, 5, 6, 7, 15), 'e': (15,)}


def load_profile():
    return enginekit.load_profile(ENGINE)


class _View:
    """A 64K view the sites table reads, with the banks its data stands in."""
    machine = '128K'

    def __init__(self, banks, paged=0):
        self.banks = banks
        self.memory = bytes(hwaddr.SCREEN) + bytes(banks[5]) + bytes(banks[2]) + bytes(banks[paged])


def is_rod_land(snap):
    return snap.is128 and T.accepts(_View(snap.banks)) if hasattr(snap, 'is128') else T.accepts(snap)


def tables(c, extras_attr):
    """The tables' page (asm T_*)."""
    t = bytearray(PAGE)

    def put(at, data, end):
        if at + len(data) > end:
            raise ValueError('table at %X too long' % at)
        t[at:at + len(data)] = data
    put(0, c['records'], 0x1200)                                                    # not-address: offsets in the page (asm T_*)
    put(0x1200, c['blast'][0] + c['blast'][1], 0x1280)                              # not-address: T_BLAST
    put(0x1280, c['ladder'] + c['front'] + bytes(extras_attr[k] for k in ('blast', 'ladder', 'front')), 0x1300)     # not-address: T_LADDER, T_FRONT, T_ATTR
    put(0x1300, c['scenes'], 0x1400)                                                # not-address: T_SCENE
    first = [BOSSBANK + sum(art.L2_BANKS[:i]) for i in range(len(art.L2_BANKS))]
    b = bytearray(4 * 20)
    for n, (l2, x, y) in art.BOSS_AT.items():
        b[4 * n:4 * n + 4] = bytes([first[l2], x, y, 0])
    put(0x1400, bytes(b), 0x1480)                                                   # not-address: T_BOSS
    put(0x1480, bytes(art.CROC_PICS.index(n) if n in art.CROC_PICS else 0 for n in range(20)), 0x1500)      # not-address: T_CROC
    return bytes(t)


def art_banks(c, boss_pics, white=False):
    """{bank: bytes} of tables, patterns, boss pictures and crocodiles."""
    if len(c['tiles']) > MAXTILES:
        raise ValueError('%d different tiles, room for %d' % (len(c['tiles']), MAXTILES))
    pages = {WORK: bytes(0x600) + b'\xFF' * 0x100 + bytes(PAGE - 0x700), TAB: tables(c, c['attr'])}         # not-address: asm W_OWNL
    w = bytearray(pages[WORK])
    w[W_LS], w[W_L], w[0x1001], w[0x1002], w[W_DIRTY] = 0x48, 0x4C, 1, 0xFF, 1         # not-address: asm W_LISTA, W_LISTB, W_GEN, W_GSHOW
    w[0x1022:0x1022 + 24] = b'\xFF' * 24                                            # not-address: asm W_CS
    pages[WORK] = bytes(w)
    tiles = b''.join(c['tiles']).ljust(MAXTILES * art.PATLEN, b'\0')
    for i in range(0, len(tiles), PAGE):
        pages[PATPAGE + i // PAGE] = tiles[i:i + PAGE]
    l2, croc = art.boss_banks(boss_pics, white)
    for i, b in enumerate(l2):
        pages[2 * (BOSSBANK + i)], pages[2 * (BOSSBANK + i) + 1] = b[:PAGE], b[PAGE:]
    size = 3 * art.CROC_W * art.CROC_H                                              # three boxes a page
    for i in range(0, len(croc), size):
        pages[CROCPAGE + i // size] = croc[i:i + size].ljust(PAGE, b'\0')
    out = {}
    for p in pages:
        out[p // 2] = pages.get(p & ~1, bytes(PAGE)) + pages.get(p | 1, bytes(PAGE))
    return out


_pics = {}


def pictures_of(banks):
    key = hashlib.md5(b''.join(bytes(banks[b]) for b in range(8))).hexdigest()
    if key not in _pics:
        _pics[key] = art.pictures(banks)
    return _pics[key]


class Patch:
    name = 'Rod-Land: every figure -> hardware sprites, bosses -> Layer 2 (alt ROM hooks, 48 bytes of hook RAM under the stack)'

    def __init__(self, hooks=True, rom_code=None, ring=True, cmap=None, leave=(), change=None, white=False, pages=None, painted=False, music=None,
                 music_room=False):
        """pages: {8K page: bytes} of the paintings' code (rod_land_painted.code_pages), in every build that comes with the pack; painted:
        "Painted scenery", the three bytes of the set-up that make the build read it; music: rod_land_music.Music, "Atari ST music"; music_room: its
        banks empty, in every build of a patch with that line (a line cannot add banks)"""
        self.hooks, self.ring, self.cmap, self.white = hooks, ring, cmap, white
        self.leave, self.change = leave, change     # a negative's: sites not hooked, a change to the compiled art
        self.prof = load_profile() if hooks else None
        self.rom_code = (rom_code or bytes.fromhex(self.prof['hooks']['rom'])) if hooks else b''
        self.syms = {k: int(v, 16) for k, v in self.prof['hooks']['syms'].items()} if hooks else {}
        self.stub_extra = bytes.fromhex(self.prof['hooks']['setup']) if hooks else b''
        if hooks:
            at = self.syms['palette'] - self.syms['setup']
            self.stub_extra = self.stub_extra[:at] + art.palette(white)[1] + self.stub_extra[at + 256:]
            if pages:
                self.stub_extra = pp.with_setup(self.stub_extra, self.syms['setup'], painted)
        self.setup_call = self.syms['setup'] if hooks else None
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.tail_addr = TAIL
        self.max_tail = 0x200                   # not-address: free bytes at TAIL the tail may use
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 120 > 0x3D00:        # not-address: the character set in the ROM image
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (0x2000, 0x4000)          # not-address: size, mask or offset
        from skoolkit import ROM128
        with open(ROM128[1], 'rb') as f:
            rom = f.read()
        page = bytearray(rom[0x2000:0x4000])    # not-address: size, mask or offset
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code    # not-address: offset in the page
        self.page = bytes(page)
        self.altrom_low = (ALT_PAGE + 1, rom[:PAGE])
        self.sites = []
        pages, self.music_sites = dict(pages or {}), []
        if hooks and (music or music_room):
            self._add_music(music, pages)
        self.extra_banks = {p // 2: pages.get(p & ~1, bytes(PAGE)) + pages.get(p | 1, bytes(PAGE)) for p in pages} if hooks else {}

    def _add_music(self, music, pages):
        """The line's banks and, with music, its ways in: in the ROM copy and in the painted hooks that take the copy's place"""
        y = rm.syms(self.prof)
        pages.update({p: bytes(PAGE) for b in rm.BANKS for p in (2 * b, 2 * b + 1)})
        if not music:
            return
        made, self.music_report = music.pages(y, bytes.fromhex(self.prof['music_hooks']['mus']))
        pages.update(zip(range(y['PG_MUS'], y['PG_MUS'] + len(made)), made))
        self.music_sites = rm.sites(self.prof)
        rom = bytearray(self.page)
        paint = bytearray(pages[pp.ROMPG]) if pp.ROMPG in pages else None
        for a, b in rm.rom_code(self.prof):
            rom[a - 0x2000:a - 0x2000 + len(b)] = b                 # not-address: offset in the page
            if paint:
                paint[a - ROM_ORG:a - ROM_ORG + len(b)] = b
        self.page = bytes(rom)
        if paint:
            pages[pp.ROMPG] = bytes(paint)

    def compiled(self, banks):
        pics, extras, boss, sets = pictures_of(banks)
        c = art.compile_art(pics, extras, sets, art.load_colours() if self.cmap is None else self.cmap, self.ring)
        return (self.change(c) if self.change else c), boss

    def hook_sites(self):
        s = self.syms
        j = lambda t: b'\xC3' + s[t].to_bytes(2, 'little')
        k = lambda t: b'\xCD' + s[t].to_bytes(2, 'little')
        want = [(LIST, j('e_list')), (FLIP, j('e_show')), (BOSS, k('e_boss')), (CROC, j('e_crocs')), (NEW, j('e_new')), (FADE, k('e_fade')), (STEP, b'\xC2' + s['e_step'].to_bytes(2, 'little'))]
        return [w for w in want if w[0] not in self.leave]

    def apply(self, snap):
        bad = T.check(_View(snap.banks))
        if bad:
            raise ValueError('not the Rod-Land dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        if self.hooks:
            c, boss = self.compiled(snap.banks)
            self.edges = c['edges'] if self.ring else None
            self.lines = c['lines']
            self.extra_banks.update(art_banks(c, boss, self.white))
            b2 = bytearray(snap.banks[2])
            self.sites = [(a, bytes(b2[a - 0x8000:a - 0x8000 + len(n)]), n) for a, n in self.hook_sites()]      # not-address: where bank 2 stands
            for a, old, new in self.sites:
                b2[a - 0x8000:a - 0x8000 + len(new)] = new                          # not-address: where bank 2 stands
            b2[STV - 0x8000:STV - 0x8000 + NSTATE] = bytes(NSTATE)                  # not-address: where bank 2 stands
            snap.banks[2] = bytes(b2)
            for bank, a, new in self.music_sites:
                d = bytearray(snap.banks[bank])
                d[a & 0x3FFF:(a & 0x3FFF) + len(new)] = new         # not-address: its place in the bank
                snap.banks[bank] = bytes(d)
        self.extra_banks[ALT_BANK] = self.page + self.altrom_low[1]


class PlainPatch(Patch):
    name = 'Rod-Land plain conversion (alt ROM = Sinclair ROM 1)'

    def __init__(self):
        Patch.__init__(self, hooks=False)


# ---- a Next with its memory pages, for one hook event ------------------------------------------------------------------------

class Model(hooklib.NextModel):
    """hooklib's Next with the eight memory slots: NextRegs 0x50-0x57 and port 0x7FFD change them; the simulator's 64K are the
    pages on show, each copied back to its own bytes when it goes. next: False = the original's machine."""

    def __init__(self, sim, pages, slots, **k):
        self.pages, self.slots = pages, list(slots)
        hooklib.NextModel.__init__(self, sim, **k)
        self.clip, self.clip_n, self.l2on, self.o7ffd = [0, 255, 0, 191], 0, 0, None

    def put(self, s, p):
        if self.slots[s] == p:
            return
        m, at = self.sim.memory, s * PAGE
        self.keep(s)
        m[at:at + PAGE] = self.pages[(p, s) if p == 0xFF else p]
        self.slots[s] = p

    def keep(self, s):
        if self.slots[s] != 0xFF:
            at = s * PAGE
            self.pages[self.slots[s]][:] = self.sim.memory[at:at + PAGE]

    def flush(self):
        for s in range(8):
            self.keep(s)

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if 0x50 <= reg <= 0x57:                 # not-address: NextReg numbers
            self.put(reg - 0x50, v)             # not-address: NextReg number
        elif reg == 0x1C and v & 1:             # not-address: NextReg number
            self.clip_n = 0
        elif reg == 0x18:                       # not-address: NextReg number
            self.clip[self.clip_n & 3] = v
            self.clip_n += 1

    def write_port(self, regs, port, value, *x):
        hooklib.NextModel.write_port(self, regs, port, value, *x)
        if port == 0x123B:                      # not-address: Layer 2's port
            self.l2on = value
        elif port & 0x8002 == 0:                # not-address: port 0x7FFD's decoding
            self.o7ffd = value
            for s, p in ((0, 0xFF), (1, 0xFF), (6, 2 * (value & 7)), (7, 2 * (value & 7) + 1)):
                self.put(s, p)


class Next:
    """What lasts from event to event on the Next: pages of the hooks, sprites, patterns, NextRegs, the hook RAM."""

    def __init__(self, patch):
        self.pages = {}
        for b, d in patch.extra_banks.items():
            if b != ALT_BANK:
                self.pages[2 * b], self.pages[2 * b + 1] = bytearray(d[:PAGE]), bytearray(d[PAGE:])
        for p in list(range(2 * L2A, 2 * L2A + 12)) + [FADEPAGE, FADEPAGE + 1]:
            self.pages[p] = bytearray(PAGE)
        self.attrs = [[0] * 5 for _ in range(128)]
        self.pattern = bytearray(16384)         # not-address: size, all of the pattern memory
        self.nr = {7: 0}
        self.clip, self.l2on = [0, 255, 0, 191], 0
        self.state = bytearray(NSTATE)
        self.T, self.n = collections.Counter(), collections.Counter()

    def copy(self):
        q = Next.__new__(Next)
        fixed = set(range(PATPAGE, L2A * 2)) | {TAB}
        q.pages = {p: d if p in fixed else bytearray(d) for p, d in self.pages.items()}
        q.attrs, q.pattern, q.nr = [list(a) for a in self.attrs], bytearray(self.pattern), dict(self.nr)
        q.clip, q.l2on, q.state = list(self.clip), self.l2on, bytearray(self.state)
        q.T, q.n = collections.Counter(), collections.Counter()
        return q


def _sim_class():
    from .sk import _rw_simulator
    return _rw_simulator()


def game_pages(M):
    """The game's banks of the replay's memory as 8K pages, and the slots on show."""
    out = {}
    for b in range(8):
        d = bytearray(M.banks[b])
        out[2 * b], out[2 * b + 1] = d[:PAGE], d[PAGE:]
    n = 2 * (M.o7ffd & 7)
    return out, [0xFF, 0xFF, 10, 11, 4, 5, n, n + 1]


def rom_pages(patch):
    return {(0xFF, 0): patch.altrom_low[1], (0xFF, 1): patch.page}


def _go(sim, nm, exits, sp, limit=4000000):     # not-address: instruction budget
    """To one of exits with that SP. A HALT ends with the next frame. -> lowest SP or None."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    low = R[12]
    for _ in range(limit):
        pc = R[24]
        if pc in exits and R[12] == sp:
            return low
        op = mem[pc]
        if op == 0x76:                          # not-address: HALT
            frame = nm.t_line * nm.lines
            now = nm.now()
            nm.real += frame - now % frame
            nm.c['halts'] += 1
            R[24] = pc + 1
            continue
        ops[op]()
        if R[12] < low:
            low = R[12]
    return None


def event(patch, kind, pages, slots, R, ns, Sim, speed=0, line=0):
    """One hook from one state, original and patched. -> (failures, original's pages after, patched pages after, model)"""
    from .simpool import machine
    f = []
    flat = lambda pg, sl: bytearray(b''.join(bytes(pg[(p, s) if p == 0xFF else p]) for s, p in enumerate(sl)))
    roms = rom_pages(patch)
    sp = R[12]
    exits = EXITS[kind]
    end_sp = {'f': sp - 2}.get(kind, sp) & 0xFFFF
    po = {k: bytearray(v) for k, v in pages.items()}
    po.update(roms)
    so = machine(Sim, flat(po, slots), list(R), 'o', copy=True)
    no = Model(so, po, slots, speed=speed, t_line=228, lines=311, line=line)
    if _go(so, no, exits, end_sp) is None:
        return ['original did not return'], None, None, None
    no.flush()
    pp = {k: bytearray(v) for k, v in pages.items()}
    pp.update(roms)
    pp.update(ns.pages)
    lo = STV & 0x1FFF                           # not-address: offset in its page
    pp[4][lo:lo + NSTATE] = ns.state
    for a, old, new in patch.sites:
        pp[4 + (a >> 13 & 1)][a & 0x1FFF:(a & 0x1FFF) + len(new)] = new        # not-address: bank 2's pages
    Rp = list(R)
    if kind == 'e':                             # the build comes back from the dissolve inside its hook
        Rp[24], Rp[12] = patch.syms['e_fade2'], sp - 2
    mem = flat(pp, slots)
    if kind == 'e':
        mem[sp - 2], mem[sp - 1] = FADE_END & 255, FADE_END >> 8
    sm = machine(Sim, mem, Rp, 'p', copy=True)
    nm = Model(sm, pp, slots, speed=speed, t_line=228, lines=311, line=line)
    nm.attrs, nm.pattern, nm.nr = ns.attrs, ns.pattern, ns.nr
    nm.nr[7] = 3 if kind == 'e' or kind == 's' and ns.state[4] else speed      # not-address: asm V_FADE
    nm.clip, nm.l2on = ns.clip, ns.l2on
    want_speed = nm.nr[7] if kind != 'e' else ns.state[5]
    if kind == 's' and ns.state[4] or kind == 'f':
        want_speed = 3
    t0 = nm.now()
    try:
        low = _go(sm, nm, exits, end_sp if kind != 'f' else sp - 4)
    except Exception as e:                      # a model failure is a failure of the case
        return ['patched code raised %s %s' % (type(e).__name__, str(e)[:80])], None, None, None
    if low is None:
        return ['patched did not return (PC %04X)' % sm.registers[24]], None, None, None
    ns.T[kind] += nm.now() - t0
    ns.T[kind + 'o'] += no.now() - (line * 228)
    ns.n[kind] += 1
    nm.flush()
    ns.l2on = nm.l2on
    ns.state[:] = pp[4][lo:lo + NSTATE]
    ro, rp = so.registers, sm.registers
    dead = DEAD[kind] + ((12,) if kind == 'f' else ())
    diff = [k for k in CMP if ro[k] != rp[k] and k not in dead]
    if diff == [15]:
        f.append(('R differs', (ro[15] - rp[15]) & 127))
    elif diff:
        f.append(('registers differ', diff, [ro[k] for k in diff], [rp[k] for k in diff]))
    if sp - low > MAX_CLEARANCE:
        f.append(('hook stack too deep', sp - low))
    if nm.nr[7] != want_speed:
        f.append(('speed not restored', nm.nr[7], want_speed))
    if nm.slots != no.slots:
        f.append(('memory slots differ', nm.slots, no.slots))
    if nm.c['upload into a shown pattern!']:
        f.append(('upload into a shown pattern', nm.c['upload into a shown pattern!']))
    if ns.state[V_BAD]:
        f.append(('tiles dropped', ns.state[V_BAD]))
        ns.state[V_BAD] = 0
    md = []
    hidden = 10 if pages[4][SHOWN & 0x1FFF] else 14        # not-address: the hidden screen's page (bank 5 or 7)
    sites = {(4 + (a >> 13 & 1), (a & 0x1FFF) + i) for a, _, new in patch.sites for i in range(len(new))}      # not-address: bank 2's pages
    for p in range(16):
        if po[p] == pp[p]:
            continue
        for i in range(PAGE):
            if po[p][i] == pp[p][i] or (p, i) in sites or p == 4 and (lo <= i < lo + NSTATE or 0 < sp - 0x8000 - i <= MAX_CLEARANCE):    # not-address: where bank 2 stands
                continue
            if kind in 'lbk' and p == hidden and i < 0x1800:           # not-address: the pixels
                if pp[p][i] == pages[p][i]:
                    continue                    # a figure's byte the original drew
            if kind in 'lbk' and in_plots(p, i):
                MD[(p, i)] += 1
                continue
            md.append((p, i))
    if md:
        f.append(('memory differs', len(md), ['%d:%04X' % a for a in md[:6]]))
    return f, po, pp, nm


MD = collections.Counter()


# ---- the picture on show ---------------------------------------------------------------------------------------------------------

def _np():
    import numpy
    return numpy


def screen_bits(page):
    """The 192 x 256 dots of a screen page."""
    np = _np()
    a = np.frombuffer(bytes(page[:0x1800]), np.uint8).reshape(3, 8, 8, 32).transpose(0, 2, 1, 3).reshape(192, 32)      # not-address: the pixels
    return np.unpackbits(a, axis=1).astype(bool)


def compose(ns, cells, edges=None, lines=None):
    """-> (lit dots 192 x 256 of cells + Layer 2 + sprites, top sprite value (0 none), top sprite's palette offset, Layer 2 opaque)"""
    np = _np()
    lit = cells.copy()
    l2 = np.zeros((192, 256), bool)
    if ns.l2on & 2:
        b, sx, sy = ns.nr[0x12], ns.nr[0x16], ns.nr[0x17]              # not-address: NextReg numbers
        x1, x2, y1, y2 = ns.clip
        cols = (np.arange(x1, x2 + 1) + sx) & 255
        for y in range(y1, min(y2, 191) + 1):
            r = (y + sy) % 192
            pg = ns.pages[2 * b + (r >> 5)]
            row = np.frombuffer(pg, np.uint8)[(r & 31) << 8:((r & 31) << 8) + 256][cols]
            on = row != 0xE3                    # not-address: Layer 2's transparent colour
            l2[y, x1:x2 + 1] = on
            lit[y, x1:x2 + 1] = np.where(on, row != 0, lit[y, x1:x2 + 1])
    top = np.zeros((224, 288), np.uint8)
    off = np.zeros((224, 288), np.uint8)
    ring = np.zeros((224, 288), bool)
    gone = np.zeros((224, 288), bool)
    pat = np.frombuffer(bytes(ns.pattern), np.uint8).reshape(128, 128)
    own = ns.pages[WORK]
    for a in ns.attrs:
        if not a[3] & 0x80:
            continue
        x, y = a[0] | (a[2] & 1) << 8, a[1]
        if x >= 288 or y >= 224:
            continue
        p = pat[(a[3] & 63) * 2 + (a[4] >> 6 & 1)]
        v = np.stack([p >> 4, p & 15], 1).reshape(16, 16)
        h, w = min(16, 224 - y), min(16, 288 - x)
        v, on = v[:h, :w], v[:h, :w] > 0
        top[y:y + h, x:x + w][on] = v[on]
        off[y:y + h, x:x + w][on] = a[2] >> 4
        r = np.zeros((16, 16), bool)
        for i, j in (edges or {}).get(p.tobytes(), ()):
            r[j, i] = True
        ring[y:y + h, x:x + w][on] = r[:h, :w][on]
        gone[y:y + h, x:x + w][on] = False      # drawn over an earlier sprite's left-out outline
        slot = (a[3] & 63) * 2 + (a[4] >> 6 & 1)
        tile = own[0x600 + slot] | own[0x680 + slot] << 8            # not-address: asm W_OWNL, W_OWNH: the place's tile
        for i, j in (lines[tile] if lines is not None and tile < len(lines) else ()):
            if i < w and j < h:
                gone[y + j, x + i] = True
    top, off, ring = top[32:, 32:], off[32:, 32:], ring[32:, 32:]
    lit = np.where(top > 0, top >= art.BODY, lit)
    return lit, top, off, l2, ring, gone[32:, 32:]      # gone: a black dot left out, no later sprite over it: what is under shows


def picture_faults(ns, cells, want, edges=None, lines=None, gone=None):
    """Dots of the play area that differ from the original's, but two sorts: the outline the build adds outside a figure's box
    (edges), and a lit dot of the build where it leaves a black dot of the game's mask out (lines; gone: the same places in the
    last picture, for the dissolve). -> (dots, outline dots over a lit dot, lit, top, off, Layer 2, dots, the places left out)"""
    np = _np()
    lit, top, off, l2, ring, left = compose(ns, cells, edges, lines)
    bad = lit != want
    bad[LINES:] = False
    extra = 0
    if edges is not None:
        extra = int((bad & ring & want).sum())
        bad &= ~(ring & want)
    elif lines is None and bad.any():           # the dissolve's patterns: the outline next to a body dot
        body = np.pad(top >= art.BODY, 1)
        near = body[:-2, 1:-1] | body[2:, 1:-1] | body[1:-1, :-2] | body[1:-1, 2:]
        near[0] = near[-1] = True               # a figure cut by the screen's edge: its body dot is outside
        near[:, 0] = near[:, -1] = True
        near[LINES - 1] = True
        ring = (top == art.LINE) & near & want
        extra = int((bad & ring).sum())
        bad &= ~ring
    if lines is not None:
        bad &= ~(left & lit)
    if gone is not None:
        bad &= ~(gone & lit)
    return int(bad.sum()), extra, lit, top, off, l2, bad, left


def expected_colours(pages, sets_kind):
    """The body colours the active records ask for, worked out from the records and the kinds alone."""
    b2 = pages[4] + pages[5]
    m = lambda a: b2[a - 0x8000]                # not-address: where bank 2 stands
    out = collections.Counter()
    s = m(SCENE)
    for r, step, n, act in (('player1', 0, 1, 3), ('player2', 0, 1, 3), ('enemies', 13, 5, 3)):
        for i in range(n):
            a = S('local.rec.' + r) + step * i
            if m(a + act) and m(a):
                p = m(a + 2)
                out[art.kind_of(art.KIND24, p) if p < art.N24 else sets_kind[s][(p - art.FIRST_A) // art.SETLEN]] += 1
    for i in range(10):
        a = S('local.rec.small') + 11 * i
        if m(a + 3) and m(a):
            out[art.kind_of(art.KIND16, m(a + 2))] += 1
    for r in ('wand1', 'wand2'):
        if m(S('local.rec.' + r) + 3):
            out['wand'] += 1
    for r in ('ball1', 'ball2', 'swing1', 'swing2'):
        a = S('local.rec.' + r)
        if m(a + 2):
            out[art.BUBS[m(a + 4) // 2]] += 1
    for r in ('ladder1', 'ladder2'):
        if m(S('local.rec.' + r) + 2):
            out['ladder'] += 1
    if m(S('local.rec.blast')):
        out['blast'] += 1
    if s == art.ELEPHANT:
        out['front'] += 8
    return out


# ---- the replay ----------------------------------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None, look=None, start=0):
    """Replay the original (C simulator); at every hook run original and patched from one state and compare registers, memory
    and slots; at every change of screens and dissolve step compare the composed picture with the original's screen.
    -> (Counter, examples[, states]); failures end in '!'."""
    np = _np()
    from . import rzx as RZ
    c = collections.Counter()
    ex = collections.defaultdict(list)
    Sim = _sim_class()
    ns = Next(patch)
    if start and patch.hooks:                   # in the middle of the game: the crocodiles' pictures cleared, as e_new does at the first scene
        for p in range(2 * L2A, 2 * L2A + 12):
            ns.pages[p][:] = b'\xE3' * PAGE
        ns.pages[WORK][W_DIRTY] = 0
    st = dict(frame=0, last=None, cells=None, fade=None, colours=None, pend=None, boxes=[])
    states = []
    vis = collections.Counter()
    hits = collections.Counter()
    where = art.palette()[0]
    names = dict(art.SETS)
    kinds = None

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 6:
            ex[k].append((st['frame'],) + tuple(info))

    def follow(pages):
        """The build's own two screens: every byte the game has changed since the last event, never a figure's."""
        now = {p: np.frombuffer(bytes(pages[p]), np.uint8) for p in (10, 14)}
        if st['last'] is None:
            st['cells'] = {p: now[p].copy() for p in now}
        else:
            for p in now:
                d = now[p] != st['last'][p]
                st['cells'][p][d] = now[p][d]
        st['last'] = now

    def boxes(pages):
        b2 = bytes(pages[4]) + bytes(pages[5])
        rec = lambda a: b2[a - 0x8000:a - 0x8000 + 5]                   # not-address: where bank 2 stands
        s = b2[SCENE - 0x8000]                                          # not-address: where bank 2 stands
        if s == art.CROCS:
            return [(0, 192)]
        if s in art.BOSS_SCENES:
            r = rec(S('local.rec.boss'))
            y = r[0] - 32
            return [(max(0, y), min(192, y + 2 * r[3]))]
        return []

    def clean(pages):
        """At the first figure call the cells of the screen to be drawn are the game's alone (its own code has put every
        cell back), but for the lines round a boss: the build's screen holds the same."""
        page = 10 if pages[4][SHOWN & 0x1FFF] else 14                   # not-address: offset in its page
        a = np.arange(0x1800)                                           # not-address: the pixels
        y = (a >> 5 & 0xC0) | (a >> 8 & 7) | (a >> 2 & 0x38)            # not-address: screen address bits
        ok = np.ones(0x1800, bool)                                      # not-address: the pixels
        for at, y1, y2 in st['boxes']:          # a box of the last passes can still stand on either screen
            if at < c['lists'] - 4:
                continue
            ok &= (y < y1) | (y >= y2)
        now = np.frombuffer(bytes(pages[page]), np.uint8)
        st['cells'][page][:0x1800][ok] = now[:0x1800][ok]               # not-address: the pixels

    def cleared(pages, p):
        """A scene's end: 0xB557-0xB573 has just written 0 to lines 0-175 of the screen not on show, then calls the dissolve
        (0xB576). A byte a figure's mask had already made 0 shows no change, though the build's screen still held the cell's.
        Taken only when all of those lines are 0."""
        a = np.arange(0x1800)                                           # not-address: the pixels
        at = ((a >> 5 & 0xC0) | (a >> 8 & 7) | (a >> 2 & 0x38)) < 176   # not-address: screen address bits, the lines cleared
        now = np.frombuffer(bytes(pages[p]), np.uint8)[:0x1800]         # not-address: the pixels
        if not now[at].any():
            st['cells'][p][:0x1800][at] = 0                             # not-address: the pixels

    def dissolve():
        """The dissolve step under way, on the build's screen on show."""
        step, page = st['fade']
        rom = np.frombuffer(patch.altrom_low[1] + patch.page, np.uint8)
        k = 0x78 + 256 * step + np.arange(184 * 32)                     # not-address: the dissolve's first ROM byte
        y = k * 0 + np.arange(184 * 32) // 32
        a = (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | np.arange(184 * 32) % 32       # not-address: screen address bits
        st['cells'][page][a] &= rom[k]

    def on_pc(pc, sim):
        nonlocal kinds
        hits[pc] += st['frame'] >= start
        if st['frame'] < start:
            return
        if pc in INTERIORS and pc not in KIND:
            return
        kind = KIND[pc]
        M = sim.memory
        R = list(sim.registers)
        if kind == 's' and R[1] & 0x40:         # the last step's end: JP NZ not taken
            return
        pages, slots = game_pages(M)
        if kinds is None:
            b6 = M.banks[6]
            at = S('local.data.scene.sets') - 0xC000                    # not-address: where bank 6 is paged
            kinds = [[names.get(int.from_bytes(bytes(b6[at + 8 * s + 4 * i:at + 8 * s + 4 * i + 2]), 'little')) for i in (0, 1)] for s in range(art.SCENES)]
        if st['fade'] and kind in 'se':
            dissolve()
            st['last'] = {p: np.frombuffer(bytes(pages[p]), np.uint8) for p in (10, 14)}
            if patch.sites and st['fade'][2:] == ():
                n, extra, lit, top, off, l2, bad, _ = picture_faults(ns, screen_bits(st['cells'][st['fade'][1]]), screen_bits(pages[st['fade'][1]]),
                                                             gone=st.get('left'))
                c['dissolve steps compared'] += 1
                c['dissolve steps with figures'] += bool(top.any() or l2.any())
                if n:
                    fail('s: the dissolving picture differs', (st['fade'][0], n))
                if look:
                    look('s', st['frame'], ns, st['cells'][st['fade'][1]], pages[st['fade'][1]])
        else:
            follow(pages)
            if kind == 'l':
                clean(pages)
        if collect and c['collected ' + kind] < collect and (kind != 's' or st['fade']):
            c['collected ' + kind] += 1
            states.append((kind, R, pages, slots, ns.copy(), {p: v.copy() for p, v in st['cells'].items()}))
        if kind in 'bk':
            st['boxes'] = [b for b in st['boxes'] if b[0] >= c['lists'] - 4] + [(c['lists'], a, b) for a, b in boxes(pages)]
        t0 = ns.T[kind] - ns.T[kind + 'o']
        fl, po, pp, nm = event(patch, kind, pages, slots, R, ns, Sim, line=int(R[25] % 70908) // 228)
        fr['T'] += ns.T[kind] - ns.T[kind + 'o'] - t0
        c['events'] += 1
        if nm is not None and nm.c['pattern bytes']:
            c['pattern bytes %s' % kind] += nm.c['pattern bytes']
            c['pattern bytes worst'] = max(c['pattern bytes worst'], nm.c['pattern bytes'])
        if po is not None and kind in 'lbk':
            st['last'] = {p: np.frombuffer(bytes(po[p]), np.uint8) for p in (10, 14)}
        if kind == 'l':
            want = expected_colours(pages, kinds)
            if s_list(pages) == art.CROCS:
                c['crocodile passes'] += 1
            st['pend'] = want
            c['lists'] += 1
        elif kind == 'n':
            st['pend'] = None
        elif kind == 'f':
            st['step'] = 0
            st['fade'] = (0, 10 if not pages[4][SHOWN & 0x1FFF] else 14)                        # not-address: offset in its page
            cleared(pages, 24 - st['fade'][1])
            c['dissolves with figures'] += 1
        elif kind == 's' and st['fade'] is not None:
            st['step'] += 1
            st['fade'] = (st['step'], st['fade'][1])
        elif kind == 'e':
            st['fade'] = None
            if ns.state[V_NOW] or any(a[3] & 0x80 for a in ns.attrs) or ns.l2on:
                fl.append('figures stay after the dissolve')
        if kind == 'c' and po is not None:
            page = 14 if pages[4][SHOWN & 0x1FFF] else 10                                       # not-address: offset in its page
            n, extra, lit, top, off, l2, bad, st['left'] = picture_faults(ns, screen_bits(st['cells'][page]), screen_bits(pages[page]), patch.edges, patch.lines)
            c['pictures compared'] += 1
            c['outline dots over a lit dot of the original'] += extra
            dim = not pages[10][0x1800] & 0x40              # not-address: the first cell's bright bit, bank 5
            c['pictures with dimmed sprites'] += dim
            if ns.nr.get(0x43) != (0x2C if dim else 0x20):  # not-address: NextReg 0x43, the palettes in use
                fail('c: the sprites are not dimmed with the play area', (dim, ns.nr.get(0x43)))
            c['most sprites'] = max(c['most sprites'], sum(1 for a in ns.attrs if a[3] & 0x80))
            c['pictures with a boss'] += bool(l2.any())
            if n:
                ys, xs = np.nonzero(bad)
                fail('c: the picture differs from the original\'s', (n, int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()), pages[4][SCENE & 0x1FFF]))    # not-address: offset in its page
            if st['pend'] is not None:
                got = {(int(o), int(v)) for o, v in zip(off[:LINES][top[:LINES] >= art.BODY], top[:LINES][top[:LINES] >= art.BODY])}
                ok = {where[k] for k in st['pend']}
                c['figures whose colour was checked'] += sum(st['pend'].values())
                if not (patch.cmap or got <= ok):
                    fail('c: a colour no figure on show has', (sorted(got - ok), sorted(st['pend'])))
                if not patch.cmap and any(where[k] not in got for k in ('player_one',) if st['pend'].get(k)) and not n:
                    c['pictures where player one is not seen'] += 1
            vis.update({'cells': int((np.add.reduceat(np.add.reduceat((top > 0)[:LINES], range(0, LINES, 8), 0), range(0, 256, 8), 1) > 0).sum())})
            if look:
                look('c', st['frame'], ns, st['cells'][page], pages[page])
            st['pend'] = None
        for k in fl:
            fail('%s: %s' % (kind, k[0] if isinstance(k, tuple) else k), k[1:] if isinstance(k, tuple) else ())

    fr = collections.Counter()
    pace = []

    def s_list(pages):
        return pages[4][SCENE & 0x1FFF]             # not-address: offset in its page

    def frame_end(sim):
        st['frame'] += 1
        pace.append(fr['T'])
        fr.clear()
        if progress and st['frame'] % 1000 == 0:
            progress(st['frame'], c)
    fc, err = RZ.trace(rzx_path, PCS, on_pc, stop=stop, on_frame_end=frame_end)
    if err:
        c['replay stopped: %s!' % err] += 1
    for a, b in INTERIORS.items():
        if a not in KIND and hits[a] > hits[b] + 1:
            c['jump into a patched instruction (%X)!' % a] += 1
    c['frames'] = fc
    c['visible cells checked'] = vis['cells']
    for k in sorted(set(KIND.values())):
        if ns.n[k]:
            c['hook T/call %s' % k] = int(ns.T[k] / ns.n[k])
            c['extra T/call %s' % k] = int((ns.T[k] - ns.T[k + 'o']) / ns.n[k])
    if pace:
        c['extra T a frame mean'] = int(sum(pace) / len(pace))
        c['extra T a frame worst'] = int(max(pace))
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- unit cases and broken builds --------------------------------------------------------------------------------------------------

# memory a left-out plot would have changed: the operands its own code writes at every call before it uses them
PLOTS = tuple((S('local.code.' + a), S('local.code.' + b)) for a, b in (('plot16', 'plots.end'), ('ball.from', 'ball.to'), ('wand.from', 'blast.from'),
                                                                 ('blast.from', 'blast.to'), ('box.from', 'box.to'), ('croc.from', 'croc.to')))


def in_plots(p, i):
    """Is byte i of page p (bank 2) inside a plot's own code?"""
    a = 0x8000 + (p - 4) * PAGE + i             # not-address: where bank 2 stands
    return p in (4, 5) and any(lo <= a < hi for lo, hi in PLOTS)


LEFT = []


def leftovers(patch, state, Sim, seed=0):
    """After a hook the build has other registers (DEAD) and other plot operands (MD) than the original. Run the game's own code
    on from the hook's exit to the next pass's hooks twice, as the original left them and with both filled with other values:
    the same registers and memory, or something read them. -> [fault]"""
    from .simpool import machine
    kind, R, pages, slots, ns, cells = state
    roms = rom_pages(patch)
    flat = lambda pg, sl: bytearray(b''.join(bytes(pg[(p, s) if p == 0xFF else p]) for s, p in enumerate(sl)))
    po = {k: bytearray(v) for k, v in pages.items()}
    po.update(roms)
    so = machine(Sim, flat(po, slots), list(R), 'o', copy=True)
    no = Model(so, po, slots, t_line=228, lines=311)
    if _go(so, no, EXITS[kind], R[12]) is None:
        return ['original did not return']
    no.flush()
    Ro, sl = list(so.registers), list(no.slots)
    ends = []
    for poison in (False, True):
        pg = {k: bytearray(v) for k, v in po.items()}
        pg.update(roms)
        r = list(Ro)
        if poison:
            for (p, i) in MD:
                pg[p][i] ^= 0x5A + seed & 0xFF or 1             # not-address: any other value
            for k in DEAD[kind]:
                if k not in (12, 15):
                    r[k] ^= 0x33 + seed & 0xFF or 1             # not-address: any other value
        sm = machine(Sim, flat(pg, sl), r, 'p', copy=True)
        nm = Model(sm, pg, sl, t_line=228, lines=311)
        if _go(sm, nm, (LIST, NEW, FADE), Ro[12]) is None:
            return ['the pass did not end']
        nm.flush()
        ends.append(([sm.registers[k] for k in CMP], pg, sm.registers[24], r))
    f = []
    # a register still holding what was put in (its own or, past an EXX or a load, another's) decided nothing; one that holds anything else than in the clean run was
    bad = [k for k, a, b in zip(CMP, ends[0][0], ends[1][0]) if a != b and not any(a == Ro[j] and b == ends[1][3][j] for j in DEAD[kind])]
    if bad or ends[0][2] != ends[1][2]:
        f.append(('a register a hook leaves different is read', bad))
    top = S('local.data.stack.top') - 0x8000    # not-address: where bank 2 stands
    d = [(p, i) for p in range(16) if ends[0][1][p] != ends[1][1][p] for i in range(PAGE) if ends[0][1][p][i] != ends[1][1][p][i] and (p, i) not in MD
         and not (p == 4 and top - 125 <= i < top)]             # not-address: the stack, below the pushed bytes
    if d:
        f.append(('something a hook leaves different is read', len(d), ['%d:%04X' % x for x in d[:4]]))
    return f


def unit_tests(patch, states, neg=None):
    """Every collected state at the four speeds; after the drawing hooks the leftovers test."""
    c = collections.Counter()
    Sim = _sim_class()
    for st in states:
        kind, R, pages, slots, ns0, cells = st
        first = None
        for speed in hooklib.CLOCKS:
            if kind == 's' and ns0.state[4]:                    # not-address: asm V_FADE; the loop runs at the hook's own speed
                continue
            ns = ns0.copy()
            fl, po, pp, nm = event(patch, kind, pages, slots, R, ns, Sim, speed=speed)
            c['cases'] += 1
            got = (ns.attrs, bytes(ns.pattern), ns.l2on, ns.clip, [ns.nr.get(k) for k in (0x12, 0x16, 0x17)])   # not-address: NextReg numbers
            first = first or got
            if got != first:
                fl.append('sprites or Layer 2 differ from those at speed 0')
            for k in fl:
                c['%s at speed %d: %s!' % (kind, speed, k[0] if isinstance(k, tuple) else k)] += 1
        for seed in (0, 77) if kind in 'lbk' else ():           # not-address: two fillings
            c['cases'] += 1
            for k in leftovers(patch, st, Sim, seed):
                LEFT.append(k)
                c['%s: %s!' % (kind, k[0] if isinstance(k, tuple) else k)] += 1
    return c


def _rom_with(old, new, every=False):
    code = bytes(Patch().rom_code)
    n = code.count(old)
    if not n or n != 1 and not every:
        raise ValueError('negative control: %s found %d times in the hooks' % (old.hex(), n))
    return code.replace(old, new)


def _girl_off(c):
    r = bytearray(c['records'])
    for n in range(25):                         # not-address: her pictures
        r[n * art.RECLEN] ^= 0x10               # not-address: the palette offset's lowest bit
    c['records'] = bytes(r)
    return c


FADE_FRAMES = 3300                              # not-address: frames: the recording's first dissolve with figures is at 3178
SWING_FRAMES = 1800, 2300                           # not-address: frames; no swing line shows in 1800-1999, so a short run must not cut this
NEGATIVES = ('sprites never shown', 'figures left on the screen', 'R not handed back', 'the girl in another colour',
             'the swing lines\' picture word not read', 'figures stay whole in the dissolve', 'sprites not dimmed')
DIM_FRAMES = (1800, 2100)                       # not-address: frames: the recording's first dimmed play area comes at 1937


def negative_patches(patch=None):
    s = Patch().syms
    swing = b'\xFE' + bytes([S('local.data.art.swing2') & 255]) + b'\x3E\x02\x20'
    return [(NEGATIVES[0], Patch(rom_code=_rom_with(b'\xF6\xC0\x77\x23\x71', b'\xF6\x40\x77\x23\x71'))),    # tile: OR 0xC0 -> OR 0x40
            (NEGATIVES[1], Patch(leave=(LIST,))),
            (NEGATIVES[2], Patch(rom_code=_rom_with(b'\x3E\x53\xCD', b'\x3E\x50\xCD'))),                   # e_list: LD A,DELTA_L
            (NEGATIVES[3], Patch(change=_girl_off)),
            (NEGATIVES[4], Patch(rom_code=_rom_with(swing, b'\xFE\x00' + swing[2:]))),
            (NEGATIVES[5], Patch(rom_code=_rom_with(b'\xE6\x0F\xCB\x11', b'\xE6\xFF\xCB\x11'))),           # fade_dots: AND 0x0F -> AND 0xFF
            (NEGATIVES[6], Patch(rom_code=_rom_with(b'\x3E\x2C\xED\x92\x43', b'\x3E\x20\xED\x92\x43')))]    # e_show: the first palettes always


def applied(p, z80):
    from . import z80tonex as zt
    p.apply(zt.Z80Snapshot(z80))
    return p


# ---- paint (docs/COLOURS.md) -------------------------------------------------------------------------------------------------------

COLOURS = art.COLOURS
RECOLOUR = {'game': 'rod_land', 'output': 'sprites', 'colours': COLOURS, 'clear': True, 'types': dict(art.COLOUR),
            'note': 'Keys: PICTURE:row:byte of the unshifted picture, from one row and one byte before its box to one past it. Values: 1 the inside, '
                    '2 the outline, 3 the figure\'s own body colour, 4-15 twelve colours free for painting, the same for every figure',
            'roles': dict(banks=tuple(range(PATPAGE // 2, PATPAGE // 2 + MAXTILES * art.PATLEN // BANK_N)), body=art.BODY, inside=art.INSIDE,
                          outline=art.LINE, bare={'ladder': 'a piece of ladder, scenery: its black is the game\'s own mask',
                                                  'front': 'a platform cell drawn over a boss: opaque'})}


def paint_figures(nex):
    """Every picture's patterns for a paint file's "figures" part: {'kind:picture': (columns, [pattern numbers by rows, None = no
    sprite there])}, read from the build's tables."""
    tab = _nex_banks(nex)[TAB // 2][PAGE * (TAB & 1):PAGE * (TAB & 1) + PAGE]
    words = lambda at, n: [None if w == art.NOTILE else w for w in (tab[at + 2 * i] | tab[at + 2 * i + 1] << 8 for i in range(n))]
    out = {}
    for i in range(art.NIMG):
        pats = words(art.RECLEN * i + 2, 4)
        if any(p is not None for p in pats):
            out['%s:%d' % (art.kind_of_picture(i), i)] = (4 if art.ID_WAND <= i < art.ID_BUB else 2), pats
    for n in range(2):
        out['blast:%d' % n] = 7, words(0x1200 + 56 * n, 28)                        # not-address: asm T_BLAST
        out['ladder:%d' % n] = 1, words(0x1280 + 2 * n, 1)                         # not-address: asm T_LADDER
    out['front:0'] = 1, words(0x1284, 1)                                           # not-address: asm T_FRONT
    return out


def scenery_map(peek):
    """The scene's cell map, 16 x 11 codes of 16 x 16 cells, with the screen's attributes."""
    from .scenerypaint import tile_map
    return tile_map(peek, S('local.data.cells'), 16, 11)


def _nex_banks(nex):
    from . import recolour as rc
    return rc.banks(nex)


def nex_peek(nex):
    """A build's memory to colour_identity: bank * 0x10000 + address of the graphic banks, else the 64K view."""
    b = _nex_banks(nex)
    flat = b[5] + b[2] + b[0]
    return lambda a: b[a >> 16][a & 0x3FFF] if a >> 16 else flat[a - hwaddr.SCREEN] if a >= hwaddr.SCREEN else 0     # not-address: a bank's bytes


def colour_identity(peek):
    return art.identity({b: bytes(peek(b << 16 | a) for a in range(BANK_N)) for b in (3, 4, 7)})


def recolour(nex, cmap, ring=True):
    """A sprite build with another paint map: only the pattern pages and the picture records change (no code, no palette, no game
    byte). ring False: every outline transparent."""
    from . import recolour as rc
    b = _nex_banks(nex)
    at = ROM_ORG - 0x2000                       # not-address: offset in the page
    patch = Patch(cmap=cmap, ring=ring)
    if ALT_BANK not in b or b[ALT_BANK][at:at + len(patch.rom_code)] != patch.rom_code:
        raise ValueError('not this version of the Rod-Land hooks')
    c, boss = patch.compiled({k: b[k] for k in range(8)})
    new = art_banks(c, boss)
    out, changed = rc.splice(nex, {k: d for k, d in new.items() if b.get(k) != d})
    return out, {'banks changed': changed, 'map entries used': len(cmap or {})}


# ---- boot and auto -----------------------------------------------------------------------------------------------------------------

def flat_of(snap):
    return bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[snap.port7ffd & 7])


def boot_check(nex, z80, patch=None):
    """Boot the .nex through the stub and tail, with and without NEXLOAD: every register and every RAM byte 0x4000-0xFFFF is the
    snapshot's own (patched sites and the zeroed hook RAM included) except the tail's room (never touched by the game)."""
    import copy
    from . import z80tonex as zt, nextboot
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(z80)
        p = copy.deepcopy(patch)
        p.apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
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
        ram = flat_of(s)
        diffs = [a for a in range(hwaddr.SCREEN, 0x10000) if mem[a] != ram[a - hwaddr.SCREEN] and not TAIL <= a < TAIL + 0x200]    # not-address: the tail's room
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


VIS_METHOD = 'attribute bytes the hooks write, original and build, at every event; cells checked = the cells the shown sprites cover'
VIS_ZERO = ('every plot writes pixels only (memory compare at each hook: no attribute byte differs): a figure takes the ink of the '
            'play area\'s cells, bright white on black, so no cell ever holds a figure\'s own colour')


WHITE_MENU, WHITE_WHAT = 'Original colours', 'every figure bright white, as in the original'


def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    say('Game      : %s' % name)
    say('Engine    : %s (every figure -> sprites, bosses -> Layer 2, over the game\'s two screens; cells, panel and text stay on the ULA)' % ENGINE)
    say('Colours   : the girl bright white as in the original; one fixed colour a kind; outlines 1 pixel, black; dimmed with the play area')
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    ok, files = True, {}
    paint = pp.pack_and_code(z80, name, out, say, load_profile())
    code = paint and paint['pages']
    music = rm.Music(os.path.join(rm.folder(), rm.FILE)) if rm.folder() else None
    room = dict(music_room=bool(music))
    for key, suffix, p in (('Plain', '', PlainPatch()), ('Sprites', '_sprites', Patch(pages=code, **room)), ('No outline', '_nooutline', Patch(ring=False, pages=code, **room)),
                           ('Original colours', '_white', Patch(white=True, pages=code, **room))) + (
                               (('Painted', '_painted', Patch(pages=code, painted=True, **room)),) if paint else ()) + (
                               (('Music', '_music', Patch(pages=code, music=music)),) if music else ()):
        files[key] = os.path.join(out, name + suffix + '.nex')
        zt.convert(z80, files[key], TAIL, True, quiet=True, patch=p)
        bad = boot_check(files[key], z80, p)
        ok = ok and not bad
        say('%-10s: %s  %s  boot %s' % (key, os.path.basename(files[key]), md5(files[key]), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    with open(files['Sprites'], 'rb') as f, open(files['No outline'], 'rb') as g:
        same = recolour(f.read(), art.load_colours(), ring=False)[0] == g.read()
    ok = ok and same
    say('Outline   : taken off the finished build as paint, no assembling: %s' % ('the same file' if same else 'ANOTHER FILE'))
    line = lambda what, key: {'logic': False, 'what': what, 'default': os.path.basename(files[key]), 'loading': None, 'colours': {}}       # noqa: E731
    toggles = dict(figoutline.toggle(os.path.basename(files['No outline'])), **{WHITE_MENU: line(WHITE_WHAT, 'Original colours')})
    if paint:
        from . import nxb
        toggles[pp.TOGGLE] = line('places, platforms, figures, bosses, panel and pages painted, from the .nxb beside the patch', 'Painted')
        a.nxc_pack = nxb.declare(paint['pack'], paint['made'], pp.TOGGLE, pp.PACK_BANK, path=os.environ.get('NEXCLASH_PACK_PATH') or None,
                                 rebuild='NEXCLASH_PAINTINGS=<folder of the paintings> python nexclash.py auto <game>.z80 writes <game>.nxb beside the builds')
    if music:
        toggles[rm.TOGGLE] = line(rm.WHAT, 'Music')
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': os.path.basename(files['Sprites']), 'plain': os.path.basename(files['Plain']), 'toggles': toggles}, f, indent=1)
    patch, plainer, white = applied(Patch(), z80), applied(Patch(ring=False), z80), applied(Patch(white=True), z80)
    outcomes = {}
    quick = getattr(a, 'quick', None)
    for r in list(a.rzx or []):
        MD.clear()
        c, ex, states = verify(patch, r, stop=quick, collect=3)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        ok = ok and not fails and c['pictures compared'] > 0
        say('Verify    : %s  %d frames; %d hook runs; %d pictures compared dot by dot (%d with a boss), %d dissolve steps (%d with figures); most sprites %d -> %s' % (
            os.path.basename(r), c['frames'], c['events'], c['pictures compared'], c['pictures with a boss'], c['dissolve steps compared'],
            c['dissolve steps with figures'], c['most sprites'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:200]))
        say('            %d figures in their kind\'s colour; %d outline dots outside a figure\'s box over a lit dot of the original' % (
            c['figures whose colour was checked'], c['outline dots over a lit dot of the original']))
        say('            hook T per call: %s; extra over the original: %s; extra T a frame: mean %d, worst %d (of 70908)' % (
            {k[-1]: v for k, v in c.items() if k.startswith('hook T/call')}, {k[-1]: v for k, v in c.items() if k.startswith('extra T/call')},
            c['extra T a frame mean'], c['extra T a frame worst']))
        say('            pattern bytes sent by e_list: %d a pass, worst %d' % (c['pattern bytes l'] // max(1, c['lists']), c['pattern bytes worst']))
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible cells checked'], 0, 0, VIS_ZERO)
        ok = ok and vc.get('status') != 'fail'
        say('Visible   : method %s; cells checked %d; still a figure colour 0; original 0 (%s)' % (VIS_METHOD, c['visible cells checked'], VIS_ZERO))
        for label, p in (('outlines', patch), ('no outlines', plainer), ('original colours', white)):
            u = unit_tests(p, states)
            uf = {k: v for k, v in u.items() if k.endswith('!')}
            ok = ok and not uf and u['cases'] > 0
            say('Unit      : %s: %d cases (collected states x 4 speeds, leftovers) -> %s' % (label, u['cases'], 'PASS' if not uf else 'FAIL %s' % uf))
        for n, p in negative_patches():
            a0, a1 = {NEGATIVES[4]: SWING_FRAMES, NEGATIVES[5]: (3100, FADE_FRAMES), NEGATIVES[6]: DIM_FRAMES}.get(n, (1800, min(quick or 2300, 2300)))     # not-address: frames
            nc, _ = verify(applied(p, z80), r, stop=a1, start=a0)
            k = sum(v for kk, v in nc.items() if kk.endswith('!'))
            got = bool(k) if nc['events'] else None
            outcomes[n] = True if outcomes.get(n) or got else got if outcomes.get(n) is None else outcomes[n]
            say('Negative  : %s: %d failures -> %s' % (n, k, 'caught' if k else 'MISSED' if outcomes[n] is not None else 'never reached'))
    if a.rzx:
        runchecks.negatives(runchecks.RUN, outcomes)
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    ok = ok and all(outcomes.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
