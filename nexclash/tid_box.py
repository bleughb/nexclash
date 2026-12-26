"""A window over Dizzy takes away exactly what it writes (Fantasy World, Magicland, Prince of the Yolkfolk 1.6; one module
for the TID engine's 128K games; code asm/dizzy_box_hooks.asm, assembled into docs/profiles/dizzy_box.json).

NEXCLASH_DIZZY_BOX=1 on top of the game's v1.5 switch: the 1.5 box hooks are not built. They hid all of Dizzy beside a window
(Fantasy World: as soon as the inside met his 32 x 32 sprite square; Magicland and Yolkfolk: whenever what was left of him
was no rectangle, from a model that took the outer rope columns for solid). This one has no clip window and no way to hide
him whole: it cuts the bytes the window stores out of copies of his four patterns, in the four pattern places no frame uses.

The proof never asks the hook's own arithmetic what a window covers: written() runs the ORIGINAL's window code (its two rope
routines and its clear) over three backgrounds and takes the bits it stores. Dizzy's pixels after the hook must be his
pixels before it less exactly those bits; in a recording also his dots still standing on the original's own screen.
"""
import collections
import copy
import json
import os

ENV = 'NEXCLASH_DIZZY_BOX'
FREE = 124                      # pattern places 124-127: the copies (62 and 63, two halves each)
P24, PATS = 24, (22, 23)        # RAM pages: the alt ROM image's copy source (the hook's state), the pattern bank
PROFILE = os.path.join(os.path.dirname(__file__), '..', 'docs', 'profiles', 'dizzy_box.json')
# the original's window: its rope lines, its rope columns, its clear (three routines, called one after the other)
WINDOW = {'fwd': (0xF2F2, 0xF34B, 0xF387), 'ml': (0x92A5, 0x92FE, 0x933A), 'yolk': (0x8FE7, 0x9040, 0x907C)}


def on():
    return os.environ.get(ENV) == '1'


def blob(game, org, prof, num_patterns):
    """The game's hook code for the alt ROM image at org -> (bytes, {note, box, edge, state: addresses})."""
    h = json.load(open(PROFILE))['hooks']
    s = {k.split('.')[1]: int(v, 16) for k, v in h['syms'].items() if k.startswith(game + '.')}
    code = bytes.fromhex(h['box_' + game])
    if s['start'] != org or len(code) != s['finish'] - org:
        raise ValueError('dizzy_box: assembled for 0x%04X, wanted 0x%04X' % (s['start'], org))
    w = lambda a: bytes([a & 255, a >> 8])
    if code[s['frame'] - org:].strip(b'\0') or not code[:s['frame'] - org].count(b'\x3A' + w(prof['box_var'])) or \
            code.count(b'\xC3' + w(prof['box_cont'])) != 1 or WINDOW[game][2] != prof['box']:
        raise ValueError('dizzy_box: not this game\'s addresses')
    if num_patterns > FREE:
        raise ValueError('%d patterns: the window hook needs places %d-127 free' % (num_patterns, FREE))
    return code, s


# ---------------------------------------------------------------------------------------------
# The proof
# ---------------------------------------------------------------------------------------------

def written(mem, regs, game):
    """The original's window code from a state at its clear -> {screen address: the bits it stores}. A bit counts when it
    ends the same over a background of all 0 and of all 1; one that follows the background (none does) is refused."""
    from .verify import _M
    out = {}
    for entry in WINDOW[game]:
        got = []
        for fill in (0x00, 0xFF):
            m = _M(False, [0] * 8192)
            r, mm = list(regs), list(mem)
            sp = (r[12] - 2) & 0xFFFF
            mm[sp] = mm[sp + 1] = 0
            r[12], r[24] = sp, entry
            m.load(mm[:0x4000] + [fill] * 0x1800 + mm[0x5800:], r)
            m.run(0, sp + 2)
            got.append(m.mem[0x4000:0x5800])
        for i, (a, b) in enumerate(zip(*got)):
            if a & ~b:
                raise ValueError('the window code inverts the screen at 0x%04X' % (0x4000 + i))
            if (a ^ b) != 0xFF:
                out[0x4000 + i] = out.get(0x4000 + i, 0) | (~(a ^ b) & 0xFF)
    return out


