"""Pictures of the Art Studio family on the SD card, by name (docs/SDSAVE.md "Art programs").

The SD save module (nexclash/sdsave.py) already takes these programs' ROM saves and loads to `<program>.TAP`. A load by name from `<NAME>.TAP`, and
the line that picks a file, it gives only to the ROM's own LOAD. This adds them for the file code shared by the 48K and 128K Art Studio, found by
its shape, with a few routines in unused bytes of the build's own ROM copy:

  load by name    reads <NAME>.TAP; "next file" shows the folder's tape files on one line
  not on the card a message (the program then listens to the tape, as before; SPACE gives up)
  save refused    "Save error": the program never looked whether its save worked

The shared module is not changed. The routines use no RAM but the program's stack.

    python -m nexclash.artfiles              selfcheck
"""
import re

from . import sdsave

ORG, END = 0x3A10, 0x3AFF               # the 48K ROM's unused bytes, clear of xxFF / xx00 (an IM 2 vector may read there)
LOOK = 0x0771                           # where the ROM's LOAD "name" calls LD-BYTES from: the module's sign for a wanted name 17 bytes below IX
TAPE_JP = bytes.fromhex('dbfe1fc36505')  # the SD module's way on to the real tape: IN A,(FE) / RRA / JP 0565
ASK, MISS, BAD = 'Press any key to save', 'Not on card: play tape or SPACE', 'Save error'
SHAPES = {
    'head': rb'\xAF\x37\xDD\x21(?P<hdr>..)\x11\x11\x00\x21..\xE5\xED\x73\x3D\x5C(?P<at>)\xCD\x02\x08\xE1\xCD(?P<open>..)',
    'name': rb'\x3A(?P<mode>..)\xE6\x01\x28.\x21..\x11(?P<want>..)\x06\x0A\x1A\xBE\x20',
    'ask': rb'\xCD(?P<open>..)(?P<at>)\xDD\x21\xA2\x09\xCD(?P<centre>..)',
    'save1': rb'\xAF(?P<at>)\xCD\xC2\x04\x06\x32\x76\x10\xFD',
    'save2': rb'\x3E\xFF(?P<at>)\xCD\xC2\x04',
    'close': rb'(?P<at>)\x3A(?P<flag>..)\xB7\xC4..\xAF\x32(?P=flag)\xC9',
}


def _w(v):
    return bytes([v & 255, v >> 8])


def find(mem):
    """The file code's addresses, or None: every shape there once, and the two that name the same routine agreeing."""
    m, got = bytes(mem), {}
    for k, rx in SHAPES.items():
        hits = list(re.finditer(rx, m[0x4000:], re.S))
        if len(hits) != 1:
            return None
        got[k] = hits[0].start('at') + 0x4000 if 'at' in hits[0].groupdict() else hits[0].start() + 0x4000
        for name, v in hits[0].groupdict().items():
            if name != 'at':
                v = v[0] | v[1] << 8
                if got.setdefault('_' + name, v) != v:
                    return None
    return got


def _text(s):
    b = s.encode('ascii')
    return b[:-1] + bytes([b[-1] | 0x80])


