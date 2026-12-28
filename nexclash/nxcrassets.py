"""The recipe's list of a game's pictures, made from what the toolkit knows of its engine (no game names or rules here).

    declarations(patch, game, mod) -> (nxcr.create declarations, report)
    recipe(name, patch, paths, mod, tools, descriptions=...) -> (recipe document, report)

Sources, the first that applies:
  map     an engine with RECOLOUR['roles'] and paint_figures: one asset a picture, its 4-bit sprite patterns in the banks
  upload  any other build whose start-up sends sprite patterns that lie unchanged in its banks: one asset with all of them
  none    patterns made while the game runs, or no sprites: no picture asset, and the report says so
Colours come from the sprite palette the build's own start-up writes (run in the simulator); where those bytes lie in the
banks they are an asset too. An engine whose figures use other 16-colour blocks than the first says which:
figure_blocks(nex) -> {picture name or kind: block 0-15}.

A picture is nxc.image-4bpp@1: its 16 x 16 patterns row by row, as the sprites stand (a figure that lies on no full grid:
its sprites side by side). `editable` only for pictures that share no pattern, and only when the patch repository's own
writer (tools) reads an unchanged export back to the same bytes, and one changed dot in each picture changes that dot's
byte and nothing else in the rebuilt game; otherwise `preview`.
"""
import io
import os
import re
import sys
import tempfile
from pathlib import Path

from . import figpaint, nxc, recolour as rc

PAT = figpaint.PAT                                   # bytes of a 16 x 16 4-bit pattern
CLEAR = '#808080'                                    # the see-through entry as the sheet shows it


def start_up(nex):
    """The build's start-up in the simulator -> (sprite pattern RAM, which of its 128-byte halves were sent, palette writes
    {entry: (bytes written)}, the see-through entry of a 4-bit sprite)."""
    from . import nextboot
    ram, sent, slot = bytearray(16384), [False] * 128, [0]

    class Ports(nextboot.NextPorts):
        def write_port(self, regs, port, value, *x):
            if port == 0x303B:
                slot[0] = (value & 0x3F) * 256 + (128 if value & 0x80 else 0)
            elif port & 0xFF == 0x5B:
                ram[slot[0] & 0x3FFF] = value
                sent[(slot[0] & 0x3FFF) // PAT] = True
                slot[0] += 1
            else:
                super().write_port(regs, port, value, *x)

    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'start.nex')
        Path(path).write_bytes(nex)
        st = nextboot.boot(path, nextboot.start_pc(path), ports=Ports)
    pal, control, index, first, clear = {}, 0, 0, None, 0xE3
    for reg, v in st['nrlog']:
        if reg == 0x43:
            control, first = v, None
        elif reg == 0x40:
            index, first = v, None
        elif reg == 0x4B:
            clear = v
        elif reg in (0x41, 0x44) and (control >> 4) & 7 == 2:          # the first sprite palette
            if reg == 0x44 and first is None:
                first = v
                continue
            pal[index] = (v,) if reg == 0x41 else (first, v)
            first = None
            if not control & 0x80:
                index = (index + 1) & 255
    return ram, sent, pal, clear & 15


