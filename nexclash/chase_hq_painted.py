"""Chase H.Q. (Ocean, 1989; 128K): "Painted scenery" and the lines of the menu that go with it. games/chase_hq.md says how it works.

    python -m nexclash.chase_hq_painted SNAPSHOT OUTDIR [LINE ...]     the build with these lines on, and the picture pack beside it

The code is the same in every build of the set: a line of the menu is a byte in the page of doors (asm/chase_hq_hook.asm). With all of them 0 the
start-up ends as if there were nothing: the game's memory, its registers and its speed are the snapshot's. The doors are put into the game's main
loop by the code itself, at the end of the start-up, and only when the pack is there."""
import os
import struct
import sys

from . import chase_hq as speed, chase_hq_art as art, chase_hq_music as music, chase_hq_speech as speech, enginekit, nxb
from . import z80tonex as zt

PAGE = 8192
GAME_ID, FITS, CODEC, SYSTEM = 'chase-h-q-1989', 'chase-h-q.play.1', 'nxc.chase-hq-painted-zx0@1', 'spectrum-next'
MENU_BANK = 23                                          # empty in every build, Enhanced colours' too: the G+H menu's (nxc's tools/play_menu.py)
READER, HOOK, CODE, SCREENS, SPEECH = 16, 17, 18, 22, 24            # pages of the .nex; the start-up puts the last two where asm/chase_hq_shared.asm has them
PACK_BANK, PACK_BASE = 8, 0xE000
PACK_PATH = 0x1E00                                      # PACKNAME: where the loader writes the pack's name. In Enhanced colours' builds nothing lies there
PART, MAX_ENTRY = 10, 8 * PAGE - 1                      # pages in an entry; bytes, the reader's buffer
LINES = {'Painted scenery': 'cfg_painted', 'Enhanced movement': 'cfg_moves', 'Atari ST music': 'cfg_music', 'Enhanced speed': 'cfg_speed',
         'Arcade speech': 'cfg_speech'}
TOGGLE = 'Painted scenery'
# in every build: a pad beside the keys. (bank, address, the game's own bytes, the routine of asm/chase_hq_hook.asm that is called instead; a NOP behind it)
PAD = ((2, 0xA0FB, 'e603fe03', 'pad'), (2, 0x823F, '3ebfdbfe', 'pad_enter'), (0, 0xC638, '3ebfdbfe', 'pad_enter'), (0, 0xFBAE, '3ef7dbfe', 'pad_four'))
PRINTER = 0x0EAC, 0x0F0A
REBUILD = 'NEXCLASH_PAINTINGS=<folder of the paintings> python -m nexclash.chase_hq_painted <game>.z80 <folder>'


def hooks():
    h = enginekit.load_profile('chase_hq')['painted_hooks']
    return h, {k: int(v, 16) for k, v in h['syms'].items()}


def folder():
    return os.environ.get('NEXCLASH_PAINTINGS') or None


def picture_pack(paint, say=None):
    """-> (the .nxb's bytes, what each entry is, the pages). say: Arcade speech's pages, chase_hq_speech.pages()"""
    from concurrent.futures import ThreadPoolExecutor
    from . import nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    pages = art.Art(paint).pages()
    with ThreadPoolExecutor(3) as pool:
        small = dict(zip(pages, pool.map(nxc.zx0, pages.values())))
    small = {p: s if len(s) < PAGE else bytes(pages[p]) for p, s in small.items()}      # what cannot be packed: a stream of 8192 bytes is the page itself
    parts, one = [], []                                 # each a run of pages that follow each other; Layer 2's own last
    for p in sorted(p for p in pages if not art.PG_SET <= p < art.PG_SET + 10):
        if one and (p != one[-1] + 1 or len(one) == PART or sum(len(small[q]) + 2 for q in one + [p]) + 2 > MAX_ENTRY):
            parts.append(one)
            one = []
        one.append(p)
    parts += [one, list(range(art.PG_SET, art.PG_SET + 10))]
    voice = sorted(say or ())                           # nothing in them can be packed
    voice = [voice[i:i + 7] for i in range(0, len(voice), 7)]
    e, made = {nxb.key(0, 0): bytes((len(parts), len(voice)))}, [{'key': nxb.key(0, 0), 'kind': 0, 'number': 0, 'from': ['things.json'], 'what': 'the number of parts'}]
    for n, l in enumerate(parts):
        data = bytes((l[0], len(l))) + struct.pack('<%dH' % len(l), *(len(small[p]) for p in l)) + b''.join(small[p] for p in l)
        if len(data) > (MAX_ENTRY if n < len(parts) - 1 else 2 * PAGE - 1):
            raise ValueError('an entry of %d bytes' % len(data))
        e[nxb.key(1, n)] = data
        made.append({'key': nxb.key(1, n), 'kind': 1, 'number': n, 'from': ['things.json', 'player.png', 'panel.png', 'skies', 'title.png'], 'what': 'pages %d to %d' % (l[0], l[-1])})
    for n, l in enumerate(voice):
        e[nxb.key(2, n)] = bytes((l[0], len(l))) + struct.pack('<%dH' % len(l), *(len(say[p]) for p in l)) + b''.join(say[p] for p in l)
        made.append({'key': nxb.key(2, n), 'kind': 2, 'number': n, 'from': ['speech'], 'what': 'pages %d to %d' % (l[0], l[-1])})
    data, rows = nxb.build(SYSTEM, GAME_ID, FITS, CODEC, e, made)
    return data, rows, {**pages, **(say or {})}


def tunes(syms):
    """Atari ST music's page, empty without its folder: the line does nothing then"""
    if not music.folder():
        return bytes(PAGE)
    from . import nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    return music.packed(syms, nxc.zx0)


