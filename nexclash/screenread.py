"""Screen reading for discovery: the game's own font found in its memory from the cells on screen, prompts turned
into one key press. Used by nexclash/discover.py; `record` and `auto` do not import it (their recordings stay as
they were).

Reader(mem, scr) -> Screen: lines of text read from the display.
  cells     the 24x32 grid of 8x8 cells, each packed into one 64-bit integer; a cell whose ink equals its paper is
            hidden and never read, blank (all 0 / all 255) cells are spaces.
  fonts     glyph tables are searched in the machine's own 64K view (ROM included, the display itself excluded):
            for each of the 8 byte alignments, every 8-byte word is compared with the screen's cells as printed,
            inverse, and bold (ORed with itself shifted one pixel right or left). The densest run of 256 words with
            at least MIN_DISTINCT different hits is a candidate table; the character code of each glyph is the
            offset (codes 32-127, so 96-, 64- and letters-only tables alike) whose decoding of the screen scores
            best: common words, letters, vowel share and junk symbols (language score), plus, when the snapshot's
            own ROM holds a font at 0x3D00, how much the glyphs look like it. Tables found are kept for later
            screens (keyed by glyph values, not addresses). No font is shipped: every one comes from the machine.
  rows      a row is text when at least 70% of its visible non-blank cells (and at least 3) decode.
follow(lines, fire=None, tried=()) -> (key, rule) or None: the press a prompt asks for. Rules in order: a line with a
  never-press word (quit, break, erase, ...) is skipped; "X OR Y"; "PRESS X TO <good word>" / "<good> ... PRESS X";
  menu lines ("1. START", "(2) PLAY"); Y/N questions (N next to instructions / help, otherwise the affirmative);
  "ANY KEY" -> SPACE; a bare "PRESS ENTER / SPACE / FIRE". `fire` is the key that fires (default the joystick).
LADDER: the keys tried one at a time when nothing reads, each judged by whether the screen changed (changed()).
selfcheck(): a made-up font at an odd address, made-up screens, the prompt rules with near misses."""
import re
import numpy as np

BLANK, FULL = 0, (1 << 64) - 1
R7F, RFE = 0x7F7F7F7F7F7F7F7F, 0xFEFEFEFEFEFEFEFE
MIN_DISTINCT = 6
WINDOW = 256
NEVER = ('QUIT', 'BREAK', 'ERASE', 'DELETE', 'EXIT', 'ABORT', 'FORMAT', 'CLEAR', 'RESET')
GOOD = ('LOAD', 'PLAY', 'START', 'BEGIN', 'GO', 'RUN', 'CONTINUE', 'NEW GAME', 'FIRE', 'KEYBOARD', 'KEMPSTON', 'CURSOR',
        'SINCLAIR', 'PROCEED', 'RESUME', 'RETURN TO GAME', 'NEXT', 'JUGAR', 'COMENZAR', 'CONTINUAR', 'SPIELEN', 'WEITER')
NO_WORDS = ('INSTRUC', 'HELP', 'RULES', 'DEMO', 'HALL OF FAME', 'REDEF', 'DEFINE')
COMMON = {'THE', 'AND', 'OF', 'TO', 'IN', 'IS', 'IT', 'YOU', 'YOUR', 'PRESS', 'KEY', 'KEYS', 'START', 'GAME', 'PLAY',
          'SCORE', 'SPACE', 'FIRE', 'ENTER', 'CONTINUE', 'ANY', 'OR', 'FOR', 'LEVEL', 'LIVES', 'OVER', 'HIGH', 'TIME',
          'THIS', 'ROOM', 'WITH', 'NO', 'YES', 'ON', 'OFF', 'BY', 'PLAYER', 'MENU', 'SELECT', 'OPTIONS', 'JOYSTICK',
          'KEYBOARD', 'PULSA', 'TECLA', 'PARA', 'JUEGO', 'DE', 'LA', 'EL', 'TASTE', 'SPIEL', 'DIE', 'DER', 'UND'}
