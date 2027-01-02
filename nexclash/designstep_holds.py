"""The second half of the step free: memory that no recorded frame touched is not yet memory nobody uses. Said as "holds".

1. A claimed range with bytes that are not zero at the start of play: "holds" says what they are, {"0x5D20-0x5DAF": "what"}.
2. The code is walked from what ran into what never ran, and every routine some CALL names is looked at (start-up code ran before the
   recording: nothing that ran leads to it). A never-run place that loads a pointer near a claimed range is run on a copy of the memory,
   twice, with other values in every other register and on the stack. A byte of the range written BOTH times is written by the code
   itself: a clear, a copy or a table of the game (LDIR, LDDR, PUSH, or a loop). A routine only a CALL names must also return.
   "holds" names its address for the range.
Either one without its answer: CANNOT SAY. Not seen: code only a jump table or a calculated jump reaches, and for a 128K program any bank but
the one paged in at the start (said)."""
import json
import os

import numpy as np

from . import designsim as sim
from . import loopcheck
from .designfile import spans

WORDS = 3
NEAR = 0x1800                                            # a constant this close to a range may be where the pointer starts
TRIALS, TIME = (0x01, 0x36), 1_200_000                   # the other registers; T-states one run gets
MOST = 400                                               # constants tried
RUNAWAY = 0x9000                                         # more bytes written than any clear or copy of a game's own
STEP = 0x20                                              # how far a constant is moved to see whether the writes hang on it


def unrun(mem, flags):
    """The instructions the code can reach that did not run (flags: a mark for each byte of one that did) -> [address]"""
    seen, todo, out = set(), [a for a in loopcheck._starts(mem, flags) if a >= 0x4000], []
    while todo:
        a = todo.pop()
        if a in seen or a < 0x4000:
            continue
        seen.add(a)
        if not flags[a]:
            out.append(a)
        t, ends, _ = loopcheck.branch(mem, a)
        if t is not None:
            todo.append(t)
        if not ends:
            todo.append((a + loopcheck._length(mem, a)) & 0xFFFF)
    return sorted(out)


def called(mem, flags):
    """The routines a CALL anywhere in the memory names, none of which ran -> [address]"""
    got = {mem[a + 1] | mem[a + 2] << 8 for a in range(0x4000, 0xFFFE) if mem[a] in loopcheck.CALLS}
    return sorted(a for a in got if a >= 0x5B00 and not flags[a])


def loads(mem, a, lo, hi, reach=32):
    """Does the routine at a load such a pointer in its first bytes?"""
    return any(constants(mem, [q], lo, hi) for q in range(a, min(a + reach, 0xFFFC)))


def constants(mem, at, lo, hi):
    """Those of `at` that load a pointer near lo..hi"""
    out = []
    for a in at:
        op, k = mem[a], 1
        if op in (0xDD, 0xFD) and mem[(a + 1) & 0xFFFF] == 0x21:
            k = 2
        elif op not in (0x01, 0x11, 0x21, 0x31):
            continue
        v = mem[(a + k) & 0xFFFF] | mem[(a + k + 1) & 0xFFFF] << 8
        if max(lo - NEAR, 0x4000) <= v <= hi + NEAR:
            out.append(a)
    return out[:MOST]


def _home(mem, claims, sp):
    """Two free bytes outside the claims and the stack, for the loop the tried code comes home to"""
    for a in range(0x5B00, 0x10000, 64):
        if not any(lo - 2 <= a <= hi for lo, hi, _ in claims) and not sp - 256 <= a <= sp + 2:
            return a


def tried(state, at, claims, fill, home, poke=()):
    """One run of the code from `at` on a copy of the memory -> (a mark for each byte it wrote, did it come back to its caller)"""
    m, c, sp = state.copy(), sim.Cov(), state.reg('sp')
    for n in ('a', 'f', 'b', 'c', 'd', 'e', 'h', 'l', 'ixh', 'ixl', 'iyh', 'iyl'):
        m.R[sim.NAMES[n]] = fill
    for a, v in poke:
        m.poke(a, v & 255, v >> 8)
    m.poke(home, 0x18, 0xFE)
    m.poke(sp, *[fill] * min(32, 0x10000 - sp))          # what it pops that it did not push differs too
    m.poke(sp - 2 & 0xFFFF, home & 255, home >> 8)
    m.R[sim.SP], m.R[sim.PC] = sp - 2 & 0xFFFF, at
    try:
        m.runT(TIME, c, home)                            # home again: the code has returned
    except Exception:                                    # noqa: BLE001 - data run as code may do anything
        pass
    return c.wr > 0, m.reg('pc') == home


