"""Shadow Warriors (Ocean 1990, 128K): everything its figure plotter draws as hardware sprites, in the cells' own colours; a pad; the original's pace.
Hooks: asm/shadow_warriors_hooks.asm; places: docs/sites/shadow_warriors.json; facts and proof: games/shadow_warriors.md. The picture is the
original's dot for dot (its figures stand on whole cells and carry their own colours): there is no colour clash here to take away."""
import hashlib
import json
import os

from . import hooklib, hwaddr, nextboot, sitetable, tailplace

GAME = 'shadow_warriors'
CMP = tuple(r for r in hooklib.CMP_R if r != 15)        # R: read by the game behind a HALT or a wait only (games/shadow_warriors.md)
T = sitetable.load(GAME)
S = T.site
RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                                           # not-address: a Next memory page
ALT_PAGE, HOOK_PAGE, PAT_PAGE, SHAPE_PAGE, MASK_PAGE = 24, 26, 27, 28, 30     # not-address: Next pages (the asm's); MASK_PAGE and the next
ZEROS, REGS_ROM = 0x3C98, 0x3CCD                        # not-address: zeros of the 128K's ROM 1 from here on; the start-up's registers in them
KEYPAD = 0x386E                                         # not-address: from here to those zeros ROM 1 has its keypad code, never run here
SITES = {'plotter.entry': (0xC3, 't_plot', 3), 'local.copy.row': (0xCD, 't_row', 6), 'local.round.load': (0xCD, 't_load', 3),
         'local.round.unpack': (0xCD, 't_unpack', 3),
         'local.view.fade': (0xCD, 't_fade', 3), 'keys.read': (0xC3, 't_pad', 3), 'local.pause.call': (0xD4, 't_pause', 3)}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_profile():
    with open(os.path.join(ROOT, 'docs', 'profiles', GAME + '.json')) as f:
        return json.load(f)


def is_shadow_warriors(snap):
    return T.accepts(snap)


def nibbles():
    """Four dots -> two bytes of dot masks"""
    return bytes(sum(m for k, m in ((3, 0xF0), (2, 0x0F)) if (n >> (2 * (1 - i)) & 3) >> (k - 2) & 1) for n in range(16) for i in (0, 1))


class Patch:
    name = 'Shadow Warriors: the figures -> hardware sprites in the cells\' own colours'
    uses_printer_buffer = keep_printer_buffer = True    # the game's interrupt and paging code is there
    hook_page_data = stub_extra = b''
    setup_call = None                   # no set-up of its own: the round's load makes the colours
    tail_addr = S('local.tile.pool')    # the start-up's tail: the plotter writes there before it reads; the bytes under the stack are code
    max_tail = 128

    def __init__(self, prof=None, poke=None, unhook=(), shape_poke=None, thin=False):
        """thin: the figures without their outlines. poke: {(label, offset): bytes}, shape_poke: the same in the silhouettes' page, unhook: sites left
        alone (planted faults)"""
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.code, self.shapes = (bytes.fromhex(h[k]) for k in ('rom', 'code', 'shapes'))
        if thin:
            shape_poke = {('s_thin', 0): b'\x01', **(shape_poke or {})}
        self.sites = [(S(n), T.expected(n)[:size], (bytes([op]) + y[label].to_bytes(2, 'little')).ljust(size, b'\0'))
                      for n, (op, label, size) in SITES.items() if n not in unhook]
        self.extra_banks = {}
        tailplace.bring_rom128(self, ALT_PAGE, REGS_ROM)
        high, at = bytearray(self.page), y['ROM_ORG'] - PAGE
        if not KEYPAD <= y['ROM_ORG'] <= y['rom_end'] < ZEROS or any(high[ZEROS - PAGE:REGS_ROM - PAGE + 20]):     # not-address: registers
            raise ValueError('the hooks\' or the start-up\'s place in the 128K\'s ROM 1 is not as expected')
        high[at:at + len(self.rom_code)] = self.rom_code
        page = bytearray(PAGE)
        page[y['v_sp']:y['v_sp'] + len(self.code)] = self.code
        page[y['SLOTOF']:y['KEYLO']] = b'\xff' * (y['KEYLO'] - y['SLOTOF'])
        page[y['NIB']:y['NIB'] + 32] = nibbles()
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
                            SHAPE_PAGE // 2: self.shape_page + bytes(PAGE), MASK_PAGE // 2: bytes(2 * PAGE)}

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


class Plain(tailplace.Plain128):
    """The conversion alone, with the 128K's ROMs; the start-up tail as in the sprite build"""
    uses_printer_buffer, tail_addr = True, S('local.tile.pool')

    def __init__(self):
        tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)
        tailplace.bring_rom128(self, self.PAGE, REGS_ROM)


def build(z80, out, name, say=print):
    """The plain build and the sprite build, with their boot checks -> (ok, the sprite patch)"""
    from . import z80tonex as zt
    good, main = True, None
    for label, ending, patch in (('Plain', '', Plain()), ('Sprites', '_sprites', Patch())):
        path = os.path.join(out, name + ending + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        tail = conv[1], conv[1] + len(conv[2])
        bad = [q for more in (False, True) for q in nextboot.check(path, z80, patch, tail, nexload=more)]
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        good, main = good and not bad, patch
    return good, main


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """The hooks against the original over a recording (shadow_warriors_check.py)"""
    from . import shadow_warriors_check as ck
    return ck.verify(patch, rzx_path, stop, collect, progress)


def unit_tests(patch, states):
    """The cases no recording reaches"""
    from . import shadow_warriors_check as ck
    return ck.unit_tests(patch, states)


def auto(a, z80, name, out, say):
    """Build and prove (nexclash.py)"""
    from . import runchecks
    from . import shadow_warriors_check as ck
    say('Game      : %s' % name)
    say('Engine    : %s (everything the figure plotter draws as sprites; the scenery stays the game\'s)' % GAME)
    ok, patch = build(z80, out, name, say)
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': {}}, f, indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = ck.verify(patch, r, stop=getattr(a, 'quick', None), collect=400)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['plot'] or not c['pictures compared'] or not c['sprite dots']:
            fails['nothing checked'] = 1
        say('Verify    : %s  %d frames; %d figures, at most %d sprites and %d new patterns an update; %d pictures dot for dot -> %s' % (
            os.path.basename(str(r)), c['frames'], c['plot'], c['most sprites'], c['most new patterns'], c['pictures compared'],
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
        states = ck.pick(states)
        u = ck.unit_tests(patch, states) if states else {'no state for the unit cases!': 1}
        bad = {k: v for k, v in u.items() if k.endswith('!')}
        say('Unit      : %d cut figures, %d more than fit, %d fade steps, %d pad and %d pause cases -> %s' % (
            u.get('figures at the edges', 0), u.get('figures handed to the game', 0), u.get('fade steps', 0), u.get('pad cases', 0), u.get('pause cases', 0),
            'PASS' if not bad else 'FAIL %s' % bad))
        ok = ok and not fails and not bad
        if not i and states:
            outcomes = {}
            for n, p in ck.negative_patches().items():
                bad = sorted(k for k in ck.unit_tests(p, states[:4], enough=1) if k.endswith('!'))
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-1] if bad else 'MISSED'))
                outcomes[n] = bool(bad)
            runchecks.negatives(runchecks.RUN, outcomes)
            ok = ok and all(outcomes.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
