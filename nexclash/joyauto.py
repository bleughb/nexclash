"""Joystick support for every new game, without wiring each one by hand (shared plumbing, no game in it; docs/JOYSTICK.md).

    python -m nexclash.joyauto look SNAPSHOT [--notes games/SLUG.md] [--folder RUNNER_FOLDER]   what the game has, the route
    python -m nexclash.joyauto            selfcheck() (made-up data only)

look()      does the game read Kempston (port 0x1F), does it offer Sinclair / cursor / define-keys, or only fixed keys,
            and which route of docs/JOYSTICK.md fits (the survey prints it: nexclash/survey.py)
add()       at packaging (nexclash/nxcout.package): a game released after this module came, with fixed keys known by words
            (`- Controls:` in its notes, or a controls record made from them) and no Kempston of its own, gets the NXC
            option, off by default, with no engine change. The option is made from the finished .nex: variant()
notice()    the free pre-check's line: fixed keys, no joystick option and no reason in the notes

Route mode: only the start-up stub differs (bank 10): its 50 Hz write becomes a CALL to the mode's code.
Route patch: the notes name the sites in one line and joystick.apply_snap writes the hooks into the build's banks:
    - Joystick: patch:right=P,left=O,up=Q,down=A,fire=SPACE: evidence
    - Joystick sites: 0x8123,bank3:0xC456:fire; org 0x5B00; ram 0x5BF0
"""
import json
import os
import re
import sys

from . import controls, joystick as joy
from .machine import KEYPOS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RELEASED = os.path.join('docs', 'joystick_before.json')   # games released before: untouched unless they ask (BUILD_KEY)
BUILD_KEY = '- Joystick build: shared'                    # a released game asks for the shared option
SITES_KEY = '- Joystick sites:'
TRAMPOLINE, TRAMPOLINE_END = 0x0F00, 0x1000                # bank offsets in the stub bank: below stub_extra, unused
FEATURE = 'Joystick support: an option, off by default'
WORDS = ('kempston', 'sinclair', 'interface', 'cursor', 'protek', 'redefine', 'define')
KEYS_PROVEN = False                                         # user-defined keys (core 3.01.10+) were seen to work on a real Next
FIRE_WORDS = ('fire', 'jump', 'shoot', 'action')
FROM_WORDS = (controls.PERSON, controls.TESTED, controls.FROM_CODE, controls.ASSISTANT)
# what can follow IN A,($1F) in code that reads a joystick: CPL, AND n, BIT n,A, LD r,A, LD (nn),A, RRA, RRCA, OR, CP, INC A
_AFTER_IN = set([0x06, 0x0E, 0x16, 0x1E, 0x21, 0x3E, 0xC9, 0x2F, 0xE6, 0xCB, 0x47, 0x4F, 0x57, 0x5F, 0x67, 0x6F, 0x32, 0x1F, 0x0F, 0xF6, 0xB7, 0xA7, 0xFE, 0x3C])
_NO_KEMPSTON = re.compile(r'(?i)\b(?:no|not|without)\s+(?:a\s+)?kempston')       # "No Kempston read" is no Kempston


# ------------------------------------------------------------------------------------------- what the game has
def regions(banks, is128):
    """[(label, base address, bytes)] to search: a 48K snapshot as one 0x4000-0xFFFF run, a 128K one bank by bank."""
    if not is128:
        return [('', 0x4000, bytes(banks[5]) + bytes(banks[2]) + bytes(banks[0]))]
    return [('bank%d:' % b, {5: 0x4000, 2: 0x8000}.get(b, 0xC000), bytes(banks[b])) for b in sorted(banks) if b < 8]


