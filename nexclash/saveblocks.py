"""The blocks a game loads and saves itself in play, read from its code: nothing of a build may stand in one.

A recording that never loads cannot show it: stubs, tables or a hooked byte inside such a block are written over when the player
loads a save made by the original, and the next hook jumps into nothing.

    python -m nexclash.saveblocks SNAPSHOT [BUILD.nex ..] = list the blocks; with builds, what of them stands in one
    python -m nexclash.saveblocks --selfcheck

Judged: a block the game SAVES, of 16 KB at most (a player's save). Other blocks are listed: look at them by hand.

Seen: CALL or JP to the ROM's LD-BYTES / SA-BYTES, and to a tape routine of the game's own (a copy of them), with IX and DE set by
number just before the call, or before the call of the routine around it. Not seen: IX or DE from memory or a register, disk and
Microdrive calls, a save from BASIC. A call whose IX or DE cannot be read is listed: look at it by hand. A block that holds its own
call is the game's loader, not a save of play, and is left out. Code is searched as bytes, so a hit is a suspicion until a save
made by the original has been loaded in the build.
"""
import sys

ROM = {'save': range(0x04C2, 0x04D1), 'load': range(0x0556, 0x056D)}      # the entries a game calls
NEAR = 24          # bytes before a call in which IX and DE are set
BIG = 0x4000       # a longer save is the whole game or a level: no save of play
BODY = 48          # a routine that ends in a ROM jump starts at most this far before it
OWN = 200          # bytes a tape routine of the game's own may run before its byte store
FIRST = 0x5B00     # code below is the screen


def _word(mem, a):
    return mem[a] | mem[a + 1] << 8


def _set_before(mem, a):
    """(IX, DE) as set by number in the NEAR bytes before the call at a; None for one that is not"""
    ix = de = None
    for p in range(a - 3, max(FIRST, a - NEAR) - 1, -1):
        if ix is None and mem[p] == 0xDD and mem[p + 1] == 0x21 and p + 4 <= a:
            ix = _word(mem, p + 2)
        elif de is None and mem[p] == 0x11 and mem[p - 1] != 0xDD:
            de = _word(mem, p + 1)
    return ix, de


def _own_routines(mem):
    """(kind, address of the byte store) of tape routines in RAM: LD (IX+0),L near IN A,(FE); LD L,(IX+0) near OUT (FE),A;
    with a tape loop's RL L, INC IX and DEC DE beside it (a printer of records beside a beeper has not all of them)"""
    out = []
    for a in range(FIRST, 0x10000 - 3):
        if mem[a] != 0xDD or mem[a + 2] != 0:
            continue
        kind, port = {0x75: ('load', (0xDB, 0xFE)), 0x6E: ('save', (0xD3, 0xFE))}.get(mem[a + 1], (None, None))
        if not kind:
            continue
        near = bytes(mem[max(FIRST, a - OWN):min(0xFFFF, a + OWN)])
        if bytes(port) in near and all(q in near for q in (b'\xCB\x15', b'\xDD\x23', b'\x1B')):
            out.append((kind, a))
    return out


def calls(mem):
    """mem: 65536 bytes -> [(call address, 'load' | 'save', start or None, length or None)], by address"""
    flow = {}                                        # target -> the CALLs and JPs that name it
    for a in range(FIRST, 0x10000 - 2):
        if mem[a] in (0xCD, 0xC3, 0xC4, 0xCC, 0xD4, 0xDC):
            flow.setdefault(_word(mem, a + 1), []).append(a)
    found = {}

    def around(a, kind, direct):
        """a: a call into the routine; the routine may start BODY bytes before it when IX or DE are not set before a"""
        ix, de = _set_before(mem, a)
        if ix is not None and de is not None:
            found[a] = (kind, ix, de)
            return
        low, good = max(FIRST, a - BODY), []
        for t in range(low, a + 1):
            for c in flow.get(t, ()):
                q = _set_before(mem, c)
                both = (q[0] if ix is None else ix), (q[1] if de is None else de)
                if not low <= c <= a and None not in both:
                    good.append((c, both))
        for c, q in good:
            found[c] = (kind,) + q
        if not good and direct:
            found.setdefault(a, (kind, ix, de))

    for kind, entries in ROM.items():
        for t in entries:
            for a in flow.get(t, ()):
                around(a, kind, True)
    for kind, store in _own_routines(mem):
        for t in range(max(FIRST, store - OWN), store):
            for a in flow.get(t, ()):
                if not store - OWN <= a <= store + OWN:
                    around(a, kind, False)
    return [(a, kind, ix, de) for a, (kind, ix, de) in sorted(found.items())
            if ix is None or de is None or (ix >= 0x4000 and de >= 1 and ix + de <= 0x10000)]     # else data that looks like a call


