/* Compare the Kosmos NEX against real input at each original RZX boundary.
   Compile beside a private copy of the pinned OverSpec source from the reference set. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
static uint8_t recorded_input(uint16_t, uint8_t);
#include "kosmos_next_core.c"

static int strip_mode_addr; void strip_point(int a) {strip_mode_addr=a;}
static uint8_t expected_at_irq[49152];
static int waiting, key_pc, masked_store_pc, latest_target;
void irq_point(int p, int store) { key_pc=p; masked_store_pc=store; }
static const uint8_t *inputs;
static int left, bad, frame_number;
static unsigned long long pixels_wrong, frames_wrong, stale, native_wrong, checks;
static unsigned long long bad_clean,clean_delta,logic_reads,read_errors;
static const uint8_t *attr_values;
static int attr_remaining;
void reads(const uint8_t *bytes,int n) {attr_values=bytes;attr_remaining=n;}
static const uint8_t *variables, *saved_bitmap;
static unsigned long long different_variables, different_saved_bitmaps;
void compare_state(const uint8_t *v,const uint8_t *b) {variables=v;saved_bitmap=b;}
void state_counts(unsigned long long *out) {out[0]=different_variables;out[1]=different_saved_bitmaps;}
static uint16_t aliases[65536], extra[65536], room_returns[65536];
void room_pc(int pc,int alt,int ret) {aliases[pc]=alt; room_returns[pc]=ret;}
static uint8_t recorded_input(uint16_t port, uint8_t fallback) {
    if (!inputs || port == 0x243b || port == 0x253b) return fallback;
    if (left < 3 || port != inputs[0] + 256*inputs[1]) { bad = 1; return fallback; }
    uint8_t value = inputs[2]; inputs += 3; left -= 3; return value;
}
void alias_pc(int pc, int alt, int second) { aliases[pc] = alt; extra[pc] = second; }
int begin(const uint8_t *data, size_t n, int pc, int sp) {
    if (nx_load(data, n)) return 0;
    for (int i=0; i<500000 && (z.pc != pc || z.sp != sp); i++) instructionRuns(stepDiv = speedDiv());
    frameShape(); remap(); S.m28 = 0; zT = stepT0 = 0;
    return z.pc == pc && z.sp == sp;
}
static int native_pc(int pc) {
    return pc < 0x8000 || pc >= 0xe000 || S.mmu[pc >> 13] == (pc < 0xc000 ? pc >> 13 : 0);
}
static unsigned long long shadow_fields, shadow_diffs, shadow_bytes;
/* Sprite pixels below the HUD (y 32 on) outside the blue frame's inside (x 32-223, y 48-143), where the
   original never shows a figure: the frame's sides and the margins hide them (ink = paper). */
