"""The player colour sheet of the A1 design question: one picture of THIS game, the original's moment beside the same moment
with the player in each colour offered (shared plumbing, no game in it).

The person making a conversion picks the player's colour; dark white is used when they pick none (owner, 2026-12-22). Which figure
is the player is never guessed: a person or helper points at it (`python tools/runner.py -d FOLDER player`, then with a frame and a
point: the box is found and the notes line printed), the notes say it, `- Player figure: frame N, X0,Y0-X1,Y1: <evidence>` (a frame of the run's
recording, or, `frame N by keys`, of the snapshot played with the start keys and moves; the box fits the figure on every side), or `not told: <why>`, and then the question goes without a sheet. A sketch from
the original's screens, not a build. It is a picture of the game: it stays in the run folder, never in this repository.
"""
import json
import os
import re

from . import figmask, figoutline, looksbs, playercolour

NOTE_KEY = '- Player figure:'
PNG, JSON, FRAMES = 'player_colours.png', 'player_colours.json', 'player_frames.png'
LEAST = 9                    # figure pixels needed to draw it
FIT = 2                      # the figure found must reach this near every side of the box the notes give
SURE = 0.15                  # of the box: more pixels the other moments disagree on (the figure, or another, stands there too) are no scenery
ROOM = 0.75                  # attribute cells alike for another moment to be the same room
AWAY = (-600, -300, -150, -80, -40, 40, 80, 150, 300, 600)      # frames from the moment where the scenery alone may show
OTHERS = 4                   # colours offered beside dark white and the game's own
LIGHTER = 45                 # least brightness difference (0-255) from what is right round the player
APART = 110                  # least RGB distance from the scene's colours for a colour that stands out
PLAY = 2600                  # frames of play when the keys stand in for a recording
EARLY = 15000                # the frames to point at come from the recording's first five minutes
CROP, ZOOM, COLS = (112, 80), 4, 3


def where(notes):
    """The notes' player figure line -> ((frame, box, by keys), evidence) or (None, why there is no sheet)."""
    for line in (notes or '').splitlines():
        if line.startswith(NOTE_KEY):
            v = line[len(NOTE_KEY):].strip()
            m = re.match(r'(?i)frame\s+(\d+)(\s+by keys)?\s*,\s*(\d+)\s*,\s*(\d+)\s*-\s*(\d+)\s*,\s*(\d+)\s*:\s*(.+)$', v)
            if m and len(m.group(7).split()) >= 3 and '<' not in m.group(7):
                x0, y0, x1, y1 = (int(m.group(i)) for i in (3, 4, 5, 6))
                if x0 < x1 <= 255 and y0 < y1 <= 191:
                    return (int(m.group(1)), (x0, y0, x1, y1), bool(m.group(2))), m.group(7).strip()
            if re.match(r'(?i)not told\s*:', v):
                return None, 'the notes say the player\'s figure cannot be told (%s)' % v.split(':', 1)[1].strip()
            return None, '`%s %s` is not read (frame N, X0,Y0-X1,Y1: <evidence>)' % (NOTE_KEY, v)
    return None, 'the notes do not say which figure is the player (`%s frame N, X0,Y0-X1,Y1: <evidence>`)' % NOTE_KEY


def missing(notes):
    """At A1: the notes have no readable player figure line -> how to get one, or None (they have, or there is no player figure)."""
    at, why = where(notes)
    if at or 'cannot be told' in why or playercolour.setting(notes)[0] == 'none':
        return None
    return why + ('. `python tools/runner.py -d FOLDER player` draws frames of the recording (none: of the start keys and moves); find the figure the keys move, then the same with '
                  'FRAME X,Y (a point on it, where it is clear of others and of detail) prints the line; look at the sheet `check` makes: the whole player '
                  'and nothing else in the new colour, or take another frame. `%s not told: <why>` only where the frames do not show who it is' % NOTE_KEY)


