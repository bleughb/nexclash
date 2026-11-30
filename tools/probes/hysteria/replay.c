// Included after the instrumented OverSpec core in a temporary translation unit.
// The control writes the native screen and a coverage bit for each figure pixel.
#include <zlib.h>

static FILE *frames, *pictures, *events;
static int field, pc, sprite_build, replay, in_hook, inputs, picture_due, on_title;
static int previous_ear = -1, updates, checked, irqs, edges, endings;
static uint64_t elapsed;
static uint8_t coverage[6144], screen[6912], mask[6144], sampled_coverage;

static void fail(const char *why) {
    fprintf(stderr, "field %d, update %d, PC %04x: %s\n", field, updates, pc, why);
    exit(1);
}

static void event(char kind, int value) {
    uint64_t base = replay ? elapsed : (uint64_t)S.frames * frameT * 8;
    fprintf(events, "%c %d %04x %u %llu\n", kind, field, z.pc, value,
            (unsigned long long)(base + S.m28));
}

static void beeper(uint16_t port, uint8_t value) {
    if (!field || (port & 1)) return;
    int bit = (value >> 4) & 1;
    if (previous_ear >= 0 && previous_ear != bit) {
        event('B', bit);
        edges++;
    }
    previous_ear = bit;
}

static uint8_t keyboard(uint16_t port, uint8_t native) {
    if (!field || !replay || in_hook) return native;
    uint8_t item[3];
    if (inputs <= 0 || fread(item, 1, 3, frames) != 3 ||
        (item[0] | item[1] << 8) != port) fail("recorded keyboard port");
    inputs--;
    return item[2];
}

static int writer(int first, int last, int stride) {
    return pc >= first && pc <= last && (pc - first) % stride == 0;
}

static void screen_write(uint16_t address) {
    if (sprite_build || address < 0x4000 || address >= 0x5800) return;
    uint8_t *bits = &coverage[address - 0x4000];
    if (writer(0xa107, 0xa125, 6) || writer(0xa141, 0xa153, 6) ||
        writer(0x99a1, 0x99e3, 6)) *bits |= ~z.e | z.d;
    else if (writer(0xa1a1, 0xa1dd, 12)) *bits |= sampled_coverage;
    else if (writer(0xa23d, 0xa249, 1) || writer(0xa7e5, 0xa7ef, 1)) *bits = 255;
    else *bits = 0;
}

static void picture(void) {
    checked++;
    if (!sprite_build) {
        if (fwrite(screen, sizeof screen, 1, pictures) != 1 ||
            fwrite(mask, sizeof mask, 1, pictures) != 1) fail("writing native picture");
        return;
    }
    uint8_t native[6912], pixels[192][256] = {{0}};
    if (fread(native, sizeof native, 1, pictures) != 1 ||
        fread(mask, sizeof mask, 1, pictures) != 1) fail("missing native picture");
    if (memcmp(native, screen, sizeof native) ||
        memcmp(native, ram + 14 * PAGE, sizeof native)) fail("native or displayed screen");
    if (!(S.nr[0x15] & 1) || !(S.nr[0x69] & 0x40)) fail("sprite or shadow display off");
    for (int slot = 0; slot < 128; slot++) {
        const uint8_t *attr = S.attr[slot];
        if (!(attr[3] & 128)) continue;
        int id = (attr[3] & 63) * 2 + ((attr[4] >> 6) & 1), used = 0;
        for (int j = 0; j < 256; j++) {
            int packed = S.pattern[id * 128 + j / 2];
            int colour = ((j & 1) ? packed : packed >> 4) & 15;
            if (!colour) continue;
            int x = attr[0] + (attr[2] & 1) * 256 - 32 + j % 16;
            int y = attr[1] - 32 + j / 16;
            if ((unsigned)x >= 256 || (unsigned)y >= 192) fail("sprite outside picture");
            pixels[y][x] = (attr[2] & 0xf0) | colour;
            used++;
        }
        if (!used) fail("visible slot with empty pattern");
    }
    for (int a = 0; a < 6144; a++) {
        int y = ((a & 0x1800) >> 5) + ((a & 0xe0) >> 2) + ((a >> 8) & 7);
        int x = (a & 31) * 8, attr = screen[6144 + (y / 8) * 32 + x / 8];
        for (int bit = 128; bit; bit >>= 1, x++) {
            int colour = (screen[a] & bit) ? attr & 7 : (attr >> 3) & 7;
            int got = pixels[y][x];
            if (!!got != !!(mask[a] & bit)) fail("sprite coverage");
            if (got && S.pal[2][got] != S.pal[0][colour | ((attr & 64) >> 3)])
                fail("sprite ink or paper");
        }
    }
}

