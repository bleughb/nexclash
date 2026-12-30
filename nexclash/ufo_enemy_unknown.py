"""UFO: Enemy Unknown (1995, TR-DOS disk, 128K) - engine 'ufo_enemy_unknown'. Plain: the disk and the saved games; Patch: the figures in colour on Layer 2.

Facts and decisions: games/ufo_enemy_unknown.md; code: asm/ufo_enemy_unknown_hooks.asm; places: docs/sites.

The game stands whole in memory at its question "load from disk (Y/N)?"; from then on it reads 25 blocks of 16 KB from the disk (pictures of the
encyclopaedia, the ground of every battle, the end picture) and reads and writes one saved game. The build carries the sectors those blocks lie in
in Next pages and answers the loader's own sector reader from there; the saved game goes to the card (sdsave.EngineTape).
"""
import hashlib
import json
import os

from . import diskset, hooklib, hwaddr, sdsave, sitetable, startpics, tailplace, z80tonex as zt

GAME = 'ufo_enemy_unknown'
T = sitetable.load(GAME)


def S(n):
    return T.site('local.' + n)


PAGE = hwaddr.BANK_SIZE // 2
SECTOR = 256                                    # not-address: bytes of a sector
PG_DISK, FIRST = 50, 630                        # not-address: Next page and disk sector of the first byte kept (asm: the same)
KEPT = 1008                                     # not-address: sectors kept: blocks 2-26, up to a whole number of pages
TAIL = sdsave.TAIL_ROM                          # the start-up's tail runs from the alt ROM: nothing of it in the game's memory
CMP = hooklib.CMP_R                             # every register, R too: all but T, MEMPTR
JP, CALL = 0xC3, 0xCD                           # not-address: instructions
RECORD = 0x700                                  # not-address: bytes of a saved game


def load_profile():
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '.json')) as f:
        return json.load(f)


def is_ufo_enemy_unknown(snap):
    return T.accepts(snap)


def blocks(bank0):
    """The loader's table -> {block: its first sector}, counted from the disk's start"""
    at = S('loader.table') & 0x3FFF             # not-address: in the bank
    t = bytes(bank0[at:at + 54])[::-1]          # not-address: 27 words, last byte first
    return {k: t[2 * k + 1] * 16 + t[2 * k] for k in range(2, 27)}               # not-address: blocks; sectors of a track


def disk(path):
    """The sectors the build keeps, from a .trd (or an .scl that holds them): the disk is known by them (nexclash/diskset.py)"""
    return diskset.load([str(path)], T.data['disks'])[0].part(FIRST, KEPT)


