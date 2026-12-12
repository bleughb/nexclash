"""La Abadia del Crimen (Opera Soft, 1988, 128K): the figures as hardware sprites.

The game shows bank 7's screen and composes every sprite record's rectangle in a buffer, scenery tiles and figures
back to front by depth, then copies it to the screen. The hooks keep one owner bit beside every buffer bit (set by a
figure's opaque bits, cleared by a tile's and by the buffer clear), carry it to a screen-shaped plane at the copy,
and show each 16 x 16 screen cell's figure pixels as a sprite in front of the unchanged screen. Every game byte and
every screen write stay the original's. The hook bytes come from the profile (asm/abadia_del_crimen_hooks.asm,
tools/asm2profile.py); no game data is stored here.
"""
import os
from . import enginekit, hwaddr, sitetable, z80tonex as zt

# Every place in the game comes from its sites table (docs/sites/abadia_del_crimen.json, docs/SITES.md); the points a
# hook meets the original at are those sites plus the replaced instructions' lengths.
T = sitetable.load('abadia_del_crimen')
S = T.site
BANK = hwaddr.BANK_SIZE                 # a 16K bank; the game sees bank 5 at BANK, bank 2 at 2 * BANK, a paged bank above
B2, BX = 2 * BANK, 3 * BANK
UPDATE_OPEN, UPDATE_EXIT = S('local.update.open'), S('local.update.exit')
CLEAR, TILE, FIGURE = S('local.buffer.clear'), S('local.tile.draw'), S('plotter.write')
COPY, ROW = S('local.copy.call'), S('local.copy.row')
DARK1, DARK2, DARK_AND = S('local.dark.fill1'), S('local.dark.fill2'), S('local.dark.and')
WINDOW, ROOM, SPIRAL = S('local.window.clear'), S('local.room.draw'), S('local.spiral')
BANK4, BANK7 = S('local.bank4'), S('local.bank7')
COPY_DONE = COPY + 3                    # back from the copier's CALL

# address: (original bytes, opcode, veneer, kind, what the original does there)
SITES = {
    UPDATE_OPEN: ('ED7B406B', 0xC3, 'h_open', 'update', 'LD SP,(saved SP): the sprite update has a record to draw'),
    UPDATE_EXIT: ('CDDF8D', 0xC3, 'x_out', 'out', 'CALL the bank-4 helper: the update ends'),
    CLEAR: ('6B6213', 0xCD, 'h_clr', 'clear', 'LD L,E / LD H,D / INC DE: a buffer is cleared'),
    TILE: ('D96F2600', 0xCD, 'h_tile', 'tile', 'EXX / LD L,A / LD H,0: a tile into the buffer'),
    FIGURE: ('1AD9A1', 0xCD, 'h_byte', 'figure', 'LD A,(DE) / EXX / AND C: a figure byte into the buffer'),
    COPY: ('CDA88A', 0xCD, 'h_copy', 'copy', 'CALL the copier: a buffer to the screen'),
    ROW: ('E5D9D1', 0xCD, 'h_crow', 'row', 'PUSH HL / EXX / POP DE: one row of that copy'),
    DARK1: ('360013', 0xCD, 'h_dfill', 'dark', 'LD (HL),0 / INC DE: the lamp\'s darkness above its light'),
    DARK2: ('5D5413', 0xCD, 'h_dfill2', 'dark', 'LD E,L / LD D,H / INC DE: the darkness below it'),
    DARK_AND: ('DD7E00', 0xCD, 'h_dand', 'dark', 'LD A,(IX+0): a 4 x 4 block of the darkness'),
    WINDOW: ('06A0326255', 0xC3, 'h_hide1', 'hide', 'LD B,160 / LD (fill),A: the window cleared (from its entry or the JR at 0x5533)'),
    ROOM: ('CDDA8D', 0xCD, 'h_hide2', 'hide', 'CALL the bank-7 helper: the room drawn on the screen'),
    SPIRAL: ('210000', 0xCD, 'h_hide3', 'hide', 'LD HL,0: the spiral wipe'),
}


from .detectors import is_abadia_del_crimen, abadia_del_crimen_load_profile as load_profile   # noqa: E402,F401


def _view(snap):
    """The 64K the game's code sees (ROM zeros; banks 5, 2 and the paged one)."""
    b = snap.banks
    return bytes(BANK) + bytes(b[5]) + bytes(b[2]) + bytes(b[snap.port7ffd & 7])


def _bank(a):
    if not BANK <= a < BX:
        raise ValueError('site %04X is in a paged bank' % a)
    return (5, a - BANK) if a < B2 else (2, a - B2)


def xtab():
    """Four tables of 256: a byte's bit pairs as two 4-bit pixels of value 1."""
    return bytes(((v >> (7 - 2 * k)) & 1) << 4 | ((v >> (6 - 2 * k)) & 1) for k in range(4) for v in range(256))


CODE_PAGE, ROM_PAGE, DATA_PAGE, BACKUP_PAGE, ART_PAGE = 24, 25, 26, 27, 28
STOCK_SITES = {UPDATE_EXIT: SITES[UPDATE_EXIT]}   # the build with the original graphics: the in-game menu's hook alone

# ---- the game's text, and its English --------------------------------------------------------------------------------
# The dialogue: 56 phrases at 0xC000 in bank 3, each a run of word numbers ending 0xFF (0xF9: the next word follows with
# no space; 0xFA-0xFE: one punctuation mark each, the characters at 0x73BB), then the words at 0xC3E8 (the operand of
# 0x7896's LD HL), each ending in a character with bit 7 set. The decoder takes at most 248 words (0xF9 and up are
# codes). 0x96AA holds a byte for each phrase that is not text (kept).
TEXT_BANK = T.data['sites'][[x['name'] for x in T.data['sites']].index('local.text.phrases')]['bank']
PHRASES, WORDS_AT, WORDS_OPERAND = S('local.text.phrases'), S('local.text.words'), S('local.text.words_ld') + 1
TEXT_END = S('local.text.end')          # the end of the Spanish words: the English must end before it
PUNCT = {',': 0xFE, '.': 0xFD, '?': 0xFB}   # the game's own marks ('<' comma, '=' full stop, '?')
MAXWORDS = 249
NPHRASES = 56
# strings printed by 0x8FC5 from the bytes after its CALL, up to 0xFF: a translation has the same length
FIXED = {
    S('local.text.load'): ('CARGA DE SITUACIONES', 'LOAD A SAVED GAME   '),
    S('local.text.tape'): ('PON EL CASSETTE EN MARCHA', 'PRESS PLAY ON THE TAPE   '),
    S('local.text.press_l'): ('PULSA L', 'PRESS L'),
    S('local.text.solved'): ('HAS RESUELTO EL', 'YOU HAVE SOLVED'),
    S('local.text.percent'): ('  0  POR CIENTO', '  0  PER CENT  '),
    S('local.text.inquiry'): ('DE LA INVESTIGACION', 'OF THE INQUIRY     '),
    S('local.text.start'): ('PULSA ESPACIO PARA EMPEZAR', 'PRESS SPACE TO START      '),
    S('local.text.space'): ('         PULSA ESPACIO', '         PRESS SPACE  '),
    S('local.text.read_error'): ('ERROR DE LECTURA', '   READ ERROR   '),
}
# Not translated: 0xAAE0-0xAB3F is a dead copy of 0x8112-0x8171 (nothing refers to it) and 0xAB40 starts a 255-byte
# buffer the game fills (0x70A4); "S:N" at 0x9076 only shows which key answers yes, and the key is read elsewhere.
# the hours of the day: seven fields of 7 at 0x8F93 (the Spanish with joined letters in the font's '-' '.' '/' '>')
HOURS_AT = S('local.text.hours')
HOURS = {'es': ' NOCHE  PRIMA TERCIA  SEXTA  NONA  V>PERASCOM-./>', 'en': ' NIGHT  PRIME  TERCE  SEXT   NONE  VESPERSCOMPLIN'}
FONT_AT = S('local.font')               # 8 bytes a glyph from '-' (0x2D); ' ' is drawn from its own glyph elsewhere
MARKS_AT = S('local.text.marks')        # the five marks phrase codes 0xFA-0xFE print
# The NXC language standard (Fred, El Capitan Trueno; docs/formats/NXCR-EXPORT.md "Original graphics with translations"):
# the patch's default build is English (INF1 game_language=en, game_language_name=English, set by nxcout), every other
# language a SET2 language entry; the original release's identity stays in the target. The release is Spanish.
LANGUAGES = {'es': 'Spanish'}           # the language sets: the release's own text
RELEASE_LANGUAGE = 'es'
ENGLISH = (
    'SECRETUM FINIS AFRICAE, MANUS SUPRA AAA IDOLUM AGE PRIMUM ET SEPTIMUM DE QUATUOR',
    'WELCOME TO THIS ABBEY, BROTHER. I BEG YOU TO FOLLOW ME. SOMETHING TERRIBLE HAS HAPPENED',
    'I FEAR THAT ONE OF THE MONKS HAS COMMITTED A CRIME. I BEG YOU TO FIND HIM BEFORE BERNARD GUI ARRIVES, FOR I DO NOT WISH THE NAME OF THIS ABBEY TO BE STAINED',
    'YOU MUST OBEY MY ORDERS AND THOSE OF THE ABBEY. ATTEND THE OFFICES AND THE MEALS. AT NIGHT YOU MUST BE IN YOUR CELL',
    'LEAVE THE MANUSCRIPT OF VENANTIUS OR I WILL WARN THE ABBOT',
    'GIVE ME THE MANUSCRIPT, BROTHER WILLIAM',
    'YOU ARE LATE, BROTHER WILLIAM',
    'THIS IS YOUR CELL. I MUST GO',
    'I ORDER YOU TO COME',
    'YOU MUST LEAVE THE BUILDING, BROTHER',
    'I WILL WARN THE ABBOT',
    'WE MUST GO TO THE CHURCH, MASTER',
    'WE MUST GO TO THE REFECTORY, MASTER',
    'YOU MAY GO TO YOUR CELLS',
    'YOU HAVE NOT OBEYED MY ORDERS. LEAVE THIS ABBEY FOR EVER',
    'LISTEN, BROTHER, I HAVE FOUND A STRANGE BOOK IN MY CELL',
    'GO INTO YOUR CELL, BROTHER WILLIAM',
    'BERNARD HAS ARRIVED. YOU MUST ABANDON THE INVESTIGATION',
    'SHALL WE SLEEP, MASTER?',
    'WE MUST FIND A LAMP, MASTER',
    'COME HERE, BROTHER WILLIAM',
    'BROTHERS, VENANTIUS HAS BEEN MURDERED',
    'YOU MUST KNOW THAT THE LIBRARY IS A SECRET PLACE. ONLY MALACHI MAY ENTER IT. YOU MAY GO',
    'LET US PRAY',
    'BROTHERS, BERENGAR HAS DISAPPEARED. I FEAR THAT ANOTHER CRIME HAS BEEN COMMITTED',
    'YOU MAY EAT, BROTHERS',
    'BROTHERS, BERENGAR HAS BEEN FOUND MURDERED',
    'COME, BROTHER WILLIAM, WE MUST FIND SEVERINUS',
    'DEAR GOD... THEY HAVE MURDERED SEVERINUS AND LOCKED HIM IN',
    'BERNARD WILL LEAVE THE ABBEY TODAY',
    'TOMORROW YOU WILL LEAVE THE ABBEY',
    'IT WAS TRUE, IT HAD THE POWER OF A THOUSAND SCORPIONS',
    'MALACHI IS DEAD',
    'IT IS YOU, WILLIAM... COME IN, I WAS WAITING FOR YOU. TAKE IT, HERE IS YOUR REWARD',
    'YOU ARE DEAD, BROTHER WILLIAM, YOU HAVE FALLEN INTO THE TRAP',
    'VENERABLE JORGE, YOU CANNOT SEE IT, BUT MY MASTER IS WEARING GLOVES. TO TURN THE PAGES HE WOULD HAVE TO WET HIS FINGERS ON HIS TONGUE UNTIL HE HAD TAKEN ENOUGH POISON',
    'HE IS EATING THE BOOK, MASTER',
    'YOU MUST LEAVE THE ABBEY NOW',
    'IT IS VERY STRANGE, BROTHER WILLIAM. BERENGAR HAD BLACK STAINS ON HIS TONGUE AND ON HIS FINGERS',
    'IT WILL SOON BE DAWN, MASTER',
    'THE LAMP IS RUNNING OUT',
    'YOU HAVE ENTERED MY CELL',
    'THE LAMP HAS RUN OUT',
    'WE WILL NEVER GET OUT OF HERE',
    'WAIT, BROTHER',
    'TAKE YOUR PLACE, BROTHER WILLIAM',
    'IT IS THE COENA CIPRIANI OF ARISTOTLE. NOW YOU WILL UNDERSTAND WHY I HAD TO PROTECT IT. EVERY WORD WRITTEN BY THE PHILOSOPHER HAS DESTROYED A PART OF THE LEARNING OF CHRISTENDOM. I KNOW THAT I HAVE ACTED BY THE WILL OF THE LORD... READ IT, THEN, BROTHER WILLIAM. AFTERWARDS I WILL SHOW IT TO YOU, BOY',
    'IT WAS A GOOD IDEA, WAS IT NOT? BUT NOW IT IS TOO LATE',
    'I WISH YOU TO MEET THE OLDEST AND WISEST MAN IN THE ABBEY',
    'VENERABLE JORGE, THE MAN BEFORE YOU IS BROTHER WILLIAM, OUR GUEST',
    'WELCOME, VENERABLE BROTHER, AND LISTEN TO WHAT I TELL YOU. THE WAYS OF THE ANTICHRIST ARE SLOW AND CROOKED. HE COMES WHEN YOU LEAST EXPECT HIM. DO NOT WASTE THE LAST DAYS',
    'I AM SORRY, VENERABLE BROTHER, YOU MAY NOT GO UP TO THE LIBRARY',
    'IF YOU WISH, BERENGAR WILL SHOW YOU THE SCRIPTORIUM',
    'HERE WORK THE BEST COPYISTS OF THE WEST',
    'VENANTIUS WORKED HERE',
    'VENERABLE BROTHER, I AM SEVERINUS, IN CHARGE OF THE HOSPITAL. I WISH TO WARN YOU THAT VERY STRANGE THINGS HAPPEN IN THIS ABBEY. SOMEONE DOES NOT WANT THE MONKS TO DECIDE FOR THEMSELVES WHAT THEY SHOULD KNOW',
)


