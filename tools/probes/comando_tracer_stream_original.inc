void ct_connect(unsigned char *rom,void (*seed)(Z80*,uint8_t**),void *port,void *irq,void *pic,void *rd){
    /* Both runs use the ROM of the retail input. The separate checkpoint
       oracle retains the recording machine's original ROM. */
    slotR[0]=rom;slotR[1]=rom+8192;
    seed(&z,slotR);feed=port;follow=irq;picture=pic;reader=rd;
}
void ct_frame(int v){frame=v;}
int ct_status(int last){
    if(last && !stopped)stopped=follow(z.pc,visits_ct[z.pc],!!z.halted,0,frame);
    return stopped;
}
