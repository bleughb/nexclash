"""The technique predicates a replay measures (docs/techniques/predicates.json, evaluation "auto").

One tracker rides along the survey's pass (or kb's maintainer backfill, `python -m nexclash.kb predicates`);
`measure(counts)` turns its counts into statements:
    {"predicate", "value": true | false | "unknown", "source": "survey", "scope", "basis": {the counts}}
Conservative (STANDARD 5): a value is stated only when the counts prove it over the scope; otherwise
"unknown" with the counts, for the agent's probe.
  exec.game_reads_r                false: no ED 5F (LD A,R) byte pair in RAM at the start and end of every
                                   replayed episode, and none executed. Anything else: unknown (that R is
                                   read is not that play depends on it: true stays manual). The basis says
                                   what follows each LD A,R that ran (r_flag_pcs: a sign / bit-7 test, so R
                                   bit 7 is a flag and hooks must keep R; r_random_pcs: AND n) and the LD R,A
                                   that ran (ld_r_a_pcs); survey.md's "R register" line states it.
  mem.hook_page_slot_free          true: a slot 2-5 the interrupt handler never read, wrote or ran, over
                                   every recording replayed whole; false: the handler touched all of 2-5.
  render.paints_figure_attributes  false: no attribute byte (0x5800-0x5AFF, bank 7 too) written in the
                                   recordings; true stays manual (which writer is a figure plotter).
  render.composition.xor          false: no display pixel byte written as XOR of the byte read there, and
                                   25 % or less of nonzero ones copied from a freshly drawn buffer or a stable
                                   written source (a buffer could hold XOR figures), every recording whole;
                                   true stays manual.
  render.target.back_buffer        true: at least 80 % of the nonzero display pixel bytes the game writes
                                   (10,000 or more) are copied from the RAM address the byte's last copy
                                   came from, RAM the game wrote; false: 25 % or less of them so, and 25 %
                                   or less fresh copies, every recording whole. A buffer whose origin moves
                                   (a scrolling window) stays unknown. Every false needs 1,000 frames or more.
`facts(counts)` gives the game facts lessons are matched on (tools/knowledge.py FACTS): pace frame-wait /
cpu, tape loads, xor yes / no, back_buffer yes / no (thresholds in facts()). The display-read counts are kept
as leads, not a fact: a read followed by a branch is often a branch on another register (Elite's line drawer).
Game-independent; no game's dependency (docs/records): changing it re-verifies nothing.
"""
import collections

from . import codescan

MEASURED = ('exec.game_reads_r', 'mem.hook_page_slot_free', 'render.paints_figure_attributes',
            'render.composition.xor', 'render.target.back_buffer')
SLOTS = (2, 3, 4, 5)        # where a hook may map its own page with interrupts on (isrinfo.report)
LDAR = b'\xed\x5f'


def ram_of(mem):
    """All RAM of a simulator memory (128K: the 8 banks; 48K: 0x4000-0xFFFF) as bytes."""
    banks = getattr(mem, 'banks', None)
    if banks is not None and len(banks) == 8:
        return b''.join(bytes(b) for b in banks)
    return bytes(mem[0x4000:0x10000])


XOR, ORAND, COND, IN, OUT, ED, IXY = 1, 2, 3, 4, 5, 6, 7
OPK = bytearray(256)                                    # first opcode byte -> the class the trackers need
for _o in list(range(0xA8, 0xB0)) + [0xEE]:
    OPK[_o] = XOR
for _o in list(range(0xA0, 0xA8)) + list(range(0xB0, 0xB8)) + [0xE6, 0xF6]:
    OPK[_o] = ORAND
for _o in (0x20, 0x28, 0x30, 0x38) + tuple(range(0xC0, 0x100, 8)) + tuple(range(0xC2, 0x100, 8)) + tuple(range(0xC4, 0x100, 8)):
    OPK[_o] = COND                                      # JR cc, RET cc, JP cc, CALL cc
OPK[0xDB], OPK[0xD3], OPK[0xED], OPK[0xDD], OPK[0xFD] = IN, OUT, ED, IXY, IXY
INREG = (2, 3, 4, 5, 6, 7, None, 0)                     # IN r,(C): B C D E H L (F: no value) A -> register index
RING, WIN, NEAR, USE = 16, 24, 8, 32                    # instructions: spin window; copy window; read-to-write; read-to-use
LD_EDGE = (0x05E3, 0x05E7)                              # the 48K ROM's tape edge routine (LD-EDGE-2, LD-EDGE-1)


def _scr(a, mem):
    """Display-memory offset (0-6911) of a 64K address, bank 7 seen at 0xC000 included; else None."""
    if 0x4000 <= a < 0x5B00:
        return a - 0x4000
    if 0xC000 <= a < 0xDB00 and getattr(mem, 'o7ffd', 0) & 7 == 7:
        return a - 0xC000
    return None


