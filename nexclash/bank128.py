"""128K banks: addresses that name their bank, a snapshot taken in the middle of a bank swap, and the screen-bank double
buffer (7FFD bit 3). Game-independent; no game's dependency (docs/records), so a change re-verifies nothing.

Addresses. On a 128K game, 0xC000-0xFFFF holds whichever RAM bank 7FFD pages there, so an address there means nothing
without its bank: written `bank3:0xF000` (memscan's range form) or `3:F000`. parse_addr / fmt_addr read and write it;
addr_problems lists the entries of a table (sites, profile, hooks) that leave the bank out.

Mid swap. A snapshot holds one 7FFD state; the game may have been saved inside a short swap (a routine pages another
bank in, works, pages back), so the bank at 0xC000 is not the one its main code expects. swap_state reads the evidence the
snapshot itself holds (the stack's return addresses at 0xC000+ and which bank has a CALL before each one; the BANKM copy
at 0x5B5C) and, with the bank the code expects (a sites table's banks, or the survey's), says whether the snapshot is mid
swap; view() is the 64K address space with the expected bank at 0xC000 (the normalised view a static scan should read).

Screen banks. PagingTracker (simrun hooks) records each 7FFD write (value, PC, frame), the screen shown at every frame
end and the screen bytes written to bank 5 and bank 7. screen_kind() names the use: 'double' (the shown screen flips:
the game draws the one not on show and flips at its 7FFD write; sprites belong to the flip, not to a copy), 'shadow'
(bank 7 shown throughout), 'normal'. shown_screen() reads the 6912 bytes on show from the Next model or a 128K memory.
"""
import collections
import re

CALLS = (0xCD, 0xC4, 0xCC, 0xD4, 0xDC, 0xE4, 0xEC, 0xF4, 0xFC)
FLIPS_DOUBLE = 4            # shown-screen changes (in different frames) that make a double buffer
SCREEN = 0x1B00             # pixels + attributes
BANKM = 0x5B5C              # the 128K ROM's copy of the last 7FFD value


def parse_addr(text):
    """'bank3:0xF000', '3:F000', '0xF000', 'F000' -> (addr, bank or None). ValueError when it is none of these; a bank
    is only allowed with an address of 0xC000-0xFFFF."""
    t = str(text or '').strip()
    m = re.match(r'^(?:bank)?([0-7])\s*:\s*(.+)$', t, re.I)
    bank, rest = (int(m.group(1)), m.group(2)) if m else (None, t)
    r = re.match(r'^(?:0x|\$|#)?([0-9A-Fa-f]{1,4})h?$', rest.strip())
    if not r:
        raise ValueError('not an address: %r (write 0xA432, or bank3:0xF000 for 0xC000-0xFFFF of a 128K game)' % (text,))
    a = int(r.group(1), 16)
    if bank is not None and a < 0xC000:
        raise ValueError('%r: a bank is named only for 0xC000-0xFFFF (below it banks 5 and 2 never move)' % (text,))
    return a, bank


def fmt_addr(addr, bank=None):
    """0xF000 with bank 3 -> 'bank3:0xF000'; without a bank, or below 0xC000 -> '0xF000'."""
    return 'bank%d:0x%04X' % (bank, addr) if bank is not None and addr >= 0xC000 else '0x%04X' % addr


def addr_problems(entries, machine):
    """entries: [(where, addr, bank or None)] of one table. 128K: an address at 0xC000+ without its bank is a problem
    (the code there depends on 7FFD). -> [text]"""
    if machine != '128K':
        return []
    return ['%s: 0x%04X is in 0xC000-0xFFFF of a 128K game and names no bank (write bankN:0x%04X)' % (w, a, a)
            for w, a, b in entries if isinstance(a, int) and a >= 0xC000 and b is None]


def profile_entries(profile):
    """A profile's game addresses (docs/profiles/<slug>.json: "signature" keys, "sites" [addr, ...] rows), each with the bank
    its text names. -> [(where, addr, bank)]; hook symbols are hook-space addresses and are left out."""
    out = []
    for k in (profile.get('signature') or {}):
        try:
            a, b = parse_addr(k)
            out.append(('signature %s' % k, a, b))
        except ValueError:
            pass
    for row in profile.get('sites') or []:
        if isinstance(row, (list, tuple)) and row:
            try:
                a, b = parse_addr(row[0])
                out.append(('site %s' % (row[3] if len(row) > 3 else row[0]), a, b))
            except ValueError:
                pass
    return out


