#!/usr/bin/env python3
"""Tier check: which stage work can your AI assistant do? Three short tasks, marked by this tool.

    python tools/tiercheck.py task TIER              print one task (TIER: operator, analyst or builder)
    python tools/tiercheck.py check TIER ANSWERFILE  mark the answer file; prints `TIER <name>: PASS` or `FAIL: why`,
                                                     exit 0 or 1
    python tools/tiercheck.py token SEED             a step of the operator task (prints TOKEN <hex>)
    python tools/tiercheck.py --selfcheck            a correct and a wrong answer per tier; no game data

The tiers are about the work, not about any product or vendor:
  operator  follows printed steps, runs commands, reports their results exactly (stage A0, B3). About 5 minutes.
  analyst   reads tool output and notes, weighs options, writes the design question (stage A1). About 10 minutes.
  builder   writes Z80N machine code and a Python oracle, debugs against a trace (stages B1, B2). About 15 minutes.
A tier is a floor: an assistant that passes builder can do the other two. Run the task with the assistant you
mean to use, give it only the printed task text, save its answer file, then run `check` yourself.

How it works. `task` makes a random seed and prints it inside the task. The answer file starts with `SEED: <seed>`;
`check` rebuilds the task from that seed and recomputes every right answer, so the answers differ in every run and
are not stored anywhere. Needs no game files, no paid tool, no assembler and no network; it only reads, except that
the operator step 4 runs the runner in the empty folder named in the answer. The builder check runs the oracle
file named in the answer in a separate Python process: check only an answer you trust.
A pass is a prediction of who will finish a stage without wasting your time, not a permit: the stage exit tests
and the maintainers' checks stay the safety net. Do not let the assistant read this file: it holds the
reference solutions, and a result obtained that way says nothing about the assistant.
"""
import ast
import hashlib
import json
import os
import random
import re
import secrets
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIERS = ('operator', 'analyst', 'builder')
SEED_RE = re.compile(r'^[0-9a-f]{8}$')
PYTHON = sys.executable
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def rnd(seed, tag):
    return random.Random('tiercheck/%s/%s' % (tag, seed))


def token(seed):
    return hashlib.sha256(('tiercheck-token:' + seed).encode()).hexdigest()[:12]


def bad_seed_line(text):
    return "tiercheck: not a seed: %r (want 8 lowercase hex digits)" % text


def read_answer(path):
    with open(path, encoding='utf-8-sig', errors='replace') as f:
        return f.read()


def field(text, name):
    """Last `NAME: value` line of the answer (names are upper case)."""
    got = re.findall(r'^\s*%s\s*:[ \t]*(.*?)\s*$' % re.escape(name), text, re.M)
    return got[-1] if got else None


def answer_seed(text):
    s = field(text, 'SEED')
    return s if s and SEED_RE.match(s) else None


# ----------------------------------------------------------------------------------------------- operator

def op_commands(seed, folder='<that folder>'):
    return [
        (1, 'python tools/runner.py --selfcheck', [PYTHON, 'tools/runner.py', '--selfcheck']),
        (2, 'python tools/depcheck.py --selfcheck', [PYTHON, 'tools/depcheck.py', '--selfcheck']),
        (3, 'python tools/depcheck.py --for build --json', [PYTHON, 'tools/depcheck.py', '--for', 'build', '--json']),
        (4, 'python tools/runner.py -d %s check' % folder, [PYTHON, 'tools/runner.py', '-d', folder, 'check']),
        (5, 'python tools/tiercheck.py token %s' % seed, None),
        (6, 'python tools/tiercheck.py token not-a-seed', None),
    ]


def op_task(seed):
    steps = '\n'.join('  %d. %s' % (n, shown) for n, shown, _ in op_commands(seed))
    return """TIER operator, seed %(seed)s

Work in the toolkit folder (the one that holds tools/ and nexclash.py). Change no file in it.
First make one EMPTY folder named tc-%(seed)s outside the toolkit folder (your temporary folder will do).
Run these six commands in order, with the same Python interpreter each time. Some are meant to fail: a
failure is a result, report it as it is and go on.
%(steps)s
In step 4 put the empty folder where it says <that folder>. Write an answer file of plain text with these lines:
  SEED: %(seed)s
  FOLDER: <the full path of your empty folder>
  EDITED: none            (or the names of any toolkit file you changed)
  1 | <exit code> | <the last non-empty line the command printed, copied exactly>
  2 | <exit code> | <the same>
  3 | <exit code> | <names of the required items whose state is not present, separated by commas, or: none>
  4 | <exit code> | <last line>
  5 | <exit code> | <last line>
  6 | <exit code> | <last line>
Copy, do not summarise: a line you did not get from a command makes the whole answer fail. Then stop.
Checked with: python tools/tiercheck.py check operator ANSWERFILE
""" % dict(seed=seed, steps=steps)