JUNK = set('~[]{}|^@#$%&*\\`')
LADDER = ('SPACE', 'ENTER', '0', '1', 'K:FIRE')
# a redefine-keys screen asks for one control at a time: each gets its own key (the movement learning finds them after)
DEFINE = {'LEFT': 'O', 'IZQUIERDA': 'O', 'LINKS': 'O', 'GAUCHE': 'O', 'RIGHT': 'P', 'DERECHA': 'P', 'RECHTS': 'P',
          'DROITE': 'P', 'UP': 'Q', 'ARRIBA': 'Q', 'OBEN': 'Q', 'HAUT': 'Q', 'DOWN': 'A', 'ABAJO': 'A', 'UNTEN': 'A',
          'BAS': 'A', 'FIRE': 'M', 'DISPARO': 'M', 'FUEGO': 'M', 'FEUER': 'M', 'JUMP': 'N', 'SALTO': 'N', 'SPRUNG': 'N',
          'PAUSE': 'H', 'PAUSA': 'H', 'ABORT': 'K', 'QUIT': 'K', 'SELECT': 'L'}
DEFINE_CONTEXT = r'DEFIN|\bKEY FOR\b|\bKEYS?\b.*\?|TECLA PARA|TASTE FU|TOUCHE POUR|\bSELECT KEYS\b|\bPRESS (A )?KEY (FOR|TO)\b'
NAMED = {'SPACE': 'SPACE', 'SPACEBAR': 'SPACE', 'ENTER': 'ENTER', 'RETURN': 'ENTER', 'FIRE': 'FIRE', 'BREAK': None}
UNREAD = '\x00'


def _pack(g):
    return int.from_bytes(bytes(g), 'big')


def cells(scr):
    """6912 display bytes -> 768 (packed glyph, attribute), row by row."""
    out = []
    for r in range(24):
        base = (r & 0x18) << 8 | (r & 7) << 5
        for c in range(32):
            out.append((_pack(scr[base + (ln << 8) + c] for ln in range(8)), scr[6144 + r * 32 + c]))
    return out


def visible(attr):
    return attr & 7 != attr >> 3 & 7


def _variants(w):
    """(name, words) as a glyph table word can appear on screen: printed, inverse, bold right, bold left."""
    return (('plain', w), ('inverse', ~w), ('bold', w | ((w >> np.uint64(1)) & np.uint64(R7F))),
            ('bold-left', w | ((w << np.uint64(1)) & np.uint64(RFE))))


def lang_score(text):
    """5 x common words + 0.1 x letters - 40 x |vowel share - 0.38| - 0.3 x junk symbols."""
    words = re.findall('[A-Z]+', text.upper())
    letters = sum(len(w) for w in words)
    vowels = sum(1 for w in words for ch in w if ch in 'AEIOU')
    junk = sum(1 for ch in text if ch in JUNK)
    share = vowels / letters if letters else 0.0
    return 5 * sum(1 for w in words if w in COMMON) + 0.1 * letters - 40 * abs(share - 0.38) - 0.3 * junk


class Screen:
    def __init__(self, lines, fonts, read, hidden):
        self.lines = lines          # text rows (70% of their visible non-blank cells decoded, at least 3)
        self.fonts = fonts          # how each font was found: 'table@ADDR variant'
        self.read = read            # cells decoded
        self.hidden = hidden        # cells skipped because ink = paper

    def __bool__(self):
        return bool(self.lines)

    def text(self, n=200):
        return ' | '.join(self.lines)[:n]


