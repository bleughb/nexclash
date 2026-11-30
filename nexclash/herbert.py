"""Herbert's Dummy Run, Mikro-Gen 48K engine 'herbert' (nxc 1.5): figures as sprites, optional Enhanced painting."""
import collections,json,os,re,subprocess
from pathlib import Path
from .build import rom48,altrom_image
from .z80tonex import Z80Snapshot
ROOT=Path(__file__).resolve().parents[1]
SITES={0x8ca3:'or',0x93ba:'m16',0x9336:'hero',0x931c:'a32',0x9330:'b32',0x96bc:'reset',0xa298:'room',0x943c:'clear',0x97c0:'copy',0x97d7:'copytest',0x9261:'paint',0x92dd:'unpaint'}
SITES.update({0xc136:'effect',0x9c7e:'attrs',0x9c88:'bgclean',0x9c23:'bgdisplay',0xa324:'bgobject',0x9cb7:'bgfinish',0x9c5e:'bgdisplayfinish'})
def memory(path):
 s=Z80Snapshot(str(path));return list(rom48()+s.banks[5]+s.banks[2]+s.banks[0])
def assemble(mem,work):
 work=Path(work).resolve();work.mkdir(exist_ok=True,parents=True)
 (work/'paint.bin').write_bytes(bytes(mem[0x9261:0x92bd]));(work/'unpaint.bin').write_bytes(bytes(mem[0x92dd:0x931b]))
 src=(ROOT/'asm/herbert_hooks.asm').read_text().replace('"paint.bin"','"'+str(work/'paint.bin')+'"').replace('"unpaint.bin"','"'+str(work/'unpaint.bin')+'"')
 (work/'hooks.asm').write_text(src)
 exe=ROOT/'tools/sjasmplus/sjasmplus-1.24.0-linux-x86_64'
 r=subprocess.run([str(exe),'--zxnext','--sym=hooks.sym','hooks.asm'],cwd=work,capture_output=True,text=True)
 (work/'assembly.log').write_text(r.stdout+r.stderr)
 if r.returncode:raise RuntimeError(r.stdout+r.stderr)
 syms={m[1]:int(m[2],16) for m in re.finditer(r'^([\w.]+): EQU 0x([0-9A-Fa-f]+)',(work/'hooks.sym').read_text(),re.M)}
 return {k:(work/f'herbert_{k}.bin').read_bytes() for k in ['rom','hook','setup']},syms

def colours(censuses):
 if not censuses:
  return {int(k):v for k,v in json.loads((ROOT/'docs/profiles/herbert.json').read_text())['colours'].items()}
 counts=collections.defaultdict(collections.Counter)
 for p in censuses:
  for e in json.loads(Path(p).read_text())['shapes'].values():
   if e['site']==0x8d02:continue
   for a,n in e['colours'].items():
    a=int(a);ink=(a&7)+(8 if a&64 else 0)
    if ink&7:counts[e['gfx']][ink]+=n
 result={g:c.most_common(1)[0][0] for g,c in counts.items()}
 for g in range(0xf4b0,65536,128):result[g]=14
 return result

class HerbertPatch:
 name="Herbert's Dummy Run: hardware sprite candidate"
 def __init__(self,mem,work,censuses=(),target=377,enhanced=False):
  blocks,self.syms=assemble(mem,work)
  self.rom_code,self.page_code,self.setup=[blocks[k] for k in ['rom','hook','setup']]
  self.page,self.regblock,self.altrom=altrom_image(rom48(),0x386e,self.rom_code)
  self.slot1=(24,self.regblock);self.tail_addr=0x5b00;self.max_tail=80
  self.stub_extra=self.setup;self.setup_call=0xd000;self.hook_page_data=b'';self.uses_printer_buffer=True
  self.keep_printer_buffer=True
  h=bytearray(8192);h[0x100:0x100+len(self.page_code)]=self.page_code
  for mask in range(16):
   for ink in range(16):
    pix=[1 if ink&(8>>k) else 0 if mask&(8>>k) else 8 for k in range(4)]
    off=0x1800+(mask*16+ink)*2;h[off:off+2]=bytes([(pix[0]<<4)|pix[1],(pix[2]<<4)|pix[3]])
  # Spectrum RGB333 converted to Next RGB332, palette zero is transparent.
  for c in range(16):
   v=7 if c&8 else 5;r=v if c&2 else 0;g=v if c&4 else 0;b=(3 if c&8 else 2) if c&1 else 0
   # 0xE3 is Layer 2's transparent colour and a real Next compares the RGB: bright magenta -> 0xE7 (nxc 1.5)
   h[0x1c00+c*16+1]=0xE7 if (r<<5)|(g<<2)|b==0xE3 else (r<<5)|(g<<2)|b
  from .herbert_colours import PALETTE,tables
  for c in range(16):
   for index,(r,g,b) in PALETTE.items():h[0x1c00+c*16+index]=(r<<5)|(g<<2)|b
  h[56]=int(enhanced);self.enhanced=enhanced
  h[40:42]=int(target).to_bytes(2,'little')
  from skoolkit.simulator import Simulator
  sim=Simulator(list(mem),{'PC':0x97c0,'SP':0xfff0,'R':0})
  while sim.registers[24]!=0x97da:sim.opcodes[sim.memory[sim.registers[24]]]()
  h[43]=sim.registers[15]&127
  self.scratch=bytes(h);self.copy_delta=h[43]
  self.colours=colours(censuses);tab=bytearray([15])*32768
  for a,c in self.colours.items():
   if 0x8000<=a<65536:tab[a-0x8000]=c
  self.extra_banks={12:self.page+bytes(8192),13:self.scratch+bytes(8192),14:bytes(16384),15:bytes(16384),16:bytes(16384),17:bytes(16384),20:bytes(tab[:16384]),21:bytes(tab[16384:])}
  # Give images used in the same room different cache slots. Unknown images
  # retain a safe hashed slot; complete raw-byte comparisons still decide hits.
  indices=bytearray(((a>>5)^(a>>11))&63 for a in range(0x8000,65536))
  for a,i in json.loads((ROOT/'docs/profiles/herbert.json').read_text())['cache_indices'].items():indices[int(a)-0x8000]=i
  self.extra_banks.update({22:bytes(indices[:16384]),23:bytes(indices[16384:])})
  painted,self.colour_stats=tables(mem);self.extra_banks.update(painted)
  from .herbert_scenery import tables as scenery_tables
  self.extra_banks.update(scenery_tables(mem))
  self.sites=[(a,bytes(mem[a:a+3]),b'\xc3'+self.syms['e_'+name].to_bytes(2,'little')) for a,name in SITES.items()]
 def apply(self,snap):
  for a,old,new in self.sites:
   b=(5,2,0)[(a>>14)-1];off=a&16383;d=bytearray(snap.banks[b])
   if d[off:off+len(old)]!=old:raise ValueError(f'wrong code at {a:04x}')
   d[off:off+len(new)]=new;snap.banks[b]=bytes(d)