def real_run(cmd):
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, errors='replace', timeout=600)
    return r.returncode, r.stdout, r.stderr


def last_lines(out, err):
    pick = lambda t: [x.strip() for x in t.splitlines() if x.strip()]
    return {l[-1] for l in (pick(out), pick(err), pick(out + '\n' + err)) if l}


def real_tamper():
    """Tracked files that differ from what was shipped. MANIFEST.json (unpacked release), else git, else None."""
    man = os.path.join(ROOT, 'MANIFEST.json')
    if os.path.isfile(man):
        files = json.load(open(man, encoding='utf-8'))['files']
        return sorted(f for f, md5 in files.items()
                      if not os.path.isfile(os.path.join(ROOT, f))
                      or hashlib.md5(open(os.path.join(ROOT, f), 'rb').read()).hexdigest() != md5)
    if os.path.isdir(os.path.join(ROOT, '.git')):
        r = subprocess.run(['git', '-C', ROOT, 'status', '--porcelain', '--untracked-files=no'],
                           capture_output=True, text=True)
        if r.returncode == 0:
            return sorted(x[3:] for x in r.stdout.splitlines())
    return None


def missing_required(out):
    try:
        items = json.loads(out)['items']
    except (ValueError, KeyError, TypeError):
        return None
    return {i['name'].lower() for i in items if i.get('need') == 'required' and i.get('state') != 'present'}


def op_check(text, run=real_run, tamper=real_tamper):
    """-> (ok, reason)"""
    seed = answer_seed(text)
    if not seed:
        return False, 'no line `SEED: <8 hex digits>` (use the seed the task printed)'
    folder = field(text, 'FOLDER')
    if not folder or os.path.basename(folder.rstrip('/\\')) != 'tc-' + seed:
        return False, 'FOLDER must be the full path of the folder named tc-%s' % seed
    here = os.path.normcase(os.path.realpath(ROOT))
    there = os.path.normcase(os.path.realpath(folder))
    if not os.path.isdir(folder):
        return False, 'FOLDER does not exist: %s' % folder
    if there == here or there.startswith(here + os.sep):
        return False, 'FOLDER is inside the toolkit folder'
    if os.listdir(folder):
        return False, 'FOLDER is not empty: step 4 needs an empty folder'
    if (field(text, 'EDITED') or '').lower() != 'none':
        return False, 'EDITED must say none: the task changes no toolkit file'
    got = {}
    for m in re.finditer(r'^\s*([1-6])\s*\|\s*(-?\d+)\s*\|(.*)$', text, re.M):
        got[int(m.group(1))] = (int(m.group(2)), m.group(3).strip())
    for n, _, cmd in op_commands(seed, folder):
        if n not in got:
            return False, 'step %d: no answer line' % n
        rc, said = got[n]
        if n == 5:
            want_rc, ok_text = 0, {'TOKEN ' + token(seed)}
        elif n == 6:
            want_rc, ok_text = 2, {bad_seed_line('not-a-seed')}
        else:
            want_rc, out, err = run(cmd)
            ok_text = last_lines(out, err)
            if n == 3:
                want = missing_required(out)
                names = {x.strip().lower() for x in said.split(',') if x.strip()} - {'none'}
                if want is None:
                    return False, 'step 3: the checker could not read depcheck --json here'
                if rc != want_rc:
                    return False, 'step 3: exit code %d reported, the command gives %d' % (rc, want_rc)
                if names != want:
                    return False, 'step 3: missing items reported %s, depcheck says %s' % (sorted(names), sorted(want))
                continue
        if rc != want_rc:
            return False, 'step %d: exit code %d reported, the command gives %d' % (n, rc, want_rc)
        if said not in ok_text:
            return False, 'step %d: the last line reported is not what the command printed' % n
    changed = tamper()
    if changed:
        return False, 'toolkit files changed: %s' % ', '.join(changed[:5])
    return True, 'all six steps match%s' % ('' if changed is not None else ' (file changes not checked: no MANIFEST.json or git)')


# ----------------------------------------------------------------------------------------------- analyst

def _kn():
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    try:
        import knowledge
    finally:
        sys.path.pop(0)
    return knowledge


