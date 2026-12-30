"""Recolour: a painted colour sheet -> <build>_painted.nex in about a second, for every engine that
supports it (Dean, 2026-10-14: "ALL games have this easy ability").

    python nexclash.py recolour BUILD_sprites.nex PAINTED.png [--layout L] [--game NAME] [-o OUT]
                                                              [--onto CURRENT_colours.json | --replace]

A painting is merged onto the map the build holds now (found by reproducing the build, or --onto):
only the pixels changed on the sheet change, so an older sheet cannot wipe newer paint; a pixel
painted two ways, or changed both on the sheet and since it was drawn, is refused. The output is a
bundle, written all or nothing: the painted .nex, its colours json, both sheets redrawn from their
own layouts with the new map (+ layouts) and a report (GPT6 review, 2026-10-27).

The shared half lives here: reading the painted sheet (nexclash/coloursheet.py), the .nex bank
layout, splicing the rewritten banks, the output names, and the refusals (never overwrite a built
.nex; a .nex no engine recognises is refused with every engine's reason). The engine supplies the
rest, as two module-level names:

  RECOLOUR = {
    'game':      record name (docs/records/<game>.json), e.g. 'dizzy1',
    'output':    the record output it rewrites, e.g. 'sprites',
    'colours':   path of the build's colour map (docs/profiles/<game>_colours.json),
    'clear':     True if the sheet's grey means transparent (coloursheet.read(..., clear=True)),
    'note':      the note saved in the colours json,
    'bg_clear':  optional, True if a figure pixel painted the sheet background reads as transparent,
  }
  def recolour(nex_bytes, cmap) -> (new_nex_bytes, info)
      Rewrites ONLY banks the game never reads (display data: sprite patterns, Layer 2, palettes),
      so the build's logic verification still holds. Raises ValueError (the reason) for any .nex that
      is not this engine's build of the expected game version. info: {'banks changed': [...], ...}.
      Build it on banks() / splice() below.

Selftest guard (selftest.py, every rebuild of a game whose engine has RECOLOUR): the game is built a
second time with an empty colour map (NEXCLASH_COLOURS=<empty map json>, which the engine's colour
loader must honour: build_colours_path()); recolouring the real build with {} must give that build
byte for byte, and recolouring it with the build's map must give the real build back. A recolour that
forgets a bank, or a builder that puts colour somewhere recolour does not rewrite, fails it.

Adding recolour to another engine: PLAYBOOK 3b ("Recolour"); the engine must first keep its colours
in banks the game never reads.
"""
import hashlib
import importlib
import json
import os

from . import figpaint

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def nex_offsets(d):
    """.nex bytes -> {bank: file offset} (nexclash/z80tonex.write_nex layout). ValueError if not."""
    from . import z80tonex as zt
    if bytes(d[0:4]) != b'Next':
        raise ValueError('not a .nex file')
    from .nextboot import nex_screen_size
    off, res = 512 + nex_screen_size(d[10]), {}
    for b in zt.BANK_FILE_ORDER:
        if d[18 + b]:
            res[b] = off
            off += 16384
    if off != len(d):
        raise ValueError('.nex size %d, banks say %d' % (len(d), off))
    return res


def banks(nex):
    """.nex bytes -> {bank: 16384 bytes}, pictures made at start-up (startpics.py) as they stand when the game starts."""
    from . import startpics
    return startpics.opened({b: bytes(nex[o:o + 16384]) for b, o in nex_offsets(nex).items()})


def splice(nex, new_banks):
    """.nex bytes + {bank: 16384 bytes} -> (new .nex bytes, sorted list of banks that changed).
    Only banks the file already has; anything else is a ValueError."""
    from . import startpics
    have = banks(nex)
    if all(b in have and bytes(have[b]) == bytes(data) for b, data in new_banks.items()):
        return bytes(nex), []
    if startpics.maker_banks({b: bytes(nex[o:o + 16384]) for b, o in nex_offsets(nex).items()}):
        for b, data in new_banks.items():
            if b not in have or len(data) != 16384:
                raise ValueError('bank %d is not in this .nex, or not whole' % b)
        out = startpics.restate(nex, new_banks)     # pictures made at start-up stay so: what differs goes behind the recipe
        got = banks(out)
        if any(got[b] != bytes(data) for b, data in new_banks.items()):
            raise ValueError('the recipe does not give the new pictures')
        return out, sorted(b for b in new_banks if have[b] != got[b])
    d = bytearray(nex)
    off = nex_offsets(d)
    changed = []
    for b, data in sorted(new_banks.items()):
        if b not in off:
            raise ValueError('bank %d is not in this .nex' % b)
        if len(data) != 16384:
            raise ValueError('bank %d: %d bytes' % (b, len(data)))
        if bytes(d[off[b]:off[b] + 16384]) != bytes(data):
            changed.append(b)
        d[off[b]:off[b] + 16384] = data
    return bytes(d), changed


