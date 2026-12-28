"""A start state (or recording) made on a machine the toolkit does not simulate: +2A, +3, Pentagon 128. Can it run as a 128K one?
Only on proof; else it stays refused, with the reason. `prove(kind, data)` is the entry (nexclash/startstate.py calls it).

What differs from the 128K, and what is asked:
- paging    the +2A / +3 have a second paging port (0x1FFD: all-RAM layouts, two more ROMs), which a 128K decodes as 0x7FFD. Asked:
            the state has all-RAM paging off, and no write to 0x1FFD (or to another address a 128K takes for 0x7FFD) is made while
            the game runs. A Pentagon with more than 128K pages by bits 6-7 of 0x7FFD: asked that they are never set.
- ROM       the +2A / +3 48 BASIC ROM is the 128K's except for the ranges PLUS3_ROM. The Pentagon's is the same bytes (its editor ROM
            differs in PENTAGON_ROM0), but code run at 0x3D00-0x3DFF there pages in the TR-DOS disk ROM. Asked: nothing outside the
            common bytes is executed. An IM 2 vector read from a differing byte counts too.
- timing    NOT the same and never claimed: Pentagon frames are 71680 T with no contended memory, +2A / +3 contention differs. The
            label says so; a pace measured on the result is the 128K's, a beam-timed effect may differ.

The proof is a run. With a recording: every frame of it replayed on the 128K model, in sync to the end (a recording holds each port
read and the instruction count of each frame, so code that ran differently loses sync), and the questions above asked all the way.
Without one: the state runs FREE_FRAMES frames with keys pressed, which only shows what those frames reach (the level says so), and code
in memory for the 0x1FFD port or the TR-DOS entries refuses it, reached or not. A state that pages memory and has no recording is
`weak`: a disk game was seen to run 8,227 frames before its first disk call."""
import os
import tempfile

from . import formats as F

PLUS3 = ('+2A', '+3', '+3e')
PENTAGON = ('Pentagon', 'Pentagon 512', 'Pentagon 1024')
# where the +2A / +3 48 BASIC ROM differs from the 128K's (first, last address; compared byte by byte)
PLUS3_ROM = ((0x0013, 0x0014), (0x006D, 0x006D), (0x09A2, 0x09B7), (0x0B53, 0x0B54), (0x134A, 0x134B), (0x1540, 0x1554), (0x1B7E, 0x1B7F),
             (0x1BF5, 0x1BF6), (0x2647, 0x2648), (0x3870, 0x3C96))
# The interrupt handler at 0x0038 calls 0x386E on both: the 128K tests the 128-mode flag and then scans the keyboard, the +2A / +3 scans
# and then tests; with the flag clear that is the same work in as many instructions, and only these addresses of the 128K's are run.
SAME_WORK = frozenset((0x3870, 0x3874, 0x3879, 0x387C, 0x387E))
TRDOS_ROM = ((0x3D00, 0x3DFF),)
PENTAGON_ROM0 = ((0x2785, 0x281A), (0x3BEC, 0x3C1F))                # its 128K editor ROM against the 128K's, the same way
FREE_FRAMES = 3000                              # one minute
KEYS = ('ENTER', 'SPACE', '1', '0', 'K:FIRE', 'S', 'Q', 'A', 'O', 'P', 'K:LEFT', 'K:RIGHT', 'K:UP', 'K:DOWN', 'M', '5')
TIMING = {'+': 'contended memory differs from the 128K\'s', 'P': 'frames are 71680 T-states with no contended memory (128K: 70908, contended)'}


