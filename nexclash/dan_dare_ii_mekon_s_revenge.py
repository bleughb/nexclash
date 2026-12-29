"""Dan Dare II: Mekon's Revenge (Virgin 1988, 48K): the figures as hardware sprites over the game's own drawing.
Facts and design: games/dan_dare_ii_mekon_s_revenge.md; hooks: asm/dan_dare_ii_mekon_s_revenge_hooks.asm; the game's places:
docs/sites/dan_dare_ii_mekon_s_revenge.json (no game address stands in this module).

The game keeps drawing its figures on the screen (its shot routine finds them there by their dots), so screen and memory stay
the original's. At the draw itself the hook puts a ready pattern of the same picture over the figure, cut by the game's own
cell map (option "Shot lines cut figures": also by what a shot line has written over it). The patterns of all 62 pictures are made once at start-up from the game's
own bytes (startpics): 1 body, 2 inside (enclosed places and lines, black), 3 outline (black), 4-15 free for painting.

Verify (nexclash/dan_dare_ii_mekon_s_revenge_check.py): original and patched code from the same recorded state at every patched place, the
sprite layer against the picture's own bytes, and at every frame end no dot of a figure outside its sprite.
"""
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, scenerypaint, sitetable, startpics, tailplace

GAME = 'dan_dare_ii_mekon_s_revenge'
T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1
HOOK_PAGE, PAT_PAGE = 26, 32    # not-address: the asm's PG_HOOK, PG_PAT
ROM_END = 0x3C60                # not-address: the converter's tail stands above this
PICS, PICLEN = 62, 96           # not-address: pictures, bytes each
PER_PAGE = 10                   # not-address: pictures a pattern page
PATLEN = 768                    # not-address: bytes of a figure's six patterns
BODY, INSIDE, OUTLINE = 1, 2, 3         # entries of a kind's sixteen
INK, OUT, GAP, LINE = 1, 2, 4, 8        # bits of the start-up canvas
BOXW, BOXH, LEFT, TOP = 48, 32, 2, 1    # not-address: the box of three by two sprites; the picture's place in it
CUT_MENU = 'Shot lines cut figures'     # the option with the original's look
CUT_WHAT = 'A shot line cuts the figures it crosses, as in the original'
SPOTS = tuple((c * 16, r * 16) for r in range(2) for c in range(3))     # not-address: the six sprites
# kind: (pictures by number, body colour)
BRIGHT, DARK = 0xFF, 0xB6       # not-address: bright white, white (RGB332)
KINDS = {'dan': (tuple(range(15, 28)) + (30,), BRIGHT),
         'sled': (tuple(range(13)), DARK),
         'flyer': (tuple(range(47, 60)), DARK),
         'mekon': (tuple(range(31, 44)) + (46,), DARK),
         'burst': ((13, 14, 28, 29, 44, 45, 60, 61), BRIGHT)}
KIND_OF = {n: i for i, (nums, _c) in enumerate(KINDS.values()) for n in nums}
FREE = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x03, 0xE0, 0x1C, 0xFF)        # not-address: colours of entries 4-15

SHOW, OFF, CLEAR, ROOM = S('local.draw.scraddr_call'), S('local.draw.off'), S('local.clear'), S('local.room')
SLIDE, WHITE_, FLASH, SHOTS = S('local.slide'), S('local.white.call'), S('local.flash.call'), S('local.shots.call')
# site: (site name, the entry in the ROM, bytes replaced, what the verify calls it)
HOOKS = {SHOW: ('local.draw.scraddr_call', 't_show', 3, 'draws'), OFF: ('local.draw.off', 't_off', 3, 'empty records'),
         CLEAR: ('local.clear', 't_clear', 3, 'clears'), ROOM: ('local.room', 't_room', 3, 'room redraws'),
         SLIDE: ('local.slide', 't_slide', 3, 'slides'), WHITE_: ('local.white.call', 't_white', 3, 'white-outs'),
         FLASH: ('local.flash.call', 't_flash', 3, 'flashes'), SHOTS: ('local.shots.call', 't_shot', 3, 'shot calls')}
