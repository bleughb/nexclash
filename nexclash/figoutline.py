"""The figure outline option: the paper-colour mask surround round each sprite figure, as an NXC menu option any engine can
expose (shared plumbing, no game in it).

A solid figure is solid inside the game's own mask, the surround included: the outline the original clears round a figure,
drawn in the paper colour. A game with no separate mask gets a 1-pixel paper outline from the figure's shape (outline()).
The default follows contrast (owner, 2026-12-21): an outline is needed only where a figure would not stand out, where its
ink meets its own colour (the paper under it, or scenery ink the original's mask keeps apart from it). There the default
build carries it and the NXC menu line MENU (a toggle, off on every menu) gives the build without it. Where the figures
already contrast with what is under them, no outline is needed: the default build has none and MENU_ON (off on every menu)
gives the build with it (toggle_on()). Engines add the entry to NAME_outputs.json "toggles" and say it in the A1 notes as
`- Figure outline: mask|shape: <evidence>` (or `none: <the contrast evidence>`); the bulk look
(tools/bulkmode.missing_surround) measures the contrast itself: it fails a figure that does not stand out and has no
surround, never one that contrasts.
"""

MENU = 'No figure outlines'      # the menu line (at most 25 characters): off on every menu, so the outline is the default
WHAT = 'figures without the paper-colour outline (mask surround) round them; the default build has it'
MENU_ON = 'Figure outlines'      # where the figures already contrast: off on every menu, so no outline is the default
WHAT_ON = 'a paper-colour outline (mask surround) round each figure; the default build has none (the figures contrast)'
NOTE_KEY = '- Figure outline:'
KINDS = ('mask', 'shape', 'none')   # mask: the game's own mask surround; shape: 1 pixel from the figure's shape (no mask);
#                                     none: the figures contrast, no outline by default (MENU_ON gives it)


def outline(shape):
    """The 1-pixel surround of a figure with no separate mask: {(x, y)} figure pixels -> {(x, y)} pixels next to the figure
    (8 neighbours) that are not in it, to be drawn in the paper colour."""
    shape = set(shape)
    return {(x + dx, y + dy) for x, y in shape for dx in (-1, 0, 1) for dy in (-1, 0, 1)} - shape


def mask_from_shape(rows):
    """A sprite's mask with its 1-pixel surround from its shape: rows of ints (bit 7 the left pixel, one byte per row, or
    wider ints with width in bits as len) -> rows one pixel wider each side and one row taller above and below, as
    (width, [int rows]): a set bit is inside the mask (the figure or its surround)."""
    w = max((r.bit_length() for r in rows), default=0)
    w = max(w, 8)
    shape = {(w - 1 - b, y) for y, r in enumerate(rows) for b in range(w) if r >> b & 1}
    full = {(x + 1, y + 1) for x, y in shape | outline(shape)}
    W, H = w + 2, len(rows) + 2
    return W, [sum(1 << (W - 1 - x) for x in range(W) if (x, y) in full) for y in range(H)]


def toggle(without, loading=None, colours=None):
    """The NAME_outputs.json "toggles" entry for the option: without = the build with no outline (same length and layout
    as the default build); loading / colours as nxcout.manifest reads them. -> {MENU: {...}}."""
    return {MENU: {'logic': False, 'what': WHAT, 'default': without, 'loading': loading, 'colours': colours or {}}}


def toggle_on(with_outline, loading=None, colours=None):
    """The "toggles" entry where the figures already contrast (no outline by default): with_outline = the build with the
    outline (same length and layout as the default build). -> {MENU_ON: {...}}."""
    return {MENU_ON: {'logic': False, 'what': WHAT_ON, 'default': with_outline, 'loading': loading, 'colours': colours or {}}}


def setting(notes):
    """The A1 notes' figure outline line: -> (kind or None, evidence or problem). None when the notes have no line."""
    for line in notes.splitlines():
        if line.startswith(NOTE_KEY):
            v = line[len(NOTE_KEY):].strip()
            kind, _, ev = v.partition(':')
            kind = kind.strip().lower()
            if kind not in KINDS:
                return None, 'the figure outline line names no kind (%s): %s' % ('|'.join(KINDS), v)
            return kind, ev.strip()
    return None, ''


def selfcheck():
    bad = []
    want = lambda ok, why: ok or bad.append(why)
    dot = {(5, 5)}
    want(outline(dot) == {(x, y) for x in (4, 5, 6) for y in (4, 5, 6)} - dot, 'outline of one pixel wrong')
    want(len(MENU) <= 25, 'menu line too long')
    w, rows = mask_from_shape([0x18, 0x18])
    want(w == 10 and rows == [0x078] * 4, 'mask from shape wrong: %r' % rows)
    t = toggle('x_nooutline.nex')
    want(t[MENU]['default'] == 'x_nooutline.nex' and t[MENU]['logic'] is False, 'toggle entry wrong')
    t = toggle_on('x_outline.nex')
    want(t[MENU_ON]['default'] == 'x_outline.nex' and t[MENU_ON]['logic'] is False and len(MENU_ON) <= 25, 'toggle_on entry wrong')
    want(setting('- Figure outline: none: black figures on coloured paper')[0] == 'none', 'setting none read wrong')
    want(setting('- Figure outline: mask: the original clears a ring round each figure') == ('mask', 'the original clears a ring round each figure')
         and setting('x')[0] is None and setting('- Figure outline: maybe')[0] is None, 'setting read wrong')
    return bad


if __name__ == '__main__':
    b = selfcheck()
    print('figoutline selfcheck: %s' % ('PASS' if not b else 'FAIL ' + '; '.join(b)))
    raise SystemExit(1 if b else 0)