static void observe(void) {
    pc = z.pc;
    if (!field || (pc >= 0x8000 && pc < 0xa000 && S.mmu[4] != 4)) return;
    if (pc == 0x8ebf) { updates++; event('U', 0); }
    if (pc == 0x8f61) { endings++; on_title = 1; event('G', 0); }
    if (pc == 0x8cf1) on_title = 0;
    if (writer(0xa199, 0xa1d5, 12)) sampled_coverage = ~z.e | z.d;
    if (pc == 0x8ec2) {
        memcpy(screen, ram + 10 * PAGE, sizeof screen);
        memcpy(mask, coverage, sizeof mask);
        picture_due = 1;
    }
    if (pc == 0xa38a && picture_due) {
        picture();
        picture_due = 0;
    }
}

static void interrupt_event(void) { irqs++; event('I', 0); }

static void step(void) {
    int d = stepDiv = speedDiv();
    instructionRuns(d);
}

// RZX budgets count original M1 fetches. Run each hook to its native
// continuation, and require it to leave precisely the displaced R value.
static int hook_fetches(void) {
    static const struct { int site, resume, fetches; } hooks[] = {
        {0xa0f9,0xa0fd,2}, {0x9995,0x9999,2}, {0xa184,0xa188,2}, {0xa232,0xa236,2},
        {0xa3e3,0xa3e6,1}, {0xa794,0xa798,2}, {0xa2ab,0xa2af,2}, {0xa47e,0xa482,2},
        {0xa7dd,0xa7e1,2}, {0xab66,0xab86,1}, {0xab7b,0xad3f,1}, {0x8ec3,0xa38a,1},
        {0x8eea,0x919f,1}, {0x8f1d,0x8ebf,1}, {0xa0d1,0xa0d4,31}, {0x8cf1,0x9194,7171},
        {0x8cf7,0x918e,1}, {AFTER_GROUND,0x8ec6,0}, {0x8ecc,0xa2b0,1},
        {END_SCROLL,0x8ecf,0}, {0x8ecf,0xa767,1}, {0xac34,0xac37,1}
    };
    for (size_t i = 0; sprite_build && i < sizeof hooks / sizeof *hooks; i++) {
        if (pc != hooks[i].site) continue;
        int target = zm_peek(pc + 1) | zm_peek(pc + 2) << 8;
        if (pc == AFTER_GROUND || pc == END_SCROLL) {
            if (S.mmu[3] != 30) continue;
        } else if (!(target >= 0x6208 && target < 0x6300) &&
                   !(target >= 0xb900 && target <= 0xb948)) continue;
        int expected = (z.r + hooks[i].fetches) & 127;
        in_hook = 1;
        int count = 0;
        do {
            if (S.dOn) dmaService(S.m28 + frameT * 8);
            step();
            if (++count > 1000000) fail("hook failed to return");
        } while (z.pc != hooks[i].resume ||
                 (pc == 0x8cf1 && (z.b != 1 || z.c || S.mmu[3] != 11)));
        in_hook = 0;
        if ((z.r & 127) != expected) fail("hook refresh register");
        return hooks[i].fetches;
    }
    return -1;
}

