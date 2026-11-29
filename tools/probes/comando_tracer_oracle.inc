/* Observe native CPU writes before their destination byte is changed. */
typedef void (*Pair)(int, Z80*, uint8_t**, int, int, int, uint32_t*, uint8_t*, int);
static Pair compare_next;
static uint32_t owner[6144][8];
static uint8_t colours[2000000];
static unsigned serial;
static int original_pc, frame_index, stop_pc, puzzle, plot;
void ct_pair_callback(Pair f) { compare_next = f; }
void ct_frame(int frame) { frame_index = frame; }
static void original_store(uint16_t address, uint8_t byte) {
    if (address < 0x4000 || address >= 0x5800) return;
    uint32_t *dest = owner[address-0x4000];
    int masked = plot && original_pc >= 0xb7e5 && original_pc <= 0xb972 && zm_peek(original_pc)==0x77;
    if (!masked && original_pc!=0xcc07) { memset(dest,0,8*sizeof(*dest)); return; }
    int ink = masked ? z.d : z.c;
    int cover = masked ? ((255 ^ z.e) | ink) : ink;
    if (!masked) { if (++serial >= sizeof(colours)) abort(); colours[serial]=7; }
    for (int i=0; i<8; i++) if (cover & (128>>i))
        dest[i] = 4*serial + (ink & (128>>i) ? 2 : 1);
}
static void original_step(void) {
    int pc = original_pc = z.pc;
    if (stop_pc && pc==stop_pc) {
        compare_next(1,&z,slotR,0,0,zT,&owner[0][0],colours,frame_index);
        stop_pc=0;
    }
    if (pc==0xd4c6) puzzle=1;
    if (pc==0xac34) puzzle=0;
    int kind=0, end=0;
    if (!stop_pc) {
        switch (pc) {
        case 0xac34: kind=1; end=0xac49; break;
        case 0xd4cb: kind=2; end=0xd4ce; break;
        case 0xb855: if (puzzle) {kind=3; end=0xb858;} break;
        case 0xd4ff: kind=4; end=zm_peek(z.sp)+256*zm_peek(z.sp+1); break;
        case 0xd78e: kind=5; end=0xd791; break;
        case 0xd7a4: kind=6; end=0xd7a7; break;
        case 0xd4ad: kind=7; end=0xd4b0; break;
        case 0xac92: kind=8; end=0xc5f9; break;
        case 0xb0b1: if (!(z.f & 0x80)) { kind=9; end=0xda96; } break;
        }
        if (kind) {
            stop_pc=end;
            compare_next(0,&z,slotR,end,kind,zT,NULL,NULL,frame_index);
        }
    }
    switch (pc) {
    case 0xb7d9: case 0xb85f: case 0xb8c9: case 0xb906: case 0xb954: {
        plot=1;
        int addr=(((unsigned)z.d<<8)|z.e)-0x4000;
        int x=addr&31, y=((addr>>5)&192)+((addr>>8)&7)+((addr>>2)&56);
        if (++serial >= sizeof(colours)) abort();
        if (x<2) x=2;
        if (x>27) x=27;
        if (y>143) y=143;
        colours[serial]=zm_peek(0x5800+32*(y/8)+x)&0x47;
        break;
    }
    case 0xb827: case 0xb8a1: case 0xb8f3: case 0xb93c: case 0xb98a: plot=0; break;
    }
}
