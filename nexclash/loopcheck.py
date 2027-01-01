"""Closed-loop checks: cheap automatic checks for the fault classes past fixes found late (docs/MAINTAIN.md "Merge rule").

    python -m nexclash.loopcheck coverage SNAPSHOT [--executed survey.json ...] [--writers survey.json]
    python -m nexclash.loopcheck hookspan SNAPSHOT BUILD.nex [--executed survey.json ...] [--sites ENGINE]
    python -m nexclash.loopcheck parity [--nxc NXC_CHECKOUT [--write]]      shipped patches against main's builds
    python -m nexclash.loopcheck same SHIPPED.nxc MADE.nxc                  what differs outside the build: trainers, targets, tables
    python -m nexclash.loopcheck tape                                       every tape-start engine has delivery_tests
    python -m nexclash.loopcheck release PATCH.nxc [--folder F] | --nxc NXC_CHECKOUT
    python -m nexclash.loopcheck merge-guard [--base REF] [--head REF]      the branch holds current main
    python -m nexclash.loopcheck findings [looked | add | answer | check]   what was found wrong, a file a game; the overview by class (nexclash/findings.py)
    python -m nexclash.loopcheck rules                                      the CI part (tape, parity on recorded hashes, findings, workflow)
    python -m nexclash.loopcheck --selfcheck                                each check FAILS a planted fault, PASSES a clean case

A check never passes for lack of data: what no run or table covers is listed as UNPROVEN, never as "nothing found".
Every check works without a recording: the runs are the union of what exists (a recording's survey, a free run
`survey --frames N`, the machine's recording, attract mode), and the static reach of the snapshot's own code from them
(or from the start PC when there is no run at all).
  coverage   screen writers (an instruction naming a screen address, or a CALL / JP to a routine the runs saw write the
             screen) in code statically reachable from the runs that no run executed: each UNPROVEN, with its address.
  hookspan   a hook's displaced bytes (the build's RAM against the snapshot's) hold no CALL / JP / JR / DJNZ target nor a
             sites-table entry, except the hook's own first byte (Head Over Heels, 2026-12-20: a 3-byte JP over a
             2-byte LD E,0 put its address byte at the fill entry A279; no recording reached its caller).
  parity     each shipped .nxc's base build (INF1 nex_md5) is a build of main (a record's or rework's outputs), or its
             entry in docs/nxc_shipped.json names the open engine PR it came from (`open_pr`) or why (`known`).
             CI reads docs/nxc_shipped.json alone; `--nxc DIR` reads a checkout of jattree/nxc (read-only), `--write`
             refreshes the file. The build is not all of a patch: the file also holds a digest of its trainers and of its
             packaging (targets, sizes of the tape and site tables, options). One that changed while the build did not is a fix
             made in the patch alone (Gunfright 1.3's trainers): it fails until the entry says where main has it (`in_main`).
  tape       an engine that makes a tape start (TAP1: a `tape_start` function, `outputs['tape']`, a *_tape_start.z80
             name) defines delivery_tests in its game's modules (docs/ENGINE_CONTRACT.md).
  release    the path from the card's top (nxc/FOLDER/FILE) of the patch and of each target is at most PATH_MAX
             characters, and the patch says where the target dump is found (a target's ZXDB entry or source).
Known offenders on main are listed in docs/loop_open.json (shrink-only: a fixed one must leave the list). A hook-span hit
proven never to run as code (bytes and game states, the evidence in the entry) is listed under hookspan_harmless.
Development only: no game imports it (no record depends on it); reads bytes, runs no game code.
"""
import argparse
import ast
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPEN_FILE = os.path.join(ROOT, 'docs', 'loop_open.json')
SHIPPED_FILE = os.path.join(ROOT, 'docs', 'nxc_shipped.json')
PATH_MAX = 190                      # characters from the card's top (the installer's limit, jattree/nxc #65)
LOOP_SPAN = 64                      # a JR / DJNZ this close after a hook span, back into it, closes the loop the hook replaced
RELS = (0x10, 0x18, 0x20, 0x28, 0x30, 0x38)
SCREEN = (0x4000, 0x5B00)           # pixels + attributes
REACH_LIMIT = 60000                 # instructions followed by the static reach

# --- Z80 decoding (codescan's lengths; branches and ends) ----------------------------------------------------------
JR = (0x10, 0x18, 0x20, 0x28, 0x30, 0x38)
JPS = (0xC3,) + tuple(range(0xC2, 0x100, 8))
CALLS = (0xCD,) + tuple(range(0xC4, 0x100, 8))
ENDS = (0xC9, 0x18, 0xC3, 0xE9)


def _length(mem, a):
    from .codescan import length
    return length(mem, a)


def _word(mem, a):
    return mem[a & 0xFFFF] | mem[(a + 1) & 0xFFFF] << 8


def branch(mem, a):
    """-> (target or None, ends, kind) of the instruction at a: kind 'call' / 'jump' / ''; ends: no fall-through."""
    op = mem[a & 0xFFFF]
    o2 = mem[(a + 1) & 0xFFFF]
    if op in JR:
        d = o2 - 256 if o2 > 127 else o2
        return (a + 2 + d) & 0xFFFF, op == 0x18, 'jump'
    if op in JPS:
        return _word(mem, a + 1), op == 0xC3, 'jump'
    if op in CALLS:
        return _word(mem, a + 1), False, 'call'
    ends = op in ENDS or (op == 0xED and o2 in (0x45, 0x4D)) or (op in (0xDD, 0xFD) and o2 == 0xE9)
    return None, ends, ''


def screen_ref(mem, a):
    """The screen address the instruction at a names as a pointer or a store, or None: LD rr,nn / LD IX|IY,nn / LD SP,nn
    and LD (nn),A|HL|rr with nn in the screen (a pixel or attribute writer's set-up)."""
    op, o2 = mem[a & 0xFFFF], mem[(a + 1) & 0xFFFF]
    if op in (0x01, 0x11, 0x21, 0x31, 0x22, 0x32):
        n = _word(mem, a + 1)
    elif op in (0xDD, 0xFD) and o2 in (0x21, 0x22):
        n = _word(mem, a + 2)
    elif op == 0xED and o2 in (0x43, 0x53, 0x63, 0x73):
        n = _word(mem, a + 2)
    else:
        return None
    return n if SCREEN[0] <= n < SCREEN[1] else None


# --- runs: executed flags from survey.json (the flat index of trialchecks.ran) ---------------------------------------
def ran_flags(executed_lists, is128=False, top=0):
    """64K flags of the view (0xC000+ = bank `top` on 128K) that any run executed. executed_lists: survey.json
    `executed` lists ([[lo, hi]] of the flat index: 0-0xBFFF, then 8 banks of 16K on 128K)."""
    f = bytearray(0x10000)
    for ex in executed_lists:
        for lo, hi in ex or []:
            for i in range(max(0, lo), min(hi + 1, 0xC000 + 8 * 0x4000 if is128 else 0x10000)):
                if i < 0xC000 or not is128:
                    f[i] = 1
                elif (i - 0xC000) // 0x4000 == top:
                    f[0xC000 + (i - 0xC000) % 0x4000] = 1
    return f


def _starts(mem, flags):
    """Instruction starts inside the executed ranges (decoded from each range's first byte)."""
    out, a = [], 0x4000
    while a < 0x10000:
        if flags[a]:
            while a < 0x10000 and flags[a]:
                out.append(a)
                a += _length(mem, a)
        else:
            a += 1
    return out


class Ram(bytearray):
    """The 64K view as paged, with the 128K's eight banks behind 0xC000 (banks: {n: 16K}, None on 48K or not known)."""
    banks = None


