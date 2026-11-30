"""Cauldron v1.1 - opt-in rework 'v11' of Dean Woodyatt's engine `cauldron` (Jon Attree, 2026-11-05).

A copy of nexclash/cauldron.py; Dean's module, hooks and profile are untouched and stay his record's build.
The one change, in asm/cauldron_v11_hooks.asm `ink` and plot_ink() below: a type 0 image (the plotter paints
its value on the cells that hold ATTR-T, leaves every other cell as it is) takes its own value as the sprite's
colour, never the ink of a scenery cell it starts over. Dean's rule (Q4: the first cell's ink after the paint)
gave a bat (callers 0x979D / 0x9A74, value 5) the red of a cavern trunk or the green of a tree whenever its
first cell lay on one: the figure clashed with the scenery in the sprite's colour (TECHDEBT, owner 2026-11-03).
Types 1 and 2 (their colour is the cell's, by the game's own rule) are unchanged. engines.py picks this module
for `--altrom-fill whole` (the opt-in the record's pin names): the build writes the whole alt ROM image itself,
as Dean's does, and the ROM path and start-up tail checks run.

Round 2 (2026-11-05, the one-frame vanish): the hide at an erase's end and the show at the next draw's start left a
gap with no sprite and no ULA figure; when the beam crossed the figure's rows in it the frame showed the figure
missing (JNext, work/r2/cause.py: 23 of 23 transients in 900 frames on such a gap). Now an erase leaves its sprite
pending (still shown over the erased ULA figure); the commit of a later draw hides the pending sprites it replaces
(rectangles meeting the draw's, or pending since an earlier draw) and shows the draw's own sprite in one burst,
once the beam is off all their rows (Model._mark / _commit, beam_check). A screen writer over a pending sprite, a
taint of everything, or a draw with no free slot hides it at once. The plot hook is paced to the original's
time with the hook library's limiter (asm popen / pwait, hlib_pace.asm).

1.3 as published (2026-11-30): the sprite build plus the tape's loading screen (loading_nex: asm ldscr in bank 22, the
picture in the file), as the patch repo added it; auto writes it when cauldron_loading.scr is beside the snapshot.
1.4 (NEXCLASH_REWORK=cauldron_v14; record rework v14): the same hooks with two colour maps, the default (KINDS,
kinds_map: each figure kind its own colour) and Enhanced (the 27 November painting), baked into the image cache
(image_cache, stored_ink) so a painted build keeps the speed pass. Dean's notes follow.

Cauldron (Palace Software, 1985; 48K) - engine `cauldron`.

Figures that become sprites (Dean, 2026-10-26/27, games/cauldron.md "Decisions"): every image the XOR
plotter 0x6357 draws (all 14 callers: the movers, the cauldron-spot image, the HUD item icon), in
front of everything (overlay: the ULA keeps the original's XOR pixels), colour = the image's cell
ink, with a black 4-neighbour outline (Q7); a figure that any other screen writer touches loses its
sprite at that moment and the ULA shows whatever the original left (Q6). The ULA keeps the
scenery's attributes: the figure-cell painting goes to a shadow the game reads instead (Q8).

    python nexclash.py auto GAME.z80 --rzx cauldron.rzx --no-record     (build + verify)
    python -m nexclash.cauldron extract cauldron.rzx -o OUT.z80        (the build input)

Build input (Q0): the snapshot embedded in cauldron.rzx (a different build of the game than the
delivered .z80: games/cauldron.md "Inputs"); `auto` extracts it and builds from it.

Build (games/cauldron.md "Build design"): hooks in alt ROM image 1 (0x386E-) at the plotter entry
0x6357 (the hook runs the plotter body itself: a DRAW shows the image's sprites before the body, an
ERASE hides them after it - v1.1 round 2: at a later draw's commit) and at every other screen writer (ROM PR-ALL / CL-LINE / CL-SCROLL via
alt ROM bytes below 0x2000, the game's clear, tile writer and the two bottom-third scrolls). A key
(graphic, x, y, rows, width) is live between the plot that draws it and the one that erases it;
another writer touching it taints it (no sprite until a clear holds it whole). Tables in Next page
26 at slot 6, mapped only inside the hooks. Verifier: differential at every site + an independent
model of the key table and the sprite layer; every screen write outside the plotter into a live
key's rectangle fails (the touch hooks must cover every writer).
"""
import collections
import hashlib
import json
import os
import struct
import zlib

_HERE = os.path.dirname(os.path.abspath(__file__))
RECORD = 'cauldron'
RZX_Z80_MD5 = '2f0ef98e5c59552663b15d5eb1175236'   # the RZX's embedded snapshot (build input, Q0)
PALETTE = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]