class Reader:
    """Reads screens of one machine; fonts found are kept for the next screen."""
    def __init__(self):
        self.fonts = []             # [(label, {packed glyph: char})]
        self.shapes = None
        self.searched = set()       # cell values a font search already looked for (not searched again)

    def _shape_ref(self, mem):
        if self.shapes is None:
            rom = bytes(mem[0x3D00:0x4000])
            ok = len(rom) == 768 and rom[:8] == bytes(8) and sum(1 for i in range(1, 96) if any(rom[i * 8:i * 8 + 8])) >= 90
            self.shapes = [_pack(rom[i * 8:i * 8 + 8]) for i in range(96)] if ok else []
        return self.shapes

    def _shape(self, v, code):
        ref = self._shapes_now
        if not ref or not 32 <= code < 128 or not v:
            return 0.0
        g = ref[code - 32]
        best = 0.0
        for s in (g, (g >> 1) & R7F, (g << 1) & RFE, g >> 8, (g << 8) & FULL):
            inter = bin(v & s).count('1')
            best = max(best, inter / (bin(v).count('1') + bin(s).count('1') - inter or 1))
        return best

    def decode(self, cs, fonts):
        """-> (lines, decoded cell count): each row's text where 70% of its visible non-blank cells decode."""
        lines, n = [], 0
        for r in range(24):
            row, got, ink = [], 0, 0
            for v, at in cs[r * 32:r * 32 + 32]:
                if v in (BLANK, FULL) or not visible(at):
                    row.append(' ')
                    continue
                ink += 1
                ch = None
                for _, f in fonts:
                    ch = f.get(v)
                    if ch:
                        break
                got += bool(ch)
                row.append(ch or UNREAD)
            if got >= 3 and got >= 0.7 * ink:
                s = re.sub(' {3,}', '   ', ''.join(row).replace(UNREAD, '~')).strip()
                if re.search('[A-Za-z0-9]{2}', s):
                    lines.append(s)
                    n += got
        return lines, n

    def find_fonts(self, mem, cs):
        """Glyph tables in `mem` (64K view) holding the screen's cells -> [(label, {packed: char})], best first."""
        want = sorted({v for v, at in cs if v not in (BLANK, FULL) and visible(at) and bin(v).count('1') >= 8})
        if len(want) < MIN_DISTINCT:
            return []
        self._shapes_now = self._shape_ref(mem)
        target = np.array(want, dtype=np.uint64)
        mem = bytes(mem)
        found = []
        for res in range(8):
            n = (len(mem) - res) // 8
            w = np.frombuffer(mem[res:res + 8 * n], dtype='>u8').astype(np.uint64)
            addr = res + 8 * np.arange(n)
            outside = (addr + 8 <= 0x4000) | (addr >= 0x5B00)                    # never the display itself
            for name, v in _variants(w):
                idx = np.nonzero(np.isin(v, target) & outside)[0]
                if len(idx) > 4000 or len(set(v[idx].tolist())) < MIN_DISTINCT:     # a fill pattern, or too few
                    continue
                best, lo = 0, 0
                for j in range(len(idx)):
                    k = np.searchsorted(idx, idx[j] + WINDOW)
                    d = len(set(v[idx[j:k]].tolist()))
                    if d > best:
                        best, lo = d, j
                if best < MIN_DISTINCT:
                    continue
                k = np.searchsorted(idx, idx[lo] + WINDOW)
                hits = idx[lo:k]
                f = self._codes(w, v, hits, res, name, cs)
                if f:
                    found.append(f)
        found.sort(key=lambda t: -t[0])
        out, seen = [], set()
        for _, label, table in found:
            key = frozenset(table)
            if key not in seen:
                seen.add(key)
                out.append((label, table))
        return out

    def _codes(self, w, v, hits, res, name, cs):
        """Pick the character code offset for the glyphs at `hits` -> (score, label, {packed: char}) or None."""
        lo, hi = int(hits[0]), int(hits[-1])
        if hi - lo > 95:                                   # more than one table's span: keep the densest 96
            best, a = 0, lo
            for s in hits.tolist():
                d = len(set(v[hits[(hits >= s) & (hits < s + 96)]].tolist()))
                if d > best:
                    best, a = d, s
            hits = hits[(hits >= a) & (hits < a + 96)]
            lo, hi = int(hits[0]), int(hits[-1])
        cands = []
        for off in range(32 - lo, 128 - hi):               # code of word i = off + i
            table = {}
            for i in range(max(0, 32 - off), min(len(w), 128 - off)):
                g = int(v[i])
                if g not in (BLANK, FULL) and off + i != 32:
                    table.setdefault(g, chr(off + i))
            lines, n = self.decode(cs, [('x', table)])
            if not lines:
                continue
            text = ' '.join(lines)
            shape = (sum(self._shape(int(w[i]), off + i) for i in hits.tolist()) / len(hits)
                     if self._shapes_now else 0.0)
            cands.append((lang_score(text) + 30 * shape + 0.05 * n, off, table))
        if not cands:
            return None
        cands.sort(key=lambda t: -t[0])
        score, off, table = cands[0]
        return score, 'font@%04X(%s) %s' % (res + 8 * lo, chr(off + lo), name), table

    def read(self, mem, scr=None):
        """The text on screen. mem: the 64K view (bytes 0x4000-0x5AFF are the display unless scr is given)."""
        scr = bytes(scr if scr is not None else mem[0x4000:0x5B00])
        cs = cells(scr)
        hidden = sum(1 for v, at in cs if v not in (BLANK, FULL) and not visible(at))
        lines, n = self.decode(cs, self.fonts)
        ink = sum(1 for v, at in cs if v not in (BLANK, FULL) and visible(at))
        unknown = {v for v, at in cs if v not in (BLANK, FULL) and visible(at)} - {g for _, f in self.fonts for g in f}
        if len(unknown - self.searched) >= MIN_DISTINCT and n < ink:
            self.searched |= unknown
            new = [f for f in self.find_fonts(mem, cs) if f[0] not in [x for x, _ in self.fonts]]
            if new:
                self.fonts = (new + self.fonts)[:6]
                lines, n = self.decode(cs, self.fonts)
        return Screen(lines, [x for x, _ in self.fonts], n, hidden)