NAMES = {a: v[3] for a, v in HOOKS.items()}
PICTURES = S('local.pictures')
CMP = hooklib.CMP_R             # all registers but T, MEMPTR; R too


def load_profile():
    return enginekit.load_profile(GAME)


def is_dan_dare_ii_mekon_s_revenge(snap):
    return T.accepts(snap)


# ---- the pictures --------------------------------------------------------------------------------------------------------

def lit(get, n):
    """Picture n's lit dots {(x, y)}"""
    a = PICTURES + PICLEN * n
    return {(x, y) for y in range(24) for x in range(32) if get(a + 4 * y + (x >> 3)) >> (7 - (x & 7)) & 1}


def look(dots, outline=True):
    """Lit dots -> {(x, y) of the box: entry}: body, enclosed places (lines inside included), and the 1-dot outline"""
    near = ((1, 0), (-1, 0), (0, 1), (0, -1))
    body = {(x + LEFT, y + TOP) for x, y in dots}
    outside, todo = set(), [(x, y) for x in range(BOXW) for y in (0, BOXH - 1)] + [(x, y) for y in range(BOXH) for x in (0, BOXW - 1)]
    todo = [p for p in todo if p not in body]
    outside.update(todo)
    while todo:
        x, y = todo.pop()
        for dx, dy in near:
            q = x + dx, y + dy
            if 0 <= q[0] < BOXW and 0 <= q[1] < BOXH and q not in body and q not in outside:
                outside.add(q)
                todo.append(q)
    out = {(x, y): INSIDE for x in range(BOXW) for y in range(BOXH) if (x, y) not in body and (x, y) not in outside}
    out.update({p: BODY for p in body})
    if outline:
        for x, y in outside:
            if any((x + dx, y + dy) in body for dx, dy in near):
                out[x, y] = OUTLINE
    return out


def pattern(box, x, y):
    return bytes(box.get((x + c, y + r), 0) << 4 | box.get((x + c + 1, y + r), 0) for r in range(16) for c in range(0, 16, 2))