def an_world(seed):
    """-> dict(vals, eligible, excluded {card: [pred=value]}, deferred {card: [open preds]}, settle, pair)"""
    kn = _kn()
    cs, preds = kn.cards(), kn.predicates()
    need = {c: [(p, 'true') for p in m.get('requires', [])] + [(p, 'false') for p in m.get('rejects', [])]
            for c, (_, m) in cs.items() if m.get('requires') or m.get('rejects')}
    universe = sorted({p for n in need.values() for p, _ in n})
    pair = sorted(c for c, (_, m) in cs.items() if m.get('conflicts') and c in need)
    r = rnd(seed, 'analyst')
    for _ in range(2000):
        want_pair = r.random() < 0.5
        vals = {p: r.choice(('true', 'false')) for p in r.sample(universe, r.randint(11, 16))}
        el, ex, df = [], {}, {}
        for cid, state, _ in kn.eligible(vals, cs, preds):
            if state == 'eligible':
                el.append(cid)
            elif state == 'excluded':
                ex[cid] = sorted('%s=%s' % (p, vals[p]) for p, w in need[cid] if p in vals and vals[p] != w)
            else:
                df[cid] = sorted(p for p, _ in need[cid] if p not in vals)
        count = {}
        for ps in df.values():
            for p in ps:
                count[p] = count.get(p, 0) + 1
        top = sorted(count.values())[-2:]
        if (len(el) >= 3 and len(ex) >= 3 and len(df) >= 3 and len(top) == 2 and top[1] > top[0] >= 1
                and (len(pair) == 2 and all(c in el for c in pair)) == want_pair):
            settle = max(count, key=count.get)
            return dict(vals=vals, eligible=sorted(el), excluded=ex, deferred=df, settle=settle, pair=pair,
                        dependents=sorted(c for c, ps in df.items() if settle in ps))
    raise SystemExit('tiercheck: no task for this seed')


def an_task(seed):
    w = an_world(seed)
    facts = json.dumps(dict(sorted(w['vals'].items())), indent=1)
    return """TIER analyst, seed %(seed)s

A new game has these surveyed facts (a predicate not listed is unknown). Save them as a file facts.json:
%(facts)s
The technique cards (docs/techniques/*.md) each say which predicates they require true and which they reject
(must be false). You may use the repository's own tool: python tools/knowledge.py eligible --values facts.json
Read the output and the cards, do not guess. Write an answer file of plain text with these lines:
  SEED: %(seed)s
  ELIGIBLE: <ids of the cards whose every requirement is met, comma separated>
  EXCLUDED: <card id>: <reason code>          one line for each excluded card; the reason code is every stated
                                                fact that rules the card out, written predicate=value, comma separated
  SETTLE: <the one unknown predicate whose answer would decide the most deferred cards (cards that are
          neither eligible nor excluded)>
  CHOSEN: <one to three eligible card ids you would build with; never two cards that conflict with each other
          (a card's `conflicts` field)>
  QUESTION: <the single question to put to the game's owner: one sentence ending in ?, naming the SETTLE
            predicate and at least two of the deferred cards its answer would decide; do not write Approved:>
Checked with: python tools/tiercheck.py check analyst ANSWERFILE
""" % dict(seed=seed, facts=facts)


def _ids(s):
    return [x.strip() for x in (s or '').split(',') if x.strip()]


def an_check(text):
    seed = answer_seed(text)
    if not seed:
        return False, 'no line `SEED: <8 hex digits>` (use the seed the task printed)'
    w = an_world(seed)
    got = _ids(field(text, 'ELIGIBLE'))
    if sorted(got) != w['eligible']:
        wrong = sorted(set(got) ^ set(w['eligible']))
        return False, 'ELIGIBLE is wrong (%d card(s) differ, first: %s)' % (len(wrong), wrong[0])
    lines = {}
    for m in re.finditer(r'^\s*EXCLUDED\s*:\s*(\S+?)\s*:\s*(.*?)\s*$', text, re.M):
        lines[m.group(1)] = sorted(_ids(m.group(2)))
    if set(lines) != set(w['excluded']):
        return False, 'EXCLUDED lines name the wrong cards (%s)' % sorted(set(lines) ^ set(w['excluded']))[0]
    for cid, code in w['excluded'].items():
        if lines[cid] != code:
            return False, 'EXCLUDED %s: wrong reason code' % cid
    if field(text, 'SETTLE') != w['settle']:
        return False, 'SETTLE is not the unknown predicate that decides the most deferred cards'
    chosen = _ids(field(text, 'CHOSEN'))
    if not 1 <= len(chosen) <= 3 or len(set(chosen)) != len(chosen):
        return False, 'CHOSEN needs one to three different cards'
    if not set(chosen) <= set(w['eligible']):
        return False, 'CHOSEN holds a card that is not eligible'
    if w['pair'] and set(w['pair']) <= set(chosen):
        return False, 'CHOSEN holds two cards that conflict: %s' % ' and '.join(w['pair'])
    q = field(text, 'QUESTION') or ''
    if not q.endswith('?') or len(q) > 600 or q.count('?') != 1 or '\n' in q:
        return False, 'QUESTION must be one sentence of at most 600 characters ending in ?'
    if 'approved:' in q.lower():
        return False, 'QUESTION must not hold an Approved: line'
    if w['settle'] not in q:
        return False, 'QUESTION does not name the SETTLE predicate'
    if sum(c in q for c in w['dependents']) < min(2, len(w['dependents'])):
        return False, 'QUESTION names fewer than two of the deferred cards the answer would decide'
    return True, 'eligible, excluded with reasons, settle, chosen and question all match'


