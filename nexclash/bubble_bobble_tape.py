"""Bubble Bobble's tape route (the .nxc on the TOSEC tape): the Bleepload loader fed from the player's tape, the game's
sites written by an installer after the controls menu, the cheats as trainers the installer reads. games/bubble_bobble.md "NXC".

Where (Dean's note, 2026-11-30: written up so it can move onto the shared tape mechanism):
- Start: tap2sna --start 52480 of the TZX (the loader's entry), with the stage-1 trampoline at 52596 and the feeder
  page in 128K bank 4 (Next page 8): the same in the clash-fix-on build and in the start the fix-off route writes.
- Tape: the loader's 191 blocks (the tape's blocks 5-195, raw, the flag first) in 512-byte slots of banks 20-25 (Next
  pages 40-51), 16 a page: the .nxc takes them from the player's tape.
- Stage 2 (the loader's second part, decrypted to 0xFA00 by its own code): its block routine (64144) and its end (64106)
  reached through trampolines planted by XOR into block 44's encrypted bytes (the block's checksum kept by a dead byte of
  the replaced routine).
- At stage 2's end the feeder page writes a trampoline over the game's entry 36035 (after the controls menu); there
  fp_inst writes the chosen cheats (the .nxc's trainers POKE their flags in the feeder page: with the fix on and off)
  and, when the alt ROM holds this build's hooks (the fix on), the game's sites (STAB, each checked first); then the
  game's 8 bytes go back and it runs on from 36035.
"""
import hashlib
import os

from . import bubble_bobble as B

TZX = 'Bubble Bobble (1987)(Firebird Software)[48-128K].tzx'
TZX_MD5 = '05d19da37f3af12f91b1aa8f7a069809'
START = 'bubble_bobble_tape_start.z80'          # tap2sna -c machine=128 --start 52480 TZX (SkoolKit 10.1)
LOADED = 'bubble_bobble_loaded.z80'             # tap2sna -c machine=128 TZX: the end of the real tape
FPAGE, FBANK = 8, 4
TAPE_BANKS = tuple(range(20, 26))
NBLOCKS = 191
FEED1 = 52596
FEED1_OLD = bytes.fromhex('d5e5dde5dd2100fecd25ce3eff37')
ENTRY, ENTRY_OLD = 36035, bytes.fromhex('f331dd96cdf395fb')     # DI / LD SP,38621 / CALL 38387 / EI
TRAMP2 = bytes.fromhex('f3ed915008c30900')    # DI / NEXTREG 0x50,8 / JP 9 (fp_inst; out through ROM 0x0D6A's RET)
# The feeder's ways back to the ROM: the byte after its NEXTREG 0x50,0xFF, the same in Sinclair's 48K ROM (the alt
# ROM's base, the fix on) and in NextZXOS's ROM 3 (the fix off's plain .nex): BEEPER's EI / RET, TEMPS' RET
ROM_EXITS = {0x03F6: b'\xFB\xC9', 0x0D6A: b'\xC9'}
# The controls menu's player 2 heading. Its print routine (63499) counts the lines it is asked to print and leaves out
# the one whose count is player 1's choice (that choice is not offered again); the count is put back by one between
# the "1. KEYBOARD" line and the heading, so the heading shares the keyboard's count and is left out with it: after
# player 1 chose the keyboard and defined keys, player 2's menu showed no "CHOOSE CONTROL FOR PLAYER 2" and looked
# stuck (the owner, 2026-11-30; the original does it too). The heading printed first, the count put back before it:
# every option keeps its count, the heading never matches one, and the count ends where it did.
MENU_FIX = (62995,
            bytes.fromhex('dd2134f93e09210048cd0bf8' '2129f835' 'dd2118f93e02218040cd0bf8'),   # keyboard line, DEC, heading
            bytes.fromhex('2129f835' 'dd2118f93e02218040cd0bf8' 'dd2134f93e09210048cd0bf8'))   # DEC, heading, keyboard
TRAMP1 = bytes.fromhex('f3ed915008c30000')    # DI / NEXTREG 0x50,8 / JP 0 (out through ROM 0x03F6's EI / RET)
MENU = 62908                                    # the controls menu: the loader's work done
# stage 2 (decrypted): the bytes the plant replaces, from 64106 and 64144
S2_64106 = bytes.fromhex('3e0232')
S2_64144 = bytes.fromhex('d5e5dd2100fe1109013eff37140815f33e0fd3fedbfe1fe620f6024fbfcd1dfb30fb26640600cd19fb00069ccd19fb30'
                         'ec3ec6b830e72520f106c9cd1dfb30dd78fed430f4cd1dfb30d379ee034f2600')
