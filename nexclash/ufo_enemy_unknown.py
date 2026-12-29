"""UFO: Enemy Unknown (1995, TR-DOS disk, 128K) - engine 'ufo_enemy_unknown'. Stage: the plain build (disk and saved games); no figures yet.

Facts and decisions: games/ufo_enemy_unknown.md; code: asm/ufo_enemy_unknown_hooks.asm; places: docs/sites.

The game stands whole in memory at its question "load from disk (Y/N)?"; from then on it reads 25 blocks of 16 KB from the disk (pictures of the
encyclopaedia, the ground of every battle, the end picture) and reads and writes one saved game. The build carries the sectors those blocks lie in
in Next pages and answers the loader's own sector reader from there; the saved game goes to the card (sdsave.EngineTape).
"""
import hashlib
import json
import os

from . import hwaddr, sdsave, sitetable, tailplace, z80tonex as zt

GAME = 'ufo_enemy_unknown'
T = sitetable.load(GAME)


def S(n):
    return T.site('local.' + n)


PAGE = hwaddr.BANK_SIZE // 2
SECTOR = 256                                    # not-address: bytes of a sector
PG_DISK, FIRST = 50, 630                        # not-address: Next page and disk sector of the first byte kept (asm: the same)
KEPT = 1008                                     # not-address: sectors kept: blocks 2-26, up to a whole number of pages
TAIL = hwaddr.SCREEN                            # the start-up's tail: black on black at the start, wiped by both answers to the question
JP, CALL = 0xC3, 0xCD                           # not-address: instructions
RECORD = 0x700                                  # not-address: bytes of a saved game


def load_profile():
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '.json')) as f:
        return json.load(f)


def is_ufo_enemy_unknown(snap):
    return T.accepts(snap)


def blocks(bank0):
    """The loader's table -> {block: its first sector}, counted from the disk's start"""
    at = S('loader.table') & 0x3FFF             # not-address: in the bank
    t = bytes(bank0[at:at + 54])[::-1]          # not-address: 27 words, last byte first
    return {k: t[2 * k + 1] * 16 + t[2 * k] for k in range(2, 27)}               # not-address: blocks; sectors of a track


def disk(path):
    """The sectors the build keeps, from a .trd"""
    with open(path, 'rb') as f:
        d = f.read()
    part = d[FIRST * SECTOR:(FIRST + KEPT) * SECTOR]
    if hashlib.md5(part).hexdigest() != load_profile()['disk_part']:
        raise ValueError('%s is not a disk of the UFO release this build knows' % os.path.basename(path))
    return part


class Plain(tailplace.PlainAltrom):
    """The original game, its own drawing, screen and pace: only the disk is answered from memory and the saved game goes to the card."""
    name = 'UFO: Enemy Unknown, the original with its disk in memory and saved games on the card'
    tail_addr = TAIL

    def __init__(self, disk_path, tap='UFO.TAP', poke=None):
        tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)
        h = load_profile()['hooks']
        self.code = {k: bytes.fromhex(h[k]) for k in ('load', 'save', 'after')}
        self.code.update(poke or {})
        part = disk(disk_path)
        self.pages = {PG_DISK + i: part[i * PAGE:(i + 1) * PAGE].ljust(PAGE, b'\0') for i in range(-(-len(part) // PAGE))}
        blank = bytes(PAGE)
        for b in {p // 2 for p in self.pages}:
            self.extra_banks[b] = self.pages.get(2 * b, blank) + self.pages.get(2 * b + 1, blank)
        self.sites = self.game_sites()
        sdsave.add_to_engine(self, self.card(), tap)

    def game_sites(self):
        """-> [(address, original bytes, the build's)] in banks 5 and 2"""
        old = lambda n, k: T.expected('local.' + n)[:k]
        out = [(S('save.main'), old('save.main', len(self.code['save'])), self.code['save']),
               (S('save.prompt'), old('save.prompt', len(self.code['after'])), self.code['after']),
               (S('after'), old('after', 3), bytes((JP,)) + (S('save.prompt') + 2).to_bytes(2, 'little')),
               (S('load.home'), old('load.home', 3), bytes(3)),
               (S('load.prompt'), old('load.prompt', 3), bytes((JP,)) + S('load.main').to_bytes(2, 'little')),
               (S('disk2.prompt'), old('disk2.prompt', 3), bytes((CALL,)) + S('blank').to_bytes(2, 'little'))]
        return out

    def card(self):
        """The saved game's two entries (sdsave)"""
        n = len(self.code['save'])
        return [sdsave.EngineTape('save', S('save.main') + n, hwaddr.SCREEN, RECORD, T.expected('local.save.main')[n:]),
                sdsave.EngineTape('load', S('load.read'), hwaddr.SCREEN, RECORD, T.expected('local.load.read'), then=S('load.rest'))]

    def apply(self, snap):
        if not is_ufo_enemy_unknown(snap):
            raise ValueError('Not the supported UFO: Enemy Unknown start state')
        first = blocks(snap.banks[0])
        if min(first.values()) < FIRST or max(first.values()) + 64 > FIRST + KEPT:              # not-address: sectors of a block
            raise ValueError('the loader\'s table points outside the sectors kept')
        for a, old, new in self.sites:
            q = 5 if a < 0x8000 else 2          # not-address: the bank that stands there
            b = bytearray(snap.banks[q])
            o = a & 0x3FFF                      # not-address: in the bank
            if bytes(b[o:o + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            b[o:o + len(new)] = new
            snap.banks[q] = bytes(b)
        b, code = bytearray(snap.banks[0]), self.code['load'][::-1]             # the loader lies backwards in bank 0
        o = (S('loader.store') & 0x3FFF) + len(T.expected('local.loader.store')) - len(code)        # not-address: in the bank
        b[o:o + len(code)] = code
        snap.banks[0] = bytes(b)
