"""Thunderbirds (Grandslam, 1989, 128K) - engine 'thunderbirds': the moving figures as hardware sprites over the game's own
screen. Mission 1 only (the recording's scope). Facts, design and results: games/thunderbirds.md and
docs/sites/thunderbirds.json.

The game plots each figure into a back buffer with one masked plotter (the figure's ink ANDed with the game's own depth
map), then copies the buffer to the screen. Hooks at the plotter's three store sites note each non-zero ink byte; after the
window copy the pass hook shows the noted pixels as 4-bit sprites, one colour for each figure type. The original plot runs
as the game wrote it, so every screen byte stays the original's. The figure pass runs at 28 MHz inside a pace window.
The hook bytes come from the profile (asm/thunderbirds_hooks.asm, tools/asm2profile.py); no game data is stored here.
"""
import hashlib
import os

from . import enginekit, hooklib, hwaddr, sitetable, z80tonex as zt
from .detectors import is_thunderbirds      # noqa: F401  (the registry's detector)

ENGINE = 'thunderbirds'
T = sitetable.load(ENGINE)
S = T.site
BANK = hwaddr.BANK_SIZE
CODE_PAGE, ROM_PAGE = 24, 25                    # Next pages: the hooks' page, the ROM image the game sees (with the veneers)
TAIL_ADDR = S('start.tail')                     # 1605 bytes the whole recording never reads, writes or runs (measured)
CMP = tuple(hooklib.CMP)                        # all but R (the game never reads it: LD A,R is never run), T, MEMPTR

# site name: (veneer symbol, bytes the JP covers); the original bytes come from the sites table and the snapshot
SITES = {
    'local.pass.entry': ('v_pass', 3),
    'local.pass.exit': ('v_exit', 3),
    'plotter.write': ('v_s34', 3),
    'local.plot.store_right': ('v_s42', 3),
    'local.plot.store_noshift': ('v_s62', 3),
    'copier.entry': ('v_copy', 3),
}
PASS_ENTRY, PASS_EXIT = S('local.pass.entry'), S('local.pass.exit')
STORE_L, STORE_R, STORE_N = S('plotter.write'), S('local.plot.store_right'), S('local.plot.store_noshift')
COPIER = S('copier.entry')
BUFFER = S('buffer.base')
FIGURES = S('figure.table')
CALLER_MAIN = S('local.pass.caller_main')
# the bytes a JP leaves behind inside a patched site (nothing may jump to them)
INTERIORS = tuple(S(n) + k for n, (sym, c) in SITES.items() for k in range(1, c)) + (STORE_L + 3, STORE_N + 3, STORE_N + 4)


def load_profile():
    return enginekit.load_profile(ENGINE)


def _bank_of(snap, a):
    """(bank, offset) of a game address: banks 5 and 2 below 0xC000, the paged bank above."""
    if a < BANK:
        raise ValueError('site %04X is below RAM' % a)
    if a < 2 * BANK:
        return 5, a - BANK
    if a < 3 * BANK:
        return 2, a - 2 * BANK
    return snap.port7ffd & 7, a - 3 * BANK


class Patch:
    name = 'Thunderbirds: the figures as hardware sprites'
    uses_printer_buffer = False
    keep_printer_buffer = True              # 0x5B00 is read before it is written: NEXLOAD's leftovers there must stay
    hook_page_data = b''
    setup_call = 0xD000                     # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, hooks=True):
        self.hooks = hooks
        self.prof = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in self.prof['syms'].items()}
        self.sites = []
        self.extra_banks = {}
        if not hooks:
            self.stub_extra = b''
            self.setup_call = None
            return
        from .build import rom48
        rom = rom48()
        self.stub_extra = bytes.fromhex(self.prof['setup'])
        lo, hi = self.syms['ven'], self.syms['ven_end']
        if set(rom[lo:hi]) != {0xFF}:
            raise ValueError('the veneers would overwrite ROM code')
        self.slot1 = (ROM_PAGE, self.syms['regblock'])
        self.altrom = self.altrom0 = (lo, hi)
        self.ram = bytearray(8192)
        code = bytes.fromhex(self.prof['page'])
        self.ram[:len(code)] = code
        ven = bytes.fromhex(self.prof['ven'])
        self.ram[lo - 0x2000:hi - 0x2000] = ven
        self.page = bytearray(rom[0x2000:BANK])
        self.page[lo - 0x2000:hi - 0x2000] = ven
        self.extra_banks = {CODE_PAGE // 2: bytes(self.ram) + bytes(self.page)}
        for name, (sym, n) in SITES.items():
            old = bytes.fromhex(T.sites[name]['bytes'])[:n]
            self.sites.append((S(name), old, bytes((0xC3,)) + zt.w16(self.syms[sym])))

    def apply(self, snap):
        bad = [c for c in T.check(snap) if c[0] != 'machine']       # (the converter's snapshot has no machine name)
        if bad or not snap.is128:
            raise ValueError('Not the supported Thunderbirds snapshot: %s' % (bad[:3],))
        banks = {i: bytearray(snap.banks[i]) for i in snap.banks}
        for a, old, new in self.sites:
            b, at = _bank_of(snap, a)
            if bytes(banks[b][at:at + len(old)]) != old:
                raise ValueError('Original bytes differ at %04X' % a)
            banks[b][at:at + len(new)] = new
        snap.banks = type(snap.banks)((i, bytes(banks[i])) for i in banks)


class PlainPatch(Patch):
    name = 'Thunderbirds plain conversion'

    def __init__(self):
        Patch.__init__(self, hooks=False)


def build(source, destination):
    p = Patch()
    zt.convert(str(source), str(destination), TAIL_ADDR, True, quiet=True, patch=p)
    return p

