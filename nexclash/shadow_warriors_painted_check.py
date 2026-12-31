"""The proof of "Painted scenery" (nexclash/shadow_warriors_painted.py): beside the replay of the original the hooks run on a model of the Next with the
picture pack on a model of its card. Every picture shown must be, dot for dot, the painted street at the game's own place with the painted figures on it in
the game's own order, worked out here from the paintings (picture()); the panel's digits and icons and the letters of the texts must say what the game's own
screen says at that moment, each text over the picture that belongs to it; nothing of the game's memory may change; each figure's time is the original's. Once
with the 2 MB of a Next and once with 1 MB."""
import collections

from . import hwaddr, nxb, rzx, shadow_warriors as G, shadow_warriors_check as ck, shadow_warriors_painted as pp

PAGE, S = G.PAGE, G.S
HOME = {0: 0xFF, 1: 0xFF, 4: 4, 5: 5, 6: 0, 7: 1}       # not-address: the slots the hooks and the reader change and what the game has there
PATH = 'C:/GAMES/SHADOW.NXB'
AF, IFF, CARRY = 0, 26, 1
STREET, PNT, ART = 34, pp.PAINT_PAGE, 20                         # not-address: the first page of the street
CHAR, BOXES, FONT = S('local.char.entry'), S('local.boxes.call'), 0xF9FF        # not-address: the game's letters, from the space on, 8 bytes each
DIGITS = [(3, c) for c in (*range(2, 7), *range(24, 29))]                       # not-address: the panel's cells: row, column
ICONS = [(5, c) for c in range(2, 6)] + [(7, c) for c in range(2, 6)]           # not-address
LETTERING = {2: 2, 4: 0, 5: 1, 6: 1, 7: 2}, {2: 0, 4: 0, 6: 1, 7: 1}            # by the ink; in the title's and the ending's texts
TEXTS = {'SHADOWWARRIORS': 0, 'M.TALBOT': 0, 'GETREADY': 1, 'GUARDIAN': 2, 'DEMON': 3, 'ROUNDCLEAR': 4, 'CONTINUE': 5, 'GAMEOVER': 6, 'YOU': 7}     # words of a text: its picture
TITLES = range(S('local.title.texts'), S('local.title.texts') + 0x77)           # not-address: a length


