"""SkoolKit, as nexclash uses it: the ONE place that reaches into SkoolKit internals that differ between versions.

A game module never patches SkoolKit itself and never takes these from another game:

    replay_hook(hook)                    `with` block: hook(tracefile, context, fetch_count, pc) BEFORE each
                                         instruction of an rzxplay replay
    rw_simulator()                       Simulator class whose writes below 0x4000 are kept (slot 0/1 RAM pages)
    guard_low_writes(sim)                a stock simulator that stops when a hook page's own store below 0x4000 is dropped
    contended_simulator(rw)              the same two classes with the ULA's waits told apart from the T count
    exec_frame(sim, n, exec_map, hook)   CSimulator.exec_frame with hook(fetch_count, pc) BEFORE each instruction

Why: SkoolKit 10.2 (the one supported version, requirements.txt) calls its trace callback as (fetch_count, pc,
timestamp) AFTER each instruction; 10.1 called (fetch_count, pc) before it. Every nexclash hook reads registers and
memory as they are before the instruction, so that meaning is the contract here. selfcheck() proves it.
"""
import inspect
import sys

PC, T = 24, 25                         # skoolkit.simutils register indices
_RW = []


def _check():
    """The trace callback this module adapts: (fetch_count, pc, timestamp) after the instruction (SkoolKit 10.2)."""
    import skoolkit
    from skoolkit import rzxplay
    if 'timestamp' not in inspect.signature(rzxplay.trace_exec).parameters:
        raise RuntimeError('nexclash needs SkoolKit 10.2 (this one is %s): pip install -r requirements.txt'
                           % skoolkit.VERSION)


_check()


def rw_simulator():
    """SkoolKit Simulator whose writes below 0x4000 are NOT dropped (slot-1 RAM page). Built once per
    process: compiling the patched simulator source costs ~30 ms, and some verifiers asked for it per
    patched call (Target Renegade: twice per event). No engine modifies the class."""
    if not _RW:
        _RW.append(_rw_simulator_())
    return _RW[0]


def _rw_simulator_():
    import skoolkit.simulator as sm
    import types
    src = open(sm.__file__).read()
    if '> 0x3FFF' not in src:           # another SkoolKit wording: unpatched, writes below 0x4000 would be dropped
        raise RuntimeError('SkoolKit simulator.py has no "> 0x3FFF" write guard to lift: check requirements.txt')
    src = src.replace('> 0x3FFF', '>= 0')
    mod = types.ModuleType('sim_rw')
    mod.__dict__['__name__'] = 'sim_rw'
    exec(compile(src, 'sim_rw', 'exec'), mod.__dict__)
    mod.Simulator.low_writes = True     # nexclash/z80n.py: LDIX, LDIRX, LDWS ... keep theirs too
    return mod.Simulator


_rw_simulator = rw_simulator           # the name engines import


class LowWriteError(Exception):
    """A hook's write below 0x4000 that this simulator drops."""


