"""Head Over Heels (Ocean, 1987), exact128K release and optional Enhanced renderer.

Private derived drawing assets are supplied by the caller, never stored in this repository.
Enhanced colours follow the Amiga version (Ocean, 1989): each of the game's own colour schemes has its 16 colours,
set where the game sets its attributes. Every shape is the Spectrum's own; a lit dot has a colour, a dark dot none.
"""
import hashlib
import json
from pathlib import Path
from . import enginekit, z80tonex as Z, hooklib, head_over_heels_music
from .detectors import head_over_heels_ENTRIES

# the places the detector knows the game by, and two more that only the engine needs
ENTRIES = head_over_heels_ENTRIES + ((0x7404, '4F8781', 'h_scheme'), (0x9509, '210040', 'h_wipe'))
SOURCE_MD5 = '757bbabf443a643cbe376ebfb11baa79'
CMP = hooklib.CMP_R
SCHEMES = 11            # 0-7 rooms, 8 all black, 9 and 10 pages
DISPLAY = 0x0980        # in page 26: the picture side of the hooks
PALETTES = 0x0400       # in page 26: 32 bytes a scheme, two NextREG 44 bytes a colour
RENDER_K = 104          # the game's code: its time at 3.5 MHz over that at 28 MHz, in sixteenths (measured, 6.5)
SEE = 14                # a figure's see-through dots as the hooks have them; no drawing has colour 14
SEE_THROUGH = 7         # NextREG 14; no colour of any scheme may have it
START_SCHEME = 9        # the snapshot waits on the joystick page, already drawn
ROOT = Path(__file__).resolve().parents[1]


def load_profile():
    return enginekit.load_profile('head_over_heels')


class OriginalPatch:
    """Restore the temporary loader workspace before the captured ROM interrupt resumes."""
    name = 'Head Over Heels original presentation'
    tail_addr = 0x5B00
    uses_printer_buffer = False
    setup_call = None
    stub_extra = b''
    hook_page_data = b''

    def __init__(self):
        self.slot1 = (24, 0x3B00)
        self.altrom = self.altrom0 = (0x3900, 0x3B14)
        self.page = Z.rom48()[8192:]
        self.extra_banks = {}
        self.sites = []

    def apply(self, snap):
        if not snap.is128:
            raise ValueError('Head Over Heels requires the supported 128K release')
        self.entry = snap.pc
        tail, _, restore, _ = Z.build_tail(snap, self.tail_addr, self.slot1, True)
        if len(tail) > 256:
            raise ValueError('Temporary startup tail exceeds the restored workspace')
        page = bytearray(self.page)
        page[0x1900:0x1A00] = snap.banks[5][0x1B00:0x1C00]
        # Copy all NEXLOAD printer-buffer bytes, not merely our shorter tail.
        resume = bytes.fromhex('F321003911005B010001EDB0') + tail[restore:]
        if 0x3A00 + len(resume) > 0x3B00:
            raise ValueError('Resume code overlaps the register block')
        page[0x1A00:0x1A00 + len(resume)] = resume
        self.page = bytes(page)
        self.extra_banks[12] = self.page + bytes(8192)
        snap.pc = 0x3A00


def build_original(source, destination):
    if hashlib.md5(Path(source).read_bytes()).hexdigest() != SOURCE_MD5:
        raise ValueError('Unsupported Head Over Heels source')
    patch = OriginalPatch()
    Z.convert(str(source), str(destination), patch=patch, quiet=True)
    return patch


# Where the game keeps its drawings: address, bytes wide, rows, how many, whether each is followed by its mask.
DRAWINGS = ((0xC050, 2, 56, 20, False), (0xC910, 3, 56, 2, True), (0xCBB0, 3, 32, 2, True), (0xCD30, 3, 24, 54, True),
            (0xEB90, 4, 28, 12, True), (0xF610, 2, 24, 8, False), (0xF790, 1, 8, 45, False), (0xF8F8, 2, 18, 1, False),
            (0xF91C, 2, 12, 1, False), (0xF934, 2, 8, 1, False), (0x9D03, 2, 11, 3, False))
EYEBROWS = (0xA349, 24)     # bits flipped over Head, no drawing of their own
MASK_HALF = 0xD168          # Head's mask in the drawing the eyebrows go over


def read_dark_dots(assets):
    """{address: bits} of the dots that are opaque black in the game and yet have a colour."""
    path = Path(assets) / 'dark_dots.txt'
    rows = [line.split() for line in path.read_text().splitlines()] if path.is_file() else []
    return {int(at, 16): int(bits, 16) for at, bits in rows}


def check_colours(colours, memory, dark):
    """Problems of a colour set against the game's own drawings: every lit dot has one of the 13 colours, a dark dot
    has one only where the list says and the mask is opaque, see-through is exactly the mask's, and there is nothing else."""
    bad = []
    used = set(range(EYEBROWS[0], sum(EYEBROWS)))
    listed = dict(dark)
    for start, width, rows, count, masked in DRAWINGS:
        size = width * rows
        for n in range(count):
            at = start + n * size * (2 if masked else 1)
            for a in range(at, at + size):
                bits, fill, cell = memory[a], listed.pop(a, 0), colours[(a - 0x4000) * 8:(a - 0x3FFF) * 8]
                see = memory[a + size] & ~bits & 255 if masked else 0
                if fill & (bits | see) or fill and not masked:
                    bad.append((hex(a), 'listed dark dot is not opaque black'))
                got = sum(128 >> i for i, v in enumerate(cell) if v)
                if got != bits | fill or any(v > 15 or v == 14 for v in cell):
                    bad.append((hex(a), 'coloured dots', bin(got), 'wanted', bin(bits | fill)))
                used.add(a)
                if masked:
                    want = bytes(255 if see & 128 >> i else 0 for i in range(8))
                    if colours[(a + size - 0x4000) * 8:(a + size - 0x3FFF) * 8] != want:
                        bad.append((hex(a + size), 'mask'))
                    used.add(a + size)
    head = MASK_HALF - 72
    for half in (0, 12):                                # the eyebrows: bytes 0-1 of Head turned round, 1-2 as stored
        for y in range(6):
            for x in range(16):
                at = head + (4 + y) * 3 + (x + (0 if half == 0 else 8)) // 8
                flips = colours[(EYEBROWS[0] + half + y * 2 - 0x4000) * 8 + x]
                there = [colours[(at + 72 - 0x4000) * 8 + x % 8]]
                if half and flips and there != [0]:
                    bad.append((hex(at), 'an eyebrow over a see-through dot'))
    bad += [(hex(a), 'listed, but no drawing') for a in listed]
    bad += [(hex(a), 'colours where no drawing is') for a in range(0x4000, 0x10000)
            if a not in used and any(colours[(a - 0x4000) * 8:(a - 0x3FFF) * 8])]
    return bad


def one_plane(colours):
    """The colours as the hooks draw them: a figure's see-through dots hold colour 14, which no drawing uses, and what
    the game's masks have here is empty. The door the game builds at F9D8 has the same form."""
    out = bytearray(colours)
    for start, width, rows, count, masked in DRAWINGS + ((0xF9D8, 3, 56, 1, True),):
        size = width * rows * 8
        for n in range(count if masked else 0):
            at = (start - 0x4000) * 8 + 2 * n * size
            out[at:at + size] = bytes(SEE if m else v for v, m in zip(out[at:at + size], out[at + size:at + 2 * size]))
            out[at + size:at + 2 * size] = bytes(size)
    return bytes(out)


