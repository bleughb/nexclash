; Majikazo (48K) - every moving figure of the draw phase as a 16 x 16 hardware sprite instead of an OR / AND-mask blit
; on the ULA. Facts: games/majikazo.md; sites: docs/sites/majikazo.json.
;
; One pass of the main loop draws, in this order: the object (ADF3), the player (AA21), the figure queue flush (AF1F),
; the BA7D figures; every plot goes through the wrapper (SITE_LOCAL_FIGURE_WRAPPER) or the queue flush or the partial
; player plotter. The hooks note each figure (x, y, pattern, ink) in a list instead of drawing it, and the commit hook
; at the end of the draw phase writes sprite i = entry i. Plots made outside the draw phase (spawn marker, round
; transition), images the build does not know, positions outside 0-240 x 0-176 and a 17th figure run the game's own
; code unchanged.
; The hooks, the state and the image table live in a RAM page mapped over the slot 1 (0x2000-0x3FFF) the game never reads.
; Interrupts are off during a pass; the interrupt hook hides the sprites in the waits (menus, windows, pause).

        DEVICE ZXSPECTRUMNEXT

NSPR    EQU 16                  ; not-address: sprites (list entries) used
V_INPASS EQU 0x2000             ; not-address: hook RAM in the slot 1 page: 1 inside the draw phase
V_N     EQU 0x2001              ; not-address: entries in the list
V_PREV  EQU 0x2002              ; not-address: sprites shown by the last commit
V_A     EQU 0x2003              ; not-address: ink of the figure being noted
V_RB    EQU 0x2004              ; not-address: V_N at the start of a flush
V_ROWS  EQU 0x2005              ; not-address: row count of a partial plot
V_CNT   EQU 0x2006              ; not-address: records left in a flush
LIST    EQU 0x2010              ; not-address: NSPR entries of 4 bytes: x, y, pattern, ink
PTAB2   EQU 0x2F00              ; not-address: partial images: (image lo, hi, first pattern, 0) ..., hi = 0 ends
PTAB    EQU 0x3000              ; not-address: one byte per 4 image bytes from SITE_GFX_TABLE: pattern + 1, 0 = unknown
PTAB_HI EQU 0x31                ; not-address: the table covers (image - SITE_GFX_TABLE) < 0x3100

        ORG 0x2100

; ---- SITE_LOCAL_DRAW_BEGIN: CALL tile restore -> CALL h_begin ------------------------------------------------
h_begin:
        push af
        ld a,1
        ld (V_INPASS),a
        xor a
        ld (V_N),a
        pop af
        jp SITE_LOCAL_TILE_RESTORE

; ---- SITE_LOCAL_FIGURE_WRAPPER: JP h_wrap (A ink, HL image, B x, C y) ---------------------------------------
h_wrap:
        ld (V_A),a
        ld a,(V_INPASS)
        or a
        jr z,w_orig
        ex (sp),hl              ; the draw phase's own call: the return address is in the main loop
        ld a,h
        ex (sp),hl
        cp SITE_MAIN_LOOP >> 8
        jr nz,w_orig
        call note
        ret nc                  ; noted: no plot, no ink paint
w_orig: ld a,(V_A)              ; the original ten bytes: PUSH AF / PUSH BC / CALL plotter / POP BC / POP AF / JP paint
        push af
        push bc
        push hl
        ld hl,SITE_LOCAL_FIGURE_WRAPPER + 5
        ex (sp),hl
        jp SITE_PLOTTER_ENTRY

; ---- SITE_LOCAL_PARTIAL_CALL: CALL partial plotter -> CALL h_part (A rows, HL image, B x, C y; ink 7) -------------
h_part:
        ld (V_ROWS),a
        ld a,(V_INPASS)
        or a
        jr z,p_orig
        ld a,b
        and 7                   ; the player is partial only on a cell column
        jr nz,p_orig
        ld a,b                  ; the same bounds as note: the shrinking variants skip it
        cp 241
        jr nc,p_orig
        ld a,c
        cp 177
        jr nc,p_orig
        ld a,7
        ld (V_A),a
        ld a,(V_ROWS)
        cp 16
        jr nz,p_part
        call note
        jr p_done