def kempston_reads(mem, base):
    """Addresses in mem (loaded at base) that look like a read of port 0x1F: IN A,($1F) with a plausible next instruction;
    LD BC,$001F or LD C,$1F with an IN r,(C) just after. Leads: data can look like code."""
    out = []
    for i in range(len(mem) - 2):
        a, b = mem[i], mem[i + 1]
        if a == 0xDB and b == 0x1F and mem[i + 2] in _AFTER_IN:
            out.append(base + i)
        elif (a == 0x01 and b == 0x1F and mem[i + 2] == 0) or (a == 0x0E and b == 0x1F):
            start = i + (3 if a == 0x01 else 2)
            for j in range(start, min(start + 4, len(mem) - 1)):
                if mem[j] == 0xED and mem[j + 1] & 0xC7 == 0x40 and mem[j + 1] != 0x70:
                    out.append(base + j)
                    break
    return out


def words_in(mem):
    """The WORDS found as text in mem, either case (the last letter may carry bit 7: all but it is searched)."""
    low = bytes(mem).lower()
    return set(w for w in WORDS if w[:-1].encode() in low)


def look(banks, is128, record=None, notes=None, executed=None):
    """-> {'kempston': 'read' | 'word' | 'lead' | None, 'reads': [text], 'choices': [words], 'keys': {direction: key},
    'keys_from': text, 'machine_keys': {..}}. record: a controls dict (nexclash/controls); executed(address) -> True
    when the survey ran it."""
    reads, ran, words = [], False, set()
    for label, base, mem in regions(banks, is128):
        for a in kempston_reads(mem, base):
            reads.append('%s0x%04X' % (label, a))
            ran = ran or bool(executed and executed(a))
        words |= words_in(mem)
    record = record or {}
    ports = any(str(p).lower() in ('0x001f', '0x1f') for p in record.get('ports_read') or [])
    said, _ = controls.person_lines(notes)
    told = any('kempston' in _NO_KEMPSTON.sub('', l).lower() for l in (notes or '').splitlines()
               if re.match(r'\s*(?:[-*]\s*)?Controls', l))
    if ports or (reads and (ran or 'kempston' in words or told)):
        kemp = 'read'
    elif 'kempston' in words or told:
        kemp = 'word'
    else:
        kemp = 'lead' if reads else None
    keys, src = known_keys(record, notes)
    measured = {}
    for k in record.get('keys') or []:
        d = direction(k.get('function'))
        if d and k.get('how') == 'seen to respond' and k.get('key') in KEYPOS:
            measured.setdefault(d, k['key'])
    return {'kempston': kemp, 'reads': reads[:6], 'choices': sorted(words - {'kempston'}), 'keys': keys, 'keys_from': src,
            'machine_keys': measured}


def direction(function):
    """A controls function word -> 'left' | 'right' | 'up' | 'down' | 'fire', else None."""
    w = re.findall(r'[a-z]+', str(function or '').lower())
    if w[:1] and w[0] in ('walk', 'move', 'go', 'turn', 'run', 'rotate', 'steer'):
        w = w[1:]
    if not w:
        return None
    if w[0] in ('left', 'right', 'up', 'down'):
        return None if len(w) > 1 and w[1] in ('left', 'right', 'up', 'down') else w[0]      # up-left is no one direction
    return 'fire' if w[0] in FIRE_WORDS else None


def known_keys(record, notes):
    """The game's fixed keys by words -> ({direction: key}, source). The notes' `- Controls:` line first, else a controls
    record's keys that came from such a line. A direction only the machine player measured is not taken (a scrolling game
    reads reversed). At least a pair (left and right, or up and down), else ({}, '')."""
    said, _ = controls.person_lines(notes)
    pairs = [(k, f) for k, f in said.items()]
    src = 'the notes\' Controls line'
    if not any(direction(f) for _, f in pairs):
        pairs = [(k.get('key'), k.get('function')) for k in (record or {}).get('keys') or [] if k.get('how') in FROM_WORDS]
        src = 'the controls record'
    out, rank = {}, {}
    for key, function in pairs:
        d = direction(function)
        if not d or key not in KEYPOS:
            continue
        r = FIRE_WORDS.index(re.findall(r'[a-z]+', function.lower())[0]) if d == 'fire' else 0
        if d not in out or r < rank[d]:
            out[d], rank[d] = key, r
    if not ({'left', 'right'} <= set(out) or {'up', 'down'} <= set(out)):
        return {}, ''
    return out, src