def _words(text):
    import re
    return re.findall(r"\.\.\.|[A-Z0-9]+|[,.?]", text)


def phrase_tokens(text):
    """-> [word or mark]; '...' is three full stops."""
    out = []
    for w in _words(text):
        out += ['.'] * 3 if w == '...' else [w]
    return out


def encode(phrases):
    """English phrases -> (phrase bytes, word bytes) as the game's decoder reads them. Words by frequency, so the
    decoder's walk to a word is short for the common ones."""
    from collections import Counter as C
    toks = [phrase_tokens(t) for t in phrases]
    freq = C(w for t in toks for w in t if w not in PUNCT)
    words = sorted(freq, key=lambda w: (-freq[w], w))
    if len(words) > MAXWORDS:
        raise ValueError('%d words: the decoder takes %d' % (len(words), MAXWORDS))
    index = {w: i for i, w in enumerate(words)}
    pb = bytearray()
    for t in toks:
        for w in t:
            pb.append(PUNCT[w] if w in PUNCT else index[w])
        pb.append(0xFF)
    wb = bytearray()
    for w in words:
        if not all(ch.isdigit() or 'A' <= ch <= 'Z' for ch in w):
            raise ValueError('no glyph for a character of %r' % w)
        wb += w[:-1].encode('ascii') + bytes((ord(w[-1]) | 0x80,))
    return bytes(pb), bytes(wb)


def decode(view, words_at=None):
    """The game's phrases as its decoder (0x7870-0x78C2) reads them from a 64K view with the text bank at 0xC000:
    -> [text], marks as ',' '.' '?' (others as the character the game draws for them)."""
    words_at = words_at or (view[WORDS_OPERAND] | view[WORDS_OPERAND + 1] << 8)
    marks = {0xFA + i: chr(view[MARKS_AT + i] & 0x7F) for i in range(5)}
    shown = {'<': ',', '=': '.', '?': '?'}
    out, a = [], PHRASES
    for n in range(NPHRASES):
        t, space = '', True
        while True:
            c = view[a]
            a += 1
            if c == 0xFF:
                break
            if c >= 0xFA:
                t += shown.get(marks[c], marks[c])
                continue
            if c == 0xF9:
                c, space = view[a], False
                a += 1
            w, k = '', words_at
            for _ in range(c):
                while not view[k] & 0x80:
                    k += 1
                k += 1
            while True:
                w += chr(view[k] & 0x7F)
                if view[k] & 0x80:
                    break
                k += 1
            t += (' ' if space and t else '') + w
            space = True
        out.append(t.replace(' ,', ',').replace(' .', '.'))
    return out


def w_glyph(view):
    """The font's W draws an N with a tilde (the Spanish words spell their N-tilde with W): an English W is the
    font's own M upside down."""
    m = FONT_AT + (ord('M') - 0x2D) * 8
    return bytes(view[m + 7 - r] for r in range(8))


def translation(banks, lang):
    """-> [(bank, offset, new bytes)] for a language build (none for Spanish, the game's own). Every changed range's
    original bytes are checked first."""
    if lang == 'es':
        return []
    if lang != 'en':
        raise ValueError('no such language: %s' % lang)
    view = bytes(BANK) + bytes(banks[5]) + bytes(banks[2]) + bytes(banks[TEXT_BANK])
    pb, wb = encode(ENGLISH)
    at = PHRASES + len(pb)
    if at + len(wb) > TEXT_END:
        raise ValueError('the English text needs %d bytes, %d are free' % (len(pb) + len(wb), TEXT_END - PHRASES))
    if view[WORDS_OPERAND:WORDS_OPERAND + 2] != zt.w16(WORDS_AT):
        raise ValueError('the dictionary pointer is not the release\'s')
    out = [(TEXT_BANK, PHRASES - BX, pb + wb), _bank(WORDS_OPERAND) + (zt.w16(at),)]
    for a, (es, en) in FIXED.items():
        if len(es) != len(en) or view[a:a + len(es)] != es.encode('latin-1') or view[a + len(es)] != 0xFF:
            raise ValueError('the text at %04X is not the release\'s, or its English has another length' % a)
        out.append(_bank(a) + (en.encode('ascii'),))
    if view[HOURS_AT:HOURS_AT + 49] != HOURS['es'].encode('latin-1'):
        raise ValueError('the hours of the day are not the release\'s')
    out.append(_bank(HOURS_AT) + (HOURS['en'].encode('ascii'),))
    w = FONT_AT + (ord('W') - 0x2D) * 8
    out.append(_bank(w) + (w_glyph(view),))
    return out


MENU_TEXT = {'en': ('LA ABADIA DEL CRIMEN', 'GAME PAUSED', 'ENTER   RESUME', '2       OPTIONS', 'OPTIONS',
                    ('3 INFINITE OBEDIENCE', '4 INFINITE DAYS'), '1  BACK', 'ENTER  RESUME'),
             'es': ('LA ABADIA DEL CRIMEN', 'JUEGO EN PAUSA', 'ENTER   CONTINUAR', '2       OPCIONES', 'OPCIONES',
                    ('3 OBEDIENCIA INFINITA', '4 DIAS INFINITOS'), '1  VOLVER', 'ENTER  CONTINUAR')}
T_OBEY, T_DAYS = S('local.trainer.obedience'), S('local.trainer.days')
TRAINERS = (('Infinite obedience', T_OBEY, 0x32, 0x3A), ('Infinite days', T_DAYS, 0x3C, 0x00))   # name, address, off, on


def menu_art(lang):
    from . import pausemenu
    (hp, _h), (op, _o) = pausemenu.pictures(*MENU_TEXT[lang])
    return hp, op


