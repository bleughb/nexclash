"""Hooks that read inside a patched site (the build's own JP or CALL stands there), and the instruction decoder that follows them.
Part of the build (z80tonex.convert asks patch_reads_problem): it imports nothing of the toolkit.

    python -m nexclash.patchreads = selfcheck
"""
import glob
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_TWO = frozenset((0x06, 0x0E, 0x16, 0x1E, 0x26, 0x2E, 0x36, 0x3E, 0xC6, 0xCE, 0xD6, 0xDE, 0xE6, 0xEE, 0xF6, 0xFE,
                  0x10, 0x18, 0x20, 0x28, 0x30, 0x38, 0xD3, 0xDB, 0xCB))
_THREE = frozenset((0x01, 0x11, 0x21, 0x31, 0x22, 0x2A, 0x32, 0x3A, 0xC2, 0xC3, 0xC4, 0xCA, 0xCC, 0xCD, 0xD2, 0xD4, 0xDA, 0xDC,
                    0xE2, 0xE4, 0xEA, 0xEC, 0xF2, 0xF4, 0xFA, 0xFC))
_INDEXED = frozenset((0x34, 0x35, 0x46, 0x4E, 0x56, 0x5E, 0x66, 0x6E, 0x70, 0x71, 0x72, 0x73, 0x74, 0x75, 0x77, 0x7E,
                      0x86, 0x8E, 0x96, 0x9E, 0xA6, 0xAE, 0xB6, 0xBE))


def _flow(mem, a):
    """One instruction at a -> (length, falls through, jump or call target or None, addresses it stores at by number)"""
    op, b1, b2, b3 = (mem[(a + i) & 0xFFFF] for i in range(4))
    if op in (0xDD, 0xFD):
        if b1 in (0xDD, 0xFD, 0xED):
            return 1, True, None, ()
        n = 4 if b1 in (0x36, 0xCB) else 3 if b1 in _INDEXED else 1 + (3 if b1 in _THREE else 2 if b1 in _TWO else 1)
        nn = b2 | b3 << 8
        return n, b1 != 0xE9, None, (nn, nn + 1) if b1 == 0x22 else ()
    if op == 0xED:
        nn, long = b2 | b3 << 8, b1 & 0xC7 == 0x43
        return 4 if long else 2, b1 not in (0x45, 0x4D), None, (nn, nn + 1) if long and not b1 & 8 else ()
    nn = b1 | b2 << 8
    n = 3 if op in _THREE else 2 if op in _TWO else 1
    rel = (a + 2 + b1 - 2 * (b1 & 128)) & 0xFFFF
    target = nn if op in (0xC3, 0xCD) or op & 0xC7 in (0xC2, 0xC4) else rel if op in (0x10, 0x18, 0x20, 0x28, 0x30, 0x38) else None
    stores = (nn,) if op == 0x32 else (nn, nn + 1) if op == 0x22 else ()
    return n, op not in (0xC3, 0x18, 0xC9, 0xE9), target, stores


_READS1, _READS2 = (0x3A,), (0x2A,)


def own_patch_reads(p):
    """Hooks of patch p that read a byte of a patched site as data: the operand of an instruction the build replaced with its own JP or CALL
    is then the hook's own address. Followed: the code in the alt ROM page (p.page at 0x2000, within p.altrom) from the targets of those
    JPs and CALLs; reads by a number (LD A,(nn), LD rr,(nn)). Not seen: hooks outside that page, reads through a register pair.
    -> [(hook address, address read, site)]"""
    page, alt = getattr(p, 'page', None), getattr(p, 'altrom', None)
    spans, todo = [], []
    for site in getattr(p, 'sites', None) or ():
        a, new = site[0], site[2] if len(site) > 2 else b''
        if isinstance(new, int):                    # an engine's (address, 'jp' / 'call' / ..., target) form
            new = bytes(({'jp': 0xC3, 'call': 0xCD}[site[1]], new & 255, new >> 8)) if site[1] in ('jp', 'call') else b''
        if len(new) >= 3 and new[0] in (0xC3, 0xCD):
            spans.append((a, a + len(new)))
            todo.append(new[1] | new[2] << 8)
    if not page or len(page) != 0x2000 or not alt or not spans:
        return []
    mem = bytes(0x2000) + bytes(page) + bytes(4)
    lo, hi = max(0x2000, alt[0]), min(0x4000, alt[1])
    seen, out = set(), []
    while todo:
        a = todo.pop()
        if a in seen or not lo <= a < hi:
            continue
        seen.add(a)
        n, falls, target, _ = _flow(mem, a)
        op, b1 = mem[a], mem[a + 1]
        at, size = None, 2
        if op in _READS1 or op in _READS2:
            at, size = b1 | mem[a + 2] << 8, 1 if op in _READS1 else 2
        elif op == 0xED and b1 & 0xCF == 0x4B or op in (0xDD, 0xFD) and b1 == 0x2A:
            at = mem[a + 2] | mem[a + 3] << 8
        if at is not None:
            out += [(a, at, s) for s, e in spans if at < e and at + size > s]
        if target is not None:
            todo.append(target)
        if falls:
            todo.append(a + n)
    return sorted(out)


