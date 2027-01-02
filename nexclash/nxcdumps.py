"""One patch for several dumps of a game: what differs between the dumps is stored in the patch. GPL-3.0-or-later.

  python -m nexclash.nxcdumps PATCH.nxc KNOWN DUMP [DUMP ...] -o OUT.nxc [--tool NXC_REPO/tools/nxc.py]

KNOWN is a game file the patch accepts already. Two snapshots of one game differ in variables, the stack and the screen; the build
keeps the bytes of the snapshot it was made from, so `nxc.py add-dump` refuses the other one. Here the patch gets those bytes too,
as changes of its own (SIT1), and the other snapshot then gives the same build, byte for byte. A tape is taken by its own table, a
block its loader scrambles through the map that is found for it.
The limits are the patch format's and are not raised: at most nxc.RESIDUAL_MAX (8,192) bytes for the snapshots together, as for one
tape, and a table of changes of at most nxc.SITE_TABLE_MAX. A dump over them is refused, with its count. A .sna is refused:
the loader on the Next does not read one. Every dump accepted is applied and compared before the patch is written.
"""
import collections
import os
import random
import struct
import sys
import tempfile

SITE_HEAD = 5                                       # not-address: bytes before a run in the table of changes
NO_SNA = 'the loader on the Next does not read a .sna: save the game as a .z80'


def sites_of(nxc, st, bl):
    """{(bank, offset): byte} the patch writes over the player's own copy"""
    data = dict((t, d) for t, d in bl).get(b'SIT1')
    out = {}
    if data:
        raw = nxc.unzx0(st.block(b'SIT1')(data), nxc.SITE_TABLE_MAX)
        at = 2
        for _ in range(struct.unpack_from('<H', raw)[0]):
            bank, offset, n = struct.unpack_from('<BHH', raw, at)
            at += SITE_HEAD
            out.update({(bank, offset + k): raw[at + k] for k in range(n)})
            at += n
    return out


def site_table(nxc, sites):
    """The table of changes for {(bank, offset): byte}"""
    runs = []
    for bank, offset in sorted(sites):
        if runs and runs[-1][0] == bank and runs[-1][1] + len(runs[-1][2]) == offset:
            runs[-1][2].append(sites[(bank, offset)])
        else:
            runs.append((bank, offset, bytearray([sites[(bank, offset)]])))
    return struct.pack('<H', len(runs)) + b''.join(struct.pack('<BHH', b, o, len(v)) + bytes(v) for b, o, v in runs)


def with_sites(nxc, patch, known, sites):
    """The patch with this table of changes, under its own key"""
    st, bl = nxc.check_key(patch, known)[:2]
    bl = [[t, st.block(b'SIT1')(nxc.zx0(site_table(nxc, sites))) if t == b'SIT1' else d] for t, d in bl]
    return nxc.seal(patch[:nxc.CHECK_AT], bl, st)


def same_xor(nxc, tape, kind, want):
    """{block: its map} where a loader XORs each block with one number (its page, say): the differences of neighbours do not change"""
    step = lambda b: bytes(x ^ y for x, y in zip(b, b[1:]))
    line, places, out = step(want), {}, {}
    for p in range(len(line) - 15):
        if len(set(line[p:p + 16])) >= 8:
            places.setdefault(line[p:p + 16], p)
    for i, (at, n) in enumerate(nxc.tape_blocks(tape, kind)[:nxc.TAPE_BLOCKS_MAX]):
        data = tape[at:at + n]
        found, d = collections.Counter(), step(data)
        for o in range(len(d) - 15):
            p = places.get(d[o:o + 16])
            if p is not None:
                found[data[o] ^ want[p]] += 1
        if found:
            key, hits = found.most_common(1)[0]
            if key and hits >= 16:
                out[i] = ((nxc.MAP_XOR, key),)
    return out