# --- the engine contract (docs/ENGINE_CONTRACT.md): nexclash.py auto builds the published nxc 1.5 ------------------
# The differential proof (replay, negatives, clock/R matrix) is the pilot's and not ported (games/herbert.md): verify
# reports that as a failure, so a run with recordings never passes. The unit tests and negative controls below cover
# what auto itself checks.
LOAD_SCREEN = 'herbert_loading.scr'     # the tape's 6,912-byte screen, beside the snapshot: game data, never in this repo
LOAD_MD5 = '9cf7ce8c786899f9aff11745d6c4a3fe'
ENHANCED_FLAG = (13, 56)                # bank, offset: the one byte that selects the Enhanced painting at start-up
CMP = list(range(0, 24)) + [26, 27]     # every register, R included (the pilot's replay compares R), not T / MEMPTR


def _profile_path():
    return ROOT / 'docs/profiles/herbert.json'


def load_profile():
    return json.loads(_profile_path().read_text())


def is_herbert(snap):
    """The Mikro-Gen 48K release: the OR plotter at 8CA3 (the profile's signature)."""
    sg = load_profile()['signature']
    sig = bytes.fromhex(sg['bytes'])
    return snap.machine == '48K' and bytes(snap.memory[sg['addr']:sg['addr'] + len(sig)]) == sig


def build(snapshot, out, work, screen=None, enhanced=False):
    """One build as published: hooks assembled from this snapshot, boot and NEXLOAD check, then the loading screen
    (6,912 bytes, when given) and DivMMC automap off. -> (patch, boot problems, (tail start, tail end))"""
    import hashlib
    from .z80tonex import convert, automap_off
    from .nextboot import check
    from .nxc import nex_banks
    if hashlib.md5(Path(snapshot).read_bytes()).hexdigest() != load_profile()['md5']:
        raise ValueError('snapshot MD5 does not match the main Mikro-Gen release')
    out = Path(out)
    patch = HerbertPatch(memory(snapshot), work, enhanced=enhanced)
    _, tail_addr, tail, _ = convert(str(snapshot), str(out), patch=patch, quiet=True)
    tail = (tail_addr, tail_addr + len(tail))
    bad = check(str(out), str(snapshot), patch, tail=tail, nexload=True)
    d = out.read_bytes()
    if screen is not None:              # nextboot reads a .nex without a screen: checked first, then the screen added
        if len(screen) != 6912:
            raise ValueError('the loading screen must be 6912 bytes')
        new = d[:10] + b'\x02' + d[11:512] + bytes(screen) + d[512:]
        if nex_banks(new) != nex_banks(d):
            raise ValueError('adding the loading screen changed a bank')
        d = new
    out.write_bytes(automap_off(d))
    return patch, bad, tail


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Not ported: the replay, negatives and clock/R matrix are the pilot's scripts (games/herbert.md)."""
    return collections.Counter({'differential verifier not in the toolkit (games/herbert.md)!': 1}), {}


def _bank_diff(a, b):
    """{(bank, offset)} where two .nex differ (banks either lacks count whole)."""
    from .nxc import nex_banks
    ba, bb = nex_banks(a), nex_banks(b)
    out = {(k, -1) for k in set(ba) ^ set(bb)}
    for k in set(ba) & set(bb):
        if ba[k] != bb[k]:
            out |= {(k, i) for i, (x, y) in enumerate(zip(ba[k], bb[k])) if x != y}
    return out


