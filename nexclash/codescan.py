"""Static code readers the survey and the stage runner share: byte signatures over a routine's own instructions.

    roles      what a screen-writing routine is, from its code: character printer, figure plotter (masked, XOR,
               OR, shifted, or fed by a stack-pointer stream), screen copier (block moves, unrolled copies),
               rectangle filler; 'unknown' when no signature matches (never a guess from counts alone).
    refs       every instruction in memory that names an address, with its kind: code ref (CALL / JP), data read,
               data write, immediate (LD rr,nn), stack load (LD SP,nn) and self-modifying operand (the named
               address is an operand byte of an instruction).
    r_uses     what the byte after each LD A,R does with R: a bit-7 / sign test (a frame flag: pace-critical, hooks
               must keep R), AND n (a random number), else other; LD R,A sites (the game writes R).
    unwinds    loops that pop return addresses until a compare passes (stack unwinding): hooks inside the routines
               they leave must jump in and jump out, never CALL.
    delays     calibrated delay loops followed closely by a stack-pointer fill or a block copy (racing the beam):
               hook time inside or before them moves the picture against the beam.
    SmcTracker a replay hook: executed writes into the operand bytes of instructions that ran, with their last writer
               (self-modifying code; the survey's census).

Everything here reads bytes only (no replay, no game data, no game module): game-independent, no game's dependency
(docs/records), so changing it re-verifies nothing. selfcheck() plants made-up code for every signature.
"""

# --- instruction lengths (documented Z80 set; undocumented forms decode by the same rules) -------------------------
_LEN = bytearray([1]) * 256
for _o in (0x06, 0x0E, 0x16, 0x1E, 0x26, 0x2E, 0x36, 0x3E, 0x10, 0x18, 0x20, 0x28, 0x30, 0x38, 0xC6, 0xCE, 0xD6, 0xDE,
           0xE6, 0xEE, 0xF6, 0xFE, 0xD3, 0xDB, 0xCB):
    _LEN[_o] = 2
for _o in (0x01, 0x11, 0x21, 0x31, 0x22, 0x2A, 0x32, 0x3A, 0xC3, 0xCD) + tuple(range(0xC2, 0x100, 8)) + tuple(range(0xC4, 0x100, 8)):
    _LEN[_o] = 3
_IXD = {0x34, 0x35, 0x36, 0x46, 0x4E, 0x56, 0x5E, 0x66, 0x6E, 0x7E, 0x70, 0x71, 0x72, 0x73, 0x74, 0x75, 0x77,
        0x86, 0x8E, 0x96, 0x9E, 0xA6, 0xAE, 0xB6, 0xBE}
ED_NN = {0x43: ('write', 'LD (nn),BC'), 0x53: ('write', 'LD (nn),DE'), 0x63: ('write', 'LD (nn),HL'), 0x73: ('write', 'LD (nn),SP'),
         0x4B: ('read', 'LD BC,(nn)'), 0x5B: ('read', 'LD DE,(nn)'), 0x6B: ('read', 'LD HL,(nn)'), 0x7B: ('read', 'LD SP,(nn)')}


def length(mem, a):
    """Bytes in the instruction at a (mem: 64K list or bytes)."""
    op = mem[a & 0xFFFF]
    if op == 0xED:
        return 4 if mem[(a + 1) & 0xFFFF] in ED_NN else 2
    if op in (0xDD, 0xFD):
        o2 = mem[(a + 1) & 0xFFFF]
        if o2 == 0xCB:
            return 4
        if o2 in (0xDD, 0xFD, 0xED):
            return 1                                   # a prefix that does nothing
        return 1 + _LEN[o2] + (1 if o2 in _IXD else 0)
    return _LEN[op]


def _word(mem, a):
    return mem[a & 0xFFFF] | mem[(a + 1) & 0xFFFF] << 8


def _jump(mem, a, op):
    """Branch target of the instruction at a, or None."""
    if op in (0x10, 0x18, 0x20, 0x28, 0x30, 0x38):
        d = mem[(a + 1) & 0xFFFF]
        return (a + 2 + (d - 256 if d > 127 else d)) & 0xFFFF
    if op == 0xC3 or op in range(0xC2, 0x100, 8):
        return _word(mem, a + 1)
    return None


def walk(mem, entry, limit=400, span=0x1000):
    """The routine's instructions from entry: fall-through and branches (JR / JP / DJNZ), not into CALLs, up to RET /
    JP (HL) / limit instructions, within entry-span..entry+span. -> sorted [(address, bytes)]."""
    seen, todo, out = set(), [entry], {}
    while todo and len(out) < limit:
        a = todo.pop()
        while a not in seen and len(out) < limit and 0x4000 <= a < 0x10000 and abs(a - entry) <= span:
            seen.add(a)
            n = length(mem, a)
            b = bytes(mem[a + i & 0xFFFF] for i in range(n))
            out[a] = b
            op = b[0]
            t = _jump(mem, a, op)
            if t is not None:
                todo.append(t)
            if op in (0xC9, 0x18, 0xC3, 0xE9) or (op == 0xED and b[1] in (0x45, 0x4D)) or (op in (0xDD, 0xFD) and b[1:2] == b'\xe9'):
                break                                  # RET, JR, JP, JP (HL), RETN / RETI, JP (IX)
            a = (a + n) & 0xFFFF
    return sorted(out.items())


