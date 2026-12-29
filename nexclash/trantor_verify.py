"""Paired native composer calls and an independent original-game pixel oracle."""
import ctypes as ct
from collections import Counter
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

import numpy as np

from . import rzx
from .build import rom48
from .nxc import nex_banks
from .trantor import Drawing, OwnershipPatch, PARTICLES, PLAYER, SHIELD, nibble

# Full calls, or the two sides of a publication so the actual new picture
# can be inspected before the game restores its logical back buffer.
SEGMENTS = {0xea36:0xea7a, 0xea7a:0xeaeb, 0xeaeb:0xeaee, 0xe288:0xe28e,
            0xe2a8:0xe2ab, 0xe2b3:0xe2b9, 0xe2b9:0xe2bc, 0xe62d:0xe633,
            0xe633:0xe636, 0xd597:0xd59a, 0xd5da:0xd607, 0xd5b6:0xd5b9,
            0xe63c:0xe640, 0xe2f2:0xe33a, 0xd02d:0xd058,
            0xcdcf:0xcdee, 0xce46:0xce65}
FONT_CALLS = {0xd775, 0xe222, 0xe231, 0xe249, 0xe3f2, 0xe42a, 0xe4ef, 0xe944}
ROM_CALLS = FONT_CALLS | {0xe482}
PRESENT = {0xea7a, 0xe28e, 0xe2b9, 0xe633, 0xd607}
RETIRE = {0xd5b9, 0xe640, 0xe33a}
PIXELS = slice(0x6400, 0x7400)
SITES = {0xd24a, 0xd2a7, 0xd306, 0xd328, 0xeb75, 0xde1b, 0xec1a, 0xeb11,
         0xd5f7, 0xd53a, 0xd5ac} | {0xe474,0xe496} | ROM_CALLS | SEGMENTS.keys() | set(SEGMENTS.values())


def word(memory, address):
    return memory[address] | memory[address+1] << 8


class Machine:
    def __init__(self, library, image, sites=()):
        self.lib = ct.CDLL(str(library))
        self.lib.nx_load.restype = ct.c_char_p
        self.lib.nx_load.argtypes = [ct.c_char_p, ct.c_size_t]
        error = self.lib.nx_load(image, len(image))
        if error or not self.lib.tr_run(0x700d, 900000):
            raise ValueError(f'Trantor NEX failed to reach its entry: {error}')
        if not sites:
            self.lib.tr_stock(rom48())
        self.sites = sites
        banks = nex_banks(image)
        for pc, old, new in sites:
            bank = banks[0 if pc >= 0xc000 else 5]
            if bank[pc%16384:pc%16384+len(new)] != new:
                raise ValueError(f'patch site {pc:04x} differs in the built NEX')

    def run(self, state, end, ending=False):
        memory = bytearray(state.memory)
        for pc, old, new in self.sites:
            # The packed recording installed the low opening code before play.
            # Its addresses become writable game buffers after the opening.
            if pc < 0xc000:
                continue
            if memory[pc:pc+len(old)] != old:
                raise ValueError(f'recording differs at patch site {pc:04x}')
            memory[pc:pc+len(old)] = new
        self.lib.tr_set_game(bytes(memory), (ct.c_uint*32)(*state.registers))
        if ending and self.sites:
            self.lib.tr_ending_map()
        if not self.lib.tr_run(end, 5000000):
            raise ValueError(f'call from {state.registers[24]:04x} did not reach {end:04x}')
        regs = (ct.c_ushort*24)()
        self.lib.tr_registers(regs)
        screen = ct.create_string_buffer(6912)
        self.lib.tr_screen(screen)
        return bytes(regs), screen.raw


