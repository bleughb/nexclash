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
      optional: at (first byte), count (how many patterns, when the bank holds other data behind them), bare = {kind: why it can have no outline (an opaque tile)},
      open = {'kind:picture': why} for pictures whose drawing leaves the outline open somewhere on purpose (along a ground shadow)
      and whose sprites have no room there: an outline given to them fills only what the sprites hold,
      insides = {kind: entry} for kinds whose inside is another entry than `inside`
  paint_figures(nex) -> {'kind' or 'kind:picture': (columns, [pattern numbers, by rows; None = no sprite there])}
      or, sprites that lie on no grid: ('at', [(x, y, pattern number), ...]), dots from the figure's corner
Patterns a hook makes while the game runs (no figure in the .nex to read): RECOLOUR['roles'] = dict(made='why', body=1, inside=2,
outline=3), and dress_figures(nex, rules) -> .nex bytes instead of paint_figures: the engine's own way to the same rules, as data
(its palettes, its outline flags); its figures' names come from RECOLOUR['roles']['kinds']. Such an engine that draws on Layer 2 adds
entries = {kind: (its palette entries)}, all of each kind: the look then tells two kinds that touch apart (tools/bulkmode.py).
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
    return r if r and hasattr(mod, 'dress_figures' if 'made' in r else 'paint_figures') else None


def problems(r):
    """What is wrong with a declaration."""
    if not isinstance(r, dict) or not (r.get('banks') or r.get('made')) or any(type(r.get(p)) is not int for p in PARTS):
        return ["RECOLOUR['roles'] needs banks (or made), body, inside, outline"]
    if 'made' in r and (r.get('banks') or len(str(r['made']).split()) < 3 or not r.get('kinds')):
        return ['figure patterns made at run time need a reason of three words or more, the kinds, and no banks']
    if 'entries' in r:
        had = [e for es in r['entries'].values() for e in es]
        if not r.get('kinds') or set(r['entries']) != set(r['kinds']) or len(set(had)) != len(had) or not all(type(e) is int and 0 <= e < 256 for e in had):
            return ['entries: every kind of `kinds` needs palette entries 0-255 that no other kind has']
    v = [r[p] for p in PARTS]
    for k, n in (r.get('insides') or {}).items():
        if type(n) is not int or not 1 <= n <= 15 or n in (r['body'], r['outline']):
            return ['insides %s: %r is no palette entry of its own' % (k, n)]
    if any(len(str(w).split()) < 3 for w in (r.get('open') or {}).values()):
        return ['open: each picture needs a reason of three words or more']
    out = [] if all(1 <= n <= 15 for n in v) else ['a part is no palette entry 1-15']
    return out + ([] if len(set(v)) == 3 else ['body, inside and outline must be three entries: %s' % v])


def parts(r, name):
    """{part: palette entry} of one figure: `inside` by its kind where the engine says so (insides)."""
    return dict({p: r[p] for p in PARTS}, inside=(r.get('insides') or {}).get(name.split(':')[0], r['inside']))


def free(r):
    """The palette entries left for painting."""
    return [n for n in range(1, 16) if n not in {r[p] for p in PARTS} | set((r.get('insides') or {}).values())]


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