# the planted trampolines use port I/O (0x243B / 0x253B), not NEXTREG: code made at run time (the boot model runs
# Z80N instructions only where the .nex holds them); BC is dead after stage 2's routine, saved around its end
PLANT = {64106: b'\xC3' + (64168).to_bytes(2, 'little'),
         64144: bytes.fromhex('f3013b243e50ed7904' '3e08ed79' 'cd0300' '3effed79' 'afc9'),
         64168: bytes.fromhex('c5013b243e50ed7904' '3e08ed79' 'cd0600' '3effed79' 'c1' '3e02326b5c' 'c36ffa')}
BALANCE = 64204                                 # a byte of stage 2's replaced routine: keeps block 44's checksum
# cheats: (option, menu name, help, ((address, original, new), ...)); each write is an entry of the feeder page's
# FP_CHEATS with its own flag, which the option's trainer POKEs; fp_inst checks the original bytes (games/bubble_bobble.md)
CHEATS = (
    ('lives', 'Infinite lives', 'Lives never run out.', ((43873, 'f2', 'c3'),)),
    ('immunity', 'Immunity', 'Enemies and their shots do not hurt you.', ((43835, '56', '96'),)),
    ('fast', 'Fast bubbles', 'Your bubbles fly faster from your first lost life on.', ((43933, '07', '03'),)),
    ('long', 'Long bubbles', 'Your bubbles fly further from your first lost life on.', ((43929, '08', '10'),)),
    ('after', 'Immunity after death', 'You cannot be hurt after losing a life.', ((44002, '28103a', 'c3f4ab'),)),
    # the pause wait (36854, DI / LD A,4 / OUT / LD A,254 / IN) left for the next round: POP AF, the tune back (CALL
    # 36362), the return address dropped (POP HL), JP 36105: the stack as a finished round leaves it (the archive form
    # left 4 bytes a pause and crashed at game over after a few)
    ('pause', 'Pause skips the round', 'Pausing the game takes you on to the next round.',
     ((36854, 'f33e04d3fe3efedb', 'f1cd0a8ee1c3098d'),)),
    # the game's set-up (38623, run at the start and after each game over) zeroes the round (XOR A / LD (34313),A at
    # 38650; A is 0 already from 43593): DEC (34313) instead, and 34313 = 1 at the entry, so the first game starts on
    # round 1 and the next on the round where the last one ended (each round's start adds one)
    ('continue', 'Continue on same round', 'After game over, the next game starts on the round you reached.',
     ((38650, 'af320986', '21098635'), (34313, '00', '01'))),
)



def md5(b):
    return hashlib.md5(bytes(b)).hexdigest()


def tape_blocks(tzx_bytes):
    """The loader's 191 blocks, raw (flag, data, parity)."""
    from . import tapeset
    if md5(tzx_bytes) != TZX_MD5:
        raise ValueError('not the TOSEC tape (MD5 %s)' % TZX_MD5)
    bl = tapeset.data_blocks(tzx_bytes, 'tzx')[4:]
    if len(bl) != NBLOCKS or any(b[0] != 0xFF or len(b) > 512 for b in bl):
        raise ValueError('unexpected tape blocks')
    return [bytes(b) for b in bl]


def tape_banks(blocks):
    """{bank: 16K}: block k at page 40 + k // 16, offset 512 (k % 16)."""
    raw = bytearray(len(TAPE_BANKS) * 16384)
    for k, b in enumerate(blocks):
        raw[512 * k:512 * k + len(b)] = b
    return {bank: bytes(raw[16384 * i:16384 * (i + 1)]) for i, bank in enumerate(TAPE_BANKS)}


def plant():
    """[(buffer offset, XOR)]: block 44 (copied to 0xFA00) made to decrypt to the stage-2 trampolines."""
    orig = {64106 + i: v for i, v in enumerate(S2_64106)}
    orig.update({64144 + i: v for i, v in enumerate(S2_64144)})
    out, x = [], 0
    for a, new in PLANT.items():
        for i, v in enumerate(new):
            d = orig[a + i] ^ v
            if d:
                out.append((1 + a + i - 0xFA00, d))
                x ^= d
    if x:
        out.append((1 + BALANCE - 0xFA00, x))
    return out


