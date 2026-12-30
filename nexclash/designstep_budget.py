"""Design check step "budget": the sprite patterns the design keeps on the Next fit its pattern memory: 16,384 bytes, 128 for a pattern of
4 bits a dot, 256 for one of 8 bits. That is 128 or 64 patterns, or a mixture; a count over it shows other pictures in play.

The design's "patterns" (one object, or a list with one for each part or level that loads its own set):
    {"part": "level 2", "bits4": 90, "bits8": 0}         all of them in the memory while the part plays
    {"part": "level 6", "cache": {"bits": 4, "two_passes": 57, "upload_t": 9000}}    uploaded in play: the most patterns two passes in a row
                                                         need (counted over a recording or the game's lists) and the T-states a pass the upload costs
Without it the step counts the listed pictures cut into 16 x 16: 128 or fewer with the 1-dot margin at 4 bits is OK. More: CANNOT SAY.
The count is the listed pictures'; mirrored or shifted ones made as patterns of their own have to be in the design's number.
"""
import numpy as np

from .designfile import tiles

ROOM = 16384
BYTES = {4: 128, 8: 256}


def needed(pictures):
    """-> (patterns without a margin, with it) of the different pictures"""
    had, plain, wide = set(), 0, 0
    for _, ink, body, *_ in pictures:
        dots = np.asarray(body, bool) | (np.asarray(ink) == 1)
        key = (np.asarray(ink) == 1).tobytes() + dots.tobytes(), dots.shape
        if key in had or not dots.any():
            continue
        had.add(key)
        a, b = tiles(dots)
        plain, wide = plain + a, wide + b
    return plain, wide


def judge(rows, plain, wide):
    """rows: the "patterns" entries -> (True / False / None, words)"""
    if not rows:
        words = '%d patterns of the listed pictures, %d with a margin of 1 dot' % (plain, wide)
        if wide <= ROOM // BYTES[4]:
            return True, words + ': all fit at 4 bits (128); at 8 bits only 64 would'
        return None, words + ', over the 128 that fit at 4 bits: "patterns" does not say what is kept, or how a cache serves them'
    bad, out, total = False, [], 0
    for q in rows:
        name, c = str(q.get('part', 'the game')), q.get('cache')
        if c is not None:
            if not all(isinstance(c.get(k), int) for k in ('bits', 'two_passes', 'upload_t')) or c['bits'] not in BYTES:
                return None, name + ': a cache needs "bits" 4 or 8, "two_passes" (the most patterns two passes need) and "upload_t" (T-states a pass)'
            size = c['two_passes'] * BYTES[c['bits']]
            out.append('%s: a cache, %d patterns in two passes, %d bytes, %d T a pass' % (name, c['two_passes'], size, c['upload_t']))
            total = None
        elif not (q.get('bits4') or q.get('bits8')):
            return None, name + ': no "bits4" or "bits8", the patterns kept'
        else:
            n4, n8 = int(q.get('bits4', 0)), int(q.get('bits8', 0))
            size = n4 * BYTES[4] + n8 * BYTES[8]
            out.append('%s: %s patterns kept, %d bytes' % (name, ' + '.join('%d of %d bits' % x for x in ((n4, 4), (n8, 8)) if x[0]), size))
            total = None if total is None else total + n4 + n8
        if size > ROOM:
            bad = True
            out[-1] += ', OVER %d' % ROOM
    if total is not None and total < plain:
        return False, '; '.join(out) + '; the listed pictures need %d patterns and no cache serves the rest' % plain
    return not bad, '; '.join(out)


def run(d, plant):
    if d.conf.SPRITES and 'layer2' in d.conf.SPRITES:
        return d.say(True, 'budget', 'no sprites')
    rows = d.conf.data.get('patterns')
    rows = [rows] if isinstance(rows, dict) else list(rows or [])
    plain, wide = needed(d.conf.identities())
    if plant:
        got = judge([{'bits4': 129}], 0, 0)[0] is False and judge([{'bits4': 2, 'bits8': 64}], 0, 0)[0] is False
        return d.say(got, 'budget', 'planted fault %s: 129 patterns of 4 bits -> %s' % ('CAUGHT' if got else 'MISSED', 'reported' if got else 'not reported'))
    d.say(*[(ok, 'budget', words) for ok, words in [judge(rows, plain, wide)]][0])
