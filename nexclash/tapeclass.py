"""Tape classifier: a .tap / .tzx / .pzx / .csw read as blocks only (no emulation, stdlib only) and sorted by how its data is laid out.
`python -m nexclash.tapeclass TAPE [--machine 48|128] [--markers REGEX]` prints one JSON document, then one human line.

What it reads: the block list (headers with a following data block are one "load": BASIC program, CODE with its address,
arrays; data blocks without a header are "headerless"; TZX turbo / pure / direct blocks count as custom). It never opens a
game: no titles, no file-name rules. `--markers REGEX` only lists the header names that match it, as a lead (`name_leads`);
the class never uses it.

Class (purely from structure; thresholds are the constants below):
- single-load       the data fits the machine's RAM, no two CODE loads overlap, at most two BASIC programs.
- level-overlay     CODE loads that reuse the same address range (a later load replaces an earlier one: levels, stages, a main
                    game swapped for a menu), beyond a 6912-byte screen at 16384, or more data than the RAM holds.
- independent-parts three or more BASIC programs and more data than the RAM holds: separate programs on one tape, each with
                    its own loader (a menu or a manual start picks one).
- unknown           only headerless / custom blocks carry the data (nothing to judge), or a TZX block this reader cannot
                    step over ended the list, or the evidence is mixed; the reasons say which.
`reasons` lists the facts behind the class. A caller decides what to do with it; this tool changes nothing."""
import argparse
import json
import os
import re
import struct
import sys

TOOL = 'python -m nexclash.tapeclass'
RAM = {'48': 49152, '128': 131072}      # bytes a game can load: 48K RAM; 128K = 8 banks of 16K
SCREEN = (16384, 6912)                  # a loading screen: ignored when loads overlap
MIN_LOAD = 512                          # CODE loads under this size are not compared (stubs, loaders, tables)
MIN_OVERLAP = 512                       # bytes two loads must share to count as overlapping
MIN_SLOT = 3                            # loads on one address range that make a swap (two is usually a loader stub)
BIG_FACTOR = 1.25                       # data over BIG_FACTOR x RAM = more than memory holds
PARTS_BASIC = 3                         # BASIC programs that make separate parts
TYPES = {0: 'basic', 1: 'num-array', 2: 'char-array', 3: 'code'}


def _std_blocks(d):
    """TAP: [(kind, payload bytes incl. flag and checksum)]. Returns (blocks, truncated)."""
    i, out = 0, []
    while i + 2 <= len(d):
        n = d[i] | d[i + 1] << 8
        if i + 2 + n > len(d):
            return out, True
        out.append(('std', d[i + 2:i + 2 + n]))
        i += 2 + n
    return out, i != len(d)


def _tzx_blocks(d):
    """TZX: [(kind, payload)], kind std / turbo / pure / direct; also (blocks, note) where note is '' or why it stopped."""
    from .tapeset import TZX_SKIP
    i, out = 10, []
    sizes = {0x20: 2, 0x23: 2, 0x24: 2, 0x2A: 4, 0x2B: 5, 0x22: 0}
    while i < len(d):
        t = d[i]
        i += 1
        try:
            if t == 0x10:
                n = d[i + 2] | d[i + 3] << 8
                out.append(('std', d[i + 4:i + 4 + n]))
                i += 4 + n
            elif t == 0x11:
                n = d[i + 15] | d[i + 16] << 8 | d[i + 17] << 16
                out.append(('turbo', d[i + 18:i + 18 + n]))
                i += 18 + n
            elif t == 0x12:
                i += 4
            elif t == 0x13:
                i += 1 + 2 * d[i]
            elif t == 0x14:
                n = d[i + 7] | d[i + 8] << 8 | d[i + 9] << 16
                out.append(('pure', d[i + 10:i + 10 + n]))
                i += 10 + n
            elif t == 0x15:
                n = d[i + 5] | d[i + 6] << 8 | d[i + 7] << 16
                out.append(('direct', d[i + 8:i + 8 + n]))
                i += 8 + n
            elif t in (0x18, 0x19):
                i += 4 + struct.unpack('<I', d[i:i + 4])[0]
            elif t in (0x21, 0x30):
                i += 1 + d[i]
            elif t == 0x31:
                i += 2 + d[i + 1]
            elif t == 0x32:
                i += 2 + struct.unpack('<H', d[i:i + 2])[0]
            elif t == 0x33:
                i += 1 + 3 * d[i]
            elif t == 0x35:
                i += 20 + struct.unpack('<I', d[i + 16:i + 20])[0]
            elif t in sizes:
                i += sizes[t]
            elif t in TZX_SKIP:                 # the blocks tapeset steps over (loops, jumps, calls, glue)
                head, at, size, unit = TZX_SKIP[t]
                i += head + (int.from_bytes(d[i + at:i + at + size], 'little') * unit if at is not None else 0)
            else:
                return out, 'unknown TZX block 0x%02X at offset %d' % (t, i - 1)
        except (IndexError, struct.error):
            return out, 'truncated TZX block 0x%02X' % t
    return out, ''


