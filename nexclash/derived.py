"""What a build or a patch still carries of the game: a number and a list anybody can check.

  python -m nexclash.derived BUILD.nex --game GAME.z80        what the .nex holds beyond the player's own copy
  python -m nexclash.derived PATCH.nxc --game GAME            the same for a patch, opened with an accepted game file
  ... --record SLUG                                           the number and the notice into the game's record

Carried = the banks the game's file does not supply, and the bytes a build changes in the banks it does. In them it looks for:
  copies     runs of 16 bytes or more that stand in the game's banks too: as they are, mirrored, read backwards, or a picture's
             lines shifted 0-7 dots
  pictures   sprite patterns (16 x 16, 4 or 8 bits a dot) and Layer 2 rows with an 8 x 8 piece the game's banks hold as dots:
             any place, any distance between lines, turned or mirrored
The proof is the content alone: no name, no declaration of the engine. A pattern with too little drawing to prove is counted
apart ("beside": in the same bank as proven ones). The computer's own ROMs are named, not counted. Nothing here fails a build.
"""
import json
import re

BANK = 16384                            # not-address: bytes of a bank
RUN = 16                                # bytes of a copy that counts
STRIDES = tuple(range(1, 13)) + (16, 24, 32)        # not-address: bytes from one line of a picture to the next
COPIES = 1024                           # fewer bytes of copies alone (the printer buffer the stub puts back, a small table): no notice
LEAST = 5                               # lines of an 8 x 8 piece that hold dots and differ from each other
K1, K2 = 0x9E3779B97F4A7C15, 0xC2B2AE3D27D4EB4F     # not-address: a hash's factors


def _np():
    import numpy
    return numpy


REV = bytes(int('{:08b}'.format(i)[::-1], 2) for i in range(256))


def _words(a, stride):
    """Every place's eight bytes `stride` apart as one number"""
    np = _np()
    n = len(a) - 7 * stride
    if n <= 0:
        return np.zeros(0, np.uint64)
    out = np.zeros(n, np.uint64)
    for k in range(8):
        out = out << np.uint64(8) | a[k * stride:k * stride + n].astype(np.uint64)
    return out


def _rich(w):
    """Which 8-byte pieces hold enough drawing to prove anything: LEAST different lines with dots"""
    np = _np()
    b = np.sort(w.view(np.uint8).reshape(-1, 8), axis=1)
    return ((b[:, 1:] != b[:, :-1]) & (b[:, 1:] != 0)).sum(1) + (b[:, 0] != 0) >= LEAST


def _runs(a):
    """Every place's sixteen bytes as one number, and which of them hold more than a fill"""
    np = _np()
    w = _words(a, 1)
    n = len(w) - 8
    if n <= 0:
        return np.zeros(0, np.uint64), np.zeros(0, bool)
    with np.errstate(over='ignore'):
        h = (w[:n] * np.uint64(K1)) ^ (w[8:] * np.uint64(K2) + np.uint64(1))
    return h, _rich(w[:n]) | _rich(w[8:])


