"""Design check step "wipes": every place of the ORIGINAL where something that is not a figure's own erase goes over the picture where
figures stand (a clear, a wipe, a box, a text, another level's picture), and what the design says it does with the sprites there.

It reads the field "hidden" (docs/DESIGN_CHECK.md) and asks of each such place one of three words in its text:
  off    the sprites go off there
  cut    a part of the figure stays on show, or it goes piece by piece: the sprite is cut, or goes with the last piece
  stays  the figure stays on show, the sprite too
Three sources, each place named with its own:
  seen      a writer of the screen took a standing figure (or a part of it) off, and the figure was not drawn again close by. What the
            ORIGINAL did there is measured, and a text that says otherwise is wrong: "off" where a part stood or went for over STAY
            frames; "stays" where the figure went; "all ... off" where another figure stood on for AFTER frames.
            So is a figure DRAWN into cells whose ink is their paper (black on a black panel): the original does not show it there, a
            sprite slides over the panel. Listed under "ink" with frames and place; the text says how it stays unseen: cut (a clip
            window) or off.
  ran       a clear in the code (below) ran, and no figure stood there at that moment of the recording
  not seen  a clear in the code the recording never reached
A clear in the code: LDIR / LDDR over the screen, PUSHes into it with a loop, a call of the ROM's CLS, from constants, into the lines
and columns figures were seen in. What draws figures, or runs in a quarter of all frames, is the game's own picture (depth, its copy), no clear.
Told, not asked: the other never-run places the code can reach that name the screen or call one of its writers (texts, boxes, room
parts): look at each. A place whose address only a table or a calculation gives is not found."""
import collections
import re

import numpy as np

from . import designfigures as fig, designsim as sim
from .designstep_hidden import GONE, MOVED, SHOWN, WAIT, declared, writers

STRICT_FROM = ''                  # 'YYYY-MM-DD': from that day on the step stops stage A1; '' = a warning (docs/DESIGN_CHECK.md says until when)
WHOLE = 0.8                       # from this share on the figure stands whole; between GONE and this a part of it
STAY, AFTER = 10, 25              # frames a part must stand to be one; frames another figure must stand on after the place ran
OWN = 3                           # so often did the place take a figure off that was drawn again close by: the figures' own erase
DARK = 8                          # dots of a figure in cells of ink = paper that count
SHARE = 0.2                       # of the cases at a place: from here on the original's way has to be answered
LEAST, LEAST_CELLS = 256, 64      # bytes of dots, of colours, a clear in the code has at least
OFTEN = 0.25                      # a place that ran in this share of the frames draws the game's picture
SCREEN, END = 0x4000, 0x5B00
WORDS = re.compile(r'\b(off|cut|stays?|keeps?|kept)\b', re.I)
SAME = {'stay': 'stays', 'keep': 'stays', 'keeps': 'stays', 'kept': 'stays'}
ALL_OFF = re.compile(r'\b(all|every)\b[^.;:]{0,40}\boff\b|\boff\b[^.;:]{0,20}\b(all|every)\b', re.I)


class Place:
    """One writer: how often a figure went at once, slowly (the longest, frames), in part; others that stood on; where first"""

    def __init__(self):
        self.off, self.slow, self.part, self.on, self.long, self.first, self.pic = 0, 0, 0, 0, 0, '', None
        self.dark = []                                      # [kind, first frame, last, box] of figures drawn into cells of ink = paper

    def way(self):
        """-> the words that are true here"""
        if self.dark and not self.off + self.slow + self.part:
            return {'cut', 'off'}
        n = max(self.off + self.slow + self.part, 1)
        return {'cut'} if self.slow + self.part >= SHARE * n else {'cut', 'off'}

    def told(self):
        out = []
        if self.off:
            out.append('off at once x%d' % self.off)
        if self.slow:
            out.append('piece by piece x%d, up to %d frames' % (self.slow, self.long))
        if self.part:
            out.append('a part stayed x%d' % self.part)
        if self.on:
            out.append('other figures stood on x%d' % self.on)
        if self.dark:
            out.append('drawn unseen into cells of ink = paper x%d: %s' % (len(self.dark), ', '.join(
                '%s frames %d-%d x %d-%d y %d-%d' % (k, a, b, *box) for k, a, b, box in sorted(self.dark, key=lambda q: q[1] - q[2])[:4])))
        return ', '.join(out)


