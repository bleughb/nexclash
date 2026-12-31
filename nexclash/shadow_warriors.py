"""Shadow Warriors (Ocean 1990, 128K): everything its figure plotter draws as hardware sprites, in the cells' own colours; a pad; the original's pace.
Hooks: asm/shadow_warriors_hooks.asm, asm/shadow_warriors_shapes.asm; places: docs/sites/shadow_warriors.json; facts and proof: games/shadow_warriors.md.
The original's figures stand on whole cells, black round their ink. Here the scenery comes up to each figure's outline: the silhouettes are worked out in
play, at each round's load, from the player's own copy; no .nex or patch holds them."""
import hashlib
import json
import os

from . import figoutline, figpaint, hooklib, hwaddr, nextboot, scenerypaint, sitetable, tailplace
from . import shadow_warriors_music as sm
from . import shadow_warriors_painted as pp

GAME = 'shadow_warriors'
CMP = tuple(r for r in hooklib.CMP_R if r != 15)        # R: read by the game behind a HALT or a wait only (games/shadow_warriors.md)
T = sitetable.load(GAME)
S = T.site
RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                                           # not-address: a Next memory page
ALT_PAGE, HOOK_PAGE, PAT_PAGE, SHAPE_PAGE, MASK_PAGE, RING_PAGE = 24, 26, 27, 28, 30, 32      # not-address: Next pages (the asm's); the last two are pairs
EMPTY = 8                                               # the palette entry of a sprite's empty dot
# figure kinds, by the table their graphics are in (the end of the table's room: the kind): each round brings its own pictures
TABLES = tuple((S('local.graphics.' + end), kind) for end, kind in (('fighter', 'boss'), ('street', 'fighter'), ('heavy', 'thing'), ('ninja', 'heavy'), ('scene', 'ninja'), ('ninja.third', 'thing'))) + ((0xFFFF, 'ninja'),)
KINDS = ('ninja', 'fighter', 'heavy', 'boss', 'thing')
OWN = {'body': 7, 'inside': EMPTY, 'outline': 1}        # a paint file's numbers that stand for the game's own: each cell's colour, black, black
ZEROS, REGS_ROM = 0x3C98, 0x3CCD                        # not-address: zeros of the 128K's ROM 1 from here on; the start-up's registers in them
KEYPAD = 0x386E                                         # not-address: from here to those zeros ROM 1 has its keypad code, never run here
SITES = {'plotter.entry': (0xC3, 't_plot', 3), 'local.copy.row': (0xCD, 't_row', 6), 'local.round.load': (0xCD, 't_load', 3),
         'local.round.unpack': (0xCD, 't_unpack', 3),
         'local.view.fade': (0xCD, 't_fade', 3), 'keys.read': (0xC3, 't_pad', 3), 'local.pause.call': (0xD4, 't_pause', 3)}
PAINTED_SITES = {'local.char.entry': (0xC3, 't_char', 3), 'local.boxes.call': (0xC3, 't_box', 3)}       # with "Painted scenery" beside them
# the first load of a round, 'local.round.behind', also changes the two places of the interrupt's sound service: they run before it
MUSIC_SITES = {'local.figure.call': (0xC4, 'mu_fig'), 'local.page.fade': (0xCD, 'mu_text'), 'local.over.flag': (0xCD, 'mu_over'),
               'local.ready.leave': (0xC3, 'mu_next'), 'local.pause.look': (0xCD, 'mu_key'), 'local.round.behind': (0xCD, 'mu_first')}
ROW_POLL = 3                                            # "Atari ST music" also has the second half of the hooked copy row's six bytes, NOPs without it
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_profile():
    with open(os.path.join(ROOT, 'docs', 'profiles', GAME + '.json')) as f:
        return json.load(f)


def is_shadow_warriors(snap):
    return T.accepts(snap)


def nibbles():
    """Four dots -> two bytes of dot masks"""
    return bytes(sum(m for k, m in ((3, 0xF0), (2, 0x0F)) if (n >> (2 * (1 - i)) & 3) >> (k - 2) & 1) for n in range(16) for i in (0, 1))


