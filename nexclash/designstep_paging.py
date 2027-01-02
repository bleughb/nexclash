"""Design check step "paging": no write of the ORIGINAL to port 0x7FFD takes a page of the build away while it is mapped.

On the Next every unlocked write to 0x7FFD puts the ROM back into MMU slots 0 and 1 and the program's bank into 6 and 7 (slots 2 to 5
keep what they hold). A hook whose page stood there goes on in the ROM or in another bank.

What the design says ("pages", a list; an empty one: the build maps no page):
    {"slot": 1, "mapped": "always"}                          the page stays mapped while the game runs
    {"slot": 1, "mapped": "hook", "interrupts": "off"}       only inside a hook; "off": the hook keeps interrupts off while it is mapped
    {"slot": 1, "alt_rom": 1}                                in the alternate ROM image, no page: safe while each write selects this image
and "writes_7ffd" {"0x9000": "what the build does there"} for each write that could hurt: how the page comes back. "hooks": [addresses]
names the hooks that use a page (else all of them). A range of "free", "tail" or "rom_free" in slot 0, 1, 6 or 7 with no entry in "pages" for its slot
counts as mapped always; without "pages", a game that writes the port in the recording is a FAULT: nothing says where the hooks live.

Seen in the replay: the place, the value and the moment of each write (in the interrupt or in the pass), and whether interrupts are on
where a hook begins. A page mapped inside a hook is hurt by a write in the interrupt only: what a hook runs of the game's own code is
the build's, and is not seen here. Nor is a write the recording never reached.
"""
import collections

from . import designsim as sim
from .designfile import num, spans

RESET = (0, 1, 6, 7)                                     # the slots an unlocked write sets
WORDS = 4                                                # words an answer has at least


class Watch:
    """What a walk tells of its interrupts, without marks: the frames open now, by the stack place their return stands at."""

    def __init__(self):
        self.open = []

    def step(self, m):
        return None

    def settle(self, block):
        pass

    def interrupt(self, m, pc):
        sp = m.reg('sp')
        self.open = [q for q in self.open if q[0] > sp]              # one that was left by another way stands no longer
        self.open.append((sp, m.peekw(sp)))
        sim.stop_at(self.open[-1][1])

    def back(self, m, pc):
        """The machine stands at pc: has an interrupt returned?"""
        while self.open and self.open[-1][1] == pc and m.reg('sp') >= self.open[-1][0] + 2:
            self.open.pop()


def scan(rec, hooks):
    """-> ({(place, in the interrupt): [times, first frame, {values}]}, {hook: [times reached, with interrupts on]}, why it broke off)"""
    watch, writes, seen = Watch(), {}, {int(h): [0, 0] for h in hooks}
    was, now = sim.M.write_port, [0]

    def write_port(m, registers, port, value, offset=0):
        if m.is128 and port & 0x8002 == 0 and not m.out7ffd & 32:
            e = writes.setdefault((m.reg('pc'), bool(watch.open)), [0, now[0], set()])
            e[0] += 1
            e[2].add(value)
        was(m, registers, port, value, offset)

    def hit(n, m):
        pc = m.reg('pc')
        now[0] = n
        watch.back(m, pc)
        if pc in seen:
            seen[pc][0] += 1
            seen[pc][1] += bool(m.R[sim.IFF])
    sim.M.write_port = write_port
    try:
        _, _, e = sim.walk(rec, sorted(hooks), hit, c=watch, each=lambda n, m: now.__setitem__(0, n))
    finally:
        sim.M.write_port = was
    return writes, seen, e


def planned(conf):
    """-> ([(slot, mapped 'always' / 'hook', interrupts off, alt ROM image or None, hooks, words)], True when the design has "pages")"""
    data, out = conf.data, []
    for q in data.get('pages', ()):
        mapped, image = q.get('mapped', 'always'), q.get('alt_rom')
        if 'slot' not in q:
            raise ValueError('"pages" entry %s has no "slot": the MMU slot, 0 to 7 (with "alt_rom" too: 0 or 1)' % (q,))
        slot = int(q['slot'])
        if slot not in range(8) or mapped not in ('always', 'hook') or image not in (None, 0, 1):
            raise ValueError('"pages" %s: slot 0 to 7, mapped "always" or "hook", alt_rom 0 or 1' % (q,))
        out.append((slot, mapped, q.get('interrupts') == 'off', image, {int(num(a)) for a in q.get('hooks', conf.HOOKS)}, 'slot %d' % slot))
    told = {p[0] for p in out}
    for g in conf.FREE + conf.ROMFREE + ([conf.TAIL] if conf.TAIL else []):
        lo, hi, _ = spans(g)
        for slot in range(lo >> 13, (hi >> 13) + 1):
            if slot in RESET[:2] and slot not in told:
                told.add(slot)
                out.append((slot, 'always', False, None, set(map(int, conf.HOOKS)), '%s in slot %d, which "pages" does not name' % (g, slot)))
    return out, 'pages' in data