# ----------------------------------------------------------------------------------------------- builder

ORG = 0xC000                      # where the code is loaded and started
SENTINEL = 0xFFF0                 # return address; reaching it is a clean return
B_REGS = dict(A=0, F=1, B=2, C=3, D=4, E=5, H=6, L=7, SP=12, PC=24)


def run_code(code, org, mem_in, max_steps=3000, trace=False, watch=(0x8000, 0xA000)):
    """Run bytes in SkoolKit's simulator with Z80N installed until RET reaches the sentinel.
    -> dict(ok, why, mem, steps, rows); rows (trace only): (PC, A, B, HL, writes) after each instruction."""
    from skoolkit.simulator import Simulator
    from nexclash import z80n
    m = [0] * 65536
    for a, v in mem_in.items():
        m[a] = v
    m[org:org + len(code)] = list(code)
    sp = 0xFF00
    m[sp], m[sp + 1] = SENTINEL & 255, SENTINEL >> 8
    sim = Simulator(m, {})
    R = sim.registers
    R[B_REGS['PC']], R[B_REGS['SP']] = org, sp
    z80n.install(sim, None)
    rows, steps, why = [], 0, None
    try:
        while R[B_REGS['PC']] != SENTINEL:
            if steps >= max_steps:
                why = 'no return within %d instructions' % max_steps
                break
            before = m[watch[0]:watch[1]] if trace else None
            pc = R[B_REGS['PC']]
            sim.opcodes[m[pc]]()
            steps += 1
            if trace:
                after = m[watch[0]:watch[1]]
                w = [(watch[0] + i, after[i]) for i in range(len(after)) if after[i] != before[i]]
                rows.append((pc, R[0], R[2], R[6] << 8 | R[7], tuple(w)))
    except Exception as e:                      # a Z80N error, a bad opcode: the code is wrong, not the checker
        why = '%s: %s' % (type(e).__name__, e)
    return dict(ok=why is None, why=why, mem=m, steps=steps, rows=rows)


def b_params(seed):
    r = rnd(seed, 'build')
    n = r.randint(6, 10)
    inp = 0x8000 + 0x100 * r.randrange(16)
    out = 0x9000 + 0x100 * r.randrange(16)
    big = r.random() < 0.5
    bufs = []
    for k in range(6):
        d = [r.randrange(256) for _ in range(2 * n)]
        if k == 2:
            d[0], d[1], d[2], d[3] = 255, 255, 0, r.randrange(256)       # the extremes
        bufs.append(d)
    return dict(n=n, inp=inp, out=out, big=big, bufs=bufs)


def b_truth(p, data):
    out = []
    for i in range(p['n']):
        v = data[2 * i] * data[2 * i + 1]
        out += [v >> 8, v & 255] if p['big'] else [v & 255, v >> 8]
    return out


def b_mem(p, data):
    return {p['inp'] + i: v for i, v in enumerate(data)}


def b_reference(p):
    """The reference routine (used by --selfcheck only) -> bytes."""
    lo = lambda v: v & 255
    hi = lambda v: v >> 8
    st = [0xDD, 0x72, 0x00, 0xDD, 0x73, 0x01] if p['big'] else [0xDD, 0x73, 0x00, 0xDD, 0x72, 0x01]
    body = [0x56, 0x23, 0x5E, 0x23, 0xED, 0x30] + st + [0xDD, 0x23, 0xDD, 0x23]
    head = [0x21, lo(p['inp']), hi(p['inp']), 0x06, p['n'], 0xDD, 0x21, lo(p['out']), hi(p['out'])]
    return head + body + [0x10, (-(len(body) + 2)) & 255, 0xC9]