# --- the snapshot's own bank state ------------------------------------------------------------------------------------
def _banks(snap):
    ram = snap.ram(-1)
    if len(ram) != 0x20000:
        return None
    return [ram[k:k + 0x4000] for k in range(0, 0x20000, 0x4000)]


def _called_before(bank, ret):
    """A CALL nn (or conditional) whose return address is ret, in this bank's copy of 0xC000-0xFFFF."""
    o = ret - 3 - 0xC000
    return 0 <= o and bank[o] in CALLS


def swap_state(snap, expect=None, depth=8):
    """-> dict: paged (bank at 0xC000), screen (5 or 7 on show), locked, bankm (0x5B5C & 7, or None when it agrees or the
    byte is not a paging value), stack {bank: return addresses with a CALL before them}, expect (given, else the stack's
    choice when it is another bank), mid_swap (bool), why. None for a 48K snapshot."""
    banks = _banks(snap)
    if banks is None:
        return None
    p = snap.out7ffd
    paged = p & 7
    mem = [0] * 0x4000 + list(banks[5]) + list(banks[2]) + list(banks[paged])
    rets = [mem[(snap.sp + 2 * k) & 0xFFFF] | mem[(snap.sp + 2 * k + 1) & 0xFFFF] << 8 for k in range(depth)]
    stack = collections.Counter()
    for r in rets:
        if r >= 0xC003:
            for b in range(8):
                if _called_before(banks[b], r):
                    stack[b] += 1
    bm = mem[BANKM]
    bankm = bm & 7 if bm & 7 != paged and bm & 0xC0 == 0 and bm & 0x10 == p & 0x10 else None
    why, choice = [], expect
    if expect is None and stack and stack.get(paged, 0) == 0:
        choice = stack.most_common(1)[0][0]
        why.append('the stack returns to 0xC000+ with a CALL before it in bank %d, none in the paged bank %d' % (choice, paged))
    elif expect is not None and expect != paged:
        why.append('the code expects bank %d at 0xC000 (its sites), the snapshot has bank %d paged' % (expect, paged))
    if bankm is not None:
        why.append('BANKM (0x5B5C) says bank %d, 7FFD has bank %d: saved between a 7FFD write and its BANKM copy, or the game '
                   'keeps no BANKM' % (bankm, paged))
    return {'paged': paged, 'screen': 7 if p & 8 else 5, 'locked': bool(p & 32), 'bankm': bankm, 'stack': dict(stack),
            'expect': choice, 'mid_swap': choice is not None and choice != paged, 'why': why}


def view(snap, bank=None):
    """The 64K address space (ROM zeros) with `bank` at 0xC000 (default: the paged one): the normalised view of a snapshot
    taken mid swap."""
    banks = _banks(snap)
    if banks is None:
        return [0] * 0x4000 + list(snap.ram(-1))
    b = snap.out7ffd & 7 if bank is None else bank
    return [0] * 0x4000 + list(banks[5]) + list(banks[2]) + list(banks[b])


def expected_bank(table):
    """The bank a sites table's 0xC000+ code sites name, when they all name one (sitetable.Table or its data). -> int or None"""
    data = getattr(table, 'data', table) or {}
    got = {int(s['bank']) for s in data.get('sites', []) if s.get('bank') is not None and s.get('kind', 'code') == 'code'}
    return got.pop() if len(got) == 1 else None