def rgb(pal, entry):
    """'#rrggbb' of a palette entry; an entry never written holds its own number (the Next's start)."""
    got = pal.get(entry, (entry,))
    hi = got[0]
    nine = hi << 1 | ((got[1] & 1) if len(got) == 2 else (hi | hi >> 1) & 1)
    return '#%02x%02x%02x' % tuple((nine >> s & 7) * 255 // 7 for s in (6, 3, 0))


def colours(pal, block, clear):
    out = [rgb(pal, 16 * block + i) for i in range(16)]
    out[clear] = CLEAR
    return out


def find(banks, data):
    """The one place these bytes lie in the banks as (bank, offset), else None."""
    hits = []
    for b, d in sorted(banks.items()):
        at = d.find(data)
        while at >= 0 and len(hits) < 2:
            hits.append((b, at))
            at = d.find(data, at + 1)
    return hits[0] if len(hits) == 1 else None


def spans_of(places):
    """[(bank, offset)] of 128-byte patterns, in order -> spans, neighbours joined."""
    out = []
    for bank, at in places:
        if out and out[-1]['bank'] == bank and out[-1]['offset'] + out[-1]['length'] == at:
            out[-1]['length'] += PAT
        else:
            out.append(dict(bank=bank, offset=at, length=PAT))
    return out


def slug(text, taken):
    base = re.sub('[^a-z0-9]+', '-', text.lower().replace("'", '')).strip('-') or 'picture'
    base = base if base[0].isalpha() else 'p-' + base
    name, n = base, 2
    while name in taken:
        name, n = '%s-%d' % (base, n), n + 1
    return name


def grid(fig):
    """(columns, [pattern number or None, by rows]) of a figure whose sprites stand on a 16 x 16 grid, else None."""
    at = figpaint.pieces(fig)
    x0, y0 = min(x for x, _y, _p in at), min(y for _x, y, _p in at)
    cells = {((x - x0) // 16, (y - y0) // 16): p for x, y, p in at if not (x - x0) % 16 and not (y - y0) % 16}
    if len(cells) != len(at):
        return None
    cols, rows = (max(c[i] for c in cells) + 1 for i in (0, 1))
    return cols, [cells.get((x, y)) for y in range(rows) for x in range(cols)]


def blank_place(banks, first):
    """An empty 128 bytes to show where a figure has no sprite: in the pattern banks, else in any bank."""
    for b in list(first) + sorted(banks):
        for o in range(0, len(banks[b]) - PAT + 1, PAT):
            if not any(banks[b][o:o + PAT]):
                return b, o
    return None


def picture(label, per_row, spans, palette16, kind='sprites'):
    name = label[:1].upper() + label[1:]
    return dict(label=name.encode('ascii', 'replace').decode(), kind=kind, access='preview', codec='nxc.image-4bpp@1',
                params=dict(width=16, height=16, per_row=per_row, colours=palette16), spans=spans)


def palette_asset(banks, pal, block, label):
    """The asset of a 16-colour block whose written bytes lie in the banks (in one place), else None."""
    entries = [pal.get(16 * block + i) for i in range(16)]
    for first in (0, 1):                             # entry 0 is often written but not stored
        part = entries[first:]
        if None in part or len(set(part)) < 4 or len({len(p) for p in part}) != 1:
            continue
        data = bytes(v for p in part for v in p)
        at = find(banks, data)
        if at:
            codec = 'nxc.next-palette@1' if len(part[0]) == 2 else 'nxc.next-palette-8bit@1'
            return dict(label=label, kind='palettes', access='preview', codec=codec,
                        params=dict(first_entry=16 * block + first, colours=16 - first),
                        spans=[dict(bank=at[0], offset=at[1], length=len(data))])
    return None


def of_map(nex, mod, r, banks, pal, clear):
    """One asset a picture from the engine's own map."""
    size = len(banks[r['banks'][0]])
    at0, count = r.get('at', 0), r.get('count')
    blocks = mod.figure_blocks(nex) if hasattr(mod, 'figure_blocks') else {}
    data = b''.join(banks[b] for b in r['banks'])
    out, used, outside = {}, set(), 0
    for name, fig in mod.paint_figures(nex).items():
        kind = name.split(':')[0]
        if kind in r.get('bare', {}) and not any(data[at0 + PAT * p + 1:at0 + PAT * (p + 1)].strip(b'\0') for *_xy, p in figpaint.pieces(fig)):
            continue                                 # a mark in the bank, no drawing
        nums = [p for *_xy, p in figpaint.pieces(fig)]
        where = {p: divmod(at0 + PAT * p, size) for p in nums}
        if any(p < 0 or (count is not None and p >= count) or where[p][0] >= len(r['banks']) for p in nums):
            outside += 1
            continue
        where = {p: (r['banks'][i], o) for p, (i, o) in where.items()}
        if not any(banks[b][o:o + PAT].strip(b'\0') for b, o in where.values()):
            continue                                 # an empty picture
        shape, blank = grid(fig), blank_place(banks, r['banks'])
        holes = shape is not None and None in shape[1]
        whole = shape is not None and not (holes and blank is None)
        places = [blank if p is None else where[p] for p in shape[1]] if whole else [where[p] for p in nums]
        block = blocks.get(name, blocks.get(kind, 0))
        used.add(block)
        label = name.replace(':', ' picture ') + ('' if whole else ' (its sprites side by side)')
        item = picture(label, shape[0] if whole else len(nums), spans_of(places), colours(pal, block, clear))
        if len(set(places)) != len(places) or (whole and holes):
            item['shared'] = True                    # an empty cell is read from unused bytes: nothing to edit there
        out[slug(name, out)] = item
    return out, used, outside


def of_upload(banks, ram, sent, pal, clear):
    """All patterns the start-up sends and the banks hold unchanged, as one asset."""
    places, lost = [], 0
    for k in range(128):
        d = bytes(ram[PAT * k:PAT * (k + 1)])
        if not sent[k] or not d.strip(b'\0') or len(set(d)) < 2:
            continue
        hits = [(b, o) for b, bank in sorted(banks.items()) for o in [bank.find(d)] if o >= 0]
        if hits:                                     # copies of one pattern are listed once
            if hits[0] not in places:
                places.append(hits[0])
        else:
            lost += 1
    if not places:
        return {}, set(), lost
    item = picture('All %d sprite patterns loaded at the start, 16 x 16 each, in the first sprite colours' % len(places), 16, spans_of(places),
                   colours(pal, 0, clear))
    return {'sprite-patterns': item}, {0}, lost


def declarations(patch, game, mod=None):
    """-> (declarations for nxcr.create, report). report: source 'map' / 'upload' / 'none', pictures, palettes, why."""
    nex = nxc.apply(patch, game=game)
    banks = rc.banks(nex)
    report = dict(source='none', pictures=0, palettes=0, why='')
    r = figpaint.roles(mod) if mod else None
    try:
        ram, sent, pal, clear = start_up(nex)
    except Exception as e:                           # noqa: BLE001 - no start-up run, no colours: say it
        report['why'] = 'the start-up does not run in the simulator: %s' % e
        return {}, report
    assets, used = {}, set()
    if r and 'made' not in r and all(b in banks for b in r['banks']):
        assets, used, outside = of_map(nex, mod, r, banks, pal, clear)
        report.update(source='map', why='%d pictures outside the pattern banks' % outside if outside else '')
    if not assets:
        assets, used, lost = of_upload(banks, ram, sent, pal, clear)
        if assets:
            report.update(source='upload', why='%d loaded patterns lie in no bank as loaded' % lost if lost else '')
        else:
            report.update(source='none', why='patterns are made while the game runs (%s)' % r['made'] if r and 'made' in r else
                          'no sprite pattern of the start-up lies in the banks: made while the game runs, or no sprites')
    report['pictures'] = len(assets)
    for block in sorted(used or {0}):
        item = palette_asset(banks, pal, block, 'Sprite colours, block %d' % block)
        if item:
            assets['sprite-colours-%d' % block] = item
            report['palettes'] += 1
    if not assets:
        return {}, report
    return {'game-pictures': dict(label='The pictures of the game', binding='base', effect='display',
                                  categories=sorted({a['kind'] for a in assets.values()}),
                                  description="The figure pictures and sprite colours the patch holds, where they lie in its banks.",
                                  verification='Export each picture and compare it with the running game.',
                                  mapped=assets)}, report


def candidates(assets):
    """The ids that may be editable: pictures that share no byte with another asset or with themselves."""
    seen = {}
    for aid, a in assets.items():
        for s in a['spans']:
            for o in range(s['offset'], s['offset'] + s['length'], 1):
                seen.setdefault((s['bank'], o), set()).add(aid)
    shared = {aid for ids in seen.values() if len(ids) > 1 for aid in ids}
    return [aid for aid, a in assets.items() if a['kind'] == 'sprites' and aid not in shared and not a.get('shared')]


def change_dot(png):
    """The exported sheet with one dot of its first picture in another entry."""
    from PIL import Image
    im = Image.open(io.BytesIO(png))
    im.load()
    im.putpixel((0, 0), (im.getpixel((0, 0)) + 1) % 16)
    out = io.BytesIO()
    im.save(out, 'PNG')
    return out.getvalue()


def prove(doc, patch, originals, ids, tools):
    """'' when the repository's writer keeps every unchanged export and writes each changed dot alone; else what differs."""
    sys.path.insert(0, str(tools))
    try:
        from nxcr_project import RecipeProject
        with tempfile.TemporaryDirectory() as tmp:
            p, x = Path(tmp) / 'p.nxc', Path(tmp) / 'p.nxcr'
            p.write_bytes(patch)
            x.write_text(__import__('json').dumps(doc), encoding='utf-8')
            project = RecipeProject(p, originals, recipe=x)
            files = {aid: project.export(aid) for aid in ids}
            if project.read(files):
                return 'an unchanged export reads back as changed'
            changed = project.read({aid: change_dot(d) for aid, d in files.items()})
            if set(changed) != set(ids):
                return 'a changed dot is not seen'
            new = project.rebuild(changed)[0]
            old_b, new_b = (rc.banks(nxc.apply(q, game=project.game)) for q in (patch, new))
            diff = {(b, o) for b in old_b for o in range(len(old_b[b])) if old_b[b][o] != new_b[b][o]}
            want = {(project.assets[aid]['spans'][0]['bank'], project.assets[aid]['spans'][0]['offset']) for aid in ids}
            return '' if diff == want else 'a changed dot changes %d bytes where %d were due' % (len(diff), len(want))
    except Exception as e:                           # noqa: BLE001 - whatever the writer refuses stays a preview
        return '%s: %s' % (type(e).__name__, e)
    finally:
        sys.path.remove(str(tools))


def recipe(name, patch, paths, mod=None, tools=None, **kwargs):
    """The recipe of every target (paths: a list of the player's files each, as nxcr.create_all) with the game's pictures.
    tools: the patch repository's tools folder; without it every picture is a preview."""
    from . import nxcr
    first = [Path(p).read_bytes() for p in paths[0]]
    game = first[0] if len(first) == 1 else nxc.FileSet(first, [nxc.kind_of_name(p) for p in paths[0]])
    declared, report = declarations(patch, game, mod)
    for f in declared.values():
        for aid, a in f['mapped'].items():
            a['file'] = aid + '.png'
    assets = declared.get('game-pictures', {}).get('mapped', {})
    # a loaded pattern was found by its bytes, maybe a copy: only the engine's own map says which bytes are a picture's
    ids = candidates(assets) if tools and report['source'] == 'map' else []
    for a in assets.values():
        a.pop('shared', None)
    report['editable'] = 0
    for aid in ids:
        assets[aid]['access'] = 'editable'
    doc = nxcr.create_all(name, patch, paths, declarations=declared, **kwargs)
    if ids:
        why = prove(doc, patch, paths[0], ids, tools)
        if why:
            for aid in ids:
                assets[aid]['access'] = 'preview'
            report['not_editable'] = why
            doc = nxcr.create_all(name, patch, paths, declarations=declared, **kwargs)
        else:
            report['editable'] = len(ids)
    return doc, report


def selfcheck():
    """Planted cases: a two-sprite picture with its spans and colours, a shared pattern that may not be edited, a palette
    found only where it lies once."""
    bad = []
    want = lambda ok, what: ok or bad.append(what)                       # noqa: E731
    bank = bytearray(16384)
    bank[0:4 * PAT] = bytes(1 + i // PAT for i in range(4 * PAT))
    pal = {i: (v,) for i, v in enumerate(range(0x10, 0x20))}
    bank[9000:9016] = bytes(range(0x10, 0x20))
    r = dict(banks=(7,), body=1, inside=2, outline=3)
    import types
    mod = types.SimpleNamespace(RECOLOUR={'roles': r}, figure_blocks=lambda n: {'b': 2},
                                paint_figures=lambda n: {'a:0': (2, [0, 1]), 'b:0': (1, [2, 3]), 'c': (1, [3])})
    got, used, outside = of_map(b'', mod, r, {7: bytes(bank)}, pal, 0)
    want(list(got) == ['a-0', 'b-0', 'c'] and used == {0, 2} and not outside, 'the pictures or their blocks: %s %s' % (list(got), used))
    want(got['a-0']['spans'] == [dict(bank=7, offset=0, length=2 * PAT)] and got['a-0']['params']['per_row'] == 2, 'a picture of two sprites')
    want(got['a-0']['params']['colours'][0] == CLEAR and got['a-0']['params']['colours'][1] == rgb(pal, 1) != got['b-0']['params']['colours'][1],
         'the colours of the blocks')
    want(grid(('at', [(0, 6, 0), (16, 6, 1), (0, 22, 2)])) == (2, [0, 1, 2, None]) and grid(('at', [(0, 0, 0), (14, 0, 1)])) is None,
         'the grid of placed sprites')
    mod.paint_figures = lambda n: {'d': (2, [0, 1, 2, None])}
    hole = of_map(b'', mod, r, {7: bytes(bank)}, pal, 0)[0]
    want(hole['d']['spans'][-1] == dict(bank=7, offset=4 * PAT, length=PAT) and candidates(hole) == [], 'a figure with a sprite missing')
    want(candidates(got) == ['a-0'], 'a shared pattern is offered for editing: %s' % candidates(got))
    want(palette_asset({7: bytes(bank)}, pal, 0, 'x')['spans'] == [dict(bank=7, offset=9000, length=16)], 'the palette is not found')
    bank[12000:12016] = bank[9000:9016]
    want(palette_asset({7: bytes(bank)}, pal, 0, 'x') is None, 'a palette that lies twice is declared')
    want(rgb({}, 0xFF) == '#ffffff' and rgb({1: (0xE0, 0)}, 1) == '#ff0000', 'colours of the Next')
    return ['nxcrassets: ' + b for b in bad]