static unsigned long long outside_pixels, outside_fields;
void outside_counts(unsigned long long *out) {out[0]=outside_pixels;out[1]=outside_fields;}
void shadow_counts(unsigned long long *out) {
    out[0]=shadow_fields;out[1]=shadow_diffs;out[2]=shadow_bytes;
}
static void picture(const uint8_t *expected) {
    if(S.port7ffd & 8) {
        unsigned count=0;
        for(int off=0;off<6912;off++)
            count+=ram[10*PAGE+off]!=ram[14*PAGE+off];
        shadow_fields++;
        shadow_diffs+=(count!=0);
        shadow_bytes+=count;
        if(count && shadow_diffs<4)
            fprintf(stderr,"field %d shadow has %u different bytes at observation\n",frame_number,count);
    }
    uint8_t pixels[49152] = {0};
    unsigned outside = 0;
    for (int slot=0; slot<128; slot++) {
        const uint8_t *a=S.attr[slot];
        if (!(a[3]&128)) continue;
        int pattern = (a[3]&63)*2 + ((a[4]>>6)&1), matching = 0;
        for (int i=0; i<256; i++) {
            int colour = (S.pattern[128*pattern+i/2] >> ((i&1) ? 0 : 4)) & 15;
            if (!colour) continue;
            int x = a[0]+(a[2]&1)*256-32+i%16, y = a[1]-32+i/16;
            if ((unsigned)x>=256 || (unsigned)y>=192) { bad=3; return; }
            if (y>=32 && (x<32 || x>223 || y<48 || y>143)) outside++;
            int pos = ((y&192)*32+(y&7)*256+(y&56)*4+x/8)*8+(x&7);
            pixels[pos]=colour;
            matching |= expected[pos];
        }
        if (!matching) stale++;
    }
    if (outside) {
        if (!outside_fields) fprintf(stderr,"frame %d: %u sprite pixels outside the play area's frame\n",frame_number,outside);
        outside_pixels += outside; outside_fields++;
    }
    if (memcmp(pixels,expected,sizeof pixels)) {
        unsigned wrong = 0; int first = -1;
        for (int i=0;i<49152;i++) if (pixels[i]!=expected[i]) {
            wrong++; if (first<0) first=i;

        }
        if (frames_wrong < 8)
            fprintf(stderr,"frame %d: %u wrong sprite samples, at %04x, first byte $%04x bit %d: got %d expected %d\n",frame_number, wrong,latest_target,0x4000+first/8,first%8,pixels[first],expected[first]);
        pixels_wrong += wrong; frames_wrong++;
    }
    checks++;
}
int field(int target,int visits,const uint8_t *ports,int n,const uint8_t *screen,const uint8_t *expected,int iff,int im,const uint8_t *clean) {
    inputs=ports; left=n;
    for (int i=0;i<1000000;i++) {
        if (S.dOn) dmaService(S.m28 + frameT*8);
        contentionBitDue(S.m28);
        if (z.pc==aliases[0x2593] || z.pc==extra[0x2593]) {
            logic_reads++; if (attr_remaining<=0 || *attr_values!=z.a) read_errors++;
            if (attr_remaining>0) {attr_values++;attr_remaining--;}
        }
        if (waiting && z.pc==key_pc) { picture(expected_at_irq); waiting=0; }
        int strip = target==0xe85e || target==0xe87e || target==0xe892 || target==0xe899;
        int mode = ram[30*PAGE+strip_mode_addr-0xc000];
        int want = target==0xe85e?0:target==0xe87e?1:target==0xe892?2:3;
        int match = (!strip && target!=0x2303 && (target==0xe76a ? z.pc==masked_store_pc : z.pc==target) && native_pc(z.pc)) || (aliases[target] && (!room_returns[target] || (zm_peek(z.sp)+256*zm_peek(z.sp+1))==room_returns[target] || (target+2==room_returns[target] && ((z.h<<8)|z.l)==room_returns[target])) && (!strip || mode==want) && z.pc==aliases[target] && (z.pc<0xc000 || S.mmu[6]==30)) || (extra[target] && z.pc==extra[target]);
        if (z.halted) {S.m28+=4*speedDiv(); z.r++;} else instructionRuns(stepDiv=speedDiv());
        if (bad) {fprintf(stderr,"port or display divergence PC %04x rem %d\n",z.pc,left); return bad;}
        if (match && !--visits) {
            if (left || z.iff1!=iff || z.im!=im) {fprintf(stderr,"boundary ports %d iff %d/%d im %d/%d\n",left,z.iff1,iff,z.im,im);return 8;}
            if (variables && memcmp(variables,ram+0x2300,0x120)) {
                if (!different_variables) for (int j=0;j<0x120;j++) if (variables[j]!=ram[0x2300+j]) {
                    fprintf(stderr,"First variable mismatch frame %d $%04x: raw %d expected %d\n",frame_number,0xe300+j,ram[0x2300+j],variables[j]);break;
                }
                different_variables++;
            }
            if (saved_bitmap && memcmp(saved_bitmap,ram+4*PAGE+0x1e00,2048)) different_saved_bitmaps++;
            uint8_t native[6912];
            memcpy(native,ram+10*PAGE,6912);
            for(int c=0;c<256;c++) if(ram[46*PAGE+c]) native[0x1900+c]=ram[46*PAGE+256+c];
            for(int i=0;i<768;i++) {
                if(ram[10*PAGE+6144+i]!=clean[i])bad_clean++;
                if(screen[6144+i]!=clean[i])clean_delta++;
            }
            if (memcmp(native,screen,6912)) {
                native_wrong++;
                if(native_wrong<=4) for(int j=0;j<6912;j++) if(native[j]!=screen[j]) {
                    fprintf(stderr,"field %d logical $%04x differs: %d/%d target %04x\n",frame_number,0x4000+j,native[j],screen[j],target);break;
                }
            }
            if (attr_remaining) {read_errors+=attr_remaining;}
            if (waiting) {fprintf(stderr,"preceding IRQ never serviced\n");return 12;}
            latest_target=target;
            if (bad) return bad;
            inputs=NULL; ctcAdvance(S.m28); S.ctcClock28-=S.m28;S.m28=0;S.frames++;
            zT=stepT0=0;stepDiv=speedDiv(); if(z.eiDelay==1) z.eiDelay=0;
            z80_int();S.m28+=zT*stepDiv;
            if(z.pc==0x38 && iff) {memcpy(expected_at_irq,expected,49152);waiting=1;}
            else picture(expected);
            frame_number++;return 0;
        }
    }
    fprintf(stderr,"cannot reach target %04x PC %04x visits left %d\n",target,z.pc,visits);return 9;
}
int finish(void) {
    if (waiting) {
        inputs=NULL;
        for(int n=0;n<30000 && z.pc!=key_pc;n++) {
            if(S.dOn) dmaService(S.m28+frameT*8);
            instructionRuns(stepDiv=speedDiv());
        }
        if (z.pc!=key_pc) return 0;
        picture(expected_at_irq);waiting=0;
    }
    return !bad;
}
void counts(unsigned long long *out) {
    out[0]=checks;out[1]=frames_wrong;out[2]=pixels_wrong;out[3]=stale;out[4]=native_wrong;out[5]=bad_clean;out[6]=clean_delta;out[7]=logic_reads;out[8]=read_errors;
}