# --- the screen-bank double buffer -------------------------------------------------------------------------------------
class PagingTracker:
    """simrun hooks for a 128K run: 7FFD writes (value, PC of the OUT, frame), the screen shown at each frame end, the
    screen bytes written to banks 5 and 7. 48K: inert, a 48K recording after a 128K one in the same pass too."""

    def __init__(self):
        self.writes, self.shown, self.scr = [], collections.Counter(), collections.Counter()
        self.flip_frames, self.flip_sites, self.frame, self.last, self.mem = set(), collections.Counter(), 0, None, None
        self.live = False                         # the run being watched now has 128K memory (mem: one of them had)

    def on_sim(self, sim):
        mem = sim.memory
        self.live = hasattr(mem, 'out7ffd')
        if not self.live:
            return
        self.mem, R, orig = mem, sim.registers, mem.out7ffd
        if self.last is None:
            self.last = mem.o7ffd

        def out(v):
            pc = _out_pc(mem, R[24])
            self.writes.append((v, pc, self.frame))
            if (v ^ (self.last if self.last is not None else v)) & 8:
                self.flip_frames.add(self.frame)
                self.flip_sites[pc] += 1
            self.last = v
            orig(v)
        mem.out7ffd = out

    def on_write(self, a, v, pc, mem):
        if not self.live:
            return
        if 0x4000 <= a < 0x4000 + SCREEN:
            self.scr[5] += 1
        elif a >= 0xC000 and a - 0xC000 < SCREEN:
            b = mem.o7ffd & 7
            if b in (5, 7):
                self.scr[b] += 1

    def on_frame(self, n):
        self.frame = n
        if self.live:
            self.shown[7 if self.mem.o7ffd & 8 else 5] += 1


def _out_pc(mem, pc):
    """The PC of the OUT instruction that wrote 7FFD: the tracer runs inside it (its PC may already point past it)."""
    for a in (pc, pc - 2):
        a &= 0xFFFF
        if mem[a] == 0xD3 or mem[a] == 0xED and mem[(a + 1) & 0xFFFF] in (0x41, 0x49, 0x51, 0x59, 0x61, 0x69, 0x71, 0x79):
            return a
    return pc


def screen_kind(t):
    """-> {'kind': 'double' | 'shadow' | 'normal' | None (48K / no 128K memory), 'flips', 'sites', 'shown', 'writes',
    'pages': banks paged at 0xC000 by the writes}"""
    if t.mem is None:
        return {'kind': None}
    flips = len(t.flip_frames)
    if flips >= FLIPS_DOUBLE and t.shown[5] and t.shown[7]:
        kind = 'double'
    elif t.shown[7] and not t.shown[5]:
        kind = 'shadow'
    else:
        kind = 'normal'
    return {'kind': kind, 'flips': flips, 'sites': [a for a, _ in t.flip_sites.most_common(4)], 'shown': dict(t.shown),
            'writes': dict(t.scr), 'pages': sorted({v & 7 for v, _, _ in t.writes})}


def screen_line(k):
    """The survey's finding line for screen_kind(); '' for 48K."""
    if not k.get('kind'):
        return ''
    if k['kind'] == 'double':
        return ('- Screen banks: DOUBLE BUFFER: the shown screen (7FFD bit 3) flipped in %d frames (OUT at %s); frames shown bank 5 '
                '/ 7: %d / %d. The game draws the screen not on show and flips: the displayed frame changes at that 7FFD write, '
                'so sprites are committed there (lesson 128k-screen-bank-double-buffer), and the look reads the bank on show.'
                % (k['flips'], ', '.join('0x%04X' % a for a in k['sites']) or '-', k['shown'].get(5, 0), k['shown'].get(7, 0)))
    if k['kind'] == 'shadow':
        return '- Screen banks: the shadow screen (bank 7) is on show throughout; bank 5 at 0x4000 is game RAM, not the picture.'
    return '- Screen banks: bank 5 on show throughout (7FFD bit 3 %s); banks paged at 0xC000 by 7FFD writes: %s.' % (
        'never set' if not k['shown'].get(7) else 'set in %d frames' % k['shown'][7], ', '.join(map(str, k['pages'])) or 'none')


def next_shadow(st):
    """True when the Next model (st) shows bank 7. Port 0x7FFD bit 3 and NextReg 0x69 bit 6 are one switch: st['shadow'] is
    the last write to either (nextboot.boot); without it (a state set up by hand) either bit set."""
    if 'shadow' in st:
        return st['shadow']
    return bool(st.get('p7ffd', 0) & 8 or st.get('nr', {}).get(0x69, 0) & 0x40)


