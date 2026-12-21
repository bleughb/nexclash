"""DMA packet lint: decode every zxnDMA packet a hook build sends and flag faults (docs/DDMA.md "Packet lint").

    python tools/dmalint.py [--game G ...] [--md FILE]     every profile's hook build (tools/dmalint.py runs the assembler)
    python -m nexclash.dmalint --selfcheck                 each check FAILS its planted fault, PASSES the clean packet

Input is the assembler's own output, never the asm text: the listing (address and bytes of each line; its source column
only says whether a line is code or data) and the symbol file. A packet is found where it is SENT: an OTIR / OUTI run
with C = 0x6B (zxnDMA) or 0x0B (Z80 DMA mode), HL and B from the instructions before it (or before each CALL of the
sending routine), or a chain of OUT (0x6B),A / OUT (C),r. Bytes some instruction of the build stores into (a patched
field) are unknown. A packet the build's bytes do not hold (built or copied at run time), or a length or address taken
from a register, is listed as runtime, not linted, with the reason. The register grammar is the zxnDMA guide's (WR0-WR6,
the 3.03.00 extended commands); nexclash/dma.py, the functional model, runs each packet in its subset as a cross-check.

Checks (each has a planted fault in selfcheck()):
  length     non-zero; source and destination fit (no 64K wrap; no run from a data buffer into code or out of the build's
             bytes); OTIR length cutting a packet; bytes after the last enable.
  overwrite  the destination covers the packet itself or the build's live code.
  ports      direction and port kinds agree: no read from a write-only port, no I/O port number used as a memory address,
             no transfer into the DMA's own port.
  sequence   the WR grammar: follow bytes complete, LOAD ($CF) between the last address write and ENABLE ($87), the WR4
             interrupt-byte hang, auto restart, extended commands on port 0x0B or without core gating.
  mode       a bus-holding (continuous, byte, or burst without prescaler) job longer than a scanline: advisory (it can hide
             the frame interrupt).
  addrmode   I/O ports fixed, memory destinations not fixed, overlapping copies in the direction that smears.
  audio      a transfer to a DAC port has a prescaler, burst mode and a sample rate in range; a prescaler on a memory copy.
Levels: HARD = proven corruption (the destination covers the packet, or a data buffer is overrun into code or past
64K): a runner/tool failure. FAULT = a real fault, reported. ADVISORY = worth a look. Development only: no game imports it.
"""
import re
import sys
from types import SimpleNamespace

DMA_PORTS = {0x6B: 'zxnDMA', 0x0B: 'Z80 DMA mode'}
# Next I/O ports a DMA transfer may write (low byte decoded unless noted). Hardware facts, no game rule.
WRITE_ONLY = {0x5B: 'sprite pattern', 0x57: 'sprite attribute'}
AUDIO = {0x0F: 'DAC', 0x1F: 'DAC', 0x3F: 'DAC', 0x4F: 'DAC', 0x5F: 'DAC', 0xB3: 'DAC', 0xDF: 'SpecDrum DAC',
         0xF1: 'DAC', 0xF3: 'DAC', 0xF9: 'DAC', 0xFB: 'DAC'}
KNOWN_OUT = {**WRITE_ONLY, **AUDIO}
KNOWN_OUT.update({0xFE: 'ULA', 0x3B: 'Next register / sprite / Layer 2 port (16-bit)', 0xFD: 'AY / paging (16-bit)'})
LEVELS = ('HARD', 'FAULT', 'ADVISORY')
CHECKS = ('length', 'overwrite', 'ports', 'sequence', 'mode', 'addrmode', 'audio')
T_LINE, T_FRAME = 224, 69888          # 3.5 MHz T-states a scanline / a 48K frame (the worst case: the slowest CPU)
RATE_MIN, RATE_MAX = 3900, 48000      # plausible sample rates (bytes a second) for a DAC transfer
EXT = {0xD7: ('ahi', 1), 0xDB: ('bhi', 1), 0xDF: ('flags', 1), 0xE3: ('width', 2), 0xE7: ('rows', 2),
       0xEB: ('astride', 2), 0xEF: ('bstride', 2), 0xF3: ('transparent', 1), 0xF7: ('fill', 1)}
WR6 = {0xC3: 'reset', 0xC7: 'reset A timing', 0xCB: 'reset B timing', 0xCF: 'load', 0xD3: 'continue', 0x87: 'enable',
       0x83: 'disable', 0x8B: 'reinit status', 0xA7: 'read sequence', 0xBB: 'read mask', 0xBF: 'read status',
       0xA3: 'no-op (ints)', 0xAB: 'no-op (ints)', 0xAF: 'no-op (ints)', 0xB3: 'no-op (ready)', 0xB7: 'no-op (reti)',
       0xFB: 'ignored ($FB)'}
INHERIT = 'inherited'


def finding(level, check, text):
    return SimpleNamespace(level=level, check=check, text=text)


# --- decoder -----------------------------------------------------------------------------------------------------
class State:
    """The DMA's write registers as one packet leaves them. INHERIT = not set by this packet; None = unknown byte."""
    FIELDS = ('dir', 'a', 'length', 'a_io', 'a_mode', 'a_cyc', 'b_io', 'b_mode', 'b_cyc', 'prescaler', 'mode', 'b',
              'restart', 'flags', 'ahi', 'bhi', 'width', 'rows', 'astride', 'bstride', 'fill', 'transparent')

    def __init__(self):
        for f in self.FIELDS:
            setattr(self, f, INHERIT)

    def reset(self):              # zxnDMA guide 2.6: what $C3 clears
        self.a_cyc = self.b_cyc = 3
        self.prescaler = self.restart = 0
        self.flags = self.ahi = self.bhi = self.width = self.rows = self.astride = self.bstride = 0
        self.fill = self.transparent = 0

    def snap(self):
        return SimpleNamespace(**{f: getattr(self, f) for f in self.FIELDS})


def _word(lo, hi, old):
    """A 16-bit field from optional low/high follow bytes (absent = keep old's byte; None = unknown)."""
    res = 0
    for byte, shift in ((lo, 0), (hi, 8)):
        if byte == 'keep':
            if old in (None, INHERIT):
                return old
            res |= old & 255 << shift
        elif byte is None:
            return None
        else:
            res |= byte << shift
    return res


def _mode(mm):
    return {0: 'up', 1: 'up', 2: 'fixed', 3: 'fixed'}.get(mm) if mm else 'down'


