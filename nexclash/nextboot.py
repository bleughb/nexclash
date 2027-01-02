"""Simulated Next boot of a .nex built by z80tonex: runs the stub, the alt ROM fill (if any) and the
start-up tail on a model of the Next memory system until the snapshot PC, then checks the result.

Model (Part A facts only): 8K pages; MMU slots 0-7 via NEXTREG $50-$57, $FF in slot 0/1 = ROM;
an unlocked paging write remaps slots 0/1 to ROM and 6/7 to the 7FFD bank (the port decoded as a Next
does, paging_port; 1FFD bit 0 = the +3's all-RAM maps); 7FFD bit 5 locks
paging, NEXTREG $08 bit 7 = 1 unlocks it; ROM number = 1FFD bit 2 (hi) + 7FFD bit 4 (lo);
alt ROM $8C: bit 7 enable, bit 6 write mode (reads ROM, writes alt), image = ROM number bit 0.
NEX launch state: paging UNLOCKED (every hardware-tested build pages with legacy writes without
unlocking first) and ROM 0 selected (worst case: the stub must select ROM3 itself). Only ROM3 (48K
BASIC) is modelled (ROMs 0-2 too when the 64K enNextZX.rom is given); reading another ROM fails the check.
NR 0x1E/0x1F read a line counter that steps one line per NR 0x1F read (raster()), so a set-up's wait on the
raster line (a loading picture's hold) ends; no key is ever pressed. The NEX entry bank is ignored: the boot
starts at bank 10's stub, so a _loading.nex's picture stub is not run here (its engine's loading_check runs it).

The system ROM3 is what the Next really has (docs/REFACTOR.md 7): ROM3 of NextZXOS's enNextZX.rom
(enNextLG.rom's ROM3 is byte-identical), from the file named by $NEXCLASH_NEXT_ROM or `--next-rom PATH`
(the whole 64K enNextZX.rom, or its 16K ROM3; never in this repo: copy it from your card,
MACHINES/NEXT/enNextZX.rom). Without it Sinclair's ROM stands in and rom_model() says so. Verifiers
take the alt ROM image from alt_image(patch): what the stub leaves there, over that ROM3.

    python -m nexclash.nextboot GAME_sprites.nex GAME.z80 [PATCHED_REFERENCE_UNUSED]
"""
import hashlib
import json
import os
import re
import sys
from .sk import _rw_simulator
from . import z80tonex as zt
from .build import rom48


def nex_screen_size(flags):
    """Bytes between a .nex header and its first bank, from header byte 10 (as NEXLOAD and nxc.screen_size read
    them): a 512-byte palette unless bit 7 or a ULA / hi-res / hi-colour screen, then each screen. 0 = none."""
    if not flags:
        return 0
    if flags & 0x60:
        raise ValueError('a .nex V1.3 loading screen (byte 10 bit 5 or 6) is not modelled')
    sizes = ((1, 49152), (2, 6912), (4, 12288), (8, 12288), (16, 12288))
    return (0 if flags & 0x9A else 512) + sum(n for bit, n in sizes if flags & bit)


def load_nex(path):
    d = open(path, 'rb').read()
    present = [b for b in range(112) if d[18 + b]]
    banks, off = {}, 512 + nex_screen_size(d[10])     # a header loading screen (Beyond the Ice Palace) comes first
    for b in zt.BANK_FILE_ORDER:
        if b in present:
            banks[b] = d[off:off + 16384]
            off += 16384
    return banks, d[12] | d[13] << 8, d[14] | d[15] << 8


NEXT_ROM = None             # set by `nexclash.py ... --next-rom PATH`; else $NEXCLASH_NEXT_ROM
_ROM3 = {}


def next_rom(required=False, beside=None, legacy=False):
    """The NextZXOS ROM path: the explicit override (--next-rom, else $NEXCLASH_NEXT_ROM), else None. legacy=True: the
    override may also be the older $NEXCLASH_ROM3 (the verifiers' ROM3 model still reads it). required=True: else the
    ROM staged beside the game file `beside` (selftest stages the record's input there, possibly from a folder other
    than $NEXCLASH_REFERENCE), else reference/_common/enNextZX.rom via common.common_file (MD5-checked, missing ->
    where to get and place it). Games that model Sinclair's ROM without an override keep it (system_rom3)."""
    path = NEXT_ROM or os.environ.get('NEXCLASH_NEXT_ROM')
    if not path and legacy:
        path = os.environ.get('NEXCLASH_ROM3')
    if path or not required:
        return path
    if beside:
        staged = os.path.join(os.path.dirname(os.path.abspath(beside)), 'enNextZX.rom')
        if os.path.isfile(staged):
            return staged
    from . import common
    return common.common_file('enNextZX.rom')


def system_rom3():
    """-> (16K ROM3 the Next pages as ROM 3, label). NextZXOS's when a path is given, else Sinclair's."""
    import hashlib
    import os
    path = next_rom()
    if path not in _ROM3:
        if not path:
            _ROM3[path] = (rom48(), "Sinclair's 48K ROM (no --next-rom / NEXCLASH_NEXT_ROM: NextZXOS's ROM3 NOT modelled)")
        else:
            d = open(path, 'rb').read()
            if len(d) not in (16384, 65536):
                raise ValueError('%s: %d bytes; want enNextZX.rom (64K) or its ROM3 (16K)' % (path, len(d)))
            _ROM3[path] = (d[-16384:], 'ROM3 of %s (file md5 %s)' % (os.path.basename(path), hashlib.md5(d).hexdigest()[:8]))
    return _ROM3[path]


def rom_model():
    """One report line: which ROM3 the boot model and the verifiers use."""
    return system_rom3()[1]


def alt_image(patch, sysrom=None):
    """Alt ROM image 1 as the stub leaves it on the Next (z80tonex.altrom_fill): Sinclair's ROM (the
    whole-image fill) or the system ROM3 (old builds: `--altrom-fill rom3`), then the build's bytes
    lo..hi from patch.page and patch.altrom_low. The shared base of every verifier's alt ROM model:
    bytes outside lo..hi are what the Next has, not the page's (BRIEFING C2 #5)."""
    lo, hi = patch.altrom
    rom3 = sysrom or system_rom3()[0]
    img = bytearray(zt.whole_rom(patch)) if zt.altrom_whole(patch) else zt.rom3_fixups(bytearray(rom3), rom3)
    img[lo:hi] = patch.page[lo - 0x2000:hi - 0x2000]
    if getattr(patch, 'altrom_low', None):
        img[0:0x2000] = patch.altrom_low[1]
    return img


def system_roms():
    """NextZXOS's four ROMs (enNextZX.rom, 64K) when given, else None (only ROM3 is modelled)."""
    import os
    path = next_rom()
    if path and os.path.getsize(path) == 65536:
        d = open(path, 'rb').read()
        return [d[k * 16384:(k + 1) * 16384] for k in range(4)]
    return None


def system_rom0():
    """-> (16K ROM 0 the Next pages as ROM 0, label): NextZXOS's (the first 16K of the 64K file) when
    given, else the 128K ROM 0 (SkoolKit's) stands in."""
    import os
    path = next_rom()
    if path and os.path.getsize(path) == 65536:
        return open(path, 'rb').read()[:16384], 'ROM0 of %s' % os.path.basename(path)
    return zt.rom128_0(), 'the 128K ROM 0 (NextZXOS ROM0 NOT modelled)'


def alt_image0(patch, rom0=None):
    """Alt ROM image 0 as the Next holds it: the 128K ROM 0 + the build's bytes (z80tonex.altrom0), or for
    an older build its setup's copy of the Next's ROM 0 + the hook bytes lo..hi (Target Renegade)."""
    a0 = zt.altrom0(patch)
    lo, hi = a0 or patch.altrom
    img = bytearray(zt.rom128_0() if a0 else (rom0 or system_rom0()[0]))
    img[lo:hi] = patch.page[lo - 0x2000:hi - 0x2000]
    return img


def rom_view(patch, sysrom=None):
    """What the game sees at 0x0000-0x3FFF on the Next once the tail has run: the alt ROM image
    (alt_image), or for a slot-1 build the system ROM3's 0x0000-0x1FFF + its RAM page, or the ROM3."""
    rom = sysrom or system_rom3()[0]
    if getattr(patch, 'altrom', None):
        image = alt_image(patch, rom)
        if getattr(patch, 'ram_slot1_after_alt', False):
            image[0x2000:0x4000] = patch.page
        return image
    if getattr(patch, 'slot1', None) is not None and getattr(patch, 'page', None) is not None:
        return bytearray(rom[0:0x2000]) + bytearray(patch.page)
    return bytearray(rom)


def start_pc(nex):
    """The snapshot PC a built .nex jumps to (tail_of)."""
    return tail_of(nex)[0]


RECORDS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'records')


def record_start(nex):
    """The record's `start_pc` for this build (docs/ENGINE_CONTRACT.md Record), or None. The record is the one whose
    plain output's name, the longest, begins the file's; the plain build itself starts at the snapshot's PC."""
    name, best = os.path.basename(str(nex)), ('', None)
    for f in os.listdir(RECORDS) if os.path.isdir(RECORDS) else ():
        if not f.endswith('.json'):
            continue
        with open(os.path.join(RECORDS, f), encoding='utf-8') as h:
            rec = json.load(h)
        plain = ((rec.get('outputs') or {}).get('plain') or {}).get('file') or f[:-5] + '.nex'
        stem = plain[:-4]
        if name.startswith(stem + '_') and len(stem) > len(best[0]):
            best = stem, rec.get('start_pc')
    return None if best[1] is None else int(best[1], 0)


def own_start(nex, pc):
    """Where the boot of a finished build ends: the record's `start_pc` for a build that starts elsewhere than the
    snapshot's PC on purpose, else pc. The build's start-up tail must jump there, or into code of its own below
    0x4000 that does (handover); boot() raises when it never gets there."""
    to = record_start(nex)
    if to is None:
        return pc
    jumps = start_pc(nex)
    if jumps != to and jumps >= 0x4000:
        raise RuntimeError('boot: the record\'s start_pc is 0x%04X, %s jumps to 0x%04X' % (to, os.path.basename(str(nex)), jumps))
    return to


def handover(step, R, via, to):
    """boot() for a stated start whose tail jumps to `via`, the build's own code below 0x4000: run there, then on until
    the program leaves 0x0000-0x3FFF, which must be at `to`."""
    for wanted in (lambda: R[24] == via, lambda: R[24] >= 0x4000):
        for _ in range(START_STEPS):
            if wanted():
                break
            step()
        else:
            raise RuntimeError('boot: the hand-over to the record\'s start_pc 0x%04X never came' % to)
    if R[24] != to:
        raise RuntimeError('boot: the record\'s start_pc is 0x%04X, the build\'s own start-up code goes to 0x%04X' % (to, R[24]))


def tail_of(nex):
    """-> (snapshot PC, tail address, tail length) of a built .nex: the tail's JP (z80tonex.build_tail; the
    stub copies the tail with LD DE,tail / LD BC,len / LDIR / LD (tail+p3),A / JP tail, its bytes after)."""
    banks, _, _ = load_nex(nex)
    st = banks[zt.STUB_BANK][:0x1000]
    for i in range(len(st) - 14):
        if st[i] == 0x11 and st[i + 3] == 0x01 and st[i + 6:i + 8] == b'\xED\xB0' and st[i + 8] == 0x32 \
                and st[i + 11] == 0xC3 and st[i + 12:i + 14] == st[i + 1:i + 3]:
            n = st[i + 4] | st[i + 5] << 8
            t = st[i + 14:i + 14 + n]
            for k in (n - 3, n - 23):                       # compact tail / tail + its 20-byte register block
                if k > 0 and t[k] == 0xC3:
                    return t[k + 1] | t[k + 2] << 8, st[i + 1] | st[i + 2] << 8, n
    for i in range(len(st) - 8):                            # tail in alt ROM image 1 (z80tonex tail_in_rom):
        if st[i:i + 6] == b'\x5F\xED\x91\x8C\x80\xC3':      # LD E,A / NEXTREG $8C,$80 / JP tail, tail bytes after
            ta = st[i + 6] | st[i + 7] << 8
            j = st.find(b'\x11' + (0xE000 + ta - 0x2000).to_bytes(2, 'little') + b'\x01')
            if ta < 0x4000 and j >= 0:
                n = st[j + 4] | st[j + 5] << 8
                t = st[i + 8:i + 8 + n]
                if n > 3 and t[n - 3] == 0xC3:
                    return t[n - 2] | t[n - 1] << 8, ta, n
                if n > 8 and t[n - 8] == 0x31 and t[n - 5:n - 1] == b'\xFB\xED\x91\x8E':   # ROM 0's RET next
                    sp = (t[n - 7] | t[n - 6] << 8) + 2                                 # (tail_in_rom0): the
                    b7 = t[t.find(b'\x01\xFD\x7F\x3E') + 4] & 7                         # PC below the SP
                    nb = load_nex(nex)[0]
                    rd = lambda a: nb[{0x4000: 5, 0x8000: 2, 0xC000: b7}[a & 0xC000]][a & 0x3FFF]
                    return rd(sp - 2) | rd(sp - 1) << 8, ta, n
    raise ValueError('%s: no z80tonex start-up tail found' % nex)