def unit_tests(pairs):
    """pairs: (label, default .nex, Enhanced .nex): the two differ only in the Enhanced flag (games/herbert.md: both
    carry identical code and tables). -> Counter, failures end in '!'"""
    c = collections.Counter()
    for label, a, b in pairs:
        diff = _bank_diff(a, b)
        c['%s: default and Enhanced differ only in the flag' % label] += diff == {ENHANCED_FLAG}
        if diff != {ENHANCED_FLAG}:
            c['%s: default and Enhanced differ at %s!' % (label, sorted(diff)[:4])] += 1
    return c


def _one_byte_off(d, bank, offset):
    """The .nex d with one byte of a bank inverted."""
    from .nxc import nex_banks, screen_size, ORDER
    at = 512 + screen_size(d[10]) + 16384 * [b for b in ORDER if d[18 + b]].index(bank) + offset
    assert nex_banks(d)[bank][offset] == d[at]
    return d[:at] + bytes([d[at] ^ 0xFF]) + d[at + 1:]


def negative_controls(nex, z80, patch, tail, enhanced_nex):
    """Broken builds the checks must catch: one game byte inverted (0x7000) fails the boot check the finished build
    passes; an Enhanced build with one more byte changed fails the unit test. -> {control: caught}"""
    from .nextboot import check
    d = Path(nex).read_bytes()
    neg = Path(str(nex) + '.negative')
    neg.write_bytes(_one_byte_off(d, 5, 0x3000))
    try:
        boot = bool(check(str(neg), str(z80), patch, tail=tail, nexload=True)) and \
            not check(str(nex), str(z80), patch, tail=tail, nexload=True)
    finally:
        neg.unlink()
    e = _one_byte_off(Path(enhanced_nex).read_bytes(), ENHANCED_FLAG[0], ENHANCED_FLAG[1] + 1)
    unit = any(k.endswith('!') for k in unit_tests([('negative', d, e)]))
    return {'boot check, one byte off': boot, 'unit test, one more byte in Enhanced': unit}


def _beside(z80, file, md5):
    """A private input beside the snapshot -> its bytes, or None. A different file there is refused."""
    import hashlib
    p = Path(z80).resolve().parent / file
    if not p.is_file():
        return None
    if hashlib.md5(p.read_bytes()).hexdigest() != md5:
        raise ValueError('%s is not the original loading screen (MD5 %s)' % (file, md5))
    return p.read_bytes()


def auto(a, z80, name, out, say):
    """nexclash.py auto: the published builds (default and Enhanced; each also with the loading screen when
    LOAD_SCREEN is beside the snapshot), each boot-checked, then the unit tests and negative controls."""
    import hashlib
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    say('Game      : %s' % name)
    say("Engine    : herbert (Herbert's Dummy Run, Mikro-Gen 48K; nxc 1.5: default and Enhanced, figures as sprites)")
    screen = _beside(z80, LOAD_SCREEN, LOAD_MD5)
    if screen is None:
        say('Loading   : no %s beside the snapshot: builds without the loading screen' % LOAD_SCREEN)
    ok, built = True, {}
    for label, stem, enhanced in (('Sprites', name + '_sprites', False), ('Enhanced', name + '_enhanced', True)):
        for scr, suffix in [(None, '')] + ([(screen, '_loading')] if screen else []):
            path = out / (stem + suffix + '.nex')
            patch, bad, tail = build(z80, path, out / (name + '_asm'), scr, enhanced)
            built[enhanced, suffix] = (path, patch, tail)
            ok = ok and not bad
            say('%-10s: %s  %s' % (label[:3] + '+scr' if scr else label, path.name, hashlib.md5(path.read_bytes()).hexdigest()))
            say('Boot      : %s' % ('simulated, OK (registers, RAM, slots; NEXLOAD\'s printer buffer)' if not bad
                                    else 'MISMATCH %s' % str(bad[:3])[:300]))
    counts = unit_tests([('with screen' if s else 'no screen', built[False, s][0].read_bytes(), built[True, s][0].read_bytes())
                         for s in sorted({s for _, s in built})])
    fail = {k: v for k, v in counts.items() if k.endswith('!')}
    ok = ok and not fail
    say('Unit      : %s' % dict(counts))
    path, patch, tail = built[False, '']
    neg = negative_controls(path, z80, patch, tail, built[True, ''][0])
    missed = [k for k, v in neg.items() if not v]
    ok = ok and not missed
    say('Negatives : %d of %d broken builds caught%s' % (len(neg) - len(missed), len(neg), '; MISSED %s' % missed if missed else ''))
    rzxs = list(getattr(a, 'rzx', None) or [])
    for r in rzxs:
        c, _ = verify(patch, r)
        say('Verify    : %s: %s' % (os.path.basename(r), dict(c)))
    if not rzxs:
        say('Verify    : not requested; boot evidence only (the differential proof is the pilot\'s: games/herbert.md)')
    ok = ok and not rzxs
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
