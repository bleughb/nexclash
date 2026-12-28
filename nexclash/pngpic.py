"""A ULA screen as RGB bytes and RGB bytes as a PNG: shared by looksbs (development only) and lookcheck, which an engine's
verify imports, so that engine never takes a development-only module with it."""
import struct
import zlib

W, H = 256, 192
STD = [(0, 0, 0), (0, 0, 205), (205, 0, 0), (205, 0, 205), (0, 205, 0), (0, 205, 205), (205, 205, 0), (205, 205, 205),
       (0, 0, 0), (0, 0, 255), (255, 0, 0), (255, 0, 255), (0, 255, 0), (0, 255, 255), (255, 255, 0), (255, 255, 255)]


# ---- pictures: a flat bytearray of RGB, W x H ----
def ula_picture(scr, ink16=None, paper16=None, flash=False):
    """A 6912-byte ULA screen -> a W*H*3 bytearray (bright from the attribute; ink16 / paper16: the 16 ULA colours)."""
    ink16, paper16 = ink16 or STD, paper16 or STD
    out = bytearray(W * H * 3)
    for y in range(H):
        base = ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2)
        arow = 6144 + (y >> 3) * 32
        for cx in range(32):
            a = scr[arow + cx]
            br = 8 if a & 0x40 else 0
            ink, paper = ink16[(a & 7) + br], paper16[((a >> 3) & 7) + br]
            if flash and a & 0x80:
                ink, paper = paper, ink
            v = scr[base + cx]
            o = (y * W + cx * 8) * 3
            for i in range(8):
                out[o:o + 3] = bytes(ink if v & (0x80 >> i) else paper)
                o += 3
    return out


def png_bytes(pix, w, h):
    raw = b''.join(b'\x00' + bytes(pix[y * w * 3:(y + 1) * w * 3]) for y in range(h))

    def chunk(t, d):
        c = struct.pack('>I', len(d)) + t + d
        return c + struct.pack('>I', zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))