def step(mem, a, regs):
    """The constants a straight run of code holds, for the 128K's paging port: regs (A, B, C), each a value or None.
    -> (regs after the instruction at a, the value it writes to 7FFD: False none, None not known)."""
    A, B, C = regs
    op, o2 = mem[a], mem[(a + 1) & 0xFFFF]
    r = {0: B, 1: C, 7: A}
    keep = lambda **k: (k.get('A', A), k.get('B', B), k.get('C', C))        # noqa: E731
    paged = lambda b, c: b is not None and c is not None and b & 0xC0 == 0x40 and not c & 2     # noqa: E731
    if op == 0x01:
        return (A, mem[(a + 2) & 0xFFFF], o2), False
    if op in (0x06, 0x0E, 0x3E):
        return keep(**{{0x06: 'B', 0x0E: 'C', 0x3E: 'A'}[op]: o2}), False
    if 0x40 <= op < 0x80 and op != 0x76:
        d = {0: 'B', 1: 'C', 7: 'A'}.get(op >> 3 & 7)
        return keep(**{d: r.get(op & 7)}) if d else regs, False
    if op in (0xAF, 0x97):
        return keep(A=0), False
    if op in (0xE6, 0xEE, 0xF6):
        return keep(A=None if A is None else A & o2 if op == 0xE6 else A ^ o2 if op == 0xEE else A | o2), False
    if op == 0xD3:
        return regs, A if paged(A, o2) else False
    if op == 0xED:
        if o2 & 0xC7 == 0x41 and paged(B, C):
            return regs, 0 if o2 == 0x71 else r.get(o2 >> 3 & 7)
        if o2 & 0xC7 == 0x40:
            d = {0: 'B', 1: 'C', 7: 'A'}.get(o2 >> 3 & 7)
            return keep(**{d: None}) if d else regs, False
        if o2 == 0x4B or o2 >= 0xA0:
            return keep(B=None, C=None), False
        return regs if o2 & 0xCF in (0x42, 0x43, 0x4A, 0x4B, 0x41, 0x49) or o2 in (0x46, 0x47, 0x4F, 0x56, 0x5E) else keep(A=None), False
    if op == 0xCB:
        d = {0: 'B', 1: 'C', 7: 'A'}.get(o2 & 7)
        return keep(**{d: None}) if d and not 0x40 <= o2 < 0x80 else regs, False
    if op in (0xDD, 0xFD):
        return regs if o2 in (0x21, 0x22, 0x23, 0x2A, 0x2B, 0x34, 0x35, 0x36, 0xE1, 0xE5, 0xF9) or o2 & 0xCF == 9 or o2 >> 3 == 14 \
            else (None, None, None), False
    if op & 0xC7 == 0xC7 or op in CALLS or op == 0xD9:
        return (None if op != 0xD9 else A, None, None), False
    if op in (0x03, 0x04, 0x05, 0x0B, 0x0C, 0x0D, 0x10, 0xC1):
        return keep(**{k: None for k in {0x04: 'B', 0x05: 'B', 0x10: 'B', 0x0C: 'C', 0x0D: 'C'}.get(op, 'BC')}), False
    if op in (0x07, 0x08, 0x0A, 0x0F, 0x17, 0x1A, 0x1F, 0x27, 0x2F, 0x3A, 0x3C, 0x3D, 0xF1, 0xDB, 0xC6, 0xCE, 0xD6, 0xDE) or \
            0x80 <= op < 0xB8 and op not in (0xA7, 0xB7):
        return keep(A=None), False
    return regs, False


def _banks_after(view, t, bank, regs, memo, deep=6):
    """The banks at 0xC000 a routine called at t may return with (a set; None in it: not known). A routine that pages nothing: {bank}."""
    if t < 0x4000 or not deep:
        return {bank}
    k = t, bank, regs
    if k not in memo:
        memo[k] = {bank}                            # a routine that calls itself
        seen, out, todo = set(), set(), [(t, bank, regs)]
        while todo and len(seen) < 400:
            a, b, r = todo.pop()
            while 0x4000 <= a < 0x10000 and (a, b) not in seen and len(seen) < 400:
                mem = view(b if a >= 0xC000 else None)
                if mem is None:
                    out.add(None)
                    break
                seen.add((a, b))
                to, ends, kind = branch(mem, a)
                r, page = step(mem, a, r)
                b = b if page is False else page if page is None else page & 7
                n = (a + _length(mem, a)) & 0xFFFF
                if kind == 'jump':
                    todo.append((to, b, r))
                elif kind == 'call':
                    more = _banks_after(view, to, b, r, memo, deep - 1)
                    todo += [(n, x, r) for x in more if x != b]
                    if b not in more:
                        break
                elif ends or mem[a] & 0xC7 == 0xC0:             # a return, conditional too
                    out.add(b)
                if ends:
                    break
                a = n
        memo[k] = out or {bank}
    return memo[k]


def reach(mem, seeds, flags, limit=REACH_LIMIT, top=None, ran=None, data=None, stopped=None):
    """Static reach over RAM from seeds: fall-through and every branch / call target, up to RET / JP / JR / JP (HL).
    -> (seen {instruction address: source that reached it (None: a seed)}, targets {target: [sources]} of every branch seen,
    maybe {target: [sources]}, other {(bank, address): source}).
    top (128K: the bank at 0xC000 in mem; None: 48K, nothing is paged): the code's own OUT to 7FFD is followed, in the
    routines it calls too, and code at 0xC000+ is read in the bank then paged (mem.banks, Ram). Seen, targets: what is in mem's
    view. Other: code of the other banks (source False: the bank's bytes are not at hand, not followed). Maybe: branches
    whose bank is not known (paged from a variable), read in mem's own bank and never a proof. ran {(bank, address)}
    (_ran_banks): where the runs show the other banks, and not mem's own, at a target, those are followed.
    data(bank, address): the runs used that byte as data and never as code (a table, a texture, the screen). A path that comes to
    one is no code path (a jump whose bank or target was misread): it ends there, and stopped (a set) gets the address."""
    seen, targets, maybe, other, memo = {}, {}, {}, {}, {}
    banks = getattr(mem, 'banks', None)
    views = {None: mem, top: mem}

    def view(b):
        if b not in views and banks:
            views[b] = bytes(mem[:0xC000]) + bytes(banks[b])
        return views.get(b)
    done, sure = set(), set()                       # (address, bank, in doubt); addresses reached without doubt
    cap = limit if top is None else 4 * limit
    for s in (reversed(seeds) if top is None else seeds):
        if top is not None and s in sure:
            continue                                # reached from an earlier seed, with the bank its path pages
        todo = [(s, None, top, (None,) * 3, False)]
        while todo and len(done) < cap:
            a, src, bank, regs, doubt = todo.pop()
            while 0x4000 <= a < 0x10000 and len(done) < cap:
                high = a >= 0xC000 and top is not None
                doubt = doubt or high and bank is None
                key = (a, bank, doubt)
                if key in done or (a, bank, False) in done:
                    break
                done.add(key)
                m = view(bank if high else None)
                if data is not None and data(bank if high and bank is not None else top, a):
                    if stopped is not None:
                        stopped.add((bank if high else None, a))
                    break
                if high and bank not in (None, top):
                    other[bank, a] = src if m is not None else False
                    if m is None:
                        break
                else:
                    seen.setdefault(a, src)
                if not doubt:
                    sure.add(a)
                t, ends, kind = branch(m, a)
                nxt = [bank]
                if top is not None:
                    regs, page = step(m, a, regs)
                    if page is not False:
                        nxt = [page if page is None else page & 7]
                if t is not None:
                    into = nxt
                    if top is not None and t >= 0xC000 and a < 0xC000 and ran:
                        there = [b for b in range(8) if (b, t) in ran]
                        into = there if there and top not in there and bank == top else nxt
                    for b in into:
                        unsure = doubt or top is not None and t >= 0xC000 and b is None
                        if t < 0xC000 or b in (None, top):
                            (maybe if unsure else targets).setdefault(t, []).append(a)
                        if t >= 0x4000:
                            todo.append((t, a, b, regs, unsure))
                    if kind == 'call' and top is not None:
                        nxt = list(_banks_after(view, t, nxt[0], regs, memo))
                if ends:
                    break
                src, a = a, (a + _length(m, a)) & 0xFFFF
                todo += [(a, src, b, regs, doubt) for b in nxt[1:]]
                bank = nxt[0]
    return seen, targets, {t: x for t, x in maybe.items() if t not in targets}, other