# --- roles ---------------------------------------------------------------------------------------------------------
POPS, PUSHES = {0xC1, 0xD1, 0xE1}, {0xC5, 0xD5, 0xE5}
ALU_MEM = {0xA6: 'AND (HL)', 0xB6: 'OR (HL)', 0xAE: 'XOR (HL)'}
ST_HL = set(range(0x70, 0x78)) - {0x76}                # LD (HL),r
HL_SET = {0x21, 0x2A, 0xE1, 0xEB, 0x23, 0x2B, 0x26, 0x2E} | set(range(0x60, 0x70))   # HL (or H / L) changed
FILL_BACK = 6               # instructions before an LDIR / LDDR searched for the store that seeds a fill


def _stored_at_hl(prev):
    """A fill's seed: a store at (HL) among the instructions before the block move, HL unchanged since (LD (HL),L;
    LD DE,nn; LD BC,nn; LDIR clears the screen with no LD (HL),A; seen read as a screen copier)."""
    for p in reversed(prev):
        if p[0] in ST_HL or p[0] == 0x36:
            return True
        if p[0] in HL_SET:
            return False
    return False
ASCII_CP = set(range(0x20, 0x80))


def features(mem, entry):
    """Byte-signature counts over the routine's code (walk()) -> dict; reasons in 'why'."""
    ins = walk(mem, entry)
    ops = [b for _, b in ins]
    f = dict(n=len(ins), copy_block=0, fill_block=0, ldi_run=0, push_run=0, pops=0, sp_set=0, sp_stream=0, sp_masked=0,
             rmw=0, xor=0, shifts=0, font_index=0, rows8=0, ascii_cp=0, const_store=0, unrolled_copy=0, row_step=0,
             cell_loop=0, inline_text=0, terminator=0, sp_ptr=0, alu=0, stores=0, in_place=0)
    run = prun = urun = 0
    for i, b in enumerate(ops):
        op, o2 = b[0], (b[1] if len(b) > 1 else None)
        if op == 0xED and o2 in (0xB0, 0xB8):          # LDIR / LDDR: a fill when the byte before was just stored at (HL)
            if _stored_at_hl(ops[max(0, i - FILL_BACK):i]):
                f['fill_block'] += 1
            else:
                f['copy_block'] += 1
        if op == 0xED and o2 in (0xA0, 0xA8):
            run += 1
            f['ldi_run'] = max(f['ldi_run'], run)
        else:
            run = 0
        if op in PUSHES:
            prun += 1
            f['push_run'] = max(f['push_run'], prun)
        else:
            prun = 0
        if op in POPS:
            f['pops'] += 1
            nxt = ops[i + 1:i + 6]
            src = {0xD1: 0x1A, 0xC1: 0x0A}.get(op)              # POP DE / BC, then LD A,(DE) / (BC): the popped word is an
            if src and any(n[0] == src for n in nxt):           # address the bytes are copied from, not the graphic itself
                f['sp_ptr'] += any(n[0] == 0x77 or n[0] in ST_HL for n in nxt)
            if any(n[0] == 0x77 or n[0] in ST_HL for n in nxt):
                f['sp_stream'] += 1
                if any(n[0] in (0xA6, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0xA7) for n in nxt) and \
                        any(n[0] in range(0xB0, 0xB8) for n in nxt):
                    f['sp_masked'] += 1
        if op == 0x31 or op == 0xF9 or (op == 0xED and o2 == 0x7B):
            f['sp_set'] += 1
        if 0xA0 <= op <= 0xB6 and op not in (0xA7, 0xAF) or op in (0xE6, 0xF6, 0xEE):
            f['alu'] += 1                              # AND / OR / XOR that can change a byte (not AND A, XOR A, OR A)
        if op in ALU_MEM:
            f['rmw'] += 1
            f['xor'] += op == 0xAE
        if op == 0x7E and any(n[0] in range(0xA0, 0xB8) or n[0] in (0xE6, 0xF6, 0xEE) for n in ops[i + 1:i + 3]) and \
                any(n[0] == 0x77 for n in ops[i + 1:i + 4]):
            f['rmw'] += 1                              # LD A,(HL); ALU; LD (HL),A
        if op == 0xCB and o2 is not None and (o2 & 0xF8) in (0x10, 0x18, 0x20, 0x38) and (o2 & 7) not in (0, 2, 4, 6) \
                or op in (0x1F, 0x17):
            f['shifts'] += 1                           # RL / RR / SLA / SRL of a data register (not B, D, H: counters and
                                                       # address arithmetic), RRA / RLA
        if op == 0xCB and o2 in (0x16, 0x1E, 0x26, 0x3E):
            f['shifts'] += 1                           # the same on (HL): a shift done in place
        moved = op == 0xCB and o2 in (0x16, 0x1E, 0x26, 0x3E) or op == 0xED and o2 in (0x67, 0x6F)       # on (HL); RRD, RLD
        back = {0x77: 0x7E, 0x12: 0x1A, 0x02: 0x0A}.get(op)
        f['stores'] += bool(moved or back or op in ST_HL or op == 0x36)
        f['in_place'] += bool(moved or back and i > 1 and ops[i - 1][0] in (0x17, 0x1F) and ops[i - 2][0] == back)   # LD A,(rr); RLA; LD (rr),A
        if sum(1 for n in ops[i:i + 5] if n[0] in (0x29, 0x87) or (n[0] == 0xCB and 0x20 <= n[1] <= 0x27)) >= 3 and \
                op in (0x29, 0x87):
            f['font_index'] += 1                       # three doublings close together (ADD HL,HL / ADD A,A / SLA): a code
                                                       # times 8, the offset of a character in an 8-byte-a-character font
        if op == 0x06 and o2 == 8 and len(ops) > i + 2 and ops[i + 1][0] in (0x09, 0x19, 0x29) and ops[i + 2][:2] == b'\x10\xfd':
            f['font_index'] += 1                       # LD B,8; ADD HL,rr; DJNZ: the same, by a loop
        if op == 0x06 and o2 == 8:
            body = ops[i + 1:i + 8]
            if any(n[0] in (0x1A, 0x7E, 0x0A) for n in body) and any(n[0] in (0x77, 0x12) for n in body) and \
                    any(n[0] in (0x24, 0x14) for n in body) and any(n[0] == 0x10 for n in body):
                f['cell_loop'] += 1                    # LD B,8: load, store, INC H / INC D, DJNZ: one byte-wide cell
        if op == 0xE1 and ops[i + 1:i + 4] and [n[0] for n in ops[i + 1:i + 4]] == [0x7E, 0x23, 0xE5]:
            f['inline_text'] += 1                      # POP HL; LD A,(HL); INC HL; PUSH HL: text stored after the CALL
        if (op == 0xFE and o2 in (0x00, 0xFF, 0x0D)) or (op in (0xA7, 0xB7) and any(n[0] in (0x7E, 0x1A) for n in ops[max(0, i - 3):i])):
            f['terminator'] += 1                       # a string end test (CP 0 / 255 / 13, or AND A after a load)
        if op == 0x06 and o2 == 8:
            f['rows8'] += 1
        if op == 0xFE and o2 in ASCII_CP:
            f['ascii_cp'] += 1
        if op == 0x36 or (op == 0x77 and i and ops[i - 1][0] in (0xAF, 0x3E)):
            f['const_store'] += 1
        if op in (0x24, 0x14):
            f['row_step'] += 1                         # INC H / INC D: the next pixel row of a cell
        if op in (0x1A, 0x7E, 0x0A) and len(ops) > i + 1 and ops[i + 1][0] in (0x77, 0x12, 0x02):
            urun += 1
            f['unrolled_copy'] = max(f['unrolled_copy'], urun)
        elif not (op in (0x2C, 0x1C, 0x23, 0x13, 0x2D, 0x1D, 0x2B, 0x1B, 0x77, 0x12, 0x02, 0x14, 0x24, 0x15, 0x25)):
            urun = 0
    return f