def machine(patch, areas, floor=0):
    """verify._M whose writes below 0x4000 land, with what the hook uses: MMU slots 0 and 1 (24, the pattern bank's pages, 0xFF
    the ROM views: a write there counts in .romw), the sprite pattern port, NR 0x34-0x39, the lowest SP (from floor up) of the
    build's own code (areas) in .minsp. .p24 = page 24 and behind it the free pattern places, kept from event to event."""
    from . import dizzy_series as DS
    from . import verify as V
    from .sk import rw_simulator
    old = V.Simulator
    V.Simulator = rw_simulator()
    try:
        m = V._M(False, [0] * 8192)
    finally:
        V.Simulator = old
    kinds = bytes(DS.kinds(patch, patch.extra_banks[11])).ljust(16384, b'\0')     # ink / black, as every check here reads it
    R, mem, ed = m.R, m.mem, m.sim.after_ED
    nn0, na0 = ed[0x91], ed[0x92]
    m.cut, m.pat, m.kinds = True, bytearray(kinds), kinds
    m.pages, m.mmu, m.pi, m.romw, m.minsp, m.badpat = {}, [0xFF, 0xFF], 0, 0, 0x10000, 0
    m.clip, m.cidx, m.mmu1 = [0, 255, 0, 191], 0, 0xFF

    def put(p24=None, img=None):
        """The build's memory before an event: the state .p24 of the event before (None: as loaded), the alt ROM view."""
        q = list(p24) if p24 is not None else list(patch.page)
        q += list(kinds[FREE * 128:]) if len(q) == 8192 else []
        m.p24 = q
        m.pat[:] = kinds[:FREE * 128] + bytes(q[8192:])
        m.pages = {P24: q[:8192], PATS[0]: list(kinds[:8192]), PATS[1]: list(kinds[8192:]),
                   (0, 0xFF): list(mem[0:0x2000]), (1, 0xFF): list(img if img is not None else patch.page)}
        m.mmu, m.mmu1, m.romw, m.minsp, m.badpat = [0xFF, 0xFF], 0xFF, 0, 0x10000, 0
        list.__setitem__(mem, slice(0x2000, 0x4000), m.pages[1, 0xFF])

    def slot(n, val):
        key = lambda v: (n, 0xFF) if v == 0xFF else v
        if key(val) not in m.pages:
            raise ValueError('slot %d: page %d is not one the hooks use' % (n, val))
        cur = list(mem[n * 0x2000:n * 0x2000 + 0x2000])
        if m.mmu[n] == P24:
            m.pages[P24] = cur
        elif cur != m.pages[key(m.mmu[n])]:
            m.romw += 1
        list.__setitem__(mem, slice(n * 0x2000, n * 0x2000 + 0x2000), m.pages[key(val)])
        m.mmu[n] = val
        m.mmu1 = m.mmu[1]

    def step(reg, val, old_):
        if reg in (0x50, 0x51):
            t = 20 if old_ is nn0 else 17
            R[15] = (R[15] & 0x80) | ((R[15] + 2) & 0x7F)
            R[25] += t
            R[24] = (R[24] + (4 if old_ is nn0 else 3)) & 0xFFFF
            m.nr[reg] = val
            slot(reg - 0x50, val)
        else:
            old_()

    def nn():
        step(mem[(R[24] + 2) & 0xFFFF], mem[(R[24] + 3) & 0xFFFF], nn0)

    def na():
        step(mem[(R[24] + 2) & 0xFFFF], R[0], na0)
    ed[0x91], ed[0x92] = nn, na
    tr = m.sim.tracer

    class T:
        def read_port(s, regs, port):
            return tr.read_port(regs, port)

        def write_port(s, regs, port, value, *x):
            if port == 0x303B:
                m.pi = (value & 63) << 8 | (value & 0x80)
            elif port & 0xFF == 0x5B:
                m.badpat += m.pi < FREE * 128
                m.pat[m.pi & 0x3FFF] = value
                m.pi += 1
            tr.write_port(regs, port, value, *x)
    m.sim.set_tracer(T())

    def run(ret_pc, ret_sp, limit=3000000):
        ops, n = m.sim.opcodes, 0
        while not (R[24] == ret_pc and R[12] == ret_sp):
            ops[mem[R[24]]]()
            if floor <= R[12] < m.minsp and any(lo <= R[24] < hi for lo, hi in areas):
                m.minsp = R[12]
            n += 1
            if n > limit:
                raise RuntimeError('routine did not return (%d)' % ret_pc)
        for k in (0, 1):
            if m.mmu[k] == 0xFF and list(mem[k * 0x2000:k * 0x2000 + 0x2000]) != m.pages[k, 0xFF]:
                m.romw += 1
        m.p24 = list(m.pages[P24]) + list(m.pat[FREE * 128:])
    m.put, m.run = put, run
    return m


