"""A TR-DOS disk game's own sector code answered from the SD card: levels from the player's disk image, saved games into a file of their own.

nexclash/diskset.py `reader` answers a game from sectors that stand in the .nex; this is for a game whose disk is too big for the memory of an
unexpanded Next (pages up to 95), or that writes its saves sector by sector. The .nex holds nothing of the disk: the player's image (.trd) lies
beside it under the name the build asks for, and the saves go into a second file, laid out as a disk is (sector n at byte 256 x n).

- `stub(org, page)` -> the code that goes over the game's own sector routines, and its entries: 'disk' (read), 'saved' (read a saved game), 'save'
  (write one). All with the registers such a routine has: B sectors, D logical track, E sector 1-16, HL the place -> carry: failed. HL behind the
  last byte, B = 0 and D, E = the next sector after a read; after a write E counts on and D stays (a game writes track by track). After a
  failure HL, B, D and E stand at the sector that failed.
- `install(patch, disk, saves)` -> the page with the code (asm/diskcard.asm: the module of nexclash/sdsave.py and its card calls, with one entry
  more) in the build's banks, and the start-up's copy of the system's own memory, which every card call needs. The alternate ROM stays the game's.
- Refused: a name that is not 8.3, the same name twice, a bank of the engine's at 45.
- The saves file grows as far as a write needs it, also one left short by a power cut; what it does not hold yet reads as zeros, without a carry: the
  game's own check of a saved game has to refuse those (try its restore on an empty slot).
- What the game asks its player (which drive, which disk) is the engine's to answer; a missing disk image is a failed read (carry).
Interrupts are off on the way in and out, as with a disk. The game's screen, slots 2 to 6 as it left them; slot 5 its own page 5.
`python -m nexclash.diskcard`: selfcheck() on the model that holds every card call against what the hardware test proved."""
import json
import os
import re

from . import sdsave, z80tonex as zt

ENTRIES = ('disk', 'saved', 'save')
NAME = re.compile(r'[A-Z0-9_]{1,8}\.[A-Z0-9]{1,3}')


def profile():
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', 'diskcard.json')) as f:
        return json.load(f)['hooks']


def stub(org):
    """-> (bytes for `org`, {entry: address}): 42 bytes the game always has in its memory (0x4000-0xBFFF, not slot 5's window)"""
    dk = int(profile()['syms']['dk'], 16)
    code, at = bytearray(), {}
    for n, name in enumerate(ENTRIES):
        at[name] = org + len(code)
        code += bytes((0x3E, n))                                    # LD A,n; JR go (the last one falls into it)
        if n < 2:
            code += bytes((0x18, 4 * (1 - n) + 2))                  # not-address: over the entries between
    code += b'\xF3\xE5\xC5\x67\x01\x3B\x24\x3E\x57\xED\x79\x04\xED\x68\xC1'      # DI; PUSH HL, BC; H = what; L = the page at slot 7
    code += zt.nextreg(0x57, sdsave.MP) + b'\xCD' + zt.w16(dk) + b'\xED\x92\x57' + b'\x3E\x00\xE1\xC9'  # CALL dk; the page back; LD A,0; POP HL; RET
    return bytes(code), at


def page(disk, saves, p7ffd=0x10):
    """The bank of the module with the entry in it; the names 8.3"""
    for n in (disk, saves):
        if not NAME.fullmatch(n):
            raise ValueError('%r is not an 8.3 name in capitals' % n)
    if disk == saves:
        raise ValueError('the saves need a file of their own: %s' % disk)
    h, y = profile(), {k: int(v, 16) - 0xE000 for k, v in profile()['syms'].items()}
    out, code = bytearray(sdsave.module_page('DISK.TAP', p7ffd)), bytes.fromhex(h['code'])
    if any(out[y['dk_start']:y['dk_end']]) or y['dk_end'] - y['dk_start'] != len(code) or y['dk_end'] > y['V_SP']:
        raise ValueError('asm/diskcard.asm does not fit the module page: assemble it again (tools/asm2profile.py diskcard)')
    out[y['dk_start']:y['dk_end']] = code
    for at, n in ((y['dk_disk'], disk), (y['dk_save'], saves)):
        out[at:at + 13] = n.encode().ljust(13, b'\0')               # not-address: bytes of a name
    return bytes(out)


