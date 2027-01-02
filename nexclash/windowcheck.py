"""`python -m nexclash.windowcheck ORIGINAL.z80 BUILD.nex --rzx REC.rzx [--notes games/X.md | --plotters 0xA-0xB,..] [--stop N]` -
the window check: at every window, menu, message box or wipe the original draws over a figure, the build's sprites do what the
original does, pixel by pixel and both ways. Shared plumbing, no game in it.

Owner, 2026-12-26: "the original behaviour should be checked and it's actions duplicated". A verifier that compares figures at
the main loop's head sees a window only after it has closed; one that counts "other writes over figure pixels" sees it and says
nothing. Here:
- `left over`: a figure pixel the original OVERWROTE (another writer replaced the byte, or the cell's ink became its paper) still
  shows on the build's sprite: the figure stands on the window.
  A dot right beside (1 dot) a place the plotter has drawn since is not that: it is the outline of the figure that stands there now.
- `hidden`: a figure pixel the original LEAVES visible, that the build's sprite showed, is on neither the sprite layer nor the
  build's ULA screen: a box that covers part of a figure, or none of it, hid the whole.
- `bare` (said, no fault): the same, but the build's ULA screen has the figure's ink there: shown, in the cell's colours.
So "hide everything at a window" fails as "hide nothing" does, wherever the original keeps a part.

How. The recording drives the original; the build runs locked to it (hookdiff's lockstep: the same game points, port values and
LD A,R values; game memory made the original's again at every point, the screens and the sprite layer left the build's own).
A pixel belongs to a figure when a store of the named PLOTTERS put its ink there; a build's sprite must have shown it before
it is judged. Marks are per pixel and change only by the original's own stores:
- a plotter's store into the byte starts it afresh (the figure moved, or was drawn on the window again);
- another store that replaces the byte takes the pixels it clears; one that puts back every pixel a window took (its close:
  the saved screen copied back) gives them back;
- a store that read the byte just before (XOR, OR, AND: an item drawn through the figure) takes nothing: unsure, not judged;
- an overwritten pixel that is ink in the window's own picture is judged like the rest (text in front of the figure).
A fault is HOLD displayed frames in a row or longer, long enough to see and to read a window by. BRIEF frames to HOLD is said as
`brief`, no fault: a wipe between two rooms that the sprites outlive by a few frames (a real difference, listed for a person).

The PLOTTERS are the one thing a game must say: the code that draws AND erases its figures on the screen, one notes line:

  - Figure plotters: 0xA-0xB[, 0xC-0xD ...]: <what they are>

or `- Figure plotters: none: <why no code of the game draws figures into the screen, 5 words or more>`.
Never in it: the code that wipes the area, prints the text or draws the box. A window the game draws with the figure's own plotter
is not seen as a window. A game that composes its picture in a buffer and copies it has no such code: NOT REACHED, said.

- `over`: other code drew INTO a cell of a standing figure and the figure stayed (sparks over a soldier by XOR, a line of text):
  what it drew lies under the build's solid sprite, unseen. Whether that is right is a decision, not a sum: each such writer is
  listed and must be named in the notes, or the gate fails:

  - Drawn over figures: 0xA-0xB[, ...]: <what it is, and how the build shows it, 5 words or more>

The gate (`--gate`, a stage's step) judges round the windows standcheck finds in the recording (`--stop N`: its first N frames instead), each from the
machine's own state there. A new build fails on a FAULT, on an unnamed writer, on a missing plotters line. Where it judged nothing (NOT REACHED, `none`,
no recording, not run) it never says passed: NOT JUDGED, exit 3, until standcheck has judged the same build (`--stand` its --json file) or the notes have
a `- Windows seen:` line (standcheck's head). A build that is
the released one (`--released`: the caller compares the MD5) gets the same text as a warning.

Every run plants two faults of its own in the build's pictures, from the same marks: the sprites frozen as they were when a window came
(must be `left over`), and all sprites hidden from then on (must be `hidden` or `bare`). With no figure overwritten in the run
the check proves nothing: NOT REACHED, never a pass.

Not modelled (as hookdiff): Layer 2, the tilemap, DMA time; frames where one is shown, or the lockstep was lost, are not judged, and
counted. Exit 0 PASS, 1 FAULT, 2 not run or NOT REACHED; the gate: 0 passed, answered or released, 1 failed, 3 not judged.
"""
import argparse
import collections
import json
import os
import re
import sys
import tempfile
import zlib

from . import hookdiff as hd

HOLD = 10                  # displayed frames in a row a wrong pixel must show before it is a fault (0.2 s)
BRIEF = 3                  # fewer than this is the lockstep's own grain: a frame ends between the game's store and the hook
KEY = '- Figure plotters:'
LOST_MAX = 0.1             # share of frames not judged (lockstep lost, a layer not modelled) above which the run proves nothing
ENOUGH = 0.5               # ... of the frames round the recording's windows this share is enough; the windows not judged are named
JUDGED = ('frames judged', 'frames not judged')
FIRST = 3000               # a recording in which no window is found: its first frames
UNSEEN = 0.02              # share of frames inside hooked routines (no game point: not seen) that asks for the second run
MIN_BACK = 4               # bytes a window took before "put back" is believed of them all
KEEP = 12                  # faults listed, pictures kept
FAULTS = ('left over', 'hidden')
OVER = '- Drawn over figures:'
OVER_FRAMES, OVER_PX = 3, 8      # frames, and pixels in all, a writer must have drawn under a shown sprite before it is listed
NONE = re.compile(re.escape(KEY) + r'\s*none:\s*(\S+(?:\s+\S+){4,})')


def plotters(text):
    """'0xA-0xB, 0xC-0xD' -> [(first, last)], both inclusive."""
    out = []
    for p in text.split(','):
        m = re.fullmatch(r'\s*(0x[0-9A-Fa-f]{1,4})\s*-\s*(0x[0-9A-Fa-f]{1,4})\s*', p)
        if not m or int(m.group(1), 16) > int(m.group(2), 16):
            raise ValueError('figure plotters: "%s" is no range 0xA-0xB' % p.strip())
        out.append((int(m.group(1), 16), int(m.group(2), 16)))
    return out


def declared(notes):
    """The notes' `- Figure plotters:` line -> ranges, or None when there is none."""
    for line in notes.splitlines():
        if line.startswith(KEY) and not NONE.match(line):
            return plotters(line[len(KEY):].split(':')[0])
    return None


def named_over(notes):
    """The notes' `- Drawn over figures:` lines -> ranges; a line without its reason raises ValueError."""
    out = []
    for line in notes.splitlines():
        if line.startswith(OVER):
            where, _, why = line[len(OVER):].partition(':')
            if len(why.split()) < 5:
                raise ValueError('%s: say what draws there and how the build shows it (5 words or more)' % line[:60])
            out += plotters(where)
    return out


# a second entry behind a line's first colon: the reader stops at the colon, so it is lost without a word
SECOND = re.compile(r'(?:[,;.]\s*(?:and\s+)?|\band\s+)0x[0-9A-Fa-f]{1,4}(?:\s*-\s*0x[0-9A-Fa-f]{1,4})?\s*:')


