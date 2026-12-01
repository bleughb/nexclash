// Included after the instrumented OverSpec core in a temporary translation unit.
// The control writes the native screen, a coverage bit for each figure pixel,
// the figure kind that last covered it (kinds.h, from hysteria_kinds.json) and
// the source pixel it drew there: kind, plot mode, source byte and bit. An
// Enhanced run looks each source pixel up in the painting's table.
#include <zlib.h>
#include "kinds.h"

static FILE *frames, *pictures, *events;
static int field, pc, sprite_build, replay, in_hook, inputs, picture_due, on_title;
static int previous_ear = -1, updates, checked, irqs, edges, endings, level_ends, in_level_end;
static uint64_t elapsed;
static uint8_t coverage[6144], screen[6912], mask[6144], sampled_coverage;
// Kind index + 1 of the figure that last covered each pixel, 0 for none.
static uint8_t pixel_kind[6144 * 8], picture_kind[6144 * 8];
static int draw_kind;
// Source pixel: kind + 1 << 24 | mode << 19 | bit << 16 | source byte (0: none).
// Modes: 0 masked, 1 solid, 2 inverted, 3 bolt.
static uint32_t pixel_src[6144 * 8], picture_src[6144 * 8];
static int draw_mode, enhanced, painted_px, transparent_px, mismatch_px, empty_slots;
static uint16_t draw_base;
static uint8_t original[0x5000];          // $B000-$FFFF as loaded: solid or inverted
struct paint { uint32_t key; uint16_t value; };   // value: ink 0x8000, transparent 0x4000, RRRGGGBB
static struct paint *paints;
static size_t paint_count;
static uint64_t kind_pixels[KIND_COUNT], black_pixels, unlisted_pixels;
static uint32_t kind_papers[KIND_COUNT];
static int kind_shown[KIND_COUNT];
static const char *dump_dir;
// Route "retail-zx81" chooses the game's COLOUR option ZX81 (key 5) at CHOOSE first
// and restarts each game 1,400 fields after its game over.
static int zx81_route, last_end = -100000;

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

static int find_kind(int address, int width, int height) {
    for (size_t i = 0; i < sizeof kind_figures / sizeof *kind_figures; i++)
        if (kind_figures[i].address == address && kind_figures[i].width == width &&
            kind_figures[i].height == height) return kind_figures[i].kind + 1;
    return 0;
}

// The native draw entries identify each figure from the game's own registers.
static void figure_entry(void) {
    int hl = z.h << 8 | z.l;
    if (pc == 0xa0f9) draw_kind = find_kind(hl, (z.ix & 255) == 3 ? 3 : 2, 2 * z.a_), draw_mode = 0;
    else if (pc == 0x9995) draw_kind = find_kind(hl, 6, 56), draw_mode = 0;
    else if (pc == 0xa184) draw_kind = SHIMMER_KIND + 1, draw_mode = 0;
    else if (pc == 0xa232) {
        draw_kind = find_kind(hl, 3, 16);
        draw_mode = zm_peek(hl) == original[hl - 0xb000] ? 1 : 2;
    } else if (pc == 0xa7dd) {
        draw_base = zm_peek(z.iy + 14) & 4 ? 0xb010 : 0xb000;
        draw_kind = find_kind(draw_base, 2, 3), draw_mode = 3;
    }
}

// The source byte a covering write draws from (the game's own registers).
static int source_of(void) {
    static const uint16_t bolt[] = {0xa7e5, 0xa7e7, 0xa7e9, 0xa7eb, 0xa7ed, 0xa7ef};
    if (writer(0xa107, 0xa125, 6) || writer(0xa141, 0xa153, 6) || writer(0x99a1, 0x99e3, 6) ||
        writer(0xa1a1, 0xa1dd, 12)) return (z.sp - 1) & 0xffff;
    if (pc == 0xa23d || pc == 0xa242 || pc == 0xa247) return (z.sp - 2) & 0xffff;
    if (pc == 0xa23f || pc == 0xa244 || pc == 0xa249) return (z.sp - 1) & 0xffff;
    for (int i = 0; i < 6; i++) if (pc == bolt[i]) return draw_base + i;
    return -1;
}