def option_for(keys, functions=()):
    """The keys -> the Option, mode route: a fixed mode whose layout holds every known key (and whose other directions
    press no key the controls give another use: `functions` = keys with a use), else user-defined keys (core 3.01.10+)."""
    for route in ('sinclair1', 'sinclair2', 'cursor'):
        layout = joy.FIXED[route]
        spare = set(layout[d] for d in layout if d not in keys)
        if all(layout.get(d) == k for d, k in keys.items()) and not spare & set(functions):
            return joy.Option(route)
    return joy.parse('keys:' + ','.join('%s=%s' % (d, keys[d]) for d in joy.MD_ORDER if d in keys))


def plan(found, record=None, notes=None):
    """look()'s result (and the notes' own `- Joystick:` line, which decides) -> (verdict, Option or None, why).
    verdict: 'not needed' | 'mode' | 'patch' | 'unknown'."""
    own, evidence = joy.setting(notes or '')
    if own is not None:
        if own.route == 'none':
            return 'not needed', None, 'the notes: none%s' % (': ' + evidence if evidence else '')
        return ('patch' if own.route == 'patch' else 'mode'), own, 'the notes\' `- Joystick:` line'
    if found['kempston']:
        how = {'read': 'it reads port 0x1F%s' % (' (%s)' % ' '.join(found['reads']) if found['reads'] else ''),
               'word': 'its text or controls name Kempston',
               'lead': 'code at %s looks like a port 0x1F read: confirm, else write the `- Joystick:` line' % ' '.join(found['reads'])}
        return 'not needed', None, 'the game has Kempston: ' + how[found['kempston']]
    if found['keys']:
        used = [k.get('key') for k in (record or {}).get('keys') or [] if k.get('function') not in (None, 'unknown')]
        used += [k for k, f in controls.person_lines(notes)[0].items() if f != 'unknown']
        opt = option_for(found['keys'], used)
        return 'mode', opt, 'fixed keys %s from %s' % (' '.join('%s=%s' % x for x in sorted(found['keys'].items())),
                                                        found['keys_from'])
    why = 'no fixed keys known by words: write `- Controls:` (KEY function, ...) or `- Joystick: none: why`'
    if found['machine_keys']:
        why += '; the machine player measured %s (check them)' % ' '.join('%s=%s' % x for x in sorted(found['machine_keys'].items()))
    return 'unknown', None, why


def held(opt, notes):
    """Why the option is not made by itself, or None: no emulator here shows user-defined keys, so until a real Next has,
    only a game whose own `- Joystick:` line asks gets them."""
    if opt is not None and opt.route == 'keys' and not KEYS_PROVEN and joy.setting(notes or '')[0] is None:
        return 'user-defined keys wait for a test on a real Next: write `- Joystick: %s: evidence` or take the patch route' % opt.text()
    return None


def report(found, record=None, notes=None):
    """The survey's section, as lines."""
    verdict, opt, why = plan(found, record, notes)
    have = {'read': 'yes, port 0x1F is read', 'word': 'yes by its words', 'lead': 'likely (to confirm)', None: 'none found'}
    out = ['## Joystick (nexclash/joyauto; docs/JOYSTICK.md)',
           '- Kempston in the original: %s. Menu words found: %s.' % (have[found['kempston']], ', '.join(found['choices']) or 'none')]
    route = {'not needed': 'not needed', 'mode': 'mode without patching (%s)' % (opt.text() if opt else ''),
             'patch': 'patch (%s)' % (opt.text() if opt else ''), 'unknown': 'not decided'}[verdict]
    out.append('- Route: %s. %s.' % (route, why))
    if verdict == 'mode':
        out.append('- %s.' % (held(opt, notes) or 'A new game gets this option by itself at packaging (off by default)'))
    return out


# ------------------------------------------------------------------------------------------- the build with the option
def _bank_at(nex, bank):
    from . import nxc
    at = 512 + len(nxc.nex_screen(nex))
    for n in nxc.nex_banks(nex):
        if n == bank:
            return at
        at += 16384
    raise ValueError('the .nex has no bank %d' % bank)


