"""Comando Tracer English text set (docs/profiles/comando_tracer_english.json).

The English release of the game (The Last Commando, Summit Software, 1992) holds the same code, fonts and
graphics as the Spanish one; its main data block differs from the Spanish tape in 14 text ranges only (menu,
key labels, phase title, closing message, intro credits, briefing), each the same length as the Spanish text. So
the set is a byte replacement in place, and the game's logic and the hardware sprite build are untouched.

The set carries no game text: the profile holds ranges and hashes, and the text is read from the English tape
at build time. The .nxc stores the result as a language set, which is a change of the player's own bytes.

    python -m nexclash.comando_tracer_english SNAPSHOT SPANISH.tzx ENGLISH.tzx BASE.nex -o ENGLISH.nex
"""
import argparse
import hashlib
from pathlib import Path
import sys
import tempfile

from . import enginekit, nxc, z80tonex

PROFILE = Path(__file__).resolve().parents[1] / 'docs/profiles/comando_tracer_english.json'
TARGET_MD5 = '61c124653c2c389fe483992517441933'
BANK_OF = {0x4000: 5, 0x8000: 2, 0xC000: 0}


def load_profile():
    return enginekit.load_profile('comando_tracer_english')


def md5(data):
    return hashlib.md5(data).hexdigest()


def main_block(path, expect):
    """The tape's main data block, without its flag and checksum bytes. The tape's MD5 and the block's checksum
    are checked; `expect` is the profile entry of that tape."""
    raw = Path(path).read_bytes()
    if md5(raw) != expect['md5']:
        raise ValueError('%s is not the tape %s (MD5 %s)' % (Path(path).name, expect['name'], expect['md5']))
    kind = nxc.KIND_TZX if raw[:7] == b'ZXTape!' else nxc.KIND_TAP
    length = load_profile()['block_length']
    found = [raw[s:s + n] for s, n in nxc.tape_blocks(raw, kind) if n == length and raw[s] == 255]
    if len(found) != 1:
        raise ValueError('%s: expected one %d-byte data block' % (Path(path).name, length))
    block = found[0]
    check = 0
    for b in block[:-1]:
        check ^= b
    if check != block[-1]:
        raise ValueError('%s: the main block fails its checksum' % Path(path).name)
    data = block[1:-1]
    if md5(data) != expect['data_md5']:
        raise ValueError('%s: the main block is not the one the profile describes' % Path(path).name)
    return data


def printable(data):
    """Text bytes only: ASCII letters, digits and punctuation, the last letter of a string with bit 7 set, and
    the game's 0xFF line separator."""
    return all(b == 0xFF or 32 <= (b & 0x7F) < 127 for b in data)


def edits(snapshot, spanish_tape, english_tape):
    """{address: byte} that turn the Spanish snapshot's text into the English release's, and a report.
    Every difference between the two tapes' main blocks must lie in a profile range and be text; the Spanish text
    in each range must be on the snapshot as well (the target and the tape agree); each range's hashes must match."""
    prof = load_profile()
    es = main_block(spanish_tape, prof['spanish_tape'])
    en = main_block(english_tape, prof['english_tape'])
    base = int(prof['load'], 16)
    snap = z80tonex.Z80Snapshot(str(snapshot))
    ram = bytearray(65536)
    for start, bank in BANK_OF.items():
        ram[start:start + 0x4000] = snap.banks[bank]
    inside = set()
    out = {}
    for r in prof['ranges']:
        at, n = int(r['at'], 16), r['len']
        lo = at - base
        a, b = es[lo:lo + n], en[lo:lo + n]
        if md5(a) != r['es_md5'] or md5(b) != r['en_md5']:
            raise ValueError('range %s: the tape text is not the profile\'s' % r['at'])
        if not printable(a) or not printable(b):
            raise ValueError('range %s holds more than text' % r['at'])
        if bytes(ram[at:at + n]) != a:
            raise ValueError('range %s: the snapshot\'s text is not the Spanish tape\'s' % r['at'])
        inside.update(range(lo, lo + n))
        out.update({at + i: b[i] for i in range(n) if a[i] != b[i]})
    outside = [i + base for i in range(len(es)) if es[i] != en[i] and i not in inside]
    if outside:
        raise ValueError('the tapes also differ outside the text ranges, from $%04X' % outside[0])
    return out, {'ranges': len(prof['ranges']), 'bytes': len(out)}


