"""WWF WrestleMania (Ocean 1991, 128K tape): the two wrestlers as solid hardware sprites, the opponents from memory.
Facts and design: games/wwf_wrestlemania.md; hooks: asm/wwf_wrestlemania_hooks.asm; the game's places: docs/sites/wwf_wrestlemania.json and the
patch lists in docs/profiles/wwf_wrestlemania.json (no game address stands in this module).

The game loads its parts by name through one block routine of its loader; the tape's blocks lie in Next pages and that routine is answered from
them. The match program is loaded again for every new game: the hooks are put in each time it has loaded. The pictures (4 bits a dot: body, inside,
outline, an entry each) are made by the hooks when an opponent has loaded, from the banks the game keeps its two wrestlers in.

Verify (nexclash/wwf_wrestlemania_check.py): original and build play a match side by side, each on its own; registers and memory are compared at every
patched place, the shown screen dot by dot at every flip.
"""
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, scenerypaint, sitetable, tailplace, tapeset

GAME = 'wwf_wrestlemania'
T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
PAINT_ROOM = 8 * PAGE           # the colour map's bytes: 8 pages
ALT_PAGE, HOOK_PAGE, TAPE_PAGE, PIC_PAGE, PAINT_PAGE = 24, 26, 28, 56, 84       # not-address: Next pages (the asm's)
TAIL_ROM, REGS_ROM = 0x3C98, 0x3CCD     # not-address: the start-up tail (53 bytes) and its registers (20): zeros of the 128K's ROM 1
KEYPAD = 0x386E                 # not-address: from here to those zeros the 128K's ROM 1 has its keypad code; empty in the 48K's ROM
BLOCKS, FIRST = 50, 13          # data blocks served (25 files, each a header and its data) and the tape's blocks before them (the boot)
SETS = [['8d366de540d0d61412fd3de9908f795a']]           # the accepted tapes (MD5)
FILES = ('BOOT', 'LOADER', 'S', 'FT0', 'FT2', 'FT3', 'FT4', 'FT5', 'FT6', 'FT7', 'LC0', 'LC2', 'LC5', 'LC7', 'W01', 'W02', 'W11', 'W12', 'W21', 'W22',
         'W31', 'W32', 'W41', 'W42', 'W51')
STANDS = 28                     # the block the tape stands at when the match program has loaded: the first opponent's
BODY, INSIDE, OUTLINE = 1, 2, 3         # entries of a wrestler's sixteen
# the wrestlers by the game's own choice: three to play as, then the five opponents in their order; each has sixteen colours of its own
KINDS = ('hogan', 'warrior', 'bulldog', 'opponent1', 'opponent2', 'opponent3', 'opponent4', 'opponent5')
BLACK = (0, 0, 0)
TAN, BROWN, PALE, DARK = (6, 4, 3), (3, 2, 1), (4, 5, 6), (2, 2, 4)              # nine-bit colours, 0-7 each
LOOKS = {k: (TAN, BROWN, BLACK) if i < 3 else (PALE, DARK, BLACK) for i, k in enumerate(KINDS)}          # body, black inside, outline
FREE = ((0, 0, 0), (7, 7, 7), (5, 5, 5), (3, 3, 3), (7, 0, 0), (7, 4, 0), (7, 7, 0), (0, 6, 0), (0, 7, 7), (0, 3, 7), (0, 0, 7), (5, 0, 5))    # for painting
WIDE, HIGH, SIZE = 3, 21, 126   # a picture: bytes across, lines; ink and mask
PICTURES = tuple(range(92)) + tuple(range(110, 120))    # the numbers the game's lists of parts use
CMP = hooklib.CMP_R             # all registers but T, MEMPTR; R too


PICTURE_FILES = ('FT3', 'FT4', 'FT6', 'W02', 'W12', 'W22', 'W32', 'W42')       # the tape's wrestler pictures: three to play as, five opponents


