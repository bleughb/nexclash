"""The engine kit: the plumbing every engine repeats around its game, in one place.

An engine keeps its own functions with the names docs/ENGINE_CONTRACT.md requires (`load_profile`, `is_<game>`, ...)
as short functions that call the kit; nothing here knows a game by name. Both helpers are driven by the game's
profile JSON (docs/profiles/<name>.json).

  load_profile(name)                       the profile as a dict
  signature_matches(snap, profile, machine='48K')   is this snapshot the game the profile describes?

Call them like this:

    def load_profile():
        return enginekit.load_profile('chuckie_egg')

    def is_chuckie(snap):
        try:
            return enginekit.signature_matches(snap, load_profile(), '48K')
        except FileNotFoundError:
            return False

Profile signature: {"addr": 40000, "bytes": "<hex>"}. The keys "address" for "addr" and "hex" for "bytes" are
accepted too (profiles of both spellings exist). `python -m nexclash.enginekit` runs selfcheck().
"""
import json
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
PROFILE_DIRS = (os.path.join(_HERE, '..', 'docs', 'profiles'), _HERE)   # the repo, then a packaged copy beside the modules


def load_profile(name):
    """The profile docs/profiles/<name>.json (else <name>.json beside the modules) as a dict.
    Input: the profile's file name without .json. Output: the parsed JSON. Fails with FileNotFoundError when
    neither file exists, and with ValueError (json) when the file is not valid JSON; never returns a default."""
    for d in PROFILE_DIRS:
        p = os.path.join(d, name + '.json')
        if os.path.exists(p):
            with open(p, encoding='utf-8') as f:
                return json.load(f)
    raise FileNotFoundError('%s.json profile not found' % name)


def signature_matches(snap, profile, machine='48K'):
    """True when snap is `machine` ('48K' or '128K') and its memory holds the profile's signature bytes at the
    signature address. Inputs: a snapshot with .machine and .memory (the 64K address space), the profile dict
    from load_profile(), the machine type the game runs on. Output: bool. A snapshot of another machine type,
    or too short to hold the bytes, gives False. A profile without a usable "signature" raises KeyError (a broken
    profile is a bug to see, not a game to skip)."""
    if getattr(snap, 'machine', None) != machine:
        return False
    sg = profile['signature']
    addr = sg['addr'] if 'addr' in sg else sg['address']
    sig = bytes.fromhex(sg['bytes'] if 'bytes' in sg else sg['hex'])
    return bytes(snap.memory[addr:addr + len(sig)]) == sig


def peek(snap):
    """-> read(addr): one byte of the snapshot's memory at a 64K address (0x4000-0xFFFF), for detectors. Inputs: a
    SkoolKit snapshot (.memory with .banks), a nexclash Z80Snapshot (.banks) or anything with .ram(-1). A SkoolKit
    snapshot is read through its address space: which bank number holds 0xC000 in a 48K snapshot differs between
    SkoolKit versions (10.1: bank 0; 10.2: bank 1), the address space does not."""
    mem = getattr(snap, 'memory', None)
    if getattr(mem, 'banks', None) is not None:
        return lambda a: mem[a]
    banks = getattr(snap, 'banks', None)
    if banks is not None:
        return lambda a: banks[{1: 5, 2: 2, 3: 0}[a >> 14]][a & 16383]
    ram = snap.ram(-1)
    return lambda a: ram[a - 16384]


def selfcheck():
    """Unit checks of the two helpers on synthetic snapshots and profiles. -> list of failures (empty = OK)."""
    bad = []

    class Snap:
        def __init__(self, machine, at, data):
            self.machine = machine
            self.memory = bytearray(0x10000)
            self.memory[at:at + len(data)] = data

    prof = {'signature': {'addr': 0x8000, 'bytes': 'cafe01'}}
    alt = {'signature': {'address': 0x8000, 'hex': 'cafe01'}}
    for what, got, want in (
            ('a matching signature', signature_matches(Snap('48K', 0x8000, b'\xca\xfe\x01'), prof), True),
            ('the alternative key spelling', signature_matches(Snap('48K', 0x8000, b'\xca\xfe\x01'), alt), True),
            ('a different signature', signature_matches(Snap('48K', 0x8000, b'\xca\xfe\x02'), prof), False),
            ('signature at another address', signature_matches(Snap('48K', 0x8100, b'\xca\xfe\x01'), prof), False),
            ('the wrong machine type', signature_matches(Snap('128K', 0x8000, b'\xca\xfe\x01'), prof), False),
            ('128K asked for and present', signature_matches(Snap('128K', 0x8000, b'\xca\xfe\x01'), prof, '128K'), True),
            ('a signature past the end of memory',
             signature_matches(Snap('48K', 0, b''), {'signature': {'addr': 0xFFFF, 'bytes': 'cafe01'}}), False)):
        if got is not want:
            bad.append('enginekit: %s gave %r' % (what, got))
    try:
        signature_matches(Snap('48K', 0, b''), {})
        bad.append('enginekit: a profile without a signature did not raise KeyError')
    except KeyError:
        pass
    try:
        load_profile('no_such_game_profile')
        bad.append('enginekit: a missing profile did not raise FileNotFoundError')
    except FileNotFoundError:
        pass
    p = load_profile('chuckie_egg')
    if not signature_matches(Snap('48K', p['signature']['addr'], bytes.fromhex(p['signature']['bytes'])), p):
        bad.append('enginekit: the shipped chuckie_egg profile does not match its own signature')
    return bad


