"""Design check step "release": the file a player starts from holds the same game as the recording. A design proved on one release and built on
another (the other side of a tape, a later edition, a fixed copy) hooks addresses that hold something else.

Compared, byte for byte, at the recording's first moment: the code at each hook and each draw (the whole instructions a CALL there covers), and the
pictures. An address from 0xC000 up without its bank is compared in the bank the recording has there. FAULT: code differs, or half the pictures
(one or two may: a game draws some of them in play). CANNOT SAY: no start file named ("snapshot", or --snapshot; a run of the runner brings its own).

Not seen: a release that differs elsewhere only, a tape whose loader is another, code the start file unpacks later (told: bytes still 0).
"""
from . import designflow as flow, designsim as sim


def both(rec, own, a, bank=None):
    """-> the physical address of a in the two machines: one bank for both, where both have banks"""
    bank = getattr(a, 'bank', bank)
    p = rec.ph(int(a)) if bank is None else bank * 0x4000 + (int(a) & 0x3FFF)
    return p, p if rec.is128 == own.is128 or bank is not None else own.ph(int(a))


def patch(mem, p):
    """Bytes of the whole instructions from p on that a CALL covers"""
    n = 0
    while n < 3:
        n += max(flow.decode(lambda k, n=n: int(mem[(p + n + k) % 0x20000])).n, 1)
    return n


def compare(rec, own, places, figures):
    """rec, own: two machines -> ([(address, bytes there, bytes in the start file)] of the code that differs, pictures that differ, pictures)"""
    code, pics, n = [], 0, 0
    for a in places:
        if int(a) < 0x4000:
            continue
        p, q = both(rec, own, a)
        k = patch(rec.mem, p)
        x, y = bytes(rec.mem[p:p + k]), bytes(own.mem[q:q + k])
        if x != y:
            code.append((a, x, y))
    for f in figures:
        for a in f.at:
            if int(a) < 0x4000:
                continue
            p, q = both(rec, own, a, f.bank)
            n += 1
            pics += bytes(rec.mem[p:p + f.size]) != bytes(own.mem[q:q + f.size])
    return code, pics, n


def run(d, plant):
    if not d.recs:
        return d.say(None, 'release', 'no recording')
    places = sorted(set(d.conf.HOOKS) | set(d.conf.draw_at), key=int)
    rec = sim.openstart(d.recs[0])
    if plant:                                            # a start file with one hook's code changed
        own, at = rec.copy(), next((a for a in places if int(a) >= 0x4000), None)
        if at is None:
            return d.say(None, 'release', 'no hook in RAM: nothing to plant with')
        own.mem[both(rec, own, at)[1]] ^= 0xFF
        ok = [int(a) for a, _, _ in compare(rec, own, places, ())[0]][:1] == [int(at)]
        return d.say(ok, 'release', 'planted fault %s: other code at 0x%04X in the start file' % ('CAUGHT' if ok else 'MISSED', int(at)))
    if not d.start_file:
        return d.say(None, 'release', 'no start file named ("snapshot", or --snapshot): whether it is the release of the recording was not compared')
    own = sim.openstart(d.start_file)
    code, pics, n = compare(rec, own, places, d.conf.figures)
    for a, x, y in code:
        d.detail('release', '0x%04X' % int(a), 'recording', x.hex(), 'start file', y.hex(), '(still empty there)' if not any(y) else '')
    kinds = ['%s' % ('Pentagon' if m.pentagon else '128K' if m.is128 else '48K') for m in (rec, own)]
    text = '%d of %d hooks and draws have other code in the start file, %d of %d pictures other bytes' % (len(code), len(places), pics, n)
    text += '; the recording is from a %s, the start file from a %s' % tuple(kinds) if kinds[0] != kinds[1] else ''
    if code or n and pics * 2 >= n:
        return d.say(False, 'release', text + ': ' + ', '.join('0x%04X holds %s, not %s' % (int(a), y.hex(), x.hex()) for a, x, y in code[:4]))
    return d.say(True, 'release', text)
