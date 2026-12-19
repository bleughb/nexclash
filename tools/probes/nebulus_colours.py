"""Nebulus B2 probe: the colour each figure shows on the ORIGINAL's screen. Replays the recording; at every stack plot the
game's own plot is run on a zero screen (nexclash.nebulus.truth) and each ink pixel it stores is counted under the colour
its attribute cell shows (ink, bright). Figures write no attribute, so the colour is the cell's.
    python tools/probes/nebulus_colours.py RZX [FRAMES]
Prints per figure type (Pogo; objects) the colour counts, most common first; then the stretches where sprites stay shown
with no tower redraw (frames, and the HALTs the game ran there: the screens that need their own hide)."""
import collections
import sys

sys.path.insert(0, '.')
from nexclash import hwaddr, nebulus as N          # noqa: E402
from nexclash.simrun import play_rzx               # noqa: E402

NAMES = 'black blue red magenta green cyan yellow white'.split()


def main(rzx, stop):
    cnt = collections.defaultdict(collections.Counter)
    st = dict(shown=False, redraw=False, frame=0, run=None, halts=collections.Counter())
    runs = []

    class H:
        def on_frame(h, n):
            st['frame'] = n
            if st['shown'] and not st['redraw']:
                if st['run'] is None:
                    st['run'] = [n, n, collections.Counter()]
                st['run'][1] = n
                st['run'][2].update(st['halts'])
            elif st['run'] is not None:
                if st['run'][1] - st['run'][0] >= 3:            # 1-2 frames: the game's own 3-frame update
                    runs.append(st['run'])
                st['run'] = None
            st['redraw'] = False
            st['halts'] = collections.Counter()

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory

        def get(h, a):
            m = h.mem
            return m.m[a] if hasattr(m, 'm') else m[a]

        def before(h, pc):
            if h.get(pc) == 0x76:
                st['halts'][pc] += 1
            if pc == N.TOWER:
                st['shown'], st['redraw'] = False, True
            if pc not in (N.OBJ, N.POGO):
                return
            st['shown'] = True
            ix = h.R[8] << 8 | h.R[9]
            g = N.group_of(pc, ix, h.get)
            if g is None:
                return
            px = N.truth(h.get, h.R, pc) or ()
            kind = 'pogo' if pc == N.POGO else 'objects'
            for x, y in px:
                at = h.get(hwaddr.SCREEN + 0x1800 + (y >> 3) * 32 + (x >> 3))
                cnt[kind][('bright ' if at & 0x40 else '') + NAMES[at & 7]] += 1
    frames = play_rzx(rzx, H(), stop=stop)
    print('frames %d' % frames)
    for k, c in sorted(cnt.items()):
        tot = sum(c.values()) or 1
        print('%-8s %s' % (k, ', '.join('%s %.1f%%' % (n, 100.0 * v / tot) for n, v in c.most_common(6))))
    print('stretches over 3 frames with sprites shown and no tower redraw: %d' % len(runs))
    for a, b, hl in runs[:40]:
        print('  frames %d-%d (%d) HALTs %s' % (a, b, b - a + 1, ' '.join('%04X:%d' % kv for kv in hl.most_common(4))))


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else None)