def _ran_banks(executed_lists):
    """{(bank, address)} at 0xC000+ the runs executed, from the flat index of a 128K survey."""
    return {((i - 0xC000) // 0x4000, 0xC000 + (i - 0xC000) % 0x4000)
            for ex in executed_lists for lo, hi in ex or [] for i in range(max(0xC000, lo), min(hi + 1, 0xC000 + 8 * 0x4000))}


def writer_entries(js_list):
    """Routines the runs saw write the screen (survey.json `routines`, pixel or attribute bytes)."""
    out = set()
    for js in js_list:
        for r in (js or {}).get('routines') or []:
            if isinstance(r.get('routine'), int) and r['routine'] >= 0x4000 and (r.get('pixel_bytes') or r.get('attr_bytes')):
                out.add(r['routine'])
    return out


def coverage(mem, executed_lists, is128=False, top=0, writers=(), pc=None, labels=(), starts=None, data=None):
    """Check 2. The union of the runs, the static reach from them, and the screen writers in that reach no run executed.
    -> {'runs', 'executed', 'reach_unrun', 'unproven': [{'at', 'kind', 'text'}], 'status'}.
    starts: the addresses (in mem's view) where an instruction ran and has not been written since (a survey's own pass
    knows them: memscan.Scanner EXEC and not stale). With them nothing is decoded from a guess: the executed ranges of
    survey.json are filled over operand gaps and still flag code that ran once and is data now (start-up code under a
    table, the other program of an overlay), and decoding those bytes sends the reach into data.
    data: reach()'s test for bytes the runs used as data; where it ended a path is counted in the status, never dropped unsaid."""
    if starts is None:
        flags = ran_flags(executed_lists, is128, top)
        first = _starts(mem, flags)
    else:
        first = sorted(a for a in starts if 0x4000 <= a < 0x10000)
        flags = bytearray(0x10000)
        for a in first:
            for k in range(_length(mem, a)):
                flags[(a + k) & 0xFFFF] = 1
    executed = sum(flags[0x4000:])
    ran = _ran_banks(executed_lists) if is128 else set()
    stopped = set()
    elsewhere = {t for _, t in ran}         # 0xC000+: ran in some bank. flags has the view's bank alone
    seeds = []
    for a in first:
        t, _, kind = branch(mem, a)
        if t is not None and t >= 0x4000 and not flags[t] and not (a < 0xC000 and t in elsewhere):
            # (a CALL from fixed memory into 0xC000+ that ran with another bank paged is run code there, not unrun
            # code in the view's bank: followed here, the reach decoded that bank's tables as instructions)
            seeds.append(t)
        if kind == 'call' or (t is not None and not branch(mem, a)[1]):
            n = (a + _length(mem, a)) & 0xFFFF
            if not flags[n]:
                seeds.append(n)
    if not executed and pc is not None and pc >= 0x4000:
        seeds.append(pc)                    # no run at all: the start PC is the only fact
    seen, _, _, other = reach(mem, seeds, flags, top=top if is128 else None, ran=ran, data=data, stopped=stopped)
    unrun = [(None, a) for a in sorted(seen) if not flags[a]] + sorted(k for k in other if k not in ran)
    writers = set(writers)
    out, unread, last = [], 0, None
    for b, a in unrun:
        if b is None:
            m = mem
        elif getattr(mem, 'banks', None):
            m = bytes(mem[:0xC000]) + bytes(mem.banks[b]) if b != last else m
        else:
            unread += 1                     # that bank's bytes are not at hand
            continue
        last = b
        where = '' if b is None else ' in bank %d' % b
        n = screen_ref(m, a)
        if n is not None:
            out.append({'at': a, 'kind': 'screen address', 'text': 'names 0x%04X (screen)%s' % (n, where)})
        t, _, kind = branch(m, a)
        if t in writers:
            out.append({'at': a, 'kind': 'caller', 'text': '%s 0x%04X (a screen writer the runs saw)%s' % ('CALL' if kind == 'call' else 'JP', t, where)})
    if not executed and not seeds:
        status = 'UNPROVEN: no run data and no start PC in RAM: nothing is covered'
    elif not executed:
        status = 'UNPROVEN: no run data: %d instruction(s) reached statically from the start PC, none proven' % len(unrun)
    else:
        status = ('UNPROVEN %d screen writer(s) / caller(s) never ran' % len(out) if out else
                  'covered: no never-run screen writer in the static reach of the runs (%d instructions never ran; '
                  'code outside that reach is not analysed)' % len(unrun))
    if unread:
        status += '; %d call(s) into a bank paged there and not read' % unread
    if stopped:
        status += '; %d path(s) ended at bytes the runs used as data (first %s)' % (len(stopped), ', '.join(
            '0x%04X%s' % (a, '' if b is None else ' in bank %d' % b) for b, a in sorted(stopped, key=str)[:3]))
    return {'runs': list(labels) or ['%d run(s)' % len(executed_lists)], 'executed': executed, 'reach_unrun': len(unrun),
            'unproven': out, 'status': status}


def coverage_lines(res, cap=12):
    """The survey.md / report lines of coverage(): never 'nothing found' without saying what was covered."""
    u = res['unproven']
    lines = ['COVERAGE: runs %s; %d bytes executed; %d instruction(s) statically reached that no run executed. %s' % (
        ', '.join(res['runs']), res['executed'], res['reach_unrun'], res['status'])]
    if u:
        lines.append('  UNPROVEN: ' + ', '.join('0x%04X %s' % (x['at'], x['text']) for x in u[:cap]) +
                     (', ... (%d more)' % (len(u) - cap) if len(u) > cap else '') +
                     '. No check proves them: a run that reaches them (a recording, a free run, attract mode) or a unit test.')
    return lines


# --- hook spans ----------------------------------------------------------------------------------------------------
def changed_spans(orig, patched, lo=0x4000, hi=0x10000, skip=()):
    """[(first, last)] of the bytes patched differs in, a gap of one or two equal bytes joined (a JP whose address byte
    equals the original's). skip: addresses not compared (the start-up tail)."""
    out = []
    for a in range(lo, hi):
        if orig[a] != patched[a] and a not in skip:
            if out and a - out[-1][1] <= 3:
                out[-1][1] = a
            else:
                out.append([a, a])
    return [tuple(x) for x in out]


def hook_spans(orig, patched, skip=()):
    """Check 3's spans: [(start, end)] displaced bytes [start, end) of each changed span that is a branch in the build
    (JP / CALL / JR, conditional too, or a CALL / JP whose operand only changed), end = the end of the original instruction
    holding the last changed byte. Other changed spans (data) are not hooks."""
    out = []
    for s, e in changed_spans(orig, patched, skip=skip):
        if patched[s - 1] == orig[s - 1] and patched[s - 1] in JPS + CALLS and e <= s + 1:
            s -= 1                                     # CALL X -> CALL Y: the operand changed, the opcode did not
        if patched[s] not in JPS + CALLS + JR:
            continue
        a = s
        while a <= e:
            a += _length(orig, a)
        out.append((s, a))
    return out


REPLACED = '- Replaced loop:'       # a notes line: a hook at 0xA runs the game's whole loop 0xA-0xB itself and goes on elsewhere
REPLACED_FORM = '`- Replaced loop: 0xA-0xB: <why the build never comes back into it, 5 words or more>`'


def replaced_loops(notes):
    """The notes' `- Replaced loop:` lines -> ([(first, last)], [problem])."""
    loops, bad = [], []
    for line in notes.splitlines():
        if line.startswith(REPLACED):
            m = re.fullmatch(r'\s*0x([0-9A-Fa-f]{4})-0x([0-9A-Fa-f]{4}):\s*(\S.*)', line[len(REPLACED):])
            if not m or int(m[1], 16) >= int(m[2], 16) or len(m[3].split()) < 5:
                bad.append('%s: write it as %s' % (line[:60], REPLACED_FORM))
            else:
                loops.append((int(m[1], 16), int(m[2], 16)))
    return loops, bad


def _outside(targets, first, last):
    """Branches from outside a declared loop to a place inside it other than its first byte: [(target, source)]."""
    return [(t, x) for t, srcs in sorted(targets.items()) if first < t <= last for x in srcs if not first <= x <= last]


def hookspan(orig, patched, executed_lists=(), is128=False, top=0, entries=(), pc=None, skip=(), loops=()):
    """Check 3. -> {'spans', 'fail': [text], 'unproven': [text], 'status'}: a branch target (from the static reach of the
    runs, or of the start PC) or a sites-table entry strictly inside a hook's displaced bytes FAILS; a CALL / JP byte
    pattern outside that reach (code or data?) naming such an address, a branch whose 128K bank is not known (reach), or a target only the loop closing just after the
    span branches to (the loop the hook replaces), is UNPROVEN. loops: the replaced loops the notes declare (replaced_loops):
    a branch back from inside one is UNPROVEN too, however long the loop is, when the hook starts at the loop's first byte
    and nothing outside the loop branches into it; a declared loop that is not so FAILS."""
    spans = hook_spans(orig, patched, skip=skip)
    flags = ran_flags(executed_lists, is128, top)
    seeds = _starts(orig, flags) + ([pc] if pc is not None and pc >= 0x4000 else []) + [e for e in entries if e >= 0x4000]
    seen, targets, maybe, _ = reach(orig, seeds, flags, top=top if is128 else None, ran=_ran_banks(executed_lists) if is128 else None)
    inside = {a: (s, e) for s, e in spans for a in range(s + 1, e)}
    fail, unproven, whole = [], [], {}
    for first, last in loops:
        out = _outside(targets, first, last)
        if patched[first:last + 1] == orig[first:last + 1]:
            continue                            # a build without that hook (the plain conversion): the loop runs as it was
        if first not in [s for s, _e in spans]:
            fail.append('the notes\' replaced loop 0x%04X-0x%04X: no hook starts at 0x%04X' % (first, last, first))
        elif out:
            fail.append('the notes\' replaced loop 0x%04X-0x%04X: 0x%04X outside it branches to 0x%04X inside it' % (
                first, last, out[0][1], out[0][0]))
        else:
            whole[first] = last
    for t, srcs in sorted(targets.items()):
        if t in inside:
            s, e = inside[t]
            far = [x for x in srcs if not (e <= x < e + LOOP_SPAN and orig[x] in RELS) and not s < x <= whole.get(s, s)]
            text = '0x%04X (from %s) is inside the hook at 0x%04X (displaced 0x%04X-0x%04X)' % (
                t, ', '.join('0x%04X' % x for x in (far or srcs)[:4]), s, s, e - 1)
            if far:
                fail.append(text)
            else:                               # only the loop the hook replaces jumps back in: dead once the hook takes it over
                unproven.append(text + ': only a loop just after the hook branches there (the hook must take over that '
                                'whole loop)')
    for t, srcs in sorted(maybe.items()):
        if t in inside:
            s, e = inside[t]
            unproven.append('0x%04X (from %s) is inside the hook at 0x%04X (displaced 0x%04X-0x%04X), if the bank paged there is the start\'s '
                            '(paged from a variable: not known)' % (t, ', '.join('0x%04X' % x for x in srcs[:4]), s, s, e - 1))
    for t in entries:
        if t in inside:
            s, e = inside[t]
            fail.append('sites entry 0x%04X is inside the hook at 0x%04X (displaced 0x%04X-0x%04X)' % (t, s, s, e - 1))
    for a in range(0x4000, 0xFFFD):
        if a not in seen and orig[a] in JPS + CALLS and _word(orig, a + 1) in inside and not any(s <= a < e for s, e in spans):
            s, e = inside[_word(orig, a + 1)]
            unproven.append('a CALL/JP pattern at 0x%04X (code or data: no run or static reach shows) names 0x%04X inside the '
                            'hook at 0x%04X' % (a, _word(orig, a + 1), s))
    base = 'runs + static reach (%d instructions)' % len(seen) if any(executed_lists) else \
        'static reach from the start PC and the sites entries only (%d instructions; no run data: unproven beyond it)' % len(seen)
    status = ('FAIL %d target(s) inside hook spans' % len(fail) if fail else
              'clean over %s, %d hook span(s)' % (base, len(spans)) if spans else 'UNPROVEN: no hook span found in RAM')
    return {'spans': spans, 'fail': fail, 'unproven': unproven, 'status': status}


def _ram_of_snapshot(path):
    """(RAM 0x0000-0xFFFF as paged, 128K?, the top bank, PC) of a .z80 / .szx / .sna start state (z80tonex.load_snapshot)."""
    from . import z80tonex as zt
    s = zt.load_snapshot(path)
    top = s.port7ffd & 7 if s.is128 else 0
    ram = Ram(bytes(0x4000) + bytes(s.banks[5] + s.banks[2] + s.banks[top]))
    ram.banks = s.banks if s.is128 else None
    return ram, s.is128, top, s.pc


def _ram_of_nex(path, top):
    from . import nextboot
    banks = nextboot.load_nex(path)[0]
    ram = bytearray(0x4000)
    for b in (5, 2, top):
        ram += bytearray(banks.get(b, bytes(0x4000)))
    try:
        _, ta, n = nextboot.tail_of(path)
        skip = set(range(ta, ta + n))
    except ValueError:
        skip = set()
    return ram, skip


def site_entries(engine):
    """Addresses of the sites table's code entries (names ending .entry or holding 'entry'), docs/sites/ and derived/."""
    out = []
    for p in (os.path.join(ROOT, 'docs', 'sites', engine + '.json'), os.path.join(ROOT, 'docs', 'sites', 'derived', engine + '.json')):
        if os.path.exists(p):
            for s in json.load(open(p, encoding='utf-8')).get('sites', []):
                if 'entry' in s.get('name', '') and s.get('kind', 'code') == 'code' and 'bank' not in s:
                    out.append(int(s['addr'], 0))
    return out


# --- tape starts: delivery_tests -------------------------------------------------------------------------------------
def tape_facts(src):
    """-> (makes a tape start, defines delivery_tests) of a module's source."""
    tree = ast.parse(src)
    defs = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    makes = 'tape_start' in defs
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.endswith('_tape_start.z80'):
            makes = True
        if isinstance(n, ast.Subscript) and isinstance(n.ctx, ast.Store) and isinstance(n.slice, ast.Constant) \
                and n.slice.value == 'tape' and isinstance(n.value, ast.Name) and n.value.id == 'outputs':
            makes = True
    return makes, 'delivery_tests' in defs


def tape_problems(root=ROOT, records=None):
    """Check 5: [engine module] that makes a tape start while no module of its game defines delivery_tests."""
    from .factcache import Store
    facts, store = {}, Store('loopcheck', os.path.abspath(__file__))
    for p in sorted(glob.glob(os.path.join(root, 'nexclash', '*.py'))):
        if os.path.basename(p) == 'loopcheck.py':
            continue                        # this module names the pattern
        try:
            src = open(p, encoding='utf-8').read()
            facts[os.path.basename(p)[:-3]] = store.get(lambda: tape_facts(src), src)
        except (SyntaxError, UnicodeDecodeError):
            continue
    if records is None:
        records = [json.load(open(p, encoding='utf-8')) for p in sorted(glob.glob(os.path.join(root, 'docs', 'records', '*.json')))]
    games = {}
    for r in records:
        for m in r.get('own_modules') or [r.get('engine')]:
            games.setdefault(m, set()).update(r.get('own_modules') or [r.get('engine')])
    bad = []
    for m, (makes, has) in sorted(facts.items()):
        if makes and not has and not any(facts.get(o, (0, 0))[1] for o in games.get(m, {m})):
            bad.append(m)
    return bad


# --- release hygiene -----------------------------------------------------------------------------------------------
def release_problems(nxc_bytes, folder, name, nfo=None):
    """Check 6: -> [problem]. folder / name: the patch's folder and file name under nxc/ on the card."""
    from . import nxc
    bad = []
    paths = ['nxc/%s/%s' % (folder, name)]
    tg = nxc.targets(nxc_bytes)
    for t in tg:
        paths += ['nxc/%s/%s' % (folder, f[0]) for f in t.get('files') or [(t.get('file'),)] if f and f[0]]
    for p in paths:
        if len(p) > PATH_MAX:
            bad.append('path from the card\'s top is %d characters (at most %d): %s' % (len(p), PATH_MAX, p))
    said = any(re.search(rb'(?m)^(zxdb_entry|source)=\S', t.get('text') or b'') for t in tg)
    if not said and nfo is not None:
        said = bool(re.search(r'(?im)^\s*(ZXDB|Source)\b|spectrumcomputing|tosec', nfo))
    if not said:
        bad.append('nothing says where the target dump is found (no ZXDB entry or source in the targets%s): nxc.py make --zxdb '
                   'ENTRY or --source TEXT' % (' or the .nfo' if nfo is not None else ''))
    return bad


def release_scan(nxc_dir):
    """Check 6 over a checkout of jattree/nxc (read-only): {patch path: [problem]}."""
    out = {}
    for line in open(os.path.join(nxc_dir, 'patches', 'manifest.tsv'), encoding='utf-8').read().splitlines()[1:]:
        rel = line.split('\t')[0]
        p = os.path.join(nxc_dir, 'patches', rel)
        if not os.path.exists(p):
            continue
        nfo = os.path.splitext(p)[0] + '.nfo'
        nfo = open(nfo, encoding='utf-8', errors='replace').read() if os.path.exists(nfo) else None
        folder, name = rel.rsplit('/', 1)
        b = release_problems(open(p, 'rb').read(), folder, name, nfo)
        if b:
            out[rel] = b
    return out


# --- parity ----------------------------------------------------------------------------------------------------------
def main_builds(records=None):
    """{md5: record name} of every output of every record and rework on this tree."""
    if records is None:
        records = [json.load(open(p, encoding='utf-8')) for p in sorted(glob.glob(os.path.join(ROOT, 'docs', 'records', '*.json')))]
    out = {}
    for r in records:
        for o in [r.get('outputs') or {}] + [x.get('outputs') or {} for x in r.get('rework') or [] if isinstance(x, dict)]:
            for v in o.values():
                if isinstance(v, dict) and v.get('md5'):
                    out.setdefault(v['md5'], r['name'])
    return out


PARTS = ('trainers', 'packaging')


def beside_build(d):
    """What a patch holds beside its build -> {part: value}, readable without the game: the trainers, and the packaging (the target
    dumps, the options and their rules, refused dumps, the sizes of the option sets and of the tape and site tables: those are
    sealed with the game's key)."""
    from . import nxc
    bl = nxc.blocks(d)[1]
    size = {t: sum(len(x) for u, x in bl if u == t) for t in (nxc.TAPE_TAG, b'SIT1')}
    return {'trainers': [[n, fl, [list(q) for q in k]] for fl, n, k in nxc.trainers(d)],
            'packaging': {'targets': [[t['kind'], [list(x) for x in t.get('files') or []], (t.get('text') or b'').decode('latin-1')] for t in nxc.targets(d)],
                          'options': [x.hex() for t, x in bl if t in (b'OPT1', nxc.RULES_TAG, nxc.REJECT_TAG)],
                          'option sets': [len(x) for t, x in bl if t in (nxc.SET_TAG, nxc.BIG_TAG)],
                          'tape table': size[nxc.TAPE_TAG], 'site table': size[b'SIT1']}}


def digest(v):
    return hashlib.md5(json.dumps(v, sort_keys=True).encode()).hexdigest()[:12]


def same(a, b):
    """[what differs] between two patches of one game beside their builds; a different build is said first."""
    from . import nxc
    x, y = beside_build(a), beside_build(b)
    out = []
    n = [nxc.inf1_head(d, 4096).get('nex_md5') for d in (a, b)]
    if n[0] != n[1]:
        out.append('build: %s, %s' % tuple(n))
    p, q = ({t[0]: t[1:] for t in z['trainers']} for z in (x, y))
    for k in list(p) + [k for k in q if k not in p]:
        if p.get(k) != q.get(k):
            out.append('trainer "%s": %s' % (k, 'only in the first' if k not in q else 'only in the second' if k not in p else 'other POKEs'))
    out += ['%s differ%s' % (k, 's' if k.endswith('table') else '') for k in x['packaging'] if x['packaging'][k] != y['packaging'][k]]
    return out


def older_builds(records=None):
    """{md5: 'NAME VERSION'} of the released builds a record's history lists before its newest version."""
    if records is None:
        records = [json.load(open(p, encoding='utf-8')) for p in sorted(glob.glob(os.path.join(ROOT, 'docs', 'records', '*.json')))]
    return {h['build']: '%s %s' % (r['name'], h.get('version')) for r in records
            for h in ((r.get('mark') or {}).get('history') or [])[:-1] if h.get('build')}


def shipped_from(nxc_dir):
    """[{patch, version, nex_md5, patch_md5, trainers, packaging}] of the patches in a jattree/nxc checkout's manifest (INF1 read, no game data)."""
    from . import nxc
    out = []
    for line in open(os.path.join(nxc_dir, 'patches', 'manifest.tsv'), encoding='utf-8').read().splitlines()[1:]:
        rel = line.split('\t')[0]
        p = os.path.join(nxc_dir, 'patches', rel)
        if not rel.endswith('.nxc') or not os.path.exists(p):
            continue
        d = open(p, 'rb').read()
        h = nxc.inf1_head(d, 4096)
        out.append({'patch': rel, 'version': h.get('version'), 'nex_md5': h.get('nex_md5'), 'patch_md5': hashlib.md5(d).hexdigest()})
        out[-1].update({k: digest(v) for k, v in beside_build(d).items()})
    return out


def parity(shipped, builds, older=None):
    """Check 4: -> (matched {patch: record}, open [(patch, why)], fail [(patch, why)], stale [patch]): a shipped base build
    that is no main build fails unless its entry names `open_pr` or `known`; an entry with those that now matches is
    stale (shrink-only: take the note out). older (older_builds()): a patch made from a version since replaced is open: a new
    version of a game merges before its patch can be made again."""
    matched, opened, fail, stale = {}, [], [], []
    for e in shipped:
        rec = builds.get(e.get('nex_md5') or '')
        note = e.get('open_pr') and 'open engine PR %s' % e['open_pr'] or e.get('known')
        if not rec and not note and (older or {}).get(e.get('nex_md5')):
            note = 'made from %s, since replaced: the patch is due its update' % older[e['nex_md5']]
        if rec:
            matched[e['patch']] = rec
            if note:
                stale.append(e['patch'])
        elif note:
            opened.append((e['patch'], note))
        if e.get('changed') and not e.get('in_main'):
            fail.append((e['patch'], 'its %s changed in %s, the build did not: put the change into main, then name the place in "in_main" '
                         '(`python -m nexclash.loopcheck same OLD.nxc NEW.nxc` lists it)' % (' and '.join(e['changed']), e.get('version'))))
        if rec or note:
            continue
        fail.append((e['patch'], 'shipped %s base build %s is no build of main (no record or rework output has it)' % (
            e.get('version'), e.get('nex_md5') or 'without nex_md5')))
    return matched, opened, fail, stale


def packaging_changes(rows, old):
    """Marks in rows (shipped_from) what changed beside an unchanged build since the old entries {patch: entry}; an old mark and its
    `in_main` stay while the patch is the same file."""
    for e in rows:
        o = old.get(e['patch']) or {}
        if o.get('patch_md5') == e['patch_md5']:
            e.update({k: o[k] for k in ('changed', 'in_main') if o.get(k)})
        elif o.get('nex_md5') == e['nex_md5']:
            ch = [k for k in PARTS if o.get(k) and o[k] != e[k]]
            if not o.get('in_main'):                    # an older change still not in main
                ch = [k for k in PARTS if k in ch or k in (o.get('changed') or [])]
            if ch:
                e['changed'] = ch
    return rows


def write_shipped(nxc_dir, path=SHIPPED_FILE):
    """Refresh docs/nxc_shipped.json from a checkout; a mismatch keeps its old note, or gets a dated `known` one."""
    old = {e['patch']: e for e in (json.load(open(path, encoding='utf-8')).get('patches', []) if os.path.exists(path) else [])}
    builds = main_builds()
    rows = []
    for e in packaging_changes(shipped_from(nxc_dir), old):
        o = old.get(e['patch'], {})
        if e.get('nex_md5') not in builds:
            for k in ('open_pr', 'known'):
                if o.get(k) and o.get('nex_md5') == e.get('nex_md5'):
                    e[k] = o[k]
            if not e.get('open_pr') and not e.get('known'):
                e['known'] = 'no build of main at the import (%s)' % ('no nex_md5 in INF1' if not e.get('nex_md5') else 'base build not in any record')
        rows.append(e)
    head = subprocess.run(['git', '-C', nxc_dir, 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True).stdout.strip()
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'source': 'jattree/nxc patches/manifest.tsv at %s (INF1 nex_md5; `python -m nexclash.loopcheck parity --nxc DIR --write`)'
                   % (head or 'unknown'), 'patches': rows}, f, indent=1)
        f.write('\n')
    return rows