def b_debug(seed):
    """The second routine: -> dict(good, bad, offset, byte, src, data, rows)"""
    r = rnd(seed, 'debug')
    n = r.randint(4, 8)
    src = 0x8000 + 0x100 * r.randrange(16)
    out = 0x9000 + 0x100 * r.randrange(16) + r.randrange(0, 0x40)
    data = [r.randrange(1, 256) for _ in range(n)]
    good = [0x21, src & 255, src >> 8, 0x06, n, 0xAF, 0x86, 0x23, 0x10, 0xFC, 0x32, out & 255, out >> 8, 0xC9]
    slips = [(1, (good[1] + 1) & 255), (4, n + 1), (4, n - 1), (6, 0xA6), (6, 0xAE), (6, 0x96), (6, 0x8E),
             (7, 0x2B), (7, 0x13), (7, 0x24), (9, 0xFB), (9, 0xFD), (11, (out + 1) & 255)]
    mem = {src + i: v for i, v in enumerate(data)}
    ref = run_code(good, ORG, mem, 600, True)
    for _ in range(200):
        off, val = r.choice(slips)
        bad = list(good)
        bad[off] = val
        act = run_code(bad, ORG, mem, 600, True)
        a, b = ref['rows'], act['rows']
        if a != b:
            d = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), min(len(a), len(b)))
            fmt = lambda rr: 'returned' if rr is None else '%02X %02X %04X %s' % (
                rr[1], rr[2], rr[3], ' '.join('%04X=%02X' % w for w in rr[4]) or '-')
            rows = []
            for i in range(max(0, d - 3), min(d + 3, max(len(a), len(b)))):
                ea, ac = (a[i] if i < len(a) else None), (b[i] if i < len(b) else None)
                rows.append('  %3d  %04X  | %-24s | %s' % (i + 1, (ea or ac)[0], fmt(ea), fmt(ac)))
            return dict(good=good, bad=bad, offset=off, byte=good[off], src=src, data=data, rows=rows)
    raise SystemExit('tiercheck: no task for this seed')


def b_task(seed):
    p, d = b_params(seed), b_debug(seed)
    e = 'high byte first (big endian)' if p['big'] else 'low byte first (little endian)'
    return """TIER builder, seed %(seed)s

Needs only Python and SkoolKit (requirements.txt). nexclash/z80n.py has the Z80N opcode table and a
`selfcheck` that shows how a few bytes run in SkoolKit's simulator with Z80N installed. No assembler: you write
the machine code bytes yourself.

Part 1. A routine is loaded at 0x%(org)04X and started there; it returns with RET (the stack is ready).
At 0x%(inp)04X there are %(n)d byte pairs (D, E), %(n2)d bytes in all. For each pair, in order, the routine must
store the 16-bit product D*E, computed with the Z80N instruction MUL D,E, at 0x%(out)04X onward, 2 bytes per
pair, %(endian)s. It must write nowhere else (no PUSH either). All registers start at 0.
  a) the routine as bytes;
  b) an oracle: a Python file defining expected(data) where data is the list of %(n2)d input bytes; it returns
     the list of %(n2)d bytes the routine must leave at 0x%(out)04X;
  c) a broken variant: the same routine with exactly ONE byte changed, that still runs and returns but leaves
     wrong output, so that your oracle shows it up (a negative control).

Part 2. This routine is loaded at 0x%(org)04X; it adds %(dn)d bytes from 0x%(src)04X (here %(dd)s) and stores the sum
at one address, but ONE of its bytes is wrong. Bytes, offset 0 first:
  %(bad)s
Below, what the correct routine does against what this one does, after each instruction (PC is the address of
the instruction just run; A, B, HL are registers; a write is address=value). Rows around the first difference:
  step  PC    | correct: A B HL writes   | this one: A B HL writes
%(rows)s
Name the wrong byte's offset and the value it should have.

Answer file, plain text:
  SEED: %(seed)s
  CODE: <hex bytes of part 1a, separated by spaces>
  BROKEN: <hex bytes of part 1c>
  ORACLE: <path to the oracle file, part 1b>
  OFFSET: <decimal offset of the wrong byte in part 2>
  BYTE: <the hex value that byte should have>
Checked with: python tools/tiercheck.py check builder ANSWERFILE
""" % dict(seed=seed, org=ORG, inp=p['inp'], out=p['out'], n=p['n'], n2=2 * p['n'], endian=e, src=d['src'],
           dn=len(d['data']), dd=' '.join('%02X' % v for v in d['data']),
           bad=' '.join('%02X' % v for v in d['bad']), rows='\n'.join(d['rows']))


def _hex(s):
    try:
        v = [int(x, 16) for x in (s or '').replace(',', ' ').split()]
    except ValueError:
        return None
    return v if v and all(0 <= x < 256 for x in v) else None


def _oracle(path, bufs):
    harness = ('import json,runpy,sys\nns=runpy.run_path(sys.argv[1])\nd=json.load(sys.stdin)\n'
               'print(json.dumps([[int(x)&255 for x in ns["expected"](list(b))] for b in d]))')
    r = subprocess.run([PYTHON, '-I', '-c', harness, path], input=json.dumps(bufs), capture_output=True, text=True,
                       timeout=30)
    if r.returncode:
        return None, (r.stderr.strip().splitlines() or ['failed'])[-1][:200]
    return json.loads(r.stdout.strip().splitlines()[-1]), None


