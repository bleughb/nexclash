"""What a build's start-up leaves in the Next's own memory, where no comparison of registers and game memory looks. Two faults that every other
check passed:

- a hole in the screen: a Next starts with paper of bright black (screen palette entry 24, attribute 71 for one) in the see-through colour. A
  build that puts anything behind the screen, a picture, sprites or a colour, and leaves that entry as it found it shows it there.
- pictures from the wrong page: the patterns are sent from one mapped 8K page and the list is longer, so the rest comes from the slot above it,
  the game's own memory.

    st = setupcheck.boot(NEX, PC)        nextboot.boot() with the pattern writes noted; faults(st) -> (faults, what is not judged)
    python -m nexclash.setupcheck NEX [NEX ...]        each build's lines; exit 1 on a fault
Judged: the start-up alone; holes() also takes any later machine state (tools/bulkmode.py: at each moment of the look)."""
import sys

# the 8-bit colour the Next gives each of the Spectrum's (bright magenta E7: E3 is see-through), 8 of them normal, 8 bright
ZX = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)      # not-address: colours
SEE = 0xE3                              # NextReg 0x14 at the start
FOUND = ZX + ZX[:8] + (SEE,) + ZX[9:]   # the first 32 entries as the machine leaves them: inks, bright inks, papers, bright papers
BEHIND = {0: (), 1: (), 2: ('Layer 2',), 3: ('sprites',), 4: ('sprites', 'Layer 2'), 5: ('sprites', 'Layer 2')}      # NextReg 0x15 bits 4-2: what lies under the screen
FEW = 16                                # bytes from the next slot that count (LD A,(HL) / INC HL / OUT has HL one ahead)


class Palette:
    """The screen's two palettes from the NEXTREG writes, in order: .written[0 or 1] {entry: 8-bit colour}"""

    def __init__(self, log):
        self.written, control, index, half = ({}, {}), 0, 0, None
        for reg, val in log:
            if reg == 0x43:
                control, half = val, None
            elif reg == 0x40:
                index, half = val, None
            elif reg in (0x41, 0x44):
                if reg == 0x44 and half is None:
                    half = val
                    continue
                if not control & 0x30:                  # not-address: 0 and 4 are the screen's palettes
                    self.written[control >> 6 & 1][index] = val if reg == 0x41 else half
                half = None
                if not control & 0x80:
                    index = (index + 1) & 0xFF


def holes(nr, log, ports=None):
    """-> ([(entry, what shows there)] of the 32 entries the build never wrote and the machine shows wrongly, why it cannot be judged or None)"""
    order, control = nr.get(0x15, 0), nr.get(0x43, 0)
    if nr.get(0x68, 0) & 0x80 or order & 0x80:
        return [], None                                 # the screen is off, or LoRes
    if control & 1:
        return [], 'ULANext colours'
    if order >> 2 & 7 not in BEHIND:
        return [], 'a blended layer order'
    on = {'sprites': order & 1, 'Layer 2': nr.get(0x69, 0) & 0x80 or (ports or {}).get(0x123B, 0) & 2}
    under = [w for w in BEHIND[order >> 2 & 7] if on[w]]
    see, back = nr.get(0x14, SEE), nr.get(0x4A, 0)      # behind everything: black, as NEXLOAD leaves it
    written, out = Palette(log).written[control >> 1 & 1], []
    for e, found in enumerate(FOUND):
        if e in written:
            continue
        colour = ZX[e & 15]
        if found == see and (under or back != colour):
            out.append((e, ' and '.join(under) if under else 'colour %02X' % back))
        elif found != see and found != colour:
            out.append((e, 'colour %02X' % found))
    return out, None


def uses(entry, attrs):
    """The attribute bytes among `attrs` that show a palette entry"""
    c = entry & 15
    return sorted({a for a in attrs if (a >> 3 & 8 | (a >> 3 & 7 if entry & 16 else a & 7)) == c})