def boot_restores(nex, tail_pc, z80, sysrom=None):
    """A build whose start-up tail jumps to its own boot code instead of the game (the patch moved the snapshot PC:
    Beyond the Ice Palace's boot_resume puts 0x5B00-0x5BFF back): the addresses 0x5B00-0xBFFF holding the snapshot's
    bytes when the game starts, booted as NEXLOAD leaves the printer buffer. Empty when the tail jumps straight to the
    game (every other build: nothing changes for it) or that boot does not reach the snapshot's PC."""
    if z80 is None:
        return set()
    snap = zt.load_snapshot(z80)                 # the run's start state may be a .szx / .sna (the_sentinel B1)
    if snap.pc == tail_pc:
        return set()
    try:
        st = boot(nex, snap.pc, sysrom=sysrom, nexload=True, after=_tail_addr(nex))
    except (ValueError, RuntimeError):
        return set()
    return {a for a in range(0x5B00, 0xC000) if st['mem'][a] == snap.read(a)}


PROOF_STATE = re.compile(r'(finish_proof_\d+|_section_[1-9]\d*)\.rzx$')     # recordings that start mid-game: nexclash.finproof's states, longrec's sections


def _rom0_known(lost, known):
    """ROM 0 addresses run that a build lacks -> (those the record's rom_paths_known names with image "rom0", the rest:
    faults). A name of its own: an image number would also take the differing data reads at those addresses."""
    named = [a for a in lost if any(i == 'rom0' and lo <= a <= hi for i, lo, hi, _why in known)]
    return named, [a for a in lost if a not in set(named)]


def rom_paths(nexes, rzxs, stop=None, sysrom=None, z80=None, known=(), start_pc=None, unpacked_pc=None,
              read_image=None):
    """Every ROM byte the ORIGINAL game runs or reads in its recordings, against what each built .nex
    gives it on the Next: the .nex booted over the system ROM3 (system_rom3(): NextZXOS's when given) to
    the game start - its alt ROM images, slot-1 page or the ROM3 itself. The per-event verifiers run
    patched code only from a hook to its return, so a ROM path outside the hooks (IM 1, a ROM print) never
    runs there: Starquake's UDG print into the hooks passed them. One replay per recording for all builds
    (_observe_all: the recordings side by side, an unchanged recording's replay cached by content).
    -> {nex: (kind, lines, faults, coverage)}: kind 'alt' / 'slot1' / 'plain' ('boot': the .nex never reached the
    game start in boot(), a BOOT FAILED line, nothing replayed); coverage {recording: {frames, of, how, desync, rom1}}:
    how 'as recorded', 'last frame' (its port readings run out in the recording's last frame) or 'partial' (the
    replay desyncs earlier: frames 1..frames checked, said in the lines; never a raise); rom1 '48K' when a 128K
    recording keeps sync only on Sinclair's 48K ROM as ROM 1 (Knight Tyme), which the check then compares with;
    segments True when it keeps sync only with each segment started from its own snapshot (kt_rooms 48, Spellbound's
    t_rooms 57: a room per segment). On SkoolKit's 128K ROM 1 its keypad code (0x386E-0x3CFF) is listed,
    not compared, while it runs (the Next's ROM 3 has none: its fetches and its own reads, PC inside it); its call sites
    (0x004B ...) against the 48K ROM's bytes; game code reading those bytes as data is compared like any other read. faults = ROM addresses the game RUNS
    whose byte differs on the Next ('alt' / 'slot1': the build owns that ROM, each is a fault; 'plain':
    the Next's own ROM3 runs, reported only), and data reads of differing bytes: the Next's own ROM's (the byte
    equals NextZXOS's there: Target Renegade e0b246e3's sound data) or the build's (Way of the Exploding Fist: hook
    code over the ROM bytes the game reads as tables; the event verifiers run the game over the original ROM and never
    see it). Listed only: a build's byte read as the IM 2 vector by an interrupt, copied onto itself (a delay: LDIR with
    HL = DE), or read only by instructions the build replaced in RAM (_replaced: a hook stands there). A routine a hook skips over still counts: the record's
    rom_paths_known says why it is harmless. Also the start-up tail (z80tonex): its bytes stay in
    game RAM, so the game must never read one before writing it (Match Day: the trophy's attributes). With `stop` (a quick run) the tail alone is looked for in the
    rest of the recording too (_tail_rest): Batman the Caped Crusader's was read at frame 35,598, after every quick run's end.
    z80 (the build's snapshot): also the printer buffer bytes the .nex starts with differently, booted
    as NEXLOAD leaves it (NEXLOAD_PRINTER) - a warning: the stub puts it back only with
    keep_printer_buffer (BRIEFING C2 #36). A build whose tail jumps to its own boot code (boot_restores) is
    credited with the bytes that code puts back before the game starts: neither list holds those.
    unpacked_pc: boot a packed input through its installer to this game entry. Compare the
    startup tail with the original unpacker at the same boundary. Replay every recorded frame.
    start_pc: optional proven post-loader entry. Boot each NEX to this PC and begin ROM/tail
    observation only when the original replay reaches it. The engine must separately prove exact
    boot registers and game RAM there. A missing entry is INCOMPLETE, never silently skipped;
    the coverage records the excluded loader prefix. Default checks the entire recording.
    read_image(pc, address, memory, registers): optional alternate ROM image for a game data read
    inside a verified RAM switching thunk. None uses the normal paging selection.
    The comparison still uses the bytes the NEX actually installed in that image.
    known: [(image, lo, hi, why)] differences a game's record accepts (its "rom_paths_known": Knight Tyme's Bridge
    star map, read from alt image 0 = the Next's ROM 0): listed as KNOWN, not faults; any other is a MISMATCH."""
    from . import longrec
    builds, sysr = [], system_roms() or [None, None, None, sysrom or system_rom3()[0]]
    if sysrom is not None:
        sysr[3] = sysrom
    tails, out, restored = {}, {}, {}
    original_entry = None
    if unpacked_pc is not None:
        from skoolkit import CSimulator
        from skoolkit.snapshot import Snapshot
        from skoolkit.simutils import from_snapshot
        sim = from_snapshot(CSimulator, Snapshot.get(str(z80)))
        sim.run(stop=unpacked_pc)
        original_entry = sim.memory
    for nex in nexes:
        try:
            tails[nex] = tail_of(nex)
            entry = unpacked_pc if unpacked_pc is not None else (tails[nex][0] if start_pc is None else start_pc)
            st = boot(nex, entry, sysrom=sysrom or system_rom3()[0], nexload=z80 is not None,
                      after=tails[nex][1])
            if original_entry is None:
                restored[nex] = boot_restores(nex, tails[nex][0], z80, sysrom or system_rom3()[0])
            else:
                restored[nex] = {a for a in range(0x5b00, 0xc000) if st['mem'][a] == original_entry[a]}
        except (ValueError, RuntimeError) as e:          # no tail / the boot never reaches the game start
            out[nex] = ('boot', ['%s: BOOT FAILED in the Next model (%s): its ROM paths are not checked'
                                 % (os.path.basename(nex), e)], {'boot': str(e)}, {})
            continue
        alt_on = bool(st['nr'].get(0x8C, 0) & 0x80)
        kind = 'alt' if alt_on else ('slot1' if st['mmu'][1] != 0xFF else 'plain')
        builds.append((nex, kind, alt_on, st, bytes(st['mem'][a] for a in range(0x4000)), 2 if st['p1ffd'] & 4 else 0))
    # read_image is asked only on behalf of builds with alt ROM images (the others read the normal paging selection)
    read_image = read_image if any(alt_on for _n, _k, alt_on, *_x in builds) else None
    out.update({nex: (kind, [], {}, {}) for nex, kind, *_ in builds})
    if z80 is not None and unpacked_pc is None:                  # a build with no ROM of its own runs on whatever 48K ROM the machine has
        start = zt.load_snapshot(z80)
        for nex, kind, alt_on, *_ in builds:
            lacks = rom_missing(nex, start, tails[nex][0] if start_pc is None else start_pc, z80)
            if lacks:
                note, must = lacks
                out[nex][1].append('%s: %s%s' % (os.path.basename(nex), 'MISMATCH: ' * must, note))
                if must:
                    out[nex][2]['the start'] = [('start', (zt.rom_start(start)[0] or [start.pc])[0])]
    if not builds:
        return out
    o48, o128 = _roms()
    pbuf, state_of = {}, {b[0]: b[3] for b in builds}
    snap = None
    if z80 is not None:
        snap = zt.load_snapshot(z80)
        for nex, kind, alt_on, st, *_x in builds:
            pbuf[nex] = [a for a in range(0x5B00, 0x5C00) if st['mem'][a] != snap.read(a) and a not in restored[nex]]
    watch = {a for n in tails for a in range(tails[n][1], tails[n][1] + tails[n][2])} | {a for v in pbuf.values() for a in v}

    for r, (total, snaps, want, rp) in zip(rzxs, _observe_all(rzxs, stop, start_pc, watch, unpacked_pc, read_image)):
        name = os.path.basename(r)
        tabs, tread = _tables(builds, rp, o48, o128, sysr, snap), rp['tread']
        seen = {(k[1], k[2]) if type(k) is tuple else (k >> 14 & 1, k & 0x3FFF) for k in rp['first']} | \
            {(1, a) for a in rp['only']}
        done = rp['desync'][0] - 1 if rp['desync'] else want         # frames replayed in sync
        how = ('as recorded' if not rp['desync'] else 'last frame' if rp['desync'][0] >= total else 'partial')
        rom1 = '; '.join(x for x in ("ROM 1 = Sinclair's 48K ROM" if rp['rom1'] else '',
                                     'each of its %d segments from its own snapshot' % snaps if rp['segs'] else '') if x)
        rom1 = '%s (the first replay desyncs at frame %d)' % (rom1, rp['other']) if rp.get('other') else ''
        for (nex, nx, d, orig, diff), (_, kind, alt_on, *_x) in zip(tabs, builds):
            lines, faults, cover = out[nex][1], out[nex][2], out[nex][3]
            cover[name] = dict(frames=done, of=want, how=how, desync=rp['desync'][1] if rp['desync'] else None,
                               rom1='48K' if rp['rom1'] else ('128K' if rp['is128'] else '48K machine'),
                               segments=rp['segs'])
            kn = sorted(k for k in diff if k[0] != '?' and any(k[0] == i and lo <= k[1] <= hi for i, lo, hi, _ in known))
            run_d = sorted(k for k in diff if k[0] != '?' and k[2] in ('run', 'next') and k not in kn)
            data_d = sorted(k for k in diff if k[0] != '?' and k[2] == 'data' and k not in kn)
            own_d = sorted(k for k in diff if k[0] != '?' and k[2] in ('vector', 'itself', 'hooked') and k not in kn)
            unk = sorted({k[1] for k in diff if k[0] == '?'})
            cover[name]['unmodelled'] = unk
            if start_pc is not None:
                cover[name]['start_pc'] = start_pc
                cover[name]['entry_frame'] = rp['entry_frame']
                if rp['entry_frame'] is None:
                    cover[name]['how'] = 'partial'
                    lines.append('Original replay never reached required runtime entry 0x%04X' % start_pc)
                else:
                    lines.append('ROM observation starts at proven runtime entry 0x%04X in frame %d; earlier loader prefix excluded' % (start_pc, rp['entry_frame']))
            img = (lambda sel: 'image %d ' % sel) if alt_on else (lambda sel: '')
            head = '%s: %s %d frames, %d ROM bytes used' % (os.path.basename(nex), name, done, len(seen))
            if run_d and kind != 'plain':
                faults[name] = run_d
                lines.append('%s; MISMATCH: the Next gives other ROM bytes at %d addresses the game runs or reads '
                             '(the Next\'s own ROM there): %s' % (head, len(run_d), ', '.join(
                                 '%s0x%04X %s (%02X here, %02X recorded; PC 0x%04X frame %d)' % (
                                     (img(k[0]), k[1], 'run' if k[2] == 'run' else 'read') + (diff[k][3], diff[k][2]) + diff[k][:2])
                                 for k in run_d[:4])))
            elif run_d:
                ad = sorted({k[1] for k in run_d})
                lines.append('%s; plain build (the Next\'s own ROM3 runs): %d bytes it runs or reads differ from the recording\'s ROM, e.g. %s'
                             % (head, len(ad), ', '.join('0x%04X' % a for a in ad[:6])))
            else:
                lines.append('%s; every byte the game runs is as recorded' % head)
            if kn:
                lines.append('            KNOWN (the record\'s rom_paths_known): %d addresses, first %s0x%04X %s (PC 0x%04X frame %d): %s'
                             % (len(kn), img(kn[0][0]), kn[0][1], 'run' if kn[0][2] == 'run' else 'read', diff[kn[0]][0],
                                diff[kn[0]][1], '; '.join(sorted({w for i, lo, hi, w in known
                                                                  if any(k[0] == i and lo <= k[1] <= hi for k in kn)}))))
            if rom1:
                lines.append('            %s' % rom1)
            if rp['only']:
                o = sorted(rp['only'])
                lines.append('            128K ROM 1 only: %d bytes the game runs or reads are the 128K ROM 1\'s keypad code '
                             '(first 0x%04X, PC 0x%04X frame %d), %s'
                             % (len(o), o[0], rp['only'][o[0]][0], rp['only'][o[0]][1],
                                'which the build brings, every byte: its call sites are compared with the 128K\'s ROM 1' if _has_keypad(nx[1] or b'', o128[1]) else
                                'which the Next\'s ROM 3 never had: not compared; its call sites are compared with the 48K ROM'))
            if how == 'last frame':
                lines.append('            port readings end in the recording\'s last frame (%d): frames 1-%d checked' % (total, done))
            elif how == 'partial':
                lines.append('            partial coverage: the replay desyncs at frame %d of %d (%s): frames 1-%d checked'
                             % (rp['desync'][0], want, rp['desync'][1], done))
            if data_d:
                if kind != 'plain':
                    faults[name] = faults.get(name, []) + data_d
                at = {k[0] << 14 | k[1] for k in data_d if type(k[0]) is int}     # every reader: one harmless reader proves nothing for the next
                by = sorted({pc for a, pc in rp['data'] if a in at and not _replaced(state_of[nex], snap, pc, rp['ops'][pc])})
                lines.append('            %sreads %d ROM bytes held differently on the Next (data, the build\'s own bytes): %s; read by %s; keep the '
                             'ROM\'s bytes there (move the hooks or their state), or the record\'s rom_paths_known says why '
                             'the game never uses them' % ('MISMATCH: ' if kind != 'plain' else '', len(data_d), ', '.join(
                                 '%s0x%04X (%02X here, %02X recorded; PC 0x%04X frame %d)' % (
                                     (img(k[0]), k[1], diff[k][3], diff[k][2]) + diff[k][:2]) for k in data_d[:4]),
                                 '%d instruction(s): %s' % (len(by), ', '.join('0x%04X' % pc for pc in by[:12])) + ' ...' * (len(by) > 12)))
            for what, why in (('vector', 'as an IM 2 vector'), ('itself', 'only to copy them onto themselves (a delay)'), ('hooked', 'only by instructions the build replaced')):
                v = [k for k in own_d if k[2] == what]
                if v:
                    lines.append('            reads %d ROM bytes held differently on the Next %s: %s' % (
                        len(v), why, ', '.join('%s0x%04X' % (img(k[0]), k[1]) for k in v[:8])))
            rom0 = sorted(k & 0x3FFF for k in rp['first'] if type(k) is int and k >> 15 & 1 and not k >> 16 and not k >> 14 & 1) if rp['is128'] else []
            if rom0:                                                 # run, not read: the 128K's editor ROM; NextZXOS's ROM 0 is another program
                have, own0 = _x[0]['alt'][0] if alt_on else None, zt.rom128_0()
                lost = [a for a in rom0 if have is None or have[a] != own0[a]]
                named, lost = _rom0_known(lost, known)
                if named:
                    lines.append('            KNOWN (the record\'s rom_paths_known): %d addresses of the 128K\'s ROM 0, first 0x%04X: %s'
                                 % (len(named), named[0], '; '.join(sorted({w for i, lo, hi, w in known
                                                                            if i == 'rom0' and any(lo <= a <= hi for a in named)}))))
                if lost:
                    faults[name] = faults.get(name, []) + [(0, lost[0], 'run')]
                    lines.append('            MISMATCH: the game runs the 128K\'s ROM 0 (%d addresses, first 0x%04X), which the Next does not have: the build must bring it '
                                 '(patch.altrom0)' % (len(lost), lost[0]))
            if unk:
                lines.append('            ROM select %s not modelled (a Next system ROM other than ROM3)' % ', '.join(map(str, unk)))
            ta, tn, st_ = tails[nex][1], tails[nex][2], state_of[nex]['mem']
            rd = sorted(a for a in tread if ta <= a < ta + tn and a not in restored.get(nex, ()))
            back = all(a in restored.get(nex, ()) for a in range(ta, ta + tn))
            if PROOF_STATE.search(name):        # a finish-proof state starts mid-game: the build's start is not in it
                lines.append('            tail 0x%04X-0x%04X: not checked (this recording starts mid-game; the '
                             'start is checked on the recording)' % (ta, ta + tn - 1))
            elif rd:
                faults.setdefault(name, []).append(('tail', rd[0]))
                lines.append('            MISMATCH: the game reads the start-up tail\'s bytes before writing them: %d of '
                             '0x%04X-0x%04X, first 0x%04X (PC %d, frame %d); they hold the tail, not the snapshot\'s'
                             % (len(rd), ta, ta + tn - 1, rd[0], tread[rd[0]][0], tread[rd[0]][1]))
            elif back:
                lines.append('            tail 0x%04X-0x%04X: put back to the snapshot\'s bytes by the build\'s boot code '
                             'before the game starts' % (ta, ta + tn - 1))
            elif (stop and want < total or longrec.whole_of(r)) and ta >= 0x4000 and not rp['desync']:       # the start's bytes must hold to the recording's end, however short this run
                if start_pc is not None or unpacked_pc is not None:
                    lines.append('            tail 0x%04X-0x%04X: never read before written in %d of %d frames; the rest is not looked at (the build starts inside the '
                                 'recording)' % (ta, ta + tn - 1, done, total))
                else:
                    state, frame, pc, at, over, of = _tail_rest(longrec.whole_of(r) or r, ta, bytes(st_[a] for a in range(ta, ta + tn)))
                    if state == 'used':
                        faults.setdefault(name, []).append(('tail', at if at is not None else ta))
                        lines.append('            MISMATCH: the game uses the start-up tail\'s bytes later in the recording: 0x%04X-0x%04X, frame %d of %d%s; they hold the '
                                     'tail, not the snapshot\'s' % (ta, ta + tn - 1, frame, of, ' (0x%04X at PC %d)' % (at, pc) if pc is not None else ''))
                    else:
                        lines.append('            tail 0x%04X-0x%04X: never used before written, looked at over %d of %d frames' % (ta, ta + tn - 1, over, of))
            else:
                lines.append('            tail 0x%04X-0x%04X: never read before written' % (ta, ta + tn - 1))
            pb = sorted(a for a in tread if a in pbuf.get(nex, ()) and not ta <= a < ta + tn)
            if pb:
                lines.append('            WARNING: the game reads %d printer buffer bytes before writing them, which the .nex '
                             'leaves as NEXLOAD wrote them (first 0x%04X, PC %d, frame %d): keep_printer_buffer '
                             '(BRIEFING C2 #36)' % (len(pb), pb[0], tread[pb[0]][0], tread[pb[0]][1]))
    return out