if __name__ == '__main__':
    problems = selfcheck()
    print('\n'.join(problems) or 'enginekit selfcheck OK')
    raise SystemExit(1 if problems else 0)
from pathlib import Path


def with_screen(src, dst, screen):
    """dst = the .nex src with the loading screen in the file (header byte 10 = 2: a ULA screen after the header)."""
    raw = bytearray(Path(src).read_bytes())
    if raw[10] != 0 or len(screen) != 6912:
        raise ValueError("with_screen: expected a .nex without a screen and a 6,912-byte loading screen")
    raw[10] = 2
    Path(dst).write_bytes(bytes(raw[:512]) + screen + bytes(raw[512:]))


def loading_nex(nex, screen):
    """A built .nex -> the same with the loading screen in the NEX file (header byte 10 = 2), as the published .nxc."""
    if len(screen) != 6912 or nex[10] != 0:
        raise ValueError('Expected a .nex without a screen and a 6,912-byte loading screen')
    head = bytearray(nex[:512])
    head[10] = 2
    return bytes(head) + screen + nex[512:]


def restored_boot_check(path, z80, patch, nexload=False):
    """Boot the .nex on through the tail's restore (restore_tail) to the snapshot's own PC, and compare every register
    and RAM 0x4000-0xFFFF, the tail's bytes too, with the snapshot (its sites patched). nextboot.check stops at the
    restore's entry and leaves the tail out. -> problems"""
    import copy
    from . import z80tonex as zt, nextboot
    s = zt.Z80Snapshot(z80)
    p = copy.deepcopy(patch)
    p.apply(s)
    pc0 = getattr(p, 'original_pc', s.pc)
    try:
        st = nextboot.boot(path, pc0, nexload=nexload, sysrom=nextboot.system_rom3()[0])
    except (ValueError, RuntimeError) as e:
        return [('boot never reached the game start', '%04X' % pc0, str(e)[:120])]
    R, mem = st['R'], st['mem']
    w = lambda h, l: R[h] * 256 + R[l]
    got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11),
           "BC'": w(18, 19), "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14],
           'IM': R[27], 'IFF': R[26]}
    exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy,
           "BC'": s.bc_, "DE'": s.de_, "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i,
           'IM': s.im, 'IFF': s.iff1}
    bad = [('register at the game start', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
    ram = s.banks[5] + s.banks[2] + s.banks[0]
    diffs = [a for a in range(0x4000, 0x10000) if mem[a] != ram[a - 0x4000]]
    if diffs:
        bad.append(('RAM at the game start differs (the tail too)', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


def restore_tail(p, s):
    """The start-up tail puts the snapshot's bytes back before the game starts. TAIL_ADDR is a scenery-buffer row that
    the screen copier (0xA9C7) reads before the game writes it, at the start of play (nextboot.rom_paths: 0 to 26
    frames of the tail's bytes on screen). As Alien 8's: the tail jumps to code in the alt ROM image's free span after
    the register block, which copies the backup over the tail and runs the tail's register restore again, so no game
    memory is assumed dead. Call before extra_banks takes p.page; idempotent (check() applies a copy again)."""
    from . import z80tonex as zt
    from .build import rom48
    tail, _, restore, _ = zt.build_tail(s, p.tail_addr, p.slot1, True)
    backup = p.slot1[1] + 20
    entry = backup + len(tail)
    code = (b'\xF3\x21' + zt.w16(backup) + b'\x11' + zt.w16(p.tail_addr) + b'\x01' + zt.w16(len(tail)) + b'\xED\xB0'
            + tail[restore:])
    end = entry + len(code)
    if end > 0x3D00 or set(rom48()[backup:end]) != {0xFF}:
        raise ValueError('tail restore 0x%04X-0x%04X is not in the 48K ROM\'s free span' % (backup, end))
    page = bytearray(p.page)
    page[backup - 0x2000:entry - 0x2000] = bytes(s.read(p.tail_addr + i) for i in range(len(tail)))
    page[entry - 0x2000:end - 0x2000] = code
    p.page = bytes(page)
    p.altrom = (p.altrom[0], end)
    p.original_pc, p.tail_restore_bytes, s.pc = s.pc, len(tail), entry
