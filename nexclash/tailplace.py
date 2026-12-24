"""Where a new engine's start-up tail goes: the converter's own place when it finds one, else the tail restore
(card patch.tail-restore). No existing record depends on this module; existing engines keep their own calls.

  info = place(patch, snap)        at the END of patch.apply(snap), before extra_banks take patch.page
  print(line(info))                the build's `Tail` line; the record and games/<game>.md state info['why']
  problems = boot_check(nex, z80, patch[, nexload])   the matching boot check ([] = OK)

Rule. z80tonex.choose_tail_addr is asked first, exactly as convert() will ask it (same tail length, same printer
buffer rule): when it finds a place, nothing is changed and the build is byte-identical to one without this call.
When it refuses (stack in the top 16K and the printer buffer in use), the tail goes to FALLBACK =
0x5B00, the printer buffer, whatever it holds: bank 5 on every model (never paged out, never displayed, below
0xC000), above the system variables the ROM's IM 1 handler writes. enginekit.restore_tail then keeps the bytes the
tail overwrites in the alt ROM image after the register block and puts them back before the game's first
instruction, so no game memory has to be dead. Preconditions (refused with the reason otherwise): a 48K snapshot;
an alt ROM build (patch.altrom + patch.slot1 = (page, register block)) whose register block is the last thing in
patch.altrom, with ~95 bytes of the 48K ROM's 0xFF block (below 0x3D00) after it; not ram_slot1_after_alt.
"""
from . import z80tonex as zt
from .enginekit import restore_tail, restored_boot_check

CARD = 'patch.tail-restore'
FALLBACK = 0x5B00


def _length(p, s):
    """The tail's length as convert() measures it (z80tonex.convert's probe)."""
    alt = getattr(p, 'altrom', None)
    return len(zt.build_tail(s, 0x8000, getattr(p, 'slot1', None), alt is not None,
                             getattr(p, 'ram_slot1_after_alt', False))[0])


def _unfit(p, s):
    """Why the tail restore cannot be used for this patch and snapshot, or None."""
    alt, slot1 = getattr(p, 'altrom', None), getattr(p, 'slot1', None)
    if s.is128:
        return '128K snapshot (not proven: restored_boot_check compares bank 0 at 0xC000, and the register block ' \
               'is seen only with ROM 1 selected)'
    if alt is None or slot1 is None or getattr(p, 'page', None) is None:
        return 'not an alt ROM build (needs patch.altrom, patch.slot1 and patch.page; a plain conversion has none)'
    if getattr(p, 'ram_slot1_after_alt', False):
        return 'ram_slot1_after_alt: the tail is 4 bytes longer than the restore copies back'
    if alt[1] > slot1[1] + 20:
        return 'alt ROM bytes 0x%04X-0x%04X after the register block would be dropped (restore_tail ends ' \
               'patch.altrom after its own code)' % (slot1[1] + 20, alt[1] - 1)
    return None


def place(p, s, keep_printer_buffer=False):
    """Decide the tail's place for patch p and snapshot s (already patched by apply). keep_printer_buffer: the
    value the build passes to convert(). -> {'mode': 'converter' | 'engine' | 'restore', 'tail', 'length', 'why',
    'restore': (backup, end) in the alt ROM or None}; also kept as p.tail_place. Idempotent: apply() runs again on
    a fresh snapshot in the boot checks and repeats the same decision. Raises ValueError with the converter's
    refusal and the reason the restore does not fit."""
    done = getattr(p, 'tail_place', None)
    if done is not None:
        if done['mode'] == 'restore':
            restore_tail(p, s)
        return done
    n = _length(p, s)
    if getattr(p, 'tail_addr', None) is not None:
        info = {'mode': 'engine', 'tail': p.tail_addr, 'length': n, 'restore': None,
                'why': 'set by the engine (patch.tail_addr)'}
    else:
        avoid = bool(getattr(p, 'uses_printer_buffer', False)) or keep_printer_buffer
        try:
            addr, why = zt.choose_tail_addr(s, n, None, avoid)
            info = {'mode': 'converter', 'tail': addr, 'length': n, 'restore': None,
                    'why': 'the converter\'s choice: %s' % why}
        except ValueError as e:
            refused = str(e).split(';')[0]
            bad = _unfit(p, s)
            if bad is None and FALLBACK + n > 0x5C00:
                bad = 'a %d-byte tail does not fit the printer buffer' % n
            if bad:
                raise ValueError('%s; the tail restore (card %s) does not fit: %s' % (refused, CARD, bad)) from None
            p.tail_addr = FALLBACK
            try:
                restore_tail(p, s)
            except ValueError as e2:
                p.tail_addr = None
                raise ValueError('%s; the tail restore (card %s) does not fit: %s' % (refused, CARD, e2)) from None
            backup = p.slot1[1] + 20
            info = {'mode': 'restore', 'tail': FALLBACK, 'length': p.tail_restore_bytes,
                    'restore': (backup, p.altrom[1]),
                    'why': 'converter refused (%s); temporary at 0x%04X, put back from the alt ROM (0x%04X-0x%04X) '
                           'before the game starts (card %s)' % (refused, FALLBACK, backup, p.altrom[1] - 1, CARD)}
    p.tail_place = info
    return info


