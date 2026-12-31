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


def _basic_loads(m, prog, vars_):
    """True when a LOAD token (0xEF) stands in the program's code (not in a number, a string or a REM)."""
    i = prog
    while i + 4 < vars_:
        end = min(i + 4 + _w(m, i + 2), vars_)
        j, quoted = i + 4, False
        while j < end:
            c = m[j]
            if c == 34:
                quoted = not quoted
            elif not quoted:
                if c == 0xEF:
                    return True
                if c == 0xEA:                       # REM: the rest of the line is text
                    break
                if c == 14:                         # a number's hidden five bytes
                    j += 5
            j += 1
        i = end
    return False


BASIC_DRIVEN = 10          # lines: a program of this size with no LOAD in it is the game's own BASIC, not a loader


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


def selfcheck_states():
    """Planted snapshots for the three start-state warnings -> failures."""
    import os
    from skoolkit.snapshot import write_snapshot
    from . import leftovers
    bad, t = [], leftovers.folder('nexclash_snapinfo_')

    def warns(pc, sp, iff=1, im=1, i=0x3F, lines=(), poke=()):
        ram = [0] * 0xC000
        prog = 23755
        text = b''.join(bytes([0, n + 1, len(ln) + 1, 0]) + ln + b'\r' for n, ln in enumerate(lines))
        pokes = [(23635, prog & 255), (23636, prog >> 8), (23627, (prog + len(text)) & 255), (23628, (prog + len(text)) >> 8)]
        pokes += [(prog + k, v) for k, v in enumerate(text)] if lines else []
        for a, v in pokes + list(poke):
            ram[a - 0x4000] = v
        path = os.path.join(t, 's.z80')
        write_snapshot(path, ram, ['pc=%d' % pc, 'sp=%d' % sp, 'i=%d' % i], ['im=%d' % im, 'iff=%d' % iff])
        return ' | '.join(inspect(path)[1])
    ret = [(0x7000, 0x76), (0x7001, 0x1B)]                       # STMT-RET on the stack
    say = b'\xf5"LOAD"'                                           # PRINT "LOAD": the word in a string is no LOAD
    game = [say] * 11 + [b'\xea\xef']                             # ... nor is the token after REM
    for lines, want in ((game, 'BASIC-driven'), (game + [b'\xef""\xaf'], 'loader snapshot'), ([say], 'loader snapshot')):
        got = warns(0x1F3D, 0x7000, lines=lines, poke=ret)
        if want not in got or ('loader snapshot' in got) != (want == 'loader snapshot'):
            bad.append('snapinfo: a BASIC program of %d lines: %r, wanted %s' % (len(lines), got, want))
    for iff, lines, poke, want in ((0, [say], ret, True), (1, [say], ret, False), (0, [], ret, False), (0, [say], [], False)):
        got = warns(0x8000, 0x7000, iff=iff, lines=lines, poke=poke)
        if ('interrupts off while BASIC' in got) is not want:
            bad.append('snapinfo: DI %d with BASIC %d line(s), return %d: %r' % (not iff, len(lines), bool(poke), got))
    deeper = [(0x700C, 0x76), (0x700D, 0x1B)]                     # STMT-RET seven words down, an expression under way
    for pc, iff, want in ((0x3369, 0, True), (0x3369, 1, False), (0x03D6, 0, False), (0x8000, 0, False)):
        got = warns(pc, 0x7000, iff=iff, lines=[say], poke=deeper)
        if ('interrupts off while BASIC' in got) is not want:
            bad.append('snapinfo: DI %d at 0x%04X, STMT-RET deep: %r' % (not iff, pc, got))
    rom_table = [(0x8000 + k, 0x10) for k in range(257)]         # a built table that does point into the ROM
    for iff, i, poke, want in ((0, 0x3F, [], False), (0, 0x90, [], False), (1, 0x90, [], True), (0, 0x80, rom_table, True),
                               (1, 0x80, rom_table, True)):
        got = warns(0x8000, 0x7000, iff=iff, im=2, i=i, poke=poke)
        if ('IM 2 handler in ROM' in got) is not want:
            bad.append('snapinfo: IM 2, I 0x%02X, %s: %r' % (i, 'EI' if iff else 'DI', got))
    return bad


def selfcheck():
    """An IM 2 entry at 0xFFFF goes on at 0x0000: a JP there (starstrike_ii crashed the survey) and a JR. -> failures"""
    m = bytearray(65536)
    m[0xFFFF], m[0], m[1] = 0xC3, 0x34, 0x92
    got = [_follow(m, 0xFFFF)]
    m[0xFFFF], m[0] = 0x18, 0xF3
    got.append(_follow(m, 0xFFFF))
    bad = [] if got == [[0xFFFF, 0x9234], [0xFFFF, 0xFFF4]] else ['snapinfo: an entry at 0xFFFF followed wrong: %s' % got]
    return bad + selfcheck_states()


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
    own_basic = basic and len(lines) > BASIC_DRIVEN and not _basic_loads(m, prog, vars_)
    basic_stack = s.sp >= 0x4000 and any(_w(m, (s.sp + 2 * k) & 0xFFFF) in BASIC_RETURNS for k in range(4))
    in_rom = pc < 0x4000 and (basic or basic_stack) and s.im == 1 and not game_interrupt
    if in_rom and own_basic:
        warn.append('BASIC-driven game: its own BASIC program is running (PC in ROM; %d lines, no LOAD in them, so not a '
                    'loader). The build keeps BASIC and the ROM running, or starts at a USR target that does not return to it'
                    % len(lines))
    elif in_rom:
        warn.append('loader snapshot: a BASIC program is running (PC in ROM; %s). The game starts at a USR '
                    'target; run the loader to it in the toolkit (keys with `scan --keys`), build from there'
                    % ('its program is in memory' if basic else 'its statement return 0x%04X is on the stack' % next(
                        w for w in (_w(m, (s.sp + 2 * k) & 0xFFFF) for k in range(4)) if w in BASIC_RETURNS)))
    # BASIC runs with interrupts on. Off, with its statement return still on the stack and the program in memory, a return
    # to BASIC (or a HALT) never gets another interrupt: PAUSE hangs. (At the IM 1 entry interrupts are off by nature.)
    # Deeper too when the PC stands in the ROM inside an expression (Football Director: STMT-RET seven words down); the
    # BEEPER and the tape routines run with interrupts off by nature.
    deep = (pc < 0x4000 and not (0x03B5 <= pc < 0x03F8 or 0x04C2 <= pc < 0x0608) and s.sp >= 0x4000
            and any(_w(m, (s.sp + 2 * k) & 0xFFFF) in BASIC_RETURNS for k in range(16)))
    if basic and (basic_stack or deep) and not s.iff1 and pc != 0x0038:
        warn.append('interrupts off while BASIC is running (DI, its statement return on the stack): a HALT or PAUSE from here '
                    'never ends. Check that the game starts from this state, or take the snapshot with interrupts on')
    if in_rom and is128:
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
        if chain[-1] < 0x4000 and not s.iff1 and (s.i == 0x3F or h == 0):
            # I still the ROM's own, or a table not filled yet: taken before the game set IM 2 up, with interrupts off
            facts.append(('', '  table not built yet (pre-start snapshot, DI): the game sets it up later; the survey\'s '
                              'interrupt section shows the handler that ran'))
        elif chain[-1] < 0x4000:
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