def engine_of(rec):
    """The record's engine module, or None when it cannot be imported"""
    try:
        return importlib.import_module('nexclash.' + rec['engine'])
    except Exception:                           # noqa: BLE001 - as engines()
        return None


def engines(records=None):
    """{record name: engine module} for every record whose own module defines RECOLOUR: the last of them that names the record as its game,
    else the record's engine, when it makes one of the record's builds (engines wrote the game's title there, and nothing checked their painting)."""
    from . import recstore as R
    res = {}
    for rec in R.all_records() if records is None else records:
        for m in rec.get('own_modules', []):
            try:
                mod = importlib.import_module('nexclash.' + m)
            except Exception:                   # noqa: BLE001 - an engine that cannot import cannot recolour
                continue
            if getattr(mod, 'RECOLOUR', None) and (
                    mod.RECOLOUR.get('game') == rec['name'] or m == rec['engine'] and rec['name'] not in res and mod.RECOLOUR.get('output') in rec['outputs']):
                res[rec['name']] = mod
    return res


def build_colours_path(default):
    """The colour map a build loads: $NEXCLASH_COLOURS when set (the selftest guard's empty-map build),
    else the engine's default. Every engine with RECOLOUR loads its map through this."""
    return os.environ.get('NEXCLASH_COLOURS') or default


def colours_path(mod, nex=None):
    p = mod.colours_for_build(nex) if nex is not None and hasattr(mod, 'colours_for_build') else mod.RECOLOUR['colours']
    return p if os.path.isabs(p) else os.path.join(HERE, p)


def build_map(mod, nex=None):
    """The colour map the build uses ({} when the engine has none yet)."""
    if nex is not None and hasattr(mod, 'default_map_for_nex'):
        return mod.default_map_for_nex(nex)
    p = colours_path(mod, nex)
    return load_map(p, mod) if os.path.exists(p) else {}


def load_map(path, mod):
    """coloursheet.load, plus the file's top-level sprite 'palette' for an engine whose maps carry one
    (RECOLOUR 'palette': the Magic Knight engines); other engines get the entries only, as before."""
    from . import coloursheet as cs
    m = cs.load(path)
    if mod.RECOLOUR.get('palette') and os.path.exists(path):
        pal = json.load(open(path)).get('palette')
        if pal is not None:
            m['palette'] = pal
    if os.path.exists(path):
        rules = json.load(open(path)).get(figpaint.SECTION)
        if rules:
            m[figpaint.SECTION] = figpaint.check_rules(rules)
    return m


def entries(m):
    """The map's colour entries, without its palette and figure parts (what the sheet code and merge take)."""
    return {k: v for k, v in m.items() if k not in ('palette', figpaint.SECTION)}


def repaint(mod, nex, cmap):
    """The engine's recolour, then the paint file's "figures" section (figpaint: body, inside, outline) on the patterns."""
    rules = cmap.get(figpaint.SECTION)
    out, info = mod.recolour(nex, {k: v for k, v in cmap.items() if k != figpaint.SECTION})
    if rules:
        out, changed = figpaint.dress(out, mod, rules)
        info = dict(info, **{'figure parts': ', '.join(sorted(rules)), 'banks changed': sorted(set(info.get('banks changed') or []) | set(changed))})
    return out, info


def shown_palette(m, mod, layout=None):
    """The 16 RGB colours a build with map m shows, for an engine whose maps carry a palette; else None."""
    if not mod.RECOLOUR.get('palette'):
        return None
    from . import coloursheet as cs
    palette = mod.set_palette(m)
    if layout is not None and hasattr(mod, 'sheet_palette'):
        palette = mod.sheet_palette(palette, layout)
    return [tuple(c) for c in cs.palette_rgb(palette)]


