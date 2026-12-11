"""Fairlight II - A Trail of Darkness (The Edge, 1986; 128K release) engine 'fairlight_2'. Additive module: reachable
only through is_fairlight_2().

The same author's engine as Fairlight 1 (nexclash/fairlight.py), relocated: one attribute a room, monochrome figures
drawn by one masked composer. This engine shows the objects with a behaviour as hardware sprites in front of the
unchanged screen. asm/fairlight_2_hooks.asm says how; games/fairlight_2.md "## Design" says why.

Game facts (probes in ~/nxc-intake/fairlight_2/probes, games/fairlight_2.md ## Facts):
  composer 0x8E1E (bank 2), entered only from the region pass (0x8A98, HL = the record that owns the region; its
  callers 0x8304, 0x80B3, 0x858F); per screen byte screen = (screen AND d8) OR (image / background under d9, da, db),
  tables 0xB900-0xBCFF indexed by C; it clips to the play window (left: 0x8F48, right: 0x8F66); the row ends at
  0x8FA1 (POP HL / INC C / INC H); the in-room loop 0x7BF2 (a machine call of the script, 0x70BF) runs the object
  loop at 0x8A4E once an update; the room build copies the back buffer to the screen through 0x6A2F.
  Snapshots (the RZXs' own): 128K, 7FFD 0x10 (ROM 1, bank 0 at 0xC000), IM 2 (I = 0xBE), DI, PC 0xBF01.
"""
import copy
import hashlib
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

from . import hooklib
from .detectors import fairlight_2__read as _read, fairlight_2_load_profile as load_profile

PUBLISHER = 'The Edge, 1986'
TITLE = 'Fairlight II'
CMP = tuple(hooklib.CMP_R)              # every register, R included (the game reads R: 0x7E9D)
ROM_ORG = 0x386E                        # the hook entries: the 48K ROM's spare bytes (0x386E-0x3CFF)
ROM_END = 0x3D00
LO_ORG = 0x0400                         # the sprite code in the alt ROM's low half (probes/rom_use.py: free 03F8-22AF)
ALT_PAGE = 24                           # 8K page: the alt ROM image of 0x2000-0x3FFF (bank 12; page 25 = 0x0000-0x1FFF)
ROOM_ATTR = 0x5990                      # the play window's attribute (one a room: probes/winattr.py)
DATA_PAGE = 38                          # asm DATA_PAGE: at slot 4 while a hook runs (bank 19, lower half)
# the data page's layout at 0x8000 (asm: OWN, DIRTY, ...; checked against the profile's symbols)
OWN, DIRTY, CELLSPR, FREE = 0x8000, 0x9800, 0x98C0, 0x9980
TICK, V_MAPPED, V_NFREE, V_NPEND, V_ATTR = 0x99C0, 0x99C1, 0x99C2, 0x99C3, 0x99C4
NSPR, NCELLS, NPEND = 64, 192, 80
MENU_PAGE, BACKUP_PAGE, HOME_ART, OPTIONS_ART = 39, 36, 0x9000, 0x9800     # the in-game menu (asm: the same names)
MENU_ORG = 0x8000
# the composer (bank 2) and its switches
TAB = 0xB9                              # d8 at 0xB900, d9 0xBA00, da 0xBB00, db 0xBC00
ROW_N, LCLIP, RCLIP = 0x7BE3, 0x7BC3, 0x7BC2
JR_DA, JR_LCLIP, JR_LAST, JR_DAL = 0x8F37, 0x8F49, 0x8F67, 0x8F84
# the trainers, each (name, address, the trainer's value, the game's): no archive POKE list could be read (World of
# Spectrum's and Spectrum Computing's pages refuse automated reads), so each is at its routine's place in this release,
# found by Fairlight 1's trainers' own instructions (games/fairlight_2.md "Decisions") and seen running in the recordings
TRAINERS = (('Infinite energy', 0x7CEA, 0x00, 0x93),     # SUB E -> NOP: a hit takes no energy (0x7CDF / 0x7CE3)
            ('No weight limit', 0x807B, 0x18, 0x38),     # CP (IY+0x13) / JR C -> JR: never too heavy
            ('No locked doors', 0x835B, 0x18, 0x28))     # CP (IX+0x13) / JR Z -> JR: every locked door opens
MENU_TEXT = ('FAIRLIGHT II', 'GAME PAUSED', 'ENTER   RESUME', '2       OPTIONS', 'OPTIONS',
             ('3 INFINITE ENERGY', '4 NO WEIGHT LIMIT', '5 NO LOCKED DOORS'), '1  BACK', 'ENTER  RESUME')
RGB332 = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)


def data_page():
    """The data page as the build loads it: the plane and the marks clear, no cell with a sprite, the whole pool free,
    no palette set yet (V_ATTR 0xFF)."""
    d = bytearray(8192)
    d[CELLSPR - 0x8000:CELLSPR - 0x8000 + NCELLS] = b'\xff' * NCELLS
    d[FREE - 0x8000:FREE - 0x8000 + NSPR] = bytes(range(NSPR))
    d[V_NFREE - 0x8000] = NSPR
    d[V_ATTR - 0x8000] = 0xFF
    return bytes(d)


def menu_page(block):
    """The menu page: its code (the profile's menu block) at 0x8000 and the two pictures at HOME_ART / OPTIONS_ART."""
    from . import pausemenu
    (hp, _h), (op, _o) = pausemenu.pictures(*MENU_TEXT)
    if 0x8000 + len(block) > HOME_ART or HOME_ART + len(hp) > OPTIONS_ART or OPTIONS_ART + len(op) > 0x9F00:
        raise ValueError('the menu page overflows: code %d, pictures %d and %d bytes' % (len(block), len(hp), len(op)))
    page = bytearray(8192)
    page[0:len(block)] = block
    page[HOME_ART - 0x8000:HOME_ART - 0x8000 + len(hp)] = hp
    page[OPTIONS_ART - 0x8000:OPTIONS_ART - 0x8000 + len(op)] = op
    return bytes(page)


def palette_for(attr):
    """Sprite palette entries 1 (paper) and 2 (ink) for a room attribute, as RGB332 (FLASH ignored)."""
    bright = 8 if attr & 0x40 else 0
    return RGB332[(attr >> 3 & 7) + bright], RGB332[(attr & 7) + bright]


# ---------------------------------------------------------------------------------------------- Enhanced colours
# FairlightIIPatch(enhanced=True), asm/fairlight_2_enh_hooks.asm: the figures as 8-bit sprites in the series' painted
# colours: the Fairlight series paint library's export (<folder>/palette.txt and <folder>/F2/<ADDR>[_b<bank>].png, one
# a graphic of GRAPHICS, 1x, transparent outside the painting), folder from $NXC_F2_PAINT (game art: never in the repo).
CT_PAGE, NCT, SC_PAGE, NSC = 40, 24, 64, 6      # asm: the colour table (3 regions x 8 pages), the colour plane (6)
PAL_FIRST, CB, CW_MAX = 3, 0x9C00, 32
MIRROR, JR_SHIFT, ROW_START = 0x7C82, 0x8F1A, 0x8F14
MID_ORG, MID_END = 0x2300, 0x3860               # the colour code: the alt ROM image's slot-1 half (asm mid block)
PAINT_ENV = 'NXC_F2_PAINT'


def region_of(a, page6):
    """The colour table's region for a source address: 0 = 0x8000-0x9FFF (bank 2); 1 / 2 = 0xE000-0xFFFF with bank 0 /
    bank 1 at 0xC000 (MMU slot 6 page 0 / 2); None elsewhere (no colour)."""
    if 0x8000 <= a < 0xA000:
        return 0
    if 0xE000 <= a <= 0xFFFF and page6 in (0, 2):
        return 1 + page6 // 2
    return None


def ct_at(region, a):
    """A source byte's first colour in the flat table: page CT_PAGE + region * 8 + (a >> 10 & 7), offset (a & 0x3FF) * 8."""
    return region * 0x10000 + (a & 0x1FFF) * 8


def graphic_region(addr, bank):
    return 0 if addr < 0xC000 else 1 + bank


_REV8 = bytes(int('{:08b}'.format(v)[::-1], 2) for v in range(256))