class Plain(tailplace.PlainAltrom):
    """The original game, its own drawing, screen and pace: only the disk is answered from memory and the saved game goes to the card."""
    name = 'UFO: Enemy Unknown, the original with its disk in memory and saved games on the card'
    tail_addr = TAIL

    def __init__(self, disk_path, tap='UFO.TAP', poke=None):
        tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)
        self.tail_in_rom, self.slot1 = TAIL, (self.PAGE, sdsave.REGBLOCK)   # tail and register block: room the ROM leaves empty
        self.altrom = (self.ORG, sdsave.REGBLOCK + 20)                      # not-address: the register block's 20 bytes
        h = load_profile()['hooks']
        self.code = {k: bytes.fromhex(h[k]) for k in ('load', 'save', 'after')}
        self.code.update(poke or {})
        part = disk(disk_path)
        self.pages = {PG_DISK + i: part[i * PAGE:(i + 1) * PAGE].ljust(PAGE, b'\0') for i in range(-(-len(part) // PAGE))}
        blank = bytes(PAGE)
        for b in {p // 2 for p in self.pages}:
            self.extra_banks[b] = self.pages.get(2 * b, blank) + self.pages.get(2 * b + 1, blank)
        self.sites = self.game_sites()
        self.prepare()
        sdsave.add_to_engine(self, self.card(), tap, tape=False)                 # a disk game: no save on the card = no tape to wait for

    def prepare(self):
        """What stands in the build before the card's module comes to it"""

    def game_sites(self):
        """-> [(address, original bytes, the build's)] in banks 5 and 2"""
        old = lambda n, k: T.expected('local.' + n)[:k]
        out = [(S('save.main'), old('save.main', len(self.code['save'])), self.code['save']),
               (S('save.prompt'), old('save.prompt', len(self.code['after'])), self.code['after']),
               (S('after'), old('after', 3), bytes((JP,)) + (S('save.prompt') + 2).to_bytes(2, 'little')),
               (S('load.home'), old('load.home', 3), bytes(3)),
               (S('load.prompt'), old('load.prompt', 3), bytes((JP,)) + S('load.main').to_bytes(2, 'little')),
               (S('disk2.prompt'), old('disk2.prompt', 3), bytes((CALL,)) + S('blank').to_bytes(2, 'little'))]
        return out

    def card(self):
        """The saved game's two entries (sdsave)"""
        n = len(self.code['save'])
        return [sdsave.EngineTape('save', S('save.main') + n, hwaddr.SCREEN, RECORD, T.expected('local.save.main')[n:]),
                sdsave.EngineTape('load', S('load.read'), hwaddr.SCREEN, RECORD, T.expected('local.load.read'), then=S('load.rest'))]

    def apply(self, snap):
        if not is_ufo_enemy_unknown(snap):
            raise ValueError('Not the supported UFO: Enemy Unknown start state')
        first = blocks(snap.banks[0])
        if min(first.values()) < FIRST or max(first.values()) + 64 > FIRST + KEPT:              # not-address: sectors of a block
            raise ValueError('the loader\'s table points outside the sectors kept')
        for a, old, new in self.sites:
            q = 5 if a < 0x8000 else 2          # not-address: the bank that stands there
            b = bytearray(snap.banks[q])
            o = a & 0x3FFF                      # not-address: in the bank
            if bytes(b[o:o + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            b[o:o + len(new)] = new
            snap.banks[q] = bytes(b)
        b, code = bytearray(snap.banks[0]), self.code['load'][::-1]             # the loader lies backwards in bank 0
        o = (S('loader.store') & 0x3FFF) + len(T.expected('local.loader.store')) - len(code)        # not-address: in the bank
        b[o:o + len(code)] = code
        snap.banks[0] = bytes(b)


# ---- the figures ------------------------------------------------------------------------------------------------------------------
PG_CODE, PG_MASK, PG_PIC, RECIPE_BANK = 16, 18, 40, 41         # not-address: Next pages (asm: the same); the bank of the start-up recipe
WIDE, HIGH, MASKS = 18, 26, 39                  # not-address: a ready picture with its margin; pairs of masks a page
BODY, INSIDE, LINE = 1, 2, 3                    # a picture's entries of its kind's 16 colours; 4-15 are free for painting
KINDS = ('soldier', 'person1', 'person2', 'person3', 'person4', 'person5', 'person6', 'thing', 'blast')
BLACK, CLEAR = 0x00, 0xE3                       # not-address: colours as RRRGGGBB; CLEAR = the transparent one
BLUE, RED, MAGENTA = 0x02, 0xA0, 0xA2           # not-address: the Spectrum's own, not bright
SMOKE = 0x92                                    # not-address: a calm grey for blasts: no ground has it, it shows on all six
COLOUR = {'soldier': BLUE, 'person1': MAGENTA, 'person2': RED, 'person3': MAGENTA, 'person4': RED, 'person5': RED, 'person6': MAGENTA,
          'thing': RED, 'blast': SMOKE}                 # no ground of the game has one of these
JUMPS = (('tile.full', 's_full'), ('tile.left', 's_left'), ('tile.right', 's_right'), ('figure.plot', 's_fig'), ('view.restore', 's_rest'),
         ('copy.wide', 's_wide'), ('copy.small', 's_small'), ('layer2.off', 's_off'), ('cursor.draw', 's_curs'), ('cursor.rest', 's_curr'), ('scan.start', 's_scan'))
CALLS = (('box.pause', 's_pause'), ('box.leave', 's_leave'))


def pictures():
    """[(bank, address, kind number)], as the hooks count them"""
    out = []
    for bank, at, walks in ((1, S('pictures.walks'), 1), (6, S('pictures.more'), 0)):
        out += [(bank, at + 96 * i, i // 8) for i in range(56)]                          # not-address: bytes and counts of pictures
        out += [(bank, at + 96 * (56 + i), i if walks else 7) for i in range(7)]         # not-address: the same
    return out + [(3, S('pictures.blast') + 96 * i, 8) for i in range(8)]                    # not-address: the same


def mask_at(i):
    """Two pictures' masks stand side by side: 8 bytes a line, 3 of them for each -> (bank, offset)"""
    return PG_MASK // 2, i // 2 // MASKS * PAGE + i // 2 % MASKS * 8 * HIGH + i % 2 * 4          # not-address: bytes


def recipe(outline=False):
    """All ready pictures and their masks as steps for the start-up (startpics.py); nothing of the game in it"""
    r = startpics.Recipe(bank=RECIPE_BANK)

    def entries(n):
        def steps(q):
            q.near(1, 1, 4)
            q.map({1: BODY, 3: INSIDE, 4: LINE if outline else 0}, 0)
            q.cut([(x + u, y + v) for x, y in spots[:n] for u, v in ((0, 0), (0, 16), (16, 0), (16, 16))])
        return steps
    pics, spots = pictures(), ((0, 0), (32, 0), (0, 32), (32, 32))                      # not-address: dots: four pictures on a canvas
    for n in range(0, len(pics), 4):
        four = pics[n:n + 4]
        r.size(32 + WIDE, 32 + HIGH)                                                     # not-address: dots
        for (x, y), (bank, a, _k) in zip(spots, four):
            for bit in (1, 2):                          # the mask, the picture: a byte each by turns
                r.read(bit, (bank, a + bit - 1 & 0x3FFF), 2, 24, byte=2, line=4, x=x + 1, y=y + 1)       # not-address: in the bank; lines
        r.dest(PG_PIC // 2 + n // 32, n % 32 * 512)                                      # not-address: bytes of a picture
        r.piece('entries%d' % len(four), entries(len(four)))
        for i in range(n, n + len(four), 2):
            r.pack(255, *mask_at(i), 7, HIGH, line=8, y=(i - n) * 16)                    # not-address: every entry; two pictures and the gap
    return r


def ready(banks, outline=False):
    """{bank: bytes}: the ready pictures (4 bits a dot, four patterns each) and their masks, made on the PC: what the recipe must give"""
    pics, masks = bytearray(5 * 2 * PAGE), bytearray(2 * PAGE)          # not-address: the pictures' banks
    for i, (bank, a, _k) in enumerate(pictures()):
        src = banks[bank][a & 0x3FFF:][:96]                             # not-address: in the bank; bytes of a picture
        dots = [[0] * 32 for _ in range(32)]                            # not-address: a row and column of margin more than are used
        for y in range(24):                                             # not-address: lines
            for x in range(16):                                         # not-address: dots
                b, bit = 4 * y + x // 8 * 2, 0x80 >> x % 8
                if src[b] & bit:
                    dots[y + 1][x + 1] = INSIDE if src[b + 1] & bit else BODY
        if outline:
            full = [r[:] for r in dots]
            for y in range(HIGH):
                for x in range(WIDE):
                    if not full[y][x] and any(full[v][u] for u, v in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)) if u >= 0 and v >= 0):
                        dots[y][x] = LINE
        at = 512 * i                                                    # not-address: bytes of a picture
        for px in (0, 16):                                              # not-address: dots
            for y in range(32):                                         # not-address: lines
                for x in range(px, px + 16, 2):                         # not-address: dots
                    pics[at] = dots[y][x] << 4 | dots[y][x + 1]
                    at += 1
        at = mask_at(i)[1]
        for y in range(HIGH):
            v = sum(1 << 23 - x for x in range(WIDE) if dots[y][x])     # not-address: dots of three bytes
            masks[at + 8 * y:at + 8 * y + 3] = v.to_bytes(3, 'big')
    return {PG_MASK // 2: bytes(masks), **{PG_PIC // 2 + k: bytes(pics[2 * PAGE * k:2 * PAGE * (k + 1)]) for k in range(5)}}


class Patch(Plain):
    """The figures of the battle in fixed colours: ready pictures on Layer 2, cut by the scenery in front as the game cuts its own"""
    name = 'UFO: Enemy Unknown: figures in colours of their own on Layer 2'

    def __init__(self, disk_path, tap='UFO.TAP', poke=None, unhook=(), outline=False, colours=None):
        h = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.unhook, self.outline, self.colours, self.pokes = set(unhook), outline, {**COLOUR, **(colours or {})}, dict(poke or {})
        Plain.__init__(self, disk_path, tap, {k: self.pokes.pop(k) for k in ('load', 'save', 'after') if k in self.pokes})

    def prepare(self):
        h, y = load_profile()['hooks'], self.syms
        page, stubs = bytearray(self.page), bytes.fromhex(h['stubs'])
        o = S('entries') & 0x1FFF                       # not-address: in the page
        if page[o:o + len(stubs)].strip(b'\xFF'):
            raise ValueError('the entries\' room in the ROM is not empty')
        page[o:o + len(stubs)] = stubs
        self.page = bytes(page)
        self.extra_banks[self.PAGE // 2] = self.page + bytes(PAGE)
        code, pics = bytearray(bytes.fromhex(h['code'])).ljust(PAGE, b'\0'), pictures()
        code[y['t_block']:y['t_block'] + len(pics)] = bytes(16 + 16 * k for _b, _a, k in pics)
        for k, v in self.pokes.items():
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            code[at:at + len(v)] = v
        self.extra_banks[PG_CODE // 2] = bytes(code) + bytes(PAGE)
        setup = bytearray(bytes.fromhex(h['setup']))
        for i, k in enumerate(KINDS):
            at = y['colours'] - sdsave.SETUP_ORG + 16 + 16 * i
            setup[at + BODY], setup[at + INSIDE], setup[at + LINE] = BLACK, self.colours[k], BLACK
        self.stub_extra, self.setup_call = bytes(setup), sdsave.SETUP_ORG
        self.altrom = (0x2000, 0x4000)                  # not-address: slot 1, whole
        for names, op in ((JUMPS, JP), (CALLS, CALL)):
            for n, e in names:
                if n not in self.unhook:
                    self.sites.append((S(n), T.expected('local.' + n)[:3], bytes((op,)) + y[e].to_bytes(2, 'little')))

    def apply(self, snap):
        self.extra_banks.update(ready(snap.banks, self.outline))
        self.start_pictures = recipe(self.outline)
        Plain.apply(self, snap)


# ---- painting ---------------------------------------------------------------------------------------------------------------------
NO_SPRITES = True                               # the figures are dots of Layer 2: no sprite, no pattern
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '_colours.json'),
            'clear': False,
            'roles': dict(made='Layer 2 dots, their pictures made at the start from the player\'s copy', kinds=KINDS, body=BODY, inside=INSIDE, outline=LINE,
                          entries={k: tuple(16 + 16 * i + e for e in (BODY, INSIDE, LINE)) for i, k in enumerate(KINDS)}),       # not-address: colours of a kind
            'note': 'Whole kinds take a colour: soldier, person1-person6, thing, blast. The outline\'s colour shows in the build with outlines only: '
                    'its dots are left out of the pictures of the other'}
COLOURS = RECOLOUR['colours']
PARTS = {'body': BODY, 'inside': INSIDE, 'outline': LINE}
# the colours a "figures" section names, 1-15: 1 black (the lines), 2 the kind's own, 3 black, then white, dark white, dark red, red, orange, yellow,
# green, dark green, cyan, blue, dark magenta, magenta
PAINTS = (BLACK, None, BLACK, 0xFF, 0xB6, 0xA0, 0xE0, 0xF0, 0xFC, 0x1C, 0x14, 0x1F, 0x03, 0xA2, 0xE7)                 # not-address: RRRGGGBB here


def _colour_table(nex):
    """-> (bank, its bytes, where the kinds' 16 colours each begin)"""
    from . import recolour as rc
    bank = bytearray(rc.banks(nex).get(zt.STUB_BANK) or b'')
    at = int(load_profile()['hooks']['syms']['colours'], 16) - zt.STUB_ORG + 16               # not-address: the first 16 are no kind's
    if len(bank) < at + 16 * len(KINDS) or any(bank[at + 16 * i] != CLEAR for i in range(len(KINDS))) or bank[at - 16:at] != bytes([CLEAR]) * 16:    # not-address: the same
        raise ValueError('not a build of UFO: Enemy Unknown with its figures in colour')
    return zt.STUB_BANK, bank, at


def recolour(nex, cmap):
    """Built .nex bytes + {"kind:part": RRRGGGBB, 256 = black} -> (new .nex bytes, info)"""
    from . import recolour as rc
    n, bank, at = _colour_table(nex)
    used = 0
    for key, c in cmap.items():
        kind, _, part = key.partition(':')
        if kind in KINDS and part in PARTS:
            bank[at + 16 * KINDS.index(kind) + PARTS[part]] = BLACK if c > 255 else c - 2 if c == CLEAR else c         # not-address: colours
            used += 1
    out, changed = rc.splice(nex, {n: bytes(bank)})
    return out, {'banks changed': changed, 'map entries used': used, 'map entries ignored': len(cmap) - used}


def dress_figures(nex, rules):
    """A paint file's "figures" section on a built .nex"""
    from . import figpaint, recolour as rc
    n, bank, at = _colour_table(nex)
    if any(':' in k for k in rules):
        raise ValueError('figures: a whole kind takes a colour here: its pictures are made when the game starts')
    for i, k in enumerate(KINDS):
        for part, v in figpaint.rule_for(rules, k).items():
            bank[at + 16 * i + PARTS[part]] = CLEAR if not v and part == 'outline' else BLACK if not v else COLOUR[k] if v == 2 else PAINTS[v - 1]       # not-address: colours of a kind
    return rc.splice(nex, {n: bytes(bank)})[0]


def colour_identity(peek):
    """Which game a paint file belongs to: the figures' plotter"""
    a = S('figure.plot')
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'ufo-kinds-1: kind:part', 'inputs': hashlib.md5(bytes(peek(a + i) for i in range(18))).hexdigest(),       # not-address: a length
            'geometry': None}


def scenery_map(peek):
    from . import scenerypaint
    return scenerypaint.ula_map(peek)


# ---- the build and its checks -------------------------------------------------------------------------------------------------------
def boot_check(nex, z80, patch):
    from . import nextboot
    return [(nl, x) for nl in (False, True) for x in nextboot.check(nex, z80, patch, None, nexload=nl)]


def build(z80, disk_path, out, name, say=print):
    """-> (all booted right, the default Patch)"""
    from . import figoutline
    ok, first, files = True, None, {}
    for word, what, make in (('_sprites', 'Sprites', lambda: Patch(disk_path)), ('_outline', 'Outline', lambda: Patch(disk_path, outline=True)),
                             ('', 'Plain', lambda: Plain(disk_path))):
        p, f = make(), os.path.join(str(out), name + word + '.nex')
        zt.convert(str(z80), f, None, True, quiet=True, patch=p)
        with open(f, 'rb') as g:
            data = zt.automap_off(g.read())
        with open(f, 'wb') as g:
            g.write(data)
        bad = boot_check(f, str(z80), p)
        ok, files[word], first = ok and not bad, os.path.basename(f), first or p
        say('%-10s: %s  %s  boot %s' % (what, os.path.basename(f), hashlib.md5(data).hexdigest(), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as g:
        json.dump({'default': files['_sprites'], 'plain': files[''], 'toggles': figoutline.toggle_on(files['_outline'])}, g, indent=1)
    return ok, first


def made(z80, disk_path):
    """make(**options) -> a Patch applied to the start state (its pictures are there): for the checks"""
    def make(**k):
        p = Patch(disk_path, **k)
        p.apply(zt.load_snapshot(str(z80)))
        return p
    return make


def verify(patch, rzx_path, stop=None, collect=0, progress=None, seen=None):
    """-> (Counter, examples, states of every hook for the unit cases)"""
    from . import ufo_enemy_unknown_verify as V
    c = V.play(patch, str(rzx_path), stop, collect=collect, seen=seen)
    verify.last = c
    return c.c, c.examples, c.states


def unit_tests(patch, states, few=False):
    from . import ufo_enemy_unknown_verify as V
    return V.unit_tests(patch, states, few)


def negative_patches(make):
    from . import ufo_enemy_unknown_verify as V
    return V.negative_patches(make)


def hook_times(checker):
    """-> T of the original and of the build in every hooked stretch so far"""
    return tuple(checker.t)


VIS_METHOD = 'the original\'s own drawing order'
VIS_ZERO = 'every dot of every shown view is compared with the figure that lies on top there'


def auto(a, z80, name, out, say):
    from . import lookcheck, runchecks, spritecheck, visiblecheck
    say('Game      : %s' % name)
    say('Engine    : %s (figures on two Layer 2 pictures, the disk\'s blocks from memory, saved games on the card)' % GAME)
    try:
        disk_path = str((getattr(a, 'disk', None) or [''])[0])
        disk(disk_path)
    except ValueError as e:
        raise SystemExit('nexclash: %s (python nexclash.py auto DISK.trd, or auto START.z80 --disk DISK.trd)' % e)
    ok, _p = build(z80, disk_path, out, name, say)
    make, seen, reached, states = made(z80, disk_path), spritecheck.Passes(), 0, {}
    for r in list(a.rzx or []):
        c, ex, got = verify(make(), r, stop=getattr(a, 'quick', None), collect=4, seen=seen)          # not-address: states of a kind
        for k, v in got.items():
            if len(v) > len(states.get(k, [])):
                states[k] = v
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figure dots']:
            say('            no figure in %s: only the hooks without one are proven by it' % os.path.basename(str(r)))
        say('Look      : ' + lookcheck.own(runchecks.RUN, verify.last.own, source='data'))
        ok = ok and not verify.last.own.wrong
        reached += c['figure dots']
        ends = [k for k in c if k.startswith('ends:')]
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d passes, %d figures, %d figure dots -> %s%s' % (os.path.basename(str(r)), c['frames'], c['passes'], c['figures'],
            c['figure dots'], 'IDENTICAL' if not fails else 'FAILED %s' % fails, ' (%s)' % ends[0] if ends else ''))
        for k, (n, o, b) in sorted(verify.last.per.items()):
            say('            %-13s %6d calls, original %7d T, build %7d T' % (k, n, o / max(1, n), b / max(1, n)))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    if a.rzx:
        for what, k in (('Unit', {}), ('Unit, line', dict(outline=True))):
            u = unit_tests(make(**k), states)
            bad = [x for x in u if x.endswith('FAIL!')]
            ok = ok and not bad
            say('%-10s: %s' % (what, ', '.join('%s %d' % x for x in sorted(u.items()) if not x[0].startswith('  '))))
        caught = {n: any(k.endswith('FAIL!') for k in unit_tests(q, states, few=True)) for n, q in negative_patches(make)}
        runchecks.negatives(runchecks.RUN, caught)
        missed = [n for n, hit in caught.items() if not hit]
        say('Negatives : %d of %d caught%s' % (len(caught) - len(missed), len(caught), ': MISSED ' + ', '.join(missed) if missed else ''))
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, reached, 0, 0, VIS_ZERO)
        say('Visible   : method %s; figure dots checked %d (%s)' % (VIS_METHOD, reached, VIS_ZERO))
        say(spritecheck.report(runchecks.RUN, seen))
        ok = ok and not missed and not seen.without and vc.get('status') != 'fail'
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