def shown_screen(sim, st=None):
    """The 6912 screen bytes on show: the Next model (st: next_shadow() picks bank 7, its screen in 8K page 14),
    a SkoolKit 128K memory (o7ffd bit 3 picks banks[7]) or bank 5 at 0x4000."""
    if st is not None:
        if next_shadow(st):                        # page 14 mapped at 0x4000 for the read, then the game's mapping back
            keep = st['mmu'][2]
            st['mmu'][2] = 14
            try:
                return bytes(sim.memory[a] for a in range(0x4000, 0x4000 + SCREEN))
            finally:
                st['mmu'][2] = keep
    else:
        mem = sim.memory
        if getattr(mem, 'o7ffd', 0) & 8 and getattr(mem, 'banks', None) is not None:
            return bytes(mem.banks[7][:SCREEN])
    return bytes(sim.memory[a] for a in range(0x4000, 0x4000 + SCREEN))


def banked_code(flags, banks, exec_bit):
    """memscan flags (bank n's 0xC000-0xFFFF at 0xC000 + n * 0x4000): CPU addresses at 0xC000+ where code ran in two or more
    banks with different bytes, so the address alone names two instructions. -> [(addr, [banks])]"""
    out = []
    for o in range(0x4000):
        ran = [b for b in range(8) if flags[0xC000 + b * 0x4000 + o] & exec_bit]
        if len(ran) > 1 and len({banks[b][o] for b in ran}) > 1:
            out.append((0xC000 + o, ran))
    return out


