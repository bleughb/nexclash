"""Speech (milestone M1): SP0256 allophone speech from an SPB1 PCM bank, and the Currah uSpeech direct front-end.

docs/SPEECH.md has the design. The engine is asm/speech.asm (docs/profiles/speech.json): stubs in alt ROM image 1 at
0x3B00 and a module page (MODP) with the SPB1 bank in pages BANKP on. A speech build is the SD save build
(nexclash/sdsave.py SdPatch) plus speech; it is opt-in (python -m nexclash.speech build ...), so no existing build
changes.

The Currah direct front-end: the program's own uSpeech accesses (LD (1000),A to speak, LD A,(1000) for busy,
LD (3000),A / LD (3001),A for the pitch, LD (0038),A / LD A,(0038) to page the unit in and out, LD A,(0039) to see
it) become CALLs of the stubs, same length. Only sites in GAMES are patched, each proved by its original bytes; a
CALL in the program's interrupt routine (its tick site) also calls the engine each frame, so the sound keeps going
while the program does not speak. `scan` lists every uSpeech access in a snapshot (leads for new GAMES entries).

Banks: any SPB1 v2 bank with 64 codes, one pitch, 8 bits, at most MAX_PAGES 8K pages. The engine plays the bank
whose voice tag the build was made for; any other bank turns it off (the wrong-bank check). No ROM-derived bank is
kept in this repository: assets/speech/own_espeak_b0.spb is the own bank (eSpeak NG, GPL: THIRD-PARTY-NOTICES).
"""
import argparse
import json
import os
import struct
import sys

from . import sdsave as sd
from . import z80tonex as zt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROFILE = os.path.join(ROOT, 'docs', 'profiles', 'speech.json')
OWN_BANK = os.path.join(ROOT, 'assets', 'speech', 'own_espeak_b0.spb')

MODP = 84                       # the module's page (asm MODP): bank 42, first 8K; page 85 free
MOD_BANK = MODP // 2
BANKP = 64                      # the bank's first page: banks 32..41
MAX_PAGES = 20
STUB_LO, STUB_HI = 0x3B00, 0x3B80   # the stubs' and tick trampolines' place in alt ROM image 1 (0xFF in the 48K ROM)
TRAMP = 0x3B60                  # tick trampolines: CALL st_tick / JP the routine the tick site called
LINES = 311                     # copper ring slots per frame
FRAME_T = 69888                 # 48K frame, T-states at 3.5 MHz
SPB_RATE = 875000 / 90          # SPB1 sample rates (spb1.py RATE / HI_RATE)
SPB_HI_RATE = 875000 / 84

# Per-game sites: (address, original bytes hex, kind). Kinds: w speak, w6 speak with the pitch from bit 6 (replaces
# LD (DE),A / LD (1000),A after DE = 3000 + bit 6: Terrahawks), r busy read, p0 / p1 pitch, togw / togr page toggle
# (write / read form), r39 the unit's ROM byte at 0x0039. tick: (address of CALL nn in the interrupt routine, nn).
# enable: (address, original hex, new hex): the game's own uSpeech detection made to find one.
GAMES = {
    'terrahawks': dict(
        title='Terrahawks (1984)(CRL Group)',
        sites=[(0xB917, '323800', 'togw'), (0xB91A, '3A0010', 'r'), (0xB930, '320010', 'w'),
               (0xB941, '12320010', 'w6'), (0xB945, '323800', 'togw')],
        tick=(0xAE0F, 0xB911),
        # The BASIC (line 500) sets 0xFF03, the speech flag, only when PEEK 65367 <> 62: on a machine whose uSpeech
        # moved RAMTOP. The phrase routine 0x9449 tests it: LD A,(FF03) -> LD A,1 (speech builds only).
        enable=[(0x944B, '3A03FF', '3E0100')]),
    'all_or_nothing': dict(
        title='All or Nothing (1984)(Abbex Electronics)',
        sites=[(0xA406, '323800', 'togw'), (0xA409, '3A0010', 'r'), (0xA40F, '323800', 'togw'),
               (0xA419, '320030', 'p0'), (0xA41C, '320010', 'w'), (0xA41F, '323800', 'togw'),
               (0x7668, '3A3800', 'togr'), (0x766B, '3A0010', 'r'), (0x766E, '323800', 'togw')],
        tick=(0xAAAC, 0xA400)),
}
STUB_OF = {'w': 'st_w', 'w6': 'st_w6', 'r': 'st_r', 'p0': 'st_p0', 'p1': 'st_p1', 'togw': 'st_togw',
           'togr': 'st_togr', 'r39': 'st_r39'}
ACCESS = {b'\x32\x00\x10': 'w', b'\x3A\x00\x10': 'r', b'\x32\x00\x30': 'p0', b'\x32\x01\x30': 'p1',
          b'\x32\x38\x00': 'togw', b'\x3A\x38\x00': 'togr', b'\x3A\x39\x00': 'r39'}


def profile():
    with open(PROFILE) as f:
        return json.load(f)['hooks']


