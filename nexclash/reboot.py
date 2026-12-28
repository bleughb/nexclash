"""The reboot trap: a run that reaches address 0 with a ROM there has restarted the machine. A crash runs off into a reboot more often than
it stops, and a check that only counts passes sees a game that went quiet. Says which instruction did it and how the game came there.
Used by the pace report (nexclash/pacerun.py) and `nexclash.py beam` (nexclash/beamlog.py)."""
import collections

WAY = 12                      # jumps kept


class Reboot:
    """step() before each instruction (a caller in a hurry: only when the PC did not simply go on, and .last = pc else); .last = None when
    something other than the game moved the PC (an interrupt). found: the first arrival at 0 as text lines, or None; count: them all."""

    def __init__(self):
        self.last, self.way, self.found, self.count = None, collections.deque(maxlen=WAY), None, 0

    def step(self, pc, sp, peek, frame, paging=None):
        last, self.last = self.last, pc
        if last is None or 0 < pc - last <= 4:
            return
        if not self.way or self.way[-1] != (last, pc):
            self.way.append((last, pc))
        if pc:
            return
        self.count += 1
        if self.found is None:
            from .simrun import disasm
            code = [0] * 65536
            for i in range(8):
                code[last + i & 0xFFFF] = peek(last + i & 0xFFFF)
            words = [peek(sp + i & 0xFFFF) | peek(sp + i + 1 & 0xFFFF) << 8 for i in range(-2, 12, 2)]
            self.found = ['REBOOT    : address 0 reached in frame %d from 0x%04X  %s' % (frame, last, disasm(code, last)[0]),
                          '  way in  : ' + ' '.join('%04X>%04X' % w for w in self.way),
                          '  stack   : SP 0x%04X, below it %04X, then %s%s' % (
                              sp, words[0], ' '.join('%04X' % w for w in words[1:]), '' if paging is None else '; 7FFD %02X' % paging)]

    def lines(self):
        return [] if self.found is None else self.found + (['  again   : %d times in all' % self.count] if self.count > 1 else [])


def selfcheck():
    """-> list of faults"""
    mem, bad = {0x8000: 0xC9}, []
    peek = lambda a: mem.get(a, 0)                              # noqa: E731
    t = Reboot()
    for pc in (0x7FFE, 0x7FFF, 0x8000):
        t.step(pc, 0x9000, peek, 3)
    if t.found:
        bad.append('reboot: straight code trapped')
    t.last = None
    t.step(0, 0x9000, peek, 3)
    if t.found:
        bad.append('reboot: a PC moved by something else trapped')
    t.step(0x8000, 0x9000, peek, 3)
    t.step(0, 0x9002, peek, 4, 0x10)
    if not t.found or 'frame 4 from 0x8000  RET' not in t.found[0] or '7FFD 10' not in t.found[2] or t.count != 1:
        bad.append('reboot: a RET to 0: %r' % t.found)
    return bad