def cheat_flags(prof=None):
    """{option: [offset of each write's flag in the feeder page]} (the option's trainer POKEs 1 there, bank 4)."""
    prof = prof or B.load_profile()
    at = int(prof['hooks']['syms']['FP_CHEATS'], 16)
    out = {}
    for o, _, _, writes in CHEATS:
        out[o] = []
        for _, old, _ in writes:
            out[o].append(at)
            at += 4 + 2 * len(bytes.fromhex(old))
    return out


def feeder_page(prof=None, options=()):
    """The feeder page (8K, Next page 8): its code, the site table's place and this build's alt ROM signature, the
    loader's and the game's bytes the trampolines cover, the cheats (flags set for options) and block 44's plant."""
    prof = prof or B.load_profile()
    h = prof['hooks']
    syms = {k: int(v, 16) for k, v in h['syms'].items()}
    pg = bytearray(8192)
    code = bytes.fromhex(h['feed'])
    pg[:len(code)] = code

    def put(sym, data):
        pg[syms[sym]:syms[sym] + len(data)] = data
    put('FP_STAB', syms['STAB'].to_bytes(2, 'little'))
    put('FP_SIG', bytes.fromhex(h['rom'])[:4])
    put('FP_OLD1', FEED1_OLD[:len(TRAMP1)])
    put('FP_OLD2', ENTRY_OLD)
    end = bytearray()                                 # fp_end2's table: the trampoline, the menu's heading
    for k, (a, old, new) in ((0, (ENTRY, ENTRY_OLD, TRAMP2)), (NBLOCKS, MENU_FIX)):   # the menu once every block
        end += bytes([len(old), k, a & 255, a >> 8]) + old + new                      # is in (the loader changes it)
    if len(end) + 1 > syms['FP_CHEATS'] - syms['FP_END']:
        raise ValueError('the end table outgrew its space')
    put('FP_END', bytes(end) + b'\0')
    ct = bytearray()
    for o, _, _, writes in CHEATS:
        for a, old, new in writes:
            old, new = bytes.fromhex(old), bytes.fromhex(new)
            ct += bytes([1 if o in options else 0, a & 255, a >> 8, len(old)]) + old + new
    ct += b'\xff'
    if len(ct) > 96:
        raise ValueError('the cheat table outgrew its space')
    put('FP_CHEATS', bytes(ct))
    pt = plant()
    if len(pt) > 64:
        raise ValueError('the plant outgrew its table')
    t = bytearray([len(pt)])
    for off, d in pt:
        t += bytes([off & 255, off >> 8, d])
    put('FP_PLANT', bytes(t))
    return bytes(pg)


PB_AT, PB_LEN = 0x5B00, 88
PB_MD5 = '08ae0803c241389e6ef6a8c476d1f603'   # the 128K ROM's routines there in the start (SWAP, YOUNGER, ...)


def start_banks(raw_start, prof=None):
    """The tape start's 128K banks with the stage-1 trampoline, the feeder page (bank 4) and 0x5B00-0x5B57 zeroed: the
    128K ROM's paging routines, which the 48K ROM and the loader never call and the loader's own code replaces (the
    loader check: every byte at the menu as the real load's). With the clash fix off the plain .nex builds its start-up
    tail there (the start's SP, 0xC339, leaves it no place below); without it the fix off got the start as a .z80,
    without the tape banks the feeder reads."""
    from . import nxc
    banks = {b: bytearray(v) for b, v in nxc.snapshot_of(bytes(raw_start), nxc.KIND_Z80).banks.items()}
    at = FEED1 - 0xC000
    if bytes(banks[0][at:at + len(FEED1_OLD)]) != FEED1_OLD:
        raise ValueError('tape start: unexpected code at %d' % FEED1)
    if any(banks[FBANK]):
        raise ValueError('tape start: bank 4 is not empty')
    banks[0][at:at + len(TRAMP1)] = TRAMP1
    banks[FBANK][:8192] = feeder_page(prof)
    pb = PB_AT - 0x4000
    if md5(banks[5][pb:pb + PB_LEN]) != PB_MD5:
        raise ValueError('tape start: unexpected bytes at 0x5B00')
    banks[5][pb:pb + PB_LEN] = bytes(PB_LEN)
    return {b: bytes(v) for b, v in banks.items()}


def tape_start(raw_start, path=None):
    """The .nxc's start (TAP1, the clash fix on and off): the loader's entry with the trampoline and the feeder."""
    from . import nxc
    out = nxc.start_snapshot(nxc.start_header(bytes(raw_start)), start_banks(raw_start))
    if path:
        open(path, 'wb').write(out)
    return out