# --- merge guard / workflow ------------------------------------------------------------------------------------------
def merge_guard(base='origin/main', head='HEAD', cwd=ROOT):
    """Check 1: None when head holds base (the branch is up to date, so CI ran on the merge result with current main),
    else why. Needs the base fetched (fetch-depth 0)."""
    r = subprocess.run(['git', 'merge-base', '--is-ancestor', base, head], cwd=cwd, capture_output=True, text=True)
    if r.returncode == 0:
        return None
    if r.returncode == 1:
        return ('%s is not in %s: main moved since the branch was made; merge main into the branch (or update it in the PR) '
                'and let CI run on that merge result (docs/MAINTAIN.md "Merge rule")' % (base, head))
    return 'git merge-base failed (%s): fetch the base first (fetch-depth: 0)' % (r.stderr.strip()[:120])


def eol_flipped(base='origin/main', cwd=ROOT):
    """Files whose line ends an editor turned (LF to CRLF or back) against the merge base: every line is a change, so every open branch conflicts, and the
    real change cannot be read. -> [file (changed lines, real ones)]; nothing when the base is not here."""
    def git(*a):
        return subprocess.run(['git', '-C', cwd, *a], capture_output=True, text=True, encoding='utf-8', errors='replace')
    top = git('merge-base', base, 'HEAD')
    if top.returncode:
        return []

    def lines(*more):
        got = {}
        for ln in git('diff', '--numstat', *more, top.stdout.strip()).stdout.splitlines():
            a, b, f = (ln.split('\t') + ['', ''])[:3]
            if a.isdigit():
                got[f] = int(a) + int(b)
        return got
    every, real = lines(), lines('--ignore-space-at-eol')
    return ['%s (%d changed lines, %d real)' % (f, n, real.get(f, 0)) for f, n in sorted(every.items()) if n > 20 and n > 4 * real.get(f, 0)]