LOW = 0x4000
# engines from before this rule (2026-12-30) that use SkoolKit's own simulator: told once a run, not stopped. A new engine is never added
LOW_LEGACY = frozenset("""
    abadia_del_crimen alter_ego altered_beast arkanoid army_moves atic_atac atic_atac_v13 atic_atac_v14 atom_ant_enh avenger
    barbarian_the_ultimate_warrior bomb_jack booty bounder bruce_lee bubble_bobble bubble_bobble_tape bubbler bubbler_verify carlos_sainz
    cauldron cauldron_2_verify cauldron_v11 chuckie cisco_heat city_connection cobra cobra_enhanced comando_quatro commando complete_bastard
    crystal_kingdom_dizzy_sprites cyclone dan_dare darkman_tape_rope dizzy1 dizzy5 dizzy6 dun_darach dustin dynamite_dan dynamite_dan_2_paint
    dynamite_dan_enemies el_misterio_del_nilo elevator_action elite_std_verify enigma_force escape_from_the_planet_of_the_robot_monsters
    fairlight fairlight_ii fantastic_voyage father_christmas flying_shark frank_n_stein_re_booted fred fwd128 game_over gauntlet
    gauntlet_iii_the_final_quest gng green_beret green_beret_painted gryzor gryzor_cpc_verify gunfright gunrunner gyroscope hard_drivin herbert
    highway_encounter hobgoblin hop_n_chop ik_plus ikari_warriors impossamole impossamole_verify incredible_shrinking_fireman_add_opus inferno
    into_the_eagles_nest jack_the_nipper jack_the_nipper_2 jasons_gem jetpac jetpac_v11 jillys_farm_enh jsw knight_tyme la_corona_encantada
    last_ninja_2_check lightforce lunar_jetman mad_mix_2 magicland128 magnetron manic_miner marauder martianoids match_day_2 matchday
    matchday_v2 matchday_v21 matchday_v23 midres mikie nemesis nether_earth new_zealand_story_verify nightshade nightshade_paint_v2
    nodes_of_yesod north_star operation_wolf pacmania page_pharaoh page_pharaoh_enh pang paperboy phantis quazatron rainbow_dma_check
    rainbow_z80n rainbow_z80n_sky rambo ranarama renegade renegade_3 renegade_3_verify rick_dangerous rick_dangerous_2 road_runner
    robin_of_the_wood robocop rod_land_art ruff_and_reddy ruff_and_reddy_enh samurai_warrior scooby_doo scuba_dive silkworm smashtv
    soldier_of_fortune_1988_firebird spellbound_magic_knight starquake stock_car_3d stormbringer stormlord super_tank_simulator swiv
    that_sinking_feeling the_curse_of_sherwood the_rocky_horror_show the_sacred_armour_of_antiriad the_sentinel three_weeks
    three_weeks_in_paradise through_the_trap_door thunderbirds tid128 tid128_colour tid128_v11 tid_layer2 tir_na_nog turbo_the_tortoise turmoil
    turrican_2 turrican_2_verify underground underwurlde uridium uridium_plus venturama wally2 wanted_monty_mole way_of_the_exploding_fist
    way_of_the_tiger_1986_kixx yie_ar_kung_fu yolk128 zorro zynaps
""".split())
_ROM, _TOLD = [], set()
_CC = tuple(range(0xC4, 0x100, 8))                              # CALL cc,nn
_TO_HL = (0x34, 0x35, 0x36, 0x70, 0x71, 0x72, 0x73, 0x74, 0x75, 0x77)
_TO_CB = tuple(op for op in range(256) if op % 8 == 6 and not 0x40 <= op < 0x80)       # RLC (HL) ... SET 7,(HL), without BIT
_TO_STACK = (0xC5, 0xD5, 0xE5, 0xF5, 0xCD, 0xE3) + _CC + tuple(range(0xC7, 0x100, 8))


def low_write(sim, at, pc):
    """A write to address `at` below 0x4000 that the simulator is about to drop, by the instruction at pc: LowWriteError when a hook page
    in slot 0 or 1 writes to itself or to another such page. Dropped in silence as before: what stands in the ROM or in RAM writes (a game
    draws into the ROM and nothing happens, on the machine too), and what a hook writes into the ROM."""
    if at >= LOW or pc >= LOW or getattr(sim, 'low_drop', ''):      # low_drop: the engine's reason why the drop is right
        return
    if _TOLD and _legacy() in _TOLD:
        return
    if not _ROM:
        from skoolkit import ROM48
        with open(ROM48, 'rb') as f:
            _ROM.append(f.read())
    m, rom = sim.memory, _ROM[0]
    if all(m[a] == rom[a] for a in range(pc, min(pc + 16, LOW))):
        return                                                      # the ROM's own code
    slot = at & 0x2000
    if slot != pc & 0x2000 and all(m[a] == rom[a] for a in range(slot, slot + 0x2000)):
        return                                                      # into the ROM
    said = ('the hook at 0x%04X writes to 0x%04X, and this simulator drops every write below 0x4000: run patched code on '
            'nexclash.sk.rw_simulator()' % (pc, at))
    old = _legacy()
    if not old:
        raise LowWriteError(said)
    if old not in _TOLD:
        _TOLD.add(old)
        print('WARN %s (older than the rule, goes on; the check does not see what such a write does): %s' % (old, said), flush=True)


def _legacy():
    """The engine of LOW_LEGACY this call comes from, else None"""
    f = sys._getframe(2)
    while f:
        name = str(f.f_globals.get('__name__', '')).rpartition('.')[2]
        if name in LOW_LEGACY:
            return name
        f = f.f_back
    return None