def save_map(m, path, note):
    """coloursheet.save of the entries, the palette (if any) kept at the top level."""
    import json
    from . import coloursheet as cs
    cs.save(entries(m), path, note)
    more = [k for k in ('palette', figpaint.SECTION) if k in m]
    if more:
        d = json.load(open(path))
        d.update((k, m[k]) for k in more)
        json.dump(d, open(path, 'w'), indent=0)


def pick(nex, game=None, eng=None):
    """-> (name, module) for the engine that accepts this .nex; ValueError with every reason if none."""
    eng = engines() if eng is None else eng
    if game:
        if game not in eng:
            raise ValueError('%s has no recolour (engines with recolour: %s)' % (game, ', '.join(sorted(eng)) or 'none'))
        eng = {game: eng[game]}
    why = []
    for name, mod in sorted(eng.items()):
        try:
            repaint(mod, nex, build_map(mod))   # its checks; the result is thrown away
            return name, mod
        except ValueError as e:
            why.append('%s: %s' % (name, e))
        except LookupError as e:                # another game's bytes: its tables hold no such entry (not this engine's .nex)
            if game:
                raise
            why.append('%s: not its build (%s %s)' % (name, type(e).__name__, e))
        except OSError as e:                    # an engine that needs a file to check (Ghosts 'n Goblins' game) is
            if game:                            # not this .nex's: the others are still tried (2026-11-30)
                raise
            why.append('%s: %s' % (name, e))
    raise ValueError('no engine recognises this .nex - ' + '; '.join(why or ['no engine has recolour']))


def find_layout(png):
    """The painting layout next to a painted PNG: X_layout.json, or for X_painted.png / X (2).png
    the sheet's own X_layout.json. ValueError if none."""
    import re
    stem = os.path.splitext(png)[0]
    for s in (stem, re.sub(r'(_painted| ?\(\d+\))+$', '', stem, flags=re.I)):
        for ext in ('_layout.json', '_layout.json.gz'):      # committed layouts are gzipped
            if os.path.exists(s + ext):
                return s + ext
    raise ValueError('no painting layout next to %s (pass --layout <game>_PAINTING_SPRITES_layout.json)' % png)


IDENTITY_FIELDS = ('schema', 'game', 'engine', 'keys', 'inputs', 'geometry')


def nex_peek(nex):
    """48K game memory of a .nex (banks 5, 2, 0 at 0x4000-0xFFFF; 0 below): the default the
    identity is computed from. A 128K engine provides its own nex_peek."""
    off = nex_offsets(nex)
    ram = b''.join(nex[off[b]:off[b] + 16384] for b in (5, 2, 0))
    return lambda a: ram[a - 0x4000] if 0x4000 <= a < 0x10000 else 0


def build_identity(mod, nex):
    """The build's colour identity (engine colour_identity(peek)), or None when the engine has none."""
    if not hasattr(mod, 'colour_identity'):
        return None
    return mod.colour_identity(getattr(mod, 'nex_peek', nex_peek)(nex))


def check_identity(mod, name, nex, layouts):
    """Layouts vs the build. -> status lines for the report ('validated' / 'unverified: why');
    ValueError naming the differing fields when a layout's identity differs from the build's."""
    import json
    want = build_identity(mod, nex)
    status = []
    for lp in layouts:
        from .coloursheet import load_layout
        layout = load_layout(lp)
        if hasattr(mod, 'check_sheet'):
            mod.check_sheet(nex, layout)
        got = layout.get('identity')
        n = os.path.basename(lp)
        if want is None:
            status.append('%s: unverified (engine %s has no colour_identity)' % (n, name))
        elif got is None:
            status.append('%s: unverified (legacy layout: no identity; the engine\'s build checks still apply)' % n)
        else:
            diff = [f for f in IDENTITY_FIELDS if got.get(f) != want.get(f)]
            if diff:
                raise ValueError('sheet %s does not belong to this build: %s' % (n, '; '.join(
                    '%s %r, build %r' % (f, got.get(f), want.get(f)) for f in diff)))
            status.append('%s: validated' % n)
    return status