static void screen_write(uint16_t address) {
    if (sprite_build || address < 0x4000 || address >= 0x5800) return;
    uint8_t *bits = &coverage[address - 0x4000], covered = 0;
    if (writer(0xa107, 0xa125, 6) || writer(0xa141, 0xa153, 6) ||
        writer(0x99a1, 0x99e3, 6)) covered = ~z.e | z.d;
    else if (writer(0xa1a1, 0xa1dd, 12)) covered = sampled_coverage;
    else if (writer(0xa23d, 0xa249, 1) || writer(0xa7e5, 0xa7ef, 1)) *bits = covered = 255;
    else *bits = 0;
    *bits |= covered;
    int source = covered ? source_of() : -1;
    for (int i = 0; i < 8; i++)
        if (covered & (128 >> i)) {
            pixel_kind[(address - 0x4000) * 8 + i] = draw_kind;
            pixel_src[(address - 0x4000) * 8 + i] = source < 0 || !draw_kind ? 0 :
                (uint32_t)draw_kind << 24 | draw_mode << 19 | i << 16 | source;
        }
}

// Owned ink stays black and the kind's colour fills the rest; a bolt shows its
// colour on the ink. With the game's COLOUR option on ZX81 every kind is bright
// white. Black-on-black cells stay black. A pixel no listed figure covered
// keeps its cell's ink or paper. Returns a ULA colour 0-15.
static int expected_colour(int a, int bit, int attr, int kind, int zx81) {
    int on = !!(screen[a] & bit);
    if (!(attr & 63)) return 0;
    if (!kind) return (on ? attr & 7 : (attr >> 3) & 7) | ((attr & 64) >> 3);
    return on == kind_info[kind - 1].bolt ? (zx81 ? 15 : kind_info[kind - 1].colour) : 0;
}

static int paint_order(const void *a, const void *b) {
    uint32_t x = *(const uint32_t *)a, y = ((const struct paint *)b)->key;
    return x < y ? -1 : x > y;
}

// Enhanced: the painted colour (RRRGGGBB), -1 for a transparent pixel, -2 for
// black where the native screen disagrees with the figure's own ink.
static int painted_colour(uint32_t src, int on) {
    const struct paint *p = src ? bsearch(&src, paints, paint_count, sizeof *paints, paint_order) : NULL;
    if (!p) fail("owned pixel without a painted source pixel");
    if (!!(p->value & 0x8000) != on) return -2;
    return p->value & 0x4000 ? -1 : p->value & 255;
}

static int next9(int rrrgggbb) {
    return rrrgggbb << 1 | ((rrrgggbb | rrrgggbb >> 1) & 1);
}

