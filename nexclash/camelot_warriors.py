"""Camelot Warriors (Dinamic 1987, 48K): the knight, the creatures and the set pieces as hardware sprites.
Facts and design: games/camelot_warriors.md; hooks: asm/camelot_warriors_hooks.asm; the game's places:
docs/sites/camelot_warriors.json (no game address stands in this module).

The game draws one figure a time into a buffer and copies it to the screen over the clean room, and paints the cells round a
creature in the creature's colour. The build leaves the game's dots on the screen and lays the figure over them as sprites in
its own colour; the paint goes into a copy of the cells instead of the screen, and the game's own collision read gets that copy.
Every picture of the game's two tables is made at build time: 1 body, 2 inside, 3 outline, 4-11 the computer's eight colours,
12-15 free for painting.

Verify (nexclash/camelot_warriors_check.py): the original and the patched code from the same recorded state at every patched
place, and the sprite layer against the game's own picture bytes and the original's own screen.
"""
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, scenerypaint, sitetable, tailplace

GAME = 'camelot_warriors'
T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1
HOOK_PAGE, REC_PAGE, PAT_PAGE = 26, 27, 32     # not-address: the asm's PG_HOOK, PG_REC, PG_PAT
SLOT1 = 0x2000                  # not-address: where a page of slot 1 stands
ROM_END = 0x3D00                # not-address: end of the 48K ROM's free bytes
ISR_AT = 0x38                   # not-address: the interrupt's place
KEY_TABLES, ROM_PART = 0x205, 0x400     # not-address: the ROM's key tables and key scan
PAT = 128                       # not-address: bytes of a 16 x 16 pattern of 4 bits
PER_PAGE = 64                   # not-address: patterns a page
BODY, INSIDE, OUTLINE, OWN = 1, 2, 3, 4         # entries of a figure's sixteen: OWN + c = the computer's colour c
INSIDE_MAX = 40                 # not-address: dots; a larger enclosed place stays open
F_PART, F_FROG, F_HOLD = 1, 2, 4        # not-address: record flags
NORMAL = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6)       # not-address: the computer's colours
FREE = (0x03, 0xE0, 0x1C, 0xFF)         # not-address: entries 12-15
WHITE, GREEN = NORMAL[7], NORMAL[4]
PAL_KNIGHT, PAL_FROG, PAL_PARTS = 0, 1, 8       # creatures: PAL_PARTS + colour 1-7

DRAW, PAINT, SHOWN, KNIGHT = S('local.draw.entry'), S('local.paint.call'), S('local.shown'), S('local.knight.restore')
COLL = S('local.coll.call')
PANELS = (S('local.panel.call1'), S('local.panel.call2'))
ROOMS = tuple(S('local.room.call%d' % i) for i in (1, 2, 3))
TITLE = S('local.title.call')
TAIL = S('local.tail')          # 128 bytes the game neither reads nor writes over the recording: the loader's start-up tail
# (site, stub, target the original goes to, name)
HOOKS = ((DRAW, 't_draw', S('local.draw.body'), 'draws'), (PAINT, 't_paint', PAINT + 3, 'paints'), (SHOWN, 't_show', SHOWN + 4, 'shows'),
         (KNIGHT, 't_knight', S('local.restore'), 'knight restores'), (COLL, 't_coll', COLL + 3, 'collision reads'),
         (PANELS[0], 't_panel', S('local.panel'), 'panels'), (PANELS[1], 't_panel', S('local.panel'), 'panels'),
         *((a, 't_room', S('local.room.load'), 'room loads') for a in ROOMS), (TITLE, 't_title', S('local.title'), 'title pages'))
NAMES = {a: n for a, _e, _t, n in HOOKS}
CMP = hooklib.CMP_R             # all but T, MEMPTR; R too
SITE_NAMES = dict(zip((a for a, _e, _t, _n in HOOKS), (
    'local.draw.entry', 'local.paint.call', 'local.shown', 'local.knight.restore', 'local.coll.call', 'local.panel.call1', 'local.panel.call2',
    'local.room.call1', 'local.room.call2', 'local.room.call3', 'local.title.call')))


def load_profile():
    return enginekit.load_profile(GAME)


def is_camelot_warriors(snap):
    return T.accepts(snap)


# ---- the pictures --------------------------------------------------------------------------------------------------------