def painted(rules):
    """A paint file's "figures" section -> (15 bytes: five kinds' body, inside and outline, no outline anywhere)"""
    out, bare = bytearray(), []
    for k in KINDS:
        v = dict(OWN, **figpaint.rule_for(rules or {}, k))
        v['body'] = 0 if v['body'] == OWN['body'] else v['body']
        v['inside'] = 0 if v['inside'] == OWN['inside'] else v['inside']
        v['outline'] = {OWN['outline']: 0, 0: EMPTY}.get(v['outline'], v['outline'])
        bare.append(v == {'body': 0, 'inside': 0, 'outline': EMPTY})
        out += bytes((v['body'], v['inside'] * 0x11, v['outline'] * 0x11))
    return bytes(out), all(bare)


class Patch:
    name = 'Shadow Warriors: the figures -> hardware sprites in the cells\' own colours'
    uses_printer_buffer = keep_printer_buffer = True    # the game's interrupt and paging code is there
    hook_page_data = stub_extra = b''
    setup_call = None                   # no set-up of its own: the round's load makes the colours
    tail_addr = S('local.tile.pool')    # the start-up's tail: the plotter writes there before it reads; the bytes under the stack are code
    max_tail = 128

    def __init__(self, prof=None, poke=None, unhook=(), shape_poke=None, thin=False, rules=None, scenery=False, pack_bank=None, paint_poke=None, music=None, music_poke=None):
        """thin: the figures without their outlines. rules: a paint file's "figures" section. poke: {(label, offset): bytes}, shape_poke: the same in the silhouettes' page, unhook: sites left
        alone (planted faults). scenery: "Painted scenery" on; pack_bank: the pack reader's and the painted hooks' pages, in every build of a set that
        has the line (True: made here, without a pack's path); paint_poke: poke in them. music: "Atari ST music" on (shadow_warriors_music.Music); music_poke: poke in its pages"""
        self.prof = prof or load_profile()
        self.scenery = scenery
        h = self.prof['painted_hooks' if scenery else 'hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.code, self.shapes = (bytes.fromhex(h[k]) for k in ('rom', 'code', 'shapes'))
        self.rules = figpaint.check_rules(rules or {})
        kinds, bare = painted(self.rules)
        self.thin = thin or bare                # all of them without: masks alone, nothing to do in play
        self.painted = any(kinds) and not bare
        if self.thin:
            shape_poke = {('s_thin', 0): b'\x01', **(shape_poke or {})}
        self.sites = [(S(n), T.expected(n)[:size], (bytes([op]) + y[label].to_bytes(2, 'little')).ljust(size, b'\0'))
                      for n, (op, label, size) in {**SITES, **(PAINTED_SITES if scenery else {})}.items() if n not in unhook]
        self.music, home = music, [bytes(PAGE)] * 3
        if music:
            m = self.prof['music_hooks']
            self.music_syms = z = {k: int(v, 16) for k, v in m['syms'].items()}
            home, self.music_report = music.pages(z, bytes.fromhex(m['mus']))
            pnt = self.prof['painted_hooks']['syms']['pnt.HLIB_V_PACE']
            debts = b''.join((2 * PAGE + a + 4).to_bytes(2, 'little') for a in (y['v_pace'], int(pnt, 16)))         # lib/hlib_pace.asm: + 4 is the debt
            home[0] = home[0][:z['mu_debt']] + debts + home[0][z['mu_debt'] + 4:]
            for (label, off), v in dict(music_poke or {}).items():
                if z[label] < PAGE:
                    home[0] = home[0][:z[label] + off] + v + home[0][z[label] + off + len(v):]
            to = lambda op, label: bytes([op]) + z[label].to_bytes(2, 'little')
            self.sites += [(S(n), T.expected(n)[:3], to(op, label)) for n, (op, label) in MUSIC_SITES.items() if n not in unhook]
            self.row_poll = S('local.copy.row') + ROW_POLL, bytes(3), to(0xCD, 'mu_row')
            self.sites += [self.row_poll] if 'row poll' not in unhook else []
        self.extra_banks = {}
        tailplace.bring_rom128(self, ALT_PAGE, REGS_ROM)
        high, at = bytearray(self.page), y['ROM_ORG'] - PAGE
        if not KEYPAD <= y['ROM_ORG'] <= y['rom_end'] < ZEROS or any(high[ZEROS - PAGE:REGS_ROM - PAGE + 20]):     # not-address: registers
            raise ValueError('the hooks\' or the start-up\'s place in the 128K\'s ROM 1 is not as expected')
        high[at:at + len(self.rom_code)] = self.rom_code
        gate = y['MU_GATE'] - PAGE
        if high[gate] != 0xC9:
            raise ValueError('no RET at %04X in the 128K\'s ROM 1' % y['MU_GATE'])
        if music:
            code, at = bytes.fromhex(m['mus_rom']), z['MU_ROM'] - PAGE
            if not y['rom_end'] <= z['MU_ROM'] <= z['mu_rom_end'] < ZEROS or z['MU_GATE'] != y['MU_GATE']:
                raise ValueError('the music\'s place in the 128K\'s ROM 1 is not as expected')
            high[at:at + len(code)], high[gate:gate + 3] = code, bytes.fromhex(m['mus_gate'])
            for (label, off), v in dict(music_poke or {}).items():
                if z[label] >= PAGE:
                    high[z[label] - PAGE + off:z[label] - PAGE + off + len(v)] = v
        page = bytearray(PAGE)
        page[y['v_sp']:y['v_sp'] + len(self.code)] = self.code
        page[y['SLOTOF']:y['KEYLO']] = b'\xff' * (y['KEYLO'] - y['SLOTOF'])
        page[y['NIB']:y['NIB'] + 32] = nibbles()
        if self.painted:
            page[y['KINDS']:y['KINDS'] + len(kinds)] = kinds
            page[y['LIMITS']:y['LIMITS'] + 3 * len(TABLES)] = b''.join(a.to_bytes(2, 'little') + bytes([y['KINDS'] + 3 * KINDS.index(k) & 255]) for a, k in TABLES)
            page[y['v_paint']] = 1
            shape_poke = {('s_ring', 0): b'\x01', **(shape_poke or {})}
        for (label, off), v in dict(poke or {}).items():
            a = y[label] + off
            if a >= PAGE:
                high[a - PAGE:a - PAGE + len(v)] = v
            else:
                page[a:a + len(v)] = v
        shapes = bytearray(PAGE)
        shapes[y['s_sp']:y['s_sp'] + len(self.shapes)] = self.shapes
        for (label, off), v in dict(shape_poke or {}).items():
            shapes[y[label] + off:y[label] + off + len(v)] = v
        self.page, self.hook_page, self.shape_page = bytes(high), bytes(page), bytes(shapes)
        self.extra_banks = {ALT_PAGE // 2: self.page + self.altrom_low[1], HOOK_PAGE // 2: self.hook_page + bytes(PAGE),
                            SHAPE_PAGE // 2: self.shape_page + home[0], MASK_PAGE // 2: home[1] + home[2], RING_PAGE // 2: bytes(2 * PAGE)}
        if scenery or pack_bank:
            both = bytearray(pack_bank if isinstance(pack_bank, bytes) else pp.reader_bank(self.prof['painted_hooks']))
            for (label, off), v in dict(paint_poke or {}).items():
                a = y[label] % PAGE + (0 if y[label] >= pp.PACK_BASE else PAGE) + off
                both[a:a + len(v)] = v
            self.extra_banks[pp.PACK_BANK] = bytes(both)

    def apply(self, snap):
        if not snap.is128 or not snap.port7ffd & 0x10 or snap.port7ffd & 7:
            raise ValueError('Shadow Warriors patch expects the 128K snapshot with ROM 1 and bank 0 paged')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                     # the converter's snapshot has no machine field: the table reads this
            machine, banks = '128K', snap.banks
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Shadow Warriors dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[0] = bytes(ram[2 * RAM:])
        if self.music:
            snap.banks[5] = bytes(ram[:RAM])
        if pp.PACK_BANK in self.extra_banks:
            y = {k: int(v, 16) for k, v in self.prof['painted_hooks']['syms'].items()}
            snap.banks[5], self.extra_banks[pp.PACK_BANK] = pp.start_panel(y, snap.banks[5], self.extra_banks[pp.PACK_BANK], self.scenery)


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/shadow_warriors_colours.json'  # a painted colour map; none yet: the game's own colours
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='the round\'s graphics are cut into patterns in play, from the player\'s copy', kinds=KINDS, body=OWN['body'], inside=OWN['inside'],
                          outline=OWN['outline'], bare={'thing': 'its black is its own shade, smoke or shadow: no outline to paint'}),
            'note': 'only the "figures" section: a kind\'s body, inside and outline in one of the sixteen colours (1-7, bright 9-15); body 7, inside 8 and '
                    'outline 1 stand for the game\'s own'}