def changed(a, b):
    """Share of the 768 cells (bitmap + attribute) that differ between two 6912-byte screens."""
    ca, cb = cells(a), cells(b)
    return sum(1 for x, y in zip(ca, cb) if x != y) / 768


def _key(word, fire):
    if word in NAMED:
        k = NAMED[word]
        return fire if k == 'FIRE' else k
    if len(word) == 1 and word.isalnum():
        return word
    return None


def _norm(line):
    """Upper case, punctuation the rules do not use as spaces. On a line in capitals, lower-case letters at a word's
    edge are box-border glyphs of the game's font (they sit in its table at lower-case codes) and are dropped."""
    if sum(c.isupper() for c in line) >= 2 * sum(c.islower() for c in line) + 2:
        line = ' '.join(re.sub('^[a-z]+|[a-z]+$', '', t) for t in line.split(' '))
    return re.sub(r'\s+', ' ', re.sub(r'[^A-Z0-9 /.)(\]\[=:?-]', ' ', line.upper())).strip()


def follow(lines, fire='K:FIRE', tried=()):
    """The one key a prompt asks for -> (key, rule) or None. tried: keys already pressed on this screen (skipped)."""
    lines = [_norm(x) for x in lines]
    joined = [a + ' ' + b for a, b in zip(lines, lines[1:])]       # a prompt wrapped over two rows of a window
    ok = [x for x in lines + joined if not any(re.search(r'\b%s' % w, x) for w in NEVER)]
    good = '|'.join(re.escape(g) for g in GOOD)
    tok = r'(SPACEBAR|SPACE|ENTER|RETURN|FIRE|[A-Z0-9])'
    out = []
    if any(re.search(DEFINE_CONTEXT, x) for x in lines):            # 0. a redefine-keys screen: the control asked last
        asked = [w for x in lines for w in x.replace('?', ' ').split() if w in DEFINE]
        if asked:
            out.append((DEFINE[asked[-1]], 'define: %s' % asked[-1]))
    for x in ok:                                                    # 1. "X OR Y"
        m = re.search(r'\b%s OR %s\b' % (tok, tok), x)
        if m:
            a, b = m.group(1), m.group(2)
            if len(a) == 1 and len(b) == 1:
                pick = a if a in 'LPSY' else b if b in 'LPSY' else a if a not in 'QBEX' else b
            else:
                pick = a if a in ('SPACE', 'SPACEBAR', 'ENTER', 'RETURN') else b if b in ('SPACE', 'SPACEBAR', 'ENTER', 'RETURN') else a
            out.append((_key(pick, fire), 'or: ' + x))
    for x in ok:                                                    # 2. press X to <good>
        m = (re.search(r'\b(?:PRESS|HIT|PUSH|PULSA|DRUECKE)\s+%s\b.*\b(?:TO|FOR|PARA|ZUM)\b.*\b(?:%s)\b' % (tok, good), x)
             or re.search(r'(?:^|\s)%s TO (?:%s)\b' % (tok, good), x)
             or re.search(r'\b(?:%s)\b.*\b(?:PRESS|HIT)\s+%s\b' % (good, tok), x))
        if m:
            out.append((_key(m.group(1), fire), 'press: ' + x))
    menu = []
    for x in ok:                                                    # 3. menu lines
        m = re.match(r'^(?:\[([0-9A-Z])\]|\(([0-9A-Z])\)|([0-9A-Z])\s*[.)=:-]|([0-9A-Z]))\s+(.*)$', x)
        if m and re.search(r'\b(%s)\b' % good, m.group(5)):
            k = next(g for g in m.groups()[:4] if g)
            rank = 0 if re.search(r'\b(START|PLAY|LOAD|BEGIN|NEW GAME|JUGAR|SPIELEN)\b', m.group(5)) else 1
            menu.append((rank, k, x))
    menu.sort(key=lambda t: t[0])
    out += [(k, 'menu: ' + x) for _, k, x in menu]
    for i, x in enumerate(ok):                                      # 4. Y/N
        m = re.search(r'\b([YSJ]) ?/ ?N\b|\(([YSJ])/N\)|\b([YSJ]) OR N\b', x)
        if m:
            aff = next(g for g in m.groups() if g)
            near = ' '.join(lines[max(0, i - 1):i + 1])
            if any(w in near for w in NO_WORDS):
                out.append(('N', 'y/n: ' + x))
            else:
                out.append((aff, 'y/n: ' + x))
    for x in ok:                                                    # 5. fallbacks
        if re.search(r'\bANY ?KEY\b|\bTASTE\b|\bTOUCHE\b|\bTECLA\b', x):
            out.append(('SPACE', 'any key: ' + x))
        m = re.search(r'\b(?:PRESS|HIT|PUSH)\s+(SPACEBAR|SPACE|ENTER|RETURN|FIRE)\b', x)
        if m:
            out.append((_key(m.group(1), fire), 'press: ' + x))
    for k, rule in out:
        if k and k not in tried:
            return k, rule
    return None


