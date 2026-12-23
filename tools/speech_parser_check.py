"""Speech M2 check: the module's own s$ parser (asm/speech.asm s_var) against nexclash/currah_text.py.

python tools/speech_parser_check.py [--words FILE]   (exit 0: every phrase gives the same codes and the same s$ after)

The module runs in SkoolKit's simulator. The simulator keeps 0x0000-0x3FFF read-only, and the module's variables
are at 0x0C00, so the check assembles the same source with only its two module ORG lines moved up by 0x8000.
Each phrase goes in as s$ (VARS 0x6000, RAMTOP 0xFE57, pointer 0xFF51); the buffer 0xFF51 down to the pointer and
s$ are read back. Four capacity cases check the room rule (n codes fit when n <= pointer - RAMTOP - 2; else s$
stays as it is). The phrases are our own; the real ROM's answers (black-box vectors) are kept outside the repo.
"""
import argparse
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'sjasmplus'))
from nexclash import currah_text as ct  # noqa: E402

BASE = 0x8000
VARS, RAMTOP, PTR = 0x6000, 0xFE57, 0xFF54
PHRASES = [
    'a', 'A', 'hello', 'he(ll)(oo)', 'HELLO', 'w(ee)l (dd)un', 'th(ee) (ee)nd.', "(II)'m (hh)(ow)m.",
    'f(ii)(er), f(ii)(er)', '(aer)', '(aEr)', '(Ear)', '(EAR)', 'h(AER)', '(ear)z', 'pr(eh)s (ee)n(ee) k(ee)',
    'y(ouu) l(oo)z', '(nn)ow, (hh)(ear)', '(gg)et red(ee)', 's(ch)(ck)', '(dd)(ay)(ng)(er)', '(zh)', '(gg)(ll)',
    '()', 'a()b', '(a)(b)', 'Ab(C)', ' ', '.', ',', "'", 'q', 'x', 'aqb', '!ab', '(aaaa)b', '(abcd)ef',
    '(zz)ab', '(ab)cd', 'a(b', 'a(', '(', ')', 'a)b', '(a1)', '*abc', '?abc', 'a' * 40, '(ee)' * 30,
    ''.join(chr(c) for c in range(ord('a'), ord('z') + 1)),
]


def relocated():
    import asm2profile
    import sjasm
    src = open(os.path.join(ROOT, 'asm', 'speech.asm')).read()
    for o in ('0x0000', '0x0C00'):
        line = '        ORG %s' % o
        if src.count(line) != 1:
            raise SystemExit('speech.asm: expected one "%s"' % line.strip())
        src = src.replace(line, '        ORG 0x%04X' % (int(o, 16) + BASE))
    src = src.replace('SAVEBIN "speech_module.bin",0x0000,m_code_end',
                      'SAVEBIN "speech_module.bin",0x%04X,m_code_end-0x%04X' % (BASE, BASE))
    d = tempfile.mkdtemp()
    try:
        shutil.copy(os.path.join(ROOT, 'asm', 'speech_text.inc'), d)
        shutil.copytree(os.path.join(ROOT, 'asm', 'lib'), os.path.join(d, 'lib'))      # speech.asm's INCLUDEs
        p = os.path.join(d, 'speech.asm')
        with open(p, 'w') as f:
            f.write(src)
        blocks, syms = asm2profile.assemble(p, sjasm.find())
    finally:
        shutil.rmtree(d, True)
    return blocks['module'], syms


def run(mod, s_var, text, ramtop=RAMTOP):
    """-> (codes in the buffer, s$ after)."""
    from skoolkit.simulator import Simulator
    mem = bytearray(65536)
    mem[BASE:BASE + len(mod)] = mod
    b = text.encode('latin-1')
    v = bytes([0x53, len(b) & 255, len(b) >> 8]) + b + b'\x80'
    mem[VARS:VARS + len(v)] = v

    def w(a, x):
        mem[a:a + 2] = x.to_bytes(2, 'little')
    w(23627, VARS)
    w(23641, VARS + len(v) - 1)
    w(23730, ramtop)
    mem[23611] = 0x80
    mem[23610] = 0xFF
    w(PTR, 0xFF51)
    mem[0x7000:0x7003] = b'\xCD' + s_var.to_bytes(2, 'little')
    sim = Simulator(mem, {'PC': 0x7000, 'SP': 0xF000})
    n = 0
    while sim.registers[24] != 0x7003:
        sim.run()
        n += 1
        if n > 2000000:
            raise RuntimeError('runaway: %r' % text)
    m = sim.memory
    ptr = m[PTR] | m[PTR + 1] << 8
    return [m[a] for a in range(0xFF51, ptr, -1)], bytes(m[VARS + 3:VARS + 3 + len(b)]).decode('latin-1')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--words', help='more phrases, one per line')
    a = ap.parse_args(argv)
    phrases = list(PHRASES)
    if a.words:
        phrases += [l.rstrip('\n') for l in open(a.words, encoding='utf8') if l.strip()]
    inc = open(os.path.join(ROOT, 'asm', 'speech_text.inc')).read()
    if inc != ct.make_inc():
        print('asm/speech_text.inc is not currah_text.make_inc(): rewrite it from currah_text, then asm2profile')
        return 1
    mod, syms = relocated()
    s_var = syms['s_var']
    bad = 0
    for p in phrases:
        got = run(mod, s_var, p)
        want = ct.speak(p)
        if got != want:
            bad += 1
            print('DIFF %r module=%s %r currah_text=%s %r' % (p[:40], got[0][:12], got[1][:20], want[0][:12],
                                                             want[1][:20]))
    for ramtop, k, fits in ((0xFE57, 248, True), (0xFE57, 249, False), (65000, 300, True), (65000, 361, False)):
        codes, after = run(mod, s_var, 'a' * k, ramtop)
        ok = (after[:1] == '*' and len(codes) == k) if fits else (after == 'a' * k and not codes)
        bad += not ok
        print('capacity RAMTOP %d, %d codes: %s' % (ramtop, k, 'ok' if ok else 'WRONG'))
    print('%d phrases: %d differ' % (len(phrases), bad if bad else 0))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
