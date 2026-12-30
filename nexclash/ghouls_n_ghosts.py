"""Ghouls'n'Ghosts (U.S. Gold 1989, 128K): every figure as hardware sprites over the game's own scenery.
Facts and design: games/ghouls_n_ghosts.md; hooks: asm/ghouls_n_ghosts_hooks.asm; the game's places: docs/sites/ghouls_n_ghosts.json (no
game address stands in this module). Verify: nexclash/ghouls_n_ghosts_check.py.

The game makes the pictures of each level itself while it runs (shifted and mirrored copies), so the hooks turn a picture into patterns
when it is drawn for the first time and keep it for the rest of the game; no picture lies in the build. look() here says what they make.
"""
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, nextboot, scenerypaint, sitetable, tailplace

GAME = 'ghouls_n_ghosts'
T = sitetable.load(GAME)
S = T.site

CMP = hooklib.CMP_R             # every register at every hook's exit
RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
ALT_PAGE, HOOK_PAGE = 24, 26    # not-address: Next pages (the asm's)
TAIL_ROM, REGS_ROM = 0x3C98, 0x3CCD     # not-address: the start-up tail (53 bytes) and its registers (20): zeros of the 128K's ROM 1
KEYPAD = 0x386E                 # not-address: from here to those zeros the 128K's ROM 1 has its keypad code, which this game never runs
BODY, INSIDE, OUTLINE = 1, 2, 3         # entries of a kind's sixteen
PLATFORM = 0x80                 # not-address: a type the game's own blitter goes on drawing
MOST_WIDE, MOST_LINES = 9, 56   # bytes and lines of a figure
# one calm colour a kind, for good: (body, inside); the types of the game's records that are the kind (LEVELS: where a level
# uses a type's number for another creature)
SHADE = 0.45
KINDS = {'knight': ((182, 219, 255), (1, 2)),           # 2: from the hit that kills him (0x9860) to his bones
         'zombie': ((109, 182, 109), (147, 148, 150, 151, 71)),
         'dog': ((219, 73, 73), (45, 46, 174)),
         'statue': ((219, 73, 73), (164, 39, 51)),
         'giant': ((182, 36, 182), (31, 96, 97, 224, 225)),
         'red': ((219, 73, 73), (158, 168, 176, 182, 161)),
         'magenta': ((182, 36, 182), (149, 159, 166, 170, 173, 178, 179, 180, 181, 63)),
         'cyan': ((73, 182, 182), (157, 167, 171, 24, 25)),
         'pale': ((182, 219, 255), (56, 59)),
         'spark': ((146, 219, 219), (226,)),
         'tan': ((219, 182, 109), (3, 4, 14, 35, 74, 229, 236, 254)),
         'weapon': ((219, 182, 109), (13, 72, 146)),
         'lime': ((146, 219, 109), (154,)),
         'coral': ((255, 109, 73), (190,)),
         'princess': ((255, 146, 182), ()),
         'other': ((182, 182, 182), ())}
NAMES = tuple(KINDS)
PLATFORMS = (47, 55, 57, 58, 60, 61, 183)      # 61 and 183 are 60 and 55 in another state, with the same pictures
HIT = 14                        # not-address: a type: any figure for the one pass after its last hit, then the smoke
KIND_OF = {t: k for k, (_c, ts) in KINDS.items() for t in ts}
# the game uses its type numbers again in each level: level (its own number, 0x8001) -> {type: the kind it is there}
LEVELS = {3: {59: 'coral', 167: 'coral',        # the round creatures, one kind (with 190)
              166: 'spark'},                    # icicles
          6: {59: 'princess'}}                  # the last scene
LEVTYPES = tuple(sorted({t for row in LEVELS.values() for t in row}))
LEVROWS, LEVSLOTS = 8, 8        # the asm's table: a row a level, so many (type, sixteen) pairs
FREE = ((255, 255, 255), (219, 219, 219), (255, 219, 146), (219, 146, 73), (146, 73, 36), (255, 255, 73), (255, 146, 36), (255, 109, 219),
        (73, 219, 219), (36, 73, 146), (109, 109, 109), (219, 73, 73))          # entries 4 to 15, for paint files

# place -> (the hook's entry, bytes of the instruction it replaces)
SITES = {'local.list.call': ('t_list', 3), 'local.blit.wide': ('t_wide', 3), 'local.blit.narrow': ('t_narr', 4),
         'local.screen.new': ('t_hide', 3), 'local.card.call': ('t_card', 3), 'local.text.put': ('t_char', 3)}


def _np():
    import numpy
    return numpy