def patch_reads_problem(p, root=None):
    """-> (refuse, line) or None. Refused for a new engine; one with a marked or verified record is warned (it was built and proven as it
    is: cure it in its next version)."""
    hits = own_patch_reads(p)
    if not hits:
        return None
    engine = type(p).__module__.rsplit('.', 1)[-1]
    from nexclash import alpha
    records = []
    for path in glob.glob(os.path.join(root or ROOT, 'docs', 'records', '*.json')):
        with open(path, encoding='utf-8') as f:
            records.append(json.load(f))
    released = not records or any(r.get('engine') == engine and alpha.released(r) for r in records)     # no records: cannot tell
    return not released, ('a hook reads inside a patched site, where the build has its own JP / CALL: %s (read the bytes from an unpatched '
                          'instruction, or before the patch)' % '; '.join('at 0x%04X: 0x%04X, site 0x%04X' % h for h in hits[:4]))


def patch_reads_check():
    """Planted: a hook that reads the operand of the instruction it replaced is found; a read beside the site, data that looks like one and
    a site that keeps its opcode are not. -> list of failures"""
    class P:
        altrom = (0x3800, 0x3900)

        def __init__(self, code, new=b'\xC3\x00\x38'):
            page = bytearray(0x2000)
            page[0x1800:0x1800 + len(code)] = code
            self.page = bytes(page)
            self.sites = [(0x8000,) + new if isinstance(new, tuple) else (0x8000, b'\x3A\x34\x12', new)]
    bad = []
    for what, p, want in (
            ('the replaced operand read', P(b'\x3A\x01\x80\xC9'), [(0x3800, 0x8001, 0x8000)]),
            ('a pair read over the site\'s start', P(b'\xED\x5B\xFF\x7F\xC9'), [(0x3800, 0x7FFF, 0x8000)]),
            ('through a jump of the hook', P(b'\xC3\x04\x38\x00\x2A\x02\x80\xC9'), [(0x3804, 0x8002, 0x8000)]),
            ('the next instruction', P(b'\x3A\x03\x80\xC9'), []),
            ('data behind the hook', P(b'\xC9\x3A\x01\x80'), []),
            ('a changed operand, no jump', P(b'\x3A\x01\x80\xC9', b'\x3E\x00\x38'), []),
            ('a site given as kind and target', P(b'\x3A\x01\x80\xC9', ('jp', 0x3800)), [(0x3800, 0x8001, 0x8000)])):
        if own_patch_reads(p) != want:
            bad.append('tailplace: patched operand reads, %s: %s' % (what, own_patch_reads(p)))
    got = patch_reads_problem(P(b'\x3A\x01\x80\xC9'))
    if not got or not got[0] or patch_reads_problem(P(b'\xC9')):
        bad.append('tailplace: a new engine\'s hook reading its own JP is not refused: %s' % (got,))
    return bad


if __name__ == '__main__':
    bad = patch_reads_check()
    print('patchreads selfcheck: %s' % ('PASS' if not bad else 'FAIL ' + '; '.join(bad)))
    raise SystemExit(1 if bad else 0)
