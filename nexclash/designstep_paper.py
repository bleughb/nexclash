"""Part of the step proof: figure dots on cells whose ink is their paper. The original does not show them; a sprite does. Said as "paper".

Counted by the toolkit's own proof from the attributes as they stand at "shown" (a design whose colours are still in a buffer of their own
is not seen there), and by a model that counts them itself as S['hidden']. Any counted: "hidden" {"ink": what the sprites do there (cut,
off)} answers, else CANNOT SAY. A model that counts none of its own cannot be judged here: said."""

PAPER = 'paper', 'hidden'                                # the counts of a proof: the toolkit's, a model's own


def run(d, counts):
    """counts: the S of each recording's proof. Nothing is said where the figures are no sprites, or nothing was found."""
    data = d.conf.data
    if 'layer2' in (data.get('sprites') or {}) or not counts:
        return None
    dots = sum(S.get(k, 0) for S in counts for k in PAPER)
    if not dots:
        if 'check' in vars(d.conf) and not any(k in S for S in counts for k in PAPER):
            d.detail('paper', 'not counted: the model proves by itself; let it count the dots on cells of ink = paper in S["hidden"]')
        return None
    words = str((data.get('hidden') or {}).get('ink', '')).strip()
    text = '%d figure dots stand on cells whose ink is their paper: the original hides them, a sprite shows them' % dots
    if len(words.split()) >= 2:
        return d.say(True, 'paper', text + '; "hidden" ink: ' + words)
    return d.say(None, 'paper', text + '. Say in "hidden" {"ink": "cut .." or "off .."} what the sprites do there')


# --- the part of designcheck's self-check ------------------------------------------------------------------------------------------------
def selfcheck(run_, made):
    """-> failures. run_(design, counts) on a made-up d."""
    bad = []
    for what, data, counts, want in (('none hidden', {}, [{'paper': 0}], []), ('hidden', {}, [{'paper': 5}], [None]),
                                     ('answered', {'hidden': {'ink': 'cut at the panel'}}, [{'hidden': 5}], [True]),
                                     ('no sprites', {'sprites': {'layer2': 'why'}}, [{'paper': 5}], [])):
        d = made(data)
        run_(d, counts)
        if [q[0] for q in d.got] != want:
            bad.append('designcheck: paper, %s: %s' % (what, d.got))
    return bad