def shown(m):
    """The four sprites' opaque pixels {(x, y): 2 ink / 1 black}, the X and Y mirror bits followed; {} with the layer off."""
    out = {}
    if not m.nr.get(0x15, 0) & 1:
        return out
    for sp in range(4):
        a = m.attrs[sp]
        if not a[3] & 0x80:
            continue
        x, y, xm, ym = a[0] | (a[2] & 1) << 8, a[1], a[2] & 8, a[2] & 4
        p = (a[3] & 0x3F) << 8 | (a[4] & 0x40) << 1
        for yy in range(16):
            for xx in range(16):
                sx, sy = 15 - xx if xm else xx, 15 - yy if ym else yy
                b = m.pat[p + sy * 8 + sx // 2]
                c = b & 15 if sx & 1 else b >> 4
                if c:
                    out[x + xx - 32, y + yy - 32] = c
    return out


def _addr(x, y):
    return 0x4000 | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3


def left(px, cover):
    """The pixels of px on the screen that the bits of cover do not take."""
    return {(x, y): c for (x, y), c in px.items() if 0 <= x < 256 and 0 <= y < 192 and
            not cover.get(_addr(x, y), 0) >> (7 - (x & 7)) & 1}


def judge(before, m, cover, screen=None, bare=None, entry=None):
    """Dizzy after the hook (machine m) against his pixels before it less the bits the original's window wrote. screen, bare:
    the original's screen after its window and the same without Dizzy: every dot by which they differ must still be
    his. entry: the screen as the hook was entered; a pixel of his the window changed after that must be gone too (one that
    already differed is not the window's: water the game draws over him after his plot, say). -> a counter key ('MISMATCH' / 'VISIBLE' fail)."""
    vis = m.nr.get(0x15, 0) & 1
    now = left(shown(m), {})
    want = left(before, cover)
    if m.badpat or m.romw or m.mmu != [0xFF, 0xFF]:
        return 'box MISMATCH (pattern places, ROM view or slots not left alone)'
    if set(now) - set(want):
        return 'box LEAVES SPRITE VISIBLE over the box'
    if now != want:
        return 'box MISMATCH (a part of Dizzy beside the box is gone)'
    if screen is not None and now:
        dots = [(8 * (i & 31) + b, (i >> 8 & 7) | (i >> 2 & 0x38) | (i >> 5 & 0xC0)) for i in range(6144)
                if screen[i] != bare[i] for b in range(8) if (screen[i] ^ bare[i]) >> (7 - b) & 1]
        bit = lambda s, x, y: s[_addr(x, y) - 0x4000] >> (7 - (x & 7)) & 1
        if any(0 <= x < 256 and 0 <= y < 192 and bit(screen, x, y) != (k == 2) and bit(entry, x, y) == (k == 2)
               for (x, y), k in now.items()):
            return 'box LEAVES SPRITE VISIBLE over a dot the window wrote'
        if any(p not in now for p in dots):
            return 'box MISMATCH (a dot of his the original still shows is gone)'
    n = len(left(before, {}))
    if not vis or not n:
        return 'box: sprites already off'
    return 'box keeps all of him' if len(now) == n else 'box takes a part of him' if now else 'box takes all of him'


def cases(patch, states, game, plot, world=lambda snap, regs: [snap], step=1):
    """What the recordings may not reach: every kind of window seen (corner and size), Dizzy plotted at places on and around
    each of its edges (plot(state, x, y, memory) -> the machine after the patched plot), in every world of the game
    (world(snap, regs) -> memories), and then a second window over what the first left. -> Counter (keys ending '!' fail)."""
    c = collections.Counter()
    sites = [(a, new) for a, old, new in patch.sites]
    bv = patch.prof['box_var']
    wins = {}
    for s in states:
        if s[0] == 'box':
            snap = s[2]
            wins.setdefault((snap[bv], snap[bv + 1], len(written(snap, s[3], game))), s)
    wins = list(wins.values())
    plots = [s for s in states if s[0] == 'plot'][:4]

    def box(s, mem, state, attrs, nr15, nr7f):
        m = machine(patch, [])
        m.load(mem, s[3])
        m.put(state)
        for a, new in sites:
            list.__setitem__(m.mem, slice(a, a + len(new)), list(new))
        m.nr.update({0x15: nr15, 0x7F: nr7f, 7: 0})
        m.attrs.update({k: list(v) for k, v in attrs.items()})
        r = s[3]
        m.run(mem[r[12]] | mem[r[12] + 1] << 8, r[12] + 2)
        return m

    def grab(m):
        return m.p24, {k: list(v) for k, v in m.attrs.items()}, m.nr.get(0x15, 0), m.nr.get(0x7F, 0)
    for i, s in enumerate(wins):
        other = wins[(i + 1) % len(wins)]
        for k, mem in enumerate(world(s[2], s[3])):
            cover = written(mem, s[3], game)
            mem2 = world(other[2], other[3])[k]
            cover2 = written(mem2, other[3], game)
            x0 = mem[bv]                                                       # 4 pixel units
            wide = max(a & 31 for a in cover) * 2
            y0, tall = mem[bv + 1] + 32, max(1, len({a & ~31 for a in cover}))
            xs = sorted({max(2, min(56, x)) for x in (x0 - 8, x0 - 5, x0 - 2, x0 + 1, x0 + 9, wide - 6, wide - 3, wide, wide + 1)})
            ys = sorted({max(80, min(184, y)) for y in (y0 - 34, y0 - 25, y0 - 17, y0 - 5, y0 + 9, y0 + tall - 28, y0 + tall - 19,
                                                        y0 + tall - 11, y0 + tall + 1)})
            for j, (x, y) in enumerate([(x, y) for x in xs for y in ys][::step]):
                pm = plot(plots[j % len(plots)], x, y, k)
                was = shown(pm)
                m = box(s, mem, *grab(pm))
                v = judge(was, m, cover)
                c['one window%s, %s%s' % (', world %d' % k if k else '', v, '!' if 'MISM' in v or 'VISI' in v else '')] += 1
                m2 = box(other, mem2, *grab(m))
                both = {a: cover.get(a, 0) | cover2.get(a, 0) for a in set(cover) | set(cover2)}
                v = judge(was, m2, both)
                c['two windows%s, %s%s' % (', world %d' % k if k else '', v, '!' if 'MISM' in v or 'VISI' in v else '')] += 1
    return c


def broken(patch, syms):
    """Three wrong hooks the checks must catch: all of him hidden (the 1.5 fault), one row too many, one row too few."""
    out = {}

    def edit(what, at, new, old=None):
        n = copy.copy(patch)
        p = bytearray(patch.page)
        i = at - 0x2000
        if old is not None and bytes(p[i:i + len(old)]) != old:
            raise ValueError('dizzy_box: %s' % what)
        p[i:i + len(new)] = new
        n.page = bytes(p)
        out[what] = n
    w = lambda a: bytes([a & 255, a >> 8])
    edit('box hook hides all of Dizzy', syms['box'], bytes.fromhex('ED9115003A') + w(patch.prof['box_var']) + b'\xC3' +
         w(patch.prof['box_cont']))
    i = bytes(patch.page).index(b'\x91\xDD\x21', syms['edge'] - 0x2000) + 0x2000 + 5      # SUB C / LD IX,line / CP 8 below the inside
    edit('box hook takes one row too many', i, b'\xFE\x09', b'\xFE\x08')
    edit('box hook takes one row too few', i, b'\xFE\x07', b'\xFE\x08')
    return out


def idle(patch):
    """The hook that does nothing (a replay's negative: Dizzy stays whole over the window)."""
    w = lambda a: bytes([a & 255, a >> 8])
    n = copy.copy(patch)
    p = bytearray(patch.page)
    i = patch.box_syms['box'] - 0x2000
    p[i:i + 6] = b'\x3A' + w(patch.prof['box_var']) + b'\xC3' + w(patch.prof['box_cont'])
    n.page = bytes(p)
    return n


def cases_line(say, patch, states, game, plot, world=lambda snap, regs: [snap]):
    """The report's unit line: cases() on the build and on the three broken hooks -> passed?"""
    v = cases(patch, states, game, plot, world)
    bad = {k: x for k, x in v.items() if k.endswith('!')}
    need = ('keeps all', 'a part', 'takes all')
    ok = not bad and all(any(n in k for k in v) for n in need)
    say('Windows   : %s -> %s' % (', '.join('%s %d' % kv for kv in sorted(v.items())), 'PASS' if ok else 'FAIL'))
    for what, n in broken(patch, patch.box_syms).items():
        b = cases(n, states, game, plot, world, step=5)
        k = sum(x for q, x in b.items() if q.endswith('!'))
        ok = ok and k > 0
        say('Negative  : %s -> %s' % (what, 'DETECTED at %d of %d cases' % (k, sum(b.values())) if k else 'NOT DETECTED!'))
    return ok
