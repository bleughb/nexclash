; Fist II: the view scrolls one pixel a frame between the game's own steps of 8 (one step in 7 or 8 frames). Included by
; fist_ii_the_legend_continues_hooks.asm.
; At a step the new picture is put back by its 8 pixels (and what was left of the step before) with the ULA scroll register, Layer 2's
; and the sprites' places, and runs to its place in the frames of a step. Interrupts are off nearly always here, so the Copper keeps
; the time: one list holds the sprites and every frame of the glide. A frame: line 183, behind the view: scroll 0 (the panel stands
; still) and the sprites' places for the next frame; line 23, before the view: the scroll. Its last move there is a number in NextReg
; 0x7F: how many frames have been shown. The list on show runs on while the next one is made, and stops only for the upload.
; The player's body, head and shadow have an offset of their own: what the middle of body and head moved on the screen.
; Nothing the game reads changes: the column that leaves is kept in column 0 or 31, which the game neither shows nor reads.
; In: page PG_ENG in slot 0 (sm_step: CR_PG1), 28 MHz.
E_BASE  EQU 34                                  ; the first number of the list on show
E_KB    EQU 35                                  ; frames shown since the last step when it was made
E_FIRED EQU 36                                  ; 1: its sprites were written
E_K     EQU 37                                  ; frames shown since the last step, 0-KMAX
E_NG    EQU 38                                  ; frames the glide takes
E_GR    EQU 39                                  ; the view's way at the step, pixels, signed (+: it is right of its place)
E_GP    EQU 40                                  ; the player's
E_NEWP  EQU 41                                  ; 1: a step, the player's way is not known yet
E_CP    EQU 42                                  ; what was left of the player's
E_OSV   EQU 43                                  ; 1: E_OSUM holds
E_OSUM  EQU 44                                  ; the middles of body + head before the step (word)
E_OW    EQU 46                                  ; this frame's offset: the view's, the player's
E_OP    EQU 47
E_OF    EQU 48                                  ; the one of the figure being made
E_L2B   EQU 49                                  ; Layer 2's scroll at rest
E_NB    EQU 50                                  ; the new list's first number
E_LEN   EQU 51                                  ; its length up to the HALT (word)
E_J     EQU 53                                  ; the frame being made
E_XF    EQU 54                                  ; a sprite's X at rest (word)
E_GRP   EQU 56                                  ; 0xFF: the player
E_SW    EQU 57                                  ; the offsets the sprites have at that point of the list
E_SP    EQU 58
SM_T    EQU 60                                  ; not-address: turns of 26 T the frames after the first cost
KMAX    EQU 12                                  ; not-address: frames counted after a step
NMIN    EQU 8                                   ; not-address: a glide's frames; 9-11 if the last step took so long
CBUF    EQU 0x1000                              ; not-address: state page offset: the list being made, up to 2K
RXL     EQU 0x1800                              ; not-address: the list's sprites: X low, +0x80 high, +0x100 attribute 3, +0x180 whose
BANDT   EQU 23                                  ; the line before the view
BANDB   EQU 183                                 ; its last line
COPH    EQU 0x80 | (40 << 1)                    ; WAIT, behind the picture's right edge

        MACRO SM_SETUP
        nextreg 0x4A,0                          ; black where the ULA is cut
        nextreg 0x1C,4
        nextreg 0x1A,8                          ; the ULA's window as the sprites': columns 1-30
        nextreg 0x1A,247
        nextreg 0x1A,0
        nextreg 0x1A,191
        nextreg 0x26,0
        ENDM

; -> A = frames shown since the last step (E_K), E_FIRED. BC lost
sm_k:   ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x7F
        out (c),a
        inc b
        in a,(c)
        ld b,a
        ld a,(E_BASE)
        neg
        add a,b                                 ; the list's frames
        ld b,1
        cp 64
        jr c,.f
        xor a                                   ; an older number: not begun yet
        ld b,a
.f:     ld c,a
        ld a,b
        ld (E_FIRED),a
        ld a,(E_KB)
        add a,c
        cp KMAX
        jr c,.k
        ld a,KMAX