def written(state, at, claims, back=False):
    """-> [bool array of each claim's bytes the code from `at` writes THROUGH a pointer it loads]: written with other values in the
    registers too, and moved when that constant is moved. back: nothing unless it comes back to its caller."""
    mem, sp = bytes(state.view()), state.reg('sp')
    home = _home(mem, claims, sp)
    none = [np.zeros(hi - lo + 1, bool) for lo, hi, _ in claims]
    (a, home_a), (b, _) = (tried(state, at, claims, fill, home) for fill in TRIALS)
    both = a & b
    if int(a.sum()) > RUNAWAY or back and not home_a:    # it ran away: nothing learned
        return none
    own = np.zeros(len(both), bool)                      # the game's own stack
    for x in range(max(sp - 64, 0x4000), min(sp + 2, 0x10000)):
        own[state.ph(x)] = True
    both &= ~own
    if not any(both[p:p + hi - lo + 1].any() for lo, hi, p in claims):
        return none
    out = none
    for q in range(at, min(at + 32, 0xFFFC)):
        if not any(constants(mem, [q], lo, hi) for lo, hi, _ in claims):
            continue
        k = q + (2 if mem[q] in (0xDD, 0xFD) else 1)
        moved, _ = tried(state, at, claims, TRIALS[0], home, [(k, (mem[k] | mem[k + 1] << 8) + STEP & 0xFFFF)])
        if np.array_equal(moved & ~own, a & ~own):
            continue                                     # the writes do not hang on this constant
        out = [x | both[p:p + hi - lo + 1] & moved[p + STEP:p + STEP + hi - lo + 1] for x, (lo, hi, p) in zip(out, claims)]
    return out


def answers(said, lo, hi):
    """The words of "holds" for a range: every entry whose range lies on it"""
    out = []
    for k, v in said.items():
        a, b, _ = spans(k)
        if a <= hi and b >= lo and len(str(v).split()) >= WORDS:
            out.append(str(v))
    return ' '.join(out)


def named(words, at):
    return '0x%04X' % at in words or '0x%04x' % at in words


def warnings(ranges, mem, flags, runs, sp):
    """Words on what the recordings cannot show. Never a verdict: a CALL or JP in code that ran that names a claimed byte; the system
    variables claimed while the ROM is entered (its interrupt, a call); a range that ends just under the stack."""
    out = []
    named_ = {}
    for a in loopcheck._starts(mem, flags):
        t, _, kind = loopcheck.branch(mem, a)
        if kind and t is not None:
            named_.setdefault(t, a)
    rom = sorted({pc for _, c, _ in runs for pcs in c.rom_entries.values() for pc in pcs})
    low = sp
    wrote = np.any([c.wr > 0 for _, c, _ in runs], axis=0)
    while low > 0x5B00 and any(wrote[runs[0][2].ph(x)] for x in range(low - 8, low)):
        low -= 1
    for g, (lo, hi, _) in ranges:
        into = sorted(t for t in named_ if lo <= t <= hi)
        if into:
            out.append('%s: code that ran jumps or calls into it (0x%04X from 0x%04X)' % (g, into[0], named_[into[0]]))
        if lo <= 0x5CB5 and hi >= 0x5C00 and rom:
            out.append('%s holds ROM system variables and the game enters the ROM (from %s): its interrupt or a ROM call writes there' % (
                g, ', '.join('0x%04X' % p for p in rom[:3])))
        if low < sp and low - 64 <= hi < low:
            out.append('%s ends %d bytes under the lowest stack byte seen (0x%04X): a deeper stack runs into it' % (g, low - hi, low))
    return out