def half_read(notes):
    """The notes lines of which only the first entry is read -> [what is lost and the right form]."""
    from . import divergence as dv, loopcheck, pacerun
    lists = ((KEY, '`%s 0xA-0xB, 0xC-0xD: what they are` (every range before the one colon)' % KEY),
             (OVER, '`%s 0xA-0xB, 0xC-0xD: why` (every range before the one colon), or a line for each' % OVER),
             (loopcheck.REPLACED, 'a `%s 0xA-0xB: why` line for each loop' % loopcheck.REPLACED))
    own = ((dv.OWN_KEY, dv.OWN_LINE), (dv.FIGURE_KEY, dv.FIGURE_LINE))
    out = []
    for line in notes.splitlines():
        rest = form = None
        for key, how in lists:
            if line.startswith(key) and not NONE.match(line):
                rest, form = line[len(key):].partition(':')[2], how
        for key, rx in own:
            m = line.startswith(key) and rx.match(line[len(key):].strip())
            if m:
                rest, form = m.group(m.lastindex), 'a `%s` line for each range' % key
        m = re.match(r'\s*[-*]\s*%s:\s*0x[0-9A-Fa-f]{4}\s*:(.*)' % pacerun.LOOP_KEY, line)
        if m:
            rest, form = m[1], 'a `- %s: 0xHALT: figure how` line for each loop' % pacerun.LOOP_KEY
        lost = rest and SECOND.search(rest)
        if lost:
            out.append('only the first entry of "%s..." is read, "%s" and what follows are lost: write %s' % (
                line.strip()[:50], lost[0].strip(' ,;.'), form))
    return out


def _cell(i):
    return 6144 + ((i >> 8) & 0x18 | (i >> 5) & 7) * 32 + (i & 31)


def _seen(scr, i):
    """The byte's cell shows its ink (ink and paper differ)."""
    a = scr[_cell(i)]
    return bool((a ^ (a >> 3)) & 7)


def _xy(i):
    return (i & 31) * 8, (i >> 8) & 7 | (i >> 2) & 0x38 | (i >> 5) & 0xC0


def _beside(i, drawn):
    """The pixels of byte i that touch a byte of `drawn`, sides, above, below and corners: where the 1-dot outline of a figure drawn there lies."""
    x, y = i & 31, _xy(i)[1]

    def at(dx, dy):
        r, c = y + dy, x + dx
        return 0 <= r < 192 and 0 <= c < 32 and ((r & 0xC0) << 5 | (r & 7) << 8 | (r & 0x38) << 2 | c) in drawn
    if at(0, -1) or at(0, 1):
        return 0xFF
    return (0x80 if any(at(-1, d) for d in (-1, 0, 1)) else 0) | (0x01 if any(at(1, d) for d in (-1, 0, 1)) else 0)


