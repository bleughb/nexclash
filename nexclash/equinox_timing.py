"""Price Equinox calls on the 48K bus, at eight-line raster intervals.

The table is an experimental limiter target. Its representative positions and
line bins can be tested against individual native calls at their actual phase.
"""
from array import array
from functools import lru_cache

from skoolkit import CCMIOSimulator
from .hooklib import lines16


@lru_cache(maxsize=1)
def price_banks(memory):
    sim = CCMIOSimulator(bytearray(memory), {}, config={'int_active': 0})
    r = sim.registers
    initial = array(r.typecode, r)
    work = bytearray(32768)
    for index in range(201):
        image = bytearray(memory)
        sp = 0xfb00
        image[sp:sp+2] = b'\x80\x70'
        entry, leave = 0xcab3, 0x7080
        regs = array(r.typecode, initial)
        regs[12] = sp
        if index < 192:
            rows = (8,16,32)[index//64]
            image[0xcc66] = rows
            regs[0] = 6
            regs[2:8] = array(r.typecode, (112+(index>>3)%8,112,112+index%8,112,0xe7,0x70))
        elif index <= 196:
            entry = 0xceb2
            regs[3] = 42 if index == 193 else 10
            regs[4] = {194:24, 196:2}.get(index,12)
            regs[5] = 35 if index == 195 else 12
            if index == 196:
                image[0xcec2]=0xfc
        elif index in (197,198):
            entry = (0x9f26,0x9f55)[index-197]
        else:
            entry = 0x9d77 if index == 199 else 0x9dc4
            leave = entry+3
            image[sp:sp+2] = b'\x82\x48'
        for group in range(39):
            sim.memory[:] = image
            r[:] = regs
            start = (14335 + (8*group+4)*224) % 69888
            r[25] = start
            sim.run(entry,leave)
            total = r[25]-start
            pos = 128*index+2*group
            work[pos:pos+2] = lines16(total).to_bytes(2,'little')
    return {57:bytes(work[:16384]),58:bytes(work[16384:])}
