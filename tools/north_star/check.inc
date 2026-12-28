/* Instrumentation compiled with the private, pinned OverSpec core. */
static uint8_t alpha[6144], expected[6912], shown_alpha[6144], shown_bitmap[6144];
static int copies, wrong_screen, wrong_alpha, wrong_colour, visible_dma, finished, max_tiles;
static unsigned long opaque, extra, missing, colour;
static int row_addr(int x, int y) { return (y & 7) * 256 + (y & 0x38) * 4 + (y & 0xc0) * 32 + x / 8; }
static void native_plot(void) {
    int dst = (z.h << 8) | z.l, src = (z.d << 8) | z.e, pole = z.pc == 0xab49;
    int h = pole ? 8 : (z.pc == 0xa679 ? 32 : z.c), w = pole ? 1 : 3, shift = z.pc == 0xae22 ? z.b : 0;
    for (int y = 0; y < h; y++) {
        unsigned prev = 0;
        for (int i = 0; i <= w; i++) {
            unsigned v = i == w ? 0 : ((~zm_peek(src + i) | zm_peek(src + w + i)) & 255);
            int a = (dst & 0xff00) | ((dst + i) & 255);
            if (a >= 0x8000 && a < 0x9800)
                alpha[a - 0x8000] |= ((prev << 8) | v) >> shift;
            prev = v;
        }
        src += 2 * w;
        dst += 256;
        if (!((dst >> 8) & 7)) {
            dst -= 2048;
            dst = (dst & 0xff00) | ((dst + 32) & 255);
            if (!(dst & 0xe0))
                dst += 2048;
        }
    }
}
static void oracle(void) {
    if (z.pc == 0xad2d || z.pc == 0xc5e5 || z.pc == 0xc5ed || z.pc == 0xc735)
        memset(alpha, 0, sizeof alpha);
    if (z.pc == 0xa679 || z.pc == 0xae22 || z.pc == 0xab49)
        native_plot();
    if (z.pc == 0xbf93)
        for (int y = 48; y < 64; y++)
            for (int x = 96; x < 160; x += 8)
                if (x != 128)
                    alpha[row_addr(x, y)] = 0;
    if (z.pc == 0xfb2a) {
        memcpy(expected, ram + 8192 * 10, 6912);
        for (int y = 32; y < 152; y++)
            memcpy(expected + row_addr(24, y), ram + 8192 * 4 + row_addr(24, y), 26);
        for (int y = 4; y < 19; y++)
            memcpy(expected + 6144 + y * 32 + 3, ram + 8192 * 4 + 6144 + y * 32 + 3, 26);
        copies++;
    }
    if (z.pc != 0xfc58 || !copies || finished == copies)
        return;
    finished = copies;
    memcpy(shown_alpha, alpha, 6144);
    memcpy(shown_bitmap, expected, 6144);
    if (memcmp(expected, ram + 8192 * 10, 6912))
        wrong_screen++;
    if (S.nr[0x15] & 1) {
        unsigned local_extra = 0, local_missing = 0, local_colour = 0;
        for (int y = 32; y < 152; y++) {
            spriteEntries(y + 32);
            for (int x = 24; x < 232; x++) {
                int a = row_addr(x, y), bit = 128 >> (x & 7), actual = lnSi[x + 32], want = alpha[a] & bit;
                opaque += want != 0;
                local_extra += actual != SPRITE_NONE && !want;
                local_missing += actual == SPRITE_NONE && want;
                local_colour += actual != SPRITE_NONE && want && actual != ((expected[a] & bit) ? 2 : 1);
            }
        }
        extra += local_extra;
        missing += local_missing;
        colour += local_colour;
        wrong_alpha += !!(local_extra + local_missing);
        wrong_colour += !!local_colour;
        int n = 0;
        for (int i = 0; i < 128; i++)
            n += (S.attr[i][3] >> 7) & 1;
        if (n > max_tiles)
            max_tiles = n;
        printf("video %d %d %u %u %u %d\n", copies, n, local_extra, local_missing, local_colour,
               wrong_screen);
    }
}
/* Compare the colour OverSpec actually put in the framebuffer with the native
   ULA and the independent plot model. Apply the original wipe's AND operand
   to figure coverage too, including opaque black pixels. */