def _tail_rest(r, ta, tail):
    """Does the game use the start-up tail's bytes before it writes them anywhere in the whole of recording r, played with the tail in
    them (wholescan)? Kept with the replays (_cache_dir). -> (state, frame, pc, address, frames looked at, frames of the recording)"""
    import hashlib
    import json
    from . import longrec, wholescan
    code = ''
    for m in (wholescan, longrec):
        with open(m.__file__, 'rb') as f:
            code += hashlib.md5(f.read()).hexdigest()
    key, d = _cache_key(r, None, None, [code, ta, tail.hex()]), _cache_dir()
    path = os.path.join(d, 'tail_%s.json' % key) if d and key else None
    try:
        with open(path, encoding='utf-8') as f:
            return tuple(json.load(f))
    except (OSError, TypeError, ValueError):
        pass
    b = wholescan.block(ta, ta + len(tail) - 1, False, values=tail)
    res = wholescan.scan(r, [b], first=True)
    out = b.state, b.frame, b.pc, b.at, res['frames'], res['of']
    if path:
        os.makedirs(d, exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(out, f)
    return out


def tail_used(nex, rzx):
    """A build against one more recording, its start-up tail alone (a plain build has no hooks: the tail is all that differs from the original in
    RAM): -> the fault, or None"""
    _, ta, tn = tail_of(nex)
    if ta < 0x4000:                                          # the tail stands in the ROM image, not in game memory
        return None
    mem = boot(nex, start_pc(nex), after=_tail_addr(nex))['mem']
    state, frame, pc, at, _, of = _tail_rest(rzx, ta, bytes(mem[a] for a in range(ta, ta + tn)))
    return None if state != 'used' else 'the game uses the start-up tail\'s bytes 0x%04X-0x%04X at frame %d of %d%s: they hold the tail, not the snapshot\'s' % (
        ta, ta + tn - 1, frame, of, ' (0x%04X at PC %d)' % (at, pc) if pc is not None else '')


def _roms():
    """SkoolKit's 48K ROM and 128K ROMs 0 and 1 as lists: the ROMs the recordings ran on."""
    from skoolkit import ROM48, ROM128, read_bin_file
    return list(read_bin_file(ROM48, 16384)), [list(read_bin_file(ROM128[0], 16384)), list(read_bin_file(ROM128[1], 16384))]


def _raw(mem, pc):
    """The 4 bytes at pc under simrun's read hooks, without calling them."""
    if hasattr(mem, 'm'):
        mem = mem.m
    at = [(pc + i) & 0xFFFF for i in range(4)]
    return tuple(mem.memory[a >> 14][a & 0x3FFF] if hasattr(mem, 'memory') else mem[a] for a in at)


def _itself(mem, a, pc, regs):
    """Is the read of a by the instruction at pc a block copy (ED A0 / A8 / B0 / B8) of the byte onto itself (DE = a)?"""
    if not regs or regs[4] << 8 | regs[5] != a:
        return False
    op = _raw(mem, pc)
    return op[0] == 0xED and op[1] in (0xA0, 0xA8, 0xB0, 0xB8)


def _replaced(st, snap, pc, op):
    """Did the build (its booted state st) replace the game's instruction at RAM address pc? Only when the snapshot holds
    the instruction as the recording ran it (op: _raw) and the build does not: code loaded or made later proves nothing."""
    if snap is None or pc < 0x4000:
        return False
    from .codescan import length
    at = [(pc + i) & 0xFFFF for i in range(max(1, min(4, length(op, 0))))]
    return all(snap.read(a) == b for a, b in zip(at, op)) and any(st['mem'][a] != snap.read(a) for a in at)


def _observe(r, rom1, segs, stop, start_pc, watch, read_image=None):
    """One rom_paths replay of r, the same for every build: what the original game reads at 0x0000-0x3FFF and in the
    watched RAM (the start-up tails, printer buffer bytes). rom1: True = the recording ran on Sinclair's 48K ROM as
    ROM 1 (False: SkoolKit's 128K ROM 1); segs: each segment from its own snapshot (simrun.play_rzx keep_snapshots).
    -> dict: first {a | sel << 14 | fetch << 15 | vector << 16 | itself << 17: (pc, frame)} = the first read of each ROM
    byte per ROM select, fetch = pc <= a <= pc + 3 (rom_paths' 'run'), vector = an interrupt's IM 2 vector read, itself = an
    LDI / LDD / LDIR / LDDR from a to a: the byte goes nowhere; data {(a | sel << 14,
    pc): frame} = the first data read of it by each instruction, ops {pc: the 4 bytes there at its first data read}; only {a: (pc, frame)} = the 128K keypad code's reads of its own bytes; tread
    {a: (pc, frame)} = watched bytes read before written; is128 = the last segment's machine, first128 = the first
    segment's (the build tables'; None: no segment ran); n, desync, rom1, segs, entry_frame.
    read_image (rom_paths'; given only when a build has alt ROM images): asked at each ROM data read, with the replay's
    memory and registers; a read it gives an image for is kept in first as (image, sel, a): (pc, frame), its first per
    image, ROM select and address (_tables compares it with that alt image; for a build without one it is a data read
    like any other). first keeps the order of first reads, which _tables relies on."""
    from .simrun import play_rzx
    o48, o128 = _roms()
    rom1 = o48 if rom1 else None
    frame, first, written, tread, desync, is128, only = [0], {}, set(), {}, [], [False], {}
    data, ops, vec = {}, {}, [None, ()]     # vec: the interrupted (PC, T), the vector addresses its accept reads
    first128 = [None]
    k128 = set()            # ROM 1 bytes only SkoolKit's 128K ROM 1 has (its keypad code; set in on_sim)
    entry_frame = [None if start_pc is not None else 0]
    later = [False]         # a later segment: the tail / printer buffer reads concern only the first

    class H:
        # on_read acts on the ROM and on the watched RAM bytes only; with a start_pc it also has to see the entry
        read_filter = (0x4000, watch) if start_pc is None else None
        write_filter = watch            # on_write acts on the watched RAM bytes only

        def on_sim(h, sim):
            h.registers = getattr(sim, 'registers', None)       # (a test's stand-in sim may have none)
            h.is128 = is128[0] = hasattr(sim.memory, 'o7ffd')
            if h.is128 and rom1 is not None:            # the recording's ROM 1 (Knight Tyme: Sinclair's 48K ROM)
                m = sim.memory
                m.roms = (m.roms[0], list(rom1))
                m.out7ffd(m.o7ffd)
            if first128[0] is not None:                 # the next segment's snapshot: same tables, same results;
                later[0] = True                         # its RAM is that snapshot's, not the .nex's start state
                return
            first128[0] = h.is128
            if h.is128 and rom1 is None:                # SkoolKit's 128K ROM 1: its keypad code (_tables)
                k128.update(a for a in range(KEYPAD_CODE, 0x4000) if o128[1][a] != o48[a])

        def on_interrupt(h, sim, prev_pc):
            g = sim.registers
            v = g[14] << 8 | 0xFF
            vec[:] = [(g[24], g[25]), (v, (v + 1) & 0xFFFF)] if g[27] == 2 else [None, ()]
            h.registers = g

        def on_read(h, a, pc, mem):
            if entry_frame[0] is None:
                if pc != start_pc:
                    return
                entry_frame[0] = frame[0]
            if a >= 0x4000:
                if a in watch and a not in written and a not in tread and not later[0]:   # data or code fetch
                    if not (KEYPAD_CODE <= pc < 0x4000 and (mem.o7ffd >> 4) & 1):   # not by 128K-only ROM code
                        tread[a] = (pc, frame[0])
                return
            sel = (mem.o7ffd >> 4) & 1 if h.is128 else 1
            if sel and a in k128 and KEYPAD_CODE <= pc < 0x4000:   # the 128K keypad code running: no Next ROM has
                if a not in only:                       # it; a read of these bytes by any other code is compared
                    only[a] = (pc, frame[0])
                return
            ex = pc <= a <= pc + 3
            iv = a in vec[1] and vec[0] == (pc, h.registers[25])
            override = read_image(pc, a, mem, h.registers) if read_image and not ex and not iv else None
            me = override is None and not ex and not iv and _itself(mem, a, pc, h.registers)
            k = a | sel << 14 | (1 << 17 if me else 1 << 16 if iv else ex << 15) if override is None else (override, sel, a)
            if k not in first:
                first[k] = (pc, frame[0])
            if override is None and not ex and not iv and not me and (k, pc) not in data:
                data[k, pc] = frame[0]
                if pc not in ops:
                    ops[pc] = _raw(mem, pc)

        def on_write(h, a, v, pc, mem):
            if entry_frame[0] is not None and a in watch:
                written.add(a)

        def on_frame(h, n):
            frame[0] = n

        def on_desync(h, n, msg):
            desync[:] = [n, msg]
    n = play_rzx(r, H(), stop=stop, keep_snapshots=segs)
    return dict(n=n, first=first, data=data, ops=ops, tread=tread, desync=desync, is128=is128[0], first128=first128[0], rom1=rom1 is not None,
                only=only, segs=segs, entry_frame=entry_frame[0])


def _recording(r, stop, start_pc, watch, read_image=None):
    """rom_paths' replays of one recording -> (frames it holds, snapshots in it, frames wanted, the replay it keeps).
    What real recordings contain (2026-11-04): a 128K recording made with Sinclair's 48K ROM as ROM 1 (Knight Tyme:
    the 128K ROM 1 has keypad code at 0x386E on its ISR path), and one made of segments, each a new start state
    (kt_rooms: a room per segment, by poke), where the stripped replay (autosaves) desyncs at the second. A replay that
    desyncs before its last frame is tried that way too; the one that keeps sync longest is the recording's, and says so."""
    from .simrun import rzx_frames
    watch = set(watch)
    total, snaps = rzx_frames(r)
    want = min(stop, total) if stop else total
    rp, early = _observe(r, False, False, stop, start_pc, watch, read_image), (lambda x: x['desync'] and x['desync'][0] < want)
    for rom1, segs in ((True, False), (False, True), (True, True)):
        if not early(rp) or (rom1 and not rp['is128']) or (segs and snaps < 2):
            continue
        alt = _observe(r, rom1, segs, stop, start_pc, watch, read_image)
        if not alt['desync'] or alt['desync'][0] > rp['desync'][0]:
            rp = dict(alt, other=rp.get('other') or rp['desync'][0])
    return total, snaps, want, rp


def _observe_all(rzxs, stop, start_pc, watch, unpacked_pc=None, read_image=None):
    """_recording for each recording, in recording order. The recordings are independent: with NEXCLASH_WORKERS != 1
    they replay in a process pool; if the pool fails, the rest replay serially (an error is the serial run's). Each
    result is cached (_cache_dir) under the MD5s of the recording and of the code and ROMs the replay runs on, with
    stop, start_pc, watch and unpacked_pc: an unchanged recording is not replayed again; a missing, stale or corrupt
    entry is. A replay with read_image is never cached: a function has no content key (only Trantor gives one)."""
    watch = sorted(watch)
    keys = [None if read_image else _cache_key(r, stop, start_pc, watch, unpacked_pc) for r in rzxs]
    res = [_cache_get(k) for k in keys]
    todo = [i for i, x in enumerate(res) if x is None]
    workers = int(os.environ.get('NEXCLASH_WORKERS', 0)) or min(len(todo), os.cpu_count() or 1)
    if len(todo) > 1 and workers > 1:
        try:
            import concurrent.futures
            n = len(todo)
            with concurrent.futures.ProcessPoolExecutor(min(workers, n)) as pool:
                for i, x in zip(todo, pool.map(_recording, [rzxs[i] for i in todo], [stop] * n, [start_pc] * n, [watch] * n,
                                                   [read_image] * n)):
                    res[i] = x
        except Exception:                           # noqa: BLE001 - replayed serially below
            pass
    for i in todo:
        if res[i] is None:
            res[i] = _recording(rzxs[i], stop, start_pc, watch, read_image)
        _cache_put(keys[i], res[i])
    return res


def _cache_dir():
    """Where rom_paths keeps its replays: $NEXCLASH_ROM_PATHS_CACHE (off / 0 / empty: no cache), else
    ~/.cache/nexclash/rom_paths. Outside the repository: it holds what the recordings did."""
    v = os.environ.get('NEXCLASH_ROM_PATHS_CACHE')
    if v is not None and v.strip().lower() in ('', '0', 'off', 'no'):
        return None
    return v or os.path.join(os.path.expanduser('~'), '.cache', 'nexclash', 'rom_paths')


_CODE_TAG = []


def _cache_key(r, stop, start_pc, watch, unpacked_pc=None):
    """MD5 of what one _recording result depends on: the recording's bytes, stop, start_pc, the watched addresses,
    unpacked_pc (kept apart although the replay does not run it; with None the key is as before), and the code and
    ROMs of the replay (this module, simrun.py, rzx.py, every SkoolKit .py and .rom file)."""
    import hashlib
    import json
    if not _CODE_TAG:
        import skoolkit
        h = hashlib.md5(skoolkit.VERSION.encode())
        sk = os.path.dirname(skoolkit.__file__)
        here = os.path.dirname(os.path.abspath(__file__))
        files = [os.path.join(here, f) for f in ('nextboot.py', 'simrun.py', 'rzx.py')] + \
            [os.path.join(sk, f) for f in sorted(os.listdir(sk)) if f.endswith(('.py', '.rom'))]
        for f in files:
            with open(f, 'rb') as fh:
                h.update(os.path.basename(f).encode() + b'\0' + hashlib.md5(fh.read()).digest())
        _CODE_TAG.append(h.hexdigest())
    try:
        with open(r, 'rb') as fh:
            rec = hashlib.md5(fh.read()).hexdigest()
    except OSError:                                 # not a file to hash (a test's stand-in): never cached
        return None
    parts = [_CODE_TAG[0], rec, stop, start_pc, list(watch)] + ([] if unpacked_pc is None else [unpacked_pc])
    return hashlib.md5(json.dumps(parts).encode()).hexdigest()


def _cache_get(key):
    """A cached _recording result, or None (no cache, no entry, or an entry whose key or checksum is wrong)."""
    import hashlib
    import json
    d = _cache_dir()
    if not d or not key:
        return None
    try:
        with open(os.path.join(d, key + '.json'), encoding='utf-8') as f:
            e = json.load(f)
        if e['key'] != key or e['md5'] != hashlib.md5(json.dumps(e['body'], sort_keys=True).encode()).hexdigest():
            return None
        b = e['body']
        rp = dict(b['rp'])
        for k in ('first', 'only', 'tread'):
            rp[k] = {int(x[0]): (int(x[1]), int(x[2])) for x in rp[k]}
        rp['data'] = {(int(x[0]), int(x[1])): int(x[2]) for x in rp['data']}
        rp['ops'] = {int(x[0]): tuple(int(b) for b in x[1]) for x in rp['ops']}
        return int(b['total']), int(b['snaps']), int(b['want']), rp
    except Exception:                               # noqa: BLE001 - replayed instead
        return None


def _cache_put(key, res):
    """Keep one _recording result (written whole, then renamed: a reader never sees half of one)."""
    import hashlib
    import json
    d = _cache_dir()
    if not d or not key:
        return
    total, snaps, want, rp = res
    rp = dict(rp)
    for k in ('first', 'only', 'tread'):
        rp[k] = [[a, v[0], v[1]] for a, v in rp[k].items()]
    rp['data'] = [[a, pc, f] for (a, pc), f in rp['data'].items()]
    rp['ops'] = [[pc, list(b)] for pc, b in rp['ops'].items()]
    body = dict(total=total, snaps=snaps, want=want, rp=rp)
    try:
        os.makedirs(d, exist_ok=True)
        tmp = os.path.join(d, '%s.%d.tmp' % (key, os.getpid()))
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(dict(key=key, md5=hashlib.md5(json.dumps(body, sort_keys=True).encode()).hexdigest(), body=body), f)
        os.replace(tmp, os.path.join(d, key + '.json'))
    except OSError:
        pass


def _has_keypad(img, rom1):
    """img, a build's ROM 1, holds the 128K's keypad code, every byte of it (the zeros after it may hold a start-up's register block)."""
    end = max(a for a in range(KEYPAD_CODE, 0x3D00) if rom1[a]) + 1         # not-address: the ROM font starts there
    return bytes(img[KEYPAD_CODE:end]) == bytes(rom1[KEYPAD_CODE:end])


def _tables(builds, rp, o48, o128, sysr, snap=None):
    """Per build, one replay's (rp: _observe) ROM differences: [(nex, image per ROM select, the addresses where it
    differs from the recording's ROM, the recording's ROMs, diff)], diff {(sel, a, 'run' / 'next' / 'data' / 'vector' /
    'itself' / 'hooked'): (pc, frame, recorded byte, the Next's byte)} = the first read of each differing byte, ('?', sel, '') = a ROM
    select not modelled. 'next' = data, the Next's own ROM's byte; 'data' = the build's byte, read by an instruction still
    the game's; 'hooked' = by an instruction the build replaced (_replaced; snap = the game's snapshot), where no 'data' is.
    A read read_image gave an image for ((image, sel, a) in first): a build with alt images compares the byte it installed
    in that image, (image, a, 'next'); any other build reads it like any other data read. rp['first'] is in the order of
    the first reads and the first one of each diff key is kept (rom_paths before the split did the same per read)."""
    if rp['first128'] is None:
        return []
    is128, rom1 = rp['first128'], o48 if rp['rom1'] else None
    orig, hy = ([o128[0], list(rom1)] if rom1 is not None else o128) if is128 else [o48, o48], None
    if is128 and rom1 is None:
        # SkoolKit's 128K ROM 1 is the 48K ROM + keypad code: new code at 0x386E-0x3CFF and 6 call sites
        # into it (0x004B ...). The Next's ROM 3, a 128K game's ROM 1 there, is the 48K ROM: the call
        # sites are compared with the 48K ROM's bytes, the keypad code is listed, not compared; but a build that brings
        # the 128K's ROM 1 whole is compared with that (_has_keypad: every byte of the code, or the call sites lead astray).
        hy = list(o128[1])
        for a in range(KEYPAD_CODE):
            if hy[a] != o48[a]:
                hy[a] = o48[a]
        orig = [o128[0], hy]
    tabs = []
    for nex, kind, alt_on, st, view, hi_rom in builds:
        nx, d, diff = {}, {}, {}
        for sel in (0, 1):
            img = st['alt'][sel if is128 else 1] if alt_on else view
            if is128 and not alt_on and (hi_rom | sel) != 3:
                # Paging changes the system ROM. Keep any RAM mapped over its 8K slots.
                rom = sysr[hi_rom | sel]
                if rom is None:
                    img = None
                else:
                    img = b''.join((rom if st['mmu'][slot] == 0xFF else view)[slot * 8192:(slot + 1) * 8192]
                                   for slot in (0, 1))
            nx[sel] = img
            if sel and hy is not None:              # a build with the keypad code itself: ROM 1 is the recording's own, call sites and all
                orig = [o128[0], o128[1] if img is not None and _has_keypad(img, o128[1]) else hy]
            d[sel] = {a for a in range(0x4000) if img[a] != orig[sel][a]} if img is not None else None
        reads = [(k, pc, f, False) for k, (pc, f) in rp['first'].items() if type(k) is tuple or k >> 15] + \
            [(k, pc, f, True) for (k, pc), f in rp['data'].items()]
        for k, pc, f, game in reads:
            if type(k) is tuple:                     # read_image gave an image for this read
                override, sel, a = k
                if alt_on:
                    byte = st['alt'][override][a]
                    if byte != orig[sel][a]:
                        diff.setdefault((override, a, 'next'), (pc, f, orig[sel][a], byte))
                    continue
                kind_ = 'data'
            else:
                sel, a, kind_ = k >> 14 & 1, k & 0x3FFF, 'itself' if k >> 17 else 'vector' if k >> 16 else 'run' if k >> 15 else 'data'
            if d[sel] is None:
                diff.setdefault(('?', sel, ''), (pc, f))
            elif a in d[sel]:
                own = sysr[3 if sel else 0]          # where an old fill's byte came from (ROM3 / ROM 0)
                if kind_ in ('data', 'vector') and own is not None and own[a] == nx[sel][a]:
                    kind_ = 'next'
                elif game and _replaced(st, snap, pc, rp['ops'][pc]):
                    kind_ = 'hooked'
                diff.setdefault((sel, a, kind_), (pc, f, orig[sel][a], nx[sel][a]))
        for k in [k for k in diff if k[2] in ('hooked', 'itself') and (k[0], k[1], 'data') in diff]:
            del diff[k]
        tabs.append((nex, nx, d, orig, diff))
    return tabs


# What NEXLOAD leaves in the 48K printer buffer before the stub runs (NextZXOS paging routines and
# system variables live at 0x5B00-0x5BFF; hardware 2026-10-20, Match Day): modelled as a pattern no
# game data matches, so a check with nexload=True shows every byte the stub does not put back.
# A worst case, kept on purpose: on a Tang board with NextZXOS 2.10 (2026-11-22) NEXLOAD wrote only its 53-byte start
# routine, at 0x5B00 (Jet Set Willy) or 0x5B31 (Robin of the Wood), and both games' stacks above 0x5B66 survived;
# but Match Day's plain build lost its team names at 0x5B90-0x5BFF on hardware (2026-10-20).
NEXLOAD_PRINTER = bytes((0xA5 ^ k) for k in range(256))


RASTER_LINES = 312          # video lines a frame (50 Hz, 48K timing)
KEYPAD_CODE = 0x386E        # SkoolKit's 128K ROM 1: its keypad code from here (the 48K ROM's spare 0xFF bytes)


def raster(st, reg):
    """The raster line as NR 0x1E (bit 8) / NR 0x1F (bits 0-7) read it during boot: a model beam that moves one
    line on at every NR 0x1F read and wraps after RASTER_LINES, so a set-up's wait for a line (the loading
    picture's hold: one frame = until line 192, then until not 192; 250 frames or a key) ends, and a read of
    0x1E, 0x1F, 0x1E sees a stable bit 8 (Spellbound, Three Weeks). No key is ever pressed (port 0xFE reads 0xFF), so
    a hold runs its full timeout. Not cycle-timed: a hook that paces itself by the line is checked by its
    engine's own model (Three Weeks, Nightshade)."""
    if reg == 0x1F:
        st['line'] = (st.get('line', -1) + 1) % RASTER_LINES
        return st['line'] & 0xFF
    return max(st.get('line', 0), 0) >> 8


def boot(nex, pc_stop, limit=5_000_000, nexload=False, sysrom=None, nr=None, min_steps=0, after=None, ports=None,
         dma=False, maker=None):
    """Run the NEX from its entry point until PC == pc_stop. Returns the machine state dict.
    nexload: start with the printer buffer overwritten as NEXLOAD leaves it (NEXLOAD_PRINTER).
    sysrom: the system ROM3 (default Sinclair's: a check of the stub alone, as the engines' own boot
    checks expect; check() and rom_paths() pass system_rom3(), NextZXOS's when given; pass a different
    ROM to prove an image does not depend on it, BRIEFING C2 #5). nr: NextRegs as the loader leaves them
    (default {}: what each build sets is what the checks see). min_steps: pc_stop counts only after that
    many instructions (a game resuming inside the automap code's own addresses). after: pc_stop counts only once
    maker: None: a start-up picture maker (startpics.py) runs as its Python twin; a list: its own Z80 code runs, T added to it.
    ports: a NextPorts subclass, to hear the ports this one drops (nxcrassets: the sprite patterns).
    PC has been at `after` (the start-up tail, _tail_addr: a game PC inside the stub's own range, Fairlight 0xC085)."""
    banks, sp, pc = load_nex(nex)
    with open(nex, 'rb') as f:
        header = f.read(512)
        handle_address = int.from_bytes(header[140:142], "little")
        retained_file = header + f.read() if handle_address >= 0x4000 else None
        entry_bank = header[139]  # NEX entry bank; loading wrappers may use bank 32
    if entry_bank not in banks:
        raise ValueError('NEX entry bank %d is not present' % entry_bank)
    pages = {}
    for b, data in banks.items():
        pages[2 * b] = bytearray(data[0:8192])
        pages[2 * b + 1] = bytearray(data[8192:16384])
    if nexload and 10 in pages:
        pages[10][0x1B00:0x1C00] = NEXLOAD_PRINTER
    rom = sysrom if sysrom is not None else rom48()
    others = system_roms()                     # NextZXOS's ROMs 0-2 when the 64K file is given
    st = {'mmu': [0xFF, 0xFF, 10, 11, 4, 5, 2 * entry_bank, 2 * entry_bank + 1], 'nr': {0x8C: 0, 0x08: 0, **(nr or {})}, 'p7ffd': 0x00, 'p1ffd': 0,
          'alt': [bytearray(16384), bytearray(16384)], 'bad': [], 'sel': 0, 'ports': {}, 'nrlog': [], 'on_lost': None, 'l2_over': 0, 'l2_map': 0, 'l2_bank': 0}

    def page(n):
        pg = pages.get(n)                  # not setdefault: it built an 8K default on every access (Codex P2)
        if pg is None:
            pg = pages[n] = bytearray(8192)
        return pg

    def romn():
        return ((st['p1ffd'] >> 2) & 1) << 1 | ((st['p7ffd'] >> 4) & 1)

    full = set()                               # the alternate ROM images seen to hold something

    class Mem(list):
        def __getitem__(s, a):
            m = st['mmu'][a >> 13]
            if m == 0xFF:
                n, r = romn(), st['nr'][0x8C]
                if r & 0xC0 == 0x80:
                    img = st['alt'][n & 1]
                    if n & 1 not in full:                  # looked at once: all 00 = nothing ever filled it
                        if not any(img):
                            raise RuntimeError('boot: %04X runs a blank alternate ROM: bring Sinclair\'s ROM (plain_rom)' % a)
                        full.add(n & 1)
                    return img[a]
                if n != 3:
                    st['bad'].append(('read of ROM %d' % n, a))
                    return others[n][a] if others else 0
                return rom[a]
            return page(m)[a & 0x1FFF]

        def __setitem__(s, a, v):
            if st['l2_over'] and a < (0xC000 if st['l2_map'] >= 0xC0 else 0x4000):     # Layer 2 goes before RAM and ROM alike
                over = st['l2_map']
                first = st['nr'].get(0x13, 11) if over & 8 else st['nr'].get(0x12, 8)
                third = a >> 14 if over >= 0xC0 else over >> 6
                page(2 * (first + st['l2_bank'] + third) + (a >> 13 & 1))[a & 0x1FFF] = v
                return
            m = st['mmu'][a >> 13]
            if m == 0xFF:
                if st['nr'][0x8C] & 0xC0 == 0xC0:
                    st['alt'][romn() & 1][a] = v
                elif st['on_lost']:                       # ROM: the write is lost (pacerun.watch_rom notes a hook's)
                    st['on_lost'](a, v)
                return
            page(m)[a & 0x1FFF] = v

    Sim = _rw_simulator()
    sim = Sim(Mem([0] * 65536), {'PC': pc, 'SP': sp})
    R = sim.registers

    def nextreg(reg, val):
        st['nr'][reg] = val
        st['nrlog'].append((reg, val))         # every NEXTREG write in order (palette uploads)
        if 0x50 <= reg <= 0x57:
            st['mmu'][reg - 0x50] = val
        elif reg == 0x69:                             # bit 6: the shown screen, one switch with 7FFD bit 3; no paging
            st['shadow'] = bool(val & 0x40)
        elif reg == 0x08 and val & 0x80:
            st['p7ffd'] &= ~0x20
        elif reg == 0x8E and not val & 0x0C:          # the ROM only (bit 3 = 0: bank unchanged), lock or not
            st['p7ffd'] = st['p7ffd'] & ~0x10 | (val & 1) << 4
            st['p1ffd'] = st['p1ffd'] & ~0x04 | (val & 2) << 1
            st['mmu'][0:2] = [0xFF, 0xFF]

    # Every Next instruction, each with its real effect; any other ED code stops the boot with its address. (Only NEXTREG was
    # known here: OUTINB and the rest ran as nothing, and the look then judged a build whose patterns were never sent.)
    from . import z80n
    if dma:                                                  # the zxnDMA runs (nexclash/dma.py): the simulator's runs ask for it,
        from .dma import SimDMA                              # an engine verifier with its own model of it does not
        st['zxndma'] = SimDMA(sim, st)
    sim.low_writes = True                                    # slots 0 and 1 can hold RAM: Mem decides what a write does
    z80n.install(sim, nextreg)

    sim.set_tracer((ports or NextPorts)(st, nextreg))
    ops, mem, n = sim.opcodes, sim.memory, 0
    if retained_file is not None:
        # NEXLOAD supplies an open handle for the launched file here.
        mem[handle_address] = 0x7e
    def no_file():
        # A set-up that opens a file of its own on the card (3D Stock Car's picture pack): the boot has no card, so the
        # call fails as for a file that is not there (esxDOS: carry, A = 5), and the build must start all the same.
        if mem[R[24]] != 0xcf or not st['nr'].get(10, 0) & 16 or mem[(R[24] + 1) & 65535] != 0x9a:
            return False
        from skoolkit.simulator import R1
        R[0], R[1] = 5, R[1] | 1
        R[15] = R1[R[15]]
        R[24] = (R[24] + 2) & 65535
        return True
    making = []
    fh = {'file': retained_file, 'pos': len(retained_file) if retained_file is not None else 0}

    def step():
        # One instruction; NEXLOAD's handle calls (seek / read / close the launched file) served wherever they run:
        # before the start-up tail too (a loader that reads its own data from the .nex first: Bravestarr, 2026-12-21).
        if R[24] == 0x2000 and st['mmu'][1] != 0xFF:             # not-address: slot 1, where the picture maker starts
            from . import startpics
            if startpics.find({st['mmu'][1]: page(st['mmu'][1])}) is not None:
                if maker is None:
                    startpics.run_page(pages, st['mmu'][1])
                    R[24], R[12] = mem[R[12]] | mem[R[12] + 1] << 8, R[12] + 2
                    return
                maker.append(-R[25])
                making.append(mem[R[12]] | mem[R[12] + 1] << 8)
        if making and R[24] == making[0]:
            maker[-1] += R[25]
            making.clear()
        opcode = mem[R[24]]
        if fh['file'] is not None and opcode == 0xcf and R[0] == 0x7e and st['nr'].get(10, 0) & 16:
            from skoolkit.simulator import R1
            service = mem[(R[24] + 1) & 65535]
            if service == 0x9f and R[7] == 0:
                fh['pos'] = ((R[2]*256 + R[3]) << 16) | (R[4]*256 + R[5])
            elif service == 0x9d:
                dest = R[6] * 256 + R[7]
                data = fh['file'][fh['pos']:fh['pos'] + R[2] * 256 + R[3]]
                for off, value in enumerate(data):
                    mem[(dest + off) & 65535] = value
                R[2], R[3] = divmod(len(data), 256)
                fh['pos'] += len(data)
            elif service == 0x9b:
                fh['file'] = None
            else:
                raise ValueError('unsupported NEX handle operation %02x at %04x' % (service, R[24]))
            R[1] &= 254
            R[15] = R1[R[15]]
            R[24] = (R[24] + 2) & 65535
        elif not no_file():
            try:
                ops[opcode]()
            except z80n.Z80NError as e:                      # RuntimeError: what every caller reports as a failed boot
                raise RuntimeError('boot: %s' % e)
    while after is not None and R[24] != after:
        step()
        n += 1
        if n > limit:
            raise RuntimeError('boot did not reach the tail %d (at %d)' % (after, R[24]))
    if after is not None and record_start(nex) == pc_stop and start_pc(nex) != pc_stop:
        handover(step, R, start_pc(nex), pc_stop)
    while R[24] != pc_stop or n < min_steps:
        step()
        n += 1
        if n > limit:
            raise RuntimeError('boot did not reach PC %d (at %d)' % (pc_stop, R[24]))
    st['R'], st['mem'] = R, mem
    st['pages'] = pages                    # the 8K pages by number (nexclash/divergence.py reads and re-syncs game memory)
    return st


def regblock_overlap(patch, regs):
    """Hook bytes under the stub's register block (z80tonex.build_tail: 20 bytes at patch.slot1[1], written at boot):
    the boot overwrites them. regs = the block's bytes. -> their addresses. Not hook bytes: the 48K ROM's, 0x00, 0xFF,
    or the block's own value (an engine that stores it in its page: Ikari Warriors). Inferno m3a's cap_in sat here:
    every hook crashed on hardware while check() passed, 2026-11-08."""
    slot1, page = getattr(patch, 'slot1', None), getattr(patch, 'page', None)
    if slot1 is None or page is None:
        return []
    rom = rom48()
    return [slot1[1] + i for i, v in enumerate(regs) if 0x2000 <= slot1[1] + i < 0x4000 and
            page[slot1[1] + i - 0x2000] not in (rom[slot1[1] + i], 0, 0xFF, v)]


def paging_port(port):
    """The paging register a Next with 128K timing (as a 128K build sets it) takes an OUT to `port` as: 0x1FFD,
    0xDFFD, 0x7FFD or None. All need address lines 1-0 = 01; lines 15-12 = 0001 are 0x1FFD (before 0x7FFD), 1101
    are 0xDFFD, else A15 = 0 is 0x7FFD (FPGA zxnext.vhd port decode; ports.txt). A 128K pages on A15 = 0, A1 = 0."""
    if port & 3 != 1:
        return None
    if port & 0xF000 == 0x1000:                             # not-address: port decode
        return 0x1FFD
    if port & 0xF000 == 0xD000:                             # not-address: port decode
        return 0xDFFD
    return None if port & 0x8000 else 0x7FFD                # not-address: port decode


def paging_trap(port, value):
    """None, or how an OUT by a 128K game's own code does something else on a Next than on a 128K."""
    on128, on_next = not port & 0x8002, paging_port(port)   # not-address: port decode
    name = 'paging port 0x%04X' % port
    if on128 and on_next == 0x1FFD:
        return 'paging port 0x1nFD (0x%04X): a Next takes it as 0x1FFD' % port
    if on128 and on_next is None:
        return name + ': a 128K pages on it, a Next does not (address line 0 is 0)'
    if not on128 and on_next == 0xDFFD and value & 0x0F:
        return name + ': no paging on a 128K, a Next takes it as 0xDFFD (more RAM banks)'
    return None


ROM0_UNSEEN = 'ROM 0 not compared, no system ROM here'
ALL_RAM = ((0, 1, 2, 3), (4, 5, 6, 7), (4, 5, 6, 3), (4, 7, 6, 3))      # 1FFD bit 0 set: the banks by bits 2-1


def map_paging(st):
    """boot()'s MMU after a paging write, from st['p7ffd'] / ['p1ffd'] / ['pdffd']."""
    if st['p1ffd'] & 1:
        st['mmu'][:] = [p for b in ALL_RAM[st['p1ffd'] >> 1 & 3] for p in (2 * b, 2 * b + 1)]
        st['all_ram'] = True
        return
    if st.pop('all_ram', False):
        st['mmu'][2:6] = [10, 11, 4, 5]
    b = st['p7ffd'] & 7 | (st.get('pdffd', 0) & 0x0F) << 3
    st['mmu'][0:2] = [0xFF, 0xFF]
    st['mmu'][6:8] = [2 * b, 2 * b + 1]


class NextPorts:
    """boot()'s I/O ports: 0x243B selects a NextReg and reads the selection back, 0x253B reads or writes the selected
    register (a write is the NEXTREG instruction's, MMU registers read the live mapping), the paging ports as a Next
    decodes them (paging_port); an unlocked write a 128K would take differently is kept in st['traps'].
    st: boot()'s machine state; nextreg(reg, val): its NEXTREG write."""

    def __init__(self, st, nextreg):
        self.st, self.nextreg = st, nextreg

    def read_port(self, regs, port):
        st = self.st
        if port & 0xFF in (0x6B, 0x0B) and st.get('zxndma') is not None:
            return st['zxndma'].read(port)
        if port & 0xC002 == 0xC000:                            # the sound chip's register reads back what was written
            return st.get('ay', {}).get(st.get('ay_sel', 0), 0xFF)
        if port == 0x243B:
            return st['sel']
        if port != 0x253B:
            return 0xFF
        if st['sel'] in (0x1E, 0x1F):
            return raster(st, st['sel'])
        if 0x50 <= st['sel'] <= 0x57:
            return st['mmu'][st['sel'] - 0x50]
        return st['nr'].get(st['sel'], 0)

    def write_port(self, regs, port, value, *x):
        st = self.st
        st['ports'][port] = value              # last value written to each port (e.g. 0x123B)
        if port & 0xC002 == 0xC000:
            st['ay_sel'] = value
        elif port & 0xC002 == 0x8000 and st.get('ay_sel', 0) < 16:
            st.setdefault('ay', {})[st.get('ay_sel', 0)] = value
        if port & 0xFF in (0x6B, 0x0B) and st.get('zxndma') is not None:
            st['zxndma'].write(port, value)
        if port == 0x123B and value & 0x10:                     # bit 4: the bank offset, the switches keep their state
            st['l2_bank'] = value & 7
        elif port == 0x123B:
            st['l2_map'] = value               # bits 7-6: which 16K (3: all 48K, 0x0000-0xBFFF), bit 3: the shadow picture's
            st['l2_over'] = value & 1          # Layer 2 write-over: a write there goes to Layer 2, not to the RAM or ROM
        if port == 0x243B:
            st['sel'] = value
        elif port == 0x253B:
            self.nextreg(st['sel'], value)
        elif not st['p7ffd'] & 0x20:
            why = paging_trap(port, value)
            if why:
                st.setdefault('traps', []).append((why, value, None if regs is None else regs[24]))
            to = paging_port(port)
            if to:
                st[{0x7FFD: 'p7ffd', 0x1FFD: 'p1ffd', 0xDFFD: 'pdffd'}[to]] = value
                if to == 0x7FFD:
                    st['shadow'] = bool(value & 8)
                map_paging(st)


def ports_selfcheck():
    """NextPorts on synthetic operations (Codex review C3): the selection reads back, MMU registers read the live
    mapping (after a 7FFD page too), a 0x253B write is a NEXTREG. -> failures"""
    st = {'mmu': [0xFF, 0xFF, 10, 11, 4, 5, 0, 1], 'nr': {}, 'p7ffd': 0, 'p1ffd': 0, 'sel': 0, 'ports': {}}

    def nextreg(reg, val):
        st['nr'][reg] = val
        if 0x50 <= reg <= 0x57:
            st['mmu'][reg - 0x50] = val
    io, bad = NextPorts(st, nextreg), []

    def sel(r):
        io.write_port(None, 0x243B, r)
    sel(0x08)
    if io.read_port(None, 0x243B) != 0x08:
        bad.append('0x243B reads %r after selecting NR 8' % io.read_port(None, 0x243B))
    sel(0x53)
    if io.read_port(None, 0x253B) != 11:
        bad.append('MMU3 reads %r, mapped 11' % io.read_port(None, 0x253B))
    io.write_port(None, 0x7FFD, 3)
    sel(0x57)
    if io.read_port(None, 0x253B) != 7:
        bad.append('MMU7 reads %r after 7FFD = 3 (pages 6-7)' % io.read_port(None, 0x253B))
    sel(0x7F)
    io.write_port(None, 0x253B, 0x5A)
    if io.read_port(None, 0x253B) != 0x5A or st['nr'].get(0x7F) != 0x5A:
        bad.append('NR 0x7F written 0x5A through 0x253B reads %r' % io.read_port(None, 0x253B))
    sel(0x54)
    io.write_port(None, 0x253B, 30)
    if st['mmu'][4] != 30:
        bad.append('MMU4 written 30 through 0x253B maps %r' % st['mmu'][4])
    return bad + paging_selfcheck() + screen_selfcheck()


def paging_selfcheck():
    """The paging ports as a Next decodes them, seen on a JNext test build too: a game's OUT (0xFD),A with A = 0x13 (the
    planted trap: a 128K pages bank 3, a Next takes 0x1FFD and its all-RAM map) is named; the cure (0x7FFD) is not. -> failures"""
    bad = []

    def after(port, value, locked=0):
        st = {'mmu': [0xFF, 0xFF, 10, 11, 4, 5, 0, 1], 'p7ffd': locked, 'p1ffd': 0, 'ports': {}, 'sel': 0, 'nr': {}}
        NextPorts(st, None).write_port(None, port, value)
        return st
    for port, value, mmu6, trap in ((0x13FD, 0x13, 14, '0x1FFD'), (0x03FD, 3, 6, None), (0x23FD, 3, 6, None),
                                    (0x7FFD, 3, 6, None), (0x1FFD, 4, 0, '0x1FFD'), (0x00FC, 3, 0, 'does not'),
                                    (0xDFFD, 1, 16, 'more RAM'), (0xFFFD, 7, 0, None), (0xBFFD, 9, 0, None)):
        st = after(port, value)
        got = st.get('traps', [])
        if st['mmu'][6] != mmu6 or bool(got) != bool(trap) or trap and trap not in got[0][0]:
            bad.append('paging port 0x%04X = %02X: MMU6 %d, flags %s' % (port, value, st['mmu'][6], got))
    st = after(0x13FD, 0x13, locked=0x20)
    if st.get('traps') or st['mmu'][6] != 0:
        bad.append('a locked machine pages or flags on 0x13FD')
    st = after(0x1FFD, 1)
    st['p1ffd'] = 0
    map_paging(st)
    if st['mmu'] != [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]:
        bad.append('leaving the all-RAM map: %s' % st['mmu'])
    return bad


NEXTZXOS_NR0A = 0x11        # NextReg $0A as NextZXOS v2.10 leaves it for a .nex: DivMMC automap on (Tang board, 2026-11-20)


def _tail_addr(nex):
    """The start-up tail's address (tail_of), or None for a build without one (boot then stops at the first pc_stop)."""
    try:
        return tail_of(nex)[1]
    except ValueError:
        return None


def nexload_lost(nex, s):
    """The addresses of the snapshot's bytes (s: z80tonex.Z80Snapshot) in 0x5B00-0x5BFF that the build holds at its start
    without NEXLOAD and loses with it (the worst-case loader model)."""
    tail, pc = _tail_addr(nex), own_start(nex, s.pc)
    plain, nl = boot(nex, pc, after=tail)['mem'], boot(nex, pc, nexload=True, after=tail)['mem']
    return [a for a in range(0x5B00, 0x5C00) if nl[a] != s.read(a) and plain[a] == s.read(a)]


def nexload_check(nex, z80):
    """The build booted to the snapshot's PC twice, with the printer buffer as NEXLOAD leaves it and without:
    -> (failures, warnings). A failure: the snapshot's stack is in 0x5B00-0x5BFF and its top 16 bytes (or up to
    0x5C00) do not survive the worst-case NEXLOAD (the first RET would leave the game; Jet Set Willy and Robin of
    the Wood started anyway on NextZXOS 2.10, see NEXLOAD_PRINTER). A warning:
    other snapshot bytes there lost to NEXLOAD (harmless only if the game writes them before reading them), or a
    stack there with a start the boot model does not follow. keep_printer_buffer (z80tonex) puts them back."""
    s = zt.load_snapshot(z80)
    stack = 0x5B00 <= s.sp < 0x5C00
    try:
        lost = [a - 0x5B00 for a in nexload_lost(nex, s)]
    except (ValueError, RuntimeError, KeyError) as e:
        if record_start(nex) is not None:                    # a stated start is held to
            return [str(e)[:160]], []
        return [], (['stack at 0x%04X in the printer buffer and the start not followed (%s): prove NEXLOAD keeps it'
                     % (s.sp, str(e)[:60])] if stack else [])
    top = range(s.sp - 0x5B00, min(256, s.sp - 0x5B00 + 16)) if stack else range(0)
    hit = [i for i in lost if i in top]
    fails = ['the stack at 0x%04X is in the printer buffer and NEXLOAD overwrites %d of its top bytes: '
             'keep_printer_buffer' % (s.sp, len(hit))] if hit else []
    warns = ['%d snapshot bytes in 0x5B00-0x5BFF lost to NEXLOAD (fine only if the game writes them first)'
             % len(lost)] if lost and not hit else []
    return fails, warns


def automap_check(nex):
    """A finished .nex booted to its game with NextReg $0A as NextZXOS leaves it: automap must be off by then, and
    the automap code's page (the entry bank's lower half) must not be where the game sees it. -> problems."""
    with open(nex, 'rb') as f:
        h = f.read(512)
    entry, pc = h[139], h[14] | h[15] << 8
    if pc != 0xC000 + zt.AUTOMAP_OFF_AT:
        return ['PC 0x%04X: no automap code (z80tonex.automap_off)' % pc]
    st = boot(nex, start_pc(nex), nr={0x0A: NEXTZXOS_NR0A}, min_steps=9,     # past the automap code's 9 instructions
              after=_tail_addr(nex))
    bad = []
    if st['nr'][0x0A] & 0x10:
        bad.append('DivMMC automap still on at the game ($0A = 0x%02X)' % st['nr'][0x0A])
    if 2 * entry in st['mmu']:
        bad.append('the automap code\'s page %d is mapped at the game (MMU %s)' % (2 * entry, st['mmu']))
    return bad


START_STEPS = 300000         # instructions a set-up hook may take to hand over to the game


def booted_sim(nex, pc, tail=True, sysrom=None, contended=False, dma=False):
    """The .nex booted by the Next model to the game's PC (the start-up tail first), every Z80N instruction installed. sysrom: the machine's 48K ROM.
    contended: in a simulator that notes the ULA's waits (sk.contended_simulator). -> (simulator, state)"""
    from . import sk, z80n
    global _rw_simulator
    made, base = [], _rw_simulator

    def capture():                                  # boot() keeps its simulator to itself: keep the one it makes
        cls = sk.contended_simulator(rw=True) if contended else base()

        class Kept(cls):
            def __init__(self, *a, **k):
                cls.__init__(self, *a, **k)
                made.append(self)
        return Kept
    _rw_simulator = capture
    try:
        pc = own_start(nex, pc) if tail else pc
        st = boot(nex, pc, sysrom=sysrom or system_rom3()[0], nexload=True, after=_tail_addr(nex) if tail else None, dma=dma)
    finally:
        _rw_simulator = base
    sim = made[-1]
    keep = (sim.after_ED[0x91], sim.after_ED[0x92])            # boot()'s NEXTREG: MMU and paging
    z80n.install(sim, None, strict=False)
    sim.after_ED[0x91], sim.after_ED[0x92] = keep
    return sim, st


_START_PATHS = {}


def start_path(z80):
    """The ROM code the original runs from its snapshot, a key pressed, until its own code at 0x5D00 or above runs: {(ROM 0 / 1, address): opcode}.
    A 128K's keypad code is left out (Sinclair's 48K ROM has none), unless the start itself stands in it."""
    from .simrun import free_run
    with open(z80, 'rb') as f:
        key = hashlib.md5(f.read()).hexdigest()
    if key not in _START_PATHS:
        rom = zt.rom48()                                      # once: a file, and on_read asks at every instruction

        class Path:
            """The opcode fetches below 0x4000 until the first at 0x5D00 or above."""
            def __init__(self):
                self.got, self.pad = {}, None

            def on_read(self, a, pc, mem):
                if a != pc:
                    return
                if self.pad is None:
                    self.pad = KEYPAD_CODE <= pc < 0x3D00                                 # not-address: the ROM's
                if pc >= 0x5D00:
                    raise InGame
                elif pc < 0x4000 and (self.pad or not KEYPAD_CODE <= pc < 0x3D00):          # not-address: the ROM's
                    low = 1 if len(getattr(mem, 'roms', ())) < 2 or mem.o7ffd & 0x10 else 0
                    self.got.setdefault((low, pc), (mem.roms[low] if hasattr(mem, 'roms') and len(mem.roms) > 1 else rom)[pc])

            def on_write(self, *_):
                pass

        class InGame(Exception):
            """The game's own code runs."""
        path = Path()
        try:
            free_run(z80, START_FRAMES, path, '3-9:SPACE')
        except InGame:
            pass
        _START_PATHS[key] = path.got
    return _START_PATHS[key]


START_FRAMES = 60            # frames the original's start is followed


def rom_missing(nex, snap, pc=None, z80=None):
    """What a build lacks of Sinclair's ROM where the snapshot's start may go -> (its report line, True: the start itself goes there), or None. Asked of the
    bytes, not of $8C: an alternate ROM filled from the machine's own ROM is no better than none (the first form of Dizzy 5's repair). The boot stands on
    a ROM with filler in every place NextZXOS's may differ, so the answer is the same whichever ROM is at hand. A build that starts in its own code
    (a set-up hook in its ROM) is run on until it has left that: only then it stands where the game goes on. z80: the snapshot's file: a build that
    starts where it does is also held against every ROM instruction the original runs on its way into the game (start_path): hooks may stand on
    BASIC's own code (Cybernoid 3381e00a: the expression routines, a 0x2800 image)."""
    rom = bytearray(system_rom3()[0])
    for a, b in zt.ROM3_OTHER[1:]:                                                        # the restarts (the first range) do the same in NextZXOS's
        rom[a:b + 1] = b'\x3B' * (b + 1 - a)
    (sim, st), own = booted_sim(nex, snap.pc if pc is None else pc, sysrom=bytes(rom)), zt.rom48()
    R, mem = sim.registers, sim.memory
    mine = lambda p: p < 0x3FFC and any(mem[a] not in (own[a], rom[a]) for a in range(p, p + 4))          # noqa: E731 - the build's own code
    top, left = R[12], START_STEPS
    if mine(R[24]):
        while left and (mine(R[24]) or R[12] < top):
            sim.opcodes[mem[R[24]]]()
            left -= 1
    now, later = found = zt.rom_start(snap, R[24], R[12], lambda a: mem[a]) if left else ([], zt.rom_start(snap)[1])
    if not all(mem[a] == own[a] for w in now + later for a in range(w, w + 4)):
        return zt.rom_note(snap, found), bool(now)
    if z80 is not None and left and snap.pc < 0x4000 and R[24] == snap.pc:
        alt, low = st['nr'].get(0x8C, 0) & 0x80, (1 if not snap.is128 or snap.port7ffd & 0x10 else 0)
        view = lambda k, a: mem[a] if k == low else st['alt'][k][a] if alt else rom[a] if k else -1        # noqa: E731
        other = sorted((k, a) for (k, a), op in start_path(z80).items() if view(k, a) not in ((op, own[a]) if k and not 0x386E <= a < 0x3D00 else (op,)))          # not-address: the 128K's keypad code
        if other:
            return ('the start runs %d places in the ROM where the build has other code (first 0x%04X%s): the way from BASIC into the game breaks there (hooks '
                    'out of BASIC\'s code, or a start further on)' % (len(other), other[0][1], ' of the 128K\'s ROM 0' if not other[0][0] else '')), True
    return None


def check(nex, z80, patch=None, tail=None, nexload=False, sysrom=None, remarks=None):
    """Boot the NEX and compare with the snapshot: registers (except R), RAM 0x4000-0xFFFF (patched
    RAM from the NEX's own banks 5/2/0, except the tail bytes), what slots 0/1 show (ROM3 or
    ROM3 + alt ROM patch bytes), paging lock, $8C. Returns a list of problems (empty = OK).
    nexload=True: the printer buffer starts as NEXLOAD leaves it (a build must put it back).
    remarks: a list that takes what could not be compared; without one it goes to stderr. Never a pass without a word."""
    import copy
    s = zt.load_snapshot(z80)
    if patch is None:
        patch = zt.plain_patch(s, tail[0] if tail else None)
    if patch is not None:
        patch = copy.deepcopy(patch)          # apply() again on a fresh snapshot, caller's object untouched
        patch.apply(s)
    needs = rom_missing(nex, zt.load_snapshot(z80), pc=s.pc, z80=z80)         # an engine's apply() may move the start (a file saved inside the ROM's interrupt)
    sysrom = sysrom if sysrom is not None else system_rom3()[0]
    st = boot(nex, own_start(nex, s.pc), nexload=nexload, sysrom=sysrom, after=_tail_addr(nex))
    R, mem, bad = st['R'], st['mem'], list(st['bad'])
    if needs and needs[1]:                               # Marsport 1.0: a reset at the first key on a Next, and every check passed on Sinclair's ROM
        bad.append(('no ROM of its own', needs[0]))
    w = lambda h, l: R[h] * 256 + R[l]
    got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11),
           "BC'": w(18, 19), "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14],
           'IM': R[27], 'IFF': R[26]}
    exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy,
           "BC'": s.bc_, "DE'": s.de_, "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i,
           'IM': s.im, 'IFF': s.iff1}
    bad += [('register', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
    top = s.port7ffd & 7 if s.is128 else 0             # the bank the snapshot has at 0xC000
    ram = s.banks[5] + s.banks[2] + s.banks[top]
    t0, t1 = tail if tail else (0, 0)
    rom0 = s.is128 and not s.port7ffd & 0x10 and not s.port1ffd & 0x04
    pc2 = set()
    ta = _tail_addr(nex)
    if rom0 and ta is not None and ta < 0x4000:          # tail_in_rom0: the PC put below SP for ROM 0's RET
        if (mem[s.sp - 2] | mem[s.sp - 1] << 8) != s.pc:
            bad.append(('the PC below SP', mem[s.sp - 2] | mem[s.sp - 1] << 8))
        pc2 = {s.sp - 2, s.sp - 1}
    diffs = [a for a in range(0x4000, 0x10000) if mem[a] != ram[a - 0x4000] and not t0 <= a < t1 and a not in pc2]
    if diffs:
        bad.append(('RAM differs', len(diffs), diffs[:6]))
    img = bytearray(sysrom)
    if getattr(patch, 'altrom', None) or getattr(patch, 'slot1', None):
        regs = zt.build_tail(s, 0x8000, patch.slot1, bool(getattr(patch, 'altrom', None)), getattr(patch, 'ram_slot1_after_alt', False))[3]
        rb = patch.slot1[1]
        if getattr(patch, 'altrom', None):
            img = rom_view(patch, sysrom)                    # hidden ROM with optional writable hook page
        else:
            img[0x2000:0x4000] = patch.page
        hit = regblock_overlap(patch, regs)              # the line below would hide them from the comparison
        if hit:
            bad.append(('hook bytes under the stub register block', len(hit), ['%04X' % a for a in hit[:6]]))
        img[rb:rb + len(regs)] = regs                    # register block written by the stub
        ta = _tail_addr(nex)
        if ta is not None and ta < 0x4000:              # the start-up tail in alt ROM image 1 (z80tonex tail_in_rom)
            t = zt.build_tail(s, ta, patch.slot1, bool(getattr(patch, 'altrom', None)),
                              getattr(patch, 'ram_slot1_after_alt', False), True)[0]
            img[ta:ta + len(t)] = t
    if zt.altrom0(patch):                                # alt image 0 = the 128K ROM 0 + the build's bytes
        lo0, hi0 = zt.altrom0(patch)
        img0 = bytearray(zt.rom128_0())
        img0[lo0:hi0] = patch.page[lo0 - 0x2000:hi0 - 0x2000]
        if bytes(st['alt'][0]) != bytes(img0):
            bad.append(('alt image 0 differs from the 128K ROM 0 + the build\'s bytes',))
        if rom0:
            img = img0                                   # ROM 0 paged: slots 0/1 show image 0
    if getattr(patch, 'altrom', None):
        if st['nr'][0x8C] != 0x80:
            bad.append(('$8C', st['nr'][0x8C]))
    elif st['nr'][0x8C] != 0:
        bad.append(('$8C', st['nr'][0x8C]))
    view = bytes(mem[a] for a in range(0x4000))
    if rom0 and not (getattr(patch, 'altrom', None) or getattr(patch, 'slot1', None) or zt.altrom0(patch)):
        own = system_roms()                                  # ROM 0 paged and no image of the build's: the machine's own ROM 0
        img = own[0] if own else view
        if not own:
            if remarks is None:
                print('WARN start check of %s: %s' % (os.path.basename(str(nex)), ROM0_UNSEEN), file=sys.stderr)
            else:
                remarks.append(ROM0_UNSEEN)
    if view != bytes(img):
        d = [a for a in range(0x4000) if view[a] != img[a]]
        bad.append(('slots 0/1 differ from the expected ROM image', len(d), d[:6]))
    locked = st['p7ffd'] & 0x30 == 0x30
    as_saved = s.is128 and st['p7ffd'] & 0x30 == s.port7ffd & 0x30      # a 128K game pages: unlocked as saved
    if not (locked or as_saved) or bool(st['p1ffd'] & 4) == rom0 or (rom0 and st['p7ffd'] & 0x10):
        bad.append(('paging', hex(st['p7ffd']), hex(st['p1ffd'])))
    s1 = patch.slot1[0] if getattr(patch, 'slot1', None) and (not getattr(patch, 'altrom', None) or getattr(patch, 'ram_slot1_after_alt', False)) else 0xFF
    if st['mmu'] != [0xFF, s1, 10, 11, 4, 5, 2 * top, 2 * top + 1]:
        bad.append(('MMU', st['mmu']))
    return bad


def start_selfcheck():
    """record_start / own_start on made-up records and a made-up tail: the plain build keeps the snapshot's PC, the
    others take the stated one, a tail that jumps elsewhere fails; no key: nothing changes. -> failures"""
    import tempfile
    bad, keep = [], (globals()['RECORDS'], globals()['start_pc'])
    with tempfile.TemporaryDirectory() as d:
        for name, extra in (('game', {'start_pc': '0xC101'}), ('game_two', {})):
            with open(os.path.join(d, name + '.json'), 'w', encoding='utf-8') as f:
                json.dump(dict(extra, outputs={'plain': {'file': name + '.nex'}}), f)
        globals()['RECORDS'], globals()['start_pc'] = d, lambda nex: 0xC101
        try:
            for nex, want in (('game.nex', 0x8973), ('game_sprites.nex', 0xC101), ('game_two_sprites.nex', 0x8973)):
                if own_start(nex, 0x8973) != want:
                    bad.append('own_start(%s) = %04X, want %04X' % (nex, own_start(nex, 0x8973), want))
            for path, fine in (((0x2A39, 0x2A3C, 0xC101), True), ((0x2A39, 0x9000, 0xC101), False)):
                R, ran = [0] * 25, iter((0x5B10,) + path)
                R[24] = 0x5B00

                def step():
                    R[24] = next(ran)
                try:
                    handover(step, R, 0x2A39, 0xC101)
                    got = True
                except RuntimeError:
                    got = False
                if got != fine:
                    bad.append('hand-over through %s: %s' % (path, got))
            globals()['start_pc'] = lambda nex: 0x8000
            try:
                own_start('game_sprites.nex', 0x8973)
                bad.append('a start_pc the build does not jump to was taken')
            except RuntimeError:
                pass
        finally:
            globals()['RECORDS'], globals()['start_pc'] = keep
    return bad


def selfcheck():
    """Synthetic cases (no game data; selftest --tools): the raster model ends a loading picture's hold (and a
    frozen line, the old model, never does), NR 0x1E/0x1F read as the hardware counts, and rom_paths reports a
    .nex whose boot never reaches the game start instead of raising (Spellbound, Three Weeks, Knight Tyme). -> list of failures."""
    import tempfile
    bad = []
    st = {}
    lo = [raster(st, 0x1F) for _ in range(RASTER_LINES)]
    hi = [raster(st, 0x1E) for _ in range(1)]
    if lo != [n & 0xFF for n in range(RASTER_LINES)] or hi != [1] or raster(st, 0x1F) != 0 or raster(st, 0x1E) != 0:
        bad.append('raster: NR 0x1F / 0x1E do not count lines 0-%d' % (RASTER_LINES - 1))
    # a ROM 0 run is known only by an entry of image "rom0" and only inside its range
    if _rom0_known([0x28, 0x36, 0x37, 0x2191], [('rom0', 0x28, 0x36, 'x'), (0, 0x2191, 0x2193, 'y')]) != ([0x28, 0x36], [0x37, 0x2191]):
        bad.append('rom_paths: rom_paths_known takes the wrong ROM 0 addresses')
    # the set-up's hold (Spellbound / Three Weeks / the loading stubs): 250 frames of "until line 192, until not"
    code = bytes.fromhex('21FA00' 'CD10C0' '2B' '7C' 'B5' '20F8' '00' + '00' * 4 +      # C000: LD HL,250 / CALL fr / ..
                         'CD20C0' 'FEC0' '20F9' 'CD20C0' 'FEC0' '28F9' 'C9' + '00' +   # C010 fr: one frame
                         '013B24' '3E1F' 'ED79' '04' 'ED78' 'C9')                     # C020 po: A = NR 0x1F
    hdr = bytearray(512)
    hdr[0:8] = b'NextV1.2'
    hdr[12:16] = bytes((0xF0, 0xBF, 0x00, 0xC0))             # SP 0xBFF0, PC 0xC000
    hdr[18 + 10] = 1
    hdr[139] = 10
    fd, nex = tempfile.mkstemp(suffix='.nex')
    os.write(fd, bytes(hdr) + code + bytes(16384 - len(code)))
    os.close(fd)
    bad += start_selfcheck()
    try:
        try:
            boot(nex, 0x9999, limit=2000)
            bad.append('a start the build never reaches passed')
        except RuntimeError:
            pass
        st = boot(nex, 0xC00B)
        if st.get('line') != 193:
            bad.append('raster: the hold ended at line %s, want 193 after 250 frames' % st.get('line'))
        old = globals()['raster']
        globals()['raster'] = lambda st, reg: 0              # the old model: NR 0x1F reads 0, the hold never ends
        try:
            boot(nex, 0xC00B, limit=300000)
            bad.append('raster control: a frozen line still ended the hold')
        except RuntimeError:
            pass
        finally:
            globals()['raster'] = old
        # a start-up that sends two bytes to the pattern port with OUTINB, and one with an ED code the Next does not have
        for code2, stop, want in (('2110C00E5BED90ED9000', 0xC009, [0xA7, 0x5C]), ('0000ED7700', 0xC004, 'ED 77 at C002')):
            code2 = bytes.fromhex(code2).ljust(16, b'\0') + b'\xA7\x5C'
            fd, nex3 = tempfile.mkstemp(suffix='.nex')
            os.write(fd, bytes(hdr) + code2.ljust(16384, b'\0'))
            os.close(fd)
            sent, port = [], NextPorts.write_port
            NextPorts.write_port = lambda s, r, p, v, *x: (sent.append(v) if p & 255 == 0x5B else None, port(s, r, p, v, *x))[1]
            try:
                R = boot(nex3, stop, limit=100)['R']
                if sent != want or (R[6], R[7]) != (0xC0, 0x12):
                    bad.append('boot: OUTINB sent %r, HL %02X%02X, want %r, C012' % (sent, R[6], R[7], want))
            except RuntimeError as e:
                if not isinstance(want, str) or want not in str(e):
                    bad.append('boot: a Next instruction: %s, want %r' % (e, want))
            finally:
                NextPorts.write_port = port
                os.remove(nex3)
        # Layer 2 write-over lies before RAM in slot 0 too (Enigma Force: its writes landed in the hook page): first 16K, bank offset 1,
        # second 16K, all 48K, off
        code4 = bytes.fromhex('ED91501E' '013B12' '3E01ED79' '3EA5320100' '3E11ED79' '3E5A320200' '3E41ED79' '3E3C320320' '3EC1ED79'
                              '3E77320180' '3E00ED79' '3E99320400')
        fd, nex4 = tempfile.mkstemp(suffix='.nex')
        os.write(fd, bytes(hdr) + code4.ljust(16384, b'\0'))
        os.close(fd)
        try:
            pg = boot(nex4, 0xC000 + len(code4), limit=100)['pages']
            got = [pg.get(n, bytes(8192))[a] for n, a in ((16, 1), (18, 2), (21, 3), (22, 1), (30, 4))]
            left = [pg.get(n, bytes(8192))[a] for n, a in ((30, 1), (30, 2), (4, 1))]
            if got != [0xA5, 0x5A, 0x3C, 0x77, 0x99] or any(left):
                bad.append('boot: Layer 2 write-over: %r in its pages, %r left in RAM' % (got, left))
        finally:
            os.remove(nex4)
        r = rom_paths([nex], [nex + '.rzx'])                 # no start-up tail: reported, nothing replayed
        if r[nex][0] != 'boot' or 'BOOT FAILED' not in r[nex][1][0]:
            bad.append('rom_paths: a .nex that does not boot was not reported (%s)' % (r[nex][:2],))
        # NEXLOAD's handle served before the start-up tail (Bravestarr's loader reads its own data first): seek to 0,
        # read 4 bytes to 0xD000 -> the header's "Next"; the old boot ran RST 8 into the ROM and never came back
        code = bytes.fromhex('ED910A10' '3AFFDA' '010000' '110000' '210000' 'CF9F' '2100D0' '010400' 'CF9D' '0000')
        hdr[140:142] = (0xFF, 0xDA)
        fd, nex2 = tempfile.mkstemp(suffix='.nex')
        os.write(fd, bytes(hdr) + code + bytes(16384 - len(code)))
        os.close(fd)
        try:
            m = boot(nex2, 0xC01B, after=0xC01A, limit=1000)['mem']
            if bytes(m[0xD000 + i] for i in range(4)) != b'Next':
                bad.append('handle: the read before the tail gave %r, want the header\'s "Next"' % bytes(m[0xD000:0xD004]))
        except RuntimeError as e:
            bad.append('handle: a handle call before the start-up tail was not served (%s)' % e)
        finally:
            os.remove(nex2)
    except Exception as e:                                   # noqa: BLE001
        bad.append('nextboot selfcheck raised %r' % e)
    finally:
        os.remove(nex)
    # the alternate ROM: on a Next it holds NextZXOS's own code, here nothing until the build writes it (the Next ROM's BEEPER
    # turns it on). A read of an image nothing filled stops the boot; one the set-up filled first is read as before
    switch = lambda v: bytes((0xED, 0x91, 0x8C, v))
    for label, fill in (('blank', b''), ('filled', switch(0xC0) + bytes.fromhex('3EC9' '320100'))):
        code = fill + switch(0x80) + bytes.fromhex('3A0100')              # LD A,(0x0001)
        fd, nex = tempfile.mkstemp(suffix='.nex')
        os.write(fd, bytes(hdr) + code + bytes(16384 - len(code)))
        os.close(fd)
        try:
            boot(nex, 0xC000 + len(code))
            said = None
        except RuntimeError as e:
            said = str(e)
        os.remove(nex)
        if ('blank alternate ROM' in (said or '')) != (label == 'blank') or (label == 'filled' and said):
            bad.append('alternate ROM, %s: %r' % (label, said))
    return bad + regblock_selfcheck()


def screen_selfcheck():
    """The shown screen follows NextReg 0x69 bit 6 and port 0x7FFD bit 3, the last write winning (a made-up .nex whose bank 5
    screen starts with 5 and bank 7's with 7, booted and read by bank128.shown_screen); 0x69 moves no paging. -> failures"""
    import tempfile
    from . import bank128
    hdr = bytearray(512)
    hdr[0:8] = b'NextV1.2'
    hdr[12:16] = bytes((0xF0, 0xBF, 0x00, 0x80))             # SP 0xBFF0, PC 0x8000 (bank 2: 7FFD never moves it)
    hdr[18 + 2] = hdr[18 + 5] = hdr[18 + 7] = 1
    hdr[139] = 2
    nr = lambda v: bytes((0xED, 0x91, 0x69, v))
    port = lambda v: bytes((0x01, 0xFD, 0x7F, 0x3E, v, 0xED, 0x79))          # LD BC,0x7FFD / LD A,v / OUT (C),A
    bad = []
    for label, code, want in (('neither', b'', 5), ('NR 0x69 only', nr(0x40), 7), ('0x7FFD only', port(8), 7),
                              ('NR 0x69 on, then 0x7FFD off', nr(0x40) + port(0), 5), ('0x7FFD on, then NR 0x69 off', port(8) + nr(0), 5),
                              ('NR 0x69 off, then 0x7FFD on', nr(0) + port(8), 7), ('0x7FFD off, then NR 0x69 on', port(0) + nr(0x40), 7)):
        data = bytes(hdr) + b''.join(bytes((b,)).ljust(16384, b'\0') for b in (5,)) + code.ljust(16384, b'\0') + \
            b'\x07'.ljust(16384, b'\0')                        # the file's bank order: 5, 2, 7
        fd, nex = tempfile.mkstemp(suffix='.nex')
        os.write(fd, data)
        os.close(fd)
        try:
            st = boot(nex, 0x8000 + len(code), limit=100)
            got = bank128.shown_screen(type('Sim', (), {'memory': st['mem']})(), st)[0]
            if got != want:
                bad.append('shown screen, %s: bank %d, want %d' % (label, got, want))
            if label == 'NR 0x69 only' and (st['p7ffd'] or st['mmu'][6:8] != [4, 5]):
                bad.append('shown screen: NR 0x69 moved the paging (7FFD %02X, slots 6-7 %r)' % (st['p7ffd'], st['mmu'][6:8]))
        except Exception as e:                               # noqa: BLE001
            bad.append('shown screen, %s: raised %r' % (label, e))
        finally:
            os.remove(nex)
    return bad


def regblock_selfcheck():
    """A synthetic 48K snapshot + hook page, booted through the real stub: clean hooks pass check(); hook bytes under
    the register block are reported (the Inferno m3a layout); a patch whose apply() moves the start out of the ROM's interrupt
    routine is booted to the moved start, not to the file's. -> list of failures."""
    import tempfile
    from .build import altrom_image
    hdr = bytearray(30)
    hdr[6:8] = (0x00, 0x80)                                  # PC 0x8000
    hdr[8:10] = (0x00, 0x90)                                 # SP 0x9000
    hdr[29] = 1                                              # IM 1; byte 12 = 0: uncompressed
    ram = bytearray(49152)
    ram[0x8000 - 0x4000] = 0x76

    class P:
        stub_extra, setup_call, hook_page_data, extra_banks, uses_printer_buffer = b'', None, b'', {}, False
        tail_addr = 0xA000

        start = None

        def apply(self, snap):
            snap.pc = self.start or snap.pc
    bad = []
    with tempfile.TemporaryDirectory() as d:
        z80, nex = os.path.join(d, 'g.z80'), os.path.join(d, 'g.nex')
        for label, under, pc, start in (('clean', False, 0x8000, None), ('overlap', True, 0x8000, None), ('moved start', False, 0x0049, 0x8000)):
            hdr[6:8] = pc.to_bytes(2, 'little')
            with open(z80, 'wb') as f:
                f.write(bytes(hdr) + bytes(ram))
            p = P()
            p.start = start
            page, rb, span = altrom_image(rom48(), 0x386E, bytes([0xC9] * 16))
            p.slot1, p.altrom = (24, rb), span
            if under:                                            # cap_in at rom_end + 3, as Inferno m3a
                page = bytearray(page)
                page[rb + 3 - 0x2000:rb + 8 - 0x2000] = bytes.fromhex('F3ED910703')
            p.page = bytes(page)
            p.extra_banks = {12: p.page + bytes(8192)}
            try:
                _, t, data, _ = zt.convert(z80, nex, quiet=True, patch=p)
                got = check(nex, z80, p, (t, t + len(data)))
            except Exception as e:                                # noqa: BLE001
                bad.append('regblock %s raised %r' % (label, e))
                continue
            found = [x for x in got if x[0] == 'hook bytes under the stub register block']
            if under and (not found or found[0][1] != 5):
                bad.append('regblock: hook bytes under the register block not reported (%s)' % (got,))
            if not under and got:
                bad.append('regblock: %s layout reported %s' % (label, got))
    return bad


if __name__ == '__main__':
    print(check(sys.argv[1], sys.argv[2]) or 'OK')
