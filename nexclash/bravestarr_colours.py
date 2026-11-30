"""Colour sheet keys address bytes of the unpacked, unmirrored masked graphics."""
import hashlib
import json
from pathlib import Path

from skoolkit import CSimulator
from skoolkit.pagingtracer import Memory
from skoolkit.simutils import from_memory

from . import bravestarr_atlas as atlas, coloursheet
from .recolour import banks as nex_banks, splice

PALETTE = [0,0,2,160,162,20,22,180,182,3,224,227,28,31,252,255]
PACKED_RAM = 'c8036baa01b46a206325069c6448b3ee1ea4fa323d89aa7ad04cafb9e49f1b26'


def nex_peek(nex):
    from . import bravestarr
    banks = nex_banks(nex)
    hooks = bravestarr.load_profile()['hooks']
    extension = bytes.fromhex(hooks['render'])
    if banks.get(10,b'')[0x2200:0x2201+len(extension)] != b'\x02'+extension:
        raise ValueError('expected a BraveStarr sprite build')
    original = bytearray(banks[5])
    original[0x1dad] = 0xc8
    banks[5] = original
    if hashlib.sha256(b''.join(banks[n] for n in range(8))).hexdigest() != PACKED_RAM:
        raise ValueError('unrecognised retail graphics source')
    # The unpacker runs entirely in banks 5/2/0. These are the packed retail
    # register values at $5BAD. Return its graphics before the installer runs.
    memory = Memory([list(banks[n]) for n in range(8)], 16, '128K')
    registers = {'PC':0x5bad, 'SP':0xe204, 'IX':0x8841, 'IY':0x5c3a,
                 'A':206, 'F':146, 'BC':0x0903, 'DE':0xd7d8, 'HL':0x836a,
                 'I':63, 'R':188, '^A':0, '^F':66, '^BC':0x0808, '^DE':0x07e0, '^HL':0x2758}
    sim = from_memory(CSimulator, memory, registers, {'im':1,'iff':0}, {})
    sim.run(stop=0xc800)
    return sim.memory.__getitem__


def colour_identity(peek):
    poses = tuple(atlas.shapes())
    source = bytes(peek(p+i) for p,h,w in poses for i in range(2*h*w))
    return dict(schema=1, game='bravestarr', engine='bravestarr',
                keys='bravestarr-1: unpacked image byte, MSB on the left',
                inputs=hashlib.md5(source).hexdigest(),
                geometry=hashlib.md5(json.dumps(poses).encode()).hexdigest())


def recolour(nex, cmap):
    peek = nex_peek(nex)
    new = atlas.build(peek, cmap)
    result, changed = splice(nex, new)
    return result, {'banks changed':changed}


def sheets(target, directory):
    from . import bravestarr
    read = bravestarr.unpack(target).memory.__getitem__
    figures = []
    for address,height,width in atlas.shapes():
        pixels, entries = [], {}
        for row in range(height):
            for col in range(width):
                mask = read(address+row*width+col)
                addr = address+(height+row)*width+col
                ink = read(addr)
                key = f'{addr:04X}'
                entries[key] = [ink,mask]
                for bit in range(8):
                    flag = 128 >> bit
                    code = 1 if ink & flag else 0 if mask & flag else 2
                    if code:
                        pixels.append((col*8+bit,row,key,bit,code,
                                       1 if code==1 else atlas.figure_paper(height)))
        if pixels:
            part = dict(id=address,w=8*width,h=height,dx=0,dy=0,dmir=0,
                        pixels=pixels,entries=entries)
            figures.append(dict(group='Masked poses',count=1,parts=[part]))
    directory = Path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    for suffix in ('PAINTING_SPRITES','REFERENCE_ALL_SPRITES'):
        name = directory/('BraveStarr_'+suffix)
        coloursheet.write(figures,str(name)+'.png',str(name)+'_layout.json',
                          coloursheet.palette_rgb(PALETTE),bravestarr.load_colours(),
                          identity=colour_identity(read))
    return len(figures)
