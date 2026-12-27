"""The speed tag: how fast a game's default build runs against its original, in words every place shows alike.

A tag, never a gate: a build under 1.00 is a working game that is slower than the original, and it says so. The record field
`speed` holds one measurement of one build: {build (its .nex MD5), pace (original time / build time over the same game updates;
below 1 the build is slower), worst (the slowest third, where measured), how, frames, updates, date, reason (when known)}. It is written by
`tools/marks.py speed`, `tools/speedtest.py --write` and a B2 pass, never by hand, and is no recipe field: it rebuilds and
replays nothing. A record whose default build has another MD5 than the measured one is "not measured". docs/BULK.md "Speed tag"."""
import math
import re

from .boardmark import outputs_of

FIELD = 'speed'
FULL = 'full speed'
NONE = 'speed not measured'
BELOW = 'runs at %s of the original\'s speed'
LABEL = 'speed: below original'                 # the PR label
KEYS = ('build', 'pace', 'worst', 'how', 'frames', 'updates', 'date', 'reason')


def cut(v):
    """A pace to four places, cut and not rounded: 0.99996 is 0.9999, never 1.0."""
    return math.floor(v * 10000 + 1e-7) / 10000.0


def say(pace):
    """The words for a pace (None: not measured)."""
    if pace is None:
        return NONE
    return FULL if pace >= 1 else BELOW % (('%.4f' % cut(pace)).rstrip('0') if cut(pace) != round(pace, 2) else '%.2f' % pace)


def of(rec):
    """The record's measurement when it is of the present default build, else None."""
    s, now = rec.get(FIELD) or {}, next(iter(outputs_of(rec.get('outputs')).values()), None)
    return s if now and s.get('build') == now and s.get('pace') is not None else None


def text(rec):
    return say((of(rec) or {}).get('pace'))


def below(rec):
    s = of(rec)
    return bool(s) and s['pace'] < 1


def view(rec):
    """What docs/profiles/verified.json says of a release: the words, and the figures where there are any."""
    s = of(rec) or {}
    return dict({'text': text(rec)}, **{k: s[k] for k in ('pace', 'worst', 'date') if s.get(k) is not None})


def put(rec, pace, how, date, worst=None, frames=None, updates=None, reason=None, build=None):
    """Set the field for the record's default build (build: the MD5 that was measured, refused when it is another one). The field
    stands before `mark`, which stays last."""
    now = next(iter(outputs_of(rec.get('outputs')).values()), None)
    if not now or (build and build != now):
        raise ValueError('speed: measured build %s is not the record\'s default build %s' % (str(build)[:8], str(now)[:8]))
    got = dict(zip(KEYS, (now, cut(pace), None if worst is None else cut(worst), how, frames, updates, date, reason)))
    mark = rec.pop('mark', None)
    rec.pop(FIELD, None)
    rec[FIELD] = {k: v for k, v in got.items() if v is not None}
    if mark is not None:
        rec['mark'] = mark
    return rec


def problems(rec):
    """A malformed field -> [problem]. A build other than the record's is no fault: it reads "not measured"."""
    s = rec.get(FIELD)
    if s is None:
        return []
    ok = isinstance(s, dict) and not set(s) - set(KEYS) and s.get('how') and re.fullmatch(r'\d{4}-\d\d-\d\d', str(s.get('date', ''))) \
        and re.fullmatch(r'[0-9a-f]{32}', str(s.get('build', ''))) and all(
            isinstance(s.get(k, 1.0), (int, float)) and 0 < s.get(k, 1.0) < 10 for k in ('pace', 'worst')) and 'pace' in s
    return [] if ok else ['%s: speed needs build (the .nex MD5), pace, how and date, by the tool: %r' % (rec.get('name', '?'), s)]


def selfcheck():
    """Made-up records: the words, the MD5 the tag is bound to, a rounded-up figure, a malformed field. -> [failure]"""
    bad = []
    r = {'name': 'g', 'outputs': {'plain': {'md5': 'b' * 32}, 'sprites': {'md5': 'a' * 32}}, 'mark': {'mark': 'beta'}}
    for pace, want in ((0.98, 'runs at 0.98 of the original\'s speed'), (0.9818, 'runs at 0.9818 of the original\'s speed'), (0.9, 'runs at 0.90 of the original\'s speed'),
                       (0.99996, 'runs at 0.9999 of the original\'s speed'), (1.0, FULL), (1.03, FULL), (None, NONE)):
        if say(pace) != want:
            bad.append('speed words of %s: %r' % (pace, say(pace)))
    put(r, 0.97123, 'emulator', '2026-12-24', worst=0.95999, frames=1200)
    if list(r)[-1] != 'mark' or r['speed'] != {'build': 'a' * 32, 'pace': 0.9712, 'worst': 0.9599, 'how': 'emulator', 'frames': 1200, 'date': '2026-12-24'} \
            or not below(r) or problems(r) or view(r) != {'text': say(0.9712), 'pace': 0.9712, 'worst': 0.9599, 'date': '2026-12-24'}:
        bad.append('speed field: %r' % r)
    other = dict(r, outputs={'sprites': {'md5': 'c' * 32}})
    if text(other) != NONE or below(other) or view(other) != {'text': NONE}:
        bad.append('speed: the figure of another build was shown')
    try:
        put(dict(r), 1.0, 'emulator', '2026-12-24', build='b' * 32)
        bad.append('speed: a figure of another build was taken')
    except ValueError:
        pass
    for wrong in ({'pace': 0.9}, dict(r['speed'], pace='fast'), dict(r['speed'], build='a'), dict(r['speed'], speed=1)):
        if not problems(dict(r, speed=wrong)):
            bad.append('speed: a malformed field passed: %r' % wrong)
    return bad