def tape_maps(nxc, tape, kind, start, name):
    """The byte maps with which a tape holds most of the start, or None: none needed, none found"""
    if isinstance(tape, nxc.FileSet) or nxc.kind_of_name(name) != nxc.KIND_Z80:
        return None
    header, banks = nxc.start_header(start), nxc.snapshot_of(start, nxc.KIND_Z80).banks
    left = lambda maps: nxc.build_tape_table(tape, kind, header, banks, maps=maps)[1]['residual']
    best = left(None), None
    if best[0] > 1024:                              # not-address: bytes not on the tape
        want = b''.join(banks[b] for b in nxc.machine_banks(header[34] == 3))
        for find in (lambda: nxc.find_tape_maps(tape, kind, start), lambda: same_xor(nxc, tape, kind, want)):
            maps = find()
            if maps and left(maps) < best[0]:
                best = left(maps), maps
    return best[1]


def differing(nxc, patch, known, known_kind, dumps, build=None):
    """{name: {(bank, offset): the build's byte}} where each snapshot differs from the known one, in the banks the build has"""
    want = nxc.nex_banks(build or nxc.apply(patch, game=known))
    base = nxc.snapshot_of(known, known_kind).banks
    empty, out = bytes(nxc.BANK), {}
    for name, data in dumps:
        banks = nxc.snapshot_of(data, nxc.kind_of_name(name)).banks
        out[name] = {(b, i): want[b][i] for b in base if b in want and banks.get(b, empty) != base[b]
                     for i, (x, y) in enumerate(zip(banks.get(b, empty), base[b])) if x != y}
    return out


def carry(nxc, patch, known, known_name, dumps, used=0):
    """The patch with the bytes in which these snapshots [(name, bytes)] differ from the known one (used: carried already). -> (patch, [(name, bytes that
    differ)] taken, [(name, why not)], how many bytes the patch carries for them)"""
    build = nxc.apply(patch, game=known)
    st, bl = nxc.check_key(patch, known)[:2]
    have, extra, taken, refused = sites_of(nxc, st, bl), {}, [], []
    off = differing(nxc, patch, known, nxc.kind_of_name(known_name), dumps, build)
    for name in sorted(off, key=lambda n: len(off[n])):
        more = {**extra, **{k: v for k, v in off[name].items() if k not in have}}
        size = len(site_table(nxc, {**more, **have}))
        if used + len(more) > nxc.RESIDUAL_MAX:
            refused.append((name, 'it differs in %d bytes the build keeps; with the dumps before it that makes %d, and a patch carries at most %d' % (
                len(off[name]), used + len(more), nxc.RESIDUAL_MAX)))
        elif size > nxc.SITE_TABLE_MAX:
            refused.append((name, 'with its %d bytes the table of changes has %d bytes, the most is %d' % (len(off[name]), size, nxc.SITE_TABLE_MAX)))
        else:
            extra = more
            taken.append((name, len(off[name])))
    if extra:
        patch = with_sites(nxc, patch, known, {**extra, **have})
        if nxc.apply(patch, game=known) != build:
            raise nxc.Wrong('the carried bytes change the build')
    return patch, taken, refused, len(extra)


def accept(nxc, patch, known, known_name, dumps, sna=False, used=0):
    """The patch accepting these dumps [(name, bytes)] too. -> (patch, report): report['accepted'] = names, ['refused'] = [(name, why)],
    ['carried'] = bytes carried for the snapshots. Each dump accepted gives the same build as the known one (add_target compares)."""
    report = dict(accepted=[], refused=[], carried=0, differ={})
    snaps = []
    for name, data in dumps:
        kind = nxc.kind_of_name(name)
        if kind == nxc.KIND_SNA and not sna:
            report['refused'].append((name, NO_SNA))
        elif kind in nxc.SNAPSHOT_KINDS:
            snaps.append((name, data))
    if snaps:
        patch, near, far, report['carried'] = carry(nxc, patch, known, known_name, snaps, used)
        report['refused'] += far
        report['differ'] = dict(near)
    out = {n for n, _ in report['refused']}
    for name, data in dumps:
        if name in out:
            continue
        kind = nxc.kind_of_name(name)
        try:
            maps = tape_maps(nxc, data, kind, known, known_name) if kind in nxc.TAPE_KINDS else None
            patch = nxc.add_target(patch, known, data, kind, dict(file=name), None, maps)
            report['accepted'].append(name)
        except nxc.Wrong as e:
            why = str(e)
            report['refused'].append((name, why + ' (a patch carries at most %d)' % nxc.RESIDUAL_MAX if 'not on that tape' in why else why))
    return patch, report