class Patch:
    name = 'La Abadia del Crimen: the figures as hardware sprites'
    uses_printer_buffer = True          # the game's code runs in 0x5B00-0x5BFF
    keep_printer_buffer = True
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, source=None, palette=None, stock=False, lang='en'):
        from .build import rom48
        self.source = str(source) if source else None
        self.stock, self.lang = bool(stock), lang
        h = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.ven = bytes.fromhex(h['ven'])
        setup = bytearray(bytes.fromhex(h['setup']))
        if palette:                                     # (paper, ink) as Next 8-bit colours, for a look at the layer
            setup[-15:-13] = bytes(palette)
        self.stub_extra = bytes(setup)
        if stock:                                       # no sprite is ever shown: nothing to set up
            self.name = 'La Abadia del Crimen: the original graphics, with the in-game menu'
            self.setup_call = None
            self.stub_extra = b''
        lo, hi = self.syms['ven'], self.syms['ven_end']
        rom = rom48()
        if set(rom[lo:hi]) != {0xFF}:
            raise ValueError('the veneers would overwrite ROM code')
        self.slot1 = (ROM_PAGE, self.syms['regblock'])
        self.altrom = self.altrom0 = (lo, hi)
        self.ram = bytearray(8192)
        code = bytes.fromhex(h['page'])
        self.ram[:len(code)] = code
        at = self.syms['xtab'] - 0x2000
        self.ram[at:at + 1024] = xtab()
        self.ram[lo - 0x2000:hi - 0x2000] = self.ven
        self.page = bytearray(rom[0x2000:BANK])
        self.page[lo - 0x2000:hi - 0x2000] = self.ven
        art = bytearray(BANK)
        for sym, pic in zip(('HOME_ART', 'OPTIONS_ART'), menu_art(lang)):
            a = self.syms[sym]
            if len(pic) > 0x1000:
                raise ValueError('the in-game menu\'s picture does not fit at %s' % sym)
            art[a:a + len(pic)] = pic
        self.extra_banks = {CODE_PAGE // 2: bytes(self.ram) + bytes(self.page), DATA_PAGE // 2: bytes(BANK),
                            ART_PAGE // 2: bytes(art)}
        table = STOCK_SITES if stock else SITES
        self.kinds = {a: kind for a, (old, op, sym, kind, what) in table.items()}
        self.sites = [(a, bytes.fromhex(old), (bytes((op,)) + zt.w16(self.syms[sym])).ljust(len(old) // 2, b'\x00'))
                      for a, (old, op, sym, kind, what) in table.items()]

    def apply(self, snap):
        if not is_abadia_del_crimen(snap):
            raise ValueError('Not the supported La Abadia del Crimen snapshot')
        banks = {i: bytearray(snap.banks[i]) for i in snap.banks}
        for a, old, new in self.sites:
            b, at = _bank(a)
            if bytes(banks[b][at:at + len(old)]) != old:
                raise ValueError('Original bytes differ at %04X' % a)
            banks[b][at:at + len(new)] = new
        for b, at, new in translation(banks, self.lang):
            banks[b][at:at + len(new)] = new
        snap.banks = type(snap.banks)((i, bytes(banks[i])) for i in banks)


def build(source, destination, palette=None, stock=False, lang='en'):
    p = Patch(source, palette, stock, lang)
    zt.convert(str(source), str(destination), patch=p, quiet=True)
    return p


# ---- the machine a hook runs on ------------------------------------------------------------------------------------
from collections import Counter, defaultdict     # noqa: E402
from . import hooklib, simpool                   # noqa: E402

CMP = tuple(hooklib.CMP_R)
BUF_LO = S('buffer.base')               # the game's sprite buffers
BUF_HI = BUF_LO + S('buffer.size')
OWN = hwaddr.SCREEN_SIZE                # their owner bits in the data page, after the screen-shaped plane at 0
G_STRIDE, G_CNT = S('local.tile.step') + 1, S('local.copy.count') + 1   # operands the game writes: tile row step - 1, bytes a row
SHADOW, SHADOW_END = BX, BX + hwaddr.SCREEN_SIZE   # the shown screen (bank 7) at 0xC000 when paged in
TILES_BUF = S('local.tiles.buffer') - 32   # the buffer tiles' first, tile 0 (the table compares tile 1)
FRAME_T = 70908
DEAD = 32                               # stack bytes below SP a hook may leave different (its own calls and pushes)
FAST = 6.5                              # 28 MHz's real factor with the read wait states (hooklib.NextModel)
# where the original's code and the patched code are compared, for each site (the copy: back at its caller, same SP)
MEET = {UPDATE_OPEN: UPDATE_OPEN + 4, UPDATE_EXIT: BANK4, CLEAR: CLEAR + 3, TILE: TILE + 4, FIGURE: FIGURE + 3,
        COPY: COPY_DONE, DARK1: DARK1 + 3, DARK2: DARK2 + 3, DARK_AND: DARK_AND + 3, WINDOW: WINDOW + 5, ROOM: BANK7,
        SPIRAL: SPIRAL + 3}
# the original's own instructions inside each changed span, after the first: run in sequence, never jumped to
SEQUELS = {CLEAR: (CLEAR + 1, CLEAR + 2), TILE: (TILE + 1, TILE + 2), FIGURE: (FIGURE + 1, FIGURE + 2), ROW: (ROW + 1, ROW + 2),
           DARK1: (DARK1 + 2,), DARK2: (DARK2 + 1, DARK2 + 2), WINDOW: (WINDOW + 2,)}
INTERIORS = {a + i: a for a, (old, *_) in SITES.items() for i in range(1, len(old) // 2)}
# how many of each kind are run through the real hook code: the first FIRST, then one in EVERY (the others' effect on
# the owner planes is applied from the game's own state, the same reading the simulated ones are checked against)
FIRST = {'tile': 3000, 'figure': 3000, 'dark': 2000}
EVERY = {'tile': 50, 'figure': 400, 'dark': 20}
TIMED_FIRST, TIMED_EVERY = 40, 50          # updates run whole, every hook in them, and timed


class View:
    """64K as the patched game sees it: game RAM with the sites changed, the ROM with the veneers, and the code and
    data pages when a hook maps them."""
    def __init__(self, mem, patch, st):
        self.mem = bytearray(mem)
        self.patch, self.st = patch, st
        self.model = None
        self.romw = 0

    def __len__(self):
        return 65536

    def __getitem__(self, a):
        if isinstance(a, slice):
            return bytes(self[i] for i in range(*a.indices(65536)))
        nr = self.model.nr
        if a >= BANK:
            if BX <= a < BX + 0x2000 and nr.get(0x56) == BACKUP_PAGE:
                return self.st.backup[a - BX]
            return self.mem[a]
        if a >= 0x2000:
            return self.st.code[a - 0x2000] if nr.get(0x51, 255) == CODE_PAGE else self.patch.page[a - 0x2000]
        p0 = nr.get(0x50, 255)
        if p0 == DATA_PAGE:
            return self.st.data[a]
        if p0 == ART_PAGE:
            return self.patch.extra_banks[ART_PAGE // 2][a]
        return 0xFF

    def __setitem__(self, a, v):
        nr = self.model.nr
        if a >= BANK:
            if BX <= a < BX + 0x2000 and nr.get(0x56) == BACKUP_PAGE:
                self.st.backup[a - BX] = v
            else:
                self.mem[a] = v
            return
        if a >= 0x2000 and nr.get(0x51, 255) == CODE_PAGE:
            self.st.code[a - 0x2000] = v
        elif a < 0x2000 and nr.get(0x50, 255) == DATA_PAGE:
            self.st.data[a] = v
        else:
            self.romw += 1


class Model(hooklib.NextModel):
    """hooklib's Next with the sprite state kept between hooks; an upload is checked against the 4-bit patterns on show."""
    def __init__(self, sim, st, speed=0):
        super().__init__(sim, speed, t_line=228, lines=311, fast=FAST)
        self.real = st.real
        self.nr[0x50] = self.nr[0x51] = 255
        # the MMU and display registers as the game leaves them (a register read back must give the Next's value):
        # banks 5 and 2 at 0x4000 and 0x8000, a bank at 0xC000, the shadow screen shown (7FFD bit 3 = NR 0x69 bit 6)
        self.nr.update({0x52: 10, 0x53: 11, 0x54: 4, 0x55: 5, 0x56: st.mmu6, 0x57: st.mmu6 + 1, 0x69: 0x40, 0x68: 0,
                        0x6B: 0, 0x43: 0, 0x40: 0})
        self.nr[0x15] = st.layer
        self.pattern, self.attrs = st.pattern, st.attrs
        self._shown = None
        self.io = []
        self.uploads = set()
        self.keyboard = None                    # f(high byte) -> the half-row (the in-game menu's cases); none held
        self.ay = st.ay
        self.ay_sel = 0

    def read_port(self, regs, port):
        if port & 0xFF == 0xFE:
            return self.keyboard(port >> 8) if self.keyboard else 0xFF
        if port == hwaddr.PORT_AY_REG:
            return self.ay[self.ay_sel & 15]
        return super().read_port(regs, port)

    def shown4(self):
        if not self.nr.get(0x15, 0) & 1:
            return set()
        return {(a[3] & 63) << 1 | (a[4] >> 6 & 1) for a in self.attrs if a[3] & 0x80}

    def write_port(self, regs, port, v, *args):
        if port & 255 == 0x5B:
            p = self.pidx >> 7
            if p not in self.uploads:
                self.uploads.add(p)
                if p in self.shown4():
                    self.c['upload into a pattern on show!'] += 1
            if not self.events or self.events[-1] != ('p', p):
                self.events.append(('p', p))
            self.pattern[self.pidx] = v
            self.pidx = (self.pidx + 1) & 0x3FFF
            self.c['pattern bytes'] += 1
        elif port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA, hwaddr.PORT_SPRITE_SLOT) or port & 255 == 0x57:
            super().write_port(regs, port, v, *args)
        elif port == hwaddr.PORT_AY_REG:
            self.ay_sel = v
            self.c['AY selects'] += 1
        elif port == hwaddr.PORT_AY_DATA:
            self.ay[self.ay_sel & 15] = v
            self.c['AY writes'] += 1
        else:
            self.io.append((port, v))


class State:
    """What persists between hooks: the code page (the hooks' state), the data page (the two owner planes), the sprite
    attributes and patterns, the layer switch, the clock."""
    def __init__(self, patch):
        self.code = bytearray(patch.ram)
        self.data = bytearray(8192)
        self.pattern = bytearray(BANK)
        self.attrs = [[0] * 5 for _ in range(128)]
        self.layer = 1                          # the setup turns the layer on
        self.real = 0.0                         # real time so far, 3.5 MHz T
        self.speed = 0                          # NR 7 as the game runs now: 3 inside the update
        self.backup = bytearray(8192)           # page 27: the in-game menu's copy of the screen
        self.mmu6 = 8                           # the page at the top slot (bank 4 at the update's end)
        self.ay = bytearray(16)                 # the AY's registers
        self.t_last = None                      # the original's time at the last event
        self.timed = False                      # this update's events move the clock as the original's time does


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def run_hook(patch, st, mem, regs, stop_pc, stop_sp=None, limit=4000000, view=None, keyboard=None):
    """Run the patched code from regs to stop_pc (and stop_sp). -> (registers, view, model, real T at 3.5 MHz).
    keyboard: f(high byte) -> half-row (pausemenu.keyboard); none held without it."""
    v = view or View(mem, patch, st)
    s = simpool.machine(_rw(), v, list(regs), 'abadia-hook')
    m = Model(s, st, st.speed)
    m.keyboard = keyboard
    v.model = m
    R = s.registers
    t0 = m.now()
    n = 0
    ops = s.opcodes
    while n == 0 or R[24] != stop_pc or (stop_sp is not None and R[12] != stop_sp):
        ops[v[R[24]]]()
        n += 1
        if n > limit:
            raise AssertionError('hook did not reach %04X (at %04X)' % (stop_pc, R[24]))
    st.real = m.now()
    st.layer = m.nr.get(0x15, 0)
    return list(R), v, m, m.now() - t0


def run_original(mem, regs, stop_pc, stop_sp=None, limit=4000000):
    """The original code from regs to stop_pc (and stop_sp) on a copy of mem. -> (registers, memory, T)."""
    from skoolkit.simulator import Simulator
    s = simpool.machine(Simulator, bytearray(mem), list(regs), 'abadia-ref', copy=True)    # pooled: building one costs
    R = s.registers                                                                       # more than the code it runs
    n = 0
    ops, m = s.opcodes, s.memory
    while n == 0 or R[24] != stop_pc or (stop_sp is not None and R[12] != stop_sp):
        ops[m[R[24]]]()
        n += 1
        if n > limit:
            raise AssertionError('the original did not reach %04X (at %04X)' % (stop_pc, R[24]))
    return list(R), bytes(m), R[25] - regs[25]


def flat(sim):
    """The 64K the original sees now, as bytes, and 7FFD."""
    m = sim.memory
    banks = getattr(m, 'banks', None)
    if banks is not None:
        o = m.o7ffd
        return bytes(BANK) + bytes(banks[5]) + bytes(banks[2]) + bytes(banks[o & 7]), o
    return bytes(m[a] for a in range(65536)), 0


# ---- the owner planes, read from the game's own state at each site -------------------------------------------------
def own_clear(arr, base, regs):
    de, bc = regs[4] << 8 | regs[5], regs[2] << 8 | regs[3]
    if BUF_LO <= de and de + bc <= BUF_HI:
        arr[base + de - BUF_LO:base + de - BUF_LO + bc] = bytes(bc)


def own_tile(arr, base, regs, m):
    de = regs[20] << 8 | regs[21]
    if not BUF_LO <= de < BUF_HI:
        return
    t = TILES_BUF + regs[0] * 32
    step = m[G_STRIDE] + 1
    for r in range(8):
        a = de + r * step
        for k in (0, 1):
            if BUF_LO <= a + k < BUF_HI:
                arr[base + a + k - BUF_LO] &= m[t + 4 * r + 2 * k]


def own_figure(arr, base, regs):
    de = regs[4] << 8 | regs[5]
    if BUF_LO <= de < BUF_HI:
        arr[base + de - BUF_LO] |= ~regs[19] & 0xFF


def own_fill(arr, base, regs):
    hl, bc = regs[6] << 8 | regs[7], regs[2] << 8 | regs[3]
    if BUF_LO <= hl < BUF_HI:
        n = min(bc + 1, BUF_HI - hl)
        arr[base + hl - BUF_LO:base + hl - BUF_LO + n] = bytes(n)


def own_and(arr, base, regs):
    ix = regs[8] << 8 | regs[9]
    if BUF_LO <= ix < BUF_HI:
        for k in (0, 10, 20, 30):
            if ix + k < BUF_HI:
                arr[base + ix + k - BUF_LO] &= regs[3]


def own_row(scr, own, obase, regs, m):
    hl, src, n = regs[6] << 8 | regs[7], regs[22] << 8 | regs[23], m[G_CNT]
    if SHADOW <= hl and hl + n <= SHADOW_END and BUF_LO <= src and src + n <= BUF_HI:
        scr[hl - SHADOW:hl - SHADOW + n] = own[obase + src - BUF_LO:obase + src - BUF_LO + n]


OWNERS = {CLEAR: lambda a, b, r, m: own_clear(a, b, r), TILE: own_tile, FIGURE: lambda a, b, r, m: own_figure(a, b, r),
          DARK1: lambda a, b, r, m: own_fill(a, b, r), DARK2: lambda a, b, r, m: own_fill(a, b, r),
          DARK_AND: lambda a, b, r, m: own_and(a, b, r)}


def line_of(off):
    return ((off >> 8) & 7) | ((off >> 2) & 0x38) | ((off >> 5) & 0xC0)


def expected_layer(scr, screen):
    """{(x, y): 1 paper | 2 ink} for every window pixel a figure owns: scr the owners in screen layout, screen the
    6,144 bitmap bytes shown."""
    out = {}
    for off in range(hwaddr.SCREEN_SIZE):
        o = scr[off]
        if not o:
            continue
        y = line_of(off)
        if y >= 160:
            continue
        x, b = (off & 31) * 8, screen[off]
        for k in range(8):
            if o & (0x80 >> k):
                out[(x + k, y)] = 2 if b & (0x80 >> k) else 1
    return out


def sprite_layer(st, problems=None):
    """{(x, y): colour} the sprites show inside the window: 4-bit patterns, colour 0 transparent, sprite 0 behind."""
    out = {}
    if not st.layer & 1:
        return out
    for n in range(127, -1, -1):
        a = st.attrs[n]
        if not a[3] & 0x80:
            continue
        if not (a[3] & 0x40 and a[4] & 0x80):
            if problems is not None:
                problems.append('sprite %d is not a 4-bit pattern' % n)
            continue
        x0, y0 = (a[0] | (a[2] & 1) << 8) - 32, (a[1] | (a[4] & 1) << 8) - 32
        at = (a[3] & 63) << 8 | (a[4] >> 6 & 1) << 7
        for py in range(16):
            for px in range(16):
                v = st.pattern[at + py * 8 + px // 2]
                v = v >> 4 if px % 2 == 0 else v & 15
                if v and 0 <= x0 + px < 256 and 0 <= y0 + py < 160:
                    if problems is not None and (x0 + px, y0 + py) in out:
                        problems.append('two sprites on one pixel')
                    out[(x0 + px, y0 + py)] = v + (a[2] >> 4) * 16
    return out


def _patched(mem, patch):
    p = bytearray(mem)
    for a, old, new in patch.sites:
        p[a:a + len(new)] = new
    return p


def _regs_differ(want, got, skip=()):
    return [i for i in CMP if i not in skip and (bool(want[i]) != bool(got[i]) if i == 26 else want[i] != got[i])]


def verify(patch, rzx_path, stop=None, collect=0, progress=None, start=0, warm=0, raw=False):
    """Replay the original recording. At every changed site the game's own state says what the owner planes become
    (the buffer's and, at each copied row, the screen's). Every update start and end, buffer clear, copy and hide,
    and a sample of the tile, figure and darkness sites, also run the patched code on a copy of the original's state:
    every register and all RAM against the original's own instructions there (but DEAD bytes of stack below SP), the
    hook's two planes against that reading, and after each copy the sprite layer against the figure pixels the
    planes and the screen give. MMU, clock, port and ROM writes are checked at every hook run.
    A chunk of a longer recording (verify_parallel): start = its first frame in the whole recording (for the reports),
    warm = frames at its head that are run but not counted (the chunk before checks them); raw = the pace, hook time
    and R sums in the examples for merging."""
    from .rzx import trace
    c = Counter()
    examples = defaultdict(list)
    states = []
    st = State(patch)
    own = bytearray(BUF_HI - BUF_LO)            # the reading of the game's state: buffer owners
    scr = bytearray(hwaddr.SCREEN_SIZE)                       # and screen owners
    frame = [0]
    seq = [None, 0]                             # the site whose own instructions are running, how many are left
    copy = [None]                               # the copy in hand: (regs, mem, o7ffd)
    rdelta = defaultdict(Counter)
    opened = [False]                            # the update's window is open
    rows0 = [0]
    tlast = [0, 0]                              # frames' worth of T passed, the last T seen
    tsum = defaultdict(float)                   # real time (3.5 MHz T) the hooks of each kind took
    t_in = [0.0]
    pace = {'orig': 0.0, 'patched': 0.0, 'n': 0, 't0': None, 'r0': None}
    table = {a: SITES[a] for a, *_ in patch.sites}
    interiors = {a + i: a for a, (old, *_) in table.items() for i in range(1, len(old) // 2)}

    base = {}

    def on_frame_end(sim):
        frame[0] += 1
        if warm and frame[0] == warm:           # the lead-in ends: what follows is this chunk's own
            base.update(c=Counter(c), tsum=dict(tsum), pace=dict(pace), rdelta={k: Counter(v) for k, v in rdelta.items()})

    def fail(key, detail):
        if frame[0] < warm:                     # a lead-in starts from no owners and no sprites: not this chunk's to judge
            return
        c[key + '!'] += 1
        if len(examples[key]) < 4:
            examples[key].append(detail)

    def common(kind, pc, model, v, want_speed):
        if model.nr.get(0x51) != 255 or model.nr.get(0x50) != 255:
            fail('MMU not restored', {'pc': hex(pc)})
        if model.nr[7] != want_speed:
            fail('clock differs', {'pc': hex(pc), 'value': model.nr[7], 'want': want_speed})
        if model.io:
            fail('extra port writes', {'pc': hex(pc), 'io': model.io[:4]})
        if v.romw:
            fail('hook wrote the ROM', {'pc': hex(pc), 'writes': v.romw})
        for k, n in model.c.items():
            if k.endswith('!'):
                fail(k[:-1], {'pc': hex(pc), 'n': n})
        if not model.burst_ok():
            fail('attribute writes not in one run', {'pc': hex(pc)})
        c['pattern bytes uploaded'] += model.c['pattern bytes']
        c['hooks run'] += 1
        c['hooks run ' + kind] += 1
        tsum[kind] += model.now() - t_in[0]

    def planes(pc):
        if patch.stock:
            return
        if st.data[OWN:OWN + len(own)] != own:
            bad = [i for i in range(len(own)) if st.data[OWN + i] != own[i]]
            fail('buffer owners differ', {'pc': hex(pc), 'count': len(bad), 'first': hex(BUF_LO + bad[0])})
            st.data[OWN:OWN + len(own)] = own
        if st.data[:hwaddr.SCREEN_SIZE] != scr:
            bad = [i for i in range(hwaddr.SCREEN_SIZE) if st.data[i] != scr[i]]
            fail('screen owners differ', {'pc': hex(pc), 'count': len(bad), 'first': hex(bad[0])})
            st.data[:hwaddr.SCREEN_SIZE] = scr
        c['plane bytes compared'] += len(own) + hwaddr.SCREEN_SIZE

    def compare(kind, pc, regs, mem, sp_same=False):
        """Run the original and the patched code from this state to the meeting point and compare."""
        meet = MEET[pc]
        t_in[0] = st.real
        want, omem, t_orig = run_original(mem, regs, meet, regs[12] if sp_same else None)
        if st.t_last is not None:
            st.t_last += t_orig                 # the patched run below takes this span's time itself
        got, v, model, t = run_hook(patch, st, _patched(mem, patch), regs, meet, regs[12] if sp_same else None)
        bad = _regs_differ(want, got, skip=(15,))
        if bad:
            fail('registers differ', {'pc': hex(pc), 'reg': bad[:6], 'orig': [want[i] for i in bad[:6]],
                                      'got': [got[i] for i in bad[:6]]})
        if want[15] != got[15]:
            rdelta[kind if kind != 'copy' else 'copy of %d rows' % (c['rows'] - rows0[0])][hooklib.r_check(want[15], got[15])] += 1
            fail('R differs', {'pc': hex(pc), 'add': hooklib.r_check(want[15], got[15])})
        c['R comparisons'] += 1
        expected = bytearray(omem[BANK:0x10000])
        for a, old, new in patch.sites:
            expected[a - BANK:a - BANK + len(new)] = new
        actual = v.mem[BANK:]
        sp = want[12]
        expected[sp - DEAD - BANK:sp - BANK] = actual[sp - DEAD - BANK:sp - BANK]
        if actual != expected:
            bad = [a + BANK for a, (x, y) in enumerate(zip(expected, actual)) if x != y]
            fail('RAM differs', {'pc': hex(pc), 'kind': kind, 'count': len(bad), 'addresses': [hex(x) for x in bad[:8]]})
        c['RAM bytes compared'] += len(expected)
        return want, got, v, model, t_orig, t

    def clock(regs):
        """The original's time now. The frame count and the T register do not turn over together in a replay, so
        the time is carried from T alone: a smaller T is the next frame's (events inside an update are far less than
        a frame apart; outside one the time is not used)."""
        t = regs[25]
        if t < tlast[1]:
            tlast[0] += FRAME_T
        tlast[1] = t
        now = tlast[0] + t
        if st.t_last is not None and now >= st.t_last:      # always: in an update not run whole, the pace library
            st.real += (now - st.t_last) / (FAST if st.speed == 3 else 1.0)    # would bank credit it never spends
        st.t_last = now
        return now

    def on_pc(pc, sim):
        owner = interiors.get(pc)
        if owner is not None:
            if seq[0] == owner and pc in SEQUELS.get(owner, ()):
                seq[1] -= 1
                if not seq[1]:
                    seq[0] = None
            else:
                fail('jump into a changed instruction', {'pc': hex(pc)})
            return
        regs = list(sim.registers)
        m = sim.memory
        if pc == COPY_DONE:                                     # the copy in hand is done
            if copy[0] is None:
                return
            regs0, mem0 = copy[0]
            copy[0] = None
            clock(regs0)
            want, got, v, model, t_orig, t = compare('copy', COPY, regs0, mem0, sp_same=True)
            common('copy', COPY, model, v, st.speed)
            planes(COPY)
            problems = []
            layer = sprite_layer(st, problems)
            want_layer = expected_layer(scr, bytes(v.mem[SHADOW:SHADOW_END]))
            if layer != want_layer or problems:
                d = set(layer.items()) ^ set(want_layer.items())
                fail('sprite layer differs', {'frame': start + frame[0], 'pixels': len(d), 'sample': sorted(d)[:4],
                                              'problems': problems[:3]})
            c['copies'] += 1
            c['sprite pixels compared'] += len(want_layer)
            c['most sprites on show'] = max(c['most sprites on show'], sum(1 for a in st.attrs if a[3] & 0x80))
            return
        if pc == ROW:
            seq[0], seq[1] = pc, len(SEQUELS[pc])
            if copy[0] is not None:
                own_row(scr, own, 0, regs, m)
                c['rows'] += 1
            else:
                fail('a row copied outside the copy', {'frame': start + frame[0]})
            return
        old, op, sym, kind, what = SITES[pc]
        n = len(old) // 2
        if bytes(m[pc + i] for i in range(n)) != bytes.fromhex(old):
            fail('site bytes changed', {'pc': hex(pc)})
            return
        if pc in SEQUELS:
            seq[0], seq[1] = pc, len(SEQUELS[pc])
        c['sites ' + kind] += 1
        now = clock(regs)
        if kind == 'copy':
            copy[0] = (regs, flat(sim)[0])
            rows0[0] = c['rows']
            if collect and sum(1 for x in states if x[0] == pc) < collect:
                states.append((pc, regs, copy[0][1], bytes(st.code), bytes(st.data)))
            return
        if pc in OWNERS:
            OWNERS[pc](own, 0, regs, m)
        elif kind == 'hide':
            scr[:] = bytes(hwaddr.SCREEN_SIZE)
        if kind == 'update' and not opened[0]:
            opened[0] = True
            c['updates'] += 1
            st.timed = c['updates'] <= TIMED_FIRST or c['updates'] % TIMED_EVERY == 0     # a timed update: every hook of it is run
            pace['t0'], pace['r0'] = now, st.real
        sampled = st.timed or kind not in FIRST or c['sites ' + kind] <= FIRST[kind] or c['sites ' + kind] % EVERY[kind] == 0
        if not sampled:
            if pc in OWNERS:
                OWNERS[pc](st.data, OWN, regs, m)
            return
        mem = flat(sim)[0]
        if collect and sum(1 for x in states if x[0] == pc) < collect:
            states.append((pc, regs, mem, bytes(st.code), bytes(st.data)))
        want_speed = {'update': 3, 'out': 0}.get(kind, st.speed)
        was_open = opened[0]
        if kind == 'out':
            opened[0] = False
        want, got, v, model, t_orig, t = compare(kind, pc, regs, mem)
        st.speed = want_speed
        common(kind, pc, model, v, want_speed)
        planes(pc)
        if kind == 'hide':
            if any(a[3] & 0x80 for a in st.attrs):
                fail('a sprite left on show after the window was drawn again', {'pc': hex(pc)})
            c['hides'] += 1
        elif kind == 'out' and was_open and st.timed and pace['t0'] is not None:
            pace['orig'] += now - pace['t0']
            pace['patched'] += st.real - pace['r0']
            pace['n'] += 1
        if progress and c['hooks run'] % 20000 == 0:   # not-address: a progress line every so many hooks
            progress(start + frame[0], c['hooks run'])

    pcs = set(table) | set(interiors) | (set() if patch.stock else {ROW, COPY_DONE})
    frames, err = trace(str(rzx_path), pcs, on_pc, stop, on_frame_end=on_frame_end)
    c['frames'] = frames
    if err:
        frame[0] = max(frame[0], warm)
        fail('the recording lost sync', {'message': str(err)[:200]})
    if warm:
        if not base:                            # the chunk ended inside its lead-in: nothing of its own
            base.update(c=Counter(c), tsum=dict(tsum), pace=dict(pace), rdelta={k: Counter(v) for k, v in rdelta.items()})
        for k, v in base['c'].items():
            if not k.endswith('!') and k != 'most sprites on show':
                c[k] -= v
        c['frames'] = max(0, frames - warm)
        for k, v in base['tsum'].items():
            tsum[k] -= v
        for k in ('orig', 'patched', 'n'):
            pace[k] -= base['pace'][k]
        for k, d in base['rdelta'].items():
            rdelta[k].subtract(d)
            rdelta[k] = +rdelta[k]
    if raw:
        examples['_raw'] = [{'tsum': dict(tsum), 'pace': {k: pace[k] for k in ('orig', 'patched', 'n')},
                             'rdelta': {k: dict(d) for k, d in rdelta.items()}}]
    for kind, d in rdelta.items():
        if not d:
            continue
        examples['R to add, by kind'].append({kind: dict(d)})
    examples['hook time, real T at 3.5 MHz, a run'].append({k: round(v / max(1, c['hooks run ' + k]), 1) for k, v in tsum.items()})
    _report(examples, c, tsum, pace, rdelta, done=True)
    return (c, dict(examples), states) if collect else (c, dict(examples))


def _report(examples, c, tsum, pace, rdelta, done=False):
    """The summary examples: hook time by kind, the pace, R to add by kind (rdelta already reported when done)."""
    if not done:
        for kind, d in rdelta.items():
            if d:
                examples['R to add, by kind'].append({kind: dict(d)})
        examples['hook time, real T at 3.5 MHz, a run'].append({k: round(v / max(1, c['hooks run ' + k]), 1) for k, v in tsum.items()})
    if pace['n']:
        examples['pace'].append({'updates timed': pace['n'], 'original T': int(pace['orig']), 'patched T': int(pace['patched']),
                                 'penalty %': round(100.0 * (pace['patched'] / pace['orig'] - 1), 2)})


PAR_MIN = 20000                         # not-address: a replay this long or longer runs in chunks side by side
WARM = 1500                             # not-address: each chunk's lead-in (30 s of play, about 150 updates)


def _chunk(args):
    """One chunk of verify_parallel: the recording from frame start - WARM cut (rzx.cut, the C simulator, seconds), then
    verify with the lead-in run but not counted."""
    import shutil
    import tempfile
    from . import rzx as RZ
    patch, rzx_path, start, frames, collect = args
    if start == 0:
        got = verify(patch, rzx_path, stop=frames, collect=collect, raw=True)
        return got if collect else got + ([],)
    lead = min(WARM, start)
    d = tempfile.mkdtemp(prefix='abadia-chunk-')
    try:
        cut = os.path.join(d, 'chunk.rzx')
        RZ.cut(str(rzx_path), start - lead, lead + frames, cut)
        got = verify(patch, cut, collect=collect, start=start - lead, warm=lead, raw=True)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return got if collect else got + ([],)


def verify_parallel(patch, rzx_path, stop=None, collect=0, workers=None):
    """verify() over the recording in chunks side by side (NEXCLASH_WORKERS, default the cores less two, at most 24).
    Each chunk replays from the recording's own state WARM frames before its first frame and counts from its first
    frame, so every frame is checked with at least WARM frames of the patch's own state behind it (owner planes and
    sprites start empty in a chunk, the same in the hooks and in the reading). -> verify's (Counter, examples, states)."""
    import multiprocessing as mp
    from . import rzx as RZ
    total = RZ.frame_count(str(rzx_path))
    if stop:
        total = min(total, stop)
    workers = workers or int(os.environ.get('NEXCLASH_WORKERS', 0)) or max(1, min(24, (os.cpu_count() or 2) - 2))
    size = max(WARM, -(-total // workers))
    jobs = [(patch, rzx_path, s, min(size, total - s), collect) for s in range(0, total, size)]
    c, ex, states = Counter(), defaultdict(list), []
    tsum, pace, rdelta = defaultdict(float), {'orig': 0.0, 'patched': 0.0, 'n': 0}, defaultdict(Counter)
    with mp.get_context('fork' if 'fork' in mp.get_all_start_methods() else 'spawn').Pool(min(workers, len(jobs))) as pool:
        for cc, ee, ss in pool.imap(_chunk, jobs):
            for k, v in cc.items():
                c[k] = max(c[k], v) if k == 'most sprites on show' else c[k] + v
            for k, v in ee.items():
                if k == '_raw':
                    r = v[0]
                    for kk, vv in r['tsum'].items():
                        tsum[kk] += vv
                    for kk in pace:
                        pace[kk] += r['pace'][kk]
                    for kk, dd in r['rdelta'].items():
                        rdelta[kk].update(dd)
                elif k not in ('pace', 'hook time, real T at 3.5 MHz, a run', 'R to add, by kind') and len(ex[k]) < 4:
                    ex[k].extend(v[:4 - len(ex[k])])
            for x in ss:
                if sum(1 for y in states if y[0] == x[0]) < collect:
                    states.append(x)
    c['chunks'] = len(jobs)
    _report(ex, c, tsum, pace, rdelta)
    return c, dict(ex), states


# ---- boot ------------------------------------------------------------------------------------------------------------
def boot_check(nex, source, patch):
    """Boot the .nex in the Next model (nextboot.boot, NextZXOS's ROM 3 when given), with and without NEXLOAD's
    leftovers in the printer buffer: every register and the 48K the game sees at its first instruction (the sites
    changed, a language's bytes written, the start-up tail's own bytes excepted), the paged bank, and both alt ROM
    images. patch None: the plain conversion. -> problems"""
    import copy
    from . import nextboot
    s = zt.Z80Snapshot(str(source))
    want_banks = {b: bytearray(s.banks[b]) for b in s.banks}
    if patch is not None:
        for a, old, new in patch.sites:
            b, at = _bank(a)
            want_banks[b][at:at + len(new)] = new
        for b, at, new in translation(want_banks, patch.lang):
            want_banks[b][at:at + len(new)] = new
    want = bytes(want_banks[5]) + bytes(want_banks[2]) + bytes(want_banks[s.port7ffd & 7])
    conv = zt.convert(str(source), os.devnull, patch=copy.deepcopy(patch) if patch is not None else None, quiet=True,
                      keep_printer_buffer=patch is None)
    tail_lo, tail = conv[1], conv[2]
    if patch is not None:                       # the start-up tail writes its register block into the image (regblock)
        regs = zt.build_tail(zt.Z80Snapshot(str(source)), tail_lo, patch.slot1, True)[3]
        rom_patch = copy.copy(patch)
        page = bytearray(patch.page)
        at = patch.syms['regblock'] - 0x2000
        page[at:at + len(regs)] = regs
        rom_patch.page = page
    bad = []
    for nl in (False, True):
        try:
            st = nextboot.boot(str(nex), s.pc, nexload=nl, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError, AssertionError) as e:
            bad.append(('boot never reached the game start', nl, str(e)[:160]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda hi, lo: R[hi] * 256 + R[lo]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11),
               "BC'": w(18, 19), "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14],
               'R': R[15], 'IM': R[27], 'IFF': bool(R[26])}
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy,
               "BC'": s.bc_, "DE'": s.de_, "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i,
               'R': s.r, 'IM': s.im, 'IFF': bool(s.iff1)}
        bad += [('register at the game start', nl, k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        diffs = [a for a in range(BANK, 0x10000) if mem[a] != want[a - BANK] and not tail_lo <= a < tail_lo + len(tail)]
        if diffs:
            bad.append(('RAM at the game start differs', nl, len(diffs), ['%04X' % a for a in diffs[:6]]))
        if st.get('p7ffd', s.port7ffd) & 0x1F != s.port7ffd & 0x1F:
            bad.append(('7FFD at the game start', nl, '%02X' % st.get('p7ffd'), '%02X' % s.port7ffd))
        if patch is not None:
            for n, img in ((0, nextboot.alt_image0(rom_patch)), (1, nextboot.alt_image(rom_patch))):
                if bytes(st['alt'][n]) != bytes(img):
                    bad.append(('alt ROM image differs', nl, n))
            bad += [('ROM access', nl, x) for x in st['bad']]
    return bad


# ---- cases the recording does not reach, the broken builds, the in-game menu ----------------------------------------
def _state(patch, st_code, st_data, speed=0):
    """A hook state from a captured one: only the run-time state (0x3000 to state_end: variables, pool, pending list,
    the pace library's, the stack) and the data page are copied; the code is the patch's own, so a broken build's
    fault is never replaced by the good build's bytes (the Smash TV lesson)."""
    st = State(patch)
    lo, hi = 0x1000, patch.syms['state_end'] - 0x2000
    st.code[lo:hi] = st_code[lo:hi]
    st.data[:] = st_data
    st.speed = speed
    return st


def _sym(patch, st, name, n=1):
    a = patch.syms[name] - 0x2000
    return st.code[a:a + n]


def unit_tests(patch, states, neg=True):
    """Cases the recording does not reach, from states verify collected (pc, regs, mem, code page, data page):
    1. every self-contained hook entered at each of the four CPU speeds: the same registers, RAM, owner planes and
       sprite layer, and the incoming speed back at its exit (hooklib.every_site);
    2. the sprite pool empty at a copy: no sprite is taken, the cells that had one keep it, registers and RAM as the
       original's;
    3. the three window-redraw hooks with every sprite shown first: none left shown (hooklib.hide_cases);
    4. the update's window entered at each speed: back at that speed at the update's end.
    -> Counter, failures end in '!'"""
    c = Counter()
    by = defaultdict(list)
    for x in states:
        by[x[0]].append(x)

    def run(pc, x, speed, tweak=None):
        _, regs, mem, code, data = x
        st = _state(patch, code, data, speed)
        if tweak:
            tweak(st)
        meet = MEET[pc]
        want, omem, _t = run_original(mem, regs, meet, regs[12] if pc == COPY else None)
        got, v, model, _t = run_hook(patch, st, _patched(mem, patch), regs, meet, regs[12] if pc == COPY else None)
        return want, omem, got, v, model, st

    def same_as_original(name, want, omem, got, v):
        bad = _regs_differ(want, got)
        if bad:
            c[name + ': registers differ!'] += 1
        expected = bytearray(omem[BANK:0x10000])
        for a, old, new in patch.sites:
            expected[a - BANK:a - BANK + len(new)] = new
        sp = want[12]
        actual = v.mem[BANK:]
        expected[sp - DEAD - BANK:sp - BANK] = actual[sp - DEAD - BANK:sp - BANK]
        if actual != expected:
            c[name + ': RAM differs!'] += 1

    # 1. every site at every speed
    selfc = [pc for pc in (CLEAR, TILE, FIGURE, DARK1, DARK2, DARK_AND, COPY, WINDOW, ROOM, SPIRAL) if by.get(pc)]

    def every(pc, k):
        want, omem, got, v, model, st = run(pc, by[pc][0], k)
        mem = bytearray(v.mem[BANK:])
        sp = got[12]
        mem[sp - DEAD - BANK:sp - BANK] = bytes(DEAD)      # dead stack: the speed macros leave NR 7's value there
        return model.nr[7], (tuple(got[i] for i in CMP), bytes(mem), bytes(st.data), tuple(sorted(sprite_layer(st).items())))
    ec, rows = hooklib.every_site(selfc, every)
    for k, v in ec.items():
        c['every site, every speed: ' + k] += v
    for r in rows:
        if not r['ok'] and c['  every-site example'] < 3:
            c['  every-site example'] += 1
            c['  every site: %04X at speed %d' % (r['site'], r['clock'])] += 1
    # 2. the pool empty at a copy
    NCELL = patch.syms['NCELL']
    for x in by.get(COPY, [])[:6]:
        def empty(st):
            st.code[patch.syms['v_nfree'] - 0x2000] = 0
        before = _state(patch, x[3], x[4])
        had = {i: before.code[patch.syms['cell_spr'] - 0x2000 + i] for i in range(NCELL)}
        want, omem, got, v, model, st = run(COPY, x, 3, empty)
        same_as_original('pool empty at a copy', want, omem, got, v)
        now = {i: st.code[patch.syms['cell_spr'] - 0x2000 + i] for i in range(NCELL)}
        if any(now[i] != 0xFF and now[i] != had[i] for i in now):
            c['pool empty at a copy: a sprite was taken!'] += 1
        c['pool empty at a copy: cases'] += 1
    # 3. window redraws with every sprite shown
    hides = {pc: name for pc, name in ((WINDOW, 'window clear'), (ROOM, 'room drawn'), (SPIRAL, 'spiral wipe')) if by.get(pc)}

    def hide(pc, x, speed):
        def all_shown(st):
            for n in range(128):
                st.attrs[n] = [32, 32, 0, 0xC0 | (n >> 1), 0x80 | (n & 1) << 6]
            st.layer = 1
        want, omem, got, v, model, st = run(pc, x, speed, all_shown)
        fl = ['registers differ'] if _regs_differ(want, got) else []
        if model.nr[7] != speed:
            fl.append('exit speed')
        return fl, {n for n, a in enumerate(st.attrs) if a[3] & 0x80}
    c.update(hooklib.hide_cases([by[pc][0] for pc in hides][:1] * 0 + [x for pc in hides for x in by[pc][:2]], hides,
                                lambda pc, x, sp: hide(pc, x if x[0] == pc else by[pc][0], sp)))
    # 4. the update's window at each speed: open, then straight to its end
    for x in by.get(UPDATE_OPEN, [])[:2]:
        for k in range(4):
            _, regs, mem, code, data = x
            st = _state(patch, code, data, k)
            got, v, model, _t = run_hook(patch, st, _patched(mem, patch), regs, MEET[UPDATE_OPEN])
            close = [y for y in by.get(UPDATE_EXIT, [])][:1]
            if not close:
                break
            _, r2, m2, _c2, _d2 = close[0]
            st.speed = 3
            got2, v2, model2, _t = run_hook(patch, st, _patched(m2, patch), r2, MEET[UPDATE_EXIT])
            c['update window at speed %d: cases' % k] += 1
            if model2.nr[7] != k:
                c['update window: the incoming speed not back at its end!'] += 1
    return c


# the broken builds: (name, label in the code page, byte offset, new bytes)
NEGATIVES = (
    ('owner bits never set', 'neg_byte', 0, b'\x00'),                   # CPL: the mask itself, not the opaque bits
    ('ink not masked by the owners', 'neg_ink', 0, b'\x00'),
    ('a copied row\'s owners lost', 'neg_row', 0, b'\x00\x00'),
    ('a sprite never shown', 'neg_show', 0, b'\x00\x00'),
    ('an old sprite never hidden', 'neg_free', 0, b'\x00\x00\x00\x00'),
    ('a window redraw leaves its sprites', 'neg_hide', 0, b'\x00\x00\x00\x00'),
    ('the update window never waits', 'neg_wait', 0, b'\x00\x00\x00'),
    ('the caller\'s speed not restored', 'neg_spd', 0, None),
    ('R off by one at the update', 'neg_rin', 1, None),
    ('the small hooks\' time not credited', 'neg_debt', 0, b'\x00\x00\x00'),
)
NEG_STOP = 1200
PACE_LIMIT = 2.0                # per cent: a timed update's total against the original's, as the pace meter's limit


def negative_patches(patch):
    """-> {name: a Patch whose code page has that one fault}."""
    import copy
    out = {}
    for name, label, off, new in NEGATIVES:
        p = copy.deepcopy(patch)
        a = p.syms[label] - 0x2000 + off
        if label == 'neg_spd':          # HLIB_SPEED_OUT: its NEXTREG 7 never written
            i = bytes(p.ram).find(b'\xED\x92\x07', a)
            new, a = b'\x00\x00\x00', i
        elif label == 'neg_rin':        # R_SET R_IN: the constant one more
            new = bytes(((p.ram[a] + 1) & 0x7F,))
        p.ram[a:a + len(new)] = new
        p.extra_banks = dict(p.extra_banks)
        p.extra_banks[CODE_PAGE // 2] = bytes(p.ram) + bytes(p.page)
        out[name] = p
    return out


def run_negative(broken, rzx, stop, states):
    """A broken build through the replay and the unit cases: -> the failure keys that caught it."""
    c, ex = verify(broken, rzx, stop=stop)
    keys = [k for k, v in c.items() if k.endswith('!') and v]
    pace = ex.get('pace')
    if pace and abs(pace[0]['penalty %']) > PACE_LIMIT:
        keys.append('pace %+.1f%%' % pace[0]['penalty %'])
    u = unit_tests(broken, states, neg=False)
    keys += [k for k, v in u.items() if k.endswith('!') and v]
    return keys


def menu_tests(z80, states):
    """The in-game menu at the update's end (8796), from the states verify collected there, in the sprite build of
    each language: with G and H held the menu opens; Options; 3 and 4 switch both
    trainers on; ENTER resumes. Against the same hook with no key: the same registers and R, the same RAM but the two
    trainer bytes, the AY's volumes back, the MMU and the display registers back. The controls: a hook that never calls
    the menu (no trainer changes) and R one off are both caught. -> Counter"""
    from . import pausemenu
    c = Counter()
    xs = [x for x in states if x[0] == UPDATE_EXIT][:3]
    script = (('g', 'h'), (), ('2',), (), ('3',), (), ('4',), (), ('enter',))
    for stock in (False,):                     # the builds the patch offers: hardware sprites, each language
        for lang in ('es', 'en'):
            p = Patch(z80, stock=stock, lang=lang)
            for x in xs:
                _, regs, mem, code, data = x
                pm = _patched(mem, p)
                st0 = _state(p, code, data, 3)
                st0.ay[8:11] = b'\x0F\x0C\x0A'
                want, v0, m0, _t = run_hook(p, st0, pm, regs, MEET[UPDATE_EXIT])
                st1 = _state(p, code, data, 3)
                st1.ay[8:11] = b'\x0F\x0C\x0A'
                got, v1, m1, _t = run_hook(p, st1, pm, regs, MEET[UPDATE_EXIT], limit=40000000,
                                           keyboard=pausemenu.keyboard(script, hold=96))
                name = 'in-game menu (%s, %s)' % ('original graphics' if stock else 'sprites', lang)
                if _regs_differ(want, got):
                    c[name + ': registers or R differ from the hook with no key!'] += 1
                if v1.mem[T_OBEY] != 0x3A or v1.mem[T_DAYS] != 0x00:
                    c[name + ': the trainers were not switched on!'] += 1
                diff = [a for a in range(BANK, 0x10000) if v1.mem[a] != v0.mem[a] and a not in (T_OBEY, T_DAYS)
                        and not want[12] - DEAD <= a < want[12]]
                if diff:
                    c[name + ': RAM differs!'] += 1
                if bytes(st1.ay[8:11]) != b'\x0F\x0C\x0A' or not m1.c['AY writes']:
                    c[name + ': the AY\'s volumes not kept or not silenced!'] += 1
                if any(m1.nr.get(r) != m0.nr.get(r) for r in (0x50, 0x51, 0x52, 0x56, 0x69, 0x15, 0x68)):
                    c[name + ': MMU or display registers not restored!'] += 1
                c[name + ': opened, both trainers switched on, resumed: cases'] += 1
    # the controls
    x = xs[0] if xs else None
    if x:
        import copy
        p = Patch(z80)
        b = copy.deepcopy(p)
        a = b.syms['neg_pz'] - 0x2000
        b.ram[a:a + 3] = b'\x00\x00\x00'
        b.extra_banks = dict(b.extra_banks)
        b.extra_banks[CODE_PAGE // 2] = bytes(b.ram) + bytes(b.page)
        _, regs, mem, code, data = x
        st = _state(b, code, data, 3)
        got, v, m, _t = run_hook(b, st, _patched(mem, b), regs, MEET[UPDATE_EXIT], limit=40000000,
                                 keyboard=pausemenu.keyboard(script, hold=96))
        c['in-game menu: a hook that never calls it caught' if v.mem[T_OBEY] != 0x3A else 'in-game menu: a hook that never calls it MISSED!'] += 1
    return c


# ---- the .nxc: trainers, the release tapes -----------------------------------------------------------------------------
# The release tapes a player may have that load to the recording's start state (tried with nxc.add_target: each gives
# every build byte for byte). Refused, other data: the MCM re-release, [a3], [m] (also sold as (es)[a].tzx and .Tzx).
TAPES = (('Abadia del Crimen, La (1988)(Opera Soft)(128K)(ES)[a].tzx', '1ceff29b318a74f604162c64041a8fc8448a545735f7fb3e2d5135b9f15ed87d'),
         ('Abadia del Crimen, La (1988)(Opera Soft)(128K)(ES)[a2].tzx', 'd25939029066b84cf4cc003e700f97642c406bba53165c64633f2d13026c01e1'),
         ('Abadia del Crimen, La (1988)(Opera Soft)(128K)(ES)[a].tap', '919818e1fde6a5bbcce6c44bd0c801b0571a842e6bd36af61d234be0e7357cf8'))
TAPE_RESIDUAL = BANK + 0x1400          # not-address: the start state's bytes no tape block holds, at most (20,802 measured:
                                        # the game's state after its loader and set-up; Light Force's is 17,408)
LOADING = 'd8bf32d58f76fdc926bff5b2911d1dc45f293cecf2b5900b6bf77dabce329128'   # the loading picture as the tapes hold it
TESTED = ('Verified against its recording (the whole replay identical); started in OverSpec through the NXC menu, '
          '2026-12-08; not yet played on a ZX Spectrum Next.')     # INF1 tested: every published patch says how
NOTES = ('G and H together in play: the in-game menu (resume; Options: Infinite obedience and Infinite days on and off). '
         'Language: English, or Spanish (the release\'s own words). The figures are hardware sprites in the play '
         'window\'s colours. The English is a new translation from the Spanish.')


def _loading(tape, nxc):
    """-> the offset in the tape file of the loading picture, or None: the 6,912 bytes after the flag of its screen block."""
    import hashlib
    for at, n in nxc.tape_blocks(tape, nxc.kind_of_name('t.tzx' if tape[:7] == b'ZXTape!' else 't.tap')):
        if n == 6914 and hashlib.sha256(tape[at + 1:at + 6913]).hexdigest() == LOADING:
            return at + 1
    return None


def package(a, z80, out, name, spr, rep, say, colours=None, toggles=None, checks=None, needs=()):
    """The .nxc: nxcout.make's for the start snapshot (the trainers from GAME.pok), then each trainer checked against the
    game's code and against every build (it changes only its own byte), "untested on a Next", and every release tape of
    TAPES found beside --tape or beside the snapshot as one more file it accepts, each checked to give every build and
    every trainer's build byte for byte. With a tape the recipe names the tape, what a player has, and maps its loading
    picture."""
    import hashlib
    from pathlib import Path
    from . import nxc, nxcout
    dst = Path(nxcout.make(a, z80, out, name, spr, rep, say, colours, toggles, checks, needs))
    game, want = Path(z80).read_bytes(), Path(spr).read_bytes()
    s = zt.Z80Snapshot(str(z80))
    for tname, ad, off, on in TRAINERS:
        b, at = _bank(ad)
        if s.banks[b][at] != off:
            raise ValueError('%s: the game\'s byte at %04X is not the one the trainer replaces' % (tname, ad))
    f = dst.read_bytes()
    got = {n.lower(): n for _flags, n, _p in nxc.trainers(f)}
    if sorted(got) != sorted(t[0].lower() for t in TRAINERS):
        raise ValueError('the .nxc\'s trainers are %s, not this engine\'s' % sorted(got))
    f = nxc.set_field(f, game, 'cheats_source', 'the archive POKEs for the release, each checked against the game\'s code')
    f = nxc.set_field(f, game, 'hardware', 'Untested on a physical Next.')
    f = nxc.set_field(f, game, 'tested', TESTED)
    f = nxc.set_field(f, game, 'notes', NOTES)
    profile = getattr(a, 'nxc_language_profile', None)
    choices = [(dict(), want)]
    if profile:
        if profile.get('stock'):
            choices.append((dict(colours='Original graphics'), Path(profile['stock']).read_bytes()))
        for lname, item in profile['translations'].items():
            choices += [(dict(language=lname, **({'colours': colour} if colour else {})), Path(ref).read_bytes())
                        for colour, ref in item['builds'].items()]

    def check(src, label):
        for kw, ref in choices:
            if nxc.apply(f, game=src, **kw) != ref:
                raise ValueError('applied to %s with %s the .nxc does not give that build' % (label, kw or 'the default'))
            for tname, ad, off, on in TRAINERS:
                exp = {k: bytearray(v) for k, v in nxc.nex_banks(ref).items()}
                b, at = _bank(ad)
                if exp[b][at] != off:
                    raise ValueError('%s: the build\'s byte at %04X is not the game\'s' % (tname, ad))
                exp[b][at] = on
                if {k: bytes(v) for k, v in exp.items()} != nxc.nex_banks(nxc.apply(f, game=src, chosen=(got[tname.lower()],), **kw)):
                    raise ValueError('applied to %s with %s the trainer %s changes more than its own byte' % (label, kw, tname))
    check(game, 'the start snapshot')
    sha = lambda b: hashlib.sha256(b).hexdigest()
    known = {h: n for n, h in TAPES}
    given = [Path(t) for t in (getattr(a, 'tape', None) or [])]
    if len(given) > 1:
        raise ValueError('La Abadia del Crimen: one --tape, the release the recipe names; other releases are found beside it')
    found = []
    if given:
        if sha(given[0].read_bytes()) not in known:
            raise ValueError('--tape %s is not a release this engine knows (TAPES in nexclash/abadia_del_crimen.py)' % given[0].name)
        found.append((given[0], given[0].read_bytes()))
    folder = given[0].parent if given else Path(z80).parent
    for tname, h in TAPES:
        t = folder / tname
        if t.is_file():
            data = t.read_bytes()
            if sha(data) == h and all(data != d for _p, d in found):
                found.append((t, data))
    for _path, data in found:
        tname = known[sha(data)]
        f = nxc.add_target(f, game, data, nxc.kind_of_name(tname.lower()), dict(file=tname, title='La Abadia del Crimen'), TAPE_RESIDUAL)
        check(data, tname)
    check(game, 'the start snapshot')
    dst.write_bytes(f)
    say('            trainers: %s (off unless chosen; each changes only its own byte, checked in every build)' % ', '.join(sorted(got.values())))
    if found:
        first = found[0][1]
        a.nxcr_media = [str(found[0][0])]                    # the recipe names what a player has: the tape
        at = _loading(first, nxc)
        if at is not None and isinstance(getattr(a, 'nxcr_features', None), dict):
            tid = 'target-%d' % nxc.check_key(f, first).target['index']
            a.nxcr_features['loading-screen'] = dict(
                label='Loading screen', binding='base', effect='display', categories=['loading-screens'],
                description='The tape\'s loading picture: its 6,912-byte screen block (byte %d of %s). The build starts '
                            'in play and does not show it. Mapped for export from the player\'s tape; preview only.' % (at, known[sha(first)]),
                source='nexclash/abadia_del_crimen.py: LOADING', verification='Load the tape and compare the picture.',
                mapped={'loading-screen': dict(label='Loading screen', kind='loading-screens', access='preview', file='loading-screen.png',
                                               codec='nxc.spectrum-loading-screen@1',
                                               params=dict(source='first-original', offset=at, sha256={tid: LOADING}), spans=[])})
        say('            also accepts %d tape(s): %s; each gives every build and every trainer\'s build byte for byte (%d bytes in all)'
            % (len(found), ', '.join(known[sha(d)] for _p, d in found), len(f)))
    else:
        say('            accepts the start snapshot only: no release tape (TAPES) was given with --tape or found beside the snapshot')
    return str(dst)


# ---- nexclash.py auto -------------------------------------------------------------------------------------------------
PUBLISHER = 'Opera Soft, 1988'
VARIANTS = (('_sprites', False, 'en'), ('_sprites_es', False, 'es'))   # a monochrome game: hardware sprites only, no
                                                                    # Original graphics (no colour to clash; owner, 2026-12-08)


def proof_patch(z80):
    """The build the replay, the unit cases and the broken builds run on: the sprite build with the release's own text.
    Any recording of the Spanish game loses sync once English text is decoded (the decoder's time changes), so the
    English default is tied to it by translation_only() instead: the same bytes but the translation's."""
    return Patch(z80, lang=RELEASE_LANGUAGE)


def translation_only(a_nex, b_nex, z80):
    """-> the bytes two builds differ in outside the translation's ranges and the in-game menu's pictures (none expected
    between a language's build and the release-text build of the same graphics)."""
    from . import nextboot
    ba, bb = nextboot.load_nex(str(a_nex))[0], nextboot.load_nex(str(b_nex))[0]
    s = zt.Z80Snapshot(str(z80))
    ranges = [(b, at, at + len(new)) for b, at, new in translation({k: bytes(v) for k, v in s.banks.items()}, 'en')]
    p = Patch(str(z80))                     # and the in-game menu's two pictures, each language's labels
    for sym in ('HOME_ART', 'OPTIONS_ART'):
        ranges.append((ART_PAGE // 2, p.syms[sym], p.syms[sym] + 0x1000))
    out = []
    for bank in sorted(set(ba) | set(bb)):
        x, y = ba.get(bank, b''), bb.get(bank, b'')
        for i in range(max(len(x), len(y))):
            if (x[i] if i < len(x) else None) != (y[i] if i < len(y) else None) and \
                    not any(bank == b and lo <= i < hi for b, lo, hi in ranges):
                out.append((bank, i))
    return out


def _replay(z80, rzx, stop, collect):
    if not stop or stop >= PAR_MIN:
        return verify_parallel(proof_patch(z80), rzx, stop=stop, collect=collect)
    got = verify(proof_patch(z80), rzx, stop=stop, collect=collect)
    return got if collect else (got[0], got[1], [])


def _negative(z80, name, rzx, stop, states):
    return name, run_negative(negative_patches(proof_patch(z80))[name], rzx, stop, states)


def auto(a, z80, name, out, say):
    """nexclash.py auto: the plain conversion and the two builds (hardware sprites, English and Spanish),
    each boot-checked; with --rzx the replay proof, the unit cases, the in-game menu's cases and the broken builds."""
    import concurrent.futures
    import hashlib
    import json
    from pathlib import Path
    from . import runchecks
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if not getattr(a, 'publisher', None):
        a.publisher = PUBLISHER
    a.nxcr_features = features(zt.Z80Snapshot(str(z80)))
    a.tape_packager = package
    md5 = lambda f: hashlib.md5(Path(f).read_bytes()).hexdigest()
    say('Game      : La Abadia del Crimen (Opera Soft, 1988, 128K)')
    say('Engine    : abadia_del_crimen; the figures as 4-bit hardware sprites in front of the unchanged screen, cut out '
        'by an owner bit kept beside every bit of the game\'s sprite buffer; original pace; G+H in play: the in-game menu')
    ok = True
    plain = out / (name + '.nex')
    zt.convert(str(z80), str(plain), quiet=True, keep_printer_buffer=True)
    bad = boot_check(plain, z80, None)
    ok = ok and not bad
    say('Plain     : %s  %s  boot %s' % (plain.name, md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    builds = {}
    for suffix, stock, lang in VARIANTS:
        f = out / (name + suffix + '.nex')
        build(z80, f, stock=stock, lang=lang)
        bad = boot_check(f, z80, Patch(z80, stock=stock, lang=lang))
        ok = ok and not bad
        builds[(stock, lang)] = f
        say('%-10s: %s  %s  boot %s  (%s, %s, the in-game menu)' % (
            'Sprites' if lang == 'en' else 'Spanish', f.name, md5(f),
            'OK (registers with R, the 48K the game sees, 7FFD, both alt ROM images; converter loader and NEXLOAD)'
            if not bad else 'MISMATCH %s' % str(bad[:3])[:200],
            'the original graphics' if stock else 'sprites', 'Spanish' if lang == 'es' else 'English'))
    nex = builds[(False, 'en')]
    (out / (name + '_outputs.json')).write_text(json.dumps(dict(default=nex.name, plain=plain.name, colours={}), indent=1))
    a.nxc_language_profile = dict(translations={LANGUAGES[code]: dict(code=code, builds={None: str(builds[(False, code)])})
                                                for code in LANGUAGES})
    for stock in (False,):
        extra = translation_only(builds[(stock, 'en')], builds[(stock, 'es')], z80)
        ok = ok and not extra
        say('Languages : %s English and Spanish builds differ only in the translation\'s bytes: %s' % (
            'original-graphics' if stock else 'sprite', 'YES' if not extra else 'NO, also at %s' % extra[:6]))
    pb, wb = encode(ENGLISH)
    view = bytes(BANK)
    s2 = zt.Z80Snapshot(str(z80))
    banks = {b: bytearray(s2.banks[b]) for b in s2.banks}
    for b, at, new in translation(banks, 'en'):
        banks[b][at:at + len(new)] = new
    view = bytes(BANK) + bytes(banks[5]) + bytes(banks[2]) + bytes(banks[TEXT_BANK])
    got = decode(view)
    want = [' '.join(phrase_tokens(t)).replace(' ,', ',').replace(' .', '.').replace(' ?', '?') for t in ENGLISH]
    tbad = [i for i in range(NPHRASES) if got[i].replace(' ?', '?') != want[i]]
    ok = ok and not tbad
    say('English   : %d phrases, %d words (the decoder takes %d), %d of %d text bytes; read back by the game\'s rules: %s'
        % (NPHRASES, len(set(w for t in ENGLISH for w in phrase_tokens(t) if w not in PUNCT)), MAXWORDS, len(pb) + len(wb),
           TEXT_END - PHRASES, 'IDENTICAL' if not tbad else 'DIFFERS at %s' % tbad[:6]))
    rzxs = list(getattr(a, 'rzx', None) or [])
    if not rzxs:
        say('Verify    : not requested; boot evidence only')
        say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
        return bool(ok)
    quick = getattr(a, 'quick', None)
    if len(rzxs) == 1:                  # one recording: its replay runs here, in chunks side by side when long
        done = [_replay(z80, rzxs[0], quick, 3)]
    else:
        with concurrent.futures.ProcessPoolExecutor(min(len(rzxs), os.cpu_count() or 1)) as pool:
            done = list(pool.map(_replay, [z80] * len(rzxs), rzxs, [quick] * len(rzxs), [3 if i == 0 else 0 for i in range(len(rzxs))]))
    states = []
    for path, (c, ex, got) in zip(rzxs, done):
        states += got
        fail = {k: v for k, v in c.items() if k.endswith('!')}
        pace = (ex.get('pace') or [{}])[0]
        pace_ok = abs(pace.get('penalty %', 0.0)) <= PACE_LIMIT
        ok = ok and not fail and pace_ok and c['copies'] > 0
        say('Verify    : %s %d frames%s (the sprite build with the release\'s Spanish text): %d hooks run (%d sites met), %d updates, %d copies, %d R comparisons, %d RAM bytes, '
            '%d owner-plane bytes, %d sprite pixels compared: %s' % (
                Path(path).name, c['frames'], ' (stop %d)' % quick if quick else '', c['hooks run'],
                sum(v for k, v in c.items() if k.startswith('sites ')), c['updates'], c['copies'], c['R comparisons'],
                c['RAM bytes compared'], c['plane bytes compared'], c['sprite pixels compared'],
                'IDENTICAL' if not fail else 'FAILED %s' % fail))
        say('            most sprites on show %d, pattern bytes uploaded %d; pace over %d timed updates %+.2f%% (limit %.0f%%)%s'
            % (c['most sprites on show'], c['pattern bytes uploaded'], pace.get('updates timed', 0), pace.get('penalty %', 0.0),
               PACE_LIMIT, '' if pace_ok else ' BEYOND THE LIMIT'))
        for k, v in ex.items():
            if k != 'pace':
                say('            %s: %s' % (k, str(v)[:300]))
    counts = unit_tests(proof_patch(z80), states)
    fail = {k: v for k, v in counts.items() if k.endswith('!')}
    ok = ok and not fail and bool(counts.get('every site, every speed: cases'))
    say('Unit      : %s: %s' % ('PASSED' if not fail else 'FAILED', dict(counts)))
    mc = menu_tests(z80, states)
    fail = {k: v for k, v in mc.items() if k.endswith('!')}
    ok = ok and not fail
    say('Menu      : %s: %s' % ('PASSED' if not fail else 'FAILED', dict(mc)))
    names = list(negative_patches(proof_patch(z80)))
    stop = min(x for x in (quick, NEG_STOP) if x)
    with concurrent.futures.ProcessPoolExecutor(min(len(names), os.cpu_count() or 1)) as pool:
        neg = list(pool.map(_negative, [z80] * len(names), names, [rzxs[0]] * len(names), [stop] * len(names), [states] * len(names)))
    missed = [n for n, keys in neg if not keys]
    ok = ok and not missed
    outcomes = {n: bool(keys) for n, keys in neg}
    outcomes['a hook that never calls the in-game menu'] = bool(mc.get('in-game menu: a hook that never calls it caught'))
    runchecks.negatives(runchecks.RUN, outcomes)
    say('Negatives : %d of %d broken builds caught (%s, %d frames, then the unit cases)%s' % (
        len(neg) - len(missed), len(neg), Path(rzxs[0]).name, stop, '; MISSED %s' % missed if missed else ''))
    for n, keys in neg:
        say('            %s: %s' % (n, ', '.join(keys)[:150] or 'NOT CAUGHT'))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return bool(ok)


# ---- the contributor recipe (a.nxcr_features) ---------------------------------------------------------------------------
HUD_AT, HUD_LINES = 0x0000, 32          # bank 4: the panel's 32 lines of 32 bytes, top to bottom (screen lines 160-191)
HUD_ATTR_AT = 0x0400                    # bank 4: its 4 rows of attributes
TILES = ((4, 0x2000, 'drawn into the sprite buffers (0x8DAA)'), (7, 0x1B00, 'drawn straight onto the screen (0x8D88)'))
FONT_BANK_OFFSET, FONT_GLYPHS = FONT_AT - BANK, 0x5A - 0x2D + 1   # bank 5: '-' to 'Z'
TEXT_GLYPHS = ''.join(chr(c) for c in range(0x20, 0x5B))           # the bytes the game prints are their own ASCII codes
WORD_GLYPHS = TEXT_GLYPHS + 'abcdefghijklmnopqrstuvwxyz'             # and a word's last letter (bit 7 set) as lower case
PRIVATE_USE = 0xE000                    # not-address: the Unicode private-use area, glyphs for bytes no word uses
# the figure graphics the game draws over the whole recording (probes/figure_bases.py at 0x8931: the record's pointer
# IY+7, bytes a row IY+5, lines IY+6, the largest the game gives each): (bank, offset, bytes a row, lines, part). Some
# overlap: frames of one animation share rows. A record whose byte 11 has bit 7 clear is drawn in two parts (0x89A5):
# its first 10 rows from IY+7 (a head), the rest from the body table at 0x8713 indexed by byte 11 (16 entries, 12
# bodies, stored one after another from bank 4 0x1459; each body's lines are the gap to the next).
FIGURE_HEAD_ROWS = 10                   # not-address: rows 0x89A7 compares with
FIGURES = (
    (4, 0x0C00, 5, 36, 'whole'),
    (4, 0x0CB4, 5, 34, 'whole'),
    (4, 0x0D5E, 5, 34, 'whole'),
    (4, 0x0E08, 5, 35, 'whole'),
    (4, 0x0EB7, 5, 33, 'whole'),
    (4, 0x0F66, 4, 33, 'whole'),
    (4, 0x0FEA, 5, 32, 'whole'),
    (4, 0x108A, 5, 32, 'whole'),
    (4, 0x112A, 5, 31, 'whole'),
    (4, 0x11C5, 4, 30, 'whole'),
    (4, 0x123D, 4, 30, 'whole'),
    (4, 0x12B5, 4, 30, 'whole'),
    (4, 0x1349, 6, 40, 'whole'),
) + tuple((4, 0x1459 + o, 5, n, 'body') for o, n in (
    (0x000, 26), (0x082, 24), (0x0FA, 24), (0x172, 25), (0x1EF, 23), (0x262, 23), (0x2D5, 26), (0x357, 24), (0x3CF, 24),
    (0x447, 25), (0x4C4, 23), (0x537, 23))) + tuple((4, 0x1A03 + 0x32 * k, 5, FIGURE_HEAD_ROWS, 'head') for k in range(14)) + (
    (4, 0x25C0, 4, 12, 'whole'),
    (4, 0x25F0, 4, 12, 'whole'),
    (4, 0x3C80, 4, 12, 'whole'),
    (4, 0x3CB0, 4, 12, 'whole'),
    (4, 0x3CE0, 4, 12, 'whole'),
    (4, 0x3D10, 4, 12, 'whole'),
)
FIGURE_PART = {'whole': 'Figure graphic', 'head': 'Head graphic (a two-part figure\'s first 10 rows)',
               'body': 'Body graphic (a two-part figure\'s rows from 10 on, through the table at 0x8713)'}


def _span(bank, offset, length):
    return dict(bank=bank, offset=offset, length=length)


def _fixed_slot(at, n, label):
    b, off = _bank(at)
    return dict(label=label, kind='text', access='preview', file='text-%04x.txt' % at, codec='nxcr.text-slot@1',
                params=dict(glyphs=TEXT_GLYPHS, first=0x20, end='terminator', terminator=0xFF), spans=[_span(b, off, n + 1)],
                notes='Printed by 0x8FC5 from the bytes after its CALL; the code goes on after the 0xFF, so a new text has '
                      'the same length. < prints a comma, = a full stop.')


def _text_assets(view, lang):
    """The dialogue's word dictionary and the fixed strings, as a build of lang holds them."""
    tag = '-' + lang                                    # every text asset carries its language (up-ru, continue-es)
    words_at = view[WORDS_OPERAND] | view[WORDS_OPERAND + 1] << 8
    k = words_at
    for _ in range(MAXWORDS):
        while not view[k] & 0x80:
            k += 1
        k += 1
        if k >= TEXT_END:
            break
    n_words = sum(1 for a in range(words_at, k) if view[a] & 0x80)
    out = {}
    # the words: bytes 0x20-0x5A as themselves, 0xC1-0xDA (a word's last letter) as a-z, the bytes between (never used)
    # as private-use characters, so that every glyph is unique as the codec asks
    out['words' + tag] = dict(
        label='Dialogue words (%d)' % n_words, kind='text', access='preview', file='words%s.txt' % tag, codec='nxcr.text@1',
        params=dict(glyphs=''.join(chr(c) if 0x20 <= c <= 0x5A else ('abcdefghijklmnopqrstuvwxyz'[c - 0xC1] if 0xC1 <= c <= 0xDA
                                   else chr(PRIVATE_USE + c)) for c in range(0x20, 0xDB)), first=0x20, pad=' '),   # unused bytes:
                                                                                                        # private-use glyphs
        spans=[_span(TEXT_BANK, words_at - BX, k - words_at)],
        notes='Every word the phrases use, one after another; a lower-case letter is a word\'s last (bit 7 set). The 56 '
              'phrases at 0xC000 in bank 3 are word numbers (0xF9 joins the next word with no space; 0xFA-0xFE a mark; '
              '0xFF ends a phrase) and are not mapped: no NXCR codec reads them.')
    for at, (es, en) in FIXED.items():
        out['text-%04x%s' % (at, tag)] = dict(_fixed_slot(at, len(es), 'Message at %04X' % at), file='text-%04x%s.txt' % (at, tag))
    b, off = _bank(HOURS_AT)
    out['hours' + tag] = dict(label='Hours of the day', kind='hud', access='preview', file='hours%s.txt' % tag, codec='nxcr.text@1',
                              params=dict(glyphs=TEXT_GLYPHS, first=0x20, pad=' '), spans=[_span(b, off, 49)],
                              notes='Seven fields of 7 characters shown on the panel. The Spanish joins letters in the font\'s '
                                    '- . / > glyphs to fit VISPERAS and COMPLETAS.')
    return out


def features(snap):
    """a.nxcr_features: where the game's figures, scenery tiles, panel, font and text are in the build's banks, read from
    this snapshot. Everything is access 'preview': nothing has been put through the Workbench for this game."""
    banks = {b: bytes(snap.banks[b]) for b in snap.banks}
    src = 'nexclash/abadia_del_crimen.py: features'
    figs = {}
    for bank, off, w, h, part in FIGURES:
        figs['figure-%d-%04x' % (bank, off)] = dict(
            label='%s, bank %d at %04X, %d x %d' % (FIGURE_PART[part], bank, BX + off if bank not in (5, 2) else B2 + off if bank == 2 else BANK + off, 4 * w, h),
            kind='sprites', access='preview', file='figure-%d-%04x.png' % (bank, off), codec='nxcr.mono@1',
            params=dict(width=8 * w, height=h), spans=[_span(bank, off, w * h)],
            notes='Two bits a pixel, four pixels a byte; the game turns each byte into a mask and an ink nibble through '
                  'its tables at 0xC800 and 0xC900 in bank 4. The sheet shows the bits as they are stored.')
    tiles = {}
    for bank, off, use in TILES:
        tiles['tiles-bank%d' % bank] = dict(
            label='Scenery tiles, 256 of 16 x 8 (bank %d)' % bank, kind='tiles', access='preview', file='tiles-bank%d.png' % bank,
            codec='nxcr.mono@1', params=dict(width=32, height=8 * 256), spans=[_span(bank, off, 8192)],
            notes='Each 32-pixel line is one tile line: mask, ink, mask, ink (a clear mask bit is the tile). Tile n is lines '
                  '8n to 8n+7. The same 256 tiles are in bank 4 (%s) and bank 7 (%s): change both.' % (TILES[0][2], TILES[1][2]))
    hud = dict(label='Panel, 256 x 32', kind='hud', access='preview', file='panel.png', codec='nxcr.mono@1',
               params=dict(width=256, height=HUD_LINES), spans=[_span(4, HUD_AT, 32 * HUD_LINES)],
               notes='The panel under the play window, screen lines 160-191, one line after another; its attributes follow '
                     'in bank 4 at 0xC400 (4 rows of 32, not mapped: no attribute codec). The hour, the day, the obsequium bar '
                     'and the objects are drawn over it in play.')
    font = dict(label='Game font, \'-\' to \'Z\'', kind='fonts', access='preview', file='font.png', codec='nxcr.mono@1',
                params=dict(width=8, height=8 * FONT_GLYPHS), spans=[_span(5, FONT_BANK_OFFSET, 8 * FONT_GLYPHS)],
                notes='Glyphs for codes 0x2D to 0x5A, 8 bytes each, as the default (English) build holds them: there W is the '
                      'font\'s own M upside down; in the release (the Spanish builds) W draws an N with a tilde. < a comma, '
                      '= a full stop, @ an opening question mark; - . / > are joined letters for the Spanish hours. A space '
                      'is drawn from 0x73C0.')
    view_es = bytes(BANK) + banks[5] + banks[2] + banks[TEXT_BANK]
    en = {b: bytearray(v) for b, v in banks.items()}
    for b, at, new in translation(en, 'en'):
        en[b][at:at + len(new)] = new
    view_en = bytes(BANK) + bytes(en[5]) + bytes(en[2]) + bytes(en[TEXT_BANK])
    out = {
        'figures': dict(label='Monks, Adso, William and every other figure', binding='base', effect='display',
                        categories=['sprites', 'animations'],
                        description='%d figure graphics the game draws in the recording, shown as hardware sprites in front of '
                                    'the unchanged screen. Which pictures make which animation is not decoded.' % len(figs),
                        source=src, verification='Export a sheet and compare it with the figure in play; preview only.',
                        mapped=figs),
        'scenery': dict(label='Scenery tiles', binding='base', effect='display', categories=['tiles', 'playfields'],
                        description='The 256 isometric tiles every room is built from, in both of their copies.',
                        source=src, verification='Export a sheet and compare a tile with a room in play; preview only.',
                        mapped=tiles),
        'hud': dict(label='Panel', binding='base', effect='display', categories=['hud'],
                    description='The panel under the play window: day, hour, the message strip, the objects, obsequium.',
                    source=src, verification='Export it and compare with the bottom of the screen; preview only.',
                    mapped={'panel': hud, 'hours-en': _text_assets(view_en, 'en')['hours-en']}),
        'font': dict(label='Game font', binding='base', effect='display', categories=['fonts'],
                     description='The 46 glyphs the messages and the panel use.', source=src,
                     verification='Export the sheet and read the glyphs top to bottom; preview only.', mapped={'font': font}),
        'game-text': dict(label='English text', binding='base', effect='display', categories=['text'],
                          description='The default build\'s words: a new dictionary and phrase table in the release\'s own '
                                      'pool (1,942 of its 2,276 bytes), the fixed strings at the release\'s lengths, the hours, '
                                      'and the font\'s W. My own translation from the Spanish.', source=src,
                          verification='Read back by the game\'s rules in every build; shown on screen through the game\'s '
                                       'own scroller (games/abadia_del_crimen.md); preview only.',
                          mapped={k: v for k, v in _text_assets(view_en, 'en').items() if k != 'hours-en'}),
        'text-es': dict(label='Spanish text', binding='Spanish', effect='display', categories=['text', 'hud'],
                        description='The release\'s own words (Opera Soft, 1988), in the Spanish builds: the dialogue\'s '
                                    'dictionary, the end screen, the tape messages, the hours.', source=src,
                        verification='The release\'s bytes, unchanged; the replay proof runs on the Spanish build; preview '
                                     'only.', mapped=_text_assets(view_es, 'es')),
        'pause-menu': dict(label='In-game menu', binding='base', effect='input',
                           description='G and H together in play: the shared NexClash menu. ENTER resumes; Options switches '
                                       'Infinite obedience and Infinite days on and off in the running game. In every build: '
                                       'each language (its labels are that language\'s).',
                           source='asm/pause; asm/abadia_del_crimen_hooks.asm',
                           verification='Open it in play, switch each trainer on and off, resume.'),
        'rooms': dict(label='Rooms of the abbey', binding='base', effect='logic', categories=['maps', 'playfields'],
                      description='Each room is built into a table of tile layers (pointer at 0x6B45, 96 bytes a row) from '
                                  'the abbey\'s room data when the player walks in. The room data itself is not decoded: '
                                  'nothing mapped.', source='games/abadia_del_crimen.md', verification='None: not mapped.'),
        'loading-screen': dict(label='Loading screen', binding='base', effect='display', categories=['title'],
                               description='On the original tape only. This build starts from the recording\'s snapshot and '
                                           'carries no loading screen: nothing mapped.', source='games/abadia_del_crimen.md',
                               verification='None: not mapped.'),
        'music': dict(label='Music and sound', binding='base', effect='audio', categories=['music', 'sfx'],
                      description='AY music and effects, played by the interrupt handler (0x67FB, 0x4B30); unchanged by the '
                                  'build and not mapped.', source='games/abadia_del_crimen.md', verification='None: not mapped.'),
    }
    return out
