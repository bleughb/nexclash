"""DMA packet lint over every hook build: assemble each profile's hook source, decode every packet it sends, check it.

    python tools/dmalint.py                     every profile with a hook source (about a minute)
    python tools/dmalint.py --game NAME ...     one or more profiles (docs/profiles/NAME.json)
    python tools/dmalint.py --md FILE           also write the results as a Markdown table
    python tools/dmalint.py --all-findings      print ADVISORY lines too (default: HARD and FAULT, advisories counted)

The pinned sjasmplus assembles each hook section (hooks and every *_hooks with a source) with its profile's defines and
sites names, as tools/asm2profile.py does, and writes a listing; nothing in the tree changes. The checks and levels are
nexclash/dmalint.py's (docs/DDMA.md "Packet lint"). Exit 1 when a HARD finding (proven corruption) is found, 3 with no
assembler, else 0: FAULT and ADVISORY lines are reports.
"""
import argparse
import collections
import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'sjasmplus'))
sys.path.insert(0, ROOT)
import sjasm  # noqa: E402
from nexclash import dmalint, sitetable  # noqa: E402

PROFILES = os.path.join(ROOT, 'docs', 'profiles')
SYM = re.compile(r'^([A-Za-z_][\w.]*):\s+EQU\s+0x([0-9A-Fa-f]+)')


def sections(names=None):
    """-> [(profile, section, hooks dict)] for every hook section with a source."""
    out = []
    for fn in sorted(os.listdir(PROFILES)):
        name = fn[:-5] if fn.endswith('.json') else None
        if not name or names and name not in names:
            continue
        try:
            prof = json.load(open(os.path.join(PROFILES, fn), encoding='utf-8'))
        except ValueError:
            continue
        if not isinstance(prof, dict):
            continue
        for key, h in prof.items():
            if (key == 'hooks' or key.endswith('_hooks')) and isinstance(h, dict) and h.get('source'):
                out.append((name, key, h))
    return out


