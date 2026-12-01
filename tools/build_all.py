#!/usr/bin/env python
"""Build checksum baseline: proves that game BUILDS are unchanged between two commits.

    python tools/build_all.py --repo REPO --reference REFERENCE_DIR --out DIR [--jobs 4] [--games a,b]
    python tools/build_all.py --compare OLD.csv NEW.csv

For each docs/records/*.json (or only the names given in --games NAME1,NAME2) it runs the repo's own supported
rebuild, `selftest.py --game NAME` (the record's rebuild recipe: no verification, no replay, build only), with a
private temp folder, then hashes every file the build left in its output folders (rebuild/, rebuild_<strategy>/,
rebuild_tapes_<set>/, rebuild_rework_<name>/), including *_report.txt and *_checks.json (column kind=other).
Nothing in the repo is modified; a failing build is reported, never worked around.

What it proves: the produced files (.nex, reports, check files) are byte-identical, or not. What it does NOT
prove: verifier behaviour (no replay or verify run is made). Use `selftest.py --game NAME --verify` for that.

--repo is the checkout to test, --reference the specnext reference folder (passed as NEXCLASH_REFERENCE; read
only), --out the result folder. It receives baseline.csv, baseline_skipped.csv, runs.csv and work/ (outputs and
logs). Run it once per commit, then compare:  --compare OLD.csv NEW.csv  prints every differing file and
exits 1 on any difference, 0 if the two baselines are identical.
"""
import argparse, csv, concurrent.futures, glob, hashlib, json, os, re, shutil, subprocess, sys, time

FIELDS = ['game', 'file', 'size', 'md5', 'sha256', 'expected_md5', 'match', 'variant', 'kind']


def hashes(p):
    b = open(p, 'rb').read()
    return len(b), hashlib.md5(b).hexdigest(), hashlib.sha256(b).hexdigest()


def expected_for(rec, variant):
    """{file: md5} the record states for an output folder name, or {}."""
    out = {}
    if variant == 'rebuild' or variant.startswith('rebuild_tapes_'):
        for o in (rec.get('outputs') or {}).values():
            out[o['file']] = o['md5']
    elif variant.startswith('rebuild_rework_'):
        for x in rec.get('rework') or []:
            if variant == 'rebuild_rework_' + x['name']:
                for o in (x.get('outputs') or {}).values():
                    out[o['file']] = o['md5']
    else:
        for x in rec.get('repro') or []:
            if variant == 'rebuild_' + x['strategy']:
                out[x['file']] = x['md5']
    return out


def run_record(name, repo, ref, out):
    wd = os.path.join(out, 'work', name)
    shutil.rmtree(wd, ignore_errors=True)
    os.makedirs(wd)
    env = dict(os.environ, TMP=wd, TEMP=wd, TMPDIR=wd, NEXCLASH_REFERENCE=ref, NEXCLASH_MAINTAINER='1',
               PYTHONDONTWRITEBYTECODE='1', PYTHONHASHSEED='0')
    t = time.time()
    with open(os.path.join(wd, 'selftest.log'), 'wb') as lg:
        try:
            p = subprocess.run([sys.executable, os.path.join(repo, 'selftest.py'), '--game', name],
                                cwd=repo, env=env, stdout=lg, stderr=subprocess.STDOUT, timeout=3600)
            rc = p.returncode
        except subprocess.TimeoutExpired:
            rc = 'timeout'
    return name, rc, time.time() - t, wd


def first_line(p):
    try:
        for l in open(p, errors='replace'):
            if l.strip():
                return l.strip()
    except OSError:
        pass
    return ''


def last_line(p):
    try:
        ls = [l.strip() for l in open(p, errors='replace') if l.strip()]
        return ls[-1] if ls else ''
    except OSError:
        return ''


