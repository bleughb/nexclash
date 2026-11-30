/* Time the original Kosmos masked plot per X shift and beam phase (kosmos_verify.clock_table).
   Compiled beside a private copy of the pinned OverSpec source from the reference set. */
#include <stdint.h>
#include <string.h>
static void sample_store(void);
#include "kosmos_clock_core.c"

static int armed, elapsed, count, entry, first, samples[96], exits, inject;
static void sample_store(void) {
    if(!armed) return;
    if(z.pc==0xe700 && !count && !entry) {
        entry=1;
        if(inject>=0) zm_write(0xe72e,(zm_peek(0xe72e)&248)+inject);
        first=elapsed+S.m28;
    }
    if(entry && z.pc==0xe76a && count<96) samples[count++]=elapsed+S.m28-first;
    if(entry && z.pc==0xe776) {exits=elapsed+S.m28-first;armed=0;}
}
int clock_plot(const uint8_t* data,int size,int pc,int sp,int phase,int shift,int startplot,int*out) {
    armed=0;
    if(nx_load(data,size))return -1;
    int boot=0;
    for(int i=0;i<3500000;i++){
        if(z.pc==pc && z.sp==sp)boot=1;
        if(boot && z.pc==(startplot?0xe700:0xa7f3))break;
        if(S.dOn)dmaService(S.m28+8*frameT);
        instructionRuns(stepDiv=speedDiv());
        if(S.m28>=8*frameT){S.m28-=8*frameT;S.frames++;zT=stepT0=0;}
    }
    if(!boot || z.pc!=(startplot?0xe700:0xa7f3))return -2;
    frameShape();S.m28=S.ctcClock28=phase;S.irqEnd28=-1;S.dNext=0;
    nx_key(5,1,1);nx_key(7,2,1);
    armed=1;count=entry=exits=0;inject=shift;
    for(int i=0;armed&&i<4;i++) {elapsed=i*559104;nx_frame();}
    if(count!=96||!exits)return -3;
    *out++=first-phase;*out++=exits;memcpy(out,samples,sizeof samples);return 0;
}