def role(f, nums):
    """(role, why) from features() and the survey's counts for the routine (pixel_bytes, attr_bytes,
    block_copy_bytes, calls). The words are tools/runner.py ROLES, or 'unknown'. Rules in order; each says its basis."""
    pix, att, blk = nums.get('pixel_bytes') or 0, nums.get('attr_bytes') or 0, nums.get('block_copy_bytes') or 0
    calls = max(1, nums.get('calls') or 0)
    per = pix / calls
    if not pix and att:
        if blk * 10 >= att * 9 and att / calls >= 32 and (f['copy_block'] or f['ldi_run'] >= 4):
            return 'screen copier', 'attribute bytes only, all by block copy, %d a call' % (att / calls)
        return 'attribute writer', 'attribute bytes only'
    copy = f['copy_block'] or f['ldi_run'] >= 4 or (f['push_run'] >= 4 and f['pops'] >= 4) or f['unrolled_copy'] >= 8
    if f['sp_ptr'] and f['sp_ptr'] >= f['sp_stream'] and not f['alu'] and not f['rmw'] and f['shifts'] < 2:
        return 'screen copier', ('copies bytes from addresses popped off a list (POP; LD A,(rr); LD (HL),A), no AND / OR / XOR: '
                                 'a tile or buffer copy, not an OR plotter')
    fill = f['fill_block'] or (f['push_run'] >= 4 and not f['pops'])
    if f['sp_masked'] >= 2 or (f['sp_stream'] >= 3 and f['sp_set']):
        return 'figure plotter', '%s plotter fed by a stack-pointer stream (POP then %sLD (HL),A x%d)' % (
            'masked' if f['sp_masked'] else 'OR', 'AND / OR, ' if f['sp_masked'] else '', f['sp_stream'])
    if f['inline_text'] and f['terminator']:
        return 'character printer', 'reads its text from the bytes after its CALL (POP HL; LD A,(HL); INC HL; PUSH HL) to an end mark'
    if blk and blk * 10 >= pix * 6:
        if copy and not (fill and not f['copy_block'] and not f['ldi_run']):
            return 'screen copier', 'block copy of RAM to the screen (%s)' % _why_copy(f)
        if fill:
            return 'rectangle filler', 'one value stored then spread by LDIR / LDDR, or pushed with no POP'
        return 'unknown', 'block writes with no copy or fill signature'
    if f['const_store'] and not copy and f['unrolled_copy'] < 2 and not f['rmw'] and (f['rows8'] or f['row_step']) and per >= 64:
        return 'rectangle filler', 'one value stored row by row, no source read, %d bytes a call' % per
    if per >= 512 and not fill and not (f['xor'] and not copy):       # XOR into the screen is drawing, however many bytes
        return 'screen copier', '%d screen bytes a call: more than a line of text or a figure' % per
    glyph = f['font_index'] or (f['cell_loop'] and (f['ascii_cp'] or f['terminator']))
    if glyph and not f['rmw'] and not f['shifts'] and (f['rows8'] or f['row_step'] or f['ascii_cp'] >= 2):
        return 'character printer', 'a character code times 8 (or text compares), rows stepped inside a cell, plain stores'
    if f['ascii_cp'] >= 3 and not f['rmw'] and not f['shifts']:
        return 'character printer', '%d compares with letter / digit codes, plain stores' % f['ascii_cp']
    if f['font_index'] and f['rows8'] and per <= 24:
        return 'character printer', 'a character code times 8, an 8-row loop and %d bytes a call (a shifted or OR-ed font)' % per
    if f['in_place'] and f['in_place'] == f['stores'] and not f['alu'] and not f['push_run'] and not blk:
        return 'scroller', 'every byte it writes is the one it read there, turned by a dot or four: it moves the picture, no graphic is read'
    if f['rmw'] and per <= 2:
        return 'pixel plotter', '%.1f bytes a call, each read and changed: single pixels (lines, particles)' % per
    if f['rmw'] or f['shifts'] >= 2:
        kind = 'XOR' if f['xor'] else 'masked / OR' if f['rmw'] else 'shifted'
        rows = '; SP reads a table (POP HL: a row address table, no back buffer)' if f['xor'] and f['sp_set'] and f['pops'] else ''
        return 'figure plotter', '%s plotter: reads the screen byte before storing, or shifts the graphic%s' % (kind, rows)
    if f['unrolled_copy'] >= 8 or (f['unrolled_copy'] >= 3 and per >= 64) or (copy and per >= 256):
        return 'screen copier', 'unrolled copy, %d bytes a call' % per
    if f['const_store'] and not f['unrolled_copy'] and (f['rows8'] or f['row_step']):
        return 'rectangle filler', 'one value stored row by row, no source read'
    return 'unknown', 'no role signature matched (read the code)'


