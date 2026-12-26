"""Outline, body and inside of the sprite figures as pure data (owner, 2026-12-26: "it's essentially just painting"): no
assembling, no code path, the same speed. Everything here changes 4-bit sprite pattern bytes of a finished .nex.

A paint file (the colours json, docs/COLOURS.md) may have a section "figures" beside its "entries":
  "figures": {"*": {"outline": 0}, "agent": {"outline": 9, "inside": 4, "body": 12}, "agent:3": {...}}
A name is '*' (every figure), a kind, or one picture (the later goes first). Each part gets a palette entry 1-15; outline 0 takes
the outline away; an outline number gives one to a figure that has none (up, down, left, right; its margin holds it). Single
pixels (several body colours) stay in "entries". A colour a hook writes while the game runs (a room's, a level's) goes to the
entry of its part only: give that part one of the free entries and the figure no longer follows it.

An engine declares, and needs no other code for it:
  RECOLOUR['roles'] = dict(banks=(13,), body=1, inside=2, outline=3)     patterns from the first byte of the first bank;
      optional: at (first byte), count (how many patterns, when the bank holds other data behind them), bare = {kind: why it can have no outline (an opaque tile)}
  paint_figures(nex) -> {'kind' or 'kind:picture': (columns, [pattern numbers, by rows; None = no sprite there])}
Patterns shared by pictures must be shared WITH their outline drawn (or their margin): two pictures that need different pixels
in one pattern are refused by name.
option() makes the NXC option from it (nexclash/figoutline), called for every such engine behind its auto (buildcore).
"""
import json
import os

from . import figoutline

PARTS = ('body', 'inside', 'outline')
SECTION = 'figures'
PAT = 128                                            # bytes of a 16 x 16 4-bit pattern


def roles(mod):
    """The engine's declaration, or None (an engine from before it)."""
    r = (getattr(mod, 'RECOLOUR', None) or {}).get('roles')
    return r if r and hasattr(mod, 'paint_figures') else None


def problems(r):
    """What is wrong with a declaration."""
    if not isinstance(r, dict) or not r.get('banks') or any(type(r.get(p)) is not int for p in PARTS):
        return ["RECOLOUR['roles'] needs banks, body, inside, outline"]
    v = [r[p] for p in PARTS]
    out = [] if all(1 <= n <= 15 for n in v) else ['a part is no palette entry 1-15']
    return out + ([] if len(set(v)) == 3 else ['body, inside and outline must be three entries: %s' % v])


def free(r):
    """The palette entries left for painting."""
    return [n for n in range(1, 16) if n not in {r[p] for p in PARTS}]


def check_rules(rules):
    """A paint file's section as it must be; ValueError otherwise."""
    for name, rule in rules.items():
        if not isinstance(rule, dict) or set(rule) - set(PARTS):
            raise ValueError('figures %s: only %s' % (name, ', '.join(PARTS)))
        for p, n in rule.items():
            if type(n) is not int or not (0 if p == 'outline' else 1) <= n <= 15:
                raise ValueError('figures %s: %s %r is no palette entry 1-15%s' % (name, p, n, ' or 0' if p == 'outline' else ''))
    return rules


def rule_for(rules, name):
    out = {}
    for k in ('*', name.split(':')[0], name):
        out.update(rules.get(k) or {})
    return out


