// Replay Batman's original INs and compare the painted Next display at each update.
// Build with cc -O3 -I/path/to/overspec/classic batman_replay.c -lcrypto -lm -o batman-replay
#include "nx.c"
#include <openssl/sha.h>

static uint8_t stops[65536];

static int check_picture(FILE *events) {
    uint8_t expected_position[5], expected_digest[SHA256_DIGEST_LENGTH];
    uint8_t position[] = {zm_read(0x658b), zm_read(0x658c), zm_read(0x8f1d),
                          zm_read(0x8f1e), zm_read(0x8f1f)};
    if (fread(expected_position, 1, 5, events) != 5 ||
        fread(expected_digest, 1, sizeof expected_digest, events) != sizeof expected_digest ||
        memcmp(position, expected_position, 5)) return 0;
    // Reference record: enable, active 8-bit palette, Layer 2 indices, complete ULA.
    uint8_t picture[1 + 32 + 49152 + 6912] = {0}, digest[SHA256_DIGEST_LENGTH];
    picture[0] = !!(S.nr[0x69] & 128);
    if (picture[0]) {
        if (S.nr[0x12] != 42 || (S.nr[0x43] & 4)) return 0;
        for (int i = 0; i < 32; ++i) picture[1+i] = S.pal[1][i] >> 1;
    }
    memcpy(picture + 33, ram + 84 * PAGE, 49152);
    memcpy(picture + 33 + 49152, ram + 5 * 16384, 6912);
    SHA256(picture, sizeof picture, digest);
    return !memcmp(digest, expected_digest, sizeof digest);
}

static int supply_input(FILE *events) {
    uint8_t sample[3];
    if (fread(sample, 1, sizeof sample, events) != sizeof sample) return 0;
    int port = z.pc == 0x688c ? (z.a << 8) | 31 : BC;
    if (port != (sample[0] | (sample[1] << 8))) return 0;
    if ((port & 255) == 31) nx_kempston(sample[2] & 31);
    else for (int row = 0; row < 8; ++row)
        if (!(port & (256 << row)))
            for (int bit = 0; bit < 5; ++bit) nx_key(row, bit, !(sample[2] & (1 << bit)));
    return 1;
}

int main(int argc, char **argv) {
    if (argc != 4) return 2;
    FILE *nex = fopen(argv[1], "rb"), *events = fopen(argv[2], "rb");
    if (!nex || !events || fseek(nex, 0, SEEK_END)) return 2;
    long size = ftell(nex);
    rewind(nex);
    if (size < 512 || size > 2*1024*1024) return 2;
    uint8_t *file = malloc(size);
    if (!file || fread(file, 1, size, nex) != (size_t)size || nx_load(file, size)) return 2;
    free(file);
    fclose(nex);
    stops[0xffff] = 255;
    nx_debug_attach(stops);
    int reads = 0, updates = 0, frames = 0, limit = atoi(argv[3]);
    while (frames <= limit) {
        nx_frame();
        if (!nx_debug_stopped()) { ++frames; continue; }
        if (z.pc == 0xffff) {
            stops[0xffff] = 0;
            stops[0x65be] = stops[0x688c] = stops[0x68be] = stops[0x84d5] = 255;
        } else {
            int low = fgetc(events);
            if (low == EOF) return ferror(events) ? 2 : 0;
            int high = fgetc(events);
            if (high < 0 || z.pc != low + (high << 8) ||
                !(z.pc == 0x65be ? check_picture(events) : supply_input(events))) {
                fprintf(stderr, "Mismatch at PC %04x after %d pictures and %d reads\n", z.pc, updates, reads);
                return 1;
            }
            if (z.pc == 0x65be) ++updates;
            else ++reads;
        }
        nx_debug_run(0);
    }
    fprintf(stderr, "Timed out after %d pictures and %d reads\n", updates, reads);
    return 1;
}