def packager(path=None):
    """The nxc.py to work with: this repository's copy, or the one at `path` (the nxc repository's tools/nxc.py)"""
    from nexclash import nxcout
    if path is None:
        from nexclash import nxc
    else:
        folder = os.path.dirname(os.path.abspath(path))
        sys.path.insert(0, folder)
        sys.modules.pop('nxc', None)
        import nxc
        if os.path.dirname(os.path.abspath(nxc.__file__)) != folder:
            raise ValueError('%s was asked for, %s was loaded' % (path, nxc.__file__))
    nxc.ZX0_DIR = nxcout.zx0_dir()
    return nxc


# ------------------------------------------------------------------------------------------------ the self-check
def made_up(nxc, seed=3, own=None):
    """(a 48K snapshot, its .nex with a bank more and a hook, a patch of the two): no game data"""
    rng = random.Random(seed)
    banks = {b: bytes(rng.randrange(256) for _ in range(1024)) * 16 for b in (5, 2, 0)}
    banks[5] = banks[5][:0x1B00] + bytes(256) + banks[5][0x1C00:]           # a place for the start-up code of the plain .nex
    banks = own or banks
    game = z80_of(banks)
    nex = bytearray(nxc.plain_nex(nxc.start_header(game), dict(banks)))
    at = 512 + list(nxc.nex_banks(bytes(nex))).index(2) * nxc.BANK
    nex[at + 100:at + 103] = b'\xC3\x00\x60'
    with tempfile.TemporaryDirectory() as d:
        paths = [os.path.join(d, x) for x in ('game.z80', 'build.nex')]
        for p, data in zip(paths, (game, bytes(nex))):
            with open(p, 'wb') as f:
                f.write(data)
        patch, *_ = nxc.make(*paths, dict(file='Made up (1985)(Nobody).z80', title='Made up'), dict(title='Made up', credit=nxc.CREDIT, version='1.0'))
    return banks, game, bytes(nex), patch


def z80_of(banks):
    """A 48K .z80 (version 1, not packed) with these banks"""
    return bytes([0, 0, 0, 0, 0, 0, 0, 0x80, 0xF0, 0xFF, 63, 0, 0]) + bytes(17) + b''.join(banks[b] for b in (5, 2, 0))


def changed(banks, n, at=3000):
    """The banks with n bytes of bank 2 other than they were"""
    b = bytearray(banks[2])
    for i in range(at, at + n):
        b[i] ^= 0x55
    return {**banks, 2: bytes(b)}


