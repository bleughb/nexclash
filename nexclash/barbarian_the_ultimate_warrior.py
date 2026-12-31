"""Barbarian: The Ultimate Warrior (Palace Software, 48K) - engine 'barbarian_the_ultimate_warrior': every figure as
hardware sprites. Facts and decisions: games/barbarian_the_ultimate_warrior.md; hooks:
asm/barbarian_the_ultimate_warrior_hooks.asm; places: docs/sites/barbarian_the_ultimate_warrior.json.

The game composes a frame in a back buffer (SITE buffer.base, 32 bytes a row): it restores clean scenery into it, draws
the figures through ONE piece plotter (an actor's pieces by CALL, the object and floor pieces by JP), then the copier
shows it. The hook at the plotter's entry runs the game's own plotter twice on scratch copies of the buffer in the
Next page at MMU slot 1: plane 0 (0x00 before the call) takes the ink, plane 1 (0xFF) takes ink plus the bits the piece
leaves alone, so for every call the original's buffer result is (buffer AND plane 1) OR plane 0 and the live buffer keeps
the scenery. The hook at the copier's entry shows plane 0 as 16 x 16 sprites (a palette bank a figure type: the player,
the opponent, the third actor, the objects), takes the figures' paper out of the buffer and clears the planes.

The lines of the menu, each a build of its own here:
  Sprites   the clash fix, as above, at the original's pace
  Enhanced  "Enhanced colours": the painted figures (barbarian_the_ultimate_warrior_painted.py) as sprites over the game's own scenery
  Painted   "Painted scenery": those over painted scenery, panel and pages on Layer 2, from a picture pack beside the patch
  Music     "Atari ST music": the tunes on the second AY (barbarian_the_ultimate_warrior_music.py), with any of the others
The proof is in barbarian_the_ultimate_warrior_check.py, barbarian_the_ultimate_warrior_music_check.py and barbarian_the_ultimate_warrior_scenes.py.
"""
import collections
import os

from . import barbarian_the_ultimate_warrior_music as bm
from . import barbarian_the_ultimate_warrior_painted as bp
from . import hwaddr, runchecks, sitetable
from .detectors import is_barbarian_the_ultimate_warrior      # noqa: F401  (the registry's detector)
from .hooklib import CMP
from .z80tonex import rom48

NAME = 'barbarian_the_ultimate_warrior'
T = sitetable.load(NAME)
S = T.site
PAGE = 24                   # Next page at MMU slot 1 for the whole game (bank 12's first half); bank 12's second half: slot 0 while a hook runs
CODE_ORG = 0x3800           # hook code in the page
RESTORE = 0x3E00            # not-address: the page's layout (asm: PLANE0 ... REGBLOCK)
REGBLOCK = 0x3F00
FIGCODE = 0x0400            # not-address: in the page of slot 0: "Enhanced colours" (asm: shared)
F_FIG, F_PNT, F_MUS = 0x3DFD, 0x3DFE, 0x3DFF       # the flags of the menu's lines in the slot-1 page
ROM_BANK = 23               # a copy of the ROM: its first page is at slot 0 for the whole game, with room in it for the G+H menu's way in
MUSIC_BANK = 11             # "Atari ST music": the player and the tunes (asm: shared: MUSPG)
Y_WAYS = 0x3400             # and "Painted scenery"'s ways in (asm: shared: Y_WIPE)
PLANE0, PLANE1, PSIZE = 0x2000, 0x2C00, 0xC00
TAIL_ADDR = hwaddr.PRINTER_BUFFER
START = 0x89A8              # not-address: the program counter of a start state, where the tape's loader jumps to
COLOURS = ('bright yellow (the player)', 'magenta (the opponent)', 'bright cyan (the third actor)',
           'white (objects: weapons, the floor piece, flying parts)')


def load_profile():
    from . import enginekit
    return enginekit.load_profile(NAME)