static void dump_picture(const uint8_t pixels[192][256], const char *why) {
    char name[512];
    snprintf(name, sizeof name, "%s/picture-%05d.ppm", dump_dir, checked);
    FILE *f = fopen(name, "wb");
    if (!f) fail("writing a picture dump");
    fprintf(f, "P6 512 192 255\n");
    for (int y = 0; y < 192; y++)
        for (int side = 0; side < 2; side++)
            for (int x = 0; x < 256; x++) {
                int a = ((y & 0xc0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3);
                int attr = screen[6144 + (y / 8) * 32 + x / 8], bright = (attr & 64) >> 3;
                int ula = (screen[a] & (128 >> (x & 7)) ? attr & 7 : (attr >> 3) & 7) | bright;
                int v = side && pixels[y][x] ? S.pal[2][pixels[y][x]] : S.pal[0][ula];
                fputc(((v >> 6) & 7) * 255 / 7, f);
                fputc(((v >> 3) & 7) * 255 / 7, f);
                fputc((v & 7) * 255 / 7, f);
            }
    fclose(f);
    snprintf(name, sizeof name, "%s/pictures.txt", dump_dir);
    f = fopen(name, "a");
    if (!f) fail("writing the picture index");
    fprintf(f, "%d %s\n", checked, why);
    fclose(f);
}

// The displayed ULA bank with any visible hardware sprites over it, as RGB333.
static uint16_t displayed_rgb[192 * 256];
static uint32_t displayed_crc(void) {
    uint16_t (*rgb)[256] = (uint16_t (*)[256])displayed_rgb;
    const uint8_t *ula = ram + ((S.nr[0x69] & 0x40) ? 14 : 10) * PAGE;
    for (int y = 0; y < 192; y++)
        for (int x = 0; x < 256; x++) {
            int a = ((y & 0xc0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3);
            int attr = ula[6144 + (y / 8) * 32 + x / 8];
            int c = (ula[a] & (128 >> (x & 7)) ? attr & 7 : (attr >> 3) & 7) | ((attr & 64) >> 3);
            rgb[y][x] = S.pal[0][c] & 0x1ff;
        }
    for (int slot = 0; (S.nr[0x15] & 1) && slot < 128; slot++) {
        const uint8_t *attr = S.attr[slot];
        if (!(attr[3] & 128)) continue;
        int id = (attr[3] & 63) * 2 + ((attr[4] >> 6) & 1);
        for (int j = 0; j < 256; j++) {
            int packed = S.pattern[id * 128 + j / 2];
            int colour = ((j & 1) ? packed : packed >> 4) & 15;
            int x = attr[0] + (attr[2] & 1) * 256 - 32 + j % 16, y = attr[1] - 32 + j / 16;
            if (colour && (unsigned)x < 256 && (unsigned)y < 192)
                rgb[y][x] = S.pal[2][(attr[2] & 0xf0) | colour] & 0x1ff;
        }
    }
    return crc32(0, (const uint8_t *)displayed_rgb, sizeof displayed_rgb);
}

// From a level's end to the next level's first update, both builds must show
// the same picture in every field.
static void level_end_field(void) {
    static int count;
    if (!in_level_end) return;
    fprintf(events, "level %d %08x\n", field, displayed_crc());
    const char *dir = getenv("HYSTERIA_LEVEL_DUMP");
    if (dir && count++ % 50 == 0) {
        char name[512];
        snprintf(name, sizeof name, "%s/%s-%05d.ppm", dir, sprite_build ? "sprites" : "native", field);
        FILE *f = fopen(name, "wb");
        if (!f) fail("writing a level-end dump");
        displayed_crc();
        fprintf(f, "P6 256 192 255\n");
        for (int i = 0; i < 192 * 256; i++) {
            int v = displayed_rgb[i];
            fputc(((v >> 6) & 7) * 255 / 7, f);
            fputc(((v >> 3) & 7) * 255 / 7, f);
            fputc((v & 7) * 255 / 7, f);
        }
        fclose(f);
    }
}

static void picture(void) {
    checked++;
    if (!sprite_build) {
        if (fwrite(screen, sizeof screen, 1, pictures) != 1 ||
            fwrite(mask, sizeof mask, 1, pictures) != 1) fail("writing native picture");
        for (int a = 0; a < 6144; a++)
            if (mask[a] && (fwrite(&picture_kind[a * 8], 8, 1, pictures) != 1 ||
                            fwrite(&picture_src[a * 8], 32, 1, pictures) != 1))
                fail("writing native figure kinds");
        return;
    }
    uint8_t native[6912], pixels[192][256] = {{0}};
    if (fread(native, sizeof native, 1, pictures) != 1 ||
        fread(mask, sizeof mask, 1, pictures) != 1) fail("missing native picture");
    for (int a = 0; a < 6144; a++)
        if (mask[a] && (fread(&picture_kind[a * 8], 8, 1, pictures) != 1 ||
                        fread(&picture_src[a * 8], 32, 1, pictures) != 1))
            fail("missing native figure kinds");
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
        if (!used && !enhanced) fail("visible slot with empty pattern");
        if (!used) empty_slots++;           // Enhanced: owned pixels all painted transparent
    }
    uint32_t papers[KIND_COUNT] = {0};
    int box[KIND_COUNT][4];
    for (int k = 0; k < KIND_COUNT; k++) box[k][0] = box[k][1] = 999, box[k][2] = box[k][3] = -1;
    int zx81 = ram[4 * PAGE + 0x0ae0] != 0;     // the game's COLOUR option at $8AE0
    if (zx81_route && !zx81) fail("the ZX81 colour option was not selected");
    for (int a = 0; a < 6144; a++) {
        int y = ((a & 0x1800) >> 5) + ((a & 0xe0) >> 2) + ((a >> 8) & 7);
        int x = (a & 31) * 8, attr = screen[6144 + (y / 8) * 32 + x / 8];
        for (int i = 0, bit = 128; bit; bit >>= 1, x++, i++) {
            int got = pixels[y][x], kind = picture_kind[a * 8 + i];
            if (got && !(mask[a] & bit)) fail("sprite pixel on a pixel no figure owns");
            if (enhanced && (mask[a] & bit)) {
                int on = !!(screen[a] & bit), want = -2;
                if (attr & 63) want = painted_colour(picture_src[a * 8 + i], on);
                else if (!got) continue;            // black cell: the ULA shows black too
                else black_pixels++;
                if (want == -1) {
                    transparent_px++;
                    if (got) fail("sprite pixel where the painting is transparent");
                    continue;
                }
                if (want == -2 && (attr & 63)) mismatch_px++;
                if (want == -2) want = 0;
                else if (zx81 && want) want = 0xff;
                painted_px++;
                if (!got || S.pal[2][got] != next9(want)) {
                    char why[200];
                    snprintf(why, sizeof why, "painted colour at (%d, %d): sprite index %02x (%03x), expected "
                             "%02x for source %08x, cell attribute %02x", x, y, got, got ? S.pal[2][got] : 0,
                             want, picture_src[a * 8 + i], attr);
                    fail(why);
                }
                if (attr & 63) kind_pixels[kind ? kind - 1 : 0] += !!kind;
                continue;
            }
            if (!!got != !!(mask[a] & bit)) fail("sprite coverage");
            if (!got) continue;
            int want = expected_colour(a, bit, attr, kind, zx81);
            if (S.pal[2][got] != S.pal[0][want]) {
                char why[160];
                snprintf(why, sizeof why, "sprite colour at (%d, %d): sprite index %02x, expected ULA %d "
                         "for kind %d, cell attribute %02x", x, y, got, want, kind, attr);
                fail(why);
            }
            if (!(attr & 63)) black_pixels++;
            else if (!kind) unlisted_pixels++;
            else {
                kind_pixels[kind - 1]++;
                papers[kind - 1] |= 1u << (((attr >> 3) & 7) | ((attr & 64) >> 3));
                int *b = box[kind - 1];
                if (x < b[0]) b[0] = x;
                if (y < b[1]) b[1] = y;
                if (x > b[2]) b[2] = x;
                if (y > b[3]) b[3] = y;
            }
        }
    }
    // Keep the first picture where each kind crosses two or more paper colours;
    // until then, its first picture and the first on another paper.
    char why[1024] = "";
    for (int k = 0; k < KIND_COUNT; k++) {
        const char *event = NULL;
        if (!kind_shown[k] && __builtin_popcount(papers[k]) > 1) {
            kind_shown[k] = checked;
            event = "crosses papers";
        } else if (!kind_shown[k] && papers[k] && !kind_papers[k]) event = "first seen";
        else if (!kind_shown[k] && (papers[k] & ~kind_papers[k]) &&
                 __builtin_popcount(kind_papers[k]) == 1) event = "on another paper";
        // HYSTERIA_PAPERS=1 lists each kind's first picture on each paper colour;
        // HYSTERIA_PAPERS=<kind name> lists every picture of that kind.
        const char *list = getenv("HYSTERIA_PAPERS");
        int every = list && !strcmp(list, kind_info[k].name);
        for (int paper = 0; list && paper < 16; paper++)
            if ((papers[k] & (every ? ~0u : ~kind_papers[k])) & (1u << paper))
                fprintf(stderr, "paper: %s on paper %d in picture %d at %d,%d-%d,%d\n", kind_info[k].name,
                        paper, checked, box[k][0], box[k][1], box[k][2], box[k][3]);
        kind_papers[k] |= papers[k];
        if (event && strlen(why) < sizeof why - 80)
            snprintf(why + strlen(why), sizeof why - strlen(why), "%s%s %s", *why ? "; " : "",
                     kind_info[k].name, event);
    }
    const char *wanted = getenv("HYSTERIA_DUMP_PICTURES");
    char tag[32];
    snprintf(tag, sizeof tag, ",%d,", checked);
    if (dump_dir && wanted) {
        char list[1024];
        snprintf(list, sizeof list, ",%s,", wanted);
        if (strstr(list, tag) && !*why) snprintf(why, sizeof why, "requested");
    }
    if (dump_dir && *why) dump_picture((const uint8_t (*)[256])pixels, why);
}

static void observe(void) {
    pc = z.pc;
    if (!field || (pc >= 0x8000 && pc < 0xa000 && S.mmu[4] != 4)) return;
    if (pc == 0x8ebf) { updates++; in_level_end = 0; event('U', 0); }
    if (pc == 0x8cf7) {
        // The two builds reach this call at different ticks of the same field.
        level_ends++;
        in_level_end = 1;
        fprintf(events, "L %d\n", field);
    }
    if (pc == 0x8f61) { endings++; on_title = 1; last_end = field; event('G', 0); }
    if (pc == 0x8cf1) on_title = 0;
    if (writer(0xa199, 0xa1d5, 12)) sampled_coverage = ~z.e | z.d;
    if (!sprite_build) figure_entry();
    if (pc == 0x8ec2) {
        memcpy(screen, ram + 10 * PAGE, sizeof screen);
        memcpy(mask, coverage, sizeof mask);
        memcpy(picture_kind, pixel_kind, sizeof picture_kind);
        memcpy(picture_src, pixel_src, sizeof picture_src);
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
    level_end_field();
}

static void retail_frame(void) {
    static const int zx81_start[][4] = {{20,28,3,4}, {60,68,3,0}, {100,110,7,0}};
    for (size_t i = 0; zx81_route && i < 3; i++) {
        const int *k = zx81_start[i];
        if (field == k[0] || field == k[1]) nx_key(k[2], k[3], field == k[0]);
    }
    if (zx81_route && (field == last_end + 1400 || field == last_end + 1408))
        nx_key(3, 0, field == last_end + 1400);
    if (zx81_route && (field == last_end + 1430 || field == last_end + 1440))
        nx_key(7, 0, field == last_end + 1430);
    static const int keys[][4] = {
        {20,28,3,0}, {50,60,7,0}, {400,700,5,0}, {500,550,7,0},
        {5600,5608,3,0}, {5630,5640,7,0}, {6000,6300,5,0},
        {12800,12808,3,0}, {12830,12840,7,0}
    };
    for (size_t i = 0; i < sizeof keys / sizeof *keys; i++) {
        const int *k = keys[i];
        if ((field == k[0] || field == k[1]) && !(zx81_route && (field < 100 || field >= 5600)))
            nx_key(k[2], k[3], field == k[0]);
    }
    nx_frame();
    if (on_title) {
        const uint32_t *display = nx_picture_native();
        fprintf(events, "title %d %08x %08x\n", field, crc32(0, ram + 10 * PAGE, 6912),
                crc32(0, (const uint8_t *)display, 640 * 256 * 4));
    }
    level_end_field();
}

int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--id")) { puts(PROBE_ID); return 0; }
    if (argc != 8 && argc != 9) return 2;
    // "enhanced": the sprite build with the painting; argv[8] is its paint table.
    enhanced = !strcmp(argv[1], "enhanced");
    sprite_build = enhanced || !strcmp(argv[1], "sprites");
    if (enhanced) {
        FILE *f = argc == 9 ? fopen(argv[8], "rb") : NULL;
        if (!f) fail("opening the paint table");
        fseek(f, 0, SEEK_END);
        paint_count = ftell(f) / 6;
        rewind(f);
        paints = malloc(paint_count * sizeof *paints);
        for (size_t i = 0; i < paint_count; i++) {
            uint8_t item[6];
            if (fread(item, 6, 1, f) != 1) fail("reading the paint table");
            paints[i].key = item[0] | item[1] << 8 | item[2] << 16 | (uint32_t)item[3] << 24;
            paints[i].value = item[4] | item[5] << 8;
        }
        fclose(f);
    }
    zx81_route = !strcmp(argv[3], "retail-zx81");
    replay = strcmp(argv[3], "retail") != 0 && !zx81_route;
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
    // $B000-$FFFF as loaded (bank 2 high half, bank 0): solid figures as the atlas has them.
    for (int a = 0xb000; a < 0x10000; a++)
        original[a - 0xb000] = ram[(a < 0xc000 ? 5 : a < 0xe000 ? 0 : 1) * PAGE + (a & 0x1fff)];
    int limit = atoi(argv[7]);
    dump_dir = sprite_build ? getenv("HYSTERIA_DUMP") : NULL;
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
    if (sprite_build) {
        // Colour evidence for the report; the comparison itself is the event logs.
        fprintf(stderr, "colours: %d pictures; owned pixels by kind:", checked);
        for (int k = 0; k < KIND_COUNT; k++)
            fprintf(stderr, " %s %llu on %d papers (first crossing %d);", kind_info[k].name,
                    (unsigned long long)kind_pixels[k], __builtin_popcount(kind_papers[k]),
                    kind_shown[k]);
        fprintf(stderr, " black cells %llu; no listed figure %llu\n",
                (unsigned long long)black_pixels, (unsigned long long)unlisted_pixels);
        if (enhanced)
            fprintf(stderr, "colours: painted pixels %d checked, %d transparent, %d black where the screen "
                    "differs, %d sprites with only transparent pixels\n", painted_px, transparent_px, mismatch_px,
                    empty_slots);
    }
    if (fclose(pictures) || fclose(events)) fail("writing evidence");
    printf("%d fields, %d pictures, %d IRQs, %d beeper edges, %d game overs, %d level ends\n",
           limit, checked, irqs, edges, endings, level_ends);
    return 0;
}