.k:     ld (E_K),a
        ret

; A = the way, C = the frame -> A = what is left of it, signed. B, DE, HL lost
sm_rem: or a
        ret z
        ld b,a
        ld a,c
        or a
        ld a,b
        ret z
        or a
        jp p,.p
        neg
.p:     ld d,a
        ld a,(E_NG)
        sub NMIN
        ld e,a
        add a,a
        add a,e
        add a,a
        add a,a                                 ; 12 a row
        add a,c
        ld hl,share
        add hl,a
        ld e,(hl)
        mul d,e
        ld a,e
        add a,a
        ld a,d
        adc a,0
        bit 7,b
        ret z
        neg
        ret
; 256 (N - k) / N for k = 0-11 (0: not used), N = 8-11; k = 12: nothing left (sm_offs)
share:  DB 0,224,192,160,128,96,64,32,0,0,0,0
        DB 0,228,199,171,142,114,85,57,28,0,0,0
        DB 0,230,205,179,154,128,102,77,51,26,0,0
        DB 0,233,209,186,163,140,116,93,70,47,23,0

; The option `Original scroll steps` (data only): 0, so no way is ever set and all stands at rest: the game's own 8-pixel steps
glide:  DB 0xFF

; C = a frame -> E_OW, E_OP. AF, B, DE, HL lost
sm_offs: xor a
        ld (E_OW),a
        ld (E_OP),a
        ld a,c
        cp KMAX
        ret nc
        ld a,(E_GR)
        call sm_rem
        ld (E_OW),a
        ld a,(E_GP)
        call sm_rem
        ld (E_OP),a
        ret

; the middle of the body + that of the head -> HL, CY = both are there. A, B, DE lost
sm_sum: ld a,(STATE)
        or a
        ret z
        ld a,(STATE + 8)
        or a
        ret z
        ld hl,(STATE + 2)
        ld de,(STATE + 10)
        add hl,de
        call .m
        ld a,(STATE)
        call .m
        scf
        ret
.m:     dec a                                   ; + half the width of picture A
        add a,a
        ld e,a
        ld d,high PICS
        ld a,(de)
        ld b,a
        inc e
        ld a,(de)
        ld d,a
        ld e,b
        inc de
        ld a,(de)
        sra a
        ld e,a
        rla
        sbc a,a
        ld d,a
        add hl,de
        ret

; The player's way at a step: what the middle of body and head moved, and what was left; a jump of another kind goes with the view.
sm_player:
        xor a
        ld (E_NEWP),a
        call sm_sum
        jr nc,.w
        ld a,(E_OSV)
        or a
        jr z,.w
        ex de,hl
        ld hl,(E_OSUM)
        or a
        sbc hl,de
        ld a,h                                  ; twice the way: -24 to 24
        or a
        ld a,l
        jr z,.pos
        inc h
        jr nz,.w
        neg
.pos:   cp 25
        jr nc,.w
        sra l
        ld a,l
        add a,2
        cp 5                                    ; -2 to 2: he keeps his place, this is his drawing's own swing
        ld a,l
        jr nc,.c
        xor a
.c:     ld hl,E_CP
        add a,(hl)
        jr .s
.w:     ld a,(E_GR)
.s:     ld hl,glide
        and (hl)
        ld (E_GP),a
        ret

; Before a list: the offsets of its first frame, the buffer. A = 0 on return
sm_begin:
        ld a,(E_NEWP)
        or a
        call nz,sm_player
sm_again:
        call sm_k
        inc a
        ld (E_J),a
        ld c,a
        call sm_offs
        ld ix,CBUF
        COP COPH
        COP BANDB
        COP 0x26
        COP 0
        COP 0x34
        COP 0
        xor a
        ld (E_N),a
        ret

; -> A = the most sprites that can be on show when the new list comes. HL lost
sm_most: ld a,(E_PEND)
        or a
        ld a,(E_NSHOW)
        ret z
        ld hl,E_NPEND
        cp (hl)
        ret nc
        ld a,(hl)
        ret