def sym(name):
    return int(profile()['syms'][name], 16)


def read_bank(data):
    """-> header dict of an SPB1 v2 bank the engine can play (ValueError otherwise)."""
    magic, ver, flags, rate, pre, hipre, count, pitches, esz, bits, toff, pages, _r, tag = \
        struct.unpack_from('<4sBBHBBBBBBHBB14s', data, 0)
    if magic != b'SPB1' or ver != 2:
        raise ValueError('not an SPB1 v2 bank')
    if count != 64 or pitches != 1 or esz != 12 or bits != 8:
        raise ValueError('bank: 64 codes, one pitch, 12-byte entries, 8 bits needed (count %d, pitches %d)'
                         % (count, pitches))
    if pages > MAX_PAGES or len(data) > pages * 8192:
        raise ValueError('bank is %d pages; the engine has %d' % (pages, MAX_PAGES))
    for i in range(count):
        p, ef, off, ln, ls, ll, _ = struct.unpack_from('<BBHHHHH', data, toff + i * esz)
        if ln == 0 or (ef & 1 and ln > 2048) or (not ef & 1 and off + ln > 8192) or ls + ll > ln:
            raise ValueError('bank entry %d does not fit the engine' % i)
    return dict(rate=rate, pre=pre, hipre=hipre, toff=toff, pages=pages, tag=tag)


def steps():
    """8.8 steps through the bank's samples per output sample (normal, high pitch)."""
    out = LINES * 3500000 / FRAME_T
    return round(256 * SPB_RATE / out), round(256 * SPB_HI_RATE / out)


def module_page(tag, enabled=True):
    """The module's bank (page MODP, then page MODP + 1, free), configured: the expected bank tag, on / off."""
    h = profile()
    mod = bytearray(bytes.fromhex(h['module']))
    rom = zt.rom48()
    lo, hi = steps()
    for name, v in (('cfg_enabled', 1 if enabled else 0), ('cfg_bankp', BANKP), ('cfg_rom1000', rom[0x1000]),
                    ('cfg_rom38', rom[0x38]), ('cfg_rom39', rom[0x39]), ('cfg_steplo', lo), ('cfg_stephi', hi)):
        mod[sym(name)] = v
    t = sym('cfg_tag')
    mod[t:t + 14] = tag
    if mod[2:6] != b'SPK1':
        raise ValueError('speech module: config block moved')
    return bytes(mod) + bytes(16384 - len(mod))