def add_pad(snap, syms):
    for bank, at, was, to in PAD:
        i, b = at & 0x3FFF, snap.banks[bank]
        if bytes(b[i:i + 4]).hex() != was:
            raise ValueError('Chase H.Q.: other bytes at %04X than expected' % at)
        snap.banks[bank] = type(b)(bytes(b[:i]) + b'\xCD' + zt.w16(syms[to]) + b'\0' + bytes(b[i + 4:]))


class Colours(speed.Patch):
    """Enhanced colours at one of its two paces, as the engine of 1.8 has it, with the pad"""
    PAD_AT = 0x1000                                     # in both ROM copies, in what is BASIC's line editor in one of them; the game calls neither

    def __init__(self, cset, art):
        super().__init__(cset, art)
        h, y = hooks()
        self.pad_code = bytes.fromhex(h['painted_hook'])[y['pad'] - 0x2000:y['pad_end'] - 0x2000]
        self.pad = {k: self.PAD_AT + y[k] - y['pad'] for k in ('pad', 'pad_enter', 'pad_four')}

    def apply(self, snap):
        super().apply(snap)
        add_pad(snap, self.pad)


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
        reader[PACK_PATH:PACK_PATH + 256] = reader[nxb.READER_PATH:nxb.READER_PATH + 256]
        way = bytes.fromhex(h['painted_way'])
        reader[y['PACKRUN'] - PACK_BASE:y['PACKRUN'] - PACK_BASE + len(way)] = way
        self.reader, code = bytes(reader), bytes.fromhex(h['painted_code'])
        self.slot1 = (HOOK, y['regblock'])
        self.altrom = self.altrom0 = (0x2000, y['hook_end'])
        self.extra_banks = {CODE // 2: code.ljust(2 * PAGE, b'\0'), SCREENS // 2: bytes.fromhex(h['painted_scr']).ljust(PAGE, b'\0') + tunes(y),
                            SPEECH // 2: bytes.fromhex(h['painted_say']).ljust(PAGE, b'\0'), MENU_BANK: bytes(2 * PAGE)}
        self.sites = []
        self._set_page()

    def _set_page(self):
        self.page = bytes(self.rom).ljust(PAGE, b'\0')
        self.extra_banks[HOOK // 2] = self.reader + self.page

    def apply(self, snap):
        if not snap.is128 or snap.port7ffd != 0:
            raise ValueError('Chase H.Q.: expected the 128K snapshot with bank 0 at 0xC000')
        y = lambda n: self.syms[n] - 0x2000
        self.rom[y('printer_saved'):y('printer_saved') + 256] = snap.banks[5][0x1B00:0x1C00]
        self.rom[y('boot_jump') + 1:y('boot_jump') + 3] = zt.w16(snap.pc)
        self.rom[y('boot_iff')] = 0xFB if snap.iff1 else 0
        self.rom[y('boot_r') + 1] = (snap.r - 7) & 0x7F | snap.r & 0x80
        self._set_page()
        add_pad(snap, self.syms)
        self.original_pc = snap.pc
        snap.pc = self.syms['boot_resume']


def place(nex, bank):
    """where a bank's 16K lie in the .nex"""
    listed = [b for b in [5, 2, 0, 1, 3, 4, 6, 7] + list(range(8, 112)) if nex[18 + b]]
    return 512 + {0: 0, 2: 6912}[nex[10]] + 16384 * listed.index(bank)


def put(nex, bank, at, data):
    i = place(nex, bank) + at
    nex[i:i + len(data)] = data


def finish(nex):
    """DivMMC's automap off, and in the copy of the other ROM, which is the one that this game plays with, the ZX Printer's routine at the same place as
    in the 48K ROM's: nothing calls either, and the G+H menu's way in goes there (nxc's tools/play_menu.py)"""
    nex = bytearray(zt.automap_off(nex))
    rom48, rom0 = speed.ALT_SOURCES
    i = place(nex, rom48)
    put(nex, rom0, PRINTER[0], bytes(nex[i + PRINTER[0]:i + PRINTER[1]]))
    return nex


def build(z80, out, lines=(), path=None):
    p = Patch(lines, path)
    with speed._alt_sources():
        zt.convert(str(z80), str(out), patch=p, quiet=True)
    with open(out, 'rb') as f:
        nex = finish(f.read())
    with open(out, 'wb') as f:
        f.write(nex)
    return p


def colours(z80, out, cset):
    """Enhanced colours' .nex at the pace CSET, 'Speed' or 'Orig. pace'. Its paintings lie beside the snapshot"""
    data, _ = speed.find_inputs(z80)
    p = Colours(cset, data)
    with speed._alt_sources():
        zt.convert(str(z80), str(out), patch=p, quiet=True)
    with open(out, 'rb') as f:
        nex = finish(f.read())
    nex[8] = 1                                          # its banks need 2 MB
    for bank in speed.ALT_SOURCES:
        put(nex, bank, p.PAD_AT, p.pad_code)
    with open(out, 'wb') as f:
        f.write(nex)
    return p


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    z80, out, lines = a[0], a[1], a[2:]
    os.makedirs(out, exist_ok=True)
    build(z80, os.path.join(out, 'chase_hq_painted.nex'), lines, os.environ.get('NEXCLASH_PACK_PATH') or None)
    if folder():
        data, rows, pages = picture_pack(folder(), speech.pages() if speech.folder() else None)
        with open(os.path.join(out, 'chase_hq_painted.nxb'), 'wb') as f:
            f.write(data)
        print('pack', len(data), 'bytes,', len(rows), 'entries, pages', min(pages), 'to', max(pages))


if __name__ == '__main__':
    main()