class Game:
    """The game's banks, ready to be asked"""

    def __init__(self, banks):
        np = _np()
        self.banks = [np.frombuffer(bytes(b), np.uint8) for b in banks]
        tiles, runs = [], []
        for b in self.banks:
            for s in STRIDES:
                w = _words(b, s)
                tiles.append(np.unique(w[_rich(w)]))
            for a in (b, b[::-1], self.mirror(b), self.mirror(b)[::-1]):
                h, ok = _runs(a)
                runs.append(np.unique(h[ok]))
        self.tiles, self.runs = np.unique(np.concatenate(tiles)), np.unique(np.concatenate(runs))

    @staticmethod
    def mirror(a):
        np = _np()
        return np.frombuffer(bytes(a).translate(REV), np.uint8)

    @staticmethod
    def _in(have, w):
        np = _np()
        if not len(have):
            return np.zeros(w.shape, bool)
        at = np.searchsorted(have, w)
        at[at == len(have)] = 0
        return have[at] == w

    def copies(self, data):
        """bool a byte of `data`: part of a run the game's banks hold"""
        np = _np()
        a = np.frombuffer(bytes(data), np.uint8)
        hit = np.zeros(len(a), bool)
        h, ok = _runs(a)
        for p in np.flatnonzero(self._in(self.runs, h) & ok):
            hit[p:p + RUN] = True
        wide = a.astype(np.uint16)
        pair = np.append(wide[:-1] << 8 | wide[1:], 0)
        for bit in range(8):                    # a picture's lines, moved by `bit` dots
            line = (pair >> (8 - bit) & 255).astype(np.uint8)
            for s in STRIDES[1:] if bit else STRIDES:
                w = _words(line, s)
                for m in (0, 1):
                    v = w if not m else _words(self.mirror(line), s)
                    good = self._in(self.tiles, v) & _rich(w)
                    # one piece can meet by chance where little is drawn: two that follow each other prove the picture
                    more = np.zeros(len(good), bool)
                    more[:len(good) - 8 * s if len(good) > 8 * s else 0] = good[8 * s:] if len(good) > 8 * s else False
                    good &= more
                    for p in np.flatnonzero(good):
                        for k in range(16):
                            hit[p + k * s:p + k * s + (2 if bit else 1)] = True
        return hit

    def dots(self, planes):
        """planes: n x h x w bool -> bool for each n: it holds an 8 x 8 piece of the game's dots, turned or not"""
        np = _np()
        found = np.zeros(len(planes), bool)
        for t in range(8):
            q = planes if t < 4 else planes.transpose(0, 2, 1)
            q = q[:, ::-1] if t & 1 else q
            q = q[:, :, ::-1] if t & 2 else q
            rows = np.zeros((q.shape[0], q.shape[1], q.shape[2] - 7), np.uint8)
            for k in range(8):
                rows |= q[:, :, k:k + q.shape[2] - 7].astype(np.uint8) << (7 - k)
            for y in range(q.shape[1] - 7):
                w = np.zeros((q.shape[0], rows.shape[2]), np.uint64)
                for k in range(8):
                    w = w << np.uint64(8) | rows[:, y + k].astype(np.uint64)
                flat = w.ravel()
                found |= (self._in(self.tiles, flat) & _rich(flat)).reshape(w.shape).any(1)
        return found

    def patterns(self, data, size):
        """(proven, holds dots) a pattern of `size` bytes (128: 4 bits a dot, 256: 8 bits), 16 x 16"""
        np = _np()
        a = np.frombuffer(bytes(data).ljust(BANK, b'\0'), np.uint8).reshape(-1, size)
        px = np.stack([a >> 4, a & 15], 2).reshape(-1, 16, 16) if size == 128 else a.reshape(-1, 16, 16)
        shown = px != 0
        used = shown.any((1, 2))
        kinds = np.array([len(np.unique(p)) for p in px])
        proven = np.zeros(len(px), bool)
        todo = np.flatnonzero(used & (kinds <= 10))         # more colours than that: painted art or no pattern
        if not len(todo):
            return proven, used
        planes, whose = [], []
        for i in todo:
            vals = [v for v in np.unique(px[i]) if v]
            sets = [shown[i]] + [px[i] == v for v in vals]
            sets += [shown[i] & (px[i] != v) for v in vals] if len(vals) > 1 else []
            sets += [(px[i] == v) | (px[i] == u) for n, v in enumerate(vals) for u in vals[n + 1:]] if 2 < len(vals) < 7 else []
            planes += sets
            whose += [i] * len(sets)
        good = self.dots(np.array(planes))
        proven[np.unique(np.array(whose)[good])] = True
        return proven, used


def roms():
    """The computer's own ROMs a build may bring: [(name, bytes)]"""
    try:
        from skoolkit import ROM48, ROM128, read_bin_file
        return [('48K ROM', bytes(read_bin_file(ROM48, BANK)))] + [('128K ROM %d' % i, bytes(read_bin_file(ROM128[i], BANK))) for i in (0, 1)]
    except ImportError:
        return []


