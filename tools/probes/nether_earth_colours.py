"""Nether Earth B2 probe: the colour each figure shows on the ORIGINAL's screen, and the stretches where something other
than the map copy covers the map window. Replays the recording; at every figure plot the original plotter is run on
all-0 / all-1 buffers (nexclash.nether_earth.figure_truth) and each ink pixel is counted under the attribute of the
screen cell it lands in (the copy puts buffer pixel x, y at screen x + 8, y + 8). Figures write no attribute.
    python tools/probes/nether_earth_colours.py RZX [FRAMES]
Prints per figure type the colour counts (black cells left out; ink pixels show the cell's ink, mask pixels its paper), how many figures span cells of more than one
colour at one moment, the window attributes seen, and the stretches where the window differs from the last copy."""
import collections
import sys

sys.path.insert(0, '.')
from nexclash import nether_earth as N, rzx          # noqa: E402

NAMES = 'black blue red magenta green cyan yellow white'.split()


def scr(x, y):
    return 0x4000 | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3


def name(at):
    return ('bright ' if at & 0x40 else '') + NAMES[at & 7]


def main(path, stop):
    cnt = collections.defaultdict(collections.Counter)
    span = collections.Counter()
    attrs = collections.Counter()
    st = dict(frame=0, buf=None, bad=None, shown=False)
    runs = []

    def on_pc(pc, sim):
        mem = bytes(sim.memory[0:65536])
        R = list(sim.registers)
        if pc == N.COPYJUMP:
            st['buf'] = mem[N.BUF:N.BUF_END]
            st['shown'] = st['shown'] or st.get('figs', 0) > 0
            st['figs'] = 0
            for r in range(1, 21):
                for col in range(1, 21):
                    attrs[mem[0x5800 + r * 32 + col]] += 1
            return
        st['figs'] = st.get('figs', 0) + 1
        t = N.figure_truth(mem, R, pc)
        seen = collections.Counter()
        for i, v in enumerate(t):
            if not v:
                continue
            y, x = divmod(i, N.WIN)
            at = mem[0x5800 + ((y + 8) >> 3) * 32 + ((x + 8) >> 3)]
            if at & 0x3F == 0:
                continue                        # black cell (ink and paper black): shows nothing of the figure
            seen[at & 0x7F] += 1
            c = at & 0x47 if v == 1 else (at >> 3 & 7) | (at & 0x40)
            cnt[N.CLASS_NAMES[N.SITES[pc][2]] + (' ink' if v == 1 else ' mask')][name(c)] += 1
        span[(N.CLASS_NAMES[N.SITES[pc][2]], len(seen))] += 1

    def on_frame_end(sim):
        st['frame'] += 1
        n = st['frame']
        if st['buf'] is None:
            return
        m = sim.memory
        diff = 0
        for y in range(N.WIN):
            a = scr(8, y + 8)
            if bytes(m[a:a + 20]) != st['buf'][y * 20:y * 20 + 20]:
                diff += 1
        if diff:
            if st['bad'] is None:
                st['bad'] = [n, n, diff]
            st['bad'][1] = n
            st['bad'][2] = max(st['bad'][2], diff)
        elif st['bad'] is not None:
            runs.append(st['bad'])
            st['bad'] = None

    frames, err = rzx.trace(path, set(N.SITES), on_pc, stop=stop, on_frame_end=on_frame_end)
    if st['bad'] is not None:
        runs.append(st['bad'])
    print('frames %d %s' % (frames, err or ''))
    for k, c in sorted(cnt.items()):
        tot = sum(c.values()) or 1
        print('%-20s %s' % (k, ', '.join('%s %.1f%%' % (n, 100.0 * v / tot) for n, v in c.most_common(8))))
    print('cells of different colour under one figure:', ', '.join('%s %d: %d' % (k[0], k[1], v) for k, v in sorted(span.items())))
    print('window attributes at the copies:', ', '.join('%02X %d' % kv for kv in attrs.most_common(10)))
    long = [r for r in runs if r[1] - r[0] >= 2]
    print('stretches where the window differs from the last copy (>= 3 frames): %d' % len(long))
    for a, b, d in long[:40]:
        print('  frames %d-%d (%d), up to %d rows' % (a, b, b - a + 1, d))


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else None)