static int wiping, wipe_id, wipe_first, wipe_bands, wipe_reads, wipe_steps;
static unsigned long long pixels, wrong, white_pixels, black_pixels;
static uint8_t live_figure[6144], and_operand;
static void wipe_step(void) {
    if (z.pc == 0xc06c) {
        wiping = 1;
        ++wipe_id;
        wipe_first = S.frames;
        wipe_bands = wipe_reads = wipe_steps = 0;
        wrong = pixels = white_pixels = black_pixels = 0;
        memcpy(live_figure, shown_alpha, sizeof(live_figure));
    }
    if (!wiping)
        return;
    if (z.pc == 0xc099 || z.pc == 0xc09d)
        and_operand = z.a;
    if (z.pc == 0xc09a || z.pc == 0xc09e) {
        unsigned addr = z.h * 256 + z.l - 0x4000;
        if (addr >= 6144)
            exit(9);
        live_figure[addr] &= and_operand;
        wipe_reads++;
    }
    if (z.pc == 0xc0b1)
        wipe_steps++;
    if (z.pc == 0xbbc0 || z.pc == 0xbbcb) {
        printf("wipe-result %d frames %d..%d strips %d writes %d compared %llu white %llu black %llu wrong "
               "%llu\n",
               wipe_id, wipe_first, S.frames, wipe_steps, wipe_reads, pixels, white_pixels, black_pixels,
               wrong);
        wiping = 0;
    }
}
static void wipe_scan(int vc, uint32_t *out) {
    if (!wiping || vc < 0 || vc >= 192 || !out)
        return;
    const uint8_t *screen = ram + 10 * 8192;
    for (int x = composeLeft; x < composeRight; x++) {
        int col = x - 32;
        if (col < 0 || col >= 256)
            continue;
        int a = row_addr(col, vc), bit = 128 >> (col & 7);
        int attr = screen[6144 + vc / 8 * 32 + col / 8], ink = !!(screen[a] & bit);
        int want = S.pal[0][ulaStandardIndex(attr, ink, (S.frames >> 4) & 1)];
        if (col >= 24 && col < 232 && vc >= 32 && vc < 152 && (live_figure[a] & bit)) {
            want = ink ? 511 : 0;
            if (ink)
                white_pixels++;
            else
                black_pixels++;
        }
        if (out[x] != rgb(want)) {
            if (wrong < 3)
                printf("wipe-error %d %d %d,%d attr %02x bit %d figure %d expected %08x got %08x\n", wipe_id,
                       S.frames, col, vc, attr, ink, !!(live_figure[a] & bit), rgb(want), out[x]);
            wrong++;
        }
        pixels++;
    }
}
#include <zlib.h>
static int hurt, lost, pickup, game_started, start_pc = 0xad2d;
static FILE *ports, *random_log, *ula_reads;
static void game_read(uint16_t addr, uint8_t v) {
    if (ula_reads && game_started && z.pc >= 0x9b00) {
        unsigned char item[5] = {z.pc & 255, z.pc >> 8, addr & 255, addr >> 8, v};
        if (fwrite(item, 1, 5, ula_reads) != 5)
            exit(7);
    }
}
static int random_replay;
static int pending_show;
static long long due, ready;

static void random_sample(void) {
    if (!random_log || (z.pc != 0xb301 && z.pc != 0xb30d && z.pc != 0xb3af))
        return;
    unsigned char buf[3] = {z.pc & 255, z.pc >> 8, (z.r & 127) | (z.r7 & 128)};
    if (random_replay) {
        unsigned char want[3];
        if (fread(want, 1, 3, random_log) != 3 || memcmp(buf, want, 2))
            exit(6);
        z.r = z.r7 = want[2];
    } else if (fwrite(buf, 1, 3, random_log) != 3)
        exit(6);
}
static uint8_t recorded(uint16_t port, uint8_t val) {
    if (!game_started || !ports || ((port & 1) && (port & 255) != 31))
        return val;
    unsigned char item[3];
    size_t n = fread(item, 1, 3, ports);
    if (n != 3) {
        if (n || ferror(ports) || (random_replay && fgetc(random_log) != EOF))
            exit(4);
        exit(0);
    }
    if (port != (item[0] + 256 * item[1])) {
        fprintf(stderr, "port mismatch %04x at PC %04x\n", port, z.pc);
        exit(3);
    }
    return item[2];
}
static long long clock28(void) { return (long long)S.frames * LINES * lineT * 8 + S.m28; }
static int beam_line(void) { return (S.m28 / (lineT * 8) + LINES - framePaper) % LINES; }
static void trace_port(uint16_t p, uint8_t v) {
    if (game_started && !(p & 1) && ((v ^ S.feOut) & 16))
        printf("edge %d %lld %04x %d\n", S.frames, clock28(), z.pc, v & 16);
    if ((p & 255) == 0x6b && v == 0x87 && S.dB == 0x4000) {
        pending_show = 1;
        printf("present %d %lld %d ready_margin %d\n", S.frames, clock28(), beam_line(),
               (int)((due - ready) / (lineT * 8)));
    }
}
/* The game stack is in the top page at these comparison points. Include the entire live stack. */
static void compare_memory(void) {
    if (z.pc != 0xfc58 && z.pc != 0xa679 && z.pc != 0xc32f && z.pc != 0xc587 && z.pc != 0xbcf0 &&
        z.pc != 0xc099)
        return;
    static int init, first;
    static FILE *out;
    if (!init) {
        init = 1;
        if (getenv("NS_MEMORY"))
            out = fopen(getenv("NS_MEMORY"), "wb");
    }
    if (!out)
        return;
    if (z.pc == 0xc099 && first)
        return;
    if (z.pc == 0xc099)
        first = 1;
    else
        first = 0;
    unsigned char m[49152];
    memcpy(m, ram + 5 * 16384, 16384);
    memcpy(m + 16384, ram + 2 * 16384, 16384);
    memcpy(m + 32768, ram, 16384);
    static const int sites[] = {0xfb23, 0xfb2a, 0xfc4d, 0xa642, 0xc589, 0xc06c, 0xc080, 0xc32c, 0xc93f, 0xc286};
    for (unsigned j = 0; j < sizeof sites / sizeof *sites; j++)
        memset(m + sites[j] - 0x4000, 0, 3);
    unsigned long live = crc32(0, m, 0xff00 - 0x4000);
    if (z.sp < 0xff00)
        exit(12);
    live = crc32(live, m + z.sp - 0x4000, 0x10000 - z.sp);
    fprintf(out, "%04x %04x %08lx\n", z.pc, z.sp, live);
}