def stab(patch):
    """fp_inst's site table (STAB in the alt ROM): address, n, n original bytes, the JP."""
    out = bytearray()
    for a, old, new in patch.sites:
        out += bytes([a & 255, a >> 8, len(old)]) + old + new
    return bytes(out) + b'\0\0'


class TapePatch(B.BubblePatch):
    """The sprite build from the tape start: no game site at boot (fp_inst writes them), the feeder in bank 4, the
    tape's blocks in banks 20-25."""
    name = 'Bubble Bobble figures -> hardware sprites, from its tape (fed loader, installer at the game entry)'

    def __init__(self, blocks, options=(), **kw):
        self.blocks = blocks
        self.options = tuple(options)
        super().__init__(**kw)
        code = bytearray(self.rom_code)
        st = stab(self)
        at = self.syms['STAB'] - B.ROM_ORG
        if len(st) > 16 * 11:
            raise ValueError('the site table outgrew its space')
        code[at:at + len(st)] = st
        self.rom_code = bytes(code)
        self.page[B.ROM_ORG - 0x2000:B.ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self._banks()

    def _banks(self):
        super()._banks()
        self.extra_banks.update(tape_banks(self.blocks))

    def apply(self, snap):
        if not snap.is128 or snap.port7ffd & 0x17 != 0x10:
            raise ValueError('Bubble Bobble tape start expects the 128K loader (7FFD: ROM 1, bank 0)')
        at = FEED1 - 0xC000
        cur = bytes(snap.banks[0][at:at + len(TRAMP1)])
        if cur not in (TRAMP1, FEED1_OLD[:len(TRAMP1)]):
            raise ValueError('unexpected code at %d' % FEED1)
        b0 = bytearray(snap.banks[0])
        b0[at:at + len(TRAMP1)] = TRAMP1
        snap.banks[0] = bytes(b0)
        b4 = bytearray(snap.banks[FBANK])
        b4[:8192] = feeder_page(self.prof, self.options)
        snap.banks[FBANK] = bytes(b4)
        pb = PB_AT - 0x4000
        b5 = bytearray(snap.banks[5])
        if any(b5[pb:pb + PB_LEN]) and md5(b5[pb:pb + PB_LEN]) != PB_MD5:
            raise ValueError('unexpected bytes at 0x5B00')
        b5[pb:pb + PB_LEN] = bytes(PB_LEN)                # as start_banks: the same start with the fix on and off
        snap.banks[5] = bytes(b5)
        from . import z80tonex as zt
        regs = zt.build_tail(snap, 0x8000, self.slot1, True)[3]
        self.page[self.regblock - 0x2000:self.regblock - 0x2000 + len(regs)] = regs
        self._banks()


def build(start_z80, tzx_bytes, out, look='enhanced', options=()):
    """The tape build (the .nxc's base or a variant): -> (patch, path)."""
    from . import z80tonex as zt
    patch = TapePatch(tape_blocks(tzx_bytes), options, look=look)
    zt.convert(str(start_z80), str(out), patch=patch, quiet=True, keep_printer_buffer=True)
    data = open(out, 'rb').read()
    open(out, 'wb').write(zt.automap_off(data))
    return patch, out


def loader_check(nex, loaded_z80, limit=80_000_000):
    """The NEX booted (with and without NEXLOAD's printer buffer) through the fed loader to the controls menu (62908):
    every RAM byte of the 8 banks against the real tape's run to the same point (loaded_z80 run on), the system
    variable FRAMES (the load is instant here) and 32 bytes of dead stack below SP apart; bank 4 is the feeder's.
    The installer's trampoline at 36035, the menu's heading fix (MENU_FIX) and stage 2's dead stack (0x60C0-0x60FC, below its SP 0x60FD;
    the game writes its graphics there later) are the only other differences allowed. -> (problems, counts)."""
    from skoolkit.snapshot import Snapshot
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import from_snapshot
    from . import nextboot
    ref = from_snapshot(Simulator, Snapshot.get(loaded_z80), config={'int_active': 0})
    R, m, ops = ref.registers, ref.memory, ref.opcodes
    n = 0
    while R[24] != MENU and n < 2_000_000:
        ops[m[R[24]]]()
        n += 1
    if R[24] != MENU:
        return ['the real load never reaches the menu'], {}
    exp = [bytes(m.banks[b]) for b in range(8)]
    bad, counts = [], {}
    for nexload in (True, False):
        st = nextboot.boot(nex, MENU, limit=limit, nexload=nexload)
        sp = st['R'][12]
        equal = 0
        for b in range(8):
            if b == FBANK:
                continue
            from .nextmodel import st_page
            cur = bytes(st_page(st, 2 * b)) + bytes(st_page(st, 2 * b + 1))
            base = {5: 0x4000, 2: 0x8000}.get(b, 0xC000)
            d = [i for i in range(16384) if cur[i] != exp[b][i]
                 and not (b == 5 and base + i in (23672, 23673, 23674))
                 and not (base + i < sp and sp - 32 <= base + i)
                 and not (b == 5 and 0x60C0 <= base + i < 0x60FD)     # stage 2's dead stack (SP 0x60FD): the
                 and not (b == 2 and ENTRY <= base + i < ENTRY + 8)   # game's graphics later; the installer's
                 and not (b == 0 and MENU_FIX[0] <= base + i < MENU_FIX[0] + len(MENU_FIX[1]))]   # trampoline; the
            if b == 2 and cur[ENTRY - base:ENTRY + 8 - base] != TRAMP2:      # menu's heading
                bad.append(('the installer\'s trampoline not at 36035', 'NEXLOAD' if nexload else ''))
            mf = MENU_FIX[0] - base
            if b == 0 and (cur[mf:mf + len(MENU_FIX[2])] != MENU_FIX[2] or exp[b][mf:mf + len(MENU_FIX[1])] != MENU_FIX[1]):
                bad.append(('the menu\'s heading fix not in place', 'NEXLOAD' if nexload else ''))
            equal += 16384 - len(d)
            if d:
                bad.append(('bank %d: %d bytes differ' % (b, len(d)), [hex(base + i) for i in d[:6]],
                            'NEXLOAD' if nexload else ''))
        counts['bytes equal' + (' (NEXLOAD)' if nexload else '')] = equal
        if st['mmu'][:2] != [0xFF, 0xFF]:
            bad.append(('slots 0 / 1 not ROM at the menu', st['mmu']))
    return bad, counts


# The controls menu (62908): player 1, then player 2, each 1 keyboard (four keys defined, then Y at "ALL OK ?"), 2
# Sinclair, 3 Kempston, 4 cursor; player 2 is not offered player 1's choice but Sinclair. Every path, with a different
# set of keys for each keyboard, ends at the game's entry 36035.
KEYSETS = (('Q', 'A', 'O', 'P'), ('Z', 'X', 'N', 'M'), ('K', 'L', 'S', 'D'), ('ENTER', 'SPACE', 'B', 'V'),
           ('6', '7', '8', '9'), ('W', 'E', 'R', 'T'))
CONTROLS = tuple((p1, p2) for p1 in '1234' for p2 in '1234' if p2 != p1 or p2 == '2')
HEADING = (0x4080, 27)            # "CHOOSE CONTROL FOR PLAYER n": row 4, from column 0 (its 27 characters)


def _heading_shown(m):
    """Whether the controls menu's heading has ink on the screen (row 4)."""
    a, n = HEADING
    return any(m.sim.memory[a + 256 * line + c] for line in range(8) for c in range(n))


def controls_state(loaded_z80, p1='2', p2='2', k1=0, k2=1, fix=True):
    """The real load run on (the end of the tape) with the menu's heading fix as fp_end2 makes it, controls p1 and p2
    chosen (a keyboard defined with KEYSETS[k1] / [k2]), to the game's entry 36035: (machine stopped there with the
    game's 8 bytes in place, (registers, banks, 7FFD), [problems]). 36035 holds DI / JR $ until the machine is there,
    so the state is that of the game's own first instruction."""
    from .machine import Machine, PC
    m = Machine(loaded_z80)
    mem, bad = m.sim.memory, []
    if bytes(mem[ENTRY + i] for i in range(8)) != ENTRY_OLD:
        raise ValueError('the loaded state has no game entry at 36035')
    for i, v in enumerate(b'\xF3\x18\xFE'):
        mem[ENTRY + i] = v
    plan, f = {}, 50

    def press(key, hold=6, gap=30):
        nonlocal f
        for i in range(hold):
            plan[f + i] = key
        f += gap

    def choose(c, k):
        press(c)
        if c == '1':
            for key in KEYSETS[k % len(KEYSETS)]:
                press(key)
            press('Y')
    choose(p1, k1)
    heading_at = f - 4
    choose(p2, k2)
    end, f0 = f + 150, f
    for f in range(end + 1500):
        if f == 40 and fix:                           # the menu's heading fix, as fp_end2 writes it before the menu
            a, old, new = MENU_FIX
            if 62908 not in m.cov or bytes(mem[a + i] for i in range(len(old))) != old:
                raise ValueError('the controls menu is not where the fix expects it')
            for i, v in enumerate(new):
                mem[a + i] = v
        if f == heading_at and not _heading_shown(m):
            bad.append(('no heading on player 2\'s menu', p1, p2))
        m.frame(frozenset([plan[f]]) if f in plan else frozenset())
        if f > f0 and m.sim.registers[PC] == ENTRY + 1:
            break
    else:
        return m, None, bad + [('the game\'s entry 36035 never reached', p1, p2)]
    for i, v in enumerate(ENTRY_OLD):
        mem[ENTRY + i] = v
    m.sim.registers[PC] = ENTRY
    state = (list(m.sim.registers), [list(mem.banks[b]) for b in range(8)], m.out7ffd)
    return m, state, bad


def menu_state(loaded_z80):
    """controls_state's (registers, banks, 7FFD) for Sinclair for both players."""
    m, state, bad = controls_state(loaded_z80)
    if state is None or bad:
        raise ValueError('the menu never reached the game entry 36035: %s' % bad)
    return state


def play_case(m, options=(), players=1):
    """The machine from controls_state played on as the clash fix off runs it (the installer's cheats written, the
    original code): the title's 1 or 2, then round 1 must be in play with that many players. -> [problems]."""
    mem, bad = m.sim.memory, []
    for o, _, _, writes in CHEATS:
        if o in options:
            for a, old, new in writes:
                if bytes(mem[a + i] for i in range(len(bytes.fromhex(old)))) != bytes.fromhex(old):
                    return [('cheat %s: original bytes not there' % o, a)]
                for i, v in enumerate(bytes.fromhex(new)):
                    mem[a + i] = v
    key = frozenset([str(players)] if players else [])
    for f in range(1100):
        m.frame(key if f in range(500, 506) or f in range(700, 706) else frozenset())
    if mem[34313] != 1:
        bad.append(('not round 1', mem[34313]))
    bob = mem[0xFD8C] or mem[0xFD8D]                  # player 2's struct (0xFD8A) placed: two players
    if not mem[65220] or (players == 2) != bool(bob):
        bad.append(('players in play', mem[65220], bob, players))
    return bad


def controls_check(patch, loaded_z80, say=None):
    """Every controls path (CONTROLS, keyboards with different keys), each started with one player and with two: the
    heading on player 2's menu, the game's entry reached, the installer there (fix on and off; no cheat, all), and
    the game played on to round 1 with those players. -> (problems, paths checked)."""
    from . import nextboot
    all_cheats = tuple(c[0] for c in CHEATS)
    bad, n = [], 0
    for name, rom in (('the alt ROM', patch.rom_image()), ("Sinclair's ROM", B._rom48()),
                      (nextboot.system_rom3()[1], nextboot.system_rom3()[0])):
        for a, want in ROM_EXITS.items():             # the feeder's ways back to the ROM
            if bytes(rom[a:a + len(want)]) != want:
                bad.append(('%s at %d is not the exit the feeder needs' % (name, a),))
    for i, (p1, p2) in enumerate(CONTROLS):
        for players in (1, 2):
            m, state, b = controls_state(loaded_z80, p1, p2, k1=2 * i, k2=2 * i + 1)
            if state is not None:
                for opts in ((), all_cheats):
                    for fix in (True, False):
                        b += [x + (p1, p2) for x in installer_case(patch, state, opts, fix_on=fix)]
                b += [x + (p1, p2) for x in play_case(m, ('lives', 'continue') if i % 2 else (), players)]
            bad += b
            n += 1
            if say:
                say('controls %s / %s, %d player%s: %s' % (p1, p2, players, 's' if players == 2 else '',
                                                          'PASS' if not b else 'FAIL %s' % b[:3]))
    m, _, b = controls_state(loaded_z80, '1', '2', fix=False)       # negative controls: the menu as the original
    if not any('heading' in x[0] for x in b):                     # draws it, and a game never started
        bad.append(('negative: the missing heading not caught',))
    if not play_case(m, (), 0):
        bad.append(('negative: a game not started not caught',))
    return bad, n


def installer_case(patch, state, options=(), fix_on=True, rom=None):
    """The game's entry from the state at 36035 (menu_state) with the installer's trampoline there: fp_inst writes each
    chosen cheat (only those), with the fix on every site as the verified build has it (with it off none: the alt ROM
    not this build's), puts the game's bytes back and goes on at 36035 with every register kept. -> [problems]."""
    import copy
    regs, banks0, o7 = state
    banks = [list(b) for b in banks0]
    banks[FBANK][:8192] = feeder_page(patch.prof, options)
    banks[2][ENTRY - 0x8000:ENTRY - 0x8000 + 8] = TRAMP2
    p2 = copy.copy(patch)
    p2.sites = []
    if not fix_on:                                    # the ROM the plain .nex pages: NextZXOS's ROM 3 when the
        from . import nextboot                        # toolkit is given it (NEXCLASH_NEXT_ROM), else Sinclair's
        r = bytes(rom or nextboot.system_rom3()[0])
        p2.rom_image = lambda: r
    sim, mem, ns = B._hook_machine(p2, regs, banks, o7)
    mem.pages[FPAGE] = bytes(banks[FBANK][:8192])
    R, ops = sim.registers, sim.opcodes
    R[24] = ENTRY
    n = 0
    while n == 0 or R[24] != ENTRY:
        ops[mem[R[24]]]()
        n += 1
        if n > 400000:
            break
    bad = []
    if R[24] != ENTRY or n > 400000:
        bad.append(('fp_inst did not come back to 36035', R[24]))
    if [R[i] for i in B.CMP if i not in (15, 25, 26)] != [regs[i] for i in B.CMP if i not in (15, 25, 26)]:
        bad.append(('registers changed',))

    def get(a, n_):
        return bytes(mem[a + k] for k in range(n_))
    for a, old, new in patch.sites:
        if get(a, len(new)) != (new if fix_on else old[:len(new)]):
            bad.append(('site %s' % ('not written' if fix_on else 'written with the fix off'), a))
    for o, _, _, writes in CHEATS:
        for a, old, new in writes:
            want = bytes.fromhex(new) if o in options else bytes.fromhex(old)
            if get(a, len(want)) != want:
                bad.append(('cheat %s wrong' % o, a))
    if get(ENTRY, 8) != ENTRY_OLD:
        bad.append(('36035 not put back',))
    if ns.nr[0x50] != 0xFF:
        bad.append(('slot 0 left mapped',))
    return bad


def checks(ref_dir, out, say=print):
    """The tape route's gate, run with every whole verify (bubble_bobble.auto) and by make_nxc: the Enhanced tape
    build booted through the fed loader to the controls menu against the real tape's run (loader_check), then every
    controls path to round 1 with one and two players and the installer from each (controls_check). -> passed."""
    if not all(os.path.exists(os.path.join(ref_dir, f)) for f in (START, LOADED, TZX)):
        say('Tape      : the tape inputs are not in %s: SKIPPED' % ref_dir)
        return True
    tzx = open(os.path.join(ref_dir, TZX), 'rb').read()
    patch, nex = build(os.path.join(ref_dir, START), tzx, os.path.join(out, 'bubble_bobble_tape_check.nex'))
    bad, counts = loader_check(nex, os.path.join(ref_dir, LOADED))
    say('Tape      : loader check, %s -> %s' % (counts, 'PASS' if not bad else 'FAIL %s' % bad[:4]))
    cbad, n = controls_check(patch, os.path.join(ref_dir, LOADED))
    say('Tape      : %d controls paths (every menu choice, one and two players, the installer fix on and off) to '
        'round 1 play, 2 negative controls -> %s' % (n, 'PASS' if not cbad else 'FAIL %s' % cbad[:4]))
    return not bad and not cbad


ONE = 'One colour'
HELP = {'fix': 'Every moving figure a sprite in full painted colour.',
        'colours': 'One colour for each kind of figure, not the painting.'}
NOTES = ('Bub, Bob, the enemies, the bubbles and letters, the fruit and power-ups, the rocks, fireballs and bottles, the '
         'giant bonus items and the round 80 boss are Next hardware sprites painted in full colour. One colour gives '
         'each kind of figure a single colour instead. The patch starts from the original Firebird tape: its loader '
         'is handed each block from memory filled from your tape, with the clash fix on or off.')
CHANGES = '1.0: first release.'
PROOF = {
    'replay': 'Three recordings (154,944 frames: rounds 1 to 81 with the boss, and a two-player game to game over) in '
              'lockstep in both looks: every register after every hook, all RAM at every frame end, every figure '
              'draw\'s pixels against its sprites: identical',
    'emulator': 'OverSpec: from this patch\'s menu to round 1 play in both looks and with a cheat on; pace +0.00% and a '
                '15-minute soak in both looks; the loader fed from the tape checked to the controls menu against the '
                'real tape load, every RAM byte',
    'hardware': 'not tested'}


def make_nxc(ref_dir, build_dir, out, patch_by='Jon Attree', say=print):
    """GAME.nxc: the Enhanced tape build as the base, the one-colour look as the colour option (renamed by
    colours_label), the cheats as trainers (each POKEs its flag in the feeder page), the TOSEC tape as the target with its blocks in
    banks 20-25, the loading picture while patching; every combination of options rebuilt and compared."""
    import itertools
    from . import nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    B.load_table(ref_dir)
    tzx = os.path.join(ref_dir, TZX)
    game = open(tzx, 'rb').read()
    raw = open(os.path.join(ref_dir, START), 'rb').read()
    os.makedirs(build_dir, exist_ok=True)
    tstart = os.path.join(build_dir, 'bubble_bobble_tape_start.z80')
    tape_start(raw, tstart)
    screen = open(os.path.join(ref_dir, B.LOADING), 'rb').read()
    built = {}

    def variant(look, options):
        key = (look, tuple(sorted(options)))
        if key not in built:
            name = 'bubble_bobble_tape_%s%s' % (look, ''.join('_' + o for o in key[1]))
            p = os.path.join(build_dir, name + '.nex')
            build(tstart, game, p, look, options)
            built[key] = B.loading_variant(p, screen, p[:-4] + '_loading.nex')
        return built[key]
    base = variant('enhanced', ())
    argv = ['make', base, tzx, '--start', tstart, '-o', out, '--file', TZX, '--title', 'Bubble Bobble',
            '--publisher', 'Firebird, 1987', '--patch-version', '1.0', '--no-cap', '--zxdb', '722',
            '--colours', '%s=%s' % (ONE, variant('plain', ())), '--colours-label', ONE, '--patch-by', patch_by]
    for b in TAPE_BANKS:
        argv += ['--tape-bank', str(b)]
    for k, v in PROOF.items():
        argv += ['--proof', '%s=%s' % (k, v)]
    if not checks(ref_dir, build_dir, say):
        raise ValueError('the tape route\'s checks failed')
    lines = nxcout.run_make(nxc, argv, say)
    flags = cheat_flags()
    pok = os.path.join(build_dir, 'bubble_bobble_cheats.pok')
    with open(pok, 'w') as g:                         # the trainers: each sets its flag in the feeder page (bank 4)
        for o, name, _, _ in CHEATS:
            g.write('N%s\n' % name + ''.join('%s 4 %d 1 0\n' % ('Z' if i == len(flags[o]) - 1 else 'M', 0xC000 + at)
                                             for i, at in enumerate(flags[o])))
        g.write('Y\n')
    tmp = out + '.pok.nxc'
    lines += nxcout._run(nxc, ['import-pok', out, pok, tzx, '-o', tmp])
    os.replace(tmp, out)
    f = open(out, 'rb').read()
    for k, v in (('build_screen', 'nex'), ('nexclash', open(os.path.join(B._HERE, '..', 'VERSION')).read().strip()),
                 ('notes', NOTES), ('changes', CHANGES), ('tested', 'not yet on hardware'),
                 ('cheats_source', 'the archive .pok (Spectrum Computing); Pause skips the round is its PAUSE for next '
                                   'level made safe (the stack kept); Continue on same round is new'),
                 ('trainers_played', 'each played on the original; Pause skips the round three times and Continue on '
                                     'same round over four game overs, the stack and the round checked')):
        f = nxc.set_field(f, game, k, v)
    open(out, 'wb').write(f)
    hl = ['fix=' + HELP['fix'], 'colours=' + HELP['colours']]
    hl += ['trainer_%d=%s' % (n, h) for n, (_, _, h, _) in enumerate(CHEATS, 1)]
    tmp = out + '.help.nxc'
    nxcout._run(nxc, ['help', out, tzx, '-o', tmp] + sum((['--line', x] for x in hl), []))
    os.replace(tmp, out)
    f = open(out, 'rb').read()
    checked = []
    for colour in (None, ONE):
        for r in range(len(CHEATS) + 1):
            for combo in itertools.combinations(CHEATS, r):
                got = nxc.apply(f, game=game, colours=colour, chosen=[c[1] for c in combo])
                want = open(variant('plain' if colour else 'enhanced', tuple(c[0] for c in combo)), 'rb').read()
                if got != want:
                    raise ValueError('options %s %s: the .nxc does not rebuild their build' % (colour, [c[0] for c in combo]))
                checked.append((colour, tuple(c[0] for c in combo)))
    say('combinations rebuilt exactly: %d (both looks x %d cheat sets)' % (len(checked), 2 ** len(CHEATS)))
    return out, lines, checked, built