def _why_copy(f):
    return ', '.join(k for k, v in (('LDIR / LDDR', f['copy_block']), ('LDI run %d' % f['ldi_run'], f['ldi_run'] >= 4),
                                     ('PUSH / POP', f['push_run'] >= 4 and f['pops'] >= 4),
                                     ('unrolled LD x%d' % f['unrolled_copy'], f['unrolled_copy'] >= 8)) if v)


SWITCH = 'stack switch'


def stack_switch(mem, entry, limit=6):
    """True when the routine starts by saving SP to memory and loading SP from memory (LD (nn),SP ... LD SP,(nn) or
    LD SP,HL) and then returns or jumps within `limit` instructions: a coroutine or task switch. The RET lands in other
    code, so a shadow call stack credits that code's work (its screen writes, block copies) to this routine."""
    a, saved, loaded = entry, False, False
    for _ in range(limit):
        op, o2 = mem[a & 0xFFFF], mem[(a + 1) & 0xFFFF]
        if op == 0xED and o2 == 0x73:
            saved = True
        elif (op == 0xED and o2 == 0x7B) or op == 0xF9 or (op in (0xDD, 0xFD) and o2 == 0xF9):
            loaded = True
        elif op in (0xC9, 0xC3, 0xE9, 0x18):
            return saved and loaded
        elif op in (0x22, 0x32, 0x36, 0x70, 0x71, 0x72, 0x73, 0x74, 0x75, 0x77, 0x12, 0x02) or (op == 0xED and o2 in (0xB0, 0xB8)):
            return False                                # it writes memory itself: judged by its own code
        a += length(mem, a)
    return False


def classify(mem, entry, nums):
    """-> (role, why) for one survey routine."""
    if not isinstance(entry, int) or entry < 0x4000:
        return 'unknown', 'ROM or outside any CALL'
    try:
        if stack_switch(mem, entry):
            return 'unknown', ('%s: it saves SP, loads another and returns into other code, so the writes counted for it are '
                               'that code\'s; read the code it switches to, not this routine' % SWITCH)
        return role(features(mem, entry), nums)
    except (IndexError, TypeError):
        return 'unknown', 'code could not be read'


def beeper(mem, entry):
    """True when the routine's own code toggles the speaker: an OUT (0xFE),A with an XOR of bit 4 among the instructions
    before it. Its long calls are the sound playing, not a main loop."""
    ops = [b for _, b in walk(mem, entry)]
    return any(b[:2] == b'\xd3\xfe' and any(p[0] == 0xEE and p[1] & 0x10 for p in ops[max(0, i - 4):i + 1])
               for i, b in enumerate(ops))


PRINTER_PORT = 0xFB          # ZX Printer (and what imitates it): IN / OUT (0xFB),A


def printer_sites(mem, code):
    """code: start addresses of executed instructions -> those that read or write the ZX Printer port."""
    return sorted(a for a in code if mem[a] in (0xD3, 0xDB) and mem[(a + 1) & 0xFFFF] == PRINTER_PORT)


# --- refs --------------------------------------------------------------------------------------------------------
CODE = dict([(0xCD, 'CALL'), (0xC3, 'JP')] + [(0xC4 + 8 * i, 'CALL %s,' % c) for i, c in enumerate('NZ Z NC C PO PE P M'.split())]
            + [(0xC2 + 8 * i, 'JP %s,' % c) for i, c in enumerate('NZ Z NC C PO PE P M'.split())])
