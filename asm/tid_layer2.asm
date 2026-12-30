; Fantasy World, Magicland, Prince of the Yolkfolk: Treasure Island Dizzy's colours on a Layer 2 surface over the
; ULA (nexclash/tid_layer2.py). The game's own drawing runs unchanged: every ULA write stays (the pixel test reads
; the screen). Each hook repeats one drawing step on Layer 2 from an expanded colour source (8 bytes per graphics
; byte, one Layer 2 index per pixel; 0 = see-through, so the ULA shows), then runs the displaced instructions.
; Assembled once per game: the profile's sections pass the game's addresses as defines.
;
; Sites: ROW (the renderer's whole-byte row: DEC HL / LD A,(COUNT)), HALVES (its half-byte row: LD A,(COUNT)),
; WIPE and BOX (the room wipe's and the box clear's row: LD L,(IX+0)), and RENDER (the renderer's entry, run at
; 28 MHz: the hooks make its rows dearer). Each colour hook runs with interrupts off at 28 MHz. A ULA interrupt that arrives meanwhile is latched in NextREG 0xC8 and serviced at the exit, through the
; game's own IM 2 vector, as if it had arrived just after the displaced instructions. The game ISR's hide call
; goes through isr_wrap, which clears that latch, so a latch already set when a hook starts is stale (an interrupt
; the game itself lost in a long DI window): the entry clears it while interrupts are still on.
        DEVICE ZXSPECTRUMNEXT

L2PAGE  EQU 32                  ; Layer 2 at bank 16: pages 32-37 (NextREG 0x12 = 16)
SLOT_L2 EQU 0x55                ; Layer 2 page for one screen line: slot 5 (0xA000)
SLOT_S0 EQU 0x56                ; two colour source pages: slots 6, 7 (0xC000-0xFFFF)
SLOT_S1 EQU 0x57

; ---------------------------------------------------------------------------------------------
; Entry and exit stubs in the alt ROM image (slot 1); the game never runs or reads that ROM.
; ---------------------------------------------------------------------------------------------
        ORG STUBORG
stub_start:
        MACRO m_entry kind
        push af
        push bc
        push de
        ld bc,0x243B
        ld a,7
        out (c),a
        inc b
        in a,(c)
        nextreg 0x07,3          ; 28 MHz from here: the caller's speed in E
        and 3
        ld e,a
        ld a,i                  ; P/V = IFF2; read twice (an interrupt taken at the end of LD A,I reads PO)
        jp pe,.on
        ld a,i
        jp pe,.on
        di
        ld d,kind*2
        jp enter
.on:    dec b
        ld a,0xC8
        out (c),a
        inc b
        in a,(c)
        and 1
        jr z,.clean
        nextreg 0xC8,1          ; stale: that interrupt was lost or already serviced
.clean: di
        ld d,kind*2+1
        jp enter
        ENDM
e_row:    m_entry 0
e_halves: m_entry 1
e_wipe:   m_entry 2
e_box:    m_entry 3
enter:  nextreg 0x50,CODEPAGE
        jp main

; The renderer at 28 MHz: entered by JP from its first instruction (LD A,(RFLAG)), it returns through scope_exit,
; which puts the caller's speed back. The speed waits on the stack between the two (no RAM is mapped meanwhile).
scope:  push hl
        push af
        push bc
        ld bc,0x243B
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        nextreg 0x07,3
        pop bc
        ld h,a
        pop af
        ex (sp),hl              ; the caller's speed under the caller's return address, HL back
        push hl
        ld hl,scope_exit
        ex (sp),hl
        ld a,(RFLAG)
        jp RENDER+3
scope_exit:
        ex (sp),hl
        push af
        ld a,h
        nextreg 0x07,a
        pop af
        pop hl
        ret

; Exits. Variant 0: interrupts were off. Variant 1: they were on: the interrupt latch is read only now, at the
; caller's speed with every game register but AF, BC, DE back; nothing latched -> EI, and an interrupt that starts after
; the read is still asserted when the instruction after EI ends (the read is 28 T before it); latched -> the game ISR
; is entered as if the interrupt came after the displaced instructions (variant 2).
        MACRO m_exithead
        ld a,(v_speed)
        nextreg 0x50,0xFF
        nextreg 0x07,a
        ENDM
        MACRO m_pending pend
        ld bc,0x243B
        ld a,0xC8
        out (c),a
        inc b
        in a,(c)
        and 1
        jr nz,pend
        ei
        ENDM
        MACRO m_pops
        pop de
        pop bc
        pop af
        ENDM
        MACRO m_service cont
        push hl                 ; the game ISR as if the interrupt came now: cont on the stack, IFF off
        ld hl,cont
        ex (sp),hl
        push hl
        push af
        ld a,i                  ; IFF once: I as the vector page, P/V never used; this macro runs with interrupts off
        ld h,a
        ld l,0xFF
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        pop af
        ex (sp),hl
        ret
        ENDM
        MACRO m_rowdisp
        dec hl
        ld a,(COUNT)
        ENDM
        MACRO m_halvesdisp
        ld a,(COUNT)
        ENDM
        MACRO m_ptrdisp
        ld l,(ix+0)
        ENDM
        MACRO m_exits name,disp,cont
name_0: m_exithead
        m_pops
        disp
        jp cont
name_1: m_exithead
        m_pending name_2
        m_pops
        disp
        jp cont
name_2: m_pops
        disp
        m_service cont
        ENDM
        m_exits x_row,m_rowdisp,ROW+4
        m_exits x_halves,m_halvesdisp,HALVES+3
        m_exits x_wipe,m_ptrdisp,WIPE+3
        m_exits x_box,m_ptrdisp,BOX+3

; The game ISR's hide call: clear the interrupt latch (this interrupt is being serviced), then Dean's hook.
isr_wrap:
        nextreg 0xC8,1
        jp T_ISR
stub_end:
        SAVEBIN "tidl2_stubs.bin",stub_start,stub_end-stub_start

; ---------------------------------------------------------------------------------------------
; Main code, variables and stack: RAM page CODEPAGE, mapped at slot 0 while a hook runs (interrupts off).
; ---------------------------------------------------------------------------------------------
        ORG 0x0000
main_start:
main:   ld a,e
        ld (v_speed),a          ; the caller's programmed speed
        ld a,d
        ld (v_code),a
        ld (v_gsp),sp           ; its AF, BC, DE are on its own stack
        ld sp,stack_top
        push hl
        ld hl,(v_gsp)
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = the game's DE
        pop hl
        push hl
        ld bc,0x243B
        ld a,SLOT_L2
        out (c),a
        inc b
        in a,(c)
        ld (v_m5),a
        dec b
        ld a,SLOT_S0
        out (c),a
        inc b
        in a,(c)
        ld (v_m6),a
        dec b
        ld a,SLOT_S1
        out (c),a
        inc b
        in a,(c)
        ld (v_m7),a
        ld a,(v_code)
        srl a
        jr z,k_row
        dec a
        jr z,k_halves
        dec a
        jp z,k_wipe
        jp k_box

; Whole-byte row: COUNT bytes from DE to HL; mirrored (MIRFLAG = JP) reads DE downwards, bits reversed.
k_row:  ld (v_src),de
        ld (v_dst),hl
        ld a,(COUNT)
        add a,a
        add a,a
        add a,a
        ld (v_npix),a
        xor a
        ld (v_doff),a
        ld (v_soff),a
        ld a,(MIRFLAG)
        cp 0xC3
        ld a,0
        jr nz,.m
        inc a
.m:     ld (v_mir),a
        ld a,(XOROP)
        cp 0xAE
        ld a,0
        jr nz,.x
        inc a
.x:     ld (v_xor),a
        jp draw

; Half-byte row: COUNT nibbles; HALF = 0 starts at the destination's right half and the source's left, 1 the other
; way round; NIBPTR names the routine (XOR / replace, forward / mirrored).
k_halves:
        ld (v_src),de
        ld (v_dst),hl
        ld a,(COUNT)
        add a,a
        add a,a
        ld (v_npix),a
        ld a,(HALF)
        or a
        jr z,.f0
        xor a
        ld (v_doff),a
        ld a,4
        ld (v_soff),a
        jr .rt
.f0:    ld a,4
        ld (v_doff),a
        xor a
        ld (v_soff),a
.rt:    ld hl,(NIBPTR)
        ld bc,0x0001            ; B = mirrored, C = XOR
        ld de,NIB_XF
        or a
        sbc hl,de
        jr z,.set
        add hl,de
        ld c,0
        ld de,NIB_RF
        or a
        sbc hl,de
        jr z,.set
        add hl,de
        ld bc,0x0101
        ld de,NIB_XM
        or a
        sbc hl,de
        jr z,.set
        ld bc,0x0100            ; NIB_RM
.set:   ld a,b
        ld (v_mir),a
        ld a,c
        ld (v_xor),a
        jp draw

; Room wipe row: HL = (IX) + DE (the game's DE, 1), WIPE_N bytes.
k_wipe: ld l,(ix+0)
        ld h,(ix+1)
        add hl,de
        ld (v_dst),hl
        ld a,(WIPE+12)
        jr clear

; Box clear row: HL = (IX) + the word at BOX+7 (x), BOX+11 bytes (D = 0: zeros).
k_box:  ld l,(ix+0)
        ld h,(ix+1)
        ld de,(BOX+7)
        add hl,de
        ld (v_dst),hl
        ld a,(BOX+11)

; Clear A bytes of screen from v_dst on Layer 2 (see-through), byte by byte as the ULA addresses run.
clear:  ld (v_n),a
.byte:  ld hl,(v_dst)
        call l2ptr
        ld a,(v_n)
        ld b,a
        ld a,32
        sub c
        cp b                    ; bytes left on this screen line
        jr c,.part
        ld a,b
.part:  ld (v_run),a
        add a,a
        add a,a
        add a,a                 ; pixels (a run of 32 bytes: 0 = 256)
        ld b,a
        xor a
.fill:  ld (de),a
        inc de
        djnz .fill
        ld a,(v_run)
        ld c,a
        ld b,0
        ld hl,(v_dst)
        add hl,bc
        ld (v_dst),hl
        ld a,(v_n)
        sub c
        ld (v_n),a
        jr nz,.byte
        jp done

; HL = screen byte address -> slot 5 mapped to its Layer 2 page, DE = its first pixel there, C = its column.
l2ptr:  ld a,h
        and 0x18
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,l
        and 0xE0
        rrca
        rrca
        or b
        ld b,a
        ld a,h
        and 7
        or b                    ; A = y
        ld b,a
        rlca
        rlca
        rlca
        and 7
        add a,L2PAGE
        nextreg SLOT_L2,a
        ld a,b
        and 31
        or 0xA0
        ld d,a
        ld a,l
        and 31
        ld c,a
        add a,a
        add a,a
        add a,a
        ld e,a
        ret

; One drawing step on Layer 2: v_npix pixels from v_dst (+ v_doff) taken from the source at v_src (+ v_soff),
; forward, or mirrored (the source read downwards); XOR or replace. A source outside the colour window has
; colour 0: replace writes see-through, XOR changes nothing.
draw:   ld hl,(v_dst)
        call l2ptr
        ld a,(v_doff)
        add a,e
        ld e,a
        ld (v_dptr),de
        ld hl,(v_src)
        ld bc,BASE
        or a
        sbc hl,bc
        jp c,zero_src
        ld bc,SPAN
        or a
        sbc hl,bc
        add hl,bc
        jp nc,zero_src
        ld a,(v_xor)            ; XOR with a source of no colour changes nothing: skip it (granules of 32 bytes)
        or a
        jr z,.colour
        push hl
        call quiet
        pop hl
        jp z,done
.colour:
        ld a,h                  ; HL = offset in the window: page = HL >> 10, in-page = (HL & 1023) * 8
        rrca
        rrca
        and 0x3F
        ld b,a
        ld a,h
        and 3
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(v_mir)
        or a
        jr nz,.mir
        ld a,b
        add a,SRCPAGE
        nextreg SLOT_S0,a
        inc a
        nextreg SLOT_S1,a
        ld a,(v_soff)
        ld c,a
        ld b,0
        add hl,bc
        ld bc,0xC000
        add hl,bc
        jr .go
.mir:   ld a,b
        add a,SRCPAGE-1
        nextreg SLOT_S0,a
        inc a
        nextreg SLOT_S1,a
        ld a,(v_soff)
        neg
        add a,7
        ld c,a
        ld b,0
        add hl,bc
        ld bc,0xE000
        add hl,bc
.go:    ld de,(v_dptr)
        ld a,(v_npix)
        ld b,a
        ld a,(v_xor)
        or a
        jr nz,.xor
        ld a,(v_mir)
        or a
        jr nz,.rm
        ld c,b
        ld b,0
        ldir
        jp done
.rm:    ld a,(hl)
        ld (de),a
        dec hl
        inc de
        djnz .rm
        jp done
.xor:   ld a,(v_mir)
        or a
        jr nz,.xm
.xf:    ld a,(de)
        xor (hl)
        ld (de),a
        inc hl
        inc de
        djnz .xf
        jp done
.xm:    ld a,(de)
        xor (hl)
        ld (de),a
        dec hl
        inc de
        djnz .xm
        jp done
; Z when the source bytes this step reads (HL = the first's offset in the window) hold no colour: their granules'
; flags (gran: 1 = some colour in those 32 bytes) are 0. The step reads at most 11 bytes: two granules.
quiet:  ld a,(v_soff)
        ld c,a
        ld a,(v_npix)
        dec a
        add a,c
        rrca
        rrca
        rrca
        and 0x1F                ; bytes past the first
        ld c,a
        ld b,0
        ld a,(v_mir)
        or a
        jr z,.lo
        sbc hl,bc               ; mirrored: the span ends at the first (carry clear: OR A above)
        jr nc,.lo
        ld hl,0
.lo:    push hl
        add hl,bc               ; the last byte (or past it: a granule more is only cautious)
        call .flag
        pop hl
        ret nz
.flag:  ld a,l                  ; granule = HL >> 5
        srl h
        rra
        srl h
        rra
        srl h
        rra
        srl h
        rra
        srl h
        rra
        ld l,a
        ld de,gran
        add hl,de
        ld a,(hl)
        or a
        ret

zero_src:
        ld a,(v_xor)
        or a
        jr nz,done
        ld de,(v_dptr)
        ld a,(v_npix)
        ld b,a
        xor a
.z:     ld (de),a
        inc de
        djnz .z

; Mappings back, the interrupt latch read when interrupts were on, the game's registers, out through the exit stub.
done:   ld a,(v_m5)
        nextreg SLOT_L2,a
        ld a,(v_m6)
        nextreg SLOT_S0,a
        ld a,(v_m7)
        nextreg SLOT_S1,a
        ld a,(v_code)           ; kind * 2 + interrupts on: its exit
        add a,a
        ld l,a
        ld h,0
        ld bc,exits
        add hl,bc
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (.jp+1),hl
        pop hl
        ld sp,(v_gsp)
.jp:    jp 0
exits:  dw x_row_0,x_row_1,x_halves_0,x_halves_1
        dw x_wipe_0,x_wipe_1,x_box_0,x_box_1
main_end:
        ASSERT main_end < 0x1C00

        ORG 0x1C00
gran:   ds 0x200                ; per 32 source bytes: 1 when any of them has colour (the builder fills it)
        ORG 0x1E00
v_code:  db 0                   ; kind * 2 + interrupts on
v_speed: db 0
v_m5:    db 0
v_m6:    db 0
v_m7:    db 0
v_gsp:   dw 0
v_src:   dw 0
v_dst:   dw 0
v_dptr:  dw 0
v_npix:  db 0
v_doff:  db 0
v_soff:  db 0
v_mir:   db 0
v_xor:   db 0
v_n:     db 0
v_run:   db 0
stack_top EQU 0x2000
        SAVEBIN "tidl2_main.bin",main_start,main_end-main_start