def scan(d, rec, last, places, own, area, ran, drawers):
    """One recording -> (figures shown, frames, end state, marks, why it broke off)"""
    cov = sim.Cov()
    live, new, waits, count = {}, {}, [], [0, 0]            # live: key -> [Figure, last drawn, dots shown, since when a part, its writers]

    def hit(n, m):
        for k, f in fig.drawn(d, m):
            new[k] = f

    def note(c, how, n, f, m, since=0):
        p = places.setdefault(c, Place())
        setattr(p, how, getattr(p, how) + 1)
        p.long = max(p.long, since)
        if not p.first:
            p.first, p.pic = '%s frame %d at x %d y %d' % (f.kind, n, f.x, f.y), fig.picture(d, m, f)

    def unseen(n, m, f, dots, scr):
        """Dots the figure has on the screen in cells of ink = paper: the original does not show them, a sprite would"""
        lost = f.lit & scr.bits[f.at] & ~dots
        if int(lost.sum()) < DARK:
            return
        ys, xs = lost.nonzero()
        box = [f.at[1].start + int(xs.min()), f.at[1].start + int(xs.max()), f.at[0].start + int(ys.min()), f.at[0].start + int(ys.max())]
        p = places.setdefault('ink', Place())
        for q in p.dark:
            if q[0] == f.kind and n - q[2] <= AFTER and q[3][0] <= box[1] + 8 and box[0] <= q[3][1] + 8 and q[3][2] <= box[3] + 8 and box[2] <= q[3][3] + 8:
                q[2], q[3] = n, [min(q[3][0], box[0]), max(q[3][1], box[1]), min(q[3][2], box[2]), max(q[3][3], box[3])]
                return
        p.dark.append([f.kind, n, n, box])
        if p.pic is None:
            p.first, p.pic = '%s frame %d at x %d y %d' % (f.kind, n, f.x, f.y), fig.picture(d, m, f)

    def each(n, m):
        count[1] = n
        base = (7 if m.out7ffd & 8 else 5) * 0x4000
        for c in {int(cov.wpc[a]) for a in np.flatnonzero(cov.wr[base:base + 6912]) + base}:
            ran[c] += 1
        cov.wr[base:base + 6912] = 0
        for k, f in new.items():
            if k in live:
                live[k][1] = n
            else:
                live[k] = [f, n, None, 0, ()]
        fresh = set(new)
        new.clear()
        for w in [w for w in waits if n >= w[1] + AFTER]:
            waits.remove(w)
            places[w[0]].on += any(k in live and not live[k][3] for k in w[2])
        if not live:
            return
        scr = fig.Screen(m)
        for k, v in list(live.items()):
            f, when, was, since, by = v
            part, dots = scr.match(f)
            if was is None or k in fresh:
                if part >= SHOWN:
                    unseen(n, m, f, dots, scr)
                if part >= SHOWN and fig.shows(f, dots):
                    if was is None:
                        count[0] += 1
                        drawers.update(writers(cov, m, f, dots))
                    v[2:] = [dots, 0, ()]
                    area[f.at] = True
                    continue
                if was is None:
                    if n - when > WAIT:
                        del live[k]
                    continue
            total = int(was.sum())
            stand = int((was & dots).sum()) / total
            if stand >= WHOLE:
                v[3], v[4] = 0, ()
                continue
            if not since:
                dark = int((was & scr.bits[f.at]).sum()) >= 0.8 * total
                v[3] = since = n
                v[4] = by = ('ink',) if dark else tuple(writers(cov, m, f, was & ~scr.bits[f.at]))
            if stand >= GONE:
                if n - since == STAY + 1:                    # a part has stood for a while: once a case
                    for c in by:
                        note(c, 'part', n, f, m)
                continue
            del live[k]
            if any(k2 != k and t >= when and g.kind == f.kind and abs(g.x - f.x) <= MOVED and abs(g.y - f.y) <= MOVED
                   for k2, (g, t, *_) in live.items()):
                for c in by:
                    own[c] += 1
                continue
            for c in by:
                note(c, 'slow' if n - since > STAY else 'off', n, f, m, n - since)
                if not any(w[0] == c for w in waits):
                    waits.append((c, n, [q for q, g in live.items() if g[2] is not None and not g[3]]))
    m, _, e = sim.walk(rec, sorted(d.conf.draw_at), hit, c=cov, each=each, last=last)
    return count[0], count[1], m, cov, e