PLAIN = {0x01: ('immediate', 'LD BC,'), 0x11: ('immediate', 'LD DE,'), 0x21: ('immediate', 'LD HL,'), 0x31: ('stack load', 'LD SP,'),
         0x3A: ('data read', 'LD A,(%s)'), 0x2A: ('data read', 'LD HL,(%s)'), 0x32: ('data write', 'LD (%s),A'),
         0x22: ('data write', 'LD (%s),HL')}
IXY = {0x21: ('immediate', 'LD %s,'), 0x2A: ('data read', 'LD %s,(%%s)'), 0x22: ('data write', 'LD (%%s),%s')}


def refs(mem, target, lo=0x4000, executed=None):
    """[(address, kind, text)] of every byte pattern in memory that is an instruction naming `target`: kind code ref,
    data read, data write, immediate, stack load, or self-modifying operand (target lies inside an instruction that
    ran: executed(addr) -> True when an instruction started at addr in a recording). Patterns inside data are listed
    too: check a line with `dis` before relying on it."""
    tl, th, out = target & 0xFF, target >> 8, []
    h = '0x%04X' % target
    for a in range(lo, 0xFFFE):
        if mem[a + 1] == tl and mem[a + 2] == th:
            op = mem[a]
            if op in CODE:
                out.append((a, 'code ref', '%s %s' % (CODE[op], h)))
            elif op in PLAIN and not (mem[a - 1] in (0xDD, 0xFD) and op in IXY):
                k, t = PLAIN[op]
                out.append((a, k, t % h if '%s' in t else t + h))
        if a + 3 < 0x10000 and mem[a + 2] == tl and mem[a + 3] == th:
            op, o2 = mem[a], mem[a + 1]
            if op == 0xED and o2 in ED_NN:
                k, t = ED_NN[o2]
                out.append((a, 'data ' + k, t.replace('nn', h)))
            elif op in (0xDD, 0xFD) and o2 in IXY:
                k, t = IXY[o2]
                r = 'IX' if op == 0xDD else 'IY'
                out.append((a, k, (t % r) % h if '%%s' in t else (t % r) + h))
    if executed:
        for s in range(max(lo, target - 3), target):
            if executed(s) and s + length(mem, s) > target:
                out.append((s, 'self-modifying operand', '0x%04X is operand byte %d of the instruction at 0x%04X' % (target, target - s, s)))
    return sorted(set(out))


# --- R ------------------------------------------------------------------------------------------------------------
def r_use(mem, pc):
    """What the code after LD A,R (ED 5F at pc) does with A: 'flag' (a sign or bit-7 test: R bit 7 is a frame or
    interrupt flag, pace-critical), 'random' (AND n with bit 7 clear, a random number), 'dead' (A is overwritten before
    anything reads it: the read has no effect, e.g. kept only for its timing), else 'other'."""
    a = (pc + 2) & 0xFFFF
    for _ in range(3):
        op, o2 = mem[a], mem[(a + 1) & 0xFFFF]
        if op in (0x3E, 0x3A, 0x7E, 0x0A, 0x1A, 0xAF, 0x97) or 0x78 <= op <= 0x7D or (op in (0xDD, 0xFD) and o2 in (0x7E, 0x7C, 0x7D)):
            return 'dead'                               # LD A,n / (nn) / (HL) / r, XOR A, SUB A: A replaced unread
        if op in (0xF0, 0xF8, 0xF2, 0xFA) or (op == 0xCB and o2 == 0x7F) or (op == 0xE6 and o2 == 0x80) or \
                (op in (0x17, 0x07, 0x87) and mem[(a + 1) & 0xFFFF] in (0x38, 0x30, 0xD8, 0xD0, 0xDA, 0xD2)):
            return 'flag'
        if op == 0xE6:
            return 'random'
        if op not in (0xA7, 0xB7):                      # AND A / OR A set the sign flag for the test after them
            return 'other'
        a = (a + 1) & 0xFFFF
    return 'other'


# --- stack unwinding --------------------------------------------------------------------------------------------
def unwinds(mem, code):
    """code: start addresses of executed instructions. -> [address] of loops that take a word off the stack, compare
    it (SBC HL,rr / CP), leave on the compare (RET cc / JP cc / JR cc), drop the word (a second POP) and jump back to
    the first POP: a routine that discards return addresses until one passes, so its callers never get control back
    through RET."""
    hits = []
    for a in code:
        if mem[a] not in POPS:
            continue
        b, cmp_, exit_, pops = a, False, False, 1
        for _ in range(10):
            b = (b + length(mem, b)) & 0xFFFF
            op, o2 = mem[b], mem[(b + 1) & 0xFFFF]
            if op == 0xED and o2 in (0x42, 0x52, 0x62, 0x72) or op in (0xFE, 0xBC, 0xBD, 0xB8, 0xB9, 0xBA, 0xBB):
                cmp_ = True
            elif cmp_ and (op in (0xC0, 0xC8, 0xD0, 0xD8) or op in (0x20, 0x28, 0x30, 0x38) or op in range(0xC2, 0x100, 8)):
                exit_ = True
            elif op in POPS:
                pops += 1
            t = _jump(mem, b, op)
            if t is not None and op in (0x18, 0xC3) or (t is not None and exit_ and t <= a):
                if cmp_ and exit_ and pops >= 2 and a - 4 <= t <= a:
                    hits.append(a)
                if op in (0x18, 0xC3):
                    break
            if op in (0xC9, 0xE9, 0xCD):
                break
    return sorted(set(hits))


