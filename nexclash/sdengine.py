"""A game with an engine of its own saves to the SD card: one call at the end of the engine's Patch.__init__.

    sdengine.install(self, 'GAME.TAP')                                   the game saves and loads through the ROM's tape routines
    sdengine.install(self, 'GAME.TAP', copies=True)                      ... or through its own copies of them
    sdengine.install(self, 'GAME.TAP', entries=[...], tape=False)        its tape code is its own: sdsave.EngineTape names each save and load

- ROM calls (0x04C2, 0x04C6, 0x0556, 0x0562, from anywhere, BASIC too) need no address: the engine's alternate ROM image gets sdsave's
  jumps in its low half, over the tape code they replace; the rest of the image stays the engine's. An engine without an alternate ROM
  gets Sinclair's as one. What is saved, under which name, and a load the card cannot answer: docs/SDSAVE.md, as in every SD build.
- The card's module (asm/sdengine.asm) hides the build's sprites while the card works and gives BC back as the tape routines do.
- `page`, `low_page`: the even pages of the module and of the ROM's low half, when the engine uses banks 45 or 13 itself. What an engine
  pages at run time without carrying it in extra_banks nobody can see here: it says so with these two.
- Refused (ValueError, with the reason): problems(), _fit().
Interrupts are off during a call, as during a tape's. The caller's slots 2 to 6 are the game's own, its CPU speed stays.
`proof(nex, patch, save, load, ...)` runs the game's own save and load routine in the finished build against the model that holds every card
call to what the hardware test proved: for an engine's unit tests. `python -m nexclash.sdengine`: selfcheck()."""
import functools
import json
import os
import re
import types

from . import sdsave, z80tonex as zt
from .sdsave import EngineTape                                      # noqa: F401  (an engine's import)

ROM_TAPE = (0x04C2, 0x0606)                                         # SA-BYTES to the end of LD-BYTES: what the jumps rely on
NAME = re.compile(r'[A-Z0-9_-]{1,8}\.TAP')
SLOT7 = b'\xED\x91\x57'                                             # NEXTREG 0x57,n


def profile():
    with open(os.path.join(sdsave.ROOT, 'docs', 'profiles', 'sdengine.json')) as f:
        return json.load(f)['hooks']


def _once(data, old, new, what):
    if data.count(old) != 1:
        raise ValueError('the card\'s module changed: %s is there %d times (assemble asm/sdengine.asm again)' % (what, data.count(old)))
    return data.replace(old, new)


def _moved(code, page):
    """The module's code with its own page at slot 7 changed"""
    return code.replace(SLOT7 + bytes((sdsave.MP,)), SLOT7 + bytes((page,)))


def module_page(name, p7ffd=0x30, page=sdsave.MP):
    """The module's bank: sdsave's page with asm/sdengine.asm's doorway in its four jumps"""
    h = profile()
    y, code = {k: int(v, 16) for k, v in h['syms'].items()}, bytes.fromhex(h['code'])
    out = sdsave.module_page(name, p7ffd, space=True)
    jump = lambda op, to: bytes((op,)) + zt.w16(y[to])                 # noqa: E731
    for op, old, new in ((0xC3, 'sd_sa', 'se_sa'), (0xC3, 'sd_ld', 'se_ld'), (0xCA, 'sp_sa', 'se_sab'), (0xC3, 'sp_ld', 'se_ldb')):
        out = _once(out, jump(op, old), jump(op, new), 'the jump to ' + old)
    a = y['se_start'] - 0xE000
    if any(out[a:a + len(code)]) or y['se_end'] - y['se_start'] != len(code) or y['se_end'] > y['V_SP']:
        raise ValueError('asm/sdengine.asm does not fit the module page: assemble it again (tools/asm2profile.py sdengine)')
    return _moved(out[:a] + code + out[a + len(code):], page)


def low_image(low=None, tape=True, page=sdsave.MP):
    """The alternate ROM's low half with the tape jumps: an engine's own `low` (none: Sinclair's), whose tape code must be the ROM's"""
    ours = _moved(sdsave.engine_low_image(tape), page)
    if low is None:
        return ours
    a, b = ROM_TAPE
    if bytes(low[a:b]) == ours[a:b]:
        return bytes(low)
    if bytes(low[a:b]) != zt.rom48()[a:b]:
        raise ValueError('SD save: the engine\'s alternate ROM changes the tape code at 0x%04X-0x%04X itself' % (a, b - 1))
    return bytes(low[:a]) + ours[a:b] + bytes(low[b:])


def problems(patch, name, entries, page, low_page):
    """Why this patch cannot have it, before anything is changed -> [text]"""
    get = lambda k: getattr(patch, k, None)                            # noqa: E731
    out = [] if NAME.fullmatch(name) else ['%r is not an 8.3 name in capitals ending in .TAP (sdsave.tape_name makes one)' % name]
    if get('sd'):
        out.append('already added')
    if (get('altrom') is None) != (get('slot1') is None):
        out.append('the engine holds a page of its own in slot 1 without an alternate ROM: the ROM\'s tape code is not in its hands')
    if get('stub_extra') and get('setup_call') is None:
        out.append('stub_extra without a setup_call')
    if getattr(get('start_pictures'), 'printer', False):
        out.append('the start-up puts the game\'s printer buffer back before its pictures: the system\'s bytes there are gone')
    for what, p in (('page', page), ('low_page', low_page)):
        if p & 1 or not 16 <= p <= 94:                                # not-address: Next pages past the 128K's own, 768K in all
            out.append('%s %r is not an even page from 16 to 94' % (what, p))
    if page == low_page:
        out.append('page and low_page are the same')
    return out + (sdsave.engine_problems(entries, get('sites') or ()) if entries else [])