# --- clears in the code ---------------------------------------------------------------------------------------------------------------
def rows_of(first, last):
    """Screen bytes first..last -> [192, 32] bool of the bytes they are (colours: the eight lines of their cells)"""
    from .designfile import SCREEN_ROW
    out = np.zeros(6912, bool)
    out[max(first - SCREEN, 0):last + 1 - SCREEN] = True
    return out[:6144][SCREEN_ROW[:, None] + np.arange(32)] | out[6144:].reshape(24, 32).repeat(8, 0)


def clears(mem, lo=END, hi=0x10000):
    """{address of the instruction that starts it: (writing instruction, first, last screen byte)} from constants, in mem (64K)"""
    out = {}
    for a in range(lo, hi - 8):
        op = mem[a]
        if op in (0x21, 0x11, 0x31):
            v = mem[a + 1] | mem[a + 2] << 8
            if SCREEN <= v < END or op == 0x31 and v == END:
                got = _follow(mem, a, hi)
                if got:
                    out[a] = got
        elif op in (0xCD, 0xC3) and (mem[a + 1] | mem[a + 2] << 8) in (0x0D6B, 0x0DAF):
            out[a] = a, SCREEN, END - 1
    keep, start = {}, {}
    for a, (w, first, last) in sorted(out.items()):          # LD HL and LD DE of one clear: the first of them stands for it
        if w in start:
            f = keep[start[w]]
            keep[start[w]] = w, min(f[1], first), max(f[2], last)
        else:
            start[w], keep[a] = a, (w, first, last)
    return keep


def _follow(mem, a, hi, most=16):
    """Constants from a on, to the first LDIR, LDDR or loop of PUSHes -> (that instruction, first, last screen byte) or None"""
    from .codescan import length
    r, pushes, first = {}, 0, a
    names = {0x01: 'bc', 0x11: 'de', 0x21: 'hl', 0x31: 'sp'}
    for _ in range(most):
        if a >= hi - 4:
            return None
        op, n = mem[a], length(mem, a)
        if op in names:
            r[names[op]] = mem[a + 1] | mem[a + 2] << 8
        elif op in (0x06, 0x0E):
            v = r.get('bc', 0)
            r['bc'] = mem[a + 1] << 8 | v & 255 if op == 0x06 else v & 0xFF00 | mem[a + 1]
        elif op == 0xEB:
            r['de'], r['hl'] = r.get('hl'), r.get('de')
        elif op in (0x13, 0x23, 0x1B, 0x2B):
            k = 'de' if op in (0x13, 0x1B) else 'hl'
            if r.get(k) is not None:
                r[k] += 1 if op in (0x13, 0x23) else -1
        elif op in (0x54, 0x5D) and r.get('hl') is not None:                 # LD D,H / LD E,L
            v = r.get('de') or 0
            r['de'] = r['hl'] & 0xFF00 | v & 255 if op == 0x54 else v & 0xFF00 | r['hl'] & 255
        elif op in (0xC5, 0xD5, 0xE5, 0xF5) and r.get('sp') is not None:
            first = first if pushes else a
            pushes += 1
        elif op == 0x18 and mem[a + 1] < 0x80:
            a += mem[a + 1]
        elif op in (0x10, 0x20, 0xC2) and pushes:
            bc = r.get('bc', 0)
            top = r['sp'] - 1
            return _big(first, max(top + 1 - 2 * pushes * (bc >> 8 or 256) * max(bc & 255, 1), SCREEN), top)
        elif op == 0xED and mem[a + 1] in (0xB0, 0xB8):
            to, size = r.get('de'), r.get('bc')
            if to is None or not size or not SCREEN <= to < END:
                return None
            return _big(a, *((to, min(to + size, END) - 1) if mem[a + 1] == 0xB0 else (max(to - size + 1, SCREEN), to)))
        elif op in (0xC9, 0xC3, 0xE9, 0xCD, 0xD9, 0x18, 0x10):
            return None
        a += n
    return None


def _big(at, first, last):
    dots, cells = min(last, 0x57FF) - first + 1, last - max(first, 0x5800) + 1
    return (at, first, last) if dots >= LEAST or cells >= LEAST_CELLS else None


