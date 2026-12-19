#!/usr/bin/env python3
"""Run a command with bounded output and durable status: --log run.log -- CMD ARG...

Long runs (survey, quick and full verify), without polling:
    python tools/run_logged.py --log run.log -- CMD ARG...     started in the background
    python tools/run_logged.py --wait run.log [--timeout 540]  ONE blocking call: returns when the run ends, prints
                                                               the same bounded summary and returns its exit status
A wait that times out prints one line (elapsed time, the log's last line) and exits 124: wait again. Never
sleep-and-tail the log: every poll is a whole turn (blind build test, 2026-12: a quarter of the cost was waiting).
"""
import argparse
from collections import deque
import json
from pathlib import Path
import re
import subprocess
import sys
import time


def summary(path, status, code):
    tail, warnings = deque(maxlen=30), []
    with path.open(errors='replace') as log:
        for line in log:
            line = line.rstrip('\n')[:1000]
            tail.append(line)
            if len(warnings) < 20 and re.search(r'WARNING|FAILED|!', line):
                warnings.append(line)
    for line in warnings:
        if line not in tail:
            print(line)
    print('\n'.join(tail))
    print('Exit: %d; log: %s; status: %s' % (code, path, status))


DONE_OF = re.compile(r'(?i)\b(\d[\d,]*)\s*(?:/|of)\s*(\d[\d,]*)\b')


def progress_text(path, started, now=None):
    """`elapsed 7m 5s; last: <line>` and, when a log line reads `N of M` / `N/M` (frames, M >= 500), `; progress: <that line>,
    about X left (rough: the elapsed time scaled by N/M)`. Reads the log only; verify code and records do not depend on it."""
    secs = int((now or time.time()) - started)
    out = 'elapsed %dm %ds' % (secs // 60, secs % 60)
    last, prog = '', None
    try:
        with Path(path).open(errors='replace') as log:
            for line in log:
                line = line.strip()
                if not line:
                    continue
                last = line[:160]
                for m in DONE_OF.finditer(line):
                    d, t = int(m.group(1).replace(',', '')), int(m.group(2).replace(',', ''))
                    if t >= 500 and 0 < d <= t:
                        prog = (d, t, line[:120])
    except OSError:
        pass
    if last:
        out += '; last: ' + last
    if prog and prog[2] != last:
        out += '; progress: ' + prog[2]
    if prog:
        left = secs * (prog[1] - prog[0]) / prog[0] if prog[0] else 0
        out += '; %d%% done, about %dm left (rough)' % (100 * prog[0] // prog[1], round(left / 60))
    return out


def wait(path, timeout, poll=2.0):
    """Block until the run that writes `path` has ended (its status file says so) -> its exit status; 124 after
    `timeout` seconds (one line: still running), 2 when no run was started with that log."""
    status = Path(str(path) + '.status.json')
    end = time.time() + timeout
    while True:
        try:
            info = json.loads(status.read_text())
        except (OSError, ValueError):               # not started yet, or between the two writes
            info = None
        if info and info.get('state') == 'completed':
            summary(path, status, info['exit_code'])
            return info['exit_code']
        if time.time() >= end:
            break
        time.sleep(poll)
    if info is None:
        print('No run found for %s (no %s): start it with --log first.' % (path, status.name))
        return 2
    print('STILL RUNNING after %d s (waited %d s): %s | %s | wait again with --wait, do not tail the log'
          % (time.time() - info['started'], timeout, ' '.join(info['command'])[:120], progress_text(path, info['started'])))
    return 124


def write_status(status, info, patience=10.0):
    """Write the status file through a temporary file and a rename. On Windows the rename is refused while another process
    has the status file open (a runner reading progress, a --wait poll); the final write must still land, or the run reads
    as running for good. So a refused rename is retried for up to `patience` seconds (a read holds the file for
    milliseconds), and only then raises."""
    temporary = Path(str(status) + '.tmp')
    temporary.write_text(json.dumps(info, indent=2) + '\n')
    end = time.time() + patience
    while True:
        try:
            temporary.replace(status)
            return
        except PermissionError:
            if time.time() >= end:
                raise
            time.sleep(0.02)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--log')
    ap.add_argument('--wait', metavar='LOG', help='block until the run started with --log LOG has ended')
    ap.add_argument('--timeout', type=float, default=540, help='--wait: give up after this many seconds (default 540)')
    ap.add_argument('command', nargs=argparse.REMAINDER)
    a = ap.parse_args(argv)
    if a.wait:
        return wait(Path(a.wait).resolve(), a.timeout)
    if not a.log:
        ap.error('--log LOG -- CMD..., or --wait LOG')
    command = a.command[1:] if a.command[:1] == ['--'] else a.command
    if not command:
        ap.error('supply a command after --')
    path = Path(a.log).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    status = Path(str(path) + '.status.json')
    info = {'command': command, 'started': time.time(), 'state': 'running', 'log': str(path)}
    def save():
        write_status(status, info)
    save()
    try:
        with path.open('wb') as log:
            result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
        code = result.returncode
        code = code if code >= 0 else 128 - code
    except OSError as error:
        with path.open('ab') as log:
            log.write(('Could not start command: %s\n' % error).encode())
        code = 127
    info.update(state='completed', exit_code=code, finished=time.time())
    save()
    summary(path, status, code)
    return code


if __name__ == '__main__':
    sys.exit(main())