def read_blocks(data):
    """(format, blocks, note) of a tape's bytes: TZX, PZX, CSW by signature, else TAP. A CSW and TZX blocks 0x18 / 0x19 are decoded first
    (nexclash/pulses.py); what is only edges after that holds no block to read, and the note says so."""
    from . import formats, pulses
    fmt = 'csw' if data[:23] == b'Compressed Square Wave\x1a' else None
    try:
        kind, data, notes = pulses.normal(data)
    except formats.FormatError as e:
        return fmt, [], str(e)
    if kind == 'pzx':
        b, note = pulses.pzx_data(data)
        return fmt or 'pzx', b, note or (notes[0] if notes else '')
    if fmt:
        return fmt, _std_blocks(data)[0], ''
    if data[:8] == b'ZXTape!\x1a':
        b, note = _tzx_blocks(data)
        return 'tzx', b, note
    b, trunc = _std_blocks(data)
    return 'tap', b, 'truncated last block' if trunc else ''


def loads_of(blocks):
    """Pair headers with their data blocks. Returns (loads, headerless, custom): loads are dicts (index, type, name, addr,
    length, kind), headerless the data blocks nothing introduced, custom the turbo / pure / direct and non-standard-flag blocks."""
    loads, headerless, custom = [], [], []
    i = 0
    n = len(blocks)
    while i < n:
        kind, p = blocks[i]
        if kind in ('pure', 'direct'):
            custom.append({'index': i, 'kind': kind, 'length': len(p)})
            i += 1
            continue
        if len(p) == 19 and p[0] == 0 and p[1] in TYPES:
            nm = p[2:12].decode('latin1').rstrip()
            ln, p1 = p[12] | p[13] << 8, p[14] | p[15] << 8
            nxt = blocks[i + 1] if i + 1 < n else None
            if nxt and len(nxt[1]) >= 2 and nxt[1][0] == 0xFF and nxt[0] in ('std', 'turbo'):
                real = len(nxt[1]) - 2
                loads.append({'index': i, 'type': TYPES[p[1]], 'name': nm, 'addr': p1 if p[1] == 3 else None,
                              'length': real, 'declared': ln, 'kind': nxt[0]})
                if nxt[0] == 'turbo' or kind == 'turbo':
                    custom.append({'index': i, 'kind': 'turbo', 'length': real})
                i += 2
                continue
            loads.append({'index': i, 'type': TYPES[p[1]], 'name': nm, 'addr': p1 if p[1] == 3 else None,
                          'length': 0, 'declared': ln, 'kind': kind, 'no_data': True})
            i += 1
            continue
        if kind == 'turbo':
            custom.append({'index': i, 'kind': 'turbo', 'length': len(p)})
        if len(p) >= 2 and p[0] in (0, 0xFF) and kind == 'std':
            headerless.append({'index': i, 'length': len(p) - 2, 'flag': p[0]})
        else:
            custom.append({'index': i, 'kind': 'flag-%02X' % (p[0] if p else 0), 'length': len(p)})
        i += 1
    return loads, headerless, custom