def palette_bytes(palette):
    """11 schemes of 16 nine-bit words to the bytes the scheme hook sends, or a refusal."""
    values = [int.from_bytes(palette[i:i + 2], 'little') for i in range(0, len(palette), 2)]
    if any(v > 511 or v >> 1 == SEE_THROUGH for v in values):
        raise ValueError('Invalid Enhanced palette, or a colour that is the see-through one')
    for scheme in range(SCHEMES):
        row = values[scheme * 16:scheme * 16 + 16]
        if row[0] or row[14] or (scheme == 8) != (not any(row)):
            raise ValueError(f'Scheme {scheme}: colours 0 and 14 are black, and only scheme 8 is black throughout')
    return bytes(b for v in values for b in (v >> 1, v & 1))


def start_picture(bank5):
    """The page the snapshot waits on, as Layer 2: its three inks are the page scheme's attributes 1, 2, 3 (73BB)."""
    row = 0x73BB - 0x4000 + 6 * START_SCHEME
    ink = {bank5[row + 3] & 7: 13, bank5[row + 4] & 7: 2, bank5[row + 5] & 7: 15}
    dots = bytearray(49152)
    for y in range(192):
        for x in range(32):
            bits = bank5[(y & 192) << 5 | (y & 7) << 8 | (y & 56) << 2 | x]
            if bits:
                colour = ink[bank5[6144 + (y >> 3) * 32 + x] & 7]
                at = y * 256 + x * 8
                dots[at:at + 8] = bytes(colour if bits & 128 >> i else 0 for i in range(8))
    return [bytes(dots[i:i + 16384]) for i in range(0, 49152, 16384)]


class EnhancedPatch(OriginalPatch):
    """Direct companion pixels, with the original four-IRQ game pace retained."""
    name = 'Head Over Heels Enhanced'
    blocks = {'columns': 0x2800, 'masked': 0x2A00, 'expanded': 0x2C00,
              'shared': 0x2C80, 'plot': 0x2D00, 'loops': 0x2F00,
              'irq': 0x3000, 'normal': 0x3200, 'generic': 0x3400}
    entries = ENTRIES

    def __init__(self, assets):
        super().__init__()
        assets = Path(assets)
        hooks = json.loads((ROOT / 'docs/profiles/head_over_heels.json').read_text())['hooks']
        self.syms = {k: int(v, 16) for k, v in hooks['syms'].items()}
        self.altrom = self.altrom0 = (0x2000, 0x4000)
        page = bytearray(self.page)
        for key, at in self.blocks.items():
            data = bytes.fromhex(hooks[key])
            page[at - 8192:at - 8192 + len(data)] = data
        page[0x1732:0x173D] = bytes(11)
        page[0x1740:0x175C] = bytes(28)
        self.page = bytes(page)
        low = bytearray(Z.rom48()[:8192])
        low[0x38:0x3B] = bytes.fromhex('C30030')
        for key, at in (('kernel', 0x0800), ('display', DISPLAY), ('mutation', 0x1000), ('pace', 0x1600)):
            data = bytes.fromhex(hooks[key])
            low[at:at + len(data)] = data
        colours = (assets / 'colours.bin').read_bytes()
        palette = (assets / 'palette.bin').read_bytes()
        if len(colours) != 393216 or len(palette) != 32 * SCHEMES:
            raise ValueError('Head Over Heels drawing asset length mismatch')
        self.assets = assets
        self.colours = colours
        self.dark = read_dark_dots(assets)
        drawn = one_plane(colours)
        for i in range(24):
            self.extra_banks[14 + i] = drawn[i * 16384:(i + 1) * 16384]
        self.palettes = palette_bytes(palette)
        at = PALETTES + 32 * START_SCHEME
        low[PALETTES:PALETTES + len(self.palettes)] = self.palettes
        self.extra_banks[13] = bytes(low) + bytes(8192)
        setup = bytearray()

        def nr(n, v):
            setup.extend((0xED, 0x91, n, v))

        for n, v in ((0x69, 0), (0x12, 38), (0x70, 0), (0x16, 0), (0x17, 0),
                     (0x15, 0), (0x1C, 1), (0x18, 0), (0x18, 255), (0x18, 0), (0x18, 191),
                     (0x43, 0), (0x40, 0)):
            nr(n, v)
        # The ULA is only seen while the wipe runs, in front of the picture: ink see-through, paper and border black.
        for value in [SEE_THROUGH] * 16 + [0] * 16:
            nr(0x44, value)
            nr(0x44, 0)
        nr(0x43, 0x10)
        nr(0x40, 0)
        for value in self.palettes[at - PALETTES:at - PALETTES + 32]:
            nr(0x44, value)
        nr(0x14, SEE_THROUGH)
        nr(0x69, 0x80)
        setup.append(0xC9)
        self.setup_call = 0xD000
        self.stub_extra = bytes(setup)

    def apply(self, snap):
        if not snap.is128:
            raise ValueError('Head Over Heels Enhanced requires the supported128K release')
        memory = bytes(16384) + bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0])
        bad = check_colours(self.colours, memory, self.dark)
        if bad:
            raise ValueError(f'Head Over Heels colours do not fit the game: {bad[:4]}')
        self.memory = memory
        for i, page in enumerate(start_picture(snap.banks[5])):
            self.extra_banks[38 + i] = page
        self.sites = []
        for pc, expected, label in self.entries:
            old = bytes.fromhex(expected)
            at = self.syms[label]
            new = bytes((0xC3, at & 255, at >> 8)) + bytes(len(old) - 3)
            bank = 5 if pc < 0x8000 else 2
            offset = pc & 16383
            actual = snap.banks[bank][offset:offset + len(old)]
            if actual != old:
                raise ValueError(f'Head Over Heels hook {pc:04X}: {actual.hex()} != {old.hex()}')
            data = bytearray(snap.banks[bank])
            data[offset:offset + len(new)] = new
            snap.banks[bank] = bytes(data)
            self.sites.append((pc, old, new))
        super().apply(snap)


def build(source, destination, assets=None, loading=None, music=None, tunes=True):
    """Exact archive release; private assets opt into Enhanced, loading is a .scr, music the kept trace of head_over_heels_music.py;
    tunes False: only its banks, empty, for a patch whose menu has the line (a line cannot bring banks)."""
    if hashlib.md5(Path(source).read_bytes()).hexdigest() != SOURCE_MD5:
        raise ValueError('Unsupported Head Over Heels source')
    patch = EnhancedPatch(assets) if assets else OriginalPatch()
    if music:
        head_over_heels_music.add(patch, music, on=tunes)
    Z.convert(str(source), str(destination), patch=patch, quiet=True)
    if loading:
        screen = Path(loading).read_bytes()
        if hashlib.md5(screen).hexdigest() != '9ce8b2d53cd49ed8341a39a8de6c2e1c':
            raise ValueError('Unsupported Head Over Heels loading screen')
        data = Path(destination).read_bytes()
        header = bytearray(data[:512]); header[10] = 2; header[133] = 50
        Path(destination).write_bytes(header + screen + data[512:])
    return patch