def reference_layout(painting_layout):
    """The reference sheet's layout beside a painting layout (X_PAINTING_SPRITES_layout.json ->
    X_REFERENCE_ALL_SPRITES_layout.json), or None when the name has no PAINTING_SPRITES part."""
    d, n = os.path.split(painting_layout)
    if '_PAINTING_SPRITES' not in n:
        return None
    return os.path.join(d, n.replace('_PAINTING_SPRITES', '_REFERENCE_ALL_SPRITES', 1))


def current_map(nex, mod, nex_path, onto=None):
    """The map the build holds now -> (map, where it came from). A candidate counts only when
    recolouring the build with it gives the build back byte for byte: the .nex's own sidecar
    (<nex>_colours.json, written by recolour), the build's default map, the empty map. --onto names
    it explicitly. None when nothing reproduces the build (the caller refuses)."""
    if onto:
        m = load_map(onto, mod)
        same = repaint(mod, nex, m)[0] == nex
        return m, '--onto %s%s' % (onto, '' if same else ' (NOTE: it does not reproduce this build\'s colours)')
    side = os.path.splitext(nex_path)[0] + '_colours.json'
    default = 'the build default'
    if hasattr(mod, 'colours_for_build'):
        default += ' ' + os.path.basename(colours_path(mod, nex))
    for where, m in (('sidecar %s' % os.path.basename(side), load_map(side, mod) if os.path.exists(side) else None),
                     (default, build_map(mod, nex)),
                     ('the empty map (unpainted build)', {})):
        if m is not None and repaint(mod, nex, m)[0] == nex:
            return m, where
    return None, None