def _github(path):
    import urllib.request
    q = urllib.request.Request('%s/repos/%s%s' % (os.environ.get('GITHUB_API_URL') or 'https://api.github.com', os.environ['GITHUB_REPOSITORY'], path),
                               headers={'Accept': 'application/vnd.github+json', 'Authorization': 'Bearer ' + os.environ.get('GITHUB_TOKEN', '')})
    with urllib.request.urlopen(q, timeout=30) as r:
        return json.load(r)


def up_to_date_rule(number, get=_github):
    """Does the repository's setting "Require branches to be up to date before merging" block PR #number, which is behind its base?
    True, False (it is off: the state of a PR behind its base reads as mergeable), or None (GitHub does not say). A CI token cannot read
    the setting itself; GitHub gives a PR the state `behind` only where it is on, so one open PR in that state proves it."""
    try:
        state = get('/pulls/%d' % number).get('mergeable_state')
        if state == 'behind':
            return True
        if state in ('clean', 'unstable', 'has_hooks'):
            return False
        for p in get('/pulls?state=open&base=main&sort=updated&direction=desc&per_page=20'):
            if p['number'] != number and get('/pulls/%d' % p['number']).get('mergeable_state') == 'behind':
                return True
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        pass
    return None


def guard_verdict(why, number, rule=up_to_date_rule):
    """-> (exit code, text). why: merge_guard()'s; number: the pull request CI runs for, else None (a push, prepush on a PC). A PR that
    is only behind main gets a notice, not a failure, while GitHub itself refuses its merge (owner, 2026-12-23); anything else fails."""
    if not why:
        return 0, None
    if number is None or 'main moved' not in why:
        return 1, why
    if rule(number):
        return 0, ('::notice title=Behind main::%s. Not a failure: this guard does not block the merge, GitHub does, by the setting '
                   '"Require branches to be up to date before merging"' % why)
    return 1, why + '. It fails because GitHub\'s setting "Require branches to be up to date before merging" is off, or could not be seen to be on'


def _pr_number():
    try:
        if os.environ.get('GITHUB_EVENT_NAME') == 'pull_request' and os.environ.get('GITHUB_REPOSITORY'):
            return json.load(open(os.environ['GITHUB_EVENT_PATH'], encoding='utf-8'))['pull_request']['number']
    except (OSError, ValueError, KeyError):
        pass
    return None


def workflow_problems(text):
    """The workflow holds checks 1 and 7: a merge-guard job (pull_request and merge_group, runs this guard) and a
    windows-latest job running doccheck, learncheck and one rebuild."""
    bad = []
    if 'merge_group' not in text:
        bad.append('checks.yml has no merge_group trigger (a merge queue runs CI on the merge result)')
    if not re.search(r'(?m)^  merge-guard:', text) or 'loopcheck merge-guard' not in text:
        bad.append('checks.yml has no merge-guard job running `python -m nexclash.loopcheck merge-guard`')
    m = re.search(r'(?ms)^  windows:\n(.*?)(?=^  \S|\Z)', text)
    if not m or 'windows-latest' not in m.group(1):
        bad.append('checks.yml has no windows-latest job')
    else:
        for need in ('doccheck.py', 'learncheck.py', 'asm2profile.py'):
            if need not in m.group(1):
                bad.append('the windows job does not run %s' % need)
    return bad