class Art:
    """Every picture's six patterns. cmap: {(picture number, line, byte): eight values} (painting)"""

    def __init__(self, get, outline=True, cmap=None):
        self.boxes, self.patterns = {}, {}
        for n in range(PICS):
            box = look(lit(get, n), outline)
            for (pic, y, b), v in (cmap or {}).items():
                if pic == n:
                    for i in range(8):
                        p = 8 * b + i + LEFT, y + TOP
                        if p in box and v[i]:
                            box[p] = v[i]
            self.boxes[n] = box
            self.patterns[n] = b''.join(pattern(box, x, y) for x, y in SPOTS)

    def banks(self):
        """{bank: bytes}: ten pictures a page from PAT_PAGE"""
        pages = [b''.join(self.patterns[n] for n in range(i, min(i + PER_PAGE, PICS))).ljust(PAGE, b'\0')
                 for i in range(0, PICS, PER_PAGE)]
        pages += [bytes(PAGE)] * (len(pages) & 1)
        return {PAT_PAGE // 2 + i // 2: pages[i] + pages[i + 1] for i in range(0, len(pages), 2)}


def recipe(outline=True, cmap=None):
    """The same patterns as steps for the start-up (startpics.py)"""
    def rule(q):
        q.flood(INK | OUT, 0, OUT)
        q.map({0: GAP})
        if outline:
            q.near(INK, INK | GAP, LINE)
        q.map({INK: BODY, GAP: INSIDE, LINE: OUTLINE, LINE | OUT: OUTLINE}, 0)
    r = startpics.Recipe()
    for n in range(PICS):
        r.size(BOXW, BOXH)
        r.read(INK, PICTURES + PICLEN * n, 4, 24, x=LEFT, y=TOP)
        r.piece('rule', rule)
        rows = [(LEFT + 8 * b, TOP + y, v) for (pic, y, b), v in (cmap or {}).items() if pic == n and any(v)]
        if rows:
            r.paint(rows)
        page, k = divmod(n, PER_PAGE)
        r.dest(PAT_PAGE // 2 + page // 2, PAGE * (page & 1) + PATLEN * k)
        r.cut(list(SPOTS))
    return r


def palettes():
    """The sprites' 256 colours: sixteen a kind"""
    out = bytearray()
    bodies = [c for _n, c in KINDS.values()]
    for p in range(16):
        body = bodies[p] if p < len(bodies) else DARK
        out += bytes((0, body, 0, 0)) + bytes(FREE)
    return bytes(out)


def tables():
    """{symbol: bytes} of the hook page's tables"""
    div3 = bytes(i // 3 if not i % 3 else 0xFF for i in range(PICS * 3))
    pictab = b''.join(bytes((PAT_PAGE + n // PER_PAGE, 0x20 + 3 * (n % PER_PAGE))) for n in range(PICS))   # not-address: slot 1
    kinds = bytes(KIND_OF[n] << 4 for n in range(PICS))
    return {'div3': div3, 'pictab': pictab, 'kinds': kinds}


class Patch:
    name = 'Dan Dare II figures -> hardware sprites (the game keeps drawing its own dots; pictures made at start-up)'
    uses_printer_buffer = False
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr = None
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside the game's memory

    def __init__(self, prof=None, cmap=None, poke=None, outline=True, shot_cut=False):
        """poke: {label or (label, offset): bytes} for a broken build. shot_cut: the option; without it the shot lines' call
        stays the game's own (no hook, no time) and a figure stays whole. Both builds differ only in that call's address."""
        from .build import rom48
        self.prof, self.cmap, self.poke, self.outline = prof or load_profile(), cmap or {}, dict(poke or {}), outline
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.code, self.setup = (bytes.fromhex(h[k]) for k in ('rom', 'code', 'setup'))
        self.stub_extra = self.setup
        self.shot_cut = shot_cut
        regs = y['ROM_ORG'] + len(self.rom_code)
        self.slot1, self.altrom, self.sinclair_rom = (ALT_PAGE, regs), (y['ROM_ORG'], regs + 20), True
        rom = rom48()
        if regs + 20 > ROM_END or any(b != 0xFF for b in rom[y['ROM_ORG']:regs + 20]):
            raise ValueError('the hooks\' range is not free (0xFF) in the 48K ROM')
        page = bytearray(rom[PAGE:RAM])
        page[y['ROM_ORG'] - PAGE:regs - PAGE] = self.rom_code
        self.page = bytes(page)
        self.sites = []
        for a, (site, sym, n, _name) in HOOKS.items():
            old = T.expected(site)[:n]      # not-address: the instruction replaced; the site compares more
            entry = (a, old, b'\xcd' + y[sym].to_bytes(2, 'little'))
            if a == SHOTS:
                self.shot_site = entry          # patched only for the option
                if not shot_cut:
                    continue
            self.sites.append(entry)
        self.extra_banks, self.pages, self.art, self.start_pictures = {}, {}, None, None

    def set_art(self, get):
        y = self.syms
        self.art = Art(get, self.outline, self.cmap)
        page = bytearray(self.code).ljust(PAGE, b'\0')
        for name, data in tables().items():
            page[y[name]:y[name] + len(data)] = data
        for k, v in self.poke.items():
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            page[at:at + len(v)] = v
        self.pages = {HOOK_PAGE: bytes(page)}
        for b, data in self.art.banks().items():
            self.pages[2 * b], self.pages[2 * b + 1] = data[:PAGE], data[PAGE:]
        setup = bytearray(self.setup)
        at = y['colours'] - y['SETUP_ORG']
        setup[at:at + 256] = palettes()
        self.stub_extra = bytes(setup)

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Dan Dare II patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                     # the converter's snapshot has no machine field: the table reads this
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Dan Dare II dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.set_art(lambda a: ram[a - RAM])
        self.ram = bytes(ram)               # the game as it starts: the unit cases' ground
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.info = tailplace.place(self, snap, keep_printer_buffer=True)    # writes the tail's restore into self.page
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(PAGE), HOOK_PAGE // 2: self.pages[HOOK_PAGE] + bytes(PAGE)}
        self.extra_banks.update(self.art.banks())
        self.start_pictures = recipe(self.outline, self.cmap)


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/dan_dare_ii_mekon_s_revenge_colours.json'      # a painted colour map; none yet: the colours above


RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=tuple(range(PAT_PAGE // 2, PAT_PAGE // 2 + 4)), count=64 * ((PICS + PER_PAGE - 1) // PER_PAGE), body=BODY, inside=INSIDE,
                          outline=OUTLINE, bare=()),
            'note': 'key = picture number:line,byte of the picture; eight values 1-15, 0 = the default'}

scenery_map = scenerypaint.ula_map


def map_key(k):
    a, at = k.split(':')
    y, b = at.split(',')
    return int(a), int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    if not os.path.exists(p):
        return {}
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: every picture's dots."""
    d = hashlib.md5(bytes(peek(PICTURES + i) for i in range(PICS * PICLEN)))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'dan_dare_ii-1: picture:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None, outline=True):
    from .recolour import banks
    have = banks(nex)
    ram, p = bytearray(have[5] + have[2] + have[0]), Patch(cmap=cmap, outline=outline)
    rom = p.syms['ROM_ORG'] - PAGE
    if have.get(ALT_PAGE // 2, b'')[rom:rom + len(p.rom_code)] != p.rom_code or HOOK_PAGE // 2 not in have:
        raise ValueError('not a Dan Dare II sprite build of this version')
    for a, old, new in p.sites:
        ram[a - RAM:a - RAM + len(new)] = old
    p.set_art(lambda a: ram[a - RAM])
    p.start_pictures = recipe(outline, cmap)
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the start-up recipe made again with the colours"""
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    out, changed = startpics.repaint(nex, p, p.art.banks())
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint): the picture's number."""
    return {'%d' % n: ('at', [(x, y, 64 * (n // PER_PAGE) + 6 * (n % PER_PAGE) + i) for i, (x, y) in enumerate(SPOTS)])   # not-address
            for n in range(PICS)}


class PlainPatch(tailplace.PlainAltrom):
    def __init__(self):
        tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)


def build(z80, out, name, say=print):
    """The plain build (Sinclair's ROM as its alt ROM), the sprite build and the two option builds (no outlines; shot lines
    cutting figures), with their boot checks.
    -> (ok, the sprite patch applied)"""
    from . import z80tonex as zt
    good, cmap, main = True, colour_map(), None
    for label, tail, patch in (('Plain', '', PlainPatch()), ('Sprites', '_sprites', Patch(cmap=cmap)),
                               ('No outline', '_nooutline', Patch(cmap=cmap, outline=False)),
                               ('Shot cuts', '_shotcut', Patch(cmap=cmap, shot_cut=True))):
        path = os.path.join(out, name + tail + '.nex')
        if not tail:
            patch.uses_printer_buffer = True        # the tail restore: the stub keeps 0x5B00-0x5BFF as the snapshot has it
        zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        bad = tailplace.boot_check(path, z80, patch) + tailplace.boot_check(path, z80, patch, nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path), md5, 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        good = good and not bad
        if tail == '_sprites':
            main = patch
            say(tailplace.line(patch.info))
    return good, main


def unit_tests(patch, *x, **k):
    from . import dan_dare_ii_mekon_s_revenge_check as ck
    return ck.unit_tests(patch, *x, **k)


def verify(patch, rzx_path, *x, **k):
    from . import dan_dare_ii_mekon_s_revenge_check as ck
    return ck.verify(patch, rzx_path, *x, **k)


CUT_FRAMES = 4000       # not-address: frames of the recording the option's build is replayed for


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's)."""
    return checker.chk.c['T original'], checker.chk.c['T build']


def auto(a, z80, name, out, say):
    from . import dan_dare_ii_mekon_s_revenge_check as ck
    from . import lookcheck, runchecks, spritecheck, visiblecheck
    from . import z80tonex as zt
    say('Game      : %s' % name)
    say('Engine    : %s (the game\'s own dots stay; every figure a sprite over them, pictures made at start-up)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d pictures, %d patterns, made at start-up' % (PICS, 6 * PICS))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        toggles = dict(figoutline.toggle(name + '_nooutline.nex'))
        toggles[CUT_MENU] = {'logic': False, 'what': CUT_WHAT, 'default': name + '_shotcut.nex', 'loading': None, 'colours': {}}
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    cut = Patch(cmap=patch.cmap, shot_cut=True)
    cut.apply(zt.load_snapshot(z80))
    quick = getattr(a, 'quick', None)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = ck.verify(patch, r, stop=quick, collect=2)
        chk = ck.verify.last
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['draws'] or not c['figures']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, chk.seen, declared='')
        if chk.seen.without or not chk.seen.figures:
            fails['figures without a sprite'] = chk.seen.without
        looks = lookcheck.own(runchecks.RUN, chk.own, source='data')
        if chk.own.wrong or not chk.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = ck.unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases, %d pictures at the edges, %d interrupts inside a hook -> %s' % (
            u['unit cases'], u['pictures'], u['interrupts inside a hook'],
            'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict((k, v) for k, v in u.items() if k.endswith('!'))))
        say('Verify    : %s  %d frames; %s; %d figures (%s), %d cut; %d sprite dots; most sprites %d; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[v], v) for v in NAMES.values()), c['figures'],
            ', '.join('%s %d' % (k[9:], c[k]) for k in sorted(c) if k.startswith('figures: ')), c['figures cut'],
            c['sprite dots compared'], c['most sprites'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            figures whole under the shot lines: %d screen bytes written by a shot inside a figure\'s box' % (
            c['bytes a shot writes in a figure\'s box']))
        say('            T added by the hooks (28 MHz, as 3.5 MHz T), most: %s; stack %d bytes' % (
            ', '.join('%s %d' % (v, c['T most ' + v]) for v in NAMES.values() if c[v]), c['stack, most bytes']))
        say('            ' + looks)
        for k, v in list(ex.items()) + list(ck.UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:300]))
        if not i:
            outcomes = {}
            for n, p in ck.negative_patches(z80):
                bad = sorted(k for k in ck.unit_tests(p, states, enough=3) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-1] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            n = sum(c[v] for v in NAMES.values()) * 768          # not-address: colour cells
            ok = visiblecheck.report(runchecks.RUN, 'colour bytes at every patched place: the build writes none', n, 0, 0,
                                     original_zero_reason='the figure routine writes no colour byte: the game paints no cells for a figure'
                                     ).get('status') != 'fail' and ok
        ok = ok and not fails
        cc = ck.verify(cut, r, stop=min(quick or CUT_FRAMES, CUT_FRAMES))[0]
        bad = {k: v for k, v in cc.items() if k.endswith('!')}
        if not cc['bytes a shot writes in a figure\'s box']:
            bad['no shot crossed a figure'] = 1
        cu = ck.unit_tests(cut, states)
        bad.update({k: v for k, v in cu.items() if k.endswith('!')})
        say('Option    : %s: %d frames of the recording, %d shot calls, %d bytes cut from figures, T added most %d; '
            '%d unit cases -> %s' % (CUT_MENU, cc['frames'], cc[NAMES[SHOTS]], cc['bytes a shot writes in a figure\'s box'],
                                     cc['T most ' + NAMES[SHOTS]], cu['unit cases'], 'IDENTICAL' if not bad else 'FAILED %s' % bad))
        ok = ok and not bad
    if not a.rzx:
        say('Verify    : no recording: build only')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
