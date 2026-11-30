/* Execute the built NEX on OverSpec's Next core. The original RZX supplies the
 * ordinal of the final instruction, input bytes and expected picture per field. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <zlib.h>
static uint8_t recorded_input(uint16_t, uint8_t);
#include "hb_next_core.c"

static const uint8_t *inputs, *screen, *ink;
static int remaining, bad, publishing, held;
static uint32_t held_hash;
static unsigned pictures, commits, locked_irqs;

static uint8_t recorded_input(uint16_t p, uint8_t device) {
    if (!inputs || p == 0x243b || p == 0x253b || p == 0x193b) return device;
    if (remaining < 3 || p != inputs[0] + 256 * inputs[1]) {
        bad = 1;
        return device;
    }
    uint8_t v = inputs[2];
    remaining -= 3;
    inputs += 3;
    return v;
}

static const uint8_t *visible_ula(void) {
    return ram + ((S.port7ffd & 8) ? 14 : 10) * PAGE;
}

static uint32_t visible_hash(void) {
    uint32_t h = crc32(0, visible_ula(), 6912);
    h = crc32(h, (uint8_t *)S.attr, sizeof(S.attr));
    for (int s = 0; s < 128; ++s) {
        const uint8_t *a = S.attr[s];
        if (a[3] & 128)
            h = crc32(h, S.pattern + 128 * ((a[3] & 63) * 2 + ((a[4] >> 6) & 1)), 128);
    }
    return h;
}

static void compare_picture(void) {
    uint8_t pixels[32768] = {0};
    if (memcmp(screen, visible_ula(), 6912)) { bad = 2; return; }
    for (int s = 0; s < 128; ++s) {
        const uint8_t *a = S.attr[s];
        if (!(a[3] & 128)) continue;
        int pattern = (a[3] & 63) * 2 + ((a[4] >> 6) & 1), count = 0;
        for (int i = 0; i < 256; ++i) {
            int col = (S.pattern[128 * pattern + i/2] >> ((i & 1) ? 0 : 4)) & 15;
            if (!col) continue;
            int x = a[0] + (a[2] & 1) * 256 - 32 + i % 16;
            int y = a[1] - 32 + i/16;
            if (x < 0 || x >= 256 || y < 0 || y >= 128) { bad = 3; return; }
            int pos = ((y & 64) * 32 + (y & 7) * 256 + (y & 56) * 4 + x/8) * 8 + (x & 7);
            if (pixels[pos]) { bad = 10; return; }  /* two owners enabled at one pixel */
            pixels[pos] = col;
            count++;
        }
        if (!count) { bad = 4; return; }
    }
    if (memcmp(ink, pixels, sizeof(pixels))) { bad = 5; return; }
    pictures++;
}

static void observe(void) {
    if (z.pc == 0x38 && zm_peek(0x38) != 0xc3 && (S.port7ffd & 8)) compare_picture();
    if (z.pc == HB_IRQ_PRESENT || (S.mmu[6] == 30 && z.pc == HB_DIRTY_IRQ)) {
        if (held && visible_hash() != held_hash) { bad = 6; return; }
        if (ram[30 * PAGE + HB_LOCKED - 0xc000]) locked_irqs++;
        else if (!ram[30 * PAGE + HB_REFRESH - 0xc000]) compare_picture();
    }
    if (S.mmu[6] != 30) return;
    if (z.pc == HB_PRESENT_COMMIT) publishing = 1;
    if (publishing && ((S.m28/(8*lineT) + LINES - framePaper) % LINES) < 192) bad = 7;
    if (z.pc == HB_PRESENT_DONE || z.pc == HB_ORDINARY_DONE) {
        compare_picture();
        held_hash = visible_hash();
        held = 1; publishing = 0; commits++;
    }
}

static int game_code(int pc) {
    if (pc < 0x8000 || pc >= 0xe000) return 1;
    return S.mmu[pc >> 13] == (pc < 0xc000 ? pc >> 13 : 0);
}

int hb_boot(const uint8_t *nex, size_t n) {
    inputs = NULL; bad = publishing = held = 0;
    pictures = commits = locked_irqs = 0;
    if (nx_load(nex, n)) return 0;
    for (int i = 0; i < 300000 && z.pc != 0x38; ++i) instructionRuns(stepDiv = speedDiv());
    if (z.pc != 0x38) return 0;
    frameShape(); remap();
    S.m28 = S.ctcClock28 = 0;
    return lineT == 224 && LINES == 312;
}

int hb_frame(int target, int relocated, int visits, const uint8_t *ports, int length,
             const uint8_t *prior, const uint8_t *colours, const uint8_t *after, int ireg, int iff, int im) {
    inputs = ports; remaining = length; screen = prior; ink = colours;
    for (int steps = 0; steps < 750000; ++steps) {
        if (S.dOn) dmaService(S.m28 + frameT * 8);
        contentionBitDue(S.m28);
        int match = z.pc == (zm_peek(0x38) == 0xc3 ? relocated : target) && game_code(z.pc);
        observe();
        if (z.halted) { S.m28 += 4 * speedDiv(); z.r++; }
        else instructionRuns(stepDiv = speedDiv());
        if (bad) return bad;
        if (match && !--visits) {
            if (remaining || z.i != ireg || z.iff1 != iff || z.im != im || memcmp(ram + 10 * PAGE, after, 6912)) return 8;
            if (zm_peek(0x38) != 0xc3 && !(S.port7ffd & 8)) {
                /* The unpatched title writes straight to the visible ULA. */
                for (int slot = 0; slot < 128; ++slot)
                    if (S.attr[slot][3] & 128) return 11;
            }
            inputs = NULL;
            ctcAdvance(S.m28); S.ctcClock28 -= S.m28; S.m28 = 0; S.frames++;
            zT = stepT0 = 0; stepDiv = speedDiv();
            if (z.eiDelay == 1) z.eiDelay = 0;
            z80_int(); S.m28 += zT * stepDiv;
            return 0;
        }
    }
    return 9;
}

void hb_counts(unsigned *out) {
    out[0] = pictures; out[1] = commits; out[2] = locked_irqs;
}
