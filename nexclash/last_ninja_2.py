"""Last Ninja 2 (System 3 1988, 128K snapshot): ninja, guards and weapons as solid hardware sprites, all levels from memory.
Facts and design: games/last_ninja_2.md; hooks: asm/last_ninja_2_hooks.asm; the game's places: docs/sites/last_ninja_2.json (level 1)
and the levels' tables in docs/profiles/last_ninja_2.json (no game address stands in this module).

The levels are programs of their own with one engine at other addresses. Each level's 37,778 tape bytes lie in Next pages; the ROM's tape
routine is answered from them, and the hooks and the level's table are put in as it is loaded. A level without a table yet plays in the
original's look. The pictures (4 bits a dot: 3 body, 2 what the picture's own mask clears, 4 outline, the others free for painting) are made at
start-up from the level blocks (startpics); a figure is put together from its parts by the hooks at every copy.

Verify (nexclash/last_ninja_2_check.py): original and build play the recording side by side, each on its own; registers and memory are
compared at every patched place, the shown window dot by dot at every copy.

Last Ninja Remix (48K, nexclash/last_ninja_remix.py) is played by the same engine with its own levels: see Game.
"""
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, scenerypaint, sitetable, startpics, tailplace, tapeset

GAME = 'last_ninja_2'

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
ALT_PAGE, HOOK_PAGE, IDX_PAGE, TAB_PAGE = 24, 26, 27, 28        # not-address: Next pages (the asm's)
TAPE_PAGE, PIC_PAGE = 34, 64    # not-address: level blocks, five pages each; the pictures
START, LENGTH = 0x5E00, 37778   # not-address: where a level block goes, its bytes
TAIL_ROM, REGS_ROM = 0x3C98, 0x3CCD     # not-address: the start-up tail (53 bytes) and its registers (20): zeros of the 128K's ROM 1
KEYPAD = 0x386E                 # not-address: from here to those zeros the 128K's ROM 1 has its keypad code; empty in the 48K's ROM
ROM_LOAD = 0x0556               # not-address: the ROM's tape routine
BODY, INSIDE, OUTLINE = 3, 2, 4         # entries of a kind's sixteen; body holds the bit of inside: a dot read from the ink, the mask or
                                        # both is its entry at once, the start-up needs no pass that maps bits to entries
SETS = [['505bf33336a3ddf237be23898fa70698']]           # the accepted tapes (MD5)
BLACK, WHITE, RED, MAGENTA, YELLOW, BLUE, GREEN, CYAN = 0x00, 0xB6, 0xA0, 0xA2, 0xB4, 0x02, 0x14, 0x16        # not-address: RGB332
# the sprites' sixteen blocks of colours, one a sort of figure: its body. What the mask clears and the outline are the paper's white.
# "item" is the motorcyclist of level 2, "crate" the helicopter, "effect" the spray of level 6; every sort was seen drawn: change a colour here, nothing else hangs on it
SORTS = {'ninja': BLACK, 'guard': RED, 'boss': MAGENTA, 'juggler': MAGENTA, 'boat': YELLOW, 'swarm': BLACK, 'weapon': BLACK, 'item': BLUE,
         'bat': MAGENTA, 'crocodile': GREEN, 'cart': YELLOW, 'panther': BLACK, 'crate': BLUE, 'effect': CYAN}
# the record's kind (its low four bits) -> the sort, and where a level gives a number its own meaning
KINDS = {0: 'ninja', 1: 'guard', 2: 'boss', 3: 'guard', 4: 'juggler', 5: 'boat', 6: 'item', 7: 'cart', 8: 'bat', 9: 'swarm',
         10: 'crocodile', 11: 'panther', 12: 'crate', 14: 'weapon', 15: 'effect'}
OWN_KINDS = {3: {4: 'bat', 5: 'bat', 9: 'bat'}}
BARE = ('swarm',)               # loose dots: no outline
FREE = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x03, 0xE0, 0x1C, 0xFF)        # not-address: colours of the entries for painting
# note: the asm's line for each site: (site, bytes replaced, where the game goes on: None = behind the site, 'call' = the CALL's own place)
SITES = (('note_or', 't_or', 3), ('note_mask', 't_mask', 4), ('piece', 't_piece', 3), ('begin', 't_begin', 3), ('clear', 't_clear', 3),
         ('text', 't_text', 3), ('copies', 't_copy', 3), ('waits', 't_wait', 3), ('dissolve', 't_dis', 3), ('lives', 't_lives', 3))
CMP = hooklib.CMP_R             # all registers but T, MEMPTR; R too


