/* Inputs and accepted IRQs come from the original CPU. The candidate keeps
   its entire guest address space and runs through calls, waits and transitions. */
static unsigned visits[65536], irqs_done, inputs_done, frames_done, checks_done;
static int game_pc, on, error, checkpoint_error;
static unsigned events[1000000][3], nport, pos, pic_expected[100000], nscreen, picpos;
static unsigned long long expected_bus[5000000], nbus,buspos, reads_done,rom_reads;
static int private_pc(void){
    return (S.mmu[1]==21 && (z.pc<0x4000 || (z.sp>=0x2000&&z.sp<0x3000))) || (z.pc>=0xe500&&z.pc<CT_GATES_END);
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
/* What the Next shows at an accepted IRQ, against the original's screen. Checked while the
   original's playfield holds a picture its gameplay draw did not make (game over, score table,
   menus): the Copper's shadow-screen lines and every visible sprite pixel included. */
static const uint8_t *shown_screen; static int shown_foreign;
static unsigned long long shown_checks, shown_wrong, shown_pixels;
static uint8_t shown_cover[192][256]; static uint16_t shown_sprite[192][256];
void ct_shown(const uint8_t *screen,int foreign){shown_screen=screen;shown_foreign=foreign;}
static int shown_banks(uint8_t *bank){ /* bank 5 or 7 per pixel line, the Copper list run from line 0 */
    int b=(S.port7ffd&8)?7:5,from=0;
    memset(bank,b,192);
    if(!S.copMode)return 1;
    if(S.copMode!=3)return 0;
    for(int i=0;i<1024;i++){
        int ins=S.copper[i];
        if(ins&0x8000){
            int line=ins&0x1FF,over=((((ins>>9)&0x3F)*8+12)&0x1FF);
            if(line>=192)break;
            from=line+(over>=268);        /* a wait past the paper's right edge moves the next line */
        }else if(((ins>>8)&0x7F)==0x69){
            b=(ins&0x40)?7:5;
            memset(bank+from,b,192-from);
        }
    }
    return 1;
}
static void shown_check(int frame){
    uint8_t bank[192];
    unsigned wrong=0,shadow=0,sprite=0;
    shown_checks++;
    if(!shown_banks(bank)){shown_wrong++;fprintf(stderr,"shown picture: Copper mode %d not modelled\n",S.copMode);return;}
    memset(shown_cover,0,sizeof shown_cover);
    if(S.nr[0x15]&1){
        int x0=S.clip[1][0],x1=S.clip[1][1],y0=S.clip[1][2],y1=S.clip[1][3];
        const uint16_t *pal=S.pal[(S.nr[0x43]&8)?6:2];
        for(int i=0;i<128;i++){
            const uint8_t *attr=S.attr[i];
            if(!(attr[3]&128))continue;
            int slot=((attr[3]&63)<<1)|((attr[4]>>6)&1);
            for(int y=0;y<16;y++)for(int x=0;x<16;x++){
                int yy=attr[1]-32+y,xx=attr[0]+256*(attr[2]&1)-32+x;
                if(yy<y0||yy>y1||xx<x0||xx>x1||yy<0||yy>=192||xx<0||xx>=256)continue;
                int byte=S.pattern[128*slot+y*8+x/2],v=(x&1)?byte&15:byte>>4;
                if(v!=(S.nr[0x4b]&15)){shown_cover[yy][xx]=1;shown_sprite[yy][xx]=pal[(attr[2]&240)+v];}
            }
        }
    }
    const uint16_t *pal=S.pal[(S.nr[0x43]&2)?4:0];
    for(int y=0;y<192;y++){
        const uint8_t *m=ram+bank[y]*16384;
        for(int x=0;x<256;x++){
            int a=((y&192)<<5)+((y&7)<<8)+((y&56)<<2)+x/8,at=6144+(y>>3)*32+x/8,bit=7-(x&7);
            uint16_t want=pal[ulaStandardIndex(shown_screen[at],(shown_screen[a]>>bit)&1,0)];
            uint16_t got=shown_cover[y][x]?shown_sprite[y][x]:pal[ulaStandardIndex(m[at],(m[a]>>bit)&1,0)];
            if(got!=want){wrong++;if(shown_cover[y][x])sprite++;else if(bank[y]==7)shadow++;}
        }
    }
    if(wrong){
        if(shown_wrong++<4)fprintf(stderr,"shown picture differs at frame %d IRQ %u: %u pixels, %u from the shadow screen, %u sprite\n",frame,irqs_done,wrong,shadow,sprite);
        shown_pixels+=wrong;
    }
}
int follow_boundary(unsigned goal,unsigned count,int halted,int ack,int frame){
    int steps=0;frames_done=frame;
    while(!error && (private_pc() || z.pc!=goal || visits[goal]!=count || !!z.halted!=halted)){
        if(z.halted || visits[goal]>count || ++steps>18000000){error=2;break;}
        instructionRuns(stepDiv=speedDiv());
        if(S.m28>=frameT*8){S.m28-=frameT*8;S.ctcClock28-=frameT*8;}
    }
    if(!error && (pos!=nport || picpos!=nscreen || buspos!=nbus))error=3;
    if(!error && ack && shown_foreign)shown_check(frame);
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
    unsigned long long values[]={frames_done+1,irqs_done,inputs_done,checks_done,reads_done,rom_reads,error,
                                 shown_checks,shown_wrong,shown_pixels};
    memcpy(out,values,sizeof values);
}
