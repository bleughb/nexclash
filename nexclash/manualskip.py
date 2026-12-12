"""Skip a game's manual check (the printed-material question a game asks before it goes on), found by content.

A build option, off by default: the .nex only, never the .z80. Each kind is recognised by its own code, never by the
game's name, and every site checks the bytes on both sides of the change before it writes.

Level 9 question routine (Gnome Ranger's RESTORE troll, reverse engineered 2026-12-12; the same routine is in Knight
Orc, Lancelot and Silicon Dreams, found by the advdb_l9 survey):
  RESTORE asks "Really restore?", then calls the troll routine; the game restores only when that routine leaves v32 = 1.
  The routine draws a question 1..99, prints "page P, line L, word W" of The Gnettlefield Journal and compares the
  reply's dictionary class-12 value with the question number (ifeqvt v15 vQ), three tries, then the game ends.
  The skip is one A-code GOTO (20 rel, 2 bytes) at the routine's first instruction to its own success tail
  (v32 = 1 / RETURN): no question, the restore goes on. The routine is found in any bank by its entry and its tail,
  which must name the same question variables; one that crosses a bank boundary is not found (left as it is).
"""
import re

# The question routine's own shape, the same in Gnome Ranger, Knight Orc, Lancelot and Silicon Dreams (variable
# numbers and gosub forms differ): its entry
#   ifnect vQ2 #0 +n / gosub (01 lo hi or 21 rel) / vQ2 = vQ (09 Q Q2) / vC = #0 / msgc #4200 / msgc #4207
# and, at most 0x60 bytes on, its success tail
#   msgc #4206 / gosub / vQ2 = vQ / vV = #1 / return
# with the same Q and Q2. The skip is GOTO entry -> 'vV = #1' (A-code 20 rel, relative to the offset byte).
L9_ENTRY = re.compile(rb'\x79(?P<q2>[\x00-\xFF])\x00[\x00-\x7F](?:\x01[\x00-\xFF]{2}|\x21[\x00-\xFF])\x09([\x00-\xFF])(?P=q2)'
                      rb'\x48\x00[\x00-\xFF]\x05\x68\x10\x05\x6F\x10', re.S)
L9_TAIL = re.compile(rb'\x05\x6E\x10(?:\x01[\x00-\xFF]{2}|\x21[\x00-\xFF])\x09([\x00-\xFF])([\x00-\xFF])'
                     rb'\x48\x01[\x00-\xFF]\x02', re.S)
L9_REACH = 0x60

MENU = 'Skip manual check'      # the option's name (at most 25 characters)
WHAT = ('no question from the printed material: the check the game asks before going on (Level 9: the troll at '
        'RESTORE) always passes')


def level9_troll(banks):
    """Sites of the Level 9 question routine in a snapshot's banks {n: 16K}: [(bank, offset, original, new)]."""
    out = []
    for bank in sorted(banks):
        b = banks[bank]
        for m in L9_ENTRY.finditer(b):
            q2, q = m.group(1), m.group(2)
            t = L9_TAIL.search(b, m.end(), m.start() + L9_REACH)
            if not t or t.group(1) != q or t.group(2) != q2:
                continue                            # not the routine's own success tail: left alone
            e, ok = m.start(), t.end() - 4          # ok: 'vV = #1'
            out.append((bank, e, bytes(b[e:e + 2]), bytes([0x20, ok - (e + 1)])))
    return out


def find(snap):
    """Every manual check this module can skip in the snapshot: [(kind, bank, offset, original, new)]."""
    return [('level9_troll',) + s for s in level9_troll(snap.banks)]


def apply(snap):
    """Write each skip into the snapshot's banks (the copy the build is made from) -> the sites written."""
    done = find(snap)
    for _, bank, off, orig, new in done:
        b = bytearray(snap.banks[bank])
        assert bytes(b[off:off + len(orig)]) == orig
        b[off:off + len(new)] = new
        snap.banks[bank] = bytes(b)
    return done