class Replay:
    def __init__(self, original, build):
        self.original = original
        self.build = build
        self.draw = Drawing()
        self.colours = np.array([0] + [15]*8)
        self.ink = np.array([nibble(a, True) for a in range(256)])
        self.paper = np.array([nibble(a, False) for a in range(256)])
        self.active = False
        self.end = None
        self.count = Counter()
        self.negative_checked = False

    def picture(self, memory):
        raw = ct.create_string_buffer(640+16384)
        self.build.lib.tr_sprites(raw)
        data = np.frombuffer(raw.raw, dtype=np.uint8)
        tags = np.asarray(self.draw.live.rows[PIXELS], dtype=np.uint16).reshape(128,256)
        owners = tags >> 8
        bits = tags & 1
        cells = np.asarray(memory[0x6100:0x6300], dtype=np.uint8)
        attrs = cells.reshape(16,32).repeat(8, axis=0).repeat(8, axis=1)
        pixels = np.where(owners, np.where(bits, self.colours[owners], 1), 0)
        pixels = np.where(owners == PARTICLES, np.where(bits, self.ink[attrs], self.paper[attrs]), pixels)
        actual = np.zeros((128,256), dtype=np.uint8)
        for slot, sprite in enumerate(data[:640].reshape(128,5)):
            xlo, ypos, xhi, flags, mode = map(int,sprite)
            if not flags & 128:
                continue
            x = xlo + (xhi & 1)*256 - 32
            y = ypos - 96
            pattern = (flags & 63)*2 + ((mode >> 6)&1)
            if (x,y,pattern) != (16*(slot%16),16*(slot//16),slot) or not mode & 128:
                raise ValueError(f'unexpected position or mode in sprite slot {slot}')
            b = data[640+128*pattern:640+128*(pattern+1)]
            tile = np.stack((b>>4, b&15), axis=1).reshape(16,16)
            if not tile.any():
                raise ValueError(f'stale visible slot {slot}')
            actual[y:y+16,x:x+16] = tile
        if not np.array_equal(actual, pixels):
            y,x = np.argwhere(actual != pixels)[0]
            raise ValueError(f'sprite pixel ({x},{y}) is {actual[y,x]}, expected {pixels[y,x]}')
        shadow = ct.create_string_buffer(6912)
        self.build.lib.tr_shadow(shadow)
        screen = shadow.raw
        if screen[0x1900:0x1b00] != self.attributes:
            raise ValueError('shadow scenery attributes differ from native')
        rows = [32*(y&192) + 256*(y&7) + 4*(y&56) for y in range(64,192)]
        if b''.join(screen[i:i+32] for i in rows) != self.bitmap:
            raise ValueError('shadow playfield differs from native')
        self.count.update(pictures=1, pixels=pixels.size)

    def event(self, pc, state):
        mem, r = state.memory, state.registers
        if mem[0xd53a] != 0xd9 or mem[0xd53b] != 0x21:
            return
        if pc in (0xe474,0xe496):
            end = 0xe479 if pc==0xe474 else 0xe499
            if self.original.run(state,end) != self.build.run(state,end,ending=(pc==0xe496)):
                raise ValueError('ending ROM switch changed game state')
            if self.build.lib.tr_map() != (0x90 if pc==0xe474 else 0x80):
                raise ValueError('ending ROM switch failed')
            self.count['ending ROM switches'] += 1
        if pc in ROM_CALLS:
            if self.original.run(state,pc+3) != self.build.run(state,pc+3,ending=(pc==0xe482)):
                raise ValueError(f'ending or glyph pixel bytes differ at {pc:04x}, frame {state.tracer.frame_index}, source {r[6]*256+r[7]:04x}')
            self.count['ending strips' if pc == 0xe482 else 'glyph calls'] += 1
            return
        if pc in (0xea36, 0xd597, 0xe288, 0xe62d):
            self.active = True
        if not self.active:
            return
        hl, de, ix = (r[i]*256+r[i+1] for i in (6,4,8))
        if pc == 0xea36:
            self.scenery = bytes(mem[0x6100:0x6300])
        elif pc == 0xeb75:
            self.large = 2 + (ix-0xfbb8)//14
            self.colours[self.large] = nibble(mem[0xeefb+5*mem[ix+10]], True)
        elif pc in (0xd24a,0xd2a7):
            mirror = pc == 0xd2a7
            owner = self.large if word(mem,r[12]) in (0xebb4,0xebc0) else PLAYER
            self.draw.masked(mem, hl-4*mirror, ix, mirror, owner)
        elif pc == 0xd306:
            self.draw.save_under(hl,de)
        elif pc == 0xd328:
            self.draw.save_under(de,hl,True)
        elif pc in (0xec1a,0xde1b):
            owner = PARTICLES if pc == 0xde1b else 2+(ix-0xfbb8)//14
            if owner != PARTICLES:
                self.colours[owner] = nibble(mem[0xec62], True)
            self.draw.toggle(hl,r[0],mem[hl],owner)
        elif pc == 0xeb11:
            self.draw.live.plot(hl,r[0],r[0],SHIELD,1,0)
        elif pc == 0xd5f7:
            self.draw.wipe(hl,r[4])
        elif pc == 0xd5ac:
            self.draw.live.rows[PIXELS] = self.visible_owners
        elif pc == 0xd53a:
            self.visible_owners = self.draw.live.rows[PIXELS]
            self.bitmap = bytes(mem[PIXELS])
            self.attributes = self.scenery if word(mem,r[12]) == 0xea7a else bytes(mem[0x6100:0x6300])
        if pc == self.end:
            if pc in PRESENT:
                self.picture(mem)
                if not self.negative_checked and self.build.lib.tr_corrupt_sprite():
                    try:
                        self.picture(mem)
                    except ValueError as exc:
                        if 'sprite pixel' not in str(exc) and 'stale visible slot' not in str(exc):
                            raise
                    else:
                        raise ValueError('corrupt hardware pattern escaped pixel comparison')
                    self.build.lib.tr_corrupt_sprite()
                    self.negative_checked = True
                    self.count['corrupt pattern detected'] += 1
            if pc in RETIRE:
                self.draw = Drawing()
                self.count['retirements'] += 1
            self.end = None
        if pc in SEGMENTS:
            self.end = SEGMENTS[pc]
            if self.original.run(state,self.end) != self.build.run(state,self.end):
                raise ValueError(f'native registers or logical screen at {pc:04x}, frame {state.tracer.frame_index}')
            self.count['paired segments'] += 1


def replay(plain, sprites, recording, stop=None, negative=True):
    # Only compile the pinned maintainer fixture. Recordings may come from a player.
    recording = Path(recording)
    fixture = recording.with_name('overspec-classic-00f286f.zip')
    if not fixture.is_file():
        raise ValueError(f'Trantor verification needs the maintainer fixture {fixture.name} beside the recording')
    archive = fixture.read_bytes()
    if sha256(archive).hexdigest() != 'f72af70fd2da8aa5b385d21406d29d03a53768bcc632e80bdf82d25bae1111d7':
        raise ValueError('Trantor verifier source checksum differs')
    bridge = Path(__file__).resolve().parents[1]/'tools/probes/trantor_verify.c'
    # (Windows cannot delete the compiled core while it is loaded: that is no failed check)
    with tempfile.TemporaryDirectory(prefix='trantor_verify_', ignore_cleanup_errors=True) as tmp:
        source = Path(tmp)/'classic'
        with zipfile.ZipFile(BytesIO(archive)) as z:
            z.extractall(source)
        base = Path(tmp)/'original.so'
        subprocess.run(['cc','-shared','-fPIC','-O2','-I'+str(source),str(bridge),'-o',str(base),'-lm','-lz'],check=True)
        patched = Path(tmp)/'sprites.so'
        shutil.copyfile(base, patched)
        audit = Replay(Machine(base, Path(plain).read_bytes()),
                       Machine(patched, Path(sprites).read_bytes(), OwnershipPatch(True,1).sites))
        audit.negative_checked = not negative
        if recording.name == 'trantor_contact.rzx':
            # This continuation starts on the live game screen at archive frame
            # 9540. Replay the prefix to reconstruct the private display state.
            n, error = rzx.trace(str(recording.with_name('trantor.rzx')), SITES, audit.event, stop=9540)
            if error or n != 9540:
                raise ValueError(f'contact prefix failed at {n}: {error}')
            audit.count.clear()
            audit.negative_checked = not negative
        n, error = rzx.trace(str(recording), SITES, audit.event, stop=stop)
        if error:
            raise ValueError(f'replay stopped at {n}: {error}')
        if recording.name == 'trantor.rzx' and stop is None:
            from .trantor_stream import ending
            stream = ending(sprites,recording,Path(source),bridge.parent)
            audit.count['continuous ending strips'] = stream['strips']
            audit.count['recorded interrupts'] = stream['interrupts']
            if stream['wrong_bytes']:
                audit.count['continuous ending bytes!'] = stream['wrong_bytes']
        audit.count['frames'] = n
        return audit.count