def blocks(mem):
    """[(first, last, "load at 0x.... / save at 0x....")] of the calls whose block is known, the screen left out"""
    out = {}
    for a, kind, ix, de in calls(mem):
        if ix is None or de is None or ix + de <= FIRST:
            continue
        out.setdefault((max(ix, FIRST), ix + de - 1), []).append((a, kind))
    return [(lo, hi, ', '.join('%s at 0x%04X' % (k, a) for a, k in v[:3])) for (lo, hi), v in sorted(out.items())
            if not any(lo <= a <= hi for a, _ in v)]


def saved(found):
    """The blocks a player's save holds: saved by the game, BIG bytes at most. A load alone is mostly the game's loader left in memory."""
    return [b for b in found if 'save at' in b[2] and b[1] - b[0] < BIG]


def overlaps(found, ranges):
    """found: saved(blocks()); ranges: [(first, last, what)] -> a line for each range that lies in a block"""
    return ['%s 0x%04X-0x%04X lies in the block 0x%04X-0x%04X the game itself handles (%s)' % (what, lo, hi, a, b, who)
            for lo, hi, what in ranges for a, b, who in found if lo <= b and hi >= a]


def unknown(mem):
    return ['%s at 0x%04X: IX or DE not set by number' % (kind, a) for a, kind, ix, de in calls(mem) if ix is None or de is None]


# --- a snapshot against a build ----------------------------------------------------------------------------------------------------
def view(path):
    """A snapshot -> (65536 bytes as the game sees them, the bank at 0xC000: 0 for a 48K one)"""
    from skoolkit.snapshot import Snapshot
    s = Snapshot.get(path)
    ram, top = bytes(s.ram(-1)), 0
    if len(ram) == 0x20000:
        top = s.out7ffd & 7
        ram = b''.join(ram[b * 0x4000:(b + 1) * 0x4000] for b in (5, 2, top))
    return bytes(0x4000) + ram, top


def nex_banks(path):
    """A .nex -> ({bank: its 16K}, PC)"""
    with open(path, 'rb') as f:
        data = f.read()
    screens = data[10]
    if data[:4] != b'Next' or screens & 0x40:
        raise ValueError('%s: no .nex file this reader knows' % path)
    at = 512 + (512 if screens & 1 and not screens & 0x80 else 0)     # palette of a Layer 2 loading screen
    at += sum(n for bit, n in ((1, 49152), (2, 6912), (4, 12288), (8, 12288), (16, 12288)) if screens & bit)
    out = {}
    for bank in [5, 2, 0, 1, 3, 4] + list(range(6, 112)):
        if data[18 + bank]:
            out[bank] = data[at:at + 0x4000]
            at += 0x4000
    return out, data[14] | data[15] << 8


def changed(mem, top, nex):
    """The runs of bytes a build holds that are not the game's -> [(first, last, "the build's bytes at")]. The screen is left out, and
    the run the .nex starts in: the start-up code has run before anything can be loaded."""
    banks, pc = nex_banks(nex)
    out = []
    for base, bank in ((0x4000, 5), (0x8000, 2), (0xC000, top)):
        have = banks.get(bank)
        if have is None:
            continue
        differs = [a for a in range(max(base, FIRST), base + 0x4000) if have[a - base] != mem[a]]
        runs = []
        for a in differs:
            if runs and a - runs[-1][1] <= 4:
                runs[-1][1] = a
            else:
                runs.append([a, a])
        out += [(a, b, "the build's bytes at") for a, b in runs if not a <= pc <= b]
    return out