def pictures(get):
    """{address: (width in bytes, lines, its table entries)} of the two tables: ('c', n) creatures, ('k', n) the knight"""
    out = {}
    for kind, table, base, n in (('c', S('local.table.creature'), S('local.pics.creature'), 297), ('k', S('local.table.knight'), S('local.pics.knight'), 50)):
        for i in range(n):
            a = base + (get(table + 2 * i) | get(table + 2 * i + 1) << 8) + 2 & 0xFFFF
            h, w = get(a - 2), get(a - 1)
            if 1 <= h <= 8 and 1 <= w <= 8:
                out.setdefault(a, (w, 8 * h, []))[2].append((kind, i))
    return out


def frog_set(pics):
    return {a for a, (_w, _h, at) in pics.items() if any(k == 'k' and 40 <= i <= 45 for k, i in at)}


def bits(get, a, w, h):
    """The picture's lit dots: {(x, y)}"""
    return {(x, y) for y in range(h) for x in range(8 * w) if get(a + y * w + (x >> 3)) >> (7 - (x & 7)) & 1}


def look(lit, w, h):
    """Lit dots -> {(x, y): role} in the picture's box with a margin of one round it: body, small enclosed places, and the
    1-dot outline (up, down, left, right) round both"""
    near = ((1, 0), (-1, 0), (0, 1), (0, -1))
    seen, inside = set(), set()
    for x0 in range(8 * w):
        for y0 in range(h):
            if (x0, y0) in lit or (x0, y0) in seen:
                continue
            comp, todo, open_ = [], [(x0, y0)], False
            seen.add((x0, y0))
            while todo:
                x, y = todo.pop()
                comp.append((x, y))
                for dx, dy in near:
                    q = x + dx, y + dy
                    if not (0 <= q[0] < 8 * w and 0 <= q[1] < h):
                        open_ = True
                    elif q not in lit and q not in seen:
                        seen.add(q)
                        todo.append(q)
            if not open_ and len(comp) <= INSIDE_MAX:
                inside.update(comp)
    out = {p: BODY for p in lit}
    out.update({p: INSIDE for p in inside})
    for p in figoutline.outline(set(out)):
        out.setdefault(p, OUTLINE)
    return {(x + 1, y + 1): v for (x, y), v in out.items()}


def pieces(box):
    """[(x, y)] of 16 x 16 sprites that hold every dot of the box: strips from the top, each from its own left edge"""
    out, rest = [], set(box)
    while rest:
        y = min(p[1] for p in rest)
        strip = [p for p in rest if y <= p[1] < y + 16]
        x0, x1 = min(p[0] for p in strip), max(p[0] for p in strip)
        out += [(x, y) for x in range(x0, x1 + 1, 16)]
        rest -= set(strip)
    return out


def pattern(box, x, y):
    out = bytearray()
    for r in range(16):
        for c in range(0, 16, 2):
            out.append(box.get((x + c, y + r), 0) << 4 | box.get((x + c + 1, y + r), 0))
    return bytes(out)