def bank_offsets(nex):
    """{bank: where its 16K starts in the .nex}, after the header and the loading picture."""
    off, out = 512 + nxc.screen_size(nex[10]), {}
    for bank in nxc.ORDER:
        if nex[18 + bank]:
            out[bank] = off
            off += nxc.BANK
    if off != len(nex):
        raise ValueError('.nex has %d bytes past its banks' % (len(nex) - off))
    return out


def english_nex(nex, snapshot, spanish_tape, english_tape):
    """The base build with the English text: bank 0 bytes only. Every byte it changes must be the game's own in the
    base build, so no hook site is touched. -> (nex, info)"""
    if hashlib.md5(Path(snapshot).read_bytes()).hexdigest() != TARGET_MD5:
        raise ValueError('expected the original Spanish TOSEC snapshot')
    changes, info = edits(snapshot, spanish_tape, english_tape)
    where = bank_offsets(nex)
    snap = z80tonex.Z80Snapshot(str(snapshot))
    out = bytearray(nex)
    changed = set()
    for a, v in changes.items():
        start = a & 0xC000
        bank, off = BANK_OF[start], a - start
        if snap.banks[bank][off] != nex[where[bank] + off]:
            raise ValueError('$%04X is not the game\'s byte in this build (a hook site?)' % a)
        out[where[bank] + off] = v
        changed.add(bank)
    changed = sorted(changed)
    out = bytes(out)
    info['banks changed'] = changed
    return out, info


def package(snapshot, spanish_tape, english_tape, base_nex, fields=None, version='1.1'):
    """The Comando Tracer patch: the base build (sprites and loading picture), the six trainers and the English
    set. fields: INF1 fields to add by name (tested, changes, ...). -> (.nxc bytes, English .nex bytes, stats)."""
    from .comando_tracer import TRAINERS
    snapshot, base = Path(snapshot), Path(base_nex)
    game = snapshot.read_bytes()
    prof = load_profile()
    nex = base.read_bytes()
    english, info = english_nex(nex, snapshot, spanish_tape, english_tape)
    snap = nxc.Z80Snapshot(snapshot)
    expected = nxc.nex_banks(nex)
    trainers = []
    for name, sites in TRAINERS.items():
        row = []
        for a, old, new in sites:
            bank, offset = nxc.poke_bank(8, a, snap)
            if expected[bank][offset] != old:
                raise ValueError('%s: unexpected byte at $%04X' % (name, a))
            row.append((bank, offset, new))
        trainers.append(nxc.trn1(name, row))
    meta = dict(fix_label='Colour clash fix', version=version, publisher='Dinamic Software', patch_by='Jon Attree',
                game_language_name=prof['game_language'])
    meta.update(nxc.language_info(prof['game_code'], ['%s=%s' % (prof['language'], prof['code'])], prof['text_by'],
                                  [prof['language']]))
    with tempfile.TemporaryDirectory() as d:
        eng = Path(d) / 'english.nex'
        eng.write_bytes(english)
        from . import nxcout
        f, stats = nxcout.nxc_make(snapshot, base, {'file': snapshot.name, 'title': 'Comando Tracer'}, meta,
                            trainer_blocks=trainers, rom=2, languages={prof['language']: str(eng)})
    f = nxc.set_field(f, game, 'build_screen', 'nex')
    for key, value in (fields or {}).items():
        f = nxc.set_field(f, game, key, value)
    f = nxc.set_help(f, game, {'fix': 'Sprite colours and original black linework.',
                               'language': 'The text of the 1992 English release.'})
    stats = dict(stats, english=info)
    return f, english, stats


def _cli(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('snapshot')
    ap.add_argument('spanish_tape')
    ap.add_argument('english_tape')
    ap.add_argument('base_nex')
    ap.add_argument('-o', '--output', type=Path, required=True)
    a = ap.parse_args(argv)
    out, info = english_nex(Path(a.base_nex).read_bytes(), a.snapshot, a.spanish_tape, a.english_tape)
    a.output.write_bytes(out)
    print('English text: %s; MD5 %s' % (info, md5(out)))


if __name__ == '__main__':
    _cli(sys.argv[1:])