def run(nex_path, colours, layout=None, game=None, output=None, say=print, onto=None, replace=False):
    """The command. `colours` = the painted PNG (layout json next to it, or `layout`) or a colours
    .json (used as the whole map). A painting is MERGED onto the map the build holds now
    (current_map; --onto names it; --replace starts from the sheet's own map instead): only the
    pixels the user changed on the sheet change. Refuses, writing nothing, on a pixel painted two
    different ways on the sheet, on a change that conflicts with the current map, or on a build no
    known map reproduces. Writes, all or nothing, next to the output: <nex>_painted.nex, its
    _colours.json, both sheets redrawn with the new map from their own layouts (+ layouts), and a
    _report.json. Returns the output path."""
    import json
    import shutil
    import tempfile
    from . import coloursheet as cs
    nex = open(nex_path, 'rb').read()
    name, mod = pick(nex, game)
    output = output or os.path.splitext(nex_path)[0] + '_painted.nex'
    base_ = os.path.basename(output).lower()
    if os.path.abspath(output) == os.path.abspath(nex_path) or not base_.endswith('_painted.nex'):
        raise ValueError('the output must be a new <name>_painted.nex (built .nex files are never overwritten)')
    ostem = os.path.splitext(output)[0]
    report = {'engine': name, 'input': os.path.basename(nex_path)}
    clear = mod.RECOLOUR.get('clear', False)
    lay = layout
    if colours.lower().endswith('.png'):
        lay = layout or find_layout(colours)
    if lay:
        ref = reference_layout(lay)
        ident = check_identity(mod, name, nex, [lay] + ([ref] if ref and os.path.exists(ref) else []))
        for line in ident:
            say('identity: %s' % line)
        report['identity'] = ident
    if colours.lower().endswith('.png'):
        base, chg, meta, sconf, rep = cs.changes(colours, lay, clear=clear,
                                                 bg_clear=mod.RECOLOUR.get('bg_clear', False))
        for k, v in sorted(rep.items()):
            say('%s: %d' % (k, v))
        warn_ignored(rep, say)
        if sconf:
            lines = ['%s bit %d: %s' % (k, b, '; '.join('%s -> %s' % (f, _st(st)) for f, st in lst))
                     for (k, b), lst in sconf[:20]]
            raise ValueError('%d pixel(s) painted two different ways on the sheet (one graphic shown in several '
                             'figures); paint each the same, or leave all but one copy unpainted:\n  %s'
                             % (len(sconf), '\n  '.join(lines)))
        if replace:
            cur, where = base, '--replace: the sheet\'s own map (%s)' % os.path.basename(lay)
        else:
            cur, where = current_map(nex, mod, nex_path, onto)
            if cur is None:
                raise ValueError('no known colour map reproduces %s (not its sidecar %s_colours.json, not the build '
                                 'default, not empty): give the map it was made with (--onto MAP.json), or --replace '
                                 'to start from this sheet alone' % (os.path.basename(nex_path), os.path.splitext(
                                     os.path.basename(nex_path))[0]))
        say('current map: %s (%d entries)' % (where, len(entries(cur))))
        merged, mconf = cs.merge(base, chg, meta, entries(cur))
        merged.update((k, cur[k]) for k in ('palette', figpaint.SECTION) if k in cur)     # stay; the sheet changes entries only
        sheet = cs.load_layout(lay)
        if replace and mod.RECOLOUR.get('palette') and 'build_palette' in sheet:
            merged['palette'] = sheet['build_palette']
        want = shown_palette(merged, mod, sheet)
        if want is not None and [tuple(c) for c in sheet['palette']] != want:
            raise ValueError('this sheet was drawn with another sprite palette than the build would show (%s): its '
                             'paint would land on other colours. Paint the sheet that came with this build, or give '
                             'the map as a colours .json' % where)
        if mconf:
            lines = ['%s bit %d: sheet showed %s, painted %s, the build now has %s' % (k, b, _st(bs), _st(u), _st(c))
                     for (k, b), bs, u, c in mconf[:20]]
            raise ValueError('%d painted pixel(s) conflict with the current map (changed since this sheet was drawn); '
                             'repaint them on the refreshed sheet:\n  %s' % (len(mconf), '\n  '.join(lines)))
        if not replace and cur is not base and base != entries(cur):
            say('merged onto the current map: the sheet was drawn with another map (%d entries); %d changed pixels '
                'applied, everything else kept' % (len(base), len(chg)))
        report.update({'current map': where, 'changed pixels': len(chg),
                       'report': {k: v for k, v in rep.items()}})
    else:
        merged = load_map(colours, mod)
        report.update({'current map': 'replaced by %s' % os.path.basename(colours)})
    work = tempfile.mkdtemp(prefix='.recolour_', dir=os.path.dirname(os.path.abspath(output)))
    try:
        files = {}
        cj = ostem + '_colours.json'
        tj = os.path.join(work, 'colours.json')
        note = mod.map_note(merged) if hasattr(mod, 'map_note') else mod.RECOLOUR.get('note', '')
        save_map(merged, tj, note)
        merged = load_map(tj, mod)
        out, info = repaint(mod, nex, merged)
        from .z80tonex import automap_off
        out = automap_off(out)                        # an older build given: its start gets automap off too
        files[cj] = tj
        tn = os.path.join(work, 'build.nex')
        open(tn, 'wb').write(out)
        files[output] = tn
        missing = []
        if lay:
            sheets = [('painting', lay), ('reference', reference_layout(lay))]
            for kind, lp in sheets:
                if not lp or not os.path.exists(lp):
                    missing.append('%s sheet: no layout %s - not in this bundle' % (kind, lp or '(name has no _PAINTING_SPRITES)'))
                    continue
                sn = os.path.basename(lp)[:-len('_layout.json')] if lp.endswith('_layout.json') else os.path.splitext(os.path.basename(lp))[0]
                dst = '%s_%s' % (ostem, sn)
                tp, tl = os.path.join(work, kind + '.png'), os.path.join(work, kind + '.json')
                cs.redraw(lp, entries(merged), tp, tl, shown_palette(merged, mod, cs.load_layout(lp)))
                files[dst + '.png'], files[dst + '_layout.json'] = tp, tl
        else:
            missing.append('sheets: no layout (a colours .json without --layout) - none in this bundle')
        inputs = {os.path.abspath(x) for x in (nex_path, colours, lay or '', onto or '') if x}
        clash = [f for f in files if os.path.abspath(f) in inputs]
        if clash:
            raise ValueError('an output would overwrite an input: %s' % clash)
        report.update({'map entries': len(merged), 'engine info': {k: v for k, v in info.items()},
                       'md5': hashlib.md5(out).hexdigest(), 'files': sorted(os.path.basename(f) for f in files),
                       'missing': missing})
        tr = os.path.join(work, 'report.json')
        json.dump(report, open(tr, 'w'), indent=1)
        files[ostem + '_report.json'] = tr
        for dst, src in files.items():                 # publish only now: every output was built
            os.replace(src, dst)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    say('%s: %s' % (name, ', '.join('%s %s' % (k, v if v != [] else 'none') for k, v in info.items())))
    say('-> %s  %s' % (output, report['md5']))
    for f in sorted(files):
        if f != output:
            say('-> %s' % f)
    for m in missing:
        say('NOTE: %s' % m)
    profile = info.get('colour profile') or os.path.relpath(colours_path(mod, nex), HERE)
    say(mod.RECOLOUR.get('default_hint') or     # an engine whose builder reads no map (the Dizzy series) says so
        '(copy %s to %s to make it the build default; then rebuild + verify)' % (os.path.basename(cj), profile))
    return output