def line(info):
    """The build's report line for place()'s result."""
    return 'Tail     : %d bytes at 0x%04X - %s' % (info['length'], info['tail'], info['why'])


def boot_check(nex, z80, p, nexload=False):
    """The boot check that matches place()'s decision: restored_boot_check (every register and RAM 0x4000-0xFFFF,
    the tail's bytes too) for the restore, nextboot.check with the tail left out otherwise. -> problems"""
    from . import nextboot
    info = getattr(p, 'tail_place', None)
    if info is not None and info['mode'] == 'restore':
        return restored_boot_check(nex, z80, p, nexload=nexload)
    tail = (info['tail'], info['tail'] + info['length']) if info else None
    return nextboot.check(nex, z80, p, tail, nexload=nexload)


class PlainAltrom:
    """A plain build that carries Sinclair's ROM as alt ROM image 1 (as green_beret.PlainPatch) so that place() can
    use the tail restore: register block at 0x386E, nothing else changed. For an engine's plain output and for
    tests; the survey's and `nexclash.py convert`'s plain conversions stay without an alt ROM."""
    name = 'plain conversion (alt ROM = Sinclair\'s ROM, start-up tail placed by tailplace)'
    stub_extra = b''
    setup_call = None
    hook_page_data = b''
    sites = []
    uses_printer_buffer = False
    tail_addr = None
    PAGE, ORG = 24, 0x386E

    def __init__(self, keep_printer_buffer=False):
        self.keep_printer_buffer = keep_printer_buffer
        self.page = zt.rom48()[0x2000:0x4000]
        self.slot1 = (self.PAGE, self.ORG)
        self.altrom = (self.ORG, self.ORG + 20)
        self.extra_banks = {self.PAGE // 2: self.page + bytes(8192)}

    def apply(self, snap):
        self.info = place(self, snap)
        self.extra_banks = {self.PAGE // 2: self.page + bytes(8192)}


def _z80(path, sp, pc, iff, fill):
    """A made-up 48K .z80 (version 1, uncompressed): registers all different, RAM from fill(addr)."""
    h = bytearray(30)
    h[0:2], h[2:4], h[4:6] = b'\x12\x34', b'\x56\x78', b'\x9a\xbc'
    h[6:8], h[8:10], h[10], h[11], h[12] = pc.to_bytes(2, 'little'), sp.to_bytes(2, 'little'), 0x3F, 0x45, 0x02
    h[13:15], h[15:17], h[17:19], h[19:21], h[21:23] = b'\xde\xf0', b'\x11\x22', b'\x33\x44', b'\x55\x66', b'\x77\x88'
    h[23:25], h[25:27], h[27], h[28], h[29] = b'\x99\xaa', b'\xbb\xcc', iff, iff, 1
    open(path, 'wb').write(bytes(h) + bytes(fill(a) for a in range(0x4000, 0x10000)))


def selfcheck(work):
    """Golden checks on made-up snapshots written to `work`: the converter refuses SP 0xFFF0 + a used printer buffer;
    place() restores the tail at 0x5B00 and the boot equals the snapshot in every register and RAM byte (interrupts
    on and off); a backup byte broken in the alt ROM is caught; with SP 0x9000 the converter's place stands and the
    .nex is byte-identical to the same build without place(); a non-alt ROM patch is refused with the card id.
    -> list of failures (empty = OK)."""
    import copy
    import os
    bad = []
    fill = lambda a: 0 if a < 0x5B00 else (a * 7 + (a >> 8) + 3) & 255
    for iff in (1, 0):
        z80, nex = os.path.join(work, 'tp_hard%d.z80' % iff), os.path.join(work, 'tp_hard%d.nex' % iff)
        _z80(z80, 0xFFF0, 0x8000, iff, fill)
        try:
            zt.convert(z80, nex, quiet=True)
            bad.append('tailplace: the converter placed the tail for SP 0xFFF0 + a used printer buffer')
        except ValueError:
            pass
        p = PlainAltrom()
        zt.convert(z80, nex, quiet=True, patch=p)
        if p.info['mode'] != 'restore' or p.info['tail'] != FALLBACK or CARD not in line(p.info):
            bad.append('tailplace: no restore at 0x5B00 for the refused snapshot (%r)' % p.info)
        probs = boot_check(nex, z80, p)
        if probs:
            bad.append('tailplace: restored boot (iff %d) differs: %s' % (iff, str(probs)[:160]))
    broken = copy.deepcopy(PlainAltrom())

    def apply_broken(snap, b=broken):
        PlainAltrom.apply(b, snap)
        pg = bytearray(b.page)
        pg[b.info['restore'][0] + 3 - 0x2000] ^= 0xFF
        b.page = bytes(pg)
        b.extra_banks = {b.PAGE // 2: b.page + bytes(8192)}
    broken.apply = apply_broken
    zt.convert(z80, os.path.join(work, 'tp_broken.nex'), quiet=True, patch=broken)
    probs = restored_boot_check(os.path.join(work, 'tp_broken.nex'), z80, PlainAltrom())
    if not any('RAM' in str(x) and '5B03' in str(x) for x in probs):
        bad.append('tailplace: a broken backup byte was not caught (%s)' % str(probs)[:160])
    easy = os.path.join(work, 'tp_easy.z80')
    _z80(easy, 0x9000, 0x8000, 1, fill)
    a, b = PlainAltrom(), PlainAltrom()
    b.apply = lambda snap, q=b: None
    zt.convert(easy, os.path.join(work, 'tp_easy_a.nex'), quiet=True, patch=a)
    zt.convert(easy, os.path.join(work, 'tp_easy_b.nex'), quiet=True, patch=b)
    same = open(os.path.join(work, 'tp_easy_a.nex'), 'rb').read() == open(os.path.join(work, 'tp_easy_b.nex'), 'rb').read()
    if a.info['mode'] != 'converter' or not same or boot_check(os.path.join(work, 'tp_easy_a.nex'), easy, a):
        bad.append('tailplace: the converter\'s place was not kept byte-identical (%r, same %s)' % (a.info, same))

    # the ROM under the start. In BASIC's PAUSE, back into the statement loop (Marsport): the plain build brings Sinclair's ROM and boots; made
    # without it the boot check refuses it. BASIC's addresses only under the game's own, or a ROM routine that returns into RAM: byte for byte as
    # ever, and the first is said. A record that asks for the ROM gets it
    def start(name, pc, words):
        path = os.path.join(work, 'tp_rom_%s.z80' % name)
        stack = b''.join(w.to_bytes(2, 'little') for w in words)
        _z80(path, 0x9000, pc, 1, lambda q: stack[q - 0x9000] if 0x9000 <= q < 0x9000 + len(stack) else 0 if q < 0x5C00 else 0xC9 if 0x9000 <= q < 0x9040 else fill(q))
        return path

    def made(path, tag, asked=None, blind=False):
        nex, ask, see = path[:-4] + tag + '.nex', zt.PLAIN_ROM, zt.rom_start
        zt.PLAIN_ROM, zt.rom_start = asked, (lambda s: ([], [])) if blind else see
        try:
            c = zt.convert(path, nex, quiet=True)
        finally:
            zt.PLAIN_ROM, zt.rom_start = ask, see
        with open(nex, 'rb') as f:
            data = f.read()
        zt.PLAIN_ROM = asked
        try:
            return (data, nextboot.check(nex, path, None, (c[1], c[1] + len(c[2]))), nextboot.boot(nex, zt.Z80Snapshot(path).pc)['nr'].get(0x8C, 0),
                    nextboot.rom_paths([nex], [], z80=path)[nex])
        finally:
            zt.PLAIN_ROM = ask
    from . import nextboot
    for name, pc, words, note in (('basic', 0x1F3D, (0x1B76, 0x1303, 0x3E00), 'must bring'), ('under', 0x8000, (0x8010, 0x2D2B, 0x1B76, 0x1303), 'only if the game itself'),
                                  ('beep', 0x03D6, (0x8010, 0x8020), 'None'), ('interrupt', 0x0038, (0x1F3E, 0x1B76, 0x1303), 'must bring'),
                                  ('saved', 0x0A8D, (0x0A7A, 0x15FE, 0x2758, 0x9BD2), 'None'),
                                  ('registers', 0x0039, (0x155C, 0x0B10, 0x8020), 'None'), ('under registers', 0x004D, (0x155C, 0x155C, 0x155C, 0x155C, 0x1F3E, 0x1B76), 'must bring')):
        path = start(name, pc, words)
        now, old, need = made(path, '_a'), made(path, '_b', blind=True), note == 'must bring'
        refused = any('no ROM of its own' in str(x) for x in old[1])
        if note not in str(zt.rom_note(zt.Z80Snapshot(path))) or now[1] or (now[0] == old[0]) == need or bool(now[2] & 0x80) != need or refused != need:
            bad.append('tailplace: a start in the ROM (%s): %s; boot %s, $8C %02X; without the ROM: same %s, %s' % (
                name, zt.rom_note(zt.Z80Snapshot(path)), now[1][:2], now[2], now[0] == old[0], old[1][:2]))
        said = lambda x: (bool(x[3][2]), 'MISMATCH' in ' '.join(x[3][1]), note in ' '.join(x[3][1]))          # noqa: E731
        if said(old) != (need, need, note != 'None') or said(now) != (False, False, not need and note != 'None'):
            bad.append('tailplace: rom_paths on a start in the ROM (%s): with the rule %s, without %s' % (name, now[3][1:3], old[3][1:3]))
    # hooks in the alternate ROM on code that BASIC still runs on its way into the game (its interrupt's key scan, the statement loop's calls): refused,
    # though every return address on the stack is in place; hooks where the original never comes: not
    path = start('hooks', 0x1F3D, (0x1B76, 0x1303, 0x3E00))
    ran = sorted(a for k, a in nextboot.start_path(path) if 0x2000 <= a < 0x3800)
    free = next(a for a in range(0x2800, 0x3800) if not any(a - 4 < b < a + 20 for b in ran))
    for at, want in ((ran[0], True), (free, False)):
        p, nex = PlainAltrom(), path[:-4] + '_h%d.nex' % want
        page = bytearray(p.page)
        page[at - 0x2000:at - 0x2000 + 4] = b'\xC9\xC9\xC9\xC9'
        p.page, p.altrom, p.sinclair_rom = bytes(page), (0x2000, 0x3D00), True
        p.extra_banks = {p.PAGE // 2: p.page + bytes(8192)}
        zt.convert(path, nex, quiet=True, patch=p)
        got = nextboot.rom_missing(nex, zt.Z80Snapshot(path), z80=path)
        said = nextboot.rom_paths([nex], [], z80=path)[nex]
        if bool(got) != want or bool(said[2]) != want or want and 'places in the ROM where the build has other code' not in got[0]:
            bad.append('tailplace: hooks at 0x%04X under BASIC: %s; %s' % (at, got, said[1:3]))
    # under a record's pin (the alternate ROM filled from the machine's) the plain build still gets Sinclair's; one filled so is refused like none
    path, fill_, zt.ALTROM_FILL = start('basic', 0x1F3D, (0x1B76, 0x1303, 0x3E00)), zt.ALTROM_FILL, 'rom3'
    try:
        pinned, nex = made(path, '_p'), path[:-4] + '_q.nex'
        p = PlainAltrom()
        zt.convert(path, nex, quiet=True, patch=p)
        filled = nextboot.rom_missing(nex, zt.Z80Snapshot(path))
    finally:
        zt.ALTROM_FILL = fill_
    if pinned[1] or nextboot.rom_missing(path[:-4] + '_p.nex', zt.Z80Snapshot(path)) or not filled or not filled[1]:
        bad.append('tailplace: the ROM under a pin: boot %s; filled from the machine\'s ROM: %s' % (pinned[1][:2], filled))
    asked = made(start('asked', 0x8000, (0x8010,)), '_c', 'sinclair')
    if asked[1] or not asked[2] & 0x80:
        bad.append('tailplace: a record that asks for the ROM: boot %s, $8C %02X' % (asked[1][:2], asked[2]))
    try:
        made(start('asked', 0x8000, (0x8010,)), '_d', 'any')
        bad.append('tailplace: a record with another word for the ROM was taken')
    except ValueError:
        pass

    class NoAlt:
        uses_printer_buffer, tail_addr, altrom, slot1 = False, None, None, None
    try:
        place(NoAlt(), zt.Z80Snapshot(z80))
        bad.append('tailplace: a patch without an alt ROM was not refused')
    except ValueError as e:
        if CARD not in str(e) or 'alt ROM' not in str(e):
            bad.append('tailplace: refusal does not name the card and the reason: %s' % e)
    return bad