def install(patch, disk, saves, p7ffd=0x10):
    """Into a patch (z80tonex.convert's): the bank, and the start-up's copy before the engine's own setup. -> patch"""
    banks = dict(getattr(patch, 'extra_banks', None) or {})
    if sdsave.MP_BANK in banks:
        raise ValueError('bank %d is the engine\'s: the card\'s module stands there' % sdsave.MP_BANK)
    old, call = bytes(getattr(patch, 'stub_extra', b'') or b''), getattr(patch, 'setup_call', None)
    if old and call is None:
        raise ValueError('stub_extra without a setup_call')
    banks[sdsave.MP_BANK] = page(disk, saves, p7ffd)
    patch.extra_banks = banks
    patch.stub_extra = old + sdsave.setup_code()[:-1] + (b'\xC9' if call is None else b'\xC3' + zt.w16(call))
    patch.setup_call = sdsave.SETUP_ORG + len(old)
    return patch


# ---- the check -------------------------------------------------------------------------------------------------------------------
ORG = 0x4600                                                        # where the made-up game has its sector code


class _Next(sdsave.Machine):
    """sdsave's model of the machine in the middle of a game, its card included, with this module's bank and the stub"""

    def __init__(self, files, disk='LEVELS.TRD', saves='SAVED.TRD', port=0x1E, wreck=None, **k):
        import tempfile
        from . import tailplace
        with tempfile.TemporaryDirectory() as tmp:
            z80, nex = os.path.join(tmp, 'a.z80'), os.path.join(tmp, 'a.nex')
            tailplace._z80(z80, 0x9000, 0x8000, 0, lambda a: 0)
            p = install(tailplace.PlainAltrom(), disk, saves)
            p.apply = lambda snap: None
            zt.convert(z80, nex, 0x7000, quiet=True, patch=p, keep_printer_buffer=True)
            sdsave.Machine.__init__(self, nex, files, p7ffd=port, alt=bytes(zt.rom48()), setup=p.setup_call, **k)
        if wreck:
            wreck(self)
        code, self.at = stub(ORG)
        for i, v in enumerate(code):
            self.poke(ORG + i, v)

    def go(self, name, b, d, e, hl):
        """-> registers after the entry's return: (carry, A, B, C, DE, HL)"""
        sp = 0x403E
        self.poke(sp, 0x00)
        self.poke(sp + 1, 0x90)
        sim = self._sim({'PC': self.at[name], 'SP': sp, 'BC': b << 8 | 0x5A, 'DE': d << 8 | e, 'HL': hl, 'IX': 0x1234, 'IY': 0x4321, 'I': 0x41})
        r = sim.registers
        for _ in range(9000000):                                    # not-address: far more instructions than the longest call
            if r[24] == 0x9000 and r[12] == sp + 2:
                break
            if r[24] == 0x0008 and self.nr[0x0A] & 0x10:
                self.esx(r, sim)
            else:
                sim.opcodes[sim.memory[r[24]]]()
        else:
            raise RuntimeError('%s never came back' % name)
        kept = (r[8] << 8 | r[9], r[10] << 8 | r[11], r[14], r[3])
        if kept != (0x1234, 0x4321, 0x41, 0x5A) or self.mmu != self.game[0] or r[26]:
            self.bad.append(('not as it was', [hex(x) for x in kept], self.mmu, r[26]))
        return r[1] & 1, r[0], r[2], r[4] << 8 | r[5], r[6] << 8 | r[7]