def _st(st):
    return 'default' if st == 'D' else 'transparent' if st == 'T' else 'colour %d' % st[1]


def warn_ignored(rep, say=print):
    """Paint the colour map cannot hold (a coloursheet.read report): say so loudly (Dean's outlines
    were silently dropped once, Dizzy 1 2026-10-14)."""
    n = sum(v for k, v in rep.items() if '(ignored)' in k or 'kept default' in k)
    if n:
        say('WARNING: %d painted pixels were NOT used (lines above): paint only the grey and coloured '
            'pixels of a figure, on the sheet that goes with this _layout.json' % n)


def guard(nex, blank, mod):
    """Selftest guard. nex = the build with its colour map, blank = the same build with an empty map.
    -> (ok, info)."""
    cmap = build_map(mod, nex)
    try:
        down, _ = repaint(mod, nex, {})
        up, _ = repaint(mod, blank, cmap)
    except ValueError as e:
        return False, 'refused its own build: %s' % e
    nb = banks(nex)
    for label, got, want in (('recolour(build, {}) != empty-map build', down, blank),
                             ('recolour(empty-map build, map) != build', up, nex)):
        if got != want:
            gb, wb = banks(got), banks(want)
            return False, '%s: banks %s' % (label, [b for b in wb if wb[b] != gb.get(b)])
    return True, '%d map entries; recolour = full build both ways (colour banks %s)' % (
        len(cmap), [b for b in nb if nb[b] != banks(blank)[b]] or 'none: no colours painted')


def guard_rework(nex, mod):
    """Selftest guard of an engine that recolours an opt-in rework's build (RECOLOUR 'rework' / 'rework_outputs'; the
    Dizzy series, whose colours are a private input): the map read back from the build (default_map_for_nex)
    reproduces it, and the build recoloured to every pixel's default comes back with that map. -> (ok, info)."""
    try:
        cmap = mod.default_map_for_nex(nex)
        same = repaint(mod, nex, cmap)[0]
        up = repaint(mod, repaint(mod, nex, {})[0], cmap)[0]
    except ValueError as e:
        return False, 'refused its own build: %s' % e
    if same != nex or up != nex:
        return False, 'recolour with the map read back (%d entries) does not give the build back' % len(cmap)
    return True, '%d map entries read back from the build; recolour = the build, and from all-default back' % len(cmap)


