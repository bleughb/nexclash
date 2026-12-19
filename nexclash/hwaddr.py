"""Named hardware addresses, ports and Next registers: the one place an engine takes them from.

An engine with a sites table (docs/SITES.md) writes `hwaddr.SCREEN`, never 0x4000; the hook assembly reads the same
names as HW_<NAME> (sitetable.Table.equates). Values only, no code. Add a name here when an engine needs one that is
missing; the literal check (nexclash/sites.py) flags the number itself.
"""
# Screen and system area (48K / 128K memory map)
SCREEN = 0x4000                 # pixel area start
SCREEN_END = 0x57FF             # pixel area last byte
ATTR = 0x5800                   # attribute area start
ATTR_END = 0x5AFF               # attribute area last byte
PRINTER_BUFFER = 0x5B00         # ROM printer buffer (free for a game, NEXLOAD keeps it)
SYSVARS = 0x5C00                # system variables start
LAST_K = 0x5C08
BORDCR = 0x5C48
FRAMES = 0x5C78                 # 3-byte frame counter
ATTR_P = 0x5C8D
ATTR_T = 0x5C8F
UDG = 0x5C7B
CHARS = 0x5C36
BANKM = 0x5B5C                  # 128K: last value written to port 7FFD
BANK678 = 0x5B67                # +3: last value written to port 1FFD
# Ports
PORT_ULA = 0xFE
PORT_PAGING_7FFD = 0x7FFD
PORT_PAGING_1FFD = 0x1FFD
PORT_AY_REG = 0xFFFD
PORT_AY_DATA = 0xBFFD
PORT_NEXT_REG_SELECT = 0x243B
PORT_NEXT_REG_DATA = 0x253B
PORT_LAYER2 = 0x123B
PORT_SPRITE_SLOT = 0x303B
PORT_KEMPSTON = 0x1F
PORT_DMA = 0x6B
PORT_UART_TX = 0x133B
PORT_UART_RX = 0x143B
# Next registers (number written to PORT_NEXT_REG_SELECT)
NR_TURBO = 0x07
NR_MMU0 = 0x50                  # MMU slots 0..7 are NR_MMU0 + slot
NR_MMU_STEP = 1
# Sizes
SCREEN_SIZE = 0x1800
ATTR_SIZE = 0x300
BANK_SIZE = 0x4000


def names():
    """-> {NAME: value} of every constant above (the assembly sees HW_<NAME>)."""
    return {k: v for k, v in globals().items() if k.isupper() and isinstance(v, int)}