def in_code(m, cov, area, ran, frames):
    """The clears of the program over the area of the figures -> {writing instruction: (start, ran at all, first, last)}"""
    mem = [int(x) for x in m.view()]
    found = {(None, a): v for a, v in clears(mem, hi=0xC000 if m.is128 else 0x10000).items()}
    if m.is128:
        for b in (0, 1, 2, 3, 4, 6):
            if cov.ex[b * 0x4000:b * 0x4000 + 0x4000].any():
                mem[0xC000:] = [int(x) for x in m.block[b * 0x4000:b * 0x4000 + 0x4000]]
                found.update({(b, a): v for a, v in clears(mem, lo=0xC000).items()})
    grid = area.reshape(192, 32, 8).any(axis=2)
    out = {}
    for (b, a), (w, first, last) in found.items():
        if ran[w] < OFTEN * max(frames, 1) and (rows_of(first, last) & grid).any():
            out[w] = a, bool(cov.ex[m.ph(w) if b is None else b * 0x4000 + (w & 0x3FFF)]), first, last
    return out


def others(m, cov, ran):
    """48K: never-run places the code can reach that name the screen or call a writer the recording saw: [(address, words)]"""
    from . import loopcheck
    if m.is128:
        return []
    got = loopcheck.coverage(bytes(int(x) for x in m.view()), [], writers={c for c in ran if c >= SCREEN},
                             starts=[a for a in range(END, 0x10000) if cov.ex[m.ph(a)]])
    return [(x['at'], x['text']) for x in got['unproven']]


# --- the step ---------------------------------------------------------------------------------------------------------------------------
def name(c):
    return c if c == 'ink' else '0x%04X' % c


def together(places, gap=32):
    """Places up to gap bytes apart are one: a wipe or copy written out instruction by instruction"""
    out, last = {}, None
    for c in sorted((c for c in places if c != 'ink')):
        if last is None or c - last[0] > gap:
            last = [c, c]
            out[c] = places[c]
        else:
            last[0], p, q = c, out[last[1]], places[c]
            p.off, p.slow, p.part, p.on, p.long = max(p.off, q.off), max(p.slow, q.slow), max(p.part, q.part), max(p.on, q.on), max(p.long, q.long)
    if 'ink' in places:
        out['ink'] = places['ink']
    return out


def words_for(c, data):
    """The design's text for the place c, or None"""
    for k, v in data.items():
        p = declared([k])[0]
        if p == c or p != 'ink' and c != 'ink' and p[0] <= c <= p[1]:
            return str(v)
    return None


def wrong(place, text):
    """Why the text does not say what the original does, or None"""
    said = {SAME.get(w.lower(), w.lower()) for w in WORDS.findall(text)}
    if not said:
        return 'its text says neither off, cut nor stays'
    if place is None:
        return None
    if not said & place.way():
        return 'the text says %s' % ', '.join(sorted(said))
    if place.on and ALL_OFF.search(text) and not said & {'cut', 'stays'}:
        return 'the text takes all sprites off; in the original other figures stood on for %d frames or more' % AFTER
    return None