class Watch:
    """The questions above, asked of every port write and every executed ROM address of a run."""

    def __init__(self, family, p7ffd):
        self.plus3, self.p7 = family in PLUS3, p7ffd
        self.differ = PLUS3_ROM if self.plus3 else TRDOS_ROM
        self.why, self.paged = [], False

    def note(self, text):
        if text not in self.why and len(self.why) < 8:
            self.why.append(text)

    def port(self, port, value, pc):
        if port & 0x8002:
            return                                      # not a paging port on any of these machines
        if self.p7 & 0x20 and (not self.plus3 or port & 0xF000 != 0x1000):
            return                                      # locked: the write does nothing
        if self.plus3 and not port & 0x4000:
            self.note('it writes 0x%02X to port 0x%04X (code before 0x%04X): paging a 128K does not have' % (value, port, pc))
        elif not self.plus3 and value & 0xC0:
            self.note('it pages with bits 6-7 of port 0x7FFD (value 0x%02X, code before 0x%04X): more memory than 128K' % (value, pc))
        self.paged, self.p7 = True, value

    def executed(self, pcs):
        """ROM addresses run while self.p7 was the paging."""
        rom = [a for a in pcs if a < 0x4000]
        differ = self.differ
        if rom and not self.p7 & 0x10 and not self.plus3:
            differ = PENTAGON_ROM0
        elif rom and not self.p7 & 0x10:
            self.note('it runs code at 0x%04X in a ROM the 128K does not have there' % min(rom))
        for lo, hi in differ:
            hit = [a for a in rom if lo <= a <= hi and not (self.plus3 and a in SAME_WORK)]
            if hit:
                self.note('it runs ROM code at 0x%04X, %s' % (min(hit), 'where the two ROMs differ' if differ is not TRDOS_ROM else
                                                              'which on the Pentagon is the TR-DOS disk system'))

    def vector(self, regs):
        """The IM 2 vector's own address, when it lies in the ROM (regs: SkoolKit's register list)."""
        a = regs[14] * 256 + 255
        if regs[27] == 2 and a < 0x4000 and self.plus3 and any(lo <= a <= hi for lo, hi in PLUS3_ROM):
            self.note('its IM 2 vector at 0x%04X lies where the two ROMs differ' % a)


def static_problems(m):
    """What the state itself already rules out. m: formats.made_on()."""
    if m['note']:
        return [m['note']]
    if m['machine'] not in PLUS3 + PENTAGON:
        return ['%s: no proof exists for this machine' % m['machine']]
    if m['machine'] in PLUS3 and m['p1ffd'] is not None and m['p1ffd'] & 1:
        return ['all-RAM paging is on (port 0x1FFD = 0x%02X)' % m['p1ffd']]
    if m['machine'] in PLUS3 and m['p7ffd'] & 0x10 and m['p1ffd'] is not None and not m['p1ffd'] & 4:
        return ['its ROM is the +3 editor\'s second half (port 0x1FFD = 0x%02X), not 48 BASIC' % m['p1ffd']]
    if m['p7ffd'] & 0xC0 and m['machine'] in PENTAGON:
        return ['a memory page above 128K is paged in (port 0x7FFD = 0x%02X)' % m['p7ffd']]
    return []


def _replay(path, watch):
    """The recording at `path` (already relabelled) on SkoolKit's 128K model -> (frames run, frames in it, the sync error or '')."""
    from types import SimpleNamespace
    import skoolkit.rzxplay as rp
    from skoolkit import SkoolKitError
    from . import rzx as RZ
    blocks = [b.obj for b in rp.parse_rzx(path)]
    if not RZ.autosave_snapshots(path) == 0:            # an emulator's autosaves: play on from the first state, as simrun does
        first = next(i for i, b in enumerate(blocks) if hasattr(b, 'machine'))
        blocks = [b for i, b in enumerate(blocks) if i <= first or not hasattr(b, 'machine')]
    ctx = rp.RZXContext(None)
    ctx.exec_map = set()
    ctx.total_frames = sum(len(b.frames) for b in blocks if hasattr(b, 'frames'))
    opts = SimpleNamespace(cmio=False, python=False, quiet=True, stop=0, force=False)

    class Tracer(rp.RZXTracer):
        def next_frame(self):
            watch.vector(self.simulator.registers)
            return super().next_frame()

        def write_port(self, registers, port, value, offset):
            if not port & 0x8002:
                watch.executed(ctx.exec_map)            # what ran under the paging that ends here
                ctx.exec_map.clear()
                watch.port(port, value, registers[24])
            return super().write_port(registers, port, value, offset)
    old, rp.RZXTracer = rp.RZXTracer, Tracer
    err = ''
    try:
        for b in blocks:
            rp.process_block(b, opts, 0, ctx)
    except SkoolKitError as e:
        err = str(e)
    finally:
        rp.RZXTracer = old
    watch.executed(ctx.exec_map)
    return ctx.frame_count, ctx.total_frames, err