def measure(carried, game, own_roms=None):
    """carried: {name: bytes}; game: the player's own banks. -> {'derived', 'copies', 'pictures', 'beside', 'carried', 'parts': [...]}"""
    np = _np()
    g = Game(game.values() if isinstance(game, dict) else game)
    rom = roms() if own_roms is None else own_roms
    out = dict(derived=0, copies=0, pictures=0, beside=0, carried=0, rom=0, parts=[])
    for name, data in carried.items():
        data = bytes(data)
        size = len(data.rstrip(b'\0'))
        part = dict(part=str(name), bytes=size, copies=0, pictures=0, beside=0, patterns=0)
        left = np.ones(len(data), bool)
        for who, r in rom:                      # a half bank at a time, as a build maps them
            for half in range(0, len(data), BANK // 2):
                piece = np.frombuffer(data[half:half + BANK // 2], np.uint8)
                for at in (0, BANK // 2):
                    have = np.frombuffer(r[at:at + BANK // 2], np.uint8)[:len(piece)]
                    if len(piece) and (piece == have).mean() > 0.9 and left[half:half + BANK // 2].any():
                        left[half:half + BANK // 2] &= piece != have
                        part['rom'] = part.get('rom', 0) + int((piece == have).sum())
        rest = np.where(left, np.frombuffer(data, np.uint8), 0).astype(np.uint8).tobytes()
        mark = np.zeros(len(data), bool)
        if any(rest) and len(data) == BANK:
            got, best = None, 0
            for bits in (128, 256):             # not-address: bytes of a pattern
                proven, used = g.patterns(rest, bits)
                if proven.sum() * bits > best and proven.sum() >= 2:
                    best, got = int(proven.sum()) * bits, (bits, proven, used)
            if got:
                bits, proven, used = got
                part.update(patterns=int(proven.sum()), pictures=best, bits=bits // 32)
                mark |= np.repeat(proven, bits)
                inside = np.flatnonzero(proven)
                near = used & ~proven
                near[:max(inside[0] - 2, 0)] = False
                near[inside[-1] + 3:] = False
                part['beside'] = int(near.sum()) * bits
                mark |= np.repeat(near, bits)
        same = g.copies(rest) & ~mark if any(rest) else mark & False
        part['copies'] = int(same.sum())
        part['where'] = _spans(np.flatnonzero(same))[:8]
        for k in ('copies', 'pictures', 'beside', 'rom'):
            out[k] += part.get(k, 0)
        out['carried'] += size
        out['parts'].append(part)
    out['derived'] = out['copies'] + out['pictures'] + out['beside']
    return out


def _spans(at):
    out = []
    for p in at:
        if out and p - out[-1][1] <= 1:
            out[-1][1] = int(p)
        else:
            out.append([int(p), int(p)])
    return ['%04X-%04X' % (a, b) for a, b in out]


def carried_of(nex, game):
    """({name: bytes a build carries}, the game's banks): whole banks the game lacks, and the changed runs in those it has"""
    from . import nxc
    have, out, sites = nxc.nex_banks(nex), {}, bytearray()
    for b, data in have.items():
        if b not in game:
            if any(data):
                out['bank %d' % b] = data
            continue
        old, i = game[b], 0
        if data == old:
            continue
        while i < len(data):
            if data[i] != old[i]:
                j = i + 1
                while j < len(data) and data[j:j + 4] != old[j:j + 4]:
                    j += 1
                sites += data[i:j] + bytes(RUN)
                i = j
            i += 1
    if sites:
        out['changes in the game\'s banks'] = bytes(sites)
    return out, game


def _measured(nex, game):
    from . import nxc, startpics
    out = measure(*carried_of(nex, game))
    out['maker'] = bool(startpics.maker_banks(nxc.nex_banks(nex)))
    return out


def of_nex(nex, game_path, loaded=None):
    from . import nxc
    with open(nex, 'rb') as f:
        data = f.read()
    return _measured(data, loaded or nxc.snapshot_banks(game_path))


def of_nxc(patch, game_path):
    """A patch, opened with a game file it accepts. A tape target's bytes of the start that are not on the tape are not looked at."""
    with open(patch, 'rb') as f:
        p = f.read()
    with open(game_path, 'rb') as f:
        return of_patch(p, f.read())


def of_patch(p, game):
    from . import nxc
    info = {}
    nex = nxc.apply(p, game=game, info=info)
    banks = {b: bytes(v) for b, v in nxc.game_snapshot(info['opened'], game).banks.items()}
    out = _measured(nex, banks)
    out['patch'] = len(p)
    out['streams'] = {b: len(s) for b, s in info['streams'].items()}
    return out


def text(m):
    lines = ['Derived from the game: %d bytes of %d carried (pictures %d proven + %d beside them, copies %d)' % (
        m['derived'], m['carried'], m['pictures'], m['beside'], m['copies'])]
    if m['rom']:
        lines.append('  the computer\'s own ROM, not counted: %d bytes' % m['rom'])
    for p in m['parts']:
        if p['copies'] or p['pictures']:
            lines.append('  %-28s %5d bytes: %s%s' % (p['part'], p['bytes'], '%d patterns of %d bits' % (p['patterns'], p['bits']) if p['patterns'] else 'no patterns',
                                                      ', copies %d at %s' % (p['copies'], ' '.join(p['where'])) if p['copies'] else ''))
    return '\n'.join(lines)


TOLD = re.compile(r" ?(Pictures: made from your own copy of the game when it starts\.|Carries \d+ bytes made from the game\.)")


def notice(m):
    """The line a report and the NXC text have: what the patch carries of the game, or that its pictures come from the player's copy"""
    own = 'Pictures: made from your own copy of the game when it starts.' if m.get('maker') else ''
    if m['pictures'] or m['copies'] >= COPIES:
        return (own + ' Carries %d bytes made from the game.' % m['derived']).strip()
    return own


def told_in(path, media, say):
    """nxcout.package's step: the finished patch measured, the number in the report, the notice in its notes. Nothing here stops a patch"""
    from . import newfeat, nxc
    try:
        with open(path, 'rb') as f:
            patch = f.read()
        game = newfeat.media(media)
        m = of_patch(patch, game)
        for x in text(m).split('\n'):
            say('Carried   : ' + x)
        old = nxc.text_fields(patch, b'INF1').get('notes', '')
        new = (TOLD.sub('', old) + ' ' + notice(m)).strip()
        if new == old:
            return
        if len(new) > nxc.NOTE_MAX:
            say('Carried   : no room in the patch\'s notes for the notice')
            return
        patch = nxc.set_field(patch, game, 'notes', new)
        with open(path, 'wb') as f:
            f.write(patch)
    except (ValueError, KeyError, OSError, ImportError) as e:
        say('Carried   : not measured (%s)' % str(e)[:120])


def in_record(slug, build, m):
    """docs/records/<slug>.json gets "carried": the number, for which build, and the notice while pictures are carried"""
    import hashlib
    import os
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'records', slug + '.json')
    with open(path, encoding='utf-8', newline='') as f:
        text_ = f.read()
    nl = '\r\n' if '\r\n' in text_ else '\n'
    rec = json.loads(text_)
    with open(build, 'rb') as f:
        md5 = hashlib.md5(f.read()).hexdigest()
    rec['carried'] = {'build': md5, 'pictures': m['pictures'] + m['beside'], 'copies': m['copies'], 'notice': notice(m)}
    out = json.dumps(rec, indent=1, ensure_ascii=False)
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write((out + ('\n' if text_.endswith('\n') else '')).replace('\n', nl))
    return rec['carried']


def selfcheck():
    np = _np()
    bad = []
    rng = np.random.default_rng(7)
    game = rng.integers(0, 256, BANK, np.uint8)
    game[:4096] = 0
    g = [game.tobytes()]
    dots = np.unpackbits(game[0x2000:0x2000 + 72].reshape(24, 3), axis=1).astype(bool)      # a figure of 24 x 24

    def pats(a, value=1):
        big = np.zeros((32, 32), np.uint8)
        big[1:25, 1:25] = np.where(a, value, 0)
        big[0:26, 0:26] = np.where((big[0:26, 0:26] == 0) & (rng.integers(0, 3, (26, 26)) == 0), 3, big[0:26, 0:26])   # an outline of its own colour
        return b''.join((big[y:y + 16, x:x + 16][:, ::2] << 4 | big[y:y + 16, x:x + 16][:, 1::2]).astype(np.uint8).tobytes() for y in (0, 16) for x in (0, 16))
    plain = lambda d: {'bank 30': d.ljust(BANK, b'\0')}
    for what, data, field in (('a picture', pats(dots), 'pictures'), ('turned', pats(np.rot90(dots)), 'pictures'),
                              ('mirrored', pats(dots[:, ::-1]), 'pictures'), ('a copy', bytes(300) + game[0x3000:0x3030].tobytes(), 'copies'),
                              ('a mirrored copy', bytes(300) + Game.mirror(game[0x3000:0x3030]).tobytes(), 'copies')):
        m = measure(plain(data), g, ())
        if not m[field]:
            bad.append('derived: %s not found: %r' % (what, m))
    a = np.unpackbits(game[0x3000:0x3030].reshape(16, 3), axis=1)
    moved = np.packbits(np.pad(a, ((0, 0), (3, 5))), axis=1).tobytes()
    if measure(plain(bytes(40) + moved), g, ())['copies'] < 32:
        bad.append('derived: a picture shifted 3 dots not found')
    own = rng.integers(0, 256, 4096, np.uint8).tobytes()
    m = measure(plain(own), g, ())
    if m['derived']:
        bad.append('derived: bytes of our own counted: %r' % m)
    if measure(plain(bytes(9)), g, ())['derived'] or notice(measure({}, g, ())):
        bad.append('derived: an empty bank counted')
    return bad


def main():
    import argparse
    ap = argparse.ArgumentParser(description='What a build or patch carries of the game')
    ap.add_argument('file', nargs='?')
    ap.add_argument('--game', help='the game file (a patch: one it accepts; a build: the snapshot it was made from)')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--record', metavar='SLUG', help='write the number and the notice into docs/records/SLUG.json')
    ap.add_argument('--selfcheck', action='store_true')
    a = ap.parse_args()
    if a.selfcheck or not a.file:
        bad = selfcheck()
        print('derived selfcheck: %s' % ('PASS' if not bad else 'FAIL ' + '; '.join(bad)))
        return 1 if bad else 0
    m = (of_nxc if a.file.lower().endswith('.nxc') else of_nex)(a.file, a.game)
    print(json.dumps(m) if a.json else text(m))
    if a.record:
        print('record: %s' % in_record(a.record, a.file, m))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
