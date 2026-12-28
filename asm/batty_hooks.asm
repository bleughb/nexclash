; Batty (Hit-Pak 1987, 128K snapshot, 48K memory): bat, ball, capsules, shots, bursts and aliens as hardware sprites over the
; bare scenery. Engine nexclash/batty.py, facts games/batty.md; every game address is a SITE_* name (docs/sites/batty.json).
; The game draws every record (11 of 22 bytes) into a back buffer each pass, copies the changed rectangles to the screen and puts
; the buffer's background back. Here a record's draw is left out and its ready-made picture is noted; the note goes to the sprites
; where the record's rectangle is copied, so a sprite and its scenery change together. What the draw took (time and R) is given
; back, worked out from the picture's size and place. Everything runs with the game's interrupts off. Code: free RAM of the game.
; R: interrupts off: every hook runs in drawing code the game runs with interrupts off (the design proof); the verify compares R.
        DEVICE ZXSPECTRUMNEXT
CODE_ORG EQU 0xC270                             ; not-address: free RAM (the design's proof)
CODE_TOP EQU 0xD000                             ; not-address: its end
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin, outside the game's memory
PG_PAT  EQU 26                                  ; not-address: 8K page of the patterns (two)
SLOT1   EQU 0x2000                              ; not-address: where a page of slot 1 stands
RECS    EQU 11                                  ; not-address: records
RECLEN  EQU 22                                  ; not-address: bytes of a record
MOST    EQU 4                                   ; not-address: sprites of a picture at most
PEND    EQU 1 + 5 * MOST                        ; not-address: a record's note: count, then x, y, attr 2, attr 4, attr 3
LREC    EQU 1 + 5 * 2                           ; not-address: a bat's two running lights
LSLOT   EQU RECS * MOST                         ; not-address: the lights' sprites, in front of all
NSPR    EQU LSLOT + 4                           ; not-address: sprites used
TALL    EQU 12                                  ; not-address: the capsule's own height; taller = the rocket pack
        INCLUDE "lib/hlib_speed.asm"
HLIB_V_R EQU v_r
; what the draw hook itself and the later sprite write take, in 3.5 MHz T: the game's own draw less this is waited
OH_DRAW EQU 940                                 ; not-address: T

        ORG CODE_ORG
        INCLUDE "lib/hlib_r.asm"

; ---- the plotter (the patched AND 7 / LD C,A): A = x, DE = the picture's header, IX = the record -----------------------------
t_draw: HLIB_R_IN
        ld (v_a),a
        ld a,(ix+0)
        and 0x7F
        cp 3                                    ; not-address: type 3 = magnets and panel: stay on the screen
        jp z,original
        HLIB_SPEED_IN v_speed
        ld (v_sp),sp
        ld sp,HSTACK
        push hl
        push de
        push ix
        call find                               ; HL = the picture's list, carry = none
        jp c,unknown
neg_draw:
        ld (v_list),hl
        ld a,(v_a)
        and 7
        ld (v_shift),a
        ld c,a
        ld a,(ix+2)
        and 0xF8
        add a,c
        ld (v_x),a
        ld a,(ix+4)
        ld (v_y),a
        ; ---- the draw's time and R: lines = min(height, 192 - y), width in bytes, shifted or not
        ld a,(de)
        ld (v_w),a
        inc de
        ld a,(de)
        ld b,a                                  ; B = height
        ld a,192
        sub (ix+4)                              ; A = lines left below y
        ld c,0                                  ; C = 1 when clipped (y + height over 192)
        cp b
        jr nc,.fits
        inc c
        jr .lines
.fits:  ld a,b
.lines: ld (v_lines),a
        ld a,c
        ld (v_clip),a
        ld a,(v_w)                              ; per line: T and R, by width
        ld l,a
        ld h,0
        ld a,(v_shift)
        or a
        jr nz,.sh
        ; unshifted: T = 367 + lines * (31 + 36 w), R = 43 + lines * (6 w + 3)
        add hl,hl
        add hl,hl
        ld d,h
        ld e,l                                  ; DE = 4w
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,de                               ; HL = 36w
        ld de,31
        add hl,de
        ld de,367 + 30 + 11                     ; not-address: T (with the plotter's way out and the two replaced instructions)
        ld a,(v_w)
        ld b,a
        add a,a
        add a,b
        add a,a
        add a,3                                 ; 6w + 3
        ld b,a
        ld c,43 + 3 + 2                         ; not-address: R
        jr .t
.sh:    add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl                               ; 16w
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl                               ; 64w
        add hl,de                               ; 80w
        ld de,58
        add hl,de
        ; crossings = (buffer low byte + 32 * (lines - 1)) >> 8
        push hl
        ld a,(v_lines)
        dec a
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld e,(ix+11)
        ld d,0
        add hl,de
        ld a,h                                  ; A = crossings
        ex af,af'
        ld a,(ix+11)
        and 31
        ld hl,v_w
        add a,(hl)
        cp 32                                   ; not-address: past the line's end: the carry is lost, no crossing
        jr c,.cr
        ex af,af'
        xor a
        ex af,af'
.cr:    ex af,af'
        ld e,a
        add a,a
        add a,e                                 ; 3 cr
        add a,42 + 3 + 2                        ; not-address: R
        ld c,a
        ld a,e
        add a,a
        add a,a
        add a,e
        add a,a
        add a,a
        add a,e                                 ; 21 cr
        ld l,a
        ld h,0
        ld de,347 + 30 + 11                     ; not-address: T
        add hl,de
        ex de,hl
        pop hl
        ld a,(v_w)                              ; 14w + 10
        add a,a
        ld b,a
        add a,a
        add a,a
        add a,a
        sub b
        add a,10
        ld b,a
.t:     ; HL = T a line, DE = T fixed, B = R a line, C = R fixed
        ld a,(v_clip)
        or a
        jr z,.nc
        ld a,c
        add a,5
        ld c,a
        push hl
        ld hl,29                                ; not-address: T of the clipped way
        add hl,de
        ex de,hl
        pop hl
.nc:    ld a,(v_lines)
.m:     ex de,hl
        add hl,de
        ex de,hl
        ex af,af'
        ld a,c
        add a,b
        ld c,a
        ex af,af'
        dec a
        jr nz,.m
        ld a,c
        sub 4 + 4                               ; not-address: R of the hook's own way in and out
        ld (v_delta),a
        ex de,hl                                ; HL = the draw's T
        ld de,OH_DRAW
        or a
        sbc hl,de
        jr nc,.own
        ld hl,0
.own:   ld de,(v_debt)                          ; less what the other hooks have taken since
        or a
        sbc hl,de
        ld de,0
        jr nc,.w
        xor a                                   ; more owed than this draw took: the rest stays owed
        sub l
        ld e,a
        sbc a,a
        sub h
        ld d,a
        ld hl,32                                ; not-address: the least wait
.w:     ld (v_debt),de
        ld b,5                                  ; HL / 32 = turns of the wait
wd_l:   srl h
        rr l
        djnz wd_l
        ld a,h
        or l
        jr nz,wd_1
        inc l
wd_1:   ld (v_wait),hl
        ; ---- the note of this record
        call recno                              ; A = k
        ld (v_k),a
        call pendof                             ; DE = its note
        ld a,(v_type)
        ld c,a
        ld b,0
        ld hl,kinds
        add hl,bc
        ld a,(hl)
        ld (v_pal),a
        ld hl,(v_list)
        ld a,(hl)                               ; sprites
        inc hl
        ld (de),a
        inc de
        ld b,a
np_l:     ld a,(hl)                               ; dx + 32
        inc hl
        ld c,a
        ld a,(v_x)
        add a,c
        ld (de),a                               ; x, low byte
        inc de
        ld a,0
        adc a,a
        ld c,a                                  ; C = x bit 8
        ld a,(hl)                               ; dy + 32
        inc hl
        ex de,hl
        push de
        ld e,a
        ld a,(v_y)
neg_y:  add a,e
        pop de
        ex de,hl
        ld (de),a                               ; y
        inc de
        ld a,(v_pal)
        or c
        ld (de),a                               ; attr 2
        inc de
        ld a,(hl)                               ; the pattern
        inc hl
        ld c,a
        rrca
        and 0x80                                ; its half, in bit 7
        rrca                                    ; -> bit 6
        or 0x80                                 ; four bits a dot
        ld (de),a
        inc de
        ld a,c
        srl a
        or 0xC0                                 ; on show, five bytes
        ld (de),a
        inc de
        djnz np_l
        pop ix
        pop de
        pop hl
        ld sp,(v_sp)
        HLIB_SPEED_OUT v_speed
        ld hl,(v_wait)
wait:
neg_wait:
wait_l: dec hl
        ld a,h
        or l
        nop
        nop
        jp nz,wait_l                            ; 32 T a turn
        ld a,(v_delta)
        call hlib_r_set
        pop hl                                  ; our own return address: the plotter's way out instead
        HLIB_R_OUT
        ld sp,(SITE_LOCAL_VAR_PLOTTER_SP)
        ret

; an unlisted picture: the game draws it itself
unknown:
        ld a,(v_miss)
        inc a
        ld (v_miss),a
        pop ix
        pop de
        pop hl
        ld sp,(v_sp)
        HLIB_SPEED_OUT v_speed
        ; fall through
original:
        ld a,2 - 4 - 2 + 128                    ; not-address: R: AND 7, LD C,A
        call hlib_r_set
        ld a,(v_a)
        and 7
        ld c,a
        HLIB_R_OUT
        ret

; IX = a record -> v_type set; DE = header -> HL = the picture's list, carry = none
find:   ld a,(ix+0)
        and 0x7F
        ld (v_type),a
        ld hl,t_pics
        ld a,e
        cp low SITE_LOCAL_PIC_TALL
        jr nz,.f
        ld a,d
        cp high SITE_LOCAL_PIC_TALL
        jr nz,.f
        ld a,(SITE_LOCAL_PIC_TALL + 1)
        cp TALL + 1
        jr c,.f
        ld hl,(v_tall)
        or a
        ret
.f:     ld a,(hl)
        inc hl
        ld c,a
        or (hl)
        jr z,.none
        ld a,c
        cp e
        jr nz,.n
        ld a,(hl)
        cp d
        jr nz,.n
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        or a
        ret
.n:     inc hl
        inc hl
        inc hl
        jr .f
.none:  scf
        ret

; IX = a record -> A = its number
recno:  push ix
        pop hl
        ld de,-SITE_LOCAL_RECORDS
        add hl,de
        ld a,l
        ld e,0
.l:     sub RECLEN
        jr c,.d
        inc e
        jr .l
.d:     ld a,e
        ret

; A = a record's number -> DE = its note (AF, HL lost)
pendof: ld l,a
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de                               ; 5k
        add hl,hl
        add hl,hl                               ; 20k
        add hl,de                               ; 21k
        ld de,v_pend
        add hl,de
        ex de,hl
        ret

; ---- the running lights (LD DE,0xF060 at their entry): two black dots, as sprites in front of everything -----------------------
t_lights:
        HLIB_R_IN
        HLIB_SPEED_IN v_speed
        ld (v_sp),sp
        ld sp,HSTACK
        push af
        push bc
        push de
        push hl
        call recno                              ; 5 or 6 (the second bat or the first)
        ld hl,v_light + LREC
        cp 5                                    ; not-address: the second bat's record
        jr z,.g
        ld hl,v_light
.g:     ld a,(SITE_LOCAL_VAR_LIGHT)
        and 0x7F
        ld b,a                                  ; B = the light's place in the bat
        ld a,(ix+12)
        sub b
        cp 9                                    ; not-address: the routine's own limit
        jr nc,.k
        ld a,(ix+12)
        sub 11                                  ; not-address: the routine's own step
        ld b,a
.k:
neg_light:
        ld (hl),2
        inc hl
        ld a,(ix+2)
        add a,b
        call dot
        ld a,(ix+2)
        add a,(ix+12)
        sub b
        dec a
        call dot
        ld hl,(v_debt)
        ld de,520                                 ; not-address: T this hook takes, waited less at the next draw
        add hl,de
        ld (v_debt),hl
        ld a,1 - 4 - 2 + 128                    ; not-address: R
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(v_sp)
        HLIB_SPEED_OUT v_speed
        ld de,SITE_LOCAL_LIGHT_ROW
        HLIB_R_OUT
        ret
dot:    ld c,0                                  ; A = x on the screen: a sprite of one dot at line 179
        add a,32
        jr nc,.n
        inc c
.n:     ld (hl),a
        inc hl
        ld (hl),179 + 32                        ; not-address: the dots' line
        inc hl
        ld a,(kinds + 1)                        ; the bat's colours
        or c
        ld (hl),a
        inc hl
        ld a,(v_dot)
        ld c,a
        rrca
        and 0x80
        rrca
        or 0x80
        ld (hl),a
        inc hl
        ld a,c
        srl a
        or 0xC0
        ld (hl),a
        inc hl
        ret

; ---- a record's rectangle is copied now (LD L,(IX+2)): its note to its sprites -------------------------------------------
t_copy: HLIB_R_IN
        HLIB_SPEED_IN v_speed
        ld (v_sp),sp
        ld sp,HSTACK
        push af
        push bc
        push de
        push hl
        call recno
        ld (v_k),a
neg_copy:
        call commit
        ld a,(v_k)
        cp 5                                    ; not-address: the bats' records carry the lights
        jr z,.l2
        cp 6                                    ; not-address: the first bat
        jr nz,.x
        ld hl,v_light
        ld a,LSLOT
        ld de,v_lshown
        call put
        jr .x
.l2:    ld hl,v_light + LREC
        ld a,LSLOT + 2
        ld de,v_lshown + 1
        call put
.x:
        ld hl,(v_debt)
        ld de,585                                 ; not-address: T this hook takes, waited less at the next draw
        add hl,de
        ld (v_debt),hl
        ld a,2 - 4 - 2 + 128                    ; not-address: R
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(v_sp)
        HLIB_SPEED_OUT v_speed
        ld l,(ix+2)
        HLIB_R_OUT
        ret

; A = a record's number: its note to sprites 4k..4k+3
commit: ld (v_k2),a
        call pendof
        ex de,hl                                ; HL = the note
        ld a,(v_k2)
        ld e,a
        ld d,0
        push hl
        ld hl,v_shown
        add hl,de
        ex de,hl                                ; DE = its shown count
        pop hl
        add a,a
        add a,a                                 ; A = its first sprite
; HL = a note (count, five bytes each), A = first sprite, DE = the count shown before: the note goes on show and is emptied
put:    ld c,a
        ld b,(hl)
        ld a,(de)
        or b
        ret z
        ld a,(de)
        ld (v_old),a
        ld a,b
        ld (de),a
        ld (hl),0
        inc hl
        ld a,b
        or a
        jr z,.off
.s:     ld a,c
        nextreg 0x34,a
        ld a,(hl)
        inc hl
        nextreg 0x35,a
        ld a,(hl)
        inc hl
        nextreg 0x36,a
        ld a,(hl)
        inc hl
        nextreg 0x37,a
        ld a,(hl)
        inc hl
        nextreg 0x39,a
        ld a,(hl)
        inc hl
        nextreg 0x38,a
        inc c
        djnz .s
.off:   ld a,(de)
        ld b,a
        ld a,(v_old)
        sub b
        ret c
        ret z
        ld b,a
neg_off:
off_h:  ld a,c
        nextreg 0x34,a
        nextreg 0x38,0
        inc c
        djnz off_h
        ret

; ---- a pass's copies begin (LD HL,0x9C25): records that are gone lose their sprites ----------------------------------------
t_pass: HLIB_R_IN
        HLIB_SPEED_IN v_speed
        ld (v_sp),sp
        ld sp,HSTACK
        push af
        push bc
        push de
        push hl
        push ix
        ld ix,SITE_LOCAL_RECORDS
        xor a
tp_r:     ld (v_k),a
        ld a,(ix+0)
        and 0x7F
        jr nz,tp_n
        ld a,(v_k)
        call pendof
        xor a
        ld (de),a
        ld a,(v_k)
neg_gone:
        call commit
        ld a,(v_k)
        cp 5                                    ; not-address: a bat gone: its lights too
        jr z,tp_l2
        cp 6                                    ; not-address: the first bat
        jr nz,tp_n
        ld hl,v_light
        ld (hl),0
        ld a,LSLOT
        ld de,v_lshown
        call put
        jr tp_n
tp_l2:    ld hl,v_light + LREC
        ld (hl),0
        ld a,LSLOT + 2
        ld de,v_lshown + 1
        call put
tp_n:     ld de,RECLEN
        add ix,de
        ld a,(v_k)
        inc a
        cp RECS
        jr c,tp_r
        ld hl,(v_debt)
        ld de,1225                                 ; not-address: T this hook takes, waited less at the next draw
        add hl,de
        ld (v_debt),hl
        ld a,1 - 4 - 2 + 128                    ; not-address: R
        call hlib_r_set
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(v_sp)
        HLIB_SPEED_OUT v_speed
        ld hl,SITE_LOCAL_COPIER
        HLIB_R_OUT
        ret

; ---- the screen is cleared or replaced: every sprite off --------------------------------------------------------------
hide:   HLIB_SPEED_IN v_speed
        push af
        push bc
        push hl
        ld hl,v_pend
        ld b,RECS
.p:     ld (hl),0
        ld a,l
        add a,PEND
        ld l,a
        jr nc,.q
        inc h
.q:     djnz .p
        xor a
        ld (v_light),a
        ld (v_light + LREC),a
        ld hl,v_shown
        ld b,RECS + 2
.z:     ld (hl),a
        inc hl
        djnz .z
        ld b,NSPR
neg_hide:
hide_s: nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz hide_s
        pop hl
        pop bc
        pop af
        HLIB_SPEED_OUT v_speed
        ret
t_clr1: HLIB_R_IN                               ; LD BC,0x8002: the attribute clear
        ld (v_sp),sp
        ld sp,HSTACK
        call hide
        push af
        ld a,1 - 4 - 2 + 128                    ; not-address: R
        call hlib_r_set
        pop af
        ld sp,(v_sp)
        ld bc,0x8002                            ; not-address: the game's own count
        HLIB_R_OUT
        ret
t_clr2: HLIB_R_IN                               ; LD BC,0x000C: the pixel clear
        ld (v_sp),sp
        ld sp,HSTACK
        call hide
        push af
        ld a,1 - 4 - 2 + 128                    ; not-address: R
        call hlib_r_set
        pop af
        ld sp,(v_sp)
        ld bc,0x000C                            ; not-address: the game's own count
        HLIB_R_OUT
        ret
t_full: HLIB_R_IN                               ; LD DE,0x4000: the whole buffer to the screen
        ld (v_sp),sp
        ld sp,HSTACK
        call hide
        push af
        ld a,1 - 4 - 2 + 128                    ; not-address: R
        call hlib_r_set
        pop af
        ld sp,(v_sp)
        ld de,SITE_LOCAL_SCREEN
        HLIB_R_OUT
        ret

v_sp:   dw 0
v_r:    ds 4
v_speed: db 0
v_a:    db 0
v_shift: db 0
v_x:    db 0
v_y:    db 0
v_w:    db 0
v_lines: db 0
v_clip: db 0
v_delta: db 0
v_wait: dw 0
v_list: dw 0
v_type: db 0
v_pal:  db 0
v_k:    db 0
v_k2:   db 0
v_old:  db 0
v_debt: dw 0
v_miss: db 0                                    ; pictures not listed (drawn by the game)
v_dot:  db 0                                    ; the light's pattern: stored by the build
v_tall: dw 0                                    ; the rocket pack's list: stored by the build
kinds:  ds 16                                   ; by record type: the sprite's colour block: stored by the build
v_shown: ds RECS
v_lshown: ds 2
v_pend: ds PEND * RECS
v_light: ds LREC * 2
        ds 40                                   ; not-address: the hooks' stack
HSTACK:
t_pics:                                         ; (header, list) pairs, 0 ends, then the lists: stored by the build
code_end:
        ASSERT code_end < CODE_TOP

; =============================== the start-up, called once by the loader stub ===============================
        ORG SETUP_ORG
setup:  nextreg 0x15,0x00
        nextreg 0x4B,0                          ; entry 0 of each sixteen: see-through
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,colours
        ld c,0
.f:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        dec c
        jr nz,.f
        nextreg 0x43,0x00
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,PG_PAT
.pg:    nextreg 0x51,a
        push af
        ld hl,SLOT1
        ld d,64                                 ; not-address: patterns a page
.t:     ld bc,0x8000 + 0x5B                     ; not-address: 128 bytes to the pattern port
.o:     outinb
        djnz .o
        dec d
        jr nz,.t
        pop af
        inc a
        cp PG_PAT + 2
        jr nz,.pg
        nextreg 0x51,0xFF
        nextreg 0x1C,2
        nextreg 0x19,0                          ; sprites in the screen area alone
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01                       ; sprites on, the later one in front
        ret
colours: ds 256                                 ; stored by the build
setup_end:

        SAVEBIN "batty_code.bin",CODE_ORG,code_end-CODE_ORG
        SAVEBIN "batty_setup.bin",SETUP_ORG,setup_end-SETUP_ORG