# --- known open --------------------------------------------------------------------------------------------------------
def known_open(path=OPEN_FILE):
    return json.load(open(path, encoding='utf-8')) if os.path.exists(path) else {}


def hookspan_known(slug, ko=None):
    """-> (open [target], harmless {target: evidence}) of docs/loop_open.json for one game. A hook-span hit is proven
    harmless only by bytes and game states (the evidence says which); the B1 step prints it, never fails it."""
    ko = known_open() if ko is None else ko
    return list(ko.get('hookspan', {}).get(slug, [])), dict(ko.get('hookspan_harmless', {}).get(slug, {}))


def harmless_problems(ko):
    """-> problems of docs/loop_open.json's hookspan_harmless: each entry needs evidence (bytes and states, MIN_EVIDENCE
    characters or more), a games/<game>.md to name, and must not also be listed open."""
    bad = []
    for game, entries in sorted(ko.get('hookspan_harmless', {}).items()):
        if not isinstance(entries, dict):
            bad.append('hookspan_harmless: %s: {target: evidence} expected' % game)
            continue
        opened = set(ko.get('hookspan', {}).get(game, []))
        for t, ev in sorted(entries.items()):
            if not re.fullmatch(r'0x[0-9A-F]{4}', t):
                bad.append('hookspan_harmless: %s: %s is not a 0xHHHH target' % (game, t))
            if not isinstance(ev, str) or len(ev) < MIN_EVIDENCE or 'games/%s.md' % game not in ev:
                bad.append('hookspan_harmless: %s %s: no evidence (bytes and states, %d+ characters, naming games/%s.md)'
                           % (game, t, MIN_EVIDENCE, game))
            if t in opened:
                bad.append('hookspan_harmless: %s %s is also listed open' % (game, t))
    return bad


MIN_EVIDENCE = 200


def shrink_only(kind, found, known):
    """-> problems: a found offender not in the known list fails; a listed one no longer found must leave the list."""
    found, known = set(found), set(known)
    return (['%s: %s (new; fix it, docs/loop_open.json lists only what main had)' % (kind, x) for x in sorted(found - known)] +
            ['%s: %s is fixed: take it out of docs/loop_open.json' % (kind, x) for x in sorted(known - found)])


def rules(root=ROOT):
    """The CI part: no game data, no jattree access. -> (lines, problems)."""
    lines, bad = [], []
    ko = known_open(os.path.join(root, 'docs', 'loop_open.json'))
    tp = tape_problems(root)
    bad += shrink_only('tape start without delivery_tests', tp, ko.get('tape_delivery', []))
    hb = harmless_problems(ko)
    bad += hb
    lines.append('%-4s loop: tape-start engines with delivery_tests (%d known open: %s)' % (
        'OK' if not bad else 'FAIL', len(tp), ', '.join(tp) or 'none'))
    sf = os.path.join(root, 'docs', 'nxc_shipped.json')
    if os.path.exists(sf):
        sh = json.load(open(sf, encoding='utf-8')).get('patches', [])
        m, o, f, st = parity(sh, main_builds(), older_builds())
        pb = ['parity: %s: %s' % x for x in f] + ['parity: %s matches main now: take its open_pr / known note out (shrink-only)' % x for x in st]
        bad += pb
        lines.append('%-4s loop: shipped patches = main builds: %d match, %d known open (not on main), %d new mismatch(es), %d stale note(s)' % (
            'OK' if not pb else 'FAIL', len(m), len(o), len(f), len(st)))
    else:
        bad.append('parity: docs/nxc_shipped.json is missing (UNPROVEN, never a pass)')
    from . import findings
    fb = findings.problems(root)
    bad += fb
    lines.append('%-4s loop: findings settled, a later version names what was wrong, a class of fault has a check or a task (%d games)' % (
        'OK' if not fb else 'FAIL', len(findings.files(root))))
    wf = os.path.join(root, '.github', 'workflows', 'checks.yml')
    wb = workflow_problems(open(wf, encoding='utf-8').read()) if os.path.exists(wf) else ['no .github/workflows/checks.yml']
    bad += wb
    lines.append('%-4s loop: workflow merge guard + windows job' % ('OK' if not wb else 'FAIL'))
    ef = ['line ends turned: %s: put the file\'s own back' % x for x in eol_flipped(cwd=root)]
    bad += ef
    lines.append('%-4s loop: no file with its line ends turned against the merge base' % ('OK' if not ef else 'FAIL'))
    return lines, bad


# --- selfcheck -------------------------------------------------------------------------------------------------------
def _mem(code):
    """64K memory: code {addr: bytes}."""
    m = bytearray(0x10000)
    for a, b in code.items():
        m[a:a + len(b)] = b
    return m