def _is_screen(ld):
    return ld['addr'] == SCREEN[0] and ld['length'] <= SCREEN[1]


def overlaps(loads):
    """Pairs of CODE loads (not a screen, each at least MIN_LOAD bytes) that share at least MIN_OVERLAP bytes of address range.
    Each later load is compared with every earlier one."""
    code = [l for l in loads if l['type'] == 'code' and l['addr'] is not None and l['length'] >= MIN_LOAD
            and not _is_screen(l)]
    out = []
    for k, b in enumerate(code):
        b0, b1 = b['addr'], min(b['addr'] + b['length'], 65536)
        for a in code[:k]:
            a0, a1 = a['addr'], min(a['addr'] + a['length'], 65536)
            lo, hi = max(a0, b0), min(a1, b1)
            if hi - lo >= MIN_OVERLAP:
                out.append({'first': a['index'], 'second': b['index'], 'address': lo, 'bytes': hi - lo})
    return out


def classify(data, machine='48', markers=None):
    """The classification of a tape's bytes as a dict (see the module docstring)."""
    fmt, blocks, note = read_blocks(data)
    loads, headerless, custom = loads_of(blocks)
    ram = RAM[machine]
    total = sum(len(p) - 2 if len(p) >= 2 else 0 for _, p in blocks)
    basic = [l for l in loads if l['type'] == 'basic']
    ov = overlaps(loads)
    slots = {}
    for o in ov:                          # how many loads share each address range (levels reuse one slot)
        slots.setdefault(o['address'], set()).update((o['first'], o['second']))
    heavy = max((len(s) for s in slots.values()), default=0)
    reasons = []
    r = {'tool': TOOL, 'format': fmt, 'machine': machine, 'size': len(data)}
    r['blocks'] = {'total': len(blocks), 'loads': len(loads), 'headerless': len(headerless), 'custom': len(custom),
                   'turbo': sum(1 for c in custom if c['kind'] == 'turbo')}
    r['data_bytes'] = total
    r['memory'] = {'ram': ram, 'ratio': round(total / ram, 2)}
    r['basic_programs'] = [l['name'] for l in basic]
    r['code_loads'] = sum(1 for l in loads if l['type'] == 'code')
    r['overlaps'] = {'pairs': len(ov), 'slots': len(slots), 'loads_in_largest_slot': heavy,
                     'bytes': sum(o['bytes'] for o in ov), 'first': ov[:5]}
    if markers:
        rx = re.compile(markers, re.I)
        r['name_leads'] = [l['name'] for l in loads if rx.search(l['name'])]
    big = total > ram * BIG_FACTOR
    if note:
        reasons.append('reader stopped: ' + note)
    if not loads:
        cls = 'unknown' if big else 'single-load'
        reasons.append('no header/data pair (%d headerless, %d custom blocks, addresses unknown): %s' % (
            len(headerless), len(custom), 'more data than RAM holds, loads cannot be compared' if big else 'the data fits RAM'))
    elif len(basic) >= PARTS_BASIC and big:
        cls = 'independent-parts'
        reasons.append('%d BASIC programs and %d bytes of data against %d of RAM' % (len(basic), total, ram))
    elif heavy >= MIN_SLOT or (ov and big):
        cls = 'level-overlay'
        reasons.append('%d CODE loads overlap (%d bytes, %d address range(s), up to %d loads on one range)' % (
            len(ov), sum(o['bytes'] for o in ov), len(slots), heavy))
        if big:
            reasons.append('%d bytes of data against %d of RAM' % (total, ram))
    elif big:
        cls = 'level-overlay'
        reasons.append('%d bytes of data against %d of RAM: part of it must replace the rest' % (total, ram))
    elif len(basic) > 2:
        cls = 'unknown'
        reasons.append('%d BASIC programs but the data fits RAM' % len(basic))
    else:
        cls = 'single-load'
        reasons.append('%d bytes against %d of RAM, %d overlapping CODE pair(s) (a stub replaced, not a swap), %d BASIC program(s)' % (
            total, ram, len(ov), len(basic)))
    if cls != 'unknown' and not note and headerless and total and sum(h['length'] for h in headerless) * 2 > total:
        reasons.append('over half the data is headerless (a custom loader reads it; addresses unknown)')
    if cls != 'unknown' and note:
        cls = 'unknown' if cls == 'single-load' else cls
    r['class'] = cls
    r['reasons'] = reasons
    return r