def unreached(kind, data, plus3):
    """Code in memory for what a 128K lacks, that a free run may not have reached -> [text]. (A recording needs no such search.)"""
    pats = (b'\x01\xfd\x1f',) if plus3 else tuple(op + bytes([lo, 0x3D]) for op in (b'\xcd', b'\xc3', b'\x21', b'\x11', b'\x01')
                                                          for lo in (0x03, 0x13, 0x2F))
    if kind == 'szx':
        pages = {b[2] + 3: F.inflate(b[3:], F.PAGE, '.szx') if b[0] & 1 else b[3:] for i, b in F.szx_blocks(data) if i == 'RAMP'}
    else:
        pages = F.z80_walk(data)['pages']
    for page, ram in sorted(pages.items()):
        for p in pats:
            at = ram.find(p)
            while at >= 0:
                if not (plus3 and page == 8 and _rom_stub(ram, at)):
                    return ['memory holds code for %s (bank %d, offset 0x%04X) and no recording shows it is not used' % (
                        'port 0x1FFD' if plus3 else 'the TR-DOS disk system', page - 3, at)]
                at = ram.find(p, at + 1)
    return []


def _rom_stub(ram, at):
    """The +2A / +3 ROM's own paging routine, left at 0x5B00-0x5BFF (bank 5, offset 0x1B00) of a game that never calls it: there
    LD BC,0x1FFD is followed by LD A,(0x5B67), the ROM's own copy of that port. A call would be a port write, which the run sees."""
    return 0x1B00 <= at < 0x1C00 and ram[at + 3:at + 6] == b'\x3A\x67\x5B'


