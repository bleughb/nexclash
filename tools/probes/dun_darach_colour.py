"""Probe (dun_darach, B2): what colour the ORIGINAL shows each figure in, per displayed frame, over a whole recording.
Figure pixels = buffer bits a figure draw sets (hero 0x9FAF..0x9FE0, street figure CALL at the figure call); at the next
window copy those pixels are on the screen; their colour is the ink of the screen's attribute cell at that moment
(paper where the mask clears; the sprites draw only set pixels). Cells whose ink and paper are both black are ignored.
Usage: python tools/probes/dun_darach_colour.py RZX [FRAMES]"""
import collections
import sys

from nexclash import dun_darach as d
from nexclash.simrun import play_rzx


def main(rzx, stop=None):
    c = collections.Counter()
    per = collections.Counter()          # (class, colour) -> displayed moments
    mixed = collections.Counter()
    st = {'sim': None, 'before': None, 'kind': None, 'pend': {}}

    class H:
        def on_sim(self, sim):
            st['sim'] = sim

        def on_frame(self, n):
            c['frames'] = n
            if n % 2000 == 0:
                print('frame', n, flush=True)

        def before(self, pc):
            m = st['sim'].memory
            if pc in (d.FIG_CALL, d.HERO_DRAW):
                st['before'] = bytes(m[d.BUF:d.BUF_END])
                st['kind'] = 'hero' if pc == d.HERO_DRAW else 'street'
                st['k'] = len(st['pend'])
            elif pc in (d.FIG_CALL + 3, d.HERO_NEXT) and st['before'] is not None:
                b0, px = st['before'], []
                for i in range(d.BUF_END - d.BUF):
                    v = m[d.BUF + i] & ~b0[i]
                    if v:
                        y, x0 = d.TOP + i // d.STRIDE, i % d.STRIDE * 8
                        for k in range(8):
                            if v >> (7 - k) & 1 and x0 + k < 256:
                                px.append((x0 + k, y))
                if px:
                    st['pend'][(st['kind'], st['k'])] = px
                st['before'] = None
            elif pc == d.COP_CALL + 3:
                for (kind, _), px in st['pend'].items():
                    cnt = collections.Counter()
                    for x, y in px:
                        a = m[0x5800 + (y // 8) * 32 + x // 8]
                        if a & 0x3F == 0:
                            continue
                        cnt[(a & 7) | (a >> 3 & 8)] += 1          # ink + bright
                    if not cnt:
                        c[kind + ' all black'] += 1
                        continue
                    top = cnt.most_common(1)[0][0]
                    per[(kind, top)] += 1
                    if len(cnt) > 1:
                        mixed[(kind, tuple(sorted(cnt)))] += 1
                    c[kind + ' moments'] += 1
                st['pend'] = {}

    H.before_pcs = (d.FIG_CALL, d.HERO_DRAW, d.FIG_CALL + 3, d.HERO_NEXT, d.COP_CALL + 3)
    play_rzx(rzx, H(), stop=stop)
    print(dict(c))
    print('colour (ink|bright<<3) per class, displayed moments:', dict(per))
    print('moments spanning cells of different ink:', dict(mixed))


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else None)