def mode_variant(nex, opt):
    """The finished .nex with joystick 1's mode set at the start: same length and layout, only the stub's bank differs."""
    from . import z80tonex as zt
    at = _bank_at(nex, zt.STUB_BANK)
    bank = bytearray(nex[at:at + 16384])
    plain = joy.stub_code(None, True)
    if bank[:0x1000].count(plain) != 1:
        raise ValueError('the stub has no 50 Hz write to replace (a 60 Hz build, or a joystick build already)')
    code = joy.stub_code(opt, True) + b'\xC9'
    if any(bank[TRAMPOLINE:TRAMPOLINE_END]) or TRAMPOLINE + len(code) > TRAMPOLINE_END:
        raise ValueError('the stub bank is not free at 0x%04X' % TRAMPOLINE)
    bank[TRAMPOLINE:TRAMPOLINE + len(code)] = code
    i = bank.find(plain)
    to = zt.STUB_ORG + TRAMPOLINE
    bank[i:i + len(plain)] = b'\xCD' + bytes([to & 255, to >> 8]) + bytes(len(plain) - 3)
    return nex[:at] + bytes(bank) + nex[at + 16384:]


def sites_line(notes):
    """`- Joystick sites: [bankN:]ADDR[:fire|all],...; org ADDR; ram ADDR` (hex) -> ([(bank, addr, merge)], org, ram)."""
    for line in (notes or '').splitlines():
        if line.startswith(SITES_KEY):
            m = re.match(r'\s*([^;]+);\s*org\s+(\S+?);\s*ram\s+(\S+?)\s*$', line[len(SITES_KEY):])
            if not m:
                raise ValueError('%s wants "ADDR,...; org ADDR; ram ADDR"' % SITES_KEY)
            sites = []
            for s in m.group(1).split(','):
                p = s.strip().split(':')
                bank = int(p.pop(0)[4:]) if p[0].lower().startswith('bank') else None
                sites.append((bank, int(p[0], 16), p[1] if len(p) > 1 else 'all'))
            return sites, int(m.group(2), 16), int(m.group(3), 16)
    raise ValueError('the patch route needs the notes line "%s ADDR,...; org ADDR; ram ADDR"' % SITES_KEY)


def patch_variant(nex, opt, notes, is128, port7ffd=0):
    """The finished .nex with the notes' keyboard reads hooked (joystick.apply_snap on its banks). The hooks and their RAM
    must be zero in the build (the game must not use them: prove it with `python -m nexclash.joystick trial`)."""
    from . import nxc
    sites, org, ram = sites_line(notes)

    class Snap(object):
        pass
    snap = Snap()
    snap.banks, snap.is128, snap.port7ffd = dict(nxc.nex_banks(nex)), is128, port7ffd
    found = [(b, joy.site_at(joy.snap_view(snap, b), a, merge)) for b, a, merge in sites]
    size = sum(len(joy.hook(s, opt.keymap, org, ram)) for _, s in found if s.merge != 'none')
    view = joy.snap_view(snap)
    for lo, n in ((org, size), (ram, 6)):
        if lo < 0x4000 or lo + n > (0xC000 if is128 else 0x10000) or any(view[lo:lo + n]):
            raise ValueError('0x%04X-0x%04X is not free RAM in the build' % (lo, lo + n - 1))
    joy.apply_snap(snap, found, opt.keymap, org, ram)
    out = bytearray(nex)
    for b, data in snap.banks.items():
        at = _bank_at(nex, b)
        out[at:at + 16384] = data
    return bytes(out)


def released(slug, root=ROOT):
    try:
        with open(os.path.join(root, RELEASED), encoding='utf-8') as f:
            return slug in json.load(f)['released']
    except (OSError, ValueError, KeyError):
        return True                                       # no list: change nothing


def record_of(slug, root=ROOT):
    try:
        with open(os.path.join(root, 'docs', 'kb', 'games', slug + '.json'), encoding='utf-8') as f:
            return json.load(f).get('controls')
    except (OSError, ValueError):
        return None