def assemble(h):
    """-> (listing text, symbols) of one hook section; RuntimeError on an assembler error."""
    src = os.path.join(ROOT, h['source'])
    defines = list(h.get('defines', ())) + (sitetable.load(h['sites']).defines() if h.get('sites') else [])
    flags = [d for d in defines if '=' not in str(d)]
    equs = [str(d).partition('=') for d in defines if '=' in str(d)]
    with tempfile.TemporaryDirectory() as tmp:
        top = src
        if equs:                            # valued names as EQU labels, as asm2profile.assemble does (A151)
            top = os.path.join(tmp, 'nxc_top.asm')
            with open(top, 'w') as f:
                f.write(''.join('%s EQU %s\n' % (n, v) for n, _, v in equs))
                f.write('\tINCLUDE "%s"\n' % src.replace('\\', '/'))
        r = sjasm.run(['-D' + d for d in flags] + ['--zxnext', '--msg=war', '--sym=' + os.path.join(tmp, 'h.sym'),
                                                   '--lst=' + os.path.join(tmp, 'h.lst'), top],
                      cwd=tmp, capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError((r.stdout + r.stderr).strip()[-400:])
        text = open(os.path.join(tmp, 'h.lst'), encoding='utf-8', errors='replace').read()
        syms = {}
        for line in open(os.path.join(tmp, 'h.sym'), encoding='utf-8', errors='replace'):
            m = SYM.match(line)
            if m:
                syms[m.group(1)] = int(m.group(2), 16)
    return text, syms


def lint_section(name, key, h):
    """-> (results, source files the listing opened, OTIR / OUTI sites whose port is a register) for one section."""
    text, syms = assemble(h)
    files = sorted(set(re.findall(r'^# file opened: (.+)$', text, re.M)))
    img = dmalint.Image(dmalint.parse_listing(text), syms, name)
    res = dmalint.lint_image(img)
    unknown = ['%s:%d' % (os.path.basename(x.line.file), x.line.line) for x in img.unknown_port]
    return res, [os.path.basename(f.strip()) for f in files], unknown


def _where(s):
    return '%s:%d' % (os.path.basename(s.line.file), s.line.line)


def row(name, key, r):
    s = r.send
    pkt = '%04X' % s.pkt if s.pkt is not None else '-'
    via = ' via %04X' % s.via if getattr(s, 'via', None) else ''
    return dict(game=name, section=key, at='%04X' % s.at, where=_where(s), port='%02X' % s.port, kind=s.kind + via, pkt=pkt,
                size=len(s.values) if s.values else 0, status=r.status, reason=s.reason,
                bytes=' '.join('??' if v is None else '%02X' % v for v in (s.values or []))[:120],
                model=r.model or '', findings=r.findings)


def run(names=None, log=print):
    rows, errors, opened = [], [], collections.defaultdict(set)
    secs = sections(names)
    for k, (name, key, h) in enumerate(secs):
        try:
            res, files, unknown = lint_section(name, key, h)
        except (RuntimeError, OSError, ValueError) as e:
            errors.append((name, key, str(e).splitlines()[-1] if str(e) else 'error'))
            continue
        for f in files:
            opened[f].add(name)
        for u in unknown:
            opened['?port'].add(u)
        rows += [row(name, key, r) for r in res]
        if log and (k + 1) % 50 == 0:
            log('dmalint: %d/%d sections' % (k + 1, len(secs)))
    return rows, errors, opened, len(secs)


def summary(rows):
    c = collections.Counter()
    for r in rows:
        c[r['status']] += 1
        for f in r['findings']:
            c[f.level] += 1
    return c


def write_md(path, rows, errors, nsec, unknown=()):
    c = summary(rows)
    games = sorted(set(r['game'] for r in rows))
    out = ['# DMA packet lint', '',
           'tools/dmalint.py over %d hook sections: %d sends in %d profiles; %d linted, %d runtime (not linted); '
           'findings HARD %d, FAULT %d, ADVISORY %d; %d sections not assembled.' % (
               nsec, len(rows), len(games), c['linted'], c['runtime'], c['HARD'], c['FAULT'], c['ADVISORY'], len(errors)), '']
    for level in ('HARD', 'FAULT'):
        hits = [(r, f) for r in rows for f in r['findings'] if f.level == level]
        out += ['## %s (%d)' % (level, len(hits)), '']
        if hits:
            out += ['| game | section | send | packet | check | finding |', '|---|---|---|---|---|---|']
            out += ['| %s | %s | %s %s | %s | %s | %s |' % (r['game'], r['section'], r['at'], r['where'], r['pkt'], f.check,
                                                            f.text.replace('|', '/')) for r, f in hits]
        out.append('')
    out += ['## Every send', '', '| game | section | send | port | kind | packet | n | status | bytes / reason | model | findings |',
            '|---|---|---|---|---|---|---|---|---|---|---|']
    for r in rows:
        lv = collections.Counter(f.level for f in r['findings'])
        fs = ', '.join('%s %d' % (k, lv[k]) for k in dmalint.LEVELS if lv[k]) or '-'
        out.append('| %s | %s | %s %s | %s | %s | %s | %d | %s | %s | %s | %s |' % (
            r['game'], r['section'], r['at'], r['where'], r['port'], r['kind'], r['pkt'], r['size'], r['status'],
            r['bytes'] if r['status'] == 'linted' else r['reason'], r['model'].replace('|', '/'), fs))
    adv = collections.Counter((f.check, re.sub(r'\b[0-9A-F]{2,4}\b|\d+', 'N', f.text)[:100]) for r in rows for f in r['findings']
                              if f.level == 'ADVISORY')
    out += ['', '## Advisories by kind', '', '| check | kind | count |', '|---|---|---|']
    out += ['| %s | %s | %d |' % (k[0], k[1].replace('|', '/'), n) for k, n in adv.most_common()]
    if errors:
        out += ['', '## Not assembled', ''] + ['- %s %s: %s' % e for e in errors]
    if unknown:
        out += ['', '## OTIR / OUTI with the port from a register (%d sites; not linted, mostly not DMA)' % len(unknown), '',
                ', '.join(sorted(unknown))]
    open(path, 'w', encoding='utf-8', newline='\n').write('\n'.join(out) + '\n')


SELF_SRC = ('\tDEVICE NOSLOT64K\n\tORG 0x8000\n'
            'go:\tld hl,pk\n\tld bc,(pk_end-pk)*256+0x6B\n\totir\n\tld hl,bad\n\tcall send\n\tret\n'
            'send:\tld bc,(bad_end-bad)*256+0x6B\n\totir\n\tret\n'
            'pk:\tdb 0x83,0xC3,0x7D\n\tdw buf,16\n\tdb 0x14,0x10,0xAD\n\tdw buf+16\n\tdb 0x82,0xCF,0x87\npk_end:\n'
            'bad:\tdb 0x83,0xC3,0x7D\n\tdw buf,32\n\tdb 0x14,0x10,0xAD\n\tdw bad\n\tdb 0x82,0xCF,0x87\nbad_end:\n'
            'buf:\tds 32\n\tSAVEBIN "t_code.bin",go,$-go\n')


def selfcheck():
    """The module's planted faults, then end to end with the pinned sjasmplus (skipped without it): a made-up source
    whose clean packet passes and whose second packet (sent through a CALL) overwrites itself: HARD."""
    bad = dmalint.selfcheck()
    try:
        sjasm.find()
    except sjasm.Missing:
        print('dmalint selfcheck: no pinned sjasmplus, end-to-end part SKIPPED')
        return bad
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, 't.asm')
        open(src, 'w').write(SELF_SRC)
        res, _, _ = lint_section('t', 'hooks', {'source': src})      # absolute: os.path.join keeps it
    hard = [[f.level for f in r.findings if f.level != 'ADVISORY'] for r in res]
    if len(res) != 2 or res[0].status != 'linted' or hard != [[], ['HARD']] or res[1].send.via is None:
        bad.append('end to end: want the clean packet and the HARD self-overwrite (via its CALL), got %s' % [
            (r.status, [(f.level, f.text) for f in r.findings], getattr(r.send, 'via', None)) for r in res])
    return bad