def check(snapshot, *nexes):
    """-> (lines of faults, lines of blocks and of calls that cannot be read)"""
    mem, top = view(snapshot)
    every = blocks(mem)
    found = saved(every)
    said = ['0x%04X-0x%04X: %s' % b for b in found]
    said += ['not judged, by hand: 0x%04X-0x%04X: %s' % b for b in every if b not in found] + unknown(mem)
    faults = [line for nex in nexes if found for line in overlaps(found, changed(mem, top, nex))]
    return list(dict.fromkeys(faults)), said


def selfcheck():
    """Planted: the ROM called direct, through a routine of the game's own and by a copied loader; a build inside and beside the block"""
    def mem(*pieces):
        m = bytearray(0x10000)
        for a, code in pieces:
            m[a:a + len(code)] = bytes(code)
        return m
    ix, de, rom = [0xDD, 0x21, 0x00, 0x5B], [0x11, 0x50, 0x19], [0xCD, 0x56, 0x05]
    bad = []
    for what, m, want in (
            ('the ROM called', mem((0x8000, ix + de + [0x3E, 0xFF] + rom)), [(0x8009, 'load', 0x5B00, 0x1950)]),
            ('a routine of its own that jumps into the ROM', mem((0x8000, ix + de + [0xCD, 0x00, 0x90]), (0x9000, [0x37, 0x3E, 0xFF, 0xC3, 0xC2, 0x04])),
             [(0x8007, 'save', 0x5B00, 0x1950)]),
            ('a copied loader', mem((0x8000, ix + de + [0xCD, 0x00, 0x90]), (0x9000, [0xDB, 0xFE, 0xCB, 0x15, 0xDD, 0x75, 0x00, 0xDD, 0x23, 0x1B])),
             [(0x8007, 'load', 0x5B00, 0x1950)]),
            ('a printer beside a beeper', mem((0x8000, ix + de + [0xCD, 0x00, 0x90]), (0x9000, [0xD3, 0xFE, 0x00, 0xDD, 0x6E, 0x00, 0xDD, 0x23])), []),
            ('IX from memory', mem((0x8000, [0xDD, 0x2A, 0x00, 0x70] + de + rom)), [(0x8007, 'load', None, 0x1950)]),
            ('no tape call', mem((0x8000, ix + de + [0xCD, 0x00, 0x90])), []),
            ('data that looks like one', mem((0x8000, [0xDD, 0x21, 0x01, 0x00] + de + rom)), [])):
        got = calls(m)
        if got != want:
            bad.append('saveblocks, %s: %s' % (what, got))
    if saved(blocks(mem((0x8000, ix + de + rom)))):
        bad.append('saveblocks: a block that is only loaded is judged')
    found = saved(blocks(mem((0x8000, ix + de + rom), (0x8100, ix + de + [0xCD, 0xC2, 0x04]))))
    if not overlaps(found, [(0x5F00, 0x60DF, 'free')]) or overlaps(found, [(0x8000, 0x8100, 'free'), (0x7450, 0x7460, 'free')]):
        bad.append('saveblocks: a range inside the block is not faulted, or one beside it is')
    for what, code in (('a screen load', [0xDD, 0x21, 0x00, 0x40, 0x11, 0x00, 0x1B] + rom),
                       ('a copy of the whole game', [0xDD, 0x21, 0x00, 0x60, 0x11, 0x00, 0x90, 0xCD, 0xC2, 0x04])):
        if blocks(mem((0x8000, code))):
            bad.append('saveblocks: %s is counted as a block of play' % what)
    return bad


def main(argv):
    if argv == ['--selfcheck']:
        bad = selfcheck()
        print('saveblocks selfcheck: %s' % ('; '.join(bad) or 'ok'))
        return 1 if bad else 0
    if not argv:
        print(__doc__)
        return 2
    faults, said = check(*argv)
    print('\n'.join(said or ['no tape call found']))
    for f in faults:
        print('FAULT ' + f)
    return 1 if faults else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