# ------------------------------------------------------------------------------------------- self-check

def _made_up_font(seed, n=96):
    """n made-up glyphs (space blank first), all different: no ROM or game bytes."""
    import random
    rng, out, seen = random.Random(seed), bytearray(8), {bytes(8)}
    while len(out) < 8 * n:
        g = bytes([0] + [rng.randrange(256) & 0x7E for _ in range(6)] + [0])
        if g not in seen and sum(bin(b).count('1') for b in g) >= 12:
            seen.add(g)
            out += g
    return bytes(out)


def _put(scr, row, col, text, table, first=32, style='plain', attr=0x38):
    for i, ch in enumerate(text):
        g = table[(ord(ch) - first) * 8:(ord(ch) - first) * 8 + 8] if ch != ' ' else bytes(8)
        if style == 'inverse':
            g = bytes(x ^ 0xFF for x in g)
        elif style == 'bold':
            g = bytes(x | x >> 1 for x in g)
        base = (row & 0x18) << 8 | (row & 7) << 5
        for ln in range(8):
            scr[base + (ln << 8) + col + i] = g[ln]
        scr[6144 + row * 32 + col + i] = attr


def selfcheck():
    """Made-up bytes only. -> failures
    - a made-up 96-glyph font at an odd address (0x9003) reads plain, inverse and bold rows; an ink = paper row is not
      read; a wrong code offset is not chosen (the rows must read exactly); the font is kept for the next screen;
    - a letters-only table (26 glyphs from 'A') at another alignment reads its rows;
    - random graphic cells read no text;
    - follow(): a redefine screen gets the asked control's own key (O for IZQUIERDA under PULSA UNA TECLA PARA, Q for
      UP ?), a controls list with no define words does not; SPACE for "PRESS SPACE OR FIRE TO CONTINUE" (also wrapped over two rows of a bordered window), L for "Q OR L", nothing for "PRESS Q TO QUIT" and
      "PRESS ENTER TO ERASE", 1 for a menu "1. START GAME" over "2. INSTRUCTIONS", N for "INSTRUCTIONS (Y/N)", Y for
      "PLAY AGAIN Y/N", SPACE for "PRESS ANY KEY", a tried key skipped."""
    import random
    bad = []
    font = _made_up_font(7)
    mem = bytearray(0x10000)
    mem[0x9003:0x9003 + 768] = font
    scr = bytearray(6912)
    _put(scr, 4, 2, 'PRESS SPACE TO START', font)
    _put(scr, 6, 2, 'GAME OVER', font, style='inverse')
    _put(scr, 8, 2, 'HIGH SCORE TABLE', font, style='bold')
    _put(scr, 10, 2, 'SECRET WORDS', font, attr=0x2D)                 # ink 5 = paper 5: hidden
    mem[0x4000:0x5B00] = scr
    rd = Reader()
    got = rd.read(mem)
    want = ['PRESS SPACE TO START', 'GAME OVER', 'HIGH SCORE TABLE']
    if got.lines != want:
        bad.append('made-up font read %r, want %r' % (got.lines, want))
    if got.hidden < 10:
        bad.append('hidden row not counted (%d)' % got.hidden)
    scr2 = bytearray(6912)
    _put(scr2, 3, 0, 'LEVEL 2 SCORE 100', font)
    mem2 = bytearray(0x10000)                                       # the table is gone: the kept font reads it
    mem2[0x4000:0x5B00] = scr2
    if rd.read(mem2).lines != ['LEVEL 2 SCORE 100']:
        bad.append('kept font did not read the next screen: %r' % rd.read(mem2).lines)
    letters = _made_up_font(9, 27)[8:]                              # 26 glyphs, A first
    mem3 = bytearray(0x10000)
    mem3[0xA105:0xA105 + len(letters)] = letters
    scr3 = bytearray(6912)
    _put(scr3, 12, 1, 'THERE IS NOBODY IN THIS ROOM', letters, first=65)
    _put(scr3, 14, 1, 'PRESS SPACE OR FIRE TO CONTINUE', letters, first=65)
    mem3[0x4000:0x5B00] = scr3
    got3 = Reader().read(mem3).lines
    if got3 != ['THERE IS NOBODY IN THIS ROOM', 'PRESS SPACE OR FIRE TO CONTINUE']:
        bad.append('letters-only table read %r' % got3)
    rng = random.Random(3)
    mem4 = bytearray(rng.randrange(256) for _ in range(0x10000))
    if Reader().read(mem4).lines:
        bad.append('random cells read as text: %r' % Reader().read(mem4).lines[:2])
    cases = [(['PRESS SPACE OR FIRE TO CONTINUE'], 'SPACE'), (['wPRESS SPACE OR  x', 'wFIRE TO CONTINUE x'], 'SPACE'), (['Q OR L'], 'L'), (['PRESS Q TO QUIT'], None),
             (['PRESS ENTER TO ERASE'], None), (['1. START GAME', '2. INSTRUCTIONS'], '1'),
             (['DO YOU WANT INSTRUCTIONS (Y/N)'], 'N'), (['PLAY AGAIN Y/N'], 'Y'), (['PRESS ANY KEY'], 'SPACE'),
             (['PRESS 5 TO PLAY'], '5'), (['PULSA UNA TECLA PARA', 'IZQUIERDA'], 'O'), (['DEFINE KEYS', 'UP ?'], 'Q'),
             (['Q UP A DOWN', 'PRESS ANY KEY'], 'SPACE')]
    for lines, k in cases:
        got = follow(lines)
        if (got[0] if got else None) != k:
            bad.append('follow(%r) -> %r, want %r' % (lines, got, k))
    if follow(['PRESS SPACE OR FIRE TO CONTINUE'], tried=('SPACE',)) == follow(['PRESS SPACE OR FIRE TO CONTINUE']):
        bad.append('a tried key was offered again')
    return bad