def classify_file(path, machine='48', markers=None):
    with open(path, 'rb') as f:
        return classify(f.read(), machine, markers)


def line(r):
    return '%s: class %s; %d loads (%d BASIC), %d bytes = %.2fx %dK RAM, %d overlapping CODE pair(s); %s' % (
        r.get('file', 'tape'), r['class'], r['blocks']['loads'], len(r['basic_programs']), r['data_bytes'],
        r['memory']['ratio'], 48 if r['machine'] == '48' else 128, r['overlaps']['pairs'], '; '.join(r['reasons']))


def main(argv=None):
    ap = argparse.ArgumentParser(prog=TOOL, description=__doc__.split('\n')[0])
    ap.add_argument('tape')
    ap.add_argument('--machine', default='48', choices=sorted(RAM), help='memory to compare the data with (default 48)')
    ap.add_argument('--markers', metavar='REGEX', help='list header names matching REGEX as a lead (never used by the class)')
    a = ap.parse_args(argv)
    try:
        r = classify_file(a.tape, a.machine, a.markers)
    except OSError as e:
        print('%s: cannot read the tape: %s' % (TOOL, e), file=sys.stderr)
        return 1
    if not r['blocks']['total']:
        print('%s: not a tape (no blocks): %s' % (TOOL, os.path.basename(a.tape)), file=sys.stderr)
        return 1
    r['file'] = os.path.basename(a.tape)
    print(json.dumps(r, indent=1))
    print(line(r))
    return 0


# ---- self check: small made-up tapes, no game data ----

def _blk(flag, payload):
    body = bytes([flag]) + payload
    x = 0
    for c in body:
        x ^= c
    body += bytes([x])
    return len(body).to_bytes(2, 'little') + body


def _hdr(kind, name, length, p1=0, p2=0):
    return _blk(0, bytes([kind]) + name.ljust(10).encode() + length.to_bytes(2, 'little') +
                p1.to_bytes(2, 'little') + p2.to_bytes(2, 'little'))


def _code(name, addr, n):
    return _hdr(3, name, n, addr, 32768) + _blk(0xFF, bytes(n))


def _basic(name, n=40):
    return _hdr(0, name, n, 10, n) + _blk(0xFF, bytes(n))


def tzx_of(tap):
    """The same blocks as a TZX of standard speed data blocks."""
    out, i = b'ZXTape!\x1a\x01\x14', 0
    while i < len(tap):
        n = tap[i] | tap[i + 1] << 8
        out += b'\x10\xe8\x03' + tap[i:i + 2 + n]
        i += 2 + n
    return out