def boot_problems(nex, source, patch):
    """Full128K RAM, registers/R and hidden-ROM checks, including NEXLOAD workspace."""
    import copy
    from skoolkit import CSimulator
    from skoolkit.snapshot import Snapshot
    from skoolkit.simutils import from_snapshot
    from . import nextboot
    original = from_snapshot(CSimulator, Snapshot.get(str(source)))
    expected = Z.Z80Snapshot(str(source)); q = copy.deepcopy(patch); q.apply(expected)
    bad = []
    for nexload in (False, True):
        st = nextboot.boot(str(nex), q.entry, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        bad.extend(('ROM', nexload, v) for v in st['bad'])
        for i in CMP:
            a, b = original.registers[i], st['R'][i]
            if (bool(a) != bool(b)) if i == 26 else (a != b):
                bad.append(('register', nexload, i, a, b))
        for bank in range(8):
            st['mmu'][6:8] = [bank * 2, bank * 2 + 1]
            mismatch = [i for i in range(16384) if st['mem'][0xC000 + i] != expected.banks[bank][i]]
            if mismatch: bad.append(('RAM', nexload, bank, len(mismatch), mismatch[:8]))
    return bad


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Recorded-input differential proof; native timing is a separate release check."""
    if not isinstance(patch, EnhancedPatch):
        raise ValueError('Default has no game hooks; use its complete boot and native pace checks')
    return _verify(patch, rzx_path, stop=stop, collect=collect, progress=progress)


def unit_tests(patch, states, neg=None):
    return _unit_tests(patch, states, neg=neg)


def auto(a, z80, name, out, say):
    import os
    for key, value in (('publisher', 'Ocean, 1987'), ('colours_by', 'Jon Attree')):
        if not getattr(a, key, None): setattr(a, key, value)
    assets = os.environ.get('NEXCLASH_HEAD_OVER_HEELS_ASSETS')
    loading = os.environ.get('NEXCLASH_HEAD_OVER_HEELS_SCREEN')
    adjacent = Path(z80).resolve().parent
    if not assets and all((adjacent / n).is_file() for n in ('colours.bin', 'palette.bin')):
        assets = adjacent
    if not loading and Path(z80).with_suffix('.scr').is_file():
        loading = Path(z80).with_suffix('.scr')
    music = adjacent / head_over_heels_music.FILE
    music = music if music.is_file() else None
    modes = [('Plain', None, False)] + ([('Enhanced', assets, False)] if assets else [])
    if music:       # the line is made on the plain build; both together are built for their boot checks
        modes += [('Music', None, True)] + ([('Both', assets, True)] if assets else [])
    ok = True
    for label, data, tunes in modes:
        destination = Path(out) / (name + ('_enhanced' if data else '') + ('_music' if tunes else '') + '.nex')
        patch = build(z80, destination, data, loading, music, tunes)
        errors = boot_problems(destination, z80, patch); ok &= not errors
        say(f'{label:10}: {destination.name} {hashlib.md5(destination.read_bytes()).hexdigest()}')
        say(f'Boot      : {errors[:3] if errors else "PASS (128K RAM, registers/R, hidden ROM, NEXLOAD)"}')
        if tunes and not data and getattr(a, 'rzx', None) and not getattr(a, 'quick', None):
            ok &= head_over_heels_music.checks(z80, music, a.rzx, say)
        if data and not tunes:
            for recording in getattr(a, 'rzx', []) or []:
                counts, failures, states = verify(patch, recording, stop=getattr(a, 'quick', None), collect=1, progress=say)
                units = unit_tests(patch, states)
                ok &= not failures and not any(v for k, v in units.items() if k.endswith('!'))
                say(f'Verify    : {dict(counts)} {failures[:2]}')
                say(f'Unit      : {dict(units)}')
            recordings = getattr(a, 'rzx', []) or []
            if recordings and not getattr(a, 'quick', None):
                rooms, problems = rooms_check(patch, z80, say); ok &= not problems
                say(f'Rooms     : {dict(rooms)} {problems[:3]}')
                for fault, sign in FAULTS.items():      # each must be refused, and for its own reason
                    broken = EnhancedPatch(assets); broken.proof_fault = fault
                    _, failures = verify(broken, recordings[0], stop=3000)
                    caught = bool(failures) and sign in failures[0]
                    ok &= caught
                    say(f'Negative  : {fault}: ' + ('DETECTED' if caught else f'FAILED {failures[:1]}'))
    manifest = {'default': name + '.nex', 'plain': None, 'colours': {}}
    if assets: manifest['colours']['Enhanced'] = {'default': name + '_enhanced.nex'}
    if music: manifest['toggles'] = {head_over_heels_music.TOGGLE: name + '_music.nex'}
    (Path(out) / (name + '_outputs.json')).write_text(json.dumps(manifest, indent=1) + '\n')
    say('Result    : ' + ('PASSED' if ok else 'FAILED'))
    return bool(ok)


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description='Head Over Heels128K, original or private Enhanced assets')
    parser.add_argument('source'); parser.add_argument('destination')
    parser.add_argument('--assets'); parser.add_argument('--loading')
    args = parser.parse_args(argv)
    patch = build(args.source, args.destination, args.assets, args.loading)
    bad = boot_problems(args.destination, args.source, patch)
    if bad: raise SystemExit(str(bad[:8]))


# Independent colour model and per-event CPU/pixel verifier. No private game data.
import collections,time
from . import rzx, z80n
from .sk import _rw_simulator
class Mem:
 def __init__(self,pages,mapping,rom):self.pages=pages;self.mapping=mapping;self.rom=rom
 def __len__(self):return 65536
 def __getitem__(self,a):
  if isinstance(a,slice):return [self[i]for i in range(*a.indices(65536))]
  slot=a>>13;page=self.mapping[slot]
  return self.rom[slot*8192+(a&8191)]if page==255 else self.pages[page][a&8191]
 def __setitem__(self,a,v):
  if isinstance(a,slice):
   for i,val in zip(range(*a.indices(65536)),v):self[i]=val
   return
  page=self.mapping[a>>13]
  if page!=255:self.pages[page][a&8191]=v
class Machine:
 def __init__(self,source,private,clock,regs):
  p=load_profile()["hooks"];BLOCKS=EnhancedPatch.blocks
  self.pages={2*b+h:list(source.mem.banks[b][h*8192:(h+1)*8192])for b in range(8)for h in range(2)}
  rom=list(source.mem)[:16384];alt=rom[:]
  for key,at in BLOCKS.items():data=bytes.fromhex(p[key]);alt[at:at+len(data)]=data
  self.pages[24]=alt[8192:];self.pages[25]=[0]*8192;self.pages[26]=rom[:8192]
  self.pages[26][0x38:0x3b]=[0xc3,0x00,0x30]
  blob=bytes.fromhex(p['pace']);self.pages[26][0x1600:0x1600+len(blob)]=blob
  self.pages[24][0x1740:0x175c]=[0]*28
  self.palette=[]
  self.pages[28]=[0x55]*8192;self.pages[29]=[0xaa]*8192
  mapping=[26,24,10,11,4,5,28,29]if private else[255,255,25,11,4,5,0,1]
  self.mem=Mem(self.pages,mapping,alt);self.nr={7:3 if private else clock,**{0x50+i:v for i,v in enumerate(mapping)}}
  self.pages[24][0x1732:0x173d]=[0]*11
  self.mem[0x3702]=0xab;self.mem[0x3705]=clock;self.mem[0x3706]=0;self.mem[0x3707]=1
  self.sim=_rw_simulator()(self.mem,config={'int_active':0});self.r=self.sim.registers;self.r[:]=regs
  self.selected=0;self.ay=[];self.ay_clocks=[];self.paging=[];self.clock_log=[]
  self.sim.set_tracer(self);z80n.install(self.sim,self.nextreg)
 def nextreg(self,n,v):
  if n==7 and hasattr(self,'beam_base'):    # the beam so far at the clock until now
   self.beam_base+=(self.r[25]-self.beam_t)/(1<<self.nr[7]);self.beam_t=self.r[25]
  self.nr[n]=(self.nr.get(n,0)&~v)if n==0xc8 else v
  if 0x50<=n<=0x57:self.mem.mapping[n-0x50]=v
  if n==7:self.clock_log.append(v)
  if n in(0x15,0x40,0x43,0x44):self.palette.append((n,v))
 def read_port(self,r,p):
  if p==0x253b and self.selected in(0x1e,0x1f)and hasattr(self,'beam_base'):
   line=int((self.beam_base+(r[25]-self.beam_t)/(1<<self.nr[7]))/228)%311
   return line>>8 if self.selected==0x1e else line&255
  return self.nr.get(self.selected,0)if p==0x253b else 255
 def write_port(self,r,p,v,*args):
  if p==0x243b:self.selected=v;return
  if p&0x8002==0:
   self.paging.append(v)
   for i,value in ((0,255),(1,255),(6,2*(v&7)),(7,2*(v&7)+1)):self.nextreg(0x50+i,value)
  if p&0xc002 in(0xc000,0x8000):self.ay.append((p,v));self.ay_clocks.append(self.nr[7])
 def run(self,end,sp):
  for n in range(200000):
   if self.r[24]==end and self.r[12]==sp:return
   self.sim.opcodes[self.mem[self.r[24]]]()
  raise RuntimeError(('IRQ timeout',hex(self.r[24]),hex(self.r[12])))

BLITS={0x9a25:(1,3),0x9a3a:(2,3),0x9a56:(3,3),0x9a79:(1,4),
       0x9a90:(2,4),0x9aae:(3,4),0x9ad3:(4,4),0x9afe:(1,5),
       0x9b17:(2,5),0x9b37:(3,5),0x9b5e:(4,5),0x9b8b:(5,5)}
COPIES={0x9424,0x9442,0x9444,0x9462,0x9464,0x9466,
        0x9484,0x9486,0x9488,0x948a,0x94a9,0x94ab,0x94ad,0x94af,0x94b1,
        0x94cc,0x94ce,0x94d0,0x94d2,0x94d4,0x94d6}

class Preview:
 """The game's picture in colours, followed beside its own code: three planes for every byte of memory, the colour of
 each dot, the bitmap as the colours know it (mono) and the listed dark dots (dark)."""
 def __init__(self,sim,colours,dark=None):
  self.sim=sim;self.mem=sim.memory
  self.col=[bytes(8)]*16384+[colours[i:i+8]for i in range(0,len(colours),8)]
  self.mono=bytearray(self.mem);self.dark=bytearray(65536)
  for at,bits in(dark or{}).items():self.dark[at]=bits
  self.count=collections.Counter();self.error=[];self.frame_no=0
  self.style=3;self.scheme=None;self.wiping=False;self.canvas=bytearray(49152)
 def w(self,n):return self.sim.registers[n]*256+self.sim.registers[n+1]
 def copy(self,d,s):
  if 0xb66d<=s<0xb67d:        # letters of double height: the font's own colour, as the font's bits were doubled
   self.mono[s]=self.mem[s];self.col[s]=bytes(15*(self.mem[s]>>i&1)for i in range(7,-1,-1));self.dark[s]=0
  self.col[d]=self.col[s];self.mono[d]=self.mono[s];self.dark[d]=self.dark[s]
 def turn(self,at,w,h):
  for y in range(h):
   row=range(at+y*w,at+y*w+w)
   for a,cell,bits in [(a,self.col[b][::-1],int(f'{self.dark[b]:08b}'[::-1],2))for a,b in zip(row,reversed(row))]:
    self.col[a]=cell;self.dark[a]=bits
 def lit(self,at,n):return bytes(sum(128>>i for i,v in enumerate(self.col[a])if v)&~self.dark[a]for a in range(at,at+n))
 def adopt(self):
  """A recording that starts in play: the game has turned some drawings round, set the floor's pattern in its edges and
  built its column and its door. The colours get the same state, worked out from the drawings. -> what does not fit."""
  m=bytearray(self.mem);bad=[]
  def fits(at,w,h,masked,what):
   for go in range(2):
    if self.lit(at,w*h)==bytes(m[at:at+w*h]):return
    for half in range(2 if masked else 1):self.turn(at+half*w*h,w,h)
   bad.append((what,hex(at)))
  floor=m[0x9d46]+256*m[0x9d47];floor=m[floor]+256*m[floor+1]+10;doors=m[0x9d51]+256*m[0x9d52];doors=m[doors]
  play=m[0x703b]|m[0x703c]                            # room 0 before the first game: column and door hold loader's rest
  for i in range(0,8 if play else 0,2):
   self.copy(0x9d19+i,floor+(0 if doors&2 else 16)+i);self.copy(0x9d04+i,floor+(16 if doors&1 else 0)+1+i)
  for start,width,rows,count,masked in DRAWINGS:
   for n in range(count):
    if width>1 and start!=0x9d03:fits(start+n*width*rows*(2 if masked else 1),width,rows,masked,'drawing')
  if play and any(m[0xf944:0xf944+148]):
   at=0xf944
   for start,size in((0xf8f8,36),(0xf91c,24),(0xf91c,24),(0xf91c,24),(0xf91c,24),(0xf934,16)):
    for a in range(start,start+size):self.col[at]=self.col[a];at+=1
   fits(0xf944,2,74,False,'column')
  if play and any(m[0xf9d8:0xf9d8+168]):
   image,mask=bytes(m[0xf9d8:0xf9d8+168]),bytes(m[0xf9d8+168:0xf9d8+336]);best=[]
   for n in range(2):
    for turned in range(2):
     at=0xc910+336*n;cells=[(self.col[a],self.dark[a])for a in range(at,at+168)]
     if turned:cells=[(cells[y*3+2-x][0][::-1],int(f'{cells[y*3+2-x][1]:08b}'[::-1],2))for y in range(56)for x in range(3)]
     best.append((sum(1 for i in range(168)for b in range(8)if image[i]&128>>b and not cells[i][0][b]),n,turned,cells))
   miss,_,_,cells=min(best,key=lambda b:b[:3])
   if miss:bad.append(('door',miss))
   for i,(cell,black)in enumerate(cells):
    see=mask[i]&~image[i]&255;black&=~see&~image[i]&255
    self.dark[0xf9d8+i]=black;self.col[0xf9d8+i]=bytes(v if(image[i]|black)&128>>b else 0 for b,v in enumerate(cell))
    self.col[0xf9d8+168+i]=bytes(255 if see&128>>b else 0 for b in range(8))
  self.mono=bytearray(m)
  return bad
 def shown(self):
  """The rectangle at 93E8: x, y, bytes wide, rows, its colours after the panel's style, and dots that break the rule:
  a lit dot has a colour, and a dark one only where the list of dark dots says so."""
  m=self.mem;x=(m[0xa053]-64)*2;y=m[0xa055]-m[0x940b]
  width=(m[0xa052]-m[0xa053])//4;height=m[0xa054]-m[0xa055];rows=[];wrong=[]
  flat={0:1,1:13,2:2}.get(self.style)
  for row in range(height):
   line=b''
   for byte in range(width):
    at=0xb800|((row*6+byte)&255);cell=self.col[at]
    for bit,v in enumerate(cell):
     if bool(v)!=bool((m[at]|self.dark[at])&128>>bit) or v>15 or v==14:wrong.append((x+byte*8+bit,y+row,v))
    line+=cell if flat is None else bytes(flat if v else 0 for v in cell)
   rows.append(line);at=(y+row)*256+x
   if 0<=y+row<192:self.canvas[at:at+len(line)]=line
  return x,y,width,height,rows,wrong
 def flip(self,at,w,h):
  for y in range(h):
   row=b''.join(self.col[at+y*w+i]for i in range(w))[::-1]
   for i in range(w):self.col[at+y*w+i]=row[i*8:i*8+8]
   row=bytes(int(f'{self.mono[at+y*w+i]:08b}'[::-1],2)for i in range(w))[::-1]
   self.mono[at+y*w:at+(y+1)*w]=row
   self.dark[at+y*w:at+(y+1)*w]=bytes(int(f'{self.dark[at+y*w+i]:08b}'[::-1],2)for i in range(w))[::-1]
 def before(self,pc):
  r=self.sim.registers;m=self.mem
  if pc==0x9562:self.style=m[r[12]+5]
  elif pc==0xa0b6:self.style=3
  elif pc==0x7404:self.scheme=r[0];self.count[f'scheme_{r[0]}']+=1
  elif pc==0x9509:self.wiping=True
  elif pc in BLITS:
   width,stride=BLITS[pc];dest=self.w(18);src=self.w(20);mask=self.w(22);height=r[2]
   self.count['masked']+=1
   for y in range(height):
    for x in range(width):
     d=(dest&0xff00)|((dest+y*6+x)&255);s=src+y*stride+x;k=mask+y*stride+x
     old=self.col[d];new=self.col[s];mask_pixels=self.col[k]
     self.col[d]=bytes((old[j]&mask_pixels[j])|new[j] for j in range(8))
     self.mono[d]=(self.mono[d]&self.mono[k])|self.mono[s]
     self.dark[d]=((self.dark[d]&self.mono[k])|self.dark[s])&~self.mono[d]&255
  elif pc in COPIES:
   src=self.w(6)
   if self.mono[src]!=m[src]:
    self.count['mono_mismatch']+=1
    if len(self.error)<20:self.error.append([self.frame_no,hex(pc),hex(src),self.mono[src],m[src]])
   self.copy(self.w(4),src);self.count['screen_copy']+=1
  elif pc==0x9569:
   self.copy(self.w(6),self.w(4))
  elif pc in (0x9e5f,0x9e63,0x9e99,0x9eb0,0x9ebe,0x9ec2):self.copy(self.w(4),self.w(6))
  elif pc in (0x9dfd,0x9e0c,0x9e0e):self.col[self.w(6)]=bytes(8);self.mono[self.w(6)]=self.dark[self.w(6)]=0
  elif pc in(0x76db,0x9d6f,0x81ee):self.copy(self.w(4),self.w(6))
  elif pc==0x8213:
   at=self.w(4);mask=r[3]
   self.col[at]=bytes(v if mask&(128>>i) else 0 for i,v in enumerate(self.col[at]))
   self.mono[at]&=mask;self.dark[at]&=mask
  elif pc==0x821a:
   at=self.w(6);mask=r[3]
   self.col[at]=bytes(v if mask&(128>>i) else 255 for i,v in enumerate(self.col[at]))
   self.mono[at]|=mask^255
  elif pc==0xa33f:
   d=self.w(6);s=self.w(4)
   if d<0xd168:self.col[d]=bytes(a^b for a,b in zip(self.col[d],self.col[s]))   # not the mask's half
   self.mono[d]^=self.mono[s]
  elif pc==0xa279:
   at=self.w(6);self.col[at]=bytes(8);self.mono[at]=r[5];self.dark[at]=0
   if at==0x57ff and self.wiping:self.wiping=False;self.canvas=bytearray(49152)
  elif pc in(0xaecd,0xaf09):
   width=3 if pc==0xaecd else 4
   self.flip(self.w(4),width,r[2]);self.count['mirror']+=1
  elif pc==0x9ece:self.flip(self.w(6),2,r[2]);self.count['floor_mirror']+=1
  elif pc==0x9ef6:
   shift=r[0]*2;width=m[0xada4];height=m[0xa057]
   for half,src in enumerate((self.w(6),self.w(4))):
    dest=0xbf20+half*height*(width+1);pad=255 if half else 0
    for y in range(height):
     row=bytes([pad])*shift+b''.join(self.col[src+y*width+x]for x in range(width))+bytes([pad])*(8-shift)
     for x in range(width+1):self.col[dest+y*(width+1)+x]=row[x*8:x*8+8]
     bits=('1'if half else'0')*shift+''.join(f'{self.mono[src+y*width+x]:08b}'for x in range(width))+('1'if half else'0')*(8-shift)
     for x in range(width+1):self.mono[dest+y*(width+1)+x]=int(bits[x*8:x*8+8],2)
     bits='0'*shift+''.join(f'{self.dark[src+y*width+x]:08b}'for x in range(width))+'0'*(8-shift)
     for x in range(width+1):self.dark[dest+y*(width+1)+x]=int(bits[x*8:x*8+8],2)
   self.count['shift']+=1

FAULTS={'source':"'pixels'",'position':"'pixels'",'refresh':"'registers': [(15",'style':"'pixels'",
        'scheme':"'scheme'",'dark_dot':'dots_without_the_right_colour'}

def _verify(patch,rzx_path,stop=None,collect=0,progress=None):
    p=load_profile()['hooks'];states={}
    SYM={k:int(v,16)for k,v in p['syms'].items()};MAP=[255,255,10,11,4,5,0,1]
    ROWS={pc:(bytes.fromhex(old),label)for pc,old,label in EnhancedPatch.entries}
    MODEL=set(BLITS)|set(COPIES)|{0x9569,0x9e5f,0x9e63,0x9e99,0x9eb0,0x9ebe,0x9ec2,
        0x9dfd,0x9e0c,0x9e0e,0x76db,0x9d6f,0x81ee,0x8213,0x821a,0xa33f,0xa279,
        0xaecd,0xaf09,0x9ece,0x9ef6}
    oracle=None;counts=collections.Counter();pixels=0;checks=0;started=time.monotonic()
    a=b=None;failure=None;broken=getattr(patch,'proof_fault',None)
    # A279 (fill with E) is also its own loop head: the original's taken JR NZ at
    # A27E re-enters it, the patched build never does (the trampoline runs the loop).
    back_edge=False
    def run(m,end,sp):
        for i in range(1600000):
            if m.r[24]==end and m.r[12]==sp:return
            m.sim.opcodes[m.mem[m.r[24]]]()
        raise RuntimeError(('timeout',hex(m.r[24]),hex(end),m.r[12],sp))
    def event(pc,sim):
        nonlocal a,b,pixels,checks,oracle,back_edge
        if oracle is None:
            oracle=Preview(sim,patch.colours,patch.dark);strange=oracle.adopt()
            if strange:raise AssertionError(dict(start='state of the drawings not understood',where=strange[:6]))
        oracle.sim=sim;oracle.mem=sim.memory
        if pc==0xa27e:back_edge=not sim.registers[1]&0x40;return
        entry=not(pc==0xa279 and back_edge)
        if pc==0xa279:back_edge=False
        if pc in ROWS and entry:
            bank=getattr(sim.memory,'o7ffd',0)&7
            entry_map=MAP[:6]+[2*bank,2*bank+1]
            if collect and len(states.get(pc,[]))<collect:
                states.setdefault(pc,[]).append(([bytes(v)for v in sim.memory.banks],list(sim.registers),list(sim.memory)[:16384]))
            counts[f'{pc:04x}']+=1
            regs=list(sim.registers);old,label=ROWS[pc];size=len(old)
            if a is None:
                a=Machine(oracle,False,0,regs);a.nextreg(0x52,10)
                b=Machine(oracle,True,0,regs)
                for n,v in [(7,0)]+[(0x50+i,v)for i,v in enumerate(MAP)]:b.nextreg(n,v)
                if broken=='dark_dot':  # one dark dot of the menu's Heels coloured, inside its mask but not on the list
                    at=next(a for a in range(0xcd30+30,0xcd30+72)if ~(oracle.mono[a]|oracle.mono[a+72]|oracle.dark[a])&255)
                    bit=(~(oracle.mono[at]|oracle.mono[at+72]|oracle.dark[at])&255).bit_length()-1
                    cell=bytearray(oracle.col[at]);cell[7-bit]=5;oracle.col[at]=bytes(cell)
                colour=one_plane(b''.join(oracle.col[0x4000:]))
                for page in range(28,76):b.pages[page]=list(colour[(page-28)*8192:(page-27)*8192])
                for page in range(76,82):b.pages[page]=[0]*8192
                b.pages[26][PALETTES:PALETTES+len(patch.palettes)]=list(patch.palettes)
                for at,key in((0x1000,'mutation'),(DISPLAY,'display')):blob=bytes.fromhex(p[key]);b.pages[26][at:at+len(blob)]=blob
                b.pages[24][0x1738]=0
                if broken=='position':
                    at=SYM['display_copy'];code=bytes(b.pages[26][at:at+20]);i=code.index(bytes.fromhex('D64087'));b.pages[26][at+i+1]=63
                if broken=='refresh':
                    code=bytes.fromhex(p['generic']);i=code.index(bytes.fromhex('3E5B28'));b.pages[24][0x1400+i+1]=90
                if broken=='style':     # grey for what is not owned becomes another colour
                    at=SYM['display_copy'];code=bytes(b.pages[26][at:at+256]);i=code.index(bytes.fromhex('0E0D'));b.pages[26][at+i+1]=12
                if broken=='scheme':    # the first page's palette with one colour of its neighbour
                    b.pages[26][PALETTES+32*10+4]^=8
                if broken=='source':
                    code=bytes.fromhex(p['plot']);i=code.index(bytes.fromhex('2A0A37'));b.pages[24][0xd00+i+1]=0x0c
            clock=b.nr[7]
            for bank in range(8):
                data=list(sim.memory.banks[bank])
                for half in range(2):
                    part=data[half*8192:(half+1)*8192]
                    a.pages[bank*2+half]=part;b.pages[bank*2+half]=part[:]
            a.r[:]=regs;b.r[:]=regs;b.palette=[]
            # This is a per-event proof, not a clock-continuous replay. Supply the
            # original recording's elapsed frame time at the player boundary. The
            # native matrix and beam-driven unit cases independently prove waits.
            b.beam_base=counts['7376']*70908+regs[25];b.beam_t=regs[25]
            # This is a proof event by event, not a run on one clock: an open window gets one line since its last
            # reading, so its wait runs as well. Its length is the unit tests' (pace) and the native measurement's.
            now=(int(b.beam_base//228)-1)%311;held=b.pages[24][0x174e:0x1750]
            if b.pages[24][0x174a]:b.pages[24][0x1740:0x1742]=[now&255,now>>8];b.pages[24][0x1752:0x1754]=held
            # Original code can page outside our hooks. Start each isolated
            # comparison with the recording's actual visible bank.
            for n,v in [(7,clock)]+[(0x50+i,v)for i,v in enumerate(entry_map)]:a.nextreg(n,v)
            for i,v in enumerate(entry_map):b.nextreg(0x50+i,v)
            assert bytes(b.mem[pc:pc+size])==old,(hex(pc),'original changed')
            at=SYM[label];b.mem[pc:pc+size]=[0xc3,at&255,at>>8]+[0]*(size-3)
            end=pc+size;sp=regs[12];expected_clock=clock
            if pc==0x7376:
                # Compare the complete original ISR at every recorded entry,
                # including R and AY writes. Give the reference the same reserved
                # stack as the bridge; only dead foreground-stack writes differ
                # by design. No game RAM is excluded from this comparison.
                end=oracle.mem[sp]+256*oracle.mem[sp+1]
                a.nextreg(0x52,25);a.nextreg(7,0);a.r[12]=0x5fee
                a.mem[0x5fee:0x5ff0]=[end&255,end>>8]
                a.ay.clear();b.ay.clear();a.ay_clocks.clear();b.ay_clocks.clear()
                run(a,end,0x5ff0);run(b,end,sp+2)
                a.r[12]=sp+2;a.nextreg(0x52,10)
                rd=[(i,a.r[i],b.r[i])for i in hooklib.CMP_R if a.r[i]!=b.r[i]]
                b.mem[pc:pc+size]=old
                md=[page for page in range(16)if a.pages[page]!=b.pages[page]]
                if rd or md or b.mem.mapping!=a.mem.mapping or b.nr[7]!=clock or a.ay!=b.ay or a.ay_clocks!=b.ay_clocks:
                    raise AssertionError(dict(pc=hex(pc),label=label,registers=rd,ram_pages=md,
                                              mapping=[a.mem.mapping,b.mem.mapping],clock=[clock,b.nr[7]],ay_equal=a.ay==b.ay,
                                              ay_clocks=[a.ay_clocks[:4],b.ay_clocks[:4]]))
                checks+=1
                return
            if pc in(0xaecd,0xaf09):sp-=4
            if pc==0x9ece:sp-=2
            if pc in(0x81ee,0x9f36):sp+=2
            if pc in(0xa339,0xa279,0x76db,0x9d6d,0x9eae,0x9ebc):
                end=oracle.mem[sp]+256*oracle.mem[sp+1];sp+=2
            if pc==0x820d:end=0x8224
            if pc in(0x9ef6,0xa0b6):expected_clock=3
            if pc==0x9f36:expected_clock=b.pages[24][0x1735]
            if pc==0x93e8 and b.pages[24][0x1736]:expected_clock=b.pages[24][0x1737]
            run(a,end,sp);run(b,end,sp)
            rd=[(i,a.r[i],b.r[i])for i in hooklib.CMP_R if a.r[i]!=b.r[i]]
            for i,v in enumerate(old):b.pages[entry_map[pc>>13]][(pc&8191)+i]=v
            md=[page for page in range(16)if a.pages[page]!=b.pages[page]]
            if rd or md or b.mem.mapping!=entry_map or b.nr[7]!=expected_clock:
                raise AssertionError(dict(pc=hex(pc),label=label,registers=rd,ram_pages=md,
                                          mapping=b.mem.mapping,clock=[expected_clock,b.nr[7]]))
            if pc==0x93e8:
                x,y,width,height,rows,wrong=oracle.shown()
                if wrong:raise AssertionError(dict(pc=hex(pc),label=label,rectangle=[x,y,width,height],
                                                   dots_without_the_right_colour=wrong[:12]))
                mismatch=[]
                for row in range(height):
                    for i,want in enumerate(rows[row]):
                        dest=(y+row)*256+x+i;got=b.pages[76+dest//8192][dest%8192]
                        if got!=want and len(mismatch)<12:mismatch.append((x+i,y+row,got,want))
                        pixels+=1
                if mismatch:raise AssertionError(dict(pc=hex(pc),label=label,rectangle=[x,y,width,height],pixels=mismatch))
            if pc==0x7404:
                at=32*regs[0]
                want=[(0x43,0x10),(0x40,0)]+[(0x44,v)for v in patch.palettes[at:at+32]]
                if regs[0]>=SCHEMES or b.palette!=want:
                    raise AssertionError(dict(pc=hex(pc),label=label,scheme=regs[0],palette=b.palette[:6]))
            if pc==0x9509 and b.palette!=[(0x15,8)]:raise AssertionError(dict(pc=hex(pc),label=label,sent=b.palette))
            if pc==0xa279 and regs[6]==0x40 and (regs[2],regs[3])==(0x18,0) and (
                    b.palette!=[(0x15,0)] or any(any(b.pages[page])for page in range(76,82))):
                raise AssertionError(dict(pc=hex(pc),label=label,wipe='picture not cleared',sent=b.palette))
            checks+=1
            if progress and checks%1000==0:progress(f'hooks {checks}; pixels {pixels}; {time.monotonic()-started:.0f}s')
        if pc in MODEL or pc in(0x9562,0xa0b6,0x7404,0x9509):oracle.before(pc)

    try:
        frames,desync=rzx.trace(str(rzx_path),set(ROWS)|MODEL|{0xa27e},event,stop=stop)
        if desync:failure=desync
    except Exception as exc:
        frames=None;failure=repr(exc)
    counts['frames']=frames or 0;counts['pixels']=pixels;counts['hook_checks']=checks
    examples=[]
    if failure:counts['comparison!']+=1;examples.append(failure)
    return (counts,examples,states)if collect else(counts,examples)


def _unit_tests(patch,states,neg=None):
    """Unreached reverse-copy and fill-with-E callers, all clocks/IFFs, source/refresh/old-site controls."""
    from types import SimpleNamespace
    import itertools
    counts=collections.Counter()
    captured=next((v[0]for v in states.values()if v),None)
    if captured is None:return collections.Counter({'missing_state!':1})
    banks,regs,rom=captured
    class Memory(list):pass
    mem=Memory(rom+list(banks[5])+list(banks[2])+list(banks[0]));mem.banks=banks
    source=SimpleNamespace(mem=mem)
    p=load_profile()['hooks'];syms={k:int(v,16)for k,v in p['syms'].items()}
    mapping=[255,255,10,11,4,5,0,1]
    cases=[(clock,iff,n,None)for clock,iff,n in itertools.product(range(4),(0,1),(1,2,16,257))]
    cases += [(0,1,16,'source'),(0,1,16,'refresh')]
    for clock,iff,n,fault in cases:
        r=list(regs);r[24]=0x76db;r[12]=0xff80;r[26]=iff;r[15]=255;r[25]=0
        r[2]=n>>8;r[3]=n&255;r[6]=0xc1;r[7]=0x0a;r[4]=0xd2;r[5]=0x03
        a=Machine(source,False,clock,r);a.nextreg(0x52,10)
        b=Machine(source,True,clock,r)
        for k,v in [(7,clock)]+[(0x50+i,v)for i,v in enumerate(mapping)]:b.nextreg(k,v)
        for m in(a,b):m.mem[0xff80:0xff82]=[0x00,0x80]
        for page in range(28,76):b.pages[page]=[(page*11+i*7)&255 for i in range(8192)]
        initial=bytes(v for page in range(28,76)for v in b.pages[page])
        for at,key in((0x1000,'mutation'),(DISPLAY,'display')):blob=bytes.fromhex(p[key]);b.pages[26][at:at+len(blob)]=blob
        if fault=='source':
            # Damage the source pixel bank only; the independently retained
            # expected canvas must still detect it.
            off=(0xc10a-0x4000)*8;b.pages[28+off//8192][off%8192]^=1
        if fault=='refresh':
            code=bytes.fromhex(p['generic']);i=code.index(bytes.fromhex('3E5B28'));b.pages[24][0x1400+i+1]=90
        at=syms['h_copy_backward'];old=list(b.mem[0x76db:0x76de]);b.mem[0x76db:0x76de]=[0xc3,at&255,at>>8]
        for m in(a,b):m.run(0x8000,0xff82)
        b.mem[0x76db:0x76de]=old
        expected=bytearray(initial)
        for i in range(n):
            d=(0xd203-i-0x4000)*8;s=(0xc10a-i-0x4000)*8;expected[d:d+8]=initial[s:s+8]
        actual=bytes(v for page in range(28,76)for v in b.pages[page])
        mismatch=any(a.r[i]!=b.r[i]for i in hooklib.CMP_R)or any(a.pages[i]!=b.pages[i]for i in range(16))
        mismatch |= b.mem.mapping!=mapping or b.nr[7]!=clock or actual!=expected
        if fault:counts['negative_'+fault+(''if mismatch else'!')]+=1
        else:counts['backward'+('!'if mismatch else'')]+=1
    # Zero fill A277 (LD E,0) falls into fill-with-E A279; key redefinition calls A279
    # with E=FF at 762B, which no recording reaches. One hook at A279 serves both.
    # Controls: the old A277 site (its JP's high byte became A279) and the old
    # trampoline that set E=0 itself; each must fail the E=FF fill.
    # The old trampoline: this one with its LD E,0 back ahead of the loop body.
    loops=bytes.fromhex(p['loops']);start=syms['h_clear']-0x2f00
    body=loops.index(bytes.fromhex('73230B78B120F900C9'),start)
    old_trampoline=loops[start:body]+bytes.fromhex('1E00')+loops[body:body+9]
    fills=[(clock,entry,e,n,None)for clock in range(4)for entry,e in((0xa279,0xff),(0xa277,0xff),(0xa279,0x5a))for n in(1,9,257)]
    fills+=[(0,0xa279,0xff,9,'old_site'),(0,0xa279,0xff,9,'old_trampoline')]
    for clock,entry,e,n,fault in fills:
        hl=0xbf20 if n<256 else 0xbe00
        r=list(regs);r[24]=entry;r[12]=0xff80;r[26]=1;r[15]=255;r[25]=0
        r[2]=n>>8;r[3]=n&255;r[6]=hl>>8;r[7]=hl&255;r[5]=e
        a=Machine(source,False,clock,r);a.nextreg(0x52,10)
        b=Machine(source,True,clock,r)
        for k,v in [(7,clock)]+[(0x50+i,v)for i,v in enumerate(mapping)]:b.nextreg(k,v)
        for m in(a,b):m.mem[0xff80:0xff82]=[0x00,0x80];m.mem[hl:hl+n]=[0x33]*n
        for page in range(28,76):b.pages[page]=[(page*11+i*7)&255 for i in range(8192)]
        initial=bytes(v for page in range(28,76)for v in b.pages[page])
        for at,key in((0x1000,'mutation'),(DISPLAY,'display')):blob=bytes.fromhex(p[key]);b.pages[26][at:at+len(blob)]=blob
        site=0xa277 if fault=='old_site' else 0xa279
        if fault:   # the ROM-slot copy runs after the hook's NEXTREG 0x51,255; page 24 before it
            for where,code in((0x2f00+start,b.mem.rom),(0x0f00+start,b.pages[24])):code[where:where+len(old_trampoline)]=list(old_trampoline)
        at=syms['h_clear'];old=list(b.mem[site:site+3]);b.mem[site:site+3]=[0xc3,at&255,at>>8]
        for m in(a,b):m.run(0x8000,0xff82)
        b.mem[site:site+3]=old
        want=0 if entry==0xa277 else e
        expected=bytearray(initial);off=(hl-0x4000)*8;expected[off:off+8*n]=bytes(8*n)
        actual=bytes(v for page in range(28,76)for v in b.pages[page])
        mismatch=any(a.r[i]!=b.r[i]for i in hooklib.CMP_R)or any(a.pages[i]!=b.pages[i]for i in range(16))
        mismatch|=list(b.mem[hl:hl+n])!=[want]*n or list(a.mem[hl:hl+n])!=[want]*n
        mismatch|=b.mem.mapping!=mapping or b.nr[7]!=clock or actual!=expected
        if fault:counts['negative_'+fault+(''if mismatch else'!')]+=1
        else:counts['fill'+('!'if mismatch else'')]+=1
    # The scheme hook with every scheme the game has, at every clock: its 16 colours sent, nothing of the game changed.
    for clock,scheme in itertools.product(range(4),range(SCHEMES)):
        r=list(regs);r[24]=0x7404;r[12]=0xff80;r[0]=scheme
        a=Machine(source,False,clock,r);a.nextreg(0x52,10)
        b=Machine(source,True,clock,r)
        for k,v in [(7,clock)]+[(0x50+i,v)for i,v in enumerate(mapping)]:b.nextreg(k,v)
        for m in(a,b):m.palette=[]
        for at,key in((0x1000,'mutation'),(DISPLAY,'display')):blob=bytes.fromhex(p[key]);b.pages[26][at:at+len(blob)]=blob
        b.pages[26][PALETTES:PALETTES+len(patch.palettes)]=list(patch.palettes)
        at=syms['h_scheme'];old=list(b.mem[0x7404:0x7407]);b.mem[0x7404:0x7407]=[0xc3,at&255,at>>8]
        for m in(a,b):m.run(0x7407,0xff80)
        b.mem[0x7404:0x7407]=old
        mismatch=any(a.r[i]!=b.r[i]for i in hooklib.CMP_R)or any(a.pages[i]!=b.pages[i]for i in range(16))
        mismatch|=b.mem.mapping!=mapping or b.nr[7]!=clock
        mismatch|=b.palette!=[(0x43,0x10),(0x40,0)]+[(0x44,v)for v in patch.palettes[32*scheme:32*scheme+32]]
        counts['scheme'+('!'if mismatch else'')]+=1
    for name,good in pace_cases(source,regs,p,syms,mapping):counts[name+(''if good else'!')]+=1
    # The colour set against the game's drawings, and four sets that must be refused.
    # From the snapshot: in a recording some figures are turned round already.
    memory=patch.memory
    counts['colour_set'+('!'if check_colours(patch.colours,memory,patch.dark)else'')]+=1
    first=0xcd30+34;see=next((a,b)for a in range(first,0xd000)for b in range(8)if patch.colours[(a+72-0x4000)*8+b]==255)
    lit=next((a,b)for a in range(first,0xd000)for b in range(8)if memory[a]&128>>b)
    black=next((a,b)for a in range(first,0xd000)for b in range(8)if not(memory[a]|memory[a+72]|patch.dark.get(a,0))&128>>b)
    for name,(a,b),value,listed in(('dot_outside_mask',see,5,True),('dark_dot_not_listed',black,5,False),
                                   ('lit_dot_without_colour',lit,0,False),('dot_outside_drawings',(0x6000,0),5,False)):
        wrong=bytearray(patch.colours);wrong[(a-0x4000)*8+b]=value;dark=dict(patch.dark)
        if listed:dark[a]=dark.get(a,0)|128>>b
        counts['negative_'+name+(''if check_colours(bytes(wrong),memory,dark)else'!')]+=1
    return counts


TRACE=0
def pace_cases(source,regs,p,syms,mapping):
    """The two parts of the game's code that run at 28 MHz must end when the original's would have, whatever the hooks
    took: every shift the game has, and a composing of a given length; each once more with the wait's target wrong."""
    def machine(r,old,sites):
        m=Machine(source,not old,0,r);m.nextreg(0x52,10)
        for k,v in [(7,0)]+[(0x50+i,v)for i,v in enumerate(mapping)]:m.nextreg(k,v)
        for at,key in((0x1000,'mutation'),(DISPLAY,'display')):
            blob=bytes.fromhex(p[key]);m.pages[26][at:at+len(blob)]=blob
        for page in range(28,82):m.pages[page]=[0]*8192
        m.beam_base=0;m.beam_t=r[25]
        for site,label,size in()if old else sites:
            at=syms[label];m.mem[site:site+size]=[0xc3,at&255,at>>8]+[0]*(size-3)
        return m
    def go(m,end):
        for _ in range(400000):
            if m.r[24]==end:return
            m.sim.opcodes[m.mem[m.r[24]]]()
        raise RuntimeError(('timeout',hex(m.r[24]),hex(end)))
    def real(m):return m.beam_base+(m.r[25]-m.beam_t)/(1<<m.nr[7])
    for width,amount,rows,wrong in[(w,a,n,0)for w in(3,4)for a in(1,2,3)for n in(4,15,24)]+[(3,1,24,1)]:
        r=list(regs);r[24]=0x9ef6;r[12]=0xff80;r[26]=0;r[25]=0;r[0]=amount
        r[6]=0xcd;r[7]=0x30;r[4]=0xcd;r[5]=0x30+3
        old=machine(r,True,());new=machine(r,False,((0x9ef6,'h_shift',3),(0x9f36,'h_shift_done',3)))
        if wrong:
            blob=bytes(new.pages[26]);i=blob.index(bytes((124,103,149,125)));new.pages[26][i]=62
        for m in(old,new):m.mem[0xada4]=width;m.mem[0xa057]=rows;go(m,0x9f39)
        late=(real(new)-real(old))/228
        if TRACE:print('shift',width,amount,rows,wrong,round(real(old)),round(late,2))
        yield('negative_shift_time',abs(late)>8)if wrong else('shift_time',abs(late)<=4)
    first=None
    for lines,wrong in((12,0),(40,0),(90,0),(40,1)):
        r=list(regs);r[24]=0xa0b6;r[12]=0xff80;r[26]=0;r[25]=0;r[4]=72;r[5]=96
        new=machine(r,False,((0xa0b6,'h_render_begin',4),(0x93e8,'h_display_copy',3)))
        for at,v in((0xa052,96),(0xa053,72),(0x940b,72)):new.mem[at]=v
        if wrong:
            blob=bytes(new.pages[26]);i=blob.index(bytes((0x4f,0x3e,RENDER_K)));new.pages[26][i+2]=52
        go(new,0xa0ba);new.beam_base+=228*lines;new.r[24]=0x93e8;go(new,0x93eb)
        late=real(new)/228-lines*RENDER_K/16
        if first is None:first=late     # the ends' time, constant: here without the memory waits of the machine
        late-=first
        if TRACE:print('composing',lines,wrong,round(late,2))
        yield('negative_composing_time',abs(late)>12)if wrong else('composing_time',abs(late)<=2)


def room_schemes(memory):
    """{room: scheme}, read from the game's two packed room lists: size, 12 bits of number, 3 of size, 3 of scheme."""
    rooms={}
    for at in(0x5C71,0x6B16):
        while memory[at]:
            bits=int.from_bytes(bytes(memory[at+1:at+4]),'big')
            rooms[bits>>12<<4]=bits>>6&7
            at+=memory[at]+1
    return rooms


def rooms_check(patch,z80,progress=None):
    """Every room of the game drawn by the original code from a new game, the model beside it: the room's own scheme is
    the last one set, it is one of the eight, and every dot follows the colour rule. -> (counts, problems)"""
    from skoolkit.simulator import Simulator
    from skoolkit.snapshot import Snapshot
    from skoolkit.simutils import from_snapshot
    sim=from_snapshot(Simulator,Snapshot.get(str(z80)));m=sim.memory;r=sim.registers
    model=Preview(sim,patch.colours,patch.dark);counts=collections.Counter();bad=[]
    events=set(BLITS)|set(COPIES)|{0x9569,0x9e5f,0x9e63,0x9e99,0x9eb0,0x9ebe,0x9ec2,0x9dfd,0x9e0c,0x9e0e,0x76db,0x9d6f,
        0x81ee,0x8213,0x821a,0xa33f,0xa279,0xaecd,0xaf09,0x9ece,0x9ef6,0x9562,0xa0b6,0x7404,0x9509}
    m[0x940b]=0x48                      # the snapshot stopped inside the panel's drawing
    m[0x9675]=0xc9                      # no sound here: it only pages a bank and returns
    def go(pc,end):
        r[24]=pc;r[12]=0xfff4;wrong=[]
        for n in range(4000000):
            pc=r[24]
            if pc==end:return wrong
            if pc==0x93e8:wrong+=model.shown()[5]
            elif pc in events:model.before(pc)
            sim.opcodes[m[pc]]()
        raise RuntimeError(f'no end at {end:04X}')
    schemes=room_schemes(bytearray(m))
    go(0x7051,0x7054)                   # a new game's state
    start=([bytes(b)for b in m.banks],list(r),list(model.col),bytes(model.mono),bytes(model.dark))
    for room,scheme in schemes.items():
        for bank,data in zip(m.banks,start[0]):bank[:]=data
        r[:]=start[1];model.col=list(start[2]);model.mono=bytearray(start[3]);model.dark=bytearray(start[4]);model.scheme=None
        m[0x703b]=room&255;m[0x703c]=room>>8
        wrong=go(0x7064,0x706b)         # enter the room, up to the main loop
        counts['rooms']+=1;counts[f'scheme_{model.scheme}']+=1
        if model.scheme!=scheme or not 0<=scheme<8:bad.append((hex(room),'scheme',model.scheme,'list',scheme))
        if wrong:bad.append((hex(room),'dots',wrong[:4]))
        if progress and counts['rooms']%100==0:progress(f"rooms {counts['rooms']}")
    if counts['rooms']!=301:bad.append(('rooms',counts['rooms']))
    return counts,bad


if __name__ == '__main__':
    main()
