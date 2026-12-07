"""Screen text for the automatic recorder: read the 8x8 character cells of the display, turn prompts into keys.

read(screen, rom, ram, chars) -> Reading: the display's text, cell by cell, from these fonts in order:
  rom     the ROM font the machine has loaded (0x3D00), as printed and in bold (each row ORed with itself >> 1);
  chars   the table the CHARS system variable (0x5C36) points at, when it is not the ROM's and its letters and
          digits are ROM-shaped;
  own     a font in RAM found from the screen itself: the 8 bytes of each unread cell are looked up in RAM, hits
          that share an address residue mod 8 form a table, and the character code of each glyph is the offset
          whose glyphs look most like the ROM's (pixel overlap, +-1 pixel shift tolerated).
  Cells match exactly, normal or inverse; a cell whose ink equals its paper is hidden and not read. Drawn logos
  are not read (no general OCR). No font bytes are kept here: every font comes from the machine being recorded.
prompts(lines, inputs) -> Prompts: start candidates in the order to try (control menu: keyboard first; "x TO
  START", "PRESS x", item menus "1 KEYBOARD" / "K. KEYBOARD"; a key-definition prompt answered Q A O P SPACE;
  Y/N; "PRESS ANY KEY"; "C OR D"; the 128K / +3 ROM menu) and control hints ("Q UP A DOWN O LEFT P RIGHT",
  "LEFT - Z"); a tape swap or instruction with no key asked for, or a typed-input prompt, gives no start key and
  is reported instead. Plain pattern and word-list rules (a few in Spanish / German / Polish wording), never a
  table per game.
PromptRecorder / record(), `python -m nexclash.screentext GAME.z80 -o OUT.rzx` (the options of `nexclash.py record`;
  kept out of nexclash.py so no build's dependencies change): the recorder with both: each start round tries what
  the screen says first and falls back to the fixed start keys; input learning tests the hinted keys first. A
  screen without text leaves each round exactly as recorder.Recorder runs it (same seed, same recording); after
  text no rule matches, the fallback round breaks ties between equally good keys in BLIND_ORDER, and when no
  fixed start key starts anything ENTER, SPACE, 1 are tried in that order, held 5 then 25 frames.
selfcheck(): made-up fonts and screens (no game or ROM bytes), for selftest.py --tools."""
import re
from .recorder import Recorder, START_CANDIDATES, parse_script
from .machine import parse_inputs, KEYPOS, KEMPSTON

ROM_FONT = 0x3D00
CHARS = 0x5C36
FULL = b'\xff' * 8
BLANK = bytes(8)


# ------------------------------------------------------------------------------------------- glyphs and fonts

def _int(g):
    return int.from_bytes(g, 'big')


def _shifts(g):
    """The glyph and its eight one-pixel shifts, as 64-bit integers (rows big-endian)."""
    out = []
    for dy in (-1, 0, 1):
        rows = list(g)
        if dy < 0:
            rows = rows[1:] + [0]
        elif dy > 0:
            rows = [0] + rows[:-1]
        for dx in (-1, 0, 1):
            r = [(b << 1) & 0xFF if dx < 0 else b >> 1 if dx > 0 else b for b in rows]
            out.append(_int(bytes(r)))
    return out


class Shapes:
    """The ROM glyphs (codes 32-127) with their shifts, for "looks like character c" scores (0..1)."""
    def __init__(self, rom768):
        self.g = [rom768[i * 8:i * 8 + 8] for i in range(96)]
        self.s = [[(v, v.bit_count()) for v in _shifts(g)] for g in self.g]

    def sim(self, g, code):
        """Best overlap / union of glyph g with ROM character `code` under a one-pixel shift."""
        v = _int(g)
        n = v.bit_count()
        if not n or not 32 <= code < 128:
            return 0.0
        return max(((v & s).bit_count() / (n + c - (v & s).bit_count()) for s, c in self.s[code - 32] if c), default=0.0)

    def row(self, g):
        return [self.sim(g, c) for c in range(32, 128)]


def _chr(code):
    return {0x60: '£', 0x7F: '©'}.get(code, chr(code))


