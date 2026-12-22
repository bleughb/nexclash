"""`nexclash.py inspect GAME.z80` - what kind of snapshot this is, before any other work
(PLAYBOOK 0b): machine, paging/ROM, where PC is (game or ROM/BASIC), BASIC program and its USR
targets, interrupt mode and handler, stack. Warnings for states that need extra work.

Game-independent; extend freely (keep existing line labels, add new ones) and run
`python selftest.py --tools`.
"""
from .simrun import addr_view, disasm

ROM_PLACES = [(0x0038, 0x0052, 'IM 1 handler'), (0x03B5, 0x03F8, 'BEEPER (game sound)'),
              (0x04C2, 0x053F, 'SA-BYTES (tape save)'), (0x0556, 0x0605, 'LD-BYTES (tape load)'),
              (0x0D6B, 0x0D94, 'CLS'), (0x10A8, 0x111D, 'KEY-INPUT'), (0x12A2, 0x12CF, 'MAIN-EXEC (BASIC)'),
              (0x15D4, 0x15E6, 'WAIT-KEY'), (0x1B76, 0x1B8A, 'STMT-RET (BASIC)'),
              (0x1F3A, 0x1F54, 'PAUSE (key wait)')]


def _rom_place(pc):
    for a, b, name in ROM_PLACES:
        if a <= pc < b:
            return name
    return '0x%04X' % pc


def _w(m, a):
    return m[a & 0xFFFF] | m[(a + 1) & 0xFFFF] << 8


def _usr_targets(m):
    """Numbers after the USR token (0xC0) in the BASIC program (PROG..VARS)."""
    prog, vars_ = _w(m, 23635), _w(m, 23627)
    out = []
    if not 23755 <= prog < vars_ <= 0xFFFF:
        return out
    i = prog
    while i < vars_ - 1:
        if m[i] == 0xC0:
            j = i + 1
            while j < vars_ and m[j] != 14 and m[j] not in (13, 58):
                j += 1
            if j + 5 < vars_ and m[j] == 14 and m[j + 1] == 0 and m[j + 2] in (0, 0xFF):
                out.append(m[j + 3] | m[j + 4] << 8)
            i = j
        i += 1
    return out


def _follow(m, a, n=4):
    """Follow JP nn / JR e chains from a; returns the list of addresses. A JR at 0xFFFF takes its offset from 0x0000 (the ROM's
    first byte, 0xF3 on every Spectrum ROM: JR -13 to 0xFFF4), the usual IM 2 entry of a table of 0xFF bytes."""
    chain = [a]
    while n and m[a] in (0xC3, 0x18):
        if m[a] == 0xC3:
            a = _w(m, a + 1)
        else:
            e = m[(a + 1) & 0xFFFF]
            a = (a + 2 + (e - 256 if e > 127 else e)) & 0xFFFF
        chain.append(a)
        n -= 1
    return chain


def selfcheck():
    """An IM 2 entry at 0xFFFF goes on at 0x0000: a JP there (starstrike_ii crashed the survey) and a JR. -> failures"""
    m = bytearray(65536)
    m[0xFFFF], m[0], m[1] = 0xC3, 0x34, 0x92
    got = [_follow(m, 0xFFFF)]
    m[0xFFFF], m[0] = 0x18, 0xF3
    got.append(_follow(m, 0xFFFF))
    return [] if got == [[0xFFFF, 0x9234], [0xFFFF, 0xFFF4]] else ['snapinfo: an entry at 0xFFFF followed wrong: %s' % got]


BASIC_RETURNS = (0x1B76, 0x1303)        # STMT-RET and MAIN-4: on the stack while BASIC runs a statement (PAUSE, LOAD, USR)


def rom_view(s, m):
    """The 64K view m with the ROM the snapshot has paged at 0x0000-0x3FFF (snapshots hold no ROM: addr_view leaves zeros there).
    The IM 2 table and its handler are read through it: a table at I = 0x39 lies in the ROM's 0xFF bytes, not in zeros."""
    try:
        from skoolkit import ROM48, ROM128, read_bin_file
        rom = ROM48 if len(s.ram(-1)) != 0x20000 else ROM128[(s.out7ffd >> 4) & 1]
        m = list(m)
        m[:0x4000] = read_bin_file(rom, 0x4000)
    except (ImportError, OSError, IndexError):
        pass
    return m