def for_game(slug, z80, notes, record=None, root=ROOT):
    """-> (verdict, Option or None, why) for one game from its snapshot, notes and controls record."""
    from . import z80tonex as zt
    snap = zt.Z80Snapshot(z80)
    record = record if record is not None else record_of(slug, root)
    return plan(look(snap.banks, snap.is128, record, notes), record, notes)


def add(z80, out, name, m, slug, notes, say, root=ROOT):
    """nxcout.package's step: put the option into the manifest m's toggles, its builds written beside the others.
    -> the new-feature lines the patch must tell (none when nothing was added). Nothing is done for a released game
    without BUILD_KEY, an engine's own joystick toggle, or a game that does not need it; a route that cannot be built
    is said, not fatal."""
    if not slug or notes is None or (released(slug, root) and BUILD_KEY not in notes.splitlines()):
        return []
    if any(k.lower().startswith('joystick') for k in m.get('toggles', {})) or not m.get('default'):
        return []
    try:
        verdict, opt, why = for_game(slug, z80, notes, root=root)
        if verdict not in ('mode', 'patch'):
            say('Joystick  : no option made (%s)' % why)
            return []
        if held(opt, notes):
            say('Joystick  : no option made (%s)' % held(opt, notes))
            return []
        from . import z80tonex as zt
        snap = zt.Z80Snapshot(z80)
        made = {}

        def build(f):
            if f is None:
                return None
            data = open(os.path.join(out, f), 'rb').read()
            data = (mode_variant(data, opt) if verdict == 'mode'
                    else patch_variant(data, opt, notes, snap.is128, snap.port7ffd if snap.is128 else 0))
            stem = f[:-4]
            rest = stem[len(name) + 1:] if stem.startswith(name + '_') else stem
            made['%s_joystick_%s.nex' % (name, rest)] = data
            return '%s_joystick_%s.nex' % (name, rest)
        entry = joy.toggle(None, opt)[opt.menu()]
        entry['default'], entry['loading'] = build(m['default']), build(m.get('loading'))
        entry['colours'] = {k: {v: build(c.get(v)) for v in ('default', 'loading')} for k, c in m.get('colours', {}).items()}
    except (ValueError, OSError, KeyError) as e:
        say('Joystick  : no option made - %s' % e)
        return []
    for f, data in made.items():
        with open(os.path.join(out, f), 'wb') as h:
            h.write(data)
    m.setdefault('toggles', {})[opt.menu()] = entry
    say('Joystick  : option "%s" made (%s)' % (opt.menu(), why))
    return [FEATURE]


def notice(slug, z80, notes, toggles=(), root=ROOT):
    """The free pre-check's line -> (verdict 'PASS'|'WARN'|'SKIP', text). WARN: a new game with fixed keys offers no
    joystick option and its notes give no reason. Never a failure."""
    if released(slug, root) and BUILD_KEY not in (notes or '').splitlines():
        return 'SKIP', 'released before the shared option: not looked at'
    have = [t for t in toggles if t.lower().startswith('joystick')]
    if have:
        return 'PASS', 'the build offers %s' % ', '.join(have)
    verdict, opt, why = for_game(slug, z80, notes or '', root=root)
    if verdict == 'not needed':
        return ('WARN', why) if 'confirm' in why else ('PASS', 'not needed: %s' % why)
    if held(opt, notes):
        return 'WARN', 'no joystick option: %s' % held(opt, notes)
    if verdict == 'mode':
        return 'PASS', 'packaging makes "%s" (%s)' % (opt.menu(), why)
    if verdict == 'patch':
        try:
            sites_line(notes)
            return 'WARN', 'the build has no joystick option though the notes give the patch\'s sites: packaging\'s "Joystick" line says why'
        except ValueError as e:
            return 'WARN', 'no joystick option: %s' % e
    if re.search(r'(?im)^\s*(?:[-*]\s*)?Controls:.*\btyped\b', notes or ''):
        return 'PASS', 'a game played by typing: no joystick'
    return 'WARN', 'no joystick option and the notes give no reason: %s' % why