def pieces(fig):
    """A figure's sprites as [(x, y, pattern)], from a grid or from placed ones."""
    cols, pats = fig
    if cols == 'at':
        return [tuple(p) for p in pats]
    return [(16 * (i % cols), 16 * (i // cols), p) for i, p in enumerate(pats) if p is not None]


def pattern(data, p):
    """A pattern's {(x, y): palette entry}."""
    d = data[PAT * p:PAT * p + PAT]
    if p < 0 or len(d) != PAT:
        raise ValueError('pattern %d lies outside the pattern banks' % p)
    return {(2 * (k & 7) + i, k >> 3): v for k, b in enumerate(d) if b for i, v in ((0, b >> 4), (1, b & 15)) if v}


def pixels(data, fig):
    """A figure's {(x, y): palette entry}; two sprites that hold one dot in two entries are refused."""
    out = {}
    for ox, oy, p in pieces(fig):
        for (x, y), v in pattern(data, p).items():
            if out.setdefault((ox + x, oy + y), v) != v:
                raise ValueError('pattern %d and another hold one dot in two colours' % p)
    return out


def room(px, fig, r):
    """The outline pixels of a figure that its sprites do not hold: empty = the 1-pixel margin is there."""
    body = {p for p, v in px.items() if v != r['outline']}
    boxes = [(x, y) for x, y, _p in pieces(fig)]
    return sorted((x, y) for x, y in figoutline.outline(body) if not any(0 <= x - a < 16 and 0 <= y - b < 16 for a, b in boxes))


def apply(data, figures, r, rules):
    """The pattern bytes with a paint file's rules on them."""
    check_rules(rules)
    kinds = {n.split(':')[0] for n in figures}
    for k in rules:
        if k != '*' and k not in kinds and k not in figures:
            raise ValueError('figures: this game has no "%s" (%s)' % (k, ', '.join(sorted(kinds))))
    out, done = bytearray(data), {}
    for name, fig in sorted(figures.items()):
        rule, own_ = rule_for(rules, name), parts(r, name)
        px = pixels(data, fig)
        new = {p: next((rule[q] for q in PARTS if v == own_[q] and q in rule), v) for p, v in px.items()}
        if rule.get('outline') and name.split(':')[0] not in r.get('bare', {}) and r['outline'] not in px.values():
            lost = room(px, fig, r)
            if lost and name not in (r.get('open') or {}):
                raise ValueError('figures %s: no margin for an outline (%d pixels)' % (name, len(lost)))
            new.update((p, rule['outline']) for p in figoutline.outline(px) if p not in lost)
        for ox, oy, p in pieces(fig):
            own = pattern(data, p)                       # a dot another sprite of the figure holds stays that one's
            dot = lambda x, y: new.get((ox + x, oy + y), 0) if (x, y) in own or (ox + x, oy + y) not in px else 0     # noqa: E731,B023
            d = bytes(dot(x, y) << 4 | dot(x + 1, y) for y in range(16) for x in range(0, 16, 2))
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
    if 'made' in r:
        check_rules(rules)
        if set(k.split(':')[0] for k in rules) - {'*', *r['kinds']}:
            raise ValueError('figures: this game has only %s' % ', '.join(sorted(r['kinds'])))
        new = mod.dress_figures(nex, rules)
        if len(new) != len(nex) and (len(new) < len(nex) or (len(new) - len(nex)) % 16384):     # a longer recipe may take a bank more
            raise ValueError('dress_figures changed the size of the build')
        old, now = rc.banks(nex), rc.banks(new)
        return new, [b for b in sorted(old) if old[b] != now[b]]
    raw, at = _read(nex, r), r.get('at', 0)
    new = raw[:at] + apply(raw[at:], mod.paint_figures(nex), r, rules)
    size = len(raw) // len(r['banks'])
    return rc.splice(nex, {b: new[i * size:(i + 1) * size] for i, b in enumerate(r['banks'])})


def _check_made(nex, mod, r):
    """The same promises of an engine whose hooks make the patterns: each part changes alone, for all figures and for one."""
    bad, last = [], {'*': {'outline': 0}}
    try:
        off = dress(nex, mod, last)[0]
        on = dress(off, mod, {'*': {'outline': r['outline']}})[0]
        if on == off:
            bad.append('no figure can have an outline')
        if dress(on, mod, last)[0] != off:
            bad.append('the outline does not go as it came')
        # any entry that shows a change: two of a figure's own may hold one colour
        one = lambda who, p: next((x for n in range(1, 16) if n != r[p] for x in [dress(on, mod, {who: {p: n}})[0]] if x != on), on)     # noqa: E731
        for who in ['*', *sorted(r['kinds'])]:
            got = [one(who, p) for p in PARTS]
            if len({on, *got}) != 4 and who not in r.get('bare', {}):
                bad.append('%s: body, inside and outline do not change one by one' % who)
    except ValueError as e:
        bad.append(str(e))
    return bad, '%d kinds, patterns made at run time (%s); %d palette entries free for painting' % (len(r['kinds']), r['made'], len(free(r)))


def check(nex, mod):
    """A new engine's build against the contract -> (faults, facts for the notes): the three parts apart, 1 pixel of margin
    round every figure, every pattern in a figure, an outline that can go and come as data alone."""
    r = roles(mod)
    if not r:
        return ['no figure parts declared (RECOLOUR roles, paint_figures)'], ''
    bad = problems(r)
    if bad:
        return bad, ''
    if 'made' in r:
        return _check_made(nex, mod, r)
    data, figs, bare = _read(nex, r)[r.get('at', 0):], mod.paint_figures(nex), r.get('bare', {})
    data = data[:PAT * r['count']] if 'count' in r else data
    used = {p for f in figs.values() for _x, _y, p in pieces(f)}
    loose = [p for p in range(len(data) // PAT) if p not in used and any(data[PAT * p:PAT * p + PAT])]
    if loose:
        bad.append('patterns in no figure: %s' % loose[:8])
    tight, lined, may, needs = [], 0, r.get('open') or {}, set()
    for name, fig in sorted(figs.items()):
        try:
            px = pixels(data, fig)
        except ValueError as e:
            return bad + ['%s: %s' % (name, e)], ''
        lined += r['outline'] in px.values()
        if name.split(':')[0] not in bare and room(px, fig, r):
            needs.add(name)
            if name not in may:
                tight.append(name)
    if not figs:
        bad.append('no figure')
    lone = sorted(set(r.get('insides') or {}) - {n.split(':')[0] for n in figs})
    if lone:
        bad.append('insides names no figure: %s' % ', '.join(lone[:6]))
    if set(may) - needs:
        bad.append('open names pictures that have their margin, or none: %s' % ', '.join(sorted(set(may) - needs)[:6]))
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
        len(figs), lined, ' but %s' % ', '.join([*sorted(bare), *sorted(may)]) if bare or may else '', len(free(r)))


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
    if 'made' in r:
        lined = dress(first, mod, {'*': {'outline': 0}})[0] != first
    else:
        data = _read(first, r)[r.get('at', 0):]
        lined = any(r['outline'] in pixels(data, f).values() for f in mod.paint_figures(first).values())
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
    got = lambda n: pixels(_read(n, r), (2, [0, 1]))     # noqa: E731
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
    o = types.SimpleNamespace(RECOLOUR={'roles': dict(r, open={'man:0': 'open along the shadow'})}, paint_figures=mod.paint_figures)
    want(check(tight, o)[0] == [] and 'man:0' in check(tight, o)[1], 'a picture named as open refused')
    given, small = got(dress(tight, o, {'*': {'outline': 3}})[0]), {(x - 10, y) for x, y in man}
    want({p for p, v in given.items() if v == 3} == {p for p in figoutline.outline(small) if p[0] >= 0}, 'an open picture: not the outline its sprites hold')
    want(any('have their margin' in x for x in check(plain, o)[0]), 'open: a picture with its margin passed')
    want(problems(dict(r, open={'man:0': 'x'})) != [], 'open with no reason passed')
    refused('an outline with no margin', lambda: dress(tight, mod, {'*': {'outline': 3}}))
    refused('an unknown figure', lambda: dress(ring, mod, {'dog': {'body': 4}}))
    refused('a colour 16', lambda: dress(ring, mod, {'*': {'body': 16}}))
    refused('a transparent body', lambda: dress(ring, mod, {'*': {'body': 0}}))
    refused('an engine with no declaration', lambda: dress(ring, types.SimpleNamespace(RECOLOUR={}), {'*': {'outline': 0}}))
    two = types.SimpleNamespace(RECOLOUR={'roles': r}, paint_figures=lambda n: {'a': (2, [0, 1]), 'b': (2, [0, 1])})
    refused('two colours in one shared pattern', lambda: dress(ring, two, {'a': {'body': 5}}))
    r2 = dict(r, insides={'man': 5})                 # a kind whose inside is another entry
    want(parts(r2, 'man:0')['inside'] == 5 and parts(r2, 'tile')['inside'] == 2 and 5 not in free(r2) and problems(r2) == []
         and problems(dict(r, insides={'man': 3})) != [], 'a kind with its own inside entry')
    dots = bytes(PAT - 2) + bytes([0x55, 0x22])
    want(apply(dots, {'man': (1, [0])}, r2, {'man': {'inside': 9}})[-2:] == bytes([0x99, 0x22])
         and apply(dots, {'man': (1, [0])}, r, {'man': {'inside': 9}})[-2:] == bytes([0x55, 0x99]), 'the inside rule of such a kind')
    want(problems(dict(r, inside=3)) != [] and problems({'banks': (1,)}) != [], 'parts in one entry passed')
    # sprites on no grid: the second one starts 14 dots on, two columns under the first; the same rules, the same way back
    def placed(px, xs=(0, 14)):
        d = b''.join(pack({(x - o, y): v for (x, y), v in px.items() if o <= x < o + 16 and (i == 0 or x >= 16)}, 1) for i, o in enumerate(xs))
        hdr = bytearray(nex({})[:512])
        return bytes(hdr) + (d + b'\x11' * PAT).ljust(16384, b'\0')
    free_ = types.SimpleNamespace(RECOLOUR={'roles': r}, paint_figures=lambda n: {'man': ('at', [(0, 0, 0), (14, 0, 1)]), 'tile': (1, [2])})
    line = {**px, **{p: 3 for p in figoutline.outline(man)}}
    want(check(placed(line), free_)[0] == [] and dress(placed(line), free_, {'*': {'outline': 0}})[0] == placed(px), 'placed sprites: outline not taken away')
    want(pixels(_read(dress(placed(px), free_, {'man': {'outline': 9}})[0], r), ('at', [(0, 0, 0), (14, 0, 1)])) ==
         {p: 9 if v == 3 else v for p, v in line.items()}, 'placed sprites: outline not given')
    gap = types.SimpleNamespace(RECOLOUR={'roles': r}, paint_figures=lambda n: {'man': ('at', [(0, 0, 0), (17, 0, 1)]), 'tile': (1, [2])})
    want(any('margin' in x for x in check(placed(px, (0, 17)), gap)[0]), 'placed sprites with a gap in the margin passed')
    # patterns made at run time: an engine whose data are three entries and a flag
    def own(n, rules, parts=PARTS):
        o = bytearray(n)
        for q, v in rule_for(rules, 'man').items():
            if q in parts:
                o[512 + PARTS.index(q)] = v
        return bytes(o)
    m = dict(made='drawn by the hook', kinds=('man',), body=1, inside=2, outline=3)
    want(problems(m) == [] and check(nex(px), types.SimpleNamespace(RECOLOUR={'roles': m}, dress_figures=own))[0] == [], 'patterns made at run time refused')
    want(check(nex(px), types.SimpleNamespace(RECOLOUR={'roles': m}, dress_figures=lambda n, u: own(n, u, ('body', 'outline'))))[0] != [], 'a part that cannot be painted passed')
    want(problems(dict(m, made='yes')) != [] and problems(dict(m, banks=(1,))) != [], 'patterns made at run time with no reason passed')
    two = dict(m, kinds=('a', 'b'))
    want(problems(dict(two, entries={'a': (1, 2), 'b': (3,)})) == [] and all(problems(dict(two, entries=e)) for e in ({'a': (1,)}, {'a': (1,), 'b': (1,)}, {'a': (1,), 'b': (256,)})),
         'entries that miss a kind, name one twice or are none')
    # through recolour: the section beside the entries, taken off again by a map without it
    mod.recolour = lambda n, cmap: (ring, {'keys': sorted(cmap)})
    out, info = rc.repaint(mod, plain, {'k': [1, 0, [0] * 8], SECTION: {'*': {'outline': 0}}})
    want(out == plain and info['keys'] == ['k'] and rc.repaint(mod, plain, {})[0] == ring, 'repaint: section or its way back')
    return bad


if __name__ == '__main__':
    b = selfcheck()
    print('figpaint selfcheck: %s' % ('PASS' if not b else 'FAIL ' + '; '.join(b)))
    raise SystemExit(1 if b else 0)