def decode(values, port=0x6B):
    """values: the bytes sent, in order (int, or None for a byte only known at run time).
    -> SimpleNamespace(ops, transfers, problems, state, complete). ops: (offset, group, text); transfers: one State
    snapshot per ENABLE with .loaded / .at; problems: findings of the 'sequence' check."""
    st, ops, transfers, probs = State(), [], [], []
    dirty, loaded, cont, i, n = False, False, False, 0, len(values)
    last_enable, after_enable, programs = None, [], False

    def take(k):
        nonlocal i
        if i + k > n:
            probs.append(finding('FAULT', 'sequence', 'packet ends inside a register write: %d follow byte(s) missing at '
                                 'offset %d (the length sent cuts the packet; the DMA takes the next bytes written)'
                                 % (i + k - n, i)))
            i = n
            return None
        out = values[i:i + k]
        i += k
        return out

    while i < n:
        at, v = i, values[i]
        i += 1
        if v is None:
            ops.append((at, '?', 'base byte known only at run time: rest of packet not decoded'))
            probs.append(finding('ADVISORY', 'sequence', 'base byte at offset %d is set at run time: not decoded past it' % at))
            break
        group = None
        if not v & 0x80:
            if v & 3:
                group = 'WR0'
                fb = [b for b, bit in ((0, 3), (1, 4), (2, 5), (3, 6)) if v >> bit & 1]
                got = take(len(fb))
                if got is None:
                    break
                vals = dict(zip(fb, got))
                st.dir = v >> 2 & 1
                if 0 in vals or 1 in vals:
                    st.a = _word(vals.get(0, 'keep'), vals.get(1, 'keep'), st.a)
                    dirty = True
                if 2 in vals or 3 in vals:
                    st.length = _word(vals.get(2, 'keep'), vals.get(3, 'keep'), st.length)
                    dirty = True
            else:
                group = 'WR1' if v & 7 == 4 else 'WR2' if v & 7 == 0 else None
                if group is None:
                    ops.append((at, '?', 'byte %02X matches no register group: ignored' % v))
                    probs.append(finding('ADVISORY', 'sequence', 'byte %02X at offset %d matches no register group' % (v, at)))
                    continue
                port_ = 'a' if group == 'WR1' else 'b'
                setattr(st, port_ + '_io', v >> 3 & 1)
                setattr(st, port_ + '_mode', _mode(v >> 4 & 3))
                if v & 0x40:
                    t = take(1)
                    if t is None:
                        break
                    t = t[0]
                    if t is None:
                        probs.append(finding('ADVISORY', 'sequence', 'timing byte at offset %d is set at run time: not '
                                             'decoded past it' % (i - 1)))
                        break
                    else:
                        setattr(st, port_ + '_cyc', {0: 4, 1: 3, 2: 2, 3: 4}[t & 3])
                        if t & 0x20:
                            p = take(1)
                            if p is None:
                                break
                            if group == 'WR2':
                                st.prescaler = p[0]
        elif v & 3 == 0:
            group = 'WR3'
            got = take((v >> 3 & 1) + (v >> 4 & 1))
            if got is None:
                break
            if v & 0x40:
                last_enable = _enable(st, transfers, dirty, loaded, cont, at, probs)
                after_enable = []
        elif v & 3 == 1:
            group = 'WR4'
            if v & 0x10 and not v & 0x0C:
                probs.append(finding('FAULT', 'sequence', 'WR4 %02X at offset %d: bit 4 (interrupt byte) without a Port B '
                                     'address hangs the register decoder until a reset (zxnDMA guide, WR4)' % (v, at)))
            st.mode = {0: 'byte', 1: 'continuous', 2: 'burst', 3: 'do-not-program'}[v >> 5 & 3]
            fb = [b for b, bit in ((0, 2), (1, 3)) if v >> bit & 1]
            got = take(len(fb))
            if got is None:
                break
            if fb:
                vals = dict(zip(fb, got))
                st.b = _word(vals.get(0, 'keep'), vals.get(1, 'keep'), st.b)
                dirty = True
        elif v & 0xC7 == 0x82:
            group = 'WR5'
            st.restart = v >> 5 & 1
        elif v & 3 == 3:
            group = 'WR6'
            if v in EXT:
                name, k = EXT[v]
                if port == 0x0B:
                    probs.append(finding('FAULT', 'sequence', 'extended command %02X at offset %d on port 0x0B: ignored there, '
                                         'its follow bytes are read as register writes' % (v, at)))
                if v == 0xDF:
                    got = take(1)
                    if got is None:
                        break
                    st.flags = got[0]
                    if got[0] is not None and got[0] & 0x10:
                        if take(3) is None:
                            break
                        st.b = None                     # Layer 2 X,Y: the Port B address comes from nextregs
                        dirty = True
                else:
                    got = take(k)
                    if got is None:
                        break
                    setattr(st, name, got[0] if k == 1 else _word(got[0], got[1], None))
                    if v in (0xD7, 0xDB):
                        dirty = True
            elif v == 0xC3:
                st.reset()
            elif v == 0xCF:
                loaded, dirty, cont = True, False, False
            elif v == 0xD3:
                cont, dirty = True, False
            elif v == 0x87:
                last_enable = _enable(st, transfers, dirty, loaded, cont, at, probs)
                after_enable = []
                ops.append((at, group, '%02X %s' % (v, WR6[v])))
                continue
            elif v == 0xBB:
                if take(1) is None:
                    break
            elif v not in WR6:
                probs.append(finding('ADVISORY', 'sequence', 'command %02X at offset %d is not a zxnDMA command: ignored' % (v, at)))
        else:
            group = '?'
            probs.append(finding('ADVISORY', 'sequence', 'byte %02X at offset %d (bit 7 set, bits 1:0 = 10, not WR5) is ignored'
                                 % (v, at)))
        ops.append((at, group, '%02X' % v))
        if group in ('WR0', 'WR1', 'WR2', 'WR4', 'WR5') or v == 0xCF:
            programs = True
            if last_enable is not None:
                after_enable.append(at)
    if after_enable:
        probs.append(finding('ADVISORY', 'sequence', 'register writes after the last enable (offset %s) start nothing: the '
                             'length sent may be too long, or a later packet enables them' % after_enable[0]))
    if not transfers and programs:
        probs.append(finding('ADVISORY', 'sequence', 'no enable in this packet: it only programs (a later packet starts it)'))
    return SimpleNamespace(ops=ops, transfers=transfers, problems=probs, state=st)


def _enable(st, transfers, dirty, loaded, cont, at, probs):
    if dirty:
        probs.append(finding('FAULT', 'sequence', 'enable at offset %d after an address or length write with no LOAD ($CF) '
                             'after it: the DMA runs from the last transfer\'s addresses (zxnDMA guide note 4)' % at))
    x = st.snap()
    x.at, x.loaded, x.cont = at, loaded and not dirty, cont
    transfers.append(x)
    return at


# --- one transfer: what it moves -------------------------------------------------------------------------------
def count(x, port):
    """Bytes the transfer visits, or None when unknown / inherited."""
    if x.flags not in (INHERIT, None) and x.flags & 2:
        if x.width in (INHERIT, None) or x.rows in (INHERIT, None):
            return None
        return max(1, x.width) * max(1, x.rows)
    if x.length in (INHERIT, None):
        return None
    if port == 0x0B:
        return x.length + 1
    return max(1, x.length)