def bank_banks(data):
    """{16K bank: bytes} for the SPB1 bank in pages BANKP on."""
    out = {}
    for i in range(0, max(len(data), 1), 16384):
        out[BANKP // 2 + i // 16384] = data[i:i + 16384] + bytes(16384 - len(data[i:i + 16384]))
    return out


def find_game(snap):
    """-> GAMES key whose every site (and tick site) holds its original bytes in the snapshot, or None."""
    ram = sd._ram(snap)
    for key, g in GAMES.items():
        ok = all(ram[a:a + len(o) // 2] == bytes.fromhex(o) for a, o, _ in g['sites'] + g.get('enable', []))
        t, n = g['tick']
        if ok and ram[t:t + 3] == b'\xCD' + n.to_bytes(2, 'little'):
            return key
    return None


def scan(snap):
    """-> [(address, kind)]: every uSpeech access instruction in the snapshot's RAM (leads, not proof)."""
    ram = sd._ram(snap)
    out = []
    for a in range(0x4000, 0x10000 - 2):
        k = ACCESS.get(ram[a:a + 3])
        if k:
            out.append((a, k))
    return out


def _poke(snap, addr, data):
    bank = {0x4000: 5, 0x8000: 2, 0xC000: 0}[addr & 0xC000]
    b = bytearray(snap.banks[bank])
    b[addr & 0x3FFF:(addr & 0x3FFF) + len(data)] = data
    snap.banks[bank] = bytes(b)


def patch_game(snap, key):
    """The game's sites -> CALL stub (same length); its tick site -> CALL its trampoline. -> (sites, trampoline
    bytes at TRAMP)."""
    g = GAMES[key]
    ram = sd._ram(snap)
    for a, o, kind in g['sites']:
        if ram[a:a + len(o) // 2] != bytes.fromhex(o):
            raise ValueError('%s: 0x%04X is not %s' % (g['title'], a, o))
        s = sym(STUB_OF[kind])
        call = b'\xCD' + s.to_bytes(2, 'little')
        _poke(snap, a, call + b'\x00' * (len(o) // 2 - 3) if kind != 'w6' else b'\xCD' + s.to_bytes(2, 'little')
              + b'\x00')
    for a, o, new in g.get('enable', ()):
        if ram[a:a + len(o) // 2] != bytes.fromhex(o):
            raise ValueError('%s: 0x%04X is not %s' % (g['title'], a, o))
        _poke(snap, a, bytes.fromhex(new))
    t, n = g['tick']
    tramp = b'\xCD' + sym('st_tick').to_bytes(2, 'little') + b'\xC3' + n.to_bytes(2, 'little')
    _poke(snap, t, b'\xCD' + TRAMP.to_bytes(2, 'little'))
    return list(g['sites']), tramp


def hi_image(hi, tramp):
    """Alt ROM image 1's high 8K with the speech stubs and the tick trampoline."""
    h = profile()
    img = bytearray(hi)
    stubs = bytes.fromhex(h['stubs'])
    if STUB_LO + len(stubs) > TRAMP or TRAMP + len(tramp) > STUB_HI:
        raise ValueError('speech stubs do not fit 0x%04X-0x%04X' % (STUB_LO, STUB_HI))
    if set(img[STUB_LO - 0x2000:STUB_HI - 0x2000]) != {0xFF}:
        raise ValueError('the speech stubs\' place 0x%04X-0x%04X is not free in the alt ROM' % (STUB_LO, STUB_HI))
    img[STUB_LO - 0x2000:STUB_LO - 0x2000 + len(stubs)] = stubs
    img[TRAMP - 0x2000:TRAMP - 0x2000 + len(tramp)] = tramp
    return bytes(img)


class SpeechPatch(sd.SdPatch):
    """The SD save build + speech: the engine, the bank and the game's Currah direct sites. enabled=False: the
    engine is off (negative control: as if no unit were fitted). tag: the bank tag the module expects (default the
    bank's own; another = the wrong-bank control)."""
    name = 'SD save + speech (Currah uSpeech direct)'

    def __init__(self, bank, name='SAVES.TAP', enabled=True, tag=None, game=None):
        super().__init__(name)
        self.bank = bank
        self.hdr = read_bank(bank)
        self.tag = tag if tag is not None else self.hdr['tag']
        self.enabled = enabled
        self.game = game

    def apply(self, snap):
        if snap.is128:
            raise ValueError('speech M1: 48K snapshots only')
        super().apply(snap)
        if self.game == 'direct':           # a program written for the engine: it calls the stubs itself
            self.sites, tramp = [], b''
        else:
            key = self.game or find_game(snap)
            if key is None:
                raise ValueError('speech: no GAMES entry matches this snapshot (python -m nexclash.speech scan)')
            self.game = key
            self.sites, tramp = patch_game(snap, key)
        self.page = hi_image(self.page, tramp)
        self.extra_banks[sd.ALT_HI_PAGE // 2] = self.page + bytes(8192)
        for b in list(bank_banks(self.bank)) + [MOD_BANK]:
            if b in self.extra_banks or b in snap.banks:
                raise ValueError('speech: bank %d is already used' % b)
        self.extra_banks[MOD_BANK] = module_page(self.tag, self.enabled)
        self.extra_banks.update(bank_banks(self.bank))


def build(z80, out, bank=None, enabled=True, tag=None, game=None, quiet=True):
    """A speech .nex: z80tonex.convert with SpeechPatch, then the automap-off preamble (as sdsave.build)."""
    with open(bank or OWN_BANK, 'rb') as f:
        data = f.read()
    p = SpeechPatch(data, sd.tape_name(z80), enabled, tag, game)
    r = zt.convert(str(z80), str(out), None, patch=p, quiet=quiet)
    with open(out, 'rb') as f:
        done = zt.automap_off(f.read())
    with open(out, 'wb') as f:
        f.write(done)
    return p, r


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python -m nexclash.speech', description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('build', help='a speech .nex from a 48K snapshot (.z80 / .sna / .szx) in GAMES')
    b.add_argument('z80')
    b.add_argument('out')
    b.add_argument('--bank', help='SPB1 bank (default: the own eSpeak bank)')
    b.add_argument('--off', action='store_true', help='engine off (negative control)')
    b.add_argument('--direct', action='store_true', help='the program calls the stubs itself (no GAMES sites)')
    b.add_argument('--tag', help='expect this bank tag (another than the bank\'s = wrong-bank control)')
    s = sub.add_parser('scan', help='list the uSpeech access instructions in a .z80')
    s.add_argument('z80')
    a = ap.parse_args(argv)
    if a.cmd == 'scan':
        snap = zt.Z80Snapshot(a.z80)
        for addr, kind in scan(snap):
            print('0x%04X %s' % (addr, kind))
        print('GAMES entry:', find_game(snap))
        return 0
    tag = a.tag.encode('ascii')[:14].ljust(14, b'\0') if a.tag else None
    p, _ = build(a.z80, a.out, a.bank, not a.off, tag, 'direct' if a.direct else None)
    what = 'direct (calls the stubs)' if p.game == 'direct' else '%s, %d sites + tick 0x%04X' % (
        GAMES[p.game]['title'], len(p.sites), GAMES[p.game]['tick'][0])
    print('%s: %s, bank %s (%d pages), engine %s' % (a.out, what, p.hdr['tag'].rstrip(b'\0').decode(),
                                                     p.hdr['pages'], 'on' if p.enabled else 'OFF'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