def inspect(path):
    """-> (facts [(label, text)], warnings [text])."""
    from skoolkit.snapshot import Snapshot
    s = Snapshot.get(path)
    m = addr_view(s)
    is128 = len(s.ram(-1)) == 0x20000
    facts, warn = [], []
    facts.append(('Machine', '128K' if is128 else '48K'))
    if is128:
        p = s.out7ffd
        facts.append(('7FFD', '0x%02X: ROM %d (%s), bank %d at C000, screen %s%s' % (
            p, (p >> 4) & 1, '48K BASIC' if p & 16 else '128K editor', p & 7, 'shadow (7)' if p & 8 else 'normal (5)',
            ', paging LOCKED' if p & 32 else '')))
        from .bank128 import swap_state
        sw = swap_state(s)
        facts.append(('Banks', 'stack returns to 0xC000+ with a CALL before them, by bank: %s; BANKM %s' % (
            ', '.join('%d: %d' % kv for kv in sorted(sw['stack'].items())) or 'none',
            'agrees or unused' if sw['bankm'] is None else 'says bank %d' % sw['bankm'])))
        if sw['mid_swap'] or sw['bankm'] is not None:
            warn.append('snapshot may be taken mid bank swap: %s. Name 0xC000+ addresses by bank (bankN:0xADDR) and read '
                        'them through bank128.view(snap, BANK)' % '; '.join(sw['why']))
        if not p & 16:
            warn.append('ROM 0 (128K editor) selected: the Next has no ROM 0 image for the patched build '
                        '(alt ROM image 0 is not filled) - run to a point where the game selects ROM 1')
    pc = s.pc
    if pc < 0x4000:
        where = 'ROM %s' % _rom_place(pc)
    elif pc < 0x5B00:
        where = 'screen memory (!)'
    elif pc < 0x5CC0:
        where = 'printer buffer / system variables'
    else:
        where = 'RAM'
    facts.append(('PC', '%d (0x%04X) - %s' % (pc, pc, where)))
    # At the IM 1 entry the interrupt has pushed only the interrupted PC. A RAM
    # return is evidence of game code calling the ROM, even if its BASIC loader
    # is still present. Do not extend this inference into the handler's pushes.
    game_interrupt = pc == 0x0038 and s.im == 1 and s.sp >= 0x4000 and _w(m, s.sp) >= 0x5CC0
    if game_interrupt:
        facts.append(('Resume', 'IM 1 stack return to RAM at 0x%04X; BASIC execution not established' % _w(m, s.sp)))
    prog, vars_ = _w(m, 23635), _w(m, 23627)
    basic = 23755 <= prog < vars_ and m[prog] < 64
    usr = _usr_targets(m) if basic else []
    if basic:
        from skoolkit.basic import BasicLister
        try:
            lines = BasicLister().list_basic(m).split('\n')
        except Exception:                        # noqa: BLE001 - listing is best effort
            lines = []
        facts.append(('BASIC', 'program %d-%d, %d line(s); USR targets: %s' % (
            prog, vars_ - 1, len(lines), ', '.join('%d (0x%04X)' % (u, u) for u in usr) or 'none')))
        for ln in lines[:8]:
            facts.append(('', '  ' + ln[:110]))
    # One rule for one state: PC in the ROM with BASIC running, shown by its program in memory or by its statement returns on the
    # stack (a loader that wiped its own program still has them: the same ROM PAUSE warns either way).
    basic_stack = s.sp >= 0x4000 and any(_w(m, (s.sp + 2 * k) & 0xFFFF) in BASIC_RETURNS for k in range(4))
    if pc < 0x4000 and (basic or basic_stack) and s.im == 1 and not game_interrupt:
        warn.append('loader snapshot: a BASIC program is running (PC in ROM; %s). The game starts at a USR '
                    'target; run the loader to it in the toolkit (keys with `scan --keys`), build from there'
                    % ('its program is in memory' if basic else 'its statement return 0x%04X is on the stack' % next(
                        w for w in (_w(m, (s.sp + 2 * k) & 0xFFFF) for k in range(4)) if w in BASIC_RETURNS)))
        if is128:
            warn.append('128K BASIC: every statement pages ROM 0 - the Next build must not run it '
                        '(Commando: loader run in the toolkit + a front end, games/commando.md)')
    facts.append(('RAMTOP', '%d (0x%04X)' % (_w(m, 23730), _w(m, 23730))))
    facts.append(('Interrupts', 'IM %d, %s, I = 0x%02X' % (s.im, 'EI' if s.iff1 else 'DI', s.i)))
    if s.im == 2:
        m = rom_view(s, m)
        va = s.i * 256 + 0xFF
        h = _w(m, va)
        uniform = all(m[(s.i * 256 + k) & 0xFFFF] == m[s.i * 256] for k in range(257))
        chain = _follow(m, h)
        facts.append(('IM 2', 'vector at 0x%04X -> %s%s' % (va, ' -> '.join('%d (0x%04X)' % (a, a) for a in chain),
                                                         ' (table of 257 equal bytes)' if uniform else
                                                         ' (table NOT uniform: the bus byte matters)')))
        if chain[-1] < 0x4000:
            warn.append('IM 2 handler in ROM (0x%04X)' % chain[-1])
        else:
            try:
                ins = []
                a = chain[-1]
                for _ in range(6):
                    t, n = disasm(m, a)
                    ins.append(t)
                    a += n
                facts.append(('', '  handler: ' + ' / '.join(ins)))
            except Exception:                    # noqa: BLE001
                pass
    elif s.im == 1:
        facts.append(('IM 1', 'ROM 0x0038 (hooks that page slot 0 must DI)'))
    sp = s.sp
    top = ' '.join('%04X' % _w(m, (sp + 2 * k) & 0xFFFF) for k in range(4))
    facts.append(('Stack', 'SP %d (0x%04X); top words %s' % (sp, sp, top)))
    if 0x5B00 <= sp <= 0x5C00:
        warn.append('stack in the printer buffer (0x5B00 strategy unavailable)')
    facts.append(('Border', str(s.border)))
    return facts, warn


def report(path):
    facts, warn = inspect(path)
    out = ['%-10s: %s' % (k, v) if k else '%-10s  %s' % ('', v) for k, v in facts]
    out += ['WARNING   : ' + w for w in warn] or ['WARNING   : none']
    return '\n'.join(out)