PLOT, BODY, BODY_RET = 0x6357, 0x635A, 0x63DA
ROM_ORG = 0x386E                # alt ROM image 1: hooks 0x386E-, register block after them (< 0x3D00)
ALT_PAGE = 24                   # the patch image of 0x2000-0x3FFF (bank 12), copied by the stub
PG, PG_BANK = 26, 13            # tables + their code (0xC700-) at slot 6 inside the hooks
P26_OFF = 0x0700
TAIL_ADDR, TAIL_END = 0x5E00, 0x5FBA    # survey: 0x5D52-0x5FB9 free (whole RZX), lowest SP 0x5FBA
NSLOT, NTAB = 14, 128         # 9 sprites / patterns a slot (3 x 3: image + outline up to 34 x 34)
P27, GPG4 = 27, 4             # page 27 at slot 4 inside hooks (attribute shadow, canvases, code); the game's page 4
P27_OFF = 0x0A00              # page-27 code
OUTLINE = 8                   # outline nibble (palette 8 = black; Dean 2026-10-27 Q7)
KEEP_OFF = 0x0800             # page 27: KEEP table (256: v -> the nibbles a colour-stream byte v leaves at the default)
CPG, NCP = 28, 8              # colour pages 28-35 (banks 14-17): page 28 = index + tables, then tables; never game-read
COLOUR_BANKS = tuple(range(CPG // 2, (CPG + NCP) // 2))
CIX, NCACHE = 36, 8           # v1.1 speed pass: the image cache, pages 36-43 (banks 18-21; image_cache)
CACHE_BANKS = tuple(range(CIX // 2, (CIX + NCACHE) // 2))
CIDX = 0x0300                 # page 28: tables start after the index (1 + 7 x <= 109 entries)
COLOURS = os.path.join(_HERE, '..', 'docs', 'profiles', RECORD + '_colours.json')
V_N, V_OVF, V_NFREE, FREE, TAB = 0x0000, 0x0001, 0x0002, 0x0003, 0x0100   # page-26 offsets
V_NP, V_NC, PEND = 0x0040, 0x0041, 0x0042   # round 2: pending hides (NSLOT x 6: slot, y0, y1, c0, c1, flag)
BEAM_STEP = 4                   # round 2: the model beam moves 4 lines a read of NR 0x1F (waits stay short to simulate)
# RAM sites: (original, hook symbol, kind)
SITES = {0x6357: ('5e2356', 'e_plot', 'plot'), 0xB2A0: ('210048', 'e_clr', 'clr'),
         0xB366: ('6f2600', 'e_tile', 'tile'), 0xDED2: ('210050', 'e_scl', 'scl'),
         0xDEEA: ('21ff57', 'e_scr', 'scr'),
         # attribute shadow (Q8): every reader / writer of the attribute file but the plotter's own
         0x61D8: ('6e18fa', 'e_peek', 'peek'), 0xC9DB: ('21005a', 'e_save', 'save'),
         0xC9E7: ('21f4c9', 'e_rest', 'rest'), 0xCE74: ('21e658', 'e_box', 'box'),
         0xB2AC: ('3a015b', 'e_rfil', 'rfil'), 0xDF04: ('21005a', 'e_sal', 'sal'),
         0xDF17: ('21ff5a', 'e_sar', 'sar'), 0xB33E: ('7ccbf7', 'e_tatt', 'tatt'),
         0xB361: ('1a2294', 'e_tard', 'tard')}
# ROM sites (alt ROM bytes below 0x2000, in patch.altrom_low): (original, jump symbol, kind)
ROM_SITES = {0x0B9B: ('3a915c', 'j_char', 'char'), 0x0E44: ('c5cd9b', 'j_cll', 'cll'),
             0x0E00: ('cd9b0e', 'j_csc', 'csc'), 0x0BE4: ('ed5b8f', 'j_poa', 'poa')}
# where the original and the patched code meet again after a site: (pc, SP change)
RESUME = {0x6357: None, 0xB2A0: (0xB2A3, 0), 0xB366: (0xB369, 0), 0xDED2: (0xDED5, 0),
          0xDEEA: (0xDEED, 0), 0x0B9B: (0x0B9E, 0), 0x0E44: None, 0x0E00: None, 0x0BE4: None,
          0x61D8: (0x61D5, 0), 0xC9DB: (0xC9E6, 0), 0xC9E7: (0xC9F2, 0), 0xCE74: (0xCE8D, 0),
          0xB2AC: (0xB2BB, 0), 0xDF04: (0xDF16, 0), 0xDF17: (0xDF29, 0), 0xB33E: (0xB342, 0),
          0xB361: (0xB365, 0)}           # None: to the caller's return (the hook runs the routine)
INTERIORS = tuple(a + k for a in list(SITES) + list(ROM_SITES) for k in (1, 2)) + (0x0BE7,)
# interior bytes the ORIGINAL reaches right after the site's own first (1-byte) instruction
SEQUELS = {0x6358: PLOT, 0x6359: PLOT, 0xB367: 0xB366, 0x0E45: 0x0E44, 0x61D9: 0x61D8,
           0xB33F: 0xB33E, 0xB362: 0xB361}
ATTR0, ATTR1 = 0x5800, 0x5B00
BUF = 51700                     # the game's bottom-third attribute buffer (0xC9DB saves, 0xC9E7 restores)
HOOK_RANGE = (ROM_ORG, 0x3D00)  # FF in the 48K ROM: the original never runs there (verify counts it)
TOUCH = {'clr': ((64, 191, 0, 31), 1), 'scl': ((128, 191, 0, 30), 0), 'scr': ((128, 191, 1, 31), 0),
         'csc': ((0, 191, 0, 31), 0)}
WHOLE = (0, 191, 0, 31)
SCROLLS = ('scl', 'scr')                          # the screen scrolls: every pending sprite hidden too (Model.pall)
ATTR_T, MASK_T, P_FLAG, TILEAT = 23695, 23696, 23697, 45972
CMP = list(range(0, 13)) + [14] + list(range(16, 25)) + [26, 27]   # all but R, T, MEMPTR
DECISIONS = {'engine': 'cauldron_v11', 'base': "Dean's cauldron (a copy; his files untouched)",
             'input': 'the snapshot embedded in cauldron.rzx (MD5 %s; Q0, Dean 2026-10-26)' % RZX_Z80_MD5,
             'strategy': 'overlay: the game still draws the ULA pixels; hooks in alt ROM image 1 (0x386E-, the '
                         'whole alt ROM image from the build) + page 26 at slot 6 + page 27 at slot 4 put a grid of '
                         '4-bit sprites on every live XOR image (key = graphic, x, y, rows, width) - shown at a '
                         'drawing plot\'s entry; an erasing plot leaves its sprite pending, hidden at the commit of a '
                         'later draw (the one that replaces it) in one burst with that draw\'s sprite, timed to the '
                         'beam off their rows (round 2, the one-frame vanish); the plot hook paced to the '
                         'original\'s time (hook library limiter)',
             'figures': 'every image of the plotter 0x6357 (all 14 callers; Q1)',
             'depth': 'sprites in front of everything (Q2)',
             'outline': 'every sprite: black (palette 8) on the left / right / up / down neighbours of its ink '
                        '(Q7, Dean 2026-10-27); up to 3 x 3 sprites a figure, 14 figures with sprites at once',
             'attributes': 'the ULA keeps the scenery colours: the plotter paints an attribute shadow (page 27) '
                           'instead (Q8, Dean 2026-10-27, reverses Q3); every game read of an attribute reads the '
                           'shadow, every other attribute writer writes both; a bottom-third restore gives the '
                           'ULA the colours of its save',
             'colour': 'the image\'s first cell ink after the plotter paints it (Q4, from the shadow); a type 0 image: '
                       'its own value (v1.1: no scenery ink on a bat); black -> palette 8',
             'other writers': 'ROM PR-ALL, CL-LINE, CL-SCROLL, the clear 0xB2A0, the tile writer 0xB366, the '
                              'scrolls 0xDED2 / 0xDEEA: a touched live image loses its sprite and is tainted; a '
                              'clear holding it whole forgets it (Q6)',
             'interrupts': 'left on (the ROM IM 1 handler touches slots 0 and 2 only)',
             'tail': '0x5E00 (0x5D52-0x5FB9 free in the whole RZX); printer buffer put back (the game reads '
                     '0x5B00 / 0x5B01)'}


def _profile_path():
    return os.path.join(_HERE, '..', 'docs', 'profiles', 'cauldron_v11.json')     # v1.1 hooks (Dean's: cauldron.json)


def load_profile():
    return json.load(open(_profile_path()))


def is_cauldron(snap):
    try:
        sg = load_profile()['signature']
    except (FileNotFoundError, KeyError):
        return False
    if snap.machine != '48K':
        return False
    sig = bytes.fromhex(sg['bytes'])
    return bytes(snap.memory[sg['addr']:sg['addr'] + len(sig)]) == sig


def rzx_snapshot(rzx_path):
    """The .z80 bytes embedded in the RZX's first snapshot block (0x30; zlib when flags bit 1)."""
    d = open(rzx_path, 'rb').read()
    p = 10
    while p < len(d):
        bid, ln = d[p], struct.unpack('<I', d[p + 1:p + 5])[0]
        if bid == 0x30:
            flags, ext = struct.unpack('<I4s', d[p + 5:p + 13])
            body = d[p + 17:p + ln]
            if ext[:3].upper() != b'Z80':
                raise ValueError('RZX snapshot is not a .z80 (%r)' % ext)
            return zlib.decompress(body) if flags & 2 else body
        p += ln
    raise ValueError('no snapshot block in %s' % rzx_path)


def start_state(rzx_path, out_path):
    """Write the build input (the RZX's embedded snapshot) to out_path; refuse another recording's."""
    z = rzx_snapshot(rzx_path)
    md5 = hashlib.md5(z).hexdigest()
    if md5 != RZX_Z80_MD5:
        raise ValueError('the RZX\'s snapshot is not the one this engine was verified on (MD5 %s)' % md5)
    open(out_path, 'wb').write(z)
    return out_path


def _rom48():
    from .build import rom48
    return rom48()


class CauldronPatch:
    name = ('Cauldron: every XOR-plotted image -> hardware sprites (overlay; plotter + screen-writer '
            'hooks in alt ROM image 1, tables in page 26 at slot 6)')

    def __init__(self, prof=None, rom_code=None, p26=None, jmp=None, p27=None, colours=None, bake=True):
        self.prof = prof or load_profile()
        self.colours = load_colours() if colours is None else colours
        self.bake = bake                         # 1.4: a map baked into the image cache (False: the canvas path, tests)
        self.ovr, self.cinfo = {}, {}
        h = self.prof['hooks']
        self.rom_code = rom_code if rom_code is not None else bytes.fromhex(h['rom'])
        self.p26 = p26 if p26 is not None else bytes.fromhex(h['p26'])
        self.jmp = jmp if jmp is not None else bytes.fromhex(h['jmp'])
        self.p27 = p27 if p27 is not None else bytes.fromhex(h['p27'])
        if P27_OFF + len(self.p27) > 0x2000:
            raise ValueError('page-27 code too long')
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = 0xD000
        self.hook_page_data = b''
        self.uses_printer_buffer = True
        self.keep_printer_buffer = True          # the game reads 0x5B00 / 0x5B01: NEXLOAD overwrites them
        self.tail_addr = TAIL_ADDR
        self.max_tail = TAIL_END - TAIL_ADDR
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long (0x3D00-0x3DFF: no code, DivMMC trap)')
        if P26_OFF + len(self.p26) > 0x2000:
            raise ValueError('page-26 code too long')
        rom = _rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        self.slot1 = (ALT_PAGE, self.regblock)
        # The WHOLE alt ROM image comes from the build (Sinclair's 48K ROM + hooks): the Next copies
        # NextZXOS's ROM3 first, which is not Sinclair's (BRIEFING C2 #5; it has data at 0x3B00-,
        # where the hooks sit), and the game runs ROM KEY-SCAN, PRINT, CLS, PIXEL-ADD from it.
        self.altrom = (0x2000, 0x4000)
        page = bytearray(rom[0x2000:0x4000])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)                  # ROM 0x2000-0x3FFF + hooks (register block: the stub)
        low = bytearray(rom[0:0x2000])           # ROM 0x0000-0x1FFF + the JPs at the ROM sites
        j0 = self.syms['j_char']                 # the jump block as assembled (0x3000-; not in the image)
        for a, (old, sym, k) in ROM_SITES.items():
            if rom[a:a + 3] != bytes.fromhex(old):
                raise ValueError('48K ROM differs at 0x%04X' % a)
            jp = self.jmp[self.syms[sym] - j0:self.syms[sym] - j0 + 3]
            if jp[0] != 0xC3:
                raise ValueError('jump block: no JP at %s' % sym)
            low[a:a + 3] = jp
        self.altrom_low = (ALT_PAGE + 1, bytes(low))
        self.sites = [(a, bytes.fromhex(old), b'\xC3' + self.syms[sym].to_bytes(2, 'little'))
                      for a, (old, sym, k) in SITES.items()]
        self.extra_banks = {12: self.page + bytes(low), PG_BANK: page26(self.p26) + page27(bytes(768), self.p27)}
        self.prepare(None)

    def prepare(self, get):
        """The colour map for the game memory `get` (None: no graphics known, every entry's check
        fails -> default colours): self.ovr (the verify model's overrides) and the colour banks."""
        self.cget = get
        pages, self.ovr, self.cinfo = colour_tables(get, self.colours, images(self.prof))
        inks = self.prof.get('cache_inks', {})
        cp = image_cache(get, images(self.prof), inks, self.ovr) if self.ovr and self.bake else None
        if cp is not None:      # 1.4: the map baked into the image cache; the colour index stays empty, so the hooks
            pages = {p: bytearray(8192) for p in pages}         # take the cache (cfind) and never the canvas path
            self.cinfo['colour map baked into the image cache'] = 1
        else:                   # no map, or an image painted in all 14 colours: the canvas path reads the colour index
            cp = image_cache(get, images(self.prof), inks)
        for b in COLOUR_BANKS:
            self.extra_banks[b] = bytes(pages[2 * b]) + bytes(pages[2 * b + 1])
        for b in CACHE_BANKS:
            self.extra_banks[b] = bytes(cp[2 * b]) + bytes(cp[2 * b + 1])

    def rom_image(self):
        """The alt ROM image the patched game reads at 0x0000-0x3FFF (the stub adds the register
        block at self.regblock; the game never reads it)."""
        return bytearray(self.altrom_low[1] + self.page)

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Cauldron patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - 0x4000:a - 0x4000 + len(old)])
            if cur != old:
                raise ValueError('unexpected code at 0x%04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - 0x4000:a - 0x4000 + len(new)] = new
        snap.banks[5] = bytes(ram[0:16384])
        snap.banks[2] = bytes(ram[16384:32768])
        snap.banks[0] = bytes(ram[32768:49152])
        # page 27 starts with the snapshot's attribute file as the shadow (the ULA and the original agree)
        self.extra_banks[PG_BANK] = page26(self.p26) + page27(bytes(ram[0x1800:0x1B00]), self.p27)
        self.prepare(lambda a: ram[a - 0x4000] if a >= 0x4000 else 0)


def page27(attrs, code=None):
    """Page 27 as the build loads it: the attribute shadow (= the snapshot's attribute file) at 0, the
    save pairs / canvases empty, the KEEP table at 0x0800, the code at 0x0A00."""
    p = bytearray(8192)
    p[0:768] = attrs
    for v in range(256):
        p[KEEP_OFF + v] = (0 if v & 0xF0 else 0xF0) | (0 if v & 15 else 15)
    code = bytes.fromhex(load_profile()['hooks']['p27']) if code is None else code
    p[P27_OFF:P27_OFF + len(code)] = code
    return bytes(p)


def page26(code=None):
    """Page 26 as the build loads it: empty table, free slot stack 27..0 (slot 0 is taken first),
    the table code at 0x0700."""
    p = bytearray(8192)
    p[V_NFREE] = NSLOT
    for i in range(NSLOT):
        p[FREE + i] = NSLOT - 1 - i
    code = bytes.fromhex(load_profile()['hooks']['p26']) if code is None else code
    p[P26_OFF:P26_OFF + len(code)] = code
    return bytes(p)


# ---------------------------------------------------------------------------------------------
# Next-side state of the patched machine
# ---------------------------------------------------------------------------------------------

class NextState:
    """NEXTREG, sprite attributes, pattern RAM, page 26 (the hooks' tables)."""

    def __init__(self, pages):
        self.nr = {0x54: GPG4, 0x56: 0, 0x57: 1}
        self.u = bytearray(768)               # the patched machine's ULA attribute file
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(16384)
        self.pidx = 0
        self.pages = {k: bytearray(v) for k, v in pages.items()}
        self.bad = []

    def copy(self):
        n = NextState({})
        n.nr = dict(self.nr)
        n.attr = [list(a) for a in self.attr]
        n.pat = bytearray(self.pat)
        n.pidx = self.pidx
        n.pages = {k: bytearray(v) for k, v in self.pages.items()}
        n.u = bytearray(self.u)
        return n

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val
            tr = getattr(self, 'track', None)
            if tr is not None:                # round 2: (the model beam's line, sprite) of every attribute write
                tr.append(((getattr(self, 'line', 0) - BEAM_STEP) % 312, self.nr.get(0x34, 0) & 0x7F))
        elif reg == 0x56:
            if val and val not in self.pages or val not in (0, PG) + tuple(range(CPG, CPG + NCP)) + tuple(range(CIX, CIX + NCACHE)):
                self.bad.append(('MMU6 set to page %d' % val,))
        elif reg == 0x54:
            if val not in (GPG4, P27) or (val == P27 and P27 not in self.pages):
                self.bad.append(('MMU4 set to page %d' % val,))
        elif reg not in (0x34, 0x07):
            self.bad.append(('NEXTREG 0x%02X' % reg,))

    def port(self, port, v):
        if port == 0x243B:                    # v1.1: the NextReg select (the speed latches read NR 7)
            self.sel = v
            return
        if port == 0x303B:
            self.pidx = (v & 0x3F) * 256 + (128 if v & 0x80 else 0)
        elif port & 0xFF == 0x5B:
            self.pat[self.pidx % 16384] = v
            self.pidx += 1
        else:
            self.bad.append(('OUT 0x%04X' % port,))

    def layer(self):
        """Visible sprite pixels -> {(x, y): nibble} in ULA coordinates, higher sprite on top."""
        out = {}
        for i in range(128):
            a0, a1, a2, a3, a4 = self.attr[i]
            if not a3 & 0x80:
                continue
            if a2 & 0xFE or not a3 & 0x40 or not a4 & 0x80 or a4 & 0x3F:
                self.bad.append(('sprite %d: unexpected attribute bits' % i,))
                continue
            x = a0 + (a2 & 1) * 256 - 32
            y = a1 - 32
            base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
            for j in range(16):
                row = self.pat[base + j * 8:base + j * 8 + 8]
                for k in range(16):
                    b = row[k >> 1]
                    n = (b >> 4) if not k & 1 else (b & 15)
                    if n and 0 <= x + k < 256 and 0 <= y + j < 192:
                        out[(x + k, y + j)] = n
        return out


def _machine(Sim, mem, regs, ns, slot='o'):
    from .simpool import machine
    from . import z80n
    sim = machine(Sim, mem, regs, slot)
    z80n.install(sim, ns.nextreg, strict=False)     # game code runs here too: its ED NOPs stay NOPs

    class Tr:
        def read_port(s, regs_, port):
            sel = getattr(ns, 'sel', None)
            if port == 0x253B and sel == 0x07:          # v1.1: the speed latch reads NR 7
                return ns.nr.get(0x07, 0) & 3
            if port == 0x253B and sel in (0x1E, 0x1F):  # v1.1: the pace limiter's video line (a model: a line
                ln = getattr(ns, 'line', 0)             #   a read of the LSB, 312 lines a frame)
                if sel == 0x1E:
                    return ln >> 8 & 1
                ns.line = (ln + BEAM_STEP) % 312
                return ln & 255
            ns.bad.append(('IN 0x%04X' % port,))
            return 0xFF

        def write_port(s, regs_, port, value, *x):
            ns.port(port, value)
    sim.set_tracer(Tr())
    return sim


def _overlays(get, alt, psite, ns):
    class O:
        def __init__(s):
            s.ov = {}

        def __getitem__(s, a):
            v = s.ov.get(a)
            return v if v is not None else get(a)

        def __setitem__(s, a, v):
            if a >= 0x4000:
                s.ov[a] = v

        def __len__(s):
            return 65536

    class P(O):
        def __getitem__(s, a):
            if a < 0x4000:
                return alt[a]
            if 0xC000 <= a < 0xE000 and ns.nr.get(0x56, 0):
                return ns.pages[ns.nr[0x56]][a - 0xC000]
            if 0x8000 <= a < 0xA000 and ns.nr.get(0x54, GPG4) == P27:
                return ns.pages[P27][a - 0x8000]
            if ATTR0 <= a < ATTR1:
                return ns.u[a - ATTR0]
            v = psite.get(a)
            if v is not None:
                return v
            return O.__getitem__(s, a)

        def __setitem__(s, a, v):
            if a < 0x4000:
                s.romw = getattr(s, 'romw', 0) + 1
            elif 0xC000 <= a < 0xE000 and ns.nr.get(0x56, 0):
                if ns.nr[0x56] != PG:
                    s.romw = getattr(s, 'romw', 0) + 1           # the colour pages are read-only
                ns.pages[ns.nr[0x56]][a - 0xC000] = v
            elif 0x8000 <= a < 0xA000 and ns.nr.get(0x54, GPG4) == P27:
                ns.pages[P27][a - 0x8000] = v
            elif ATTR0 <= a < ATTR1:
                ns.u[a - ATTR0] = v
            else:
                s.ov[a] = v
    return O, P


def _run(sim, stop, limit=1000000, check=None):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not stop(R):
        ops[mem[R[24]]]()
        if check:
            check()
        n += 1
        if n > limit:
            return False
    return True


ISAFE = {'checked': 0}
COST = {'extra': 0}     # last event: patched - original T at 3.5 MHz (28 MHz T / 8)
SP_FLOOR = 0x5D52 + 24  # the ROM IM 1 handler needs 18 bytes below SP (survey); free RAM from 0x5D52


def _isafe(sim, regs0, ns, err):
    """Interrupt safety at every patched instruction with interrupts on: the ROM IM 1 handler reads
    IY, pushes up to 18 bytes and runs in slots 0 and 2 (MMU7 must stay page 1; MMU6 may hold page 26:
    the handler never reads 0xC000-0xFFFF); I and the alternate set unchanged; no fetch in 0x3D00-0x3DFF."""
    R = sim.registers
    iy, i, alt0 = (regs0[10], regs0[11]), regs0[14], regs0[16:24]

    def chk():
        pc = R[24]
        if 0x3D00 <= pc < 0x3E00 and not err:
            err.append(('instruction fetch in 0x3D00-0x3DFF', hex(pc)))
        if not R[26]:
            return
        ISAFE['checked'] += 1
        bad = None
        if (R[10], R[11]) != iy:
            bad = 'IY'
        elif R[14] != i or R[16:24] != alt0:
            bad = 'I / alternate set'
        elif R[12] < SP_FLOOR:
            bad = 'SP below 0x%04X' % SP_FLOOR
        elif ns.nr.get(0x57, 1) != 1:
            bad = 'MMU7 mapped'
        if bad and not err:
            err.append(('interrupt-unsafe hook: %s' % bad, hex(pc)))
    return chk


def event(patch, site, get, R, ns, alt, Sim, at_body=None):
    """Original and patched code from one state to where they meet again. -> (failures, original
    overlay, final original registers). ns (the patched machine's Next state) is updated in place;
    at_body(ns) is called when the patched plot hook reaches the plotter body."""
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    sp0 = R[12]
    if RESUME[site] is None:                      # the hook runs the routine: meet at the caller's return
        ret = get(sp0) | get(sp0 + 1) << 8
        stop = lambda r: r[24] == ret and r[12] == sp0 + 2
    else:
        pc_, dsp = RESUME[site]
        stop = lambda r: r[24] == pc_ and r[12] == sp0 + dsp
    O, P = _overlays(get, alt, psite, ns)
    o, p = O(), P()
    ns.bad = []
    ns.track = [] if site == PLOT else None
    so = _machine(Sim, o, list(R), NextState({}))
    sp_ = _machine(Sim, p, list(R), ns, 'p')
    if not _run(so, stop):
        return ['original did not return'], o, so.registers
    err = []
    chk = _isafe(sp_, R, ns, err)
    rp_, tm = sp_.registers, {'prev': R[25], 'slow': 0, 'fast': 0, 'body': at_body is None}
    body = patch.syms['body2']

    def check():
        chk()
        if not tm['body'] and rp_[24] == body:
            tm['body'] = True
            at_body(ns)
        d = rp_[25] - tm['prev']
        tm['prev'] = rp_[25]
        tm['fast' if ns.nr.get(0x07, 0) == 3 else 'slow'] += d
    if not _run(sp_, stop, check=check):
        return ['patched code did not return'], o, so.registers
    COST['extra'] = tm['slow'] + tm['fast'] / 8.0 - (so.registers[25] - R[25])
    f = list(err)
    if not tm['body']:
        f.append(('patched plot never reached the body',))
    ro, rp = so.registers, sp_.registers
    diff = [i for i in CMP if ro[i] != rp[i]]
    if diff:
        f.append(('registers differ', diff, [ro[i] for i in diff], [rp[i] for i in diff]))
    if getattr(p, 'romw', 0):
        f.append(('patched code wrote ROM',))
    f += ns.bad
    if ns.nr.get(0x56, 0) or ns.nr.get(0x57, 1) != 1 or ns.nr.get(0x54, GPG4) != GPG4:
        f.append(('MMU4 / MMU6 / MMU7 left mapped',))
    if ns.nr.get(0x07, 0):
        f.append(('CPU speed left at %d' % ns.nr[0x07],))
    dead = range(ro[12] - 64, ro[12])             # below the final SP: dead stack
    keys = set(o.ov) | set(p.ov)
    md = [a for a in keys if a not in dead and not ATTR0 <= a < ATTR1 and o[a] != p[a]]
    if md:
        f.append(('memory differs', len(md), [hex(a) for a in sorted(md)[:4]]))
    return f, o, ro


# ---------------------------------------------------------------------------------------------
# Model: what the build must show (a re-implementation of the rule, from the original's state)
# ---------------------------------------------------------------------------------------------

def screen_addr(x8, y):
    return 0x4000 | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x8


def y_of(a):
    return (a >> 5 & 0xC0) | (a >> 2 & 0x38) | (a >> 8 & 7)


def cell_rect(a):
    """Screen address of a character cell's top line -> its rectangle (else the whole screen)."""
    if a >> 8 & 7:
        return WHOLE
    y = y_of(a)
    return (y, y + 7, a & 31, a & 31)


def read_desc(get, hl):
    d = [get((hl + i) & 0xFFFF) for i in range(8)]
    return {'g': d[0] | d[1] << 8, 'x': d[2], 'y': d[3], 'rows': d[4], 'w': d[5], 't': d[6], 'v': d[7]}


def plot_ink(get, d, y0, c0):
    """The colour rule (Q4): ink of the image's first cell after the plotter's first paint of it; v1.1: a type 0
    image's own value (what the plotter paints on a blank cell), whatever its first cell holds."""
    old = get(0x5800 + (y0 >> 3) * 32 + c0)
    at = get(ATTR_T)
    if d['t'] == 2:
        e, m = at, get(MASK_T)
        a = ((old ^ e) & m) ^ e
        pf = get(P_FLAG)
        if pf & 0x40:
            a &= 0xC7
            if not a & 4:
                a ^= 0x38
        if pf & 0x10:
            a &= 0xF8
            if not a & 0x20:
                a ^= 7
    elif d['t'] == 0:
        a = d['v']                      # v1.1: the image's own value, never a scenery cell's (Dean: v if old == at)
    else:
        a = at if old == d['v'] else old
    ink = a & 7
    if not ink:
        return 8
    return ink | (8 if a & 0x40 else 0)


def image_pixels(g, w, rows, x, y0):
    """Ink pixels of an image drawn unshifted at pixel x, top line y0 -> [(x, y)] (no clipping)."""
    out = []
    for r in range(rows):
        for c in range(w):
            b = g[r * w + c]
            for k in range(8):
                if b >> (7 - k) & 1:
                    out.append((x + 8 * c + k, y0 + r))
    return out


def outline(pix):
    """Ink pixels -> the outline: their left / right / up / down neighbours that are not ink (Q7)."""
    p = set(pix)
    out = set()
    for x, y in p:
        for q in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if q not in p:
                out.add(q)
    return out


def po_attr(old, get):
    """ROM PO-ATTR (0x0BE4-0x0C08) on one attribute value with the system variables of get."""
    e, m = get(ATTR_T), get(MASK_T)
    a = ((old ^ e) & m) ^ e
    pf = get(P_FLAG)
    if pf & 0x40:
        a &= 0xC7
        if not a & 4:
            a ^= 0x38
    if pf & 0x10:
        a &= 0xF8
        if not a & 0x20:
            a ^= 7
    return a


def image_bytes(get, d):
    """{screen address: XOR mask} the plotter changes for descriptor d (addresses as it computes
    them: PIXEL-ADD per line, then consecutive bytes)."""
    out = {}
    g = d['g']
    sh = d['x'] & 7
    for r in range(d['rows']):
        y = 175 - (d['y'] - r)
        a = screen_addr(d['x'] >> 3, y)
        for c in range(d['w']):
            v = get((g + r * d['w'] + c) & 0xFFFF)
            if sh:
                v16 = v << (8 - sh)
                out[a + c] = out.get(a + c, 0) ^ (v16 >> 8)
                out[a + c + 1] = out.get(a + c + 1, 0) ^ (v16 & 255)
            else:
                out[a + c] = out.get(a + c, 0) ^ v
    return {k: v for k, v in out.items() if v}


class Model:
    """The key table, the free sprite-slot stack and the sprites shown - in the order the hooks keep
    them (the slot a key gets decides which sprite is on top), the rule as games/cauldron.md
    "Build design" states it."""

    def __init__(self, ovr=None):
        self.ovr = ovr or {}                  # colour map: (g, w, rows) -> {(cx, cl): nibble, 0 = transparent}
        self.tab = []                         # [key, state, rect]
        self.free = [NSLOT - 1 - i for i in range(NSLOT)]
        self.ovf = 0
        self.shown = {}                       # slot: (pixels {(x, y): ink or OUTLINE})
        self.pend = []                        # round 2: [slot, rect, flag] erased, still shown until a commit
        self.burst = []                       # round 2: rectangles the last plot's commit changed (beam check)
        self.u = bytearray(768)               # the ULA attribute file the build must show (Q8)
        self.usv = bytearray(384)             # (ULA, original) pairs at the last bottom-third save

    def copy(self):
        m = Model(self.ovr)
        m.tab = [[k, s, r] for k, s, r in self.tab]
        m.free = list(self.free)
        m.ovf = self.ovf
        m.shown = dict(self.shown)
        m.pend = [[a, b, c] for a, b, c in self.pend]
        m.u = bytearray(self.u)
        m.usv = bytearray(self.usv)
        return m

    def attrs(self, kind, get, R, after):
        """The ULA attributes after an attribute event (games/cauldron.md "Build design", Q8): the
        plotter's painting never reaches the ULA; every other writer writes it; a restore of the
        bottom third gives back the ULA colours of the save where the buffer still holds that save.
        get = the original before the event, after = the original after it."""
        u = self.u
        if kind == 'poa':
            a = (R[6] << 8 | R[7]) - ATTR0
            if 0 <= a < 768:
                u[a] = po_attr(u[a], get)
        elif kind == 'cll':
            b = R[2]
            lo = (24 - b) * 32 if 1 <= b <= 24 else 0
            for a in range(lo, 768):
                u[a] = after(ATTR0 + a)
        elif kind == 'csc':
            for a in range(768):
                u[a] = after(ATTR0 + a)
        elif kind == 'save':
            for i in range(192):
                self.usv[2 * i] = u[0x200 + i]
                self.usv[2 * i + 1] = get(ATTR0 + 0x200 + i)
        elif kind == 'rest':
            for i in range(192):
                b = get(BUF + i)
                u[0x200 + i] = self.usv[2 * i] if b == self.usv[2 * i + 1] else b
        elif kind == 'box':
            for r in range(5):
                for c in range(6):
                    a = 0xE6 + 32 * r + c
                    u[a] = after(ATTR0 + a)
        elif kind == 'rfil':
            for a in range(0x80, 0x300):
                u[a] = after(ATTR0 + a)
        elif kind in ('sal', 'sar'):
            for r in range(8):
                row = u[0x200 + 32 * r:0x220 + 32 * r]
                row = row[1:] + row[31:] if kind == 'sal' else row[:1] + row[:31]
                u[0x200 + 32 * r:0x220 + 32 * r] = row
        elif kind == 'tatt':
            a = (R[4] << 8 | R[5]) - ATTR0
            if 0 <= a < 768:
                u[a] = R[6] | 0x40

    def _hide(self, s):
        self.shown.pop(s, None)
        self.free.append(s)

    def taint_all(self):
        for e in self.tab:
            if e[1] < NSLOT:
                self._hide(e[1])
            e[1] = 0xFF
        for p in self.pend:
            p[2] = 2
        self._commit()

    def pall(self):
        """The screen scrolls (0xDED2 / 0xDEEA): every pending sprite hidden (asm dotall). The original shows no figure
        through the scroll; a pending one stayed up until the next draw, after the new screen was in."""
        for p in self.pend:
            p[2] = 2
        self._commit()

    @staticmethod
    def _meet(a, b):
        return not (a[1] < b[0] or b[1] < a[0] or a[3] < b[2] or b[3] < a[2])

    def _mark(self, rect):
        """Round 2, at a draw: a pending sprite whose rectangle meets the draw's, or that has seen a draw
        elsewhere already, is hidden at this draw's commit; the others have now seen one."""
        for p in self.pend:
            p[2] = 2 if p[2] or self._meet(p[1], rect) else 1

    def _commit(self):
        """The pending sprites marked 2 hidden, their slots to the free stack in pending order."""
        for p in self.pend:
            if p[2] == 2:
                self.burst.append((p[0], p[1]))
                self._hide(p[0])
        self.pend = [p for p in self.pend if p[2] != 2]

    def _remove(self, i):
        last = self.tab.pop()
        if i < len(self.tab):
            self.tab[i] = last

    def plot(self, get, d):
        """At the plotter entry. -> (slot hidden at the exit or None, slot shown now or None). Round 2: an
        erase hides nothing at its exit; its sprite stays shown, pending, until a later draw's commit."""
        self.burst = []
        self.erased = False
        y, rows, w, x = d['y'], d['rows'], d['w'], d['x']
        if y > 175 or not rows or y + 1 < rows or not w:
            self.taint_all()
            self.ovf = 1
            return None, None
        y0 = 175 - y
        c0 = x >> 3
        c1 = c0 + w - 1 + (1 if x & 7 else 0)
        rect = (y0, y0 + rows - 1, c0, c1)
        nospr = 0
        if c1 > 31:
            rect, nospr = WHOLE, 1
        elif w > 4 or rows > 32:
            nospr = 2
        key = (d['g'] & 255, d['g'] >> 8, x, y, rows, w)
        for i, e in enumerate(self.tab):
            if e[0] == key:
                s = e[1]
                if s == 0xFF:
                    return None, None
                self._remove(i)
                if s < NSLOT:                     # round 2: still shown, pending (was: hidden at the exit)
                    self.pend.append([s, e[2], 0])
                    self.erased = True
                return None, None
        self._mark(rect)
        if self.ovf:
            self._commit()
            return None, None
        if len(self.tab) >= NTAB:
            self.ovf = 1
            self._commit()
            return None, None
        if not nospr and not self.free and self.pend:   # no free slot: every pending sprite hidden first
            for p in self.pend:
                p[2] = 2
            self._commit()
        s = 0xFE if nospr or not self.free else self.free.pop()
        self.tab.append([key, s, rect])
        if s >= NSLOT:
            self._commit()
            return None, None
        g = bytes(get((d['g'] + i) & 0xFFFF) for i in range(rows * w))
        ink = plot_ink(get, d, y0, c0)
        pix = image_pixels(g, w, rows, x, y0)
        sh = {p: OUTLINE for p in outline(pix)}
        sh.update({p: ink for p in pix})
        for (cx, cl), v in self.ovr.get((d['g'], w, rows), {}).items():   # canvas (cx, cl) = (x - 1 + cx, y0 - 1 + cl)
            q = (x - 1 + cx, y0 - 1 + cl)
            if v:
                sh[q] = v
            else:
                sh.pop(q, None)
        self.shown[s] = sh
        self.burst.append((s, rect))
        self._commit()
        return None, s

    def exit(self, s):
        if s is not None:
            self.shown.pop(s, None)

    def touch(self, rect, kind):
        y0, y1, c0, c1 = rect
        i = 0
        while i < len(self.tab):
            e = self.tab[i]
            a0, a1, b0, b1 = e[2]
            if a1 < y0 or y1 < a0 or b1 < c0 or c1 < b0:
                i += 1
                continue
            if e[1] < NSLOT:
                self._hide(e[1])
            if kind and y0 <= a0 and a1 <= y1 and c0 <= b0 and b1 <= c1:
                self._remove(i)
                continue
            e[1] = 0xFF
            i += 1
        for p in self.pend:                       # round 2: pending sprites under the writer hidden too
            if self._meet(p[1], rect):
                p[2] = 2
        self._commit()
        if kind and rect == WHOLE:
            self.ovf = 0

    def layer(self):
        out = {}
        for s in sorted(self.shown):              # higher sprite (slot) on top
            for (x, y), n in self.shown[s].items():
                if 0 <= x < 256 and 0 <= y < 192:
                    out[(x, y)] = n
        return out

    def live_bytes(self):
        """Screen addresses inside a live key's rectangle -> key."""
        out = {}
        for k, s, (y0, y1, c0, c1) in self.tab:
            if s == 0xFF:
                continue
            for y in range(y0, y1 + 1):
                for c in range(c0, min(c1, 31) + 1):
                    out[screen_addr(c, y)] = k
        return out

    def table_bytes(self):
        """The page-26 bytes the hooks must hold for this model (entries, count, flags, free stack)."""
        p = {V_N: len(self.tab), V_OVF: self.ovf, V_NFREE: len(self.free), V_NP: len(self.pend), V_NC: 0}
        for i, s in enumerate(self.free):
            p[FREE + i] = s
        for i, (s, r, f) in enumerate(self.pend):
            for j, v in enumerate([s] + list(r) + [f]):
                p[PEND + 6 * i + j] = v
        for i, (k, s, r) in enumerate(self.tab):
            for j, v in enumerate(list(k) + [s] + list(r) + [0]):
                p[TAB + 12 * i + j] = v
        return p


def touch_rect(site, get, R):
    """The rectangle and kind (1 clear, 0 taint) a writer site touches, from the state at the site;
    None: no screen touch."""
    k = SITES[site][2] if site in SITES else ROM_SITES[site][2]
    if k in TOUCH:
        return TOUCH[k]
    if k not in ('char', 'tile', 'cll'):
        return None
    if k == 'char':
        a = R[6] << 8 | R[7]
    elif k == 'tile':
        a = get(TILEAT) | get(TILEAT + 1) << 8
    else:                                         # cll: B lines from the bottom
        b = R[2]
        if 1 <= b <= 24:
            return ((24 - b) * 8, 191, 0, 31), 1
        return WHOLE, 0
    if not 0x4000 <= a < 0x5800:
        return None
    return cell_rect(a), 0


# ---------------------------------------------------------------------------------------------
# Differential verification against the RZX (the replay runs the ORIGINAL game)
# ---------------------------------------------------------------------------------------------

_SIM = []


def _rw():
    if not _SIM:
        from .dizzy6 import _rw_simulator
        _SIM.append(_rw_simulator())
    return _SIM[0]


def _sync(ns, m):
    """Make the patched machine's page-26 tables and visible sprites those of model m (unit cases:
    a model changed from a captured one; sprites may only be removed)."""
    pg = ns.pages[PG]
    for a, v in m.table_bytes().items():
        pg[a] = v
    for s in range(NSLOT):
        if s not in m.shown:
            for k in range(9):
                ns.attr[9 * s + k][3] = 0
    ns.u[:] = m.u
    if P27 in ns.pages:
        ns.pages[P27][0x300:0x480] = m.usv


def compare(ns, m, fail, what, c=None, orig=None):
    """Patched Next state vs the model: the sprite layer, the hooks' tables, the ULA attribute file
    and (orig = the original's memory) the attribute shadow."""
    if ns.u != m.u:
        d = [i for i in range(768) if ns.u[i] != m.u[i]]
        fail('%s: ULA attributes differ from the model' % what, (len(d), [(hex(ATTR0 + i), ns.u[i], m.u[i]) for i in d[:3]]))
    if orig is not None:
        sh = ns.pages[P27]
        d = [i for i in range(768) if sh[i] != orig(ATTR0 + i)]
        if d:
            fail('%s: attribute shadow differs from the original' % what,
                 (len(d), [(hex(ATTR0 + i), sh[i], orig(ATTR0 + i)) for i in d[:3]]))
        if c is not None:
            c['attribute bytes compared'] += 1536
    exp, got = m.layer(), ns.layer()
    if ns.bad:
        fail('%s: %s' % (what, ns.bad[0][0]))
        ns.bad = []
    if got != exp:
        go, eo = set(got.items()) - set(exp.items()), set(exp.items()) - set(got.items())
        fail('%s: sprite layer differs from the model' % what,
             ('sprites only', len(go), sorted(go)[:3], 'model only', len(eo), sorted(eo)[:3]))
    pg = ns.pages[PG]
    tb = m.table_bytes()
    bad = [a for a, v in tb.items() if pg[a] != v]
    if bad:
        fail('%s: hook tables differ from the model' % what, (len(bad), [(hex(a), pg[a], tb[a]) for a in bad[:4]]))
    if c is not None:
        c['sprite pixels compared'] += len(exp)
        c['table bytes compared'] += len(tb)


def beam_check(ns, m, fail, what, c=None):
    """Round 2: every sprite attribute write of a plot hook happened with the (model) beam off the rows of the
    image its slot shows or stops showing (the commit's burst; m.burst = the model's (slot, rect) changes)."""
    tr, ns.track = getattr(ns, 'track', None) or [], None
    rows = collections.defaultdict(list)
    for s, r in m.burst:
        rows[s].append(r)
    for ln, spr in tr:
        for r in rows.get(spr // 9, ()):
            if r[0] - 1 <= ln <= r[1] + 1:
                fail('%s: a sprite switched while the beam was on its rows' % what, (ln, spr, r))
                return
    if c is not None and tr:
        c['commit beam checks'] += 1


def verify(patch, rzx_path, stop=None, collect=0, progress=None, shots=None):
    """Replay the RZX (original game, Python simulator); at every site run the original and the
    patched code from the same state and compare; check the sprite layer, the hooks' tables, the ULA
    attribute file (model) and the attribute shadow (= the original's) after every event and at a
    plot's body start, each plot's screen change against its image, every screen write outside the
    plotter against the live rectangles, and every attribute access outside the hooked routines
    (none may write; none may read a cell whose ULA value differs from the original's).
    shots: frames at which to keep what the Next shows (ULA pixels, ULA attributes, sprite layer):
    -> (Counter, examples, states, shots) then.
    -> (Counter, examples[, states])."""
    import skoolkit.rzxplay as rzxplay
    from skoolkit.simulator import Simulator
    G, S = list.__getitem__, list.__setitem__
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = patch.rom_image()
    Sim = _rw()
    site_bytes = {a + k for a, old, new in patch.sites for k in range(len(new))}
    ns = NextState({PG: page26(patch.p26), **colour_pages(patch)})
    model = Model(patch.ovr)
    st = {'frame': 0, 'on': False, 'R': None, 'live': {}, 'plot': None, 'gfx': set(), 'span': None,
          'diff': set()}
    cnt = collections.Counter()
    fcost = collections.Counter()
    states = []
    hook_pcs = set(range(*HOOK_RANGE))
    WATCH = set(SITES) | set(ROM_SITES) | set(INTERIORS) | {BODY_RET} | hook_pcs

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    class Mem(list):
        def __getitem__(s, a):
            if a in st['diff'] and st['span'] is None and st['on']:
                fail('attribute read outside the hooks of a cell the ULA shows differently',
                     (hex(st['R'][24]), hex(a)))
            return G(s, a)

        def __setitem__(s, a, v):
            if st['on']:
                if a in site_bytes:
                    fail('game wrote a patch site', (hex(a), hex(st['R'][24])))
                if a in st['gfx']:
                    fail('game wrote a graphic a plot used (the sprite keeps the old shape)', (hex(a),))
                if 0x4000 <= a < 0x5800:
                    pc = st['R'][24]
                    d = G(s, a) ^ v
                    if BODY <= pc <= BODY_RET:
                        pl = st['plot']
                        if pl is not None and d:
                            pl['delta'][a] = pl['delta'].get(a, 0) ^ d
                    elif d and a in st['live']:
                        fail('screen write into a live image\'s rectangle with no touch hook', (hex(pc), hex(a)))
                elif ATTR0 <= a < ATTR1 and st['span'] is None:
                    fail('attribute write outside the hooks', (hex(st['R'][24]), hex(a)))
            S(s, a, v)

    def snap(get):
        return bytes(get(a) for a in range(65536))

    class Sm(Simulator):
        def __init__(self, memory, registers=None, state_=None, config=None):
            super().__init__(Mem(memory), registers, state_, config)
            R, mem, ops = self.registers, self.memory, self.opcodes
            get = lambda a: G(mem, a)
            at0 = bytes(get(ATTR0 + i) for i in range(768))
            ns.pages[P27] = bytearray(page27(at0, patch.p27))
            ns.u[:] = at0
            model.u[:] = at0
            st['on'] = True
            st['R'] = R
            st['mem'] = mem

            def keep(label, pc):
                if collect and c['collected ' + label] < collect:
                    c['collected ' + label] += 1
                    states.append((label, pc, list(R), snap(get), ns.copy(), model.copy()))
                if collect and label == 'draw' and not c['collected draw2'] and len(model.shown) >= 3:
                    c['collected draw2'] += 1             # round 2: a draw with 3+ sprites shown (pending cases)
                    states.append(('draw2', pc, list(R), snap(get), ns.copy(), model.copy()))

            def span(pc):
                r = RESUME[pc]
                if r is None:
                    st['span'] = (get(R[12]) | get(R[12] + 1) << 8, (R[12] + 2) & 0xFFFF)
                else:
                    st['span'] = (r[0], (R[12] + r[1]) & 0xFFFF)

            def diff():
                st['diff'] = {ATTR0 + i for i in range(768) if model.u[i] != G(mem, ATTR0 + i)}

            def run(pc, label, at_body=None):
                COST['extra'] = 0
                fl, o, ro = event(patch, pc, get, R, ns, alt, Sim, at_body)
                c[label] += 1
                fcost[st['frame']] += COST['extra']
                for k in fl:
                    fail('%s: %s' % (label, k[0] if isinstance(k, tuple) else k),
                         k[1:] if isinstance(k, tuple) else ())
                return o

            def mk(fn):
                def g():
                    pc = R[24]
                    sp_ = st['span']
                    if sp_ is not None and pc == sp_[0] and R[12] == sp_[1]:
                        st['span'] = None
                        diff()
                    if pc not in WATCH:
                        fn()
                        return
                    cnt[pc] += 1
                    if st['span'] is not None and pc != BODY_RET:
                        fn()
                        return
                    if pc == PLOT:
                        d = read_desc(get, R[6] << 8 | R[7])
                        m1 = model.copy()
                        hide, show = m1.plot(get, d)
                        label = 'draw' if show is not None else ('erase' if hide is not None or m1.erased
                                                                 else 'plot, no sprite')
                        keep(label, pc)
                        model.plot(get, d)
                        mb = model.copy()

                        def at_body(ns_):
                            compare(ns_, mb, fail, '%s at the body start' % label, None, get)
                            c['transient checks'] += 1
                        o = run(pc, label, at_body)
                        model.exit(hide)
                        beam_check(ns, model, fail, label, c)
                        compare(ns, model, fail, label, c, o.__getitem__)
                        if model.pend:
                            c['max pending hides'] = max(c['max pending hides'], len(model.pend))
                        span(pc)
                        st['plot'] = {'d': d, 'delta': {}, 'sp': R[12]}
                        g0 = d['g']
                        for i in range(d['rows'] * d['w']):
                            st['gfx'].add((g0 + i) & 0xFFFF)
                        st['live'] = model.live_bytes()
                        if show is not None:
                            st['ink'] = plot_ink(get, d, 175 - d['y'], d['x'] >> 3)
                        c['max live keys'] = max(c['max live keys'], sum(1 for e in model.tab if e[1] != 0xFF))
                        c['max table entries'] = max(c['max table entries'], len(model.tab))
                    elif pc == BODY_RET:
                        pl = st['plot']
                        if pl is not None and R[12] == pl['sp']:
                            want = image_bytes(get, pl['d'])
                            got = {k: v for k, v in pl['delta'].items() if v}
                            if want != got:
                                fail('plot: screen change is not the image', (len(set(want.items()) ^ set(got.items())),))
                            c['plot screen bytes compared'] += len(want)
                            st['plot'] = None
                            if st.get('ink') is not None:
                                y0 = 175 - pl['d']['y']
                                a_ = get(0x5800 + (y0 >> 3) * 32 + (pl['d']['x'] >> 3))
                                k_ = (a_ & 7) | (8 if a_ & 0x40 else 0) if a_ & 7 else 8
                                c['colour: rule = first cell ink at the plot exit' if k_ == st['ink']
                                  else 'colour: rule != first cell ink at the plot exit'] += 1
                                st['ink'] = None
                    elif pc in INTERIORS:
                        pass
                    elif pc in hook_pcs:
                        fail('original ran in the alt ROM hook range', (hex(pc),))
                    else:
                        tr = touch_rect(pc, get, R)
                        label = SITES[pc][2] if pc in SITES else ROM_SITES[pc][2]
                        keep(label, pc)
                        o = run(pc, label)
                        if tr:
                            model.touch(*tr)
                        if label in SCROLLS:
                            model.pall()
                        model.attrs(label, get, R, o.__getitem__)
                        compare(ns, model, fail, label, c, o.__getitem__)
                        st['live'] = model.live_bytes()
                        span(pc)
                    fn()
                return g
            for i in range(256):
                ops[i] = mk(ops[i])

    _nf = rzxplay.RZXTracer.next_frame

    shot = []

    def next_frame(self):
        st['frame'] += 1
        if shots and st['frame'] in shots and st.get('mem') is not None:
            shot.append((st['frame'], bytes(G(st['mem'], a) for a in range(0x4000, 0x5800)), bytes(ns.u), ns.layer()))
        if progress and st['frame'] % 1000 == 0:
            progress(st['frame'], c)
        return _nf(self)
    old = (rzxplay.RZXTracer.next_frame, rzxplay.Simulator, rzxplay.CSimulator)
    rzxplay.RZXTracer.next_frame = next_frame
    rzxplay.Simulator = Sm
    rzxplay.CSimulator = None
    try:
        rzxplay.main(['--python', '--quiet', '--no-screen', '--fps', '0'] +
                     (['--stop', str(stop)] if stop else []) + [rzx_path])
    except SystemExit:
        pass
    finally:
        rzxplay.RZXTracer.next_frame, rzxplay.Simulator, rzxplay.CSimulator = old
    for a in INTERIORS:
        if a in SEQUELS:
            if cnt[a] != cnt[SEQUELS[a]]:
                c['0x%04X reached other than from 0x%04X!' % (a, SEQUELS[a])] += 1
        elif cnt[a]:
            c['jump into a patched instruction (0x%04X)!' % a] += 1
    c['frames'] = st['frame']
    c['interrupt-safety points'] = ISAFE['checked']
    if fcost:
        v = sorted(fcost.values())
        c['speed: hook T per game frame, mean'] = int(sum(v) / max(1, st['frame']))
        c['speed: hook T per game frame, max'] = int(v[-1])
    if shots:
        return c, dict(ex), states, shot
    return (c, dict(ex), states) if collect else (c, dict(ex))


def render(pixels, attrs, layer, scale=2):
    """What the Next shows: the ULA (pixels + attributes) with the sprite layer in front -> PIL image."""
    from PIL import Image
    pal = [(0, 0, 0), (0, 0, 0xD7), (0xD7, 0, 0), (0xD7, 0, 0xD7), (0, 0xD7, 0), (0, 0xD7, 0xD7),
           (0xD7, 0xD7, 0), (0xD7, 0xD7, 0xD7), (0, 0, 0), (0, 0, 0xFF), (0xFF, 0, 0), (0xFF, 0, 0xFF),
           (0, 0xFF, 0), (0, 0xFF, 0xFF), (0xFF, 0xFF, 0), (0xFF, 0xFF, 0xFF)]
    img = Image.new('RGB', (256, 192))
    px = img.load()
    for y in range(192):
        for c in range(32):
            b = pixels[screen_addr(c, y) - 0x4000]
            a = attrs[(y >> 3) * 32 + c]
            br = 8 if a & 0x40 else 0
            for k in range(8):
                px[c * 8 + k, y] = pal[(a & 7 if b >> (7 - k) & 1 else a >> 3 & 7) + br]
    for (x, y), n in layer.items():
        px[x, y] = pal[n]
    return img.resize((256 * scale, 192 * scale), Image.NEAREST)


# ---------------------------------------------------------------------------------------------
# Unit tests (paths the RZX does not reach) and negative controls
# ---------------------------------------------------------------------------------------------

def clock_matrix(patch, states):
    """v1.1, the every-site clock matrix (hooklib.every_site): each captured state's hook entered at NR 7 = 0-3 and
    run against the original to where they meet (event()): the exit speed must be the incoming one, and the
    result - event()'s own checks against the original (registers, memory, the sprite layer), the sprite
    attributes and pattern RAM - the same at every clock. The speed latches and the limiter's line are left out
    (they hold the speed and the time). -> (Counter, rows)."""
    import hashlib
    from .hooklib import every_site
    alt = patch.rom_image()
    Sim = _rw()
    by = {}
    for stt in states:
        by.setdefault(stt[1], stt)

    def run(pc, clock):
        label, pc_, R, mem, ns0, m0 = by[pc]
        R, mem = list(R), bytearray(mem)
        ns = _ns_for(patch, ns0)
        ns.pages[P27][0:768] = mem[ATTR0:ATTR1]
        ns.nr[0x07] = clock
        get = mem.__getitem__
        fl, o, ro = event(patch, pc, get, R, ns, alt, Sim, (lambda ns_: None) if pc == PLOT else None)
        fl = tuple(sorted(str(k) for k in fl if not str(k).startswith("('CPU speed left at")))
        p27 = bytearray(ns.pages[P27])
        for a in (0x04A3, 0x04A4, 0x04A5, 0x04A6, 0x04A9, 0x04AA) + tuple(range(0x04B0, 0x04BE)):
            p27[a] = 0                            # round 2: + the plot limiter's state (its time, the clock's)
        pg = bytearray(ns.pages[PG])
        pg[0x0030] = 0
        pg[0x009A] = pg[0x009B] = 0               # round 2: the beam wait's poll count
        st = (fl, tuple(tuple(a) for a in ns.attr), hashlib.md5(bytes(ns.pat)).hexdigest(),
              hashlib.md5(bytes(p27)).hexdigest(), hashlib.md5(bytes(pg)).hexdigest())
        return ns.nr.get(0x07, 0) & 3, st
    return every_site(sorted(by), run)


def _ns_for(pt, ns0):
    """The patched machine's Next state for patch pt from a captured one: the run-time bytes of page
    26 (tables, 0x0000-0x06FF) from the capture, pt's OWN code (CLAUDE.md: negative controls)."""
    ns = ns0.copy()
    ns.pages[PG][P26_OFF:] = page26(pt.p26)[P26_OFF:]
    ns.pages[P27][P27_OFF:] = page27(bytes(768), pt.p27)[P27_OFF:]
    ns.pages[P27][KEEP_OFF:KEEP_OFF + 256] = page27(bytes(768), pt.p27)[KEEP_OFF:KEEP_OFF + 256]
    ns.pages.update(colour_pages(pt))
    return ns


def colour_pages(pt):
    """pt's colour pages (CPG..) and image cache pages (CIX..) as the build loads them -> {page: bytearray}."""
    return {p: bytearray(pt.extra_banks[p // 2][(p & 1) * 8192:(p & 1) * 8192 + 8192])
            for p in tuple(range(CPG, CPG + NCP)) + tuple(range(CIX, CIX + NCACHE))}


def upload_stream(get, g, w, rows, ink, ovr=None):
    """The pattern bytes the hooks' canvas upload (asm `upload`, no colour map) writes to port 0x5B for an image:
    canvas lines 0 .. rows + 1 of 5 bytes (pixel x at bit x + 1), the outline = 4-neighbours of ink that are not
    ink over the flat canvas (a line's first byte sees the line before's last bit, as the asm does), 2 pixels a
    byte (ink -> ink, outline -> 8, else 0), the UNC x UNR patterns row by row, 16 lines of min(2, 5 - 2 col)
    canvas bytes, zero-padded to 8 bytes. A model of the asm, checked against it by the replay (sprite layer).
    ovr: the image's colour-map overrides {(cx, cl): nibble, 0 = transparent} laid over that (1.4: the map baked
    into the image cache), as the canvas path's ovfind / colour stream would (the outline stays the real ink's)."""
    can = bytearray(512)                  # CANI 0x8500-0x86FF: ink, then outline at +0x100
    for r in range(rows):
        o = 10 + 5 * r
        carry = 0
        for k in range(w):
            b = get((g + r * w + k) & 0xFFFF)
            can[o + k] = (b >> 1) | (carry << 7)
            carry = b & 1
        can[o + w] = carry << 7
    n = (rows + 2) * 5
    for i in range(5, 5 + n):
        c = can[i - 5] | can[i + 5]
        c |= (can[i - 1] >> 1 | can[i - 1] << 7) & 0x80
        c |= can[i] >> 1
        c |= (can[i + 1] << 1 | can[i + 1] >> 7) & 1
        c |= (can[i] << 1) & 0xFF
        can[0x100 + i] = c & ~can[i] & 0xFF
    unc, unr = (8 * w + 17) // 16, (rows + 17) // 16
    tt = []
    for c in range(16):
        hi = ink if c & 8 else 8 if c & 2 else 0
        lo = ink if c & 4 else 8 if c & 1 else 0
        tt.append(hi << 4 | lo)
    out = bytearray()
    for tr in range(unr):
        for tc in range(unc):
            nb = min(2, 5 - 2 * tc)
            for ln in range(16 * tr, 16 * tr + 16):
                if ln > rows + 1:
                    out += bytes(8)
                    continue
                a = 5 * (ln + 1) + 2 * tc
                for k in range(nb):
                    ci, co = can[a + k], can[0x100 + a + k]
                    for q in range(4):
                        sh = 6 - 2 * q
                        b = tt[((ci >> sh) & 3) << 2 | ((co >> sh) & 3)]
                        if ovr:
                            x = 8 * (2 * tc + k) + 2 * q
                            hi, lo = ovr.get((x, ln)), ovr.get((x + 1, ln))
                            b = (b & 0xF0 if hi is None else hi << 4) | (b & 15 if lo is None else lo)
                        out.append(b)
                out += bytes(4 * (2 - nb))
    return bytes(out)


def stored_ink(ink, ovr=None):
    """The ink an image is cached in: its commonest (black and unknown: 0xF, as black (8) is the outline's nibble), or
    with colour-map overrides the first of that and 15 .. 1 that no override uses (XLT maps the stored ink's nibbles
    to the draw's ink, so a painted pixel must never hold it). None: every candidate painted (no bake)."""
    ink = 15 if ink in (None, 0, 8) else ink
    used = {v for v in (ovr or {}).values() if v}
    return next((c for c in [ink] + list(range(15, 0, -1)) if c != 8 and c not in used), None)


def image_cache(get, imgs, inks=None, ovr=None, pick=None):
    """v1.1 speed pass: every known image's patterns in its commonest ink (profile cache_inks; black and unknown:
    0xF), which the hooks send as they are when the draw's ink is that one and map through XLT otherwise, packed
    one image to an 8K page, from page CIX; page CIX starts with the index: count, then 8 bytes an image: graphic
    lo / hi, width, rows, page, address lo / hi (in slot 6), the stored ink. get None: an empty index.
    ovr (1.4): {(g, w, rows): overrides} from colour_tables, baked into each painted image's patterns in a stored
    ink no override uses (pick, default stored_ink); None when an image has no such ink (the canvas path then serves
    the map). -> {page: bytearray}."""
    pages = {p: bytearray(8192) for p in range(CIX, CIX + NCACHE)}
    if get is None:
        return pages
    inks = inks or {}
    idx = pages[CIX]
    pg, off = CIX, 0x0400
    entries = []
    for g, w, rows in imgs:
        o = (ovr or {}).get((g, w, rows))
        ink = (pick or stored_ink)(inks.get('%04X:%d:%d' % (g, w, rows)), o)
        if ink is None:
            return None
        data = upload_stream(get, g, w, rows, ink, o)
        if off + len(data) > 8192:
            pg, off = pg + 1, 0
            if pg >= CIX + NCACHE:
                raise ValueError('image cache: more than %d pages' % NCACHE)
        pages[pg][off:off + len(data)] = data
        entries.append((g, w, rows, pg, 0xC000 + off, ink))
        off += len(data)
    if 1 + 8 * len(entries) > 0x0400:
        raise ValueError('image cache index too long')
    idx[0] = len(entries)
    for i, (g, w, rows, p_, a, ink) in enumerate(entries):
        idx[1 + 8 * i:9 + 8 * i] = bytes([g & 255, g >> 8, w, rows, p_, a & 255, a >> 8, ink])
    return pages


def _entry_only(pt, R, mem, ns, alt, Sim):
    """Patched plot hook from the entry to the body (a plot the original cannot finish)."""
    psite = {a + k: v for a, old, new in pt.sites for k, v in enumerate(new)}
    O, P = _overlays(mem.__getitem__, alt, psite, ns)
    sim = _machine(Sim, P(), list(R), ns, 'p')
    body = pt.syms['body2']
    ok = _run(sim, lambda r: r[24] == body)
    return [] if ok else ['patched hook never reached the body']


def _dummy(i, s=0xFF, rect=(0, 0, 0, 0)):
    return [(i & 255, 0x01, i >> 8, 200, 1, 1), s, rect]


def unit_cases(states):
    """[(name, state, mutate(R, mem, model) or None, mode)] - mode 'run' (to the meeting point) or
    'body' (plot entry to the body only)."""
    by = collections.defaultdict(list)
    for stt in states:
        by[stt[0]].append(stt)
    cases = []
    draw = by['draw'][-1] if by['draw'] else None
    erase = by['erase'][-1] if by['erase'] else None
    if draw:
        def dset(off, v):
            def f(R, mem, m):
                mem[(R[6] << 8 | R[7]) + off] = v
            return f

        def both(*fs):
            def f(R, mem, m):
                for g in fs:
                    g(R, mem, m)
            return f

        def full(R, mem, m):
            m.tab += [_dummy(i) for i in range(NTAB - len(m.tab))]

        def ovf(R, mem, m):
            m.ovf = 1

        def nofree(R, mem, m):
            m.free = []

        def taint_key(R, mem, m):
            d = read_desc(mem.__getitem__, R[6] << 8 | R[7])
            m.tab.append([(d['g'] & 255, d['g'] >> 8, d['x'], d['y'], d['rows'], d['w']), 0xFF, (0, 0, 0, 0)])

        def nospr_key(R, mem, m):
            d = read_desc(mem.__getitem__, R[6] << 8 | R[7])
            m.tab.insert(0, [(d['g'] & 255, d['g'] >> 8, d['x'], d['y'], d['rows'], d['w']), 0xFE, (0, 0, 0, 0)])

        def cell(v, at=None, pf=None, mt=None):
            def f(R, mem, m):
                d = read_desc(mem.__getitem__, R[6] << 8 | R[7])
                y0 = 175 - d['y']
                mem[0x5800 + (y0 >> 3) * 32 + (d['x'] >> 3)] = v
                if at is not None:
                    mem[ATTR_T] = at
                if pf is not None:
                    mem[P_FLAG] = pf
                if mt is not None:
                    mem[MASK_T] = mt
            return f
        cases += [('draw', draw, None, 'run'),
                  ('draw: table full -> overflow, no entry', draw, full, 'run'),
                  ('draw in overflow: not recorded', draw, ovf, 'run'),
                  ('draw with no free slot: live, no sprite', draw, nofree, 'run'),
                  ('draw past column 31: no sprite, whole-screen rectangle', draw, dset(2, 250), 'run'),
                  ('draw 5 bytes wide: no sprite', draw, dset(5, 5), 'run'),
                  ('plot of a tainted key: nothing', draw, taint_key, 'run'),
                  ('plot of a live key with no sprite: forgotten', draw, nospr_key, 'run'),
                  ('plot y 176: all tainted, overflow', draw, dset(3, 176), 'body'),
                  ('plot of 0 rows: all tainted, overflow', draw, dset(4, 0), 'body'),
                  ('plot y + 1 < rows: all tainted, overflow', draw, both(dset(3, 3), dset(4, 8)), 'body'),
                  ('plot width 0: all tainted, overflow', draw, dset(5, 0), 'body')]
        for t in (0, 1, 2):
            cases += [('colour type %d, cell = ATTR-T' % t, draw, both(dset(6, t), dset(7, 0x45), cell(0x38, 0x38, 0, 0)), 'run'),
                      ('colour type %d, cell = value' % t, draw, both(dset(6, t), dset(7, 0x45), cell(0x45, 0x38, 0, 0)), 'run'),
                      ('colour type %d, black' % t, draw, both(dset(6, t), dset(7, 0x40), cell(0x40, 0x40, 0, 0)), 'run')]
        for pf in (0x10, 0x40, 0x50):
            cases.append(('colour type 2, P-FLAG 0x%02X' % pf, draw,
                          both(dset(6, 2), cell(0x0D, 0x22, pf, 0x00)), 'run'))
        cases.append(('colour type 2, MASK-T 0xFF', draw, both(dset(6, 2), cell(0x0D, 0x22, 0, 0xFF)), 'run'))
        for sc in (0x44, 0x42, 0x07):       # v1.1: type 0 over a tree / trunk / star cell keeps its own value
            cases.append(('colour type 0, scenery cell 0x%02X: its own value' % sc, draw,
                          both(dset(6, 0), dset(7, 0x05), cell(sc, 0x38, 0, 0)), 'run'))

        # round 2: pending hides (an erase's sprite stays shown until the commit of the draw that replaces it)
        def drect(R, mem):
            d = read_desc(mem.__getitem__, R[6] << 8 | R[7])
            y0 = 175 - d['y']
            c0 = d['x'] >> 3
            return (y0, y0 + d['rows'] - 1, c0, c0 + d['w'] - 1 + (1 if d['x'] & 7 else 0))

        def pending(where, flag=0):
            """One more pending sprite (a live one made pending, else the next one the capture holds), its
            rectangle over the draw's or away from it."""
            def f(R, mem, m):
                r = drect(R, mem) if where == 'over' else (180, 190, 0, 1)
                used = getattr(m, 'pused', 0)
                if used < len(m.pend):
                    m.pend[used][1:] = [r, flag]
                else:
                    e = next((e for e in m.tab if e[1] < NSLOT), None)
                    if e is None:
                        raise ValueError('no live or pending sprite in the capture')
                    m.tab.remove(e)
                    m.pend.append([e[1], r, flag])
                m.pused = used + 1
            return f

        def beam_on(R, mem, m):
            m.beam_at = drect(R, mem)[0]
        d2 = by['draw2'][-1] if by['draw2'] else draw
        cases += [('draw over a pending erase: hidden with the new sprite in one burst', draw, pending('over'), 'run'),
                  ('draw elsewhere: a pending sprite waits one more draw', draw, pending('away'), 'run'),
                  ('draw elsewhere, the pending sprite has seen a draw: hidden now', draw, pending('away', 1), 'run'),
                  ('draw, two pending: one over it, one away', d2, both(pending('over'), pending('away')), 'run'),
                  ('draw with no free slot and a pending sprite: hidden first, its slot taken', draw,
                   both(pending('away'), nofree), 'run'),
                  ('draw in overflow: the pending sprite over it still hidden', draw, both(pending('over'), ovf), 'run'),
                  ('draw past column 31: every pending sprite hidden (whole screen)', draw,
                   both(pending('away'), dset(2, 250)), 'run'),
                  ('plot of a tainted key: pending sprites untouched', draw, both(pending('over'), taint_key), 'run'),
                  ('plot y 176: pending sprites hidden with the taint', draw, both(pending('away'), dset(3, 176)), 'body'),
                  ('draw with the beam on its rows: the burst waits', draw, beam_on, 'run'),
                  ('draw with the beam on a pending sprite\'s rows: the burst waits', draw,
                   both(pending('over'), beam_on), 'run')]
    if erase:
        cases.append(('erase', erase, None, 'run'))

        def at(pc, regs=None, mem_=None, model_=None):
            def f(R, mem, m):
                R[24] = pc
                for k, v in (regs or {}).items():
                    R[k] = v
                for a, v in (mem_ or {}).items():
                    mem[a] = v
                if model_:
                    model_(R, mem, m)
            return f

        def live_cell(m):
            """A cell inside the first live key with a sprite (its screen address), or None."""
            for k, s, (y0, y1, c0, c1) in m.tab:
                if s < NSLOT:
                    return screen_addr(c0, y0 & 0xF8)
            return None
        m0 = erase[5]
        lc = live_cell(m0)
        if lc is not None:
            cases += [('PR-ALL on a live image', erase, at(0x0B9B, {6: lc >> 8, 7: lc & 255}), 'run'),
                      ('tile on a live image', erase, at(0xB366, {0: 0x41}, {TILEAT: lc & 255, TILEAT + 1: lc >> 8}), 'run')]
        lower = lambda R, mem, m: [e.__setitem__(2, (130, 140, e[2][2], e[2][3])) for e in m.tab]
        lowcol = lambda col: lambda R, mem, m: [e.__setitem__(2, (130, 140, col, col)) for e in m.tab]
        def pend_all(R, mem, m):
            for e in list(m.tab):
                if e[1] < NSLOT:
                    m.tab.remove(e)
                    m.pend.append([e[1], e[2], 0])
            if not m.pend:
                raise ValueError('no live or pending sprite in the capture')
        if lc is not None:
            cases += [('PR-ALL on a pending image: hidden now', erase, at(0x0B9B, {6: lc >> 8, 7: lc & 255},
                                                                         model_=pend_all), 'run'),
                      ('clear 64-191 with the pending images inside: hidden', erase,
                       at(0xB2A0, model_=lambda R, mem, m: (lower(R, mem, m), pend_all(R, mem, m))), 'run'),
                      ('CL-LINE 24 (CLS) with pending images: all hidden', erase, at(0x0E44, {2: 24}, model_=pend_all), 'run'),
                      ('scroll left, pending images in column 31 only: hidden (the scroll hides every pending one)', erase,
                       at(0xDED2, model_=lambda R, mem, m: (lowcol(31)(R, mem, m), pend_all(R, mem, m))), 'run'),
                      ('scroll right, pending images in the sky (lines 40-60): hidden', erase,
                       at(0xDEEA, model_=lambda R, mem, m: ([e.__setitem__(2, (40, 60, 0, 3)) for e in m.tab],
                                                            pend_all(R, mem, m))), 'run')]
        cases += [('PR-ALL to the printer buffer: no touch', erase, at(0x0B9B, {6: 0x5B, 7: 0x00}), 'run'),
                  ('PR-ALL off a cell\'s top line: whole screen', erase, at(0x0B9B, {6: 0x43, 7: 0x00}), 'run'),
                  ('tile off the screen: no touch', erase, at(0xB366, {0: 0x41}, {TILEAT: 0, TILEAT + 1: 0x60}), 'run'),
                  ('clear 64-191 with every image inside', erase, at(0xB2A0, model_=lower), 'run'),
                  ('clear 64-191, images straddle line 64', erase,
                   at(0xB2A0, model_=lambda R, mem, m: [e.__setitem__(2, (60, 70, 0, 3)) for e in m.tab]), 'run'),
                  ('clear 64-191 in overflow: overflow stays', erase, at(0xB2A0, model_=ovf), 'run'),
                  ('scroll left, images in the bottom third', erase, at(0xDED2, model_=lower), 'run'),
                  ('scroll left, image in column 31 only: untouched', erase, at(0xDED2, model_=lowcol(31)), 'run'),
                  ('scroll right, image in column 0 only: untouched', erase, at(0xDEEA, model_=lowcol(0)), 'run'),
                  ('scroll right, images in the bottom third', erase, at(0xDEEA, model_=lower), 'run'),
                  ('CL-LINE 24 (CLS) in overflow: all forgotten, overflow ends', erase, at(0x0E44, {2: 24}, model_=ovf), 'run'),
                  ('CL-LINE 2: lower lines only', erase, at(0x0E44, {2: 2}, model_=lower), 'run'),
                  ('CL-SCROLL (0x0E00, B 23): all tainted', erase, at(0x0E00, {2: 23}), 'run')]
    # attribute shadow (Q8): each hooked reader / writer as captured, and with every ULA cell
    # different from the original's (as under painted figures)
    def paint(R, mem, m):
        m.u[:] = bytes(b ^ 0x3F for b in mem[ATTR0:ATTR1])

    def regs(**kw):
        idx = {'A': 0, 'B': 2, 'C': 3, 'D': 4, 'E': 5, 'H': 6, 'L': 7}
        def f(R, mem, m):
            for k, v in kw.items():
                R[idx[k]] = v
        return f

    def both2(*fs):
        def f(R, mem, m):
            for g in fs:
                g(R, mem, m)
        return f
    for kind in ('peek', 'poa', 'save', 'rest', 'box', 'rfil', 'sal', 'sar', 'tatt', 'tard', 'cll'):
        if by[kind]:
            stt = by[kind][-1]
            cases += [('%s as captured' % kind, stt, None, 'run'),
                      ('%s, every ULA cell differs' % kind, stt, paint, 'run')]
    if by['peek']:
        stt = by['peek'][-1]
        cases += [('PEEK of an attribute, ULA differs', stt, both2(paint, regs(H=0x59, L=0x23)), 'run'),
                  ('PEEK of the screen', stt, both2(paint, regs(H=0x48, L=0x23)), 'run'),
                  ('PEEK of 0x5B00', stt, both2(paint, regs(H=0x5B, L=0x00)), 'run')]
    if by['rest']:
        stt = by['rest'][-1]

        def bufchg(R, mem, m):
            paint(R, mem, m)
            for i in range(0, 192, 7):
                mem[BUF + i] ^= 0x11
        cases.append(('restore with the buffer changed since the save', stt, bufchg, 'run'))

        def saved(R, mem, m):
            paint(R, mem, m)
            for i in range(192):
                m.usv[2 * i + 1] = mem[BUF + i]
                m.usv[2 * i] = mem[BUF + i] ^ 0x3F
        cases.append(('restore right after its save, every ULA cell different', stt, saved, 'run'))
    if by['box']:
        def boxchg(R, mem, m):
            paint(R, mem, m)
            for r in range(5):
                for c_ in range(6):
                    mem[ATTR0 + 0xE6 + 32 * r + c_] ^= 0x3F
        cases.append(('box over cells holding other colours', by['box'][-1], boxchg, 'run'))
    if by['tard']:
        cases.append(('room cell read off the attributes', by['tard'][-1], both2(paint, regs(D=0x40)), 'run'))
    if by['tatt']:
        cases.append(('room cell write off the attributes', by['tatt'][-1], both2(paint, regs(D=0x40)), 'run'))
    if by['poa']:
        stt = by['poa'][-1]

        def mask(R, mem, m):
            paint(R, mem, m)
            mem[MASK_T] = 0xFF
            mem[P_FLAG] = 0x50
        cases.append(('PO-ATTR with MASK-T 0xFF, INK / PAPER 9, ULA differs', stt, mask, 'run'))
    if erase:
        # CL-LINE with B 0 or > 24 never returns in the original (it clears over the stack): no case
        cases += [('CL-LINE 3 with every ULA cell different', erase, both2(paint, at(0x0E44, {2: 3})), 'run'),
                  ('CL-SCROLL with every ULA cell different', erase, both2(paint, at(0x0E00, {2: 23})), 'run')]
    if draw:
        cases.append(('draw with every ULA cell different', draw, paint, 'run'))
    return cases


def run_case(pt, stt, mut, mode, fail, c=None):
    label, pc, R, mem, ns0, m0 = stt
    R, mem, m = list(R), bytearray(mem), m0.copy()
    if mut:
        mut(R, mem, m)
    ns = _ns_for(pt, ns0)
    _sync(ns, m)
    if getattr(m, 'beam_at', None) is not None:   # round 2: the model beam put on a line (a commit must wait)
        ns.line = m.beam_at
    ns.pages[P27][0:768] = mem[ATTR0:ATTR1]       # the shadow = the original's attributes (a mutated case too)
    alt = pt.rom_image()
    Sim = _rw()
    get = mem.__getitem__
    pc = R[24]
    if pc == PLOT:
        d = read_desc(get, R[6] << 8 | R[7])
        hide, show = m.plot(get, d)
        if mode == 'body':
            for k in _entry_only(pt, R, mem, ns, alt, Sim):
                fail(k)
            compare(ns, m, fail, 'at the body', c)
            return
        mb = m.copy()
        fl, o, ro = event(pt, pc, get, R, ns, alt, Sim,
                          lambda ns_: compare(ns_, mb, fail, 'at the body start', c, get))
        m.exit(hide)
        beam_check(ns, m, fail, 'after', c)
    else:
        tr = touch_rect(pc, get, R)
        fl, o, ro = event(pt, pc, get, R, ns, alt, Sim)
        if tr:
            m.touch(*tr)
        k_ = SITES[pc][2] if pc in SITES else ROM_SITES[pc][2]
        if k_ in SCROLLS:
            m.pall()
        m.attrs(k_, get, R, o.__getitem__)
    for k in fl:
        fail(k[0] if isinstance(k, tuple) else k, k[1:] if isinstance(k, tuple) else ())
    compare(ns, m, fail, 'after', c, o.__getitem__)


def colour_paint(get, g, w, rows, seed=0, ncol=15):
    """A synthetic colour map for image (g, w, rows): about 1 canvas pixel in 5 coloured (colours 1 .. ncol), 1 in 5
    transparent, over ink, outline, paper and the ring -> (map, expected {(cx, cl): nibble, 0 = transparent})."""
    cmap, exp = {}, {}
    for (cx, cl), (key, bit) in canvas_keys(g, w, rows).items():
        k = (cx * 7 + cl * 3 + seed) % 5
        if k > 1:
            continue
        v = 1 + (cx + cl + seed) % ncol if k == 0 else 0
        real = ':' not in key
        e = cmap.setdefault(key, [get(int(key, 16)) if real else 0, 'g' if real else 'o', [0] * 8, 0])
        if v:
            e[2][bit] = v
        else:
            e[3] |= 0x80 >> bit
        exp[(cx, cl)] = v
    return cmap, exp


def _variant(patch, cmap, get, p27=None, bake=True):
    n = CauldronPatch(patch.prof, rom_code=patch.rom_code, p26=patch.p26, jmp=patch.jmp,
                      p27=p27 or patch.p27, colours=cmap, bake=bake)
    n.prepare(get)
    return n


def _bake_variant(patch, cmap, get, how):
    """1.4 negatives, the map baked into the image cache wrongly: 'transparent left in' (the transparent pixels left
    out of the bake) or 'stored ink painted' (each painted image cached in its commonest painted colour, which XLT then
    turns into the draw's ink)."""
    n = _variant(patch, cmap, get)
    inks, imgs = n.prof.get('cache_inks', {}), images(n.prof)
    if how == 'transparent left in':
        cp = image_cache(get, imgs, inks, {k: {q: v for q, v in o.items() if v} for k, o in n.ovr.items()})
    else:
        cp = image_cache(get, imgs, inks, n.ovr, lambda ink, o: collections.Counter(
            v for v in o.values() if v).most_common(1)[0][0] if o else stored_ink(ink))
    for b in CACHE_BANKS:
        n.extra_banks[b] = bytes(cp[2 * b]) + bytes(cp[2 * b + 1])
    return n


def colour_cases(patch, states):
    """Colour map (games/cauldron.md "Colour map"): [(name, patch built with a synthetic map, state,
    mutate)] - a captured draw turned into each image geometry, shifted and at the screen edges; the
    model expects the map. Each twice: the map baked into the image cache (1.4) and on the canvas path (the
    colour index; a map with no free stored ink). Plus [(name, negative patch, state, mutate)]: the map left out of
    the build, the transparent mask ignored (canvas path) or left in the bake, a painted colour as the stored ink, the
    check byte not checked."""
    draws = [s for s in states if s[0] == 'draw']
    if not draws:
        return [], []
    stt = draws[-1]
    mem = stt[3]
    get = mem.__getitem__
    geo = {}
    for g, w, rows in images(patch.prof):
        geo.setdefault((w, rows), (g, w, rows))
    want = [(img, 61, 120) for img in sorted(geo.values(), key=lambda t: (t[1], t[2]))]
    g2 = geo.get((2, 16)) or want[0][0]
    g3 = geo.get((3, 24)) or want[-1][0]
    want += [(g2, 0, 120), (g2, 8, 120), (g3, 255 - 24, 120), (g3, 100, g3[2] - 1), (g3, 100, 175)]
    cases, negs = [], []
    for n, ((g, w, rows), x, y) in enumerate(want):
        cmap, exp = colour_paint(get, g, w, rows, seed=n)
        bmap, bexp = colour_paint(get, g, w, rows, seed=n, ncol=13)     # 14 and 15 free: a stored ink for the bake

        def mut(R, mem_, m, g=g, w=w, rows=rows, x=x, y=y, exp=exp):
            a = R[6] << 8 | R[7]
            for k, v in enumerate((g & 255, g >> 8, x, y, rows, w)):
                mem_[(a + k) & 0xFFFF] = v
            m.ovr = {(g, w, rows): exp}

        def bmut(R, mem_, m, mut=mut, g=g, w=w, rows=rows, bexp=bexp):
            mut(R, mem_, m)
            m.ovr = {(g, w, rows): bexp}
        name = 'colour map: %04X %d x %d at x %d, y %d' % (g, w, rows, x, y)
        baked = _variant(patch, bmap, get)
        if not baked.cinfo.get('colour map baked into the image cache'):
            raise ValueError('colour case %s: the map was not baked into the image cache' % name)
        cases.append((name + ', in the image cache', baked, stt, bmut))
        cases.append((name + ', canvas path', _variant(patch, cmap, get, bake=False), stt, mut))
        negs.append(('colour map left out of the build', _variant(patch, {}, get), stt, mut))
        negs.append(('a painted colour as the stored ink (1.4 bake)', _bake_variant(patch, bmap, get, 'stored ink painted'),
                     stt, bmut))
        if n == 0:
            negs.append(('transparent pixels not taken out', _variant(
                patch, cmap, get, _neg(patch, '2f4fa6', '004fa6', 'tmask', 'p27').p27, bake=False), stt, mut))
            negs.append(('transparent pixels left in the bake (1.4)', _bake_variant(patch, bmap, get,
                                                                                   'transparent left in'), stt, bmut))
            bad = {k: ([e[0] ^ 0xFF] + e[1:] if ':' not in k else e) for k, e in cmap.items()}
            ring = {q: v for q, v in exp.items() if ':' in canvas_keys(g, w, rows)[q][0]}

            def mut2(R, mem_, m, mut=mut, g=g, w=w, rows=rows, ring=ring):
                mut(R, mem_, m)
                m.ovr = {(g, w, rows): ring}
            ptb = _variant(patch, bad, get)
            cases.append(('colour map: wrong check bytes ignored (%d entries)'
                          % ptb.cinfo['map entries ignored (check byte differs)'], ptb, stt, mut2))
            negs.append(('check byte not checked', _variant(patch, cmap, get), stt, mut2))
    return cases, negs


def unit_tests(patch, states, negs=None, colour=True):
    """Every case with the real patch must pass; every negative patch must fail at least one. colour: the synthetic
    colour-map cases too (they build their own maps on the patch's code: once is enough for several builds)."""
    c = collections.Counter()
    ccases, cnegs = colour_cases(patch, states) if colour else ([], [])
    for name, pt, stt, mut in ccases:
        bad = []
        run_case(pt, stt, mut, 'run', lambda k, info=(): bad.append((k, info)), c)
        c['cases'] += 1
        if bad:
            c['%s: %s!' % (name, bad[0][0])] += 1
            c['  %s: %s %s' % (name, bad[0][0], str(bad[0][1])[:160])] += 1
    cn = collections.defaultdict(lambda: [0, 0])
    for what, npt, stt, mut in cnegs:
        bad = []
        try:
            run_case(npt, stt, mut, 'run', lambda k, info=(): bad.append(k))
        except Exception as e:
            bad.append(repr(e))
        cn[what][0] += 1
        cn[what][1] += bool(bad)
    for what, (n, caught) in cn.items():
        c['negative controls'] += 1
        if not caught:
            c['negative control not caught: %s!' % what] += 1
        else:
            c['  negative control %s: caught by %d of %d cases' % (what, caught, n)] += 1
    cases = unit_cases(states)
    for name, stt, mut, mode in cases:
        bad = []
        run_case(patch, stt, mut, mode, lambda k, info=(): bad.append((k, info)), c)
        c['cases'] += 1
        if bad:
            c['%s: %s!' % (name, bad[0][0])] += 1
            c['  %s: %s %s' % (name, bad[0][0], str(bad[0][1])[:160])] += 1
    for what, npt in (negs or {}).items():
        caught = 0
        for name, stt, mut, mode in cases:
            bad = []
            try:
                run_case(npt, stt, mut, mode, lambda k, info=(): bad.append(k))
            except Exception as e:              # a broken build may crash the run: caught
                bad.append(repr(e))
            if bad:
                caught += 1
        c['negative controls'] += 1
        if not caught:
            c['negative control not caught: %s!' % what] += 1
        else:
            c['  negative control %s: caught by %d of %d cases' % (what, caught, len(cases))] += 1
    if not states:
        c['no captured states!'] += 1
    return c


def _neg(patch, old, new, what, block='rom', nth=None):
    """Copy of the patch with one hook byte sequence changed (exactly once in the block, or its nth
    occurrence)."""
    o, n = bytes.fromhex(old), bytes.fromhex(new)
    blk = bytearray({'rom': patch.rom_code, 'p26': patch.p26, 'p27': patch.p27}[block])
    hits = [i for i in range(len(blk)) if blk[i:i + len(o)] == o]
    if nth is None and len(hits) != 1:
        raise ValueError('negative control %s: pattern %s found %d times' % (what, old, len(hits)))
    i = hits[nth or 0]
    blk[i:i + len(o)] = n
    kw = {'rom_code': patch.rom_code, 'p26': patch.p26, 'p27': patch.p27}
    kw[{'rom': 'rom_code', 'p26': 'p26', 'p27': 'p27'}[block]] = bytes(blk)
    n = CauldronPatch(patch.prof, jmp=patch.jmp, colours=patch.colours, **kw)
    n.prepare(patch.cget)
    return n


def _nocache(n):
    """The patch with an empty image cache index (the canvas path for every image)."""
    b = bytearray(n.extra_banks[CIX // 2])
    b[(CIX & 1) * 8192] = 0
    n.extra_banks[CIX // 2] = bytes(b)
    return n


def _cache_variant(patch, what):
    """v1.1 negative: the image cache built wrong (what = 'no outline': the outline nibbles 0)."""
    import copy
    n = copy.copy(patch)
    n.extra_banks = dict(patch.extra_banks)
    pages = image_cache(patch.cget, images(patch.prof))
    for p_ in range(CIX + 1, CIX + NCACHE) if what == 'no outline' else ():
        pg = pages[p_]
        for i in range(8192):
            v = pg[i]
            pg[i] = (0 if v >> 4 == 8 else v & 0xF0) | (0 if v & 15 == 8 else v & 15)
    pg = pages[CIX]
    for i in range(0x0400, 8192):
        v = pg[i]
        pg[i] = (0 if v >> 4 == 8 else v & 0xF0) | (0 if v & 15 == 8 else v & 15)
    for b in CACHE_BANKS:
        n.extra_banks[b] = bytes(pages[2 * b]) + bytes(pages[2 * b + 1])
    return n


def _le(a):
    return '%02x%02x' % (a & 255, a >> 8)


def negative_patches(patch):
    y = patch.syms
    bw, ph, fs = _le(y['bwait']), _le(y['phide']), _le(y['free_s'])
    return {'image cache without the outline (v1.1)': _cache_variant(patch, 'no outline'),'sprite X one pixel off': _neg(patch, '6f2600112000', '6f2600112100', 'X'),
            'erase never hides its sprite (round 2: the commit leaves the pending sprites shown)':
                _neg(patch, 'cd%scd%s' % (bw, ph), 'cd%s000000' % bw, 'commit hide', 'p26'),
            'hide at the erase\'s end (the build before round 2: the one-frame vanish)':
                _neg(patch, '1806cd%s' % fs, '0000cd%s' % fs, 'defer', 'p26'),
            'commit without the beam wait (round 2)': _neg(patch, 'cd%scd%s' % (bw, ph), '000000cd%s' % ph, 'bwait', 'p26'),
            'left scroll touches nothing': _neg(patch, '01bf80111e00', '01bfc0111e00', 'scl'),
            'the scrolls leave pending sprites shown (1.2: bats stayed up through the scroll)':
                _neg(_neg(patch, 'cd' + _le(y['dotall']), 'cd' + _le(y['dotouch']), 'scroll pending', nth=0),
                     'cd' + _le(y['dotall']), 'cd' + _le(y['dotouch']), 'scroll pending'),
            'clear 0xB2A0 forgets nothing (taints)': _neg(patch, '01bf40111f003e01', '01bf40111f003e00', 'clr'),
            'PR-ALL hook only for 0x4000-0x40FF': _neg(patch, 'fe5830', 'fe4130', 'char', nth=0),
            'tainted key plotted again gets a sprite': _neg(patch, 'feffca', 'fefdca', 'taint', 'p26'),
            'table full not detected': _neg(patch, 'fe8038', 'fe8138', 'full', 'p26'),
            'full clear keeps the overflow': _neg(patch, 'af3201c0c9', '003201c0c9', 'ovf', 'p26'),
            'type 2 colour ignores INK 9': _neg(patch, 'cb66', 'cb6e', 'pflag', 'p26'),
            'plotter paints the ULA': _neg(patch, 'e603f680', 'e603f658', 'body', 'p27'),
            'no outline (top pixel of a pair)': _nocache(_neg(patch, '3e082001af', '3e002001af', 'outline', 'p27', nth=0)),
            'PEEK reads the ULA': _neg(patch, 'c628', 'c600', 'peek', nth=0),
            'PO-ATTR twice on the ULA': _neg(patch, 'c628', 'c600', 'poa', nth=1),
            'restore ignores the save': _neg(patch, 'ddbe01', 'ddbe00', 'rest', 'p27'),
            'left attribute scroll skips the shadow': _neg(patch, '210082cd', '21005acd', 'sal', 'p27'),
            'box skips the shadow': _neg(patch, '21e680cd', '21e658cd', 'box', 'p27'),
            'CL-LINE rows not into the shadow': _neg(patch, '110028', '110000', 'cll', 'p27'),
            'type 0 colour from the scenery cell (Dean\'s rule, v1.0)': _neg(patch, '3a27c01837000000000000',
                                                                        '3a8f5cb920103a27c01831', 'ink0', 'p26')}


# ---------------------------------------------------------------------------------------------
# auto: plain + sprite build from the RZX's snapshot, verify, unit tests
# ---------------------------------------------------------------------------------------------

def rom3_independent(nex, src, patch, conv):
    """Boot with a system ROM3 that differs from Sinclair's in every byte: the alt ROM must still
    be exactly patch.rom_image() (+ the register block). -> list of problems."""
    from .nextboot import check
    foreign = bytes(b ^ 0x5A for b in _rom48())
    bad = check(nex, src, patch, (conv[1], conv[1] + len(conv[2])), nexload=True, sysrom=foreign)
    from .nextboot import boot
    import copy
    from . import z80tonex as zt
    s = zt.Z80Snapshot(src)
    st = boot(nex, s.pc, nexload=True, sysrom=foreign)
    img = patch.rom_image()
    view = bytes(st['mem'][a] for a in range(0x4000))
    rb = patch.regblock
    d = [a for a in range(0x4000) if view[a] != img[a] and not rb <= a < rb + 20]
    if d:
        bad.append(('alt ROM differs from rom_image()', len(d), [hex(x) for x in d[:6]]))
    return bad


LOAD_BANK = 22                          # the loading screen's entry bank (pages 44, 45), as the published .nxc 1.1-1.3
LOAD_SCREEN = 'cauldron_loading.scr'    # the tape's 6,912-byte screen, beside the snapshot: game data, never in the repo
LOAD_MD5 = 'bcf80ab6873551cbf934e7610eed6c3a'   # TOSEC "Cauldron (1985)(Palace)(Side A)[m tzxtools].tap" bytes 158-7069


def loading_screen(z80):
    """The tape's loading screen beside the snapshot, or None. A different file there is refused."""
    p = os.path.join(os.path.dirname(os.path.abspath(z80)), LOAD_SCREEN)
    if not os.path.isfile(p):
        return None
    scr = open(p, 'rb').read()
    if hashlib.md5(scr).hexdigest() != LOAD_MD5:
        raise ValueError('%s is not the tape\'s loading screen (MD5 %s)' % (LOAD_SCREEN, LOAD_MD5))
    return scr


def loading_nex(nex, scr):
    """A built .nex (before the automap step) -> the published 1.1-1.3 loading layout: the screen in the file
    (header byte 10 = 2: NEXLOAD shows it while the banks load; the patch repo's 2026-11-29 step), bank 5's screen
    area = the screen, and a new bank 22, the entry bank, whose stub (asm ldscr; nexclash-patch build/all2/
    add_screen.py) holds it for 250 frames or a key, puts bank 5's bytes back and falls into 0xC000 of bank 10.
    -> (bytes, problems): every byte but the header's 4, the screens and bank 22 checked against the build."""
    import struct
    hk = load_profile()['hooks']
    head, tail = bytes.fromhex(hk['ldhead']), bytes.fromhex(hk['ldtail'])
    orig = nex[512:512 + 6912]
    bank = head + bytes(0x200 - len(head)) + orig + bytes(0x3FD0 - 0x200 - 6912) + tail
    bad = []
    if len(scr) != 6912:
        bad.append('a screen is 6,912 bytes')
    if struct.unpack_from('<HH', nex, 12) != (0xDFFE, 0xC000) or nex[10] or not nex[18 + 5] or nex[139] != 10 or \
            nex[140] or nex[141] or any(nex[18 + k] for k in range(LOAD_BANK, 112)):
        bad.append('start state, screen block, entry bank or bank %d+ not as the stub assumes' % LOAD_BANK)
    h = bytearray(nex[:512])
    h[9] += 1
    h[10] = 2
    h[18 + LOAD_BANK] = 1
    h[139] = LOAD_BANK
    n = bytes(h) + scr + scr + nex[512 + 6912:] + bank
    if [i for i in range(512) if nex[i] != n[i]] != [9, 10, 18 + LOAD_BANK, 139]:
        bad.append('header bytes')
    if n[512 + 2 * 6912:len(nex) + 6912] != nex[512 + 6912:] or n[-16384 + 0x200:-16384 + 0x200 + 6912] != orig:
        bad.append("rest of the file or the stub's copy of bank 5")
    return n, bad


# ---------------------------------------------------------------------------------------------
# Colour sheets (docs/COLOURS.md): one plot = one whole figure (one image); every canvas pixel of an
# image (ink, outline ring, paper) is paintable (paint_clear) and can be painted transparent (clear)
# ---------------------------------------------------------------------------------------------

def capture(rzx_path, stop=None):
    """Replay the RZX (C simulator) and collect every image the plotter draws: {(g, w, rows):
    {'inks': Counter, 'count', 'frame', 'x', 'y'}} (draws only: a key's plots toggle it)."""
    from .rzx import trace
    live, seen, fr = set(), {}, [0]

    def on(pc, sim):
        if pc == 0x0038:
            fr[0] += 1
            return
        m, r = sim.memory, sim.registers
        get = lambda a: m[a & 0xFFFF]
        d = read_desc(get, r[6] << 8 | r[7])
        y, rows, w = d['y'], d['rows'], d['w']
        if y > 175 or not rows or y + 1 < rows or not w or w > 4 or rows > 32:
            return
        key = (d['g'], d['x'], y, rows, w)
        if key in live:
            live.discard(key)
            return
        live.add(key)
        if len(live) > 64:                       # parity lost (a clear wiped figures): start again
            live.clear()
        e = seen.setdefault((d['g'], w, rows), {'inks': collections.Counter(), 'count': 0,
                                                'frame': fr[0], 'x': d['x'], 'y': 175 - y})
        e['count'] += 1
        e['inks'][plot_ink(get, d, 175 - y, d['x'] >> 3)] += 1

    frames, err = trace(rzx_path, (PLOT, 0x0038), on, stop=stop)
    return seen, frames, err


def canvas_keys(g, w, rows):
    """Every canvas pixel of image (g, w, rows) -> (colour-map key, bit): the canvas is the image with
    a 1-pixel ring (the outline's room), (8 w + 2) x (rows + 2), pixel (cx, cl). Inside the graphic's
    bytes the key is the graphics byte ('%04X' % address, shared by every image that draws it); the
    ring has keys of its own per image ('%04X:%dx%d:line,col', col -1 / w = left / right of a line)."""
    out = {}
    for cl in range(rows + 2):
        for cx in range(8 * w + 2):
            r, xx = cl - 1, cx - 1
            if 0 <= r < rows and 0 <= xx < 8 * w:
                out[(cx, cl)] = ('%04X' % ((g + r * w + xx // 8) & 0xFFFF), xx & 7)
            else:
                col = -1 if xx < 0 else w if xx >= 8 * w else xx // 8
                out[(cx, cl)] = ('%04X:%dx%d:%d,%d' % (g, w, rows, r, col), xx & 7)
    return out


def images(prof=None):
    """The images the game draws (whole-RZX capture, profile 'colour_images'): [(g, w, rows)]."""
    out = []
    for s in (prof or load_profile()).get('colour_images', []):
        g, w, r = s.split(':')
        out.append((int(g, 16), int(w), int(r)))
    return out


def build_colours_path_():
    from .recolour import build_colours_path
    return build_colours_path(COLOURS)


def load_colours():
    from . import coloursheet as cs
    return cs.load(build_colours_path_())


def stream_stride(w):
    """Colour-stream bytes per canvas line: 4 per canvas byte the patterns read (min(2 UNC, 5))."""
    return 4 * min(2 * ((8 * w + 2 + 15) // 16), 5)


def colour_tables(get, cmap, imgs):
    """Colour map -> ({page: 8192 bytes} for pages CPG.., {(g, w, rows): {(cx, cl): nibble, 0 =
    transparent}}, info). Per image with any override: a transparent mask (5 bytes a canvas line, as
    the canvas) and a colour stream (stream_stride(w) bytes a line, 2 pixels a byte, 0 = default);
    index at page 28: count, then (g lo, g hi, w, rows, page, address at slot 6). A graphics-byte entry
    whose check byte is not the graphic's byte (or get None) is ignored."""
    pages = {p: bytearray(8192) for p in range(CPG, CPG + NCP)}
    ovr, idx, info = {}, [], collections.Counter()
    pg, off = CPG, CIDX
    used, bad = set(), set()
    for g, w, rows in imgs:
        o = {}
        for (cx, cl), (key, bit) in canvas_keys(g, w, rows).items():
            e = cmap.get(key)
            if not e:
                continue
            if ':' not in key and (get is None or get(int(key, 16)) != e[0]):
                bad.add(key)
                continue
            used.add(key)
            if len(e) > 3 and e[3] & (0x80 >> bit):
                o[(cx, cl)] = 0
            elif e[2][bit]:
                o[(cx, cl)] = e[2][bit]
        if not o:
            continue
        st, nl = stream_stride(w), rows + 2
        n = 5 * nl + st * nl
        if off + n > 8192:
            pg, off = pg + 1, 0
            if pg >= CPG + NCP:
                raise ValueError('colour tables need more than %d pages' % NCP)
        data = bytearray(n)
        for (cx, cl), v in o.items():
            if v == 0:
                data[5 * cl + cx // 8] |= 0x80 >> (cx & 7)
            else:
                data[5 * nl + cl * st + cx // 2] |= v << 4 if not cx & 1 else v
        pages[pg][off:off + n] = data
        idx.append((g, w, rows, pg, 0xC000 + off))
        ovr[(g, w, rows)] = o
        off += n
    if len(idx) * 7 + 1 > CIDX:
        raise ValueError('colour index full')
    p = pages[CPG]
    p[0] = len(idx)
    for i, (g, w, rows, pgn, ad) in enumerate(idx):
        p[1 + 7 * i:8 + 7 * i] = bytes((g & 255, g >> 8, w, rows, pgn, ad & 255, ad >> 8))
    info.update({'images with colours': len(idx), 'map entries used': len(used),
                 'map entries ignored (check byte differs)': len(bad),
                 'map entries for no known image': len(set(cmap) - used - bad)})
    return pages, ovr, info


def colour_identity(peek, prof=None):
    """What a colour map / sheet layout means for this build (docs/COLOURS.md "Identity"): keys =
    graphics byte (%04X) or an image's outline-ring group (G:WxR:line,col), bit = pixel; `inputs` =
    the graphics bytes of every known image, `geometry` = the image list the ring keys and the
    colour tables follow (profile colour_images)."""
    prof = prof or load_profile()
    geo = hashlib.md5(json.dumps(prof.get('colour_images', [])).encode()).hexdigest()
    return {'schema': 1, 'game': RECORD, 'engine': 'cauldron',
            'keys': 'cauldron-canvas-1: %04X graphics byte / G:WxR:line,col image ring, bit = pixel',
            'inputs': colour_inputs_md5(peek, prof)[0], 'geometry': geo}


def colour_inputs_md5(get, prof=None):
    """MD5 + count of the graphics bytes the colour map is keyed by (every known image's bytes)."""
    seen = set()
    for g, w, rows in images(prof):
        seen.update((g + i) & 0xFFFF for i in range(w * rows))
    return hashlib.md5(bytes(get(a) for a in sorted(seen))).hexdigest(), len(seen)


# nexclash/recolour.py: `python nexclash.py recolour Cauldron..._sprites.nex PAINTED.png` (seconds, no
# rebuild): only the colour banks change; the game never reads them (pages 28-35, slot 6 inside upload).
NOTE = ('Cauldron colour map (docs/COLOURS.md): key = graphics byte (hex address; check = its value) or '
        'an image ring pixel group (graphic:WxR:line,col); 8 nibbles, 0 = default (cell ink / black outline / '
        'transparent paper); optional 4th = transparent mask')
RECOLOUR = {'game': 'cauldron_v11', 'output': 'sprites', 'colours': 'docs/profiles/cauldron_colours.json',
            'clear': True, 'note': NOTE}

# ---- 1.4 colours (record rework v14: NEXCLASH_REWORK=cauldron_v14 with --altrom-fill whole) ----------------------
# Enhanced: the owner's 27 November painting (pilot runs/colour-round-20261127/cauldron, read back from its sheet).
# Default: each figure kind in a colour of its own, never the cell's ink (owner 2026-11-30). Kinds Cauldron II shares
# (nexclash/cauldron_2.KINDS, source 'cauldron') take Cauldron II's approved colours: the painting per pixel, its
# unpainted pixels the image's v1.1 ink (cache_inks), as Cauldron II carried them; every other kind one colour, the
# painting's main colour over all its images (unpainted pixels counted in their v1.1 ink). The outline stays black.
REWORK_V14 = 'cauldron_v14'
V14_COLOURS = os.path.join(_HERE, '..', 'docs', 'profiles', 'cauldron_v14_colours.json')
V14_ENHANCED = os.path.join(_HERE, '..', 'docs', 'profiles', 'cauldron_v14_enhanced_colours.json')
SHARED = 'Cauldron II'
KINDS = [   # (kind, graphics of its images, SHARED or None); the painting sheet's order
    ('green bar', [0xA5D2], None), ('magenta bar', [0xA5EA], None),
    ('ribcage', [0xAA46, 0xAA8E, 0xAAD6, 0xAB1E], None), ('rat', [0xAB66], None), ('frog', [0xABF6], None),
    ('berry', [0xAC86], None), ('key', [0xACCE], None), ('mandrake', [0xAD16], None), ('leaf', [0xAD5E], None),
    ('crossbones', [0xADA6, 0xADEE, 0xAE36, 0xAE7E], None), ('skull', [0xAEC6, 0xAF0E, 0xAF56, 0xAF9E], None),
    ('broom', [0xAFE6], SHARED), ('newt', [0xB02E], None), ('potion', [0xB076], None), ('chest', [0xB0BE], None),
    ('witch', [0xC670, 0xC6B8, 0xC700, 0xC748, 0xC792, 0xC7DA, 0xC822, 0xC86A, 0xC8B2, 0xC8FA, 0xC942, 0xC98A,
               0xD368, 0xD3B0, 0xD3F8, 0xD440, 0xD488, 0xD4D0, 0xD518, 0xD560], None),
    ('door', [0xCC4C, 0xCCCC, 0xCD4C, 0xCDCC], None),
    ('sparkle', [0xCED4, 0xCEF4, 0xCF14, 0xCF34], SHARED), ('snake', [0xCF54, 0xCF74, 0xCF94, 0xCFB4], None),
    ('red claw', [0xCFD4, 0xCFF4, 0xD014, 0xD034], None), ('pumpkin', [0xD05C, 0xD08C, 0xD0BC, 0xD0EC], SHARED),
    ('gate', [0xD11C, 0xD14C, 0xD17C, 0xD1AC], None), ('bat', [0xD1E2, 0xD212, 0xD242, 0xD272], SHARED),
    ('bird', [0xD2A2, 0xD2D2, 0xD302, 0xD332], None), ('ghost', [0xD5A8, 0xD5F0, 0xD638, 0xD680], SHARED),
    ('star burst', [0xD6C8, 0xD758, 0xD7A0], SHARED), ('big pumpkin', [0xD7E8, 0xD830, 0xD878, 0xD8C0], None),
    ('chimney smoke', [0xEAC4, 0xEAF4, 0xEB24, 0xEB54, 0xEB84], None)]
V14_NOTE = ('Cauldron 1.4 default colour map (docs/COLOURS.md keys): each figure kind its own colour '
            '(nexclash/cauldron_v11.KINDS, kinds_map), never the cell\'s ink: the kinds Cauldron II shares as the 27 '
            'November painting per pixel (unpainted pixels the image\'s v1.1 ink), every other kind the painting\'s '
            'main colour; the outline black')


def kinds_map(get, painted, prof=None):
    """The 1.4 default map from the painting (colour_tables keys) -> (map, {kind: colour or 'per pixel'}). Every ink
    pixel of every image gets a colour; none is left to the draw's ink. Refuses an image in no kind, a kind with no
    pixel, and a graphics byte two kinds would colour differently."""
    prof = prof or load_profile()
    inks = prof.get('cache_inks', {})
    dims = {g: (w, rows) for g, w, rows in images(prof)}
    known = {g for _, gs, _ in KINDS for g in gs}
    stray = [g for g, (w, rows) in dims.items() if g not in known and any(get(g + i) for i in range(w * rows))]
    if stray:
        raise ValueError('images in no kind: %s' % ', '.join('%04X' % g for g in stray))
    out, said = {}, {}
    for kind, gs, shared in KINDS:
        px = []                                   # (key, bit, the painting's colour or None, the image's v1.1 ink)
        for g in gs:
            w, rows = dims[g]
            ink = stored_ink(inks.get('%04X:%d:%d' % (g, w, rows)))
            pix = set((x + 1, y + 1) for x, y in image_pixels(bytes(get(g + i) for i in range(w * rows)), w, rows, 0, 0))
            for (cx, cl), (key, bit) in canvas_keys(g, w, rows).items():
                if (cx, cl) in pix:
                    e = painted.get(key)
                    v = e[2][bit] if e and e[0] == get(int(key, 16)) and not (len(e) > 3 and e[3] & (0x80 >> bit)) else 0
                    px.append((key, bit, v or None, ink))
        if not px:
            raise ValueError('kind %s draws no pixel' % kind)
        main = collections.Counter(v or ink for _, _, v, ink in px).most_common(1)[0][0]
        said[kind] = 'per pixel' if shared else main
        for key, bit, v, ink in px:
            c = (v or ink) if shared else main
            e = out.setdefault(key, [get(int(key, 16)), 'g', [0] * 8])
            if e[2][bit] not in (0, c):
                raise ValueError('graphics byte %s bit %d: two kinds colour it %d and %d' % (key, bit, e[2][bit], c))
            e[2][bit] = c
    return out, said


def recolour(nex, cmap):
    """Built Cauldron sprite .nex bytes + colour map -> (new .nex bytes, info). Refuses a .nex that is
    not this engine's build of the expected snapshot (patch sites, hook code, page 26 / 27, graphics). Rewrites the
    colour pages and the image cache (1.4: the map is baked there); a loading build's bank 5 screen area is read
    from its stub bank's copy (loading_nex)."""
    from .recolour import nex_offsets
    d = bytearray(nex)
    off = nex_offsets(d)
    need = set(COLOUR_BANKS) | set(CACHE_BANKS) | {5, 2, 0, 12, PG_BANK}
    if not need <= set(off):
        raise ValueError('not a Cauldron sprite build: banks %s missing' % sorted(need - set(off)))
    bank = lambda b: bytes(d[off[b]:off[b] + 16384])
    b5 = bank(5)
    if d[139] == LOAD_BANK and LOAD_BANK in off:        # the loading build: bank 5's screen area holds the picture
        b5 = bank(LOAD_BANK)[0x200:0x200 + 6912] + b5[6912:]
    ram = b5 + bank(2) + bank(0)
    peek = lambda a: ram[a - 0x4000] if a >= 0x4000 else 0
    prof = load_profile()
    want = prof.get('colour_inputs', {})
    got = colour_inputs_md5(peek, prof)
    if [want.get('md5'), want.get('bytes')] != list(got):
        raise ValueError('game graphics differ from the expected snapshot (%s / %d bytes, expected %s)'
                         % (got[0], got[1], want))
    p0 = CauldronPatch(prof, colours={})
    for a, old, new in p0.sites:
        if bytes(peek(a + k) for k in range(len(new))) != new:
            raise ValueError('patch site 0x%04X does not hold this build\'s hook jump' % a)
    if bank(12) != p0.extra_banks[12]:
        raise ValueError('alt ROM image / hook code differs from this version\'s (rebuild with nexclash.py auto)')
    if bank(PG_BANK) != page26(p0.p26) + page27(ram[0x1800:0x1B00], p0.p27):
        raise ValueError('page 26 / 27 differ from this version\'s (rebuild with nexclash.py auto)')
    p = CauldronPatch(prof, colours=cmap)
    p.prepare(peek)
    changed = []
    for b in COLOUR_BANKS + CACHE_BANKS:
        if bank(b) != p.extra_banks[b]:
            changed.append(b)
        d[off[b]:off[b] + 16384] = p.extra_banks[b]
    info = {'banks changed': changed}
    info.update({k: v for k, v in p.cinfo.items() if v})
    return bytes(d), info


def image_part(get, g, w, rows, ink):
    """The coloursheet part of image (g, w, rows) drawn in ink: every canvas pixel, ink code 1
    (default ink), outline code 2 (default OUTLINE), paper code 0."""
    gb = bytes(get((g + i) & 0xFFFF) for i in range(rows * w))
    pix = set((x + 1, y + 1) for x, y in image_pixels(gb, w, rows, 0, 0))
    ol = outline(pix)
    px, ent = [], {}
    for (cx, cl), (key, bit) in sorted(canvas_keys(g, w, rows).items(), key=lambda t: (t[0][1], t[0][0])):
        code, dflt = (1, ink) if (cx, cl) in pix else (2, OUTLINE) if (cx, cl) in ol else (0, 0)
        px.append((cx, cl, key, bit, code, dflt))
        ent[key] = [get(int(key, 16)) if ':' not in key else 0, 'g' if ':' not in key else 'o']
    return {'id': '%04X:%dx%d' % (g, w, rows), 'size': 1, 'w': 8 * w + 2, 'h': rows + 2, 'x': 0, 'y': 0,
            'mir': 0, 'pixels': px, 'entries': ent}


def sheets(rzx_path, out_dir, prefix='cauldron', colours=None, stop=None, get=None, say=print):
    """The colour sheets: <prefix>_PAINTING_SPRITES.png (the fewest whole figures showing every
    canvas pixel) + _REFERENCE_ALL_SPRITES.png (every image), each with its _layout.json."""
    from . import coloursheet as cs
    seen, frames, err = capture(rzx_path, stop)
    if err:
        say('capture   : stopped at frame %d: %s' % (frames, err))
    if get is None:
        mem = _start_mem(rzx_path)
        get = lambda a: mem[a & 0xFFFF]
    comps = []
    for (g, w, rows), e in sorted(seen.items(), key=lambda t: t[1]['frame']):
        ink = e['inks'].most_common(1)[0][0]
        p = image_part(get, g, w, rows, ink)
        if not any(q[4] for q in p['pixels']):
            say('            image %s draws no pixel: not on the sheets' % p['id'])
            continue
        p.update(dx=0, dy=0, dmir=0, vmir=0, group=0)
        comps.append({'count': e['count'], 'group': 0, 'parts': [p]})
    cmap = colours if colours is not None else load_colours()
    rgb = cs.palette_rgb(PALETTE)
    pre = os.path.join(out_dir, prefix)
    ident = colour_identity(get)
    n1 = cs.write(cs.choose(comps, {}), pre + '_PAINTING_SPRITES.png', pre + '_PAINTING_SPRITES_layout.json',
                  rgb, colours=cmap, paint_clear=True, identity=ident)
    n2 = cs.write(comps, pre + '_REFERENCE_ALL_SPRITES.png', pre + '_REFERENCE_ALL_SPRITES_layout.json',
                  rgb, colours=cmap, paint_clear=True, identity=ident)
    say('Sheets    : %d images seen in %d frames; painting sheet %d figures, reference %d' % (
        len(seen), frames, n1, n2))
    return seen


def _start_mem(rzx_path):
    """64K memory of the build input (the RZX's embedded snapshot)."""
    import tempfile
    from skoolkit.snapshot import get_snapshot
    with tempfile.TemporaryDirectory() as td:
        return bytearray(get_snapshot(start_state(rzx_path, os.path.join(td, 's.z80'))))


INK_RULE = ('type 2 colour ignores INK 9', 'type 0 colour from the scenery cell (Dean\'s rule, v1.0)')


def v14_builds(src, say):
    """1.4 (NEXCLASH_REWORK=cauldron_v14) -> ([(label, suffix, patch)] for the default and the Enhanced build, ok): ok =
    the committed default map is kinds_map(the Enhanced map) (`python -m nexclash.cauldron_v11 v14` writes both)."""
    from skoolkit.snapshot import get_snapshot
    from . import coloursheet as cs
    from .recolour import build_colours_path
    mem = get_snapshot(src)
    get = lambda a: mem[a & 0xFFFF]
    enh, dmap = cs.load(V14_ENHANCED), cs.load(build_colours_path(V14_COLOURS))
    same = os.environ.get('NEXCLASH_COLOURS') or kinds_map(get, enh)[0] == dmap
    say('Rework    : 1.4 colours (NEXCLASH_REWORK=%s): default %s, %d entries, each figure kind its own colour, '
        'never the cell\'s ink; Enhanced %s, %d entries, the 27 November painting; the default is kinds_map(Enhanced) '
        '-> %s' % (REWORK_V14, os.path.basename(V14_COLOURS), len(dmap), os.path.basename(V14_ENHANCED), len(enh),
                   'OK' if same else 'DIFFERS (python -m nexclash.cauldron_v11 v14)'))
    return [('Sprites', '_sprites', CauldronPatch(colours=dmap)), ('Enhanced', '_enhanced', CauldronPatch(colours=enh))], \
        bool(same)


def v14_recolour_check(src, builds, made):
    """recolour turns each 1.4 build (and its loading build) into the other byte for byte, and into the build with no map
    (1.3's colours). -> problems."""
    from . import z80tonex as zt
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, 'n.nex')
        zt.convert(src, p, None, True, quiet=True, patch=CauldronPatch(colours={}))
        none = open(p, 'rb').read()
    nd = {label: [open(f, 'rb').read() for f in made[label]] for label, _, _ in builds}
    bad = []
    for la, _, pa in builds:
        for lb, _, pb in builds:
            for i, d in enumerate(nd[la]):
                if la != lb and recolour(d, pb.colours)[0] != nd[lb][i]:
                    bad.append('%s -> %s (%d)' % (la, lb, i))
        if recolour(nd[la][0], {})[0] != none:
            bad.append('%s -> no map' % la)
    return bad


def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    from .nextboot import check
    say('Game      : %s' % name)
    say('Engine    : cauldron_v11 (Cauldron v1.1: Dean\'s cauldron, a type 0 image in its own colour; every XOR-plotted image -> sprites; overlay, plotter + screen-writer hooks)')
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    rzxs = list(a.rzx or [])
    if not rzxs:
        say('Result    : FAILED (the build input is the snapshot inside cauldron.rzx: give --rzx)')
        return False
    src = start_state(rzxs[0], os.path.join(out, name + '_rzx_start.z80'))
    say('Input     : %s -> %s (MD5 %s; the delivered %s is a different build, Q0)' % (
        os.path.basename(rzxs[0]), os.path.basename(src), RZX_Z80_MD5, os.path.basename(z80)))
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(src, plain, TAIL_ADDR, True, quiet=True, keep_printer_buffer=True)
    bad = check(plain, src, None, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('Plain     : %s  %s  boot %s  (tail 0x%04X; printer buffer put back)' % (
        os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200], TAIL_ADDR))
    builds, ok = v14_builds(src, say) if os.environ.get('NEXCLASH_REWORK') == REWORK_V14 else (
        [('Sprites', '_sprites', CauldronPatch())], True)
    patch = builds[0][2]
    cpath = build_colours_path_()
    if len(builds) == 1:
        say('Colours   : %s' % ('%d colour-map entries (%s)' % (len(patch.colours), os.path.basename(cpath))
                                if patch.colours else 'no colour map: default colours (cell ink, black outline)'))
    scr = loading_screen(z80)
    if scr is None:
        say('Loading   : no %s beside the snapshot: builds without the loading screen' % LOAD_SCREEN)
    made = {}
    for label, suffix, pt in builds:
        spr = os.path.join(out, name + suffix + '.nex')
        conv = zt.convert(src, spr, None, True, quiet=True, patch=pt)
        bad2 = check(spr, src, pt, (conv[1], conv[1] + len(conv[2])), nexload=True)
        # the Next copies NextZXOS's ROM3, not Sinclair's: boot again with a ROM3 that differs in every
        # byte; slots 0/1 must still show exactly the image the verify runs on (BRIEFING C2 #5)
        bad2 += ['foreign ROM3: %s' % x for x in rom3_independent(spr, src, pt, conv)]
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(spr), md5(spr),
                                        'OK (also with a foreign ROM3)' if not bad2 else
                                        'MISMATCH %s' % str(bad2[:3])[:200]))
        if pt.colours:
            say('            %s' % ', '.join('%s %d' % kv for kv in sorted(pt.cinfo.items())))
        ok = ok and not bad and not bad2
        made[label] = [spr]
        if scr is not None:
            n, lb = loading_nex(open(spr, 'rb').read(), scr)
            lp = os.path.join(out, name + suffix + '_loading.nex')
            open(lp, 'wb').write(n)
            made[label].append(lp)
            ok = ok and not lb
            say('Loading   : %s  %s  (%s MD5 %s in the file and bank 5, stub bank %d; %s)' % (
                os.path.basename(lp), hashlib.md5(n).hexdigest(), LOAD_SCREEN, LOAD_MD5[:8], LOAD_BANK,
                'the rest as built' if not lb else 'PROBLEM %s' % lb))
    if len(builds) > 1:
        rb = v14_recolour_check(src, builds, made)
        ok = ok and not rb
        say('Recolour  : the builds recoloured into each other and to the empty map (1.3) byte for byte, loading builds '
            'too -> %s' % ('PASS' if not rb else 'FAIL %s' % rb))
    json.dump(DECISIONS, open(os.path.join(out, name + '_decisions.json'), 'w'))
    if getattr(a, 'decisions', None):
        say('Result    : %s (rebuild from stored decisions, no verification)' % ('PASSED' if ok else 'FAILED'))
        return ok
    states = {}
    for label, suffix, pt in builds:
        states[label] = []
        for r in rzxs:
            c, ex, st = verify(pt, r, stop=getattr(a, 'quick', None), collect=3,
                               progress=lambda f, c_: say('            ... frame %d, plots %d' % (
                                   f, c_['draw'] + c_['erase'] + c_['plot, no sprite'])) if f % 5000 == 0 else None)
            states[label] += st
            fails = {k: v for k, v in c.items() if k.endswith('!')}
            ok = ok and not fails
            say('Verify    : %s%s  %d frames, plots %d (draw %d, erase %d, no sprite %d), touches: PR-ALL %d, tile %d, '
                'scroll %d / %d, clear %d, CL-LINE %d, CL-SCROLL %d; %d sprite pixels, %d table bytes, %d transient '
                'checks, %d plot screen bytes, %d interrupt-safety points, max %d live keys / %d entries -> %s' % (
                    os.path.basename(r), '' if len(builds) == 1 else ' (%s)' % label, c['frames'],
                    c['draw'] + c['erase'] + c['plot, no sprite'], c['draw'],
                    c['erase'], c['plot, no sprite'], c['char'], c['tile'], c['scl'], c['scr'], c['clr'], c['cll'],
                    c['csc'], c['sprite pixels compared'], c['table bytes compared'], c['transient checks'],
                    c['plot screen bytes compared'], c['interrupt-safety points'], c['max live keys'],
                    c['max table entries'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
            say('Attributes: PEEK %d, PO-ATTR %d, save %d, restore %d, box %d, room fill %d, room cell %d / %d, '
                'scroll %d / %d; %d shadow + ULA bytes compared, no unhooked attribute access (Q8)' % (
                    c['peek'], c['poa'], c['save'], c['rest'], c['box'], c['rfil'], c['tatt'], c['tard'],
                    c['sal'], c['sar'], c['attribute bytes compared']))
            for k, v in ex.items():
                say('            %s: %s' % (k, str(v)[:300]))
            say('Colour    : rule = first cell ink at the plot exit %d, differs %d (informative)' % (
                c['colour: rule = first cell ink at the plot exit'], c['colour: rule != first cell ink at the plot exit']))
            say('Speed     : hook cost per game frame (69888 T): mean %d T, max %d T (28 MHz parts as T / 8)' % (
                c['speed: hook T per game frame, mean'], c['speed: hook T per game frame, max']))
    for n_, (label, suffix, pt) in enumerate(builds):
        if not states[label]:
            continue
        negs = negative_patches(pt)
        skip = list(INK_RULE) if len(builds) > 1 and pt.colours else []
        for k in skip:
            del negs[k]
        u = unit_tests(pt, states[label], negs, colour=n_ == 0)
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = ok and not uf
        say('Unit      : %s%s -> %s' % ('' if len(builds) == 1 else '(%s) ' % label, ', '.join(
            '%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), 'PASS' if not uf else 'FAIL'))
        for k, v in u.items():
            if k.startswith('  '):
                say('          %s' % k.strip())
        for k in skip:
            say('          negative control %s: not run on a painted build (the captured draws\' images are painted, so '
                'the cell ink it breaks is not shown); the same hook code is caught on the 1.3 build (rework v11), '
                'and the replay checks every draw\'s colours against the model' % k)
    if states[builds[0][0]]:
        sts = states[builds[0][0]]
        cm, rows = clock_matrix(patch, sts)
        cn, _ = clock_matrix(_neg(patch, 'f53aa384ed9207', 'f5af0000ed9207', 'forced 3.5 MHz exit', 'p27'), sts)
        bad = {k: v for k, v in cm.items() if k.endswith('!')}
        caught = sum(v for k, v in cn.items() if k.endswith('!'))
        sites = sorted({r['site'] for r in rows})
        ok = ok and not bad and caught > 0
        say('Clocks    : every-site matrix, %d hook sites x 4 incoming clocks = %d cases: exit speed = the incoming one, '
            'result the same at every clock -> %s; negative "forced 3.5 MHz exit" (the plot hook) caught at %d cases -> %s'
            % (len(sites), cm['cases'], 'PASS' if not bad else 'FAIL %s' % bad, caught, 'DETECTED' if caught else 'NOT DETECTED!'))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog='python -m nexclash.cauldron')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('extract', help='cauldron.rzx -> its embedded snapshot (the build input)')
    p.add_argument('rzx')
    p.add_argument('-o', '--out', required=True)
    p = sub.add_parser('sheet', help='cauldron.rzx -> the colour sheets (docs/COLOURS.md), in the colours the build draws')
    p.add_argument('rzx')
    p.add_argument('-o', '--out', default='.')
    p.add_argument('--stop', type=int)
    p = sub.add_parser('v14', help='cauldron.rzx + the painted sheet -> the 1.4 maps: Enhanced (the painting read back '
                                   'onto the empty map) and the default (kinds_map)')
    p.add_argument('rzx')
    p.add_argument('painted', help='the painted cauldron_PAINTING_SPRITES.png, its _layout.json beside it')
    p.add_argument('--enhanced', default=V14_ENHANCED)
    p.add_argument('--default', default=V14_COLOURS)
    a = ap.parse_args(argv)
    if a.cmd == 'extract':
        print(start_state(a.rzx, a.out))
    elif a.cmd == 'sheet':
        sheets(a.rzx, a.out, stop=a.stop)
    elif a.cmd == 'v14':
        v14_maps(a.rzx, a.painted, a.enhanced, a.default)


def v14_maps(rzx, painted, enhanced, default, say=print):
    """The 1.4 maps (see KINDS): the painting read back as recolour reads it, merged onto the empty map; then
    kinds_map. The sheet must belong to this game's images (colour_identity)."""
    import re
    from . import coloursheet as cs
    mem = _start_mem(rzx)
    get = lambda a: mem[a & 0xFFFF]
    lay = re.sub(r'(_painted)?\.png$', '', painted) + '_layout.json'
    if cs.load_layout(lay).get('identity') != colour_identity(get):
        raise ValueError('%s is not a sheet of this build (colour_identity differs)' % lay)
    base, chg, meta, conf, rep = cs.changes(painted, lay, clear=True)
    if conf:
        raise ValueError('%d pixels painted two ways on the sheet' % len(conf))
    enh, mconf = cs.merge(base, chg, meta, {})
    if mconf:
        raise ValueError('%d merge conflicts' % len(mconf))
    cs.save(enh, enhanced, NOTE + '. Cauldron 1.4 Enhanced: the owner\'s painting of 2026-11-27 (colour round, pilot '
            'runs/colour-round-20261127/cauldron), read back from its sheet')
    dmap, said = kinds_map(get, enh)
    cs.save(dmap, default, V14_NOTE)
    say('Enhanced  : %d entries -> %s' % (len(enh), enhanced))
    say('Default   : %d entries -> %s; %s' % (len(dmap), default, ', '.join('%s %s' % kv for kv in said.items())))
    return enh, dmap, said


if __name__ == '__main__':
    main()