p_part: ld e,a
        and 0xF1                ; even, 2..14
        jr nz,p_orig
        ld a,e
        or a
        jr z,p_orig
        ld de,PTAB2
p_f:    inc de
        ld a,(de)
        dec de
        or a
        jr z,p_orig             ; image not in the partial table
        ld a,(de)
        cp l
        jr nz,p_n
        inc de
        ld a,(de)
        dec de
        cp h
        jr z,p_hit
p_n:    inc de
        inc de
        inc de
        inc de
        jr p_f
p_hit:  inc de
        inc de
        ld a,(de)               ; first pattern: 14 rows
        ld e,a
        ld a,14
        ld hl,V_ROWS
neg_rows:
        sub (hl)
        srl a
        add a,e
        ld e,a
        call append
p_done: jr c,p_orig
        inc sp                  ; noted: drop the return into the plotter's caller line and return as its paint would
        inc sp
        ret
p_orig: ld a,(V_ROWS)
        jp SITE_LOCAL_PARTIAL_PLOT

; ---- SITE_LOCAL_FLUSH_ENTRY: JP h_flush ---------------------------------------------------------------------------
h_flush:
        ld a,(SITE_LOCAL_QUEUE_COUNT)
        or a
        ret z
        ld b,a
        ld a,(V_INPASS)
        or a
        jr z,f_orig
        ld a,b
        ld (V_CNT),a
        ld a,(V_N)
        ld (V_RB),a
        ld hl,SITE_LOCAL_QUEUE_RECORDS
f_loop: push hl
        inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)               ; ink
        ld (V_A),a
        inc hl
        inc hl
        ld c,(hl)               ; y
        inc hl
        ld b,(hl)               ; x
        ex de,hl
        call note
        jr c,f_fail
        pop hl
        ld de,10                ; not-address: bytes of a queue record
        add hl,de
        ld a,(V_CNT)
        dec a
        ld (V_CNT),a
        jr nz,f_loop
        ret
f_fail: pop hl
        ld a,(V_RB)
        ld (V_N),a              ; none of this flush's figures stay noted: the game draws them all
f_orig: ld a,(SITE_LOCAL_QUEUE_COUNT)
        or a
        jp SITE_LOCAL_FLUSH_LOOP

; ---- SITE_LOCAL_DRAW_COMMIT: CALL queue reset -> CALL h_commit (which tail-jumps to the queue reset) ---------------------------------------------------------
h_commit:
        push af
        push bc
        push de
        push hl
        xor a
        ld (V_INPASS),a
        ld a,(V_N)
        ld b,a
        ld c,0                  ; sprite number
        ld hl,LIST
c_loop: ld a,b
        or a
        jr z,c_hide
        ld a,c
        nextreg 0x34,a
        ld a,(hl)
        inc hl
neg_x:
        add a,32                ; not-address: sprite x = screen x + 32
        nextreg 0x35,a
        ld a,0
        rla
        ld d,a                  ; x bit 8
        ld a,(hl)
        inc hl
        add a,32                ; not-address: sprite y = screen y + 32
        nextreg 0x36,a
        ld a,(hl)
        inc hl
        ld e,a                  ; pattern
        ld a,(hl)
        inc hl
neg_ink:
        and 7
        swapnib                 ; palette offset = ink
        or d
        nextreg 0x37,a
        ld a,e
        srl a
        or 0xC0                 ; visible, with attribute 4
        nextreg 0x38,a
        ld a,e
        and 1
        rrca
neg_n6:
        rrca                    ; pattern bit 0 -> bit 6 (the 128-byte half)
        or 0x80                 ; 4-bit pattern
        nextreg 0x39,a
        inc c
        dec b
        jr c_loop
