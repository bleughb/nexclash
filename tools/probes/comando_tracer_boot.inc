/* Shared Next startup and original game edit table. */
static uint8_t patches[65536], values[65536];
void add_edit(int addr,int v){patches[addr]=1;values[addr]=v;}
int ct_pair_boot(const uint8_t *nex,size_t len){
    if(nx_load(nex,len))return 0;
    for(int i=0;i<300000 && z.pc!=0xfdfd;i++)instructionRuns(stepDiv=speedDiv());
    frameShape();return z.pc==0xfdfd;
}
