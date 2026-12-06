"""The technique predicates a replay measures (docs/techniques/predicates.json, evaluation "auto").

One tracker rides along the survey's pass (or kb's maintainer backfill, `python -m nexclash.kb predicates`);
`measure(counts)` turns its counts into statements:
    {"predicate", "value": true | false | "unknown", "source": "survey", "scope", "basis": {the counts}}
Conservative (STANDARD 5): a value is stated only when the counts prove it over the scope; otherwise
"unknown" with the counts, for the agent's probe.
  exec.game_reads_r                false: no ED 5F (LD A,R) byte pair in RAM at the start and end of every
                                   replayed episode, and none executed. Anything else: unknown (that R is
                                   read is not that play depends on it: true stays manual).
  mem.hook_page_slot_free          true: a slot 2-5 the interrupt handler never read, wrote or ran, over
                                   every recording replayed whole; false: the handler touched all of 2-5.
  render.paints_figure_attributes  false: no attribute byte (0x5800-0x5AFF, bank 7 too) written in the
                                   recordings; true stays manual (which writer is a figure plotter).
Game-independent; no game's dependency (docs/records): changing it re-verifies nothing.
"""
import collections

MEASURED = ('exec.game_reads_r', 'mem.hook_page_slot_free', 'render.paints_figure_attributes')
SLOTS = (2, 3, 4, 5)        # where a hook may map its own page with interrupts on (isrinfo.report)
LDAR = b'\xed\x5f'


def ram_of(mem):
    """All RAM of a simulator memory (128K: the 8 banks; 48K: 0x4000-0xFFFF) as bytes."""
    banks = getattr(mem, 'banks', None)
    if banks is not None and len(banks) == 8:
        return b''.join(bytes(b) for b in banks)
    return bytes(mem[0x4000:0x10000])


class Tracker:
    """simrun hooks: LD A,R in RAM per episode (start and end) and executed; attribute writes."""

    def __init__(self):
        self.sim, self.episodes, self.ram_ldar = None, 0, []
        self.ldar_run = collections.Counter()           # pc -> LD A,R executions
        self.attr = 0

    def on_sim(self, sim):
        self.finish()
        self.sim, self.episodes = sim, self.episodes + 1
        self.ram_ldar.append(ram_of(sim.memory).count(LDAR))

    def finish(self):
        """Count the ending RAM of the current episode (call once after the run)."""
        if self.sim is not None:
            self.ram_ldar.append(ram_of(self.sim.memory).count(LDAR))
            self.sim = None

    def before(self, pc):
        m = self.sim.memory
        if m[pc] == 0xED and m[(pc + 1) & 0xFFFF] == 0x5F:
            self.ldar_run[pc] += 1

    def on_write(self, a, v, pc, mem):
        if 0x5800 <= a < 0x5B00 or 0xD800 <= a < 0xDB00 and getattr(mem, 'o7ffd', 0) & 7 == 7:
            self.attr += 1


def counts(tr, isr, frames, recordings, whole):
    """-> the survey.json `measured` block: tr a finished Tracker, isr an isrinfo.IsrTracker."""
    return {'frames': frames, 'recordings': recordings, 'whole': bool(whole), 'episodes': tr.episodes,
            'ld_a_r_in_ram': tr.ram_ldar, 'ld_a_r_run': {str(k): v for k, v in sorted(tr.ldar_run.items())},
            'interrupts_accepted': isr.count, 'isr_slots': {str(k): ''.join(sorted(v)) for k, v in sorted(isr.slots.items())},
            'attr_writes': tr.attr}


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
        {'ld_a_r_in_ram_per_episode_start_end': ram, 'ld_a_r_executed': sum(run.values()),
         'ld_a_r_pcs': sorted(int(k) for k in run)[:8]})
    used = sorted(int(k) for k in m.get('isr_slots', {}))
    free = [s for s in SLOTS if s not in used]
    say('mem.hook_page_slot_free', True if free and rec and m.get('whole') else False if not free else 'unknown',
        {'interrupts_accepted': m.get('interrupts_accepted'), 'isr_slots_touched': used, 'free_of_2_to_5': free})
    say('render.paints_figure_attributes', False if rec and m.get('attr_writes') == 0 else 'unknown',
        {'attribute_writes': m.get('attr_writes')})
    return out


def selfcheck():
    """Made-up counts -> FAIL strings (selftest --tools, knowledge.py check)."""
    bad = []
    base = dict(frames=100, recordings=1, whole=True, ld_a_r_in_ram=[0, 0], ld_a_r_run={}, interrupts_accepted=0,
                isr_slots={}, attr_writes=0)
    v = lambda m: {x['predicate']: x['value'] for x in measure(m)}
    if v(base) != {'exec.game_reads_r': False, 'mem.hook_page_slot_free': True, 'render.paints_figure_attributes': False}:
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
    t = Tracker()
    t.sim = type('S', (), {'memory': [0] * 0x8000 + [0xED, 0x5F] + [0] * 0x7FFE})()
    t.before(0x8000)
    t.before(0x8001)
    t.on_write(0x5800, 1, 0x8000, None)
    t.on_write(0xD800, 1, 0x8000, None)
    t.finish()
    if dict(t.ldar_run) != {0x8000: 1} or t.attr != 1 or t.ram_ldar != [1]:
        bad.append('surveypred: tracker %s %d %s' % (dict(t.ldar_run), t.attr, t.ram_ldar))
    return bad