def selfcheck():
    """Made-up disk and game (no game's bytes): sectors over a track's end into plain memory, the printer buffer and system variables (which every
    card call borrows), the banks at 0xC000 and 0xE000; the saves file made, written, read back, nothing written to the disk; a saves file left short, saves not
    there yet; a sector, a track and a disk image that are not there, a card that refuses: carry. Planted: the start-up's copy left out. -> failures"""
    from . import tailplace
    bad = []

    def ck(ok, what):
        if not ok:
            bad.append('diskcard: ' + what)
    disk = bytes((k * 7 + (k >> 8) * 13 + (k >> 13)) & 255 for k in range(60 * 256))
    files = {'LEVELS.TRD': disk}
    m = _Next(files)
    read = lambda a, n: bytes(m.peek(a + i) for i in range(n))
    for b, d, e, hl in ((1, 0, 1, 0x8000), (5, 1, 14, 0x79C0), (6, 0, 9, 0x5A80), (16, 1, 1, 0xBF10), (9, 2, 2, 0xDC01)):
        n = (d * 16 + e - 1) * 256
        r = m.go('disk', b, d, e, hl)
        end = d * 16 + e - 1 + b
        ck(read(hl, 256 * b) == disk[n:n + 256 * b], '%d sectors from track %d sector %d to 0x%04X' % (b, d, e, hl))
        ck(r == (0, 0, 0, (end // 16) << 8 | end % 16 + 1, (hl + 256 * b) & 0xFFFF), 'registers after a read: %s' % (r,))
    for i in range(0x1200):
        m.poke(0xB800 + i, (i * 5 + 1) & 255)
    want = read(0xB800, 0x1200)
    ck(m.go('save', 16, 4, 1, 0xB800) == (0, 0, 0, 0x0411, 0xC800) and m.go('save', 2, 5, 1, 0xC800)[0] == 0, 'a save')
    new = files.get('SAVED.TRD', b'')
    ck(len(new) == 82 * 256 and new[64 * 256:82 * 256] == want and not any(new[:64 * 256]), 'the saves file')
    ck(m.go('save', 1, 19, 16, 0xB800)[0] == 0 and files['SAVED.TRD'][64 * 256:82 * 256] == want and len(files['SAVED.TRD']) == 320 * 256, 'a second save')
    ck(m.go('saved', 18, 4, 1, 0x6000)[0] == 0 and read(0x6000, 0x1200) == want, 'a saved game read back')
    ck(files['LEVELS.TRD'] == disk, 'the disk image was written to')
    ck(m.go('disk', 1, 0, 0x91, 0x8000)[0] == 1 and m.go('disk', 1, 0, 0, 0x8000)[0] == 1, 'a sector no track has was read')
    r = m.go('disk', 3, 3, 11, 0x8000)
    ck(r[0] == 1 and r[2] == 1 and r[3] == 0x030D and r[4] == 0x8200, 'past the end of the image: %s' % (r,))
    ck(not m.bad, 'card calls: %s' % m.bad[:3])
    for short in (0, 100, 64 * 256 + 1):                            # a power cut while it grew
        files['SAVED.TRD'] = b'\x11' * short
        ck(m.go('save', 18, 4, 1, 0x6000)[0] == 0 and files['SAVED.TRD'] == (b'\x11' * short)[:64 * 256].ljust(64 * 256, b'\0') + want,
           'a save into a file of %d bytes: %d' % (short, len(files['SAVED.TRD'])))
    ck(m.go('saved', 3, 5, 1, 0x8000)[0] == 0 and read(0x8000, 0x300) == want[0x1000:] + bytes(0x100), 'a read over the end of the saves')
    m = _Next({})
    ck(m.go('disk', 1, 0, 1, 0x8000)[0] == 1, 'a disk image that is not there')
    ck(m.go('saved', 2, 0, 16, 0x8000)[::2] == (0, 0, 0x8200) and not any(read(0x8000, 512)) and not m.files and not m.bad, 'saves that are not there')
    m = _Next({'LEVELS.TRD': disk}, fail_write=True)
    ck(m.go('save', 1, 0, 1, 0x8000)[0] == 1, 'a card that refuses a save is not told')
    m = _Next({'LEVELS.TRD': disk}, wreck=lambda q: [q.page(sdsave.MP).__setitem__(sdsave.OSCOPY_OFF + i, 0) for i in range(512)])
    m.go('disk', 1, 0, 1, 0x8000)
    ck(any('system' in str(x) for x in m.bad), 'the start-up\'s copy left out is not caught')
    for what, args in (('a long name', ('LEVELSTWO.TRD', 'S.TRD')), ('one name twice', ('A.TRD', 'A.TRD'))):
        try:
            page(*args)
            bad.append('diskcard: %s was accepted' % what)
        except ValueError:
            pass
    p = tailplace.PlainAltrom()
    p.extra_banks = {sdsave.MP_BANK: b''}
    try:
        install(p, 'A.TRD', 'B.TRD')
        bad.append('diskcard: a bank of the engine\'s was overwritten')
    except ValueError:
        pass
    return bad


if __name__ == '__main__':
    problems = selfcheck()
    print('\n'.join(problems) or 'diskcard selfcheck OK')
    raise SystemExit(1 if problems else 0)