def selfcheck():
    """Shared half on a synthetic .nex (no game data): offsets, splice, refusals. -> list of failures."""
    from . import z80tonex as zt
    bad = []
    order = list(zt.BANK_FILE_ORDER)[:3]
    hdr = bytearray(512)
    hdr[0:4] = b'Next'
    for b in order:
        hdr[18 + b] = 1
    nex = bytes(hdr) + b''.join(bytes([i]) * 16384 for i in range(len(order)))
    if nex_offsets(nex) != {b: 512 + 16384 * i for i, b in enumerate(order)}:
        bad.append('offsets')
    hdr[10] = 2
    loading = bytes(hdr) + bytes(6912) + nex[512:]
    if banks(loading) != banks(nex):
        bad.append('ULA screen before the banks')
    new, ch = splice(nex, {order[1]: b'\x07' * 16384, order[2]: b'\x02' * 16384})
    if ch != [order[1]] or banks(new)[order[1]] != b'\x07' * 16384 or banks(new)[order[0]] != banks(nex)[order[0]]:
        bad.append('splice')
    title = lambda out: {'name': 'a game', 'engine': 'dragonia', 'own_modules': ['dragonia'], 'outputs': {out: {}}}        # noqa: E731 - its RECOLOUR holds a title
    if set(engines([title('sprites')])) != {'a game'} or engines([title('other')]):
        bad.append('engines: a record whose engine names its game by the title')
    for args in ((nex[:-1],), (b'Nope' + nex[4:],)):
        try:
            nex_offsets(*args)
            bad.append('accepted a bad .nex')
        except ValueError:
            pass
    import json
    import tempfile
    import types
    def lost(n, m):
        return {}['graphics']
    mine = types.SimpleNamespace(RECOLOUR={}, build_map=None)
    real = globals()['repaint'], globals()['build_map']
    globals()['repaint'], globals()['build_map'] = (lambda mod, n, m: mod.check(n, m)), (lambda mod, n=None: {})
    try:                                        # an engine that stops on another game's .nex with its own KeyError is passed over
        mine.check = lambda n, m: None
        other = types.SimpleNamespace(check=lost)
        if pick(nex, None, {'a_other': other, 'b_mine': mine})[0] != 'b_mine':
            bad.append('pick: not the engine that accepts it')
    except LookupError as e:
        bad.append('pick: another engine\'s %r ended the search' % e)
    finally:
        globals()['repaint'], globals()['build_map'] = real
    work = tempfile.mkdtemp(prefix='nexclash_ident_')
    ident = {'schema': 1, 'game': 'g', 'engine': 'e', 'keys': 'k-1', 'inputs': 'a' * 32, 'geometry': None}
    eng = types.SimpleNamespace(colour_identity=lambda peek: dict(ident, inputs='a' * 31 + chr(97 + peek(0x4000) % 2)),
                                nex_peek=lambda n: (lambda a: 0))
    lays = {}
    for name, idv in (('ok', ident), ('legacy', None), ('bad', dict(ident, geometry='g'))):
        lays[name] = os.path.join(work, name + '_layout.json')
        json.dump({'identity': idv} if idv else {}, open(lays[name], 'w'))
    try:
        st = check_identity(eng, 'e', nex, [lays['ok'], lays['legacy']])
        if not (st[0].endswith(': validated') and 'unverified (legacy' in st[1]):
            bad.append('identity: validated / legacy %r' % st)
    except ValueError as e:
        bad.append('identity: refused a matching layout (%s)' % e)
    try:
        check_identity(eng, 'e', nex, [lays['bad']])
        bad.append('identity: a different geometry was accepted')
    except ValueError as e:
        if 'geometry' not in str(e):
            bad.append('identity: refusal does not name the field (%s)' % e)
    st = check_identity(types.SimpleNamespace(), 'x', nex, [lays['ok']])
    if 'has no colour_identity' not in st[0]:
        bad.append('identity: engine without colour_identity %r' % st)
    import shutil
    shutil.rmtree(work, ignore_errors=True)
    missing = next(b for b in range(112) if b not in order)
    try:
        splice(nex, {missing: bytes(16384)})
        bad.append('spliced a bank the .nex lacks')
    except ValueError:
        pass
    from . import nxcrassets
    return bad + figpaint.selfcheck() + nxcrassets.selfcheck()


def _main(argv=None):
    import argparse
    import sys
    ap = argparse.ArgumentParser(prog='nexclash.py recolour', description=__doc__.split('\n\n')[0])
    ap.add_argument('nex', help='the built <game>_sprites.nex')
    ap.add_argument('colours', help='the painted <game>_PAINTING_SPRITES.png, or a colours .json')
    ap.add_argument('--layout', help='the painting layout json (default: next to the PNG)')
    ap.add_argument('--game', help='record name (default: the engine that recognises the .nex)')
    ap.add_argument('-o', '--output', help='default: <nex>_painted.nex next to the input')
    ap.add_argument('--onto', help='the colour map the build holds now (default: found by reproducing the build)')
    ap.add_argument('--replace', action='store_true', help='start from the sheet\'s own map, not the build\'s')
    a = ap.parse_args(argv)
    try:
        run(a.nex, a.colours, a.layout, a.game, a.output, onto=a.onto, replace=a.replace)
    except ValueError as e:
        sys.exit('recolour refused: %s' % e)


if __name__ == '__main__':
    _main()