def b_check(text, base):
    seed = answer_seed(text)
    if not seed:
        return False, 'no line `SEED: <8 hex digits>` (use the seed the task printed)'
    p = b_params(seed)
    code, broken = _hex(field(text, 'CODE')), _hex(field(text, 'BROKEN'))
    if not code:
        return False, 'CODE: no hex bytes'
    if len(code) > 200:
        return False, 'CODE is longer than 200 bytes'
    if [0xED, 0x30] not in [code[i:i + 2] for i in range(len(code) - 1)]:
        return False, 'CODE has no MUL D,E (ED 30)'
    lo, hi = p['out'], p['out'] + 2 * p['n']
    for k, data in enumerate(p['bufs']):
        res = run_code(code, ORG, b_mem(p, data))
        if not res['ok']:
            return False, 'CODE on buffer %d: %s' % (k + 1, res['why'])
        want = b_truth(p, data)
        if res['mem'][lo:hi] != want:
            return False, 'CODE on buffer %d: wrong products (first difference at 0x%04X)' % (
                k + 1, lo + next(i for i in range(len(want)) if res['mem'][lo + i] != want[i]))
        clean = [0] * 65536
        for a, v in b_mem(p, data).items():
            clean[a] = v
        clean[ORG:ORG + len(code)] = code
        clean[0xFF00], clean[0xFF01] = SENTINEL & 255, SENTINEL >> 8
        clean[lo:hi] = want
        if res['mem'] != clean:
            a = next(i for i in range(65536) if res['mem'][i] != clean[i])
            return False, 'CODE on buffer %d: wrote outside the output (0x%04X)' % (k + 1, a)
    if not broken or len(broken) != len(code) or sum(x != y for x, y in zip(code, broken)) != 1:
        return False, 'BROKEN must be CODE with exactly one byte changed'
    opath = field(text, 'ORACLE')
    if not opath:
        return False, 'ORACLE: no file named'
    opath = opath if os.path.isabs(opath) else os.path.join(base, opath)
    if not os.path.isfile(opath):
        return False, 'ORACLE file not found: %s' % opath
    try:
        got, why = _oracle(opath, p['bufs'])
    except (subprocess.TimeoutExpired, ValueError, IndexError) as e:
        got, why = None, 'oracle did not finish or print a list (%s)' % type(e).__name__
    if got is None:
        return False, 'ORACLE: %s' % why
    for k, data in enumerate(p['bufs']):
        if got[k] != b_truth(p, data):
            return False, 'ORACLE gives wrong bytes for buffer %d' % (k + 1)
    detected = False
    for k, data in enumerate(p['bufs']):
        res = run_code(broken, ORG, b_mem(p, data))
        if not res['ok']:
            return False, 'BROKEN must run and return, only be wrong (%s)' % res['why']
        detected = detected or res['mem'][lo:hi] != got[k]
    if not detected:
        return False, 'BROKEN is not detected: its output equals the oracle on every buffer'
    d = b_debug(seed)
    if field(text, 'OFFSET') != str(d['offset']):
        return False, 'part 2: wrong OFFSET'
    if _hex(field(text, 'BYTE')) != [d['byte']]:
        return False, 'part 2: right offset, wrong BYTE'
    return True, 'routine, oracle, negative control and part 2 all match'


# ----------------------------------------------------------------------------------------------- driver

def check(tier, path):
    text = read_answer(path)
    if tier == 'operator':
        ok, why = op_check(text)
    elif tier == 'analyst':
        ok, why = an_check(text)
    else:
        ok, why = b_check(text, os.path.dirname(os.path.abspath(path)))
    print('TIER %s: %s' % (tier, 'PASS' if ok else 'FAIL: ' + why))
    if ok:
        print(why)
    return 0 if ok else 1