# --- beam-chase delays ------------------------------------------------------------------------------------------
def _blits(mem, t, span=64):
    """The code at t starts a PUSH run (4+), an LDI run (4+) or an LDIR / LDDR within `span` bytes."""
    b, pushes, ldis = t, 0, 0
    while b < t + span:
        o, o2 = mem[b & 0xFFFF], mem[(b + 1) & 0xFFFF]
        pushes = pushes + 1 if o in PUSHES else 0
        ldis = ldis + 1 if o == 0xED and o2 in (0xA0, 0xA8) else 0
        if pushes >= 4 or ldis >= 4 or (o == 0xED and o2 in (0xB0, 0xB8)):
            return True
        if o in (0xC9, 0xC3, 0x18):
            return False
        b += length(mem, b)
    return False


def _after_delay(mem, b, ahead):
    """What follows a delay at b: ('PUSH fill or copy' | 'block copy' | '... (called)', address) or None."""
    end, pushes = b + ahead, 0
    while b < end:
        o, o2 = mem[b & 0xFFFF], mem[(b + 1) & 0xFFFF]
        pushes = pushes + 1 if o in PUSHES else 0
        if pushes >= 4:
            return 'PUSH fill or copy', b
        if o == 0xED and o2 in (0xB0, 0xB8, 0xA0, 0xA8):
            return 'block copy', b
        if o in (0xCD, 0xC3):
            t = _word(mem, b + 1)
            if _blits(mem, t):
                return 'PUSH fill or block copy (called)', t
            if o == 0xC3:
                return None
        if o in (0xC9, 0x18):
            return None
        b += length(mem, b)
    return None


def delays(mem, code, ahead=24):
    """code: start addresses of executed instructions. -> [(delay address, what follows, follow address)]: a
    calibrated wait (LD B,n then DJNZ to itself, or LD BC,nn counted down to zero) followed within `ahead` bytes by
    a PUSH run (a PUSH fill or copy) or a block copy (LDIR / LDI run), there or in the routine it calls next. A wait
    that is its own routine (it returns at once) is judged at each CALL to it."""
    out, code = [], set(code)
    calls = None
    for a in sorted(code):
        op, o1, o2, o3 = (mem[(a + i) & 0xFFFF] for i in range(4))
        if op == 0x10 and o1 == 0xFE and mem[(a - 2) & 0xFFFF] == 0x06:
            end, start = a + 2, a - 2                     # LD B,n; DJNZ $
        elif op == 0x0B and (o1, o2) in ((0x78, 0xB1), (0x79, 0xB0)) and o3 == 0x20 and mem[(a - 3) & 0xFFFF] == 0x01:
            end, start = a + 5, a - 3                     # LD BC,nn; DEC BC; LD A,B; OR C; JR NZ
        else:
            continue
        got = _after_delay(mem, end, ahead)
        if got:
            out.append((start, got[0], got[1]))
        elif mem[end & 0xFFFF] == 0xC9:                   # a wait routine: look after each CALL to it
            if calls is None:
                calls = [c for c in code if mem[c] == 0xCD]
            for c in calls:
                if _word(mem, c + 1) == start:
                    got = _after_delay(mem, c + 3, ahead)
                    if got:
                        out.append((start, got[0] + ' after the CALL at 0x%04X' % c, got[1]))
    return out


# --- self-modifying code census -----------------------------------------------------------------------------------
class SmcTracker:
    """simrun hooks for the survey's pass: the last instruction that wrote each address, and which addresses later ran
    as instructions after being written. census(mem, flags) lists writes into executed code with their writers."""

    def __init__(self):
        self.last = [-1] * 0x10000                     # address -> pc of the last write (CPU view; -1 never written)

    def on_write(self, a, v, pc, mem):
        if a >= 0x5B00:
            self.last[a] = pc

    def census(self, mem, executed, top=12):
        """executed(addr) -> an instruction started there. -> [(instruction address, written byte offset, writer pc,
        'opcode' | 'operand')] for written bytes inside executed instructions (not the writer's own bytes); the writer is
        the last one seen. 'opcode': the write changes which instruction runs there (a prefix or opcode byte: a switch
        such as NOP / RET / JR planted over code); 'operand': it changes a value, address or displacement."""
        out = []
        for a in range(0x5B00, 0x10000):
            pc = self.last[a]
            if pc < 0 or pc <= a <= pc + 3:
                continue
            for s in range(a - 3, a + 1):
                if executed(s) and s + length(mem, s) > a:
                    out.append((s, a - s, pc, 'opcode' if a - s in opcode_offsets(mem, s) else 'operand'))
                    break
        out.sort()
        return out[:top * 8]


def opcode_offsets(mem, a):
    """Offsets inside the instruction at `a` that select the instruction (prefixes and opcode), not its operands."""
    op, o2 = mem[a & 0xFFFF], mem[(a + 1) & 0xFFFF]
    if op in (0xDD, 0xFD):
        return (0, 1, 3) if o2 == 0xCB else (0, 1)
    if op in (0xCB, 0xED):
        return (0, 1)
    return (0,)