def kind_at(t, level):
    """The kind of a record's type in a level"""
    return LEVELS.get(level, {}).get(t) or KIND_OF.get(t, 'other')


# the last scene's picture of the two of them (3 bytes wide): its first column of sprites holds the knight and keeps his colour
COUPLE_WIDE = 3


def parts(kind, wide):
    """(first dot, end, sixteen) of a picture's sprites, its margin counted"""
    if kind == NAMES.index('princess') and wide == COUPLE_WIDE:
        return (0, 16, NAMES.index('knight')), (16, None, kind)          # not-address: a pattern's width
    return (0, None, kind),


def level_table():
    """The asm's table levels: every level's row holds every type that changes anywhere, so a row undoes the last one's"""
    types = LEVTYPES + (0,) * (LEVSLOTS - len(LEVTYPES))
    return bytes(b for level in range(LEVROWS) for t in types for b in (t, NAMES.index(kind_at(t, level))))


def load_profile():
    return enginekit.load_profile(GAME)


def is_ghouls_n_ghosts(snap):
    return snap.machine == '128K' and T.accepts(snap)


def planes(data, wide, lines):
    """The game's picture (pairs of bytes: mask, ink; every other line from right to left) -> (ink, covered) dots"""
    np = _np()
    a = np.frombuffer(bytes(data), np.uint8).reshape(lines, wide, 2).copy()
    a[1::2] = a[1::2, ::-1].copy()
    ink = np.unpackbits(a[:, :, 1], axis=1).astype(bool)
    return ink, np.unpackbits(a[:, :, 0], axis=1) == 0


def grow(a):
    b = a.copy()
    b[1:] |= a[:-1]
    b[:-1] |= a[1:]
    b[:, 1:] |= a[:, :-1]
    b[:, :-1] |= a[:, 1:]
    return b