def guard_low_writes(sim):
    """SkoolKit's own Simulator with low_write() before each store that would be dropped (z80n.install calls it: that simulator runs hook
    code). Another class, and an instruction somebody has replaced, stay as they are."""
    from skoolkit.simulator import Simulator
    if not isinstance(sim, Simulator):
        return sim
    R, m = sim.registers, sim.memory

    def word(n):
        return m[(R[PC] + n) % 65536] + 256 * m[(R[PC] + n + 1) % 65536]

    def off(n):
        d = m[(R[PC] + 2) % 65536]
        return (R[n] + 256 * R[n - 1] + d - 2 * (d & 128)) % 65536

    def before(table, op, at):
        fn = table[op]
        if getattr(fn, '__module__', '') != 'skoolkit.simulator':
            return

        def f():
            if R[PC] < LOW:
                low_write(sim, at(), R[PC])
            fn()
        table[op] = f

    def stack(table, op):
        fn = table[op]
        if getattr(fn, '__module__', '') != 'skoolkit.simulator':
            return

        def f():
            pc, sp = R[PC], R[12]
            fn()
            if pc < LOW and (R[12] != sp or op == 0xE3):            # a CALL cc not taken stores nothing
                low_write(sim, R[12], pc)
        table[op] = f

    def hl():
        return R[7] + 256 * R[6]

    def de():
        return R[5] + 256 * R[4]
    for op in _TO_HL:
        before(sim.opcodes, op, hl)
    before(sim.opcodes, 0x02, lambda: R[3] + 256 * R[2])
    before(sim.opcodes, 0x12, de)
    for op in (0x22, 0x32):
        before(sim.opcodes, op, lambda: word(1))
    for op in _TO_STACK:
        stack(sim.opcodes, op)
    for op in _TO_CB:
        before(sim.after_CB, op, hl)
    for table, bits, n in ((sim.after_DD, sim.after_DDCB, 9), (sim.after_FD, sim.after_FDCB, 11)):
        for op in _TO_HL:
            before(table, op, lambda n=n: off(n))
        before(table, 0x22, lambda: word(2))
        for op in (0xE3, 0xE5):
            stack(table, op)
        for op in range(256):
            if not 0x40 <= op < 0x80:
                before(bits, op, lambda n=n: off(n))
    for op in (0x43, 0x53, 0x63, 0x73):
        before(sim.after_ED, op, lambda: word(2))
    for op in (0x67, 0x6F, 0xA2, 0xAA, 0xB2, 0xBA):
        before(sim.after_ED, op, hl)
    for op in (0xA0, 0xA8, 0xB0, 0xB8):
        before(sim.after_ED, op, de)
    return sim