def main(argv=None):
    if argv is None and sys.argv[1:] == ['--selfcheck']:
        b = selfcheck()
        print('\n'.join(b) or 'dmalint selfcheck: OK (planted faults fail, clean packets pass, end to end)')
        return 1 if b else 0
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--game', action='append', default=[], help='profile name (repeatable); default: all')
    ap.add_argument('--md', help='write a Markdown report here')
    ap.add_argument('--all-findings', action='store_true', help='print ADVISORY findings too')
    a = ap.parse_args(argv)
    try:
        sjasm.find()
    except sjasm.Missing as e:
        print(e)
        return 3
    rows, errors, opened, nsec = run(a.game or None)
    for r in rows:
        shown = [f for f in r['findings'] if a.all_findings or f.level != 'ADVISORY']
        for f in shown:
            print('%-5s %-9s %s/%s send %s (%s) packet %s: %s' % (f.level, f.check, r['game'], r['section'], r['at'], r['where'],
                                                                r['pkt'], f.text))
    for e in errors:
        print('NOT ASSEMBLED %s %s: %s' % e)
    c = summary(rows)
    print('dmalint: %d sections, %d sends: %d linted, %d runtime; HARD %d, FAULT %d, ADVISORY %d; %d OTIR/OUTI sites with '
          'the port from a register' % (nsec, len(rows), c['linted'], c['runtime'], c['HARD'], c['FAULT'], c['ADVISORY'],
                                        len(opened.get('?port', ()))))
    if a.md:
        write_md(a.md, rows, errors, nsec, opened.get('?port', ()))
    return 1 if c['HARD'] else 0


if __name__ == '__main__':
    sys.exit(main())