def restore_tail(p, s):
    """The start-up tail puts the snapshot's bytes back before the game starts (as Jack the Nipper's): the tail jumps to
    code in the slot-1 page, which copies a backup over the tail and runs the tail's register restore again."""
    from . import z80tonex as zt
    tail, _, restore, _ = zt.build_tail(s, p.tail_addr, p.slot1, False)
    entry = RESTORE + len(tail)
    slot0 = b'\xED\x91' + bytes((hwaddr.NR_MMU0, 2 * ROM_BANK)) if p.rom_copy else b''
    code = (b'\xF3' + slot0 + b'\x21' + zt.w16(RESTORE) + b'\x11' + zt.w16(p.tail_addr) + b'\x01' + zt.w16(len(tail)) + b'\xED\xB0'
            + tail[restore:])
    end = entry + len(code)
    if end > REGBLOCK:
        raise ValueError('tail restore 0x%04X-0x%04X runs into the register block' % (RESTORE, end))
    page = bytearray(p.page)
    page[RESTORE - 0x2000:entry - 0x2000] = bytes(s.read(p.tail_addr + i) for i in range(len(tail)))
    page[entry - 0x2000:end - 0x2000] = code
    p.page = bytes(page)
    p.original_pc, p.tail_restore_bytes, s.pc = s.pc, len(tail), entry