def ends(x):
    """-> (src, dst) as dicts: port, addr, io, mode."""
    a = dict(port='A', addr=x.a, io=x.a_io, mode=x.a_mode)
    b = dict(port='B', addr=x.b, io=x.b_io, mode=x.b_mode)
    if x.dir in (INHERIT, None):
        return None, None
    return (a, b) if x.dir == 1 else (b, a)


def _known(*v):
    return all(e not in (INHERIT, None) for e in v)


def span(addr, mode, n):
    """Lowest and highest address a memory port touches over n bytes, and whether it wraps 64K."""
    if mode == 'up':
        return addr, addr + n - 1, addr + n - 1 > 0xFFFF
    if mode == 'down':
        return addr - n + 1, addr, addr - n + 1 < 0
    return addr, addr, False


def check_transfer(x, port, ctx=None):
    """All checks on one ENABLEd transfer. ctx (optional): the build's memory picture (Image.context())."""
    out = []
    n = count(x, port)
    src, dst = ends(x)
    flags = 0 if x.flags in (INHERIT, None) else x.flags
    physical, fill, xy = flags & 1, flags & 8, flags & 0x10
    if src is None:
        return out
    # length
    if x.length == 0 and not flags & 2:
        out.append(finding('FAULT', 'length', 'block length 0: moves 1 byte, not 0 or 65536 (zxnDMA guide note 6)'))
    if port == 0x0B and x.length not in (INHERIT, None):
        out.append(finding('ADVISORY', 'length', 'port 0x0B (Z80 DMA mode) moves length + 1 = %d bytes' % (x.length + 1)))
    if n is not None and not physical:
        for end, what in ((dst, 'destination'), (src, 'source')):
            if end['io'] == 0 and _known(end['addr'], end['mode']) and not (end is src and fill):
                lo, hi, wrap = span(end['addr'], end['mode'], n)
                if wrap:
                    out.append(finding('HARD' if end is dst else 'FAULT', 'length',
                                       '%s %04X %s, %d bytes, wraps past 64K (%s)' % (
                                           what, end['addr'], end['mode'], n, 'writes the other end of memory' if end is dst
                                           else 'reads the other end of memory')))
                elif ctx is not None:
                    out += ctx.fits(end['addr'], lo, hi, what, end is dst)
    # overwrite
    if ctx is not None and n is not None and not physical and dst['io'] == 0 and _known(dst['addr'], dst['mode']):
        lo, hi, _ = span(dst['addr'], dst['mode'], n)
        out += ctx.overwrite(lo, hi)
    # ports
    for end in (src, dst):
        if end['io'] == 1 and _known(end['addr']) and end['addr'] & 255 in DMA_PORTS:
            out.append(finding('FAULT', 'ports', 'port %s is the DMA\'s own port %04X: the transfer programs the DMA'
                               % (end['port'], end['addr'])))
    if src['io'] == 1 and _known(src['addr']) and src['addr'] & 255 in WRITE_ONLY:
        out.append(finding('FAULT', 'ports', 'source is the write-only %s port %04X' % (WRITE_ONLY[src['addr'] & 255], src['addr'])))
    if dst['io'] == 1 and _known(dst['addr']) and dst['addr'] & 255 not in KNOWN_OUT:
        out.append(finding('ADVISORY', 'ports', 'destination I/O port %04X is not a known DMA target' % dst['addr']))
    for end in (src, dst):
        if end['io'] == 0 and _known(end['addr']) and end['addr'] < 0x100 and end['addr'] in KNOWN_OUT and not physical:
            out.append(finding('FAULT', 'ports', 'port %s is memory at %04X, the number of the %s port: I/O meant? (WR%s bit 3)'
                               % (end['port'], end['addr'], KNOWN_OUT[end['addr']], '1' if end['port'] == 'A' else '2')))
    if src['io'] == 1 and dst['io'] == 1:
        out.append(finding('ADVISORY', 'ports', 'both ports are I/O'))
    # sequence (per transfer): auto restart, extended commands
    if x.restart == 1:
        bus = x.mode in ('continuous', 'byte') or not x.prescaler
        out.append(finding('FAULT' if bus else 'ADVISORY', 'sequence',
                           'auto restart ($B2): the transfer repeats for ever%s' % (
                               ' and holds the bus: the CPU never runs again' if bus else ' (a looped sample: stop it with $83)')))
    if flags and port == 0x6B:
        out.append(finding('ADVISORY', 'sequence', 'zxnDDMA mode flags %02X need core 3.03.00: gate by core with a fallback '
                           '(lesson ddma-core-version-gating)' % flags))
    # mode
    cyc = (x.a_cyc if isinstance(x.a_cyc, int) else 3) + (x.b_cyc if isinstance(x.b_cyc, int) else 3)
    pre = x.prescaler if isinstance(x.prescaler, int) else 0
    if n is not None:
        t = n * max(cyc, 4 * pre)
        holds = x.mode in ('continuous', 'byte') or x.mode == 'burst' and not pre
        if holds and t >= T_LINE:
            level = 'FAULT' if pre and t > T_FRAME else 'ADVISORY'
            out.append(finding(level, 'mode', '%s job of %d bytes holds the bus about %d T at 3.5 MHz (%.1f lines; /8 at 28 MHz):'
                               ' it can hide the frame interrupt (lesson dma-copy-loses-interrupt)'
                               % (x.mode if x.mode != INHERIT else 'inherited-mode', n, t, t / T_LINE)))
    if x.mode == 'do-not-program':
        out.append(finding('ADVISORY', 'mode', 'WR4 mode bits 11: not a zxnDMA mode'))
    # addrmode
    for end in (src, dst):
        if end['io'] == 1 and end['mode'] in ('up', 'down'):
            out.append(finding('FAULT', 'addrmode', 'I/O port %s counts %s: each byte goes to another port (set it fixed)'
                               % (end['port'], end['mode'])))
    if dst['io'] == 0 and dst['mode'] == 'fixed' and (n or 0) > 1 and not xy:
        out.append(finding('ADVISORY', 'addrmode', 'memory destination is fixed: %d bytes land on one address' % n))
    if src['io'] == 0 and dst['io'] == 0 and not fill and n is not None and n > 1 and not physical \
            and _known(src['addr'], dst['addr'], src['mode'], dst['mode']):
        s, d, m = src['addr'], dst['addr'], src['mode']
        if m == dst['mode'] == 'up' and s < d <= s + n - 1:
            out.append(finding('FAULT', 'addrmode', 'overlapping forward copy %04X -> %04X, %d bytes: the destination is read '
                               'after it is written (smears; lesson overlapping-dma-shift)' % (s, d, n)))
        elif m == dst['mode'] == 'down' and s - n + 1 <= d < s:
            out.append(finding('FAULT', 'addrmode', 'overlapping backward copy %04X -> %04X, %d bytes: smears' % (s, d, n)))
        elif {m, dst['mode']} == {'up', 'down'}:
            out.append(finding('ADVISORY', 'addrmode', 'source counts %s, destination %s: the bytes are reversed' % (m, dst['mode'])))
    # audio
    audio = dst['io'] == 1 and _known(dst['addr']) and dst['addr'] & 255 in AUDIO
    if audio:
        if not pre:
            out.append(finding('FAULT', 'audio', 'transfer to the %s port %04X has no prescaler: the sample plays at full DMA '
                               'speed' % (AUDIO[dst['addr'] & 255], dst['addr'])))
        else:
            rate = 875000 // pre
            if not RATE_MIN <= rate <= RATE_MAX:
                out.append(finding('ADVISORY', 'audio', 'prescaler %d = %d bytes a second: outside %d-%d' % (pre, rate, RATE_MIN, RATE_MAX)))
            if x.mode != 'burst':
                out.append(finding('ADVISORY', 'audio', 'audio in %s mode: the CPU waits for the whole sample (burst frees it)' % x.mode))
    elif pre and dst['io'] == 0:
        out.append(finding('ADVISORY', 'audio', 'prescaler %d on a memory copy: each byte waits %d T at 3.5 MHz' % (pre, 4 * pre)))
    return out