def run(d, plant):
    data = d.conf.data.get('hidden')
    if data is None:
        return d.say(None, 'wipes', 'the design has no "hidden": the places that take a figure off, and what the sprites do there (off, cut, stays)')
    if not d.recs:
        return d.say(None, 'wipes', 'no recording')
    last, words = fig.window(d)
    places, own, ran, area, code, more, shown = {}, collections.Counter(), collections.Counter(), np.zeros((192, 256), bool), {}, {}, 0
    ends, drawers = [], collections.Counter()
    for r in d.recs:
        n, frames, m, cov, e = scan(d, r, last, places, own, area, ran, drawers)
        shown += n
        if e:
            return d.say(None, 'wipes', 'the replay broke off: %s' % e)
        ends.append((frames, m, cov))
    if not shown:
        return d.say(None, 'wipes', 'no drawn figure was ever seen on the screen (%s): look at "draws" and "figures"' % words)
    frames = sum(f for f, _, _ in ends)
    for _, m, cov in ends:
        for w, (a, did, first, end) in in_code(m, cov, area, ran, frames).items():
            code[w] = a, did or code.get(w, (0, False))[1], first, end
        more.update(others(m, cov, ran))
    for c in [c for c, p in places.items() if own[c] >= OWN and own[c] >= p.off + p.slow + p.part or drawers[c] >= OWN or ran[c] >= OFTEN * frames]:
        del places[c]                                        # figures' own erase and draw, the game's own picture: "hidden", depth
    places = together(places)
    asked = {c: ('seen', p, p.told() + ' (first: %s)' % p.first) for c, p in places.items()}
    for w, (a, did, first, end) in code.items():
        asked.setdefault(w, ('ran' if did else 'not seen', None, '0x%04X clears 0x%04X-0x%04X; %s' % (
            a, first, end, 'no figure stood there' if did else 'the recording never reached it')))
    order = sorted(asked, key=lambda c: (('seen', 'ran', 'not seen').index(asked[c][0]), name(c)))

    def problem(c, data):
        text = words_for(c, data)
        if text is None and c in code:
            text = words_for(code[c][0], data)               # declared by the start of the clear
            if text is None and c == code[c][0]:             # a call of the ROM's CLS, declared by the ROM's addresses
                text = words_for(0x0DAF, data)
        return 'not in "hidden"' if text is None else wrong(asked[c][1], text)
    if plant:
        if not order:
            return d.say(None, 'wipes', 'nothing goes over a figure: nothing to plant with')
        right = {name(c): 'cut' for c in order}
        ok = all(problem(c, right) is None for c in order) and problem(order[0], {name(c): 'cut' for c in order[1:]}) is not None
        return d.say(ok, 'wipes', 'planted fault %s: every place answered but %s' % ('CAUGHT' if ok else 'MISSED', name(order[0])))
    bad = []
    for c in order:
        why = problem(c, data)
        d.detail('wipes', asked[c][0], name(c), asked[c][2], why or 'answered')
        if why:
            bad.append('%s (%s: %s): %s' % (name(c), asked[c][0], asked[c][2], why))
    for a, t in sorted(more.items()):
        d.detail('wipes', 'told', name(a), t)
    pics = [(c, p.pic) for c, p in places.items() if p.pic is not None][:24]
    d.sheet([p for _, p in pics], 4, 'wipes.png', [name(c) for c, _ in pics])
    kinds = collections.Counter(v[0] for v in asked.values())
    head = '%d place(s) go over the figures\' picture (%s)' % (len(order), ', '.join('%s %d' % (k, kinds[k]) for k in ('seen', 'ran', 'not seen')))
    tail = '; %d other never-run places write to the screen (wipes.txt: look)' % len(more) if more else ''
    if bad:
        return d.say(False, 'wipes', '%s, %d not answered: %s%s' % (head, len(bad), '; '.join(bad[:6]), tail))
    return d.say(True, 'wipes', '%s, each answered%s' % (head, tail))


def selfcheck():
    """Clears in made-up code: LDIR, LDDR, a loop of PUSHes and the ROM's CLS are found with what they cover; a copy off the screen, a clear of a
    few bytes and a stop before the store are not; a place's words -> [problem]"""
    bad = []
    for what, code, want in (
            ('LDIR', '210040 110140 010018 3600 EDB0', (0x900B, 0x4001, 0x5800)), ('LDDR', '21DF5A 11FF5A 01E002 EDB8', (0x9009, 0x5820, 0x5AFF)),
            ('PUSHes', '310058 010C00 110000 D5 10FD 0D 20FA', (0x9009, 0x4000, 0x57FF)), ('CLS', 'CDAF0D', (0x9000, 0x4000, 0x5AFF)),
            ('LD D,H and L', '210058 54 5D 13 01FF02 3638 EDB0', (0x900B, 0x5801, 0x5AFF)),
            ('off the screen', '210040 1100C0 010018 EDB0', None), ('a few bytes', '210040 110140 011F00 EDB0', None), ('a RET first', '210040 110140 010018 C9 EDB0', None)):
        mem = bytearray(0x10000)
        b = bytes.fromhex(code.replace(' ', ''))
        mem[0x9000:0x9000 + len(b)] = b
        got = clears(mem)
        if list(got.values()) != ([want] if want else []) or want and list(got) != [0x9000]:
            bad.append('wipes, a clear by %s: %s' % (what, {hex(k): v for k, v in got.items()}))
    slow, once = Place(), Place()
    slow.off, slow.slow, slow.long, once.off, once.on = 1, 3, 200, 4, 2
    for what, p, text, ok in (('off at a slow wipe', slow, 'all sprites off', False), ('cut at a slow wipe', slow, 'cut cell by cell', True),
                              ('all off, others stand', once, 'every sprite off', False), ('off, others stand', once, 'its sprite off', True),
                              ('never reached', None, 'sprites off', True), ('never reached, no word', None, 'a clear', False)):
        if (wrong(p, text) is None) is not ok:
            bad.append('wipes, %s: %s' % (what, wrong(p, text)))
    under = Place()
    under.dark.append(['bat', 5436, 5512, [184, 199, 160, 167]])
    if wrong(under, 'the sprite stays') is None or wrong(under, 'cut by the clip window') or 'frames 5436-5512 x 184-199' not in under.told():
        bad.append('wipes, a figure in cells of ink = paper: %s' % under.told())
    return bad