class Game:
    """What a game played by this engine has of its own. Last Ninja Remix is the same program for the 48K with its places moved and one level less.
    titles: the five letters behind the entry of each level block, in playing order; sets: the accepted tapes; profile: a file of
    docs/profiles whose `levels` are the game's, with the hooks and the 36 changes of this engine's own"""

    def __init__(self, name, title, titles, sets, machine='128K', turn_t=5165, copy_t=62080):          # not-address: T-states of the game
        """turn_t, copy_t: T of a turn of the game's wait and of its copy to the screen on the machine it was made for, the ULA's waits
        counted (both loops run at 0x4000-0x7FFF or write the screen): what the build gives back in their place"""
        self.name, self.title, self.titles, self.sets, self.machine = name, title, titles, sets, machine
        self.turn_t, self.copy_t = turn_t, copy_t
        self.table = sitetable.load(name)
        self.entry, self.levels = self.table.site('local.start'), len(titles)
        self.tape_banks = (5 * self.levels + 1) // 2
        self.colours = 'docs/profiles/%s_colours.json' % name
        self.is128 = machine == '128K'
        self.t_line, self.lines = (228, 311) if self.is128 else (224, 312)              # not-address: T of a video line, lines a frame

    def budget(self, turn_t=None, copy_t=None):
        """The hooks' `budget`: for 228 and 224 T a line, lines a turn in 256ths and minus the lines of a copy"""
        return b''.join(round((turn_t or self.turn_t) * 256 / t).to_bytes(2, 'little') +
                        (-round((copy_t or self.copy_t) / t) & 0xFFFF).to_bytes(2, 'little') for t in (228, 224))           # not-address: T of a line

    def profile(self):
        own = enginekit.load_profile(self.name)
        return own if self.name == GAME else dict(enginekit.load_profile(GAME), levels=own['levels'])

    def bring_rom(self, patch, page):
        """The machine's own ROM whole as alternate ROM, with the start-up's registers in bytes it leaves empty"""
        if self.is128:
            tailplace.bring_rom128(patch, page, REGS_ROM)
            return
        from . import z80tonex as zt
        rom = zt.rom48()
        patch.page, patch.altrom_low = rom[PAGE:], (page + 1, rom[:PAGE])
        patch.slot1, patch.altrom = (page, REGS_ROM), (PAGE, RAM)
        patch.extra_banks = dict(patch.extra_banks)
        patch.extra_banks[page // 2] = patch.page + patch.altrom_low[1]

    def level_at(self, mem, base=0):
        """Which level's block stands in the memory (mem[0] = address base); None: none of them"""
        at = self.entry + 3 - base
        name = bytes(mem[at:at + 5])
        return self.titles.index(name) + 1 if name in self.titles else None


LN2 = Game(GAME, 'Last Ninja 2', [b'LOAD%d' % n for n in range(1, 7)], SETS)


def load_profile():
    return LN2.profile()


def is_last_ninja_2(snap):
    return LN2.table.accepts(snap)


def num(v):
    return [num(x) for x in v] if isinstance(v, list) else int(v, 16) if isinstance(v, str) else v


class Level:
    """One level: its tape block, its table (None: not designed yet)"""

    def __init__(self, n, block, prof):
        self.n, self.block = n, block
        tab = prof['levels'].get(str(n))
        self.at = {k: num(v) for k, v in tab.items() if k not in ('pictures', 'swaps')} if tab else None
        self.swaps = [(num(a), bytes.fromhex(old), bytes.fromhex(new)) for a, old, new in tab.get('swaps', [])] if tab else []      # the loader's
        self.pictures = [(num(a), w, h, planes, kind) for a, w, h, planes, kind in tab['pictures']] if tab else []
        ch = prof['changes']
        self.changes = [self.at['note_or'] + d for d in ch['ink']] + [self.at['note_mask'] + d for d in ch['mask']] if tab else []

    def get(self, a, n=1):
        return self.block[a - START:a - START + n]

    def word(self, a):
        return int.from_bytes(self.get(a, 2), 'little')

    def sites(self, syms):
        """[(address, the game's bytes, the build's)]"""
        out = []
        for name, sym, n in SITES if self.at else ():
            for a in self.at[name] if isinstance(self.at[name], list) else [self.at[name]]:
                out.append((a, self.get(a, n), (b'\xcd' + syms[sym].to_bytes(2, 'little')).ljust(n, b'\0')))
        return out + self.swaps + [(a, self.get(a), bytes([self.get(a)[0] ^ 8])) for a in self.changes]

    def table(self):
        """The asm's lv: has, pictures, words"""
        if not self.at:
            return bytes(2)
        q = self.at
        called = lambda k: self.word(q[k][0] + 1 if isinstance(q[k], list) else q[k] + 1)         # noqa: E731
        words = (called('note_or'), called('piece'), called('begin'), called('text'), called('copies'), called('lives'), q['sps'], q['cell'],
                 self.word(called('piece') + 4), q['note_or'], q['note_mask'], q['dissolve'] + 4)
        return bytes((1, len(self.pictures))) + b''.join(w.to_bytes(2, 'little') for w in words) + self.sorts()

    def sorts(self):
        """By the record's kind: the number of its block of colours"""
        names, own = list(SORTS), {**KINDS, **OWN_KINDS.get(self.n, {})}
        return bytes(names.index(own.get(k, 'ninja')) for k in range(16))

    def patch_list(self, syms):
        """For the hooks page's level table: the sites as address, count, bytes; the 36 changes are the asm's"""
        out = b''
        for a, _old, new in self.sites(syms):
            if len(new) > 1:
                out += a.to_bytes(2, 'little') + bytes([len(new)]) + new
        return out + bytes(2)


def dots(level, pic):
    """A picture's (ink, body) as sets of (x, y), as it lies when it is not turned"""
    a, w, h, planes, _kind = pic
    data, turned = level.get(a, w * h * planes), level.get(a - 2)[0] & 0x80
    ink, body = set(), set()
    for y in range(h):
        for b in range(w):
            i, m = data[(y * w + b) * planes], data[(y * w + b) * planes + 1] if planes == 2 else 0
            for k in range(8):
                x = 8 * b + k
                x = 8 * w - 1 - x if turned else x
                if i >> 7 - k & 1:
                    ink.add((x, y))
                if (i | m) >> 7 - k & 1:
                    body.add((x, y))
    return ink, body


def spots(w, h):
    """Corners of a picture's 16 x 16 patterns: strips from left to right, each from the top"""
    return [(x, y) for x in range(0, 8 * w + 4, 16) for y in range(0, h + 2, 16)]


def look(level, pic, outline=True, cmap=None):
    """{(x, y) of the box: entry}: the picture two dots from the left, one from the top, with its outline"""
    ink, body = dots(level, pic)
    out = {(x + 2, y + 1): BODY if (x, y) in ink else INSIDE for x, y in body}
    for (n, a, y, b), v in (cmap or {}).items():
        if n == level.n and a == pic[0]:
            for i in range(8):
                p = 8 * b + i + 2, y + 1
                if p in out and v[i]:
                    out[p] = v[i]
    if outline and pic[4] not in BARE:
        for x, y in body:
            for p in ((x + 3, y + 1), (x + 1, y + 1), (x + 2, y + 2), (x + 2, y)):
                if (p[0] - 2, p[1] - 1) not in body:
                    out[p] = OUTLINE
    return out


def pattern(box, x, y):
    return bytes(box.get((x + c, y + r), 0) << 4 | box.get((x + c + 1, y + r), 0) for r in range(16) for c in range(0, 16, 2))


class Art:
    """The pictures of every level as patterns; equal ones are kept once. where: {(level, address): (page, place in it)}"""

    def __init__(self, levels, outline=True, cmap=None):
        self.where, self.pages, self.made, self.count = {}, [], [], 0
        have = {}
        for lv in levels:
            for pic in lv.pictures:
                box = look(lv, pic, outline, cmap)
                data = b''.join(pattern(box, x, y) for x, y in spots(pic[1], pic[2]))
                self.count += 1
                if data not in have:
                    if not self.pages or len(self.pages[-1]) + len(data) > PAGE:
                        self.pages.append(bytearray())
                    have[data] = PIC_PAGE + len(self.pages) - 1, len(self.pages[-1])
                    self.pages[-1] += data
                    self.made.append((lv, pic, have[data]))
                self.where[lv.n, pic[0]] = have[data]

    def banks(self):
        pages = [bytes(p).ljust(PAGE, b'\0') for p in self.pages]
        pages += [bytes(PAGE)] * (len(pages) & 1)
        return {PIC_PAGE // 2 + i // 2: pages[i] + pages[i + 1] for i in range(0, len(pages), 2)}


def recipe(art, outline=True, cmap=None):
    """The same patterns as steps for the start-up (startpics.py), from the level blocks in their pages"""
    r = startpics.Recipe()
    for lv, (a, w, h, planes, kind), (page, off) in art.made:
        turned = bool(lv.get(a - 2)[0] & 0x80)
        r.mark()                                # a page of the recipe may end here
        r.size(8 * w + 4, h + 2)                # what a cut reaches behind it is empty
        at, wide = TAPE_PAGE // 2 * RAM + (lv.n - 1) * 5 * PAGE + a - START, w * planes

        def read(bits, first, y, b, wide_, lines):
            r.read(bits, divmod(first + y * wide + b * planes, RAM), wide_, lines, byte=planes, line=wide,
                   x=2 + 8 * ((w - b - wide_) if turned else b), y=1 + y, turn='X' if turned else '')
        for plane, bits in ((0, BODY), (1, INSIDE))[:planes]:
            first = at + plane
            if (at // RAM) == (at + wide * h - 1) // RAM:
                read(bits, first, 0, 0, w, h)
            else:                               # over the end of a bank: line by line, byte by byte
                for y in range(h):
                    for b in range(w):
                        read(bits, first, y, b, 1, 1)
        if outline and kind not in BARE:
            r.near(BODY & INSIDE, BODY | INSIDE, OUTLINE)
        body = dots(lv, (a, w, h, planes, kind))[1]     # the ring's dots are no dots of the picture: a map never paints them
        rows = [(2 + 8 * b, 1 + y, [v[i] if (8 * b + i, y) in body else 0 for i in range(8)])
                for (n, q, y, b), v in (cmap or {}).items() if n == lv.n and q == a and any(v)]
        if rows:
            r.paint(rows)
        r.dest(page // 2, PAGE * (page & 1) + off)
        r.cut(spots(w, h))
    return r


def palettes():
    """The sprites' 256 colours: sixteen a kind"""
    bodies = list(SORTS.values())
    return b''.join(bytes((0, FREE[0], WHITE, body, WHITE)) + bytes(FREE[1:]) for body in bodies + [BLACK] * (16 - len(bodies)))


def merge_tables():
    """The asm's tables: which half bytes are solid, which hold anything, four covered dots as two bytes to keep"""
    half = lambda v, test: (0xF0 if test(v >> 4) else 0) | (0x0F if test(v & 15) else 0)          # noqa: E731
    solid = bytes(half(v, lambda x: x not in (0, OUTLINE)) for v in range(256))
    some = bytes(half(v, bool) for v in range(256))
    wide = bytes(sum((0 if n >> 3 - k & 1 else 0xF0 >> 4 * (k & 1)) for k in (i, i + 1)) for n in range(16) for i in (0, 2))
    return {'solid': solid, 'some': some, 'wide': wide}


def steps(places, base):
    """Distances from one place to the next, for the asm's toggle"""
    out, at = bytearray(), base
    for a in sorted(places):
        out.append(a - at)
        at = a
    return bytes(out) + b'\0'


def blocks(paths, game=LN2):
    """The level blocks of a tape -> ([headers], [blocks])"""
    ts, _which = tapeset.load(paths, game.sets)
    return pick(ts, game)


def pick(ts, game=LN2):
    data = [b for file in ts.blocks for b in file]
    heads = [bytes(b[1:18]) for b, c in zip(data, data[1:]) if len(b) == 19 and len(c) == LENGTH + 2]
    parts = [bytes(b[1:-1]) for b in data if len(b) == LENGTH + 2]
    names, n = [bytes(b[game.entry + 3 - START:][:5]) for b in parts], game.levels
    if names[:n] != game.titles or len(heads) != len(parts):
        raise ValueError('the tape does not hold the level blocks: %s' % names)
    return heads[:n], parts[:n]


class Patch:
    uses_printer_buffer = False
    keep_printer_buffer = True
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside the game's memory
    tail_in_rom = TAIL_ROM              # no byte of the game's memory is spare: every picture, table and level byte is read somewhere

    def __init__(self, tape, prof=None, cmap=None, poke=None, outline=True, drop=(), old=(), game=LN2):
        """tape: (headers, blocks). poke: {label or (label, offset): bytes}, drop: site names left out, old: changes left out (planted faults)"""
        self.game, self.name = game, '%s figures -> hardware sprites; the levels served from memory' % game.title
        self.prof, self.cmap, self.poke, self.outline = prof or game.profile(), cmap or {}, dict(poke or {}), outline
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.code, self.setup = (bytes.fromhex(h[k]) for k in ('rom', 'code', 'setup'))
        self.heads, self.levels = tape[0], [Level(n + 1, b, self.prof) for n, b in enumerate(tape[1])]
        self.extra_banks, self.art, self.start_pictures = {}, None, None
        game.bring_rom(self, ALT_PAGE)
        y, low, high = self.syms, bytearray(self.altrom_low[1]), bytearray(self.page)
        at = y['ROM_ORG'] - PAGE
        spare = high[(TAIL_ROM if game.is128 else KEYPAD) - PAGE:REGS_ROM - PAGE + 20]                          # not-address: registers
        if not KEYPAD <= y['ROM_ORG'] <= TAIL_ROM - len(self.rom_code) or any(v != (0 if game.is128 else 0xFF) for v in spare):
            raise ValueError('the hooks\' or the start-up\'s place in the machine\'s ROM is not as expected')
        high[at:at + len(self.rom_code)] = self.rom_code
        low[ROM_LOAD:ROM_LOAD + 4] = bytes((0xED, 0x91, 0x50, HOOK_PAGE))         # not-address: NEXTREG 0x50: the hooks' page goes on
        self.page, self.altrom_low = bytes(high), (ALT_PAGE + 1, bytes(low))
        self.drop, self.old = drop, old
        self.stand_at(1)

    def stand_at(self, n):
        """The level the start state stands in: 1 for a player's build; the checks start in every level"""
        self.level = self.levels[n - 1]
        skip = {a for name in self.drop for a in (lambda v: v if isinstance(v, list) else [v])(self.level.at[name])} | set(self.old)
        self.sites = [s for s in self.level.sites(self.syms) if s[0] not in skip]

    def set_art(self):
        y = self.syms
        self.art = Art(self.levels, self.outline, self.cmap)
        page = bytearray(self.code).ljust(PAGE, b'\0')

        def put(name, data):
            at = y[name] if isinstance(name, str) else y[name[0]] + name[1]
            page[at:at + len(data)] = data
        first = self.levels[0]
        n = len(self.prof['changes']['ink'])
        tables = dict(merge_tables(), off_ink=steps(first.changes[:n], first.at['note_or']), off_msk=steps(first.changes[n:], first.at['note_mask']),
                      headers=b''.join(self.heads), v_level=bytes([self.level.n]),
                      t_next=bytes([self.level.n % self.game.levels + 1]),
                      budget=self.game.budget())
        put(('tape.p_last', 1), bytes([self.game.levels + 1]))
        for name, data in list(tables.items()) + list(self.poke.items()):
            put(name, data)
        index, tabs = bytearray(6 * 0x800), bytearray()                # not-address: 2K a level
        for lv in self.levels:
            rows = b''.join(a.to_bytes(2, 'little') + bytes((w, h, planes)) + bytes([self.art.where[lv.n, a][0]])
                            + (PAGE + self.art.where[lv.n, a][1]).to_bytes(2, 'little') for a, w, h, planes, _k in lv.pictures)
            if len(lv.pictures) > 255:
                raise ValueError('level %d: %d pictures' % (lv.n, len(lv.pictures)))
            index[(lv.n - 1) * 0x800:(lv.n - 1) * 0x800 + len(rows)] = rows
            tab = lv.table().ljust(y['LVLEN'], b'\0') + lv.patch_list(y)
            tabs += tab.ljust(256, b'\0')
        rest = bytes(index[PAGE:]) + bytes(tabs)
        tape = b''.join(lv.block.ljust(5 * PAGE, b'\0') for lv in self.levels).ljust(self.game.tape_banks * RAM, b'\0')
        self.banks = {ALT_PAGE // 2: self.page + self.altrom_low[1], HOOK_PAGE // 2: bytes(page) + bytes(index[:PAGE]),
                      TAB_PAGE // 2: rest.ljust(RAM, b'\0')}
        self.banks.update({TAPE_PAGE // 2 + i // RAM: tape[i:i + RAM] for i in range(0, len(tape), RAM)})
        setup = bytearray(self.setup)
        at = y['colours'] - y['SETUP_ORG']
        setup[at:at + 256] = palettes()
        self.stub_extra = bytes(setup)

    def tape_loader(self, ram):
        """A file made from a tape with its own fast loader reads the next level from the tape itself, and waits for a key first. Where level 1's
        snapshot differs from the accepted tapes' block in the loader, the tapes' bytes are taken: it then loads through the ROM's routine.
        ram: 0x4000 up, as the start state holds it"""
        for a, size in num(self.prof['levels']['1'].get('loader', [])) if self.level.n == 1 else []:
            ram[a - RAM:a - RAM + size] = self.level.get(a, size)

    def apply(self, snap):
        game = self.game
        if bool(snap.is128) != game.is128 or game.is128 and (not snap.port7ffd & 0x10 or snap.port7ffd & 7):
            raise ValueError('%s patch expects the %s' % (game.title, '128K snapshot with ROM 1 and bank 0 paged' if game.is128 else '48K snapshot'))
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                     # the converter's snapshot has no machine field: the table reads this
            machine = game.machine
            memory = bytes(RAM) + bytes(ram)
        n = game.level_at(ram, RAM)
        bad = game.table.check(View) if n in (None, 1) else []
        if bad or not self.levels[n - 1].at:
            raise ValueError('not the %s dump: %s' % (game.title, bad[:1] or 'a level without a table'))
        self.stand_at(n)
        self.set_art()
        self.tape_loader(ram)
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.extra_banks = dict(self.banks)
        self.extra_banks.update(self.art.banks())
        self.start_pictures = recipe(self.art, self.outline, self.cmap)


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

def recolour_entry(game):
    """colours: a painted colour map; none yet: the colours above"""
    return {'game': game.name, 'output': 'sprites', 'colours': game.colours, 'clear': False,
            'roles': dict(banks=tuple(range(PIC_PAGE // 2, PIC_PAGE // 2 + 8)), count=1024, body=BODY, inside=INSIDE, outline=OUTLINE, bare=()),    # not-address
            'note': 'key = level.picture address:line,byte of the picture; eight values 1-15, 0 = the default'}


COLOURS = LN2.colours
RECOLOUR = recolour_entry(LN2)
scenery_map = scenerypaint.ula_map


def map_key(k):
    a, at = k.split(':')
    n, a = a.split('.')
    y, b = at.split(',')
    return int(n), int(a, 16), int(y), int(b)


def keyed(cmap):
    return {map_key(k) if isinstance(k, str) else k: v for k, v in (cmap or {}).items()}


def colour_map(game=LN2):
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(game.colours)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return keyed(coloursheet.load(p)) if os.path.exists(p) else {}


def colour_identity(peek, game=LN2):
    """The colour map's keys and the game bytes they follow: the first level's pictures, as the start state holds them."""
    pics = game.profile()['levels']['1']['pictures']
    d = hashlib.md5(b''.join(bytes(peek(num(a) + i) for i in range(w * h * planes)) for a, w, h, planes, _k in pics))
    return {'schema': 1, 'game': game.name, 'engine': game.name, 'keys': '%s-1: level.picture:line,byte' % game.name, 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None, outline=True, game=LN2):
    """The patch that made this .nex, from the .nex itself: its level blocks and headers lie in its pages"""
    from .recolour import banks
    have = banks(nex)
    prof, n, first = game.profile(), game.levels, TAPE_PAGE // 2
    at = int(prof['hooks']['syms']['headers'], 16)
    tape = b''.join(have.get(b, b'') for b in range(first, first + game.tape_banks))
    page = have.get(HOOK_PAGE // 2, b'')
    if len(tape) != game.tape_banks * RAM or len(page) < at + 17 * n:
        raise ValueError('not a %s sprite build of this version' % game.title)
    heads = [page[at + 17 * i:at + 17 * i + 17] for i in range(n)]
    p = Patch((heads, [tape[5 * PAGE * i:5 * PAGE * i + LENGTH] for i in range(n)]), prof, cmap, outline=outline, game=game)
    p.set_art()
    p.start_pictures = recipe(p.art, outline, cmap)
    return p


def recolour(nex, cmap, game=LN2):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the start-up recipe made again with the colours"""
    p = _build_of(nex, keyed(cmap), game=game)
    out, changed = startpics.repaint(nex, p, p.art.banks())
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex, game=LN2):
    """The pictures of a build as their patterns (figpaint): level.address."""
    p, out = _build_of(nex, game=game), {}
    for lv, (a, w, h, _planes, _k), (page, off) in p.art.made:
        first = (page - PIC_PAGE) * 64 + off // 128             # not-address: patterns a page, bytes a pattern
        out['%d.%04X' % (lv.n, a)] = ('at', [(x, y, first + i) for i, (x, y) in enumerate(spots(w, h))])
    return out


class Plain(tailplace.Plain128):
    """The conversion alone, with the machine's own ROM; the start-up tail in bytes that ROM leaves empty, as in the sprite build"""
    tail_in_rom, uses_printer_buffer = TAIL_ROM, True

    def __init__(self, game=LN2):
        tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)
        self.game = game
        game.bring_rom(self, self.PAGE)

    def apply(self, snap):
        if self.game.is128:
            tailplace.Plain128.apply(self, snap)
        elif snap.is128:
            raise ValueError('%s: the snapshot must be a 48K one' % self.game.title)


def build(z80, out, name, tape, say=print, game=LN2):
    """The plain build (the machine's own ROM), the sprite build and the one without outlines, with their boot checks -> (ok, the sprite patch)"""
    from . import z80tonex as zt
    good, cmap, main = True, colour_map(game), None
    for label, tail, patch in (('Plain', '', Plain(game)), ('Sprites', '_sprites', Patch(tape, cmap=cmap, game=game)),
                               ('No outline', '_nooutline', Patch(tape, cmap=cmap, outline=False, game=game))):
        path = os.path.join(out, name + tail + '.nex')
        zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        bad = tailplace.boot_check(path, z80, patch) + tailplace.boot_check(path, z80, patch, nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path), md5, 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        good = good and not bad
        if tail == '_sprites':
            main = patch
            good = startpics.told(path, patch, say) and good
    return good, main


# ---- proof --------------------------------------------------------------------------------------------------------------------

PACE_FLOOR = 0.96               # every third of every recording
PACE_CEIL = 1.02                # and no faster: the build waits, too short a budget shows as speed


def pace_ok(pace):
    return bool(pace) and PACE_FLOOR <= min(pace) and max(pace) <= PACE_CEIL
VIS_METHOD = 'colour cells of the window at every copy: the build\'s screen memory against the original\'s, the two side by side'
VIS_REASON = 'the window has one colour (black ink on white paper): the game never colours a cell for a figure'


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    from . import last_ninja_2_check as ck
    return ck.verify(patch, rzx_path, stop, collect, progress)


def unit_tests(patch, path, **k):
    from . import last_ninja_2_check as ck
    return ck.unit_tests(patch, path, **k)


def hook_times(checker):
    """(original, build): 3.5 MHz T from the first copy to the screen to the last, everything the hooks are charged for included"""
    t = checker.times
    return (round(t[-1][1] - t[0][1]), round(t[-1][2] - t[0][2])) if len(t) > 1 else (0, 0)


def thirds(times):
    """The pace of each third of a run: the original's time over the build's"""
    n = len(times) - 1
    if n < 3:
        return []
    cut = [times[i * n // 3] for i in range(4)]
    return [(b[1] - a[1]) / (b[2] - a[2]) for a, b in zip(cut, cut[1:])]


def level_of(path, game=LN2):
    """The level a recording starts in"""
    from . import designsim
    n = game.level_at(designsim.openstart(path).view())
    if n is None:
        raise ValueError('%s does not start in a level of the game' % os.path.basename(path))
    return n


def fit(patch, path):
    """The patch as built from the state a recording (or snapshot) starts in"""
    import tempfile
    from . import rzx, z80tonex as zt
    with tempfile.TemporaryDirectory() as tmp:
        z = path
        if path.lower().endswith('.rzx'):
            z = os.path.join(tmp, 's.z80')
            rzx.extract_z80(path, z)
        patch.apply(zt.load_snapshot(z))
    return patch


def _other_order(patch, a, b):
    """A broken build: levels a and b lie in each other's places"""
    first, n = TAPE_PAGE // 2, patch.game.tape_banks
    have = b''.join(patch.extra_banks[first + i] for i in range(n))
    parts = [have[5 * PAGE * i:5 * PAGE * (i + 1)] for i in range(-(-len(have) // (5 * PAGE)))]          # the last may be a filled-up bank's rest
    parts[a - 1], parts[b - 1] = parts[b - 1], parts[a - 1]
    have = b''.join(parts)
    patch.extra_banks.update({first + i // RAM: have[i:i + RAM] for i in range(0, len(have), RAM)})


def delivery_tests(start, tapes, neg=True, game=LN2):
    """The level blocks from the player's tapes: the build goes from level 1 to the last on its own, each block arriving as the tape holds it, patched,
    with no sprite of the level before; figures are drawn in each. Negative controls: a swapped block must fail, a tape with two blocks in each
    other's places must be refused. start: the level 1 snapshot. -> Counter, ! = failure"""
    import collections
    from . import last_ninja_2_check as ck, designsim
    heads, parts = blocks(tapes, game)

    def run(patch, levels):
        c = collections.Counter()
        b = ck.Build(patch, designsim.openstart(start), b'')
        b.nx.keys = lambda port: 0xFF
        ck.play(patch, b, 1, 10, c)                         # level 1 begun: the start state waits for a key
        for n in levels:
            was = c['copies with figures']
            ck.level_step(patch, b, n, parts, passes=40, c=c)
            c['level changes'] += 1
            if c['copies with figures'] == was:
                c['a level without a figure!'] += 1
            if any(k.endswith('!') and c[k] for k in c):
                break
        return c
    patch = fit(Patch((heads, parts), game=game), start)
    c = run(patch, range(1, game.levels))
    if neg:
        bad = fit(Patch((heads, parts), game=game), start)
        _other_order(bad, 2, 3)
        found = [k for k, v in run(bad, (1,)).items() if k.endswith('!') and v]
        c['negative: a swapped block is noticed' if found else 'negative: a swapped block passed!'] += 1
        try:
            pick(type('Swapped', (), {'blocks': [_swap(blocks_of(tapes, game), 2, 3)]}), game)
            c['negative: a tape in another order was taken!'] += 1
        except ValueError:
            c['negative: a tape in another order is refused'] += 1
    return +c


def blocks_of(tapes, game=LN2):
    ts, _which = tapeset.load(tapes, game.sets)
    return [b for file in ts.blocks for b in file]


def _swap(data, a, b):
    """Every data block of a tape, level blocks a and b in each other's places"""
    at = [i for i, q in enumerate(data) if len(q) == LENGTH + 2]
    data = list(data)
    data[at[a - 1]], data[at[b - 1]] = data[at[b - 1]], data[at[a - 1]]
    return data


def played(a, z80, name, out, say, game):
    """The builds, the level changes from the tape, the ROM image and every recording side by side. -> (passed, the tape's levels, [(level, recording)])"""
    import collections
    import time
    from . import last_ninja_2_check as ck, lookcheck, runchecks, spritecheck, visiblecheck
    quick, rzxs = getattr(a, 'quick', None), list(a.rzx or [])
    tapes = list(getattr(a, 'tape', None) or [])
    tape = blocks(tapes, game)
    say('Game      : %s' % name)
    say('Engine    : %s (the figures put together from their parts as solid sprites; the %d levels served from memory)' % (game.name, game.levels))
    ok, patch = build(z80, out, name, tape, say, game)
    say('Pictures  : %d, %d of them different, in %d pages of patterns' % (patch.art.count, len(patch.art.made), len(patch.art.pages)))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': figoutline.toggle(name + '_nooutline.nex')}, f, indent=1)
    say('Outline   : NXC option "%s" (%s_nooutline.nex)' % (figoutline.MENU, name))

    t = time.time()
    c = delivery_tests(z80, tapes, game=game)
    bad = [k for k in c if k.endswith('!')]
    ok = ok and not bad
    say('Delivery  : %s -> %s (%.0f s)' % (', '.join('%s %d' % kv for kv in sorted(c.items())), 'FAILED' if bad else 'PASSED', time.time() - t))

    c, ex = ck.rom_own(patch)
    bad = [k for k in c if k.endswith('!')]
    ok = ok and not bad
    say('ROM image : %s -> %s' % (', '.join('%s %d' % kv for kv in sorted(c.items())), 'FAILED %s' % str(ex)[:200] if bad else 'PASSED'))

    levels = [level_of(r, game) for r in rzxs]
    tally = lookcheck.Own(), spritecheck.Passes()
    cells, drawn = [0, 0], collections.Counter()
    for n, r in zip(levels, rzxs):
        t = time.time()
        c, ex = ck.verify(fit(Patch(tape, game=game), r), r, stop=quick, tally=tally)
        k = ck.verify.last
        fails = {q: v for q, v in c.items() if q.endswith('!') and v}
        pace = thirds(k.times)
        if not c['copies held against the model'] or not c['copies with figures']:
            fails['nothing checked'] = 1
        if not pace_ok(pace):
            fails['pace outside %.2f-%.2f' % (PACE_FLOOR, PACE_CEIL)] = 1
        cells = [cells[0] + k.cells[0], cells[1] + k.cells[1]]
        drawn.update(k.figures)
        say('Verify    : %s (level %d) %d frames; %d copies, %d with figures; %d sprite dots; most sprites %d; pace by thirds %s -> %s (%.0f s)' % (
            os.path.basename(r), n, c['frames'], c['copies compared'], c['copies with figures'], c['sprite dots compared'], c['most sprites'],
            ', '.join('%.4f' % v for v in pace), 'FAILED %s' % fails if fails else 'IDENTICAL', time.time() - t))
        for q, v in ex.items():
            say('            %s: %s' % (q, str(v[:3])[:220]))
        ok = ok and not fails
    if rzxs:
        say('            sorts of figures drawn: %s' % ', '.join(sorted(list(SORTS)[v] for v in drawn)))
        say('            ' + spritecheck.report(runchecks.RUN, tally[1]))
        say('            ' + lookcheck.own(runchecks.RUN, tally[0], source='screen'))
        ok = ok and not tally[0].wrong and bool(tally[0].figures) and not tally[1].without
        vis = visiblecheck.report(runchecks.RUN, VIS_METHOD, cells[0], cells[1], 0, VIS_REASON)
        ok = ok and vis['status'] != 'fail'
        say('Visible   : %d colour cells of the window; coloured unlike the original: %d' % tuple(cells))
    else:
        say('Verify    : no recording: build and delivery only')
    return ok, tape, list(zip(levels, rzxs))


def unit_runs(tape, plays, quick, say, game):
    """The unit cases of every level that has a recording. -> passed"""
    import collections
    import time
    from . import last_ninja_2_check as ck
    if not plays:
        return True
    t, total = time.time(), collections.Counter()
    for n, r in plays:
        for kw in [dict(sample=5 if quick else 1)] + ([] if quick else [dict(sample=5, rounds=3), dict(sample=5, rounds=2, moved=True)]):
            total.update(ck.unit_tests(fit(Patch(tape, game=game), r), r, **kw))
            for q, v in ck.UNIT_EX.items():
                say('            level %d %s: %s' % (n, q, str(v[:3])[:220]))
    bad = [k for k in total if k.endswith('!')]
    say('Unit      : %d cases, %d pictures of levels %s both ways round, over the edges -> %s (%.0f s)' % (
        total['unit cases'], total['unit pictures'], ', '.join(str(n) for n, _r in plays), 'FAILED %s' % bad if bad else 'PASSED', time.time() - t))
    return not bad and total['unit cases'] > 0


def negative_runs(tape, plays, say, game):
    """The planted faults, on a recording of level 1. -> {name: found}"""
    import time
    from . import last_ninja_2_check as ck
    first = [r for n, r in plays if n == 1]
    if not first:
        if plays:
            say('Negative  : not run: they need a recording of level 1')
        return {}
    t = time.time()
    outcomes = ck.planted(tape, first[0], lambda p: fit(p, first[0]), say=lambda line: say('Negative  :' + line), game=game)
    say('Negative  : %d of %d planted faults caught (%.0f s)' % (sum(outcomes.values()), len(outcomes), time.time() - t))
    return outcomes


def auto(a, z80, name, out, say):
    from . import runchecks
    ok, tape, plays = played(a, z80, name, out, say, LN2)
    ok = unit_runs(tape, plays, getattr(a, 'quick', None), say, LN2) and ok
    outcomes = negative_runs(tape, plays, say, LN2)
    if outcomes:
        runchecks.negatives(runchecks.RUN, outcomes)
    ok = ok and all(outcomes.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