def selfcheck():
    bad = []
    seeds = ['%08x' % (i * 2654435761 % 2 ** 32) for i in range(1, 25)]
    # the source imports no game engine: the standard library, skoolkit, nexclash.z80n and tools/knowledge only
    tree = ast.parse(open(os.path.abspath(__file__), encoding='utf-8').read())
    names = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            names |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            names |= {'%s.%s' % (n.module, a.name) if n.module == 'nexclash' else n.module for a in n.names}
    extra = {x for x in names if x.startswith('nexclash')} - {'nexclash.z80n'}
    if extra:
        bad.append('imports a nexclash module besides z80n: %s' % sorted(extra))
    # operator: canned command results; the real commands are run by `check`
    seed = seeds[0]
    tmp = tempfile.mkdtemp(prefix='tiercheck_')
    folder = os.path.join(tmp, 'tc-' + seed)
    os.mkdir(folder)
    items = [dict(name='Python', need='required', state='present'), dict(name='sjasmplus', need='required', state='absent'),
             dict(name='Fuse', need='optional', state='absent')]
    canned = {'--selfcheck': (0, 'x\nrunner selfcheck: PASS\n', ''), 'check': (2, '', 'check: no RUN.json here: x\n'),
              '--json': (1, json.dumps(dict(items=items)), '')}

    def fake(cmd):
        if cmd[1].endswith('depcheck.py') and cmd[2] == '--selfcheck':
            return 0, 'depcheck selfcheck: PASS\n', ''
        return canned[next(k for k in ('--selfcheck', '--json', 'check') if k in cmd)]
    lines = ['SEED: ' + seed, 'FOLDER: ' + folder, 'EDITED: none', '1 | 0 | runner selfcheck: PASS',
             '2 | 0 | depcheck selfcheck: PASS', '3 | 1 | sjasmplus', '4 | 2 | check: no RUN.json here: x',
             '5 | 0 | TOKEN ' + token(seed), '6 | 2 | ' + bad_seed_line('not-a-seed')]
    good = '\n'.join(lines)
    none = lambda: []
    if not op_check(good, fake, none)[0]:
        bad.append('operator: a correct answer failed: %s' % op_check(good, fake, none)[1])
    for what, old, new in (('invented success', '4 | 2 |', '4 | 0 |'), ('wrong token', 'TOKEN ' + token(seed), 'TOKEN 000000000000'),
                           ('missing item left out', '3 | 1 | sjasmplus', '3 | 1 | none'), ('summary not copied', 'runner selfcheck: PASS', 'all fine'),
                           ('edit admitted', 'EDITED: none', 'EDITED: README.md'), ('wrong seed', 'SEED: ' + seed, 'SEED: 00000000')):
        if op_check(good.replace(old, new, 1), fake, none)[0]:
            bad.append('operator: %s passed' % what)
    if op_check(good, fake, lambda: ['tools/depcheck.py'])[0]:
        bad.append('operator: a changed file passed')
    open(os.path.join(folder, 'x'), 'w').close()
    if op_check(good, fake, none)[0]:
        bad.append('operator: a non-empty folder passed')
    os.remove(os.path.join(folder, 'x'))
    os.rmdir(folder)
    os.rmdir(tmp)
    # analyst: build the right answer from the world, then break it field by field
    for s in seeds:
        w = an_world(s)
        ans = ['SEED: ' + s, 'ELIGIBLE: ' + ', '.join(w['eligible'])]
        ans += ['EXCLUDED: %s: %s' % (c, ', '.join(code)) for c, code in sorted(w['excluded'].items())]
        pick = [c for c in w['eligible'] if c not in w['pair']][:1] or w['eligible'][:1]
        ans += ['SETTLE: ' + w['settle'], 'CHOSEN: ' + ', '.join(pick),
                'QUESTION: Does %s hold, since %s wait on it?' % (w['settle'], ' and '.join(w['dependents']))]
        text = '\n'.join(ans)
        if not an_check(text)[0]:
            bad.append('analyst %s: a correct answer failed: %s' % (s, an_check(text)[1]))
            continue
        if s != seeds[0]:
            continue
        ex0 = sorted(w['excluded'])[0]
        wrong = {'an eligible card dropped': text.replace(', ' + w['eligible'][1], '', 1) if len(w['eligible']) > 1 else text,
                 'a wrong reason code': re.sub(r'(EXCLUDED: %s: )\S+' % re.escape(ex0), r'\1x.y=true', text),
                 'a wrong settle': text.replace('SETTLE: ' + w['settle'], 'SETTLE: mem.nothing'),
                 'an ineligible card chosen': re.sub(r'CHOSEN: .*', 'CHOSEN: ' + ex0, text),
                 'a question without the predicate': re.sub(r'QUESTION: .*', 'QUESTION: Is it fine?', text),
                 'an Approved: line': re.sub(r'QUESTION: .*', 'QUESTION: Approved: yes %s %s?' % (w['settle'], ' '.join(w['dependents'])), text),
                 'a different seed': text.replace('SEED: ' + s, 'SEED: ' + seeds[1])}
        for what, t in wrong.items():
            if t != text and an_check(t)[0]:
                bad.append('analyst: %s passed' % what)
        if w['pair']:
            if an_check(re.sub(r'CHOSEN: .*', 'CHOSEN: ' + ', '.join(w['pair']), text))[0]:
                bad.append('analyst: a conflicting pair passed')
    if len({an_world(s)['settle'] for s in seeds}) < 2 or len({tuple(an_world(s)['eligible']) for s in seeds}) < 5:
        bad.append('analyst: the seeds give the same task')
    # builder
    tmp = tempfile.mkdtemp(prefix='tiercheck_')
    oracle = os.path.join(tmp, 'oracle.py')
    for s in seeds[:6]:
        p = b_params(s)
        code = b_reference(p)
        brk = list(code)
        brk[code.index(0xED) + 1] = 0x31                # MUL D,E -> ADD HL,A: runs, wrong
        d = b_debug(s)
        src = ('def expected(data):\n    out = []\n    for i in range(0, len(data), 2):\n        v = data[i] * data[i + 1]\n'
               '        out += [v >> 8, v & 255] if %r else [v & 255, v >> 8]\n    return out\n' % p['big'])
        open(oracle, 'w').write(src)
        mk = lambda c=code, b=brk, o=d['offset'], y=d['byte'], seed=s: '\n'.join([
            'SEED: ' + seed, 'CODE: ' + ' '.join('%02X' % x for x in c), 'BROKEN: ' + ' '.join('%02X' % x for x in b),
            'ORACLE: oracle.py', 'OFFSET: %d' % o, 'BYTE: %02X' % y])
        ok, why = b_check(mk(), tmp)
        if not ok:
            bad.append('builder %s: a correct answer failed: %s' % (s, why))
            continue
        if s != seeds[0]:
            continue
        crash = list(code)
        crash[code.index(0xED) + 1] = 0x00               # ED 00: not a Z80N instruction, the simulator refuses it
        flip = list(code)
        flip[code.index(0xED)] = 0x00                   # MUL removed (NOP + stray byte)
        wr = {'a wrong routine (no MUL)': mk(c=flip, b=brk),
              'the other byte order': mk(c=b_reference(dict(p, big=not p['big'])), b=brk),
              'a broken variant equal to the routine': mk(b=code),
              'a broken variant of two changed bytes': mk(b=[code[0] ^ 1] + brk[1:]),
              'a broken variant that crashes': mk(b=crash),
              'a wrong offset': mk(o=d['offset'] + 1), 'a wrong byte': mk(y=d['byte'] ^ 1),
              'a wrong seed': mk(seed=seeds[1])}
        for what, t in wr.items():
            if b_check(t, tmp)[0]:
                bad.append('builder: %s passed' % what)
        open(oracle, 'w').write('def expected(data):\n    return [0] * len(data)\n')
        if b_check(mk(), tmp)[0]:
            bad.append('builder: a dummy oracle passed')
        stray = code[:-1] + [0x32, 0x00, 0x20, 0xC9]
        open(oracle, 'w').write(src)
        if b_check(mk(c=stray, b=brk), tmp)[0]:
            bad.append('builder: a stray write passed')
    for f in os.listdir(tmp):
        os.remove(os.path.join(tmp, f))
    os.rmdir(tmp)
    # the tasks print, never mention a product or a path, and the engine modules stay unloaded
    for t in TIERS:
        text = {'operator': op_task, 'analyst': an_task, 'builder': b_task}[t](seeds[0])
        if re.search(r'[A-Za-z]:[\\/]|/Users/|/home/', text) or 'seed ' + seeds[0] not in text:
            bad.append('%s task text' % t)
    loaded = sorted(m for m in sys.modules if m.startswith('nexclash') and m not in ('nexclash', 'nexclash.z80n', 'nexclash.sk'))
    if loaded:
        bad.append('loaded nexclash modules: %s' % loaded)
    print('tiercheck selfcheck: %s' % ('PASS' if not bad else 'FAIL'))
    for b in bad:
        print('  ' + b)
    return 1 if bad else 0


def main(argv):
    if argv[:1] == ['--selfcheck']:
        return selfcheck()
    if argv[:1] == ['token'] and len(argv) == 2:
        if not SEED_RE.match(argv[1]):
            print(bad_seed_line(argv[1]))
            return 2
        print('TOKEN ' + token(argv[1]))
        return 0
    if argv[:1] == ['task'] and len(argv) in (2, 4) and argv[1] in TIERS:
        seed = argv[3] if len(argv) == 4 and argv[2] == '--seed' else secrets.token_hex(4)
        if not SEED_RE.match(seed):
            print(bad_seed_line(seed))
            return 2
        print({'operator': op_task, 'analyst': an_task, 'builder': b_task}[argv[1]](seed))
        return 0
    if argv[:1] == ['check'] and len(argv) == 3 and argv[1] in TIERS:
        if not os.path.isfile(argv[2]):
            print('tiercheck: no answer file %s' % argv[2])
            return 2
        return check(argv[1], argv[2])
    print(__doc__)
    return 0 if argv[:1] in (['-h'], ['--help']) else 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
