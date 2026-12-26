"""Bobby Bearing (The Edge 1986, 48K code): the balls and marks as hardware sprites over the game's own room.
Design: games/bobby_bearing.md. The hooks: asm/bobby_bearing_hooks.asm (a second, 4-bit buffer for the figures)."""
import hashlib
import os

from . import enginekit, hwaddr, sitetable

GAME = 'bobby_bearing'
T = sitetable.load(GAME)
S = T.site

ROM_ORG = 0x2100                # not-address: the hooks' place in alt ROM image 1
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1
BUF_PAGE = 28                   # not-address: three pages of the second buffer (the asm's BUFPG)
ST_PAGE = 31                    # not-address: the state page (the asm's STPG)
TAIL = 0x5E60                   # not-address: free over the whole recording (notes: Memory scan)
KINDS = ('bobby', 'brother', 'enemy', 'mark')
KINDTAB = 0x400                 # not-address: offset in the state page: body, inside, outline a kind
ROLE_ENTRIES = {k: (1 + 3 * i, 2 + 3 * i, 3 + 3 * i) for i, k in enumerate(KINDS)}
HOOKS = (('local.pass.begin', 'e_pass', 3), ('local.ball.plot', 'e_ball', 3), ('local.scenery.plot', 'e_scen', 3),
         ('local.copy.done', 'e_end', 4), ('local.cell.open', 'e_open', 3), ('local.bobby.entry1', 'e_bob1', 4),
         ('local.bobby.entry2', 'e_bob2', 3), ('local.end.wipe', 'e_hide', 3))


def load_profile():
    return enginekit.load_profile(GAME)


def is_bobby_bearing(snap):
    """The unpatched game's bytes at every named site, in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        from types import SimpleNamespace
        if not getattr(snap, 'is128', False):
            return False
        snap = SimpleNamespace(machine='128K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5])
                               + bytes(snap.banks[2]) + bytes(snap.banks[0]), banks=snap.banks)
    return T.accepts(snap)


class Patch:
    name = 'Bobby Bearing balls -> hardware sprites from a second buffer (alt ROM hooks)'
    uses_printer_buffer = False
    keep_printer_buffer = True          # the game keeps its saved backgrounds from 0x5B00
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory
    tail_addr = TAIL

    def __init__(self, prof=None, outline=True, rom_code=None):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:     # not-address: the ROM's font stays
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        page = bytearray(rom48()[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        st = bytearray(0x2000)
        for i, k in enumerate(KINDS):
            body, inside, edge = ROLE_ENTRIES[k]
            st[KINDTAB + 3 * i:KINDTAB + 3 * i + 3] = bytes((body, inside, edge if outline else 0))
        self.state0 = bytes(st)
        self.sites = []
        for name, sym, n in HOOKS:
            old = T.expected(name)[:n]
            self.sites.append((S(name), old, (b'\xc3' + self.syms[sym].to_bytes(2, 'little')).ljust(n, b'\0')))
        self.extra_banks = {}

    def apply(self, snap):
        if not is_bobby_bearing(snap):
            raise ValueError('Not the supported Bobby Bearing snapshot')
        n = hwaddr.BANK_SIZE
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            if bytes(ram[a - n:a - n + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        half = bytes(hwaddr.BANK_SIZE // 2)
        self.extra_banks = {ALT_PAGE // 2: self.page + half, BUF_PAGE // 2: half + half,
                            ST_PAGE // 2: half + self.state0}


def build(z80, out, name, say=print):
    """Sprite build and outline-off build; -> their paths."""
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    paths = []
    for suffix, outline in (('_sprites', True), ('_nooutline', False)):
        p = os.path.join(out, name + suffix + '.nex')
        zt.convert(z80, p, None, True, quiet=True, patch=Patch(outline=outline), keep_printer_buffer=True)
        say('%-10s: %s  %s' % (suffix[1:], os.path.basename(p), md5(p)))
        paths.append(p)
    return paths