def hurt(pages, writes, seen):
    """-> {place of a write: [what it takes away]}"""
    out = collections.defaultdict(list)
    for slot, mapped, off, image, hooks, words in pages:
        if slot not in RESET:
            continue
        open_hooks = sorted(h for h in hooks if seen.get(h, (0, 0))[1])
        for (pc, inside), (_, _, values) in sorted(writes.items()):
            if image is not None:
                if slot < 2 and all(v >> 4 & 1 == image for v in values):
                    continue
                text = words + ': a value selects the other ROM image'
            elif mapped == 'always':
                text = words + ', mapped always'
            elif inside and open_hooks and not off:
                text = '%s, mapped in the hooks: interrupts are on at %s' % (words, ' '.join('0x%04X' % h for h in open_hooks[:6]))
            else:
                continue
            if text not in out[pc]:
                out[pc].append(text)
    return {k: v for k, v in out.items() if v}


def answered(said, pc):
    return len(str(said.get(pc, '')).split()) >= WORDS


def run(d, plant):
    if not d.recs:
        return d.say(None, 'paging', 'no recording')
    if not any(sim.openstart(r).is128 for r in d.recs):
        return d.say(True, 'paging', 'a 48K program: the build locks the port')
    writes, seen = {}, {}
    for r in d.recs:
        w, s, e = scan(r, d.conf.HOOKS)
        if e:
            return d.say(None, 'paging', 'the replay broke off: %s' % e)
        for k, (n, first, values) in w.items():
            q = writes.setdefault(k, [0, first, set()])
            q[0] += n
            q[2] |= values
        for k, (n, on) in s.items():
            q = seen.setdefault(k, [0, 0])
            q[0] += n
            q[1] += on
    try:
        pages, told = planned(d.conf)
    except ValueError as e:
        return d.say(False, 'paging', str(e))
    said = {int(num(a)): v for a, v in d.conf.data.get('writes_7ffd', {}).items()}
    if plant:                                            # a page that is always mapped where every write reaches, and no answer
        if not writes:
            return d.say(None, 'paging', 'the recording writes no 0x7FFD: nothing to plant with')
        got = len(hurt([(1, 'always', False, None, set(), 'slot 1')], writes, seen)) == len({pc for pc, _ in writes})
        return d.say(got, 'paging', 'planted fault %s: a page always in slot 1 -> %s' % ('CAUGHT' if got else 'MISSED', 'reported' if got else 'not reported'))
    for (pc, inside), (n, first, values) in sorted(writes.items()):
        d.detail('paging', d.hx(pc), 'in the interrupt' if inside else 'in the pass', '%d times, first at frame %d, values' % (n, first),
                 ' '.join('%02X' % v for v in sorted(values)))
    for h, (n, on) in sorted(seen.items()):
        d.detail('paging', 'hook', d.hx(h), 'reached %d times, %d with interrupts on' % (n, on))
    where = '%d writes to 0x7FFD at %d places (%s)' % (sum(e[0] for e in writes.values()), len({pc for pc, _ in writes}), ', '.join(
        '%s %s x%d' % (d.hx(pc), 'interrupt' if inside else 'pass', e[0]) for (pc, inside), e in sorted(writes.items(), key=lambda q: -q[1][0])[:6]))
    if not writes:
        return d.say(True, 'paging', 'the recording never writes 0x7FFD')
    if not told and d.conf.HOOKS and not hurt(pages, writes, seen):
        return d.say(False, 'paging', '%s, and the design has no "pages": in which MMU slot does the hook code live, and is it mapped always or in the hooks only?' % where)
    bad = {pc: v for pc, v in hurt(pages, writes, seen).items() if not answered(said, pc)}
    if bad:
        return d.say(False, 'paging', '%s; %d take a page of the build away and "writes_7ffd" has no answer: %s' % (
            where, len(bad), '; '.join('%s (%s)' % (d.hx(pc), ' / '.join(v)) for pc, v in sorted(bad.items())[:6])))
    unseen = sorted(h for p in pages if p[1] == 'hook' and not p[2] and p[0] in RESET for h in p[4] if not seen.get(h, (0, 0))[0])
    if unseen:
        return d.say(None, 'paging', '%s; hooks the recording never reached, so nobody saw whether interrupts are on there: %s' % (
            where, ' '.join(d.hx(h) for h in unseen[:8])))
    return d.say(True, 'paging', where + '; none takes a page of the build away unanswered')