def boot(nex, pc, **k):
    """nextboot.boot(), and in st['pattern_runs'] each run of pattern bytes read upwards through HL over the end of an 8K slot:
    [(first address in the slot above, page below, page above, bytes from there)]; st['pattern_dma']: a DMA was started"""
    from . import nextboot
    base, runs = nextboot.NextPorts, []

    class Noted(base):
        def __init__(self, st, nextreg):
            base.__init__(self, st, nextreg)
            self.last, self.over = None, None
            st['pattern_runs'], st['pattern_dma'] = runs, False

        def write_port(self, regs, port, value, *x):
            if port & 0xFF == 0x5B and regs is not None:
                at = regs[6] << 8 | regs[7]
                if self.last is None or at != (self.last + 1) & 0xFFFF:
                    self.over = None
                elif not at & 0x1FFF:
                    mmu = self.st['mmu']
                    self.over = [at, mmu[self.last >> 13], mmu[at >> 13], 0]
                    runs.append(self.over)
                if self.over:
                    self.over[3] += 1
                self.last = at
            elif port & 0xFF in (0x6B, 0x0B):
                self.st['pattern_dma'] = True
            return base.write_port(self, regs, port, value, *x)
    nextboot.NextPorts = Noted
    try:
        return nextboot.boot(nex, pc, **k)
    finally:
        nextboot.NextPorts = base


def spilled(runs):
    """The runs that left the build's own page for one of the game's (a 128K's eight banks, or ROM)"""
    own = lambda page: 16 <= page < 0xFF                # not-address: 8K pages
    return [r for r in runs if r[3] >= FEW and own(r[1]) and not own(r[2])]


def faults(st):
    """-> (faults, not judged): lines"""
    bad, open_ = [], []
    for at, below, above, n in spilled(st.get('pattern_runs', ())):
        bad.append('sprite patterns: the start-up reads on past the end of its page %d at 0x%04X, %d bytes from the game\'s own memory (%s): map the '
                   'next page there too' % (below, at, n, 'ROM' if above == 0xFF else 'page %d' % above))
    if st.get('pattern_dma'):
        open_.append('patterns sent by DMA')
    got, why = holes(st['nr'], st['nrlog'], st.get('ports'))
    if why:
        open_.append('the screen\'s palette: ' + why)
    for e, what in got:
        bad.append('screen palette entry %d (%s%s of colour %d) is not written: the machine leaves it %s, and %s shows there: write all 32 entries '
                   '(attribute %s)' % (e, 'bright ' if e & 8 else '', 'paper' if e & 16 else 'ink', e & 7, 'see-through' if FOUND[e] == st['nr'].get(0x14, SEE)
                                       else 'wrong', what, uses(e, range(128))[-1 if e & 16 else 0]))
    return bad, open_


def of_build(nex):
    """-> (faults, not judged) of a .nex; a start the boot model does not follow is not judged"""
    from . import nextboot
    try:
        return faults(boot(nex, nextboot.start_pc(nex), nexload=True, sysrom=nextboot.system_rom3()[0], after=nextboot._tail_addr(nex)))
    except (ValueError, RuntimeError, KeyError) as e:
        return [], ['the start is not followed (%s)' % str(e)[:80]]