class Next(ck.Next):
    """The checker's Next with slots 4 to 7, Layer 2 and its palette, and a card"""

    def __init__(self, sim, patch, rom, card, big=True, **k):
        self.last_page = 223 if big else 95             # not-address: 2 MB or 1 MB
        self.copying = False                            # the game has begun to copy its picture to the screen
        self.card, self.files, self.calls, self.l2pal, self.l2on, self.l2clip, self.sprclip = card, {}, collections.Counter(), [0] * 256, 0, [], []
        self.panpal, self.list, self.list_at, self.list_on, self.aimed = [0] * 256, bytearray(2048), 0, None, None
        ck.Next.__init__(self, sim, patch, rom, **k)
        self.slots = dict(HOME)
        for p in list(range(16, 96)) + [HOME[s] for s in (4, 5, 6, 7)]:
            self.lib.setdefault(p, bytearray(b'\x55' * PAGE))        # not-address: what lies there
        for s, v in HOME.items():
            self.nr[0x50 + s] = v

    def slot_to(self, s, v):
        if self.slots[s] == v:
            return
        if v != 0xFF and v > 95:                        # not-address: memory that is there with 2 MB, or that is nowhere
            if v > self.last_page or v not in self.lib:
                self.lib[v] = bytearray((b'\x55' if v <= self.last_page else b'\xFF') * PAGE)
        m, old = self.sim.memory, self.slots[s]
        for q, p in self.slots.items():                 # a page in two slots is one memory
            if p == old != 0xFF and q != s:
                m[q * PAGE:(q + 1) * PAGE] = m[s * PAGE:(s + 1) * PAGE]
            if p == v != 0xFF and q != s:
                self.lib[v][:] = m[q * PAGE:(q + 1) * PAGE]
        if v != 0xFF and v in HOME.values() and HOME[s] != v:
            self.c['a page of the game in another slot!'] += 1
        ck.Next.slot_to(self, s, v)

    def nextreg(self, reg, v):
        if reg in (0x54, 0x56, 0x57):
            self.slot_to(reg - 0x50, v)
        elif reg == 0x43:
            self.aimed = self.now()
            if self.list_on is not None and self.half is None and not v & 4:
                self.c['the panel loses its colours!'] += 1
        elif reg in (0x40, 0x44):
            if self.aimed is None or self.copper_between(self.aimed, self.now()):       # its write to NEXTREG 0x43 turns this one to another palette
                self.c['a colour goes astray!'] += 1
                self.lines_astray = getattr(self, 'lines_astray', collections.Counter()); self.lines_astray[int(self.aimed // 228) % 311, self.line(), hex(self.R[24])] += 1
            if reg == 0x44 and self.half is not None and self.nr.get(0x43, 0) & 0x70 in (0x10, 0x50):
                (self.l2pal if self.nr[0x43] & 0x70 == 0x10 else self.panpal)[self.at] = self.half << 1 | v & 1
        elif reg == 0x60:
            if self.list_on is not None and 77 <= self.line() <= 81:
                self.c['the Copper reads what is being written!'] += 1
            self.list[self.list_at] = v
            self.list_at = self.list_at + 1 & 2047
        elif reg == 0x61:
            self.list_at = self.list_at & 0x700 | v
        elif reg == 0x62:
            self.list_at = self.list_at & 0xFF | (v & 7) << 8
            if v & 0xC0 != self.nr.get(0x62, 0) & 0xC0:
                self.list_on = self.now() if v & 0xC0 == 0xC0 else None
        elif reg == 0x1C:
            if v & 1:
                self.l2clip = []
            if v & 2:
                self.sprclip = []
        elif reg == 0x18:
            self.l2clip.append(v)
        elif reg == 0x19:
            self.sprclip.append(v)
        ck.Next.nextreg(self, reg, v)

    def write_port(self, regs, port, value, *x):
        if port == 0x123B:                              # not-address: Layer 2's port
            self.l2on = value & 2
            if value & 5:
                self.c['Layer 2 mapped!'] += 1
        ck.Next.write_port(self, regs, port, value, *x)

    def set_clock(self, t):
        self.real, self.t_last, self.aimed = float(t), self.R[ck.TT], None

    def copper_between(self, a, b):
        """Does the Copper turn to the street or back (beside lines 79 and 191) between two moments"""
        if self.list_on is None or a is None:
            return False
        f = 228 * 311
        return any((a - at) // f != (b - at) // f for at in (79 * 228 + 142, 191 * 228 + 142))

    def bands(self):
        """The Copper's list run through: {the line beside which it waits: the registers behind its moves}, Layer 2's window among them"""
        regs, clip, out, line = {}, [], {}, None
        for _twice in range(2):
            for i in range(0, 1024, 2):
                a, v = self.list[i], self.list[i + 1]
                if a & 0x80:
                    line = (a & 1) << 8 | v
                    if line == 511:
                        break
                    out[line] = None
                    continue
                if a == 0x1C and v & 1:
                    clip = []
                elif a == 0x18:
                    clip = clip + [v]
                elif a:
                    regs[a] = v
                out[line] = dict(regs, clip=tuple(clip))
        return out

    def layer2(self, r, xs, ys, pal):
        """The dots of Layer 2 at these columns and lines of 320 x 256 with the registers r"""
        np = ck._np()
        x, y = (np.asarray(xs) + (r[0x16] | (r[0x71] & 1) << 8)) % 320, (np.asarray(ys) + r[0x17]) & 255
        got = np.full((len(ys), len(xs)), -1, np.int32)
        for p in sorted(set((x // 32).tolist())):
            q = 2 * r[0x12] + p
            if q not in self.lib or q > self.last_page:
                self.c['Layer 2 shows memory that is not there!'] += 1
                continue
            at = np.flatnonzero(x // 32 == p)
            b = np.frombuffer(bytes(self.lib[q]), np.uint8).reshape(32, 256)
            got[:, at] = np.array(pal)[b[x[at] % 32][:, y]].T
        if (got >> 1 == 0xE3).any():
            self.c['a dot of Layer 2 in the see-through colour!'] += 1
        return got

    def panel(self):
        """The panel's 80 x 256 dots as Layer 2 shows them; None if it is not on show"""
        np, b = ck._np(), self.bands()
        if not self.l2on or self.list_on is None or set(b) != {63, 79, 191}:
            return None
        if self.nr.get(0x70) != 0x10 or any(b[k]['clip'] != (16, 143, 32, 111) or b[k][0x43] & 4 == 0 for k in (63, 191)) or b[79][0x43] & 4:
            self.c['the panel\'s window or colours are set otherwise!'] += 1
        xs = np.arange(32, 288)
        return np.concatenate([self.layer2(b[191], xs, np.arange(32, 96), self.panpal), self.layer2(b[63], xs, np.arange(96, 112), self.panpal)])

    def shows(self):
        """What Layer 2 shows beside the panel: 0 nothing, 'title' the whole screen, 'street', 'picture'"""
        if not self.l2on:
            return 0
        if self.list_on is None:
            if len(self.l2clip) != 4 or not self.l2clip[3]:
                return 0
            clip, kind = tuple(self.l2clip), 'title'
            if self.nr.get(0x43, 0) & 4 or self.nr.get(0x70) != 0x10:
                self.c['the title\'s colours are set otherwise!'] += 1
        else:
            clip = self.bands()[79]['clip']
            if not clip[3]:
                return 0
            kind = 'street' if clip == (24, 131, 112, 223) else 'picture'
        if clip != {'title': (16, 143, 32, 223), 'street': (24, 131, 112, 223), 'picture': (16, 143, 112, 223)}[kind]:
            self.c['Layer 2 has another window!'] += 1
        return kind

    def street_shown(self):
        return self.shows() == 'street'

    def backdrop(self):
        """The picture behind a text: the lines of the screen's 192 it has, its first line"""
        np, title = ck._np(), self.shows() == 'title'
        y = 0 if title else 80
        r = {k: self.nr.get(k, 0) for k in (0x12, 0x16, 0x71, 0x17)} if title else self.bands()[79]
        if self.nr.get(0x15, 0) & 0x1C:
            self.c['the letters lie behind the picture!'] += 1
        return self.layer2(r, np.arange(32, 288), np.arange(32 + y, 224), self.l2pal), y

    def esx(self):
        """A card call as NextZXOS answers it: the ROM in slots 0 and 1, the automap on, interrupts off"""
        if self.copying and (self.shows() != 'street' or any(self.l2pal[:pp.COLOURS])):
            self.c['the game\'s own picture is bare while the card is read!'] += 1
        R, m = self.sim.registers, self.sim.memory
        sp = R[ck.SP]
        ret = m[sp] | m[sp + 1] << 8
        fn, ix, a, bc = m[ret], R[8] << 8 | R[9], R[0], R[2] << 8 | R[3]
        R[ck.SP], R[ck.PC] = sp + 2, ret + 1
        if self.slots[0] != 0xFF or self.slots[1] != 0xFF or self.nr.get(0x8C, 0) & 0x80 or R[IFF] or ret < hwaddr.SCREEN:
            self.c['a card call that cannot work!'] += 1
        ok, self.calls[fn] = True, self.calls[fn] + 1
        if fn == 0x9A:                                  # not-address: F_OPEN
            name = bytes(m[ix:ix + 256]).split(b'\0')[0].decode()
            ok = name in self.card
            if ok:
                R[0] = 1 + len(self.files)
                self.files[R[0]] = [self.card[name], 0]
        elif fn == 0x9F:                                # not-address: F_SEEK
            self.files[a][1] = R[2] << 24 | R[3] << 16 | R[4] << 8 | R[5]
        elif fn == 0x9D:                                # not-address: F_READ
            f = self.files[a]
            part = f[0][f[1]:f[1] + bc]
            if ix < hwaddr.SCREEN or ix + bc > 0x10000:
                self.c['F_READ to a place a call cannot write!'] += 1
            m[ix:ix + len(part)] = part
            for q, p in self.slots.items():             # a page in two slots is one memory: what was read shows in the other one, too
                for o in {ix // PAGE, (ix + len(part) - 1) // PAGE} - {q} if part else ():
                    if p != 0xFF and self.slots.get(o) == p:
                        a, b = max(ix, o * PAGE), min(ix + len(part), (o + 1) * PAGE)
                        m[a + (q - o) * PAGE:b + (q - o) * PAGE] = m[a:b]
            f[1] += len(part)
            R[2], R[3] = len(part) >> 8, len(part) & 255
        elif fn == 0x9B:                                # not-address: F_CLOSE
            self.files.pop(a, None)
        else:
            self.c['card call %02X!' % fn] += 1
        R[1] = R[1] & 0xFE | (not ok)
        for i in (4, 5, 6, 7, 10, 11) + tuple(range(16, 24)):
            R[i] = R[i] * 7 + 0x5A + i & 255

    def picture(self):
        """The view's 112 x 216 dots, 9-bit colours: the sprites over Layer 2; -1 where neither shows anything"""
        np = ck._np()
        lay = self.layer()
        if not self.l2on:
            return lay
        b = self.bands()[79]
        if b['clip'] != (24, 131, 112, 223) or self.sprclip != [16, 231, 80, 191] or self.nr.get(0x15) != 1:
            self.c['Layer 2 or a window is set otherwise!'] += 1
        got = self.layer2(b, np.arange(48, 264), np.arange(112, 224), self.l2pal)
        return np.where(lay >= 0, lay, got)


def nine(c):
    b = pp.pair(tuple(c))
    return b[0] << 1 | b[1]


class Paintings:
    """What must be on show, from the paintings themselves: the street and the figures' own dots, nothing of the pack"""

    def __init__(self, paint):
        np = ck._np()
        self.figs, self.paint, self.streets, self.cache = pp.Figures(paint), paint, {}, {}
        self.of = {(r, last): self.figs.graphics(r, last) for r in range(pp.ROUNDS) for last in (False, True)}
        self.dots, self.font, self.art = {}, {}, pp.Panel(paint)
        self.pages = pp.Pages(paint) if pp.Pages.there(paint) else None
        self.pal, self.base = np.array([nine(c) for c in self.art.colours], np.int32), np.array([list(r) for r in self.art.rows])
        for e in self.of_all():
            self.dots[e['id']] = np.array([[int(c, 16) for c in r] for r in e['dots']], np.uint8)

    def panel(self, mem, cells, first=False):
        """The panel as the game's own screen says; cells: those of its digits that the game has printed since the panel is painted. -> the dots, words on
        what cannot be read"""
        np, odd = ck._np(), []
        if first:                                       # before the game's own first look at the energy: the picture as it comes
            return self.pal[np.array([list(r) for r in self.art.first])], odd
        out = self.base.copy()
        for row, col in cells:
            c = self.char(mem, row, col)
            c = {'O': '0'}.get(c, c)                        # the game's letter O is its 0
            if c is None or c not in '0123456789':
                odd.append((row, col, c))
                continue
            out[8 * row:8 * row + 8, 8 * col:8 * col + 8] = self.art.digits[int(c)]
        for k, (row, col) in enumerate(ICONS):
            lit = mem[hwaddr.ATTR + 32 * row + col] & 7 != 0
            out[8 * row:8 * row + 8, 8 * col:8 * col + 8] = self.art.icons[2 * (k // 4) + (not lit)]
        return self.pal[out], odd

    def page(self, n):
        np = ck._np()
        return np.array([nine(c) for c in self.pages.colours[n]], np.int32)[np.frombuffer(b''.join(self.pages.rows[n]), np.uint8).reshape(-1, 256)]

    def which(self, letters):
        """The picture that belongs to a text: by its words. None: no text, or none that has one"""
        said = ''.join(letters[k][1] for k in sorted(letters))
        got = {n for w, n in TEXTS.items() if w in said}
        return got.pop() if len(got) == 1 and self.pages else None if not got else -1

    def char(self, mem, row, col):
        if not self.font:
            self.font.update({bytes(mem[FONT + 8 * k + i] for i in range(8)): chr(32 + k) for k in range(1, 64)})
        a = hwaddr.SCREEN + (row & 0x18) * 256 + (row & 7) * 32 + col
        return self.font.get(bytes(mem[a + 256 * i] for i in range(8)))

    def score(self, mem, cells):
        """The best score on the title, as the panel would have it, at its place there"""
        said = [(k, self.char(mem, 3, 24 + k)) for k in range(5) if (3, 24 + k) in cells]             # not-address: the panel's cells
        return {(0, 27): (1, 'H'), (0, 28): (1, 'I'), **{(1, 27 + k): (1, {'O': '0'}.get(c, c)) for k, c in said}} if said else {}         # the game's letter O is its 0

    def text(self, mem, letters, title=None):
        """The letters that stand on the game's screen below the panel -> their dots in 256 x 320, -1 beside them. letters: {(row, column): (lettering, character)}"""
        np, odd = ck._np(), []
        out = np.full((256, 320), -1, np.int32)
        for row in range(10, 24):
            for col in range(32):
                if not mem[hwaddr.ATTR + 32 * row + col] & 0x7F:
                    continue
                c = self.char(mem, row, col)
                if c is None:
                    if any(mem[hwaddr.SCREEN + (row & 0x18) * 256 + (row & 7) * 32 + col + 256 * i] for i in range(8)):
                        odd.append((row, col))
                    continue
                if (row, col) not in letters:
                    odd.append((row, col, c))
                    continue
                of, said = letters[row, col]
                if c != said and {c, said} != {'0', 'O'}:       # the game's letter O is its 0
                    odd.append((row, col, c, said))
                if title is not None and row == 12:             # not-address: the game's name is in the picture
                    continue
                q = self.art.letters[of, said]
                out[32 + 8 * row:40 + 8 * row, 32 + 8 * col:40 + 8 * col] = [[nine(v) for v in r] for r in q]
        for (row, col), (of, c) in (title or {}).items():
            out[32 + 8 * row:40 + 8 * row, 32 + 8 * col:40 + 8 * col] = [[nine(v) for v in r] for r in self.art.letters[of, c]]
        return out, odd

    def of_all(self):
        return {e['id']: e for d in self.of.values() for e in d.values()}.values()

    def street(self, r):
        np = ck._np()
        if r not in self.streets:
            col, rows = pp.street(pp.street_file(self.paint, r))
            self.streets[r] = np.array([nine(c) for c in col], np.int32)[np.frombuffer(b''.join(rows), np.uint8).reshape(192, 2048)]
        return self.streets[r]

    def colours(self, name, r, s):
        k = name, r, s
        if k not in self.cache:
            self.cache[k] = ck._np().array([0] + [nine(c) for c in (self.figs.colours(name, r, s) + [(0, 0, 0)] * 15)[:15]], 'int32')
        return self.cache[k]

    def picture(self, r, last, col, row, drawn, width):
        """drawn: (graphic, table column, view row, colour byte); width: a graphic's cells"""
        out, lost = self.street(r)[8 * row:8 * row + 112, 8 * col:8 * col + 216].copy(), 0
        for g, x, y, b in drawn:
            e = self.of[r, last].get(g)
            if e is None:
                lost += 1
                continue
            s = b >> 4 & 7
            d, (ax, ay) = self.dots[e['id']], e['at']
            pal = self.colours(e['set'], r, s if s in self.figs.wanted(r, last, g) else None)
            if b & 15:
                d, ax = d[:, ::-1], 8 * width(g) - ax - d.shape[1]
            x0, y0 = 8 * (x - 10) + ax, 8 * y + ay
            a = max(0, y0), min(112, y0 + d.shape[0]), max(0, x0), min(216, x0 + d.shape[1])
            if a[0] >= a[1] or a[2] >= a[3]:
                continue
            q = d[a[0] - y0:a[1] - y0, a[2] - x0:a[3] - x0]
            v = out[a[0]:a[1], a[2]:a[3]]
            v[q > 0] = pal[q[q > 0]]
        return out, lost


class Checker(ck.Checker):
    def __init__(self, patch, pack, collect=0, big=True):
        ck.Checker.__init__(self, patch, collect)
        self.next = Next(self.sim, patch, self.rom, {PATH: pack}, big, t_line=228, lines=311)
        self.wait = patch.syms['pnt.hlib_pace_wait']
        page = self.next.lib[pp.PACK_PAGE]
        page[nxb.READER_PATH:nxb.READER_PATH + len(PATH) + 1] = PATH.encode() + b'\0'
        self.times = []                                 # (what, T at 28 MHz, sixteenths of a line asked for)
        self.gates = []                                 # (frame, character or 0, T)

    def clock(self, frame, t):
        """The beam where the recording has it: a frame's interrupt comes at line 248"""
        nx = self.next
        nx.set_clock(frame * ck.FRAME + t + 248 * 228)

    def var(self, name, n=1):
        a = self.patch.syms[name]
        return int.from_bytes(self.next.lib[PNT][a:a + n], 'little')

    def run(self, pc, regs, mem, stops, limit=60000000):
        m, sim, R, nx = self.mem, self.sim, self.sim.registers, self.next
        nx.real = nx.now()
        m[hwaddr.SCREEN:] = mem
        for i in range(26):
            R[i] = regs[i]
        R[PC], R[IFF], R[27] = pc, *(regs[IFF:28] if len(regs) > 27 else (0, 2))
        ops, n, wait, skip = sim.opcodes, 0, self.wait, getattr(self, 'skip', None)
        nx.t_last = R[ck.TT]
        while True:
            p = R[PC]
            if p == wait and self.skip_wait and nx.slots[0] == PNT:
                self.waits.append(R[6] << 8 | R[7])
                R[PC] = m[R[SP]] | m[R[SP] + 1] << 8
                R[SP] += 2
                continue
            if p == 8 and nx.nr.get(0x0A, 0) & 0x10 and nx.slots[0] == 0xFF:
                nx.esx()
                continue
            if skip and p == skip[0]:
                R[ck.TT] += skip[1]
                for i in range(12):
                    R[i] = 0x5A
                for i in range(16, 24):
                    R[i] = 0xA5
                R[PC] = m[R[SP]] | m[R[SP] + 1] << 8
                R[SP] += 2
                continue
            if p in stops and n:
                break
            ops[m[p]]()
            n += 1
            if n > limit:
                self.fail('a hook does not end', hex(pc), hex(R[PC]))
                break
        return R

    def midway(self, ram):
        """The reader's first job is to come in the middle of a game, not at its start: the panel's cells that it puts back are those of that moment"""
        y = self.patch.syms
        at, n, to = y['PANEL_ATTRS'] - hwaddr.SCREEN, y['PANEL_CELLS'], y['j_attrs'] - pp.PACK_BASE
        self.next.lib[pp.PACK_PAGE][to:to + n] = ram[at:at + n]

    def same(self, what, mem, sp):
        if self.next.slots != HOME:
            self.fail(what + ': a page is left in a slot', dict(self.next.slots))
        if self.next.nr[7]:
            self.fail(what + ': the speed is not given back', self.next.nr[7])
        now = self.mem[hwaddr.SCREEN:]
        if now != mem:
            bad = [a + hwaddr.SCREEN for a in range(len(mem)) if now[a] != mem[a] and not sp - 24 <= a + hwaddr.SCREEN < sp]
            if bad:
                self.fail(what + ': the game\'s memory changed', [hex(a) for a in bad[:6]])


PC, SP = ck.PC, ck.SP


def verify(patch, paint, pack, rzx_path, stop=None, first=0, progress=None, collect=0, real_waits=False, enough=False, big=True):
    """The whole of it over a recording. first: the frame from which the hooks run (from the round's load before it on). enough: nothing more behind the first
    fault. big: a Next with 2 MB, or with 1 MB. -> (Counter, examples)"""
    np = ck._np()
    k = Checker(patch, pack, collect, big)
    want_of, y, c, fr, call = Paintings(paint), patch.syms, k.c, [0], [None]
    sig = {ck.PLOT: G.T.expected('plotter.entry')[:3], ck.ROW: G.T.expected('local.copy.row')[:3], ck.KEYS: G.T.expected('keys.read')[:3],
           ck.PAUSE: G.T.expected('local.pause.call')[:3], ck.LOAD: G.T.expected('local.round.load')[:3],
           ck.UNPACK: G.T.expected('local.round.unpack')[:3], ck.UNPACKED: G.T.expected('local.round.unpack')[3:5] + b'\xed',
           S('local.view.fade'): G.T.expected('local.view.fade')[:3], CHAR: G.T.expected('local.char.entry')[:3], BOXES: G.T.expected('local.boxes.call')[:3]}
    cells, letters, moments = set(), {}, collections.defaultdict(list)
    k.moments, k.regs = moments, collections.Counter()

    title, early, best = [False], [False], [None]               # the title's picture is on show, or was the last one; there is no text of it yet; the best score

    def panel(mem, what):
        if title[0]:
            if k.next.list_on is not None:
                k.fail(what + ': the Copper runs on the title', fr[0])
            return
        got = k.next.panel()
        if got is None:
            return k.fail(what + ': no painted panel', fr[0])
        want, odd = want_of.panel(mem, cells, not (c['lives and energy'] or c['characters']))
        c['panels compared'] += 1
        if odd:
            k.fail('a digit of the game cannot be read', fr[0], odd[:3])
        if (got != want).any():
            ys, xs = np.nonzero(got != want)
            k.fail(what + ': the panel differs', fr[0], len(ys), (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())))
            verify.badpanel = got, want

    def dark(what):
        """Behind a fade or before a load: nothing there but the panel; the title stays, black, for the game's own panel lies below it"""
        if k.next.nr.get(0x15, 0) & 1 or k.next.shows() != ('title' if title[0] else 0) or title[0] and any(k.next.l2pal[:pp.COLOURS]):
            k.fail(what, fr[0], k.next.shows(), title[0])

    def backdrop(n, what):
        shows = k.next.shows()
        if shows != ('title' if n == 0 else 'picture' if n is not None else 0):
            return k.fail(what + ': the picture behind it', fr[0], n, shows)
        if n is not None:
            (got, y), want = k.next.backdrop(), want_of.page(n)
            c['pictures behind texts compared'] += 1
            c['picture ' + pp.PICTURES[n]] += 1
            if got.shape != want.shape or (got != want).any():
                k.fail(what + ': the picture behind it differs', fr[0], n, int((got != want).sum()) if got.shape == want.shape else got.shape)
                verify.badpage = got, want

    def text(mem, what):
        n = want_of.which(letters)
        title[0] = n == 0
        backdrop(n, what)
        want, odd = want_of.text(mem, letters, best[0] if n == 0 else None)
        got = k.next.area()
        c['texts compared'] += 1
        if odd:
            k.fail('a letter of the game cannot be read', fr[0], what, odd[:3])
        if (got != want).any() or k.next.sprclip != [0, 255, 0, 191]:
            ys, xs = np.nonzero(got != want)
            k.fail(what + ': the text differs', fr[0], len(ys), sorted(letters)[:4])
            verify.badtext = got, want
    def street(r, what, but=False):
        """The street in memory, a column after the other; but: on a Next with 1 MB a picture lies over its last 8 pages"""
        rows = np.frombuffer(b''.join(pp.street(pp.street_file(paint, r))[1]), np.uint8).reshape(192, 2048)
        n = 32 * (int(patch.syms['PG_PIC1']) - STREET if but else pp.PAGES)
        got = np.concatenate([np.frombuffer(bytes(k.next.lib[STREET + p]), np.uint8).reshape(32, 256)[:, :192] for p in range(pp.PAGES)])
        c['streets in memory compared'] += 1
        if (got[:n] != rows.T[:n]).any():
            k.fail(what + ': the street in memory differs', fr[0], r)
    k.on, k.late, k.drawn, k.states, load = first == 0, [], [], collections.defaultdict(list), [None]
    k.skip_wait = not real_waits
    k.pass_t, k.passes, k.lastrow = 0, [], 0

    def behind(name, ram, regs, ours, go):
        its, mem = ck.to(bytes(ram), list(regs), next(a for a, n in ck.HOOKS.items() if n == name), {go})
        ck.look(k.regs, name, mem, its, list(ours), go)

    def begin(ram):
        """The reader's first job in the middle of the game; the title's picture is on show"""
        k.midway(ram)
        title[0] = early[0] = want_of.pages is not None

    def on(pc, sim):
        m, r = sim.memory, sim.registers
        if bytes(m[pc + i] for i in range(3)) != sig[pc]:
            return
        if pc == ck.UNPACK:
            load[0] = r[0]
            call[0] = list(r), fr[0] * ck.FRAME + r[ck.TT]
            k.since = fr[0], r[ck.TT]
        if pc == ck.LOAD:
            k.on = k.on or fr[0] >= first - 3000
        if not k.on or pc == ck.UNPACK or enough and any(a.endswith('!') for a in (*c, *k.regs, *k.next.c)):
            return
        if (pc == CHAR or pc == BOXES) and load[0] is None:
            return
        chosen = ck.moment(moments, pc, m, r, fr[0])            # moments at which the registers behind the hook are compared, too
        if pc in (ck.KEYS, ck.PAUSE) or pc == ck.ROW and not chosen and r[9] != 0xE2 + 10:             # not-address: row 5
            return
        ram = bytearray(m[a] for a in range(hwaddr.SCREEN, 0x10000))
        k.clock(fr[0], r[ck.TT])
        if pc == ck.LOAD:
            R = k.run(y['t_load'], [v if i != SP else r[SP] - 2 for i, v in enumerate(r)], stopped(ram, r[SP] - 2, pc + 3), {pc + 3})
            k.same('load', ram, r[SP])
            if not letters:
                dark('the load leaves a picture on show')
            elif k.next.shows() not in (0, 'picture') or not k.next.nr.get(0x15, 0) & 1:
                k.fail('the load takes a text away', fr[0])
            if k.var('p_on'):
                k.fail('the load leaves the round on', fr[0])
            c['load'] += 1
            if chosen:
                behind('load', ram, r, R, pc + 3)
            return
        if pc == ck.UNPACKED:
            k.clock(*k.since)
            if not c['unpack']:
                begin(ram)
            took = k.unpack(call[0][0], ram)
            late = (took - (fr[0] * ck.FRAME + r[ck.TT] - call[0][1])) / 228
            k.late.append(round(late))
            if not k.var('p_on'):
                k.fail('a round without its pictures', fr[0], load[0])
            ck.look(k.regs, 'unpack', bytes(ram), list(r), k.left[:8] + list(r)[8:], pc)
            if letters:
                text(m, 'behind a load')
            elif early[0]:
                backdrop(0, 'the start')
            panel(m, 'behind a load')
            street(load[0] & 7, 'behind a load', bool(k.var('p_in')))
            return
        if load[0] is None:
            if not c['load at the start']:              # the recording begins behind the load
                load[0] = 0
                rg = list(r)
                rg[0] = 0
                begin(ram)
                k.unpack(rg, ram)
                c['load at the start'] += 1
                k.clock(fr[0], r[ck.TT])
        t0 = k.next.now()
        if pc in (CHAR, BOXES):
            sp, e = r[SP], pc + 3 if pc == CHAR else m[r[SP]] | m[r[SP] + 1] << 8
            row, col = m[S('local.char.column') + 1], m[S('local.char.column')]
            if pc == CHAR:
                if row < 10:
                    cells.add((row, col))
                elif r[0] != 32:
                    if not letters:                     # the title has it from its first letter on: a new game's 00000 before it fades is not for it
                        best[0] = want_of.score(m, cells)
                    letters[row, col] = LETTERING[(r[6] << 8 | r[7]) in TITLES][m[S('local.char.colour')] & 7], chr(r[0])
            R = k.run(y['t_char' if pc == CHAR else 't_box'], list(r), ram, {e})
            c['characters' if pc == CHAR else 'lives and energy'] += 1
            k.gates.append((fr[0], r[0] if pc == CHAR and row < 10 else 1 if pc == CHAR else 0, k.next.now() - t0))
            if pc == CHAR:
                want = [*r[:2], None, None, None, None, None, None, *r[8:12], sp - 6, None, *r[14:15], None, *r[16:24], e]
                want[ck.SP] = sp - 6
                for i, reg in enumerate((6, 2, 4)):
                    ram[sp - 2 - 2 * i - hwaddr.SCREEN:sp - 2 * i - hwaddr.SCREEN] = bytes((r[reg + 1], r[reg]))
            else:
                its, mem = ck.to(bytes(ram), list(r), pc, {e})
                want, ram = [None if i == 15 else v for i, v in enumerate(its[:25])], bytearray(mem)
                ram[ck.MUSIC - hwaddr.SCREEN] = m[ck.MUSIC]
            bad = [i for i, v in enumerate(want) if v is not None and v != R[i]]
            if bad or R[IFF] != r[IFF]:
                k.fail('characters and boxes: registers', fr[0], bad, R[IFF], r[IFF])
            k.same('characters and boxes', ram, sp - 6 if pc == CHAR else sp + 2)
            return
        if pc == S('local.view.fade'):
            sp = r[SP]
            shown, step = k.next.street_shown(), r[2] - 1
            if step == 7 and letters:
                text(m, 'a text')
                panel(m, 'a text')
            page = want_of.which(letters)
            R = k.run(y['t_fade'], [v if i != SP else sp - 2 for i, v in enumerate(r)], stopped(ram, sp - 2, pc + 3), {pc + 3})
            if chosen:
                behind('fade', ram, r, R, pc + 3)
            c['fade steps'] += 1
            c['of them, with the street on show'] += bool(shown)
            c['of them, with a text'] += bool(letters)
            if step and (shown or letters):
                faded(k, load[0], step, bool(letters), want_of.pages.colours[page] if letters and page is not None else None)
            elif early[0]:                                      # the recording begins with a title that the hooks have not seen printed
                backdrop(0, 'the start')
            else:
                dark('behind the fade a picture is on show')
            if not step:
                letters.clear()
                early[0] = False
            return
        if pc == ck.PLOT:
            k.drawn.append(ck.figure(ram, r))
            if collect and len(k.states[load[0]]) < collect and c['plot'] % 97 == 5:
                k.states[load[0]].append((bytes(ram), list(r)))
            ret = m[r[SP]] | m[r[SP] + 1] << 8
            R = k.run(y['t_plot'], r, ram, {ret, ck.PLOT + 4})
            if R[PC] == ck.PLOT + 4 or R[SP] != r[SP] + 2:
                k.fail('plot: the way out', fr[0], hex(R[PC]))
            k.same('plot', ram, r[SP])
            if chosen:
                behind('plot', ram, r, R, ret)
            c['plot'] += 1
            t = k.next.now() - t0
            if k.skip_wait:
                k.times.append((fr[0], t / 228 * 16, k.waits.pop()))
            return
        five, regs, sp = r[9] == 0xE2 + 10, list(r), r[SP] - 2                              # not-address: row 5: the one that shows the figures
        regs[SP] = sp
        if five:
            k.next.set_clock(256 * 228)                         # row 5 of the copy comes there on the machine
        t0, n, new, l0 = k.next.now(), k.var('p_n'), k.var('p_new'), k.next.line()
        k.next.copying = five
        R = k.run(y['t_row'], regs, stopped(ram, sp, pc + 6), {pc + 6})
        k.next.copying = False
        k.same('copy', ram, sp + 2)
        if chosen:
            behind('row', ram, r, R, pc + 6)
        if not five:
            return
        letters.clear()
        title[0] = early[0] = False
        if k.var('p_page'):
            k.fail('a text\'s picture is still there in play', fr[0])
        if not c['pictures compared'] or fr[0] - k.lastrow > 60:
            street(load[0] & 7, 'the first picture')
        k.lastrow = fr[0]
        k.most['sprites'], k.most['patterns'] = max(k.most['sprites'], n), max(k.most['patterns'], new)
        k.rows = getattr(k, 'rows', [])
        k.rows.append((k.next.now() - t0, n, new, fr[0]))
        if R[SP] != sp + 2 or R[8] << 8 | R[9] != ck.END or R[4] << 8 | R[5] != (m[ck.END] | m[ck.END + 1] << 8) or list(R[16:24]) != list(regs[16:24]):
            k.fail('copy: registers', fr[0])
        c['copy'] += 1
        if not (192 <= l0 and (k.next.line() >= 192 or k.next.line() < 78)):
            k.fail('copy: the picture changes under the beam', fr[0], l0, k.next.line())
        panel(m, 'a picture')
        got = k.next.picture()
        want, lost = want_of.picture(load[0] & 7, bool(load[0] & 0x80), m[S('local.view.column')], m[S('local.view.line')], k.drawn, lambda g: m[g])
        c['pictures compared'] += 1
        c['dots compared'] += got.size
        c['figures without a painting'] += lost
        bad = got != want
        if bad.any():
            ys, xs = np.nonzero(bad)
            k.fail('a picture differs from the paintings', fr[0], load[0], int(bad.sum()), (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())), len(k.drawn))
            verify.bad = got, want, list(k.drawn), fr[0]
        k.drawn = []

    def frame(_s):
        fr[0] += 1
        if progress and fr[0] % 5000 == 0:
            progress(fr[0], c, k.ex)
    n, err = rzx.trace(rzx_path, sig, on, stop=stop, on_frame_end=frame)
    c['frames'] = n
    k.regs.update(ck.exits(patch, moments, make=lambda q: Checker(q, pack, big=big), hooks={ck.KEYS: 'keys', ck.PAUSE: 'pause'}))
    c.update({'registers: ' + a: v for a, v in k.regs.items() if a.endswith('!') or a.endswith('exits')})
    if any(a.endswith('!') for a in k.regs):
        k.ex['registers'] = getattr(ck.exits, 'ex', '')
    if err:
        c['the replay lost its place!'] += 1
        k.ex['replay'] = err
    for a, v in k.next.c.items():
        if a.endswith('!') and 'shown pattern' not in a:
            c[a] += v
    c['most sprites'], c['most new patterns'], c['blocks without room'] = k.most['sprites'], k.most['patterns'], k.var('p_lost')
    k.ex['loads: lines later than the original'] = k.late
    verify.last = k
    return c, k.ex


def stopped(ram, sp, at):
    ram[sp - hwaddr.SCREEN:sp - 0x3FFE] = at.to_bytes(2, 'little')
    return ram


def faded(k, load, step, text, page=None):
    """The palettes at a step of the fade: every colour x step / 7, from the paintings' tables"""
    dim = lambda v: tuple(((v >> s & 7) * step + 3) // 7 for s in (6, 3, 0))     # noqa: E731
    t = k.next.lib[G.PAT_PAGE]
    what = [('street', t, pp.T_L2, pp.COLOURS, k.next.l2pal), ('figures', t, pp.T_SPR[bool(load & 0x80)], 256, k.next.colour)]
    if text:
        what = [('letters', k.next.lib[ART], pp.A_TPAL, 48, k.next.colour)]
        if page is not None:
            what.append(('picture', b''.join(bytes(pp.pair(q)) for q in page), 0, len(page), k.next.l2pal))
    for name, t, at, n, pal in what:
        want = [dim(t[at + 2 * i] << 1 | t[at + 2 * i + 1]) for i in range(n)]
        if [(v >> 6 & 7, v >> 3 & 7, v & 7) for v in pal[:n]] != want:
            k.fail('fade: the colours of the ' + name, step)


def cut_figures(patch, paint, pack, states):
    """Figures at every edge of the view and past it, both ways round, over the painted street: the game's own plotter cuts them, the hooks draw them; and more figures
    than there are sprites. states: {round's load: [(memory, registers at the plotter's site)]} -> Counter"""
    np, c, want_of = ck._np(), collections.Counter(), Paintings(paint)
    for load, some in sorted(states.items()):
        k = Checker(patch, pack)
        ram, regs = some[0]
        k.midway(ram)
        k.unpack([load, *regs[1:]], bytearray(ram))
        for ram, regs in ck.pick(some, 4):
            base, ix = ck.cleaned(ram, regs), regs[8] << 8 | regs[9]
            g = (regs[10] << 8 | regs[11]) - hwaddr.SCREEN
            w, h, tab = ram[g], ram[g + 1], ram[ix + 3 - hwaddr.SCREEN] & 15
            places = [(x, y) for x, y in ((9, 2), (10 - w // 2, 3), (11 - w, 0), (10 - w, 5), (36 - w // 2, 4), (35, 1), (20, -1), (21, 1 - h), (20, -h), (22, 13), (12, 13 - h)) if x >= 0 and x + w <= 47]
            for at in [[q] for q in places] + [places * 6]:                     # one figure; so many that the list of sprites is full
                drawn, m = [], bytearray(base)
                k.next.set_clock(20 * 228)
                for x, y in at:
                    a = ix - hwaddr.SCREEN
                    m[a], m[a + 1] = x & 255, y & 255
                    if tab:                                                     # a mirrored one's place comes from a table: its own offset taken off again
                        m[a], m[a + 1] = (x - ram[a + 6] + ram[a]) & 255, (y - ram[a + 7] + ram[a + 1]) & 255
                    its, drew = ck.original(m, regs)
                    drawn += drew
                    for site, _old, new in patch.sites:
                        if site == ck.PLOT:
                            m[site - hwaddr.SCREEN:site - hwaddr.SCREEN + len(new)] = new
                    ret = m[regs[SP] - hwaddr.SCREEN] | m[regs[SP] + 1 - hwaddr.SCREEN] << 8
                    if k.run(ck.ENTRY, list(regs), m, {ret})[PC] != ret:
                        c['a cut figure: the way out!'] += 1
                sp, r = ck.S('local.play.stack') + 5 * 74 - 2, list(regs)
                r[SP], r[8], r[9] = sp, 0xC8, 0xEC
                k.next.set_clock(256 * 228)
                k.run(patch.syms['t_row'], r, stopped(m, sp, ck.STOP), {ck.STOP})
                got = k.next.picture()
                view = lambda name: base[S(name) - hwaddr.SCREEN]                      # noqa: E731
                want, _lost = want_of.picture(load & 7, bool(load & 0x80), view('local.view.column'), view('local.view.line'), drawn, lambda q: base[q - hwaddr.SCREEN])
                c['figures at the edges' if len(at) == 1 else 'more figures than fit'] += 1
                c['mirrored ones of them'] += bool(tab)
                if len(at) == 1 and (got != want).any():
                    c['a cut figure differs from the paintings!'] += 1
                    cut_figures.ex = hex(load), hex(g + hwaddr.SCREEN), at, w, h, bool(tab), int((got != want).sum())
                if len(at) > 1 and sum(q[3] & 0x80 > 0 for q in k.next.attrs) > 128:
                    c['more sprites than there are!'] += 1
        for a, v in list(k.c.items()) + list(k.next.c.items()):
            if a.endswith('!') and 'shown pattern' not in a:
                c[a] += v
    return c


def start(patch, pack, ram, regs):
    """The first job of all: the start has the cells of the game's own panel black, and they are back behind it, with the title on show or, with no pack on the
    card, with nothing of ours -> [faults]"""
    bad, y = [], patch.syms
    at, n, to = y['PANEL_ATTRS'], y['PANEL_CELLS'], y['j_attrs'] - pp.PACK_BASE
    cells = bytes(i * 7 + 1 & 0x7F for i in range(n))
    for what, there, shows in ('with the pack', True, 'title'), ('without it', False, 0):
        k, m = Checker(patch, pack), bytearray(ram)
        if not there:
            k.next.card.clear()
        k.next.lib[pp.PACK_PAGE][to:to + n], m[at - hwaddr.SCREEN:at - hwaddr.SCREEN + n] = cells, bytes(n)
        k.same = lambda *a: None                        # the cells change here
        k.unpack([0, *regs[1:]], m)
        if bytes(k.mem[at:at + n]) != cells or k.next.shows() != shows or bool(k.next.l2on) != there:
            bad.append('the start ' + what)
    return bad


def negative_patches():
    """Planted faults, each to be caught in the recording's first part: name -> patch"""
    p = G.Patch(scenery=True)
    y, page = p.syms, p.extra_banks[pp.PACK_BANK][G.PAGE:]

    def poke(find, new, at=0):
        find = bytes.fromhex(find)
        if page.count(find) != 1:
            raise ValueError('a planted fault has %d places: %s' % (page.count(find), find.hex()))
        return G.Patch(scenery=True, paint_poke={('pk_show', page.index(find) + at - y['pk_show']): bytes.fromhex(new)})
    var = lambda name: y[name].to_bytes(2, 'little').hex()       # noqa: E731
    return {'a text over another picture': poke('0f4702', '03', 2),
            'a picture in half its colours': poke('ed9140003e1c', '0e', 5),
            'the title keeps the whole screen': poke('3a%sb7c8' % var('p_full'), 'c9', 4),
            'the title does not go black': poke('06e0ed914400ed91440010', '10', 1),
            '1 MB: the street is not read again': poke('3a%sb7c8cd' % var('p_in'), 'c9', 4),
            '1 MB: the view is bare while the street is read': poke('3a%sb7c8cd' % var('p_in'), '210000', 5),
            'a digit stays as it was': poke('be280b', '18', 1),
            'an icon is lit that is not': poke('cb11380114', '00', 4),
            'a text in the other lettering': poke('0000020000010102', '01', 4),
            'the street is another place\'s': poke('c611ed9161', '12', 1),
            'the last step of the fade leaves the letters': poke('ed911500cd', '01', 3),
            'sprites of the picture before stay': poke('9228', 'c9', 0),
            'a character loses its code': G.Patch(scenery=True, poke={('t_char', 3): b'\xc5', ('t_char', 9): b'\xc1'})}


def negatives(paint, pack, rzx_path, say):
    out = {}
    for name, p in negative_patches().items():
        c, _ex = verify(p, paint, pack, rzx_path, stop=900, enough=True, big=not name.startswith('1 MB'))
        bad = sorted(a for a in c if a.endswith('!') and 'never looked at' not in a)         # it stops at the first fault, before every hook has run
        say('Negative  : %s -> %s' % (name, 'caught (%s)' % bad[0][:-1] if bad else 'MISSED'))
        out[name] = bool(bad)
    return out