# ------------------------------------------------------------------------------------------- tests
def selfcheck():
    """Made-up data only, each part with a planted fault -> [problems]."""
    import tempfile
    from . import nxc, sdsave, z80tonex as zt
    bad = []
    mem = bytearray(0x1000)
    mem[0x10:0x14] = b'\xDB\x1F\x2F\x00'                  # IN A,($1F) / CPL
    mem[0x40:0x46] = b'\x01\x1F\x00\xED\x78\x00'          # LD BC,$001F / IN A,(C)
    mem[0x80:0x83] = b'\xDB\x1F\x00'                      # planted: data that looks like the read, nothing follows
    mem[0x90:0x93] = b'\xDB\xFE\x2F'                      # planted: the keyboard, not the joystick
    if kempston_reads(mem, 0x8000) != [0x8010, 0x8043]:
        bad.append('kempston reads %r' % kempston_reads(mem, 0x8000))
    banks = {b: bytes(16384) for b in (5, 2, 0)}
    with_word = {5: banks[5], 2: b'1 KEYBOARD 2 KEMPSTON 3 SINCLAIR'.ljust(16384), 0: banks[0]}
    got = look(with_word, False)
    if got['kempston'] != 'word' or got['choices'] != ['sinclair'] or plan(got)[0] != 'not needed':
        bad.append('a menu\'s Kempston choice: %r' % got)
    if plan(look(banks, False))[0] != 'unknown':
        bad.append('nothing known gave a route')
    for line, want in (('6 left, 7 right, 8 down, 9 up, 0 fire', 'sinclair1'), ('5 left, 8 right, 7 up', 'cursor'),
                       ('O left, P right, Q up, A down, SPACE jump', 'keys:right=P,left=O,down=A,up=Q,fire=SPACE'),
                       ('6 left, 7 right, 0 quits', 'keys:right=7,left=6')):
        notes = '- Controls: %s\n' % line
        v, o, _ = plan(look(banks, False, notes=notes), notes=notes)
        if v != 'mode' or o.text() != want:
            bad.append('route of %r: %s %s' % (line, v, o and o.text()))
    if known_keys(None, '- Controls: O left, SPACE fire\n')[0]:                       # planted: half a pair
        bad.append('one direction was taken as fixed keys')
    machine = {'keys': [{'key': k, 'function': f, 'how': 'seen to respond'} for k, f in (('O', 'left'), ('P', 'right'))]}
    if known_keys(machine, '')[0] or look(banks, False, machine)['machine_keys'] != {'left': 'O', 'right': 'P'}:
        bad.append('directions only measured were taken as known')
    if look(banks, False, notes='- Controls: O left, P right. No Kempston read.\n')['kempston']:      # planted: denied
        bad.append('"No Kempston" was read as Kempston')
    told = '- Joystick: none: the menu has one\n- Controls: O left, P right\n'
    if plan(look(banks, False, notes=told), notes=told)[0] != 'not needed':
        bad.append('the notes\' none was not kept')
    with tempfile.TemporaryDirectory() as d:
        z, n = os.path.join(d, 'T.z80'), os.path.join(d, 'T.nex')
        sdsave._test_snapshot(z)
        zt.convert(z, n, quiet=True)
        base = open(n, 'rb').read()
        pc = zt.Z80Snapshot(z).pc
        for text in ('sinclair1', 'cursor', 'keys:right=P,left=O'):
            opt = joy.parse(text)
            var = mode_variant(base, opt)
            open(n, 'wb').write(var)
            probs = joy.nex_check(n, pc, opt)
            at = _bank_at(base, zt.STUB_BANK)
            if probs or len(var) != len(base) or var[:at] != base[:at] or var[at + 16384:] != base[at + 16384:]:
                bad.append('mode variant %s: %s' % (text, probs or 'other bytes differ'))
        open(n, 'wb').write(base)
        if not joy.nex_check(n, pc, joy.parse('sinclair1')):                        # planted: the build without the option
            bad.append('the plain build passed as a Sinclair build')
        try:                                                       # planted: an option build made into one again
            mode_variant(var, joy.parse('cursor'))
            bad.append('a variant was made twice')
        except ValueError:
            pass
        # the released list, the manifest step and the notice
        os.makedirs(os.path.join(d, 'docs'))
        json.dump({'released': ['old']}, open(os.path.join(d, RELEASED), 'w'))
        notes = '- Controls: 6 left, 7 right, 8 down, 9 up, 0 fire\n'
        open(os.path.join(d, 'T_sprites.nex'), 'wb').write(base)
        qaop = '- Controls: O left, P right\n'                      # planted: user-defined keys that nobody asked for
        for slug, text, want in (('old', notes, 0), ('new', notes, 1), ('old', notes + BUILD_KEY + '\n', 1),
                                 ('new', notes + '- Joystick: none: no\n', 0), ('new', qaop, 0),
                                 ('new', qaop + '- Joystick: keys:right=P,left=O: made up\n', 1)):
            m = {'default': 'T_sprites.nex', 'loading': None, 'colours': {}, 'toggles': {}}
            got = add(z, d, 'T', m, slug, text, lambda s: None, root=d)
            if len(m['toggles']) != want or bool(got) != bool(want):
                bad.append('add %s %r: %r' % (slug, text[-30:], m['toggles']))
        if notice('new', z, notes, root=d)[0] != 'PASS' or notice('new', z, 'no controls\n', root=d)[0] != 'WARN' \
                or notice('new', z, '- Joystick: none: typed game\n', root=d)[0] != 'PASS' \
                or notice('old', z, '', root=d)[0] != 'SKIP':
            bad.append('the pre-check notice')
        if notice('new', z, qaop, root=d)[0] != 'WARN' or notice('new', z, notes + '- Joystick: patch:right=P,left=O: x\n%s 0x8002; org 9000; ram 91F0\n' % SITES_KEY, root=d)[0] != 'WARN':
            bad.append('an option that was not made was not said')
        # patch route: a site and free RAM; a used place is refused
        line = notes + '- Joystick: patch:right=P,left=O: made up\n'
        code = b'\x3E\xDF\xDB\xFE\x2F\x00\x00\x00'
        two = bytearray(nxc.nex_banks(base)[2])
        two[:len(code)] = code
        two[0x1000:0x1400] = bytes(0x400)                          # free RAM for the hooks at 0x9000
        at = _bank_at(base, 2)
        hooked = base[:at] + bytes(two) + base[at + 16384:]
        opt = joy.parse('patch:right=P,left=O')
        free = 0x9000
        got = patch_variant(hooked, opt, line + '%s 0x8002; org %X; ram %X\n' % (SITES_KEY, free, free + 0x1F0), False)
        if len(got) != len(hooked) or got[at + 2] != 0xCD or got[at + free - 0x8000] == 0:
            bad.append('patch variant')
        try:
            patch_variant(hooked, opt, line + '%s 0x8002; org 8000; ram %X\n' % (SITES_KEY, free), False)
            bad.append('hooks over used bytes were written')
        except ValueError:
            pass
    return bad


def main(argv):
    if not argv:
        bad = selfcheck()
        print('\n'.join('FAIL ' + x for x in bad) or 'OK: joyauto self-check')
        return 1 if bad else 0
    import argparse
    ap = argparse.ArgumentParser(prog='python -m nexclash.joyauto', description=__doc__.split('\n')[0])
    ap.add_argument('cmd', choices=['look'])
    ap.add_argument('snapshot')
    ap.add_argument('--notes')
    ap.add_argument('--folder', help='the runner folder (discover report)')
    a = ap.parse_args(argv)
    from . import z80tonex as zt
    snap = zt.Z80Snapshot(a.snapshot)
    notes = open(a.notes, encoding='utf-8').read() if a.notes else None
    rep = controls.discover_report(a.folder) if a.folder else None
    record = controls.from_discover(rep, notes) if rep else (
        record_of(os.path.splitext(os.path.basename(a.notes))[0]) if a.notes else None)
    print('\n'.join(report(look(snap.banks, snap.is128, record, notes), record, notes)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