def code(f):
    """-> (the routines, {name: address})."""
    out, at = bytearray(), {}

    def put(name, items):
        at[name] = ORG + len(out)
        out.extend(sdsave._asm(ORG + len(out), items))
    for k, t in (('ask', ASK), ('miss_text', MISS), ('bad', BAD)):
        put(k, [_text(t)])
    # in place of CALL 0802 for the 17-byte header: 34 bytes of stack hold the wanted header, then the one loaded
    start = [b'\x21\xDE\xFF\x39\xF9',                                          # LD HL,-34 / ADD HL,SP / LD SP,HL
             b'\x36\x03\x23\xEB',                                              # LD (HL),3 / INC HL / EX DE,HL
             b'\x21' + _w(f['_want']) + b'\x01\x0A\x00',                        # LD HL,wanted name / LD BC,10
             b'\x3A' + _w(f['_mode']) + b'\xE6\x01', ('jr', 0x20, 'copy'),      # LD A,(mode) / AND 1: "by name"
             b'\x3E\xFF\x12\x13\x23\x0D', 'copy:', b'\xED\xB0',                 # "next file": a name of FF, as LOAD ""
             b'\x21\x06\x00\x19\xE5\xDD\xE1']                                   # IX = wanted header + 17

    def call(back):                                                             # back here through the RET at 0771
        return [b'\x21' + _w(back) + b'\xE5\x21' + _w(LOOK) + b'\xE5',         # LD HL,back / PUSH HL / LD HL,0771 / PUSH HL
                b'\x11\x11\x00\xAF\x37\xC3\x56\x05']                          # LD DE,17 / XOR A / SCF / JP LD-BYTES
    put('load', start + call(ORG + len(out) + len(sdsave._asm(0, start + call(0)))) + [
        b'\xD2\x06\x08',                                                       # not loaded: JP NC,0806, the ROM's tape error
        b'\x21\x11\x00\x39\x11' + _w(f['_hdr']) + b'\x01\x11\x00\xED\xB0',      # the header to where the program looks
        b'\xC1\x21\x20\x00\x39\xF9\x79\xB7\xCC' + _w(f['close']) + b'\xC9'])    # POP BC / 32 off the stack / C = 0 (miss): close the box / RET
    # from the SD module's "not on the card", about to listen to the tape; A' the flag
    put('miss', [b'\xF5\x08\xF5\xB7', ('jr', 0x20, 'out'), b'\xC5\xD5\xE5\xDD\xE5\xDD\x36\xEF\x00',      # (IX-17) = 0
                 b'\xCD' + _w(f['_open']) + b'\xDD\x21' + _w(at['miss_text']) + b'\xCD' + _w(f['_centre']),
                 b'\xDD\xE1\xE1\xD1\xC1', 'out:', b'\xF1\x08\xF1\xC3\x65\x05'])
    # in place of CALL 04C2
    put('save', [b'\xCD\xC2\x04\xD8',                                          # CALL SA-BYTES / RET C
                 b'\xED\x7B\x3D\x5C\xE1\xCD' + _w(f['_open']) + b'\xAF\x32' + _w(f['_flag']),     # LD SP,(ERR_SP) / POP HL: out, as its load error goes
                 b'\xDD\x21' + _w(at['bad']) + b'\xC3' + _w(f['_centre'])])
    if ORG + len(out) > END:
        raise ValueError('art files: %d bytes do not fit at %04X' % (len(out), ORG))
    return bytes(out), at


def install(f, low, high):
    """The routines into the build's ROM copy (two bytearrays, 0x0000 and 0x2000). -> [(address, bytes)] for the program's own code."""
    out, at = code(f)
    if set(high[ORG - 0x2000:ORG - 0x2000 + len(out)]) != {0xFF}:
        raise ValueError('art files: %04X is not free in the build\'s ROM' % ORG)
    high[ORG - 0x2000:ORG - 0x2000 + len(out)] = out
    t = bytes(low).find(TAPE_JP)
    if t < 0 or bytes(low).find(TAPE_JP, t + 1) >= 0 or low[LOOK] != 0xDD:
        raise ValueError('art files: not the SD module\'s ROM')
    low[t + 4:t + 6] = _w(at['miss'])
    low[LOOK] = 0xC9                    # RET: only the ROM's own LOAD comes back here otherwise, which these programs do not use
    return [(f['head'], b'\xCD' + _w(at['load'])), (f['ask'], b'\xDD\x21' + _w(at['ask'])),
            (f['save1'], b'\xCD' + _w(at['save'])), (f['save2'], b'\xCD' + _w(at['save']))]