def low_write_check():
    """-> failures. Every store of a hook page in slot 1, on SkoolKit's own simulator: named when guarded, lost without the guard, kept
    by rw_simulator(); and what must go on: the ROM's code, RAM's code, a hook's write into the ROM, a store above 0x4000."""
    import contextlib
    import io
    from skoolkit import ROM48
    from skoolkit.simulator import Simulator
    from . import z80n
    with open(ROM48, 'rb') as f:
        rom = list(f.read())
    bad, at, to = [], 0x2000, 0x2800
    regs = {2: to >> 8, 3: to & 255, 4: to >> 8, 5: to & 255, 6: to >> 8, 7: to & 255, 8: to >> 8, 9: to & 255, 10: to >> 8, 11: to & 255}

    def run(cls, code, guard=True, pc=at, r=regs, page=True, why='', z=False):
        m = rom + [0] * 0xC000                                      # not-address: 48K of RAM
        if page:
            m[at:LOW] = [0x55] * 0x2000
        m[pc:pc + len(code)] = code
        sim = cls(m, {'PC': pc, 'SP': 0xFF00, 'A': 0x5A, 'F': 0})
        for k, v in r.items():
            sim.registers[k] = v
        was = list(m)
        if z:
            z80n.install(sim)
        elif guard:
            guard_low_writes(sim)
        if why:
            sim.low_drop = why
        try:
            sim.opcodes[m[pc]]()
        except LowWriteError as e:
            return 'rw_simulator' in str(e) and '0x%04X' % pc in str(e) and 'stopped' or 'no name in: %s' % e
        return 'kept' if m != was else 'lost'
    lo, hi, stores = to & 255, to >> 8, []
    stores += [[op, 0x12] for op in _TO_HL] + [[0x02], [0x12], [0x22, lo, hi], [0x32, lo, hi]] + [[0xCB, op] for op in _TO_CB]
    for p in (0xDD, 0xFD):
        stores += [[p, op, 5, 0x12] for op in _TO_HL] + [[p, 0x22, lo, hi]] + [[p, 0xCB, 5, op] for op in range(256) if not 0x40 <= op < 0x80]
    stores += [[0xED, op, lo, hi] for op in (0x43, 0x53, 0x63, 0x73)] + [[0xED, op] for op in (0x67, 0x6F, 0xA0, 0xA8, 0xB0, 0xB8)]
    for code in stores:                                             # some store the byte that is there: the first two runs only
        name = ' '.join('%02X' % c for c in code)
        if run(Simulator, code) != 'stopped' or run(Simulator, code, guard=False) != 'lost':
            bad.append('sk.guard_low_writes: %s in a hook page: %s' % (name, run(Simulator, code)))
    for code in [[op, 0, 0x90] for op in _TO_STACK] + [[p, op] for p in (0xDD, 0xFD) for op in (0xE3, 0xE5)]:
        if run(Simulator, code, r={**regs, 12: to}) != 'stopped' and not (code[0] in _CC and code[0] & 8):
            bad.append('sk.guard_low_writes: %02X with its stack in a hook page went on' % code[0])
    for op in (0xA4, 0xA5, 0xAC, 0xB4, 0xBC):                       # the Next's own: z80n.py
        got = run(Simulator, [0xED, op], z=True, r={**regs, 0: 1}), run(rw_simulator(), [0xED, op], z=True, r={**regs, 0: 1, 6: 0x90})
        if got != ('stopped', 'kept'):
            bad.append('z80n: ED %02X below 0x4000, SkoolKit\'s simulator and rw_simulator(): %s' % (op, got))
    st = [0x32, lo, hi]
    asked, told = {'run': run, 'c': Simulator, 'st': st, '__name__': 'nexclash.' + min(LOW_LEGACY)}, set(_TOLD)
    with contextlib.redirect_stdout(io.StringIO()) as out:
        exec('got = [run(c, st), run(c, st)]', asked)               # as an engine from before the rule calls it
    _TOLD.clear()
    _TOLD.update(told)
    if asked['got'] != ['lost', 'lost'] or not told and out.getvalue().count('WARN') != 1:
        bad.append('sk.guard_low_writes: an older engine: %s %r' % (asked['got'], out.getvalue()))
    for what, want, got in (
            ('rw_simulator()', 'kept', run(rw_simulator(), st)),
            ('a store above 0x4000', 'kept', run(Simulator, [0x32, 0, 0x90])),
            ('a reason in low_drop', 'lost', run(Simulator, st, why='alt ROM')),
            ('code in RAM', 'lost', run(Simulator, st, pc=0x9000)),
            ('a hook into the ROM', 'lost', run(Simulator, [0x32, 0, 0x10])),
            ('the ROM\'s own code', 'lost', run(Simulator, [0x77], pc=rom.index(0x77), page=False))):
        if got != want:
            bad.append('sk.guard_low_writes: %s: %s, %s expected' % (what, got, want))
    return bad


_CONTENDED = {}
CONTENDED, FREE = -1, -2               # what a port access waits for: marks in place of an address


