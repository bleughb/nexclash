"""El Capitan Trueno (Dinamic, 1990, 48K, part 1), engine 'trueno': the contributor's conversion, release 1.2, as a toolkit build.

The game composes each view in a back buffer. A data patch points its plotter's "behind the foreground" map at bytes that are all set, so
it saves and restores scenery as ever and draws no figure; the hooks (asm/trueno_hooks.asm) note each figure and show it as sprites, and
put the game's own foreground cells on Layer 2 with priority over the sprites. One hook code, two kinds of build:

  own pictures (default)   figures cut from the player's copy at start-up (startpics), in the game's own colours; Spanish and English
  the contributor's look   his redrawn figures, scenery, title, portraits, sword and third language, read from a folder of the user's
                           own (env NEXCLASH_TRUENO_ART, or art=...); FILES says what each file is. None of it is in the repository.
                           `python -m nexclash.trueno unpack RELEASE.nex FOLDER` writes the folder from his release 1.2.
"""
import collections
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, lookcheck, runchecks, scenerypaint, sitetable, spritecheck, startpics, visiblecheck

S = sitetable.load('trueno').site

GAME = 'el_capitan_trueno'
RAM, PAGE = 0x4000, 0x2000                      # not-address: the ROM's size, a Next page
ALT_PAGE, HOOK_PAGE, PAT_PAGE = 24, 26, 28      # not-address: as in the asm
L2_PAGE, SCENERY_PAGE, TITLE_PAGE, PORTRAIT_PAGE, STORE_PAGE, COLOUR_PAGE = 54, 60, 74, 76, 77, 78      # not-address: as in the asm
TAIL_ADDR = S('local.build.tail')                              # written before it is read over the whole recording
LISTS, LISTS_END, FULL_MAP, ROM_END = 0x3AFC, 0x3CC8, 0x3CC8, 0x3D00       # not-address: alt ROM: menu lists and glyphs, the all-ones map
SDIR, FDIR, BLINK, FRAMES = 0x1200, 0x1A00, 0x1C00, 220                    # not-address: as in the asm
ST_STW, ST_LANG = 0x1200, 0x1210                # not-address: as in the asm
CMP = hooklib.CMP_R
TABLE, FONT, BUFFER, ATTRS, CLEAN, MAP = S('local.fig.table'), S('local.text.font'), S('local.fg.work_pixels'), S('local.fg.work_attrs'), S('local.fg.clean_attrs'), S('local.fg.cell_map')
ENTRY, FLAGS, MODE = S('local.fig.plot.main'), S('local.copy.flags'), S('local.screen.mode')

# the figures' frames (the notes, whole recording, and the frames beside them in the same poses)
SHOWN = tuple(range(126)) + (156, 157, 161, 162, 192, 209)
KNIFE = 32
BODY, INSIDE, OUTLINE = 15, 2, 8               # sprite palette entries: white ink, the small gaps (black), the line (black)
BLACK, RED, YELLOW = 8, 10, 14                  # palette entries: 0 clear, 8 solid black (the outline), else the game's ink + 8 when bright
SMALL = 40                                      # not-address: dots of an enclosed place that is still the figure's own inside
COLOURS16 = (0x00, 0x02, 0x00, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)       # not-address: RGB332
GREYS = (0x24, 0x01, 0x49, 0x00)                # not-address: two greys of the hidden portraits, 9 bits each

JP = {S('local.fig.plot.main'): ('ddcb03', 'e_fig'), S('local.copy.commit.main'): ('2108e6', 'e_cm'), S('local.copy.task.main'): ('3a08e6', 'e_tk'), S('local.copy.shake.main'): ('3f1f32', 'e_shk'),
      S('local.screen.new.main'): ('2160ef', 'e_scr'), S('local.screen.clear.main'): ('210058', 'e_cls'), S('local.copy.attr_source'): ('213cf1', 'e_att'), S('local.screen.code.main'): ('cd0e5e', 'e_end'),
      S('local.menu.show'): ('cdfd5f', 'e_men'), S('local.game.start.main'): ('cd1f98', 'e_go'), S('local.sound.effect'): ('4f8787', 'e_sfx'), S('local.text.glyph.main'): ('26006f', 'e_glyph'),
      S('local.menu.print'): ('cdf05f', 'e_mprt'), S('local.pause.item.main'): ('cd1fe9', 'e_swd'), S('local.screen.fade.main'): ('cd335e', 'e_fade'), S('local.panel.portraits'): ('dd21e9', 'e_por'),
      S('local.render.ready.main'): ('2108e6', 'e_lim'), S('local.wait.delay'): ('1b7ab3', 'e_dly')}