/* Trace unmodified game entry points, separately from any input injection. */
static void trace_registers(void) {
    static FILE *file;
    static int init;
    if (!init) {
        init = 1;
        if (getenv("NS_CPU"))
            file = fopen(getenv("NS_CPU"), "w");
    }
    if (!file)
        return;
    static int first;
    if (z.pc == 0xc06c)
        first = 1;
    if (z.pc == 0xc099 && !first)
        return;
    if (z.pc == 0xc099)
        first = 0;
    switch (z.pc) {
    case 0xfb23:
    case 0xfc58:
    case 0xa642:
    case 0xa679:
    case 0xad2d:
    case 0xc027:
    case 0xc32f:
    case 0xc06c:
    case 0xc080:
    case 0xc099:
    case 0xbcf0:
    case 0xc587:
    case 0xb301:
    case 0xb30d:
    case 0xb3af:
        fprintf(file,
                "%04x %d %lld %02x %04x %02x%02x %02x%02x %02x%02x %02x%02x %02x%02x %02x%02x %02x%02x "
                "%02x%02x %04x %04x %02x %d%d%d\n",
                z.pc, S.frames, clock28(), (z.r & 127) | (z.r7 & 128), z.sp, z.b, z.c, z.d, z.e, z.h, z.l,
                z.a, z.f, z.a_, z.f_, z.b_, z.c_, z.d_, z.e_, z.h_, z.l_, z.ix, z.iy, z.i, z.iff1, z.iff2,
                z.im);
    }
}

static void trace_step(void) {
    trace_registers();
    compare_memory();
    if (z.pc == 0xaf44)
        hurt++;
    if (z.pc == 0xbcf3)
        lost++;
    if (z.pc == 0xaf3e)
        pickup++;
    random_sample();
    if (z.pc == 0xfb2a) {
        int span = (257 - beam_line() + LINES) % LINES;
        due = clock28() + (long long)span * lineT * 8 - S.m28 % (lineT * 8);
    }
    if (z.pc == PC_WAIT && z.d == 1 && z.e == 1)
        ready = clock28();
    if (z.pc == PC_COMMIT && pending_show) {
        int line = beam_line();
        printf("finish %d %lld %d\n", S.frames, clock28(), line);
        pending_show = 0;
    }

    oracle();
    wipe_step();

    if (z.pc == start_pc)
        game_started = 1;
    if (z.pc == 0xc32a || z.pc == 0xc5ed || z.pc == 0xc735)
        game_started = 1;
    if (z.pc == 0xfaef || z.pc == 0xfb2a)
        printf("pc %04x %d %08lx %ld\n", z.pc, S.frames, (unsigned long)crc32(0, ram + 2 * 16384, 6912),
               ports ? ftell(ports) : -1L);
}
int main(int argc, char **argv) {
    if (getenv("NS_READS") && !(ula_reads = fopen(getenv("NS_READS"), "wb")))
        return 2;
    const char *rpath = getenv("NS_R_IN");
    random_replay = !!rpath;
    if (!rpath)
        rpath = getenv("NS_R_OUT");
    if (rpath && !(random_log = fopen(rpath, random_replay ? "rb" : "wb")))
        return 2;
    if (getenv("NS_START"))
        start_pc = strtol(getenv("NS_START"), NULL, 16);

    if (argc != 3 && argc != 4)
        return 2;
    if (argc == 4 && !(ports = fopen(argv[3], "rb")))
        return 2;
    FILE *f = fopen(argv[1], "rb");
    if (!f)
        return 2;
    fseek(f, 0, SEEK_END);
    long len = ftell(f);
    rewind(f);
    uint8_t *data = malloc(len);
    if (!data || fread(data, 1, len, f) != (size_t)len)
        return 2;
    const char *err = nx_load(data, len);
    if (err) {
        fprintf(stderr, "%s\n", err);
        return 2;
    }
    int age = 0, min_lives = 255;
    for (int i = 0; i < atoi(argv[2]); i++) {
        nx_frame();

        if (!game_started)
            continue;
        age++;
        int lives = ram[2 * 16384 + 0x3cec];
        if (lives < min_lives)
            min_lives = lives;
        if (age == 120 || age == 600)
            printf("trainer %d %d %02x%02x%02x%02x %d %d %d\n", age, min_lives, ram[2 * 16384 + 0x3c23],
                   ram[2 * 16384 + 0x3c24], ram[2 * 16384 + 0x3c25], ram[2 * 16384 + 0x3c26], hurt, lost,
                   pickup);
    }
    return !game_started || ports != NULL;
}