def selfcheck():
    """Each check FAILS on a planted fault and PASSES on a clean case. -> failures"""
    bad = []
    want = lambda ok, why: None if ok else bad.append(why)
    # 2 coverage: a run executes 0x8000-0x8007 (CALL NZ,0x9000; RET); 0x9000 (LD HL,0x4000; LD (HL),A; RET) never ran
    m = _mem({0x8000: bytes([0x3E, 0x01, 0xC4, 0x00, 0x90, 0xCD, 0x10, 0x90, 0xC9]), 0x9000: bytes([0x21, 0x00, 0x40, 0x77, 0xC9]),
              0x9010: bytes([0x21, 0x00, 0x80, 0xC9])})
    c = coverage(m, [[[0x8000, 0x8008], [0x9010, 0x9013]]])
    want([x['at'] for x in c['unproven']] == [0x9000] and c['status'].startswith('UNPROVEN 1'), 'coverage: a never-run screen writer is not UNPROVEN: %s' % c)
    c = coverage(m, [[[0x8000, 0x8008], [0x9000, 0x9004], [0x9010, 0x9013]]])
    want(not c['unproven'] and c['status'].startswith('covered'), 'coverage: a covered writer is reported: %s' % c)
    c = coverage(m, [], pc=0x8000)
    want(c['status'].startswith('UNPROVEN: no run data') and [x['at'] for x in c['unproven']] == [0x9000],
         'coverage: no run data does not say UNPROVEN with the static reach: %s' % c)
    c = coverage(m, [])
    want(c['status'].startswith('UNPROVEN') and 'nothing' in c['status'], 'coverage: no data passed: %s' % c)
    w = coverage(_mem({0x8000: bytes([0xC2, 0x06, 0x80, 0xC9, 0, 0, 0xCD, 0x20, 0x90, 0xC9]),     # JP NZ,8006 never taken
                       0x9020: bytes([0xC9])}), [[[0x8000, 0x8003], [0x9020, 0x9020]]], writers={0x9020})
    want([x['kind'] for x in w['unproven']] == ['caller'], 'coverage: a never-run CALL to a known writer is not UNPROVEN: %s' % w)
    want(any('UNPROVEN' in l for l in coverage_lines(coverage(m, []))), 'coverage lines hide the no-data case')
    # 128K: 0x8000 pages bank 1 itself (OUT 7FFD) and calls C010; so does the pager 0x8100 the second code calls; a third pages
    # from a variable. Bank 0's C010 (data there) names 0x9001, inside a hook; bank 1's returns, or names it too
    pager = bytes([0x01, 0xFD, 0x7F, 0xED, 0x79, 0xC9])
    hook = bytes([0x21, 0, 0, 0x7E, 0xC9])
    data, ret, jp = bytes(16) + bytes([0xC3, 0x01, 0x90]), bytes(16) + bytes([0xC9]), bytes(16) + bytes([0xC3, 0x01, 0x90])
    call = bytes([0xCD, 0x10, 0xC0, 0xC9])
    for name, code, bank1, want_ in (
            ('OUT, then a call', bytes([0x3E, 0x11]) + pager[:5] + call, ret, (0, 0)),
            ('a pager called', bytes([0x3E, 0x11, 0xCD, 0x00, 0x81]) + call, ret, (0, 0)),
            ('the paged bank names it', bytes([0x3E, 0x11]) + pager[:5] + call, jp, (1, 0)),
            ('nothing paged', call, ret, (1, 0)), ('the start bank paged again', bytes([0x3E, 0x10]) + pager[:5] + call, ret, (1, 0)),
            ('paged from a variable', bytes([0x3A, 0, 0x70]) + pager[:5] + call, ret, (0, 1))):
        m = Ram(_mem({0x8000: code, 0x8100: pager, 0x9000: hook, 0xC000: data}))
        m.banks = {b: bytes(m[0xC000:]) if not b else bank1.ljust(0x4000, b'\0') for b in range(8)}
        pat = bytearray(m)
        pat[0x9000:0x9003] = bytes([0xC3, 0x00, 0xA0])
        for runs in ((), [[[0x8000, 0x8000 + len(code) - 1]]]):
            h = hookspan(m, pat, runs, True, 0, pc=0x8000)
            want((len(h['fail']), sum('if the bank' in x for x in h['unproven'])) == want_, 'hookspan 128K: %s: %s' % (name, h))
    m.banks[1] = bytes(16) + bytes([0x21, 0, 0x40, 0x77, 0xC9]) + bytes(0x4000 - 21)          # a never-run screen writer in the bank paged
    m[0x8000:0x800B] = bytes([0x3E, 0x11]) + pager[:5] + call
    c = coverage(m, [], True, 0, pc=0x8000)
    want([x['text'] for x in c['unproven']] == ['names 0x4000 (screen) in bank 1'], 'coverage: a screen writer in the paged bank: %s' % c)
    want('not read' in coverage(bytes(m), [], True, 0, pc=0x8000)['status'], 'coverage: a bank not at hand is not said')
    # 3 hook span: LD E,0 (2 bytes) at 0xA277, entry 0xA279 called from 0x762B; the hook JP at A277 covers A279
    orig = _mem({0x7620: bytes([0xCD, 0x79, 0xA2, 0xC9]), 0x7000: bytes([0xCD, 0x77, 0xA2, 0xCD, 0x20, 0x76, 0xC9]),
                 0xA277: bytes([0x1E, 0x00, 0x73, 0x23, 0x0B, 0x78, 0xB1, 0x20, 0xF9, 0xC9])})
    bad_b = bytearray(orig)
    bad_b[0xA277:0xA27A] = bytes([0xC3, 0x00, 0xE0])                 # the faulty site (A277)
    good = bytearray(orig)
    good[0xA279:0xA27C] = bytes([0xC3, 0x00, 0xE0])                  # the fixed site (A279)
    h = hookspan(orig, bad_b, pc=0x7000)
    want(h['fail'] and '0xA279' in h['fail'][0], 'hookspan: a call target inside the displaced bytes passed: %s' % h)
    h = hookspan(orig, good, pc=0x7000)
    want(not h['fail'] and h['status'].startswith('clean'), 'hookspan: the clean site (loop head = hook start) failed: %s' % h)
    h = hookspan(orig, good, pc=0x7000, entries=[0xA27A])
    want(h['fail'] and 'sites entry' in h['fail'][0], 'hookspan: a sites entry inside the span passed: %s' % h)
    h = hookspan(orig, orig, pc=0x7000)
    want(h['status'].startswith('UNPROVEN'), 'hookspan: no hook found passed: %s' % h)
    lone = _mem({0x7000: bytes([0xCD, 0x77, 0xA2, 0xC9]), 0xA277: orig[0xA277:0xA281]})   # only the loop's own JR re-enters
    h = hookspan(lone, bytearray(lone[:0xA277]) + bytes([0xC3, 0x00, 0xE0]) + lone[0xA27A:], pc=0x7000)
    want(not h['fail'] and h['unproven'], 'hookspan: the loop the hook replaces failed, or went unlisted: %s' % h)
    long = _mem({0x7000: bytes([0xCD, 0x77, 0xA2, 0xC9]), 0xA277: bytes([0x26, 0x20, 0xD9]) + bytes(0x70) + bytes([0xC2, 0x79, 0xA2, 0xC9])})
    longb = bytearray(long[:0xA277]) + bytes([0xC3, 0x00, 0xE0]) + long[0xA27A:]           # its closing JP is 0x70 bytes on
    want(hookspan(long, longb, pc=0x7000)['fail'], 'hookspan: a far jump into the span passed without a replaced-loop line')
    line = '- Replaced loop: 0xA277-0xA2EC: the hook runs every round and returns itself'
    loops, bad = replaced_loops(line)
    want(loops == [(0xA277, 0xA2EC)] and not bad, 'hookspan: a replaced-loop line is not read: %s %s' % (loops, bad))
    want(all(replaced_loops(x)[1] for x in ('- Replaced loop: 0xA277', line[:36], '- Replaced loop: 0xA2EC-0xA277: a b c d e')),
         'hookspan: a replaced-loop line without its range or reason passed')
    h = hookspan(long, longb, pc=0x7000, loops=loops)
    want(not h['fail'] and h['unproven'], 'hookspan: a declared replaced loop failed, or went unlisted: %s' % h)
    entered = bytearray(long)
    entered[0x7003:0x7007] = bytes([0xCD, 0x90, 0xA2, 0xC9])                                # a CALL into the loop's middle
    h = hookspan(entered, bytearray(entered[:0xA277]) + bytes([0xC3, 0x00, 0xE0]) + entered[0xA27A:], pc=0x7000, loops=loops)
    want(any('outside it' in x for x in h['fail']), 'hookspan: a replaced loop entered from outside passed: %s' % h)
    want(any('no hook starts' in x for x in hookspan(long, longb, pc=0x7000, loops=[(0xA278, 0xA2EC)])['fail']),
         'hookspan: a replaced loop without a hook at its first byte passed')
    ko = {'hookspan': {'g': ['0x1234']}, 'hookspan_harmless': {'g': {'0x820F': 'x' * MIN_EVIDENCE + ' games/g.md'}}}
    want(hookspan_known('g', ko) == (['0x1234'], {'0x820F': ko['hookspan_harmless']['g']['0x820F']}) and
         not harmless_problems(ko), 'hookspan: a proven-harmless entry with evidence is refused, or not read: %s' % ko)
    want(harmless_problems({'hookspan_harmless': {'g': {'0x820F': 'text data'}}}),
         'hookspan: a proven-harmless entry without evidence passed')
    want(harmless_problems({'hookspan': {'g': ['0x820F']}, 'hookspan_harmless': ko['hookspan_harmless']}),
         'hookspan: a target both open and proven harmless passed')
    # 5 tape starts
    src_bad = "def tape_start(z80, path):\n    pass\n"
    src_ok = "def tape_start(z80, path):\n    pass\ndef delivery_tests(start, tapes):\n    return {}\n"
    src_out = "def build(outputs):\n    outputs['tape'] = {'start': 'x'}\n"
    want(tape_facts(src_bad) == (True, False) and tape_facts(src_ok) == (True, True) and tape_facts(src_out) == (True, False)
         and tape_facts("x = 1\n") == (False, False), 'tape: the facts are wrong')
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(os.path.join(t, 'nexclash'))
        for n, s in (('ga', src_bad), ('gb', src_out), ('gb_tape', src_ok), ('gc', src_ok)):
            open(os.path.join(t, 'nexclash', n + '.py'), 'w').write(s)
        recs = [{'name': 'gb', 'engine': 'gb', 'own_modules': ['gb', 'gb_tape']}]
        want(tape_problems(t, recs) == ['ga'], 'tape: offenders %s, want only ga' % tape_problems(t, recs))
    want(shrink_only('k', ['a'], ['a']) == [] and len(shrink_only('k', ['a', 'b'], ['a'])) == 1 and
         'fixed' in shrink_only('k', [], ['a'])[0], 'shrink-only list rules')
    # 4 parity
    builds = {'aa': 'game_a'}
    sh = [{'patch': 'A/A.nxc', 'nex_md5': 'aa'}, {'patch': 'B/B.nxc', 'nex_md5': 'bb'}, {'patch': 'C/C.nxc', 'nex_md5': 'cc', 'open_pr': '#9'},
          {'patch': 'D/D.nxc', 'nex_md5': 'aa', 'known': 'x'}]
    mt, op, fl, st = parity(sh, builds)
    want(list(mt) == ['A/A.nxc', 'D/D.nxc'] and [x[0] for x in fl] == ['B/B.nxc'] and [x[0] for x in op] == ['C/C.nxc'] and st == ['D/D.nxc'],
         'parity: %s %s %s %s' % (mt, op, fl, st))
    want(not parity([sh[0]], builds)[2], 'parity: a clean shipped patch failed')
    was = older_builds([{'name': 'b', 'mark': {'history': [{'version': '1.0', 'build': 'bb'}, {'version': '1.1', 'build': 'ee'}]}}])
    want(was == {'bb': 'b 1.0'} and not parity([sh[1]], builds, was)[2] and len(parity([sh[1]], builds, was)[1]) == 1,
         'parity: a patch of the version before was called no build of main')
    want(parity([{'patch': 'E/E.nxc', 'nex_md5': 'ff'}], builds, was)[2], 'parity: a build no version had passed')
    was = {'A': dict(patch='A', nex_md5='aa', patch_md5='1', trainers='t1', packaging='p1')}
    now = lambda **k: packaging_changes([dict(was['A'], patch_md5='2', **k)], was)      # noqa: E731
    got = parity(now(trainers='t2'), builds)
    want(len(got[2]) == 1 and 'trainers changed' in got[2][0][1] and 'A' in got[0], 'parity: a trainer changed in the patch alone passed: %s' % (got,))
    want('packaging' in parity(now(packaging='p2'), builds)[2][0][1], 'parity: a tape or site table changed in the patch alone passed')
    want(not parity(now(), builds)[2] and not parity(now(trainers='t2', nex_md5='bb'), dict(builds, bb='b'))[2], 'parity: a repack, or a new build of main, failed')
    e = now(trainers='t2')[0]
    want(not parity([dict(e, in_main='x')], builds)[2] and packaging_changes([dict(e)], {'A': dict(e, in_main='x')})[0].get('in_main') == 'x',
         'parity: a change named in main failed, or lost its place')
    want(packaging_changes([dict(e, patch_md5='3')], {'A': e})[0].get('changed') == ['trainers'], 'parity: an old open change was forgotten')
    # 6 release hygiene (a made-up target block text, the reader stubbed)
    from . import nxc
    keep = nxc.targets
    try:
        nxc.targets = lambda d: [{'file': 'G.z80', 'files': [('G.z80', 1, 1)], 'text': b'file=G.z80\n'}]
        r = release_problems(b'', 'G' * 200, 'G.nxc')
        want(any('characters' in x for x in r) and any('where the target' in x for x in r), 'release: long path / no source passed: %s' % r)
        want(not release_problems(b'', 'G', 'G.nxc', nfo='  Source      ZXDB\n'), 'release: a clean patch failed')
        nxc.targets = lambda d: [{'file': 'G.z80', 'files': [('G.z80', 1, 1)], 'text': b'file=G.z80\nzxdb_entry=1234\n'}]
        want(not release_problems(b'', 'G', 'G.nxc'), 'release: a ZXDB entry in the target did not pass')
    finally:
        nxc.targets = keep
    # 1 merge guard on a made-up repository, 7 the workflow text
    with tempfile.TemporaryDirectory() as t:
        g = lambda *a: subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false'] + list(a),
                                      cwd=t, capture_output=True, text=True)
        g('init', '-q', '-b', 'main')
        g('commit', '-q', '--allow-empty', '-m', 'a')
        g('switch', '-q', '-c', 'pr')
        g('commit', '-q', '--allow-empty', '-m', 'b')
        want(merge_guard('main', 'pr', t) is None, 'merge guard: an up-to-date branch failed')
        g('switch', '-q', 'main')
        g('commit', '-q', '--allow-empty', '-m', 'c')
        want(merge_guard('main', 'pr', t) and 'main moved' in merge_guard('main', 'pr', t), 'merge guard: a branch behind main passed')
    # a PR only behind main: a notice while GitHub blocks it, a failure when the setting is off or unseen, and outside a PR's CI run
    behind = 'origin/main is not in HEAD: main moved since the branch was made'
    state = lambda mine, others=(): lambda p: [{'number': n} for n in range(8, 8 + len(others))] if '?' in p else \
        {'mergeable_state': mine if p.endswith('/7') else others[int(p.rsplit('/', 1)[1]) - 8]}
    got = [guard_verdict(w, n, lambda k, s=s: up_to_date_rule(k, s))[0] for w, n, s in (
        (behind, 7, state('behind')), (behind, 7, state('blocked', ('dirty', 'behind'))), (behind, 7, state('clean')), (behind, 7, state('blocked', ('blocked',))),
        (behind, 7, lambda p: {}['x']), (behind, None, state('behind')), ('git merge-base failed (x)', 7, state('behind')), (None, 7, state('clean')))]
    want(got == [0, 0, 1, 1, 1, 1, 1, 0], 'merge guard: notice or failure: %r' % got)
    want('::notice' in guard_verdict(behind, 7, lambda k: True)[1] and 'up to date before merging' in guard_verdict(behind, 7, lambda k: True)[1],
         'merge guard: the notice does not say what blocks the merge')
    good_wf = ('on:\n  pull_request:\n  merge_group:\njobs:\n  merge-guard:\n    steps:\n      - run: python -m nexclash.loopcheck merge-guard\n'
               '  windows:\n    runs-on: windows-latest\n    steps:\n      - run: python tools/doccheck.py && python tools/learncheck.py'
               ' && python tools/asm2profile.py --check x\n')
    want(not workflow_problems(good_wf), 'workflow: a good workflow failed: %s' % workflow_problems(good_wf))
    want(len(workflow_problems(good_wf.replace('merge_group', 'x').replace('windows-latest', 'ubuntu-latest'))) == 2,
         'workflow: a missing merge queue / windows job passed')
    with tempfile.TemporaryDirectory() as t:                # an editor that turns the line ends
        def put(name, text):
            with open(os.path.join(t, name), 'wb') as f:
                f.write(text)
        body = b''.join(b'line %d\n' % i for i in range(60))
        for name in ('turned.py', 'edited.py'):
            put(name, body)
        for c in (['init', '-q', '-b', 'main'], ['add', '.'], ['-c', 'user.name=x', '-c', 'user.email=x@y', '-c', 'commit.gpgsign=false', 'commit', '-qm', 'a']):
            subprocess.run(['git', '-C', t, '-c', 'core.autocrlf=false', *c], capture_output=True)
        subprocess.run(['git', '-C', t, 'config', 'core.autocrlf', 'false'], capture_output=True)
        put('turned.py', body.replace(b'\n', b'\r\n') + b'one more\r\n')
        put('edited.py', body.replace(b'line', b'word'))
        got = eol_flipped('main', t)
        if len(got) != 1 or not got[0].startswith('turned.py (121 changed'):
            bad.append('line ends turned: %s' % got)
    return bad


