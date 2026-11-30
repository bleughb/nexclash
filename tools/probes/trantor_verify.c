/* Test bridge for the OverSpec classic core. Each image is loaded in its own
 * library instance. Game checkpoints replace only original 48K RAM and CPU
 * registers. Sprite RAM, the Copper and all private engine pages stay live. */
#include "nx.c"

int tr_run(int end, int limit) {
    for (int i = 0; i < limit; ++i) {
        if (S.dOn) dmaService(S.m28 + frameT * 8);
        instructionRuns(stepDiv = speedDiv());
        if (z.pc == end) return 1;
    }
    return 0;
}

void tr_set_game(const unsigned char *memory, const unsigned *r) {
    for (int i = 2; i < 8; ++i) memcpy(wp[i], memory + i * PAGE, PAGE);
    z.a = r[0]; z.f = r[1]; z.b = r[2]; z.c = r[3];
    z.d = r[4]; z.e = r[5]; z.h = r[6]; z.l = r[7];
    z.ix = 256*r[8]+r[9]; z.iy = 256*r[10]+r[11]; z.sp = r[12];
    z.i = r[14]; z.r = r[15]; z.r7 = z.r & 128;
    z.a_ = r[16]; z.f_ = r[17]; z.b_ = r[18]; z.c_ = r[19];
    z.d_ = r[20]; z.e_ = r[21]; z.h_ = r[22]; z.l_ = r[23];
    z.pc = r[24]; z.iff1 = z.iff2 = r[26]; z.im = r[27];
    z.halted = z.eiDelay = zQ = 0;
    S.m28 = 0;
}

void tr_registers(unsigned short *out) {
    unsigned short regs[] = {z.a,z.f,z.b,z.c,z.d,z.e,z.h,z.l,z.ix,z.iy,z.sp,z.i,
        z.a_,z.f_,z.b_,z.c_,z.d_,z.e_,z.h_,z.l_,z.pc,z.iff1,z.iff2,z.im};
    memcpy(out, regs, sizeof(regs));
}

void tr_screen(unsigned char *out) { memcpy(out, ram + 10*PAGE, 6912); }
void tr_shadow(unsigned char *out) { memcpy(out, ram + 14*PAGE, 6912); }
void tr_sprites(unsigned char *out) {
    memcpy(out, S.attr, 640);
    memcpy(out+640, S.pattern, 16384);
}
void tr_stock(const unsigned char *original) { memcpy(standInRom(), original, 16384); }
int tr_rom_byte(int a) { return zm_peek(a); }
int tr_corrupt_sprite(void) {
    for (int i = 0; i < 128; ++i) {
        if (!(S.attr[i][3] & 128)) continue;
        int pattern = (S.attr[i][3] & 63)*2 + ((S.attr[i][4] >> 6) & 1);
        S.pattern[128*pattern] ^= 1;
        return 1;
    }
    return 0;
}

void tr_ending_map(void) { nrWrite(0x8c, 0x90); }
int tr_map(void) { return S.nr[0x8c]; }