class Art:
    """Every picture's patterns and records. cmap: {(picture address, line, byte of the box): eight values} (painting)."""

    def __init__(self, get, parts, outline=True, cmap=None, filled=(), knight_table=True, mono_parts=False, bare=()):
        pics = pictures(get)
        if not knight_table:
            pics = {a: v for a, v in pics.items() if v[2][0][0] != 'k'}
        self.pics, self.patterns, self.records, self.boxes = pics, [], {}, {}
        frogs = frog_set(pics)
        for a, (w, h, _at) in sorted(pics.items()):
            lit = bits(get, a, w, h)
            key = '%04X' % a
            flags = F_FROG if a in frogs else 0
            part = key in parts and a not in filled
            variants = []
            if part:
                flags |= F_PART
                for name in (key, key, key + ':left'):
                    if variants and name == key:            # the mono one: the lit dots alone, in the colour of the draw
                        variants.append({(x + 1, y + 1): BODY for x, y in lit})
                        continue
                    grid = parts.get(name) or parts[key]
                    variants.append({(x + 1, y + 1): OWN + (int(grid[y][x]) if not mono_parts and grid[y][x] != '.' else 2) for x, y in lit})
                if key + ':left' in parts:
                    flags |= F_HOLD
            else:
                box = look(lit, w, h)
                if not outline or key in bare:     # a picture that joins scenery of its own shape
                    box = {p: v for p, v in box.items() if v != OUTLINE}
                variants = [box]
            for box in variants:
                for (pa, y, b), v in (cmap or {}).items():
                    if pa == a:
                        for i in range(8):
                            if (8 * b + i, y) in box and v[i]:
                                box[8 * b + i, y] = v[i]
            # room for the outline in every picture, one with none today included
            shape = {(x + 1, y + 1) for x, y in lit} | set().union(*variants)
            room = shape | {(x, y) for x, y in figoutline.outline(shape) if x >= 0 and y >= 0}
            spots = pieces(room) if lit else [(0, 0)]
            if len(spots) > 16:         # not-address: a slot's patterns
                raise ValueError('picture %04X needs %d sprites' % (a, len(spots)))
            firsts = []
            for box in variants:
                if len(self.patterns) % PER_PAGE + len(spots) > PER_PAGE:
                    self.patterns += [bytes(PAT)] * (PER_PAGE - len(self.patterns) % PER_PAGE)
                firsts.append(len(self.patterns))
                self.patterns += [pattern(box, x, y) for x, y in spots]
            firsts += [firsts[0]] * (3 - len(firsts))
            self.records[a] = {'w': w, 'h': h, 'flags': flags, 'spots': spots, 'first': firsts}
            self.boxes[a] = variants

    def page(self):
        """The table (count, then picture address and record, sorted) and the records"""
        n = len(self.records)
        head, recs = bytearray(n.to_bytes(2, 'little')), bytearray()
        for a in sorted(self.records):
            r = self.records[a]
            head += a.to_bytes(2, 'little') + (SLOT1 + 2 + 4 * n + len(recs)).to_bytes(2, 'little')
            recs += bytes([r['w'], r['h'], r['flags'], len(r['spots'])])
            for f in r['first']:
                recs += f.to_bytes(2, 'little')
            for x, y in r['spots']:
                recs += bytes([x, y])
        return bytes(head + recs)


def palettes():
    """The sprites' 256 colours: sixteen for the knight, the frog, the fixed parts and each creature colour"""
    out = bytearray()
    for p in range(16):
        body = {PAL_KNIGHT: WHITE, PAL_FROG: GREEN}.get(p, NORMAL[p - PAL_PARTS] if p >= PAL_PARTS else WHITE)
        out += bytes((0, body, 0, 0)) + bytes(NORMAL) + bytes(FREE)
    return bytes(out)