# --- command line ----------------------------------------------------------------------------------------------------
def _executed(paths):
    lists, js = [], []
    for p in paths or []:
        d = json.load(open(p, encoding='utf-8'))
        js.append(d)
        lists.append(d.get('executed') or [])
    return lists, js


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    from . import findings
    if argv[:1] == ['findings']:
        return findings.main(argv[1:])
    if argv[:1] == ['--selfcheck']:
        b = selfcheck() + findings.selfcheck()
        print('\n'.join(b) or 'loopcheck selfcheck: OK (8 checks: planted faults fail, clean cases pass)')
        return 1 if b else 0
    ap = argparse.ArgumentParser(prog='python -m nexclash.loopcheck', description=__doc__.split('\n')[0])
    sp = ap.add_subparsers(dest='cmd', required=True)
    c = sp.add_parser('coverage')
    c.add_argument('snapshot')
    c.add_argument('--executed', action='append', help='survey.json of a run (repeat: the union)')
    h = sp.add_parser('hookspan')
    h.add_argument('snapshot')
    h.add_argument('nex')
    h.add_argument('--executed', action='append')
    h.add_argument('--sites', help='engine name: its sites table entries are known entry points')
    p = sp.add_parser('parity')
    p.add_argument('--nxc', help='a checkout of jattree/nxc (read-only)')
    p.add_argument('--write', action='store_true')
    q = sp.add_parser('same')
    q.add_argument('shipped')
    q.add_argument('made')
    sp.add_parser('tape')
    r = sp.add_parser('release')
    r.add_argument('patch', nargs='?')
    r.add_argument('--folder')
    r.add_argument('--nxc')
    g = sp.add_parser('merge-guard')
    g.add_argument('--base', default='origin/main')
    g.add_argument('--head', default='HEAD')
    sp.add_parser('rules')
    a = ap.parse_args(argv)
    if a.cmd == 'coverage':
        mem, is128, top, pc = _ram_of_snapshot(a.snapshot)
        lists, js = _executed(a.executed)
        print('\n'.join(coverage_lines(coverage(mem, lists, is128, top, writer_entries(js), pc, [os.path.basename(x) for x in a.executed or []]))))
        return 0
    if a.cmd == 'hookspan':
        mem, is128, top, pc = _ram_of_snapshot(a.snapshot)
        pat, skip = _ram_of_nex(a.nex, top)
        lists, _ = _executed(a.executed)
        res = hookspan(mem, pat, lists, is128, top, site_entries(a.sites) if a.sites else [], pc, skip)
        print('HOOKSPAN %s: %s' % (os.path.basename(a.nex), res['status']))
        for x in res['fail']:
            print('  FAIL ' + x)
        for x in res['unproven'][:12]:
            print('  UNPROVEN ' + x)
        return 1 if res['fail'] else 0
    if a.cmd == 'parity':
        sh = write_shipped(a.nxc) if a.nxc and a.write else shipped_from(a.nxc) if a.nxc else \
            json.load(open(SHIPPED_FILE, encoding='utf-8')).get('patches', [])
        m, o, f, st = parity(sh, main_builds(), older_builds())
        print('PARITY: %d shipped, %d = a main build, %d known open, %d mismatch(es), %d stale note(s)' % (len(sh), len(m), len(o), len(f), len(st)))
        for x in f + o:
            print('  %s: %s' % x)
        return 1 if f or st else 0
    if a.cmd == 'same':
        d = same(open(a.shipped, 'rb').read(), open(a.made, 'rb').read())
        print('\n'.join(d) or 'SAME: build, trainers, targets, options and table sizes')
        return 1 if d else 0
    if a.cmd == 'tape':
        tp = tape_problems()
        print('\n'.join('tape start without delivery_tests: nexclash/%s.py' % x for x in tp) or 'tape: every tape-start engine has delivery_tests')
        return 1 if tp else 0
    if a.cmd == 'release':
        res = release_scan(a.nxc) if a.nxc else {a.patch: release_problems(open(a.patch, 'rb').read(), a.folder or
                                                                          os.path.splitext(os.path.basename(a.patch))[0], os.path.basename(a.patch))}
        res = {k: v for k, v in res.items() if v}
        for k, v in sorted(res.items()):
            print('%s: %s' % (k, '; '.join(v)))
        print('RELEASE: %d patch(es) with a problem' % len(res))
        return 1 if res else 0
    if a.cmd == 'merge-guard':
        code, said = guard_verdict(merge_guard(a.base, a.head), _pr_number())
        print(said or 'merge guard: %s holds %s (CI runs on the merge result with current main)' % (a.head, a.base))
        return code
    if a.cmd == 'rules':
        lines, b = rules()
        print('\n'.join(lines + b))
        return 1 if b else 0
    return 2


if __name__ == '__main__':
    sys.exit(main())