class _PagePatch:
    """What both builds share: the slot-1 page, the tail restore."""
    stub_extra = b''
    setup_call = None
    hook_page_data = b''
    uses_printer_buffer = True
    started = False                         # the boot checks set it: memory as the game finds it, not as the build has it
    rom_copy = False                        # slot 0 has the copy of the ROM (ROM_BANK) while the game runs
    keep_printer_buffer = True              # the game reads 253 bytes of the printer buffer
    tail_addr = TAIL_ADDR

    def __init__(self, code=b''):
        page = bytearray(8192)
        page[PLANE1 - 0x2000:PLANE1 - 0x2000 + PSIZE] = b'\xFF' * PSIZE        # plane 1 reads 0xFF before a call
        page[CODE_ORG - 0x2000:CODE_ORG - 0x2000 + len(code)] = code
        self.page = bytes(page)
        self.slot1 = (PAGE, REGBLOCK)
        self.sites, self.low, self.more = [], bytes(8192), {}       # the sites, bank 12's second half, the banks of the lines that are on

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Barbarian patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:hwaddr.BANK_SIZE]), bytes(ram[hwaddr.BANK_SIZE:2 * hwaddr.BANK_SIZE]), bytes(ram[2 * hwaddr.BANK_SIZE:])
        restore_tail(self, snap)
        self.extra_banks = {PAGE // 2: self.page + self.low, **self.more}


class PlainPatch(_PagePatch):
    """The plain .nex: no hooks; the slot-1 page holds only the tail restore."""
    name = 'Barbarian plain conversion'
    rom_copy = True                         # the game reads bytes of the ROM as data (site local.answer.offset), and the Next's own has others there

    def __init__(self):
        super().__init__()
        self.more = {ROM_BANK: bytes(rom48())}


class Patch(_PagePatch):
    """The clash fix; figures: the painted ones (barbarian_the_ultimate_warrior_painted.Figures), "Enhanced colours"; painted: "Painted scenery", which goes with them;
    pack_path: a test build's, for a loader that does not write it; music: "Atari ST music" (barbarian_the_ultimate_warrior_music.Music); room: banks of the lines that are off, listed empty: a line cannot add banks"""
    name = 'Barbarian figures -> hardware sprites (slot-1 page, two-plane scratch redirect)'
    rom_copy = True

    def apply(self, snap):
        if snap.pc == START:        # the tape's border is white; the game's first instructions make it black, the start-up takes longer than a moment
            snap.border = 0
        if self.painted:
            if self.started:        # what the start-up leaves when there is no pack
                self.page = self.page[:F_PNT - 0x2000] + b'\0' + self.page[F_PNT - 0x1FFF:]
            self.more[bp.PACK_BANK] = bytes(self.reader) + self.paint
        super().apply(snap)

    def __init__(self, prof=None, figures=None, painted=False, pack_path=None, room=(), music=None):
        self.prof, self.figures, self.painted, self.music = prof or load_profile(), figures, painted, music
        if painted and not figures:
            raise ValueError('the painted scenery goes with the painted figures')
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        if self.syms['h_plot'] != CODE_ORG:
            raise ValueError('hook code assembled at 0x%04X, not 0x%04X' % (self.syms['h_plot'], CODE_ORG))
        self.code = bytes.fromhex(h['page'])
        super().__init__(self.code)
        self.more = {ROM_BANK: bytes(rom48()), **{k: bytes(hwaddr.BANK_SIZE) for k in room}}
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = self.syms['setup']
        self.low = bytes.fromhex(h['low']).ljust(8192, b'\0')
        jump = lambda site, op, at: (S(site), T.expected(site)[:3], bytes((op,)) + at.to_bytes(2, 'little'))
        self.sites = [jump('plotter.entry', 0xC3, self.syms['h_plot']), jump('copier.entry', 0xC3, self.syms['h_copy'])]
        wipes = [jump('local.clear.line', 0xC3, self.syms['b_line']), jump('local.clear.short', 0xC3, self.syms['b_short']),
                 jump('local.scene.colours', 0xC3, self.syms['b_row'])]
        self.sites += wipes
        if figures:
            g = self.prof['figures_hooks']
            y = self.fig_syms = figure_syms(self.prof)
            ways, code = bytes.fromhex(g['ways']), bytes.fromhex(g['figs'])[:y['packs'] - FIGCODE]
            page, low = bytearray(self.page), bytearray(self.low)
            page[:len(ways)] = ways
            state = bytes.fromhex(g['state'])
            page[y['state'] - 0x2000:y['state'] - 0x2000 + len(state)] = state
            page[F_FIG - 0x2000] = 1
            low[FIGCODE:FIGCODE + len(code)] = code
            low[y['packs']:y['packs'] + len(figures.tables)] = figures.tables
            self.page, self.low = bytes(page), bytes(low)
            self.more.update({bp.FIG_PAGE // 2 + k: figures.packed[k * hwaddr.BANK_SIZE:(k + 1) * hwaddr.BANK_SIZE].ljust(hwaddr.BANK_SIZE, b'\0')
                              for k in range(bp.FIG_PAGES // 2)})
            # the plotter is the game's own again: the figures go on being drawn into its buffer, which this line never shows
            self.sites = [jump('copier.entry', 0xC3, y['x_copy']), jump('local.actor.picture', 0xC3, y['x_act']),
                          jump('local.actor.pieces', 0xCD, y['x_draw']),
                          jump('local.object.draw', 0xC3, y['x_obj']), jump('local.star.print', 0xCD, y['x_star'])] + wipes
        if painted:
            g = self.prof['painted_hooks']
            y = {k: int(v, 16) for k, v in g['syms'].items()}
            page, ways = bytearray(self.page), bytes.fromhex(g['yways'])
            page[Y_WAYS - 0x2000:Y_WAYS - 0x2000 + len(ways)] = ways
            page[F_PNT - 0x2000] = 1
            self.page = bytes(page)
            self.reader = bp.reader_page(self.prof['pack_hooks'], pack_path)
            self.paint = bytes.fromhex(g['paint']).ljust(8192, b'\0')
            self.sites += [jump(n, op, y[e]) for n, op, e in (
                ('local.text.print', 0xC3, 'y_text'), ('local.clear.cells', 0xCD, 'y_cells'), ('local.clear.cells22', 0xCD, 'y_cells'),
                ('local.fade.in', 0xC3, 'y_in'), ('local.fade.out', 0xCD, 'y_out'), ('local.windows', 0xC3, 'y_windows'),
                ('local.serpent.picture', 0xC3, 'y_serpent'))]
        if music:                   # bytes and sites of its own only: it goes with every other line
            g = self.prof['music_hooks']
            z = self.music_syms = {k: int(v, 16) for k, v in g['syms'].items()}
            page, low = bytearray(self.page), bytearray(self.low)
            for at, part in (('Z_WAYS', 'zways'), ('Z_MORE', 'zmore'), ('Z_LAST', 'zlast')):
                b, o = bytes.fromhex(g[part]), z[at] - 0x2000
                if any(page[o:o + len(b)]):
                    raise ValueError('no room for the music\'s hooks at %04X' % z[at])
                page[o:o + len(b)] = b
            page[F_MUS - 0x2000] = 1
            o = z['hlib_pace_wait']         # LD B,A / LD A,(the window's flag): z_wait does them
            if low[o:o + 4] != bytes((0x47, 0x3A, 0xAA, 0x3D)):
                raise ValueError('the pace\'s wait begins with other bytes: %s' % low[o:o + 4].hex())
            low[o:o + 3] = bytes((0xC3,)) + z['z_wait'].to_bytes(2, 'little')
            self.page, self.low = bytes(page), bytes(low)
            self.more[MUSIC_BANK], self.music_left = music.pages(z, bytes.fromhex(g['mus']))
            self.sites += [jump(n, op, z[e]) for n, op, e in (
                ('main.loop', 0xC3, 'z_halt'), ('local.delay.outer', 0xC3, 'z_delay'), ('local.key.down', 0xC3, 'z_keys'),
                ('local.beep.play', 0xC3, 'z_beep'), ('local.tune.menu', 0xCD, 'z_menu'), ('local.tune.end', 0xCD, 'z_menu'),
                ('local.page.first', 0xCD, 'z_page'), ('local.pause.begin', 0xCD, 'z_pause'), ('local.beep.rise', 0xCD, 'z_rise'))]
            self.sites.append((S('local.beep.up'), T.expected('local.beep.up')[:2], b'\x3E\x08'))      # the effects under the tune: MIC, not EAR


def figure_syms(prof=None):
    return {k: int(v, 16) for k, v in (prof or load_profile())['figures_hooks']['syms'].items()}


def painted_pack():
    """The picture pack from the paintings ($NEXCLASH_PAINTINGS) -> (its bytes, its entries, the Scenery), or None"""
    from . import nxc, nxcout
    paint = bp.folder()
    if not paint:
        return None
    nxc.ZX0_DIR = nxcout.zx0_dir()
    return bp.picture_pack(paint, nxc.zx0)


def painted_figures(z80, prof=None):
    """The painted figures ($NEXCLASH_PAINTINGS) for "Enhanced colours", or None"""
    from . import nxc, nxcout
    from .z80tonex import Z80Snapshot
    paint = bp.folder()
    if not paint:
        return None
    nxc.ZX0_DIR = nxcout.zx0_dir()
    return bp.Figures(paint, Z80Snapshot(str(z80)).read, figure_syms(prof), nxc.zx0)


def st_music():
    """The tunes from the kept trace ($NEXCLASH_MUSIC) for "Atari ST music", or None"""
    d = bm.folder()
    return bm.Music(os.path.join(d, bm.FILE)) if d else None


def build(z80, out, name, say=print):
    """Every line's build with its boot checks. -> (ok, the clash fix's patch); build.made: the paintings and the tunes it had"""
    import hashlib
    from . import z80tonex as zt
    from .enginekit import restored_boot_check
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    bad = []
    patch = None
    figures, pack, room = painted_figures(z80), painted_pack(), ()
    if figures:
        room = (bp.PACK_BANK, *range(bp.FIG_PAGE // 2, (bp.FIG_PAGE + bp.FIG_PAGES) // 2))
        with open(os.path.join(out, name + '.nxb'), 'wb') as f:
            f.write(pack[0])
        say('Figures   : %d different tiles, %d bytes packed, at most %d a figure' % (len(figures.tiles.at), len(figures.packed), figures.most))
        say('Pack      : %s.nxb  %d bytes, %d entries' % (name, len(pack[0]), len(pack[1])))
    music = st_music()
    if music:
        room += (MUSIC_BANK,)
    build.made = figures, pack, music
    path = os.environ.get('NEXCLASH_PACK_PATH') or None
    builds = [('Plain', PlainPatch(), ''), ('Sprites', Patch(room=room), '_sprites')]
    if figures:
        builds += [('Enhanced', Patch(figures=figures, room=room), '_enhanced'),
                   ('Painted', Patch(figures=figures, painted=True, pack_path=path, room=room), '_painted')]
    if music:
        builds.append(('Music', Patch(music=music, room=room), '_music'))
    for label, p, suffix in builds:
        path = os.path.join(out, name + suffix + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=p, keep_printer_buffer=True)
        p.started = True
        b = check(path, z80, p, (conv[1], conv[1] + len(conv[2])))
        b += restored_boot_check(path, z80, p) + restored_boot_check(path, z80, p, nexload=True)
        say('%-10s: %s  %s  boot %s  (tail 0x%04X, %d bytes, put back)' % (
            label, os.path.basename(path), md5(path), 'OK' if not b else 'MISMATCH %s' % str(b[:3])[:200],
            conv[1], len(conv[2])))
        bad += b
        patch = p if label == 'Sprites' else patch
    return not bad, patch


# ---------------------------------------------------------------------------------------------
# The proof: barbarian_the_ultimate_warrior_check.py (pictures, memory, registers, pace), barbarian_the_ultimate_warrior_music_check.py, barbarian_the_ultimate_warrior_scenes.py
# ---------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """One build over the recording, from its start -> (Counter, examples). auto() runs it in parts, every build"""
    from . import barbarian_the_ultimate_warrior_check as bc
    from . import barbarian_the_ultimate_warrior_music_check as mc
    from . import barbarian_the_ultimate_warrior_scenes as sc
    from .z80tonex import Z80Snapshot
    from .esxsim import Card
    snap = Z80Snapshot(sc.HAVE['z80'])
    patch.apply(snap)
    card = Card({sc.PACK: sc.HAVE['pack'][0]}) if patch.painted else None
    return bc.play((mc.MusicCheck if patch.music else bc.Check)(patch, snap, bp.folder(), card, most=4), rzx=rzx_path, stop=stop)


def unit_tests(patch, states=None):
    """What the recording does not show, for one build: the forced scenes -> Counter"""
    from . import barbarian_the_ultimate_warrior_scenes as sc
    build = ('painted' if patch.painted else 'figures' if patch.figures else 'fix') + (', music' if patch.music else '')
    out = collections.Counter()
    for _label, k, ex, _t in sc.run([(n, '_scene', (build, n)) for n in sc.SCENES]):
        out.update(k)
        out['scenes!'] += len(ex)
    return +out


def outputs(out, name, figures, music):
    """NAME_outputs.json: the lines of the menu"""
    import json
    lines = {}
    if figures:
        lines['Enhanced colours'] = {'logic': False, 'what': 'both fighters, the bodies, heads and objects as painted figures; the scenery is the game\'s own', 'default': name + '_enhanced.nex',
                                     'loading': None, 'colours': {}}
        lines[bp.TOGGLE] = {'logic': False, 'what': 'scenery, panel, pages and figures painted, from the picture pack beside the patch', 'default': name + '_painted.nex',
                            'loading': None, 'colours': {}}
    if music:
        lines[bm.TOGGLE] = {'logic': False, 'what': 'the tunes of the Atari ST version on the second AY; the game\'s own effects stay', 'default': name + '_music.nex', 'loading': None, 'colours': {}}
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': lines}, f, indent=1)


def auto(a, z80, name, out, say):
    """Build and prove (nexclash.py)"""
    from . import barbarian_the_ultimate_warrior_scenes as sc
    from .simrun import rzx_frames
    from .z80tonex import Z80Snapshot
    say('Game      : %s' % name)
    say('Engine    : %s (the figures as sprites, over the game\'s scenery or a painted one)' % NAME)
    ok, patch = build(str(z80), str(out), name, say)
    say('Colours   : %s' % '; '.join(COLOURS))
    builds = sc.have(z80, *build.made)
    outputs(str(out), name, sc.HAVE['figures'], sc.HAVE['music'])
    if sc.HAVE['pack']:
        from . import nxb
        a.nxc_pack = nxb.declare(sc.HAVE['pack'][0], sc.HAVE['pack'][1], bp.TOGGLE, bp.PACK_BANK, 'NEXCLASH_PAINTINGS=FOLDER python3 nexclash.py auto BARBARIAN.z80 (games/barbarian_the_ultimate_warrior.md)')
    snap = Z80Snapshot(str(z80))
    ram = bytes(hwaddr.SCREEN) + bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0])
    into = {k: sc.ways(sc.make(k)[0], ram) for k in builds}
    bad = {k: v[:3] for k, v in into.items() if v}
    say('Places    : a way of the game into the middle of a patched one: %s' % (bad or 'none, in %d builds' % len(builds)))
    ok = ok and not bad
    for i, r in enumerate(list(a.rzx or [])):
        frames, quick = rzx_frames(str(r))[0], getattr(a, 'quick', None)
        total, faults, slow = {}, {}, collections.Counter()
        for label, k, ex, t in sc.run(sc.jobs(builds, r, frames, quick, faults=not i) + ([] if i else sc.unit_tests(builds, quick))):
            kind, what = label.split(': ', 1)
            slow[kind] += t
            if kind == 'fault':
                faults[what] = bool(ex)
                say('Negative  : %s -> %s' % (what, 'caught (%s)' % ex[:110] if ex else 'MISSED'))
                continue
            say('Done      : %s: %d frames, %d pictures compared, %d faults (%.0f s)' % (label, k['frames'], k['pictures compared'], len(ex), t))
            c = total.setdefault((kind, what), collections.Counter())
            most = {q: max(c[q], k[q]) for q in k if 'worst' in q or 'fastest' in q or 'latest' in q or '(most)' in q}
            c.update(k)
            c.update({'faults!': len(ex)})
            c.update({q: v - c[q] for q, v in most.items()})
            for e in ex[:4]:
                say('            %s: %s' % (label, str(e)[:300]))
        compared = failed = 0
        for (kind, what), c in sorted(total.items()):
            n = c['pictures compared'] + c['starts'] + c['steps of the menu tune'] + c['steps of the fight tune'] + sum(v for q, v in c.items() if q.startswith('stands'))
            compared, failed = compared + n, failed + c['faults!'] + (not n)
            say('%-10s: %s: %d frames, %d pictures compared, %d hooks against the original\'s code, %d different pictures of the figures; worst second %.1f %% slower, %.1f %% faster -> %s' % (
                kind.capitalize(), what, c['frames'], c['pictures compared'], sum(v for q, v in c.items() if q.startswith('hook: ')), c['different pictures (most)'],
                c['worst second, per mille slower (report)'] / 10, c['fastest second, per mille faster (report)'] / 10, 'IDENTICAL' if n and not c['faults!'] else 'FAILED'))
        say('Unit      : %d planted faults, %d found; %s' % (len(faults), sum(faults.values()), ', '.join('%s %.0f s' % q for q in sorted(slow.items()))))
        runchecks.measured(runchecks.RUN, 'pictures and starts compared with the original and the paintings', compared, failed)
        if faults:
            runchecks.negatives(runchecks.RUN, faults)
        ok = ok and not failed and all(faults.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