def selfcheck():
    """Made-up tapes: one list of failures (empty = all held)."""
    bad = []

    def want(label, tap, cls, machine='48', check=None):
        r = classify(tap, machine)
        if r['class'] != cls or (check and not check(r)):
            bad.append('%s: %s %s' % (label, r['class'], r['reasons']))
        t = classify(tzx_of(tap), machine)
        if t['class'] != r['class']:
            bad.append('%s as TZX: %s' % (label, t['class']))
    single = _basic('ld') + _code('scr', 16384, 6912) + _code('game', 32768, 20000)
    want('single', single, 'single-load', check=lambda r: r['overlaps']['pairs'] == 0 and r['code_loads'] == 2)
    want('screen overlay ignored', _basic('ld') + _code('scr', 16384, 6912) + _code('g', 16384, 6912) + _code('x', 32768, 9000),
         'single-load')
    lv = _basic('ld') + _code('main', 24000, 10000) + b''.join(_code('lv%d' % k, 40000, 3000) for k in range(4))
    want('level overlay (same range)', lv, 'level-overlay',
         check=lambda r: r['overlaps']['loads_in_largest_slot'] == 4 and r['overlaps']['pairs'] == 6)
    want('stub under 512 B not compared', _basic('ld') + _code('stub', 32768, 300) + _code('g', 32768, 20000), 'single-load')
    big = _basic('ld') + b''.join(_code('p%d' % k, 24000 + k * 100, 20000 + k) for k in range(4))
    want('over RAM, overlapping', big, 'level-overlay')
    want('same data on 128K fits', _basic('ld') + _code('a', 24000, 30000) + _code('b', 60000, 5000), 'single-load', '128')
    parts = b''.join(_basic('p%d' % k) + _code('d%d' % k, 24750, 20000) for k in range(4))
    want('independent parts', parts, 'independent-parts', check=lambda r: len(r['basic_programs']) == 4)
    want('headerless only, fits', _blk(0xFF, bytes(5000)) + _blk(0xFF, bytes(9000)), 'single-load')
    want('headerless only, over RAM', _blk(0xFF, bytes(30000)) + _blk(0xFF, bytes(40000)), 'unknown')
    want('mostly headerless, fits', _basic('ld') + _code('g', 32768, 2000) + _blk(0xFF, bytes(30000)), 'single-load',
         check=lambda r: 'headerless' in ' '.join(r['reasons']))
    want('three BASIC, small', _basic('a') + _basic('b') + _basic('c') + _code('g', 32768, 9000), 'unknown')
    cut = classify(single + b'\xff\xff\x00')
    if 'truncated' not in ' '.join(cut['reasons']):
        bad.append('a cut last block is not reported: %s' % cut['reasons'])
    t = classify(b'ZXTape!\x1a\x01\x14' + b'\x10\xe8\x03' + single[:2] + single[2:] + b'\x99\x00\x00')
    if not any('unknown TZX block' in x for x in t['reasons']):
        bad.append('unknown TZX block not reported: %s' % t['reasons'])
    tb = b'ZXTape!\x1a\x01\x14' + b'\x11' + bytes(15) + (9).to_bytes(3, 'little') + bytes([0xAA]) * 9
    if classify(tb)['blocks']['turbo'] != 1:
        bad.append('turbo block not counted')
    from . import formats, pulses
    small = _basic('ld') + _code('g', 32768, 700)
    edges, last = pulses.made_edges(formats.tap_blocks(small)), formats.tap_blocks(small)[-1]
    g19 = tzx_of(small)[:-(len(last) + 5)] + pulses.made_generalised(last)
    for k, t in (('csw', pulses.made_csw(edges)), ('tzx', g19)):
        r = classify(t)
        if r['format'] != k or r['class'] != 'single-load' or r['code_loads'] != 1 or r['data_bytes'] != classify(small)['data_bytes']:
            bad.append('%s read as %s, %s, %d bytes' % (k, r['format'], r['class'], r['data_bytes']))
    r = classify(pulses.pzx(edges))
    if r['format'] != 'pzx' or r['blocks']['total']:
        bad.append('a .pzx of edges only: %s' % r['blocks'])
    m = classify(lv, '48', 'lv[0-9]')
    if m.get('name_leads') != ['lv0', 'lv1', 'lv2', 'lv3'] or classify(lv)['class'] != m['class']:
        bad.append('markers must list names and never change the class: %s' % m.get('name_leads'))
    return bad


if __name__ == '__main__':
    sys.exit(main())