class Patch:
    name = 'Camelot Warriors figures -> hardware sprites (the game keeps drawing its own dots; ready-made pictures)'
    uses_printer_buffer = False
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr = None
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside the game's memory

    def __init__(self, prof=None, cmap=None, poke=None, unhook=(), outline=True, art=None):
        """poke: {label or (label, offset) or place: bytes} for a broken build; unhook: places left as the game's;
        art: keyword arguments for a broken set of pictures."""
        from .build import rom48
        self.prof, self.cmap, self.poke = prof or load_profile(), cmap, dict(poke or {})
        self.outline, self.artk = outline, dict(art or {})
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.code, self.setup = (bytes.fromhex(h[k]) for k in ('rom', 'code', 'setup'))
        self.stub_extra = self.setup
        regs = y['ROM_ORG'] + len(self.rom_code)
        self.slot1, self.altrom, self.sinclair_rom = (ALT_PAGE, regs), (y['ROM_ORG'], regs + 20), True
        rom = rom48()
        if regs + 20 > ROM_END or any(b != 0xFF for b in rom[y['ROM_ORG']:regs + 20]):
            raise ValueError('the hooks\' range is not free (0xFF) in the 48K ROM')
        page = bytearray(rom[PAGE:RAM])
        page[y['ROM_ORG'] - PAGE:regs - PAGE] = self.rom_code
        self.page = bytes(page)
        self.sites = []
        for a, e, _t, _n in HOOKS:
            if a in unhook:
                continue
            old = T.expected(SITE_NAMES[a])
            to = y[e].to_bytes(2, 'little')
            new = b'\xc3' + to if a == DRAW else b'\xcd' + to + bytes(len(old) - 3)
            self.sites.append((a, old, new))
        self.extra_banks, self.pages, self.art = {}, {}, None

    def set_art(self, ram):
        from .build import rom48
        y = self.syms
        self.art = art = Art(lambda a: ram[a - RAM], self.prof['parts'], self.outline, self.cmap, bare=self.prof['bare'], **self.artk)
        page = bytearray(self.code)
        if y['rom_keys'] > KEY_TABLES:
            raise ValueError('the ROM\'s key tables are overwritten')
        page[KEY_TABLES:ROM_PART] = rom48()[KEY_TABLES:ROM_PART]
        for k, v in self.poke.items():
            at = k if isinstance(k, int) else y[k] if isinstance(k, str) else y[k[0]] + k[1]
            page[at:at + len(v)] = v
        page = page.ljust(PAGE, b'\0')
        page[y['OV']:y['OV'] + 768] = b'\xff' * 768          # not-address: cells
        recs = art.page()
        if len(page) > PAGE or len(recs) > PAGE:
            raise ValueError('the lists do not fit: %d, %d bytes' % (len(page), len(recs)))
        self.pages = {HOOK_PAGE: bytes(page), REC_PAGE: recs.ljust(PAGE, b'\0')}
        data = b''.join(art.patterns)
        for i in range((len(data) + RAM - 1) // RAM * 2):
            self.pages[PAT_PAGE + i] = data[PAGE * i:PAGE * (i + 1)].ljust(PAGE, b'\0')
        setup = bytearray(self.setup)
        at = y['colours'] - y['SETUP_ORG']
        setup[at:at + 256] = palettes()
        self.stub_extra = bytes(setup)

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Camelot Warriors patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                     # the converter's snapshot has no machine field: the table reads this
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Camelot Warriors dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.set_art(ram)
        self.ram = bytes(ram)               # the game as it starts: the unit cases' ground
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(PAGE),
                            HOOK_PAGE // 2: self.pages[HOOK_PAGE] + self.pages[REC_PAGE]}
        for p in range(PAT_PAGE, max(self.pages), 2):
            self.extra_banks[p // 2] = self.pages[p] + self.pages[p + 1]


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/camelot_warriors_colours.json'     # a painted colour map; none yet: the colours above
PATTERNS = 988                                              # not-address: pattern places in the pages


def _pat_banks():
    return tuple(range(PAT_PAGE // 2, PAT_PAGE // 2 + 8))     # not-address: banks of 988 patterns


RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=_pat_banks(), count=PATTERNS, body=BODY, inside=INSIDE, outline=OUTLINE,
                          bare=load_profile()['bare']),
            'note': 'key = picture address:line,byte of the picture\'s box (a line above, a dot to the left); eight values 1-15, 0 = the default'}


scenery_map = scenerypaint.ula_map


def map_key(k):
    a, at = k.split(':')
    y, b = at.split(',')
    return int(a, 16), int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: every picture's dots."""
    d = hashlib.md5()
    for a, (w, h, _at) in sorted(pictures(peek).items()):
        d.update(b'%04X' % a + bytes(peek(a + i) for i in range(w * h)))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'camelot_warriors-1: picture:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None, outline=True):
    from .recolour import banks
    have = banks(nex)
    ram, p = bytearray(have[5] + have[2] + have[0]), Patch(cmap=cmap, outline=outline)
    if have.get(ALT_PAGE // 2, b'')[:PAGE] != p.page or HOOK_PAGE // 2 not in have:
        raise ValueError('not a Camelot Warriors sprite build of this version')
    for a, old, new in p.sites:
        ram[a - RAM:a - RAM + len(new)] = old
    p.set_art(ram)
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    from .recolour import banks, splice
    have = banks(nex)
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    new = {b: p.pages[2 * b] + p.pages[2 * b + 1] for b in _pat_banks() if 2 * b in p.pages and b in have}
    out, changed = splice(nex, new)
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint): the picture's address."""
    art = _build_of(nex).art
    out = {}
    for a, r in art.records.items():
        for name, first in zip(('%04X', '%04X:mono', '%04X:left'), r['first']):
            if first == r['first'][0] and name != '%04X':
                continue
            out[name % a] = ('at', [(x, y, first + i) for i, (x, y) in enumerate(r['spots'])])
    return out


class PlainPatch(tailplace.PlainAltrom):
    def __init__(self):
        tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)


def build(z80, out, name, say=print):
    """The plain build (Sinclair's ROM as its alt ROM), the sprite build and the one without outlines, with their boot checks.
    -> (ok, the sprite patch applied)"""
    import copy
    from . import z80tonex as zt
    from .nextboot import check
    good, cmap, main = True, colour_map(), None
    for label, tail, patch in (('Plain', '', PlainPatch()), ('Sprites', '_sprites', Patch(cmap=cmap)),
                               ('No outline', '_nooutline', Patch(cmap=cmap, outline=False))):
        path = os.path.join(out, name + tail + '.nex')
        conv = zt.convert(z80, path, TAIL, True, quiet=True, patch=patch, keep_printer_buffer=True)
        at = (conv[1], conv[1] + len(conv[2]))
        bad = check(path, z80, copy.deepcopy(patch), at) + check(path, z80, copy.deepcopy(patch), at, nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        good = good and not bad
        if tail == '_sprites':
            main = patch
    return good, main


def unit_tests(patch, *x, **k):
    from . import camelot_warriors_check as ck
    return ck.unit_tests(patch, *x, **k)


def verify(patch, rzx_path, *x, **k):
    from . import camelot_warriors_check as ck
    return ck.verify(patch, rzx_path, *x, **k)


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's)."""
    return checker.c['T original'], checker.c['T build']


# ---- auto ------------------------------------------------------------------------------------------------------------------

VIS_METHOD = ('colour cells at every patched place: the build\'s screen against the original\'s without the cells the original\'s own paint '
              'changed round a figure')


def auto(a, z80, name, out, say):
    from . import camelot_warriors_check as ck
    from . import figoutline, lookcheck, runchecks, spritecheck, visiblecheck
    say('Game      : %s' % name)
    say('Engine    : %s (the game\'s own dots stay; knight, creatures and set pieces as ready-made sprites over them)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d in %d patterns' % (len(patch.art.records), len(patch.art.patterns)))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': figoutline.toggle(name + '_nooutline.nex')}, f, indent=1)
    quick = getattr(a, 'quick', None)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = ck.verify(patch, r, stop=quick, collect=2)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['shows'] or not c['figures: knight'] or not c['figures: creature']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, ck.verify.last.seen, declared='')
        if ck.verify.last.seen.without or not ck.verify.last.seen.figures:
            fails['figures without a sprite'] = ck.verify.last.seen.without
        looks = lookcheck.own(runchecks.RUN, ck.verify.last.own)
        if ck.verify.last.own.wrong or not ck.verify.last.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = ck.unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d draws, %d pictures, %d collision reads, %d interrupts inside a hook -> %s' % (
            u['unit cases'], u['pictures'], u['collision reads'], u['interrupts inside a hook'],
            'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %s; %d figures (%s), %d cut; %d sprite dots; most sprites %d; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[k], k) for k in dict.fromkeys(NAMES.values())), c['figures'],
            ', '.join('%s %d' % (k[9:], c[k]) for k in sorted(c) if k.startswith('figures: ')), c['figures cut'], c['sprite dots compared'],
            c['most sprites'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            %s' % '; '.join('%s %d' % (k, c[k]) for k in (
            'cells the original paints and the build leaves', 'dots hidden by a solid cell', 'part dots compared with the original\'s ink',
            'part dots of a colour other than the original\'s', 'creature dots the original shows in that colour',
            'creature dots the original shows in another colour', 'draws of no slot', 'draws of an unknown picture',
            'draws with too few or too many lines', 'draws left to the game (no colour byte, no fixed colours)', 'removals')))
        say('            T of the hooks at 28 MHz as 3.5 MHz T: %s; stack %d bytes' % (
            ', '.join('%s at most %d' % (k, c['T most ' + k]) for k in dict.fromkeys(NAMES.values()) if c[k]), c['stack, most bytes']))
        say('            ' + looks)
        for k, v in list(ex.items()) + list(ck.UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:300]))
        if not i:
            outcomes = {}
            for n, p in ck.negative_patches(z80):
                bad = sorted(k for k in ck.unit_tests(p, states, enough=3) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-6] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            vis = [c['visible cells checked'], 0, c['cells the original paints and the build leaves']]
            vis[0] = sum(c[k] for k in dict.fromkeys(NAMES.values())) * 768          # not-address: colour cells
            ok = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis).get('status') != 'fail' and ok
            say('Visible   : colour cells %d; with a figure\'s colour %d; original %d' % tuple(vis))
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