def run(d, claim, runs):
    """claim: the ranges of the step free; runs: [(recording, Cov, state at its start)]. Nothing is said when there is nothing to ask."""
    said = d.conf.data.get('holds') or {}
    ranges = [(g, spans(g)) for g in claim if spans(g)[0] >= 0x4000]
    if not ranges:
        return None
    asked, told = [], []
    for g, (lo, hi, p) in ranges:
        nz = max(int((m.mem[p:p + hi - lo + 1] != 0).sum()) for _, _, m in runs)
        if nz:
            words = answers(said, lo, hi)
            (told if words else asked).append('%s holds %d non-zero bytes at the start%s' % (g, nz, ': ' + words if words else ''))
    state = runs[0][2]
    mem = [int(x) for x in state.view()]
    flags = bytearray(0x10000)
    for _, c, m in runs:
        for a in range(0x4000, 0x10000):
            flags[a] |= int(c.ex[m.ph(a)] > 0)
    claims = [s for _, s in ranges]
    at, named_by_call = unrun(mem, flags), called(mem, flags)
    found = []                                           # [the first constant, [bytes of each claim]]
    reached = set().union(*(constants(mem, at, lo, hi) for lo, hi, _ in claims))
    routines = {a for a in named_by_call if any(loads(mem, a, lo, hi) for lo, hi, _ in claims)}
    for a in sorted(reached | routines)[:MOST]:
        got = written(state, a, claims, a not in reached)
        if any(x.any() for x in got) and not any(all(not (x & ~y).any() for x, y in zip(got, q)) for _, q in found):
            found.append((a, got))
    for a, got in found:
        for (g, (lo, hi, _)), x in zip(ranges, got):
            if x.any():
                where = np.nonzero(x)[0]
                words = answers(said, lo, hi)
                text = 'the code at 0x%04X, which no recorded frame ran, writes 0x%04X-0x%04X of %s' % (a, lo + where[0], lo + where[-1], g)
                (told if named(words, a) else asked).append(text + (': ' + words if named(words, a) else ''))
    bank = ' (128K: only the bank paged in at the start is walked)' if state.is128 else ''
    warn = ['WARNING ' + w for w in warnings(ranges, mem, flags, runs, state.reg('sp'))]
    for line in asked + told + warn:
        d.detail('holds', line)
    told += warn
    if asked:
        return d.say(None, 'holds', '; '.join(asked[:5]) + (' (and %d more, holds.txt)' % (len(asked) - 5) if len(asked) > 5 else '') +
                     ': say in "holds" {"0x....-0x....": what the bytes are, and the address of each such code and why it does no harm}, '
                     'or claim other memory' + ''.join('; ' + w for w in warn[:3]) + bank)
    if told:
        return d.say(True, 'holds', '; '.join(told[:4]) + bank)
    return None


# --- the part of designcheck's self-check ------------------------------------------------------------------------------------------------
PROGRAM = {0x8000: ['XOR A', 'JR NZ,32784', 'JR 32769'],                             # the branch is never taken
           0x8010: ['LD HL,45056', 'LD B,64', 'LD (HL),E', 'INC HL', 'DJNZ 32789', 'RET'],
           0x8040: ['LD HL,45312', 'LD B,16', 'LD (HL),E', 'INC HL', 'DJNZ 32837', 'RET'], 0x8060: ['CALL 32832']}     # a table written from 0xB000 on


def selfcheck(folder, data, play, check):
    """-> failures. play, check: designcheck's. A table written only by code that never ran, over a claim; and bytes nobody named."""
    from skoolkit.z80 import Assembler
    ram, bad = bytearray(49152), []
    for a, lines in PROGRAM.items():
        for op in lines:
            b = Assembler().assemble(op, a)
            ram[a - 0x4000:a - 0x4000 + len(b)] = bytes(b)
            a += len(b)
    ram[0xB100 - 0x4000] = 0
    ram[0xB300 - 0x4000] = 7
    rec = play(folder, 'holds', ram, 4, ['pc=32768', 'sp=65000'])
    path = os.path.join(folder, 'holds.json')
    for what, claim, said, want, words in (
            ('a range no code writes', '0xC000-0xC0FF', None, None, ''),
            ('a table of never-run code over it', '0xB020-0xB02F', None, (None,), 'at 0x8010'),
            ('that code named', '0xB020-0xB02F', 'a table of 0x8010, part two only', (True,), '0xB020'),
            ('a routine nothing that ran leads to', '0xB108-0xB10F', None, (None,), 'at 0x8040'),
            ('bytes that are not zero', '0xB300-0xB30F', None, (None,), '1 non-zero'),
            ('and said', '0xB300-0xB30F', 'a level counter, unused', (True,), 'level counter')):
        q = dict(data, free=[claim], rom_free=[], tail='', holds={claim: said} if said else {})
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(q, f)
        rows = [(ok, text) for s, ok, text in check(path, [rec], 'free', out=os.path.join(folder, 'holds'), tell=lambda s: None)[1] if s == 'holds']
        if (rows and (rows[0][0],)) != (want or []) or rows and words not in rows[0][1]:
            bad.append('designcheck: holds, %s: %s' % (what, rows))
    return bad