def model_check(values, port):
    """Run the packet through nexclash/dma.py (its subset) -> (status, writes). status: 'ok', 'outside model: ...'."""
    from nexclash import dma
    if any(v is None for v in values) or port != 0x6B:
        return 'outside model: %s' % ('unknown bytes' if port == 0x6B else 'port 0x0B'), None
    writes = []
    m = dma.DMA(lambda a: 0, lambda a, v: writes.append(a), lambda a, v: writes.append(('io', a)))
    try:
        for v in values:
            m.feed(v)
    except dma.DMAError as e:
        return 'outside model: %s' % e, None
    return 'ok', writes


def lint_packet(values, port=0x6B, ctx=None, static=None):
    """-> SimpleNamespace(decoded, findings, model): decode + every check + the functional model's cross-check. static:
    the assembled bytes (patched fields as built), for the model's run when values has unknown bytes."""
    d = decode(values, port)
    fs = list(d.problems)
    for x in d.transfers:
        fs += check_transfer(x, port, ctx)
    if static is not None and static != values:
        d = decode(static, port)              # the model runs the bytes as built; compare against their decode
    status, writes = model_check(static if static is not None else values, port)
    if status == 'ok' and d.transfers:
        want = []
        for x in d.transfers:
            n, (src, dst) = count(x, port), ends(x)
            if n is None or dst is None or not _known(dst['addr'], dst['mode']):
                want = None
                break
            for k in range(n):
                step = {'up': k, 'down': -k}.get(dst['mode'], 0)
                want.append(('io', dst['addr']) if dst['io'] else (dst['addr'] + step) & 0xFFFF)
        if want is not None and want != writes:
            fs.append(finding('FAULT', 'sequence', 'lint and nexclash/dma.py disagree on this packet\'s writes (%d vs %d): a lint '
                              'fault, report it' % (len(want), len(writes))))
    return SimpleNamespace(decoded=d, findings=fs, model=status)


# --- the build: listing -> lines, instructions, sends ----------------------------------------------------------
LIST_LINE = re.compile(r'^\s*(\d+)(\+*)\s*([0-9A-F]{4}) (.*)$')
DATA = {'db', 'dw', 'dd', 'defb', 'defw', 'defd', 'defs', 'ds', 'dm', 'defm', 'dz', 'dc', 'dg', 'defg', 'dh', 'defh',
        'block', 'incbin', 'abyte', 'abytec', 'abytez', 'd24', 'dword', 'byte', 'word', 'align', 'incbin'}
ZXN = {0x23: (2, 'A'), 0x24: (2, 'A'), 0x27: (3, ''), 0x28: (2, 'DE'), 0x29: (2, 'DE'), 0x2A: (2, 'DE'), 0x2B: (2, 'DE'),
       0x2C: (2, 'DE'), 0x30: (2, 'DE'), 0x31: (2, 'HL'), 0x32: (2, 'DE'), 0x33: (2, 'BC'), 0x34: (4, 'HL'),
       0x35: (4, 'DE'), 0x36: (4, 'BC'), 0x8A: (4, ''), 0x90: (2, 'HLB'), 0x91: (4, ''), 0x92: (3, ''), 0x93: (2, 'HL'),
       0x94: (2, 'HL'), 0x95: (2, 'A'), 0x98: (2, ''), 0xA4: (2, 'BCDEHL'), 0xA5: (2, 'BCDEHL'), 0xAC: (2, 'BCDEHL'),
       0xB4: (2, 'BCDEHL'), 0xB7: (2, 'BCDEHL'), 0xBC: (2, 'BCDEHL')}