def look_pictures(snapshot):
    """For the look check: the parts of every wrestler -> [(name, ink, body, line, mask)], sets of dots: the white dots; all the figure without
    its ring; the dots the build shows in one colour (the body: the white dots); all the game draws there. The pictures come from the tape, not
    from the start state: the tape beside the snapshot, else the reference folder's. No tape: no pictures."""
    name, np = GAME + '.tzx', _np()
    for d in (os.path.dirname(os.path.abspath(snapshot)), os.path.join(os.environ.get('NEXCLASH_REFERENCE', ''), GAME)):
        if os.path.isfile(os.path.join(d, name)):
            tape = blocks([os.path.join(d, name)])
            break
    else:
        return []
    dots = lambda m: frozenset((int(x), int(y)) for y, x in zip(*m.nonzero()))       # noqa: E731
    out = []
    for head, packed in zip(tape[::2], tape[1::2]):
        file = head[:8].decode('latin-1').strip()
        if file not in PICTURE_FILES:
            continue
        data = unpack(packed)
        for n in (n for n in PICTURES if SIZE * (n + 1) <= len(data)):
            q = np.frombuffer(data[SIZE * n:SIZE * (n + 1)], np.uint8).reshape(HIGH, 2 * WIDE)
            ink, shape = np.unpackbits(q[:, :WIDE], axis=1) > 0, np.unpackbits(q[:, WIDE:], axis=1) == 0
            shape = np.pad(shape | ink, 1)
            inner = shape[1:-1, 1:-1] & shape[:-2, 1:-1] & shape[2:, 1:-1] & shape[1:-1, :-2] & shape[1:-1, 2:]
            if shape.any():
                out.append(('%s:%d' % (file, n), dots(ink), dots(ink | inner), dots(ink), dots(shape[1:-1, 1:-1])))
    return out


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_wwf_wrestlemania(snap):
    return T.accepts(snap)


def num(v):
    return int(v, 16)


def pick(ts):
    """The 50 blocks of a tape, without flag and parity byte"""
    data = [bytes(b[1:-1]) for file in ts.blocks for b in file][FIRST:FIRST + BLOCKS]
    names = tuple(b[:8].decode('latin-1').strip() for b in data[::2])
    if names != FILES or any(int.from_bytes(h[8:10], 'little') != len(d) for h, d in zip(data[::2], data[1::2])):
        raise ValueError('the tape does not hold the game\'s 25 files in their order: %s' % (names,))
    return data


def blocks(paths):
    ts, _which = tapeset.load(paths, SETS)
    return pick(ts)


def unpack(d):
    """A file as the loader unpacks it: a run is count, value and the two marks that stand in the last four bytes"""
    mark, d, out, i = bytes((d[-3], d[-4])), d[:-4], bytearray(), 0
    while i < len(d):
        if d[i + 2:i + 4] == mark:
            out += bytes([d[i + 1]]) * (d[i] or 256)
            i += 4
        else:
            out.append(d[i])
            i += 1
    return bytes(out)


def spread(parts):
    """128 bytes of a wrestler: four dots -> two pattern bytes, for body, inside and outline"""
    out = bytearray()
    for v in parts:
        for n in range(16):
            d = [v if n >> 3 - k & 1 else 0 for k in range(4)]
            out += bytes((d[0] << 4 | d[1], d[2] << 4 | d[3]))
    return bytes(out).ljust(128, b'\0')


def entries(parts):
    """The hooks' table of a wrestler -> the three entries it was made of"""
    return tuple(parts[32 * i + 31] & 15 for i in range(3))


def palettes():
    out = b''
    for i in range(16):
        look = LOOKS[KINDS[i]] if i < len(KINDS) else (BLACK,) * 3
        for r, g, b in (BLACK,) + look + FREE:
            out += bytes((r << 5 | g << 2 | b >> 1, b & 1))
    return out


def paint_pages(cmap):
    """{(wrestler, picture, line, byte): eight entries} -> the hooks' paint pages, by banks: a word for each picture, then its painted bytes"""
    out, by = bytearray(len(KINDS) * 224), {}                   # not-address: 112 words a wrestler
    for (k, n, y, b), v in sorted(cmap.items()):
        if any(v):
            by.setdefault((k, n), []).append(bytes((y, b)) + bytes(v[i] << 4 | v[i + 1] for i in (0, 2, 4, 6)))
    for (k, n), rows in by.items():
        at = KINDS.index(k) * 224 + 2 * (n if n < 92 else n - 14)               # not-address: as the hooks count
        out[at:at + 2] = len(out).to_bytes(2, 'little')
        out += bytes([len(rows)]) + b''.join(rows)
        if len(out) > PAINT_ROOM - 1:
            raise ValueError('a colour map of more than %d bytes: the paint pages hold no more' % PAINT_ROOM)
    return [bytes(out[i:i + RAM]).ljust(RAM, b'\0') for i in range(0, PAINT_ROOM, RAM)]