static void replay_frame(const uint32_t info[7]) {
    int budget = info[0];
    inputs = info[1];
    S.ctcClock28 = S.m28 = 0;
    S.frames = field;
    nEv = 0;
    while (budget > 0) {
        observe();
        int n = hook_fetches();
        if (n >= 0) { budget -= n; continue; }
        uint8_t op = zm_peek(pc);
        budget -= 1 + (op == 0xcb || op == 0xed || op == 0xdd || op == 0xfd);
        if (z.halted) { z.r++; S.m28 += 4 * speedDiv(); }
        else step();
    }
    if (budget || inputs || z.pc != info[2] || z.sp != info[3] || z.iff1 != info[4] ||
        ((z.r & 127) | (z.r7 & 128)) != info[5] ||
        crc32(0, ram + 10 * PAGE, 6912) != info[6]) fail("SkoolKit frame boundary");
    elapsed += S.m28;
    S.m28 = 0;
    if (z.iff1) {
        interrupt_event();
        z.eiDelay = 0;
        zT = 0;
        z80_int();
        elapsed += zT * speedDiv();
    }
}

static void retail_frame(void) {
    static const int keys[][4] = {
        {20,28,3,0}, {50,60,7,0}, {400,700,5,0}, {500,550,7,0},
        {5600,5608,3,0}, {5630,5640,7,0}, {6000,6300,5,0},
        {12800,12808,3,0}, {12830,12840,7,0}
    };
    for (size_t i = 0; i < sizeof keys / sizeof *keys; i++) {
        const int *k = keys[i];
        if (field == k[0] || field == k[1]) nx_key(k[2], k[3], field == k[0]);
    }
    nx_frame();
    if (on_title) {
        const uint32_t *display = nx_picture_native();
        fprintf(events, "title %d %08x %08x\n", field, crc32(0, ram + 10 * PAGE, 6912),
                crc32(0, (const uint8_t *)display, 640 * 256 * 4));
    }
}

int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--id")) { puts(PROBE_ID); return 0; }
    if (argc != 8) return 2;
    sprite_build = !strcmp(argv[1], "sprites");
    replay = strcmp(argv[3], "retail") != 0;
    FILE *nex = fopen(argv[2], "rb"), *rom = fopen(argv[4], "rb");
    pictures = fopen(argv[5], sprite_build ? "rb" : "wb");
    events = fopen(argv[6], "w");
    if (!nex || !rom || !events || !pictures) fail("opening input or output");
    fseek(nex, 0, SEEK_END);
    long length = ftell(nex);
    rewind(nex);
    uint8_t *image = malloc(length);
    if (!image || fread(image, 1, length, nex) != (size_t)length || nx_load(image, length))
        fail("loading NEX");
    if (fread(standIn, 1, 16384, rom) != 16384) fail("loading ROM");
    int limit = atoi(argv[7]);
    if (replay) {
        frames = fopen(argv[3], "rb");
        if (!frames) fail("opening captured frames");
        for (int i = 0; i < 1000000 && !(z.pc == 0xffff && z.sp == 0xffcc); i++) step();
        if (z.pc != 0xffff || z.sp != 0xffcc) fail("recording start");
        uint32_t info[7];
        for (field = 1; field <= limit; field++) {
            if (fread(info, sizeof info, 1, frames) != 1) fail("missing captured frame");
            replay_frame(info);
        }
    } else {
        nx_native(1);
        for (field = 1; field <= limit; field++) retail_frame();
        if (endings != 3) fail("three complete retail games required");
    }
    if (!checked || !irqs || !edges) fail("empty picture, interrupt or audio comparison");
    if (sprite_build && fgetc(pictures) != EOF) fail("extra native pictures");
    if (fclose(pictures) || fclose(events)) fail("writing evidence");
    printf("%d fields, %d pictures, %d IRQs, %d beeper edges, %d game overs\n",
           limit, checked, irqs, edges, endings);
    return 0;
}