DATA = {S('local.pause.jump_operand'): ('01a5', 'e_mnu'),              # the pause: the operand of its JP
        S('local.plot.map_operand.main'): ('60ef', FULL_MAP), S('local.menu.handler_table_operand'): ('985f', S('local.menu.handlers')), S('local.menu.text_pointer'): ('d15e', LISTS), S('local.menu.colour_byte'): ('a2', b'\xA0')}
CHEATS = {'immortal': {S('local.cheat.lives'): ('77', b'\0')},
          'sword': {a: ('3a34e6', b'\x3E\x03\0') for a in (S('local.cheat.sword_1'), S('local.cheat.sword_2'), S('local.cheat.sword_3'), S('local.cheat.sword_4'))}}

FILES = {       # name: (what it is, what is missing without it, [(page or 'screen', offset, bytes)])
    'figures.bin': ('his figures (heroes, creatures, coins, bursts), normal and hit', 'the game\'s own figures', [(28, 0, 26 * PAGE)]),
    'figures_colour.bin': ('the figures of the second colouring, COLOR ON', 'the menu\'s colour choice', [(78, 0, 5 * PAGE)]),
    'figures_index.bin': ('sizes and places of both sets, their two palettes', 'needed with the two above',
                          [(26, SDIR, 0xB00), (77, 0, 0x1200)]),
    'scenery.bin': ('bushes and scenery cells he redrew without clash, a list a screen', 'the game\'s bushes and scenery', [(60, 0, 8 * PAGE)]),
    'title.bin': ('the title picture and its cells without clash', 'the title: the build starts in the menu',
                  [('screen', 0, 6912), (74, 0, 2 * PAGE)]),
    'portraits.bin': ('the three portraits of the panel, in colour and grey', 'the game\'s portraits, one at a time', [(76, 0, PAGE)]),
    'sword.bin': ('the sword of the pause window', 'the game\'s sword glyphs', [(26, 'swpat', 128)]),
    'texts.bin': ('menu lists in three languages and the Cyrillic glyphs', 'the third language',
                  [(24, LISTS - PAGE, LISTS_END - LISTS), (77, ST_STW, PAGE - ST_STW), ('game', S('local.menu.blank_item'), 38)])}
RELEASE_SWPAT = 0x0D05                          # not-address: the sword's place in his release's hook page

# English words for the game's own (codes: A-Z 0-25, 0-9 26-35, 0x25 copyright, 0x26 space, 0x27 N with a tilde, 0xFF end)
MENU_X, MENU_Y = 0x58, 0x30                     # not-address: the menu's first line, dots
ENGLISH = {'menu': ['1 KEYBOARD', '2 KEMPSTON', '3 SINCLAIR', '4 REDEFINE'],
           'keys': ['UP', 'DOWN', 'LEFT', 'RIGHT', 'FIRE', 'CAPTAIN', 'CRISPIN', 'GOLIATH', 'PAUSE', 'ABORT'],
           'code': (0x58, 'ACCESS CODE'), 'continue': 'CONTINUE',
           'credits': {'PROGRAMA': 'CODE', 'GRAFICOS': 'GRAPHICS', ' Y ': ' AND '}}
CODE_LIST, CREDIT_LIST, KEY_TABLE, CONTINUE = S('local.text.code_list'), S('local.text.credit_list'), S('local.text.key_table'), S('local.text.continue_word')
SWITCH = ('5 IDIOMA ESPA~OL', '5 LANGUAGE ENGLISH')


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def word(m, a):
    return m[a] | m[a + 1 & 0xFFFF] << 8


# ---- the contributor's files ----------------------------------------------------------------------------------------------------

def art_folder(art=None):
    return art if art is not None else os.environ.get('NEXCLASH_TRUENO_ART') or None