class Tracker:
    """simrun hooks: LD A,R in RAM per episode (start and end) and executed; attribute writes; and the play
    measurements (counts only, judged by measure() / facts()):
      pace     each accepted interrupt: where it found the game - HALT, a jump to itself, a short loop reading
               a byte the handler then writes (a frame-counter poll), another short loop, inside the previous
               handler, or at work; frames between waits.
      tape     per frame: EAR (bit 6) changes between reads of port 0xFE that the game's own OUT (bits 3-4) did
               not cause, and runs of the 48K ROM's edge routine.
      compose  each display pixel byte the game writes: XOR of the byte read there in the last 8 instructions,
               OR / AND of it, or written without reading it (overwrite).
      copies   each nonzero display pixel byte written: equal to a byte read in the last 24 instructions from RAM
               that was written since it was last read (fresh: a buffer drawn first), from RAM not rewritten or
               ROM (static), from the display (scroll), or none (computed); same source: copied from the address
               the byte's last copy came from, RAM the game wrote (a back buffer) or not (fixed graphics).
      see      each display pixel byte the game stores after reading it (XOR, OR / AND), per store instruction, as the
               see-through effect detector reads it (nexclash/seethrough.py): draws (bits set that were clear, or
               for XOR toggled, and not its own earlier ones), inverts (an XOR draw that toggles OFF ink that is not
               its own: scenery inverted inside the figure), keeps (an OR draw into a byte holding ink not its own,
               none cleared), clears (ink not its own cleared: a mask); and per frame the colour cells its draws
               come into: painted (a colour byte written there this frame or the one before) or taken (nobody
               painted it: the figure wears the cell's colour), with the cell's ink (bit 6 BRIGHT) for the taken;
               in_play: the frames inside play (play_runs()) it stored anything in: none, a menu's text, is no figure.
      reads    each display read, by its first use: the next write outside the stack is to the display (draw),
               the same value elsewhere (copy), anything after a conditional jump, call or return within 4
               instructions (logic), else other; a read branched on with no write within 32 is open."""

    def __init__(self):
        self.sim, self.episodes, self.ram_ldar = None, 0, []
        self.ldar_run = collections.Counter()           # pc -> LD A,R executions
        self.r_kind = {}                                # pc -> what follows LD A,R there (codescan.r_use: flag / random / other)
        self.ldra_run = collections.Counter()           # pc -> LD R,A executions (the game writes R)
        self.attr = 0
        self.k, self.mk, self.frame, self.raw = 0, 0, 0, None     # instructions: all / outside the handler
        self.ring = [0] * RING                          # last PCs (spin test)
        self.rd = [(-99, -1)] * RING                    # last data reads (k, address) of the main code
        self.lastw = -99                                # k of the last write outside the stack and the handler
        self.isr, self.isrw, self.cand = None, set(), None
        self.pace = collections.Counter()               # halt / idle / poll / spin / nested / busy
        self.pace_pcs = collections.Counter()           # (kind, last PC of the main code) at each interrupt
        self.waits, self.starts = [], []                # frames of each wait (HALT, idle, poll); episode starts
        self.loop_frames = collections.defaultdict(list)   # loop PC -> frames an interrupt found it spinning
        self.loops = collections.Counter()              # (loop PC, poll / spin) for each short loop an interrupt found
        self.cand_pc = None
        self.pin, self.out34, self.outchg, self.ear = None, None, False, None
        self.edges, self.ula_reads, self.tape_frames, self.edge_frames = 0, 0, collections.Counter(), 0
        self.rom_edge, self.rom_edge_frames, self._rom_seen = 0, 0, False
        self.scr_rk = [-99] * 6912                      # k of the last read of each display byte
        self.alu = [-99, -99]                           # k of the last XOR, OR / AND
        self.compose = collections.Counter()            # xor / orand / over (+ _rom)
        self.xor_pcs = collections.Counter()
        self.shown7 = False                             # 128K: bank 7 has been the picture
        self.scr_rv = bytearray(6144)                   # value of the last read of each display pixel byte
        self.active = {}                                # store pc -> the frames it wrote display pixels in
        self.lay = {}                                   # store pc -> the bits it has put on each display pixel byte
        self.see = {}                                   # store pc -> counts (see above)
        self.acell, self.aval = [-9] * 768, [-1] * 768  # frame and value of the last colour write of each cell
        self.fnow, self.fprev = {}, {}                  # store pc -> cells its stores touched: this frame, the one before
        self.fdraw = {}                                 # store pc -> cells its draws came into this frame
        self.dirty = bytearray(0x30000)                 # written since last read: 64K view + 8 banks of 16K
        self.cr = [(-99, 0, 0, 0, -1)] * 32             # last data reads: (k, value, source kind, fresh, address key)
        self.wrote = bytearray(0x30000)                 # RAM written by the game at any time in the run
        self.dsrc = [-1] * 6144                         # address key each display pixel byte was last copied from
        self.same = collections.Counter()               # copies from the source of the byte's last copy: written / unwritten RAM
        self.cn = 0
        self.copies = collections.Counter()             # fresh / static / scroll / computed / zero
        self.fresh_pcs = collections.Counter()
        self.pend = []                                  # display reads waiting for their use: [k, offset, value, branched, pc]
        self.reads = collections.Counter()              # (pixel | attr) x (logic | draw | copy | other | open)
        self.read_pcs = collections.Counter()

    def on_sim(self, sim):
        self.finish()
        self.sim, self.episodes = sim, self.episodes + 1
        self.ram_ldar.append(ram_of(sim.memory).count(LDAR))
        m = sim.memory
        self.raw = (lambda a: m.memory[a >> 14][a & 0x3FFF]) if hasattr(m, 'banks') else \
            (lambda a: m.m[a]) if hasattr(m, 'm') else (lambda a: m[a])
        self.isr, self.cand, self.pend = None, None, []
        self.starts.append(self.frame)

    def finish(self):
        """Count the ending RAM of the current episode (call once after the run)."""
        if self.sim is not None:
            self.ram_ldar.append(ram_of(self.sim.memory).count(LDAR))
            self.sim = None

    def _key(self, a, mem):
        if a >= 0xC000 and hasattr(mem, 'o7ffd'):
            return 0x10000 + (mem.o7ffd & 7) * 0x4000 + (a - 0xC000)
        return a

    def _shown_scr(self, a, mem):
        """_scr(), bank 7 only once it has been on show: before that it is the game's own memory."""
        s = _scr(a, mem)
        if s is not None and a >= 0xC000 and not self.shown7:
            self.shown7 = bool(mem.o7ffd & 8)
            return s if self.shown7 else None
        return s

    def on_frame(self, n):
        self.frame += 1
        if not self.shown7 and self.sim is not None and getattr(self.sim.memory, 'o7ffd', 0) & 8:
            self.shown7 = True
        if self.edges >= 16:                            # a tape signal: edges the game did not make itself
            self.tape_frames[min(self.edges // 16, 8)] += 1
        if self.edges:
            self.edge_frames += 1
        if self._rom_seen:
            self.rom_edge_frames += 1
        self.edges, self._rom_seen = 0, False
        if self.fnow or self.fprev:
            self._arrivals()

    def _arrivals(self):
        """A frame's end: the cells each store instruction's draws came into (not touched by it the frame before): painted for
        it (a colour write this frame or the one before) or taken as they were."""
        fr = self.frame
        for pc, cells in self.fdraw.items():
            c, was = self.see[pc], self.fprev.get(pc, ())
            for cell in cells:
                if cell in was:
                    continue
                if self.acell[cell] >= fr - 2:
                    c['painted'] += 1
                else:
                    c['taken'] += 1
                    v = self.aval[cell]
                    if v < 0:
                        try:
                            v = self.raw(0x5800 + cell)
                        except Exception:               # noqa: BLE001 - a memory model without a flat view: ink unknown
                            continue
                    c['inks'][v & 0x47] += 1
        self.fprev, self.fnow, self.fdraw = self.fnow, {}, {}

    def _see(self, s, v, pc, kind):
        """One composed display pixel store (the byte was read just before): the `see` counts."""
        c = self.see.get(pc)
        if c is None:
            if len(self.see) >= 64:
                return
            c = self.see[pc] = {'kind': 'xor' if kind == 'xor' else 'orand', 'draws': 0, 'inverts': 0, 'keeps': 0, 'clears': 0,
                                'painted': 0, 'taken': 0, 'inks': collections.Counter()}
            self.lay[pc] = bytearray(6144)
        lay = self.lay[pc]
        old, own = self.scr_rv[s], lay[s]
        add, cut = v & ~old & 0xFF, old & ~v & 0xFF
        cell = ((s >> 3) & 0x300) | (s & 0xFF)
        self.fnow.setdefault(pc, set()).add(cell)
        drew = False
        if kind == 'xor':
            if (add | cut) & ~own:
                drew = True
                if cut & ~own:
                    c['inverts'] += 1
            lay[s] = own ^ (add | cut)
        else:
            if cut & ~own:
                c['clears'] += 1
            if add:
                drew = True
                if old & ~own & v and not cut:
                    c['keeps'] += 1
            lay[s] = (own | add) & ~cut
        if drew:
            c['draws'] += 1
            self.fdraw.setdefault(pc, set()).add(cell)

    def on_interrupt(self, sim, prev_pc):
        R, m = sim.registers, sim.memory
        mk, last = self.mk, self.ring[self.mk % RING]
        if self.isr is not None:
            kind = 'nested'
            if self.cand is not None:
                self.pace['spin'] += 1
                self.loops[(self.cand_pc, 'spin')] += 1
                self.loop_frames[self.cand_pc].append(self.frame)
                self.cand = None
        elif m[last] == 0x76:
            kind = 'halt'
        elif (m[last] == 0x18 and m[(last + 1) & 0xFFFF] == 0xFE) or \
                (m[last] == 0xC3 and m[(last + 1) & 0xFFFF] | m[(last + 2) & 0xFFFF] << 8 == last):
            kind = 'idle'
        else:
            pcs = set(self.ring)
            kind = 'busy'
            if mk > RING and self.lastw <= mk - RING and len(pcs) <= 8 and max(pcs) - min(pcs) <= 32:
                kind = 'spin'
                self.cand = {a for kk, a in self.rd if kk > mk - RING}
                self.cand_pc = last
        if kind in ('halt', 'idle'):
            self._wait()
        if kind != 'spin':
            self.pace[kind] += 1
        self.pace_pcs[(kind, last)] += 1
        self.isr, self.isrw = (R[24], R[12]), set()

    def _wait(self):
        self.waits.append(self.frame)

    def before(self, pc):
        sim = self.sim
        m, R = sim.memory, sim.registers
        k = self.k = self.k + 1
        if self.isr is not None and pc == self.isr[0] and R[12] == self.isr[1]:
            if self.cand is not None:
                poll = bool(self.cand & self.isrw)
                self.pace['poll' if poll else 'spin'] += 1
                self.loops[(self.cand_pc, 'poll' if poll else 'spin')] += 1
                if poll:
                    self._wait()
                else:
                    self.loop_frames[self.cand_pc].append(self.frame)
            self.isr, self.cand = None, None
        if self.isr is None:
            self.mk += 1
            self.ring[self.mk % RING] = pc
        if pc < 0x4000 and pc in LD_EDGE and (getattr(m, 'o7ffd', 0x10) & 0x10):
            self.rom_edge += 1
            self._rom_seen = True
        if self.pend and k - self.pend[0][0] > USE:
            self._settle(k)
        op = m[pc]
        c = OPK[op]
        if c == 0:
            return
        if c == IXY:
            c = OPK[m[(pc + 1) & 0xFFFF]]
            if c not in (XOR, ORAND):
                return
        if c == XOR:
            self.alu[0] = k
        elif c == ORAND:
            self.alu[1] = k
        elif c == COND:
            for p in self.pend:
                if k - p[0] <= 4:
                    p[3] = True
        elif c == IN:
            if not m[(pc + 1) & 0xFFFF] & 1:
                self.pin = 0
        elif c == OUT:
            if not m[(pc + 1) & 0xFFFF] & 1:
                self._out(R[0])
        elif c == ED:
            o2 = m[(pc + 1) & 0xFFFF]
            if o2 == 0x5F:
                self.ldar_run[pc] += 1
                if pc not in self.r_kind:
                    self.r_kind[pc] = codescan.r_use(m, pc)
            elif o2 == 0x4F:
                self.ldra_run[pc] += 1
            elif o2 & 0xC7 == 0x40 and not R[3] & 1:
                self.pin = INREG[(o2 >> 3) & 7]
            elif o2 & 0xC7 == 0x41 and not R[3] & 1:
                r = INREG[(o2 >> 3) & 7]
                self._out(0 if r is None else R[r])

    def _out(self, v):
        v &= 0x18
        if self.out34 is not None and v != self.out34:
            self.outchg = True
        self.out34 = v

    def after(self, pc, dt):
        if self.pin is not None:
            v = self.sim.registers[self.pin] & 0x40
            self.pin = None
            self.ula_reads += 1
            if self.ear is not None and v != self.ear and not self.outchg:
                self.edges += 1
            self.ear, self.outchg = v, False

    def _settle(self, k):
        keep = []
        for p in self.pend:
            if k - p[0] <= USE:
                keep.append(p)
            elif p[3]:
                self._use(p, 'open')
        self.pend = keep

    def _use(self, p, how):
        kind = ('pixel ' if p[1] < 6144 else 'attr ') + how
        self.reads[kind] += 1
        if how in ('logic', 'open'):
            self.read_pcs[(kind, p[4])] += 1

    def on_read(self, a, pc, mem):
        if pc <= a <= pc + 3:
            return                                      # the instruction's own bytes
        k = self.k
        if self.isr is None:
            self.rd[self.mk % RING] = (self.mk, a)
        s = self._shown_scr(a, mem)
        v = self.raw(a)
        if s is not None:
            if s < 6144:
                self.scr_rk[s] = k
                self.scr_rv[s] = v
            self.cr[self.cn % 32] = (k, v, 2, 0, -1)
            self.cn += 1
            if len(self.pend) < 64:
                self.pend.append([k, s, v, False, pc])
            return
        if a < 0x4000:
            self.cr[self.cn % 32] = (k, v, 1, 0, a)
        else:
            key = self._key(a, mem)
            self.cr[self.cn % 32] = (k, v, 1, self.dirty[key], key)
            self.dirty[key] = 0
        self.cn += 1

    def on_write(self, a, v, pc, mem):
        if self.isr is not None:
            self.isrw.add(a)
        elif not -64 < a - self.sim.registers[12] < 64:
            self.lastw = self.mk
        s = self._shown_scr(a, mem)
        if self.pend and (s is not None or not -64 < a - self.sim.registers[12] < 64):
            for p in self.pend:                     # a display read's first use: the next write outside the stack
                self._use(p, 'draw' if s is not None else 'copy' if p[2] == v else 'logic' if p[3] else 'other')
            self.pend = []
        if s is None:
            if a >= 0x4000:
                key = self._key(a, mem)
                self.dirty[key] = self.wrote[key] = 1
            return
        if s >= 6144:
            self.attr += 1
            self.acell[s - 6144], self.aval[s - 6144] = self.frame, v
            return
        k = self.k
        rk = self.scr_rk[s]
        kind = ('xor' if self.alu[0] >= rk else 'orand' if self.alu[1] >= rk else 'rmw') if rk >= k - NEAR else 'over'
        self.compose[kind if pc >= 0x4000 else kind + '_rom'] += 1
        if kind == 'xor' and pc >= 0x4000:
            self.xor_pcs[pc] += 1
        if pc < 0x4000:
            return
        on = self.active.setdefault(pc, [])
        if not on or on[-1] != self.frame:
            on.append(self.frame)
        if kind == 'over':
            for lay in self.lay.values():               # whatever a figure store put there is gone
                lay[s] = 0
        else:
            self._see(s, v, pc, kind)
        if not v:
            self.copies['zero'] += 1
            return
        got = 'computed'
        for i in range(1, 33):
            rk2, rv, src, fresh, key = self.cr[(self.cn - i) % 32]
            if rk2 < k - WIN:
                break
            if rv == v:
                got = 'scroll' if src == 2 else 'fresh' if fresh else 'static'
                if src == 1:
                    if self.dsrc[s] == key:
                        self.same['written' if self.wrote[key] else 'unwritten'] += 1
                    self.dsrc[s] = key
                break
        self.copies[got] += 1
        if got == 'fresh':
            self.fresh_pcs[pc] += 1


PLAY_GAP, PLAY_RUN = 50, 500     # frames: the pauses inside play, and the least run of the busiest display writer that is play


def play_runs(active):
    """[(first, last frame)] of play: the unbroken runs (PLAY_GAP), PLAY_RUN long or more, of the store that draws in the most
    frames. What never draws inside one is a menu's, a title's or a picture's between levels, no figure."""
    runs = []
    for f in max(active.values(), key=len, default=[]):
        if runs and f - runs[-1][1] <= PLAY_GAP:
            runs[-1][1] = f
        else:
            runs.append([f, f])
    return [(a, b) for a, b in runs if b - a >= PLAY_RUN]


def counts(tr, isr, frames, recordings, whole):
    """-> the survey.json `measured` block: tr a finished Tracker, isr an isrinfo.IsrTracker."""
    play = play_runs(tr.active)
    return {'frames': frames, 'recordings': recordings, 'whole': bool(whole), 'episodes': tr.episodes,
            'ld_a_r_in_ram': tr.ram_ldar, 'ld_a_r_run': {str(k): v for k, v in sorted(tr.ldar_run.items())},
            'r_uses': {str(k): v for k, v in sorted(getattr(tr, 'r_kind', {}).items())},
            'ld_r_a_run': {str(k): v for k, v in sorted(getattr(tr, 'ldra_run', {}).items())},
            'interrupts_accepted': isr.count, 'isr_slots': {str(k): ''.join(sorted(v)) for k, v in sorted(isr.slots.items())},
            'attr_writes': tr.attr,
            'pace': dict(sorted(tr.pace.items())), 'spin_at_poll_loops': _spin_polled(tr.loops),
            'pace_pcs': {'%s %d' % k: v for k, v in tr.pace_pcs.most_common(6)}, 'wait_gaps': {str(k): v for k, v in sorted(_gaps(tr).items())},
            'tape': {'ula_reads': tr.ula_reads, 'edge_frames': tr.edge_frames,
                     'signal_frames': {str(16 * k): v for k, v in sorted(tr.tape_frames.items())},
                     'rom_edge_runs': tr.rom_edge, 'rom_edge_frames': tr.rom_edge_frames},
            'compose': dict(sorted(tr.compose.items())), 'xor_pcs': _top(tr.xor_pcs),
            'play_runs': len(play),
            'see': {str(pc): dict(c, inks={str(i): n for i, n in sorted(c['inks'].items())}, in_play=sum(any(a <= f <= b for a, b in play) for f in tr.active.get(pc, ())))
                    for pc, c in sorted(tr.see.items(), key=lambda kv: -kv[1]['draws'])[:8]},
            'copies': dict(sorted(tr.copies.items())), 'fresh_pcs': _top(tr.fresh_pcs),
            'same_source': dict(sorted(tr.same.items())),
            'screen_reads': dict(sorted(tr.reads.items())),
            'screen_read_pcs': {'%s %d' % k: v for k, v in tr.read_pcs.most_common(8)}}


def _gaps(tr):
    """Frames from each wait to the next (capped at 50), within an episode; a spin at a polling loop is a wait."""
    polled = {pc for pc, how in tr.loops if how == 'poll'}
    frames = sorted(set(tr.waits).union(*[tr.loop_frames[pc] for pc in polled]))
    starts, gaps = set(tr.starts), collections.Counter()
    for a, b in zip(frames, frames[1:]):
        if b > a and not any(a < x <= b for x in starts):
            gaps[min(b - a, 50)] += 1
    return gaps


def _spin_polled(loops):
    """Spins at a loop that, at another interrupt, read a byte the handler wrote: the same frame wait in a frame
    whose handler left the flag alone (an update of 2 or more frames)."""
    polled = {pc for pc, how in loops if how == 'poll'}
    return sum(v for (pc, how), v in loops.items() if how == 'spin' and pc in polled)


def _top(c, n=8):
    return {str(k): v for k, v in c.most_common(n)}


def measure(m):
    """`measured` block -> [statement per MEASURED predicate]."""
    rec = m.get('recordings', 0) > 0
    scope = '%s, %d frames%s' % ('%d recording(s)' % m['recordings'] if rec else 'free run (no recording)', m['frames'],
                                 ', every recording whole' if rec and m.get('whole') else ' (cut short)' if rec else '')
    out = []

    def say(p, v, basis):
        out.append({'predicate': p, 'value': v, 'source': 'survey', 'scope': scope, 'basis': basis})

    ram, run = m.get('ld_a_r_in_ram') or [], m.get('ld_a_r_run') or {}
    say('exec.game_reads_r', False if rec and ram and not any(ram) and not run else 'unknown',
        dict({'ld_a_r_in_ram_per_episode_start_end': ram, 'ld_a_r_executed': sum(run.values()),
              'ld_a_r_pcs': sorted(int(k) for k in run)[:8]}, **r_basis(m)))
    used = sorted(int(k) for k in m.get('isr_slots', {}))
    free = [s for s in SLOTS if s not in used]
    say('mem.hook_page_slot_free', True if free and rec and m.get('whole') else False if not free else 'unknown',
        {'interrupts_accepted': m.get('interrupts_accepted'), 'isr_slots_touched': used, 'free_of_2_to_5': free})
    say('render.paints_figure_attributes', False if rec and m.get('attr_writes') == 0 else 'unknown',
        {'attribute_writes': m.get('attr_writes')})
    d = _draw(m)
    whole = rec and m.get('whole') and m.get('frames', 0) >= MIN_FRAMES
    say('render.composition.xor', False if whole and d and d['xor'] == 0 and max(d['fresh'], d['same']) <= LOW else 'unknown',
        {k: d[k] for k in ('xor', 'pixel_writes', 'fresh', 'same')} if d else {'counted': False})
    bb = 'unknown'
    if rec and d and d['copies'] >= MIN_COPIES and d['same'] >= HIGH:
        bb = True
    elif whole and d and d['copies'] >= MIN_COPIES and d['same'] <= LOW and d['fresh'] <= LOW:
        bb = False
    say('render.target.back_buffer', bb, {k: d[k] for k in ('copies', 'same', 'fresh')} if d else {'counted': False})
    return out


def r_basis(m):
    """What the replay saw done with R (codescan.r_use at each LD A,R that ran; LD R,A that ran): a flag read (sign / bit 7)
    makes R pace-critical, so hooks must keep it. {} for counts that predate these fields."""
    uses, ldra = m.get('r_uses'), m.get('ld_r_a_run')
    if uses is None and ldra is None:
        return {}
    pcs = lambda k: sorted(int(a) for a, v in (uses or {}).items() if v == k)[:8]
    return {'r_flag_pcs': pcs('flag'), 'r_random_pcs': pcs('random'), 'r_other_pcs': pcs('other'), 'r_dead_pcs': pcs('dead'),
            'ld_r_a_pcs': sorted(int(k) for k in (ldra or {}))[:8], 'r_pace_critical': bool(pcs('flag'))}


HIGH, LOW, MIN_COPIES = 0.80, 0.25, 10000      # back buffer: share of copies from a stable written source
MIN_FRAMES = 1000                              # a negative (false, cpu, no) needs this many frames replayed
XOR_YES = 0.01                                 # xor fact: share of game display pixel writes that XOR
WAIT, CPU, NESTED = 0.5, 0.15, 0.05            # pace: share of frames inside wait-to-wait gaps of 8 or fewer


def _draw(m):
    """Shares from the display-write counts (None when the entry predates them)."""
    c, cp, same = m.get('compose'), m.get('copies'), m.get('same_source')
    if c is None or cp is None or same is None:
        return None
    w = sum(v for k, v in c.items() if not k.endswith('_rom'))
    nz = sum(v for k, v in cp.items() if k != 'zero')
    return {'xor': c.get('xor', 0), 'pixel_writes': w, 'xor_share': round(c.get('xor', 0) / w, 4) if w else 0.0,
            'copies': nz, 'same': round(same.get('written', 0) / nz, 4) if nz else 0.0,
            'fresh': round(cp.get('fresh', 0) / nz, 4) if nz else 0.0}


def facts(m):
    """`measured` block -> {fact: value} for tools/knowledge.py (a fact not shown is left out):
      pace          frame-wait: half the frames or more lie in gaps of 8 frames or fewer between waits (HALT,
                    a jump to itself, a loop polling a byte the handler writes); cpu: 15 % or fewer, under 5 %
                    of interrupts nested, every recording whole (no interrupts at all is cpu).
      tape          loads: the 48K ROM's edge routine ran, or 10 frames carried 16 or more EAR edges the game's
                    own OUTs did not make (no value for none: recordings usually start after the load).
      xor           yes: 1 % or more of the game's display pixel writes XOR; no: as render.composition.xor false.
      back_buffer   yes / no as render.target.back_buffer."""
    rec, f = m.get('recordings', 0) > 0, {}
    if not rec or 'pace' not in m:
        return f
    whole, frames = bool(m.get('whole')) and m.get('frames', 0) >= MIN_FRAMES, max(m.get('frames', 0), 1)
    pace, ints = m['pace'], m.get('interrupts_accepted', 0)
    cover = sum(int(k) * v for k, v in m.get('wait_gaps', {}).items() if int(k) <= 8) / float(frames)
    if cover >= WAIT:
        f['pace'] = 'frame-wait'
    elif whole and cover <= CPU and pace.get('nested', 0) < NESTED * max(ints, 1):
        f['pace'] = 'cpu'
    t = m.get('tape') or {}
    if t.get('rom_edge_frames', 0) or sum((t.get('signal_frames') or {}).values()) >= 10:
        f['tape'] = 'loads'
    d = _draw(m)
    if d and d['pixel_writes']:
        if d['xor_share'] >= XOR_YES:
            f['xor'] = 'yes'
        elif whole and d['xor'] == 0 and max(d['fresh'], d['same']) <= LOW:
            f['xor'] = 'no'
    bb = {x['predicate']: x['value'] for x in measure(m)}.get('render.target.back_buffer')
    if bb is not None and bb != 'unknown':
        f['back_buffer'] = 'yes' if bb else 'no'
    return f


def selfcheck():
    """Made-up counts -> FAIL strings (selftest --tools, knowledge.py check)."""
    bad = []
    base = dict(frames=100, recordings=1, whole=True, ld_a_r_in_ram=[0, 0], ld_a_r_run={}, interrupts_accepted=0,
                isr_slots={}, attr_writes=0)
    v = lambda m: {x['predicate']: x['value'] for x in measure(m)}
    if v(base) != {'exec.game_reads_r': False, 'mem.hook_page_slot_free': True, 'render.paints_figure_attributes': False,
                   'render.composition.xor': 'unknown', 'render.target.back_buffer': 'unknown'}:
        bad.append('surveypred: clean whole recording %s' % v(base))
    if set(v(dict(base, recordings=0)).values()) != {'unknown'}:
        bad.append('surveypred: a free run states nothing %s' % v(dict(base, recordings=0)))
    if v(dict(base, ld_a_r_in_ram=[0, 1]))['exec.game_reads_r'] != 'unknown' or \
            v(dict(base, ld_a_r_run={'37990': 3}))['exec.game_reads_r'] != 'unknown':
        bad.append('surveypred: LD A,R decrypted later / executed must stay unknown')
    if v(dict(base, whole=False))['mem.hook_page_slot_free'] != 'unknown' or \
            v(dict(base, whole=False, isr_slots={'2': 'r', '3': 'w', '4': 'x', '5': 'rw'}))['mem.hook_page_slot_free'] is not False:
        bad.append('surveypred: slot free needs the whole recording; all of 2-5 touched is false on any part')
    if v(dict(base, attr_writes=5))['render.paints_figure_attributes'] != 'unknown':
        bad.append('surveypred: attribute writes leave the plotters unknown')
    play = dict(base, frames=2000, interrupts_accepted=2000, pace={'halt': 1000, 'busy': 1000}, wait_gaps={'2': 999},
                tape={'rom_edge_frames': 0, 'signal_frames': {}}, compose={'over': 50000, 'xor_rom': 9},
                copies={'static': 40000, 'zero': 10000}, same_source={'unwritten': 30000}, screen_reads={'pixel draw': 5})
    buf = dict(play, copies={'fresh': 30000, 'static': 10000}, same_source={'written': 36000})
    cpu = dict(play, pace={'busy': 2000}, wait_gaps={'1': 100})
    got = [facts(play), v(play), facts(buf), v(buf), facts(cpu), facts(dict(cpu, whole=False)),
           facts(dict(cpu, pace={'busy': 1800, 'nested': 200})), facts(dict(cpu, frames=500, wait_gaps={}))]
    want = [{'pace': 'frame-wait', 'xor': 'no', 'back_buffer': 'no'},
            dict(v(base), **{'render.composition.xor': False, 'render.target.back_buffer': False}),
            {'pace': 'frame-wait', 'back_buffer': 'yes'},
            dict(v(base), **{'render.composition.xor': 'unknown', 'render.target.back_buffer': True}),
            {'pace': 'cpu', 'xor': 'no', 'back_buffer': 'no'}, {}, {'xor': 'no', 'back_buffer': 'no'}, {}]
    if got != want:
        bad.append('surveypred: pace / xor / back buffer from counts %s'
                   % [(i, g) for i, (g, w) in enumerate(zip(got, want)) if g != w])
    tape = lambda t: facts(dict(cpu, tape=t)).get('tape')
    if tape({'rom_edge_frames': 3}) != 'loads' or tape({'signal_frames': {'16': 9}}) or \
            tape({'signal_frames': {'16': 6, '32': 4}}) != 'loads' or \
            facts(dict(play, compose={'xor': 1000, 'over': 50000})).get('xor') != 'yes' or \
            facts(dict(play, compose={'xor': 10, 'over': 50000})).get('xor') or \
            facts(dict(play, screen_reads={'attr logic': 1})).get('screen_reads') or \
            facts(dict(base, recordings=0, pace={}, wait_gaps={})) != {}:
        bad.append('surveypred: tape / xor share / free run facts (display reads are no fact)')
    t = Tracker()
    mem = [0] * 0x10000
    mem[0x8000], mem[0x8011], mem[0x8021], mem[0x9000] = 0x76, 0xAE, 0x28, 7   # HALT; XOR (HL); JR Z; buffer byte
    reg = [0] * 28
    t.on_sim(type('S', (), {'memory': mem, 'registers': reg})())
    reg[12], reg[24] = 0xFF00, 0x8001
    t.before(0x8000)
    t.on_interrupt(t.sim, 0x8000)
    t.before(0x0038)
    t.before(0x8001)                                                   # back from the handler
    t.on_read(0x4000, 0x8010, mem)
    t.before(0x8011)
    t.on_write(0x4000, 0x55, 0x8012, mem)                              # XOR of the byte read there
    for i in range(2):                                                 # a buffer byte drawn, then copied twice
        t.on_write(0x9000, 7, 0x8030, mem)
        t.before(0x8031)
        t.on_read(0x9000, 0x8032, mem)
        t.before(0x8033)
        t.on_write(0x4100, 7, 0x8034, mem)
    t.on_read(0x4200, 0x8020, mem)
    t.before(0x8021)
    t.on_write(0x9100, 3, 0x8023, mem)                                 # branched on, then a write elsewhere
    c = counts(t, type('I', (), {'count': 1, 'slots': {}})(), 2, 1, True)
    if c['pace'] != {'halt': 1} or c['compose'] != {'xor': 1, 'over': 2} or c['copies'] != {'computed': 1, 'fresh': 2} or \
            c['same_source'] != {'written': 1} or c['screen_reads'] != {'pixel draw': 1, 'pixel logic': 1}:
        bad.append('surveypred: tracker play counts %s' % {k: c[k] for k in ('pace', 'compose', 'copies', 'same_source', 'screen_reads')})
    t = Tracker()
    t.sim = type('S', (), {'memory': [0] * 0x8000 + [0xED, 0x5F] + [0] * 0x7FFE, 'registers': [0] * 28})()
    t.before(0x8000)
    t.before(0x8001)
    t.on_write(0x5800, 1, 0x8000, None)
    t.on_write(0xD800, 1, 0x8000, None)
    t.finish()
    if dict(t.ldar_run) != {0x8000: 1} or t.attr != 1 or t.ram_ldar != [1]:
        bad.append('surveypred: tracker %s %d %s' % (dict(t.ldar_run), t.attr, t.ram_ldar))
    t = Tracker()                                                       # LD A,R; RET M (a flag), LD R,A
    t.sim = type('S', (), {'memory': [0] * 0x8000 + [0xED, 0x5F, 0xF8, 0xED, 0x4F] + [0] * 0x7FFB, 'registers': [0] * 28})()
    t.before(0x8000)
    t.before(0x8003)
    c = counts(t, type('I', (), {'count': 0, 'slots': {}})(), 2, 1, True)
    b = {x['predicate']: x['basis'] for x in measure(c)}['exec.game_reads_r']
    if c['r_uses'] != {'32768': 'flag'} or c['ld_r_a_run'] != {'32771': 1} or not b.get('r_pace_critical') or b['ld_r_a_pcs'] != [0x8003]:
        bad.append('surveypred: R use %s %s %s' % (c['r_uses'], c['ld_r_a_run'], b))
    # the `see` counts: an XOR figure over scenery ink (an invert) and over clear paper, taken off again (no draw); an OR
    # draw that keeps the scenery's ink and a masked one that clears it; arrivals in a cell nobody painted and a painted one
    t = Tracker()
    mem = [0] * 0x10000
    mem[0x8011], mem[0x8041], mem[0x8051], mem[0x5800] = 0xAE, 0xB6, 0xB6, 0x45     # XOR (HL); OR (HL) twice; cell 0: BRIGHT cyan ink
    t.on_sim(type('S', (), {'memory': mem, 'registers': [0] * 28})())

    def store(alu, a, old, v):
        mem[a] = old
        t.before(alu - 1)
        t.on_read(a, alu - 1, mem)
        t.before(alu)
        t.on_write(a, v, alu + 1, mem)
        mem[a] = v
    store(0x8011, 0x4000, 0x18, 0x24)                                  # 0x3C XORed over ink 0x18: the scenery inverted
    store(0x8011, 0x4001, 0x00, 0x3C)                                  # the same over clear paper
    t.on_write(0x5801, 0x47, 0x8020, mem)                              # cell 1 painted for it
    store(0x8041, 0x4100, 0x81, 0xBD)                                  # OR: the scenery's ink kept in the byte
    store(0x8051, 0x4101, 0xFF, 0xDB)                                  # mask: ink cleared, then the figure
    t.on_frame(1)
    store(0x8011, 0x4000, 0x24, 0x18)                                  # taken off: no draw
    t.on_frame(2)
    see = counts(t, type('I', (), {'count': 0, 'slots': {}})(), 2, 1, True)['see']
    if see.get('32786') != {'kind': 'xor', 'draws': 2, 'inverts': 1, 'keeps': 0, 'clears': 0, 'painted': 1, 'taken': 1, 'inks': {'69': 1}, 'in_play': 0} or \
            (see.get('32834') or {}).get('keeps') != 1 or see['32834']['clears'] or see['32834']['kind'] != 'orand' or \
            (see.get('32850') or {}).get('clears') != 1 or see['32850']['draws']:
        bad.append('surveypred: see counts %s' % see)
    for i in range(60):                                                # the counts, read by the detector: XOR over scenery
        store(0x8011, 0x4200 + i, 0x18, 0x24)
    from . import seethrough
    got = seethrough.from_survey(counts(t, type('I', (), {'count': 0, 'slots': {}})(), 2, 1, True))
    if [(f.word, [k for k, _ in f.kinds]) for f in got] != [('candidate', ['xor'])]:
        bad.append('surveypred: see counts not read as an XOR candidate: %s' % [f.text() for f in got])
    if play_runs({1: list(range(0, 60)) + list(range(700, 3000, 2)) + list(range(4000, 5000)), 2: list(range(0, 640))}) != [(700, 2998), (4000, 4999)] \
            or play_runs({1: [5, 9]}) or play_runs({}):
        bad.append('surveypred: play_runs wrong')
    bad += ['seethrough: ' + x for x in seethrough.selfcheck()]
    return bad
