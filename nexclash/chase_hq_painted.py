"""Chase H.Q. (Ocean, 1989; 128K): "Painted scenery" and the lines of the menu that go with it. games/chase_hq.md says how it works.

    python -m nexclash.chase_hq_painted SNAPSHOT OUTDIR [LINE ...]     the build with these lines on, and the picture pack beside it

The code is the same in every build of the set: a line of the menu is a byte in the page of doors (asm/chase_hq_hook.asm). With all of them 0 the
start-up ends as if there were nothing: the game's memory, its registers and its speed are the snapshot's. The doors are put into the game's main
loop by the code itself, at the end of the start-up, and only when the pack is there."""
import os
import struct
import sys

from . import chase_hq as speed, chase_hq_art as art, enginekit, nxb
from . import z80tonex as zt

PAGE = 8192
GAME_ID, FITS, CODEC, SYSTEM = 'chase-h-q-1989', 'chase-h-q.play.1', 'nxc.chase-hq-painted-zx0@1', 'spectrum-next'
READER, HOOK, CODE, SCREENS = 16, 17, 18, 22            # pages, as asm/chase_hq_shared.asm has them
PACK_BANK, PACK_BASE = 8, 0xE000
PART, MAX_ENTRY = 10, 8 * PAGE - 1                      # pages in an entry; bytes, the reader's buffer
LINES = {'Painted scenery': 'cfg_painted', 'Enhanced movement': 'cfg_moves', 'Atari ST music': 'cfg_music', 'Enhanced speed': 'cfg_speed',
         'Arcade speech': 'cfg_speech'}
TOGGLE = 'Painted scenery'
REBUILD = 'NEXCLASH_PAINTINGS=<folder of the paintings> python -m nexclash.chase_hq_painted <game>.z80 <folder>'


def hooks():
    h = enginekit.load_profile('chase_hq')['painted_hooks']
    return h, {k: int(v, 16) for k, v in h['syms'].items()}


def folder():
    return os.environ.get('NEXCLASH_PAINTINGS') or None


def picture_pack(paint):
    """-> (the .nxb's bytes, what each entry is, the pages)"""
    from concurrent.futures import ThreadPoolExecutor
    from . import nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    pages = art.Art(paint).pages()
    with ThreadPoolExecutor(3) as pool:
        small = dict(zip(pages, pool.map(nxc.zx0, pages.values())))
    parts, one = [], []                                 # each a run of pages that follow each other; Layer 2's own last
    for p in sorted(p for p in pages if not art.PG_SET <= p < art.PG_SET + 10):
        if one and (p != one[-1] + 1 or len(one) == PART or sum(len(small[q]) + 2 for q in one + [p]) + 2 > MAX_ENTRY):
            parts.append(one)
            one = []
        one.append(p)
    parts += [one, list(range(art.PG_SET, art.PG_SET + 10))]
    e, made = {nxb.key(0, 0): bytes((len(parts),))}, [{'key': nxb.key(0, 0), 'kind': 0, 'number': 0, 'from': ['things.json'], 'what': 'the number of parts'}]
    for n, l in enumerate(parts):
        data = bytes((l[0], len(l))) + struct.pack('<%dH' % len(l), *(len(small[p]) for p in l)) + b''.join(small[p] for p in l)
        if len(data) > (MAX_ENTRY if n < len(parts) - 1 else 2 * PAGE - 1):
            raise ValueError('an entry of %d bytes' % len(data))
        e[nxb.key(1, n)] = data
        made.append({'key': nxb.key(1, n), 'kind': 1, 'number': n, 'from': ['things.json', 'player.png', 'panel.png', 'skies', 'title.png'], 'what': 'pages %d to %d' % (l[0], l[-1])})
    data, rows = nxb.build(SYSTEM, GAME_ID, FITS, CODEC, e, made)
    return data, rows, pages


class Patch:
    """The z80tonex patch object. lines: names of LINES that are on; path: the pack's, for a build that no loader tells it"""
    name = 'Chase H.Q., painted'
    uses_printer_buffer = False
    tail_addr, max_tail = 0x5B00, 128
    stub_extra = hook_page_data = b''
    setup_call = None

    def __init__(self, lines=(), path=None):
        h, self.syms = hooks()
        y = self.syms
        self.rom = bytearray(bytes.fromhex(h['painted_hook']))
        for n in lines:
            self.rom[y[LINES[n]] - 0x2000] = 1
        reader = nxb.reader_page(bytes.fromhex(h['painted_pack']), y, PACK_BASE, (GAME_ID, FITS, CODEC), path)
        way = bytes.fromhex(h['painted_way'])
        reader[y['PACKRUN'] - PACK_BASE:y['PACKRUN'] - PACK_BASE + len(way)] = way
        self.reader, code = bytes(reader), bytes.fromhex(h['painted_code'])
        self.slot1 = (HOOK, y['regblock'])
        self.altrom = self.altrom0 = (0x2000, y['hook_end'])
        self.extra_banks = {CODE // 2: code.ljust(2 * PAGE, b'\0'), SCREENS // 2: bytes.fromhex(h['painted_scr']).ljust(2 * PAGE, b'\0')}
        self.sites = []
        self._set_page()

    def _set_page(self):
        self.page = bytes(self.rom).ljust(PAGE, b'\0')
        self.extra_banks[PACK_BANK] = self.reader + self.page

    def apply(self, snap):
        if not snap.is128 or snap.port7ffd != 0:
            raise ValueError('Chase H.Q.: expected the 128K snapshot with bank 0 at 0xC000')
        y = lambda n: self.syms[n] - 0x2000
        self.rom[y('printer_saved'):y('printer_saved') + 256] = snap.banks[5][0x1B00:0x1C00]
        self.rom[y('boot_jump') + 1:y('boot_jump') + 3] = zt.w16(snap.pc)
        self.rom[y('boot_iff')] = 0xFB if snap.iff1 else 0
        self.rom[y('boot_r') + 1] = (snap.r - 7) & 0x7F | snap.r & 0x80
        self._set_page()
        self.original_pc = snap.pc
        snap.pc = self.syms['boot_resume']


def build(z80, out, lines=(), path=None):
    p = Patch(lines, path)
    with speed._alt_sources():
        zt.convert(str(z80), str(out), patch=p, quiet=True)
    with open(out, 'rb') as f:
        nex = zt.automap_off(f.read())
    with open(out, 'wb') as f:
        f.write(nex)
    return p


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    z80, out, lines = a[0], a[1], a[2:]
    os.makedirs(out, exist_ok=True)
    build(z80, os.path.join(out, 'chase_hq_painted.nex'), lines, os.environ.get('NEXCLASH_PACK_PATH') or None)
    if folder():
        data, rows, pages = picture_pack(folder())
        with open(os.path.join(out, 'chase_hq_painted.nxb'), 'wb') as f:
            f.write(data)
        print('pack', len(data), 'bytes,', len(rows), 'entries, pages', min(pages), 'to', max(pages))


if __name__ == '__main__':
    main()
