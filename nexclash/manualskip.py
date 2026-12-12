"""Skip a game's manual check (the printed-material question a game asks before it goes on), found by content.

A build option, off by default: the .nex only, never the .z80. Each kind is recognised by its own code, never by the
game's name, and every site checks the bytes on both sides of the change before it writes.

Level 9 RESTORE troll (Gnome Ranger, 1987, the 128K tape's three parts; reverse engineered 2026-12-12):
  RESTORE asks "Really restore?", then calls the troll routine; the game restores only when that routine leaves v32 = 1.
  The routine draws a question 1..99, prints "page P, line L, word W" of The Gnettlefield Journal and compares the
  reply's dictionary class-12 value with the question number (ifeqvt v15 vQ), three tries, then the game ends.
  The skip is one A-code GOTO (20 3A, 2 bytes) at the routine's first instruction to its own success tail
  (v32 = 1 / RETURN): no question, the restore goes on. The 128K interpreter keeps A-code 0000-3FFF in bank 1 and
  4000-7FFF in bank 3, so the routine is found in those banks by its compare and both its ends.
"""
import re

# ifeqct v15 #65535 +7 / ifeqvt v15 vQ +7 / goto -16: the reply loop's test, the same in all three parts (vQ differs)
L9_COMPARE = re.compile(rb'\x38\x15\xFF\xFF\x07\x30\x15[\x00-\xFF]\x07\x20\xF0', re.S)
L9_ENTRY = 0x0E                 # the routine's first instruction (ifnect vQ' #0 +7), from the compare
L9_TAIL = 0x3B                  # its success tail: v32 = #1 / return, from the routine's start
L9_SKIP = b'\x20\x3A'           # goto +0x3A: relative to the offset byte, entry + 1 + 0x3A = entry + L9_TAIL
L9_TAIL_BYTES = b'\x48\x01\x32\x02'

MENU = 'Skip manual check'      # the option's name (at most 25 characters)
WHAT = ('no question from the printed material: the check the game asks before going on (Level 9: the troll at '
        'RESTORE) always passes')


def level9_troll(banks):
    """Sites of the Level 9 RESTORE troll in a 128K snapshot's banks {n: 16K}: [(bank, offset, original, new)]."""
    out = []
    for bank in (1, 3):
        b = banks.get(bank)
        if not b:
            continue
        for m in L9_COMPARE.finditer(b):
            e = m.start() + 5 + L9_ENTRY
            if e + L9_TAIL + 4 > len(b) or b[e] != 0x79 or b[e + 2:e + 4] != b'\x00\x07':
                continue                            # not the routine's opening test: left alone
            if b[e + L9_TAIL:e + L9_TAIL + 4] != L9_TAIL_BYTES:
                continue
            out.append((bank, e, bytes(b[e:e + 2]), L9_SKIP))
    return out


def find(snap):
    """Every manual check this module can skip in the snapshot: [(kind, bank, offset, original, new)]."""
    if not snap.is128:
        return []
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