def parse_listing(text):
    """-> list of line namespaces: addr, data (bytes), kind ('code' | 'data' | ''), file, line, seg."""
    out, files, seg, end = [], [], 0, None
    for raw in text.splitlines():
        if raw.startswith('# file opened: '):
            files.append(raw[15:].strip())
            continue
        if raw.startswith('# file closed: '):
            files and files.pop()
            continue
        m = LIST_LINE.match(raw)
        if not m:
            continue
        rest = m.group(4)
        field, marker, src = rest[:12], rest[12:13], rest[13:]
        if marker == '~':
            continue
        cont = field.rstrip().endswith('...')
        hexes = re.findall(r'[0-9A-F]{2}', field.replace('...', ''))
        addr = int(m.group(3), 16)
        data = bytes(int(h, 16) for h in hexes)
        prev = out[-1] if out else None
        if prev is not None and prev.fill and addr > prev.addr:      # a '...' line: its length is up to this address
            pat = prev.data or b'\0'
            prev.data = (pat * ((addr - prev.addr) // len(pat) + 1))[:addr - prev.addr]
            end = addr
        if data and end is not None and addr != end:
            seg += 1
        stmt = src.strip() if src[:1].isspace() or not src else src.split(None, 1)[1] if len(src.split(None, 1)) > 1 else ''
        stmt = stmt.lstrip('> ')
        word = stmt.split(None, 1)[0].lower() if stmt else ''
        if word.endswith(':'):
            stmt = stmt.split(None, 1)[1] if len(stmt.split(None, 1)) > 1 else ''
            word = stmt.split(None, 1)[0].lower() if stmt else ''
        word = word.lstrip('.')
        same = prev is not None and prev.line == int(m.group(1)) and prev.file == (files[-1] if files else '') \
            and not src.strip() and data and prev.addr + len(prev.data) == addr
        if same:                                   # a continuation line of the line before (a long DB)
            prev.data += data
            end = addr + len(data)
            continue
        kind = ('data' if word in DATA else 'code') if data or cont else ''
        ln = SimpleNamespace(addr=addr, data=data, kind=kind, file=files[-1] if files else '', line=int(m.group(1)),
                             seg=seg, fill=cont)
        out.append(ln)
        if data:
            end = addr + len(data)
    for ln in out:
        ln.fill = False
    return out


def _dis():
    from skoolkit.disassembler import Disassembler
    cfg = SimpleNamespace(defb_size=8, defm_size=65, defw_size=1, handle_rst=False, wrap=False, opcodes='',
                          asm_hex=True, asm_lower=False,
                          imaker=lambda a, o, b: SimpleNamespace(address=a, operation=o, bytes=b))
    return Disassembler, cfg


def instructions(lines):
    """Code lines -> instruction namespaces (addr, text, size, seg, idx, line), in listing order. A data line or a gap
    in addresses is a None entry (no fall-through across it)."""
    D, cfg = _dis()
    mm = [0] * 0x10010
    dis = D(mm, cfg)
    out, prev_end, prev_seg = [], None, None
    for ln in lines:
        if not ln.data:
            continue
        if ln.kind != 'code':
            out.append(None)
            prev_end = None
            continue
        if prev_end != ln.addr or prev_seg != ln.seg:
            out.append(None)
        a, b = 0, ln.data
        base = 0x8000                       # disassembled at 0x8000, relative targets put back by _rebase
        mm[base:base + len(b) + 4] = list(b) + [0] * 4
        while a < len(b):
            if b[a] == 0xED and len(b) > a + 1 and b[a + 1] in ZXN:
                size, w = ZXN[b[a + 1]]
                text = 'ZXN ED%02X %s' % (b[a + 1], w)
            else:
                try:
                    ins = dis.disassemble(base + a, base + a + 1, 'n')[0]
                    text, size = ins.operation, len(ins.bytes)
                except Exception:      # noqa: BLE001 - a byte skoolkit refuses: unknown effect, one byte
                    text, size = 'DEFB ?', 1
            if text.startswith('DEFB'):
                text = 'UNKNOWN'
            out.append(SimpleNamespace(addr=(ln.addr + a) & 0xFFFF, text=_rebase(text, ln.addr + a, base + a),
                                       raw=bytes(b[a:a + size]), size=size, seg=ln.seg, line=ln))
            a += size
        mm[base:base + len(b) + 4] = [0] * (len(b) + 4)
        prev_end, prev_seg = ln.addr + len(b), ln.seg
    for k, ins in enumerate(out):
        if ins is not None:
            ins.idx = k
    return out


def _rebase(text, addr, at):
    """Disassembled at `at`: put relative jump targets back at the real address."""
    m = re.match(r'^(JR|DJNZ)( [A-Z]+,| )\$([0-9A-F]{4})$', text)
    if m:
        return '%s%s$%04X' % (m.group(1), m.group(2), (int(m.group(3), 16) - at + addr) & 0xFFFF)
    return text


REG16 = {'BC': 'BC', 'DE': 'DE', 'HL': 'HL', 'SP': '', 'IX': '', 'IY': '', 'AF': 'A'}


def writes(text):
    """Registers among A B C D E H L an instruction writes ('*' = all: a CALL or an unknown byte)."""
    if text == 'UNKNOWN' or text.startswith(('CALL', 'RST')):
        return set('ABCDEHL')
    if text.startswith('ZXN '):
        return set(text.split(' ', 2)[2]) if len(text.split(' ')) > 2 else set()
    op, _, args = text.partition(' ')
    a = args.split(',')
    if op in ('LDIR', 'LDDR', 'LDI', 'LDD'):
        return set('BCDEHL')
    if op in ('CPIR', 'CPDR', 'CPI', 'CPD'):
        return set('BCHL')
    if op in ('INIR', 'INDR', 'INI', 'IND', 'OTIR', 'OTDR', 'OUTI', 'OUTD'):
        return set('BHL')
    if op == 'DJNZ':
        return {'B'}
    if op == 'EXX':
        return set('BCDEHL')
    if op == 'EX':
        return set('DEHL') if args == 'DE,HL' else set('HL') if args == '(SP),HL' else {'A'} if args.startswith('AF') else set()
    if op in ('NEG', 'CPL', 'DAA', 'RLA', 'RRA', 'RLCA', 'RRCA', 'RLD', 'RRD'):
        return {'A'}
    if op in ('ADD', 'ADC', 'SBC', 'SUB', 'AND', 'OR', 'XOR'):
        d = a[0] if len(a) > 1 else 'A'
        return set(REG16.get(d, d if d in 'ABCDEHL' else ''))
    if op in ('LD', 'INC', 'DEC', 'POP', 'IN', 'RLC', 'RRC', 'RL', 'RR', 'SLA', 'SRA', 'SRL', 'SLL', 'SET', 'RES'):
        d = a[-1] if op in ('SET', 'RES') else a[0]
        if op in ('SET', 'RES') or op in ('RLC', 'RRC', 'RL', 'RR', 'SLA', 'SRA', 'SRL', 'SLL'):
            m = re.search(r',([A-L])$', args)            # (IX+d),r forms write r too
            d = m.group(1) if m else d
        if d in REG16:
            return set(REG16[d])
        return {d} if len(d) == 1 and d in 'ABCDEHL' else set()
    return set()


STOP = re.compile(r'^(RET|RETI|RETN|JP \$[0-9A-F]{4}|JR \$[0-9A-F]{4}|JP \((HL|IX|IY)\)|HALT)$')


def _imm(text):
    m = re.match(r'^LD (A|B|C|D|E|H|L|BC|DE|HL),\$([0-9A-F]+)$', text)
    return (m.group(1), int(m.group(2), 16)) if m else (None, None)


def back_regs(insns, i, want, limit=48):
    """Walk back from insns[i] (exclusive): the value each register in `want` held there ('?' = set by something not an
    immediate load). -> (values, entry index or None, reason the walk stopped)."""
    got = {}
    j = i - 1
    while j >= 0 and i - j <= limit:
        ins = insns[j]
        if ins is None:
            return got, j + 1, 'start'
        if STOP.match(ins.text):
            return got, j + 1, 'start'
        w = writes(ins.text)
        reg, val = _imm(ins.text)
        for r in want:
            if r in got or r not in w:
                continue
            if reg == r or reg == 'BC' and r in 'BC' or reg == 'HL' and r in 'HL':
                got[r] = val if len(reg) == 1 else val >> 8 if r in 'BH' else val & 255
            else:
                got[r] = '?'
        if all(r in got for r in want):
            return got, None, 'resolved'
        j -= 1
    return got, None, 'limit'


class Image:
    """One assembly's output: lines, instructions, symbols; stores into memory (patched fields)."""

    def __init__(self, lines, syms=None, name=''):
        self.name, self.lines, self.syms = name, lines, syms or {}
        self.insns = instructions(lines)
        self.mem = {}                                  # addr -> [(seg, byte, line)]
        for ln in lines:
            for k, b in enumerate(ln.data):
                self.mem.setdefault((ln.addr + k) & 0xFFFF, []).append((ln.seg, b, ln))
        self.segs = {}
        for ln in lines:
            if ln.data:
                lo, hi = self.segs.get(ln.seg, (ln.addr, ln.addr))
                self.segs[ln.seg] = (min(lo, ln.addr), max(hi, ln.addr + len(ln.data)))
        self.stores = self._stores()

    def _stores(self):
        """Absolute addresses some instruction writes: LD (nn),r/rr and pointer writes from an immediate pointer."""
        out = set()
        live = [x for x in self.insns if x is not None]
        for k, ins in enumerate(live):
            m = re.match(r'^LD \(\$([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)$', ins.text)
            if m:
                a = int(m.group(1), 16)
                out.update(range(a, a + (1 if m.group(2) == 'A' else 2)))
                continue
            m = re.match(r'^LD (HL|DE|IX|IY),\$([0-9A-F]{4})$', ins.text)
            if not m:
                continue
            reg, p = m.group(1), int(m.group(2), 16)
            for nxt in live[k + 1:k + 24]:
                t = nxt.text
                if reg in ('IX', 'IY'):
                    mm = re.match(r'^(LD|INC|DEC|SET \d,|RES \d,)\s?\(%s([+-])\$([0-9A-F]{2})\)' % reg, t)
                    if mm:
                        out.add((p + (int(mm.group(3), 16) * (1 if mm.group(2) == '+' else -1))) & 0xFFFF)
                    if re.match(r'^(LD|POP|INC|DEC|ADD|EX \(SP\),) ?%s\b' % reg, t) or STOP.match(t):
                        break
                    continue
                if reg == 'DE' and t == 'LD (DE),A' or reg == 'HL' and re.match(r'^(LD|INC|DEC|SET \d,|RES \d,|RL|RR|SL|SR)\w*\s?\(HL\)', t):
                    out.add(p)
                if t in ('INC %s' % reg, 'DEC %s' % reg):
                    p += 1 if t.startswith('INC') else -1
                elif set(reg) & writes(t) or STOP.match(t) or t.startswith(('LDIR', 'LDDR', 'JP', 'JR', 'DJNZ')):
                    break
        return out

    def byte_at(self, addr, seg):
        """(byte or None, seg used, ambiguous) at addr, preferring segment seg."""
        cands = self.mem.get(addr & 0xFFFF) or []
        if not cands:
            return None, None, False
        for s, b, _ in cands:
            if s == seg:
                return b, s, False
        return cands[0][1], cands[0][0], len(set((s, b) for s, b, _ in cands)) > 1

    def line_at(self, addr, seg):
        for s, _, ln in self.mem.get(addr & 0xFFFF) or []:
            if s == seg:
                return ln
        return None

    def sends(self):
        """Every DMA send in the build -> namespaces: at, port, kind, values (or None), reason, seg, pkt (address)."""
        out, done = [], set()
        self.unknown_port = []          # OTIR / OUTI whose C comes from a register: maybe DMA, not linted
        I = self.insns
        for i, ins in enumerate(I):
            if ins is None or i in done:
                continue
            t = ins.text
            if t in ('OTIR', 'OUTI'):
                run = 1
                if t == 'OUTI':
                    while i + run < len(I) and I[i + run] is not None and I[i + run].text == 'OUTI':
                        done.add(i + run)
                        run += 1
                got, entry, _ = back_regs(I, i, 'HLBC' if t == 'OTIR' else 'HLC')
                need = [r for r in ('HLBC' if t == 'OTIR' else 'HLC') if r not in got]
                groups = [got]
                callers = self._callers(I[entry].addr) if need and entry is not None else []
                if callers:
                    groups = []
                    for c in callers:
                        g, _, _ = back_regs(I, c.idx, need)
                        groups.append(dict(got, via=c.addr, **g))
                more, k = 0, i + 1          # OTIR leaves B = 0 and HL past the bytes: a following OTIR (or LD B,n; OTIR)
                while t == 'OTIR' and k < len(I) and I[k] is not None:     # carries on the same stream
                    if I[k].text == 'OTIR':
                        more, k = more + 256, k + 1
                    elif _imm(I[k].text)[0] == 'B' and k + 1 < len(I) and I[k + 1] is not None and I[k + 1].text == 'OTIR':
                        more, k = more + (_imm(I[k].text)[1] or 256), k + 2
                    else:
                        break
                    done.update(range(i + 1, k))
                for g in groups:
                    if not isinstance(g.get('C'), int):
                        self.unknown_port.append(ins)
                    if g.get('C') in DMA_PORTS:
                        out.append(self._otir(ins, g['C'], g, run if t == 'OUTI' else None, via=g.get('via'), more=more))
            elif re.match(r'^OUT \(\$([0-9A-F]{2})\),A$', t) and int(t[6:8], 16) in DMA_PORTS or re.match(r'^OUT \(C\),[A-L]$', t):
                if t.startswith('OUT (C)'):
                    got, entry, _ = back_regs(I, i, 'C')
                    if 'C' not in got and entry is not None:
                        got.update(self._via_callers(I[entry], 'C', got))
                    if got.get('C') not in DMA_PORTS:
                        continue
                    port = got['C']
                else:
                    port = int(t[6:8], 16)
                vals, k, regs = [], i, {}
                pre, _, _ = back_regs(I, i, 'ABDEHL', limit=4)
                regs.update({r: v for r, v in pre.items() if isinstance(v, int)})
                while k < len(I) and I[k] is not None:
                    tk = I[k].text
                    m = re.match(r'^OUT \((?:\$([0-9A-F]{2})|C)\),([A-L])$', tk)
                    if m and (m.group(1) is None and port_c_ok(regs, port) or m.group(1) and int(m.group(1), 16) == port):
                        vals.append(regs.get(m.group(2)))
                        done.add(k)
                        k += 1
                        continue
                    reg, val = _imm(tk)
                    if reg is not None:
                        for r in (reg if len(reg) == 2 else reg):
                            regs.pop(r, None)
                        if len(reg) == 1:
                            regs[reg] = val
                        else:
                            regs[reg[0]], regs[reg[1]] = val >> 8, val & 255
                        k += 1
                        continue
                    if tk == 'XOR A':
                        regs['A'] = 0
                        k += 1
                        continue
                    m = re.match(r'^LD ([A-L]),([A-L])$', tk)
                    if m or re.match(r'^LD [A-L],', tk):
                        for r in writes(tk):
                            regs.pop(r, None)
                        if m and m.group(2) in regs:
                            regs[m.group(1)] = regs[m.group(2)]
                        k += 1
                        continue
                    break
                loop = k < len(I) and I[k] is not None and I[k].text.startswith(('DJNZ', 'JR', 'JP')) and \
                    re.search(r'\$([0-9A-F]{4})$', I[k].text) and int(I[k].text[-4:], 16) <= ins.addr
                out.append(SimpleNamespace(at=ins.addr, seg=ins.seg, line=ins.line, port=port, kind='out',
                                           values=None if loop else vals, pkt=None,
                                           reason='OUT inside a loop: bytes come from a table at run time' if loop else ''))
        return out

    def _callers(self, addr):
        pat = re.compile(r'^(CALL|JP|JR)( [A-Z]+,| )\$%04X$' % addr)
        return [x for x in self.insns if x is not None and pat.match(x.text)]

    def _via_callers(self, entry, want, got, many=False):
        """Registers in `want` not in `got`, from the code before each CALL / JP of the routine starting at entry."""
        res = []
        for c in self._callers(entry.addr):
            g, _, _ = back_regs(self.insns, c.idx, [r for r in want if r not in got])
            g['via'] = c.addr
            res.append(g)
        if many:
            return res
        vals = [g.get(want) for g in res if want in g]
        return {want: vals[0]} if vals and all(v == vals[0] for v in vals) else {}

    def _otir(self, ins, port, got, run, via=None, more=0):
        s = SimpleNamespace(at=ins.addr, seg=ins.seg, line=ins.line, port=port, kind='outi' if run else 'otir', values=None,
                            pkt=None, reason='', via=via)
        h, lo, b = got.get('H'), got.get('L'), run if run else got.get('B')
        if not all(isinstance(v, int) for v in (h, lo)):
            s.reason = 'packet address from a register (HL set at run time)'
            return s
        if not isinstance(b, int):
            s.reason = 'length from a register (B set at run time)'
            s.pkt = h << 8 | lo
            return s
        s.pkt, n = h << 8 | lo, (b or 256) + more
        addrs = [(s.pkt + k) & 0xFFFF for k in range(n)]
        cands = sorted(set(sg for sg, _, _ in self.mem.get(addrs[0]) or []))
        if not cands:
            s.reason = 'packet at %04X is not in the build\'s bytes (built or copied at run time)' % s.pkt
            return s
        # one segment holding all the packet's bytes; several ORGs at one address: the sender's own, else the one where
        # the packet is a data line, else the one whose bytes all agree
        full = [sg for sg in cands if all(self.line_at(a, sg) is not None for a in addrs)]
        data = [sg for sg in full if self.line_at(addrs[0], sg).kind == 'data']
        pick = ins.seg if ins.seg in full else data[0] if len(data) == 1 else None
        if pick is None:
            pics = set(tuple(self.byte_at(a, sg)[0] for a in addrs) for sg in (data or full))
            pick = (data or full)[0] if len(pics) == 1 else None
        if pick is None:
            s.reason = 'packet at %04X: %s' % (s.pkt, 'not whole in one block of the build\'s bytes' if not full else
                                              'several blocks of the build hold different bytes there (mapping unknown)')
            return s
        static = [self.byte_at(a, pick)[0] for a in addrs]
        vals = [None if a in self.stores else v for a, v in zip(addrs, static)]
        s.values, s.static, s.pseg, s.ambiguous = vals, static, pick, len(cands) > 1
        return s

    def context(self, send):
        return BuildContext(self, send)


def port_c_ok(regs, port):
    return regs.get('C', port) == port


class BuildContext:
    """What a transfer's addresses meet in the build: the packet's own bytes, code and data lines of its segment."""

    def __init__(self, img, send):
        self.img, self.send = img, send
        self.seg = getattr(send, 'pseg', send.seg)
        n = len(send.values or [])
        self.pkt = (send.pkt, send.pkt + n - 1) if send.pkt is not None and n else None

    def _seg_for(self, a):
        """The packet's segment when it holds a; else the one segment that does; else None (mapping unknown)."""
        segs = set(s for s, _, _ in self.img.mem.get(a & 0xFFFF) or [])
        if self.seg in segs:
            return self.seg
        return segs.pop() if len(segs) == 1 else None

    def _kind(self, a, seg=None):
        ln = self.img.line_at(a, self.seg if seg is None else seg)
        return ln.kind if ln is not None else None

    def fits(self, start, lo, hi, what, is_dst):
        """A transfer that starts in a data line must stay in data lines of that segment. HARD only for a destination
        in the packet's own segment (mapped while the packet is sent) running into code."""
        seg = self._seg_for(start)
        if seg is None or self._kind(start, seg) != 'data':
            return []
        bad = next((a for a in range(lo, hi + 1) if self._kind(a, seg) != 'data'), None)
        if bad is None:
            return []
        into = self._kind(bad, seg)
        proven = is_dst and into == 'code' and seg == self.seg
        return [finding('HARD' if proven else 'FAULT' if into == 'code' else 'ADVISORY', 'length',
                        '%s %04X-%04X starts in a data buffer and runs %s at %04X%s' % (
                            what, lo, hi, 'into code' if into == 'code' else 'past the build\'s bytes', bad,
                            ' (overwrites live code)' if proven else ''))]

    def overwrite(self, lo, hi):
        if self.pkt and lo <= self.pkt[1] and hi >= self.pkt[0]:
            return [finding('HARD', 'overwrite', 'destination %04X-%04X covers the packet itself (%04X-%04X)' % (
                lo, hi, self.pkt[0], self.pkt[1]))]
        hit = next((a for a in (lo, hi) if self._kind(a) == 'code'), None)
        if hit is not None:
            return [finding('ADVISORY', 'overwrite', 'destination %04X-%04X lands on the build\'s own code at %04X in the '
                            'packet\'s mapping (a relocation or a page swap is intended?)' % (lo, hi, hit))]
        return []


def lint_image(img):
    """-> list of result namespaces: send, status ('linted' | 'runtime'), findings, decoded, model."""
    res = []
    for s in img.sends():
        if s.values is None:
            res.append(SimpleNamespace(send=s, status='runtime', findings=[], decoded=None, model=None))
            continue
        r = lint_packet(s.values, s.port, img.context(s), getattr(s, 'static', None))
        res.append(SimpleNamespace(send=s, status='linted', findings=r.findings, decoded=r.decoded, model=r.model))
    return res


# --- selfcheck: one planted fault per check, and the clean packets that must pass ----------------------------------
CLEAN = [0x83, 0xC3, 0x7D, 0x00, 0x80, 0x00, 0x01, 0x14, 0x10, 0xAD, 0x00, 0x90, 0x82, 0xCF, 0x87]   # 256 B 8000->9000


def _levels(values, port=0x6B, ctx=None, check=None):
    fs = lint_packet(values, port, ctx).findings
    return [f for f in fs if (check is None or f.check == check) and f.level in ('HARD', 'FAULT')]


class _Ctx:
    """A made-up build: the packet at pkt, code at code (ranges), data at data."""

    def __init__(self, pkt=None, code=(), data=()):
        self.pkt, self.code, self.data, self.seg = pkt, code, data, 0

    def _seg_for(self, a):
        return 0

    def _kind(self, a, seg=None):
        for lo, hi in self.code:
            if lo <= a <= hi:
                return 'code'
        for lo, hi in self.data + ((self.pkt,) if self.pkt else ()):
            if lo <= a <= hi:
                return 'data'
        return None

    fits = BuildContext.fits
    overwrite = BuildContext.overwrite


def selfcheck():
    bad = []

    def want(cond, msg):
        if not cond:
            bad.append(msg)
    clean = lint_packet(CLEAN)
    want(not [f for f in clean.findings if f.level != 'ADVISORY'] and clean.model == 'ok',
         'clean packet: %s' % [(f.level, f.text) for f in clean.findings])
    want(len(clean.decoded.transfers) == 1 and count(clean.decoded.transfers[0], 0x6B) == 256, 'clean packet decode')
    # length: 0; destination wrap past 64K (hard); buffer overrun into code (hard); OTIR length cutting the packet
    p = list(CLEAN)
    p[5:7] = [0, 0]
    want(any('length 0' in f.text for f in _levels(p, check='length')), 'length 0 not caught')
    p = list(CLEAN)
    p[10:12] = [0x80, 0xFF]
    want(any(f.level == 'HARD' for f in _levels(p, check='length')), 'destination wrap past 64K not HARD')
    ctx = _Ctx(pkt=(0x7000, 0x700E), data=((0x9000, 0x907F),), code=((0x9080, 0x9FFF),))
    want(any(f.level == 'HARD' for f in _levels(CLEAN, ctx=ctx, check='length')), 'buffer overrun into code not HARD')
    want(not _levels(CLEAN, ctx=_Ctx(pkt=(0x7000, 0x700E), data=((0x9000, 0x90FF),)), check='length'),
         'a buffer that fits was flagged')
    want(any('cuts the packet' in f.text for f in _levels(CLEAN[:-4], check='sequence')), 'OTIR length cutting a packet')
    # overwrite: the destination covers the packet itself
    ctx = _Ctx(pkt=(0x9010, 0x901E))
    want(any(f.level == 'HARD' for f in _levels(CLEAN, ctx=ctx, check='overwrite')), 'self-overwrite not HARD')
    # ports: memory at a port number; source = write-only port; transfer into the DMA's port
    p = list(CLEAN)
    p[10:12] = [0x5B, 0x00]
    want(any('number of the' in f.text for f in _levels(p, check='ports')), 'port number used as memory')
    p = [0x83, 0xC3, 0x79, 0x00, 0x80, 0x10, 0x00, 0x14, 0x28, 0xAD, 0x5B, 0x00, 0xCF, 0x87]
    want(any('write-only' in f.text for f in _levels(p, check='ports')), 'read from a write-only port')
    p = list(CLEAN)
    p[8], p[10:12] = 0x28, [0x6B, 0x00]
    want(any('own port' in f.text for f in _levels(p, check='ports')), 'transfer into the DMA port')
    # sequence: enable without load; WR4 hang; auto restart in continuous mode; extended command on port 0x0B
    p = [v for v in CLEAN if v != 0xCF]
    want(any('no LOAD' in f.text for f in _levels(p, check='sequence')), 'enable without load')
    p = list(CLEAN)
    p[9:12] = [0x91]
    want(any('hangs' in f.text for f in _levels(p, check='sequence')), 'WR4 interrupt-byte hang')
    p = list(CLEAN)
    p[12] = 0xB2
    want(any('auto restart' in f.text for f in _levels(p, check='sequence')), 'auto restart freeze')
    p = [0x83, 0xC3, 0xDF, 0x08] + CLEAN[2:]
    want(any('port 0x0B' in f.text for f in _levels(p, port=0x0B, check='sequence')), 'extended command on 0x0B')
    # mode: a long continuous job is advisory, a prescaled continuous job over a frame is a fault
    long_ = lint_packet(CLEAN).findings
    want(any(f.check == 'mode' and f.level == 'ADVISORY' for f in long_), 'long continuous job not advised')
    p = [0x83, 0xC3, 0x7D, 0x00, 0x80, 0x00, 0x40, 0x14, 0x50, 0x22, 0x20, 0xAD, 0x00, 0x40, 0x82, 0xCF, 0x87]
    want(any(f.check == 'mode' for f in _levels(p)), 'prescaled continuous 16K job over a frame')   # 128 T a byte
    # addrmode: I/O port counting; overlapping forward copy
    p = list(CLEAN)
    p[8], p[10:12] = 0x18, [0x5B, 0x00]                               # I/O, up
    want(any('counts up' in f.text for f in _levels(p, check='addrmode')), 'I/O port counting')
    p = list(CLEAN)
    p[10:12] = [0x10, 0x80]
    want(any('overlapping' in f.text for f in _levels(p, check='addrmode')), 'overlapping forward copy')
    # audio: DAC without prescaler; with prescaler + burst it passes
    p = [0x83, 0xC3, 0x7D, 0x00, 0x80, 0x00, 0x01, 0x14, 0x28, 0xAD, 0xDF, 0x00, 0xCF, 0x87]
    want(any(f.check == 'audio' for f in _levels(p)), 'DAC without prescaler')
    p = [0x83, 0xC3, 0x7D, 0x00, 0x80, 0x00, 0x01, 0x14, 0x68, 0x22, 0x28, 0xCD, 0xDF, 0x00, 0xCF, 0x87]
    want(not [f for f in lint_packet(p).findings if f.check == 'audio'], 'a good DAC transfer was flagged: %s'
         % [f.text for f in lint_packet(p).findings if f.check == 'audio'])
    # the listing reader + send finder on a made-up listing (no assembler needed)
    lst = ('# file opened: t.asm\n'
           '  1  8000 21 0B 80     go: ld hl,pk\n'
           '  2  8003 01 6B 0F         ld bc,0x0F6B\n'
           '  3  8006 ED B3            otir\n'
           '  4  8008 C9               ret\n'
           '  5  8009 00 00            nop : nop\n'
           '  6  800B 83 C3 7D     pk: db 0x83,0xC3,0x7D\n'
           '  6  800E 00 80 00 01\n'
           '  6  8012 14 10 AD 00\n'
           '  6  8016 90 82 CF 87\n'
           '  7  801A 3E C3            ld a,0xC3\n'
           '  8  801C D3 6B            out (0x6B),a\n'
           '  9  801E C9               ret\n')
    img = Image(parse_listing(lst))
    rs = lint_image(img)
    want(len(rs) == 2 and rs[0].status == 'linted' and rs[0].send.values == CLEAN and rs[1].send.values == [0xC3],
         'listing sends: %s' % [(r.status, r.send.values) for r in rs])
    return bad


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ['--selfcheck']:
        b = selfcheck()
        print('\n'.join(b) or 'dmalint selfcheck: OK (%d checks: planted faults fail, clean packets pass)' % len(CHECKS))
        return 1 if b else 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main())