def contended_simulator(rw=False):
    """The Simulator class (rw: rw_simulator()'s) whose instructions note how long the ULA makes them wait. Registers, memory and the
    T counter stay to the bit as the plain class has them (contention_check()); the T waited are added to .waits. The caller sets .clock
    before an instruction: the T since the last interrupt, 0 where nothing waits (another CPU speed, contention switched off).
    .mmu: None on a 48K (0x4000-0x7FFF waits), else the Next's eight pages. The Next's rule, from the FPGA core's source (zxnext.vhd:
    i_contention_en, mem_contend, port_contend): at 3.5 MHz only, NextReg 8 bit 6 = 0, with 48K timing the pages 10 and 11 at any slot,
    and the ports of the ULA; the pattern of the waits is the 48K's. Not modelled: waits at an interrupt's own pushes, 128K / +3 timing."""
    if rw in _CONTENDED:
        return _CONTENDED[rw]
    import skoolkit.cmiosimulator as cm
    import types
    with open(cm.__file__, encoding='utf-8') as f:
        src = f.read()
    flags = '(bit[registers[1] % 2][b][memory[hl]] & 0xD7) | ((registers[29] // 256) & 0x28)'       # BIT n,(HL): bits 3 and 5 of a register no other class has
    for was, now, least in (('tm = registers[25] % frame_duration', 'tm = self.clock', 60), (flags, 'bit[registers[1] % 2][b][memory[hl]]', 1),
                            ('class CMIOSimulator(Simulator)', 'class CMIOSimulator(_Base)', 1)) + ((('> 0x3FFF', '>= 0', 20),) if rw else ()):
        if src.count(was) < least:
            raise RuntimeError('SkoolKit cmiosimulator.py has no "%s": check requirements.txt' % was)
        src = src.replace(was, now)
    if rw:
        base = rw_simulator()
    else:
        from skoolkit.simulator import Simulator as base
    mod = types.ModuleType('sim_contended')
    mod.__dict__.update(__name__='sim_contended', _Base=base)
    exec(compile(src, 'sim_contended', 'exec'), mod.__dict__)
    delays, first = mod.DELAYS_48K, 14335 - 23

    class Contended(mod.CMIOSimulator):
        def __init__(self, memory, registers=None, state=None, config=None):
            self.clock, self.waits, self.mmu = 0, 0, None
            super().__init__(memory, registers, state, config)

        def contend_48k(self, t, timings):
            mmu, waited = self.mmu, 0
            for a, n in timings:
                if a == CONTENDED or a >= 0 and (0x4000 <= a < 0x8000 if mmu is None else mmu[a >> 13] >> 1 == 5):
                    d = delays[t]
                    waited += d
                    t += d
                t += n
            self.waits += waited
            return 0

        def io_contention_48k(self, port):
            high = 0x4000 <= port < 0x8000 if self.mmu is None else self.mmu[port >> 13] >> 1 == 5
            if port % 2:
                return ((CONTENDED, 1),) * 4 if high else ((FREE, 4),)
            return ((CONTENDED if high else FREE, 1), (CONTENDED, 3))
    Contended.FIRST = first
    _CONTENDED[rw] = Contended
    return Contended