def install(patch, name, entries=(), tape=True, page=sdsave.MP, low_page=sdsave.ALT_LO_PAGE, copies=False):
    """Into a z80tonex.convert patch, in place. copies: the game's own copies of the ROM's routines in the start state jump to the ROM's entries
    (sdsave.patch_copies; not where the engine has a site; refused when nobody can say that a load through it loads: sdsave.loader_carry). tape=False: a load the card cannot answer comes back with carry clear (no tape can hold it:
    a disk game, a tape format of the game's own). -> patch"""
    bad = problems(patch, name, entries, page, low_page)
    if bad:
        raise ValueError('SD save: ' + '; '.join(bad))
    sd = types.SimpleNamespace(name=name, entries=list(entries), tape=tape, page=page, low_page=low_page, copies=copies, rom={}, ours={})
    if getattr(patch, 'altrom', None) is None:                       # no alternate ROM: Sinclair's, whole
        patch.slot1, patch.altrom = (sdsave.ALT_HI_PAGE, sdsave.REGBLOCK), (0x2000, 0x4000)
        patch.page = zt.rom48()[0x2000:]
        sd.rom[sdsave.ALT_HI_PAGE // 2] = patch.page + bytes(0x2000)
        if getattr(patch, 'tail_addr', None) is None:
            patch.tail_in_rom = sdsave.TAIL_ROM
    sd.own_low = getattr(patch, 'altrom_low', None)
    old, call = bytes(getattr(patch, 'stub_extra', b'') or b''), getattr(patch, 'setup_call', None)
    setup = _once(sdsave.setup_code(), zt.nextreg(0x55, sdsave.MP), zt.nextreg(0x55, page), 'the start-up copy\'s page')
    patch.stub_extra = old + setup[:-1] + (b'\xC9' if call is None else b'\xC3' + zt.w16(call))
    patch.setup_call = sdsave.SETUP_ORG + len(old)
    patch.sd = sd
    _fit(patch, 0x30, False)
    patch.__class__ = _with_sd(type(patch))
    return patch


def _fit(patch, p7ffd, whole):
    """The engine's banks and its ROM's low half as they are now, with the module's. whole: apply() is done, nothing may be missing"""
    sd = patch.sd
    banks = {b: v for b, v in (getattr(patch, 'extra_banks', None) or {}).items() if sd.ours.get(b) is not v}
    sd.ours = {**sd.rom, sd.page // 2: module_page(sd.name, p7ffd, sd.page)}
    low = getattr(patch, 'altrom_low', None)
    if low is None or (sd.own_low is None and low[0] == sd.low_page):
        at, img = sd.low_page, low_image(None, sd.tape, sd.page)
        sd.ours[at // 2] = img + bytes(0x2000)
    else:
        at, img = low[0], low_image(low[1], sd.tape, sd.page)
        bank, off = bytes(banks.get(at // 2, b'')), at % 2 * 0x2000
        if bank or whole:                                             # an engine may make its banks in apply()
            if bank[off:off + 0x2000] not in (bytes(low[1]), img):
                raise ValueError('SD save: page %d does not hold the low half of the engine\'s alternate ROM' % at)
            banks[at // 2] = bank[:off] + img + bank[off + 0x2000:]
    eiret = int(profile()['syms']['SP_EIRET'], 16)
    if img[eiret:eiret + 2] != sdsave.EI_RET:
        raise ValueError('SD save: the engine\'s alternate ROM has no EI, RET at 0x%04X, where a card call comes back' % eiret)
    patch.altrom_low = (at, img)
    for b in sd.ours:
        if b in banks:
            raise ValueError('SD save: bank %d is the engine\'s own (choose another page or low_page)' % b)
    patch.extra_banks = {**banks, **sd.ours}


def _sites(patch, port7ffd):
    """The engine's sites in every form engines keep them: (address, new), (address, old or None, new, ...), (bank, address, old, new),
    (address, 'jp' or 'call', target); one in a bank out of sight stands nowhere. -> [(address, old or None, new)]"""
    out, where = [], {5: 0x4000, 2: 0x8000, port7ffd & 7: 0xC000}
    for s in getattr(patch, 'sites', None) or ():
        a, rest = s[0], list(s[1:])
        if rest and isinstance(rest[0], int):
            bank, a = a, rest.pop(0)
            if where.get(bank) != a & 0xC000:
                continue
        if rest and rest[0] in ('jp', 'call'):
            rest = [(b'\xC3' if rest[0] == 'jp' else b'\xCD') + zt.w16(rest[1])]
        if not rest or not all(isinstance(b, (bytes, bytearray)) for b in (rest[:1] if len(rest) == 1 else rest[1:2])):
            raise ValueError('SD save: a site of the engine\'s in a form not known here: %r' % (s,))
        out.append((a, None, rest[0]) if len(rest) == 1 else (a, rest[0], rest[1]))
    return out


@functools.lru_cache(None)
def _with_sd(cls):
    """The engine's Patch class with the module's banks and entries put in after its own apply(). A class, not a function on the object: a copy
    of the patch works on itself, and a worker process gets it whole"""
    def apply(self, snap):
        p7ffd = getattr(snap, 'port7ffd', 0x10) if snap.is128 else 0x30
        if snap.is128 and (getattr(snap, 'port1ffd', 0) & 1 or not p7ffd & 0x10):
            raise ValueError('SD save: a 128K snapshot needs ROM 1 (48K BASIC) paged')
        self.altrom_low = self.sd.own_low
        cls.apply(self, snap)
        _fit(self, p7ffd, True)
        recipe = getattr(self, 'start_pictures', None)
        if recipe is not None and recipe.bank is None:                # the picture maker stays behind the engine's banks, not behind the module's
            recipe.bank = max([*snap.banks, *(b for b in self.extra_banks if b not in self.sd.ours)]) + 1
        if snap.is128 and self.sd.rom:
            self.altrom0 = (0x2000, 0x2000)
        if self.sd.copies:
            sites = [(a, a + len(new)) for a, _old, new in _sites(self, p7ffd)]
            unsure = dict(sdsave.copies_unsure(sdsave._ram(snap)))     # noqa: SLF001
            for at, kind in sdsave.patch_copies(snap):
                if any(a < at + 8 and at < b for a, b in sites):      # not-address: the longest jump over a copy, about
                    raise ValueError('SD save: the copy of a tape routine at 0x%04X lies under a site of the engine\'s' % at)
                if kind == 'LD' and at in unsure:
                    raise ValueError('SD save: %s: read the routine and enter the ROM from a site of the engine\'s right before it' % sdsave.unsure_text(at, unsure[at]))
        if self.sd.entries:
            _own_bytes(snap, self.sd.entries)
            sdsave.write_entries(snap, self.sd.entries)
    return type(cls.__name__, (cls,), {'__module__': cls.__module__, 'apply': apply,
                                       '__reduce_ex__': lambda self, _protocol: (_again, (cls, self.__dict__))})


def _again(cls, state):
    p = object.__new__(_with_sd(cls))
    p.__dict__.update(state)
    return p


def _own_bytes(snap, entries):
    """A finished build's banks (an engine reading its own .nex, to paint it): the game's bytes back under the entries"""
    where = {0x4000: 5, 0x8000: 2, 0xC000: getattr(snap, 'port7ffd', 0) & 7 if snap.is128 else 0}
    at = lambda a: (where[a & 0xC000], a & 0x3FFF)                    # noqa: E731
    if not all(bytes(snap.banks[b][o:o + len(e.code())]) == e.code() for e in entries for b, o in [at(e.site)]):
        return
    for e in entries:
        b, o = at(e.site)
        snap.banks[b] = snap.banks[b][:o] + e.orig + snap.banks[b][o + len(e.orig):]


# ---- a game that saves and an engine that says nothing about it ----------------------------------------------------------------------
OPEN = 'docs/audit_open.json "sd"'
LINE = re.compile(r'^- SD save: not added: (.{20,})$', re.M)          # games/<game>.md: why the saves stay as they are


def own_savers(ram):
    """Tape savers of a game's own by their shape: OUT (0xFE),A between two waiting loops, a byte from memory shifted out bit by bit, a counted
    length, and no look at the tape. -> [address of the OUT]"""
    out, count, fetch = [], re.compile(rb'\x7B\xB2|\x7A\xB3'), re.compile(rb'[\x46\x4E\x56\x5E\x66\x6E\x7E]')
    shift = re.compile(rb'\xCB[\x10-\x17\x20-\x27]')                  # RL r, SLA r
    a = ram.find(b'\xD3\xFE', 0x4000)
    while a >= 0:
        near, before = ram[max(0x4000, a - 40):a + 40], ram[max(0x4000, a - 40):a + 20]
        if near.count(b'\x10\xFE') >= 2 and b'\x1B' in near and b'\xDB\xFE' not in before and all(x.search(near) for x in (shift, fetch, count)) \
                and not (out and a - out[-1] < 64):
            out.append(a)
        a = ram.find(b'\xD3\xFE', a + 1)
    return out


def saves(z80):
    """How a start state's game can save to tape: [(how, address, what)], how = 'rom' (calls the ROM's routine), 'copy' (its own copy of it),
    'own' (tape code of its own). Read from the bytes: a routine nothing
    calls any more is in it too, and the bytes of such a call can lie in data by chance"""
    snap = zt.load_snapshot(z80)
    ram = sdsave._ram(snap)                                           # noqa: SLF001

    def calls(mem, base, lo, strict):
        """A CALL of SA-BYTES; a JP, and either in a bank out of sight, only with its registers or its return address set just before it"""
        return [('rom', base + i, '%s %02X%02X' % ('CALL' if mem[i] == 0xCD else 'JP', mem[i + 2], mem[i + 1])) for i in range(lo, len(mem) - 2)
                if mem[i:i + 3] in sdsave.ROM_SAVE_CALLS and (not strict and mem[i] == 0xCD or mem[i - 1:i] == b'\xE5' or
                                                              b'\xDD\x21' in mem[max(lo, i - 24):i] or b'\xDD\x2A' in mem[max(lo, i - 24):i])]
    out = calls(ram, 0, 0x4000, False)
    copies = sdsave.copy_sites(ram)[0]
    out += [('copy', a, 'a copy of SA-BYTES') for a in copies]
    out += [('own', a, 'OUT (FE),A of its own saver') for a in own_savers(ram) if not any(abs(a - c) < 0x100 for c in copies)]
    for b in sorted(snap.banks) if snap.is128 else ():               # banks the start state does not show: ROM calls only
        if b < 8 and b not in (5, 2, snap.port7ffd & 7):
            out += [(h, a, w + ', bank %d' % b) for h, a, w in calls(bytes(snap.banks[b]), 0xC000, 0, True)]
    return out


def answered(source, notes):
    """'card' (the engine calls the module), the written reason, or None"""
    if re.search(r'\b(sdengine|diskcard)\.install\(|\badd_to_engine\(|\bSdPatch\(', source):
        return 'card'
    if re.search(r'^- (SD save: works |New feature: .*\bsaved?\b.*\bSD card)', notes, re.M):     # card code of the engine's own (Elite, Inferno)
        return 'card'
    m = LINE.search(notes)
    return m.group(1) if m else None


def owed(engine, z80, source, notes, known=()):
    """selftest --game: an engine whose game has a save routine in reach puts it on the card or says why not. -> (failure or None, a line or None)"""
    how = answered(source, notes)
    if how == 'card':
        return None, None
    found = saves(z80)
    if not found or how:
        return None, 'SD save: not added: %s' % how if found else None
    text = '%s at 0x%04X (%s)' % (found[0][2], found[0][1], {'rom': 'a ROM call', 'copy': 'its own copy of the ROM\'s', 'own': 'tape code of its own'}[found[0][0]])
    if engine in known:
        return None, 'SD save: still open, the game saves to tape: %s' % text
    return ('the game can save to tape, %s, and nexclash/%s.py does not send it to the card: sdengine.install (docs/SDSAVE.md), or the line '
            '"- SD save: not added: <why>" in its notes' % (text, engine)), None


def update_problem(rec, root=sdsave.ROOT, engines=None):
    """A new version of a game released before the rule: its place on the list ends there. -> why the version is refused, or None"""
    def text(*p):
        p = os.path.join(root, *p)
        return open(p, encoding='utf-8', errors='replace').read() if os.path.isfile(p) else ''
    engine = rec.get('engine')
    if engines is None:
        engines = json.loads(text('docs', 'audit_open.json') or '{}').get('sd', ())
    if engine not in engines:
        return None
    source = ''.join(text('nexclash', m + '.py') for m in sorted({engine, *(rec.get('own_modules') or [])}))
    if answered(source, text('games', rec.get('doc') or '-')):
        return None
    return ('the game still saves to tape (%s), and a new version may not: sdengine.install (docs/SDSAVE.md), or the line "- SD save: not added: <why>" in its '
            'notes; then take %s off the list' % (OPEN, engine))


def open_problems(now, base, source, notes=lambda e: ''):
    """docs/audit_open.json "sd": the engines released before this rule, shrink-only. source(engine) -> its text or None. -> failures"""
    was = (base or {}).get('sd')
    bad = ['%s: %s was added since the merge base (shrink-only)!' % (OPEN, e) for e in now if was is not None and e not in was]
    return bad + ['%s: %s needs its place no more: take it out!' % (OPEN, e) for e in now if source(e) is not None and answered(source(e), notes(e))]


# ---- the proof in a finished build -----------------------------------------------------------------------------------------------
class Card(sdsave.Machine):
    """sdsave's machine (every card call held against what the hardware test proved) in the middle of a build of an engine's: its alternate ROM,
    its set-up, its sprites. `blocks`: what each save handed over, as (flag, [(page, offset) of each byte])"""
    SPRITES = 0x0B                                                   # not-address: NextReg 0x15 as an engine may have it, bit 0 = sprites shown

    def __init__(self, nex, patch, files=None, p7ffd=None, **k):
        from . import nextboot
        self.blocks, self.slot1 = [], None
        super().__init__(nex, files, p7ffd=p7ffd, alt=bytes(nextboot.alt_image(patch)), setup=patch.setup_call, **k)
        if getattr(patch, 'ram_slot1_after_alt', False):
            self.mmu[1] = self.nr[0x51] = patch.slot1[0]
            self.game = (list(self.mmu),) + self.game[1:]
        self.nr[0x15], self.nr[0x07], self.module, self.own = self.SPRITES, 3, patch.sd.page, patch.sd.name

    def esx(self, R, sim):
        if self.nr[0x15] != self.SPRITES & 0xFE:
            self.bad.append(('sprites shown during a card call', hex(self.nr[0x15])))
        n = len(self.calls)
        super().esx(R, sim)
        new = self.calls[n:]
        if new and new[0] == ('open', self.own, 0x0A):                # the module's V_IX, V_DE, V_HL: a block goes to the game's own file
            v = self.page(self.module)[0x1202:0x1208]                # not-address: V_IX in the module's page
            ix, de, slot7, flag = v[0] | v[1] << 8, v[2] | v[3] << 8, v[4], v[5]
            pages = self.game[0][:7] + [slot7]
            pages[6] = slot7 - 1
            self.blocks.append((flag, [(pages[a >> 13], a & 0x1FFF) for a in ((ix + i) & 0xFFFF for i in range(de))]))

    def call(self, entry, regs, **k):
        how, R, bad = super().call(entry, regs, **k)
        if (self.nr[0x15], self.nr[0x07]) != (self.SPRITES, 3):
            bad.append(('sprites or CPU speed not as they were', hex(self.nr[0x15]), self.nr[0x07]))
        return how, R, bad


def _kept(nextboot, nex, snap, patch):
    """After a boot the module holds the printer buffer as the system's loader leaves it: no later, else a card call meets the game's bytes there"""
    st = nextboot.boot(nex, nextboot.own_start(nex, snap.pc), nexload=True, after=nextboot._tail_addr(nex))
    at = sdsave.OSCOPY_OFF
    have = bytes(st['pages'].get(patch.sd.page, bytes(0x2000))[at:at + 256])
    return [] if have == bytes(nextboot.NEXLOAD_PRINTER) else [('the start-up copy of the system\'s 0x5B00 is not the system\'s', have[:8].hex())]


def _ours_in(m, patch, snap):
    """The build's own bytes in what was saved: such a save is good for this build only, and brings its old code into the next one.
    A site without its old bytes (None): the start state's"""
    data, i, out, game = m.files.get(patch.sd.name, b''), 0, [], sdsave._ram(snap)     # noqa: SLF001
    for _flag, places in m.blocks:
        n, at = data[i] | data[i + 1] << 8, {p: k for k, p in enumerate(places)}
        body, i = data[i + 3:i + 1 + n], i + 2 + n
        for a, old, new in _sites(patch, getattr(snap, 'port7ffd', 0) if snap.is128 else 0):
            ks = [(at.get((m.game[0][(a + j) >> 13], (a + j) & 0x1FFF)), v) for j, v in enumerate(new)]
            if bytes(game[a:a + len(new)] if old is None else old) != bytes(new) and all(k is not None and body[k] == v for k, v in ks):
                out.append(('the block holds the build\'s code at 0x%04X: put the game\'s bytes back for the save (docs/SDSAVE.md)' % a,))
    return out


def proof(nex, z80, patch, save, load, sp=None, regs=None, ims=(1, 2), poke=None, space=10):
    """The game's own save and load routines (addresses; they end in RET to their caller) in the finished build: the start-up kept the system's
    memory for the card; saved, every saved byte changed, loaded: the whole memory as it was, but for the stack below `sp` (none: the start
    state's; under 0xC000 if a routine pages) and the game's own tape code under the entries. Then a load with no save on the card: as docs/SDSAVE.md says. poke: {address: value} before
    the save, and before that last load on its fresh machine (a key typed at the prompt). space: frames SPACE stays down after the last
    card call (float('inf'): it is never let go, None: not down). -> ([failures], {file: bytes}, [(flag, length)])"""
    from . import nextboot
    snap = zt.load_snapshot(z80)
    sp, p7ffd = snap.sp if sp is None else sp, snap.port7ffd if snap.is128 else None
    bad, out, blocks = _kept(nextboot, nex, snap, patch), {}, []
    for im in ims:
        m = Card(nex, patch, {}, p7ffd, im=im, game_area=False)
        m.space = space
        ram = lambda: {p: bytes(m.page(p)) for p in set(m.game[0][2:]) | (set(range(16)) if p7ffd is not None else set())}    # noqa: E731
        for a, v in (poke or {}).items():
            m.poke(a, v)
        before = ram()
        how, R, b = m.call(save, dict(regs or {}), sp=sp)
        bad += [('save', im) + tuple(x) for x in b] + ([] if how == 'ret' else [('save', im, how)])
        if not m.blocks:
            bad.append(('save', im, 'nothing went to the card'))
        for _flag, places in m.blocks:
            for p, o in places:
                m.page(p)[o] ^= 0x5A
        bad += [('save', im) + x for x in _ours_in(m, patch, snap)]
        out, blocks, first = dict(m.files), [(f, len(x)) for f, x in m.blocks], dict(m.files)
        twice = sorted(x for x in set(blocks) if blocks.count(x) > 1)
        how, R, b = m.call(load, dict(regs or {}), sp=sp)
        bad += [('load', im) + tuple(x) for x in b] + ([] if how == 'ret' else [('load', im, how)])
        if m.files != first:
            bad.append(('load', im, 'the card was written to'))
        aside = [range(sp - 64, sp)] + [range(e.site, e.site + len(e.orig)) for e in patch.sd.entries]
        now, low = ram(), {(m.game[0][a >> 13], a & 0x1FFF) for r in aside for a in r}
        lost = [(p, hex(o)) for p in before for o in range(0x2000) if before[p][o] != now[p][o] and (p, o) not in low]
        if lost:
            bad.append(('after the load', im, '%d bytes are not as they were saved' % len(lost), lost[:4]) + (
                ('blocks of one flag and length in one save, without a header: a load gets the newest for each', twice) if twice else ()))
        m = Card(nex, patch, {}, p7ffd, im=im, game_area=False)
        m.space = space
        for a, v in (poke or {}).items():
            m.poke(a, v)
        how, R, b = m.call(load, dict(regs or {}), sp=sp)
        want = 'tape' if patch.sd.tape else 'ret'
        if how != want or b or m.files:
            bad.append(('a load with nothing saved', im, how, b[:2]))
    return bad, out, blocks


# ---- the check -------------------------------------------------------------------------------------------------------------------
SAVE, LOAD, DATA, KEY = 0x8100, 0x8180, 0x9000, 0x8230                           # not-address: the made-up game's routines and its memory


def _game(path, p7ffd=None, twice=False, copies=False, asks=False):
    """A start state made here (asks: its load wants a key at 0x8230 first): a save and a load of a named header and two blocks through the ROM, the second one in the paged bank when 128K"""
    (sdsave._test_snapshot(path) if p7ffd is None else sdsave._test_snapshot128(path, p7ffd))                            # noqa: SLF001
    blocks = [(0, 0x8200, 17), (255, DATA, 700), (255, 0xD000 if p7ffd is not None else 0x9800, 700 if twice else 300)]   # not-address: lengths
    blocks = blocks[twice:]
    say = lambda to, scf: b''.join(b'\xDD\x21' + zt.w16(a) + b'\x11' + zt.w16(n) + bytes((0x3E, f)) + (b'\x37' if scf else b'') +       # noqa: E731
                                   b'\xCD' + zt.w16(to) for f, a, n in blocks) + b'\xC9'
    put = {SAVE: say(0x04C2, False), LOAD: say(0x0556, True), 0x8200: b'\x03MY GAME   ' + bytes(6)}
    if copies:                                                        # its own copies of both routines, as far as sdsave knows one by
        put = {SAVE: say(0x8300, False), LOAD: say(0x8340, copies is True), 0x8200: put[0x8200],
               0x8360: bytes.fromhex('DBFE1FE620F6024FBFC0CD0084C9' + {True: sdsave.LD_BYTE, 'no verify': sdsave.LD_BYTE_NC}.get(copies, '')),
               0x8300: bytes.fromhex('21801FCB7F280321980C0813DD2BF3C9'), 0x8340: bytes.fromhex('140815F33E0FD3FECD6083C9')}
    if asks:                                                          # LD A,(KEY) / CP 'L' / RET NZ: with no key it loads nothing
        put[0x8130], put[LOAD] = put[LOAD], b'\x3A' + zt.w16(KEY) + b'\xFE\x4C\xC0\xC3\x30\x81'     # not-address: the made-up game's
    snap = zt.load_snapshot(path)
    for a, d in put.items():
        b = bytearray(snap.banks[2])
        b[a - 0x8000:a - 0x8000 + len(d)] = d
        snap.banks[2] = bytes(b)
    return snap


class _Engine:
    """An engine made here. kind: 'own' an alternate ROM image of its own, both halves, its banks made in apply() (as a 128K game's); 'high'
    only the upper half; 'none' no alternate ROM; 'ram' a RAM page in slot 1 behind the alternate ROM"""
    uses_printer_buffer, keep_printer_buffer, hook_page_data, tail_addr = False, True, b'', None

    def __init__(self, snap, kind):
        self.name, self.snap, self.kind, self.sites = 'made-up engine', snap, kind, []
        self.stub_extra, self.setup_call = b'\x3E\x5A\x32\x00\xD8\xC9', sdsave.SETUP_ORG
        rom = zt.rom48()
        self.extra_banks = {}
        if kind != 'none':
            self.page = rom[0x2000:0x3C00] + b'\xC9' + rom[0x3C01:]
            self.slot1, self.altrom = (24, sdsave.REGBLOCK), (0x3C00, 0x3D00)
            self.extra_banks = {12: self.page + bytes(0x2000)}
        if kind == 'own':
            self.altrom, self.altrom_low, self.extra_banks = (0x2000, 0x4000), (25, b'\xF3' + rom[1:0x1000] + b'\x77' + rom[0x1001:0x2000]), {}
        if kind == 'ram':
            self.ram_slot1_after_alt = True
        if kind == 'site out of the way':                          # (address, new), as some engines keep them: between two routines of the game
            self.sites = [(0x8280, b'\xC9')]                         # not-address: nothing stands there
        if kind == 'site on a copy':
            self.sites = [(0x8362, b'\xC9')]                         # not-address: in the made-up copy of LD-BYTES
        if kind in ('site', 'site, old bytes not given', 'site of two', 'site with its bank'):                                       # a hook in the middle of what the game saves
            at = 0x1010                                              # not-address: DATA + 16 in bank 2
            self.sites = [(DATA + 16, bytes(snap.banks[2][at:at + 3]) if kind in ('site', 'site with its bank') else None, b'\xC3\x00\x3C')]
            if kind == 'site of two':
                self.sites = [(DATA + 16, b'\xC3\x00\x3C')]
            if kind == 'site with its bank':
                self.sites = [(2, *self.sites[0]), (7, *self.sites[0])]                     # bank 7 is out of sight
            snap.banks[2] = bytes(snap.banks[2][:at]) + b'\xC3\x00\x3C' + bytes(snap.banks[2][at + 3:])

    def apply(self, snap):
        for b, d in self.snap.banks.items():
            snap.banks[b] = bytes(d)
        if self.kind == 'own':
            self.extra_banks = {12: self.page + self.altrom_low[1], 30: b'\x11' * 100}


def selfcheck():
    """Made-up games and engines (no game's bytes), 48K and 128K, IM 1 and 2: every kind of engine proved by proof(), the module at another page, a
    copied and a pickled patch, a second apply(); BC as the tape routines leave it; what is refused. Planted: sprites left on, sprites left off, BC as
    the module has it, the start-up's copy left out, a hook inside a saved block, two blocks a load cannot tell apart (no header), a load of what nobody saved. -> failures"""
    import copy
    import pickle
    import tempfile
    from . import nextboot
    bad = []

    def ck(ok, *what):
        if not ok:
            bad.append('sdengine: ' + ' '.join(str(w) for w in what))

    def refused(what, word, f):
        try:
            f()
            bad.append('sdengine: %s was not refused' % what)
        except ValueError as e:
            ck(word in str(e), what, 'refused for another reason:', e)
    with tempfile.TemporaryDirectory() as tmp:
        z = lambda n: os.path.join(tmp, n)                             # noqa: E731

        def made(kind, p7ffd=None, twice=False, spoil=None, asks=False, **k):      # noqa: E306
            path, nex = z('g%s.z80' % p7ffd), z('g.nex')
            p = install(_Engine(_game(path, p7ffd, twice, k.get('copies'), asks), kind), 'MYSAVES.TAP', **{**k, 'copies': bool(k.get('copies'))})
            if spoil:
                spoil(p)
            zt.convert(path, nex, 0x7000, quiet=True, patch=p)        # not-address: where the made-up game has room for the tail
            return nex, path, p
        for kind, p7ffd, k in (('high', None, {}), ('own', None, {}), ('own', 0x13, {}), ('none', None, {}), ('none', 0x11, {}), ('ram', None, {}),
                               ('high', None, dict(page=66, low_page=68)), ('own', 0x10, dict(page=88, tape=False)), ('high', None, dict(copies=True)),
                               ('high', None, dict(copies='no verify')), ('site out of the way', None, dict(copies=True))):
            nex, path, p = made(kind, p7ffd, **k)
            why, files, blocks = proof(nex, path, p, SAVE, LOAD, sp=0xBE00)
            ck(not why, kind, p7ffd, k, why[:3])
            ck(blocks == [(0, 17), (255, 700), (255, 300)] and set(files) == {'MYSAVES.TAP', 'MY_GAME.TAP'}, kind, 'blocks and files', blocks, sorted(files))
            _, t0, tn = nextboot.tail_of(nex)
            why = nextboot.check(nex, path, patch=p, nexload=True, tail=(t0, t0 + tn))
            ck(not why, kind, p7ffd, 'boot', why[:3])
            if kind == 'own':
                img = nextboot.alt_image(p)
                ck(img[0] == 0xF3 and img[0x1000] == 0x77 and img[0x3C00] == 0xC9 and p.extra_banks[30] == b'\x11' * 100, 'the engine\'s own bytes stay')
                for q in (copy.deepcopy(p), pickle.loads(pickle.dumps(p))):
                    q.apply(zt.load_snapshot(path))
                    ck(q.extra_banks == p.extra_banks and q.altrom_low == p.altrom_low, 'a copy of the patch, applied again')
        nex, path, p = made('high')
        m = Card(nex, p, {})
        for at, bc in ((SAVE, 0x000E), (LOAD, 0xB001)):
            _, R, _ = m.call(at, {}, sp=0xBE00)
            ck(R[2] << 8 | R[3] == bc, 'BC after the call', hex(R[2] << 8 | R[3]))
        plain, y = module_page, {k: int(v, 16) for k, v in profile()['syms'].items()}

        def planted(what, word, old, new):
            """The module with one instruction changed"""
            def spoil(p):
                bank = p.sd.ours[45]
                at = bank.index(old, y['sp_sa'] - 0xE000)
                spoiled = bank[:at] + new + bank[at + len(old):]
                globals()['module_page'] = lambda *a, **k: spoiled
            try:
                nex, path, p = made('high', spoil=spoil)
            finally:
                globals()['module_page'] = plain
            why = proof(nex, path, p, SAVE, LOAD, sp=0xBE00)[0]
            if word:
                ck(any(word in str(x) for x in why), 'planted and not caught:', what, why[:2])
            return nex, p
        planted('sprites stay on', 'sprites shown', b'\xE6\xFE', b'\xE6\xFF')
        planted('sprites stay off', 'not as they were', b'\xED\x92\x15\xC3', b'\xED\x92\x7F\xC3')
        nex, p = planted('BC as the module has it', None, b'\x01\x0E\x00\xE1', b'\x01\xFD\x7F\xE1')
        ck(Card(nex, p, {}).call(SAVE, {}, sp=0xBE00)[1][3] != 0x0E, 'planted and not caught: BC')

        def no_copy(p):
            p.stub_extra = p.stub_extra.replace(b'\xED\xB0', b'\0\0')
        nex, path, p = made('high', spoil=no_copy)
        ck(any('start-up copy' in str(x) for x in proof(nex, path, p, SAVE, LOAD, sp=0xBE00)[0]), 'planted and not caught: no start-up copy')
        for kind in ('site', 'site, old bytes not given', 'site of two', 'site with its bank'):
            nex, path, p = made(kind)
            ck(any('build\'s code at 0x9010' in str(x) for x in proof(nex, path, p, SAVE, LOAD, sp=0xBE00)[0]), 'planted and not caught: a hook in a saved block', kind)
        for space in (10, float('inf')):                               # SPACE still down when the card has answered
            for kind, p7ffd, k in (('high', None, {}), ('own', 0x13, {}), ('high', None, dict(copies=True))):
                nex, path, p = made(kind, p7ffd, **k)
                why = proof(nex, path, p, SAVE, LOAD, sp=0xBE00, space=space)[0]
                ck(not why, kind, p7ffd, k, 'SPACE', space, why[:3])
        nex, path, p = made('high', asks=True)
        why = proof(nex, path, p, SAVE, LOAD, sp=0xBE00, poke={KEY: 0x4C})[0]
        ck(not why, 'a load behind a typed key:', why[:3])
        ck(proof(nex, path, p, SAVE, LOAD, sp=0xBE00)[0], 'planted and not caught: a load whose key nobody types')
        refused('a copy of LD-BYTES nobody can read', 'the LD-BYTES copy at 0x8360', lambda: made('high', copies='unknown'))
        refused('a copy under a site of two', 'lies under a site', lambda: made('site on a copy', copies=True))
        ck(_sites(types.SimpleNamespace(sites=[(DATA, 'jp', LOAD)]), 0) == [(DATA, None, b'\xC3' + zt.w16(LOAD))], 'a site as a jump\'s target')
        refused('a site of another form', 'form not known', lambda: _sites(types.SimpleNamespace(sites=[(DATA, 'x', 'y')]), 0))
        nex, path, p = made('high', twice=True)
        why = proof(nex, path, p, SAVE, LOAD, sp=0xBE00)[0]
        ck(any('newest' in str(x) for x in why) and any('after the load' in str(x) for x in why), 'planted and not caught: two blocks alike', why[:2])
        nex, path, p = made('high')
        ck(any('nothing went' in str(x) for x in proof(nex, path, p, 0x8250, LOAD, sp=0xBE00)[0]), 'planted and not caught: a save that saves nothing')

        eng = lambda kind='high', **k: _set(_Engine(_game(z('r.z80')), kind), **k)                                       # noqa: E731
        for what, word, f in (
                ('a long name', '8.3', lambda: install(eng(), 'MYLONGSAVES.TAP')),
                ('a second call', 'already', lambda: install(install(eng(), 'A.TAP'), 'A.TAP')),
                ('a page in slot 1 without an alternate ROM', 'slot 1', lambda: install(eng(altrom=None), 'A.TAP')),
                ('a set-up nobody calls', 'setup_call', lambda: install(eng(setup_call=None), 'A.TAP')),
                ('an odd page', 'even', lambda: install(eng(), 'A.TAP', page=91)),
                ('a bank of the engine\'s', 'bank 45', lambda: install(eng(extra_banks={45: b'x'}), 'A.TAP')),
                ('tape code the engine changed', 'tape code', lambda: install(eng('own', altrom_low=(25, bytes(0x2000))), 'A.TAP')),
                ('a low half that is not in its bank', 'does not hold', lambda: install(eng('own', extra_banks={12: bytes(0x4000)}), 'A.TAP')),
                ('ROM 0 at the start', 'ROM 1', lambda: install(eng('own'), 'A.TAP').apply(types.SimpleNamespace(is128=True, port7ffd=0, port1ffd=0)))):
            refused(what, word, f)
        path = z('g.z80')
        snap = _game(path)
        real, zt.load_snapshot = zt.load_snapshot, lambda _p: snap
        try:
            found = saves(path)
            for what, src, notes, known, want in (
                    ('a new engine that says nothing', 'class Patch: pass', '', (), (True, False)), ('one that installs', 'sdengine.install(self, X)', '', (), (False, False)),
                    ('one with a reason', '', '- SD save: not added: the routine is never called in this version\n', (), (False, True)),
                    ('a reason of two words', '', '- SD save: not added: no time\n', (), (True, False)), ('a released one', '', '', ('e',), (False, True))):
                f, line = owed('e', path, src, notes, known)
                ck((f is not None, line is not None) == want, 'owed():', what, f, line)
        finally:
            zt.load_snapshot = real
        ck([(h, a) for h, a, _ in found] == [('rom', 0x8018), ('rom', SAVE + 9), ('rom', SAVE + 21), ('rom', SAVE + 33)], 'saves():', found)
    text = {'a': 'x', 'b': 'sdengine.install(self'}
    for what, now, base, n in (('as before', ['a'], {'sd': ['a']}, 0), ('new list', ['a'], {}, 0), ('added', ['a'], {'sd': []}, 1), ('cured', ['b'], {'sd': ['b']}, 1)):
        ck(len(open_problems(now, base, text.get)) == n, 'open_problems():', what)
    with tempfile.TemporaryDirectory() as t:                          # an old game's new version: refused until it saves to the card or says why not
        for d in ('docs', 'nexclash', 'games'):
            os.mkdir(os.path.join(t, d))
        for what, src, notes, listed, want in (('still on tape', 'class Patch: pass', '', ['e'], True), ('installed', 'sdengine.install(self, X)', '', ['e'], False),
                                               ('a reason', '', '- SD save: not added: the routine is never called in this version\n', ['e'], False),
                                               ('not on the list', '', '', [], False)):
            for p, s in (('docs/audit_open.json', json.dumps({'sd': listed})), ('nexclash/e.py', src), ('games/e.md', notes)):
                with open(os.path.join(t, p), 'w', encoding='utf-8') as f:
                    f.write(s)
            ck((update_problem({'engine': 'e', 'doc': 'e.md'}, t) is not None) == want, 'update_problem():', what)
    return bad


def _set(p, **k):
    p.__dict__.update(k)
    return p


if __name__ == '__main__':
    trouble = selfcheck()
    print('\n'.join(trouble) or 'sdengine selfcheck OK')
    raise SystemExit(1 if trouble else 0)
