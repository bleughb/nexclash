// Pair the native image with the archived game's actual register/memory
// state at each renderer entry. Keep all private pages, slots and Copper.
static unsigned long long gameregs, bad_regs, bad_memory, hw_samples, hw_wrong, rgb_wrong, blank_slots, panel_boundary, play_boundary, stale, shadow_wrong, page_error;
static uint32_t examples;
static int last_stop,run_kind,setup_done;
static unsigned long long pairs;
static void paired_start(Z80 *state,uint8_t **slots,int end,int kind,int ticks){
    uint8_t dirty=zm_peek(0xe4ff);
    for(int i=2;i<8;i++)memcpy(wp[i],slots[i],8192);
    for(int a=0xac00;a<0xe600;a++)if(patches[a])
        wp[a>>13][a&8191]=values[a];
    if(setup_done){
        wp[7][0x4ff]=dirty;
        for(int a=0;a<2;a++){
            wp[6][(0xd4ae + a)&8191]=((G_HIDE>>(8*a))&255);
            wp[6][(0xdd83+a)&8191]=((G_HIDE>>(8*a))&255);
        }
    }
    z=*state;zQ=0;
    if(z.pc==0xac34)setup_done=1;
    S.m28=8*(ticks%frameT);S.ctcClock28=S.m28;
    for(int i=0;i<400000;i++){
        instructionRuns(stepDiv=speedDiv());
        if(S.m28>=frameT*8){S.m28-=frameT*8;S.ctcClock28-=frameT*8;}
        if(z.pc==end && S.mmu[1]!=21)break;
        if(i==399999){fprintf(stderr,"paired CPU did not return pc %04x stop %04x start %04x\n",z.pc,end,state->pc);exit(2);}
    }
    pairs++;last_stop=end;run_kind=kind;
}
static void paired_end(Z80 *s,uint8_t **slots,uint32_t *owner,uint8_t *palette_by_owner,int frame){
    if(s->pc!=last_stop)return;
    last_stop=0;
    gameregs++;
    if(memcmp(&z,s,17)||z.ix!=s->ix||z.iy!=s->iy||z.sp!=s->sp||z.iff1!=s->iff1||z.iff2!=s->iff2||z.im!=s->im||z.halted!=s->halted){
        if(bad_regs++<3)fprintf(stderr,"register mismatch frame %d kind %d pc %04x IFF %d/%d SP %04x/%04x\n",frame,run_kind,z.pc,z.iff1,s->iff1,z.sp,s->sp);
    }
    if(memcmp(rp[2],slots[2],6912)){if(bad_memory++<3)fprintf(stderr,"screen differs frame %d kind %d\n",frame,run_kind);}
    if(run_kind!=1 && run_kind!=4 && run_kind!=5 && run_kind!=6)return;
    int panel=run_kind!=1;
    if(panel)panel_boundary++;else play_boundary++;
    uint8_t pattern_value[192][256]={0};
    uint16_t colours[192][256]={0};
    int x0=S.clip[1][0],x1=S.clip[1][1],y0=S.clip[1][2],y1=S.clip[1][3];
    for(int i=0;i<128;i++){
        uint8_t *attr=S.attr[i];
        if(!(attr[3]&128))continue;
        int slot=((attr[3]&63)<<1)|((attr[4]>>6)&1),vis=0;
        for(int y=0;y<16;y++)for(int x=0;x<16;x++){
            int yy=attr[1]-32+y,xx=attr[0]+256*(attr[2]&1)-32+x;
            if(yy<y0||yy>y1||xx<x0||xx>x1||yy<0||yy>=192||xx<0||xx>=256)continue;
            int byte=S.pattern[128*slot+y*8+x/2],v=(x&1)?byte&15:byte>>4;
            if(v && (S.nr[0x15]&1)){
                vis++;pattern_value[yy][xx]=v;
                colours[yy][xx]=S.pal[(S.nr[0x43]&8)?6:2][(attr[2]&240)+v];
            }
        }
        if(!vis)blank_slots++;
    }
    for(int y=0;y<192;y++)for(int x=0;x<256;x++){
        int a=((y&192)<<5)+((y&7)<<8)+((y&56)<<2)+x/8;
        int cell=slots[2][6144+(y>>3)*32+x/8];
        uint32_t o=owner[8*a+(x&7)];
        int v=o%4;
        if(!cell)v=0;
        if(!panel && (x<16||x>223||y<64||y>=144))v=0;
        if(panel && (x<16||x>223||y<64||y>=160))v=0;
        int got=pattern_value[y][x];
        if(v||got)hw_samples++;
        if(v!=got){
            hw_wrong++;
            if(!v)stale++;
            if(examples++<6)fprintf(stderr,"pixel frame %d kind %d at %d,%d native %d attr %02x got %d\n",frame,run_kind,x,y,v,cell,got);
        }else if(v){
            int reference=panel?cell:palette_by_owner[o/4];
            int ci=ulaStandardIndex(reference,v==2,0);
            if(colours[y][x]!=S.pal[0][ci]){
                if(rgb_wrong++<4)fprintf(stderr,"colour frame %d kind %d at %d,%d cell %02x ref %02x rgb %03x/%03x\n",frame,run_kind,x,y,cell,reference,colours[y][x],S.pal[0][ci]);
            }
        }
    }
    if(!panel){
        uint8_t *shadow=ram+14*PAGE;
        if(memcmp(shadow+2048,slots[2]+2048,2048)||memcmp(shadow+6400,slots[2]+6400,320))shadow_wrong++;
        for(int i=0;i<8;i++)if(memcmp(shadow+4096+256*i,slots[2]+4096+256*i,64))shadow_wrong++;
    }
}
void paired_event(int action,Z80 *state,uint8_t **slots,int end,int kind,int t, uint32_t *owners,uint8_t *inks,int frame){
    if (action==0) {
        matched=nread=read_error=0; collecting=1;
        paired_start(state,slots,end,kind,t);
        collecting=0;
    } else {
        if (matched!=nread || read_error) bad_reads++;
        total_reads+=matched;
        paired_end(state,slots,owners,inks,frame);
    }
}
void ct_results(unsigned long long *out) {
    unsigned long long values[]={pairs,gameregs,play_boundary,panel_boundary,hw_samples,
       bad_regs,bad_memory,hw_wrong,stale,rgb_wrong,blank_slots,shadow_wrong,total_reads,bad_reads};
    memcpy(out,values,sizeof values);
}
void original_read(int pc,int address,int v) {
    unsigned key=((unsigned)pc<<16)|address;
    if (matched>=nread || read_address[matched]!=key || read_data[matched]!=v) {
        if(!read_error && bad_reads<4)
            fprintf(stderr,"read %d/%d native %04x:%04x=%02x Next %08x=%02x\n",
                matched,nread,pc,address,v,matched<nread?read_address[matched]:0,matched<nread?read_data[matched]:0);
        read_error=1;
    }
    matched++;
}