def selfcheck():
    nxc = packager()
    bad = []
    banks, game, nex, patch = made_up(nxc)
    name = 'Made up (1985)(Nobody)[a].z80'
    other = z80_of(changed(banks, 5))
    try:
        nxc.add_target(patch, game, other, nxc.KIND_Z80, dict(file=name))
        bad.append('nxc.add_target takes a snapshot that differs by itself now: this module is no longer needed')
    except nxc.Wrong:
        pass
    got, rep = accept(nxc, patch, game, 'x.z80', [(name, other)])
    if rep['accepted'] != [name] or rep['carried'] != 5 or nxc.apply(got, game=other) != nex or nxc.apply(got, game=game) != nex:
        bad.append('a dump that differs in 5 bytes: %r' % rep)
    most = nxc.RESIDUAL_MAX
    for n, fits in ((most, True), (most + 1, False)):
        far = z80_of(changed(banks, n))
        got, rep = accept(nxc, patch, game, 'x.z80', [(name, far)])
        if fits != (rep['accepted'] == [name]) or not fits and (str(n) not in rep['refused'][0][1] or str(most) not in rep['refused'][0][1]):
            bad.append('a dump that differs in %d bytes: %r' % (n, rep))
    # two dumps that fit alone and not together: the nearer one is taken, the other named with both counts
    near, far = z80_of(changed(banks, 3000)), z80_of(changed(banks, 6000, 8000))
    got, rep = accept(nxc, patch, game, 'x.z80', [('far.z80', far), ('near.z80', near)])
    if rep['accepted'] != ['near.z80'] or [n for n, _ in rep['refused']] != ['far.z80'] or '9000' not in rep['refused'][0][1]:
        bad.append('two dumps over the limit together: %r' % rep)
    # a tape whose loader XORs every block with a number of its own; then one that does not hold 9,000 bytes of the start
    def tap(banks_, lost=0):
        out = b''
        for key, b in zip((0x11, 0x3E, 0xA5), (5, 2, 0)):
            data = bytes(x ^ key for x in banks_[b][:nxc.BANK - (lost if b == 0 else 0)])
            block = b'\xFF' + data
            check = 0
            for x in block:
                check ^= x
            out += struct.pack('<H', len(block) + 1) + block + bytes([check])
        return out
    rng = random.Random(9)
    own = {b: bytes(rng.randrange(256) for _ in range(nxc.BANK)) if b != 5 else d for b, d in banks.items()}
    _, game2, nex2, patch2 = made_up(nxc, own=own)
    got, rep = accept(nxc, patch2, game2, 'x.z80', [('t.tap', tap(own)), ('short.tap', tap(own, 9000))])
    if rep['accepted'] != ['t.tap'] or nxc.apply(got, game=tap(own)) != nex2 or '9000' not in rep['refused'][0][1] or str(most) not in rep['refused'][0][1]:
        bad.append('tapes with a scrambled block: %r' % rep)
    got, rep = accept(nxc, patch, game, 'x.z80', [('a.sna', bytes(27) + bytes(49152))])
    if rep['accepted'] or NO_SNA not in rep['refused'][0][1]:
        bad.append('a .sna: %r' % rep)
    return bad


def main():
    import argparse
    ap = argparse.ArgumentParser(description='One patch for several dumps of the game')
    ap.add_argument('patch', nargs='?')
    ap.add_argument('known', nargs='?', help='a game file the patch accepts')
    ap.add_argument('dumps', nargs='*', help='further .z80, .tap or .tzx files of the same game')
    ap.add_argument('-o', '--out')
    ap.add_argument('--tool', help='the nxc.py to use (default: nexclash/nxc.py); for a patch of the nxc repository its tools/nxc.py')
    ap.add_argument('--selfcheck', action='store_true')
    a = ap.parse_args()
    if a.selfcheck:
        bad = selfcheck()
        print('nxcdumps selfcheck: %s' % ('PASS' if not bad else 'FAIL ' + '; '.join(bad)))
        return 1 if bad else 0
    if not (a.patch and a.known and a.dumps and a.out):
        ap.error('give PATCH.nxc, a game file it accepts, the further dumps and -o OUT.nxc')
    read = lambda p: open(p, 'rb').read()
    try:
        nxc = packager(a.tool)
        patch, rep = accept(nxc, read(a.patch), read(a.known), a.known, [(os.path.basename(p), read(p)) for p in a.dumps])
    except (OSError, ValueError) as e:
        print('not done: %s' % e)
        return 2
    for n in rep['accepted']:
        print('accepted: %s%s' % (n, ' (%d bytes differ)' % rep['differ'][n] if rep['differ'].get(n) else ''))
    for n, why in rep['refused']:
        print('refused : %s: %s' % (n, why))
    if rep['accepted']:
        with open(a.out, 'wb') as f:
            f.write(patch)
        print('%s: %d bytes, %d of them carried for the snapshots (%d at most)' % (a.out, len(patch), rep['carried'], nxc.RESIDUAL_MAX))
    return 1 if rep['refused'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
