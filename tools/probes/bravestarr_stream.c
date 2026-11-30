// Drive the pinned Next emulator between the original archive instruction boundaries.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <zlib.h>
static uint8_t recorded_input(uint16_t p, uint8_t v);
static void observed_out(uint16_t, uint8_t);
static uint8_t observed_read(uint16_t a, uint8_t v);
#define NX_TRACE
#include "bs_next_core.c"

static unsigned char inputs[65536], entry_gate[GATE_SIZE], patched_sites[7][3];
static int addr[] = {0xca0a, 0xceff, 0xc99e, 0xc806, 0xe147, 0xcd43, 0xe914};
static int ip, len, frame, started, active, nframes, fixed, reads, pc0;
static unsigned long long total, total_sound;
static int sound_count;
static unsigned char sound_events[65536];
static FILE *init;
static gzFile read_log;
static unsigned char actual[196608], reference[196608];
static gzFile fields;
static inline int gamepc(int pc) { return pc >= 0x6000 || pc < 0x2000 || (pc < 0x4000 && S.mmu[1] == 255); }
static uint8_t observed_read(uint16_t a, uint8_t v) {
    if (active && gamepc(pc0) && ((a >= 0x4000 && a < 0x5b00) || (a >= 0xb600 && a < 0xc780))) {
        if (3 * reads + 3 > sizeof actual) {
            fprintf(stderr, "read buffer full at field %d\n", frame);
            exit(3);
        }
        actual[3 * reads] = a;
        actual[3 * reads + 1] = a >> 8;
        actual[3 * reads + 2] = v;
        reads++;
    }
    return v;
}
static void observed_out(uint16_t p, uint8_t v) {
    if (!active || (!((p & 255) == 0xfe) && p != 0xfffd && p != 0xbffd))
        return;
    if (3 * sound_count + 3 > sizeof sound_events)
        exit(3);
    sound_events[3 * sound_count] = p;
    sound_events[3 * sound_count + 1] = p >> 8;
    sound_events[3 * sound_count + 2] = v;
    sound_count++;
}
static uint8_t recorded_input(uint16_t p, uint8_t v) {
    if (!active || p == 0x243b || p == 0x253b || p == 0x193b)
        return v;
    if (ip + 3 > len || inputs[ip] + 256 * inputs[ip + 1] != p) {
        fprintf(stderr, "field %d PC %04x unexpected port %04x index %d/%d\n", frame, pc0, p, ip, len);
        exit(2);
    }
    v = inputs[ip + 2];
    ip += 3;
    return v;
}
static void init_archive(void) {
    uint32_t r[30];
    memcpy(entry_gate, ram + 5 * 16384 + 0x1b80, sizeof entry_gate);
    for (int i = 0; i < 7; i++)
        memcpy(patched_sites[i], ram + addr[i] - 0xc000, 3);
    if (fread(r, 4, 30, init) != 30 || fread(ram, 16384, 8, init) != 8)
        exit(3);
    if (fixed) {
        memcpy(ram + 5 * 16384 + 0x1b80, entry_gate, sizeof entry_gate);
        for (int i = 0; i < 7; i++)
            memcpy(ram + addr[i] - 0xc000, patched_sites[i], 3);
    }
    z.a = r[0];
    z.f = r[1];
    z.b = r[2];
    z.c = r[3];
    z.d = r[4];
    z.e = r[5];
    z.h = r[6];
    z.l = r[7];
    z.ix = r[8] * 256 + r[9];
    z.iy = r[10] * 256 + r[11];
    z.sp = r[12];
    z.i = r[14];
    z.r = r[15];
    z.r7 = z.r & 128;
    z.a_ = r[16];
    z.f_ = r[17];
    z.b_ = r[18];
    z.c_ = r[19];
    z.d_ = r[20];
    z.e_ = r[21];
    z.h_ = r[22];
    z.l_ = r[23];
    z.pc = r[24];
    z.iff1 = z.iff2 = r[26];
    z.im = r[27];
    z.halted = z.eiDelay = 0;
    S.m28 = S.ctcClock28 = 0;
    S.nr[0xc4] = 0;
    S.frames = 0;
    started = 1;
}
static void nextfield(void) {
    uint16_t target, visits, il;
    uint32_t screen, back, r[30];
    if (gzread(fields, &target, 2) != 2 || gzread(fields, &visits, 2) != 2 || gzread(fields, &il, 2) != 2 ||
        gzread(fields, &screen, 4) != 4 || gzread(fields, &back, 4) != 4 ||
        gzread(fields, inputs, il) != il || gzread(fields, r, 120) != 120) {
        fprintf(stderr, "short at %d\n", frame);
        exit(3);
    }
    len = il;
    ip = 0;
    reads = sound_count = 0;
    for (int steps = 0; steps < 500000; steps++) {
        pc0 = z.pc;
        int at = pc0 == target && gamepc(pc0);
        if (z.halted) {
            S.m28 += 4 * speedDiv();
            z.r++;
        } else
            instructionRuns(stepDiv = speedDiv());
        if (at && !--visits) {
            uint32_t sc = crc32(0, ram + 5 * 16384, 6912),
                     bk = crc32(crc32(0, ram + 2 * 16384 + 0x3600, 0xa00), ram, 0x780);
            if (ip != len || sc != screen || bk != back) {
                fprintf(stderr,
                        "field %d at %04x after %04x SP %04x expected %04x screen %08x/%08x back %08x/%08x "
                        "ports %d/%d\n",
                        frame, target, z.pc, z.sp, r[12], sc, screen, bk, back, ip, len);
                exit(4);
            }
            if (fixed) {
                int n;
                if (gzread(read_log, &n, 4) != 4 || n != reads ||
                    gzread(read_log, reference, 3 * n) != 3 * n || memcmp(actual, reference, 3 * n)) {
                    fprintf(stderr, "game read mismatch at field %d\n", frame);
                    exit(6);
                }
            } else if (gzwrite(read_log, &reads, 4) != 4 || gzwrite(read_log, actual, 3 * reads) != 3 * reads)
                exit(3);
            if (fixed) {
                int n;
                if (gzread(read_log, &n, 4) != 4 || n != sound_count ||
                    gzread(read_log, reference, 3 * n) != 3 * n || memcmp(sound_events, reference, 3 * n)) {
                    fprintf(stderr, "sound output mismatch at field %d\n", frame);
                    exit(6);
                }
            } else if (gzwrite(read_log, &sound_count, 4) != 4 ||
                       gzwrite(read_log, sound_events, 3 * sound_count) != 3 * sound_count)
                exit(3);
            total += reads;
            total_sound += sound_count;
            ctcAdvance(S.m28);
            S.ctcClock28 -= S.m28;
            S.m28 = 0;
            S.frames++;
            zT = stepT0 = 0;
            stepDiv = speedDiv();
            if (z.eiDelay == 1)
                z.eiDelay = 0;
            z80_int();
            S.m28 += zT * stepDiv;
            return;
        }
    }
    fprintf(stderr, "field %d timeout from target %04x pc %04x visits %u ports %d/%d\n", frame, target, z.pc,
            visits, ip, len);
    exit(5);
}
static void nxTraceStep(void) {
    if (started || z.pc != 0xc800)
        return;
    init_archive();
    active = 1;
    for (frame = 0; frame < nframes; frame++)
        nextfield();
    if (gzclose(read_log) != Z_OK)
        exit(3);
    printf("%d continuous fields; %llu game screen and back-buffer reads, %llu sound port writes, two CRCs "
           "per boundary.\n",
           frame, total, total_sound);
    exit(0);
}
int main(int ac, char **av) {
    if (ac != 7)
        return 3;
    nframes = atoi(av[4]);
    fixed = atoi(av[5]);
    init = fopen(av[2], "rb");
    fields = gzopen(av[3], "rb");
    read_log = gzopen(av[6], fixed ? "rb" : "wb1");
    FILE *image = fopen(av[1], "rb");
    if (!image)
        return 3;
    fseek(image, 0, SEEK_END);
    long n = ftell(image);
    rewind(image);
    uint8_t *f = malloc(n);
    if (!f || fread(f, 1, n, image) != (size_t)n)
        return 3;
    fclose(image);
    const char *err = nx_load(f, n);
    if (err) {
        puts(err);
        return 3;
    }
    free(f);
    for (int t = 0; t < 80; t++)
        nx_frame();
    return 3;
}
