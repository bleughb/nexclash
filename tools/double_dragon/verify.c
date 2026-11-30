/* Execute each recorded presentation on the 128K Next timing model. The
 * reference executes the untouched game. The candidate executes the assembled
 * hook from its NEX. The oracle file is little endian (SkoolKit register order).
 * Build with -I/path/to/OverSpec/classic -lz -lm.
 */
#include "nx.c"
#include "test/probe.h"
#include <assert.h>
#include <zlib.h>

enum { GAME = 49152, MASK = 5120, PLAYFIELD = 40960 };
typedef struct {
    uint32_t frame, regs[30];
    uint8_t game[GAME], mask[MASK];
} Presentation;

static Presentation sample;
static State booted;
static unsigned char reference[GAME], inputs[65536], jumps[2][3];
static int input_count, consumed;

static void game_ram(uint8_t *bytes, int restore) {
    uint8_t *banks[] = {ram + 10 * PAGE, ram + 4 * PAGE, ram};
    for (int i = 0; i < 3; i++) {
        if (restore) memcpy(banks[i], bytes + i * 16384, 16384);
        else memcpy(bytes + i * 16384, banks[i], 16384);
    }
}
static void start(int patched) {
    const uint32_t *r = sample.regs;
    S = booted;
    S.m28 = 320;
    remap();
    frameShape();
    memset(&z, 0, sizeof z);
    z.a=r[0]; z.f=r[1]; z.b=r[2]; z.c=r[3];
    z.d=r[4]; z.e=r[5]; z.h=r[6]; z.l=r[7];
    z.a_=r[16]; z.f_=r[17]; z.b_=r[18]; z.c_=r[19];
    z.d_=r[20]; z.e_=r[21]; z.h_=r[22]; z.l_=r[23];
    z.ix=r[8]*256+r[9]; z.iy=r[10]*256+r[11]; z.sp=r[12];
    z.i=r[14]; z.r=r[15]; z.r7=r[15]&128; z.pc=r[24];
    z.iff1=z.iff2=r[26]; z.im=r[27]; z.memptr=r[29];
    assert(z.pc == 0xe615 && !z.iff1);
    game_ram(sample.game, 1);
    if (patched) {
        memcpy(ram+0x2615, jumps[0], 3);
        memcpy(ram+0x285d, jumps[1], 3);
    }
    consumed = 0;
}
static unsigned stack_return(void) {
    return zm_peek(z.sp) + 256 * zm_peek((z.sp+1)&65535);
}
static int advance(void) {
    int d = stepDiv = speedDiv();
    if (z.halted) haltedTurn(frameEnds(),d);
    else instructionRuns(d);
    if (S.m28 < frameEnds()) return 0;
    S.frames++;
    frameBegin();
    return 1;
}
static int run_to(unsigned address) {
    int fields=0;
    for (int n=0; n<300000 && z.pc!=address; n++) fields+=advance();
    if (z.pc != address) {
        fprintf(stderr,"frame %u, PC %04x did not reach %04x\n",sample.frame,z.pc,address);
        exit(2);
    }
    return fields;
}
static int keyboard(void *opaque, int dma, uint8_t value) {
    if (z.pc < 0x4000) return value;
    return consumed < input_count ? inputs[consumed++] : -1;
}
static int boundary(void *opaque, unsigned fetches, int type, unsigned *target, int *next, int *vector) {
    return 1; /* Real interrupts. Only input bytes come from the recording. */
}
static int interval(int fields, int bound) {
    nx_replay_trace(NULL,keyboard,boundary,0);
    while (fields<bound) {
        frameInterruptDue();
        nxInterrupt();
        if (z.pc==0xe615) break;
        fields += advance();
    }
    int failed = nxTrace.failed || consumed!=input_count;
    nx_replay_trace(NULL,NULL,NULL,0);
    return failed || fields==bound ? -1 : fields;
}
static unsigned pixel_errors(void) {
    unsigned errors=0;
    for (int y=0; y<160; y++) {
        spriteEntries(y+48);
        for (int x=0; x<256; x++) {
            int offset=32*y+x/8, bit=128>>(x%8);
            int colour=(sample.mask[offset]&bit) ? 1+!!(sample.game[0xac00+offset]&bit) : SPRITE_NONE;
            errors += lnSi[x+32]!=colour;
        }
    }
    return errors;
}
static int registers_match(Z80 before) {
    /* The core uses only bit seven of r7. The WZ latch is outside CMP_R. */
    before.r &= 127;
    before.r7 &= 128;
    before.memptr=z.memptr;
    Z80 after=z;
    after.r &= 127;
    after.r7 &= 128;
    return !memcmp(&before,&after,sizeof after);
}
int main(int argc, char **argv) {
    if (argc!=8) return 2;
    long size;
    uint8_t *nex=probeRead(argv[1],&size);
    const char *error=nx_load(nex,size);
    if (error) {fprintf(stderr,"%s\n",error);return 2;}
    for (int i=0; i<32; i++) nx_frame();
    assert(S.mmu[1]==21);
    memcpy(jumps[0],ram+0x2615,3);
    memcpy(jumps[1],ram+0x285d,3);
    /* Call the build's own relocation routine, just as its loader does
     * after copying an overlay. The trainer selections are disabled. */
    unsigned install=strtoul(argv[4],NULL,0), options=strtoul(argv[5],NULL,0);
    unsigned mission=strtoul(argv[6],NULL,0);
    uint8_t *page=ram+21*PAGE;
    page[options-8192]=0x3d; page[options-8192+1]=0x35; page[options-8192+2]=0x3d;
    z.halted=0; z.pc=install; z.a=mission-1; z.sp=0x34fc; z.iff1=z.iff2=0;
    page[0x14fc]=0xff; page[0x14fd]=0x34;
    run_to(0x34ff);
    booted=S;
    gzFile states=gzopen(argv[2],"rb");
    FILE *keys=fopen(argv[3],"rb");
    assert(states && keys);
    unsigned updates=0, intervals=0, archive_delta=0, max_slots=0, bad=0;
    int negative=atoi(argv[7]);
    int got;
    while ((got=gzread(states,&sample,sizeof sample))==(int)sizeof sample) {
        uint32_t recorded, length;
        assert(fread(&recorded,4,1,keys)==1 && fread(&length,4,1,keys)==1);
        assert(length<sizeof inputs && fread(inputs,1,length,keys)==length);
        input_count=length;
        start(0);
        unsigned caller=stack_return();
        int elapsed=run_to(caller);
        Z80 regs=z;
        game_ram(reference,0);
        int normal=recorded ? interval(elapsed,recorded+50) : 0;
        start(1);
        elapsed=run_to(caller);
        unsigned wrong=pixel_errors();
        if (negative && zm_peek(0x3505)) {
            /* A missing sprite must fail the independent original-plot oracle. */
            S.nr[0x15]=0;
            return pixel_errors()>wrong && !wrong ? 0 : 1;
        }
        int regbad=!registers_match(regs), memorybad=0;
        for (int i=0; i<GAME; i++) {
            if ((i>=0xa615 && i<0xa618) || (i>=0xa85d && i<0xa860)) continue;
            memorybad += reference[i]!=zm_peek(i+16384);
        }
        unsigned slots=zm_peek(0x3505);
        if (slots>max_slots) max_slots=slots;
        memcpy(booted.attr,S.attr,sizeof S.attr);
        memcpy(booted.pattern,S.pattern,sizeof S.pattern);
        int converted=recorded ? interval(elapsed,recorded+50) : 0;
        if (recorded) {intervals++;archive_delta += normal!=(int)recorded;}
        if (wrong || memorybad || regbad || normal<0 || converted!=normal) {
            if (bad++<3) fprintf(stderr,"mission %u frame %u: pixels %u RAM %d CPU %d intervals %d/%d\n",
                                 mission,sample.frame,wrong,memorybad,regbad,normal,converted);
        }
        updates++;
    }
    if (got!=0 || gzclose(states)!=Z_OK || fgetc(keys)!=EOF || !updates || negative) return 2;
    fclose(keys);
    printf("%u %u %u %u %u\n",updates,intervals,archive_delta,max_slots,bad);
    return bad!=0;
}
