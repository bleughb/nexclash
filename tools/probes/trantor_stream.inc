/* Inserted before the Next core's instruction scheduler by trantor_stream.py.
 * The classic core generated these IRQ, input and display records on the
 * original CPU. Run the NEX continuously from the packed recording state. */
static const unsigned *interrupts, *ports, *refreshes, *edits, *aliases;
static const unsigned char *pictures;
static unsigned nirq, nport, nrefresh, nedit, nstrip, n, port, refresh, strips;
static unsigned visits[65536], mismatches, first_strip, first_offset, installed;
static int active, status, game_pc;
static unsigned byte_at(unsigned a) { return rp[(a & 65535) >> 13][a & 8191]; }
static int original_pc(void) {
    if (aliases[z.pc]) return (int)aliases[z.pc];
    if ((z.pc >= 0x386e && z.pc < 0x3d00) ||
        (z.pc >= 0x4000 && z.pc < 0x6000 && S.mmu[2] != 10) ||
        (z.pc >= 0x8000 && z.pc < 0xa000 && S.mmu[4] != 4) ||
        (z.pc >= 0xfe15 && z.pc < 0xfe47)) return -1;
    return z.pc;
}
static unsigned char recorded_port(unsigned p, unsigned char physical) {
    if (!active || status || game_pc < 0) return physical;
    if (port == nport) { status = -1; return physical; }
    const unsigned *entry = ports + 3*port;
    if (entry[0] != (unsigned)game_pc || entry[1] != p) {
        fprintf(stderr,"Trantor input %u: PC %04x port %04x, original %04x/%04x\n",port,game_pc,p,entry[0],entry[1]);
        status = -1; return physical;
    }
    ++port;
    return (unsigned char)entry[2];
}
static void recorded_interrupt(void) {
    if (!active) { nxInterrupt(); return; }
    if (status || n == nirq) return;
    const unsigned *e = interrupts + 3*n;
    if (original_pc() != (int)e[0] || !!z.halted != !!e[2] || visits[e[0]] < e[1]) return;
    if (visits[e[0]] != e[1] || !z.iff1) { status = -2; return; }
    if (z.eiDelay == 1) z.eiDelay = 0;
    stepDiv = speedDiv(); zT = stepT0 = 0;
    z80_int(); S.m28 += (long long)zT*stepDiv; zT = 0; ctcSync();
    if (++n == nirq)
        status = (port == nport && refresh == nrefresh && strips == nstrip && installed) ? 1 : -3;
}
static void recorded_step(void) {
    if (!active || status) return;
    int pc = original_pc();
    game_pc = pc;
    if (pc < 0) return;
    visits[pc]++;
    if (!installed && pc == 0x6af0 && byte_at(pc) == 0x31) {
        for (unsigned i = 0; i < nedit; ++i) {
            const unsigned *e = edits + 3*i;
            if (byte_at(e[0]) != e[1]) { status = -4; return; }
            wp[e[0]>>13][e[0]&8191] = (unsigned char)e[2];
        }
        installed = 1;
    }
    if (byte_at(z.pc) == 0xed && byte_at(z.pc+1) == 0x5f) {
        if (refresh == nrefresh || refreshes[2*refresh] != z.pc) { status = -5; return; }
        z.r = z.r7 = refreshes[2*refresh+1];
        ++refresh;
    }
    if (installed && pc == 0xe485) {
        if (strips == nstrip) { status = -6; return; }
        unsigned de = (z.d << 8) + z.e;
        for (unsigned i = 0; i < 21; ++i) {
            if (byte_at(de-21+i) != pictures[21*strips+i]) {
                if (!mismatches) { first_strip = strips; first_offset = i; }
                ++mismatches;
            }
        }
        ++strips;
    }
}
void tr_follow(const unsigned *irq, unsigned ni, const unsigned *p, unsigned np,
               const unsigned *r, unsigned nr, const unsigned *patch, unsigned ne,
               const unsigned *alias, const unsigned char *expected, unsigned ns) {
    interrupts=irq; nirq=ni; ports=p; nport=np; refreshes=r; nrefresh=nr;
    edits=patch; nedit=ne; aliases=alias; pictures=expected; nstrip=ns;
    active=1;
}
int tr_result(unsigned *out) {
    out[0]=n; out[1]=port; out[2]=strips; out[3]=mismatches;
    out[4]=first_strip; out[5]=first_offset; return status;
}