def _free(path, watch, frames):
    """The relabelled state run with a fixed round of keys -> (frames, frames, '')."""
    from .machine import Machine

    class M(Machine):
        def write_port(self, registers, port, value, offset=0):
            if not port & 0x8002:
                watch.port(port, value, registers[24])
            return super().write_port(registers, port, value, offset)
    m = M(path)
    for f in range(frames):
        k = f // 25
        p7 = watch.p7
        m.cov = set()
        m.frame(frozenset([KEYS[k // 2 % len(KEYS)]]) if k & 1 else frozenset())
        rom = {a for a in m.cov if a < 0x4000}
        if p7 == watch.p7 or not rom:                   # a frame that paged: judged by each paging it had
            watch.executed(rom)
        else:
            now, watch.p7 = watch.p7, p7 & watch.p7
            watch.executed(rom)
            watch.p7 = now
        watch.vector(m.sim.registers)
    return frames, frames, ''


def prove(kind, data, frames=FREE_FRAMES):
    """kind 'rzx' or a snapshot kind, its bytes -> dict(ok, why [reasons], made_on, level, frames, data (relabelled) or None, timing)."""
    if kind == 'rzx':
        states = F.rzx_snapshots(data)
        if not states:
            raise F.FormatError('.rzx: no start state inside')
        ms = [F.made_on(k, d) for k, d, _, _ in states]
        m = next((x for x in ms if not x['modelled']), ms[0])
    else:
        m = F.made_on(kind, data)
        ms = [m]
    r = {'ok': False, 'made_on': m['machine'], 'level': None, 'frames': 0, 'data': None, 'timing': '', 'paged': None, 'weak': False}
    r['why'] = [w for x in ms if not x['modelled'] for w in static_problems(x)][:3]
    if r['why']:
        return r
    r['timing'] = '%s: %s' % (m['machine'], TIMING['P' if m['machine'] in PENTAGON else '+'])
    new = F.relabel_rzx(data) if kind == 'rzx' else F.relabel(kind, data)
    watch = Watch(m['machine'], ms[0]['p7ffd'])
    fd, path = tempfile.mkstemp(suffix='.' + {'slt': 'z80'}.get(kind, kind))
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(new)
        n, total, err = _replay(path, watch) if kind == 'rzx' else _free(path, watch, frames)
    finally:
        os.unlink(path)
    if kind != 'rzx' and not watch.why:
        watch.why += unreached(kind, data, watch.plus3)
    if err:
        watch.why.append('the recording lost sync on the 128K model at frame %d of %d (%s)' % (n, total, err))
    r.update(frames=n, why=watch.why, paged=watch.paged,
             level='recording: %d frames replayed in sync' % n if kind == 'rzx' else 'free run: %d frames with keys, no recording' % n)
    if not watch.why:
        r.update(ok=True, data=new, weak=kind != 'rzx' and watch.paged)
    return r


def selfcheck():
    """Made-up +3 / Pentagon states and a recording: plain code is proved and relabelled; a 0x1FFD write, all-RAM paging, a TR-DOS
    call, bank bits above 128K, a differing ROM byte and a recording that loses sync are each refused for that reason. -> failures"""
    from .rzx import write_rzx
    bad = []
    loop = bytes.fromhex('F3 01FD7F 3E13 ED79 2100C0 34 18FD'.replace(' ', ''))     # DI: page bank 3: INC (HL) for ever
    p1ffd = bytes.fromhex('F3 01FD1F 3E04 ED79 18FE'.replace(' ', ''))
    trdos = bytes.fromhex('F3 0E05 CD133D 18FE'.replace(' ', ''))
    big = bytes.fromhex('F3 01FD7F 3E53 ED79 18FE'.replace(' ', ''))
    rom = bytes.fromhex('F3 CDA509 18FE'.replace(' ', ''))
    stub = bytes.fromhex('01FD1F 3A675B EE04 32675B ED79 C9'.replace(' ', ''))     # the ROM's routine, at 0x5B10
    for where, want in ((0x5B10, None), (0x6000, 'no recording shows')):     # the stub where the ROM leaves it, and elsewhere
        d = F.made_z80(loop, 7, 0x10, 4)
        at = d.index(b'\xff\xff\x08') + 3 + where - 0x4000
        got = unreached('z80', d[:at] + stub + d[at + len(stub):], True)
        if bool(got) is (want is None):
            bad.append('+3 ROM paging stub at 0x%04X: %s' % (where, got))
    cases = [('+3 plain', F.made_z80(loop, 7, 0x10, 4), None), ('Pentagon plain', F.made_z80(loop, 9), None),
             ('+3 1FFD write', F.made_z80(p1ffd, 7, 0x10, 4), '0x1FFD'), ('+3 all-RAM', F.made_z80(loop, 7, 0x10, 5), 'all-RAM'),
             ('+3 differing ROM', F.made_z80(rom, 7, 0x10, 4), 'ROMs differ'), ('Pentagon TR-DOS', F.made_z80(trdos, 9), 'TR-DOS'),
             ('Pentagon TR-DOS not reached', F.made_z80(loop + trdos, 9), 'no recording shows'),
             ('Pentagon 512K', F.made_z80(big, 9), 'more memory'), ('Scorpion', F.made_z80(loop, 10), 'no proof')]
    for k, d, want in cases:
        r = prove('z80', d, 60)
        if r['ok'] is not (want is None) or (want and want not in ' '.join(r['why'])):
            bad.append('%s: %s %s' % (k, r['ok'], r['why']))
        if r['ok'] and not r['weak']:                   # the loop pages bank 3
            bad.append('%s: a paging state without a recording is not weak' % k)
        if r['ok'] and (F.made_on('z80', r['data'])['machine'] != '128K' or 'free run' not in r['level']):
            bad.append('%s: %s' % (k, r['level']))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        p = os.path.join(t, 'a.rzx')
        for k, d, reads, want in (('recording', F.made_z80(loop, 9), [], None), ('recording out of sync', F.made_z80(loop, 9), [1], 'lost sync'),
                                  ('recording 1FFD', F.made_z80(p1ffd, 7, 0x10, 4), [], '0x1FFD')):
            write_rzx(p, [(d, [(1000, reads)] * 50)])
            with open(p, 'rb') as f:
                r = prove('rzx', f.read())
            if r['ok'] is not (want is None) or (want and want not in ' '.join(r['why'])):
                bad.append('%s: %s %s %s' % (k, r['ok'], r['why'], r['level']))
    return bad