def read_art(folder):
    out = {}
    for name, (_what, _without, parts) in FILES.items():
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            raise ValueError('the folder of redrawn pictures has no %s (the build needs all %d files, or no folder)' % (name, len(FILES)))
        with open(path, 'rb') as f:
            out[name] = f.read()
        if len(out[name]) != sum(p[2] for p in parts):
            raise ValueError('%s: %d bytes, expected %d' % (name, len(out[name]), sum(p[2] for p in parts)))
    return out


def unpack(release, folder):
    """The files of FILES, cut from the contributor's release 1.2"""
    from .recolour import banks
    with open(release, 'rb') as f:
        have = banks(f.read())
    page = lambda p: have[p // 2][PAGE * (p & 1):PAGE * (p & 1) + PAGE] if p // 2 in have else bytes(PAGE)       # noqa: E731
    os.makedirs(folder, exist_ok=True)
    game = bytes(RAM) + have[5] + have[2] + have[0]
    for name, (_w, _o, parts) in FILES.items():
        data = b''
        for where, at, n in parts:
            at = RELEASE_SWPAT if at == 'swpat' else at
            if where == 'screen':
                data += have[5][at:at + n]
            elif where == 'game':
                data += game[at:at + n]
            else:
                data += b''.join(page(where + i) for i in range(-(-(at + n) // PAGE)))[at:at + n]
        with open(os.path.join(folder, name), 'wb') as f:
            f.write(data)
    return sorted(FILES)


# ---- the game's own pictures ------------------------------------------------------------------------------------------------------

class Art:
    """Every figure of SHOWN from the game's table: 4 bytes a frame (flags and width, lines, place); at the place one colour byte and the
    lines, or (flag bit 6) a colour byte for every 8 x 8 cell first."""

    def __init__(self, ram):
        self.pics, self.index, self.hits = [], bytearray(b'\xFF' + bytes(7)) * FRAMES, bytearray(2 * FRAMES)
        get = lambda a: ram[a - RAM & 0xFFFF]                  # noqa: E731
        at = 0
        for f in SHOWN:
            t = TABLE + 4 * f
            w, lines, place = get(t) & 31, get(t + 1), get(t + 2) | get(t + 3) << 8
            many = bool(get(t) & 0x40)                         # not-address: the flag of a figure in several colours
            rows = -(-lines // 8)
            if not w or not lines or place < RAM or w > 5 or lines > 64:       # not-address: larger than any figure
                continue
            bits = place + (w * rows if many else 1)
            cells = [[get(place + (r * w + c if many else 0)) for c in range(w)] for r in range(rows)]
            if many and get(t) & 128:                          # not-address: the game has mirrored the dots in place; its
                cells = [row[::-1] for row in cells]           # colour bytes stay, and its painter reads them backwards then
            cols, high = -(-(8 * w + 2) // 16), -(-(lines + 2) // 16)
            n = cols * high
            if at % 64 + 2 * n > 64:                           # not-address: patterns of a page
                at += 64 - at % 64                             # not-address: patterns of a page
            pads = 16 * cols - 8 * w - 2 | 16 * high - lines - 2 << 4
            self.index[8 * f:8 * f + 8] = bytes([at // 64, at % 64 | get(t) & 128, cols, high, 0xFF, 0xFF, pads, 0xFF])       # not-address: a page's patterns
            self.hits[2 * f:2 * f + 2] = bytes([at // 64, at % 64 + n])                                                     # not-address: a page's patterns
            self.pics.append((f, w, lines, bits, many, cells, cols, high, at))
            at += 2 * n
        self.pages = -(-at // 64)                              # not-address: patterns of a page
        self.count = at

    @staticmethod
    def ink(attr):
        """(palette entry normally, when hit)"""
        c = (attr & 7) + (8 if attr & 64 else 0)               # not-address: BRIGHT
        c = BLACK if not c & 7 else c
        return c, YELLOW if c & 7 == 2 else RED


def recipe(art, ram, cmap=None):
    """The figures as steps for the start-up: the game's dots in their colour, a line of black round them, small gaps closed"""
    np = _np()
    line, gap, bit = 64, 32, (1, 2, 4, 8)                               # not-address: canvas bits
    r = startpics.Recipe()
    behind = None
    for f, w, lines, bits, many, cells, cols, high, at in art.pics:
        if at != behind or not at % 128:                       # not-address: patterns of a bank
            r.dest(PAT_PAGE // 2 + at // 128, at % 128 * 128)  # not-address: patterns of a bank, bytes of one
        behind = at + 2 * cols * high
        inks = []
        for row in cells:
            for a in row:
                if art.ink(a) not in inks:
                    inks.append(art.ink(a))
        r.size(8 * w + 2, lines + 2)
        if len(inks) > 4:
            raise ValueError('frame %d has %d colours' % (f, len(inks)))
        if not many:
            r.read(1, bits, w, lines, x=1, y=1)
        else:
            for j, row in enumerate(cells):
                for i, a in enumerate(row):
                    r.read(bit[inks.index(art.ink(a))], bits + 8 * j * w + i, 1, min(8, lines - 8 * j), line=w, x=1 + 8 * i, y=1 + 8 * j)
        raw = np.frombuffer(bytes(ram[bits - RAM:bits - RAM + w * lines]), np.uint8).reshape(lines, w)
        own = (1 << len(inks)) - 1
        gaps = [spot for n, spot in startpics.closed(np.pad(np.unpackbits(raw, axis=1), 1)) if n <= SMALL]
        if gaps:
            r.fill(gaps, own | line, 0, gap)
        cut = [(16 * c, 16 * y) for y in range(high) for c in range(cols)]

        rows = [(1 + 8 * b, 1 + y, v) for (g, y, b), v in sorted((cmap or {}).items()) if g == f and y < lines and b < w and any(v)]

        def end(q, inks=tuple(inks), own=own, cut=cut, rows=rows):
            q.near(own, own | gap | line, line)
            q.map(dict([(bit[i], c[0]) for i, c in enumerate(inks)] + [(gap, INSIDE), (line, OUTLINE)]), 0)
            if rows:
                q.paint(rows)
            q.cut(cut)
            q.map({c[0]: c[1] for c in inks if c[0] != BLACK})     # the hit picture: the same dots, their hit colour
            q.cut(cut)
        r.piece((tuple(inks), cols, high, f if rows else -1), end)
    return r


def layer2_palette():
    out = bytearray()
    for first in (0x80, 0):                                    # not-address: the priority bit
        for c in COLOURS16:
            out += bytes([c, first | (1 if c & 3 else 0)])
    return bytes(out)


def codes(text):
    out = bytearray()
    for ch in text:
        out.append(ord(ch) - 65 if 'A' <= ch <= 'Z' else 0x1A + int(ch) if ch.isdigit() else {'c': 0x25, ' ': 0x26, '~': 0x27, 'n': 0x0D}[ch])
    return bytes(out)


def item(x, y, text):
    return bytes([x, y]) + (text if isinstance(text, bytes) else codes(text)) + b'\xFF'


def items(m, a, n):
    """n printed items of the game from address a: [(x, y, codes)], the address behind"""
    out = []
    for _ in range(n):
        end = m.index(b'\xFF', a + 2)
        out.append((m[a], m[a + 1], bytes(m[a + 2:end])))
        a = end + 1
    return out, a


def texts(m):
    """The menus of a build without the contributor's texts: (alt ROM bytes, store page from ST_STW, game bytes [(address, bytes)])"""
    menu, _ = items(m, S('local.menu.blank_item'), 4)
    spanish = b''.join(item(*i) for i in menu) + item(MENU_X, MENU_Y + 64, SWITCH[0])       # not-address: the fifth line
    english = b''.join(item(MENU_X, MENU_Y + 16 * i, t) for i, t in enumerate(ENGLISH['menu'])) + item(MENU_X, MENU_Y + 64, SWITCH[1])  # not-address: the fifth line
    code, code_end = items(m, CODE_LIST, 2)
    credit, credit_end = items(m, CREDIT_LIST, 5)
    old, new = [], []
    old.append((CODE_LIST, bytes(m[CODE_LIST:code_end])))
    x, t = ENGLISH['code']
    new.append((CODE_LIST, item(x, code[0][1], t) + item(*code[1])))
    lines = []
    for x, y, c in credit:
        n, first = len(c), 4                                   # not-address: half a letter for each letter of difference
        for a, b in ENGLISH['credits'].items():
            first = 8 if c.startswith(codes(a)) else first     # a label before a name: the names stay in line
            c = c.replace(codes(a), codes(b))
        lines.append(item(x + first * (n - len(c)), y, c))
    old.append((CREDIT_LIST, bytes(m[CREDIT_LIST:credit_end])))
    new.append((CREDIT_LIST, b''.join(lines)))
    for i, t in enumerate(ENGLISH['keys']):
        a = word(m, KEY_TABLE + 4 * i)
        was, end = items(m, a, 1)
        old.append((a, bytes(m[a:end])))
        new.append((a, item(was[0][0], was[0][1], t)))
    was, end = items(m, CONTINUE, 1)
    old.append((CONTINUE, bytes(m[CONTINUE:end])))
    new.append((CONTINUE, item(was[0][0], was[0][1], ENGLISH['continue'])))
    for (a, o), (_a, n) in zip(old, new):
        if len(n) > len(o):
            raise ValueError('the English text at %04X is longer than the game\'s' % a)
    old.append((S('local.menu.text_pointer'), LISTS.to_bytes(2, 'little')))
    new.append((S('local.menu.text_pointer'), (LISTS + len(spanish)).to_bytes(2, 'little')))
    store = bytearray(PAGE - ST_STW)
    for i in range(6):
        store[2 * i:2 * i + 2] = (S('local.menu.blank_item')).to_bytes(2, 'little')            # an item without a letter: this build has no colour choice
    at = ST_LANG + 6
    for i, records in enumerate((old, new)):
        store[ST_LANG - ST_STW + 2 * i:ST_LANG - ST_STW + 2 * i + 2] = (PAGE + at).to_bytes(2, 'little')
        data = b''.join(a.to_bytes(2, 'little') + bytes([len(b)]) + b for a, b in records) + b'\0\0'
        store[at - ST_STW:at - ST_STW + len(data)] = data
        at += len(data)
    return spanish + english, bytes(store), [(S('local.menu.blank_item'), bytes([MENU_X, MENU_Y, 0xFF]))]


# ---- the patch -------------------------------------------------------------------------------------------------------------------

class Patch:
    name = 'El Capitan Trueno: figures as sprites, foreground on Layer 2 (the contributor\'s conversion)'
    uses_printer_buffer = True
    tail_addr, max_tail = TAIL_ADDR, 80         # not-address: bytes of the tail
    setup_call = 0xD000                         # not-address: the loader stub's own setup origin
    hook_page_data = b''

    def __init__(self, prof=None, art=None, cheats=(), poke=None, leave=(), cmap=None):
        """art: folder of the redrawn pictures. poke: {label or (label, offset): bytes} in the hooks; leave: sites not patched (tests)"""
        self.cmap = colour_map() if cmap is None else cmap
        self.prof, self.cheats, self.poke, self.leave = prof or load_profile(), tuple(cheats), dict(poke or {}), set(leave)
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.code, setup = (bytearray(bytes.fromhex(h[k])) for k in ('rom', 'page', 'setup'))
        self.org = y['e_fig']
        for k, v in self.poke.items():
            a = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            part, a = (self.rom_code, a - self.org) if a >= self.org else (self.code, a - 0x100)         # not-address: the page code's origin
            part[a:a + len(v)] = v
        folder = art_folder(art)
        self.files = read_art(folder) if folder else None
        self.setup = bytearray(setup)
        self.setup[y['T_ART'] - self.setup_call] = bool(self.files)
        regs = self.org + len(self.rom_code)
        self.slot1, self.altrom = (ALT_PAGE, regs), (self.org, ROM_END)
        if regs + 20 > LISTS or len(self.code) + 0x100 > 0xF00:         # not-address: the page code's room
            raise ValueError('the hooks do not fit')
        self.sites, self.extra_banks, self.start_pictures, self.art = [], {}, None, None

    def pages_of(self, m):
        from .build import rom48
        y, f = self.syms, self.files
        rom = rom48()
        if any(b != 0xFF for b in rom[self.org:ROM_END]):
            raise ValueError('the alt ROM range is not free')
        alt = bytearray(rom[PAGE:RAM])
        alt[self.org - PAGE:self.org - PAGE + len(self.rom_code)] = self.rom_code
        hook, store, more = bytearray(PAGE), bytearray(PAGE), []
        hook[0x100:0x100 + len(self.code)] = self.code         # not-address: the page code's origin
        pages = {}
        put = lambda first, data: pages.update({first + i: data[PAGE * i:PAGE * (i + 1)].ljust(PAGE, b'\0') for i in range(-(-len(data) // PAGE))})  # noqa: E731
        if f:
            put(PAT_PAGE, f['figures.bin'])
            put(COLOUR_PAGE, f['figures_colour.bin'])
            put(SCENERY_PAGE, f['scenery.bin'])
            put(TITLE_PAGE, f['title.bin'][6912:])
            put(PORTRAIT_PAGE, f['portraits.bin'])
            i = f['figures_index.bin']
            hook[SDIR:SDIR + 0xB00], store[:0x1200] = i[:0xB00], i[0xB00:]              # not-address: sizes in FILES
            hook[y['swpat']:y['swpat'] + 128] = f['sword.bin']
            n = LISTS_END - LISTS
            alt[LISTS - PAGE:LISTS_END - PAGE], store[ST_STW:] = f['texts.bin'][:n], f['texts.bin'][n:n + PAGE - ST_STW]
            more = [(S('local.menu.blank_item'), f['texts.bin'][n + PAGE - ST_STW:])]
            pal, col, langs = i[0xB00 + 0x900 + 0x8C0:][:16], 1, 3                      # not-address: the store's layout, COLOR ON
        else:
            self.art = a = Art(m[RAM:])
            if a.pages > L2_PAGE - PAT_PAGE:
                raise ValueError('the figures do not fit: %d pages' % a.pages)
            lists, st, more = texts(m)
            if len(lists) > LISTS_END - LISTS:
                raise ValueError('the menu lists do not fit')
            alt[LISTS - PAGE:LISTS - PAGE + len(lists)], store[ST_STW:] = lists, st
            hook[SDIR:SDIR + len(a.index)], hook[FDIR:FDIR + len(a.hits)] = a.index, a.hits
            store[:len(a.index)], store[0x700:0x700 + len(a.hits)] = a.index, a.hits    # not-address: the store's layout
            pal = bytes(COLOURS16)
            store[0x8C0:0x8D0], col, langs = pal, 0, 2                                  # not-address: the store's layout
            pages.update({SCENERY_PAGE: bytes(PAGE), PORTRAIT_PAGE: bytes(PAGE)})
        for name, v in (('V_COL', col), ('V_LANGS', langs), ('V_SWT', bool(f)), ('V_SPD', 1)):
            hook[y[name]] = v
        state = word(store, ST_STW + 2 * col)
        hook[y['V_STW']:y['V_STW'] + 2] = state.to_bytes(2, 'little')
        pages.update({ALT_PAGE: bytes(alt), HOOK_PAGE: bytes(hook), STORE_PAGE: bytes(store)})
        self.stub_extra = bytes(self.setup) + bytes(pal).ljust(256, b'\0') + layer2_palette() + bytes(GREYS)
        return pages, more

    def apply(self, snap):
        if snap.is128:
            raise ValueError('this patch expects the 48K game')
        m = bytearray(bytes(RAM) + snap.banks[5] + snap.banks[2] + snap.banks[0])
        clean = bytes(m)
        y = self.syms
        self.pages, more = self.pages_of(clean)
        self.page = self.pages[ALT_PAGE]
        table = [(a, bytes.fromhex(o), b'\xC3' + y[e].to_bytes(2, 'little')) for a, (o, e) in JP.items()]
        for a, (o, e) in DATA.items():
            e = y[e] if isinstance(e, str) else e
            table.append((a, bytes.fromhex(o), e if isinstance(e, bytes) else e.to_bytes(2, 'little')))
        for c in self.cheats:
            table += [(a, bytes.fromhex(o), b) for a, (o, b) in CHEATS[c].items()]
        handlers = b''.join(m[S('local.menu.key_handlers.main') + 2 * i:S('local.menu.key_handlers_high') + 2 * i] for i in range(4))
        handlers += b''.join(y[e].to_bytes(2, 'little') for e in (('e_col', 'e_lang') if self.files else ('e_lang',)))
        table.append((S('local.menu.handlers'), bytes.fromhex('3aa361ee2032a36121')[:9], handlers))
        if self.files:
            table.append((S('local.menu.item_count'), b'\x05', b'\x06'))           # six menu items
        self.sites = []
        for a, old, new in table:
            if m[a:a + len(old)] != old:
                raise ValueError('not the El Capitan Trueno this was made from: %04X holds %s, expected %s' % (a, m[a:a + len(old)].hex(), old.hex()))
            if a not in self.leave:
                self.sites.append((a, clean[a:a + len(new)], new))
        self.sites += [(a, clean[a:a + len(b)], bytes(b)) for a, b in more]
        for a, _old, new in self.sites:
            m[a:a + len(new)] = new
        if self.files:
            m[RAM:RAM + 6912] = self.files['title.bin'][:6912]
        else:
            self.menu_line(m, clean)
            self.start_pictures = r = recipe(self.art, clean[RAM:], self.cmap)
            made = {}
            banks = {5: snap.banks[5], 2: snap.banks[2], 0: snap.banks[0]}
            made = made_pages(r, banks, self.art.pages)
            self.pages.update(made)
        self.ram, self.clean = bytes(m), clean
        self.extra_banks = {}
        for p in sorted(self.pages):
            self.extra_banks[p // 2] = self.pages.get(p & ~1, bytes(PAGE)) + self.pages.get(p | 1, bytes(PAGE))
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(m[RAM:0x8000]), bytes(m[0x8000:0xC000]), bytes(m[0xC000:])      # not-address: bank borders

    @staticmethod
    def menu_line(m, clean):
        """The start state shows the menu already printed: its fifth line becomes the language line"""
        yy = MENU_Y + 64                                       # not-address: the fifth line
        text = codes(SWITCH[0])
        for i in range(20):                                    # not-address: cells of the line
            g = FONT + 8 * text[i] if i < len(text) else None
            for k in range(8):
                a = RAM | (yy + k & 0xC0) << 5 | (yy + k & 7) << 8 | (yy + k & 0x38) << 2 | MENU_X // 8 + i
                m[a] = clean[g + k] if g else 0


def made_pages(r, banks, count):
    """The recipe run by its Python twin: the pattern pages"""
    pages = {}
    for b, d in banks.items():
        pages[2 * b], pages[2 * b + 1] = bytearray(d[:PAGE]), bytearray(d[PAGE:])
    for p in range(PAT_PAGE, PAT_PAGE + (count + 1 & ~1)):
        pages[p] = bytearray(PAGE)
    startpics.run(r.bytes_at(0), 0, pages)
    return {p: bytes(pages[p]) for p in range(PAT_PAGE, PAT_PAGE + (count + 1 & ~1))}


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md): the own-pictures build only; a build made from a folder of pictures brings
# its own colours ----------------------------------------------------------------------------------------------------------------

COLOURS = 'docs/profiles/el_capitan_trueno_colours.json'   # a painted colour map; none yet: the game's own cell colours

PAT_PAGES = 19                                             # the pages of the own pictures
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=tuple(range(PAT_PAGE // 2, PAT_PAGE // 2 + (PAT_PAGES + 1) // 2)), count=64 * PAT_PAGES, body=BODY,
                          inside=INSIDE, outline=OUTLINE, bare=()),
            'note': 'key = frame:line,byte of the figure; eight values 1-15, 0 = the default. body = the white ink'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    f, at = k.split(':')
    y, b = at.split(',')
    return int(f), int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    if not os.path.exists(p):
        return {}
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: every figure's dots as the start-up reads them"""
    ram = bytes(peek(a) for a in range(RAM, 0x10000))   # not-address: the whole RAM
    d = hashlib.md5()
    for f, _w, lines, bits, *_rest in Art(ram).pics:
        d.update(bytes([f]) + ram[bits - RAM:bits - RAM + _w * lines])
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'trueno-1: frame:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    """(a stand-in patch with the start-up recipe, {bank: pattern bytes}) of an own-pictures .nex"""
    from types import SimpleNamespace
    from .recolour import banks
    have = banks(nex)
    if have.get(HOOK_PAGE // 2, b'')[0x100:0x140] != bytes.fromhex(load_profile()['hooks']['page'])[:64]:   # not-address: page code
        raise ValueError('not an El Capitan Trueno sprite build of this version')
    ram = bytes(have[5] + have[2] + have[0])
    art = Art(ram)
    r = recipe(art, ram, cmap)
    pages = made_pages(r, {b: have[b] for b in (5, 2, 0)}, art.pages)
    new = {p // 2: pages[p] + pages.get(p + 1, bytes(PAGE)) for p in sorted(pages) if not p & 1}
    return SimpleNamespace(start_pictures=r, art=art), new


def recolour(nex, cmap):
    p, new = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    out, changed = startpics.repaint(nex, p, new)
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint): the figure's frame, and its picture when hit"""
    out = {}
    for f, _w, _l, _b, _m, _c, cols, high, at, *_rest in _build_of(nex)[0].art.pics:
        for kind, first in (('frame', at), ('hit', at + cols * high)):
            out['%s:%d' % (kind, f)] = ('at', [(16 * c, 16 * y, first + y * cols + c) for y in range(high) for c in range(cols)])   # not-address
    return out


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    from . import trueno_verify as V
    out = V.verify(patch, rzx_path, stop, collect, progress)
    verify.last = V.verify.last
    return out


def unit_tests(patch, states, neg=None):
    from . import trueno_verify as V
    return V.unit_tests(patch, states, neg)


# ---- auto --------------------------------------------------------------------------------------------------------------------------

VIS_METHOD = 'figure dots the game\'s own plotter gives, at every copy: how many have no sprite dot in the build'


def make(z80, **options):
    from . import z80tonex as zt
    p = Patch(**options)
    p.apply(zt.Z80Snapshot(z80))
    return p


def auto(a, z80, name, out, say):
    import copy
    from . import trueno_verify as V
    from . import z80tonex as zt
    from .nextboot import check
    say('Game      : %s' % name)
    folder, ok, patch, files = art_folder(), True, None, {'plain': name + '.nex', 'default': name + '_sprites.nex'}
    say('Engine    : trueno (figures as sprites, foreground on Layer 2; %s)' % (
        'the contributor\'s pictures from the user\'s folder' if folder else 'the game\'s own pictures, made at start-up'))
    jobs = [('Plain', '', None, True), ('Sprites', '_sprites', {}, True), ('Option', '_immortal', dict(cheats=('immortal',)), False),
            ('Option', '_sword', dict(cheats=('sword',)), False), ('Option', '_immortal_sword', dict(cheats=('immortal', 'sword')), False)]
    for label, tail, options, _main in jobs:
        path = os.path.join(out, name + tail + '.nex')
        p = Patch(**options) if options is not None else None
        conv = zt.convert(z80, path, None if p else TAIL_ADDR, True, quiet=True, patch=p)
        bad = check(path, z80, copy.deepcopy(p), (conv[1], conv[1] + len(conv[2])))
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path), md5, 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        ok = ok and not bad
        if label == 'Sprites':
            patch = p
            if p.start_pictures:
                same, told = startpics.line(path)
                say(told)
                ok = ok and same
        elif label == 'Option':
            files[tail[1:]] = name + tail + '.nex'
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump(files, f, indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=getattr(a, 'quick', None) or None, collect=2)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['sprite layers compared'] or not c['plots compared']:
            fails['nothing checked'] = 1
        seen = spritecheck.report(runchecks.RUN, verify.last.seen, declared='')
        if not patch.files:
            say('            ' + lookcheck.own(runchecks.RUN, verify.last.own, source='screen'))
        u = V.unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases, %d with an interrupt inside a hook, %d of the frame limiter -> %s' % (
            u['unit cases'], u['interrupts inside a hook'], u['limiter cases'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL'))
        say('Verify    : %s  %d frames; %s; %d plots; %d sprite layers, %d dots, %d without a sprite; %d foregrounds; most figures %d, sprites %d; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[v[2]], v[2]) for v in V.PLACES.values()), c['plots compared'],
            c['sprite layers compared'], c['dots compared'], c['dots without a sprite'], c['foregrounds compared'], c['most figures'],
            c['most sprites'], seen, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in list(ex.items()) + list(V.unit_tests.ex.items()):
            say('            %s: %s' % (k, str(v)[:220]))
        if not i:
            outcomes = {}
            for n, p in V.negatives(lambda **k: make(z80, **k)):
                bad = sorted(k for k in V.unit_tests(p, states, enough=1) if k.endswith('!'))
                if not bad:                                    # seen only in play: the recording's first two screens
                    bad = next((b for b in (sorted(k for k in V.verify(p, r, stop=n)[0] if k.endswith('!')) for n in (700, 2600)) if b), [])   # not-address: frames
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-1] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            ok = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['sprite layers compared'], c['dots without a sprite'], c['dots compared']).get('status') != 'fail' and ok
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