c_hide: ld a,(V_N)              ; the sprites of the last pass beyond this one's
        ld e,a
        ld a,(V_PREV)
        ld b,a
        ld a,e
        ld (V_PREV),a
        ld a,b
        sub e
        jr z,c_out
        jr c,c_out
        ld b,a
c_h1:   ld a,c
        nextreg 0x34,a
        nextreg 0x38,0
        inc c
        djnz c_h1
c_out:  pop hl
        pop de
        pop bc
        pop af
        jp SITE_LOCAL_QUEUE_RESET

; ---- irq.handler: PUSH AF / PUSH HL / LD HL,tick -> JP h_isr, resume at the INC (HL) --------------------------------
h_isr:
        push af
        push hl
        push af
        ld a,(V_PREV)
        or a
        jr z,i_out
        push bc
        ld b,a
        xor a
        ld (V_PREV),a
        ld c,a
i_h1:   ld a,c
        nextreg 0x34,a
        nextreg 0x38,0
        inc c
        djnz i_h1
        pop bc
i_out:  pop af
        ld hl,SITE_LOCAL_IRQ_TICK
        jp SITE_LOCAL_IRQ_BODY

; ---- note: HL image, B x, C y, (V_A) ink -> carry set: refused (nothing changed); HL BC kept ---------------------
note:   ld a,b
        cp 241                  ; not-address: x above 240 would leave the 256 pixel screen
        jr nc,n_no
        ld a,c
        cp 177                  ; not-address: y above 176
        jr nc,n_no
        ld a,l
        and 3
        jr nz,n_no
        push hl
        ld de,0 - SITE_GFX_TABLE
        add hl,de
        jr nc,n_no2
        ld a,h
        cp PTAB_HI
        jr nc,n_no2
        srl h
        rr l
        srl h
        rr l
        ld de,PTAB
        add hl,de
        ld a,(hl)
        pop hl
        or a
        jr z,n_no
        dec a
        ld e,a
; append: E pattern, B x, C y, (V_A) ink -> carry set when the list is full
append: ld a,(V_N)
        cp NSPR
        jr nc,n_no
        push hl
        add a,a
        add a,a
        add a,LIST & 0xFF
        ld l,a
        ld h,LIST >> 8
        ld (hl),b
        inc hl
        ld (hl),c
        inc hl
        ld (hl),e
        inc hl
        ld a,(V_A)
        ld (hl),a
        ld hl,V_N
        inc (hl)
        pop hl
        or a
        ret
n_no2:  pop hl
n_no:   scf
        ret

        ALIGN 16
rom_end:

; ---- start-up, called once by the stub (the loader stub's own bank, outside game memory) ------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment off
        ld hl,colours           ; offset n, index 1 = the colour of ink n
        ld d,0
.c:     ld a,d
        add a,a
        add a,a
        add a,a
        add a,a
        inc a
        nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        inc d
        ld a,d
        cp 16
        jr nz,.c
        nextreg 0x4B,0
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld bc,0x303B            ; not-address: the sprite slot port: pattern 0
        xor a
        out (c),a
        ld hl,0xE000            ; not-address: the loader stub bank's upper page: the first patterns
        ld a,(pat_n)
        call upl
        ld hl,pat_data          ; the rest follows the setup block
        ld a,(pat_n2)
        call upl
        nextreg 0x15,0x01
        ret
upl:    or a
        ret z
        ld e,a
upl1:   ld bc,0x805B            ; not-address: 128 bytes to the sprite pattern port 0x5B
        otir
        dec e
        jr nz,upl1
        ret
colours:
        db 0x00,0x02,0xE0,0xE3,0xF0,0x1F,0xFC,0xFF
        db 0x00,0x02,0xE0,0xE3,0xF0,0x1F,0xFC,0xFF
pat_n:  db 0
pat_n2: db 0
pat_data:
setup_end:

        SAVEBIN "mj_rom.bin",0x2100,rom_end-0x2100
        SAVEBIN "mj_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin
