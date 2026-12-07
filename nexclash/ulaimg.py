"""The ULA screen as an image (a 6912-byte screen; drawn: {address: group} colours the bytes a plot touched).
Shared by `nexclash.py preview` (nexclash/preview.py, development only) and an engine's own frame preview, so an
engine never imports the preview command."""

PAL = [(0, 0, 0), (0, 0, 192), (192, 0, 0), (192, 0, 192), (0, 192, 0), (0, 192, 192), (192, 192, 0), (192, 192, 192)]
GROUP_COL = [(255, 0, 0), (0, 255, 0), (0, 128, 255), (255, 0, 255), (255, 160, 0), (0, 255, 255), (255, 255, 0),
             (160, 80, 255), (255, 128, 128), (128, 255, 128), (128, 128, 255), (200, 200, 0)]


def screen_img(scr, drawn):
    from PIL import Image
    im = Image.new('RGB', (256, 192))
    px = im.load()
    for y in range(192):
        base = ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2)
        for cx in range(32):
            v, at = scr[base + cx], scr[0x1800 + (y >> 3) * 32 + cx]
            ink, paper = PAL[at & 7], PAL[(at >> 3) & 7]
            g = drawn.get(0x4000 + base + cx)
            for i in range(8):
                on = v & (0x80 >> i)
                if g is None:
                    c = ink if on else paper
                else:
                    gc = GROUP_COL[g % len(GROUP_COL)]
                    c = gc if on else tuple(k // 4 for k in gc)
                px[cx * 8 + i, y] = c
    return im
