"""Hysteria: per-update picture preparation time and the wait left before its deadline, in stock JNext.

    python tools/probes/hysteria/jnext_prep.py BUILD.nex OUT FRAMES --profile ROUTE.json

Logs `PW F=frame P=prep W=wait` (master cycles) from `present` to `meter_settle`, and from there to the hook
exit. A wait near its floor (about 2,800) means the preparation missed its deadline and the game's timing moved.
OverSpec runs the same code about 1.6 times faster, so check crowded scenes here. Symbols come from the
profile the build was made with (retail: docs/profiles/hysteria_retail.json)."""
import argparse, json, os, re
from pathlib import Path
from nexclash import jnext as J

ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
ap.add_argument('build'); ap.add_argument('out', type=Path); ap.add_argument('frames', type=int)
ap.add_argument('--profile', required=True, help='route profile (start keys; frame holds come from the route wrapper)')
ap.add_argument('--syms', default='docs/profiles/hysteria_retail.json')
a = ap.parse_args()
syms = {k: int(v, 16) for k, v in json.loads(Path(a.syms).read_text())['hooks']['syms'].items()}
prof = J.load_profile(a.profile)
s = J.Script(J.start_frame(a.build))
for v in ('t0', 't1', 'dp', 'dw'):
    s.var(v)
s.start_line(a.build)
s.start_keys(prof)
s.rule('on execute %d do\n  set t0 = CYCLE\nend\n' % syms['present'])
s.rule('on execute %d do\n  set t1 = CYCLE\n  set dp = t1 - t0\nend\n' % syms['meter_settle'])
s.rule('on execute %d do\n  set dw = CYCLE - t1\n  log "PW F=${FRAME} P=${dp} W=${dw}"\nend\n' % syms['finish_out_uc'])
s.exit_at(a.frames)
a.out.mkdir(parents=True, exist_ok=True)
J.launch(a.build, s.text(), str(a.out), a.frames, J.card(), str(a.out / 'home')).wait()
rows = [tuple(map(int, m.groups())) for m in re.finditer(r'PW F=(\d+) P=(-?\d+) W=(-?\d+)', (a.out / 'run.log').read_text())]
low = sorted(rows, key=lambda r: r[2])[:5]
print('%d updates; smallest waits (frame, prep, wait): %s' % (len(rows), ', '.join('%d %d %d' % r for r in low)))
