"""Fairlight II, main part (The Edge 1986, 128K) - engine 'fairlight_ii': figures on Layer 2 over the game's own clean room.
Facts and decisions: games/fairlight_ii.md; hooks: asm/fairlight_ii_hooks.asm; places: docs/sites/fairlight_ii.json
("register": true; no game address stands in this module).

The game redraws a figure's window dot by dot from masks (its own, things behind, things in front) and the clean room. The build
runs all of that but the last loop: the screen keeps the bare room, and the window goes to Layer 2 from ready coloured pictures.

verify() replays the recording on the original. Every window, every row of the room copy runs twice from the replay's state: the
original's code, and the build's real code on a model of the Next (slots 0 and 1, alternate ROM, speeds). Memory, IX, IY, SP, R and T must be the
original's, the screen must keep the bare room, and Layer 2 must hold what the game's own pages of masks and the original's new screen
say, dot for dot. At the end of every pass the whole view is compared with the original's. The replay goes on with the
registers the build leaves.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, visiblecheck

GAME = 'fairlight_ii'
T = sitetable.load(GAME)
S = lambda n: T.site(n if n.startswith('start.') else 'local.' + n)
PAGE = hwaddr.BANK_SIZE // 2
ORG = 0x2000                                    # not-address: slot 1, where the hooks' page stands
PG_HOOK, PG_L2, PG_ART = 24, 32, 38             # not-address: Next pages
TRANS, BLACK, DARK_WHITE = 0xE3, 0x00, 0xB6     # not-address: Layer 2 colours RRRGGGBB
TAIL, TAIL_ROOM = S('start.tail'), 135          # not-address: a length
KINDS = ('player', 'guard', 'skeleton', 'troll', 'monk', 'blob', 'item', 'patch', 'slab', 'table', 'furniture')
PARTS = ('body', 'ink', 'outline')              # the light inside its mask, the black lines, the line of one dot added round it
ENTRY = {(k, p): 16 * (i + 1) + 1 + j for i, k in enumerate(KINDS) for j, p in enumerate(PARTS)}     # not-address: 16 entries a kind
FREE = {k: tuple(range(16 * (i + 1) + 4, 16 * (i + 1) + 16)) for i, k in enumerate(KINDS)}            # not-address: free for painting
COLOUR = dict(body=DARK_WHITE, ink=BLACK, outline=DARK_WHITE)       # every kind: the original has no colour for any of them
E_SIZE, E_MAX = 20, 80                          # not-address: the table of pictures: bytes, rows
JP = 0xC3                                       # not-address: an instruction
HOOKS = (('window.own', 'h_own'), ('window.behind', 'h_behind'), ('window.front', 'h_front'), ('window.rows', 'h_rows'),
         ('room.rowend', 'h_room'), ('interrupt.entry', 'h_int'))
VIEW = (24, 176, 16, 240)                       # not-address: lines and dots of the view
COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '_colours.json')
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='every kind has 16 palette entries of its own', kinds=KINDS, body=1, inside=2, outline=3,
                          entries={k: tuple(ENTRY[k, p] for p in PARTS) for k in KINDS}),
            'note': 'Key kind:picture:line:byte (kind as in "figures"; picture = its number in the kind, in the order of "pictures" in '
                    'docs/profiles/fairlight_ii.json; byte 0 from the left, as the start state holds the picture): [its ink and mask '
                    'bytes, its 8 colours RRRGGGBB; 0 = the figure\'s own colour, 256 = black]. The picture turned round follows by itself.'}
scenery_map = scenerypaint.ula_map              # the room's colours are the screen's cells


def load_profile():
    return enginekit.load_profile(GAME)


def is_fairlight_ii(snap):
    """The unpatched main part's bytes at every named site, in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        from types import SimpleNamespace
        if not getattr(snap, 'is128', False):
            return False
        snap = SimpleNamespace(machine='128K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5])
                               + bytes(snap.banks[2]) + bytes(snap.banks[snap.port7ffd & 7]), banks=snap.banks)
    return T.accepts(snap)


# ---- pictures ---------------------------------------------------------------------------------------------------------
def listed(prof):
    """-> [(kind, number in its kind, address, bytes a line, lines, mirrored)]"""
    out, n = [], collections.Counter()
    for q in prof['pictures']:
        for a in q['at']:
            out.append((q['kind'], n[q['kind']], int(a, 16), q['width'], q['lines'], q['mirrored']))
            n[q['kind']] += 1
    return out


def flip(data, w):
    """A picture's bytes turned left to right, as the game does it in place."""
    turn = lambda b: int('{:08b}'.format(b)[::-1], 2)
    return bytes(turn(b) for i in range(0, len(data), w) for b in reversed(data[i:i + w]))