; HL = a figure in STATE: whose offset its sprites get. A lost
sm_whose:
        push bc
        ld bc,(E_OW)                            ; C the view's, B the player's
        ld a,l
        cp STATE + 32                           ; his shadow
        jr z,.p
        cp STATE + 16                           ; body, head
        jr nc,.w
.p:     ld c,b
        ld a,0xFF
        jr .s
.w:     xor a
.s:     ld (E_GRP),a
        ld a,c
        ld (E_OF),a
        pop bc
        ret

; HL = a sprite's X - 0 (sprite places) -> CY = it can be seen in this glide: C = X low, A = X bit 8, of the list's first frame. HL lost
sm_place:
        add hl,-8
        ld a,h
        or a
        jr z,.v
        dec a
        ret nz                                  ; (NC: from the OR)
        ld a,l
        cp 32
        ret nc
.v:     add hl,8
        ld (E_XF),hl
        push bc
        ld a,(E_OF)
        ld c,a
        rla
        sbc a,a
        ld b,a
        add hl,bc
        pop bc
        ld c,l
        ld a,h
        and 1
        scf
        ret

; the sprite just counted in E_N, D = its attribute 3 without X bit 8: noted for the frames to come. AF, HL lost
sm_note: push de
        ld a,(E_N)
        dec a
        ld l,a
        ld h,high RXL
        ld de,(E_XF)
        ld (hl),e
        set 7,l
        ld (hl),d
        inc h
        ld a,(E_GRP)
        ld (hl),a
        res 7,l
        pop de
        ld (hl),d
        ret

; The list's first part is made (E_J: its frame). Its number, that frame's scroll; up with it; then the frames after it, while the
; Copper runs. Ends build.
sm_tail:
        ld hl,(E_OW)
        ld (E_SW),hl
        ld a,(E_FIRED)
        ld b,a
        ld a,(E_BASE)
        inc b
        djnz .nb
        jr .sb
.nb:    add a,32
.sb:    ld (E_NB),a
        COP 0x7F
        COPA
        ld a,(E_J)
        cp KMAX + 1
        jr nc,.last
        call sm_band
        call sm_len                             ; the first part ends with the words the second begins with: the Copper waits there for
        COP COPH                                ; line 183, not at a HALT, should the second come after line 23
        COP BANDB
        COP 0x26
        COP 0
        COP 0xFF
        COP 0xFF
        jr .g
.last:  call sm_close
.g:     call line                               ; not while an event of the list on show is near: the upload takes up to 5 lines
        bit 0,d
        jr nz,.go
        cp BANDT - 7
        jr c,.go
        cp BANDT + 1
        jr c,.g
        cp BANDB - 1
        jr c,.go
        cp BANDB + 3
        jr c,.g
.go:    ld hl,(E_K)                             ; a frame has gone by, or its sprites have come: once more
        ld h,0
        ld a,(E_FIRED)
        ld h,a
        push hl
        call sm_k
        pop hl
        cp l
        jr nz,.no
        ld a,(E_FIRED)
        cp h
        jr z,.up
.no:    ld hl,MARK                              ; nothing is in the new list yet
        ld b,128
.m:     res 2,(hl)
        inc l
        djnz .m
        call sm_again
        jp build.lays
.up:    xor a
        ld (E_WHOLE),a
        nextreg 0x62,0
        nextreg 0x61,0
        call sm_upload
        call sm_start
        ld a,(E_FIRED)                          ; the slots: bit 0 on show, bit 1 in this list
        ld c,a
        ld a,(E_PEND)
        and c
        ld c,a
        ld hl,MARK
        ld b,128
.s:     ld a,(hl)
        bit 0,c
        jr z,.o
        rra                                     ; what waited is on show now
        jr .n
.o:     and 5
        ld e,a
        rra
        and 2
        ld d,a
        ld a,e
        and 1
        or d
        jr .p