def pixels(data, cols, pats):
    """A figure's {(x, y): palette entry}."""
    out = {}
    for i, p in enumerate(pats):
        if p is None:
            continue
        ox, oy, d = 16 * (i % cols), 16 * (i // cols), data[PAT * p:PAT * p + PAT]
        if len(d) != PAT:
            raise ValueError('pattern %d lies outside the pattern banks' % p)
        for k, b in enumerate(d):
            if b:
                x, y = ox + 2 * (k & 7), oy + (k >> 3)
                if b >> 4:
                    out[x, y] = b >> 4
                if b & 15:
                    out[x + 1, y] = b & 15
    return out


def room(px, cols, pats, r):
    """The outline pixels of a figure that its sprites do not hold: empty = the 1-pixel margin is there."""
    body = {p for p, v in px.items() if v != r['outline']}
    return sorted((x, y) for x, y in figoutline.outline(body)
                  if not (0 <= x < 16 * cols and 0 <= y and (y // 16) * cols + x // 16 < len(pats)
                          and pats[(y // 16) * cols + x // 16] is not None))


def apply(data, figures, r, rules):
    """The pattern bytes with a paint file's rules on them."""
    check_rules(rules)
    kinds = {n.split(':')[0] for n in figures}
    for k in rules:
        if k != '*' and k not in kinds and k not in figures:
            raise ValueError('figures: this game has no "%s" (%s)' % (k, ', '.join(sorted(kinds))))
    out, done = bytearray(data), {}
    for name, (cols, pats) in sorted(figures.items()):
        rule = rule_for(rules, name)
        px = pixels(data, cols, pats)
        new = {p: next((rule[q] for q in PARTS if v == r[q] and q in rule), v) for p, v in px.items()}
        if rule.get('outline') and name.split(':')[0] not in r.get('bare', {}) and r['outline'] not in px.values():
            lost = room(px, cols, pats, r)
            if lost:
                raise ValueError('figures %s: no margin for an outline (%d pixels)' % (name, len(lost)))
            new.update((p, rule['outline']) for p in figoutline.outline(px))
        for i, p in enumerate(pats):
            if p is None:
                continue
            ox, oy = 16 * (i % cols), 16 * (i // cols)
            d = bytes(new.get((ox + x, oy + y), 0) << 4 | new.get((ox + x + 1, oy + y), 0) for y in range(16) for x in range(0, 16, 2))
            if done.setdefault(p, (d, name))[0] != d:
                raise ValueError('figures %s and %s share a pattern: give both the same' % (done[p][1], name))
            out[PAT * p:PAT * p + PAT] = d
    return bytes(out)


def _read(nex, r):
    from . import recolour as rc
    banks = rc.banks(nex)
    if any(b not in banks for b in r['banks']):
        raise ValueError('no pattern bank %s in this .nex' % (r['banks'],))
    return b''.join(banks[b] for b in r['banks'])


def dress(nex, mod, rules):
    """A build with the section's rules on its patterns -> (.nex bytes, banks changed)."""
    from . import recolour as rc
    r = roles(mod)
    if not r:
        raise ValueError('this engine declares no figure parts (docs/ENGINE_CONTRACT.md): the "figures" section cannot be used')
    raw, at = _read(nex, r), r.get('at', 0)
    new = raw[:at] + apply(raw[at:], mod.paint_figures(nex), r, rules)
    size = len(raw) // len(r['banks'])
    return rc.splice(nex, {b: new[i * size:(i + 1) * size] for i, b in enumerate(r['banks'])})


def check(nex, mod):
    """A new engine's build against the contract -> (faults, facts for the notes): the three parts apart, 1 pixel of margin
    round every figure, every pattern in a figure, an outline that can go and come as data alone."""
    r = roles(mod)
    if not r:
        return ['no figure parts declared (RECOLOUR roles, paint_figures)'], ''
    bad = problems(r)
    if bad:
        return bad, ''
    data, figs, bare = _read(nex, r)[r.get('at', 0):], mod.paint_figures(nex), r.get('bare', {})
    data = data[:PAT * r['count']] if 'count' in r else data
    used = {p for _c, ps in figs.values() for p in ps if p is not None}
    loose = [p for p in range(len(data) // PAT) if p not in used and any(data[PAT * p:PAT * p + PAT])]
    if loose:
        bad.append('patterns in no figure: %s' % loose[:8])
    tight, lined = [], 0
    for name, (cols, ps) in sorted(figs.items()):
        px = pixels(data, cols, ps)
        lined += r['outline'] in px.values()
        if name.split(':')[0] not in bare and room(px, cols, ps, r):
            tight.append(name)
    if not figs:
        bad.append('no figure')
    if tight:
        bad.append('no 1-pixel margin round %d of %d figures: %s' % (len(tight), len(figs), ', '.join(tight[:6])))
    else:
        try:
            off = dress(nex, mod, {'*': {'outline': 0}})[0]
            on = dress(off, mod, {'*': {'outline': r['outline']}})[0]
            if not lined and off != nex:
                bad.append('taking away no outline changed the build')
            if on == off:
                bad.append('no figure can have an outline')
        except ValueError as e:
            bad.append(str(e))
    return bad, '%d figures, %d with an outline, margin round all%s; %d palette entries free for painting' % (
        len(figs), lined, ' but %s' % ', '.join(sorted(bare)) if bare else '', len(free(r)))


def option(mod, out, name, say=print):
    """The NXC outline option of a build, from its own patterns: NAME_outline.nex or NAME_nooutline.nex (and _loading, colour
    sets) + its entry in NAME_outputs.json. Nothing to do: no declaration, or the engine offers its own. -> the menu name."""
    decl = os.path.join(out, name + '_outputs.json')
    r = roles(mod)
    if not r:
        return None
    d = json.load(open(decl)) if os.path.exists(decl) else {}
    if set(d.get('toggles', {})) & {figoutline.MENU, figoutline.MENU_ON}:
        return None
    if not d:
        have = lambda f: f if os.path.exists(os.path.join(out, f)) else None     # noqa: E731
        d = {'default': have(name + '_sprites.nex'), 'loading': have(name + '_sprites_loading.nex'), 'plain': have(name + '.nex')}
    if not d.get('default'):
        return None
    read = lambda f: open(os.path.join(out, f), 'rb').read()     # noqa: E731
    first = read(d['default'])
    data = _read(first, r)[r.get('at', 0):]
    lined = any(r['outline'] in pixels(data, c, p).values() for c, p in mod.paint_figures(first).values())
    word, rules = ('nooutline', {'*': {'outline': 0}}) if lined else ('outline', {'*': {'outline': r['outline']}})

    def twin(f):
        if not f:
            return None
        g = f[:-4].replace('_sprites', '', 1) + '_' + word + '.nex'
        open(os.path.join(out, g), 'wb').write(dress(read(f), mod, rules)[0])
        return g
    sets = {k: {v: twin(c.get(v)) for v in ('default', 'loading')} for k, c in (d.get('colours') or {}).items()}
    entry = (figoutline.toggle if lined else figoutline.toggle_on)(twin(d['default']), twin(d.get('loading')), sets)
    d.setdefault('toggles', {}).update(entry)
    json.dump(d, open(decl, 'w'), indent=1)
    menu = next(iter(entry))
    say('Outline   : NXC option "%s" made from the patterns alone (%s)' % (menu, entry[menu]['default']))
    return menu


def selfcheck():
    """On a made-up .nex: several colours, an outline painted, taken away and given, and the refusals."""
    import types
    from . import recolour as rc, z80tonex as zt
    bad, want = [], lambda ok, why: ok or bad.append('figpaint: ' + why)
    r = dict(banks=(zt.BANK_FILE_ORDER[0],), body=1, inside=2, outline=3, bare={'tile': 'opaque'})
    man = {(x, y) for x in range(10, 22) for y in range(3, 12)}
    px = {p: 1 if p[0] in (10, 21) or p[1] in (3, 11) else 2 for p in man}

    def pack(px, n):
        d = bytearray()
        for i in range(n):
            d += bytes(px.get((16 * i + x, y), 0) << 4 | px.get((16 * i + x + 1, y), 0) for y in range(16) for x in range(0, 16, 2))
        return bytes(d)

    def nex(px):
        hdr = bytearray(512)
        hdr[:4] = b'Next'
        hdr[18 + r['banks'][0]] = 1
        return bytes(hdr) + (pack(px, 2) + b'\x11' * PAT).ljust(16384, b'\0')
    figs = {'man:0': (2, [0, 1]), 'tile': (1, [2])}
    mod = types.SimpleNamespace(RECOLOUR={'roles': r}, paint_figures=lambda n: figs)
    plain, ring = nex(px), nex({**px, **{p: 3 for p in figoutline.outline(man)}})
    got = lambda n: pixels(_read(n, r), 2, [0, 1])     # noqa: E731
    want(dress(ring, mod, {'*': {'outline': 0}})[0] == plain, 'outline not taken away')
    want(dress(plain, mod, {'*': {'outline': 3}})[0] == ring, 'outline not given')
    g = got(dress(ring, mod, {'*': {'outline': 9}, 'man': {'inside': 5}, 'man:0': {'body': 12}})[0])
    want({v for p, v in g.items() if p not in man} == {9} and {g[p] for p in man} == {5, 12}, 'three colours not given')
    want(check(plain, mod)[0] == [] and check(ring, mod)[0] == [] and '12 palette entries' in check(ring, mod)[1], 'a good build refused')

    def refused(why, f):
        try:
            f()
            bad.append('figpaint: accepted ' + why)
        except ValueError:
            pass
    tight = nex({(x - 10, y): v for (x, y), v in px.items()})
    want(any('margin' in x for x in check(tight, mod)[0]), 'a figure with no margin passed')
    want(any('in no figure' in x for x in check(plain, types.SimpleNamespace(RECOLOUR={'roles': r}, paint_figures=lambda n: {'man': (2, [0, 1])}))[0]),
         'a pattern of no figure passed')
    few = types.SimpleNamespace(RECOLOUR={'roles': dict(r, count=2)}, paint_figures=lambda n: {'man': (2, [0, 1])})
    want(check(plain, few)[0] == [], 'data behind the counted patterns taken for a pattern')
    refused('an outline with no margin', lambda: dress(tight, mod, {'*': {'outline': 3}}))
    refused('an unknown figure', lambda: dress(ring, mod, {'dog': {'body': 4}}))
    refused('a colour 16', lambda: dress(ring, mod, {'*': {'body': 16}}))
    refused('a transparent body', lambda: dress(ring, mod, {'*': {'body': 0}}))
    refused('an engine with no declaration', lambda: dress(ring, types.SimpleNamespace(RECOLOUR={}), {'*': {'outline': 0}}))
    two = types.SimpleNamespace(RECOLOUR={'roles': r}, paint_figures=lambda n: {'a': (2, [0, 1]), 'b': (2, [0, 1])})
    refused('two colours in one shared pattern', lambda: dress(ring, two, {'a': {'body': 5}}))
    want(problems(dict(r, inside=3)) != [] and problems({'banks': (1,)}) != [], 'parts in one entry passed')
    # through recolour: the section beside the entries, taken off again by a map without it
    mod.recolour = lambda n, cmap: (ring, {'keys': sorted(cmap)})
    out, info = rc.repaint(mod, plain, {'k': [1, 0, [0] * 8], SECTION: {'*': {'outline': 0}}})
    want(out == plain and info['keys'] == ['k'] and rc.repaint(mod, plain, {})[0] == ring, 'repaint: section or its way back')
    return bad


if __name__ == '__main__':
    b = selfcheck()
    print('figpaint selfcheck: %s' % ('PASS' if not b else 'FAIL ' + '; '.join(b)))
    raise SystemExit(1 if b else 0)