def selfcheck():
    """-> failures"""
    bad = []
    whole = [(0x43, 0), (0x40, 0)] + [(0x41, ZX[e & 15]) for e in range(32)]
    wide = [(0x43, 0), (0x40, 0)] + [(0x44, v) for e in range(32) for v in (ZX[e & 15], 0)]
    sky = [(0x43, 0), (0x40, 5), (0x41, SEE), (0x40, 21), (0x41, SEE)]
    other = [(0x43, 0x40)] + whole[1:]
    for what, nr, log, want in (
            ('nothing behind the screen', {0x15: 1}, [], []), ('sprites behind the screen', {0x15: 0x11}, [], [24]),
            ('sprites behind, but none shown', {0x15: 0x10}, [], []), ('Layer 2 behind the screen', {0x15: 0x09, 0x69: 0x80}, [], [24]),
            ('Layer 2 in front', {0x15: 0x05, 0x69: 0x80}, [], []), ('a colour behind everything', {0x15: 1, 0x4A: 0x16}, sky, [24]),
            ('black behind everything', {0x15: 1, 0x4A: 0}, sky, []), ('another see-through colour', {0x15: 1, 0x14: 0x01}, [], [24]),
            ('black see-through, sprites behind', {0x15: 0x11, 0x14: 0}, [], [0, 8, 16, 24]),
            ('all 32 written', {0x15: 0x11}, whole, []), ('all 32 written in 9 bits', {0x15: 0x11}, wide, []),
            ('the whole of the palette not on show', {0x15: 0x11}, other, [24]), ('the second palette on show', {0x15: 0x11, 0x43: 0x42}, other, []),
            ('the sprites\' palette written', {0x15: 0x11}, [(0x43, 0x20)] + whole[1:], [24]), ('the screen off', {0x15: 0x11, 0x68: 0x80}, [], [])):
        got, why = holes(nr, log)
        if [e for e, _ in got] != want or why:
            bad.append('setupcheck, %s: %s %s, want %s' % (what, got, why, want))
    if not holes({0x15: 0x11, 0x43: 1}, [])[1] or not holes({0x15: 0x19}, [])[1]:
        bad.append('setupcheck: ULANext and the blended orders are not judged')
    if 71 not in uses(24, range(256)) or 7 in uses(24, range(256)) or uses(9, (0x41, 1)) != [0x41]:
        bad.append('setupcheck: which attribute bytes show an entry')
    for what, run, want in (('66 patterns from one mapped page', [0xE000, 40, 1, 256], 1), ('the next page mapped too', [0xE000, 40, 41, 256], 0),
                            ('over the top of memory', [0, 40, 0xFF, 256], 1), ('HL one ahead at the end', [0xE000, 40, 1, 1], 0),
                            ('patterns kept in the game\'s memory', [0xC000, 5, 0, 256], 0)):
        got, _ = faults({'nr': {}, 'nrlog': [], 'pattern_runs': [run]})
        if len(got) != want:
            bad.append('setupcheck, %s: %s' % (what, got))
    return bad + _boot_check()


def _boot_check():
    """A made-up program sends 40 bytes from the last 20 of a page of its own: once with the game's memory above it, once with its next page."""
    from . import nextboot
    base, bad = nextboot.boot, []
    for above, want in ((1, 1), (41, 0)):
        def made(nex, pc, above=above):
            st = {'mmu': [0xFF, 0xFF, 10, 11, 4, 5, 40, above], 'ports': {}, 'p7ffd': 0x20, 'nr': {}, 'nrlog': [], 'sel': 0}
            port = nextboot.NextPorts(st, None)
            for at in range(0xDFEC, 0xDFEC + 40):
                port.write_port([0] * 6 + [at >> 8, at & 0xFF] + [0] * 20, 0x5B, 0)
            return st
        nextboot.boot = made
        try:
            got = spilled(boot('', 0)['pattern_runs'])
        finally:
            nextboot.boot = base
        if len(got) != want or (got and got[0][3] != 20):
            bad.append('setupcheck, the pattern writes noted at a boot: %s with page %d above' % (got, above))
    return bad


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv == ['--selfcheck']:
        bad = selfcheck()
        print('\n'.join(bad) or 'setupcheck: OK')
        return 1 if bad else 0
    if not argv:
        print(__doc__)
        return 2
    failed = 0
    for nex in argv:
        bad, open_ = of_build(nex)
        failed += bool(bad)
        print('%s: %s%s' % (nex, 'FAULT: ' + ' | '.join(bad) if bad else 'OK', '; not judged: ' + ', '.join(open_) if open_ else ''))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