def _bit(scr, x, y):
    return scr[((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)] >> (7 - (x & 7)) & 1


def _pair(scr, x, y):
    """(ink, paper) of the pixel's cell, as (colour 0-7, bright)."""
    a = scr[6144 + (y >> 3) * 32 + (x >> 3)]
    return (a & 7, a >> 6 & 1), (a >> 3 & 7, a >> 6 & 1)


def _rgb(c):
    return looksbs.STD[c[0] + 8 * c[1]]


def _lum(c):
    return .3 * c[0] + .59 * c[1] + .11 * c[2]


def figure(scr, others, box):
    """The player's pixels at this moment: what differs, inside the box, from the scenery (the same place at other moments of the
    room; with none, one plain background round the box). -> (body pixels, its light pixels, None) or (None, None, why not): a part
    of a figure, or scenery with it, is refused, never drawn."""
    x0, y0, x1, y1 = box
    pts = [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
    rim = [(x, y) for x in range(max(0, x0 - 2), min(256, x1 + 3)) for y in range(max(0, y0 - 2), min(192, y1 + 3))
           if not (x0 <= x <= x1 and y0 <= y <= y1)]
    room = [o for o in _room(scr, others) if sum(_bit(o, *p) == _bit(scr, *p) for p in rim) >= .9 * len(rim)]
    tries = []
    if len({_bit(scr, *p) for p in rim}) == 1:
        plain = _bit(scr, *rim[0])
        tries.append(lambda p: plain)
    if len(room) >= 3 and sum(min(n, len(room) - n) * 5 > len(room) for n in (sum(_bit(o, *p) for o in room) for p in pts)) <= SURE * len(pts):
        tries.append(lambda p: 2 * sum(_bit(o, *p) for o in room) > len(room))      # the moments agree on what is behind it
    for scenery in tries:
        mine = {p for p in pts if _bit(scr, *p) != scenery(p)}
        if len(mine) < LEAST or len(mine) > .95 * len(pts):
            continue
        xs, ys = [p[0] for p in mine], [p[1] for p in mine]
        if min(xs) - x0 > FIT or x1 - max(xs) > FIT or min(ys) - y0 > FIT or y1 - max(ys) > FIT:
            continue
        w, h = x1 - x0 + 1, y1 - y0 + 1
        body = {(x + x0, y + y0) for x, y in figmask.body_masks([(w, h, {(x - x0, y - y0) for x, y in mine})])[0].body}
        shown = lambda p: _rgb(_pair(scr, *p)[1 - _bit(scr, *p)])                             # noqa: E731
        light = {p for p in mine if _lum(shown(p)) > 0}
        if len(light) * 2 > len(mine):                           # drawn in its own colour: those pixels take the new one
            return body, light, None
        light = set()                                            # drawn in black: what it leaves light does
        for p in body:
            ink, paper = (_lum(_rgb(c)) for c in _pair(scr, *p))
            if (ink > paper) == bool(_bit(scr, *p)):
                light.add(p)
        if len(light) < .15 * len(body):                         # a dark silhouette: its body takes the colour
            light = body - light
        return body, light, None
    return None, None, ('the figure in the box does not stand apart from the scenery at that frame: give one where the player has '
                        'moved within the room, and a box that fits the whole figure')


def _room(scr, others):
    return [o for o in others if sum(o[6144 + i] == scr[6144 + i] for i in range(768)) >= ROOM * 768]


def locate(scr, others, at, reach=32):
    """The box of the figure at a point someone took for the player: the joined pixels (gaps of up to 2) there that are not
    scenery, taken only when figure() finds a whole figure in it. -> (box, None) or (None, why)."""
    px, py = at
    win = [(x, y) for x in range(max(0, px - reach), min(256, px + reach + 1)) for y in range(max(0, py - reach), min(192, py + reach + 1))]
    room, found, why = _room(scr, others), [], 'nothing but scenery within 6 pixels of that point'
    for scenery in ([lambda p: 2 * sum(_bit(o, *p) for o in room) > len(room)] if len(room) >= 3 else []) + [lambda p: 0, lambda p: 1]:
        left = {p for p in win if _bit(scr, *p) != scenery(p)}
        near = min(left, key=lambda p: max(abs(p[0] - px), abs(p[1] - py)), default=None)
        if near is None or max(abs(near[0] - px), abs(near[1] - py)) > 6:
            continue
        got, todo = {near}, [near]
        while todo:
            x, y = todo.pop()
            new = {(x + i, y + j) for i in range(-3, 4) for j in range(-3, 4)} & left - got
            got |= new
            todo += new
        box = (min(p[0] for p in got), min(p[1] for p in got), max(p[0] for p in got), max(p[1] for p in got))
        body, _, why = figure(scr, others, box)
        if body is not None and max(box[2] - box[0], box[3] - box[1]) < 2 * reach - 2:
            found.append(box)
        why = why or 'the figure there runs into the scenery round it'
    if found:                                                    # the least of them: a larger one has a platform it stands on
        return min(found, key=lambda b: (b[2] - b[0]) * (b[3] - b[1])), None
    return None, why


def frames_sheet(z80, source, out, n=12):
    """N moments of the source (_shots(); a schedule: from the end of its start keys) with their frame numbers and a pixel scale, to point at the player. -> [frames]"""
    from PIL import Image, ImageDraw
    from .simrun import rzx_frames
    if isinstance(source, list):
        first = source[-(PLAY + 700) // 60][0] if len(source) >= (PLAY + 700) // 60 else 0
        want = [first + PLAY * (k + 1) // (n + 1) for k in range(n)]
    else:
        total = min(rzx_frames(source)[0], EARLY)
        want = [max(1, total // (n + 1)) * (k + 1) for k in range(n)]
    shots = sorted(_shots(z80, source, want).items())
    w, h, font = 2 * 256 + 40, 2 * 192 + 44, _font(14)
    im = Image.new('RGB', (3 * w, (len(shots) + 2) // 3 * h), (28, 28, 28))
    d = ImageDraw.Draw(im)
    for k, (f, scr) in enumerate(shots):
        x, y = k % 3 * w + 32, k // 3 * h + 38
        im.paste(Image.frombytes('RGB', (256, 192), bytes(looksbs.ula_picture(scr))).resize((512, 384), 0), (x, y))
        d.text((x, y - 37), 'frame %d' % f, fill='white', font=font)
        for v in range(0, 256, 32):
            d.text((x + 2 * v, y - 18), '|%d' % v, fill=(170, 170, 170), font=font)
            if v < 192:
                d.text((x - 30, y + 2 * v - 2), '%3d-' % v, fill=(170, 170, 170), font=font)
    im.save(out)
    return [f for f, _ in shots]


def drawn_in(scr, light):
    """The one colour the original shows the player's light pixels in at this moment, or None: black, or several (its cells'
    colours). A black figure's are the paper round it, which choices() leaves out."""
    n = {}
    for p in light:
        c = _pair(scr, *p)[1 - _bit(scr, *p)]
        n[c] = n.get(c, 0) + 1
    top = max(n, key=n.get, default=None)
    return top if top and _lum(_rgb(top)) > 0 and n[top] >= .8 * len(light) else None


def choices(scr, box, own=None, now=None):
    """The colours offered: [{n, ink, bright, name, why}], 1 always dark white, 2 the game's own: its fixed one (own: (ink, bright))
    or else the one the original shows here (now), then up to OTHERS that stand out: a hue apart from the papers and inks round the
    player and from each other, and a brightness apart from what is right round it (blue on black is another hue, and hard to see)."""
    x0, y0, x1, y1 = box
    scene, near, count = {}, {}, 0
    for y in range(max(0, y0 - 16), min(192, y1 + 17), 8):
        for x in range(max(0, x0 - 16), min(256, x1 + 17), 8):
            if x0 >> 3 <= x >> 3 <= x1 >> 3 and y0 >> 3 <= y >> 3 <= y1 >> 3:
                continue                                            # its own cells hold its own colour
            bits = {_bit(scr, (x & ~7) + i, (y & ~7) + j) for i in range(8) for j in range(8)}
            for c in [c for c, on in zip(_pair(scr, x, y), (1, 0)) if on in bits]:      # an empty cell's ink is not seen
                scene[_rgb(c)] = scene.get(_rgb(c), 0) + 1
    for x in range(max(0, x0 - 6), min(256, x1 + 7)):
        for y in range(max(0, y0 - 6), min(192, y1 + 7)):
            if not (x0 - 1 <= x <= x1 + 1 and y0 - 1 <= y <= y1 + 1):
                c = _rgb(_pair(scr, x, y)[1 - _bit(scr, x, y)])
                near[c], count = near.get(c, 0) + 1, count + 1
    scene = [c for c, n in scene.items() if n >= 3]
    near = [c for c, n in near.items() if n >= .2 * count]
    now = now if now and _rgb(now) not in near else None
    far = lambda a, b: sum((i - j) ** 2 for i, j in zip(a, b)) ** .5                          # noqa: E731
    apart = lambda c, seen: min([far(_rgb(c), s) for s in seen] or [999])                     # noqa: E731
    seen_well = lambda c: all(abs(_lum(_rgb(c)) - _lum(s)) >= LIGHTER for s in near)          # noqa: E731
    clear = lambda c: apart(c, scene) >= APART and seen_well(c)                               # noqa: E731
    out = [((playercolour.DARK_WHITE, 0), 'the default' + (', as in the original here' if now == (playercolour.DARK_WHITE, 0) else ''))]
    if own and own != out[0][0]:
        out.append((own, "the game's own colour"))
    elif now and now != out[0][0]:
        out.append((now, 'as in the original here'))
    left, most = [(i, b) for b in (1, 0) for i in range(1, 8)], len(out) + OTHERS
    while len(out) < most:
        left = [c for c in left if clear(c) and apart(c, [_rgb(o[0]) for o in out]) >= APART / 2]
        if not left:
            break
        best = max(left, key=lambda c: min(apart(c, scene), 2 * apart(c, [_rgb(o[0]) for o in out])))
        out.append((best, 'stands out here'))
    return [{'n': k + 1, 'ink': c[0], 'bright': c[1], 'name': playercolour.name(c),
             'why': why + ('' if clear(c) else ', hard to see here' if not seen_well(c) else ', close to this scene\'s colours')}
            for k, (c, why) in enumerate(out)]


def picture(scr, body=None, light=(), colour=None):
    """The moment as an RGB picture; with a colour: the player's body solid, its light pixels in it, a 1-pixel black outline."""
    pic = looksbs.ula_picture(scr)
    if body is None:
        return bytes(pic)
    layer = {p: (0, 0, 0) for p in set(figoutline.outline(dict.fromkeys(body))) | set(body) if 0 <= p[0] < 256 and 0 <= p[1] < 192}
    layer.update({p: _rgb(colour) for p in light})
    return bytes(looksbs.draw_layer(pic, layer))


def _font(size, fonts=None):
    """Pillow's own font at a size; before Pillow 10.1 it has one size only and takes none (requirements.txt allows 9)."""
    if fonts is None:
        from PIL import ImageFont as fonts
    try:
        return fonts.load_default(size)
    except TypeError:
        return fonts.load_default()


def draw(scr, box, body, light, offered, out):
    """Write the sheet: the original first, then one tile a colour, numbered."""
    from PIL import Image, ImageDraw
    w, h = CROP
    cx, cy = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
    x0, y0 = max(0, min(256 - w, cx - w // 2)), max(0, min(192 - h, cy - h // 2))
    big, small = _font(20), _font(15)
    tiles = [('The original', '', picture(scr))]
    tiles += [('%d  %s' % (c['n'], c['name']), c['why'], picture(scr, body, light, (c['ink'], c['bright']))) for c in offered]
    tw, th, top = w * ZOOM + 12, h * ZOOM + 40, 44
    im = Image.new('RGB', (COLS * tw + 12, top + (len(tiles) + COLS - 1) // COLS * th), (28, 28, 28))
    d = ImageDraw.Draw(im)
    d.text((12, 11), 'Which colour for the player? Answer like "player colour %d". 1 is used if you do not say. (A sketch, not a build.)' % min(3, len(offered)), fill='white', font=big)
    for k, (title, why, pic) in enumerate(tiles):
        x, y = 12 + k % COLS * tw, top + k // COLS * th
        d.text((x, y), title, fill='white', font=big)
        d.text((x + 8 + d.textlength(title, font=big), y + 5), why, fill=(170, 170, 170), font=small)
        im.paste(Image.frombytes('RGB', (256, 192), pic).crop((x0, y0, x0 + w, y0 + h)).resize((w * ZOOM, h * ZOOM), 0), (x, y + 27))
    im.save(out)


def schedule(start, moves):
    """With no recording: the start keys, then the moves in turn, as a key schedule. start: the notes' `Pace start` or what A0
    found (`1 then 1 25`: held 25 frames; `wait 150, N then Y`); `none`: the snapshot is in play. moves: `9,0`, or A0's inputs.
    -> ([(first, last, keys)], the frame play begins) or (None, why not)."""
    from . import pacerun
    from .simrun import KEYNAMES, parse_keys
    text = (start or '').strip()
    if not text or text.lower().startswith('none detected'):
        return None, 'the start keys are not known (no `Pace start` line, none found by A0)'
    at, out = 5, []
    try:
        if pacerun.SCHEDULE.match(text):
            out = [(a, a if b is None else b, k) for a, b, k in parse_keys(text)]
        elif not re.match(r'(?i)none\b', text):
            for step in re.split(r'\s+then\s+|\s*,\s*', text):
                words = step.upper().split()
                if words[0] == 'WAIT':
                    at += int(words[1])
                    continue
                hold = int(words.pop()) if len(words) > 1 and int(words[-1] if words[-1].isdigit() else 0) > 9 else 5
                keys = set('+'.join(words).split('+'))
                if keys - KEYNAMES:
                    raise ValueError(step)
                out.append((at, at + hold - 1, keys))
                at += hold + 30
    except (ValueError, IndexError):
        return None, 'the start keys "%s" are not read' % text
    begin = max([b + 1 for _, b, _ in out] or [0])
    names = [k for k in re.split(r'[\s,]+', re.sub(r'\(.*', '', moves or '').upper()) if k in KEYNAMES] or pacerun.KEYS.split(',')
    out += [(begin + 60 * k, begin + 60 * k + 44, {names[k % len(names)]}) for k in range((PLAY + 700) // 60)]
    return out, begin


def _shots(z80, source, want):
    """The original's screens at these frames. source: a recording's path, or a key schedule (schedule())."""
    from .preview import Preview
    from .simrun import run
    pv, last = Preview(want, None, None), max(want) + 1
    if isinstance(source, list):
        run(z80, None, pv, frames=last, keys=source)
    else:
        run(z80, [source], pv, frames=last, stop=last)
    return {f: bytes(x[1]) for f, x in ((x[0], x) for x in pv.shots)}


def screens(z80, source, frame):
    """The original at the frame and at AWAY from it, in the simulator. -> (its screen or None, [the others])."""
    want = [frame] + [frame + d for d in AWAY if frame + d > 0]
    got = _shots(z80, source, want)
    return got.get(frame), [got[f] for f in want[1:] if f in got]


def line(frame, box, keys=False):
    """The notes line for a figure found; its evidence is left to whoever pointed at it."""
    return '%s frame %d%s, %d,%d-%d,%d: <how you know it is the player>' % ((NOTE_KEY, frame, ' by keys' if keys else '') + tuple(box))


def make(notes, z80, source, folder, take=screens):
    """Write FOLDER/player_colours.png and .json. source(by keys) -> (a recording's path or a key schedule, None) or (None, why).
    -> (the .png's path, None) or (None, why there is no sheet)."""
    at, why = where(notes)
    if at is None:
        return None, why
    frame, box, keys = at
    rzx, why = source(keys)
    if rzx is None:
        return None, why
    own = playercolour.setting(notes)[0]
    own = own if isinstance(own, tuple) and own[0] != 'chosen' else None
    png, js = os.path.join(folder, PNG), os.path.join(folder, JSON)
    key = [frame, list(box), list(own or ()), str(z80), str(rzx if isinstance(rzx, str) else [(a, b, sorted(k)) for a, b, k in rzx])]
    try:
        if json.load(open(js, encoding='utf-8')).get('key') == key and os.path.exists(png):
            return png, None
    except (OSError, ValueError, AttributeError):
        pass
    scr, others = take(z80, rzx, frame)
    if scr is None:
        return None, 'the recording has no frame %d' % frame
    body, light, why = figure(scr, others, box)
    if body is None:
        return None, why
    offered = choices(scr, box, own, drawn_in(scr, light))
    os.makedirs(folder, exist_ok=True)
    draw(scr, box, body, light, offered, png)
    with open(js, 'w', encoding='utf-8') as f:
        json.dump({'key': key, 'choices': offered}, f, indent=1)
    return png, None


def offered(folder):
    """The colours of the sheet in the folder, [] without one."""
    try:
        return json.load(open(os.path.join(folder, JSON), encoding='utf-8'))['choices']
    except (OSError, ValueError, KeyError, TypeError):
        return []


def selfcheck():
    """A made-up room (a brick floor, cyan paper) with a walking figure: found, drawn, offered; and every way it cannot be told."""
    import tempfile
    bad = []
    want = lambda ok, why: ok or bad.append('playersheet: ' + why)                            # noqa: E731
    man = {(x, y) for x in range(12) for y in range(20) if y < 13 or not 4 <= x < 8}           # legs apart

    def room(at=None, attr=0x28):
        scr = bytearray(6144) + bytearray([attr]) * 768
        pts = {(x, y) for x in range(256) for y in range(120, 192) if (x + 4 * (y // 8 % 2)) % 8 and y % 8}
        pts |= {(x + at[0], y + at[1]) for x, y in man} if at else set()
        for x, y in pts:
            scr[((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)] |= 128 >> (x & 7)
        return bytes(scr)
    scr, box = room((80, 98)), (80, 98, 91, 117)
    others = [room((80 + d, 98)) for d in (-60, -30, 30, 60)]
    body, light, why = figure(scr, others, box)
    want(why is None and body == {(x + 80, y + 98) for x, y in man}, 'the figure was not found: %s' % why)
    inside = room((80, 125))
    got = figure(inside, [room((80 + d, 98)) for d in (-60, -30, 30)], (80, 125, 91, 144))
    want(got[0] is None or got[0] <= {(x + 80, y + 125) for x, y in man}, 'scenery drawn as the player')
    want(figure(scr, [scr] * 4, (80, 90, 120, 117))[0] is None and figure(scr, others, (20, 20, 40, 40))[0] is None
         and figure(inside, [], (80, 125, 91, 144))[0] is None, 'a loose box, an empty one or a figure lost in scenery was taken')
    want(locate(scr, others, (87, 104)) == (box, None),
         'pointing at the player: %r' % (locate(scr, others, (87, 104)),))
    want(locate(scr, others, (30, 40))[0] is None and locate(scr, others, (30, 130))[0] is None, 'pointing at paper or at the bricks found a figure')
    ghosts = [room((83, 98)), room((78, 98))] * 2 + others
    want(figure(room((80, 110)), [room((84, 110)), room((77, 110)), room((20, 110))], (80, 110, 91, 129))[0] is None, 'moments with the figure near by passed as scenery')
    want(figure(scr, ghosts, box)[0] == body, 'plain paper round it was not enough')
    c = choices(scr, box)
    want((c[0]['ink'], c[0]['bright'], c[0]['n']) == (7, 0, 1) and 2 <= len(c) <= 1 + OTHERS and not any(x['ink'] == 5 for x in c[1:]),
         'the colours offered (cyan paper): %r' % c)
    night = room((80, 98), 0x45)                                                            # bright cyan ink on black
    b2, l2, _ = figure(night, [], box)
    seen = choices(night, box, None, drawn_in(night, l2))
    want(drawn_in(night, l2) == (5, 1) and seen[1]['name'] == 'bright cyan' and seen[1]['why'].startswith('as in the original here')
         and not any('blue' in x['name'] for x in seen) and all(x['why'] == 'stands out here' for x in seen[2:]), 'cyan on black: %r' % seen)
    want('as in the original' not in str(choices(scr, box, None, drawn_in(scr, light))) and choices(night, box, (1, 0))[1]['why'].endswith('hard to see here'),
         'a black figure given the paper\'s colour, or dark blue on black not said to be hard to see')
    want('as in the original' in choices(room((80, 98), 7), box, None, (7, 0))[0]['why'] and 'hard to see' in choices(room((80, 98), 0x38), box)[0]['why']
         and 'hard' not in choices(room((80, 98), 7), box)[0]['why'], 'dark white on black or on white labelled wrong')
    want([x['why'] for x in choices(scr, box, (6, 1))[:2]] == ['the default', "the game's own colour"], 'the game\'s own colour is not second')
    pic = picture(scr, body, light, (6, 1))
    at = lambda x, y: tuple(pic[(y * 256 + x) * 3:(y * 256 + x) * 3 + 3])                     # noqa: E731
    want(at(85, 100) == (255, 255, 0) and at(79, 100) == (0, 0, 0) and at(86, 116) != (255, 255, 0) and at(5, 5) == (0, 205, 205),
         'the drawn player: body, outline, open legs, scenery')
    note = NOTE_KEY + ' frame 9, 80,98-91,117: the figure the walk key moves\n'
    want(where(note)[0] == (9, box, False) and where(line(9, box, True).replace('<how you know it is the player>', 'the walk key moves it'))[0] == (9, box, True)
         and all(where(x)[0] is None and where(x)[1] for x in (
        '', line(9, box), NOTE_KEY + ' not told: two figures move', NOTE_KEY + ' frame 9, 91,98-80,117: he walks right', NOTE_KEY + ' frame 9, 80,98-91,117: he')),
         'the notes line read wrong')
    want([bool(missing(t)) for t in ('', note, NOTE_KEY + ' not told: two figures move', NOTE_KEY + ' frame 9', '- Player colour: none: seen from the cockpit')]
         == [True, False, False, True, False], 'the missing line is not asked for, or asked for in vain')
    told = make(note.replace('frame 9', 'frame 9 by keys'), 'z', lambda k: (None, 'the start keys are not known') if k else ('r', None), '.', lambda *a: 1 / 0)
    want(told == (None, 'the start keys are not known'), 'no recording and no start keys: %r' % (told,))
    a, b = schedule('1 then 1 25', '9,0'), schedule('wait 150, N then Y', 'I J (actions: N; menus: 0)')
    want(a[0][:4] == [(5, 9, {'1'}), (40, 64, {'1'}), (65, 109, {'9'}), (125, 169, {'0'})] and a[1] == 65
         and b[0][:3] == [(155, 159, {'N'}), (190, 194, {'Y'}), (195, 239, {'I'})] and schedule('none: in play', '')[0][0] == (0, 44, {'K:LEFT'})
         and schedule('5-9:SPACE', 'Q')[0][:2] == [(5, 9, {'SPACE'}), (10, 54, {'Q'})], 'the keys schedule: %r %r' % (a[0][:4], b[0][:3]))
    want([bool(schedule(t, '')[0]) for t in ('', None, 'none detected', 'press start')] == [False] * 4, 'unknown start keys were taken')
    class Old:                                      # Pillow 9: no size
        @staticmethod
        def load_default():
            return 'old'

    class New:
        @staticmethod
        def load_default(size=None):
            return size
    want((_font(20, Old), _font(20, New)) == ('old', 20), 'the font of an older Pillow')
    real = globals()['_font']
    with tempfile.TemporaryDirectory() as tmp:      # and the whole sheet with that font
        globals()['_font'] = lambda size: real(size, type('F', (), {'load_default': staticmethod(lambda: __import__('PIL.ImageFont').ImageFont.load_default())}))
        try:
            draw(scr, box, body, light, choices(scr, box), os.path.join(tmp, 'x.png'))
            want(os.path.getsize(os.path.join(tmp, 'x.png')) > 500, 'no sheet with an older Pillow\'s font')
        finally:
            globals()['_font'] = real
    with tempfile.TemporaryDirectory() as tmp:
        p, why = make(note + '- Player colour: game ink 6, bright 1: the record at 0x9000\n', 'z', lambda k: ('r', None), tmp, lambda *a: (scr, others))
        want(why is None and os.path.getsize(p) > 500 and [x['name'] for x in offered(tmp)][:2] == ['dark white', 'bright yellow'], 'no sheet: %s' % why)
        want(make('', 'z', lambda k: ('r', None), tmp, lambda *a: 1 / 0)[0] is None and offered(os.path.join(tmp, 'none')) == [], 'a sheet with no player named')
    return bad


if __name__ == '__main__':
    b = selfcheck()
    print('playersheet selfcheck: %s' % ('PASS' if not b else 'FAIL ' + '; '.join(b)))
    raise SystemExit(1 if b else 0)