def cover(layer):
    """{(x, y): _} -> 6144 bytes: the opaque sprite pixels as a screen bitmap."""
    out = bytearray(6144)
    for x, y in layer or ():
        if 0 <= x < 256 and 0 <= y < 192:
            out[(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3] |= 0x80 >> (x & 7)
    return out


# ------------------------------------------------------------------ the original, driven by the recording

class Entry(dict):
    """One displayed frame of the original for hookdiff's run_build; the game memory is kept packed."""

    def __getitem__(self, k):
        v = dict.__getitem__(self, k)
        if k == 'state':
            return ((zlib.decompress(v[0][0]), v[0][1]),) + tuple(v[1:])
        return v


class Marks:
    """Whose ink each screen byte of the original holds. store() at every store into the bitmap; frame() -> what changed since
    the last one: (bytes a plotter wrote, {byte: pixels another writer took}, {byte: pixels put back})."""

    def __init__(self):
        self.own = bytearray(6144)               # figure pixels standing in the original's screen
        self.took = {}                           # window's take: byte -> pixels, until the plotter comes again
        self.by = {}
        self.unsure = 0
        self._new()

    def _new(self):
        self.drawn, self.gone, self.back = set(), {}, {}
        self.into = {}                           # byte -> {writer: pixels it changed beside or in a figure that stayed}

    def store(self, i, old, v, plotter, rmw, pc):
        own = self.own[i]
        if plotter:
            self.own[i] = ((own ^ (old ^ v)) if rmw else v) & v
            self.drawn.add(i)
            self.gone.pop(i, None)
            self.back.pop(i, None)
            self.took.pop(i, None)
            self.into.pop(i, None)
            return
        lose = own & ~v
        if own & v and (old ^ v) & ~(0 if rmw else lose):
            w = self.into.setdefault(i, {})
            w[pc] = w.get(pc, 0) | (old ^ v) & ~(0 if rmw else lose)
        if not lose:
            return
        if rmw:                                  # an XOR, OR or AND through the figure: whose pixel it is now is not known
            self.own[i] = own & v
            self.unsure += 1
            return
        self.own[i] = own & v
        self.gone[i] = self.gone.get(i, 0) | lose
        self.took[i] = self.took.get(i, 0) | lose
        self.by[i] = pc

    def frame(self, scr):
        if len(self.took) >= MIN_BACK and not self.gone and all(scr[i] & m == m for i, m in self.took.items()):
            for i, m in self.took.items():       # the window's close: the saved screen is back, the figure with it
                self.own[i] |= m
                self.back[i] = m
            self.took = {}
        out = self.drawn, self.gone, self.back, {i: self.by[i] for i in self.gone}
        self._new()
        return out


class Original:
    """simrun.play_rzx hooks: the recording's segments, each a start state and hookdiff log entries with the marks' changes.
    A frame that ends inside a hooked routine, or inside the interrupt routine of the frame before, takes its interrupt there (the
    recording counts fetches) and has no game point of its own: the next point outside stands for both."""

    def __init__(self, run_of, ranges, segment):
        self.run_of, self.ranges, self.segment = run_of, ranges, segment      # segment(state, log) when one is complete
        self.log, self.run, self.sim, self.start, self.R = [], None, None, None, None
        self.frame, self.base, self.desync = 0, 0, None
        self.read_filter = (0, range(0x4000, 0x5800))
        self.code = frozenset(a for lo, hi in ranges for a in range(lo, hi + 1))
        self.plots = 0

    # the original's memory as hookdiff.Side shows it
    def peek(self, a):
        m = self.mem
        return m.m[a] if self.flat else m.banks[(5, 2, m.o7ffd & 7)[(a >> 14) - 1]][a & 0x3FFF] if a >= 0x4000 else 0

    def bank(self):
        return None if self.flat else self.mem.o7ffd & 7

    def ram(self):
        if self.flat:
            return bytes(self.mem.m[hd.SCREEN_END:0x10000]), None
        return b''.join(bytes(b) for b in self.mem.banks), self.mem.o7ffd

    def screen(self):
        if self.flat:
            return bytes(self.mem.m[0x4000:hd.SCREEN_END])
        return bytes(self.mem.banks[7 if self.mem.o7ffd & 8 else 5][:6912])

    def on_sim(self, sim):
        self.finish()
        self.sim, self.R, self.mem = sim, sim.registers, sim.memory
        self.flat = not hasattr(self.mem, 'banks')
        self.is128 = not self.flat
        self.run = self.run_of(self)
        self.start = (self.ram(), list(self.R), self.screen())
        self.marks, self.log = Marks(), []
        self.hits, self.inside, self.cut, self.spans, self.nested, self.ports, self.rlog, self.n = {}, {}, False, [], [], [], [], 0
        self.due = False
        self.capture = self.entry = None
        self.last, self.prev = -1, -1
        put = sim.set_tracer

        def tracer(t, *a, **k):
            read = t.read_port

            def logged(regs, port):
                v = read(regs, port)
                self.ports.append((port, v, bool(self.spans or self.nested)))
                return v
            t.read_port = logged
            return put(t, *a, **k)
        sim.set_tracer = tracer

    def on_read(self, a, pc, mem):
        self.last = a

    def on_write(self, a, v, pc, mem):
        if self.R is None or not 0x4000 <= a < 0x5800:
            return
        old = self.peek(a)
        plot = pc in self.code
        self.plots += plot
        self.marks.store(a - 0x4000, old, v, plot, self.last == a, pc)
        self.last = -1

    def on_frame(self, n):
        self.frame = self.base + n
        self.due = True

    def on_desync(self, f, message):
        self.desync = (f, message)

    def when(self):
        return ()                          # beamcheck: the time

    def point(self, taken):
        pc = self.R[24]
        z = self.ram()
        self.entry = Entry(pt=(pc, self.hits.get(pc, 0) + (self.inside.get(pc, 0) if self.cut else 0)), cut=self.cut, ports=self.ports, sites=[], n=self.n, int=taken, frame=self.frame,
                           r=self.rlog, state=((zlib.compress(z[0], 1), z[1]), list(self.R)) + self.when())
        self.log.append(self.entry)
        self.ports, self.rlog, self.hits, self.inside, self.cut, self.n, self.due = [], [], {}, {}, False, 0, False

    def shown(self):
        e = self.entry
        e['scr'] = self.screen()
        e['into'] = self.marks.into
        e['marks'] = self.marks.frame(e['scr'])

    def on_interrupt(self, sim, prev_pc):
        if self.spans and self.run.over(self.spans[-1], self.R):
            self.spans.pop()
        if self.spans or self.capture or self.nested:
            self.nested.append((self.R[24], self.R[12]))
            return
        self.point(True)
        self.capture = (self.R[24], self.R[12], 0)

    def before(self, pc):
        R = self.R
        op = self.peek(pc) if pc >= 0x4000 else -1
        if pc == self.prev and op == 0x76:       # asleep in a HALT: one instruction, as in the build's run
            return
        self.prev = pc
        if self.nested and pc == self.nested[-1][0] and R[12] == self.nested[-1][1]:
            self.nested.pop()
        if self.spans and not self.nested and self.run.over(self.spans[-1], R):
            self.spans.pop()
        elif self.spans:
            self.spans[-1][2] += 1
            if self.spans[-1][2] > hd.SPAN_LIMIT:        # as hookdiff: a routine that does not return is not waited for
                self.spans.pop()
                self.cut = True
        if self.capture is not None:
            c = self.capture
            self.capture = c = (c[0], c[1], c[2] + 1)
            if (pc == c[0] and R[12] == c[1]) or c[2] > hd.ISR_LIMIT:
                self.capture = None
                self.nested = []
                self.shown()
        if self.due and not self.spans and self.capture is None and not self.nested:
            self.point(False)
            self.shown()
        self.n += 1
        if self.nested:
            return
        if not self.spans:
            self.hits[pc] = self.hits.get(pc, 0) + 1
            if self.run.own(self, pc):
                key = (self.bank() if pc >= 0xC000 and self.run.own_hi else None, pc)
                self.run.sites.add(key)
                self.run.came['original', key] += 1
                self.spans.append([key, R[12], 0])
        elif not self.run.own(self, pc):
            self.inside[pc] = self.inside.get(pc, 0) + 1
            if R[12] == self.spans[-1][1]:
                self.run.resume.setdefault(self.spans[-1][0], pc)
        if op == 0xED and self.peek((pc + 1) & 0xFFFF) == 0x5F:
            self.rlog.append(R[15])

    def finish(self):
        if self.log and 'marks' not in self.log[-1]:
            self.log.pop()
        if self.log:
            self.segment(self.start, self.log, self.run)
        self.log = []


# ------------------------------------------------------------------ judging

class Judge:
    """Two-sided, per pixel, from the original's marks and the build's pictures in frame order."""

    def __init__(self, name='', keep=True):
        self.name, self.keep = name, keep
        self.c = collections.Counter()
        self.faults, self.open = [], {}
        self.over_by = {}                  # writer -> [frames, pixels, first frame] drawn into a shown figure's cells
        self.new_segment()

    def new_segment(self):
        self.close_all()
        self.was = {}                      # byte -> figure pixels the sprites have shown, standing in the original
        self.over = {}                     # byte -> such pixels, overwritten since
        self.by = {}                       # byte -> the store that took it
        self.pend = {}                     # changes of frames with no picture
        self.shown = {}                    # of those, the pixels a sprite had shown
        self.last = bytearray(6144)

    def changes(self, marks):
        drawn, gone, back, by = marks
        for i in drawn:
            self.was.pop(i, None)
            self.over.pop(i, None)
        for i, m in back.items():
            self.over.pop(i, None)
            self.was[i] = self.was.get(i, 0) | m
        fresh = {}
        for i, m in gone.items():
            fresh[i] = m
            w = self.was.get(i, 0)
            if w & m:                          # shown until now, or until a hook hid it a frame before the window came
                self.shown[i] = self.shown.get(i, 0) | w & m
            w &= ~m
            if w:
                self.was[i] = w
            else:
                self.was.pop(i, None)
        return fresh, by

    def add(self, entry, picture, own=None, lost=False):
        """One displayed frame. picture: (build's screen, cover() of its sprites) or None (not judged; lost: the build
        never ran it)."""
        fresh, by = self.changes(entry['marks'])
        drawn = entry['marks'][0]
        if fresh:
            self.c['frames with figure pixels overwritten'] += 1
            self.c['figure pixels overwritten'] += sum(bin(m).count('1') for m in fresh.values())
        for i in list(self.over) if drawn else ():     # the figure drawn since beside an older loss: what shows there is its sprite's outline
            m = self.over[i] & ~_beside(i, drawn)
            if m:
                self.over[i] = m
            else:
                del self.over[i]
        self.pend.update(fresh)
        self.by.update(by)
        if picture is None:
            self.c['frames not judged'] += 1
            if lost:                           # the build did not run this frame: its screen and sprites are of another
                self.was, self.over, self.pend, self.shown = {}, {}, {}, {}     # moment until they are drawn again. Judged anew from there
                self.close_all()
            return
        self.c['frames judged'] += 1
        scr, spr = picture
        under = collections.Counter()
        for i, ws in (entry.get('into') or {}).items():
            for pc, m in ws.items():
                under[pc] += bin(m & spr[i] & self.last[i]).count('1')
        for pc, n in under.items():
            if n:
                w = self.over_by.setdefault(pc, [0, 0, entry['frame']])
                w[0] += 1
                w[1] += n
        o = entry['scr']
        pend, self.pend = self.pend, {}
        shown, self.shown = self.shown, {}
        for i, m in pend.items():
            on = m & (spr[i] | self.last[i] | shown.get(i, 0))
            if on:
                self.c['of them shown by a sprite'] += bin(on).count('1')
            if m & spr[i]:
                self.over[i] = self.over.get(i, 0) | m & spr[i]
        for i in list(self.over):
            m = self.over[i] & spr[i]          # hidden, clipped or moved away once: done with
            if m:
                self.over[i] = m
            else:
                del self.over[i]
        for i, m in own or ():                 # drawn again where a sprite showed it a frame ago: it must still show
            if i in drawn and m & self.last[i]:
                self.was[i] = self.was.get(i, 0) | m & self.last[i]
        left, hidden, bare = dict(self.over), {}, {}
        for i in list(self.was):
            m = self.was[i] & o[i]              # still ink in the original (a store through the figure may have cleared it)
            if not m:
                del self.was[i]
                continue
            self.was[i] = m
            if not _seen(o, i):
                if m & spr[i]:
                    left[i] = left.get(i, 0) | m & spr[i]
                    self.by.setdefault(i, 'the cell went dark')
                continue
            miss = m & ~spr[i]
            if miss:
                ula = scr[i] if _seen(scr, i) else 0
                if miss & ~ula:
                    hidden[i] = miss & ~ula
                if miss & ula:
                    bare[i] = miss & ula
        for kind, px in (('left over', left), ('hidden', hidden), ('bare', bare)):
            self.note(kind, px, entry, picture)
        if own is not None:                    # figure pixels standing now and shown: judged from here on
            for i, m in own:
                m &= spr[i]
                if m and _seen(o, i):
                    self.was[i] = self.was.get(i, 0) | m
        self.last = spr

    def note(self, kind, px, entry, picture):
        f = self.open.get(kind)
        if not px:
            if f:
                self.close(kind)
            return
        n = sum(bin(m).count('1') for m in px.values())
        if f is not None:                      # one episode as long as some of the same pixels stay wrong
            f['core'] = {i: m & px[i] for i, m in f['core'].items() if m & px.get(i, 0)}
            if not f['core']:
                self.close(kind)
                f = None
        if f is None:
            f = self.open[kind] = {'kind': kind, 'frame': entry['frame'], 'px': 0, 'frames': 0, 'seen': 0, 'core': dict(px)}
        f['seen'] += 1
        f['frames'] = entry['frame'] - f['frame'] + 1
        if n > f['px'] or (f['seen'] == BRIEF and n >= f['px'] // 2):
            f['px'] = n
            xs = [_xy(i) for i in px]
            f['box'] = (min(x for x, y in xs), min(y for x, y in xs), max(x for x, y in xs) + 7, max(y for x, y in xs))
            f['at'] = entry['frame']
            f['by'] = sorted({self.by[i] for i in px if i in self.by}, key=str)[:6]
            if self.keep:
                f['pic'] = (entry['scr'], picture[0], picture[1], dict(px))

    def close(self, kind):
        f = self.open.pop(kind, None)
        if f and f['seen'] >= BRIEF:
            f['brief'] = f['frames'] < HOLD
            self.faults.append(f)
            if sum(1 for g in self.faults if 'pic' in g and g['kind'] == f['kind'] and g['brief'] == f['brief']) > KEEP:
                f.pop('pic', None)

    def close_all(self):
        for k in list(self.open):
            self.close(k)

    def bad(self):
        return [f for f in self.faults if f['kind'] in FAULTS and not f['brief']]


class Plant(Judge):
    """The same judge over the build's pictures with a fault planted from the first window on: 'frozen' (the sprites stay as they were
    before it) or 'none' (no sprite), until the plotter is next at work."""

    def __init__(self, how):
        Judge.__init__(self, how, keep=False)
        self.how, self.held, self.before = how, False, bytearray(6144)

    def add(self, entry, picture, own=None, lost=False):
        drawn, gone, back, by = entry['marks']
        if drawn and not gone:
            self.held = False
        if lost:
            self.held, self.before = False, bytearray(6144)
        if picture is not None:
            if not self.held and any(m & self.before[i] for i, m in gone.items()):
                self.held = True
            if self.held:
                picture = (picture[0], self.before if self.how == 'frozen' else bytearray(6144))
            else:
                self.before = picture[1]
        Judge.add(self, entry, picture, own, lost)
        if picture is not None and not self.held:
            self.before = bytearray(self.before)          # and what a sprite showed that still stands: a hook may hide it a frame early
            for i, m in self.was.items():
                self.before[i] |= m


# ------------------------------------------------------------------ the run

class Run(hd.Run):
    """hookdiff's lockstep with the original's side played elsewhere (Original).

    A hooked routine counts as one step to its caller's return, for a hook may do all of its work. A window's routine that is
    hooked at its head and then draws, waits for a key and closes would be one step too, and no frame of it seen. So where a site
    goes on in the original's own code after the hook (resume: the first game instruction past it at the same stack depth, reached
    by the build as often as by the original in a first run), the step ends there: `short`, those sites, for a second run."""

    def __init__(self, o, b, own, short=None):
        self.short, self.resume, self.came, self.at = short or {}, {}, collections.Counter(), None
        self.o, self.b = o, b
        self.own_lo, self.own_hi = own
        self.sites = set()
        self.stats = collections.Counter()
        b.game = self.game_b

    def over(self, span, R):
        return hd.left(span[1], R[12]) or (R[24] == self.short.get(span[0], -1) and R[12] == span[1])

    def game_b(self, pc):
        b = self.b
        game = hd.Run.game_b(self, pc)
        if game:
            if self.own(b, pc) and not b.span:
                key = (b.bank() if pc >= 0xC000 and self.own_hi else None, pc)
                self.at = (key, b.R[12]) if key in self.sites else None
            elif self.at and pc == self.resume.get(self.at[0]) and b.R[12] == self.at[1]:
                self.came['build', self.at[0]] += 1
                self.at = None
        return game

    def shorter(self):
        """{site: resume address} of the sites the build leaves where the original goes on, every time."""
        return {k: a for k, a in self.resume.items() if self.came['build', k] and self.came['build', k] >= self.came['original', k] - 1}


def _put_screen(b, scr, o7):
    """A segment starts: the original's screen into the build's own."""
    if b.flat:
        for i, v in enumerate(scr):
            b.poke(0x4000 + i, v)
        return
    b.st['pages'][14 if o7 is not None and o7 & 8 else 10][0:6912] = scr


def check(b, own, rzx, ranges, stop=None, progress=None, snapshots='auto'):
    """The build side (hookdiff.build_side) against the original in each recording. -> result dict. Where more than UNSEEN of the
    frames ended inside hooked routines, a second run with the steps made shorter (Run) judges them."""
    boot = b.save()
    res = _check(b, own, rzx, ranges, stop, progress, snapshots, None)
    n = res['counts']['frames judged'] + res['counts']['frames not judged']
    if res['shorter'] and n < (1 - UNSEEN) * res['frames']:
        b.restore(boot)
        again = _check(b, own, rzx, ranges, stop, progress, snapshots, res['shorter'])
        if len(again['lost']) <= max(len(res['lost']), LOST_MAX * again['frames']):
            return again
    return res


def _check(b, own, rzx, ranges, stop, progress, snapshots, short):
    from . import simrun
    judges = Judge('build'), Plant('frozen'), Plant('none')
    boot = b.save()
    info = {}
    res = {'plots': 0, 'frames': 0, 'segments': 0, 'desync': [], 'unsure': 0, 'layers': collections.Counter(), 'windows': []}

    shorter = {}

    def segment(start, log, run):
        (ram, o7), regs, scr = start
        res['segments'] += 1
        b.restore(boot)
        _put_screen(b, scr, o7)
        run.sync(((ram, o7), regs), regs=True)
        if b.sprites is not None:
            for a in b.sprites.attrs:
                a[3] &= 0x7F                   # the snapshot's figures: sprites come with their first plot
        for j in judges:
            j.new_segment()
        at = [0]

        def feed(upto):
            while at[0] < len(log) and (upto is None or log[at[0]] is not upto):
                step(log[at[0]], None, True)

        def step(e, pic, lost=False):
            own_now = e.pop('own')
            for j in judges:
                j.add(e, pic, own_now, lost)
            at[0] += 1

        def on_frame(e, picture):
            feed(e)
            scr_b, layer, why = picture
            if why:
                res['layers'][why] += 1
            step(e, None if why else (scr_b, cover(layer)))
        run.run_build(log, on_frame=on_frame, info=info)
        feed(None)
        for k in run.sites:
            a = run.shorter().get(k)
            shorter[k] = a if shorter.get(k, a) == a else None

    class Hooks(Original):
        def shown(self):
            Original.shown(self)
            m = self.marks.own
            self.entry['own'] = [(i, v) for i, v in enumerate(m) if v]
            if progress and self.frame % 500 == 0:
                progress(self.frame)

        def finish(self):
            if self.sim is not None:
                res['unsure'] += self.marks.unsure
            Original.finish(self)

    for path in rzx:
        path, first = path if isinstance(path, tuple) else (path, None)      # windowed(): a part, and where it begins
        h = Hooks(lambda o: Run(o, b, own, short), ranges, segment)
        h.base, was = first or 0, [judges[0].c[k] for k in JUDGED]
        n = simrun.play_rzx(path, h, stop=stop, keep_snapshots=snapshots)
        h.finish()
        res['frames'] += n
        res['plots'] += h.plots
        if first is not None:
            res['windows'].append((first, n) + tuple(judges[0].c[k] - w for k, w in zip(JUDGED, was)))
        if h.desync:
            res['desync'].append((os.path.basename(path),) + tuple(h.desync))
    for j in judges:
        j.close_all()
    res.update(shorter={k: a for k, a in shorter.items() if a is not None}, counts=judges[0].c, faults=judges[0].faults, lost=info.get('lost', []),
               frozen=len(judges[1].bad()), none=len([f for f in judges[2].faults if f['kind'] in ('hidden', 'bare') and not f['brief']]))
    res['over'] = {pc: w for pc, w in sorted(judges[0].over_by.items()) if w[0] >= OVER_FRAMES and w[1] >= OVER_PX}
    res['verdict'], res['why'] = verdict(res)
    return res


def spans(pcs, gap=32):
    """Writers' addresses -> [(first, last)], those up to gap bytes apart together."""
    out = []
    for a in sorted(pcs):
        if out and a - out[-1][1] <= gap:
            out[-1][1] = a
        else:
            out.append([a, a])
    return [tuple(x) for x in out]


def not_judged(why, notes, stand=None, released=False):
    """The gate's words where it judged nothing -> (0 answered, or released; 3 open, the line). stand: standcheck's result of the same build."""
    from . import standcheck
    ask, text = standcheck.asks(stand, notes), standcheck.seen(notes)[0]
    if released or not ask:
        return 0, 'Window gate: not judged here (%s): %s' % (why, 'the notes say: %s' % text[:200] if text else 'standcheck judged this build: %s' % standcheck.lines(
            stand)[-1].partition(': ')[2] if stand and not ask else 'released as it is: look at its windows in the next version')
    return 3, 'Window gate: NOT JUDGED (%s): %s' % (why, ask)


def gate(z80, nex, rzx, notes, released=False, stand=None, **kw):
    """The stage's step (see the head) -> (exit code, lines, result or None): 0 passed, or a warning only (released), 1 failed,
    3 not judged. notes: the text of games/<game>.md; stand: standcheck's result of this build."""
    out, bad, res = [], [], None

    def nothing(why):
        code, said = not_judged(why, notes, stand, released)
        return code, out + [said], res
    none = [m for m in map(NONE.match, notes.splitlines()) if m]
    try:
        ranges, named = declared(notes), named_over(notes)
    except ValueError as e:
        ranges, named, bad = None, [], [str(e)]
    if not ranges and not bad:
        if none:
            return nothing('no figure plotters: %s' % none[0].group(1))
        bad.append('the notes name no code that draws the figures: a line "%s 0xA-0xB: <what they are>"' % KEY)
    if not bad and not rzx:
        return nothing('no recording')
    if not bad:
        try:
            res = run_files(z80, nex, rzx, ranges, **kw)
        except Exception as e:                   # noqa: BLE001 - a build the model cannot run is said, never a pass
            return nothing('not run: %s: %s' % (type(e).__name__, e))
        out = lines(res)
        if res['verdict'] == 'FAULT':
            bad.append('the sprites do not do at a window what the original does')
        if not res['plots']:
            bad.append('the plotters named never wrote to the screen: name the code that does, or "%s none: <why>"' % KEY)
        for lo, hi in spans(pc for pc in res['over'] if not any(a <= pc <= b for a, b in named)):
            bad.append('0x%04X-0x%04X draws over figures and lies under the sprites: name it (a figure\'s own plotter: in "%s"; else a line '
                       '"%s 0x%04X-0x%04X: <what it is, how the build shows it>")' % (lo, hi, KEY, OVER, lo, hi))
    if not bad and res['verdict'] != 'PASS':
        return nothing('%s: %s' % (res['verdict'], res['why']))
    said = 'passed%s' % _which(res) if not bad else \
        ('WARNING, released as it is, cure it in the next version: ' if released else 'FAILED: ') + '; '.join(bad)
    return int(bool(bad) and not released), out + ['Window gate: ' + said], res


def _which(res):
    """' (6 of 8 windows judged; not: frame 1200 (40 of 160 frames), ..)': what a pass stands on"""
    ws = res.get('windows')
    lost = ['frame %d (%d of %d frames)' % (a, n, n + x) for a, _, n, x in ws or () if n < (1 - LOST_MAX) * (n + x)]
    return ' (%d of %d windows judged%s)' % (len(ws) - len(lost), len(ws), '; not: ' + ', '.join(lost) if lost else '') if ws else ''


def verdict(res):
    c = res['counts']
    n = c['frames judged'] + c['frames not judged']
    if any(f['kind'] in FAULTS and not f['brief'] for f in res['faults']):
        return 'FAULT', ''
    if not res['plots']:
        return 'NOT REACHED', 'the figure plotters named never wrote to the screen'
    if not n or c['frames not judged'] > (1 - ENOUGH if res.get('windows') else LOST_MAX) * n:
        return 'NOT REACHED', '%d of %d frames not judged' % (c['frames not judged'], n)
    if not c['of them shown by a sprite']:
        return 'NOT REACHED', 'no figure a sprite shows was overwritten in this run: open a window over one'
    if not res['frozen']:
        return 'NOT REACHED', 'the planted left-over sprites were not caught: no window stayed over a figure for %d frames' % HOLD
    return 'PASS', ''


def _by(f):
    return ', '.join('0x%04X' % x if isinstance(x, int) else x for x in f['by']) or 'no store seen'


def lines(res):
    c = res['counts']
    out = ['Window check: %s%s' % (res['verdict'], ': ' + res['why'] if res['why'] else ''),
           '  %d frames in %d segment(s), %d judged, %d not (lockstep lost %d%s), the rest ended inside a hooked routine; '
           '%d plotter stores; figure pixels overwritten in %d frames: %d, %d of them shown by a sprite%s' % (
               res['frames'], res['segments'], c['frames judged'], c['frames not judged'], len(res['lost']),
               ''.join(', %s %d' % kv for kv in res['layers'].items()), res['plots'], c['frames with figure pixels overwritten'],
               c['figure pixels overwritten'], c['of them shown by a sprite'],
               '; %d stores through a figure not judged' % res['unsure'] if res['unsure'] else ''),
           '  planted: sprites frozen at a window caught %d time(s), sprites hidden at a window caught %d time(s)%s' % (
               res['frozen'], res['none'], '' if res['none'] else ' (no window here leaves a part of a figure)')]
    for kind in ('left over', 'hidden', 'bare'):
        brief = [f for f in res['faults'] if f['kind'] == kind and f['brief']]
        fs = [f for f in res['faults'] if f['kind'] == kind and not f['brief']]
        if brief and kind != 'bare':
            f = max(brief, key=lambda f: f['px'])
            out.append('  Brief %s: %d time(s), under %d frames each, no fault; the largest at frame %d, %d frames, %d pixels in %s, by %s' % (
                kind, len(brief), HOLD, f['frame'], f['frames'], f['px'], f['box'], _by(f)))
        if not fs:
            continue
        if kind == 'bare':
            f = max(fs, key=lambda f: f['px'])
            out.append('  Note  bare: %d time(s) figure ink a sprite had shown stood on the ULA screen alone (no fault); the most at frame %d, %d '
                       'pixels in %s' % (len(fs), f['at'], f['px'], f['box']))
            continue
        out.append('  Fault %s: %d time(s)' % (kind, len(fs)))
        for f in sorted(fs, key=lambda f: -f['frames'] * f['px'])[:KEEP]:
            out.append('    frame %d, %d frames: up to %d pixels in %s, over by %s' % (f['frame'], f['frames'], f['px'], f['box'], _by(f))
                       if kind == 'left over' else
                       '    frame %d, %d frames: up to %d pixels in %s' % (f['frame'], f['frames'], f['px'], f['box']))
    for lo, hi in spans(res.get('over', ())):
        ws = [w for pc, w in res['over'].items() if lo <= pc <= hi]
        out.append('  Over a figure: 0x%04X-0x%04X drew %d pixels under a shown sprite in %d frame(s), first at frame %d' % (
            lo, hi, sum(w[1] for w in ws), max(w[0] for w in ws), min(w[2] for w in ws)))
    for d in res['desync']:
        out.append('  the replay of %s lost sync at frame %d (%s): judged up to there' % d)
    return out


def pictures(res, out):
    """One PNG a fault, the longest first: the original | the build with its sprites (cyan), the wrong pixels red | those pixels alone."""
    from . import looksbs as L
    os.makedirs(out, exist_ok=True)
    done = []
    fs = sorted((f for f in res['faults'] if 'pic' in f), key=lambda f: (f['brief'], f['kind'] == 'bare', -f['frames'] * f['px']))
    for n, f in enumerate(fs[:2 * KEEP]):
        o, b, spr, px = f['pic']
        a, p, d = L.ula_picture(o), L.ula_picture(b), bytearray(256 * 192 * 3)
        for i in range(6144):
            m, w = spr[i], px.get(i, 0)
            if m | w:
                x, y = _xy(i)
                for k in range(8):
                    q = (y * 256 + x + k) * 3
                    if (m | w) << k & 0x80:
                        p[q:q + 3] = b'\xff\x30\x30' if w << k & 0x80 else b'\x00\xd0\xd0'
                    if w << k & 0x80:
                        d[q:q + 3] = b'\xff\xff\x00'
        row = bytearray()
        for y in range(192):
            for pic in (a, p, d):
                row += pic[y * 768:(y + 1) * 768]
        name = os.path.join(out, 'window_%02d_%s%s_%d.png' % (n + 1, 'brief_' if f['brief'] else '', f['kind'].replace(' ', '_'), f['at']))
        with open(name, 'wb') as fh:
            fh.write(L.png_bytes(row, 768, 192))
        done.append(name)
    return done


def windowed(rzx, folder):
    """The places where the picture changes most in each recording (standcheck.sample: a window, a wipe, a death, a new level), as recordings of
    their own: each starts from the machine's state there, so a lockstep lost in one is taken up again in the next. -> [(file, first frame)]"""
    from . import rzx as RZ, standcheck
    out = []
    for path in rzx:
        for first, n, _ in standcheck.sample(path):
            out.append((os.path.join(folder, 'window_%02d.rzx' % len(out)), first))
            RZ.cut(path, first, n, out[-1][0])
    return out


def run_files(z80, nex, rzx, ranges, stop=None, progress=None, snapshots='auto', windows=False):
    """windows: round the recording's own windows (windowed; its FIRST frames when there is none) in place of the whole recording or its first `stop` frames"""
    o, b, note = hd.start_sides(z80, nex)
    with tempfile.TemporaryDirectory(prefix='windowcheck_') as t:
        parts = windowed(rzx, t) if windows else []
        res = check(b, hd.own_bytes(o, b), parts or rzx, ranges, stop=FIRST if windows and not parts else stop, progress=progress, snapshots=snapshots)
    res['start'] = note
    return res


CNT, FIG = 0x7000, 0x4884            # the made-up game: a frame counter; the figure's cell (x 32, y 96)
TABLE = 0x7100                       # memory the made-up game never touches: the 'table' build notes there that its sprite is on


def made_up_game(sparks=False):
    """A 48K game: a plotter (0x8800) draws an 8 x 8 figure every frame; at frame 20 a window routine (0x9000) blanks its upper
    half and waits 30 frames; then play goes on. sparks: other code (0x9100) turns two pixels of the figure every frame. -> 64K memory"""
    mem = [0] * 0x10000
    mem[0x5800:0x5B00] = [0x07] * 768
    mem[0xFE00:0xFF01] = [0xFD] * 257
    mem[0xFDFD:0xFDFF] = [0xFB, 0xC9]                                   # IM 2: EI / RET
    w = lambda a: (a & 255, a >> 8)                                     # noqa: E731
    m = hd._Asm(mem)
    m.org(0x8000).emit(0xF3, 0x31, *w(0xF000), 0x3E, 0xFE, 0xED, 0x47, 0xED, 0x5E, 0xFB).label('loop').emit(
        0x76, 0xCD, 'plot', *([0xCD, 0x00, 0x91] if sparks else []), 0x21, *w(CNT), 0x34, 0x7E, 0xFE, 20, 0xCC, 'window', 0x18, ('rel', 'loop'))
    m.org(0x8800).label('plot').emit(0x21, *w(FIG), 0x06, 8).label('p').emit(0x36, 0xFF, 0x24, 0x10, ('rel', 'p'), 0xC9)
    m.org(0x9000).label('window').emit(0x21, *w(FIG), 0x06, 4).label('k').emit(0x36, 0x00, 0x24, 0x10, ('rel', 'k'), 0x06, 30).label(
        'h').emit(0x76, 0x10, ('rel', 'h'), 0xC9)
    m.org(0x9100).emit(0x21, *w(FIG), 0x7E, 0xEE, 0x18, 0x77, 0xC9)
    return m.done()


def made_up_build(mem, window):
    """The figure as sprite 0, none of it on the ULA. window: what the hook there does: 'leave' nothing, 'hide' the sprite,
    'clip' it to the half the original keeps, 'table': the same, when its note in the game's memory, written once, says the sprite is on."""
    b = list(mem)
    b[0x8800:0x8803] = [0xC3, 0x00, 0xA0]
    b[0x9000:0x9003] = [0xC3, 0x80, 0xA0]
    nr = lambda *rv: [x for r, v in rv for x in (0xED, 0x91, r, v)]     # noqa: E731
    full = nr((0x1C, 2), (0x19, 0), (0x19, 255), (0x19, 0), (0x19, 191))
    m = hd._Asm(b)
    m.org(0xA000).emit(0x01, 0x3B, 0x30, 0xAF, 0xED, 0x79, 0x21, 0x00, 0xA1, 0x01, 0x5B, 0x00, 0xED, 0xB3,
                       *nr((0x15, 1), (0x34, 0), (0x35, 64), (0x36, 128), (0x37, 0), (0x38, 0x80)), *full,
                       *([0x3A, CNT & 255, CNT >> 8, 0xB7, 0xC0, 0x3C, 0x32, TABLE & 255, TABLE >> 8] if window == 'table' else []), 0xC9)
    clip = nr((0x1C, 2), (0x19, 0), (0x19, 255), (0x19, 100), (0x19, 191))
    m.org(0xA080).emit(*{'leave': [], 'hide': nr((0x34, 0), (0x38, 0)), 'clip': clip, 'table': [0x3A, TABLE & 255, TABLE >> 8, 0xB7, 0x28, len(clip)] + clip}[window],
                       0x21, FIG & 255, FIG >> 8, 0xC3, 0x03, 0x90)
    for r in range(16):
        b[0xA100 + 16 * r:0xA110 + 16 * r] = [0xFF if r < 8 and c < 8 else 0xE3 for c in range(16)]
    return m.done()


def selfcheck():
    """The check on a made-up game with a window over half a figure, played from a recording: the build that clips the sprite to the
    half the original keeps passes; the one that leaves it all and the one that hides it all fail, each on its own fault; no
    window in the run, or plotters that draw nothing, is no pass; the notes line reads and refuses. -> [problem]"""
    import tempfile
    from unittest import mock
    from skoolkit.snapshot import write_snapshot
    from .machine import Machine
    from .rzx import write_rzx
    bad = []
    mem = made_up_game()
    with tempfile.TemporaryDirectory() as t:
        def record(name, mem):
            z = os.path.join(t, name + '.z80')
            write_snapshot(z, mem[0x4000:], ['PC=32768', 'SP=61440'], ['iff=0'])
            m = Machine(z)
            frames = [(f, list(i)) for f, i in (m.frame() for _ in range(70))]
            with open(z, 'rb') as fh:
                write_rzx(z[:-3] + 'rzx', [(fh.read(), frames)])
            return z[:-3] + 'rzx'
        rec, sparky, ran = record('g', mem), record('s', made_up_game(True)), {}

        def run(window, stop=None, ranges=((0x8800, 0x880F),)):
            o, b = hd.flat_original(mem), hd.flat_build(made_up_build(mem, window))
            return check(b, hd.own_bytes(o, b), [rec], list(ranges), stop=stop)
        for window, want, kind in (('clip', 'PASS', None), ('table', 'PASS', None), ('leave', 'FAULT', 'left over'), ('hide', 'FAULT', 'hidden')):
            r = run(window)
            kinds = {f['kind'] for f in r['faults'] if not f['brief']}
            if r['verdict'] != want or kinds != ({kind} if kind else set()) or r['lost']:
                bad.append('%s at the window: %s %s, lost %s, want %s %s' % (window, r['verdict'], sorted(kinds), r['lost'][:1], want, kind))
            if any(f['px'] != 32 for f in r['faults']):
                bad.append('%s at the window: %s pixels, want the 32 of half the figure' % (window, [f['px'] for f in r['faults']]))
            if not r['frozen'] or not r['none']:
                bad.append('%s at the window: planted faults caught %d and %d time(s)' % (window, r['frozen'], r['none']))
        for name, r in (('no window in the run', run('clip', stop=15)), ('a plotter that never draws', run('leave', ranges=((0x8900, 0x890F),)))):
            if r['verdict'] != 'NOT REACHED':
                bad.append('%s: %s' % (name, r['verdict']))
        def gated(notes, window='clip', sparks=False, **k):
            game, key = made_up_game(sparks), (window, sparks, k.get('stop'), notes[:40])

            def once(z80, nex, rzx, ranges, **kw):
                if key not in ran:
                    o, b = hd.flat_original(game), hd.flat_build(made_up_build(game, window))
                    ran[key] = check(b, hd.own_bytes(o, b), rzx, ranges, **kw)
                return ran[key]
            with mock.patch.object(sys.modules[__name__], 'run_files', once):
                return gate('', '', k.pop('rzx', [sparky if sparks else rec]), notes, **k)[:2]
        line, none = KEY + ' 0x8800-0x880F: the plotter', KEY + ' none: the picture is made in a buffer'
        told = '\n- Windows seen: the shop, frame 1200 (look/stand): its sprites go'
        stood = lambda v: dict(verdict=v, judged=9, frames=9, brief=0, windows=[], why={}, faults=[dict(frame=20, last=50, kind='left over')] * (v == 'FAULT'))      # noqa: E731
        spark = '\n' + OVER + ' 0x9100-0x9108: sparks, hidden by the solid sprite on purpose'
        for name, want, said, r in (
                ('a good build', 0, 'gate: passed', gated(line)), ('a fault', 1, 'gate: FAILED', gated(line, 'leave')),
                ('the same, released', 0, 'WARNING, released', gated(line, 'leave', released=True)),
                ('sparks nobody named', 1, '0x9106-0x9106 draws over', gated(line, sparks=True)),
                ('sparks nobody named, released', 0, '0x9106-0x9106 draws over', gated(line, sparks=True, released=True)),
                ('sparks named', 0, 'gate: passed', gated(line + spark, sparks=True)),
                ('sparks named without a reason', 1, '5 words', gated(line + '\n' + OVER + ' 0x9100-0x9108: sparks')),
                ('no plotters line', 1, 'name no code', gated('x')), ('no plotters, with a reason', 3, 'NOT JUDGED (no figure plotters', gated(none)),
                ('plotters that never draw', 1, 'never wrote', gated(KEY + ' 0x8900-0x890F: not the plotter')),
                ('no window reached', 3, 'NOT JUDGED (NOT REACHED', gated(line, stop=15)), ('no recording', 3, 'NOT JUDGED (no recording', gated(line, rzx=[])),
                ('no window reached, released', 0, 'released as it is', gated(line, stop=15, released=True)),
                ('no window reached, a notes line', 0, 'the notes say: the shop', gated(line + told, stop=15)),
                ('no window reached, an empty notes line', 3, 'Windows seen', gated(line + told[:-30], stop=15)),
                ('no plotters, standcheck judged', 0, 'standcheck judged this build: PASS', gated(none, stand=stood('PASS'))),
                ('no plotters, standcheck could not', 3, 'Windows seen', gated(none, stand=stood('NOT JUDGED'))),
                ('no plotters, standcheck found a fault', 3, 'cure the fault', gated(none, stand=stood('FAULT'))),
                ('a build the model cannot run', 3, 'NOT JUDGED (not run', gated(line, 'no such build'))):
            if r[0] != want or said not in r[1][-1] or ('passed' in r[1][-1]) != (name in ('a good build', 'sparks named')):
                bad.append('gate, %s: %d %s' % (name, r[0], r[1][-1]))
        o, b = hd.flat_original(mem), hd.flat_build(made_up_build(mem, 'leave'))
        r = check(b, hd.own_bytes(o, b), [(rec, 500), (rec, 900)], [(0x8800, 0x880F)])        # two windows: each from its own start, in the recording's frames
        if [w[0] for w in r['windows']] != [500, 900] or sorted({f['frame'] // 100 for f in r['faults']}) != [5, 9] or _which(r) != ' (2 of 2 windows judged)':
            bad.append('two windows of a recording: %s, faults at %s' % (r['windows'], [f['frame'] for f in r['faults']]))
        half = {'windows': [(500, 70, 60, 9), (900, 70, 69, 0)], 'counts': collections.Counter({'frames judged': 99, 'frames not judged': 30, 'of them shown by a sprite': 9}),
                'faults': [], 'plots': 1, 'frozen': 1}
        if verdict(half)[0] != 'PASS' or 'not: frame 500 (60 of 69 frames)' not in _which(half) or verdict(dict(half, windows=[]))[0] != 'NOT REACHED':
            bad.append('windows partly judged: %s%s' % (verdict(half), _which(half)))
    lost = ['- Figure plotters: 0x8800-0x880F: text, 0x9A05-0x9CD8: text', '- Drawn over figures: 0x8800-0x880F: the box drawn over, 0x9000-0x900F: the end text',
            '- Replaced loop: 0xA277-0xA2EC: the hook runs every round; 0xB000-0xB010: this one too',
            '  - Pace loop: 0x924E: 0.99 emulator, 0x9300: 0.90 emulator']
    read = ['- Figure plotters: 0x8800-0x880F, 0x9A05-0x9CD8: both, as at 0x8800', '- Figure plotters: none: 0x88CF draws them into the buffer, 0x98F8 copies',
            "- Build's own bytes: 0x8F1A-0x8F1A: written by 0x8E1E-0x8F00; read by 0x8F01-0x8F19, 0x8F1B-0x8FA6: an operand"]
    if len(half_read('\n'.join(lost))) != len(lost) or half_read('\n'.join(read)):
        bad.append('half read lines: %r / %r' % (half_read('\n'.join(lost)), half_read('\n'.join(read))))
    if declared('x\n- Figure plotters: 0x8800-0x880F, 0x9A05-0x9CD8: both\n') != [(0x8800, 0x880F), (0x9A05, 0x9CD8)] or declared('none') is not None:
        bad.append('the notes line is not read')
    try:
        plotters('0x9000-0x8000')
        bad.append('a range backwards was taken')
    except ValueError:
        pass
    k = Marks()                                  # a window that puts the saved screen back gives the figure back; an XOR takes nothing
    scr = bytearray(6912)
    for i in range(8):
        k.store(i, 0, 0xFF, True, False, 1)
    k.frame(scr)
    for i in range(8):
        k.store(i, 0xFF, 0, False, False, 2)
    if len(k.frame(scr)[1]) != 8:
        bad.append('marks: a wipe took nothing')
    for i in range(8):
        k.store(i, 0, 0xFF, False, False, 3)
        scr[i] = 0xFF
    if len(k.frame(scr)[2]) != 8 or k.own[0] != 0xFF:
        bad.append('marks: the screen put back did not give the figure back')
    k.store(0, 0xFF, 0x0F, False, True, 4)
    if k.gone or not k.unsure:
        bad.append('marks: a store through the figure was taken for a window')
    # a figure went away from byte 40 and the next one is drawn beside it, one byte on (its outline shows at the edge dot), or two bytes on
    for near, lost_, want in ((41, 0x01, 0), (41, 0x81, 1), (42, 0x01, 1), (40 + 256, 0xFF, 0), (40 + 512, 0xFF, 1), (41 + 256, 0x01, 0), (39, 0x80, 0)):
        j, all_on = Judge(), bytearray(b'\xff' * 6144)
        full = bytearray(b'\xff' * 6144 + b'\x07' * 768)
        for n in range(24):
            marks = ({40: 1}, {}, {}, {}) if not n else (set(), {40: lost_}, {}, {40: 0x9000}) if n == 2 else ({near}, {}, {}, {}) if n > 2 else (set(), {}, {}, {})
            j.add({'frame': n, 'scr': full, 'marks': marks}, (full, all_on), [(40, lost_)] if n < 2 else [])
        j.close_all()
        if len(j.bad()) != want:
            bad.append('a figure drawn at byte %d beside dots %02X gone from byte 40: %d fault(s), want %d' % (near, lost_, len(j.bad()), want))
    ink, wiped = bytearray(6912), bytearray(6912)            # a hook that hides the sprite a frame or two before the window is drawn
    ink[6144:] = wiped[6144:] = bytes([7]) * 768
    ink[:8] = b'\xff' * 8
    on, own = bytearray(6144), [(i, 255) for i in range(8)]
    on[:8] = b'\xff' * 8
    for early in range(3):
        for j, want in ((Judge(), 0), (Plant('frozen'), 1)):
            took = ({}, {i: 255 for i in range(8)}, {}, {0: 0x9000})
            for n in range(24 + early):
                e = {'frame': n, 'scr': ink if n < 2 + early else wiped,
                     'marks': ({i: 1 for i in range(8)}, {}, {}, {}) if not n else took if n == 2 + early else ({}, {}, {}, {})}
                j.add(e, (wiped, on if n < 2 else bytearray(6144)), own if n < 2 + early else [])
            j.close_all()
            if j.c['of them shown by a sprite'] != 64 or len(j.bad()) != want:
                bad.append('hidden %d frame(s) before the window: %d pixels shown, %d faults, want 64 and %d' % (
                    early, j.c['of them shown by a sprite'], len(j.bad()), want))
    return bad


def _write(a, res):
    """--out's pictures and --json's file."""
    if a.out:
        for p in pictures(res, a.out):
            print('  picture: %s' % p)
    if a.json:
        with open(a.json, 'w', encoding='utf-8') as fh:
            json.dump({'verdict': res['verdict'], 'why': res['why'], 'counts': dict(res['counts']), 'frozen': res['frozen'], 'none': res['none'],
                       'over': {'0x%04X' % k: v for k, v in res['over'].items()},
                       'faults': [{k: v for k, v in f.items() if k not in ('pic', 'core')} for f in res['faults']]}, fh, indent=1)


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python -m nexclash.windowcheck', description='the window check: sprites at every window as the original')
    ap.add_argument('z80')
    ap.add_argument('nex')
    ap.add_argument('--rzx', action='append', default=[])
    ap.add_argument('--notes', help='the game\'s notes, with a "%s" line' % KEY)
    ap.add_argument('--plotters', help='0xA-0xB[,0xC-0xD]: in place of the notes line')
    ap.add_argument('--stop', type=int, help='frames of each recording (default: all)')
    ap.add_argument('--segments', action='store_true', help='play every snapshot of the recording as its own start')
    ap.add_argument('--gate', action='store_true', help='a stage\'s step: also fail on code that draws over figures and is not named in --notes')
    ap.add_argument('--stand', help='with --gate: standcheck\'s --json file; its result of the same build answers for what is not judged here')
    ap.add_argument('--released', action='store_true', help='with --gate: the build is the released one, faults only warn')
    ap.add_argument('--out', help='pictures of the faults')
    ap.add_argument('--json')
    a = ap.parse_args(argv)
    if a.gate:
        with open(a.notes, encoding='utf-8') as fh:
            notes = fh.read()
        from . import standcheck
        code, said, res = gate(a.z80, a.nex, a.rzx, notes, a.released, a.stand and standcheck.same_build(a.stand, a.nex), stop=a.stop,
                               snapshots=True if a.segments else 'auto', windows=not (a.stop or a.segments), progress=lambda n: print('progress  : frame %d' % n, file=sys.stderr, flush=True))
        print('\n'.join(said))
        if res:
            _write(a, res)
        return code
    if not a.rzx:
        ap.error('--rzx is needed')
    try:
        if a.plotters:
            ranges = plotters(a.plotters)
        elif a.notes:
            with open(a.notes, encoding='utf-8') as fh:
                ranges = declared(fh.read())
        else:
            ranges = None
        if not ranges:
            raise ValueError('name the code that draws the figures: a "%s" line in --notes, or --plotters' % KEY)
        res = run_files(a.z80, a.nex, a.rzx, ranges, stop=a.stop, snapshots=True if a.segments else 'auto',
                        progress=lambda n: print('progress  : frame %d' % n, file=sys.stderr, flush=True))
    except Exception as e:                       # noqa: BLE001 - a build the model cannot run is said, never a pass
        print('Window check: not run: %s: %s' % (type(e).__name__, e))
        return 2
    print('\n'.join(lines(res)))
    _write(a, res)
    return {'PASS': 0, 'FAULT': 1}.get(res['verdict'], 2)


if __name__ == '__main__':
    sys.exit(main())
