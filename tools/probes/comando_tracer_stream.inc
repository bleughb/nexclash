/* Inputs and accepted IRQs come from the original CPU. The candidate keeps
   its entire guest address space and runs through calls, waits and transitions. */
static unsigned visits[65536], irqs_done, inputs_done, frames_done, checks_done;
static int game_pc, on, error, checkpoint_error;
static unsigned events[1000000][3], nport, pos, pic_expected[100000], nscreen, picpos;
static unsigned long long expected_bus[5000000], nbus,buspos, reads_done,rom_reads;
static int private_pc(void){
    return (S.mmu[1]==21 && (z.pc<0x4000 || (z.sp>=0x2000&&z.sp<0x3000))) || (z.pc>=0xe500&&z.pc<0xe585);
}
static void stream_read(uint16_t a,uint8_t v) {
    if(!on || game_pc<0 || a>=0x5b00 || error)return;
    unsigned long long ev=(((unsigned long long)game_pc<<16)|a)*256+v;
    if(buspos>=nbus || expected_bus[buspos]!=ev){
       fprintf(stderr,"native screen read mismatch current IRQ %u frame %u read %llu: expected %010llx got %010llx\n",irqs_done,frames_done,reads_done,expected_bus[buspos],ev);error=6;
    }
    buspos++; if(a<0x4000)rom_reads++;else reads_done++;
}
static uint8_t input_stream(uint16_t p,uint8_t native){
    if(!on || game_pc<0 || error)return native;
    if(pos>=nport || events[pos][0]!=(unsigned)game_pc || events[pos][1]!=p){
        fprintf(stderr,"port mismatch IRQ %u input %u native %04x:%04x expected %04x:%04x\n",irqs_done,inputs_done,game_pc,p,events[pos][0],events[pos][1]);error=1; return native;}
    inputs_done++;return events[pos++][2];
}
static void before_step(void){
    if(!on)return;
    game_pc=private_pc()?-1:z.pc;
    if(game_pc<0)return;
    visits[game_pc]++;


    if(game_pc==0xac49){
        unsigned crc=crc32(0,rp[2],6912);
        if(picpos>=nscreen || crc!=pic_expected[picpos]){
            fprintf(stderr,"completed picture mismatch %u, IRQ %u: %08x / %08x\n",checks_done,irqs_done,crc,pic_expected[picpos]);error=5;
        }
        picpos++;checks_done++;
    }
}
void queue_port(unsigned pc,unsigned p,unsigned v){if(nport>=1000000)abort();events[nport][0]=pc;events[nport][1]=p;events[nport++][2]=v;}
void queue_pic(unsigned crc){if(nscreen>=100000)abort();pic_expected[nscreen++]=crc;}
void queue_read(int pc,int a,int v){if(nbus>=5000000)abort();expected_bus[nbus++]=(((unsigned long long)pc<<16)|a)*256+v;}
static int tail_start,tail_length;
void ct_tail(int address,int length){tail_start=address;tail_length=length;}
void joint_start(Z80 *state,uint8_t **slots){
    uint8_t tail[256];
    if(tail_length>256)abort();
    for(int i=0;i<tail_length;i++)tail[i]=zm_peek(tail_start+i);
    for(int i=2;i<8;i++)memcpy(wp[i],slots[i],8192);
    for(int i=0;i<65536;i++)if(patches[i])wp[i>>13][i&8191]=values[i];
    for(int i=0;i<tail_length;i++){int a=tail_start+i;wp[a>>13][a&8191]=tail[i];}
    z=*state;zQ=0;game_pc=z.pc;on=1;
}
int follow_boundary(unsigned goal,unsigned count,int halted,int ack,int frame){
    int steps=0;frames_done=frame;
    while(!error && (private_pc() || z.pc!=goal || visits[goal]!=count || !!z.halted!=halted)){
        if(z.halted || visits[goal]>count || ++steps>18000000){error=2;break;}
        instructionRuns(stepDiv=speedDiv());
        if(S.m28>=frameT*8){S.m28-=frameT*8;S.ctcClock28-=frameT*8;}
    }
    if(!error && (pos!=nport || picpos!=nscreen || buspos!=nbus))error=3;
    if(!error && ack){
        if(!z.iff1)error=4;
        else{
          if(z.eiDelay==1)z.eiDelay=0;
          stepDiv=speedDiv();zT=stepT0=0;z80_int();S.m28+=(long long)zT*stepDiv;zT=0;ctcSync();irqs_done++;
        }
    }
    if(error)fprintf(stderr,"stream status %d at frame %d IRQ %d: Next %04x halt %d goal %04x halt %d visits %u/%u inputs %u/%u screens %u/%u reads %llu/%llu\n",error,frame,irqs_done,z.pc,z.halted,goal,halted,visits[goal],count,pos,nport,picpos,nscreen,buspos,nbus);
    pos=nport=picpos=nscreen=0;buspos=nbus=0;return error;
}
void ct_stream_results(unsigned long long *out){
    unsigned long long values[]={frames_done+1,irqs_done,inputs_done,checks_done,reads_done,rom_reads,error};
    memcpy(out,values,sizeof values);
}