def dots(data, w, h):
    return [[data[w * y + x // 8] >> 7 - x % 8 & 1 for x in range(8 * w)] for y in range(h)]


def pattern(ink, mask, w, h, kind, paint=None):
    """Palette entries with a margin of one dot on every side: 0 nothing, body, ink; the outline: dots right above, below, left and
    right of a dot of the figure. paint: {(line, byte): [entries]}."""
    ink, mask = dots(ink, w, h), dots(mask, w, h)
    W = 8 * w + 2
    out = [[0] * W for _ in range(h + 2)]
    for y in range(h):
        for x in range(8 * w):
            if not mask[y][x]:
                out[y + 1][x + 1] = ((paint or {}).get((y, x // 8)) or [0] * 8)[x % 8] or ENTRY[kind, PARTS[ink[y][x]]]
    for y in range(h + 2):
        for x in range(W):
            if not out[y][x] and any(0 <= b < h + 2 and 0 <= a < W and out[b][a] and out[b][a] != ENTRY[kind, 'outline']
                                     for b, a in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1))):
                out[y][x] = ENTRY[kind, 'outline']
    return out


def turned(rows):
    return [r[::-1] for r in rows]


def holes(rows, kind):
    """What cannot move only covers what is behind it: entry 255 shows the room."""
    return [[255 if v and v != ENTRY[kind, 'outline'] else 0 for v in r] for r in rows]        # not-address: a palette entry


def box(rows):
    cols = [x for x in range(len(rows[0])) if any(r[x] for r in rows)]
    ys = [y for y, r in enumerate(rows) if any(r)]
    return (cols[0], cols[-1] + 1, ys[0], ys[-1] + 1) if cols else (0, 1, 0, 1)


def allot(cmap):
    """A map's colours -> {kind: {colour: entry}}: 12 more a kind, further ones become the nearest."""
    out = {}
    for k in KINDS:
        have = {}
        for key, v in sorted((cmap or {}).items()):
            if key.split(':')[0] == k and key.count(':') == 3:              # not-address: colons of a key
                for c in v[2]:
                    if c and c not in have:
                        rgb = lambda q: (q >> 5, q >> 2 & 7, 2 * (q & 3))
                        if len(have) < len(FREE[k]):
                            have[c] = FREE[k][len(have)]
                        else:
                            have[c] = have[min(have, key=lambda q: sum((i - j) ** 2 for i, j in zip(rgb(q & 255), rgb(c & 255))))]
        out[k] = have
    return out


def load_colours():
    from . import coloursheet, recolour as rc
    return coloursheet.load(rc.build_colours_path(COLOURS))


# ---- the patch --------------------------------------------------------------------------------------------------------
class Patch:
    name = 'Fairlight II figures -> Layer 2 over the game\'s clean room (alternate ROM, one RAM page in slot 1 while a hook draws)'
    uses_printer_buffer = False
    hook_page_data = b''
    tail_addr, max_tail = TAIL, TAIL_ROOM

    def __init__(self, prof=None, outline=True, cmap=None, poke=None):
        """outline False: no line round the figures; poke: {label or (label, offset): bytes} for a broken build."""
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.outline = outline
        self.cmap = load_colours() if cmap is None else cmap
        code = bytearray.fromhex(h['code'])
        for k, v in (poke or {}).items():
            at = (y[k] if isinstance(k, str) else y[k[0]] + k[1]) - ORG
            code[at:at + len(v)] = v
        self.code = bytes(code)
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = y['setup']
        self.slot1 = (PG_HOOK, y['regs'])
        self.altrom = (y['h_own'], (y['regs'] + 20 + 255) & ~255)        # not-address: the register block's length
        self.sites = [(S(n), T.expected('local.' + n)[:3], bytes((JP,)) + y[s].to_bytes(2, 'little')) for n, s in HOOKS]
        self.extra_banks = {}

    def palette(self, extra=None):
        pal = bytearray([TRANS] * 256)
        for (k, p), i in ENTRY.items():
            pal[i] = TRANS if p == 'outline' and not self.outline else COLOUR[p]
        for have in (extra or {}).values():
            for c, i in have.items():
                pal[i] = BLACK if c > 255 else c - 2 if c == TRANS else c             # not-address: a colour
        return bytes(pal)

    def make(self, peek):
        """The hooks' page and the pictures' pages from the unpatched game."""
        y, page = self.syms, bytearray(PAGE)
        page[:len(self.code)] = self.code
        put = lambda sym, data, off=0: page.__setitem__(slice(y[sym] - ORG + off, y[sym] - ORG + off + len(data)), data)
        extra, art, rows = allot(self.cmap), [bytearray()], []

        def store(p):
            data = bytes(v for r in p for v in r)
            i = next((i for i, q in enumerate(art) if len(q) + len(data) <= PAGE), None)
            if i is None:
                i = len(art)
                art.append(bytearray())
            at = len(art[i])
            art[i].extend(data)
            return PG_ART + i, at
        self.pictures = {}
        for kind, n, a, w, h, mirrored in listed(self.prof):
            size = w * h
            ink, mask = (bytes(peek(a + k * size + i) for i in range(size)) for k in (0, 1))
            paint = {}
            for (yy, b) in ((yy, b) for yy in range(h) for b in range(w)):
                v = self.cmap.get('%s:%d:%d:%d' % (kind, n, yy, b))
                if v:
                    paint[yy, b] = [extra[kind].get(c, 0) for c in v[2]]
            one = pattern(ink, mask, w, h, kind, paint)
            two = turned(one) if mirrored else holes(one, kind)
            both, back = ink + mask, flip(ink, w) + flip(mask, w)
            test = next((i for i in range(len(both)) if both[i] != back[i]), None) if mirrored else None
            self.pictures[a] = (kind, w, h, one, two, mirrored)
            (p1, s1), (p2, s2) = store(one), store(two)
            bx = box(one)
            rows.append((a, bytes((a & 255, a >> 8, 8 * w + 2, h + 2, 16 * (KINDS.index(kind) + 1), p1, s1 & 255, s1 >> 8, p2, s2 & 255,
                                   s2 >> 8, both[test] if test is not None else 0)) + (0xFFFF if test is None else test).to_bytes(2, 'little')
                         + bytes(bx) + bytes((8 * w + 2 - bx[1], 8 * w + 2 - bx[0]))))
        if len(rows) > E_MAX:
            raise ValueError('more pictures than the table has rows')
        def spread(k):                                      # a free place from the picture's own on -> the table, steps in all
            table, steps = bytearray(256), 0                # not-address: places
            for i, (a, _r) in enumerate(rows):
                at = (a & 255) ^ ((a >> 8) * k & 255)
                while table[at]:
                    at, steps = at + 1 & 255, steps + 1
                table[at] = i + 1
            return steps, k, table
        _n, k, table = min(spread(k) for k in range(1, 256))                # not-address: a byte's values
        put('hashk', bytes((k,)), 1)
        put('hash', table)
        put('entries', b''.join(r for _a, r in rows))
        put('pal', self.palette(extra))
        self.page = bytes(page)
        self.art = [bytes(p).ljust(PAGE, b'\0') for p in art]
        return self

    def apply(self, snap):
        if not is_fairlight_ii(snap):
            raise ValueError('Not the supported Fairlight II (main part) snapshot')
        n, top = hwaddr.BANK_SIZE, snap.port7ffd & 7
        ram = bytearray(bytes(n) + snap.banks[5] + snap.banks[2] + snap.banks[1])       # pictures: bank 1, paged whenever the game draws
        for a, old, _new in self.sites:
            if bytes(ram[a:a + 3]) != old:
                raise ValueError('unexpected code at %04X' % a)
        self.make(bytes(ram).__getitem__)
        for a, _old, new in self.sites:
            ram[a:a + 3] = new
        snap.banks[5], snap.banks[2] = (bytes(ram[k * n:k * n + n]) for k in (1, 2))
        self.top = top
        self.extra_banks = {PG_HOOK // 2: self.page + bytes(PAGE)}
        self.extra_banks.update(self.artbanks())

    def artbanks(self):
        a, n = b''.join(self.art), hwaddr.BANK_SIZE
        a += bytes(-len(a) % n)
        return {PG_ART // 2 + k // n: a[k:k + n] for k in range(0, len(a), n)}


class PlainPatch:
    """The conversion alone; the start-up tail stands in the same dead bytes."""
    name, stub_extra, setup_call, hook_page_data, sites = 'plain conversion', b'', None, b'', []
    uses_printer_buffer, tail_addr, max_tail = False, TAIL, TAIL_ROOM

    def __init__(self):
        self.extra_banks = {}

    def apply(self, snap):
        if not is_fairlight_ii(snap):
            raise ValueError('Not the supported Fairlight II (main part) snapshot')


def build(z80, out, name, say=print):
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    ok, first, files = True, None, {}
    for suffix, what, p in (('', 'Plain     ', PlainPatch()), ('_sprites', 'Sprites   ', Patch()),
                            ('_sprites_nooutline', 'No outline', Patch(outline=False))):
        f = os.path.join(str(out), name + suffix + '.nex')
        zt.convert(str(z80), f, None, True, quiet=True, patch=p)
        bad = boot_check(f, z80, p)
        ok = ok and not bad
        files[suffix] = os.path.basename(f)
        first = first or (p if isinstance(p, Patch) else None)
        say('%s: %s  %s  boot %s' % (what, os.path.basename(f), md5(f), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    toggles = dict(figoutline.toggle(files['_sprites_nooutline']))
    toggles['Original look'] = {'logic': False, 'what': 'the original\'s own drawing on the screen, without the line round the figures',
                                'default': files[''], 'loading': None, 'colours': {}}
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        json.dump({'default': files['_sprites'], 'plain': files[''], 'toggles': toggles}, f, indent=1)
    return ok, first


def boot_check(nex, z80, patch):
    """Boot the .nex through its stub and tail, with and without NEXLOAD: registers, paging and every RAM byte 0x4000-0xFFFF the
    snapshot's own (patched places included) but the tail's dead bytes."""
    import copy
    from . import nextboot, z80tonex as zt
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(str(z80))
        copy.deepcopy(patch).apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game start', str(e)[:120]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda h, l: R[h] * 256 + R[l]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11), "BC'": w(18, 19),
               "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26],
               '7FFD': st['p7ffd'] & 0x3F}                         # not-address: port value
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1,
               '7FFD': s.port7ffd & 0x3F}                         # not-address: port value
        bad += [(nexload, 'register at the game start', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = bytes(hwaddr.BANK_SIZE) + bytes(s.banks[5]) + bytes(s.banks[2]) + bytes(s.banks[s.port7ffd & 7])
        diffs = [a for a in range(hwaddr.SCREEN, len(ram)) if mem[a] != ram[a] and not TAIL <= a < TAIL + TAIL_ROOM]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


# ---- the machines -------------------------------------------------------------------------------------------------------
RIX, RIY, RSP, RI, RR, RPC, RT = 8, 10, 12, 14, 15, 24, 25      # not-address: SkoolKit's register numbers
MAIN = tuple(range(12)) + tuple(range(16, 24))          # AF, BC, DE, HL, IX, IY and the second set
CMP = (10, 11, RSP, RI, RR)                             # IY, SP, I, R: the game loads the rest anew behind a window (the replay goes on with the build's)
STOPAT = 0x5BFC                                         # not-address: a return address of a unit case, never run
ALL = 0x10000                                           # not-address: 64K
FAST28 = 6.4                                            # 28 MHz with memory that waits: what the hooks count with
P = {k: S(k) for k in ('window.own', 'window.start', 'window.rows', 'room.rowend', 'room.row', 'room.start', 'interrupt.entry', 'interrupt.rest',
                       'pass.start', 'pass.end', 'records', 'limits', 'var.number', 'var.flags', 'var.wide', 'buffer.room', 'free.list')}
REC = 20                                                # not-address: bytes of a record


def _np():
    import numpy
    return numpy


class Mem(list):
    """64K; a write to slot 0 or 1 is lost while the ROM stands there."""
    nx = None

    def __setitem__(self, a, v):
        if a.__class__ is int and a < hwaddr.SCREEN and self.nx is not None and self.nx.slot[a >> 13] == 0xFF:       # not-address
            self.nx.c['a hook writes into the ROM: lost on the machine!'] += 1
            return
        list.__setitem__(self, a, v)


class Next(hooklib.NextModel):
    def __init__(self, sim, pages, music=None, **k):
        self.pages, self.slot, self.shows, self.music = pages, [0xFF, 0xFF], True, music         # not-address: the ROM
        hooklib.NextModel.__init__(self, sim, fast=FAST28, **k)
        sim.memory.nx = self

    def put(self, s, v):
        m = self.sim.memory
        if v == self.slot[s]:
            return
        z = slice(s * PAGE, s * PAGE + PAGE)
        if self.slot[s] != 0xFF:                            # not-address: a RAM page: what was written stays
            self.pages[self.slot[s]] = list.__getitem__(m, z)
        p = ('rom', s) if v == 0xFF else v                  # not-address: the ROM
        if p not in self.pages:
            self.c['an unknown page in slot %d!' % s] += 1
            return
        list.__setitem__(m, z, self.pages[p])
        self.slot[s] = v

    def nextreg(self, reg, v):
        if reg in (hwaddr.NR_MMU0, hwaddr.NR_MMU0 + 1):
            self.put(reg - hwaddr.NR_MMU0, v)
        hooklib.NextModel.nextreg(self, reg, v)

    def write_port(self, regs, port, value, *x):
        if port == hwaddr.PORT_LAYER2:
            self.shows = bool(value & 2)
            if value & ~2:
                self.c['Layer 2 is mapped!'] += 1
        elif not port & 0x8002:                             # not-address: the 128K's paging port
            self.put(0, 0xFF)                               # not-address: what the write does on the Next
            self.put(1, 0xFF)                               # not-address
            if self.music is not None:                      # bank 3 while the music plays, then bank 1 again
                m, n = self.sim.memory, 3 * hwaddr.BANK_SIZE
                now = m[n:ALL]
                m[n:ALL] = self.music[0]
                self.music = [now]
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)


class Machine:
    """The original (patch None) or the build, from the same memory and registers."""

    def __init__(self, patch, mem, speed=0, music=None):
        from .build import rom48
        from .sk import rw_simulator
        from skoolkit.simulator import Simulator
        rom = rom48()
        self.patch, self.caller = patch, speed
        m = Mem(list(rom[:hwaddr.BANK_SIZE]) + list(mem[hwaddr.SCREEN:ALL]))
        self.sim = (Simulator if patch is None else rw_simulator())(m, dict())
        self.sim.low_writes = patch is not None
        self.mem, self.R, self.nx, self.bad = self.sim.memory, self.sim.registers, None, []
        if patch is not None:
            lo, hi = patch.altrom
            alt = list(rom[ORG:lo]) + list(patch.page[lo - ORG:hi - ORG]) + list(rom[hi:ORG + PAGE])
            pages = {PG_L2 + i: [0] * PAGE for i in range(6)}
            pages.update({PG_ART + i: list(p) for i, p in enumerate(patch.art)})
            pages.update({('rom', 0): list(rom[:PAGE]), ('rom', 1): alt, PG_HOOK: list(patch.page)})
            m[ORG:ORG + PAGE] = alt
            self.nx = Next(self.sim, pages, speed=speed, music=[list(music)] if music else None)
            self.y = patch.syms
            self.own = None

    def load(self, mem, regs):
        m = self.mem
        m[hwaddr.SCREEN:ALL] = mem[hwaddr.SCREEN:ALL]
        t = self.R[RT]
        self.R[:] = list(regs)[:len(self.R)]
        self.R[RT] = t
        if self.patch is not None:
            for a, _o, new in self.patch.sites:
                m[a:a + 3] = list(new)
            if self.own:                                    # the hooks' lists in the game's free bytes
                m[P['free.list']:P['free.list'] + 64] = self.own             # not-address: their length

    def var(self, name, n=1):
        a, nx = self.y[name] - ORG, self.nx
        p = self.mem[ORG:ORG + PAGE] if nx.slot[1] == PG_HOOK else nx.pages[PG_HOOK]
        v = sum(p[a + i] << 8 * i for i in range(n))
        return v - 0x10000 if n == 2 and name == 'v_debt' and v > 0x7FFF else v                     # not-address: signed

    def interrupt(self):
        R, ops, m = self.R, self.sim.opcodes, self.mem
        sp, back = R[RSP], R[RPC]
        fast = self.nx.slot[1] == PG_HOOK
        R[RSP] = sp - 2 & 0xFFFF                            # not-address: 16 bits
        m[R[RSP]], m[R[RSP] + 1] = back & 255, back >> 8
        R[RPC] = P['interrupt.entry']
        for _n in range(400000):                            # not-address: an instruction budget
            if R[RPC] == back and R[RSP] == sp:
                break
            if R[RPC] == P['interrupt.rest'] and fast and self.nx.nr[7] & 3 != self.caller:
                self.bad.append('interrupt: the music plays at speed %d' % (self.nx.nr[7] & 3))
            ops[m[R[RPC]]]()
        else:
            self.bad.append('interrupt: the handler does not come back')

    def run(self, stop, sp=None, limit=4000000, inject=None):
        """On to one of the places stop with this stack pointer -> T at 3.5 MHz, or None."""
        R, ops, m, nx = self.R, self.sim.opcodes, self.mem, self.nx
        t0 = nx.now() if nx else R[RT]
        for n in range(limit):
            pc = R[RPC]
            if pc in stop and (sp is None or R[RSP] == sp):
                self.steps = n
                return (nx.now() if nx else R[RT]) - t0
            if n == inject:
                self.interrupt()
            ops[m[pc]]()
        return None

    def picture(self):
        """Layer 2: 192 x 256 palette entries."""
        np, nx = _np(), self.nx
        nx.put(0, 0xFF)                                     # not-address: the page in slot 0 is written back
        return np.array([nx.pages[PG_L2 + i] for i in range(6)], np.uint8).reshape(192, 256)


ROW = [((y & 0xC0) << 5) | (y & 7) << 8 | (y & 0x38) << 2 for y in range(192)]          # not-address: the screen's lines


def lit(mem, base):
    np = _np()
    a = np.array(mem[base:base + 6144], np.uint8)
    return np.unpackbits(a[np.array(ROW)[:, None] + np.arange(32)], axis=1).astype(bool)


def grown(a):
    b = a.copy()
    b[1:] |= a[:-1]
    b[:-1] |= a[1:]
    b[:, 1:] |= a[:, :-1]
    b[:, :-1] |= a[:, 1:]
    return b


class Pair:
    """The original and the build side by side; the truth is the original's own masks and its new screen."""

    def __init__(self, patch, mem, speed=0, music=None):
        self.patch, self.a, self.b = patch, Machine(None, mem), Machine(patch, mem, speed, music)
        self.c, self.why = collections.Counter(), []
        self.times, self.worst = [0, 0.0], [0, 0]
        self.kind = {a: q[0] for a, q in patch.pictures.items()}

    def fail(self, what, info=''):
        self.why.append((what, info))

    def record(self, mem, a):
        r = mem[a:a + REC]
        pic = r[4] | r[5] << 8
        return dict(at=a, x=r[0], y=r[1], w=r[2], h=r[3], pic=pic, kind=self.kind.get(pic), moves=r[12] & 15 != 1 and r[16] & 31 != 0,
                    hidden=bool(r[16] & 0x20))              # not-address: bit 5

    def memory(self, sp, screen=()):
        """Every byte the same but the patched places, the hooks' lists, what lies under the stack and the screen lines given."""
        a, b = self.a.mem, self.b.mem
        if a[hwaddr.SCREEN:ALL] == b[hwaddr.SCREEN:ALL]:
            return
        skip = {s + i for s, _o, _n in self.patch.sites for i in range(3)} | set(range(P['free.list'], P['free.list'] + 64))    # not-address
        d = [i for i in range(hwaddr.SCREEN, ALL) if a[i] != b[i] and i not in skip and not sp - 40 <= i < sp and i not in screen]
        if d:
            self.fail('memory differs', '%d: %s' % (len(d), ['%04X %02X %02X' % (i, a[i], b[i]) for i in d[:4]]))

    def ends(self, ta, tb, sp):
        A, B = self.a, self.b
        for r in CMP:
            if A.R[r] != B.R[r]:
                self.fail('register differs', '%s: %02X %02X' % ({RR: 'R', RSP: 'SP', RI: 'I'}.get(r, 'IY'), A.R[r], B.R[r]))
        if B.nx.slot != [0xFF, 0xFF] or B.nx.nr[7] & 3 != B.caller:             # not-address: the ROM
            self.fail('the hook leaves other pages or another speed', (list(B.nx.slot), B.nx.nr[7] & 3))
        for k in [k for k in B.nx.c if k.endswith('!')]:
            self.fail(k.rstrip('!'))
            del B.nx.c[k]
        self.why += [(w, '') for w in B.bad]
        B.bad = []
        self.times[0] += ta
        self.times[1] += tb
        over = tb - ta
        self.worst = [min(self.worst[0], over), max(self.worst[1], over)]
        B.own = B.mem[P['free.list']:P['free.list'] + 64]                       # not-address: their length

    def window(self, regs, mem, inject=None):
        np, A, B = _np(), self.a, self.b
        A.load(mem, regs)
        B.load(mem, regs)
        was = B.picture()
        sp = regs[RSP]
        back = mem[sp] | mem[sp + 1] << 8
        own = self.record(mem, regs[RIX] << 8 | regs[RIX + 1])
        ta = A.run((P['window.rows'], back))
        drawn = A.R[RPC] == P['window.rows']
        loop = A.run((back,), sp + 2) if drawn else 0
        tb = B.run((back,), sp + 2, inject=inject)
        if ta is None or loop is None or tb is None:
            return self.fail('a window does not end', (ta, loop, tb))
        now = B.picture()
        self.memory(sp, range(hwaddr.SCREEN, hwaddr.SCREEN + 6144))
        if B.mem[hwaddr.SCREEN:hwaddr.SCREEN + 6144] != mem[hwaddr.SCREEN:hwaddr.SCREEN + 6144]:
            self.fail('the build draws on the screen')
        self.ends(ta + loop, tb, sp)
        c = self.c
        c['windows'] += 1
        c['figure hidden'] += own['hidden']
        if self.why and self.why[-1][0] == 'register differs':
            self.why[-1] = (self.why[-1][0], '%s; %s, x %d, cuts %02X %02X %02X %02X, lists %d %d' % (
                self.why[-1][1], own['kind'], own['x'], A.mem[S('smc.left')], A.mem[S('smc.right')], A.mem[S('smc.behind')],
                A.mem[S('smc.shift')], B.mem[P['free.list'] + 2], B.mem[P['free.list'] + 3]))
        if own['kind'] is None:
            self.fail('a picture that is not in the table', '%04X' % own['pic'])
        if not drawn:
            c['windows out of view'] += 1
            if (now != was).any():
                self.fail('dots change without a window')
            return own
        if abs(4 * B.var('v_want', 2) - loop) > 3 and not inject:
            self.fail('the loop\'s time is worked out wrong', (4 * B.var('v_want', 2), loop))
        # the game's masks over the view
        m, w = A.mem, own['w'] // 8
        page = lambda k: S('page.front') + 256 * k
        lo, right, left, top = m[P['limits']:P['limits'] + 4]
        first, y0, y1 = 191 - own['y'] - 3, 191 - min(own['y'] + 3, top), 191 - max(own['y'] + 3 - own['h'] - 5, lo)
        x0, x1 = max(own['x'], left), min(own['x'] + own['w'], right + 1)
        z = (slice(y0, y1 + 1), slice(x0, x1))
        rows, cols = np.arange(y0, y1 + 1) - first, (np.arange(x0, x1) >> 3) - (own['x'] >> 3)
        at = rows[:, None] * (w + 1) + cols[None, :] & 255
        bit = 7 - (np.arange(x0, x1) & 7)
        mask = [(np.array(m[page(k):page(k) + 256], np.uint8)[at] >> bit & 1).astype(bool) for k in range(4)]
        front, mine = mask[0], ~mask[1] & ~mask[0]
        behind = mask[1] & ~front & mask[2] if m[P['var.flags']] & 2 else np.zeros_like(front)
        bare = ~front & ~mine & ~behind
        s, clean, e, before = lit(m, hwaddr.SCREEN)[z], lit(m, P['buffer.room'])[z], now[z], was[z]
        part = e & 15
        n = lambda q: int(q.sum())

        def want(what, q):
            if q.any():
                yy, xx = np.argwhere(q)[0]
                self.fail(what, '%d dots, first %d,%d entry %02X (%s)' % (n(q), x0 + xx, y0 + yy, e[yy, xx], own['kind']))
        base = 16 * (KINDS.index(own['kind']) + 1) if own['kind'] else 0
        want('dots behind a thing in front change', front & (e != before))
        near = {}
        lists = self.lists(m, own)
        for r in lists['front'] + [own]:                    # whose outline may show here
            if r['moves'] and r['kind'] and not (r is own and own['hidden']):
                near.setdefault(16 * (KINDS.index(r['kind']) + 1) + 3, []).append(r)
        line = np.zeros_like(front)
        for v in near:
            line |= e == v
        if own['moves']:                                    # the line round a thing in front lies over the figure
            over = grown(front) & (part == 3) & np.isin(e, [v for v, rs in near.items() if any(r is not own for r in rs)])
            want('the figure\'s own dots', mine & ~over & (e != np.where(s, base + 2, base + 1)))
        if own['moves'] and not own['hidden']:
            ring = grown(~mask[1]) & mask[1] & ~front
            want('the outline', ring & ((part != 3) | (e == 0)))
            line |= ring & (part == 3)
            c['outline dots'] += n(ring)
        kinds = {16 * (KINDS.index(r['kind']) + 1) for r in lists['behind'] if r['kind'] and r['moves']}
        hole = behind & (e & 0xF0 == 0xF0) | behind & (e == 0)                              # not-address: entries
        want('a dot behind the figure is of nobody there', behind & ~hole & ~line & ~np.isin(e & 0xF0, sorted(kinds)))
        body = behind & ~hole & ~line
        odd = body & (part != np.where(s, 2, 1))
        c['dots of things that cover each other, ink from under the mask'] += n(odd & s)
        want('a thing behind has a wrong dot', odd & ~s & (part != 3))
        c['room dots in front of a thing behind'] += n(hole)
        c['... that differ from the room'] += n(hole & (s != clean))
        lining = {b + 3 for b in kinds}
        want('dots where the room is bare', bare & ~line & (e != 0) & (e != 255) & ~np.isin(e, sorted(lining)))      # not-address: an entry
        out = now != was
        out[z] = False
        want_out = out & ((now != 0) | (was & 0xF0 != base))
        if want_out.any():
            self.fail('dots outside the window change', '%d (%s)' % (n(want_out), own['kind']))
        c['rests cleared'] += n(out)
        c['own dots compared'] += n(mine)
        c['dots of things behind compared'] += n(behind)
        c['dots behind things in front'] += n(front)
        c['visible colour cells'] += n(np.add.reduceat(np.add.reduceat(mine, np.arange(0, mine.shape[0], 8), 0),
                                                       np.arange(0, mine.shape[1], 8), 1) > 0)
        return own

    def lists(self, m, own):
        a = P['free.list']
        b = self.b.mem
        get = lambda n, at: [self.record(m, b[at + 2 * i] | b[at + 2 * i + 1] << 8) for i in range(n)]
        return dict(behind=get(b[a + 2], a + 4), front=get(b[a + 3], a + 34))              # not-address: the lists' places

    def room(self, regs, mem):
        A, B, np = self.a, self.b, _np()
        A.load(mem, regs)
        B.load(mem, regs)
        was, sp, stop = B.picture(), regs[RSP], (P['room.row'], P['room.rowend'] + 5)
        ta, tb = A.run(stop, sp + 2), B.run(stop, sp + 2)
        if ta is None or tb is None or A.R[RPC] != B.R[RPC]:
            return self.fail('a row of the room does not end', (ta, tb))
        for r in MAIN:
            if A.R[r] != B.R[r] and r != 1:
                self.fail('register differs behind a row of the room', '%d: %02X %02X' % (r, A.R[r], B.R[r]))
        self.memory(sp)
        self.ends(ta, tb, sp)
        now, de = B.picture(), regs[4] << 8 | regs[5]
        row = ((de >> 11 & 3) << 3 | de >> 5 & 7) - 1 if hwaddr.SCREEN <= de < hwaddr.ATTR + 256 else -1       # not-address: a third
        if row < 0 and de >= hwaddr.ATTR:
            row = 23                                        # not-address: the last row
        z = np.zeros((192, 256), bool)
        if row >= 0:
            x = 8 * (de & 31)
            z[8 * row:8 * row + 8, x:x + 8 * mem[S('room.wide')]] = True
        self.c['rows of the room'] += 1
        self.c['... with dots on them'] += bool((was[z] != 0).any())
        if (now[z] != 0).any() or (now[~z] != was[~z]).any():
            self.fail('Layer 2 behind a row of the room', '%d, %d dots' % ((now[z] != 0).sum(), (now[~z] != was[~z]).sum()))

    def whole(self, mem):
        """The end of a pass: the view as the build shows it against the original's screen."""
        np, e, c = _np(), self.b.picture(), self.c
        z = (slice(VIEW[0], VIEW[1]), slice(VIEW[2], VIEW[3]))
        s, clean, e = lit(mem, hwaddr.SCREEN)[z], lit(mem, P['buffer.room'])[z], e[z]
        pal = self.patch.palette()
        see = np.array([p != TRANS for p in pal])[e]
        dark = np.where(see, np.array([p == BLACK for p in pal])[e], clean)
        off = dark != s
        there = np.zeros((192, 256), bool)
        count = mem[S('var.number') - 3] - 7                # not-address: the game counts from 7
        for i in range(max(0, count)):
            r = self.record(mem, P['records'] + REC * i)
            if r['kind'] and not r['hidden'] and r['moves']:
                y = 190 - r['y']
                there[max(0, y):max(0, y + r['h'] + 2), max(0, r['x'] - 1):r['x'] + r['w'] + 1] = True
        there = there[z]
        c['passes'] += 1
        c['view: outline over the room or a figure'] += int((off & (e & 15 == 3)).sum())
        c['view: rests the original leaves, here gone'] += int((off & ~there & ~see).sum())
        c['view: other dots'] += int((off & there & (e & 15 != 3)).sum())
        c['view: other dots at most'] = max(c['view: other dots at most'], int((off & there & (e & 15 != 3)).sum()))
        c['view: figure dots where no figure stands'] += int((see & ~there).sum())
        return off, there, see


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """-> (Counter, examples, states of windows for the unit cases, the Pair)"""
    from .simrun import play_rzx
    c, ex, states = collections.Counter(), collections.defaultdict(list), []
    inter = {a + k for a, _o, _n in patch.sites for k in (1, 2)}

    class H:
        frame, pair, last, then = 0, None, 0, None

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory

        def flat(h):
            m = getattr(h.mem, 'memory', None)              # a 128K's memory: the four banks in place
            return [b for k in m[:4] for b in k] if m else list(h.mem)

        def take(h):
            for what, info in h.pair.why:
                c[what + '!'] += 1
                if len(ex[what]) < 4:                       # not-address: examples kept
                    ex[what].append((h.frame, info))
            h.pair.why = []

        def on_desync(h, *a):
            c['the replay lost its track!'] += 1

        def on_frame(h, n):
            h.frame = n
            if progress and n % 1000 == 0:
                progress(n, c)

        def before(h, pc):
            if h.then and pc == h.then[0] and h.R[RSP] == h.then[1]:
                for r, v in zip(MAIN, h.then[2]):           # the replay goes on with the build's registers
                    h.R[r] = v
                h.then = None
            last, h.last = h.last, pc
            if pc in inter and not 0 < pc - last < 3 and last not in inter and last < P['interrupt.entry']:
                c['jump into a patched instruction!'] += 1
            if pc not in (P['window.own'], P['room.rowend'], P['pass.end']):
                return
            mem = h.flat()
            if h.pair is None:
                patch.make(mem.__getitem__)
                h.pair = Pair(patch, mem)
            if pc == P['window.own']:
                if collect and len(states) < collect and h.pair.c['windows'] % 23 == 1:     # not-address: a stride
                    banks = getattr(h.mem, 'banks', None)
                    states.append((list(h.R), mem, list(banks[3]) if banks else None))
                h.pair.window(h.R, mem)
                sp = h.R[RSP]
                h.then = (mem[sp] | mem[sp + 1] << 8, sp + 2, [h.pair.b.R[r] for r in MAIN])
            elif pc == P['room.rowend']:
                h.pair.room(h.R, mem)
            else:
                h.pair.whole(mem)
            h.take()

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop)
    if h.pair:
        c.update(h.pair.c)
    return c, dict(ex), states, h.pair