def look(data, wide, lines, outline=True):
    """A picture's sprite with its margin of one dot: palette entries, whole patterns"""
    np = _np()
    ink, covered = (np.pad(a, 1) for a in planes(data, wide, lines))
    out = np.zeros(ink.shape, bool)
    out[0] = out[-1] = out[:, 0] = out[:, -1] = True
    while True:
        more = grow(out) & ~ink
        if (more == out).all():
            break
        out = more
    pic = np.zeros(ink.shape, np.uint8)
    pic[~ink & ~out & covered] = INSIDE
    if outline:
        pic[out & grow(ink)] = OUTLINE
    pic[ink] = BODY
    h, w = pic.shape
    whole = np.zeros((-(-h // 16) * 16, -(-w // 16) * 16), np.uint8)        # not-address: a pattern's dots
    whole[:h, :w] = pic
    return whole


def nine(rgb):
    v = [round(c * 7 / 255) for c in rgb]
    return bytes((v[0] << 5 | v[1] << 2 | v[2] >> 1, v[2] & 1))


def palettes(rules=None):
    """The sprites' 256 colours, 9 bits each: sixteen a kind: body, inside (a dark shade of it), outline (the ground's black). rules: a
    paint file's section "figures": a part takes the colour of another entry of its sixteen"""
    out = bytearray()
    for k in NAMES:
        body = KINDS[k][0]
        own = [(0, 0, 0), body, tuple(c * SHADE for c in body), (0, 0, 0)] + list(FREE)
        now = list(own)
        for part, at in (('body', BODY), ('inside', INSIDE), ('outline', OUTLINE)):
            to = _rule(rules, k, part)
            if to:
                now[at] = own[to]
        for c in now:
            out += nine(c)
    return bytes(out)


def _rule(rules, kind, part):
    for name in (kind, '*'):
        if part in (rules or {}).get(name, {}):
            return rules[name][part]
    return None


class Patch:
    name = 'Ghouls\'n\'Ghosts figures -> hardware sprites; scenery and platforms stay the game\'s'
    uses_printer_buffer = True
    keep_printer_buffer = True          # the card between two levels runs there
    hook_page_data = b''
    tail_in_rom = TAIL_ROM              # no byte of the game's memory is taken
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin

    def __init__(self, prof=None, rules=None, poke=None, unhook=(), outline=True):
        """rules: a paint file's "figures"; poke: {label or (label, offset): bytes}, unhook: names of places left alone (planted faults)"""
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.outline = outline
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        rom, code, setup = (bytes.fromhex(h[k]) for k in ('rom', 'code', 'setup'))
        self.sites = [(S(n), T.expected(n)[:size], (b'\xcd' + y[label].to_bytes(2, 'little')).ljust(size, b'\0'))
                      for n, (label, size) in SITES.items() if n not in unhook]
        self.extra_banks = {}
        tailplace.bring_rom128(self, ALT_PAGE, REGS_ROM)
        high, at = bytearray(self.page), y['ROM_ORG'] - PAGE
        if not KEYPAD <= y['ROM_ORG'] <= y['rom_end'] < TAIL_ROM or any(high[TAIL_ROM - PAGE:REGS_ROM - PAGE + 20]):     # not-address: registers
            raise ValueError('the hooks\' or the start-up\'s place in the 128K\'s ROM 1 is not as expected')
        high[at:at + len(rom)] = rom
        page = bytearray(code).ljust(PAGE, b'\0')
        for v in range(256):                                    # not-address: a byte's dots as four bytes
            for i in range(4):
                two = v >> 6 - 2 * i & 3
                page[y['nibs'] + 256 * i + v] = (two >> 1) << 4 | two & 1       # not-address
        for t in range(256):                                    # not-address: types
            page[y['kinds'] + t] = PLATFORM if t in PLATFORMS else NAMES.index(KIND_OF.get(t, 'other'))
        page[y['levels']:y['levels'] + 2 * LEVROWS * LEVSLOTS] = level_table()
        if NAMES.index('princess') != 14 or NAMES.index('knight') != 0:        # not-address: the asm's PRINCESS and its 0
            raise ValueError('the kinds\' order is not the hooks\'')
        for n, k in enumerate(NAMES):
            page[y['rings'] + n] = 255 if outline and _rule(rules, k, 'outline') != 0 else 0           # not-address
        for k, v in dict(poke or {}).items():
            a = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            if a >= PAGE:
                high[a - PAGE:a - PAGE + len(v)] = v
            else:
                page[a:a + len(v)] = v
        self.page, self.hook_page = bytes(high), bytes(page)
        setup = bytearray(setup)
        at = y['colours'] - y['SETUP_ORG']
        setup[at:at + 512] = palettes(rules)                    # not-address: 256 colours of two bytes
        self.stub_extra = bytes(setup)
        self.extra_banks = {ALT_PAGE // 2: self.page + self.altrom_low[1], HOOK_PAGE // 2: self.hook_page + bytes(PAGE)}

    def apply(self, snap):
        if not snap.is128 or not snap.port7ffd & 0x10 or snap.port7ffd & 7:
            raise ValueError('Ghouls\'n\'Ghosts patch expects the 128K snapshot with ROM 1 and bank 0 paged')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                     # the converter's snapshot has no machine field: the table reads this
            machine = '128K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not this Ghouls\'n\'Ghosts dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        ram[S('local.shown') - RAM] = 0         # the build's own byte
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/ghouls_n_ghosts_colours.json'  # a painted colour map; none yet: the colours above
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='the game makes its pictures in play, the hooks turn them into patterns there', kinds=NAMES,
                          body=BODY, inside=INSIDE, outline=OUTLINE),
            'note': 'only the "figures" section: a kind\'s body, inside and outline, each any entry of its sixteen colours'}
scenery_map = scenerypaint.ula_map


def _hooks(nex):
    from . import recolour as rc
    have, p = rc.banks(nex), Patch()
    if HOOK_PAGE // 2 not in have or bytes(have[HOOK_PAGE // 2][:p.syms['rings']]) != p.hook_page[:p.syms['rings']]:
        raise ValueError('not a Ghouls\'n\'Ghosts sprite build of this version')
    return have, p


def dress_figures(nex, rules):
    """A paint file's "figures" section as data: the sprites' palette and the kinds' outline bytes. No code changes."""
    from . import recolour as rc, z80tonex as zt
    have, plain = _hooks(nex)
    new, y = Patch(rules=rules), plain.syms
    hook = bytearray(have[HOOK_PAGE // 2])
    hook[y['rings']:y['rings'] + len(NAMES)] = new.hook_page[y['rings']:y['rings'] + len(NAMES)]
    stub, at = bytearray(have[zt.STUB_BANK]), PAGE // 2 + y['colours'] - y['SETUP_ORG']         # not-address: the set-up stands 4K into the stub's bank
    stub[at:at + 512] = palettes(rules)                         # not-address: 256 colours of two bytes
    return rc.splice(nex, {HOOK_PAGE // 2: bytes(hook), zt.STUB_BANK: bytes(stub)})[0]


def recolour(nex, cmap):
    """The figures' patterns are made in play: the map holds only the "figures" section (dress_figures)."""
    _hooks(nex)
    if cmap:
        raise ValueError('Ghouls\'n\'Ghosts: only the "figures" section can be painted')
    return nex, {'banks changed': []}


def colour_identity(peek):
    """What a paint file's keys mean: the kinds, in the game whose unpatched named code bytes these are."""
    hooked, d = {S(n) for n in SITES}, hashlib.md5()
    for k in sorted(T.sites):
        if getattr(T, 'expected', None) and T.expected(k) and S(k) not in hooked:
            d.update(bytes(peek(S(k) + i) for i in range(len(T.expected(k)))))
    d.update(json.dumps([{k: list(v[1]) for k, v in KINDS.items()}, LEVELS], sort_keys=True).encode())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'figure kind: body, inside, outline', 'inputs': d.hexdigest(), 'geometry': None}


def figure_rules():
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), COLOURS)
    if not os.path.exists(p):
        return None
    with open(p) as f:
        return json.load(f).get('figures')


class Plain(tailplace.Plain128):
    """The conversion alone, with the 128K's ROMs; the start-up tail in ROM 1's zeros, as in the sprite build"""
    tail_in_rom, uses_printer_buffer = TAIL_ROM, True

    def __init__(self):
        tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)
        tailplace.bring_rom128(self, self.PAGE, REGS_ROM)


def build(z80, out, name, say=print):
    """The plain build (the 128K's ROMs), the sprite build and the one without outlines, with their boot checks -> (ok, the sprite patch)"""
    from . import z80tonex as zt
    good, main = True, None
    for label, ending, patch in (('Plain', '', Plain()), ('Sprites', '_sprites', Patch(rules=figure_rules())),
                                 ('No outline', '_nooutline', Patch(rules=figure_rules(), outline=False))):
        path = os.path.join(out, name + ending + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        tail = conv[1], conv[1] + len(conv[2])                  # in the stack's dead bytes: below the start's SP, nothing of the game's
        bad = [q for more in (False, True) for q in nextboot.check(path, z80, patch, tail, nexload=more)]
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        good = good and not bad
        main = patch if ending == '_sprites' else main
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': dict(figoutline.toggle(name + '_nooutline.nex'))}, f, indent=1)
    return good, main


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original, the build's hooks beside it from the same state (ghouls_n_ghosts_check)"""
    from . import ghouls_n_ghosts_check
    return ghouls_n_ghosts_check.verify(patch, rzx_path, stop, collect, progress)


def unit_tests(patch, states=(), enough=None):
    from . import ghouls_n_ghosts_check
    return ghouls_n_ghosts_check.unit_tests(patch, states, enough)


def hook_times(checker):
    from . import ghouls_n_ghosts_check
    return ghouls_n_ghosts_check.hook_times(checker)


def auto(a, z80, name, out, say):
    """Build and prove (nexclash.py)"""
    from . import lookcheck, runchecks, spritecheck, visiblecheck
    from . import ghouls_n_ghosts_check as ck
    say('Game      : %s' % name)
    say('Engine    : %s (scenery, platforms and text stay the game\'s; every figure sprites, patterns made in play and kept)' % GAME)
    ok, patch = build(z80, out, name, say)
    quick = getattr(a, 'quick', None)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = ck.verify(patch, r, stop=quick, collect=2)
        chk = ck.verify.last
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figures shown'] or not c['list.end']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, chk.seen, declared='')
        if chk.seen.without or not chk.seen.figures:
            fails['figures without a sprite'] = chk.seen.without
        looks = lookcheck.own(runchecks.RUN, chk.own_dots, source='data')
        if chk.own_dots.wrong or not chk.own_dots.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = ck.unit_tests(patch, states) if states else {'no state for the unit cases!': 1}
        bad = {k: v for k, v in u.items() if k.endswith('!')}
        fails.update(bad)
        say('Unit      : %d cases, %d interrupts inside a hook -> %s' % (u.get('unit cases', 0), u.get('interrupts inside a hook', 0),
                                                                         'PASS' if not bad else 'FAIL %s' % bad))
        say('Verify    : %s  %d frames; %s; %d figures, at most %d; %d sprite layers dot for dot; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[n], n) for n in sorted(ck.SITE.values()) if c[n]), c['figures shown'],
            c['most figures'], c['layers compared'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            %s' % ck.pace_line(c))
        say('            ' + looks)
        for k, v in list(ex.items()) + list(ck.UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:300]))
        if not i and states:
            outcomes = {}
            for n, p in ck.negative_patches(z80):
                bad = sorted(k for k in ck.unit_tests(p, states, enough=1) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-1] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            ok = visiblecheck.report(runchecks.RUN, 'colour bytes at every patched place: the build writes none', c['layers compared'] * 768, 0, 0,        # not-address: colour cells
                                     original_zero_reason='the figure routines write no colour byte: a cell keeps the scenery\'s'
                                     ).get('status') != 'fail' and ok
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