def font_map(table, first=32, keep=None):
    """{glyph bytes: character} for a table of 8-byte glyphs from code `first`; keep(code, glyph) filters."""
    out = {}
    for i in range(len(table) // 8):
        g, code = bytes(table[i * 8:i * 8 + 8]), first + i
        if code > 127 or g in (BLANK, FULL) or (keep and not keep(code, g)):
            continue
        out.setdefault(g, _chr(code))
    return out


def plausible(table, shapes, need=0.45):
    """A 96-glyph table whose letters and digits look like the ROM's (mean score >= need) and that is mostly filled."""
    if len(table) < 768 or sum(1 for i in range(96) if table[i * 8:i * 8 + 8] != BLANK) < 40:
        return False
    codes = list(range(48, 58)) + list(range(65, 91))
    return sum(shapes.sim(table[(c - 32) * 8:(c - 32) * 8 + 8], c) for c in codes) / len(codes) >= need


def rom_ok(rom768):
    """The machine's ROM font: a blank space, then most glyphs filled."""
    return len(rom768) >= 768 and rom768[:8] == BLANK and sum(
        1 for i in range(1, 96) if rom768[i * 8:i * 8 + 8] != BLANK) >= 90


# ------------------------------------------------------------------------------------------- the display

def cells(scr):
    """6912 display bytes (0x4000-0x5AFF) -> 768 (glyph bytes, attribute), row by row."""
    out = []
    for r in range(24):
        base = (r & 0x18) << 8 | (r & 7) << 5
        for c in range(32):
            out.append((bytes(scr[base + (ln << 8) + c] for ln in range(8)), scr[6144 + r * 32 + c]))
    return out


def _inv(g):
    return bytes(x ^ 0xFF for x in g)


class Reading:
    def __init__(self, lines, fonts, read):
        self.lines = lines          # the text lines that hold a word (two letters or digits side by side)
        self.fonts = fonts          # names of the fonts that read a character: rom, rom-bold, chars, own
        self.read = read            # characters read

    def __bool__(self):
        return bool(self.lines)

    def text(self, n=160):
        return ' | '.join(self.lines)[:n]


def own_fonts(unknown, ram, base, shapes, limit=128):
    """Fonts in RAM holding the unread cells' glyphs. unknown: glyph bytes; ram: bytes from address `base`.
    -> [{glyph: char}], each from one table (one address residue mod 8, glyphs within 96 of each other)."""
    hits = {}
    for g in sorted(unknown)[:limit]:
        for v in (g, _inv(g)):
            i, n = ram.find(v), 0
            while i >= 0 and n < 6:
                hits.setdefault(i % 8, []).append((i, v))
                i, n = ram.find(v, i + 1), n + 1
    found = []
    for res, hs in sorted(hits.items()):
        hs.sort()
        start = 0
        for k in range(1, len(hs) + 1):
            if k < len(hs) and hs[k][0] - hs[k - 1][0] <= 768:
                continue
            seg, start = hs[start:k], k
            glyphs = {(a - res) // 8: v for a, v in seg}
            if len(glyphs) < 3 or max(glyphs) - min(glyphs) > 95:
                continue
            gmin, gmax = min(glyphs), max(glyphs)
            rows = {i: shapes.row(v) for i, v in glyphs.items()}
            scores = []
            for off in range(32 - gmin, 128 - gmax):            # character code of glyph i = off + i
                scores.append((sum(rows[i][off + i - 32] for i in rows) / len(rows), off))
            scores.sort(reverse=True)
            best, off = scores[0]
            second = scores[1][0] if len(scores) > 1 else 0.0
            if best < (0.5 if len(glyphs) < 6 else 0.4) or best - second < 0.08:     # chunky fonts score ~0.45
                continue
            lo = max(32, off + gmin - 95)
            table, mapped = {}, set(glyphs.values())
            for code in range(lo, 128):
                a = res + 8 * (code - off)
                if a < 0 or a + 8 > len(ram):
                    continue
                g = ram[a:a + 8]
                if g in (BLANK, FULL):
                    continue
                if g in mapped or shapes.sim(g, code) >= 0.3:
                    table.setdefault(g, _chr(code))
            found.append((len(glyphs), table))
    found.sort(key=lambda t: -t[0])
    return [t for _, t in found]


def read(scr, rom=None, ram=None, base=0x5B00, chars=None):
    """Text on the display. scr: 6912 bytes from 0x4000; rom: the 768-byte ROM font (None: no fonts, no text);
    ram: memory from `base` (CHARS table and own fonts); chars: the CHARS system variable."""
    cs = cells(scr)
    fonts = []
    shapes = Shapes(rom) if rom is not None and rom_ok(rom) else None
    if shapes:
        fonts.append(('rom', font_map(rom)))
        fonts.append(('rom-bold', font_map(bytes(b | b >> 1 for b in rom))))
        if ram is not None and chars is not None and chars + 256 != ROM_FONT and chars + 256 >= base:
            t = ram[chars + 256 - base:chars + 256 - base + 768]
            if plausible(t, shapes):
                fonts.append(('chars', font_map(t)))
    used, unknown = set(), set()

    def decode():
        out = []
        for g, at in cs:
            if g in (BLANK, FULL) or at & 7 == at >> 3 & 7:      # blank, solid, or hidden (ink = paper)
                out.append(' ')
                continue
            ch = None
            for name, f in fonts:
                ch = f.get(g) or f.get(_inv(g))
                if ch:
                    used.add(name)
                    break
            if not ch:
                unknown.add(g)
            out.append(ch or '\x00')
        return out

    txt = decode()
    if shapes and ram is not None and len(unknown) >= 3:
        for f in own_fonts(unknown, ram, base, shapes):
            fonts.append(('own', f))
        if fonts[-1][0] == 'own':
            used.clear()
            txt = decode()
    lines, n = [], 0
    for r in range(24):
        s = ''.join(txt[r * 32:r * 32 + 32]).replace('\x00', ' ')
        s = re.sub(' {3,}', '   ', s).strip()
        if re.search('[A-Za-z0-9]{2}', s):
            lines.append(s)
            n += sum(1 for c in s if c != ' ')
    return Reading(lines, sorted(used) if lines else [], n)


# ------------------------------------------------------------------------------------------- prompt rules

NAMED = {'SPACE': 'SPACE', 'SPACEBAR': 'SPACE', 'ENTER': 'ENTER', 'RETURN': 'ENTER', 'NEWLINE': 'ENTER',
         'FIRE': 'FIRE', 'CAPS': 'SHIFT', 'SHIFT': 'SHIFT', 'SYMBOL': 'SYM', 'SYM': 'SYM'}
VERBS = ('PRESS', 'HIT', 'PUSH', 'TYPE', 'TAP', 'USE', 'PULSA', 'PULSE', 'PRESIONA', 'DRUECKE', 'DRUCKE', 'WCISNIJ',
         'NACISNIJ')
QUOTES = ("'", '"', '`')
HINT = ('UP', 'DOWN', 'LEFT', 'RIGHT', 'FIRE', 'JUMP', 'RISE', 'CLIMB', 'DUCK', 'SHOOT', 'THRUST')
FIRE_WORDS = ('FIRE', 'SHOOT')
DEFINE_ANSWER = {'UP': 'Q', 'DOWN': 'A', 'LEFT': 'O', 'RIGHT': 'P', 'FIRE': 'SPACE', 'JUMP': 'M', 'RISE': 'Q',
                 'CLIMB': 'Q', 'DUCK': 'A', 'SHOOT': 'SPACE', 'THRUST': 'Q'}
CONTROL = [('KEYBOARD', 0), ('KEYS', 0), ('KEY', 0), ('TECLADO', 0), ('TASTATUR', 0), ('CLAVIER', 0), ('CURSOR', 1), ('CURSORS', 1),
           ('SINCLAIR', 2), ('INTERFACE', 2), ('KEMPSTON', 3), ('JOYSTICK', 4), ('PROTEK', 4), ('FULLER', 4), ('AGF', 4)]
STRONG_START = ('START', 'BEGIN', 'PLAY', 'JUGAR', 'COMENZAR', 'EMPEZAR', 'STARTEN', 'SPIELEN', 'SPIELBEGINN')
START = STRONG_START + ('GAME', 'PLAYER', 'GO', 'CONTINUE', 'PLAYERS', 'SPIEL', 'JUEGO')
AVOID = ('DEFIN', 'REDEF', 'INSTRUC', 'HELP', 'SCORE', 'HISCORE', 'MUSIC', 'SOUND', 'DEMO', 'CREDIT', 'QUIT',
         'EXIT', 'LOAD', 'SAVE', 'PAUSE', 'ABORT', 'OPTION', 'TUNE', 'INFO', 'STORY', 'CHANGE', 'SELECT', 'CHOOSE',
         'ABOUT', 'HALL', 'FAME', 'TAPE', 'DISK', 'BREAK', 'RESET', 'ON', 'OFF', 'TWO', 'LEVEL', 'SKILL', '2ND',
         'SECOND')
# The patterns below run on a line's tokens joined by single spaces ("(S/N)?" reads "( S / N ) ?").
# the 128K / +3 ROM's own start menu (Tape Loader / 128 BASIC / Calculator / 48 BASIC; Loader / +3 BASIC ...):
# ENTER takes its first item, the loader
ROM_MENU = re.compile(r'\b128 BASIC\b.*\b(CALCULATOR|48 BASIC)\b|\bLOADER\b.*(\+ 3 BASIC|\bCALCULATOR\b|\bAMSTRAD\b)')
# "any key" with no PRESS in front, and its usual Spanish / German / Polish forms
ANY_KEY = re.compile(r'\bANY (OTHER )?KEY\b|\bA KEY TO\b|\bKEY TO (START|PLAY|CONTINUE|BEGIN)\b'
                     r'|\b(UNA|CUALQUIER) TECLA\b|\bTECLA PARA\b|\b(BELIEBIGE|EINE) TASTE\b'
                     r'|\bTASTE (DRUECKEN|DRUCKEN)\b|^TASTE$|\b(WCISNIJ|NACISNIJ)\b.*\bKEY\b')
# yes / no: (Y/N), (S/N), (J/N), YES/NO, SI/NO, JA/NEIN, Y OR N; the affirmative's key
YES_NO = re.compile(r'\b([YSJ]) / N\b|\b([YSJ]) OR N\b|\b(YES) / NO\b|\b(SI) / NO\b|\b(JA) / NEIN\b')
AFFIRM = {'YES': 'Y', 'SI': 'S', 'JA': 'J'}
NO_FIRST = ('INSTRUC', 'DEFIN', 'HELP', 'CHANGE', 'SURE', 'QUIT', 'MUSIC', 'SOUND', 'LOAD', 'SAVE')
GO_ON = re.compile(r'\b(PLAY|START|CONTINUE|READY|ANOTHER|AGAIN|RESTART|BEGIN|JUGAR|OTRA|NOCHMAL|WEITER)\b')
# a tape swap the recorder cannot do: turn / insert / rewind a tape, the other side (English, Spanish, German
# wording); "TURN OFF THE TAPE RECORDER" is not one
TAPE_SWAP = re.compile(
    r'\b(INSERT|TURN|CHANGE|FLIP|REVERSE|SWAP)\b(?! (OFF|ON)\b).{0,24}\b(TAPE|SIDE|CASSETTE)\b(?! (RECORDER|PLAYER|DECK))'
    r'|\bTAPE OVER\b|\bOTHER SIDE\b|\bSIDE (B|TWO|2)\b|\bREWIND\b|\bNEXT (TAPE|SIDE)\b|\bREBOBIN'
    r'|\b(GIRA|VUELTA|CAMBIA|INTRODUCE|INSERTA)\b.{0,24}\bCINTA\b|\bCARA (B|2|DOS)\b|\bOTRA CARA\b'
    r'|\b(KASSETTE|BAND)\b.{0,24}\b(UMDREHEN|WENDEN|WECHSELN|EINLEGEN)\b|\bSEITE (B|2|ZWEI)\b|\bZURUECKSPULEN\b')
# any other tape instruction: start / stop / play the tape
TAPE_WORD = re.compile(
    r'\b(START|STOP) (THE |YOUR )?(TAPE|CASSETTE)\b|\bPLAY (THE |NEXT )?(TAPE|CASSETTE)\b|\bSET (THE )?TAPE\b'
    r'|\b(PON|PARA|DETEN|ARRANCA)\b.{0,24}\bCINTA\b|\b(KASSETTE|BAND)\b.{0,24}\b(STOPPEN|ANHALTEN|STARTEN)\b')
TAPE_ACTION = re.compile(TAPE_SWAP.pattern + '|' + TAPE_WORD.pattern)
SAVING = re.compile(r'\bSAV(E|ING)\b|\bGRABAR\b|\bSPEICHERN\b')     # saving to tape is not loading: never a stop
TAPE_INDEX = re.compile(r'\bSIDE (1|A|ONE)\b.*\bSIDE (2|B|TWO)\b')
# a choice offered by key with no verb: "COURSE C OR D", "SPEED 1, 2 OR 3" (one-character keys) and "SELECT
# JOYSTICK OR KEYBOARD" (control words, answered by their first letters, the keyboard first)
KEY_CHOICE = re.compile(r'(?:^|(?<= ))([A-Z0-9])((?: , [A-Z0-9])*)(?: ,)? OR ([A-Z0-9])\b')
WORD_CHOICE = re.compile(r'\b(SELECT|CHOOSE|PICK)\b.*?\b([A-Z]{3,})((?: , [A-Z]{3,})*)(?: ,)? OR ([A-Z]{3,})\b')
# the program already running and waiting for typed words (a text adventure's prompt)
TYPED = re.compile(r'\bWHAT NOW\b|\bYOUR COMMAND\b|\bWHAT (DO|SHALL|WILL|SHOULD) (YOU|I) (DO|WANT)\b'
                   r'|\bWHAT ARE YOUR ORDERS\b|^> ?(_ ?)?$')
# a BASIC report ("0 OK, 0:1") or tape header ("Program: NAME", "Bytes: NAME"): typing RUN, not a start key
BASIC = re.compile(r'^[0-9A-R] [A-Z][A-Z ]* , \d+ : \d+$|^(PROGRAM|BYTES) : ')
# the fixed start keys in the order they started games most often when no text rule applied (measured on recorded
# screens): only a tie-break in the prompt-aware recorders' fallback round after a screen was read with no rule
BLIND_ORDER = ('ENTER', 'SPACE', '1', '5', '2', '3', '4', '0', 'K:FIRE', 'S', 'P', 'N', 'Y', 'J', 'K')
# on a read screen no rule gave a key for, when the fallback round started nothing: these keys in order, held 5 then
# 25 frames, the first that does something taken (ENTER first: also the key a BASIC report or listing takes)
FALLBACK = BLIND_ORDER[:3]
KEYSLOT_PUNCT = '.-:=)]>'


def _tokens(line):
    """Upper-case words, numbers and single punctuation marks; in a word of two letters or more the digits a font
    may share with letters read as those letters (KEYB0ARD, 5TART)."""
    out = []
    for t in re.findall(r'[A-Z0-9]+|[^\sA-Z0-9]', line.upper()):
        if sum(1 for c in t if c.isalpha()) >= 2:
            t = t.translate(str.maketrans('051', 'OSI'))
        out.append(t)
    return out


def _key_at(toks, i):
    """(key name, tokens used) for a key written at toks[i] ('Q', '8', 'SPACE', 'CAPS SHIFT', 'ANY KEY'), else None."""
    t = toks[i]
    nxt = toks[i + 1] if i + 1 < len(toks) else ''
    if t in ('ANY', 'A') and nxt in ('KEY', 'BUTTON'):
        return 'ANY', 2
    if t in NAMED:
        if t in ('CAPS', 'SYMBOL') and nxt == 'SHIFT':
            return NAMED[t], 2
        if t == 'SPACE' and nxt == 'BAR':
            return 'SPACE', 2
        return NAMED[t], 1
    if len(t) == 1 and t.isalnum():
        return t, 1
    return None


def _cls(words):
    """'control' (rank) | 'start' | 'avoid' | 'hint' | None for the words of one menu item."""
    w = [x for x in words if x.isalnum()][:4]
    if not w:
        return None, 0
    if w[0] in HINT:
        return 'hint', 0
    if any(x.startswith(a) for x in w for a in AVOID if len(a) > 2 or x == a):
        return 'avoid', 0
    for x in w:
        for c, rank in CONTROL:
            if x == c or len(c) >= 6 and x.startswith(c):          # KEYBOARDISH reads as KEYBOARD
                return 'control', rank
    if w[0] in ('2', '3', '4', 'TWO') and len(w) > 1 and w[1].startswith('PLAYER'):
        return 'avoid', 0                                       # more players than one
    if any(x in ('START', 'BEGIN', 'PLAY') for x in w):
        return 'start', 0
    if any(x in START for x in w):
        return 'start', 1                                       # "1 PLAYER", "GAME": a setting as often as a start
    return None, 0


def _items(toks):
    """Menu items in one line: [(key, words)] for a key written as an item label followed by words."""
    out, i = [], 0
    while i < len(toks):
        k = _key_at(toks, i)
        if not k or k[0] == 'ANY':
            i += 1
            continue
        key, n = k
        prev = toks[i - 1] if i else ''
        j = i + n
        punct = prev in ('(', '[', '<', '"', "'") or (j < len(toks) and toks[j] in KEYSLOT_PUNCT)
        while j < len(toks) and not toks[j].isalnum():
            j += 1
        words = []
        while j < len(toks) and len(words) < 5:
            t = toks[j]
            if t.isalnum():
                if words and len(t) == 1 and (t not in ('A', 'I') or toks[j + 1:j + 2] in (['-'], ['.'], [':'], ['='], [')'])):
                    break                                       # the next item's label ("S - START, I - INFO")
                words.append(t)
            elif t in '([<,;' and words:
                break
            j += 1
        said = prev in VERBS or words[:1] in (['TO'], ['FOR'])
        ws = words[1:] if said and words[:1] in (['TO'], ['FOR']) else words
        # a named key (SPACE, FIRE) or the words A / I are labels only when written as one
        if ws and (said or punct or (len(toks[i]) == 1 and key not in ('A', 'I'))):
            out.append((key, ws, said))
        i += n
    return out


def _pairs(toks, key_first):
    """Control hints in one line: [(word, key)] written as 'Q UP' (key_first) or 'UP Q' / 'UP - Q'."""
    out, i = [], 0
    while i < len(toks):
        if key_first:
            k = _key_at(toks, i)
            if k and k[0] != 'ANY':
                j = i + k[1]
                while j < len(toks) and toks[j] in '-:=.':
                    j += 1
                if j < len(toks) and toks[j] in HINT and not (toks[i] in HINT and len(toks[i]) > 1):
                    out.append((toks[j], k[0]))
                    i = j + 1
                    continue
        elif toks[i] in HINT:
            j = i + 1
            while j < len(toks) and toks[j] in '-:=.':
                j += 1
            k = _key_at(toks, j) if j < len(toks) else None
            if k and k[0] != 'ANY' and not (toks[j] in HINT and len(toks[j]) > 1):
                out.append((toks[i], k[0]))
                i = j + k[1]
                continue
        i += 1
    return out


class Prompts:
    def __init__(self):
        self.start = []             # [(rule, input string for parse_inputs)] in the order to try
        self.hints = []             # [(word, key)]
        self.stop = None            # 'tape action wanted' / 'program is waiting for typed input': no start key
        self.notes = []             # what the screen shows that no key answers ('BASIC report/listing on screen')
        self.seen = []              # wording that would have stopped, but a key was asked for ('tape wording seen')

    def add(self, rule, key):
        if key not in [k for _, k in self.start]:
            self.start.append((rule, key))


def _expand(key, inputs):
    """Inputs to try for a key named on screen: FIRE is a usual fire key or the joystick's fire button (0 first:
    the key games most often take for fire), SPACE kept last but one."""
    if key == 'FIRE':
        ks = ['0', 'K:FIRE', 'SPACE', 'M']
    elif key == 'ANY':
        ks = ['SPACE', 'ENTER']
    elif key == 'SYM':
        ks = ['SYM']
    else:
        ks = [key]
    return [k for k in ks if not (inputs == 'keyboard' and k.startswith('K:'))
            and not (inputs == 'kempston' and not k.startswith('K:') and key not in ('ANY',))]


def _verb_keys(t, avoid):
    """[(verb, key)] for keys written after PRESS / HIT ... in one line's tokens, quoted or not ("HIT 'Y' TO")."""
    out = []
    for i in range(1, len(t)):
        k = _key_at(t, i)
        if not k or k[0] in avoid:
            continue
        if t[i - 1] in VERBS:
            out.append((t[i - 1], k[0]))
        elif t[i - 1] in QUOTES and i >= 2 and t[i - 2] in VERBS:
            out.append((t[i - 2], k[0]))
    return out


def prompts(lines, inputs='auto'):
    """Start candidates and control hints from screen text lines (Reading.lines). Order: the 128K / +3 ROM menu
    (ENTER, alone); the control menu's keyboard (or joystick) item; an explicit PRESS ENTER / PRESS SPACE; a
    key-definition prompt's answers; start items and "x TO START"; Y/N and yes/no questions; keys after PRESS / HIT
    (quoted or not; "PRESS ANY KEY": SPACE, ENTER); a key or control-word choice with no verb ("C OR D", "1, 2 OR
    3", "JOYSTICK OR KEYBOARD"); "ANY KEY" without PRESS; last the first item of a numbered menu. Tape wording
    (turn / insert / rewind / start / stop the tape), not on a menu nor a save prompt, sets .stop when no rule gave
    a key; next to a key asked for the key stays and .seen says so. A typed-input prompt ("WHAT NOW?", ">") sets
    .stop when no other rule gave a key. A BASIC report or tape header is noted in .notes (RUN would be typed
    there, which no start key expresses)."""
    p = Prompts()
    toks = [_tokens(x) for x in lines]
    said = [' '.join(t) for t in toks]
    if ROM_MENU.search(' | '.join(said)):
        p.add('ROM start menu', 'ENTER')
        return p
    controls, starts, plain, avoid, item_keys = [], [], [], set(), set()
    for t in toks:
        pk = max((_pairs(t, True), _pairs(t, False)), key=len)
        for w, k in pk:
            if (w, k) not in p.hints:
                p.hints.append((w, k))
        for key, words, sd in _items(t):
            item_keys.add(key)
            c, rank = _cls(words)
            if c == 'avoid' and sd and words[:1] == ['LOAD'] and len(key) == 1:
                c, rank = 'start', 1                    # "HIT 'Y' TO LOAD": the game's own data, said as the step
            if c == 'control':
                if inputs == 'kempston':
                    rank = rank - 3 if rank >= 3 else rank + 10
                elif rank >= 3:
                    continue                    # a joystick item: the recorder learns the keyboard (or picks K: inputs)
                controls.append((rank, key, words[0]))
            elif c == 'start':
                starts.append((rank, 0 if sd else 1, key, ' '.join(words[:2])))
            elif c == 'avoid':
                avoid.add(key)
            elif c is None and key.isdigit() and len(words[0]) >= 3 and words[0].isalpha():
                plain.append((key, words[0]))
    verb_keys = [vk for t in toks for vk in _verb_keys(t, avoid)]
    for rank, key, w in sorted(controls)[:1]:            # the best control only: it may be selected already
        if key not in avoid:
            for k in _expand(key, inputs):
                p.add('menu %s %s' % (key, w), k)
    for v, key in verb_keys:                             # "PRESS ENTER" / "PRESS SPACE" said outright
        if key in ('ENTER', 'SPACE'):
            p.add('%s %s' % (v, key), key)
    # a key-definition screen ("REDEFINE ... FOR LEFT", "PRESS KEY FOR LEFT", "LEFT ?"): answer each word asked
    flat = [w for t in toks for w in t]
    defining = any(w.startswith(('DEFIN', 'REDEF')) for w in flat)
    if not controls and not starts:
        for t in toks:
            ws = [w for w in t if w in HINT]
            if len(ws) == 1 and not _pairs(t, True) and not _pairs(t, False) and (
                    defining or 'KEY' in t or 'KEYS' in t or t[-1:] == ['?']):
                p.add('define %s' % ws[0], DEFINE_ANSWER[ws[0]])
    for _, _, key, w in sorted(starts):
        if key not in avoid:
            for k in _expand(key, inputs):
                p.add('%s %s' % (key, w), k)
    for t, s in zip(toks, said):
        yn = YES_NO.search(s)
        ask = t[-1:] == ['?'] and t[0] in ('DO', 'ARE', 'WILL', 'WOULD', 'IS', 'SHALL', 'CAN')
        if yn or ask:
            # N first by default: startup questions (instructions, music, a saved game) are usually declined, and
            # declining moved the screen on most recorded answers; the affirmative first where the question is about
            # playing / starting / going on. Both answers stay in the list: no recorded screen had both tried.
            yes = AFFIRM.get(next(g for g in yn.groups() if g), next(g for g in yn.groups() if g)) if yn else 'Y'
            go_on = GO_ON.search(s) and not any(a in s for a in NO_FIRST)
            for k in (yes, 'N') if go_on else ('N', yes):
                p.add('Y/N', k)
    for v, key in verb_keys:
        for kk in _expand(key, inputs):
            p.add('%s %s' % (v, key), kk)
    for s in said:                                       # a choice offered by key with no verb, in the order written
        for m in KEY_CHOICE.finditer(s):
            ks = [m.group(1)] + m.group(2).replace(',', ' ').split() + [m.group(3)]
            if set(ks) & {'N'} and set(ks) & {'Y', 'S', 'J'} or len(set(ks)) < len(ks) or set(ks) & avoid:
                continue                                 # yes / no is answered above; repeated or avoided keys
            for k in ks:
                for kk in _expand(k, inputs):
                    p.add('choice %s' % k, kk)
        m = WORD_CHOICE.search(s)
        if m:
            ws = [m.group(2)] + m.group(3).replace(',', ' ').split() + [m.group(4)]
            rank = dict(CONTROL)
            if all(w in rank for w in ws) and len({w[0] for w in ws}) == len(ws):
                for w in sorted(ws, key=lambda w: rank[w] if inputs != 'kempston' or rank[w] < 3 else rank[w] - 10):
                    for kk in _expand(w[0], inputs):
                        p.add('choice %s' % w, kk)
    if any(ANY_KEY.search(s) for s in said):
        for kk in _expand('ANY', inputs):
            p.add('any key', kk)
    if len({k for k, _ in plain}) >= 3 and not p.start:
        key, w = min(plain)
        if key not in avoid:
            p.add('first item %s %s' % (key, w), key)
    menu = len(item_keys) >= 2 or any(TAPE_INDEX.search(s) for s in said)
    tape = not menu and any(TAPE_ACTION.search(s) and not SAVING.search(s) for s in said)
    if tape and p.start:
        p.seen.append('tape wording seen')     # "STOP THE TAPE THEN PRESS SPACE": the key asked for is pressed
    elif tape:
        p.stop = 'tape action wanted'
    elif not p.start and any(TYPED.search(s) for s in said):
        p.stop = 'program is waiting for typed input'
    if any(BASIC.search(s) for s in said):
        p.notes.append('BASIC report/listing on screen')
    return p


# ------------------------------------------------------------------------------------------- the recorder

def blind_sort(scores, unruled):
    """The fixed start keys' [(new code, key)] best first. Every key is tried and the most new code wins; a tie goes
    to the later key name (Recorder's order, kept whenever no screen text was read, so the recording stays
    recorder.record's), or, after a screen was read that no rule gave a key for, to BLIND_ORDER."""
    if not unruled:
        return sorted(scores, reverse=True)
    return sorted(scores, key=lambda s: (-s[0], BLIND_ORDER.index(s[1]) if s[1] in BLIND_ORDER else len(BLIND_ORDER)))


class PromptRecorder(Recorder):
    """Recorder whose start rounds try what the screen says before the fixed start keys, and whose input learning
    tests the screen's control hints first. With no text a round runs as Recorder's (after text no rule matched,
    ties in the fallback round go by BLIND_ORDER)."""
    text_rounds = 4

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.hints = []
        self.texts = []
        self.picked = None                     # the screen lines a control-menu item was chosen on
        self.unruled = False                   # a screen was read that no rule gave a start key for
        self.wants = []                        # what screens asked for that no key gives (tape, typed input, RUN)
        self.seen = []                         # tape wording next to a key asked for (the key is pressed)

    def screen(self):
        """The display's text now; its control hints are kept for learn_inputs."""
        rom = self._view(ROM_FONT, 0x4000)
        ram = self._view(0x5B00, 0x10000)
        chars = ram[CHARS - 0x5B00] | ram[CHARS - 0x5B00 + 1] << 8
        r = read(self._attrs(0x4000, 0x5B00), rom, ram, 0x5B00, chars)
        if r and r.text() not in [t for t, _ in self.texts]:
            self.texts.append((r.text(), r.fonts))
            p = prompts(r.lines, self.inputs)
            for h in p.hints:
                if h not in self.hints:
                    self.hints.append(h)
            if not p.start:
                self.unruled = True
            for w in ([p.stop] if p.stop else []) + p.notes:
                if w not in self.wants:
                    self.wants.append(w)
                    self.report['screen_wants'] = '; '.join(self.wants)
            for w in p.seen:
                if w not in self.seen:
                    self.seen.append(w)
                    self.report['screen_seen'] = '; '.join(self.seen)
        return r

    def _effect(self, base, steps, frames, idle):
        """New code addresses and display bytes changed against the idle run of the same length."""
        c = self._cov_after(base, steps, frames)
        scr = self._attrs(0x4000, 0x5B00)
        return len(c - idle[0]), sum(1 for x, y in zip(scr, idle[1]) if x != y)

    def _try_text(self, base, reading, wait, tried, fallback=False):
        """The first start candidate from this screen text that does something -> (rule, key, frames held) or None.
        Each is held 5 frames, then (none did anything) 25: some games read the keys only now and then. fallback:
        the candidates are ENTER, SPACE, 1, and only on text no rule gives a key or a stop for."""
        p = prompts(reading.lines, self.inputs)
        lines = tuple(reading.lines)          # one control choice; again only while that menu is still shown
        start = p.start
        if fallback:
            start = [] if p.start or p.stop else [('no rule: %s' % k, k) for k in FALLBACK]
        cands = [rk for rk in start if tried.count(rk[1]) < 2
                 and not (rk[0].startswith('menu') and self.picked not in (None, lines))]
        cands.sort(key=lambda rk: rk[1] in tried)                       # keys already pressed go last
        if not cands:
            return None
        pre = [(frozenset(), wait)] if wait else []
        idle_c = self._cov_after(base, pre, 157)
        idle = (idle_c, self._attrs(0x4000, 0x5B00))
        for hold in (5, 25):
            for rule, k in cands[:6]:
                new, changed = self._effect(base, pre + [(parse_inputs(k), hold), (frozenset(), 2)], 155 - hold, idle)
                if new >= 40 or changed >= 24:
                    return rule, k, hold, lines
        return None

    def auto_start(self, rounds=3):
        chosen, used, plain, tried = [], [], 0, []
        for _ in range(rounds + self.text_rounds):
            base = self.m.save()
            hit, wait = None, 0
            if len([u for u in used if not u.startswith('no rule')]) < self.text_rounds:
                rd = self.screen()
                if rd:
                    hit = self._try_text(base, rd, 0, tried)
                if not hit:
                    self._cov_after(base, [], 150)              # the idle run (its coverage kept apart)
                    rd2 = self.screen()
                    if rd2 and (not rd or rd2.lines != rd.lines):
                        hit = self._try_text(base, rd2, 150, tried)
                        wait = 150
                self.m.load(base)
            if not hit and plain >= rounds:
                break
            if not hit:
                plain += 1
                # Recorder.auto_start's round, unchanged
                idle = self._cov_after(base, [], 150)
                scores = []
                for k in START_CANDIDATES:
                    if self.inputs == 'keyboard' and k.startswith('K:'):
                        continue
                    if self.inputs == 'kempston' and not k.startswith('K:'):
                        continue
                    c = self._cov_after(base, [(parse_inputs(k), 5), (frozenset(), 2)], 150)
                    scores.append((len(c - idle), k))
                scores = blind_sort(scores, self.unruled)
                self.m.load(base)
                if scores and scores[0][0] >= 40:
                    k = scores[0][1]
                    chosen.append(k)
                    self.play([(parse_inputs(k), 5), (frozenset(), 60)])
                    continue
                # nothing started it: on text no rule reads, ENTER, SPACE, 1 in order, held 5 then 25 frames
                rd = self.screen() if self.inputs != 'kempston' else None
                hit = rd and self._try_text(base, rd, 0, tried, fallback=True)
                self.m.load(base)
                if not hit:
                    break
            if hit:
                rule, k, hold, lines = hit
                if rule.startswith('menu') and self.picked is None:
                    self.picked = lines
                used.append(rule)
                tried.append(k)
                chosen.append(('wait %d, ' % wait if wait else '') + k + (' %d' % hold if hold != 5 else ''))
                if wait:
                    self.play([(frozenset(), wait)])
                self.play([(parse_inputs(k), hold), (frozenset(), 60)])
        self.report['start'] = ' then '.join(chosen) if chosen else 'none detected'
        if used:
            self.report['prompts'] = '; '.join(used)
        return chosen

    def learn_inputs(self, keep=6):
        """Recorder.learn_inputs with the screen's hinted keys tested first (they win a merge of equal effects) and
        kept in front: direction / jump keys as movement, fire keys as actions. No hints: Recorder's result."""
        self.screen()
        hinted = []
        for w, k in self.hints:
            ks = [x for x in _expand(k, self.inputs) if x in KEYPOS or x in KEMPSTON]
            for x in ks:
                if x not in [h for _, h in hinted]:
                    hinted.append((w, x))
        if not hinted:
            return super().learn_inputs(keep)
        g = self.m.save()
        self.run(40)
        idle_ram, idle_attr = self._ram(), self._attrs()
        seen, res, hint_ok = {}, [], []
        order = [x for _, x in hinted] + [k for k in list(KEYPOS) + list(KEMPSTON) if k not in [x for _, x in hinted]]
        word = dict((x, w) for w, x in hinted)
        for k in order:
            if self.inputs == 'keyboard' and k in KEMPSTON:
                continue
            if self.inputs == 'kempston' and k in KEYPOS:
                continue
            self.m.load(g)
            self.run(40, frozenset([k]))
            ram = self._ram()
            d = sum(1 for a, b in zip(ram, idle_ram) if a != b)
            if not d or ram in seen:
                continue
            seen[ram] = k
            c = sum(1 for a, b in zip(self._attrs(), idle_attr) if a != b)
            res.append((d, k, c))
            if k in word and c <= 58:
                hint_ok.append(k)
        self.m.load(g)
        res.sort(reverse=True)
        move = [k for k in hint_ok if word[k] not in FIRE_WORDS]
        fire = [k for k in hint_ok if word[k] in FIRE_WORDS]
        self.atoms = (move + [k for d, k, c in res if c == 0 and k not in hint_ok])[:max(keep, len(move))]
        self.actions = (fire + [k for d, k, c in res if 0 < c <= 58 and k not in hint_ok])[:3]
        self.menus = [k for d, k, c in res if c > 58][:3]
        if not self.atoms:
            self.atoms, self.actions = self.actions, []
        self.report['inputs'] = ' '.join(self.atoms) if self.atoms else 'none responded'
        if self.actions or self.menus:
            self.report['inputs'] += ' (actions: %s; menus: %s)' % (' '.join(self.actions) or '-', ' '.join(self.menus) or '-')
        self.report['hints'] = ' '.join('%s=%s' % (w, k) for w, k in self.hints)
        return self.atoms


def record(z80, out_rzx, start=None, script=None, inputs='auto', frames=6000, budget=20000, seed=1, keys=None,
           log=print, room_threshold=0.25, use_prompts=True):
    """recorder.record with PromptRecorder (use_prompts=False or a script: recorder.record itself)."""
    from . import recorder
    if not use_prompts or script:
        return recorder.record(z80, out_rzx, start, script, inputs, frames, budget, seed, keys, log, room_threshold)
    from .rzx import write_rzx
    r = PromptRecorder(z80, seed, inputs, log, room_threshold)
    r.m.cov = r.cov
    r.run(20, frozenset(), r.first)
    if start:
        r.play(parse_script(start))
        r.report['start'] = start
    else:
        r.auto_start()
    r.run(50, frozenset(), r.first)
    if keys:
        r.atoms = [k for k in keys]
        r.report['inputs'] = ' '.join(r.atoms) + ' (given)'
    else:
        r.learn_inputs()
    segs = [(r.first_z80, r.first)] + r.explore(budget, frames)
    if r.texts:
        r.report['screen_text'] = r.texts[0][0]
        r.report['text_fonts'] = ' '.join(sorted({f for _, fs in r.texts for f in fs}))
    write_rzx(out_rzx, segs)
    r.report['rzx'] = out_rzx
    r.report['frames'] = sum(len(f) for _, f in segs)
    return r.report


# ------------------------------------------------------------------------------------------- self-check

def _made_up_font(seed):
    """96 made-up glyphs (codes 32-127; space blank), 6 pixels wide, all different: no ROM or game bytes."""
    import random
    rng, out, seen = random.Random(seed), bytearray(8), {BLANK}
    while len(out) < 768:
        g = bytes([0] + [rng.randrange(256) & 0x7E for _ in range(6)] + [0])
        if g not in seen and sum(bin(b).count('1') for b in g) >= 12:
            seen.add(g)
            out += g
    return bytes(out)


def _put(scr, row, col, text, table, first=32, inverse=False, attr=0x38):
    for i, ch in enumerate(text):
        code = ord(ch)
        g = table[(code - first) * 8:(code - first) * 8 + 8] if ch != ' ' else BLANK
        if inverse:
            g = _inv(g)
        base = (row & 0x18) << 8 | (row & 7) << 5
        for ln in range(8):
            scr[base + (ln << 8) + col + i] = g[ln]
        scr[6144 + row * 32 + col + i] = attr


def selfcheck():
    """Made-up fonts and screens (selftest.py --tools). -> failures
    - a made-up ROM font reads "PREZZ 8 TO START" (start: 8), its inverse cells read, ink = paper cells are not read;
    - a font in RAM (ROM glyphs shifted one pixel, codes 40-90 from an odd address) reads a control menu (start: 1,
      the keyboard), and so does the table CHARS points at; random graphic cells read no text;
    - the rules: control hints both ways round, PRESS ANY KEY, Y/N with instructions (N first), REDEFINE KEYS
      skipped, a key-definition prompt answered, "A GAME BY" not taken for a key; each later rule with a made-up
      positive and a near miss: the 128K / +3 ROM menu (ENTER), "any key" without PRESS and its Spanish / German /
      Polish forms, quoted keys after a verb, PRESS ENTER / SPACE before a menu's first item or a hint key, FIRE as
      0 first, yes / no in other languages (N first; the affirmative first for play / start / go on), start words
      in other languages, a tape swap or instruction with no key asked for (.stop; a key asked for next to tape
      wording is pressed and noted, a save prompt never stops, not on a part-select or side-index menu), typed
      input, a BASIC report noted, a key next to a start word with no verb, a key or control-word choice with no
      verb ("C OR D", "1, 2 OR 3", "JOYSTICK OR KEYBOARD"), the blind tie-break order only after an unruled screen;
    - the recorder: on a made-up snapshot waiting for 8 under "PRESS 8 TO START" the screen's key starts it (the
      fixed start keys do not hold 8); with the text blanked it records the same bytes as recorder.record; under
      "STOP THE TAPE THEN PRESS 8" 8 is pressed and the tape wording noted; under "TURN THE TAPE OVER" no key is
      pressed and the report says a tape action is wanted; on a story screen no rule reads, waiting for 1 held 20
      frames (the fixed start keys, held 5, start nothing), ENTER, SPACE, then 1 are tried and 1 held 25 starts it;
    - the command line: a Pentagon or +3 header, a cut-short file or a refusal ends in one line (exit 1)."""
    import os, tempfile, shutil
    from skoolkit.snapshot import write_snapshot
    from .recorder import record as plain_record
    bad = []
    rom = _made_up_font(1)
    shifted = bytes(b >> 1 for b in rom)

    def lines(scr, ram=None, chars=None):
        return read(bytes(scr), rom, ram, 0x5B00, chars)

    scr = bytearray(6912)
    _put(scr, 5, 3, 'PREZZ 8 TO START', rom)
    _put(scr, 7, 3, 'HIDDEN WORDS', rom, attr=0x3F)
    _put(scr, 9, 3, 'GAME OVER', rom, inverse=True)
    r = lines(scr)
    if r.lines != ['PREZZ 8 TO START', 'GAME OVER'] or r.fonts != ['rom']:
        bad.append('ROM font read %r with %s' % (r.lines, r.fonts))
    if prompts(r.lines).start[:1] != [('8 START', '8')]:
        bad.append('"PREZZ 8 TO START" -> %s' % prompts(r.lines).start)
    ram = bytearray(0x10000 - 0x5B00)
    at = 0x9003 - 0x5B00
    ram[at:at + (91 - 40) * 8] = shifted[(40 - 32) * 8:(91 - 32) * 8]
    scr = bytearray(6912)
    for i, t in enumerate(('1) KEYBOARD', '2) KEMPSTON', '3) SINCLAIR')):
        _put(scr, 8 + 2 * i, 4, t, shifted)
    r = lines(scr, bytes(ram))
    if r.lines != ['1) KEYBOARD', '2) KEMPSTON', '3) SINCLAIR'] or r.fonts != ['own']:
        bad.append('own font read %r with %s' % (r.lines, r.fonts))
    if prompts(r.lines).start[:1] != [('menu 1 KEYBOARD', '1')]:
        bad.append('control menu -> %s' % prompts(r.lines).start)
    ram2 = bytearray(0x10000 - 0x5B00)
    ram2[0xA000 - 0x5B00:0xA000 - 0x5B00 + 768] = shifted
    r = lines(scr, bytes(ram2), 0xA000 - 256)
    if r.lines != ['1) KEYBOARD', '2) KEMPSTON', '3) SINCLAIR'] or r.fonts != ['chars']:
        bad.append('CHARS font read %r with %s' % (r.lines, r.fonts))
    import random
    rng = random.Random(7)
    noise = bytearray(rng.randrange(256) for _ in range(6144)) + bytearray([0x38] * 768)
    r = lines(noise, bytes(rng.randrange(256) for _ in range(0x10000 - 0x5B00)))
    if r.lines:
        bad.append('graphics read as text: %r' % r.lines[:3])
    cases = [
        (['Q UP A DOWN O LEFT P RIGHT'], 'hints', [('UP', 'Q'), ('DOWN', 'A'), ('LEFT', 'O'), ('RIGHT', 'P')]),
        (['LEFT - Z   RIGHT - X   FIRE - SPACE'], 'hints', [('LEFT', 'Z'), ('RIGHT', 'X'), ('FIRE', 'SPACE')]),
        (['PRESS ANY KEY'], 'start', [('PRESS ANY', 'SPACE'), ('PRESS ANY', 'ENTER')]),
        (['DO YOU WANT INSTRUCTIONS (Y/N)?'], 'start', [('Y/N', 'N'), ('Y/N', 'Y')]),
        (['R-REDEFINE KEYS', '0-START GAME'], 'start', [('0 START GAME', '0')]),
        (['1 START GAME', '2 REDEFINE KEYS', '3 KEYBOARD', '4 KEMPSTON'], 'start',
         [('menu 3 KEYBOARD', '3'), ('1 START GAME', '1')]),
        (['REDEFINE KEYS', 'PRESS KEY FOR LEFT'], 'start', [('define LEFT', 'O')]),
        (['A GAME BY SOMEONE'], 'start', []),
        (['1 KEMPSTON', '2 FULLER'], 'start', []),
        (['3 PLAY GAME', '4 PLAY 2ND'], 'start', [('3 PLAY GAME', '3')]),
        # the 128K and +3 ROM start menus; near miss: a game's own "128 BASIC" credit line
        (['TAPE LOADER', '128 BASIC', 'CALCULATOR', '48 BASIC', 'TAPE TESTER'], 'start', [('ROM start menu', 'ENTER')]),
        (['128 +3', 'LOADER', '+3 BASIC', 'CALCULATOR', '48 BASIC'], 'start', [('ROM start menu', 'ENTER')]),
        (['WRITTEN IN 128 BASIC', 'PRESS 5'], 'start', [('PRESS 5', '5')]),
        # "any key" without PRESS, other languages; near miss: a German hint line naming a key
        (['ANY KEY TO PLAY AGAIN'], 'start', [('any key', 'SPACE'), ('any key', 'ENTER')]),
        (['PULSA UNA TECLA'], 'start', [('any key', 'SPACE'), ('any key', 'ENTER')]),
        (['WCISNIJ KEY TO START', 'OR PRESS "Q" TO QUIT'], 'start', [('any key', 'SPACE'), ('any key', 'ENTER')]),
        (["TASTE '8' NACH RECHTS"], 'start', []),
        # quoted keys after a verb; near miss: a quoted key to quit
        (["HIT 'Y' TO LOAD THE DATA"], 'start', [('Y LOAD THE', 'Y')]),
        (['PRESS "I" TO READ'], 'start', [('PRESS I', 'I')]),
        (['PRESS "Q" TO QUIT'], 'start', []),
        # PRESS ENTER / SPACE outranks a menu's first item and a hint key; near miss: a control menu stays first
        (['MENU', '>1 PLAY', '2 INSTRUCTIONS', 'PRESS ENTER'], 'start', [('PRESS ENTER', 'ENTER'), ('1 PLAY', '1')]),
        (['USE KEYS O FOR LEFT', 'THEN PRESS SPACE'], 'start', [('PRESS SPACE', 'SPACE'), ('define LEFT', 'O')]),
        (['1 KEYBOARD', '2 KEMPSTON', 'PRESS SPACE'], 'start', [('menu 1 KEYBOARD', '1'), ('PRESS SPACE', 'SPACE')]),
        # FIRE: 0 and the joystick's fire before SPACE; near miss: keyboard-only input drops the joystick
        (['PRESS FIRE TO START'], 'start', [('FIRE START', '0'), ('FIRE START', 'K:FIRE'), ('FIRE START', 'SPACE'),
                                            ('FIRE START', 'M')]),
        # yes / no in other languages, N first; play / start / go on: the affirmative first; near miss: ON/OFF
        (['INSTRUCCIONES (S/N)?'], 'start', [('Y/N', 'N'), ('Y/N', 'S')]),
        (['NOCHMAL SPIELEN (J/N)'], 'start', [('Y/N', 'J'), ('Y/N', 'N')]),
        (['ANOTHER GAME? YES/NO'], 'start', [('Y/N', 'Y'), ('Y/N', 'N')]),
        (['QUIERES MUSICA SI/NO'], 'start', [('Y/N', 'N'), ('Y/N', 'S')]),
        (['MUSIC ON/OFF'], 'start', []),
        # start words in other languages; near miss: a word that only begins like one
        (['A. VER INDICES', 'B. COMENZAR'], 'start', [('B COMENZAR', 'B')]),
        (['1 = SPIELFELDEDITOR', '2 = SPIELBEGINN', '3 = INFORMATION'], 'start', [('2 SPIELBEGINN', '2')]),
        (['1 SPIELFELDEDITOR'], 'start', []),
        # a tape swap or tape instruction with no key asked for: no key (stop); near misses: a key asked for next to
        # tape wording is pressed (noted), a save prompt never stops, a part-select menu and a side index stay menus
        (['TURN THE TAPE OVER'], 'stop', 'tape action wanted'),
        (['DA LA VUELTA A LA CINTA'], 'stop', 'tape action wanted'),
        (['STOP THE TAPE', 'STOP THE TAPE'], 'stop', 'tape action wanted'),
        (['STOP THE TAPE THEN PRESS SPACE'], 'start', [('PRESS SPACE', 'SPACE')]),
        (['STOP THE TAPE THEN PRESS SPACE'], 'seen', ['tape wording seen']),
        (['Start tape, then press any key'], 'start', [('PRESS ANY', 'SPACE'), ('PRESS ANY', 'ENTER')]),
        (['STOP TAPE.PRESS ANY KEY'], 'stop', None),
        (['SET THE KEY CONTROLS', 'PLEASE STOP THE TAPE AND WAIT', 'KEY CONTROL TO STEER LEFT'], 'stop', None),
        (['To save game start tape and press enter'], 'stop', None),
        (['To save game start tape and press enter'], 'seen', []),
        (['SAVING: START THE TAPE'], 'stop', None),
        (['PRESS ANY KEY & TURN OFF THE', 'TAPE RECORDER'], 'seen', []),
        (['REWIND TO START OF SIDE TWO', 'STOP TAPE. PRESS ENTER'], 'start', [('PRESS ENTER', 'ENTER')]),
        (['SELECT THE PART', '1:PART ONE', '2:PART TWO', '3:PART THREE'], 'stop', None),
        (['SIDE 1 SIDE 2', '1 RAIDERS', '2 PATROL'], 'stop', None),
        # typed input: no key, said; near miss: a key asked for on the same screen
        (['WHAT NOW?'], 'stop', 'program is waiting for typed input'),
        (['>'], 'stop', 'program is waiting for typed input'),
        (['PRESS Z TO START.', 'WHAT NOW?'], 'start', [('Z START', 'Z')]),
        # a BASIC report is noted; near miss: a score line
        (['0 OK, 0:1'], 'notes', ['BASIC report/listing on screen']),
        (['LEVEL 0 : 1'], 'notes', []),
        # a key named next to a start word with no verb; near miss: the next item's label not read as a word
        (['S - START, I - INSTRUCTIONS'], 'start', [('S START', 'S')]),
        (['I - INFO, S - START'], 'start', [('S START', 'S')]),
        # a choice offered by key with no verb, in the order written; control words by first letter, keyboard
        # first; near misses: yes / no stays N first, two words that are not control words, a verb's key first
        (['SELECT JOYSTICK OR KEYBOARD'], 'start', [('choice KEYBOARD', 'K'), ('choice JOYSTICK', 'J')]),
        (['SELECT', 'COURSE C OR D'], 'start', [('choice C', 'C'), ('choice D', 'D')]),
        (['INPUT GAME SPEED', '1,2,or 3'], 'start', [('choice 1', '1'), ('choice 2', '2'), ('choice 3', '3')]),
        (['CONTINUE Y OR N'], 'start', [('Y/N', 'Y'), ('Y/N', 'N')]),
        (['SELECT LEVEL OR SPEED'], 'start', []),
        (['PICK OPTION OR PRESS C'], 'start', [('PRESS C', 'C')]),
    ]
    if prompts(['PRESS FIRE TO START'], 'keyboard').start != [('FIRE START', '0'), ('FIRE START', 'SPACE'),
                                                               ('FIRE START', 'M')]:
        bad.append('FIRE with keyboard input: %s' % prompts(['PRESS FIRE TO START'], 'keyboard').start)
    sc = [(50, 'SPACE'), (50, 'ENTER'), (60, '5'), (50, '1')]
    if blind_sort(sc, False) != sorted(sc, reverse=True) or [k for _, k in blind_sort(sc, True)] != [
            '5', 'ENTER', 'SPACE', '1']:
        bad.append('blind tie-break: %s / %s' % (blind_sort(sc, False), blind_sort(sc, True)))
    for text, what, want in cases:
        got = getattr(prompts(text), what)
        if got != want:
            bad.append('%s: %s %s, want %s' % (text, what, got, want))
    # the recorder on a made-up 48K snapshot: wait for key 8 (port 0xEFFE bit 2), then fill the attributes
    code = bytes.fromhex('F3' '3EEF' 'DBFE' 'CB57' '20F8'            # DI; loop: LD A,EF; IN A,(FE); BIT 2,A; JR NZ,loop
                         '210058' '110158' '01FF02' '3612' 'EDB0'   # LD HL,5800; LD DE,5801; LD BC,2FF; LD (HL),12; LDIR
                         '18FE')                                    # JR $
    t = tempfile.mkdtemp(prefix='nexclash_text_')
    try:
        from .machine import Machine
        z0 = os.path.join(t, 'blank.z80')
        mem = [0] * 49152
        mem[0x8000 - 0x4000:0x8000 - 0x4000 + len(code)] = list(code)
        mem[0x1800:0x1B00] = [0x38] * 768
        write_snapshot(z0, mem, ('pc=32768', 'sp=65000'), (), '48K')
        machine_rom = Machine(z0).view(ROM_FONT, 0x4000)           # the font of the ROM the machine loads
        scr = bytearray(mem[:6912])
        _put(scr, 10, 8, 'PRESS 8 TO START', machine_rom)
        mem[:6912] = list(scr)
        z1 = os.path.join(t, 'text.z80')
        write_snapshot(z1, mem, ('pc=32768', 'sp=65000'), (), '48K')
        rep = record(z1, os.path.join(t, 'p.rzx'), frames=200, budget=200, log=None)
        if not rep.get('start', '').startswith('8') or rep.get('screen_text') != 'PRESS 8 TO START':
            bad.append('recorder on "PRESS 8 TO START": start %r, text %r' % (rep.get('start'), rep.get('screen_text')))
        rep0 = plain_record(z1, os.path.join(t, 'q.rzx'), frames=200, budget=200, log=None)
        if rep0.get('start') != 'none detected':
            bad.append('control: the fixed start keys started it (%r)' % rep0.get('start'))
        record(z0, os.path.join(t, 'a.rzx'), frames=200, budget=200, log=None)
        plain_record(z0, os.path.join(t, 'b.rzx'), frames=200, budget=200, log=None)
        if open(os.path.join(t, 'a.rzx'), 'rb').read() != open(os.path.join(t, 'b.rzx'), 'rb').read():
            bad.append('no screen text: the recording differs from recorder.record\'s')
        scr = bytearray(mem[:6912])
        _put(scr, 10, 2, 'STOP THE TAPE THEN PRESS 8', machine_rom)
        mem[:6912] = list(scr)
        z2 = os.path.join(t, 'tape.z80')
        write_snapshot(z2, mem, ('pc=32768', 'sp=65000'), (), '48K')
        rep = record(z2, os.path.join(t, 'tape.rzx'), frames=200, budget=200, log=None)
        if not rep.get('start', '').startswith('8') or rep.get('screen_seen') != 'tape wording seen' or rep.get(
                'screen_wants'):
            bad.append('recorder on tape wording with a key: start %r, seen %r, wants %r' % (
                rep.get('start'), rep.get('screen_seen'), rep.get('screen_wants')))
        scr = bytearray(mem[:6912])
        _put(scr, 10, 2, 'TURN THE TAPE OVER        ', machine_rom)
        mem[:6912] = list(scr)
        write_snapshot(z2, mem, ('pc=32768', 'sp=65000'), (), '48K')
        rep = record(z2, os.path.join(t, 'swap.rzx'), frames=200, budget=200, log=None)
        if rep.get('start') != 'none detected' or rep.get('screen_wants') != 'tape action wanted':
            bad.append('recorder on a tape swap: start %r, wants %r' % (rep.get('start'), rep.get('screen_wants')))
        # no rule on a read screen, no fixed start key works: ENTER, SPACE, 1 in order (a program that wants 1 held
        # 20 frames: EI; loop: LD B,20; l2: HALT; LD A,F7; IN A,(FE); BIT 0,A; JR NZ,loop; DJNZ l2; then as above)
        mem1 = list(mem)
        held = bytes.fromhex('FB' '0614' '76' '3EF7' 'DBFE' 'CB47' '20F5' '10F5') + code[7:]
        mem1[0x8000 - 0x4000:0x8000 - 0x4000 + len(held)] = list(held)
        scr = bytearray(mem1[:6912])
        _put(scr, 10, 2, 'A LONG STORY ABOUT A HERO', machine_rom)
        mem1[:6912] = list(scr)
        z3 = os.path.join(t, 'story.z80')
        write_snapshot(z3, mem1, ('pc=32768', 'sp=65000'), (), '48K')
        rep = record(z3, os.path.join(t, 'story.rzx'), frames=200, budget=200, log=None)
        if rep.get('start') != '1 25' or rep.get('prompts') != 'no rule: 1':
            bad.append('recorder with no rule: start %r, prompts %r' % (rep.get('start'), rep.get('prompts')))
        # the command line on made-up headers: Pentagon / +3 / cut short / a refusal -> one line, exit 1, no traceback
        from .machine import Refused

        def header(hw, banks, v3=True):
            h = bytearray(32 + (54 if v3 else 23))
            h[30:32] = (54 if v3 else 23).to_bytes(2, 'little')
            h[32:34] = (0x8000).to_bytes(2, 'little')
            h[34] = hw
            return bytes(h) + b''.join(b'\xff\xff' + bytes([3 + b]) + bytes(16384) for b in banks)

        def boom():
            raise Refused('refused for a reason')

        def bad_poke():
            from .search import parse_pokes
            parse_pokes(['0x9000'])

        def no_file():
            open(os.path.join(t, 'no such script.txt')).read()
        for fn, data, want, fn_run in (('pent', header(9, range(8)), 'Pentagon', None),
                                       ('poke', None, 'want [BANK:]ADDR,VALUE', bad_poke),
                                       ('file', None, 'no such script.txt', no_file),
                                       ('plus3', header(7, range(8)), '+3', None),
                                       ('cut', header(0, [], False)[:55] + bytes(100), 'unreadable snapshot', None),
                                       ('ok', None, 'refused for a reason', boom)):
            path = z0 if data is None else os.path.join(t, fn + '.z80')
            if data is not None:
                open(path, 'wb').write(data)
            try:
                run_cli(fn_run or (lambda: bad.append('%s: recorded' % fn)), path)
                bad.append('%s: no refusal' % fn)
            except SystemExit as e:
                msg = str(e.code)
                if not msg.startswith('nexclash: ') or want not in msg or '\n' in msg:
                    bad.append('%s: %r' % (fn, msg))
            except Exception as e:              # noqa: BLE001 - a traceback is the failure checked for
                bad.append('%s: %s escaped (a traceback)' % (fn, type(e).__name__))
        # the command line's OUT.record.json: machine_run.tool names files by base name only, a --cheat is recorded
        import io, json, contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            main([z0, '-o', os.path.join(t, 'cli.rzx'), '--frames', '100', '--budget', '100', '--cheat', 'a code'])
        rj = json.load(open(os.path.join(t, 'cli.record.json')))
        if rj.get('machine_run') != {'tool': 'python -m nexclash.screentext blank.z80 -o cli.rzx --frames 100 --budget '
                                             '100 --cheat \'a code\'', 'seed': 1, 'cheats': ['a code']}:
            bad.append('record.json from the command line: %r' % rj)
    finally:
        shutil.rmtree(t, ignore_errors=True)
    return bad


def check_snapshot(z80):
    """-> None, or the one-line reason the recorder cannot take this snapshot (the survey's wording): a file SkoolKit
    cannot read (cut short) or hardware it does not model (Pentagon, +3)."""
    from skoolkit import SkoolKitError
    from skoolkit.snapshot import Snapshot
    try:
        s = Snapshot.get(z80)
    except SkoolKitError as e:                  # SnapshotError included
        return 'not supported: unreadable snapshot (%s)' % e
    if getattr(s, 'machine', '') is None:
        from .survey import hardware_name
        return ('not supported: %s snapshot: the toolkit simulates 48K, 128K and +2 only; take the snapshot on a 48K '
                'or 128K setting and record again' % hardware_name(s))
    return None


def run_cli(fn, z80):
    """fn() for a command line on `z80`: a snapshot the recorder cannot take, a refusal, a SkoolKit error, a bad
    value (a --poke or key that does not parse) or a file that cannot be read (--script, --pokes) ends in one line
    (exit 1, as `nexclash.py`), not a traceback."""
    import sys
    from skoolkit import SkoolKitError
    from .machine import Refused
    why = check_snapshot(z80)
    if why:
        sys.exit('nexclash: %s: %s' % (z80, why))
    try:
        return fn()
    except (Refused, SkoolKitError, ValueError, OSError) as e:
        sys.exit('nexclash: %s' % ' '.join(str(e).split()))


def main(argv=None):
    """python -m nexclash.screentext GAME.z80 [-o OUT.rzx] [record options]: `record` with the screen's prompts."""
    import argparse, os, sys
    from .machine import FAST
    ap = argparse.ArgumentParser(prog='python -m nexclash.screentext', description=main.__doc__)
    ap.add_argument('z80'); ap.add_argument('-o', '--output')
    ap.add_argument('--start'); ap.add_argument('--script'); ap.add_argument('--keys')
    ap.add_argument('--input', default='auto', choices=['auto', 'keyboard', 'kempston'])
    ap.add_argument('--frames', type=int, default=6000); ap.add_argument('--budget', type=int, default=20000)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--room-threshold', type=float, default=0.25)
    ap.add_argument('--no-prompts', action='store_true', help='the fixed start keys only (as `nexclash.py record`)')
    ap.add_argument('--cheat', action='append', default=[], metavar='TEXT',
                    help='declare a cheat of the game\'s own given through --start / --script: recorded in '
                         'OUT.record.json machine_run.cheats only, never acted on')
    a = ap.parse_args(argv)
    from .search import tool_line
    tool = tool_line('python -m nexclash.screentext', sys.argv[1:] if argv is None else argv,
                     (a.z80, a.output, a.script))

    def go():
        from .search import write_record_json
        keys = [k for s in a.keys.split(',') for k in parse_inputs(s)] if a.keys else None
        script = open(a.script).read() if a.script else None
        out = a.output or os.path.splitext(a.z80)[0] + '_auto.rzx'
        print(record(a.z80, out, a.start, script, a.input, a.frames, a.budget if FAST else min(a.budget, 8000), a.seed,
                     keys, room_threshold=a.room_threshold, use_prompts=not a.no_prompts))
        write_record_json(out, tool, a.seed, cheats=a.cheat)
    run_cli(go, a.z80)


if __name__ == '__main__':
    main()
