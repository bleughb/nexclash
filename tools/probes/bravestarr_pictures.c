// Run the installed display hook at each archive copy. Keep hardware sprite state across copies.
#define NX_TRACE
#include "nx.c"
#include <stdlib.h>
#include <zlib.h>

static gzFile states, oracle;
static uint8_t game_mem[65536], original_gate[GATE_SIZE], wanted[112][256], have[112];
static uint32_t frame, regs[30];
static uint16_t site, paging;
static int copies, limit, wrong, stale, missing, ula, mmu_fault, ready, mismatched_copies;
static long long tested;
static int prev_frame, register_faults, ram_faults;
static Z80 expected_cpu;
static unsigned char expected_ram[49152];
static void stock_return(void) {
    Z80 initial = z;
    uint8_t q = zQ;
    ram[site - 0xc000 + 1] = 0xd8;
    ram[site - 0xc000 + 2] = 0xf7;
    for (int steps = 0; z.pc != site + 3; steps++) {
        if (steps > 12000) {
            fprintf(stderr, "stock copy did not return\n");
            exit(2);
        }
        stepT0 = zT = cycleCount = 0;
        z80_step();
    }
    expected_cpu = z;
    memcpy(expected_ram, ram + 5 * 16384, 16384);
    memcpy(expected_ram + 16384, ram + 2 * 16384, 16384);
    memcpy(expected_ram + 32768, ram, 16384);
    memcpy(ram + 5 * 16384, game_mem + 0x4000, 16384);
    memcpy(ram + 2 * 16384, game_mem + 0x8000, 16384);
    memcpy(ram, game_mem + 0xc000, 16384);
    memcpy(ram + 5 * 16384 + 0x1b80, original_gate, sizeof original_gate);
    memcpy(expected_ram + 0x1b80, original_gate, sizeof original_gate);
    for (int i = 0; i < 3; i++) {
        int off = (int[]){0xca0a, 0xceff, 0xc99e}[i] - 0xc000 + 1;
        ram[off] = expected_ram[32768 + off] = 0x80;
        ram[off + 1] = expected_ram[32769 + off] = 0x5b;
    }
    z = initial;
    zQ = q;
    stepT0 = zT = cycleCount = 0;
}
static void read_exact(gzFile f, void *p, unsigned n) {
    if (gzread(f, p, n) != (int)n) {
        fprintf(stderr, "short evidence read\n");
        exit(2);
    }
}
static void load_copy(void) {
    uint32_t other;
    uint16_t other_site;
    uint8_t count;
    read_exact(states, &frame, 4);
    read_exact(states, &site, 2);
    read_exact(states, &paging, 2);
    read_exact(states, regs, 120);
    read_exact(states, game_mem + 16384, 49152);
    read_exact(oracle, &other, 4);
    read_exact(oracle, &other_site, 2);
    read_exact(oracle, &count, 1);
    if (!(S.nr[0x15] & 1) && copies) {
        fprintf(stderr, "sprite layer left off\n");
        exit(2);
    }
    if (frame != other || site != other_site || paging != 16)
        exit(2);
    memset(have, 0, sizeof have);
    memset(wanted, 0, sizeof wanted);
    for (int i = 0; i < count; i++) {
        uint8_t xy[2];
        read_exact(oracle, xy, 2);
        int t = xy[1] / 16 * 16 + xy[0] / 16;
        have[t] = 1;
        read_exact(oracle, wanted[t], 256);
    }
    memcpy(ram + 5 * 16384, game_mem + 0x4000, 16384);
    memcpy(ram + 2 * 16384, game_mem + 0x8000, 16384);
    memcpy(ram, game_mem + 0xc000, 16384);
    memcpy(ram + 5 * 16384 + 0x1b80, original_gate, sizeof original_gate);
    for (int i = 0; i < 3; i++) {
        int addr = (int[]){0xca0a, 0xceff, 0xc99e}[i] - 0xc000 + 1;
        ram[addr] = 0x80;
        ram[addr + 1] = 0x5b;
    }
    z.a = regs[0];
    z.f = regs[1];
    z.b = regs[2];
    z.c = regs[3];
    z.d = regs[4];
    z.e = regs[5];
    z.h = regs[6];
    z.l = regs[7];
    z.ix = 256 * regs[8] + regs[9];
    z.iy = 256 * regs[10] + regs[11];
    z.sp = regs[12];
    z.i = regs[14];
    z.r = regs[15];
    z.r7 = regs[15] & 128;
    z.a_ = regs[16];
    z.f_ = regs[17];
    z.b_ = regs[18];
    z.c_ = regs[19];
    z.d_ = regs[20];
    z.e_ = regs[21];
    z.h_ = regs[22];
    z.l_ = regs[23];
    z.pc = site;
    z.iff1 = z.iff2 = regs[26];
    z.im = regs[27];
    z.halted = 0;
    prev_frame = S.frames;
    S.nr[0xc4] = 0;
    stock_return();
}
static int scr(int x, int y) { return (y & 192) * 32 + (y & 7) * 256 + (y & 56) * 4 + x; }
static void compare(void) {
    static const uint8_t palette[] = {0, 0, 2, 160, 162, 20, 22, 180, 182, 3, 224, 227, 28, 31, 252, 255};
    if (S.nr[0x15] != 1 || S.nr[0x4b] || (S.nr[0x43] & 8) ||
        memcmp(S.clip[1], (uint8_t[]){0, 255, 64, 175}, 4)) {
        fprintf(stderr, "incorrect sprite layer state\n");
        exit(3);
    }
    for (int i = 1; i < 16; i++) {
        int v = palette[i];
        if (S.pal[2][i] != 2 * v + !!(v & 3)) {
            fprintf(stderr, "incorrect sprite palette\n");
            exit(3);
        }
    }
    uint8_t seen[112] = {0};
    int start = wrong + stale + missing + ula;
    for (int i = 0; i < 128; i++) {
        uint8_t *a = S.attr[i];
        if (!(a[3] & 128))
            continue;
        int x = a[0] + 256 * (a[2] & 1) - 32, y = a[1] - 96;
        if (x < 0 || x >= 256 || y < 0 || y >= 112 || (x & 15) || (y & 15) || !(a[4] & 128)) {
            stale++;
            continue;
        }
        int t = y + (x / 16), pat = (a[3] & 63) * 256 + (a[4] & 64) * 2;
        if (!have[t] || seen[t])
            stale++;
        seen[t] = 1;
        for (int p = 0; p < 256; p++) {
            int q = S.pattern[pat + p / 2];
            q = p % 2 ? q & 15 : q >> 4;
            if (q != wanted[t][p]) {
                if (!wrong)
                    fprintf(stderr,
                            "first wrong at frame %u tile %d,%d pixel %d: expected %d got %d pat %04x attr "
                            "%02x%02x%02x%02x%02x\n",
                            frame, x, y, p, wanted[t][p], q, pat, a[0], a[1], a[2], a[3], a[4]);
                wrong++;
            }
            tested++;
        }
    }
    for (int t = 0; t < 112; t++)
        if (have[t] && !seen[t])
            missing++;
    for (int y = 0; y < 112; y++)
        for (int x = 0; x < 32; x++)
            ula += ram[5 * 16384 + scr(x, y + 64)] != game_mem[0xb604 + 36 * y + x];
    for (int i = 0; i < 448; i++)
        ula += ram[5 * 16384 + 0x1900 + i] != game_mem[0xc5c0 + i];
    Z80 a = z, b = expected_cpu;
    a.memptr = b.memptr = 0;
    a.r &= 127;
    b.r &= 127;
    a.r7 &= 128;
    b.r7 &= 128;
    // The emulator counts EI delay until the following instruction boundary.
    a.eiDelay = b.eiDelay = 0;
    if (memcmp(&a, &b, sizeof a)) {
        if (!register_faults) {
            fprintf(stderr, "first CPU differences at %u", frame);
            for (unsigned i = 0; i < sizeof a; i++)
                if (((uint8_t *)&a)[i] != ((uint8_t *)&b)[i])
                    fprintf(stderr, " [%u:%02x/%02x]", i, ((uint8_t *)&a)[i], ((uint8_t *)&b)[i]);
            fputc('\n', stderr);
        }
        register_faults++;
    }
    int ram_bad = memcmp(expected_ram, ram + 5 * 16384, 16384) ||
                  memcmp(expected_ram + 16384, ram + 2 * 16384, 16384) ||
                  memcmp(expected_ram + 32768, ram, 16384);
    if (ram_bad && !ram_faults) {
        for (unsigned i = 0; i < 49152; i++) {
            uint8_t got = zm_peek(16384 + i);
            if (expected_ram[i] != got) {
                fprintf(stderr, "first RAM diff at %u addr %04x = %02x expected %02x\n", frame, i + 16384,
                        got, expected_ram[i]);
                break;
            }
        }
    }
    ram_faults += ram_bad;
    int bad = memcmp(S.mmu, (uint8_t[]){255, 255, 10, 11, 4, 5, 0, 1}, 8) != 0;
    mmu_fault += bad;
    if (start != wrong + stale + missing + ula) {
        if (!mismatched_copies)
            fprintf(stderr, "first bad copy %d frame %u, wrong %d stale %d missing %d ula %d mmu %d\n",
                    copies, frame, wrong, stale, missing, ula, bad);
        mismatched_copies++;
    }
}
static void nxTraceStep(void) {
    if (!ready) {
        if (z.pc != 0xc800)
            return;
        memcpy(original_gate, ram + 5 * 16384 + 0x1b80, sizeof original_gate);
        ready = 1;
        load_copy();
        return;
    }
    if (z.pc == site + 3) {
        compare();
        copies++;
        if (copies == limit) {
            printf("%d copies, %lld slot pixels decoded, %d wrong pixels, %d stale slots, %d missing slots, "
                   "%d logical ULA byte differences, %d MMU faults, %d discrepant copies\n",
                   copies, tested, wrong, stale, missing, ula, mmu_fault, mismatched_copies);
            printf("%d CPU mismatches, %d RAM mismatches\n", register_faults, ram_faults);
            exit(!!(wrong || stale || missing || ula || mmu_fault || register_faults || ram_faults));
        }
        load_copy();
    } else if (S.frames > prev_frame + 10) {
        fprintf(stderr, "hook did not return at copy %d frame %u PC %04x SP %04x\n", copies, frame, z.pc,
                z.sp);
        exit(3);
    }
}
int main(int argc, char **argv) {
    if (argc != 5)
        return 2;
    states = gzopen(argv[2], "rb");
    oracle = gzopen(argv[3], "rb");
    limit = atoi(argv[4]);
    long len;
    FILE *fp = fopen(argv[1], "rb");
    if (!fp)
        return 2;
    fseek(fp, 0, SEEK_END);
    len = ftell(fp);
    rewind(fp);
    uint8_t *file = malloc(len);
    if (!file || fread(file, 1, len, fp) != (size_t)len)
        return 2;
    fclose(fp);
    const char *err = nx_load(file, len);
    if (err) {
        fprintf(stderr, "%s\n", err);
        return 2;
    }
    free(file);
    for (int i = 0; i < 30000; i++)
        nx_frame();
    return 2;
}
