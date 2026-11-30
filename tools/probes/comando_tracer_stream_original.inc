void ct_connect(unsigned char *rom,void (*seed)(Z80*,uint8_t**),void *port,void *irq,void *pic,void *rd,void *show){
    /* Both runs use the ROM of the retail input. The separate checkpoint
       oracle retains the recording machine's original ROM. */
    slotR[0]=rom;slotR[1]=rom+8192;
    seed(&z,slotR);feed=port;follow=irq;picture=pic;reader=rd;shown=show;
}
/* A store into the playfield window (x 16-223, y 64-143: pixels or attributes) outside the
   gameplay draw ($AC24 to $AC49) leaves a picture the Next must show as it is. */
static void window_store(uint16_t a){
    int row,col=a&31;
    if(in_draw || foreign || a<0x4000 || a>=0x5b00 || col<2 || col>=28)return;
    if(a>=0x5800)row=8*((a-0x5800)>>5);
    else{int off=a-0x4000;row=((off>>5)&0xC0)|((off>>2)&0x38)|((off>>8)&7);}
    if(row>=64 && row<144)foreign=1;
}
void ct_frame(int v){frame=v;}
int ct_status(int last){
    if(last && !stopped)stopped=follow(z.pc,visits_ct[z.pc],!!z.halted,0,frame);
    return stopped;
}