def selfcheck():
    """Made-up memory and snapshots only. -> [problem]"""
    bad = []
    try:
        ok = [parse_addr(x) for x in ('bank3:0xF000', '3:F000', '0xA432', 'A432', 'BANK7:$C000')]
        if ok != [(0xF000, 3), (0xF000, 3), (0xA432, None), (0xA432, None), (0xC000, 7)]:
            bad.append('bank128: parse_addr %r' % ok)
    except ValueError as e:
        bad.append('bank128: parse_addr refused a good address: %s' % e)
    for x in ('bank3:0x8000', 'bank9:0xF000', 'G000', ''):
        try:
            parse_addr(x)
            bad.append('bank128: %r read as an address' % x)
        except ValueError:
            pass
    if fmt_addr(0xF000, 3) != 'bank3:0xF000' or fmt_addr(0x8000, 3) != '0x8000' or fmt_addr(0xF000) != '0xF000':
        bad.append('bank128: fmt_addr')
    probs = addr_problems(profile_entries({'signature': {'0x8447': 'CD', '0xF000': 'C9', 'bank3:0xF100': 'C9'},
                                           'sites': [['0xE000', 'CD', 'CD', 'x'], ['bank1:0xE000', 'CD', 'CD', 'y']]}), '128K')
    if len(probs) != 2 or not all('names no bank' in p for p in probs) or addr_problems([('a', 0xF000, None)], '48K'):
        bad.append('bank128: addr_problems %r' % probs)

    class Snap:                                   # bank 0 paged; the stack returns to 0xF003, a CALL before it only in bank 3
        def __init__(self, p, bm):
            self.b = [bytearray(0x4000) for _ in range(8)]
            self.b[3][0x3000] = 0xCD
            self.b[5][BANKM - 0x4000] = bm
            self.b[2][0x3F00:0x3F02] = b'\x03\xF0'      # SP 0xBF00
            self.out7ffd, self.sp = p, 0xBF00

        def ram(self, n):
            return b''.join(bytes(x) for x in self.b)
    s = swap_state(Snap(0x10, 0x13))
    if not (s and s['mid_swap'] and s['expect'] == 3 and s['bankm'] == 3 and s['paged'] == 0):
        bad.append('bank128: a snapshot saved mid swap not seen: %r' % s)
    s2 = Snap(0x13, 0x13)
    if swap_state(s2)['mid_swap'] or swap_state(s2, expect=0)['expect'] != 0 or not swap_state(s2, expect=0)['mid_swap']:
        bad.append('bank128: a clean snapshot read as mid swap, or the expected bank ignored')
    if view(Snap(0x10, 0), 3)[0xF000] != 0xCD or view(Snap(0x10, 0))[0xF000] != 0:
        bad.append('bank128: view() does not page the expected bank')
    if expected_bank({'sites': [{'bank': 3}, {'bank': 3}, {'bank': 1, 'kind': 'data'}]}) != 3 or expected_bank({'sites': []}) is not None:
        bad.append('bank128: expected_bank')

    # the tracker: a made-up 128K memory with 7FFD writes flipping bit 3 every frame, then never
    from skoolkit.pagingtracer import Memory

    def run(values):
        m = Memory([[0] * 0x4000 for _ in range(8)], 0x10)
        m[0x8000], m[0x8001] = 0xED, 0x79
        sim = type('Sim', (), {'memory': m, 'registers': [0] * 24 + [0x8002]})()
        t = PagingTracker()
        t.on_sim(sim)
        for f, v in enumerate(values, 1):
            m.out7ffd(v)
            t.on_write(0xC010, 1, 0x8000, m)
            t.on_write(0x4010, 1, 0x8000, m)
            t.on_frame(f)
        return screen_kind(t), m
    # two recordings in one pass, a 128K one and then a 48K one (its memory has no 7FFD): the second counts nothing, and no crash
    t = PagingTracker()
    t.on_sim(type('Sim', (), {'memory': Memory([[0] * 0x4000 for _ in range(8)], 0x10), 'registers': [0] * 28})())
    t.on_frame(1)
    before = screen_kind(t)
    flat = type('L', (), {'__getitem__': lambda s, a: 0})()
    t.on_sim(type('Sim', (), {'memory': flat, 'registers': [0] * 28})())
    t.on_write(0xC010, 1, 0x8000, flat)
    t.on_write(0x4010, 1, 0x8000, flat)
    t.on_frame(2)
    if screen_kind(t) != before or before['kind'] != 'normal':
        bad.append('bank128: a 48K recording after a 128K one: %r, before it %r' % (screen_kind(t), before))
    k, m = run([0x17, 0x1D] * 4)
    if k['kind'] != 'double' or k['sites'] != [0x8000] or k['writes'].get(7, 0) < 4 or k['writes'].get(5, 0) < 4:
        bad.append('bank128: a screen-bank double buffer not seen: %r' % k)
    if 'DOUBLE BUFFER' not in screen_line(k):
        bad.append('bank128: the double-buffer line')
    if run([0x10, 0x13] * 4)[0]['kind'] != 'normal' or run([0x18] * 8)[0]['kind'] != 'shadow':
        bad.append('bank128: a normal or shadow-only game read as another kind')
    m.banks[7][0], m.banks[5][0] = 7, 5
    m.out7ffd(0x18)
    s7 = shown_screen(type('Sim', (), {'memory': m})())
    m.out7ffd(0x10)
    s5 = shown_screen(type('Sim', (), {'memory': m})())
    pages = {10: bytes([5]) + bytes(8191), 14: bytes([7]) + bytes(8191)}
    nst = {'p7ffd': 0x18, 'mmu': [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]}
    nmem = type('M', (), {'__getitem__': lambda s, a: pages[nst['mmu'][a >> 13]][a & 0x1FFF]})()
    sn = shown_screen(type('Sim', (), {'memory': nmem})(), nst)
    if nst['mmu'][2] != 10:
        bad.append('bank128: shown_screen left page 14 mapped')
    if s7[0] != 7 or s5[0] != 5 or sn[0] != 7 or len(sn) != SCREEN:
        bad.append('bank128: shown_screen read the wrong bank (%d %d %d)' % (s7[0], s5[0], sn[0]))
    fl = bytearray(0xC000 + 8 * 0x4000)
    fl[0xC000 + 0 * 0x4000 + 5] = fl[0xC000 + 3 * 0x4000 + 5] = fl[0xC000 + 3 * 0x4000 + 6] = fl[0xC000 + 4 * 0x4000 + 6] = 1
    bk = [bytearray(0x4000) for _ in range(8)]
    bk[3][5] = 0xC9
    if banked_code(fl, bk, 1) != [(0xC005, [0, 3])]:
        bad.append('bank128: banked_code %r' % banked_code(fl, bk, 1))
    return bad