def analyse(name, rc, secs, wd, repo):
    rec = json.load(open(os.path.join(repo, 'docs', 'records', name + '.json')))
    log = open(os.path.join(wd, 'selftest.log'), errors='replace').read()
    rows, skips = [], []
    # per-command failure logs (first/last line = the error) and selftest's own verdict lines
    reasons = []
    for m in re.finditer(r'^(FAIL|SKIP)\b.*$', log, re.M):
        line = m.group(0)
        lg = re.search(r'log: (\S+\.log)', line)
        if lg:
            line += ' || first: %s || last: %s' % (first_line(lg.group(1)), last_line(lg.group(1)))
        reasons.append(line)
    sk = re.search(r'^SKIPPED: (.*)$', log, re.M)
    if sk:
        reasons.append('SKIPPED: ' + sk.group(1))
    if rc not in (0,) and not reasons:
        tail = [l for l in log.splitlines() if l.strip()]
        reasons.append('selftest exit %s: %s' % (rc, tail[-1] if tail else '(no output)'))
    if rc not in (0, 1, 2) and reasons and not any(r.startswith(('FAIL', 'SKIP')) for r in reasons):
        tail = [l for l in log.splitlines() if l.strip()]
        reasons.append('selftest exit %s, last line: %s' % (rc, tail[-1] if tail else ''))
    mismatch_only = False
    # outputs
    for sub in glob.glob(os.path.join(wd, 'nexclash_selftest_*', name)):
        for d in sorted(os.listdir(sub)):
            full = os.path.join(sub, d)
            if not (d.startswith('rebuild') and os.path.isdir(full)):
                continue
            exp = expected_for(rec, d)
            for f in sorted(os.listdir(full)):
                fp = os.path.join(full, f)
                if not os.path.isfile(fp):
                    continue
                size, m5, s256 = hashes(fp)
                kind = 'nex' if f.lower().endswith('.nex') else 'other'
                e = exp.get(f, '')
                rows.append(dict(game=name, file=f, size=size, md5=m5, sha256=s256, expected_md5=e,
                                 match=('yes' if e == m5 else 'no') if e else '', variant=d, kind=kind))
    built = any(r['kind'] == 'nex' for r in rows)
    if reasons:
        # FAIL lines that are only "got <md5>" mismatches are findings in baseline.csv, not build failures
        real = [r for r in reasons if not re.match(r'FAIL \S+ rebuild.* \(got [0-9a-f]{32}\)$', r)]
        mism = [r for r in reasons if r not in real]
        if real:
            skips.append(dict(game=name, built_outputs='yes' if built else 'no', selftest_exit=rc,
                              reason=' ## '.join(real)[:1500]))
    return rows, skips, rc, built


def compare(a, b):
    ra = {(r['game'], r['variant'], r['file']): r for r in csv.DictReader(open(a))}
    rb = {(r['game'], r['variant'], r['file']): r for r in csv.DictReader(open(b))}
    diff = 0
    for k in sorted(set(ra) | set(rb)):
        x, y = ra.get(k), rb.get(k)
        if not x or not y or x['sha256'] != y['sha256']:
            diff += 1
            print('DIFF', k, 'only in OLD' if not y else 'only in NEW' if not x else '%s -> %s' % (x['md5'], y['md5']))
    print('%d files compared, %d differ' % (len(set(ra) | set(rb)), diff))
    return 1 if diff else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repo')
    ap.add_argument('--reference')
    ap.add_argument('--out')
    ap.add_argument('--jobs', type=int, default=4)
    ap.add_argument('--games', help='NAME1,NAME2: only these record names (default: all)')
    ap.add_argument('--compare', nargs=2, metavar=('OLD_CSV', 'NEW_CSV'))
    a = ap.parse_args()
    if a.compare:
        sys.exit(compare(*a.compare))
    if not (a.repo and a.reference and a.out):
        ap.error('--repo, --reference and --out are required (or use --compare OLD.csv NEW.csv)')
    repo, ref, out = (os.path.abspath(x) for x in (a.repo, a.reference, a.out))
    os.makedirs(out, exist_ok=True)
    names = sorted(os.path.splitext(os.path.basename(p))[0] for p in glob.glob(os.path.join(repo, 'docs', 'records', '*.json')))
    if a.games:
        want = [g.strip() for g in a.games.split(',') if g.strip()]
        unknown = [g for g in want if g not in names]
        if unknown:
            ap.error('unknown record name(s): ' + ', '.join(unknown))
        names = [n for n in names if n in want]
    t0 = time.time()
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as ex:
        futs = [ex.submit(run_record, n, repo, ref, out) for n in names]
        for f in concurrent.futures.as_completed(futs):
            n, rc, secs, wd = f.result()
            results.append((n, rc, secs, wd))
            print('%-34s exit %-7s %6.1fs' % (n, rc, secs), flush=True)
    rows, skips, runs = [], [], []
    for n, rc, secs, wd in sorted(results):
        r, s, rc, built = analyse(n, rc, secs, wd, repo)
        rows += r
        skips += s
        runs.append(dict(game=n, selftest_exit=rc, seconds='%.1f' % secs, nex_files=sum(x['kind'] == 'nex' for x in r)))
        if not built and not s:
            skips.append(dict(game=n, built_outputs='no', selftest_exit=rc, reason='no .nex output produced (selftest exit %s)' % rc))
    for fn, fields, data in (('baseline.csv', FIELDS, rows),
                             ('baseline_skipped.csv', ['game', 'built_outputs', 'selftest_exit', 'reason'], skips),
                             ('runs.csv', ['game', 'selftest_exit', 'seconds', 'nex_files'], runs)):
        with open(os.path.join(out, fn), 'w', newline='') as fh:
            w = csv.DictWriter(fh, fields)
            w.writeheader()
            w.writerows(data)
    print('records %d, files %d, skipped/failed %d, %.0fs' % (len(names), len(rows), len(skips), time.time() - t0))


if __name__ == '__main__':
    main()