def fit(patch, snap, f, high):
    """install() on an sdsave.SdPatch and its snapshot, after the patch's own apply(). high: the ROM's upper half as a bytearray, which the caller
    puts back into the patch. -> [(lo, hi)] what changed in the program."""
    low, port, spans = bytearray(patch.altrom_low[1]), snap.port7ffd if snap.is128 else 0, []
    for at, new in install(f, low, high):
        bank = {1: 5, 2: 2, 3: port & 7}[at >> 14]
        data = bytearray(snap.banks[bank])
        data[at & 0x3FFF:(at & 0x3FFF) + len(new)] = new
        snap.banks[bank] = bytes(data)
        spans.append((at, at + len(new)))
    patch.altrom_low = (patch.altrom_low[0], bytes(low))
    patch.extra_banks[patch.altrom_low[0] // 2] = bytes(low) + bytes(8192)
    return spans


# ------------------------------------------------------------------------------------------- selfcheck: a made-up program of the same shape
HDR, MODE, FLAG, WANT, LOG, PIC, SIZE = 0x9000, 0x9020, 0x9021, 0x9022, 0x9030, 0xA000, 300
HEAD, SAVE, OPEN, CENTRE, CLOSE, OUT = 0x8100, 0x8200, 0x8300, 0x8310, 0x8320, 0x8340
_PROGRAM = {
    # the header search, then the data block, as the Art Studio's
    HEAD: 'AF 37 DD 21 00 90 11 11 00 21 40 83 E5 ED 73 3D 5C CD 02 08 E1 CD 00 83 3A 00 90 FE 03 20 E1'
          '3A 20 90 E6 01 28 13 21 01 90 11 22 90 06 0A 1A BE 20 CE 23 13 10 F8 00 00 00 00'
          'DD 21 00 A0 ED 5B 0B 90 21 40 83 E5 ED 73 3D 5C 37 3E FF CD 02 08 E1 C9',
    SAVE: '21 40 83 E5 ED 73 3D 5C CD 00 83 DD 21 A2 09 CD 10 83 DD 21 00 90 11 11 00 AF CD C2 04 06 32 76 10 FD'
          'DD 21 00 A0 11 2C 01 3E FF CD C2 04 E1 C9',
    OPEN: '3E 01 32 21 90 32 30 90 C9',                          # the box: flag up, noted
    CENTRE: 'DD 22 32 90 C9',                                    # the text's address, noted
    CLOSE: '3A 21 90 B7 C4 3F 83 AF 32 21 90 C9',
    0x833F: 'C9', OUT: 'C9',                                     # where an error comes out
}


def _program(**other):
    mem = bytearray(65536)
    for a, h in {**_PROGRAM, **{int(k[1:], 16): v for k, v in other.items()}}.items():
        b = bytes.fromhex(h.replace(' ', ''))
        mem[a:a + len(b)] = b
    return mem


def selfcheck():
    import os
    import tempfile
    from . import z80tonex as zt
    bad = []

    def ck(ok, what):
        if not ok:
            bad.append('artfiles: ' + what)
    f = find(_program())
    ck(f and (f['head'], f['save2'], f['close'], f['_want'], f['_hdr']) == (HEAD + 17, SAVE + 43, CLOSE, WANT, HDR), 'the shape: %s' % f)
    ck(find(_program(x8310='C9', x8327='FF')) is None, 'a program without the close routine was taken')
    ck(find(_program(xB000='AF CD C2 04 06 32 76 10 FD')) is None, 'two header saves were taken')
    if bad:
        return bad
    with tempfile.TemporaryDirectory() as d:
        z80, nex = os.path.join(d, 'T.z80'), os.path.join(d, 'T.nex')
        sdsave._test_snapshot(z80)
        with open(z80, 'rb') as h:
            top = h.read()[:30]
        mem = _program(x8000='18 FE')
        with open(z80, 'wb') as h:
            h.write(top + bytes(mem[0x4000:]))
        patch = sdsave.SdPatch('T.TAP')
        plain = patch.apply

        def both(s):
            plain(s)
            high = bytearray(patch.page)
            fit(patch, s, f, high)
            patch.page = bytes(high)
            patch.extra_banks[patch.slot1[0] // 2] = patch.page + bytes(8192)
        patch.apply = both
        zt.convert(z80, nex, quiet=True, patch=patch)
        at = code(f)[1]

        def tap(*names):
            return b''.join(sdsave.tap_block(0, sdsave.header(n, SIZE, PIC)) + sdsave.tap_block(0xFF, bytes([ord(n[0]) + k & 255 for k in range(SIZE)]))
                            for n in names)

        def run(entry, files, name='', mode=1, **k):
            m = sdsave.Machine(nex, dict(files), game_area=False, **k)
            for i, c in enumerate(name.ljust(10).encode()):
                m.poke(WANT + i, c)
            m.poke(MODE, mode)
            m.keys = ['', 'A', '', 'ENTER', '']
            how, _, wrong = m.call(entry, {}, sp=0xBF00)
            return m, how, wrong, bytes(m.peek(PIC + i) for i in range(SIZE)), m.peek(LOG + 2) | m.peek(LOG + 3) << 8

        def picture(n):
            return bytes([ord(n) + k & 255 for k in range(SIZE)])
        both_files = {'T.TAP': tap('cat', 'dog'), 'CAT.TAP': tap('cat')}
        for what, files, name, mode, want in (
                ('by name, its own file only', {'CAT.TAP': tap('cat')}, 'cat', 1, 'c'),
                ('by name, the case ignored', {'CAT.TAP': tap('CAT')}, 'cat', 1, 'C'),
                ('by name, from the program\'s file', {'T.TAP': tap('cat', 'dog')}, 'cat', 1, 'c'),
                ('the next file, picked', both_files, '', 2, 'c'),
                ('the next file, one file there', {'T.TAP': tap('cat', 'dog')}, '', 2, 'd')):
            m, how, wrong, got, _ = run(HEAD, files, name, mode)
            ck(how == 'ret' and got == picture(want) and not wrong, 'load %s: %s %s' % (what, how, wrong))
        m, how, wrong, got, text = run(HEAD, both_files, 'fox')
        ck(how == 'tape' and text == at['miss_text'] and m.peek(LOG) == 1, 'a file not there: %s, the text at %04X' % (how, text))
        hurt = bytearray(tap('cat'))
        hurt[20] ^= 1                                               # the header's checksum
        _, how, wrong, _, _ = run(HEAD, {'CAT.TAP': bytes(hurt)}, 'cat')
        ck(how is None and wrong == [('RST 8 with automap off',)], 'a damaged header: %s %s, not the ROM\'s error' % (how, wrong))
        for fail in (False, True):
            m = sdsave.Machine(nex, {}, game_area=False, fail_write=fail)
            for i, c in enumerate(sdsave.header('cat', SIZE, PIC)):
                m.poke(HDR + i, c)
            for i, c in enumerate(picture('z')):
                m.poke(PIC + i, c)
            for i in range(4):                                      # the model gives no interrupts: no HALT
                m.poke(f['save1'] + 3 + i, 0)
            how, _, wrong = m.call(SAVE, {}, sp=0xBF00)
            text = m.peek(LOG + 2) | m.peek(LOG + 3) << 8
            if fail:
                ck(how == 'ret' and text == at['bad'], 'a refused save: %s, the text at %04X' % (how, text))
            else:
                ck(how == 'ret' and text == at['ask'] and m.files.get('CAT.TAP') == m.files.get('T.TAP') and len(m.files.get('CAT.TAP', b'')) == SIZE + 25,
                   'a save: %s, %s' % (how, {k: len(v) for k, v in m.files.items()}))
    return bad


if __name__ == '__main__':
    import sys
    found = selfcheck()
    print('\n'.join(found) or 'artfiles: OK')
    sys.exit(bool(found))