scenery_map = scenerypaint.ula_map


def _own_build(nex):
    """The banks of a sprite build of this version, painted or not; ValueError for another file"""
    from . import recolour as rc
    have, p = rc.banks(nex), Patch()
    y = p.syms
    hook, shape = have.get(HOOK_PAGE // 2, b''), have.get(SHAPE_PAGE // 2, b'')
    if bytes(hook[y['v_ready']:y['LIMITS']]) != p.hook_page[y['v_ready']:y['LIMITS']] or bytes(shape[y['s_times']:PAGE]) != p.shape_page[y['s_times']:]:
        raise ValueError('not a Shadow Warriors sprite build of this version')
    return have


def dress_figures(nex, rules):
    """A paint file's "figures" section as data: the kinds' colours, and whether the silhouettes are made with an outline. No code changes."""
    from . import recolour as rc
    _own_build(nex)
    new = Patch(rules=rules)
    return rc.splice(nex, {k: new.extra_banks[k] for k in (HOOK_PAGE // 2, SHAPE_PAGE // 2)})[0]


def recolour(nex, cmap):
    """The figures' patterns are made in play: the map holds only the "figures" section (dress_figures)"""
    _own_build(nex)
    if cmap:
        raise ValueError('Shadow Warriors: only the "figures" section can be painted')
    return nex, {'banks changed': []}


def colour_identity(peek):
    """What a paint file's keys mean: the kinds, in the game whose unpatched named code bytes these are"""
    hooked, d = {S(n) for n in SITES}, hashlib.md5()
    for k in sorted(T.sites):
        if T.expected(k) and S(k) not in hooked:
            d.update(bytes(peek(S(k) + i) for i in range(len(T.expected(k)))))
    d.update(json.dumps([KINDS, TABLES], sort_keys=True).encode())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'figure kind: body, inside, outline', 'inputs': d.hexdigest(), 'geometry': None}


def figure_rules():
    p = os.path.join(ROOT, COLOURS)
    if not os.path.exists(p):
        return None
    with open(p) as f:
        return json.load(f).get('figures')


class Plain(tailplace.Plain128):
    """The conversion alone, with the 128K's ROMs; the start-up tail as in the sprite build"""
    uses_printer_buffer, tail_addr = True, S('local.tile.pool')

    def __init__(self):
        tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)
        tailplace.bring_rom128(self, self.PAGE, REGS_ROM)


def build(z80, out, name, say=print, pack_path=None):
    """The plain build, the sprite build, the one without outlines and, where the paintings are, the one with "Painted scenery" and its pack, with their
    boot checks -> (ok, the sprite patch, (the pack, what is in it) or None). pack_path: a test build's, for a start without a loader"""
    from . import z80tonex as zt
    good, main, pack, music = True, None, None, None
    look = {}
    if sm.folder():
        music = sm.Music(os.path.join(sm.folder(), sm.FILE))
    if pp.folder():
        pack = pp.picture_pack(pp.folder())[:2]
        look = {'pack_bank': pp.reader_bank(load_profile()['painted_hooks'], pack_path)}
        with open(os.path.join(out, name + '.nxb'), 'wb') as f:
            f.write(pack[0])
    kinds = [('Plain', '', Plain()), ('Sprites', '_sprites', Patch(rules=figure_rules(), **look)), ('No outline', '_nooutline', Patch(rules=figure_rules(), thin=True, **look))]
    if pack:
        kinds.append(('Painted', '_painted', Patch(rules=figure_rules(), scenery=True, **look)))
    if music:
        kinds.append(('Music', '_music', Patch(rules=figure_rules(), music=music, **look)))
    for label, ending, patch in kinds:
        path = os.path.join(out, name + ending + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        tail = conv[1], conv[1] + len(conv[2])
        bad = [q for more in (False, True) for q in nextboot.check(path, z80, patch, tail, nexload=more)]
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        good = good and not bad
        main = patch if ending == '_sprites' else main
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        toggles = dict(figoutline.toggle(name + '_nooutline.nex'))
        if pack:
            toggles[pp.TOGGLE] = {'logic': False, 'what': 'the streets, the figures, the panel and the texts painted, from the picture pack beside the patch', 'default': name + '_painted.nex',
                                  'loading': None, 'colours': {}}
        if music:
            toggles[sm.TOGGLE] = {'logic': False, 'what': 'the tunes of the Atari ST version on the second AY; the game\'s own effects stay', 'default': name + '_music.nex', 'loading': None, 'colours': {}}
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    build.music = music
    return good, main, pack


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """The hooks against the original over a recording (shadow_warriors_check.py)"""
    from . import shadow_warriors_check as ck
    return ck.verify(patch, rzx_path, stop, collect, progress)


def unit_tests(patch, states):
    """The cases no recording reaches"""
    from . import shadow_warriors_check as ck
    return ck.unit_tests(patch, states)


def auto_painted(a, rec, pack, say, plant):
    """The same recording with "Painted scenery" on, against the paintings"""
    from . import shadow_warriors_painted_check as pc
    patch, paint = Patch(rules=figure_rules(), scenery=True), pp.folder()
    c, ex = pc.verify(patch, paint, pack, rec, stop=getattr(a, 'quick', None), collect=400)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not c['pictures compared'] or not c['panels compared'] or not c['texts compared'] or c['figures without a painting'] or c['blocks without room']:
        fails['nothing checked, or not all of it'] = 1
    say('Painted   : %d frames; %d figures, at most %d sprites and %d new patterns an update; %d pictures, %d panels and %d texts dot for dot as the paintings have them -> %s' % (
        c['frames'], c['plot'], c['most sprites'], c['most new patterns'], c['pictures compared'], c['panels compared'], c['texts compared'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:300]))
    states = pc.verify.last.states
    fails.update({k: 1 for k in pc.start(patch, pack, *next(iter(states.values()))[0])})
    say('Painted   : the start with the pack and without it: %s' % ('PASS' if not any(k.startswith('the start') for k in fails) else 'FAILED'))
    one = pc.verify(patch, paint, pack, rec, stop=min(getattr(a, 'quick', None) or 3000, 3000), big=False)[0]           # the pictures behind the texts from the card
    small = {k: v for k, v in one.items() if k.endswith('!')}
    say('Painted   : a Next with 1 MB: %d frames, %d pictures, %d texts -> %s' % (one['frames'], one['pictures compared'], one['texts compared'], 'IDENTICAL' if not small else 'FAILED %s' % small))
    u = pc.cut_figures(patch, paint, pack, states)
    bad = {k: v for k, v in u.items() if k.endswith('!')}
    bad.update(small)
    say('Painted   : %d cut figures, %d lists of more than fit -> %s' % (u['figures at the edges'], u['more figures than fit'], 'PASS' if not bad else 'FAIL %s' % bad))
    return not fails and not bad and (not plant or all(pc.negatives(paint, pack, rec, say).values()))


def auto_music(a, rec, music, say, plant):
    """The same recording with "Atari ST music" on, against the tunes and the scenes"""
    from . import shadow_warriors_music_check as mc
    ok = mc.apart(music)
    say('Music     : its bytes are the same with every other line, and no other line changes one of them: %s' % ('PASS' if ok else 'FAILED'))
    stop = getattr(a, 'quick', None)
    k = mc.verify(Patch(rules=figure_rules(), music=music), rec, stop=stop)
    more = mc.exits(k)
    fails = {n: v for n, v in {**k.c, **more}.items() if n.endswith('!') and not (stop and n == 'game over: never looked at!')}
    if not k.c['frames compared']:
        fails['nothing checked'] = 1
    say('Music     : %d frames; %d ticks compared, in time to %.2f of a frame; %s; memory, registers and the first AY as without it -> %s' % (
        k.c['frames'], k.c['frames compared'], k.off, ', '.join('tune %s' % n.split()[-1] for n in sorted(k.c, key=lambda n: (len(n), n)) if n.startswith('heard: ')), 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    for n, v in k.ex.items():
        say('            %s: %s' % (n, str(v)[:300]))
    t, u = mc.tunes(Patch(music=music)), mc.cases(Patch(music=music))
    bad = {n: v for n, v in {**t.c, **u.c}.items() if n.endswith('!')}
    say('Music     : %d tunes, %d frames of them, and what no recording shows -> %s' % (len(sm.TUNES), t.c['frames of the tunes'], 'PASS' if not bad else 'FAIL %s' % bad))
    return ok and not fails and not bad and (not plant or all(mc.negatives(music, rec, say).values()))


def auto(a, z80, name, out, say):
    """Build and prove (nexclash.py)"""
    from . import lookcheck, runchecks, spritecheck, visiblecheck
    from . import shadow_warriors_check as ck
    say('Game      : %s' % name)
    say('Engine    : %s (everything the figure plotter draws as sprites; the scenery stays the game\'s)' % GAME)
    ok, patch, pack = build(z80, out, name, say)
    if pack:
        from . import nxb
        a.nxc_pack = nxb.declare(pack[0], pack[1], pp.TOGGLE, pp.PACK_BANK, 'NEXCLASH_PAINTINGS=FOLDER python3 nexclash.py auto SHADOW.z80 (games/shadow_warriors.md)')
        say('Pictures  : %d bytes, %d entries: "%s"' % (len(pack[0]), len(pack[1]), pp.TOGGLE))
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = ck.verify(patch, r, stop=getattr(a, 'quick', None), collect=400)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['plot'] or not c['pictures compared'] or not c['sprite dots']:
            fails['nothing checked'] = 1
        chk = ck.verify.last
        text = spritecheck.report(runchecks.RUN, chk.seen, declared='')
        if chk.seen.without or not chk.seen.figures:
            fails['figures without a sprite'] = chk.seen.without
        looks = lookcheck.own(runchecks.RUN, chk.own_dots, source='screen')
        if chk.own_dots.wrong or not chk.own_dots.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        cells = [c['cells a figure shares with the scenery'], c['of them, scenery dots changed: build'], c['of them, scenery dots changed: original']]
        if visiblecheck.report(runchecks.RUN, 'cells of the view that hold a figure and scenery: scenery dots unlike the scenery without figures', *cells).get('status') == 'fail':
            fails['scenery beside a figure'] = cells[1]
        say('Verify    : %s  %d frames; %d figures, at most %d sprites and %d new patterns an update; %d pictures dot for dot -> %s' % (
            os.path.basename(str(r)), c['frames'], c['plot'], c['most sprites'], c['most new patterns'], c['pictures compared'],
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            %d cells shared by a figure and scenery: scenery changed in %d of them, in the original in %d' % tuple(cells))
        say('            %s; %s' % (text, looks))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
        states = ck.pick(states)
        u = ck.unit_tests(patch, states) if states else {'no state for the unit cases!': 1}
        bad = {k: v for k, v in u.items() if k.endswith('!')}
        say('Unit      : %d silhouettes, %d cut figures, %d more than fit (%d with patterns made), %d fade steps, %d pad and %d pause cases -> %s' % (
            u.get('silhouettes', 0), u.get('figures at the edges', 0), u.get('figures handed to the game', 0), u.get('refused with patterns made', 0), u.get('fade steps', 0), u.get('pad cases', 0), u.get('pause cases', 0),
            'PASS' if not bad else 'FAIL %s' % bad))
        looks = ck.look_tests(states) if states and not i else {}
        odd = {k: v for k, v in looks.items() if k.endswith('!')}
        if looks:
            say('Looks     : %d cut figures without outlines and painted -> %s' % (looks['figures at the edges'], 'PASS' if not odd else 'FAIL %s' % odd))
        ck.all_loads(patch, chk.moments)
        e = ck.exits(patch, chk.moments)
        lost = {k: v for k, v in e.items() if k.endswith('!')}
        say('Registers : behind %s: every register, flag, the stack and the interrupts\' state as the game\'s own code has them, or proved dead -> %s' % (
            ', '.join('%d %s' % (e[n + ': exits'], n) for n in ck.HOOKS.values()), 'PASS' if not lost else 'FAIL %s %s' % (lost, getattr(ck.exits, 'ex', ''))))
        ok = ok and not fails and not bad and not odd and not lost
        if pack:
            ok = auto_painted(a, r, pack[0], say, not i) and ok
        if build.music:
            ok = auto_music(a, r, build.music, say, not i) and ok
        if not i and states:
            outcomes = {}
            for n, p in ck.negative_patches().items():
                bad = sorted(k for k in ck.unit_tests(p, states[:4], enough=1) if k.endswith('!')) or sorted(k for k in ck.exits(p, chk.moments, enough=1) if k.endswith('!'))
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-1] if bad else 'MISSED'))
                outcomes[n] = bool(bad)
            runchecks.negatives(runchecks.RUN, outcomes)
            ok = ok and all(outcomes.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