.n:     and 3
.p:     ld (hl),a
        inc l
        djnz .s
        bit 0,c
        jr z,.k
        ld a,(E_NPEND)
        ld (E_NSHOW),a
        ld a,(E_GPND)
        ld (E_GSHW),a
.k:     ld a,(E_GND)
        ld (E_GPND),a
        ld a,(E_N)
        ld (E_NPEND),a
        ld a,1
        ld (E_PEND),a
        ld a,(E_NB)
        ld (E_BASE),a
        ld a,(E_K)
        ld (E_KB),a
; the frames after the first
        ld a,(E_J)
        cp KMAX
        jr nc,.done
        ld hl,(E_LEN)
        push hl
        ld ix,CBUF
.f:     COP COPH
        COP BANDB
        COP 0x26
        COP 0
        ld a,(E_J)
        inc a
        ld (E_J),a
        ld c,a
        call sm_offs
        call sm_sprites
        call sm_band
        ld a,(E_J)
        cp KMAX
        jr c,.f
        call sm_close
        pop hl                                  ; over the HALT of the first part, in bytes
        ld a,l
        nextreg 0x61,a
        ld a,h
        or 0x40
        nextreg 0x62,a
        call sm_upload
        ld b,SM_T
        call book
.done:  ld a,(E_N)                              ; what the list cost, as in the released build
        ld b,a
        add a,a
        add a,a
        add a,b
        ld b,a
        call book
        ld a,(E_UPC)
        ld b,a
        add a,a
        add a,a
        add a,a
        add a,a
        sub b
        ld b,a
        call book
        ld b,COM_T
        call book
        xor a
        ld (E_UPC),a
        pop ix
        ret

; frame E_J: line 23, the scroll with E_OW, the number. AF, HL lost
sm_band: COP COPH
        COP BANDT
        ld a,(E_OW)
        neg
        ld h,a
        COP 0x26
        COPA
        ld a,(E_L2B)
        add a,h
        COP 0x16
        COPA
        ld a,(E_K)
        ld h,a
        ld a,(E_J)
        sub h
        ld h,a
        ld a,(E_NB)
        add a,h
        COP 0x7F
        COPA
        ret

; HALT; E_LEN = the bytes before it
sm_close: call sm_len
        COP 0xFF
        COP 0xFF
        ret
; E_LEN = the bytes so far
sm_len: push ix
        pop hl
        ld a,h
        sub high CBUF
        ld h,a
        ld (E_LEN),hl
        ret

; the buffer's E_LEN bytes, up to 6 more with the HALT, and what fills the last 8, to the Copper. AF, BC, DE, HL lost
sm_upload:
        ld hl,(E_LEN)
        add hl,6 + 7
        ld b,3
.h:     srl h
        rr l
        djnz .h
        ld e,l                                  ; pieces of 8 bytes, under 256
        ld hl,CBUF
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x63
        out (c),a
        inc b
.l:     outinb
        outinb
        outinb
        outinb
        outinb
        outinb
        outinb
        outinb
        dec e
        jr nz,.l
        ret

; The Copper starts with the list: at once if the beam is below the view, else at line 183
sm_start:
        call line
        bit 0,d
        jr nz,.now
        cp BANDB + 1
        jr nc,.now
        cp BANDT
        jr nc,.arm
.now:   nextreg 0x61,0
        nextreg 0x62,0
        nextreg 0x63,0                          ; no wait
        nextreg 0x63,0
.arm:   nextreg 0x62,0x40
        ret

; the sprites' places in the next frame, if they change. AF, BC, DE, HL lost
sm_sprites:
        ld hl,(E_OW)
        ld de,(E_SW)
        ld (E_SW),hl
        or a
        sbc hl,de
        ret z
        ld a,(E_N)
        or a
        ret z
        COP 0x34
        COP 0
        ld c,0
.s:     ld l,c
        ld h,high RXL
        ld e,(hl)
        set 7,l
        ld d,(hl)
        inc h
        ld a,(hl)
        res 7,l                                 ; HL = attribute 3
        or a
        ld a,(E_OW)
        jr z,.w
        ld a,(E_OP)
.w:     push hl
        ld l,a
        rla
        sbc a,a
        ld h,a
        add hl,de
        ex de,hl                                ; DE = the place, HL = at rest
        ld a,h
        or a
        jr nz,.e
        ld a,l
        add a,32
        cp 64
        jr nc,.n
.e:     pop hl                                  ; near an edge of 256: bit 8 too
        COP 0x37
        ld a,d
        and 1
        or (hl)
        COPA
        jr .x
.n:     pop hl
.x:     COP 0x75
        ld a,e
        COPA
        inc c
        ld a,(E_N)
        cp c
        jr nz,.s
        ret

; No glide: a new place, a black view
sm_cut: xor a
        ld (E_GR),a
        ld (E_GP),a
        ld (E_NEWP),a
        ld (E_OSV),a
        ld a,KMAX
        ld (E_KB),a
        ret

        MACRO KEEP at?, on?, back?
        ld hl,at?
        ld b,CR_ROWS
.c:     ld c,8
.l:     ld a,(hl)
        on?
        ld (hl),a
        back?
        inc h
        dec c
        jr nz,.l
        ld a,h
        sub 8
        ld h,a
        ld a,l
        add a,32
        ld l,a
        jr nc,.t
        ld a,h
        add a,8
        ld h,a
.t:     djnz .c
        ld hl,at? + 0x1800                      ; not-address: its colours
        ld b,CR_ROWS
.a:     ld a,(hl)
        on?
        ld (hl),a
        back?
        add hl,32
        djnz .a
        ENDM

; A step, behind the view, before its copy: C = 8 (the picture goes left) or -8. Page CR_PG1 in slot 0. AF, BC, DE, HL lost
sm_step:
        ld a,(CR_COL)
        dec a
        add a,a
        add a,a
        add a,a
        push af
        push bc
        bit 7,c                                 ; the column that leaves goes to column 0 (the picture goes left) or 31
        jr nz,.r
        KEEP 0x4061,dec l,inc l                 ; not-address: row 3 of the picture, column 1
        jr .k
.r:     KEEP 0x407E,inc l,dec l                 ; not-address: row 3 of the picture, column 30
.k:
        nextreg 0x50,PG_ENG
        pop bc
        pop af
        ld (E_L2B),a
        push ix
        push bc
        call sm_k
        pop bc
        push bc
        ld a,(E_K)
        ld c,a
        call sm_offs                            ; what is left now
        pop bc
        ld a,(E_OW)
        add a,c
        or a                                    ; -9 to 9: the edge has one column in hand
        jp m,.neg
        cp 10
        jr c,.w
        ld a,9
        jr .w
.neg:   cp -9
        jr nc,.w
        ld a,-9
.w:     ld hl,glide
        and (hl)
        ld (E_GR),a
        ld a,(E_OP)
        ld (E_CP),a
        ld a,(E_K)                              ; the next glide takes as long as the last step
        sub NMIN
        jr c,.n8
        cp KMAX - NMIN
        jr c,.n
.n8:    xor a
.n:     add a,NMIN
        ld (E_NG),a
        ld a,1
        ld (E_NEWP),a
        call sm_sum
        ld (E_OSUM),hl
        sbc a,a
        ld (E_OSV),a
; a short list for the first frame, should the figures come too late for it
        ld a,(E_FIRED)
        ld b,a
        ld a,(E_BASE)
        inc b
        djnz .nb
        jr .sb
.nb:    add a,32
.sb:    ld (E_NB),a
        xor a
        ld (E_K),a
        ld (E_KB),a
        inc a
        ld (E_J),a
        ld c,a
        call sm_offs
        ld ix,CBUF
        COP 0x7F
        ld a,(E_NB)
        COPA
        call sm_band
        COP COPH
        COP BANDB
        COP 0x26
        COP 0
        call sm_close
        nextreg 0x62,0
        nextreg 0x61,0
        call sm_upload
        nextreg 0x62,0x40
        ld a,(E_NB)
        ld (E_BASE),a
        pop ix
        nextreg 0x50,CR_PG1
        ret