class Patch:
    name = 'WWF WrestleMania wrestlers -> hardware sprites; the tape served from memory'
    uses_printer_buffer = True          # the game keeps its choices and texts there
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside the game's memory
    tail_in_rom = tail_addr = TAIL_ROM

    def __init__(self, tape, prof=None, cmap=None, poke=None, outline=True, drop=(), looks=None):
        """tape: the 50 blocks. poke: {label or (label, offset): bytes}, drop: trampolines left out (planted faults)"""
        self.prof, self.cmap, self.poke, self.outline, self.drop = prof or load_profile(), cmap or {}, dict(poke or {}), outline, drop
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.code, self.setup = (bytes.fromhex(h[k]) for k in ('rom', 'code', 'setup'))
        self.tape, self.extra_banks = tape, {}
        self.parts = looks or {k: (BODY, INSIDE, OUTLINE if outline else 0) for k in KINDS}
        tailplace.bring_rom128(self, ALT_PAGE, REGS_ROM)
        y, high = self.syms, bytearray(self.page)
        at = y['ROM_ORG'] - PAGE
        if not KEYPAD <= y['ROM_ORG'] <= TAIL_ROM - len(self.rom_code) or any(high[TAIL_ROM - PAGE:REGS_ROM - PAGE + 20]):     # not-address: registers
            raise ValueError('the hooks\' or the start-up\'s place in the 128K\'s ROM 1 is not as expected')
        high[at:at + len(self.rom_code)] = self.rom_code
        self.page = bytes(high)
        to = lambda s: self.syms[s].to_bytes(2, 'little')          # noqa: E731
        self.match = [(num(q['at']), bytes.fromhex(q['bytes']), ((b'\xcd' if q['op'] == 'call' else b'\xc3') + to(q['to'])).ljust(len(q['bytes']) // 2, b'\0'))
                      for q in self.prof['match'] if q['to'] not in drop]
        self.prompts, self.front = ([(num(q['at']), bytes.fromhex(q['bytes']), bytes.fromhex(q['new'])) for q in self.prof[k]] for k in ('prompts', 'front'))
        self.loader = [(S(n), T.expected(n)[:3], b'\xc3' + to(t)) for n, t in
                       (('local.tape', 't_load'), ('local.loaded.game', 't_code'), ('local.loaded.front', 't_front')) if t not in drop]
        self.sites = self.loader + self.front   # what the start state's memory gets; the rest when the files have loaded
        self.set_banks()

    def set_banks(self):
        y, page = self.syms, bytearray(self.code).ljust(PAGE, b'\0')

        def put(name, data, room=None):
            at = y[name] if isinstance(name, str) else y[name[0]] + name[1]
            if room and len(data) > room:
                raise ValueError('%s: %d bytes for %d' % (name, len(data), room))
            page[at:at + len(data)] = data
        table, at = b'', 0
        for b in self.tape:
            table += bytes([TAPE_PAGE + at // PAGE]) + (PAGE + at % PAGE).to_bytes(2, 'little') + len(b).to_bytes(2, 'little')
            at += len(b)
        put('tape', table)
        rows = lambda sites: b''.join(a.to_bytes(2, 'little') + bytes([len(new)]) + new for a, _o, new in sites) + bytes(2)          # noqa: E731
        put('l_code', rows(self.match + self.prompts), y['l_front'] - y['l_code'])
        put('l_front', rows(self.front), y['list0'] - y['l_front'])
        put('keeps', b''.join(bytes(sum(0 if n >> 3 - k & 1 else 0xF0 >> 4 * (k & 1) for k in (i, i + 1)) for i in (0, 2)) for n in range(16)))
        for i, k in enumerate(KINDS):
            put(('entries', 128 * i), spread(self.parts[k]))
        for name, data in self.poke.items():
            put(name, data)
        tape = b''.join(self.tape)
        self.banks = {ALT_PAGE // 2: self.page + self.altrom_low[1], HOOK_PAGE // 2: bytes(page) + bytes(PAGE)}
        self.banks.update({TAPE_PAGE // 2 + i // RAM: tape[i:i + RAM].ljust(RAM, b'\0') for i in range(0, len(tape), RAM)})
        if max(self.banks) >= PIC_PAGE // 2:
            raise ValueError('the tape runs into the pictures\' pages')
        self.banks.update({PAINT_PAGE // 2 + i: d for i, d in enumerate(paint_pages(self.cmap))})
        setup, at = bytearray(self.setup), y['colours'] - y['SETUP_ORG']
        setup[at:at + 512] = palettes()         # not-address: 256 colours
        self.stub_extra = bytes(setup)

    def patch_ram(self, ram):
        """ram: 0x4000 up. In a match: that program's sites too (the checks start there)"""
        get = lambda a, n: bytes(ram[a - RAM:a - RAM + n])        # noqa: E731
        inside = bool(self.match) and all(get(a, len(old)) == old for a, old, _n in self.match)
        for a, old, new in (self.match + [s for s in self.prompts if get(s[0], 1) == s[1]] if inside else self.sites):
            if get(a, len(old)) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        return inside

    def apply(self, snap):
        if not snap.is128 or not snap.port7ffd & 0x10:
            raise ValueError('WWF WrestleMania patch expects the 128K snapshot with ROM 1 paged')
        bank = snap.port7ffd & 7
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[bank])

        class View:                     # the converter's snapshot has no machine field: the table reads this
            machine = '128K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the WWF WrestleMania start state: %s' % (bad[:1],))
        self.patch_ram(ram)
        snap.banks[5], snap.banks[2] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM])
        self.extra_banks = dict(self.banks)


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/wwf_wrestlemania_colours.json'  # a painted colour map; none yet: the colours above
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='made by the hooks when an opponent has loaded', kinds=KINDS, body=BODY, inside=INSIDE, outline=OUTLINE),
            'note': 'key = wrestler:picture:line,byte (line 0-20, byte 0-2 of the picture as it faces unturned); eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    who, n, at = k.split(':')
    y, b = at.split(',')
    if who not in KINDS or int(n) not in PICTURES or not (0 <= int(y) < HIGH and 0 <= int(b) < WIDE):
        raise ValueError('no such place in a picture: %s' % k)
    return who, int(n), int(y), int(b)


def keyed(cmap):
    return {map_key(k) if isinstance(k, str) else k: v for k, v in (cmap or {}).items()}


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return keyed(coloursheet.load(p)) if os.path.exists(p) else {}


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: the loader every picture file comes through, as the start state holds it."""
    d = hashlib.md5(b''.join(bytes(peek(S(n) + i) for i in range(len(T.expected(n)))) for n in ('local.loaded.game', 'local.prompt.key')))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'wwf_wrestlemania-1: wrestler:picture:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the paint pages are written anew"""
    from . import recolour as rc
    new, changed = rc.splice(nex, {PAINT_PAGE // 2 + i: d for i, d in enumerate(paint_pages(keyed(cmap)))})
    return new, {'banks changed': changed, 'map entries': len(cmap)}


def dress_figures(nex, rules):
    """The rules of a paint file's "figures" on a finished build: the entries each wrestler's dots are made with"""
    from . import recolour as rc
    bank = bytearray(rc.banks(nex)[HOOK_PAGE // 2])
    at = int(load_profile()['hooks']['syms']['entries'], 16)
    if any(':' in k for k in rules):
        raise ValueError('figures: rules go by wrestler; single pictures are painted in the entries')
    for i, k in enumerate(KINDS):
        have = dict(zip(('body', 'inside', 'outline'), entries(bank[at + 128 * i:at + 128 * i + 96])))
        have.update(rules.get('*', {}))
        have.update(rules.get(k, {}))
        bank[at + 128 * i:at + 128 * i + 128] = spread((have['body'], have['inside'], have['outline']))
    return rc.splice(nex, {HOOK_PAGE // 2: bytes(bank)})[0]


class Plain(tailplace.Plain128):
    """The conversion alone with the 128K's ROMs; the start-up tail in ROM 1's zeros, as in the sprite build"""
    tail_in_rom, tail_addr, uses_printer_buffer = TAIL_ROM, TAIL_ROM, True

    def __init__(self):
        tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)
        tailplace.bring_rom128(self, self.PAGE, REGS_ROM)


class Served(Patch):
    """The original's look with the tape served from memory: a player's plain build plays every match"""
    name = 'WWF WrestleMania as it was; the tape served from memory'

    def __init__(self, tape, **k):
        Patch.__init__(self, tape, **k)
        self.match = []
        self.set_banks()


def build(z80, out, name, tape, say=print):
    """The plain build (the 128K's ROMs, the tape served), the sprite build and the one without outlines, with their boot checks -> (ok, the sprite patch)"""
    from . import z80tonex as zt
    good, cmap, main = True, colour_map(), None
    for label, tail, patch in (('Plain', '', Served(tape)), ('Sprites', '_sprites', Patch(tape, cmap=cmap)),
                               ('No outline', '_nooutline', Patch(tape, cmap=cmap, outline=False))):
        path = os.path.join(out, name + tail + '.nex')
        zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        bad = tailplace.boot_check(path, z80, patch) + tailplace.boot_check(path, z80, patch, nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path), md5, 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        good = good and not bad
        if tail == '_sprites':
            main = patch
    return good, main


# ---- proof --------------------------------------------------------------------------------------------------------------------

PACE_FLOOR = 0.96               # every third of every recording
VIS_METHOD = 'colour cells of the shown screen at every flip and every step of the wipe: the build\'s screen memory against the original\'s, the two side by side'
VIS_REASON = 'the wrestlers never colour a cell: they are drawn over the ring in its own colours'


def verify(patch, rzx_path, stop=None, collect=0, progress=None, **k):
    from . import wwf_wrestlemania_check as ck
    return ck.verify(patch, rzx_path, stop, collect, progress, **k)


def unit_tests(patch, path, **k):
    from . import wwf_wrestlemania_check as ck
    return ck.unit_tests(patch, path, **k)


def hook_times(checker):
    """(original, build): T from the second flip to the last. The original's frames are the recording's own interrupts (its simulated T lacks the
    128K's contention: 68,100 of 70,908 a frame). The first pass is left out: a recording begins inside a match, so the pictures are made there, once;
    in the game that happens when an opponent has loaded"""
    t = checker.times[1:]
    return ((t[-1][0] - t[0][0]) * checker.FRAME, round(t[-1][2] - t[0][2])) if len(t) > 1 else (0, 0)


def thirds(times):
    """The pace of each third of a match, the first pass left out (hook_times): the original's frames over the build's"""
    from . import wwf_wrestlemania_check as ck
    times = times[1:]
    n = len(times) - 1
    if n < 3:
        return []
    cut = [times[i * n // 3] for i in range(4)]
    return [(b[0] - a[0]) * ck.FRAME / (b[2] - a[2]) for a, b in zip(cut, cut[1:])]


def delivery_tests(start, tapes):
    """The game from the player's tape: the front end, all five matches, the ending, a lost game and the next one; the two other wrestlers. -> Counter, ! = failure"""
    import collections
    from . import designsim, wwf_wrestlemania_check as ck
    tape, c = blocks(tapes), collections.Counter()
    ck.delivery(Patch(tape), designsim.openstart(start), tape, c)
    for who in ('warrior', 'bulldog'):
        ck.delivery(Patch(tape), designsim.openstart(start), tape, c, who, 1, ending=False, second=False)
    return +c


def auto(a, z80, name, out, say):
    import collections
    import time
    from . import lookcheck, runchecks, spritecheck, visiblecheck, wwf_wrestlemania_check as ck
    quick, rzxs, tapes = getattr(a, 'quick', None), list(a.rzx or []), list(getattr(a, 'tape', None) or [])
    tape = blocks(tapes)
    told = lambda c: ', '.join('%s %d' % kv for kv in sorted(c.items()))                       # noqa: E731
    failed = lambda c: [k for k, v in c.items() if k.endswith('!') and v]                      # noqa: E731
    say('Game      : %s' % name)
    say('Engine    : %s (the two wrestlers as solid sprites; the tape served from memory)' % GAME)
    ok, patch = build(z80, out, name, tape, say)
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': figoutline.toggle(name + '_nooutline.nex')}, f, indent=1)
    say('Outline   : NXC option "%s" (%s_nooutline.nex)' % (figoutline.MENU, name))

    t = time.time()
    c = delivery_tests(z80, tapes)
    ok = ok and not failed(c) and c['opponents loaded'] > 5
    say('Delivery  : %s -> %s (%.0f s)' % (told(c), 'FAILED' if failed(c) else 'PASSED', time.time() - t))
    c, wrong = ck.rom_own(patch)
    ok = ok and not failed(c)
    say('ROM image : %s -> %s' % (told(c), 'FAILED %s' % wrong[:6] if wrong else 'PASSED'))

    tally = lookcheck.Own(), spritecheck.Passes()
    cells, drawn = 0, collections.Counter()
    for r in rzxs:
        t = time.time()
        c, ex = ck.verify(Patch(tape), r, stop=quick, tally=tally)
        k = ck.verify.last
        fails, pace = {q: c[q] for q in failed(c)}, thirds(k.times)
        if not c['pictures with figures'] or not c['sprite dots compared']:
            fails['nothing checked'] = 1
        if not pace or min(pace) < PACE_FLOOR:
            fails['pace below %.2f' % PACE_FLOOR] = 1
        cells += c['colour cells']
        drawn.update(k.figures)
        say('Verify    : %s %d frames; %d flips, %d steps of the wipe; %d sprite dots; most sprites %d, on a line %d; longest work %.2f of 3 frames; pace by thirds, the first pass left out (the pictures are made in it, once: %.0f frames), %s -> %s (%.0f s)' % (
            os.path.basename(r), c['frames'], c['flip'], c['wipe'], c['sprite dots compared'], c['most sprites'], c['most sprites on a line'],
            max(k.build.work[2:] or [0]) / ck.FRAME, max(k.build.work[:2] or [0]) / ck.FRAME, ', '.join('%.4f' % v for v in pace), 'FAILED %s' % fails if fails else 'IDENTICAL', time.time() - t))
        for q, v in ex.items():
            if q != 'picture':
                say('            %s: %s' % (q, str(v[:3])[:220]))
        ok = ok and not fails
    if not rzxs:
        say('Verify    : no recording: build and delivery only')
    else:
        t = time.time()
        for r in rzxs[:1]:
            c, ex = ck.under(Patch(tape), r, tally=tally)
            ok = ok and not failed(c)
            say('Covered   : the wrestlers set under everything drawn over them: %d flips, %d sprite dots -> %s (%.0f s)' % (
                c['flip'], c['sprite dots compared'], 'FAILED %s' % str(ex)[:200] if failed(c) else 'IDENTICAL', time.time() - t))
        say('            wrestlers drawn: %s' % ', '.join(sorted(str(v) for v in drawn)))
        say('            ' + spritecheck.report(runchecks.RUN, tally[1]))
        say('            ' + lookcheck.own(runchecks.RUN, tally[0], source='screen'))
        ok = ok and not tally[0].wrong and bool(tally[0].figures) and not tally[1].without
        vis = visiblecheck.report(runchecks.RUN, VIS_METHOD, cells, 0, 0, VIS_REASON)
        ok = ok and vis['status'] != 'fail'

        t = time.time()
        total = collections.Counter()
        for r in rzxs:
            for kw in ({'rounds': 1 if quick else 6}, {'rounds': 1, 'outline': False}):
                total.update(ck.unit_tests(Patch(tape, outline=kw.pop('outline', True)), r, **kw))
        total.update(ck.painted(tape, rzxs[0]))
        ok = ok and not failed(total) and total['unit cases'] > 0
        say('Unit      : %d made-up pictures of the ring, %d parts of all pictures of %d matches at every edge, %d coverings, %d steps of the wipe, %d painted bytes -> %s (%.0f s)' % (
            total['unit cases'], total['unit pictures'], len(rzxs), total['unit coverings'], total['unit wipes'], total['painted bytes'],
            'FAILED %s' % failed(total) if failed(total) else 'PASSED', time.time() - t))

        t = time.time()
        outcomes = ck.planted(tape, rzxs[0], z80, say=lambda line: say('Negative  :' + line))
        runchecks.negatives(runchecks.RUN, outcomes)
        ok = ok and all(outcomes.values())
        say('Negative  : %d of %d planted faults caught (%.0f s)' % (sum(outcomes.values()), len(outcomes), time.time() - t))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