def selfcheck():
    """Planted code for every signature -> failures."""
    bad = []

    def m(code, at=0x8000):
        mem = [0] * 0x10000
        mem[at:at + len(code)] = list(code)
        return mem
    want = lambda c, w: bad.append(w) if not c else None
    # a prefix that does nothing (DD DD, FD FD: 1 byte), in the middle and as the last byte of memory
    for at, code in ((0x8000, b'\xdd\xdd\xc9'), (0xFFFF, b'\xfd')):
        mem = m(code, at)
        mem[0] = 0xFD
        try:
            walk(mem, at)
        except IndexError:
            bad.append('codescan: walk over a prefix that does nothing at 0x%04X' % at)
    # lengths
    mem = m(bytes.fromhex('ed5b0080dd7e05fdcb0346dd210000310000220080ed7300803a0080'))
    got, a = [], 0x8000
    while a < 0x8000 + 28:
        got.append(length(mem, a))
        a += got[-1]
    want(got == [4, 3, 4, 4, 3, 3, 4, 3], 'codescan: lengths %r' % got)
    # roles
    text = bytes.fromhex('fe20 3810 6f 2600 29 29 29 110000 19 0608 7e 12 23 14 10fa c9'.replace(' ', ''))
    f = features(m(text), 0x8000)
    want(role(f, {'pixel_bytes': 800, 'calls': 100})[0] == 'character printer', 'codescan: text printer %r' % (f,))
    sp = bytes.fromhex('ed730080 f9 0603' + 'd1 7e a3 b2 77 2c' * 3 + '10f0 ed7b0080 c9')
    want(role(features(m(sp.replace(b' ', b'')), 0x8000), {'pixel_bytes': 900, 'calls': 9})[0] == 'figure plotter', 'codescan: SP-stream plotter')
    xor = bytes.fromhex('0610 1a ae 77 13 24 10fa c9')
    r = role(features(m(xor), 0x8000), {'pixel_bytes': 160, 'calls': 10})
    want(r[0] == 'figure plotter' and 'XOR' in r[1], 'codescan: XOR plotter %r' % (r,))
    fill = bytes.fromhex('af 210040 110140 01ff17 77 edb0 c9')
    want(role(features(m(fill), 0x8000), {'pixel_bytes': 6144, 'block_copy_bytes': 6143, 'calls': 1})[0] == 'rectangle filler', 'codescan: fill')
    for hexs, want_role in (('210040 75 110140 01ff17 edb0 c9', 'rectangle filler'),        # LD (HL),L, three loads before LDIR
                            ('77 210080 110040 010018 edb0 c9', 'screen copier')):         # a store, then HL reloaded: a copy
        got_role = role(features(m(bytes.fromhex(hexs.replace(' ', ''))), 0x8000), {'pixel_bytes': 6144, 'block_copy_bytes': 6143, 'calls': 1})
        want(got_role[0] == want_role, 'codescan: fill seed %s: %r' % (hexs, got_role))
    cp = bytes.fromhex('210080 110040 010018 edb0 c9')
    want(role(features(m(cp), 0x8000), {'pixel_bytes': 6144, 'block_copy_bytes': 6144, 'calls': 1})[0] == 'screen copier', 'codescan: copier')
    unr = bytes.fromhex('1a772c1c' * 10 + 'c9')
    want(role(features(m(unr), 0x8000), {'pixel_bytes': 320, 'calls': 10})[0] == 'screen copier', 'codescan: unrolled copy')
    want(role(features(m(bytes.fromhex('3e05 c9')), 0x8000), {'pixel_bytes': 50, 'calls': 5})[0] == 'unknown', 'codescan: no signature is not unknown')
    want(role(features(m(bytes.fromhex('c9')), 0x8000), {'attr_bytes': 9, 'calls': 9})[0] == 'attribute writer', 'codescan: attribute writer')
    # a picture moved by a dot where it stands (ATV Simulator 0x6DC1) is no figure; one shifted in a buffer and put on the screen is
    for hexs, want_role in (('cb16 1a 17 12 23 13 c9', 'scroller'), ('ed67 2c c9', 'scroller'), ('cb1e 7e ae 12 23 13 c9', 'figure plotter'),
                            ('1a cb3f cb19 77 23 13 71 c9', 'figure plotter')):
        got_role = role(features(m(bytes.fromhex(hexs.replace(' ', ''))), 0x8000), {'pixel_bytes': 42240, 'calls': 10560})
        want(got_role[0] == want_role, 'codescan: moved in place, %s: %r' % (hexs, got_role))
    # an XOR slot plotter on a POP row table draws 576 bytes a call: a figure plotter, never a screen copier
    slot = bytes.fromhex('ed730080 310060 0610' + ('e1' + '1aae772c13' * 3) * 2 + '10dd ed7b0080 c9')
    r = role(features(m(slot), 0x8000), {'pixel_bytes': 5760, 'calls': 10})
    want(r[0] == 'figure plotter' and 'XOR' in r[1] and 'row address table' in r[1], 'codescan: XOR slot plotter on a POP table %r' % (r,))
    # addresses popped off a list, bytes copied from them: a copier; the popped word stored as graphic, or OR-ed in: a plotter still
    for hexs, w in (('1a7724' * 2, 'screen copier'), ('1ab67724' * 2, 'figure plotter'), ('732c722c', 'figure plotter')):
        code = bytes.fromhex('ed730080 310060 0608' + ('d1' + hexs) * 4 + '10' + '%02x' % (-(len(('d1' + hexs) * 4) // 2 + 2) & 255) + 'ed7b0080 c9')
        r = role(features(m(code), 0x8000), {'pixel_bytes': 640, 'calls': 10})
        want(r[0] == w, 'codescan: POP list %s -> %r' % (hexs, r))
    # refs: every operand form, and a self-modifying operand
    mem = m(bytes.fromhex('3a3412 323412 2a3412 223412 313412 ed5b3412 ed733412 dd2a3412 fd223412 cd3412 213412'), 0x9000)
    mem[0x1232:0x1236] = [0x3E, 0, 0, 0]
    kinds = [k for _, k, _ in refs(mem, 0x1234, lo=0x4000)]
    want(kinds == ['data read', 'data write', 'data read', 'data write', 'stack load', 'data read', 'data write', 'data read',
                   'data write', 'code ref', 'immediate'], 'codescan: refs kinds %r' % kinds)
    mem2 = m(bytes.fromhex('3e00 c9'), 0x9000)
    smc = refs(mem2, 0x9001, lo=0x4000, executed=lambda a: a == 0x9000)
    want([k for _, k, _ in smc] == ['self-modifying operand'], 'codescan: self-modifying operand %r' % smc)
    # R
    for code, w in (('ed5ff8', 'flag'), ('ed5fa7f0', 'flag'), ('ed5fcb7f', 'flag'), ('ed5fe607', 'random'), ('ed5f32', 'other'),
                    ('ed5f3e00', 'dead'), ('ed5faf', 'dead')):
        got = r_use(m(bytes.fromhex(code)), 0x8000)
        want(got == w, 'codescan: R use %s -> %s' % (code, got))
    # unwind: POP HL; PUSH HL; AND A; SBC HL,DE; RET NC; POP HL; JR back
    uw = m(bytes.fromhex('e1 e5 a7 ed52 d0 e1 18f7'.replace(' ', '')))
    want(unwinds(uw, [0x8000 + i for i in (0, 1, 2, 3, 5, 6, 7)]) == [0x8000], 'codescan: stack unwind %r' % unwinds(uw, [0x8000]))
    want(not unwinds(m(bytes.fromhex('e1 c9'.replace(' ', ''))), [0x8000]), 'codescan: a plain POP; RET is no unwind')
    # beam-chase delay: LD B,150; DJNZ $; LD SP,nn; PUSH x8
    dl = m(bytes.fromhex('0696 10fe 310058'.replace(' ', '') + 'e5' * 8))
    want([x[1] for x in delays(dl, [0x8000, 0x8002])] == ['PUSH fill or copy'], 'codescan: beam delay %r' % delays(dl, [0x8002]))
    dl = m(bytes.fromhex('010a00 0b 78 b1 20fb c9 cd0080 cd2080'.replace(' ', '')) + bytes(17) + bytes.fromhex('edb0c9'))
    got = delays(dl, [0x8000, 0x8003, 0x8009, 0x800C])
    want([(x[0], x[2]) for x in got] == [(0x8000, 0x8020)] and 'CALL at 0x8009' in got[0][1], 'codescan: a wait routine before a copy %r' % got)
    want(not delays(m(bytes.fromhex('0696 10fe c9'.replace(' ', ''))), [0x8002]), 'codescan: a delay with nothing after it')
    want(beeper(m(bytes.fromhex('0650 ee10 d3fe 10fa c9'.replace(' ', ''))), 0x8000), 'codescan: beeper')
    want(not beeper(m(bytes.fromhex('3e02 d3fe c9'.replace(' ', ''))), 0x8000), 'codescan: a border OUT read as a beeper')
    pr = m(bytes.fromhex('dbfb d3fb d3fe c9'.replace(' ', '')))
    want(printer_sites(pr, [0x8000, 0x8002, 0x8004]) == [0x8000, 0x8002], 'codescan: ZX Printer port sites')
    # self-modifying census: a write into the operand of an instruction that ran
    t = SmcTracker()
    t.on_write(0x9001, 5, 0x8000, None)
    t.on_write(0x9100, 5, 0x8000, None)
    got = t.census(m(bytes.fromhex('3e00c9'), 0x9000), lambda a: a == 0x9000)
    want(got == [(0x9000, 1, 0x8000, 'operand')], 'codescan: SMC census %r' % got)
    t.on_write(0x9203, 0xC9, 0x8000, None)                  # DD CB d op: the last byte picks the bit instruction
    got = t.census(m(bytes.fromhex('ddcb0546'), 0x9200), lambda a: a == 0x9200)
    want(got == [(0x9200, 3, 0x8000, 'opcode')], 'codescan: SMC census of an opcode byte %r' % got)
    # a stack switch (save SP, load SP, RET) is no screen copier whatever was counted under it
    sw = m(bytes.fromhex('ed730090 ed7b0290 c9'.replace(' ', '')))
    want(classify(sw, 0x8000, {'block_copy_bytes': 9999, 'pixel_bytes': 9999})[1].startswith(SWITCH), 'codescan: stack switch %r' % (
        classify(sw, 0x8000, {}),))
    want(not stack_switch(m(bytes.fromhex('ed730090 310058 e5e5e5e5 c9'.replace(' ', ''))), 0x8000), 'codescan: a PUSH fill read as a switch')
    return bad


if __name__ == '__main__':
    import sys
    b = selfcheck()
    print('\n'.join(b) or 'codescan selfcheck OK')
    sys.exit(1 if b else 0)
