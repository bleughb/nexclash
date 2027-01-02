"""Design check step "tape": where the game itself loads in play (a later level, a new game, a player's save). Those loads have to be served, and
they write over hooks that stand in their way: a design that says nothing of them ends at the end of level 1.

Found in the memory of every recording, as it starts and as it ends (where an earlier step replayed it whole): calls of the ROM's loader and of a tape routine of the game's own (nexclash/saveblocks.py), and
code that reads the tape's edges itself (IN A,(FE) and a test of bit 5 or 6). Spots within GAP bytes are one loader. Two lots:
  reached    the flow of the code the recordings ran leads there: the game can load. Without an answer: FAULT
  in memory  nothing seen leads there; a loader that wrote over itself or brought BIG bytes or more is the one that started the game and is only
             listed, for another: CANNOT SAY without an answer
The design answers by the address (or a range over it):
    "tape": {"0x8100": "levels 2 to 5: each block from the .nex, hooks put back at 0x8130", "0xF000": "the game's first loader, nobody calls it"}

Not seen: a disk or Microdrive, a loader no recording has in memory yet, which block a load asks for, whether the answer is right.
"""
import re

from . import saveblocks
from .designfile import num
from .designsim import openstart
from .designstep_hooks import Program, cpu, name

GAP, BIG = 0x100, 0x4000
EDGE = re.compile(rb'\xDB\xFE[\x1F\xD0\xC8\xA8\xA9\x00]{0,4}\xE6[\x20\x40]', re.S)


def spots(mem, is128):
    """mem: the physical memory -> {physical address: (first address loaded or None, length or None, words)}"""
    low, out = bytes(0x4000) + bytes(mem[5 * 0x4000:6 * 0x4000]) + bytes(mem[2 * 0x4000:3 * 0x4000]), {}
    for bank in (0, 1, 3, 4, 6, 7) if is128 else (0,):
        view = low + bytes(mem[bank * 0x4000:(bank + 1) * 0x4000])

        def phys(a, bank=bank):
            return (5 if a < 0x8000 else 2 if a < 0xC000 else bank) * 0x4000 + (a & 0x3FFF)
        for m in EDGE.finditer(view, saveblocks.FIRST):
            out.setdefault(phys(m.start()), (None, None, 'reads the tape itself'))
        for a, kind, ix, de in saveblocks.calls(view):
            if kind == 'load':
                out[phys(a)] = ix, de, 'a load' + (' of %d bytes to 0x%04X' % (de, ix) if None not in (ix, de) else '')
    return out


def loaders(found):
    """{physical: ..} -> [[physical, ..]]: spots close together in one bank are one loader"""
    out = []
    for p in sorted(found):
        if out and p - out[-1][-1] < GAP and p >> 14 == out[-1][-1] >> 14:
            out[-1].append(p)
        else:
            out.append([p])
    return out


def first(group, found):
    """Did this loader bring the game in? It wrote over itself, or loaded BIG bytes or more."""
    return any(ix is not None and de is not None and (de >= BIG or ix <= cpu(p) < ix + de) for p in group for ix, de, _ in [found[p]])


def judge(found, reached, said):
    """said: the design's "tape" -> [(FAULT False / CANNOT SAY None / OK True, words)], a row for each loader"""
    spans = []
    for k, v in said.items():
        a, _, b = str(k).rpartition(':')[2].partition('-')
        spans.append((int(num(a)), int(num(b or a)), len(str(v).split()) > 2))
    out = []
    for g in loaders(found):
        live = [p for p in g if p in reached]
        told = any(ok and lo <= cpu(g[-1]) and hi >= cpu(g[0]) for lo, hi, ok in spans)
        text = '%s (%s)' % (name((live or g)[0]), found[(live or g)[0]][2])
        out.append((True if told or not live and first(g, found) else False if live else None,
                    text + (': answered' if told else ': the game can load here' if live else ': it brought the game in' if first(g, found) else ': nothing seen leads here')))
    return out


def run(d, plant):
    if not d.recs:
        return d.say(None, 'tape', 'no recording')
    prog, found = Program(d), {}
    for r in d.recs:
        for m in [openstart(r)] + ([d._cover[r][1]] if r in d._cover else []):
            found.update(spots(m.mem, m.is128))
    if plant:                                            # a loader where code ran, and no word about it
        p = max(prog.ran)
        ok = [v for v, _ in judge({p: (None, None, 'a load')}, prog.starts, {})] == [False]
        return d.say(ok, 'tape', 'planted fault %s: a load at %s the design does not name' % ('CAUGHT' if ok else 'MISSED', name(p)))
    rows = judge(found, prog.starts, d.conf.data.get('tape') or {})
    for ok, text in rows:
        d.detail('tape', text)
    bad, unsure = ([t for ok, t in rows if ok is q] for q in (False, None))
    if bad or unsure:
        return d.say(False if bad else None, 'tape', '%s; say in "tape" what each loads, when, how the build serves it and what puts the hooks back' % '; '.join((bad + unsure)[:6]))
    return d.say(True, 'tape', '%d tape loader(s) in memory, each answered or the one that brought the game in' % len(rows) if rows else 'no tape loader in memory')


def selfcheck():
    """A made-up memory: a load the code leads to, one nothing leads to, the game's first loader, a loop of the game's own -> [problem]"""
    bad, mem = [], bytearray(0x20000)

    def put(a, text, bank=2):
        b = bytes.fromhex(text.replace(' ', ''))
        mem[bank * 0x4000 + (a & 0x3FFF):bank * 0x4000 + (a & 0x3FFF) + len(b)] = b
    put(0x8100, 'DD21 00A0 11 0010 37 CD 5605')           # 4096 bytes to 0xA000
    put(0x9000, 'DD21 0060 11 0090 37 CD 5605')           # 36864 to 0x6000: it holds its own call
    put(0xC200, 'DBFE 1F D0 A9 E620 28F4', 4)
    found = spots(mem, True)
    want = {0x8108: 'a load of 4096 bytes to 0xA000', 0x9008: 'a load of 36864 bytes to 0x6000', 4 * 0x4000 + 0x200: 'reads the tape itself'}
    if {p: q[2] for p, q in found.items()} != want:
        bad.append('tape: the loads of a made-up memory: %s' % found)
    for reached, said, verdicts in (({0x8108}, {}, [False, True, None]), (set(), {}, [None, True, None]), ({0x8108}, {'0x8108': 'level two, from the .nex'}, [True, True, None]),
                                    ({0x8108}, {'0x8100-0x81FF': 'level two, from the .nex', 'bank4:0xC200': 'nobody calls it here'}, [True, True, True]),
                                    ({0x8108}, {'0x8108': 'yes'}, [False, True, None])):
        got = [ok for ok, _ in judge(found, reached, said)]
        if got != verdicts:
            bad.append('tape: reached %s, answered %s: %s' % (sorted(reached), said, got))
    return bad