def mirror_bytes(data, bw):
    """A graphic's bytes (picture rows then mask rows, bw bytes a row) as the game's mirror (0x7C82) leaves them."""
    out = bytearray()
    for y in range(len(data) // bw):
        out += bytes(_REV8[b] for b in reversed(data[y * bw:y * bw + bw]))
    return bytes(out)


def _sizes():
    return {(a, b): (w, h) for a, b, w, h, _ in GRAPHICS}


def painted(folder):
    """The library export -> ({(addr, bank): {(x, y): RGB333}}, palette (RGB333, palette.txt's order), report)."""
    from PIL import Image
    folder = Path(folder)
    lv = lambda v: (v * 7 + 127) // 255
    pal = []
    for line in (folder / 'palette.txt').read_text().split():
        pal.append(lv(int(line[0:2], 16)) << 6 | lv(int(line[2:4], 16)) << 3 | lv(int(line[4:6], 16)))
    if len(set(pal)) != len(pal) or len(pal) > 256 - PAL_FIRST:
        raise ValueError('%s: %d colours, %d distinct: the sprite palette holds %d from entry %d'
                         % (folder / 'palette.txt', len(pal), len(set(pal)), 256 - PAL_FIRST, PAL_FIRST))
    known = set(pal)
    out, rep = {}, Counter()
    for (addr, bank), (w, h) in sorted(_sizes().items()):
        f = folder / 'F2' / ('%04X' % addr + ('_b%d' % bank if addr >= 0xC000 else '') + '.png')
        if not f.exists():
            rep['graphics with no painting'] += 1
            continue
        im = Image.open(f).convert('RGBA')
        if im.size != (w, h):
            raise ValueError('%s is %d x %d, the graphic %d x %d' % (f.name, im.size[0], im.size[1], w, h))
        px = im.load()
        g = {}
        for y in range(h):
            for x in range(w):
                r, gg, b, al = px[x, y]
                if al < 128:
                    continue
                c = lv(r) << 6 | lv(gg) << 3 | lv(b)
                if c not in known:
                    raise ValueError('%s (%d, %d): a colour not in palette.txt' % (f.name, x, y))
                g[(x, y)] = c
        out[(addr, bank)] = g
        rep['graphics painted'] += 1
    return out, pal, rep


def _nearest(g, x, y):
    for d in range(1, 64):
        for xx, yy in ((x - d, y), (x + d, y), (x, y - d), (x, y + d), (x - d, y - d), (x + d, y - d), (x - d, y + d),
                       (x + d, y + d)):
            c = g.get((xx, yy))
            if c is not None:
                return c
    return None


def colour_table(ref, paint, pal, mirrored=(), skip=()):
    """-> (the flat colour table, NCT pages, report). Each painted graphic's opaque pixels (mask bit 0 in ref, the
    bytes its painting was made from) get their colour's palette entry (PAL_FIRST + its place in pal); an opaque pixel
    the painting left blank the nearest painted pixel's; a graphic in `mirrored` (its bytes the game's mirror of ref) at
    the mirrored places; one in `skip` none. Every other entry 0 (the pixel shows 1 paper / 2 ink)."""
    idx = {c: PAL_FIRST + i for i, c in enumerate(pal)}
    t = bytearray(NCT * 0x2000)
    rep = Counter()
    sizes = _sizes()
    for key, g in sorted(paint.items()):
        if key in skip:
            continue
        addr, bank = key
        w, h = sizes[key]
        bw = w // 8
        n = bw * h
        data = ref[key]
        region = graphic_region(addr, bank)
        flip = key in mirrored
        for y in range(h):
            for x in range(w):
                if data[n + y * bw + x // 8] >> (7 - x % 8) & 1:
                    if (x, y) in g:
                        rep['painted pixels outside the mask (dropped)'] += 1
                    continue
                c = g.get((x, y))
                if c is None:
                    c = _nearest(g, x, y)
                    rep['holes filled from a neighbour'] += 1
                    if c is None:
                        continue
                xx = w - 1 - x if flip else x
                t[ct_at(region, addr + y * bw + xx // 8) + xx % 8] = idx[c]
                rep['coloured pixels'] += 1
    return t, rep


def graphic_bytes(key, bank_bytes):
    """A graphic's picture and mask bytes as a 128K memory holds them (bank_bytes(b) -> its 16K)."""
    addr, bank = key
    w, h = _sizes()[key]
    n = 2 * (w // 8) * h
    b, off = (2, addr - 0x8000) if addr < 0xC000 else (bank, addr - 0xC000)
    return bytes(bank_bytes(b)[off:off + n])


def table_now(patch, bank_bytes):
    """The colour table as the hooks hold it for this memory (a recording or chunk starts after figures have turned:
    their graphics are mirrored in place, and the table with them): -> (table, {(region, address): byte} the painted
    graphics' bytes the table describes, report)."""
    rep = Counter()
    mirrored, skip, gb = set(), set(), {}
    for key in patch.paint:
        cur, ref = graphic_bytes(key, bank_bytes), patch.ref[key]
        bw = _sizes()[key][0] // 8
        if cur == ref:
            pass
        elif cur == mirror_bytes(ref, bw):
            mirrored.add(key)
            rep['graphics mirrored'] += 1
        else:
            skip.add(key)
            rep['graphics neither as painted nor mirrored (no colour)'] += 1
            continue
        region = graphic_region(*key)
        for i, v in enumerate(cur):
            gb[(region, key[0] + i)] = v
    t, r = colour_table(patch.ref, patch.paint, patch.pal, mirrored, skip)
    return t, gb, rep


def mirror_model(table, gb, hl, c, rows, passes, page6):
    """The game's mirror (0x7C82: passes x rows rows of c bytes from hl, each row's bytes reversed and bit-reversed) on
    the model: the bytes gb and the colours (each row's 8c colours end for end; no colour outside a region). c = 0 or
    more than CW_MAX: the hook leaves the colours (the bytes still turn)."""
    rows, passes = rows or 256, passes or 256
    for k in range(rows * passes):
        a0 = (hl + k * (c or 256)) & 0xFFFF
        row = [(a0 + i) & 0xFFFF for i in range(c or 256)]
        regs = [region_of(a, page6) for a in row]
        old = {(r, a): gb[(r, a)] for r, a in zip(regs, row) if r is not None and (r, a) in gb}
        for i, (r, a) in enumerate(zip(regs, row)):
            src = (regs[len(row) - 1 - i], row[len(row) - 1 - i])
            if (r, a) in gb and src in old:
                gb[(r, a)] = _REV8[old[src]]
        if not c or c > CW_MAX:
            continue
        seq = bytearray()
        for r, a in zip(regs, row):
            seq += table[ct_at(r, a):ct_at(r, a) + 8] if r is not None else bytes(8)
        seq.reverse()
        for i, (r, a) in enumerate(zip(regs, row)):
            if r is not None:
                table[ct_at(r, a):ct_at(r, a) + 8] = seq[8 * i:8 * i + 8]


def plane_at(addr):
    """The colour plane offset of a screen byte's first pixel (cell-major: cell row * 4096 + cell column * 256 + line
    * 16 + x)."""
    from .spritecells import line_of
    off = addr - 0x4000
    y, x = line_of(off), off & 31
    return (y >> 4) * 4096 + (x >> 1) * 256 + (y & 15) * 16 + (x & 1) * 8


def pal9(pal):
    """The painted palette for the setup (pal9): a count, then the Next's two bytes for each (RRRGGGBB, B's low bit)."""
    return bytes((len(pal),)) + b''.join(bytes((c >> 1 & 0xFF, c & 1)) for c in pal)


def expected8(plane, mem, cplane):
    """{(x, y): colour} for every owned pixel with a colour in the plane. One with none (0) is transparent: the
    screen's own pixel shows there, as the sprite build's 1 paper / 2 ink (the room's colours) would show it."""
    from .spritecells import line_of
    out = {}
    for off in range(6144):
        o = plane[off]
        if not o:
            continue
        y = line_of(off)
        x = (off & 31) * 8
        at = plane_at(0x4000 + off)
        for k in range(8):
            if o & (0x80 >> k):
                v = cplane[at + k]
                if v:
                    out[(x + k, y)] = v
    return out


def shown8(model):
    """The sprites' pixels as 8-bit patterns -> ({(x, y): colour}, problems)."""
    out, problems = {}, []
    if not model.nr.get(0x15, 1) & 1:
        return out, problems
    for n in range(127, -1, -1):
        a = model.attrs[n]
        if not a[3] & 0x80:
            continue
        if not a[3] & 0x40 or a[4] & 0xC0:
            problems.append('sprite %d is not an 8-bit pattern' % n)
            continue
        x0, y0 = (a[0] | (a[2] & 1) << 8) - 32, (a[1] | (a[4] & 1) << 8) - 32
        at = (a[3] & 63) << 8
        for py in range(16):
            for px in range(16):
                v = model.pattern[at + py * 16 + px]
                if v and 0 <= x0 + px < 256 and 0 <= y0 + py < 192:
                    if (x0 + px, y0 + py) in out:
                        problems.append('two sprites on one pixel')
                    out[(x0 + px, y0 + py)] = (v + (a[2] >> 4) * 16) & 0xFF
    return out, problems


# (site, original bytes, symbol, opcode of the new instruction, builds: s sprites, p plain, e Enhanced colours): bank 5
# below 0x8000, bank 2 above
SITES = (
    (0x8FA1, 'e10c24', 'h_row', 0xCD, 'se'),         # POP HL / INC C / INC H: the row's end
    (0x8A98, '11d47b', 'h_pass', 0xC3, 'se'),        # LD DE,0x7BD4: the region pass, HL = the record that owns it
    (0x6A2F, 'fd707e', 'h_clear', 0xC3, 'se'),       # LD (IY+0x7E),B: a window block copy (the room build)
    (0x8A4E, '21909d', 'h_commit', 0xC3, 'se'),      # LD HL,0x9D90: the object loop, once an update
    (0x8A4E, '21909d', 'h_pace', 0xC3, 'p'),         # the same site in the plain build: the pace only
    # paging (both builds): OUT (FD),A at A = 0x1n is 1FFD on a Next; the hooks write the value to 0x7FFD
    (0xBF02, '3e13d3fd', 'h_pg6', 0xC3, 'spe'),       # the IM 2 handler: LD A,0x13 / OUT (FD),A (and the frame tick)
    (0xBF09, '3affbfd3fd', 'h_pg7', 0xC3, 'spe'),     # the IM 2 handler: LD A,(0xBFFF) / OUT (FD),A
    (0xBF26, '3e13d3fd', 'h_pg3', 0xC3, 'spe'),       # LD A,0x13 / OUT (FD),A: bank 3 for its calls
    (0xBF54, '3e1432ffbfd3fd', 'h_pg4', 0xC3, 'spe'),  # LD A,0x14 / LD (0xBFFF),A / OUT (FD),A: bank 4's pictures
    (0xBF65, '32ffbfd3fd', 'h_pg5', 0xC3, 'spe'),     # LD (0xBFFF),A / OUT (FD),A: the bank back
    (0xBF9B, 'd3fddd210040', 'h_pg8', 0xC3, 'spe'),   # OUT (FD),A / LD IX,0x4000: the tape loader
    # speed (both builds): 28 MHz from the update (h_commit / h_pace); the script and its beeper at 3.5 MHz
    (0x70CB, 'dde1fd2100c0', 'h_slow', 0xC3, 'spe'),  # POP IX / LD IY,0xC000: a machine call returns to the script
    (0x67C8, 'cdb603', 'h_snd', 0xCD, 'spe'),        # CALL 0x03B6: the script's beep (the ROM's BEEPER)
    # Enhanced colours only: the in-place mirror (its colours mirrored with the bytes)
    (0x7C82, 'dd7e0e', 'h_mirror', 0xC3, 'e'),       # LD A,(IX+14): the mirror's entry (its pass loop re-enters 0x7C8F)
)
TARGET = {0x8FA1: 0x8FA4, 0x8A98: 0x8A9B, 0x6A2F: 0x6A32, 0x8A4E: 0x8A51, 0xBF02: 0xBF06, 0xBF09: 0xBF0E,
          0xBF26: 0xBF2A, 0xBF54: 0xBF5B, 0xBF65: 0xBF6A, 0xBF9B: 0xBFA1, 0x70CB: 0x70D1, 0x67C8: 0x03B6,
          0x7C82: 0x7C85}
# the original's own instructions inside a site's replaced bytes, in order: reached one after the other from the site,
# they are the original running on; any other arrival there is a jump into a changed instruction
BOUNDS = {0x8FA1: (0x8FA2, 0x8FA3), 0xBF02: (0xBF04,), 0xBF09: (0xBF0C,), 0xBF26: (0xBF28,), 0xBF54: (0xBF56, 0xBF59),
          0xBF65: (0xBF68,), 0xBF9B: (0xBF9D,), 0x70CB: (0x70CD,)}
PAGING = (0xBF02, 0xBF09, 0xBF26, 0xBF54, 0xBF65, 0xBF9B)
COMMIT = 0x8A4E
SPEED_OUT = {0x8A4E: 3, 0x70CB: 0, 0x67C8: 0}   # NR 7 after the site: 28 MHz from the update, 3.5 for the script
PACE_K = 2                              # asm PACE_K: frames an update
TICK_ISR = 0xBF02                       # h_pg6 counts the interrupts (saturating at 255)
ISR = {0xBF02, 0xBF09}                  # the IM 2 handler's sites: they can land inside any other site's run
MODE = 0x8A98                           # the animate flag from the region owner's byte 14 (HL + 14)
CLEARS = (0x6A2F, 0xBF54)               # every sprite hidden, the plane cleared
COMPOSER = 0x8E1E
WRITES = (0x8F5A, 0x8FA0)               # the composer's two screen writes (LD (HL),A): a row byte, the last byte
DECISIONS = {'figures': 'the objects with a behaviour (record byte 14 != 0) as 4-bit hardware sprites in front of the '
                        'unchanged screen, in the room\'s own ink and paper (the look as released)',
             'scenery': 'original (ULA, unchanged); mapped in the recipe for a later colour pass', 'hud': 'original',
             'pace': 'slowdown removed (as Fairlight 1, owner 2026-11-30): every update PACE_K = 2 frames, the update at '
                     '28 MHz; the script (room builds, messages, pictures) and its beeper at 3.5 MHz',
             'option': 'none: the sprites are the build (a one-colour game, owner 2026-12-08)'}

_HERE = os.path.dirname(os.path.abspath(__file__))


def site_bank(a):
    return 5 if a < 0x8000 else 2


def sites(syms, plain=False, enhanced=False):
    """(site, original bytes, new bytes) of a build: the new instruction, then 0x00 over the rest of the replaced bytes
    (never run: the hooks rejoin after them; verify flags a jump into them)."""
    out = []
    for a, old, sym, op, builds in SITES:
        if ('p' if plain else 'e' if enhanced else 's') not in builds:
            continue
        old = bytes.fromhex(old)
        new = bytes([op]) + syms[sym].to_bytes(2, 'little')
        out.append((a, old, new + bytes(len(old) - len(new))))
    return out


def io_ok(pc, ref_io, got_io):
    """The hook's port writes against the original's: none at a non-paging site; at a paging site the original's one
    OUT (FD),A (port A * 256 + 0xFD, value A) and the hook's one write of the same value to 0x7FFD."""
    if pc not in PAGING:
        return not ref_io and not got_io
    return (len(ref_io) == 1 and ref_io[0][0] == ref_io[0][1] << 8 | 0xFD and
            got_io == [(0x7FFD, ref_io[0][1])])


class FairlightIIPatch:
    name = 'Fairlight II: the moving characters as hardware sprites (alt ROM hooks, an owner plane)'

    def __init__(self, prof=None, paging_only=False, enhanced=False, paint=None):
        """paging_only: the plain build, only the paging and speed sites patched (the alt ROM image and the data page
        are the same: h_pg6's frame tick is in it), no sprite setup. enhanced: the Enhanced colours build
        (asm/fairlight_2_enh_hooks.asm, profile fairlight_2_enh) from the paint library export at `paint` (default
        $NXC_F2_PAINT); its colour table is made from the snapshot apply() is given."""
        from .build import rom48
        self.enhanced = enhanced
        if enhanced and prof is None:
            from . import enginekit
            prof = enginekit.load_profile('fairlight_2_enh')
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        for k, v in (('OWN', OWN), ('DIRTY', DIRTY), ('CELLSPR', CELLSPR), ('FREE', FREE), ('TICK', TICK),
                     ('V_MAPPED', V_MAPPED), ('V_NFREE', V_NFREE), ('V_NPEND', V_NPEND), ('V_ATTR', V_ATTR),
                     ('NSPR', NSPR), ('NCELLS', NCELLS), ('NPEND', NPEND), ('DATA_PAGE', DATA_PAGE),
                     ('MENU_PAGE', MENU_PAGE), ('BACKUP_PAGE', BACKUP_PAGE), ('HOME_ART', HOME_ART),
                     ('OPTIONS_ART', OPTIONS_ART), ('ROOM_ATTR', ROOM_ATTR), ('PACE_K', PACE_K),
                     ('T_ENERGY', TRAINERS[0][1]), ('T_WEIGHT', TRAINERS[1][1]), ('T_DOORS', TRAINERS[2][1])):
            if self.syms.get(k) != v:
                raise ValueError('fairlight_2_hooks.asm %s = %r, fairlight_2.py has %r' % (k, self.syms.get(k), v))
        if enhanced:
            for k, v in (('CT_PAGE', CT_PAGE), ('SC_PAGE', SC_PAGE), ('PAL_FIRST', PAL_FIRST), ('CB', CB),
                         ('CW_MAX', CW_MAX), ('MIRROR', MIRROR), ('JR_SHIFT', JR_SHIFT), ('mid_start', MID_ORG)):
                if self.syms.get(k) != v:
                    raise ValueError('fairlight_2_enh_hooks.asm %s = %r, fairlight_2.py has %r' % (k, self.syms.get(k), v))
            if self.syms['mid_end'] > MID_END or self.syms['pal9'] != self.syms['setup_end']:
                raise ValueError('fairlight_2_enh_hooks.asm: the colour code passes 0x%04X, or pal9 is not at setup_end'
                                 % MID_END)
        code, lo = bytes.fromhex(h['rom']), bytes.fromhex(h['lo'])
        if self.syms['rom_start'] != ROM_ORG or self.syms['lo_start'] != LO_ORG:
            raise ValueError('fairlight_2_hooks.asm: the alt ROM blocks must start at 0x%04X and 0x%04X' % (ROM_ORG, LO_ORG))
        self.code, self.lo = code, lo
        self.regblock = self.syms['rom_code_end']
        if self.regblock + 20 > ROM_END:
            raise ValueError('ROM hooks too long: the register block would pass 0x%04X' % ROM_END)
        self.slot1 = (ALT_PAGE, self.regblock)
        rom = rom48()
        hi = bytearray(rom[0x2000:0x4000])
        hi[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
        self.mid = bytes.fromhex(h['mid']) if enhanced else b''
        hi[MID_ORG - 0x2000:MID_ORG - 0x2000 + len(self.mid)] = self.mid
        low = bytearray(rom[0:0x2000])
        low[LO_ORG:LO_ORG + len(lo)] = lo
        self.page, self.low = bytes(hi), bytes(low)
        self.altrom = (0x2000, 0x4000)
        self.altrom_low = (ALT_PAGE + 1, self.low)
        self.data = data_page()
        self.menu = menu_page(bytes.fromhex(h['menu']))
        self.extra_banks = {12: self.page + self.low, DATA_PAGE // 2: self.data + self.menu}
        self.stub_extra = b'' if paging_only else bytes.fromhex(h['setup'])
        self.setup_call = None if paging_only else self.syms['setup']
        if paging_only:
            self.name = 'Fairlight II: the original, its paging writes sent to port 0x7FFD, no slowdown (alt ROM hooks)'
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True        # 0x5B00-0x5BFF as the snapshot has it: the stub puts it back
        self.tail_addr = None
        self.max_tail = None
        self.paging_only = paging_only
        self.sites = sites(self.syms, paging_only, enhanced)
        self.paint = self.pal = self.ref = self.table = None
        if enhanced:
            self.name = 'Fairlight II: Enhanced colours (the moving characters as 8-bit hardware sprites in the painted colours)'
            folder = paint or os.environ.get(PAINT_ENV)
            if not folder:
                raise ValueError('the Enhanced colours build needs the paint library export: set %s' % PAINT_ENV)
            self.paint, self.pal, self.paint_rep = painted(folder)
            self.stub_extra += pal9(self.pal)
            for i in range(NSC // 2):                   # the colour plane starts clear
                self.extra_banks[SC_PAGE // 2 + i] = bytes(16384)

    def image(self):
        """The alt ROM image (0x0000-0x3FFF) the hooks run in, the register block aside."""
        return self.low + self.page

    def apply(self, snap):
        if not snap.is128:
            raise ValueError('Fairlight II patch expects the 128K snapshot')
        if snap.port7ffd & 0x17 != 0x10:
            raise ValueError('snapshot must select ROM 1 (48K BASIC) and bank 0 at C000')
        banks = {k: bytearray(snap.banks[k]) for k in (2, 5)}
        for a, old, new in self.sites:
            b = banks[site_bank(a)]
            cur = bytes(b[a & 0x3FFF:(a & 0x3FFF) + len(old)])
            if cur != old:
                raise ValueError('unexpected code at 0x%04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
            b[a & 0x3FFF:(a & 0x3FFF) + len(new)] = new
        for k, b in banks.items():
            snap.banks[k] = bytes(b)
        if self.enhanced:                               # the paintings were made from these bytes (part 1's snapshot)
            src = {k: bytes(v) for k, v in snap.banks.items()}
            self.ref = {key: graphic_bytes(key, src.__getitem__) for key in self.paint}
            self.table, self.table_rep = colour_table(self.ref, self.paint, self.pal)
            for i in range(NCT // 2):
                self.extra_banks[CT_PAGE // 2 + i] = bytes(self.table[i * 16384:(i + 1) * 16384])


def build(z80, nex, quiet=False, plain=False):
    from . import z80tonex
    return z80tonex.convert(z80, nex, patch=FairlightIIPatch(paging_only=plain), quiet=quiet, keep_printer_buffer=True)


# ---------------------------------------------------------------------------------------------- the model
# Independent of the hooks: from the composer's own screen writes (the trace), what the owner plane must hold.

def own_write(plane, peek, addr, keep, idx, pass_on, animate):
    """One composer write at addr (0x4000-0x57FF), keep = the d8 mask in force (D), idx = C, pass_on = the byte's
    da / db pass (its JR offset 0): the written pixels' owner bits become 1 where owned by an animate object, else 0;
    kept pixels keep theirs. plane: 6,144 bytes, the screen's layout."""
    w = ~keep & 255
    if not w:
        return 0
    d9 = peek((TAB + 1) << 8 | idx)
    fixed = d9 & peek((TAB + 2) << 8 | idx) if pass_on else 0
    owned = w & (~d9 & 255 | fixed) if animate else 0
    off = addr - 0x4000
    plane[off] = plane[off] & keep | owned
    return owned


# ---------------------------------------------------------------------------------------------- the hook runner

class Model(hooklib.NextModel):
    """The Next as the hooks see it: NextRegs (MMU slots 4 and 7, NR $7F, speed, palette), the sprite ports; any other
    port is recorded (the hooks must not touch one)."""

    def __init__(self, sim):
        super().__init__(sim, 0)
        self.nr.update({0x50: 255, 0x51: 255, 0x52: 10, 0x53: 11, 0x54: 4, 0x55: 5, 0x56: 0, 0x57: 1, 0x7F: 0,
                        0x43: 0, 0x15: 1, 0x68: 0, 0x69: 0, 0x6B: 0})
        self.io = []
        self.palette = {}                       # sprite palette (NR $43 = 0x2n) index -> RGB332
        self.keyboard = None                    # f(port high byte) -> the half-row (pausemenu.keyboard); None: no key
        self.ay = bytearray(16)
        self.ay_sel = 0

    def read_port(self, regs, port):
        if port & 255 == 0xFE:
            return self.keyboard(port >> 8) if self.keyboard else 0xFF
        if port == 0xFFFD:
            return self.ay[self.ay_sel]
        return super().read_port(regs, port)

    def nextreg(self, reg, v):
        if reg == 0x41 and (self.nr.get(0x43, 0) >> 4 & 7) == 2:
            i = self.nr.get(0x40, 0)
            self.palette[i] = v
            if not self.nr.get(0x43, 0) & 0x80:
                super().nextreg(0x40, (i + 1) & 255)
            self.nr[0x41] = v
            return
        super().nextreg(reg, v)

    def write_port(self, regs, port, v, *x):
        if port in (0x243B, 0x253B, 0x303B) or port & 255 in (0x6B, 0x57, 0x5B):
            super().write_port(regs, port, v, *x)
        else:
            if port == 0xFFFD:
                self.ay_sel = v & 15
            elif port == 0xBFFD:
                self.ay[self.ay_sel] = v
            self.io.append((port, v))


class View:
    """64K as a hook sees it: the alt ROM image below 0x4000 (a write there is an error); slot 4 (0x8000-0x9FFF) the
    data page or the menu page when NR $54 maps one; slot 6 (0xC000-0xDFFF) the menu's screen copy when NR $56 maps
    BACKUP_PAGE; slot 7 (0xE000-0xFFFF) page 4 (the game's 0x8000-0x9FFF) when NR $57 maps it (the menu's trainers);
    else the game's memory (base, read live), with the hook's writes kept apart in w and the patch's site bytes over
    the game's."""

    def __init__(self, image, data, menu, site_bytes, ct=None, sc=None):
        self.image, self.data, self.menu, self.site_bytes = image, data, menu, site_bytes
        self.ct, self.sc = ct, sc              # Enhanced colours: the table and plane pages, at slot 0 when NR $50 maps one
        self.backup = bytearray(8192)
        self.base, self.w, self.model, self.bad = None, {}, None, []

    def __len__(self):
        return 65536

    def _map(self, a):
        """-> (page array, None) for a page of ours, or (None, the game's address)."""
        if 0x8000 <= a < 0xA000:
            p = self.model.nr.get(0x54, 4)
            if p == DATA_PAGE:
                return self.data, None
            if p == MENU_PAGE:
                return self.menu, None
            if p != 4:
                self.bad.append(('slot 4 page', p))
        elif 0xC000 <= a < 0xE000:
            p = self.model.nr.get(0x56, 0)
            if p == BACKUP_PAGE:
                return self.backup, None
            if p not in (0, 2, 6, 8, 12, 14):           # a 7FFD bank's first half: the game's own
                self.bad.append(('slot 6 page', p))
        elif a >= 0xE000:
            p = self.model.nr.get(0x57, 1)
            if p == 4:
                return None, a - 0x6000                 # the game's 0x8000-0x9FFF through slot 7
            if p not in (1, 3, 7, 9, 13, 15):
                self.bad.append(('slot 7 page', p))
        return None, a

    def _slot0(self, a):
        """-> (the colour page mapped at slot 0, its offset) or None (the alt ROM)."""
        p = self.model.nr.get(0x50, 255)
        if p == 255:
            return None
        if self.ct is not None and CT_PAGE <= p < CT_PAGE + NCT:
            return self.ct, (p - CT_PAGE) * 0x2000 + a
        if self.sc is not None and SC_PAGE <= p < SC_PAGE + NSC:
            return self.sc, (p - SC_PAGE) * 0x2000 + a
        self.bad.append(('slot 0 page', p))
        return None

    def __getitem__(self, a):
        if a < 0x2000:
            m = self._slot0(a)
            if m is not None:
                return m[0][m[1]]
        if a < 0x4000:
            return self.image[a]
        if a >= 0x8000:
            pg, g = self._map(a)
            if pg is not None:
                return pg[a & 0x1FFF]
            a = g
        v = self.w.get(a)
        if v is not None:
            return v
        v = self.site_bytes.get(a)
        return self.base[a] if v is None else v

    def __setitem__(self, a, v):
        if a < 0x2000:
            m = self._slot0(a)
            if m is not None:
                m[0][m[1]] = v
                return
        if a < 0x4000:
            self.bad.append(('ROM write', a))
            return
        if a >= 0x8000:
            pg, g = self._map(a)
            if pg is not None:
                pg[a & 0x1FFF] = v
                return
            a = g
        self.w[a] = v


class Overlay:
    """The game's memory (base) with writes kept apart: the original instructions' reference run."""

    def __init__(self):
        self.base, self.w = None, {}

    def __len__(self):
        return 65536

    def __getitem__(self, a):
        v = self.w.get(a)
        return self.base[a] if v is None else v

    def __setitem__(self, a, v):
        if a >= 0x4000:
            self.w[a] = v


class _Ports:
    """The original instructions' port writes."""

    def __init__(self):
        self.io = []

    def write_port(self, regs, port, v, *x):
        self.io.append((port, v))


class Runner:
    """One persistent simulator each for the hooks (alt ROM, z80n) and for the original instructions; the data page
    and the sprite hardware persist between hook runs, as on the machine."""

    def __init__(self, patch, data=None):
        from .sk import _rw_simulator
        from skoolkit.simulator import Simulator
        self.patch = patch
        self.data = bytearray(data if data is not None else patch.data)
        enh = getattr(patch, 'enhanced', False)
        self.ct = bytearray(patch.table if patch.table is not None else NCT * 0x2000) if enh else None
        self.sc = bytearray(NSC * 0x2000) if enh else None
        self.view = View(patch.image(), self.data, bytearray(patch.menu),
                         {a + k: v for a, _, new in patch.sites for k, v in enumerate(new)}, self.ct, self.sc)
        self.sim = _rw_simulator()(self.view, {})
        # No interrupt is accepted inside a hook run, so SkoolKit's LD A,I quirk window (P/V 0 when an interrupt
        # would be accepted at its end) cannot apply; the hooks read LD A,I twice for the machine that takes it.
        self.sim.int_active = 0
        self.halts = 0                      # HALTs in the last hook run (the pace wait)
        self.halt_ticks = True              # a HALT ends with the frame interrupt, whose h_pg6 counts a tick
        self.model = Model(self.sim)
        self.view.model = self.model
        self.ov = Overlay()
        self.ref = Simulator(self.ov, {})
        self.ref_ports = _Ports()
        self.ref.set_tracer(self.ref_ports)
        self.unsafe = []                    # interrupts on with slot 4 and V_MAPPED disagreeing: (pc, MMU4, V_MAPPED)

    @property
    def tick(self):
        return self.data[TICK - 0x8000]

    @tick.setter
    def tick(self, v):
        self.data[TICK - 0x8000] = v

    def original(self, base, regs, pc):
        """The original instructions from the site to its target -> (registers, RAM writes)."""
        o, s = self.ov, self.ref
        o.base, o.w = base, {}
        self.ref_ports.io = []
        s.registers[:] = list(regs)
        n = 0
        while n == 0 or s.registers[24] != TARGET[pc]:
            s.opcodes[o[s.registers[24]]]()
            n += 1
            if n > 8:
                raise AssertionError('original site 0x%04X did not reach its target' % pc)
        return list(s.registers), dict(o.w)

    def hook(self, base, regs, pc, limit=2000000):
        """The patched site and its hook to the target -> (registers, RAM writes, instructions). Before every
        instruction run with interrupts on: the data page is at slot 4 exactly when V_MAPPED is 1 (h_pg6, in the
        IM 2 handler, puts page 4 back otherwise)."""
        v, s = self.view, self.sim
        v.base, v.w, v.bad = base, {}, []
        self.model.io = []
        self.unsafe = []
        s.registers[:] = list(regs)
        n = self.halts = 0
        R = s.registers
        while n == 0 or R[24] != TARGET[pc]:
            if R[26] and pc not in ISR and (self.model.nr.get(0x54) == DATA_PAGE) != (self.data[V_MAPPED - 0x8000] == 1):
                if len(self.unsafe) < 4:
                    self.unsafe.append((R[24], self.model.nr.get(0x54), self.data[V_MAPPED - 0x8000]))
            if v[R[24]] == 0x76 and R[26]:   # HALT, interrupts on: the frame interrupt ends it
                self.halts += 1
                if self.halt_ticks:
                    self.tick = min(self.tick + 1, 255)
                R[24] += 1
            else:
                s.opcodes[v[R[24]]]()
            n += 1
            if n > limit:
                raise AssertionError('hook at 0x%04X did not reach its target' % pc)
        return list(R), dict(v.w), n


def _regs_differ(a, b):
    return [i for i in CMP if (bool(a[i]) != bool(b[i]) if i == 26 else a[i] != b[i])]


# ---------------------------------------------------------------------------------------------- verify

def expected(plane, mem):
    """The sprite layer the owner plane and the screen ask for: {(x, y): 1 | 2}."""
    from .spritecells import expected_layer
    return expected_layer(plane, bytes(mem[0x4000 + i] for i in range(6144)))


def shown(model):
    from .spritecells import sprite_layer
    problems = []
    return sprite_layer(model.attrs, model.pattern, visible=model.nr.get(0x15, 1) & 1, problems=problems), problems


def _layer(patch, run):
    """(the sprite layer shown, problems) and the layer the owner plane asks for, for the patch's build."""
    if getattr(patch, 'enhanced', False):
        return shown8(run.model), expected8(bytes(run.data[0:6144]), run.view.base, run.sc)
    return shown(run.model), None


def _bound_of():
    """{an original instruction inside a site: (its site, the PC the original reaches it from)}."""
    out = {}
    for site, bs in BOUNDS.items():
        prev = site
        for b in bs:
            out[b] = (site, prev)
            prev = b
    return out


def verify(patch, rzx_path, stop=None, collect=0, progress=None, start=0, warm=0):
    """The differential test, at every patched site the game reaches, on the original's own replay:

    - the original instructions from the site to its target vs the patched site with its hook, both from the
      replay's state there: every register (R included), the RAM writes (the hook's scratch below the final SP
      counted apart), MMU slot 4, NR $07 (the speed each site leaves), no other port, no ROM write; at every hook
      instruction run with interrupts on, slot 4 is the data page exactly when V_MAPPED is 1;
    - the owner plane: the hooks' (persisting in the data page) against an independent model built from the
      composer's own screen writes (0x8F5A / 0x8FA0: D, C, the byte's pass switch, so the window's clipping is the
      composer's own) and the animate flag of the region's owner (the record HL names at 0x8A98, its byte 14);
      compared whole once an update (0x8A4E), and cleared with the room build's copy and the pictures;
    - once an update: the sprite layer (patterns and attributes the hooks wrote) against the pixels the model plane and
      the screen give; sprite palette entries 1 and 2 against the window's attribute; the pace wait;
    - every composer entry (0x8E1E) comes from the region pass (no unhooked caller); no arrival inside a changed
      instruction but the original's own next instruction.
    A chunk of a longer recording (chunkverify): start = its first frame (for reports), warm = lead-in frames run
    but not counted. -> (Counter, examples[, states]); failure keys end in '!'."""
    from .replaytrace import trace
    c = Counter()
    examples = defaultdict(list)
    states = []
    run = Runner(patch)
    plane = bytearray(6144)
    st = {'anim': False, 'armed': False, 'last': None, 'isr': None, 'frame': 0}
    seen = Counter()
    base = {}
    bound = _bound_of()
    lens = {a: len(old) // 2 for a, old, _, _, _ in SITES}
    interior = {a + k for a, n in lens.items() for k in range(1, n)}
    pcs = set(TARGET) | interior | {COMPOSER} | set(WRITES)
    here = {a for a, _, _ in patch.sites}
    enh = getattr(patch, 'enhanced', False)
    # Enhanced colours: the model's table (t) and the bytes it describes (gb), the colour plane (cp), the row's start
    E = {'t': None, 'gb': None, 'cp': bytearray(NSC * 0x2000), 'rowix': None, 'rowok': False}
    if enh:
        pcs |= {ROW_START}

    def colours(pc, regs, peek, mem, addr, owned):
        """The model's colours for a composer write's owned pixels: pixel p of a row byte comes from source pixel p - s
        of the byte IX reads (p >= s) or p + 8 - s of the one before (none before the row's first); the last byte's
        from the row's last source byte."""
        sh = (7 - peek(JR_SHIFT)) & 7
        ix = regs[8] << 8 | regs[9]
        page6 = (mem.o7ffd & 7) * 2
        t, cp, at = E['t'], E['cp'], plane_at(addr)

        def src(a, bit):
            a &= 0xFFFF
            rg = region_of(a, page6)
            return t[ct_at(rg, a) + bit] if rg is not None else 0
        for p in range(8):
            if owned & (0x80 >> p):
                if pc == 0x8F5A:
                    v = src(ix, p - sh) if p >= sh else 0 if ix == E['rowix'] else src(ix - 1, p + 8 - sh)
                else:
                    v = src(ix - 1, p + 8 - sh) if p < sh else 0
                cp[at + p] = v

    def fail(key, detail):
        if st['frame'] < warm:
            return
        c[key + '!'] += 1
        if len(examples[key]) < 5:
            examples[key].append(detail)

    def on_pc(pc, sim, frame, fetch):
        st['frame'] = frame
        if warm and frame >= warm and not base:
            base['c'] = Counter(c)
        mem = sim.memory
        if pc >= 0xC000 and getattr(mem, 'o7ffd', 0) & 7 != 0:
            return                                  # another bank's code at that address
        regs = list(sim.registers)
        peek = mem.__getitem__
        if enh and E['t'] is None and pc == COMMIT:
            # The table as the hooks hold it for this state (table_now), taken at the first update's start: a chunk may
            # begin inside the mirror (a graphic set half turned); no mirror runs across 0x8A4E. Until then the colours
            # are not modelled; from here the hook's plane is the model's.
            t, gb, r = table_now(patch, mem.banks.__getitem__)
            E['t'], E['gb'] = bytearray(t), gb
            run.ct[:] = t
            run.sc[:] = E['cp']
            c.update({'colour table at the start: ' + k: v for k, v in r.items()})
        if pc == ROW_START:                         # the row's first source byte; its bytes as the table has them
            if E['gb'] is None:
                return
            ix = regs[8] << 8 | regs[9]
            n = peek(ROW_N) or 256
            w = n + (0 if peek(JR_LAST) else (peek(RCLIP) - 1) & 255)
            E['rowix'], E['rowok'] = ix, peek(ROW_N) != 0 and w <= CW_MAX
            page6 = (mem.o7ffd & 7) * 2
            for i in range(min(w, CW_MAX)):
                a = (ix + i) & 0xFFFF
                key = (region_of(a, page6), a)
                if key in E['gb'] and E['gb'][key] != peek(a):
                    fail('figure byte not as the colour table has it', {'frame': start + frame, 'address': hex(a),
                                                                        'game': peek(a), 'model': E['gb'][key]})
                    E['gb'][key] = peek(a)
            c['rows: source bytes checked'] += 1
            return
        if pc in WRITES:
            pass_on = peek(JR_DA if pc == 0x8F5A else JR_DAL) == 0
            addr = regs[6] << 8 | regs[7]
            if 0x4000 <= addr < 0x5800:
                owned = own_write(plane, peek, addr, regs[4], regs[3], pass_on, st['anim'])
                if enh and owned and E['rowok'] and E['t'] is not None:
                    colours(pc, regs, peek, mem, addr, owned)
            c['composer writes'] += 1
            return
        if pc == COMPOSER:
            if not st['armed']:
                fail('composer entered from an unhooked caller', {'frame': start + frame, 'sp': regs[12]})
            st['armed'] = False
            return
        if pc not in TARGET:
            site, prev = bound.get(pc, (None, None))
            key = 'isr' if site in ISR else 'last'
            if site is not None and st[key] == prev:
                st[key] = pc                        # the original's own next instruction inside its site
                c['original steps inside a site'] += 1
                return
            fail('jump into a changed instruction', {'pc': hex(pc), 'frame': start + frame})
            return
        key = 'isr' if pc in ISR else 'last'
        st[key] = pc
        if pc == MODE:                              # both builds: the composer's one way in
            hl = regs[6] << 8 | regs[7]
            st['anim'] = peek((hl + 14) & 0xFFFF) != 0
            st['armed'] = True
            c['region passes: animate' if st['anim'] else 'region passes: still'] += 1
        if pc not in here:
            return                                  # a site of the other build
        if pc in CLEARS and not patch.paging_only:
            plane[:] = bytes(6144)
        if collect and seen[pc] < collect:
            seen[pc] += 1
            states.append((pc, regs, bytes(peek(a) for a in range(65536)), bytes(run.data)))
        if enh:                                     # MMU slots 6 and 7 as the game has paged them (h_mirror and crow
            bank = mem.o7ffd & 7                    # read NR $56)
            run.model.nr[0x56], run.model.nr[0x57] = bank * 2, bank * 2 + 1
            ix = regs[8] << 8 | regs[9]
            if (pc == MIRROR and E['t'] is not None and
                    not (peek((ix + 14) & 0xFFFF) ^ (0 if regs[5] & 0x20 else 0x20)) & 0x20):
                mirror_model(E['t'], E['gb'], regs[6] << 8 | regs[7], regs[3], peek((ix + 3) & 0xFFFF), regs[19],
                             bank * 2)                  # the game's facing test (0x7C85-0x7C8D): it turns
                c['mirrors'] += 1
        ref, ref_w = run.original(mem, regs, pc)
        speed = run.model.nr[7]
        tick0 = run.tick
        if pc == COMMIT:
            c['pace: updates with %s interrupts counted' % (tick0 if tick0 < 9 else '9+')] += 1
        got, got_w, n = run.hook(mem, regs, pc)
        if pc == COMMIT:                            # each HALT modelled as the frame interrupt (h_pg6 counts it)
            c['pace: updates that waited %d frames' % run.halts] += 1
            if run.halts != max(0, PACE_K - tick0) * (regs[26] != 0):
                fail('pace wait', {'frame': start + frame, 'before': tick0, 'iff': regs[26], 'halts': run.halts})
        want_tick = 0 if pc == COMMIT else min(tick0 + 1, 255) if pc == TICK_ISR else tick0
        if run.tick != want_tick:
            fail('frame tick', {'pc': hex(pc), 'frame': start + frame, 'before': tick0, 'after': run.tick})
        c['hook instructions'] += n
        d = _regs_differ(ref, got)
        if d:
            fail('registers differ', {'pc': hex(pc), 'frame': start + frame, 'registers': d,
                                      'original': [ref[i] for i in d], 'patched': [got[i] for i in d]})
        sp = got[12]
        scratch = {a for a in got_w if sp - 64 <= a < sp and a not in ref_w}
        c['scratch bytes below SP'] += len(scratch)
        bad = sorted(a for a in set(got_w) | set(ref_w) if a not in scratch and got_w.get(a) != ref_w.get(a))
        if bad:
            fail('RAM writes differ', {'pc': hex(pc), 'frame': start + frame, 'addresses': [hex(a) for a in bad[:8]]})
        m = run.model
        want7 = (mem.o7ffd & 7) * 2 + 1 if enh else 1
        if m.nr.get(0x54) != 4 or m.nr.get(0x57) != want7 or m.nr.get(0x50, 255) != 255:
            fail('MMU slot 0, 4 or 7 not restored', {'pc': hex(pc), 'frame': start + frame,
                                                     'value': (m.nr.get(0x50), m.nr.get(0x54), m.nr.get(0x57))})
        if enh and pc == MIRROR and E['t'] is not None and bytes(run.ct) != bytes(E['t']):
            dd = [i for i in range(len(run.ct)) if run.ct[i] != E['t'][i]]
            fail('colour table differs after a mirror', {'frame': start + frame, 'entries': len(dd),
                                                         'first': [hex(i) for i in dd[:4]]})
            run.ct[:] = E['t']
        if run.data[V_MAPPED - 0x8000]:
            fail('V_MAPPED left set', {'pc': hex(pc), 'frame': start + frame})
        if run.unsafe:
            fail('interrupts on with slot 4 and V_MAPPED apart', {'pc': hex(pc), 'frame': start + frame, 'at': run.unsafe})
        if m.nr[7] != SPEED_OUT.get(pc, speed):
            fail('speed not restored', {'pc': hex(pc), 'frame': start + frame, 'value': m.nr[7],
                                        'wanted': SPEED_OUT.get(pc, speed)})
        if not io_ok(pc, run.ref_ports.io, m.io):
            fail('game I/O differs', {'pc': hex(pc), 'frame': start + frame, 'original': run.ref_ports.io[:4],
                                      'hook': m.io[:4]})
        if run.view.bad:
            fail('hook memory map', {'pc': hex(pc), 'frame': start + frame, 'what': run.view.bad[:4]})
        if pc == MODE and m.nr.get(0x7F) != int(st['anim']):
            fail('animate flag differs', {'frame': start + frame, 'value': m.nr.get(0x7F)})
        if pc == COMMIT and not patch.paging_only:
            hook_plane = bytes(run.data[0:6144])
            if hook_plane != bytes(plane):
                diff = [i for i in range(6144) if hook_plane[i] != plane[i]]
                fail('owner plane differs', {'frame': start + frame, 'bytes': len(diff),
                                             'first': [hex(0x4000 + i) for i in diff[:4]]})
                run.data[0:6144] = plane
            if enh:
                if bytes(run.sc) != bytes(E['cp']):
                    dd = [i for i in range(len(run.sc)) if run.sc[i] != E['cp'][i]]
                    fail('colour plane differs', {'frame': start + frame, 'pixels': len(dd),
                                                  'first': [(hex(i), run.sc[i], E['cp'][i]) for i in dd[:4]]})
                    run.sc[:] = E['cp']
                if bytes(run.ct) != bytes(E['t']):
                    fail('colour table differs', {'frame': start + frame})
                    run.ct[:] = E['t']
                want = expected8(plane, mem, E['cp'])
                got_layer, problems = shown8(m)
                c['sprite pixels painted'] += sum(1 for v in want.values() if v >= PAL_FIRST)
            else:
                want = expected(plane, mem)
                got_layer, problems = shown(m)
            if got_layer != want or problems:
                dd = set(got_layer.items()) ^ set(want.items())
                fail('sprite layer differs', {'frame': start + frame, 'pixels': len(dd), 'sample': sorted(dd)[:4],
                                              'problems': problems[:3]})
            attr = peek(ROOM_ATTR)
            if got_layer and (m.palette.get(1), m.palette.get(2)) != palette_for(attr):
                fail('sprite palette differs', {'frame': start + frame, 'attr': hex(attr),
                                                'palette': (m.palette.get(1), m.palette.get(2))})
            on = sum(1 for a in m.attrs if a[3] & 0x80)
            c['most sprites on show'] = max(c['most sprites on show'], on)
            c['sprite pixels compared'] += len(want)
            c['commits'] += 1
        c['hooks'] += 1
        c['hooks at 0x%04X' % pc] += 1
        c['R comparisons'] += 1
        if progress and c['hooks'] % 100000 == 0:
            progress('frame %d, %d hooks, %d failures' % (start + frame, c['hooks'], sum(v for k, v in c.items()
                                                                                       if k.endswith('!'))))

    c['frames'], error = trace(rzx_path, pcs, on_pc, stop)
    if error:
        st['frame'] = max(st['frame'], warm)
        fail('recording desynced', error)
    if warm:
        if not base:
            base['c'] = Counter(c)
        for k, v in base['c'].items():
            if not k.endswith('!') and k != 'most sprites on show':
                c[k] -= v
        c['frames'] = max(0, c['frames'] - warm)
    return (c, dict(examples), states) if collect else (c, dict(examples))


# ---------------------------------------------------------------------------------------------- unit tests

def load_profile_syms():
    return {k: int(v, 16) for k, v in load_profile()['hooks']['syms'].items()}


def _site_mem(rng, plain=False):
    """Random 64K with every site's original bytes (and the other build's) in place."""
    mem = bytearray(rng.getrandbits(8) for _ in range(65536))
    for a, old, _, _, _ in SITES:
        mem[a:a + len(old) // 2] = bytes.fromhex(old)
    return mem


def _row_state(rng):
    """A random composer row-end state (the window's clipping on either side or both): (regs, mem, animate)."""
    mem = _site_mem(rng)
    n = rng.choice((1, 1, 2, 3, 4, 5, 6, 8))
    mem[ROW_N] = n
    mem[JR_DA] = rng.choice((0, 0x0D))
    mem[JR_DAL] = rng.choice((0, 0x0D))
    last = rng.random() < 0.6
    mem[JR_LAST] = 0x0B if last else 0
    mem[RCLIP] = rng.randrange(1, 5)
    mem[JR_LCLIP] = rng.choice((0, 8, 8))
    mem[JR_SHIFT] &= 7                              # the composer's RRCA skip (0-7; Enhanced colours read it)
    mem[LCLIP] = rng.randrange(1, n + 3)
    r = 0 if last else mem[RCLIP] - 1
    k = 0 if mem[JR_LCLIP] else min(n, mem[LCLIP] - 1)
    written = n - k + (1 if last else 0)
    y = rng.randrange(192)
    x = rng.choice((rng.randrange(0, max(1, 32 - written)), rng.randrange(min(31, max(0, 32 - written)), 32)))
    if rng.random() < 0.15:
        y = (y & 0xC7) | 0x38                       # the page's last character row: the low byte wraps to 0x00
    start = 0x4000 | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x
    sp = 0x6300                                     # the row start, pushed at 0x8F04, on top
    mem[sp:sp + 2] = start.to_bytes(2, 'little')
    regs = [rng.getrandbits(8) for _ in range(24)] + [0, 0, rng.getrandbits(1), 2]
    regs[12], regs[13] = sp, 0                      # 13: SkoolKit's SP2 scratch
    regs[24] = 0x8FA1
    regs[25] = 0
    first = rng.getrandbits(8)
    regs[3] = (first + n + r) & 255                 # C: the row's first index + n (+ the right clip's skips)
    hl = (start & 0xFF00) | ((start + written - (1 if last else 0)) & 0xFF)   # the composer steps with INC L
    regs[6], regs[7] = hl >> 8, hl & 255
    return regs, mem, rng.getrandbits(1)


def _row_model(regs, mem, animate, plane):
    """The row's owner bits from the composer rule (games/fairlight_2.md "Original renderer"): bytes with indices
    s .. s + n - 1 (s = C - n - r), the first k (the left clip) not written and the address not moved for them, the
    written ones at consecutive addresses (INC L) with keep d8; the last byte (when (JR_LAST) is not 0) next, index
    s + n, keep D. -> the cells it touched."""
    from .spritecells import line_of
    peek = mem.__getitem__
    sp = regs[12]
    start = mem[sp] | mem[sp + 1] << 8
    n = mem[ROW_N] or 256
    last = mem[JR_LAST] != 0
    r = 0 if last else (mem[RCLIP] - 1) & 255
    k = 0 if mem[JR_LCLIP] else min(n, (mem[LCLIP] - 1) & 255)
    s = (regs[3] - n - r) & 255
    cells = set()
    cell = lambda a: (line_of(a - 0x4000) >> 4) * 16 + ((a & 31) >> 1)
    written = 0
    for j in range(n):
        if j < k:
            continue
        idx = (s + j) & 255
        a = (start & 0xFF00) | ((start + written) & 0xFF)
        own_write(plane, peek, a, mem[TAB << 8 | idx], idx, mem[JR_DA] == 0, animate)
        cells.add(cell(a))
        written += 1
    if last:
        a = (start & 0xFF00) | ((start + written) & 0xFF)
        own_write(plane, peek, a, regs[4], (s + n) & 255, mem[JR_DAL] == 0, animate)
        cells.add(cell(a))
    return cells


def _row_colours(regs, mem, animate, ct, page6):
    """Enhanced colours: the colour plane a row leaves (from clear), by the composer rule restated per row (the
    verifier's model works per composer write): written byte j's pixel p is the row's source pixel 8j + p - s (s =
    7 - (JR_SHIFT)) of the W = n + r source bytes before the row's end IX (none outside them); only owned pixels; no
    colour when n is 256 or W is more than CW_MAX."""
    cp = bytearray(NSC * 0x2000)
    n0 = mem[ROW_N]
    n = n0 or 256
    last = mem[JR_LAST] != 0
    r = 0 if last else (mem[RCLIP] - 1) & 255
    if not animate or not n0 or n + r > CW_MAX:
        return cp
    w = n + r
    sh = (7 - mem[JR_SHIFT]) & 7
    ix0 = ((regs[8] << 8 | regs[9]) - w) & 0xFFFF
    k = 0 if mem[JR_LCLIP] else min(n, (mem[LCLIP] - 1) & 255)
    s = (regs[3] - n - r) & 255
    start = mem[regs[12]] | mem[regs[12] + 1] << 8

    def src(i):
        if not 0 <= i < 8 * w:
            return 0
        a = (ix0 + i // 8) & 0xFFFF
        rg = region_of(a, page6)
        return ct[ct_at(rg, a) + i % 8] if rg is not None else 0
    plane = bytearray(6144)
    written = 0
    for j in list(range(k, n)) + ([n] if last else []):
        a = (start & 0xFF00) | ((start + written) & 0xFF)
        keep = regs[4] if j == n else mem[TAB << 8 | (s + j) & 255]
        owned = own_write(plane, mem.__getitem__, a, keep, (s + j) & 255, mem[JR_DA if j < n else JR_DAL] == 0, 1)
        at = plane_at(a)
        for p in range(8):
            if owned & (0x80 >> p):
                cp[at + p] = src(8 * j + p - sh)
        written += 1
    return cp


def _row_case(p, regs, mem, animate, data=None, ct=None):
    """One composer row through the original and the hook: -> (register differences, RAM differences, plane and
    marks as the model (and, Enhanced colours, the colour plane as _row_colours), runner). ct: the colour table."""
    run = Runner(p, data)
    run.model.nr[0x7F] = animate
    if ct is not None:
        run.ct[:] = ct
    plane = bytearray(run.data[0:6144])
    ref, ref_w = run.original(mem, regs, 0x8FA1)
    got, got_w, _ = run.hook(mem, regs, 0x8FA1)
    cells = _row_model(regs, mem, animate, plane)
    marks = {i for i in range(NCELLS) if run.data[DIRTY - 0x8000 + i]}
    sp = got[12]
    bad = [a for a in set(got_w) | set(ref_w) if not (sp - 64 <= a < sp) and got_w.get(a) != ref_w.get(a)]
    ok = bytes(run.data[0:6144]) == bytes(plane) and marks == cells
    if getattr(p, 'enhanced', False):
        ok = ok and bytes(run.sc) == bytes(_row_colours(regs, mem, animate, run.ct, run.model.nr.get(0x56, 0)))
    return _regs_differ(ref, got), bad, ok, run


def _commit_state(rng, cells, attr=None):
    """A data page with owner bits in the given cells (each marked), a screen, the commit site's registers (interrupts
    off: no pace wait): -> (regs, mem, data)."""
    data = bytearray(data_page())
    mem = _site_mem(rng)
    mem[ROOM_ATTR] = rng.getrandbits(8) if attr is None else attr
    for cell in cells:
        r, col = divmod(cell, 16)
        for line in range(16):
            y = r * 16 + line
            off = (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | col * 2
            data[off] = rng.getrandbits(8) | 1
            data[off + 1] = rng.getrandbits(8)
        data[DIRTY - 0x8000 + cell] = 1
    regs = [rng.getrandbits(8) for _ in range(24)] + [0, 0, 0, 2]
    regs[12], regs[13], regs[24], regs[25] = 0x6300, 0, COMMIT, 0
    return regs, mem, data


def _coloured(p, data, seed):
    """A Runner for a commit case: Enhanced colours with every plane pixel coloured (so owned pixels show), else None
    (_commit_case makes its own)."""
    if not getattr(p, 'enhanced', False):
        return None
    import random
    rng = random.Random(seed)
    run = Runner(p, data)
    run.sc[:] = bytes(rng.randrange(3, 256) for _ in range(len(run.sc)))
    return run


def _commit_case(p, regs, mem, data, run=None):
    """The commit hook from that state -> (register differences, RAM differences, shown, wanted, problems, run)."""
    run = run or Runner(p, data)
    ref, ref_w = run.original(mem, regs, COMMIT)
    got, got_w, _ = run.hook(mem, regs, COMMIT)
    sp = got[12]
    bad = [a for a in set(got_w) | set(ref_w) if not (sp - 64 <= a < sp) and got_w.get(a) != ref_w.get(a)]
    (layer, problems), want = _layer(p, run)
    if want is None:
        want = expected(bytes(run.data[0:6144]), mem)
    return _regs_differ(ref, got), bad, layer, want, problems, run


def _broken(patch, sym, old, new):
    """The patch with the bytes at a symbol replaced (a negative control), in its block (ROM, low half or menu)."""
    broken = copy.copy(patch)
    a = patch.syms[sym]
    if MENU_ORG <= a < HOME_ART:
        menu = bytearray(patch.menu)
        at = menu.index(old, a - MENU_ORG)
        menu[at:at + len(old)] = new
        broken.menu = bytes(menu)
    elif MID_ORG <= a < ROM_ORG:                    # Enhanced colours: the colour code in slot 1
        mid = bytearray(patch.mid)
        at = mid.index(old, a - MID_ORG)
        mid[at:at + len(old)] = new
        broken.mid = bytes(mid)
        page = bytearray(patch.page)
        page[MID_ORG - 0x2000:MID_ORG - 0x2000 + len(mid)] = mid
        broken.page = bytes(page)
    elif a >= ROM_ORG:
        code = bytearray(patch.code)
        at = code.index(old, a - ROM_ORG)
        code[at:at + len(old)] = new
        broken.code = bytes(code)
        page = bytearray(patch.page)
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
        broken.page = bytes(page)
    else:
        lo = bytearray(patch.lo)
        at = lo.index(old, a - LO_ORG)
        lo[at:at + len(old)] = new
        broken.lo = bytes(lo)
        low = bytearray(patch.low)
        low[LO_ORG:LO_ORG + len(lo)] = lo
        broken.low = bytes(low)
    return broken


def negative_controls(patch, c):
    """Broken builds the unit cases must catch. Adds '... detected' (or '... missed!') to the Counter c."""
    import random
    rows = [_row_state(random.Random(7 + k)) for k in range(60)]

    def row_caught(broken, animate=None):
        for r, m, an in rows:
            d, bad, ok, _ = _row_case(broken, r, m, an if animate is None else animate)
            if d or bad or not ok:
                return True
        return False

    def commit_caught(broken, ncells=12, twice=False):
        rng = random.Random(29)
        cells = rng.sample(range(NCELLS), ncells)
        regs, mem, data = _commit_state(rng, cells)
        d, bad, layer, want, problems, run = _commit_case(broken, regs, mem, data, _coloured(broken, data, 31))
        if d or bad or layer != want or problems:
            return True
        if twice:                                   # the figures move away: every marked cell now empty
            for cell in cells:
                r, col = divmod(cell, 16)
                for line in range(16):
                    y = r * 16 + line
                    off = (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | col * 2
                    run.data[off] = run.data[off + 1] = 0
                run.data[DIRTY - 0x8000 + cell] = 1
            d, bad, layer, want, problems, _ = _commit_case(broken, regs, mem, None, run)
            return bool(d or bad or layer != want or problems)
        return False

    lc, la = patch.syms['R_LCLIP'], patch.syms['R_LAST']
    for what, sym, old, new, test in (
            ('animate flag ignored', 'obyte', bytes([0xD9, 0xA1, 0xD9]), bytes([0xD9, 0xA7, 0xD9]),
             lambda b: row_caught(b, 0)),                                  # EXX / AND C / EXX -> AND A
            ('pass switch ignored', 'obyte', bytes([0xD9, 0xA3, 0xD9]), bytes([0xD9, 0xA7, 0xD9]), row_caught),
            ('a wrapped row\'s last cells never marked', 'mark.neg_wrap', bytes([0x36, 0x01]), bytes([0x00, 0x00]),
             row_caught),                                                  # LD (HL),1 -> NOPs
            ('left clip ignored', 'row', bytes([0x3A, lc & 255, lc >> 8, 0xB7, 0x3E, 0x00, 0x20]),
             bytes([0x3A, lc & 255, lc >> 8, 0xB7, 0x3E, 0x00, 0x18]), row_caught),     # JR NZ -> JR: k = 0
            ('right clip ignored', 'row', bytes([0x3A, la & 255, la >> 8, 0xB7, 0x06, 0x00, 0x20]),
             bytes([0x3A, la & 255, la >> 8, 0xB7, 0x06, 0x00, 0x18]), row_caught),     # JR NZ -> JR: r = 0
            ('row R off by one', 'h_row', bytes([0xC6, 0xF8, 0xA8]), bytes([0xC6, 0xF9, 0xA8]),
             lambda b: any(15 in _row_case(b, r, m, an)[0] for r, m, an in rows[:4])),
            ('ink not masked by the owners', 'pattern.neg_ink', bytes([0xA2]), bytes([0x00]), commit_caught),
            ('a sprite never shown', 'show.neg_show', bytes([0xED, 0x79]), bytes([0x00, 0x00]), commit_caught),
            ('an old sprite never hidden', 'commit.neg_free', bytes([0xED, 0x92, 0x34]), bytes([0x00, 0x00, 0x00]),
             lambda b: commit_caught(b, twice=True)),
            ('V_MAPPED never set', 'dmap', bytes([0x32, V_MAPPED & 255, V_MAPPED >> 8]), bytes([0x00, 0x00, 0x00]),
             lambda b: any(_row_case(b, r[:26] + [1] + r[27:], m, an)[3].unsafe for r, m, an in rows[:6]))):
        if sym not in patch.syms:                   # the Enhanced build has no 4-bit pattern (pat8: enh_tests)
            continue
        broken = _broken(patch, sym, old, new)
        caught = test(broken)
        c[what + ' negative detected' if caught else what + ' negative missed!'] += 1
    for what, old, new in (('paging port', bytes([0x01, 0xFD, 0x7F]), bytes([0x01, 0xFD, 0x13])),   # LD BC,0x13FD
                           ('paging R', bytes([0xC6, 0xF5]), bytes([0xC6, 0xF6]))):               # RLEAVE -11 -> -10
        broken = _broken(patch, 'h_pg3', old, new)
        d, _, iok = _pg_case(broken, 0xBF26, *_pg_state(random.Random(11), 0xBF26))
        caught = not iok if what == 'paging port' else 15 in d
        c[what + ' negative detected' if caught else what + ' negative missed!'] += 1
    for what, sym, old, new, pc, iff, tick in (
            ('pace count not zeroed', 'pace.neg_zero', bytes([0xAF, 0x32, TICK & 255, TICK >> 8]),
             bytes([0xAF, 0x00, 0x00, 0x00]), COMMIT, 1, PACE_K),              # XOR A / LD (TICK),A -> NOPs
            ('pace speed', 'h_commit', bytes([0xED, 0x91, 0x07, 0x03]), bytes([0xED, 0x91, 0x07, 0x02]),
             COMMIT, 0, 0),                                                     # NEXTREG 7,3 -> 7,2
            ('script speed', 'h_slow', bytes([0xED, 0x91, 0x07, 0x00]), bytes([0xED, 0x91, 0x07, 0x03]),
             0x70CB, 1, 0),                                                     # NEXTREG 7,0 -> 7,3
            ('sound speed', 'h_snd', bytes([0xED, 0x91, 0x07, 0x00]), bytes([0xED, 0x91, 0x07, 0x03]),
             0x67C8, 1, 0),
            ('pace no wait', 'pace.neg_halt', bytes([0x76, 0x10]), bytes([0x00, 0x10]),
             COMMIT, 1, 0)):                                                    # HALT -> NOP
        broken = _broken(patch, sym, old, new)
        _, _, t, nr7, halts, _ = _pace_case(broken, pc, iff, tick, 0, random.Random(13))
        caught = (t != 0 if what == 'pace count not zeroed' else halts != PACE_K if what == 'pace no wait'
                  else nr7 != SPEED_OUT[pc])
        c[what + ' negative detected' if caught else what + ' negative missed!'] += 1


def _enh_row(rng, p, kind=None):
    """An Enhanced colours row case: a random row whose source bytes (IX) are in a coloured region, a random table
    there; kind 'wide' (W > CW_MAX), 'n256' (n = 0) or 'full' (every byte written and owned: d8, d9 and the last
    byte's keep 0, animate). -> _row_case's result."""
    regs, mem, animate = _row_state(rng)
    if kind == 'full':
        mem[TAB << 8:(TAB + 2) << 8] = bytes(512)
        regs[4], animate = 0, 1
    if kind == 'wide':
        mem[ROW_N] = rng.randrange(CW_MAX + 1, 60)
    elif kind == 'n256':
        mem[ROW_N] = 0
    hi = rng.choice((0x90, 0x93, 0x9F, 0xE6, 0xFF))
    ix = hi << 8 | rng.getrandbits(8)
    regs[8], regs[9] = ix >> 8, ix & 255
    ct = bytearray(NCT * 0x2000)
    for a in range(ix - 70, ix + 4):
        rg = region_of(a & 0xFFFF, 0)
        if rg is not None:
            for b in range(8):
                ct[ct_at(rg, a & 0xFFFF) + b] = rng.choice((0, rng.randrange(3, 256)))
    d, bad, ok, run = _row_case(p, regs, mem, animate, ct=ct)
    if kind in ('wide', 'n256'):                    # the row's width changed after its place was drawn: the colours
        ok = bytes(run.sc) == bytes(_row_colours(regs, mem, animate, run.ct, 0))   # only (none: the guard)
    return d, bad, ok, run


def _mirror_case(p, rng, hl, c, rows, passes, page6=0, turn=True):
    """h_mirror (0x7C82) against mirror_model: a random table on the picture passes (the even ones) of the set.
    turn False: the facing test says the game does not mirror (the table must not change). -> (register differences,
    RAM differences, the table as the model, runner)."""
    mem = _site_mem(rng)
    t = bytearray(NCT * 0x2000)
    for k in range(0, passes or 256, 2):
        for r in range(rows or 256):
            for i in range(c or 256):
                a = (hl + (k * (rows or 256) + r) * (c or 256) + i) & 0xFFFF
                rg = region_of(a, page6)
                if rg is not None:
                    for b in range(8):
                        t[ct_at(rg, a) + b] = rng.choice((0, rng.randrange(3, 256)))
    run = Runner(p)
    run.ct[:] = t
    run.model.nr[0x56], run.model.nr[0x57] = page6, page6 + 1
    ix = 0x9D18 + 20 * rng.randrange(8)
    face = rng.getrandbits(8)
    mem[ix + 14] = face & 0xDF if turn else face | 0x20
    mem[ix + 3] = rows
    regs = [rng.getrandbits(8) for _ in range(24)] + [0, 0, rng.getrandbits(1), 2]
    regs[12], regs[13], regs[24], regs[25] = 0x6300, 0, MIRROR, 0
    regs[8], regs[9] = ix >> 8, ix & 255
    regs[5] |= 0x20                                 # E bit 5 set: the test is (IX+14) bit 5 as it is
    regs[6], regs[7], regs[3], regs[19] = hl >> 8, hl & 255, c, passes
    ref, ref_w = run.original(mem, regs, MIRROR)
    got, got_w, _ = run.hook(mem, regs, MIRROR)
    if turn:
        mirror_model(t, {}, hl, c, rows, passes, page6)
    sp = got[12]
    bad = [a for a in set(got_w) | set(ref_w) if not (sp - 64 <= a < sp) and got_w.get(a) != ref_w.get(a)]
    return _regs_differ(ref, got), bad, bytes(run.ct) == bytes(t), run


_MIRROR_CASES = ((0x9260, 3, 31, 28, 0), (0x93FE, 3, 5, 4, 0), (0x9FF0, 3, 4, 3, 0), (0xE69C, 5, 30, 12, 0),
                 (0xE69C, 5, 30, 12, 2), (0xF79E, 3, 26, 12, 2), (0xFFF0, 4, 3, 2, 0), (0x9000, 1, 1, 1, 0),
                 (0x9100, 0, 2, 2, 0), (0x9100, 33, 2, 2, 0), (0xC000, 3, 4, 2, 0), (0x9200, 2, 3, 5, 6))


def enh_tests(patch, neg=True):
    """Enhanced colours: random rows (sources in each region, the window's clipping, every shift) and the guard
    edges (W more than CW_MAX, n = 256): the colour plane against _row_colours; commits from random owners and colours
    (some 0): the 8-bit layer against expected8; h_mirror against mirror_model (picture passes, chunk and region
    crossings, out of every region, C = 0 and more than CW_MAX, an odd pass count, a slot-6 bank with no table, the
    facing test saying no); negative controls. -> Counter."""
    import random
    c = Counter()
    rng = random.Random(2026)
    for i in range(240):
        kind = 'wide' if i % 40 == 7 else 'n256' if i % 40 == 9 else 'full' if i % 10 == 3 else None
        d, bad, ok, run = _enh_row(rng, patch, kind)
        if d or bad or not ok or run.model.nr.get(0x50) != 255 or run.view.bad:
            c['enhanced row differs (registers, RAM, plane, colours or slot 0)!'] += 1
        c['enhanced rows'] += 1
    for n in (1, 5, 20, 40):
        regs, mem, data = _commit_state(rng, rng.sample(range(NCELLS), n), 0x38)
        run = Runner(patch, data)
        for i in range(len(run.sc)):
            run.sc[i] = rng.choice((0, 0, rng.randrange(3, 256)))
        d, bad, layer, want, problems, run = _commit_case(patch, regs, mem, data, run)
        if d or bad or problems or layer != want or run.model.nr.get(0x50) != 255:
            c['enhanced commit differs!'] += 1
        c['enhanced commits'] += 1
    for hl, cc, rows, passes, page6 in _MIRROR_CASES:
        for turn in (True, False):
            d, bad, ok, run = _mirror_case(patch, rng, hl, cc, rows, passes, page6, turn)
            if d or bad or not ok or run.model.nr.get(0x50) != 255 or run.view.bad or run.unsafe:
                c['mirror case differs %04X %d %d %d %d %s!' % (hl, cc, rows, passes, page6, turn)] += 1
            c['mirror cases'] += 1
    if not neg:
        return c

    def row_caught(b):
        r2 = random.Random(77)
        return any(not _enh_row(r2, b, 'full' if k % 2 else None)[2] for k in range(40))

    def commit_caught(b):
        r2 = random.Random(78)
        regs, mem, data = _commit_state(r2, r2.sample(range(NCELLS), 10), 0x38)
        run = Runner(b, data)
        for i in range(len(run.sc)):
            run.sc[i] = r2.choice((0, r2.randrange(3, 256)))
        _, _, layer, want, problems, _ = _commit_case(b, regs, mem, data, run)
        return layer != want or bool(problems)

    def mirror_caught(b):
        r2 = random.Random(79)
        return not _mirror_case(b, r2, 0x9260, 3, 31, 4)[2]
    for what, sym, old, new, test in (
            ('a whole byte\'s colours not written', 'cput.neg_col', bytes([0xED, 0xA0]), bytes([0x00, 0x00]), row_caught),
            ('the colours ignored in the pattern', 'pat8.neg_pc', bytes([0x7E]), bytes([0xAF]), commit_caught),
            ('a mirrored row\'s colour not written back', 'crev.neg_mirror', bytes([0x12]), bytes([0x00]),
             mirror_caught)):
        caught = test(_broken(patch, sym, old, new))
        c[what + ' negative detected' if caught else what + ' negative missed!'] += 1
    return c


def unit_tests(patch, states, neg=True):
    """- random composer rows (masks, widths, edge byte on / off, pass on / off, the window's left and right clipping,
      animate or not): the row hook's owner plane and marks against the row model, its registers (R at every refresh
      phase) and RAM against the original's;
    - commits from random marked cells (1 to 30, a full pool at 70, more than NPEND at 90): the sprite layer against
      the plane and the screen (a full pool: the rest of the cells shown by the screen alone, no wrong pixel), the
      palette against the window's attribute; then every figure gone: no sprite left; the room build hides them all;
    - the collected replay states at every caller speed, IFF and refresh phase: the ABI (registers, speed, slots 4
      and 7, I/O, slot 4 and V_MAPPED together whenever interrupts are on);
    - paging, pace and speed cases; the in-game menu; negative controls (broken builds) must fail.
    -> Counter, failure keys ending in '!'."""
    import random
    c = Counter()
    rng = random.Random(1986)
    if not patch.paging_only:
        for i in range(400):
            regs, mem, animate = _row_state(rng)
            regs[15] = rng.choice((0, 1, 126, 127, 128, 129, 254, 255, rng.getrandbits(8)))
            d, bad, ok, run = _row_case(patch, regs, mem, animate)
            if d:
                c['row registers differ!'] += 1
            if bad:
                c['row RAM differs!'] += 1
            if not ok:
                c['row plane or marks differ!'] += 1
            if run.model.io or run.view.bad or run.unsafe or run.model.nr.get(0x54) != 4:
                c['row ports / map / interrupt safety!'] += 1
            c['random rows'] += 1
        for n in (1, 3, 8, 16, 30, 70, 90):
            for attr in (0x38, 0x47, 0x10):
                regs, mem, data = _commit_state(rng, rng.sample(range(NCELLS), n), attr)
                d, bad, layer, want, problems, run = _commit_case(patch, regs, mem, data, _coloured(patch, data, n))
                if d or bad:
                    c['commit registers or RAM differ!'] += 1
                if problems:
                    c['commit sprite problems!'] += 1
                if n <= NSPR and n <= NPEND:
                    if layer != want:
                        c['commit sprite layer differs!'] += 1
                elif any(want.get(k) != v for k, v in layer.items()):
                    c['commit shows a wrong pixel with the pool full!'] += 1
                if layer and (run.model.palette.get(1), run.model.palette.get(2)) != palette_for(attr):
                    c['commit palette differs!'] += 1
                for i in range(6144):                       # the figures gone: no sprite may stay
                    if run.data[i]:
                        run.data[i] = 0
                for i in range(NCELLS):
                    run.data[DIRTY - 0x8000 + i] = 1
                d, bad, layer, want, problems, run = _commit_case(patch, regs, mem, None, run)
                if layer:
                    c['a sprite left when its cell emptied!'] += 1
                c['commit cases'] += 1
                for site in CLEARS:                         # the room build / a picture after sprites were shown
                    regs2 = list(regs)
                    regs2[24] = site
                    run.data[0] = 0xFF
                    run.original(mem, regs2, site)
                    run.hook(mem, regs2, site)
                    if _layer(patch, run)[0][0] or any(run.data[0:6144]) or run.data[V_NFREE - 0x8000] != NSPR:
                        c['room build or picture leaves sprites, owners or used sprites!'] += 1
                    c['clear cases'] += 1
    for pc, regs, mem, data in states:
        if pc not in {a for a, _, _ in patch.sites}:
            continue
        for speed in range(4):
            for iff in (0, 1):
                for refresh in (0, 1, 126, 127, 128, 129, 254, 255):
                    rr = list(regs)
                    rr[15], rr[26] = refresh, iff
                    run = Runner(patch, data)
                    run.model.nr[7] = speed
                    if pc == COMMIT:
                        run.tick = PACE_K
                    ref, ref_w = run.original(mem, rr, pc)
                    got, got_w, _ = run.hook(mem, rr, pc)
                    if _regs_differ(ref, got):
                        c['ABI registers differ!'] += 1
                    sp = got[12]
                    if any(not (sp - 64 <= a < sp) and got_w.get(a) != ref_w.get(a) for a in set(got_w) | set(ref_w)):
                        c['ABI RAM differs!'] += 1
                    m = run.model
                    if (m.nr[7] != SPEED_OUT.get(pc, speed) or m.nr.get(0x54) != 4 or m.nr.get(0x57) != 1 or
                    m.nr.get(0x50, 255) != 255 or
                            run.view.bad or run.unsafe or not io_ok(pc, run.ref_ports.io, m.io)):
                        c['ABI machine state!'] += 1
                    c['ABI cases'] += 1
    for i in range(72):
        pc = PAGING[i % len(PAGING)]
        d, bad, iok = _pg_case(patch, pc, *_pg_state(rng, pc))
        if d:
            c['paging registers differ!'] += 1
        if bad:
            c['paging RAM differs!'] += 1
        if not iok:
            c['paging I/O differs!'] += 1
        c['paging cases'] += 1
    for case in _PACE_CASES:
        _pace_unit(patch, c, rng, *case)
    if not patch.paging_only:
        c.update(menu_tests(patch, states, neg))
    if neg and not patch.paging_only:
        negative_controls(patch, c)
    if getattr(patch, 'enhanced', False):
        c.update(enh_tests(patch, neg))
    return c


MENU_SCRIPT = (('g', 'h'), (), ('2',), (), ('3',), (), ('4',), (), ('5',), (), ('enter',))


def _menu_case(patch, regs, mem, data, script):
    """h_commit from one state with no key and with the keyboard script: -> (registers no key, registers menu,
    effective RAM differences outside the trainers and the dead stack, the trainers' bytes after, run no key, run
    menu)."""
    from . import pausemenu
    runs = []
    for keys in (None, script):
        run = Runner(patch, data)
        run.model.ay[8:11] = b'\x0f\x0c\x0a'
        if keys:
            run.model.keyboard = pausemenu.keyboard(keys, hold=96)
        got, w, _ = run.hook(mem, regs, COMMIT, limit=40000000)
        runs.append((got, w, run))
    (r0, w0, run0), (r1, w1, run1) = runs
    tr = {a for _, a, _, _ in TRAINERS}
    sp = r0[12]
    diff = sorted(a for a in set(w0) | set(w1) if a not in tr and not sp - 64 <= a < sp
                  and w0.get(a, mem[a]) != w1.get(a, mem[a]))
    after = [w1.get(a, mem[a]) for _, a, _, _ in TRAINERS]
    return r0, r1, diff, after, run0, run1


def menu_tests(patch, states, neg=True):
    """The in-game menu at the update (h_commit), from replay states there (and random ones): with G and H held it
    opens; Options; 3, 4 and 5 switch the three trainers on (two of them through slot 7); ENTER resumes. Against the
    same hook with no key: the same registers and R, the same RAM but the trainers' bytes (the screen, the borrowed
    0xBEF0 and the game's stack back), the AY's volumes silenced and put back, the MMU, the display registers and the
    sprite layer back, slot 4 page 4 and slot 7 the game's. The same script again switches them off. The controls: a
    hook that never calls the menu, and a menu that does not map page 4 for the trainers, are caught. -> Counter"""
    import random
    c = Counter()
    rng = random.Random(41)
    cases = [(r, m, d) for pc, r, m, d in states if pc == COMMIT][:2]
    for k in range(2):
        cases.append(_commit_state(rng, rng.sample(range(NCELLS), 6), 0x38))
    want_on = [v for _, _, v, _ in TRAINERS]
    for regs, mem, data in cases:
        mem = bytearray(mem)
        for _, a, _, orig in TRAINERS:
            mem[a] = orig
        r0, r1, diff, after, run0, run1 = _menu_case(patch, regs, mem, data, MENU_SCRIPT)
        name = 'in-game menu'
        if _regs_differ(r0, r1):
            c[name + ': registers or R differ from the hook with no key!'] += 1
        if after != want_on:
            c[name + ': the trainers were not switched on!'] += 1
        if diff:
            c[name + ': RAM differs!'] += 1
        m0, m1 = run0.model, run1.model
        if bytes(m1.ay[8:11]) != b'\x0f\x0c\x0a' or not any(p == 0xBFFD and v == 0 for p, v in m1.io):
            c[name + ': the AY\'s volumes not silenced or not put back!'] += 1
        if any(m1.nr.get(r) != m0.nr.get(r) for r in (0x50, 0x51, 0x52, 0x53, 0x54, 0x55, 0x56, 0x57, 0x15, 0x68,
                                                         0x69, 0x6B, 0x07)):
            c[name + ': MMU, speed or display registers not restored!'] += 1
        if _layer(patch, run1)[0][0] != _layer(patch, run0)[0][0]:
            c[name + ': the sprite layer differs after the menu!'] += 1
        if run1.view.bad or run1.unsafe:
            c[name + ': memory map or interrupt safety!'] += 1
        on = bytearray(mem)
        for _, a, v, _ in TRAINERS:
            on[a] = v
        _, _, _, after2, _, _ = _menu_case(patch, regs, on, data, MENU_SCRIPT)
        if after2 != [v for _, _, _, v in TRAINERS]:
            c[name + ': the trainers were not switched back off!'] += 1
        c[name + ': opened, three trainers on and off, resumed: cases'] += 1
    if neg and cases:
        regs, mem, data = cases[-1]
        mem = bytearray(mem)
        for _, a, _, orig in TRAINERS:
            mem[a] = orig
        for what, sym, old, new in (('in-game menu never called', 'h_commit.neg_pz', bytes([0xCD]), bytes([0x21])),
                                    ('trainers not mapped through slot 7', 't_on', bytes([0xED, 0x91, 0x57, 0x04]),
                                     bytes([0xED, 0x91, 0x57, 0x05]))):
            broken = _broken(patch, sym, old, new)
            after = _menu_case(broken, regs, mem, data, MENU_SCRIPT)[3]
            c[what + ' negative detected' if after != want_on else what + ' negative missed!'] += 1
    return c


# (pc, IFF, tick before, wanted tick after, wanted NR 7 (None: as it came), wanted HALTs, the interrupt counts a tick)
_PACE_CASES = ((COMMIT, 0, 0, 0, 3, 0, True),       # interrupts off: no wait
               (COMMIT, 1, PACE_K, 0, 3, 0, True),
               (COMMIT, 1, 200, 0, 3, 0, True),
               (COMMIT, 1, 0, 0, 3, PACE_K, True),  # waits PACE_K frames
               (COMMIT, 1, PACE_K - 1, 0, 3, 1, True),
               (COMMIT, 1, 0, 0, 3, 8, False),      # interrupts on, none counted: gives up after 8 HALTs
               (0x70CB, 1, 7, 7, 0, 0, True),
               (0x70CB, 0, 0, 0, 0, 0, True),
               (0x67C8, 1, 7, 7, 0, 0, True),
               (TICK_ISR, 0, 5, 6, None, 0, True),
               (TICK_ISR, 0, 255, 255, None, 0, True))   # saturates


def _pace_case(p, pc, iff, tick, speed, rng, counts=True):
    """One speed / tick site through the original and the hook -> (register differences, RAM differences, tick after,
    NR 7 after, HALTs, machine state ok)."""
    regs, mem = _pg_state(rng, pc)
    regs[26] = iff
    run = Runner(p)
    run.halt_ticks = counts
    run.model.nr[7] = speed
    run.tick = tick
    ref, ref_w = run.original(mem, regs, pc)
    got, got_w, n = run.hook(mem, regs, pc)
    sp = got[12]
    bad = [a for a in set(got_w) | set(ref_w) if not (sp - 64 <= a < sp) and got_w.get(a) != ref_w.get(a)]
    m = run.model
    ok = m.nr.get(0x54) == 4 and not run.view.bad and io_ok(pc, run.ref_ports.io, m.io)
    return _regs_differ(ref, got), bad, run.tick, m.nr[7], run.halts, ok


def _pace_unit(p, c, rng, pc, iff, tick, want_tick, want_speed, want_halts, counts):
    for speed in (0, 3):
        d, bad, t, nr7, halts, ok = _pace_case(p, pc, iff, tick, speed, rng, counts)
        if d or bad or not ok:
            c['speed site 0x%04X ABI!' % pc] += 1
        if t != want_tick:
            c['speed site 0x%04X tick!' % pc] += 1
        if nr7 != (speed if want_speed is None else want_speed):
            c['speed site 0x%04X speed!' % pc] += 1
        if halts != want_halts:
            c['pace wait / HALT limit!'] += 1
        c['pace and speed cases'] += 1


def _pg_state(rng, pc):
    """A random state at a paging or speed site: (regs, mem)."""
    mem = _site_mem(rng)
    regs = [rng.getrandbits(8) for _ in range(24)] + [0, 0, rng.getrandbits(1), 2]
    regs[15] = rng.choice((0, 1, 126, 127, 128, 129, 254, 255, rng.getrandbits(8)))
    regs[12], regs[13], regs[24], regs[25] = 0x6300, 0, pc, 0
    if pc == 0x70CB:                                # POP IX: something to pop
        mem[0x6300:0x6302] = bytes([rng.getrandbits(8), rng.getrandbits(8)])
    return regs, mem


def _pg_case(p, pc, regs, mem):
    """One paging site through the original and the hook -> (register differences, RAM differences, I/O ok)."""
    run = Runner(p)
    ref, ref_w = run.original(mem, regs, pc)
    got, got_w, _ = run.hook(mem, regs, pc)
    sp = got[12]
    bad = [a for a in set(got_w) | set(ref_w) if not (sp - 64 <= a < sp) and got_w.get(a) != ref_w.get(a)]
    return _regs_differ(ref, got), bad, io_ok(pc, run.ref_ports.io, run.model.io) and not run.view.bad


# ---------------------------------------------------------------------------------------------- boot check

def _boot_to_game(nextboot, nex, pc, nexload, tail_addr):
    """nextboot.boot to the game's PC, counted only after the start-up tail is reached (the stub may pass the game's
    PC first): its step count (the first step at tail_addr, found by bisecting boot's limit), plus one."""
    lo, hi = 0, 5_000_000                           # boot(limit=lo) never reaches the tail, boot(limit=hi) does
    while hi - lo > 1:
        mid = (lo + hi) // 2
        try:
            nextboot.boot(nex, tail_addr, limit=mid, nexload=nexload)
            hi = mid
        except RuntimeError:
            lo = mid
    return nextboot.boot(nex, pc, nexload=nexload, min_steps=hi + 1)


def boot_check(nex, z80, patch):
    """The converter's loader, with and without NEXLOAD, to the snapshot's PC: registers (R included), the mapped
    48K against the (patched) snapshot (the start-up tail excepted), the banks not mapped, the engine's banks and
    the alt ROM image with the register block. patch: the build's (paging_only for the plain build). -> [problem]."""
    from . import nextboot, z80tonex as zt
    s = zt.Z80Snapshot(str(z80))
    slot1 = patch.slot1 if patch else None
    probe = zt.build_tail(s, 0x8000, slot1, patch is not None)[0]
    tail_addr = zt.choose_tail_addr(s, len(probe), None, True)[0]     # keep_printer_buffer: never 0x5B00
    tail, _, _, block = zt.build_tail(s, tail_addr, slot1, patch is not None)
    if patch:
        copy.copy(patch).apply(s)
    want = {0: s.a, 1: s.f, 2: s.bc >> 8, 3: s.bc & 255, 4: s.de >> 8, 5: s.de & 255, 6: s.hl >> 8, 7: s.hl & 255,
            8: s.ix >> 8, 9: s.ix & 255, 10: s.iy >> 8, 11: s.iy & 255, 12: s.sp, 14: s.i, 15: s.r, 16: s.a_, 17: s.f_,
            18: s.bc_ >> 8, 19: s.bc_ & 255, 20: s.de_ >> 8, 21: s.de_ & 255, 22: s.hl_ >> 8, 23: s.hl_ & 255,
            26: s.iff1, 27: s.im}
    bad = []
    banks, _, _ = nextboot.load_nex(str(nex))
    for b in (1, 3, 4, 6, 7):
        if b != s.port7ffd & 7 and bytes(banks[b]) != bytes(s.banks[b]):
            bad.append(('unmapped bank', b))
    image = None
    if patch:
        for b, data in patch.extra_banks.items():
            if bytes(banks[b]) != bytes(data):
                bad.append(('extra bank', b))
        rp = copy.copy(patch)
        page = bytearray(patch.page)
        page[patch.regblock - 0x2000:patch.regblock - 0x2000 + len(block)] = block
        rp.page = bytes(page)
        image = bytes(nextboot.alt_image(rp))
    for nexload in (False, True):
        st = _boot_to_game(nextboot, str(nex), s.pc, nexload, tail_addr)
        bad += [('loader', nexload) + tuple(x) for x in st['bad']]
        bad += [('register', nexload, i, v, st['R'][i]) for i, v in want.items()
                if (bool(st['R'][i]) != bool(v) if i == 26 else st['R'][i] != v)]
        for a in range(0x4000, 0x10000):
            if tail_addr <= a < tail_addr + len(tail):
                continue
            v = _read(s.banks, s.port7ffd, a)
            if st['mem'][a] != v:
                bad.append(('RAM', nexload, hex(a), v, st['mem'][a]))
                if len(bad) > 20:
                    return bad
        if image is not None and bytes(st['alt'][1]) != image:
            bad.append(('alt ROM image', nexload))
    return bad


# ---------------------------------------------------------------------------------------------- the .nxc
# The release tapes a player may have that load to the recording's start state (each tried with nxc.add_target: it
# gives every build byte for byte; probes/tapes.py in the work folder): (file name, SHA-256).
TAPES = ()
TAPE_RESIDUAL = 0x800                   # not-address: the start state's bytes no tape block holds, at most
LOADING = None                          # the loading picture as the tapes hold it (SHA-256), when one is known
TESTED = ('Verified against its two recordings (the whole replays identical: every hook, the owner plane and the '
          'sprite layer); not yet played on a ZX Spectrum Next.')
NOTES = ('G and H together in play: the in-game menu (resume; Options: Infinite energy, No weight limit and No locked '
         'doors on and off). The moving characters are hardware sprites in the room\'s own colours, in front of the '
         'unchanged screen: the look as released, without the slowdown. Both parts of the game are in the 128K release.')


def _poke_at(ad):
    """A trainer's address -> (bank, offset): 0x4000-0x7FFF bank 5, 0x8000-0xBFFF bank 2."""
    return (5, ad - 0x4000) if ad < 0x8000 else (2, ad - 0x8000)


def _loading(tape, nxc):
    """-> the offset in the tape file of the loading picture (the 6,912 bytes after its screen block's flag), or None."""
    if LOADING is None:
        return None
    for at, n in nxc.tape_blocks(tape, nxc.kind_of_name('t.tzx' if tape[:7] == b'ZXTape!' else 't.tap')):
        if n == 6914 and hashlib.sha256(tape[at + 1:at + 6913]).hexdigest() == LOADING:
            return at + 1
    return None


def package(a, z80, out, name, spr, rep, say, colours=None, toggles=None, checks=None, needs=()):
    """The .nxc: nxcout.make's for the start snapshot (the trainers from GAME.pok), then each trainer checked against
    the game's code and every build (it changes only its own byte), INF1 tested / hardware / notes, and every release
    tape of TAPES found beside --tape or beside the snapshot as one more file it accepts, each checked to give the
    build and every trainer's build byte for byte."""
    from . import nxc, nxcout
    dst = Path(nxcout.make(a, z80, out, name, spr, rep, say, colours, toggles, checks, needs))
    from . import z80tonex as zt
    game, want = Path(z80).read_bytes(), Path(spr).read_bytes()
    snap = zt.Z80Snapshot(str(z80))
    for tname, ad, on, off in TRAINERS:
        b, at = _poke_at(ad)
        if snap.banks[b][at] != off:
            raise ValueError('%s: the game\'s byte at %04X is not the one the trainer replaces' % (tname, ad))
    f = dst.read_bytes()
    got = {n.lower(): n for _flags, n, _p in nxc.trainers(f)}
    if sorted(got) != sorted(t[0].lower() for t in TRAINERS):
        raise ValueError('the .nxc\'s trainers are %s, not this engine\'s' % sorted(got))
    f = nxc.set_field(f, game, 'cheats_source', 'found in this release\'s code at the places of Fairlight 1\'s trainers '
                                                  '(the same author\'s engine) and seen running in the recordings')
    f = nxc.set_field(f, game, 'hardware', 'Untested on a physical Next.')
    f = nxc.set_field(f, game, 'tested', TESTED)
    f = nxc.set_field(f, game, 'notes', NOTES)
    f = nxc.set_field(f, game, 'main_line', 'none')   # one colour a room: the sprite build is the game; no on/off line
    if colours:                                         # owner, 2026-12-09: Enhanced colours ON / OFF (OFF: the sprite build)
        f = nxc.set_field(f, game, 'notes', NOTES + ' Enhanced colours ON: the characters in the Fairlight series\' '
                                                    'painted colours (8-bit sprites); OFF: as released.')

    def check(src, label):
        if nxc.apply(f, game=src) != want:
            raise ValueError('applied to %s the .nxc does not give the build' % label)
        for tname, ad, on, off in TRAINERS:
            exp = {k: bytearray(v) for k, v in nxc.nex_banks(want).items()}
            b, at = _poke_at(ad)
            if exp[b][at] != off:
                raise ValueError('%s: the build\'s byte at %04X is not the game\'s' % (tname, ad))
            exp[b][at] = on
            if {k: bytes(v) for k, v in exp.items()} != nxc.nex_banks(nxc.apply(f, game=src, chosen=(got[tname.lower()],))):
                raise ValueError('applied to %s the trainer %s changes more than its own byte' % (label, tname))
    check(game, 'the start snapshot')
    sha = lambda b: hashlib.sha256(b).hexdigest()
    known = {}
    for n, h in TAPES:
        known.setdefault(h, n)
    given = [Path(t) for t in (getattr(a, 'tape', None) or [])]
    found = []
    for t in given:
        if sha(t.read_bytes()) not in known:
            raise ValueError('--tape %s is not a release this engine knows (TAPES in nexclash/fairlight_2.py)' % t.name)
        found.append((t, t.read_bytes()))
    folders = {t.parent for t in given} or {Path(z80).parent, Path(z80).parent / 'tapes'}
    for folder in sorted(folders):
        for tname, h in TAPES:
            t = folder / tname
            if t.is_file():
                data = t.read_bytes()
                if sha(data) == h and all(data != d for _p, d in found):
                    found.append((t, data))
    for _path, data in found:
        tname = known[sha(data)]
        f = nxc.add_target(f, game, data, nxc.kind_of_name(tname.lower()), dict(file=tname, title=TITLE), TAPE_RESIDUAL)
        check(data, tname)
    check(game, 'the start snapshot')
    dst.write_bytes(f)
    say('            trainers: %s (off unless chosen; each changes only its own byte, checked in every build)'
        % ', '.join(sorted(got.values())))
    if found:
        first = found[0][1]
        a.nxcr_media = [str(found[0][0])]                    # the recipe names what a player has: the tape
        at = _loading(first, nxc)
        if at is not None and isinstance(getattr(a, 'nxcr_features', None), dict):
            tid = 'target-%d' % nxc.check_key(f, first).target['index']
            a.nxcr_features['loading-screen'] = dict(
                label='Loading screen', binding='base', effect='display', categories=['loading-screens'],
                description='The tape\'s loading picture: its 6,912-byte screen block (byte %d of %s). The build starts '
                            'in play and does not show it. Mapped for export from the player\'s tape; preview only.'
                            % (at, known[sha(first)]),
                source='nexclash/fairlight_2.py: LOADING', verification='Load the tape and compare the picture.',
                mapped={'loading-screen': dict(label='Loading screen', kind='loading-screens', access='preview',
                                               file='loading-screen.png', codec='nxc.spectrum-loading-screen@1',
                                               params=dict(source='first-original', offset=at, sha256={tid: LOADING}),
                                               spans=[])})
        say('            also accepts %d tape(s): %s; each gives the build and every trainer\'s build byte for byte (%d '
            'bytes in all)' % (len(found), ', '.join(known[sha(d)] for _p, d in found), len(f)))
    else:
        say('            accepts the start snapshot only: no release tape (TAPES) was given with --tape or found beside '
            'the snapshot')
    return str(dst)


# ---------------------------------------------------------------------------------------------- the recipe
# Every graphic the object pass draws (0x8C49: IX+2 width in pixels, IX+3 height, IX+4/5 the pointer), from both
# recordings, and the ones the object type tables (bank 5, 0x7768-0x7A1D) name that neither drew (probes/graphics.py
# in the work folder): (address, bank at 0xC000 for 0xC000 up, width, height, drawn for an object with a behaviour,
# byte 14 != 0). Each is a picture of width x height (a bit a pixel, rows top to bottom) followed by its mask of the
# same size (a set bit keeps the background). Graphics at 0xC000 up are bank 0's for part 1 and bank 1's for part 2
# (the script pages the part's bank there).
GRAPHICS = (
    (0x8FEC, 2, 24, 14, 0), (0x9040, 2, 16, 11, 0), (0x906E, 2, 16, 7, 1), (0x908A, 2, 16, 10, 0), (0x90B2, 2, 16, 10, 0),
    (0x90DA, 2, 16, 7, 0), (0x90F6, 2, 24, 29, 0), (0x91A4, 2, 16, 7, 0), (0x91C0, 2, 16, 5, 1), (0x91D4, 2, 16, 16, 0),
    (0x9214, 2, 16, 10, 0), (0x923C, 2, 16, 9, 0), (0x9260, 2, 24, 31, 1), (0x931A, 2, 24, 31, 1), (0x93D4, 2, 24, 31, 1),
    (0x948E, 2, 24, 31, 1), (0x9548, 2, 24, 31, 1), (0x9602, 2, 24, 31, 1), (0x96BC, 2, 24, 31, 1), (0x9776, 2, 24, 31, 1),
    (0x9830, 2, 24, 31, 1), (0x98EA, 2, 24, 31, 1), (0x99A4, 2, 24, 31, 1), (0x9A5E, 2, 24, 31, 1), (0x9B18, 2, 24, 31, 1),
    (0x9BD2, 2, 24, 31, 1), (0xE69C, 0, 40, 30, 1), (0xE7C8, 0, 40, 30, 1), (0xE8F4, 0, 40, 30, 1), (0xEA20, 0, 40, 30, 1),
    (0xEB4C, 0, 40, 30, 1), (0xEC78, 0, 40, 30, 1), (0xEDA4, 0, 24, 23, 0), (0xEE2E, 0, 24, 23, 0), (0xEEB8, 0, 24, 20, 0),
    (0xEF30, 0, 24, 36, 0), (0xF008, 0, 32, 40, 0), (0xF148, 0, 24, 31, 0), (0xF202, 0, 32, 25, 0), (0xF2CA, 0, 24, 24, 0),
    (0xF35A, 0, 24, 17, 0), (0xF3C0, 0, 16, 33, 0), (0xF444, 0, 16, 28, 0), (0xF4B4, 0, 24, 34, 0), (0xF580, 0, 16, 32, 0),
    (0xF600, 0, 16, 23, 0), (0xF65C, 0, 16, 23, 0), (0xF6B8, 0, 40, 23, 0), (0xF79E, 0, 24, 26, 1), (0xF83A, 0, 24, 26, 1),
    (0xF8D6, 0, 24, 26, 1), (0xF972, 0, 24, 26, 1), (0xFA0E, 0, 24, 26, 1), (0xFAAA, 0, 24, 26, 1), (0xFB46, 0, 24, 21, 1),
    (0xFBC4, 0, 16, 14, 0), (0xFBFC, 0, 16, 12, 0), (0xFC2C, 0, 16, 14, 0), (0xFC64, 0, 32, 24, 0), (0xFD24, 0, 24, 20, 0),
    (0xFD9C, 0, 24, 51, 1), (0xFECE, 0, 24, 51, 1), (0xE4E0, 1, 24, 14, 0), (0xE536, 1, 24, 14, 0), (0xE58A, 1, 24, 9, 1),
    (0xE5C0, 1, 24, 9, 1), (0xE5F6, 1, 24, 32, 1), (0xE6B6, 1, 24, 32, 1), (0xE776, 1, 24, 32, 1), (0xE836, 1, 24, 32, 1),
    (0xE8F6, 1, 24, 32, 1), (0xE9B6, 1, 24, 32, 1), (0xEA76, 1, 24, 15, 0), (0xEAD0, 1, 24, 15, 0), (0xEB2A, 1, 24, 15, 0),
    (0xEB84, 1, 40, 27, 1), (0xEC92, 1, 40, 27, 1), (0xEDE0, 1, 24, 16, 0), (0xEE40, 1, 24, 16, 1), (0xEEA0, 1, 16, 32, 1),
    (0xEF20, 1, 16, 32, 1), (0xEFA0, 1, 24, 37, 1), (0xF07E, 1, 24, 37, 1), (0xF15C, 1, 24, 37, 1), (0xF23A, 1, 24, 37, 1),
    (0xF318, 1, 24, 37, 1), (0xF3F6, 1, 24, 37, 1), (0xF4D4, 1, 16, 13, 0), (0xF508, 1, 40, 34, 0), (0xF65C, 1, 16, 23, 0),
    (0xF6B8, 1, 40, 23, 1), (0xF79E, 1, 24, 26, 1), (0xF83A, 1, 24, 26, 1), (0xF8D6, 1, 24, 26, 1), (0xF972, 1, 24, 26, 1),
    (0xFA0E, 1, 24, 26, 1), (0xFAAA, 1, 24, 26, 1), (0xFC64, 1, 32, 24, 0), (0xFD24, 1, 24, 20, 0), (0xFD9C, 1, 24, 51, 1),
    (0xFECE, 1, 24, 51, 1),
)
FILLS_AT, FILLS = 0x6340, 19            # the room drawing's fill patterns (8 x 32, bank 5): fill k uses pattern k


def _spans(addr, bank, n):
    """Spans of n bytes from addr: bank 5 below 0x8000, bank 2 below 0xC000, else the named bank at 0xC000."""
    out = []
    while n:
        if addr >= 0xC000:
            b, base = bank, 0xC000
        else:
            b, base = (5, 0x4000) if addr < 0x8000 else (2, 0x8000)
        k = min(n, base + 0x4000 - addr)
        out.append(dict(bank=b, offset=addr - base, length=k))
        addr, n = addr + k, n - k
    return out


def features(snap):
    """a.nxcr_features: where the game's graphics, fills and music are in the build's banks, read from this snapshot.
    Everything is access 'preview': nothing has been put through the Workbench for this game."""
    src = 'nexclash/fairlight_2.py: features'
    figs, objs = {}, {}
    for addr, bank, w, h, animate in GRAPHICS:
        part = '' if addr < 0xC000 else ' (part %d)' % (bank + 1)
        key = 'graphic-%04x' % addr + ('' if addr < 0xC000 else '-b%d' % bank)
        (figs if animate else objs)[key] = dict(
            label='Graphic %04X%s, %d x %d' % (addr, part, w, h), kind='sprites',
            access='preview', file=key + '.png', codec='nxcr.mono@1', params=dict(width=w, height=2 * h),
            spans=_spans(addr, bank, 2 * (w // 8) * h),
            notes='The picture (the top %d lines) then its mask (the bottom %d): a set mask bit keeps what is behind. The '
                  'game draws it at any pixel and mirrors it for the other facing.%s' % (
                      h, h, ' Bank %d, paged at 0xC000 while part %d is played.' % (bank, bank + 1) if addr >= 0xC000
                      else ''))
    return {
        'pause-menu': dict(label='In-game menu', binding='base', effect='input',
                           description='G and H together in play: the shared NexClash menu. ENTER resumes; Options switches '
                                       'Infinite energy, No weight limit and No locked doors on and off in the running game.',
                           source='asm/pause; asm/fairlight_2_hooks.asm',
                           verification='Open it in play, switch each trainer on and off, resume.'),
        'figures': dict(label='Characters and objects that act', binding='base', effect='display',
                        categories=['sprites', 'animations', 'masks'],
                        description='%d graphics drawn for objects with a behaviour (record byte 14 not 0): the player, the '
                                    'creatures in every frame, and the things that move or can be pushed. The build shows '
                                    'these objects as hardware sprites in front of the unchanged screen, in the room\'s ink '
                                    'and paper.' % len(figs), source=src,
                        verification='Export a sheet and compare it with the figures in play; preview only.', mapped=figs),
        'objects': dict(label='Furniture and items', binding='base', effect='display', categories=['sprites', 'masks'],
                        description='%d graphics drawn for objects without a behaviour (furniture, fittings and the items '
                                    'that are picked up), or named by the object type tables and not drawn in the '
                                    'recordings. They stay on the screen as the game draws them.' % len(objs), source=src,
                        verification='Export a sheet and compare it with a room in play; preview only.', mapped=objs),
        'rooms': dict(label='Rooms and their colours', binding='base', effect='display', categories=['maps', 'playfields'],
                      description='The rooms are drawn by the game\'s script (the interpreter at 0x6CB1: commands from 0xC0 '
                                  'up, lines and fills below) into a back buffer at 0xA100, then copied to the screen with '
                                  'their attributes (0x6A2F, the window block copy). Each room has one attribute for its '
                                  'whole play window (the recordings: 0x38, 0x30, 0x28, 0x20 and 0x10). Part 1\'s script is '
                                  'in bank 0, part 2\'s in bank 1. Not mapped: no codec for the script yet.', source=src,
                      verification='Compare a room in play with its colour; the build reads it from 0x5990.'),
        'fills': dict(label='Floor and wall fill patterns', binding='base', effect='display', categories=['tiles', 'playfields'],
                      description='The %d patterns the rooms\' floors and wall faces are filled with, each 8 x 32 pixels, '
                                  'a byte a row, repeated over the area the room drawing fills.' % FILLS, source=src,
                      verification='Export the sheet and compare a floor in play; preview only.',
                      mapped={'fill-patterns': dict(label='Fill patterns, %d of 8 x 32' % FILLS, kind='tiles',
                                                    access='preview', file='fill-patterns.png', codec='nxcr.mono@1',
                                                    params=dict(width=8, height=32 * FILLS),
                                                    spans=[dict(bank=5, offset=FILLS_AT - 0x4000, length=32 * FILLS)],
                                                    notes='Pattern k is lines 32k to 32k + 31.')}),
        'pictures': dict(label='Pictures between the parts', binding='base', effect='display', categories=['title'],
                         description='Full-screen pictures drawn by bank 4\'s routine at 0xC000 (its functions 1 to 3, '
                                     'through 0xBF43 / 0xBF47 / 0xBF4B; the end of part 1\'s in the recordings). Not '
                                     'mapped: no codec yet for a picture drawn by code.', source=src,
                         verification='Compare it with the end of part 1 in play.'),
        'hud': dict(label='Energy, items and messages', binding='base', effect='display', categories=['hud', 'inventory', 'fonts'],
                    description='The top of the screen (character rows 0 to 2): the energy, the carried items and the '
                                'messages, printed by the game\'s own routines (0x69E8, 0x6A16, 0x6D4A, 0x7478, 0x750A). '
                                'Nothing of its own to map.', source=src,
                    verification='Compare the top rows with the game in play.'),
        'music': dict(label='128K music', binding='base', effect='audio', categories=['music'],
                      description='The AY player and its data in bank 3, called every frame by the interrupt handler '
                                  '(0xBF06: CALL 0xC01D with bank 3 paged). The beeper sounds are the ROM\'s BEEPER, from '
                                  'the script (0x67C8). Not mapped: no codec for this player yet.', source=src,
                      verification='Listen to the music in play.'),
    }


# ---------------------------------------------------------------------------------------------- auto

def auto(a, z80, name, out, say):
    """Plain build (the original, its paging writes sent to 0x7FFD, no slowdown) and the sprite build, boot checks,
    the differential verify on each `a.rzx` (`a.quick` = frames; the whole recording in chunks side by side,
    nexclash/chunkverify.py), unit tests with the negative controls. -> True on PASS."""
    from . import z80tonex as zt
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for key, value in dict(publisher=PUBLISHER, title=TITLE).items():
        if not getattr(a, key, None):
            setattr(a, key, value)
    say('Game      : %s' % name)
    say('Engine    : fairlight_2 (the moving characters as hardware sprites in front of the unchanged screen; G+H: '
        'the in-game menu with three trainers)')
    a.tape_packager = package
    a.nxcr_features = features(zt.Z80Snapshot(str(z80)))
    ok = True
    patches = {}
    builds = [('Plain', '', dict(paging_only=True)), ('Sprites', '_sprites', {})]
    paint = getattr(a, 'paint', None) or os.environ.get(PAINT_ENV)
    if paint:                                   # Enhanced colours: only with the paint library export
        builds.append(('Enhanced', '_enhanced', dict(enhanced=True, paint=paint)))
    for label, suffix, kw in builds:
        nex = out / (name + suffix + '.nex')
        patch = patches[label] = FairlightIIPatch(**kw)
        zt.convert(str(z80), str(nex), quiet=True, patch=patch, keep_printer_buffer=True)
        bad = boot_check(nex, z80, patch)
        ok &= not bad
        say('%-10s: %s %s boot %s' % (label, nex.name, hashlib.md5(nex.read_bytes()).hexdigest(),
                                      'OK' if not bad else str(bad[:3])))
        if label == 'Enhanced':
            say('            paintings %s; table %s' % (dict(patch.paint_rep), dict(patch.table_rep)))
    colours = ({'Enhanced': {'default': name + '_enhanced.nex', 'loading': None}} if 'Enhanced' in patches
               else {})                         # the menu: Enhanced colours [OFF]
    (out / (name + '_outputs.json')).write_text(json.dumps(dict(default=name + '_sprites.nex', plain=name + '.nex',
                                                                colours=colours), indent=1) + chr(10))
    if getattr(a, 'nxcr_features', None):
        say('Recipe    : %d features, %d mapped assets' % (len(a.nxcr_features), sum(
            len(f.get('mapped', {})) for f in a.nxcr_features.values())))
    for label in [k for k in ('Sprites', 'Plain', 'Enhanced') if k in patches]:
        patch, plain = patches[label], label == 'Plain'
        tag = {'Sprites': '', 'Plain': '(plain) ', 'Enhanced': '(enhanced) '}[label]
        states = []
        for rec in list(getattr(a, 'rzx', None) or []):
            quick = getattr(a, 'quick', None)
            if quick and quick < 20000:
                c, ex, st = verify(patch, rec, stop=quick, collect=2, progress=lambda s: say('Progress  : ' + s))
            else:
                from . import chunkverify
                c, ex, st = chunkverify.run(verify, patch, rec, stop=quick, collect=2, maxkeys=('most sprites on show',))
            states += st
            failed = {k: v for k, v in c.items() if k.endswith('!')}
            ok &= not failed
            say('Verify    : %s%s %s' % (tag, Path(rec).name, dict(c)))
            for key, value in ex.items():
                say('            %s: %s' % (key, value[:3]))
            (out / (name + {'Sprites': '_', 'Plain': '_plain_', 'Enhanced': '_enhanced_'}[label] + Path(rec).stem +
                    '_verification.json')).write_text(
                json.dumps(dict(counts=c, examples=ex), indent=1, default=str) + chr(10))
        u = unit_tests(patch, states, neg=True)
        ok &= not any(v for k, v in u.items() if k.endswith('!'))
        say('Unit      : %s%s' % (tag, dict(u)))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return bool(ok)


if __name__ == '__main__':
    import sys
    build(sys.argv[1], sys.argv[2], plain='--plain' in sys.argv[3:])
