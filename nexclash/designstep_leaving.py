"""Design check step "leaving": does a recording ever LEAVE the part the design covers ("in_play")? A death, a game over, the end of a
street, a menu: there the sprites have to go. A recording that stops in play proves nothing about it, whatever "hidden" says.

A recording leaves when "in_play" was true and is false for LONG frames. The screens after each leave are in leaving.png: LOOK at them and
name what clears them in "hidden". None leaves: CANNOT SAY; the notes' line says how you know the way out (its address), or a longer recording is taken.
"""
LONG = 10                                                # frames out of play; fewer: a value that flickers


class Ways:
    """in play or not, frame by frame -> ways: [first frame out of play]"""

    def __init__(self):
        self.was, self.out, self.ways = False, 0, []

    def tell(self, n, playing):
        if playing:
            self.was, self.out = True, 0
        elif self.was:
            self.out += 1
            if self.out == LONG:
                self.ways.append(n - LONG + 1)
                self.was, self.out = False, 0
                return True
        return False


def run(d, plant):
    if not d.recs:
        return d.say(None, 'leaving', 'no recording')
    in_play = getattr(d.conf, 'in_play', None)
    if in_play is None:
        return d.say(None, 'leaving', 'the design has no "in_play" (an expression, true in play)')
    shots, labels, all_ways, frames = [], [], [], 0
    for r in d.recs:
        w, seen = Ways(), [False]

        def each(n, m, w=w, seen=seen):
            playing = bool(in_play(m)) and not plant     # the planted fault: a recording that never plays
            seen[0] |= playing
            if w.tell(n, playing) and len(shots) < 24:
                shots.append(d.img(m.scr().copy()))
                labels.append('frame %d' % n)
        _, n, e = d.walk(r, (), None, each=each)
        frames += n
        if e:
            return d.say(None, 'leaving', 'the replay broke off: %s' % e)
        all_ways += w.ways
    if plant:
        return d.say(not all_ways, 'leaving', 'planted fault %s: a recording that is never in play -> %s' % (
            ('MISSED', 'a way out reported') if all_ways else ('CAUGHT', 'no way out reported')))
    if not all_ways:
        return d.say(None, 'leaving', 'no recording ever leaves the part the design covers (%d frames, "in_play" true to the end): what takes the sprites off at its end, a death or a '
                                      'game over was not seen' % frames)
    d.sheet(shots, 4, 'leaving.png', labels)
    return d.say(True, 'leaving', 'play is left %d times, first at frame %d: LOOK at leaving.png; other ways out are not covered' % (len(all_ways), all_ways[0]))