def contention_check(rounds=40):
    """[problems]: every opcode from random states, plain class beside contended_simulator()'s (registers, T and memory must agree), and the waits
    of known instructions against the 48K's published pattern (6,5,4,3,2,1,0,0 T from T 14335)."""
    import random
    from skoolkit.simulator import Simulator
    bad, rnd = [], random.Random(1)
    plain = {False: Simulator, True: rw_simulator()}
    for rw in (False, True):
        sims = [cls([0] * 65536, {}) for cls in (plain[rw], contended_simulator(rw))]
        for code in [(i,) for i in range(256)] + [(p, i) for p in (0xCB, 0xED, 0xDD, 0xFD) for i in range(256)] + [(p, 0xCB, 5, i) for p in (0xDD, 0xFD) for i in range(256)]:
            if code[0] == 0x76:
                continue                                    # HALT: every caller of ours has its own
            for _ in range(rounds if len(code) == 1 else rounds // 8):
                regs = [rnd.randrange(256) for _ in range(30)]
                regs[12], regs[13], regs[24], regs[25], regs[26], regs[27], regs[28], regs[29] = rnd.randrange(65536), 0, 0x9000, 20000, rnd.randrange(2), 1, 0, 0
                data = [rnd.randrange(256) for _ in range(4)]
                got = []
                for s in sims:
                    s.registers[:] = regs
                    for i, v in enumerate(code + tuple(data)):
                        s.memory[0x9000 + i] = v
                    s.clock = 20000
                    s.opcodes[code[0]]()
                    got.append((s.registers[:28], s.memory[:]) if _ == 0 else s.registers[:28])
                if got[0] != got[1]:
                    bad.append('contended_simulator(rw=%s): opcode %s differs from the plain class in more than its waits' % (rw, ' '.join('%02X' % x for x in code)))
                    break
        for s in sims:
            s.memory[:] = [0] * 65536
    s = contended_simulator()([0] * 65536, {})

    def waits(pc, code, clock, hl=0x4000, mmu=None, a=0):
        s.memory[pc:pc + len(code)] = code
        s.registers[24], s.registers[6], s.registers[7], s.registers[0], s.mmu, s.waits, s.clock = pc, hl >> 8, hl & 255, a, mmu, 0, clock
        s.opcodes[code[0]]()
        return s.waits
    next_mmu = [255, 255, 10, 11, 4, 5, 0, 1]
    for what, got, want in (
            ('NOP at 0x5000 from T 14335', [waits(0x5000, [0], 14335 + i) for i in range(8)], [6, 5, 4, 3, 2, 1, 0, 0]),
            ('NOP at 0x9000', waits(0x9000, [0], 14335), 0),
            ('LD (HL),A to the screen from 0x9000', waits(0x9000, [0x77], 14335), 2),
            ('the same with nothing to wait for (clock 0)', waits(0x9000, [0x77], 0), 0),
            ('the same in the border below the screen', waits(0x9000, [0x77], 60000), 0),
            ('OUT (254),A: its ULA access 8 T later', waits(0x9000, [0xD3, 0xFE], 14335), 6),
            ('the Next: LD (HL),A at 0xC000, bank 0 there', waits(0x9000, [0x77], 14335, 0xC000, next_mmu), 0),
            ('the Next: LD (HL),A at 0xC000, page 10 there', waits(0x9000, [0x77], 14335, 0xC000, next_mmu[:6] + [10, 11]), 2),
            ('the Next: LD (HL),A at 0x4000, another page there', waits(0x9000, [0x77], 14335, 0x4000, [255, 255, 40, 41, 4, 5, 0, 1]), 0)):
        if got != want:
            bad.append('contended_simulator: %s waits %s, want %s' % (what, got, want))
    return bad


def exec_frame(sim, n, exec_map=None, hook=None):
    """sim.exec_frame(n, exec_map, hook) with hook(fetch_count, pc) called before each instruction: fetch_count is
    what is left INCLUDING that instruction, pc its address, and the registers and memory are as before it runs.
    A hook may raise to stop: the instruction at pc has then not run."""
    if hook is None:
        return sim.exec_frame(n, exec_map, hook)
    regs = sim.registers
    if n > 0:
        hook(n, regs[PC])

    def after(fc, pc, t0):              # after instruction i = before instruction i+1, while fetches are left
        if fc > 0:
            hook(fc, regs[PC])
    return sim.exec_frame(n, exec_map, after)


_MARK = object()                       # passed as the timestamp by the wrapped simulators below
_WRAPPED = {}


def _before_class(base):
    """base (a SkoolKit simulator class with or without exec_frame) -> a subclass whose exec_frame calls
    trace(fetch_count, pc, _MARK) BEFORE each instruction, whatever this SkoolKit does itself."""
    if base not in _WRAPPED:
        if hasattr(base, 'exec_frame'):
            class Before(base):
                def exec_frame(self, fc, exec_map=None, trace=None):
                    if trace is None:
                        return base.exec_frame(self, fc, exec_map)
                    regs = self.registers
                    if fc > 0:
                        trace(fc, regs[PC], _MARK)

                    def after(f, pc, t0):
                        if f > 0:
                            trace(f, regs[PC], _MARK)
                    return base.exec_frame(self, fc, exec_map, after)
        else:
            class Before(base):
                def exec_frame(self, fc, exec_map=None, trace=None):      # rzxplay's own loop, hook first
                    regs, mem, ops = self.registers, self.memory, self.opcodes
                    pc = regs[PC]
                    while fc > 0:
                        pc = regs[PC]
                        if trace:
                            trace(fc, pc, _MARK)
                        op = mem[pc]
                        if exec_map is not None:
                            exec_map.add(pc)
                        if op in (0xDD, 0xFD):
                            r0 = regs[15]
                            ops[op]()
                            fc -= 2 - ((regs[15] ^ r0) % 2)
                        else:
                            ops[op]()
                            fc -= 2 if op in (0xCB, 0xED) else 1
                    return pc
        _WRAPPED[base] = Before
    return _WRAPPED[base]


class replay_hook:
    """`with sk.replay_hook(hook):` around rzxplay.process_block(...): hook(tracefile, context, fetch_count, pc)
    is called BEFORE each instruction of the replay (context.tracefile must be set, as SkoolKit wants). Replaces
    assigning rzxplay.trace_exec, which SkoolKit 10.2 calls after each instruction. The simulator must be
    created inside the block (the snapshot block is processed there)."""

    def __init__(self, hook):
        self.hook = hook

    def __enter__(self):
        from skoolkit import rzxplay as rp
        hook = self.hook
        self.old = (rp.trace_exec, rp.CSimulator, rp.Simulator)

        def adapter(tracefile, context, fc, pc, timestamp):
            if timestamp is not _MARK:
                raise RuntimeError('sk.replay_hook: the simulator of this replay was not created inside the block, '
                                   'so SkoolKit %s would call the hook after each instruction' % _version())
            hook(tracefile, context, fc, pc)
        rp.trace_exec = adapter
        if rp.CSimulator:
            rp.CSimulator = _before_class(rp.CSimulator)
        rp.Simulator = _before_class(rp.Simulator)
        return self

    def __exit__(self, *exc):
        from skoolkit import rzxplay as rp
        rp.trace_exec, rp.CSimulator, rp.Simulator = self.old
        return False


def _version():
    import skoolkit
    return skoolkit.VERSION


def selfcheck():
    """-> failures. The hook contract on this SkoolKit: order, fetch counts, PCs, the state seen, stopping by raise;
    and the read/write simulator keeping a write below 0x4000."""
    import skoolkit
    bad = []
    prog = [0x3E, 0x01,                # 8000 LD A,1
            0xDD, 0x21, 0x34, 0x12,    # 8002 LD IX,1234   (two fetches)
            0x3C,                      # 8006 INC A
            0xED, 0x44,                # 8007 NEG          (two fetches)
            0x00, 0x00, 0x00]          # 8009 NOP ...
    want = [(7, 0x8000, 0), (6, 0x8002, 1), (4, 0x8006, 1), (3, 0x8007, 2), (1, 0x8009, 0xFE)]
    CS = getattr(skoolkit, 'CSimulator', None)
    if CS:
        def make():
            mem = [0] * 65536
            mem[0x8000:0x8000 + len(prog)] = prog
            sim = CS(mem, {'PC': 0x8000, 'A': 0}, config={'int_active': 0})
            return sim
        sim, seen = make(), []
        exec_frame(sim, 7, None, lambda fc, pc: seen.append((fc, pc, sim.registers[0])))
        if seen != want:
            bad.append('sk.exec_frame hook calls %s, wanted %s' % (seen, want))

        class Stop(Exception):
            pass

        def stop(fc, pc):
            if pc == 0x8006:
                raise Stop()
        sim = make()
        try:
            exec_frame(sim, 7, None, stop)
            bad.append('sk.exec_frame: a raising hook did not stop the frame')
        except Stop:
            if (sim.registers[PC], sim.registers[0]) != (0x8006, 1):
                bad.append('sk.exec_frame: stopped at %04X A=%d, wanted 8006 A=1 (INC A not run)'
                           % (sim.registers[PC], sim.registers[0]))
        sim = make()
        exec_frame(sim, 7)
        if sim.registers[PC] != 0x800A:
            bad.append('sk.exec_frame without a hook ended at %04X, wanted 800A' % sim.registers[PC])
    from skoolkit.simulator import Simulator as PS
    for base in [c for c in (CS, PS) if c]:
        mem = [0] * 65536
        mem[0x8000:0x8000 + len(prog)] = prog
        sim, seen = _before_class(base)(mem, {'PC': 0x8000, 'A': 0}, config={'int_active': 0}), []
        sim.exec_frame(7, None, lambda fc, pc, ts: seen.append((fc, pc, sim.registers[0])))
        if seen != want:
            bad.append('sk wrapped %s hook calls %s, wanted %s' % (base.__name__, seen, want))
    mem = [0] * 65536
    mem[0x8000:0x8004] = [0x3E, 0x5A, 0x32, 0x00]          # LD A,5A / LD (1000),A
    mem[0x8004] = 0x10
    sim = rw_simulator()(mem, {'PC': 0x8000}, config={'int_active': 0})
    sim.run(0x8000, 0x8005)
    if mem[0x1000] != 0x5A:
        bad.append('sk.rw_simulator dropped a write below 0x4000')
    return bad + low_write_check()


if __name__ == '__main__':
    import skoolkit
    from nexclash import sk
    b = sk.selfcheck()
    print('sk selfcheck on SkoolKit %s: %s' % (skoolkit.VERSION, 'OK' if not b else b))
    raise SystemExit(1 if b else 0)
