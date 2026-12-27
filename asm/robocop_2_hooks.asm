; RoboCop 2 (Ocean 1990, 128K): every figure of the platform stages as hardware sprites over the game's own clean scenery.
; Engine nexclash/robocop_2.py, facts games/robocop_2.md, sites docs/sites/robocop_2.json.
; The game draws scenery and figures into a buffer (0x8000-0x8FFF) and copies it to the screen. Its figure drawer runs here
; unchanged on a spare copy of the 8K page of the buffer, so the buffer keeps the scenery alone; the drawer's 22 records are
; then read and become sprites, whose patterns the build made from the game's own pictures. Copy and sprites change together.
; Stubs: filler bytes of the game's bank 2 that nothing uses (STUBS). All other code and variables: one RAM page that a stub
; puts into slot 1 while a hook runs. Interrupts are off at every hook (the game's own DI), so slots 0, 3 and 4 may change too.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks
PG_META EQU 27                                  ; not-address: the pictures' lists and the tiles' slots
PG_SPARE EQU 28                                 ; not-address: the spare copy of 0x8000-0x9FFF
PG_CUR  EQU 30                                  ; not-address: 2 pages: a pattern a sprite as shown while the view melts or wipes
PG_FULL EQU 32                                  ; not-address: 2 pages: the same, whole
PG_LIB  EQU 34                                  ; not-address: the tiles, 64 a page
PG_3    EQU 11                                  ; not-address: the game's own page in slot 3
PG_4    EQU 4                                   ; not-address: the game's own page in slot 4
KINDS   EQU 0x0400                              ; not-address: META: picture number -> kind
SLOTS   EQU 0x1C00                              ; not-address: META: tile -> its slot in the half in hand, 0xFF none
LIBAT   EQU 0x6000                              ; not-address: where a page of tiles is mapped
HSTACK  EQU 0x4000                              ; not-address: top of the hooks' own stack
LIST0   EQU 0x3000                              ; not-address: half 0: 128 x 5 bytes of attributes, then 128 tile numbers
LIST1   EQU 0x3400                              ; not-address: half 1 (LIST0 + 0x400)
TILES   EQU 0x0280                              ; not-address: from a list to its tile numbers
COVER   EQU 0x1800                              ; not-address: META: 8 patterns: the sign (5) and the energy box (3), in front of the figures
VIS     EQU 0x3C00                              ; not-address: 22 records of 8 bytes
BUCKET  EQU 0x3800                              ; not-address: 16 rows of 64: how many, then the sprites that reach into 8 lines
DIRTY   EQU 0x3380                              ; not-address: a flag a sprite
SX      EQU 0x2F00                              ; not-address: 128 bytes: minus half the left dot of each sprite in a melt or door
dirties EQU 0x3780                              ; not-address: the sprites with one
opaque  EQU 0x3D00                              ; not-address: which dots the covers have: 8 patterns of 16 lines of 2 bytes
USED    EQU 0x3E00                              ; not-address: the tiles that have a slot, 2 bytes each
sched   EQU 0x3E80                              ; not-address: the lines at which the speaker turns
NCOVER  EQU 120                                 ; not-address: the first sprite of the covers
FIGSLOTS EQU 56                                 ; not-address: patterns of a half that figures may use
LEGS    EQU 14                                  ; not-address: kind: takes the kind of the record before it
SMALL   EQU 7                                   ; not-address: kind small_robot
BIG     EQU 8                                   ; not-address: kind big_robot
GUNMAN  EQU 1                                   ; not-address: kind
STUBS   EQU SITE_LOCAL_SPARE_BYTES + 88
R_DRAW  EQU 85                                  ; not-address: steps of R the game's code would have made: measured
R_COPY  EQU 122                                  ; not-address: the same
R_WIPE  EQU 110                                   ; not-address: the same
R_LINE  EQU 110                                   ; not-address: the same
R_MELT_ALL EQU 112                               ; not-address: the same
R_MELT_VIEW EQU 112                               ; not-address: the same
SPENT   EQU 2                                   ; not-address: lines of the way in and out
MELT_LEAD EQU 0                                 ; not-address: lines
STEP_ALL EQU 254                                ; not-address: 1/256 lines a piece over 2, all 32 columns
STEP_LEFT EQU 191                               ; not-address: the same, columns 0-21 (circuit and gallery stages)
STEP_VIEW EQU 221                               ; not-address: the same, columns 2-28
        INCLUDE "lib/hlib_speed.asm"

        MACRO ENTER
        call enter                              ; own stack, all registers kept there, 28 MHz
        ENDM
        MACRO LEAVE
        call leave
        ENDM

; =============================== stubs, in the game's bank 2 ===============================
        ORG STUBS
e_draw: nextreg 0x51,PG_HOOK
        jp h_draw
e_copy: di                                      ; as the copier's first instruction
        nextreg 0x51,PG_HOOK
        jp h_copy
e_melt: nextreg 0x51,PG_HOOK
        jp h_melt
e_line: nextreg 0x51,PG_HOOK
        jp h_line
e_out:  nextreg 0x51,PG_HOOK
        jp h_out
e_in:   nextreg 0x51,PG_HOOK
        jp h_in
x_draw: nextreg 0x51,0xFF
        jp SITE_LOCAL_DRAWER
x_drawn: nextreg 0x51,PG_HOOK
        jp h_drawn
x_ret:  nextreg 0x51,0xFF
        ret
x_line: nextreg 0x51,0xFF
        jp SITE_LOCAL_LINE
x_wipe: nextreg 0x51,0xFF
        jp SITE_LOCAL_WIPE
stubs_end:

; =============================== the hooks' page ===============================
        ORG 0x2000                              ; not-address: slot 1
code:
; CALL 0xAA47 -> CALL e_draw: the game's drawer on the spare page, the game's own way in time and R
h_draw: ld (r_hl),hl
        pop hl
        ld (r_ret),hl
        push af
        ld a,r
        ld (r_r),a
        push bc
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (r_own),a
        jr nz,.own
!neg_lend: nextreg 7,1                          ; the drawer at 7 MHz: what that wins pays for the list of sprites
.own:   call rline
        ld (r_line),hl
        pop bc
        ld a,(r_r)
        ld r,a
        pop af
        ld hl,x_drawn
        push hl
        ld hl,(r_hl)
!neg_spare: nextreg 0x54,PG_SPARE
        jp x_draw
h_drawn:
        nextreg 0x54,PG_4
        ENTER
        call rline
        ld (v_last),hl
        ld de,(r_line)
        call since                              ; as many lines again are the original's
        ld a,(r_own)
        or a
        jr nz,.fast
        ld (v_speed),a
        jr .debt
.fast:  ld hl,0
.debt:  ld (v_debt),hl
        call build
        ld a,(r_ret)
        cp (SITE_LOCAL_DRAW_PLAY + 3) & 255
        jr nz,.wait
        ld a,(v_late)
        or a
        call z,upload_used
        jr .out
.wait:  ld a,1
        ld (v_pend),a
.out:   ld hl,(v_debt)                          ; what is left of the original's time
        ld a,h
        or a
        jp m,.paid
        or l
        jr z,.paid
        call tick
        jr .out
.paid:  nextreg 0x50,0xFF
        nextreg 0x53,PG_3
!neg_r: ld a,R_DRAW
        call hlib_r_set
        LEAVE
        ld (r_hl),hl
        ld hl,(r_ret)
        push hl
        ld hl,(r_hl)
        jp x_ret

; the records as the drawer left them (places already moved) -> VIS -> the attributes and tiles of the half not on show
build:  nextreg 0x50,PG_META
        ld a,(SITE_LOCAL_VAR_SIGN)              ; which letters: it may be gone before the copy
        ld (v_text),a
        call unslot
        ld ix,SITE_LOCAL_VAR_RECORDS
        ld iy,VIS
        ld b,22                                 ; not-address: records
.rec:   push bc
        call record
        ld de,-32
        add ix,de
        ld de,8
        add iy,de
        pop bc
        djnz .rec
        ld a,(SITE_LOCAL_VAR_BLINK)             ; odd: the drawer left the last two records (the hero) out
!neg_blink: rrca
        jr nc,.all
        xor a
        ld (VIS+20*8),a
        ld (VIS+21*8),a
.all:   call kinds
        ld a,(v_half)
        xor 1
        ld (v_to),a
        call listof
        ld (v_at),hl
        ld de,TILES
        add hl,de
        ld (v_tiles),hl
        xor a
        ld (v_n),a
        ld iy,VIS
        ld c,0
.draw:  ld a,(iy+0)
        or a
        jr z,.next
        ld a,c                                  ; men and robots in two halves: records 2+3, 4+5, 6+7, 20+21
        cp 2
        jr z,.pair
        cp 4
        jr z,.pair
        cp 6
        jr z,.pair
        cp 20
        jr nz,.one
.pair:  ld a,(iy+8)
        or a
        jr z,.one
        ld a,c
        cp 20
        jr z,.two
        ld a,(iy+8+6)                           ; the second's own kind
        cp LEGS
        jr z,.two
        cp SMALL
        jr z,.two
        cp BIG
        jr nz,.one
.two:   ld de,8
        add iy,de
!neg_under: call under                          ; the front half's outline goes behind the other half
        ld de,-8
        add iy,de
        call under
        call over
        ld de,8
        add iy,de
        inc c
        call over
        jr .next
.one:   call under
        call over
.next:  ld de,8
        add iy,de
        inc c
        ld a,c
        cp 22                                   ; not-address: records
        jr c,.draw
        ; the places behind the last: off, as far as they were in use
        ld a,(v_to)
        ld hl,v_count
        add hl,a
        ld b,(hl)
        ld a,(v_n)
        ld (hl),a
        ld c,a
        ld hl,(v_at)
        ld de,5
.off:   ld a,c
        cp b
        ret nc
        inc hl
        inc hl
        inc hl
!neg_off: ld (hl),0x40                          ; off, and still five bytes long
        inc hl
        inc hl
        inc c
        jr .off

; A = half -> HL = its list
listof: ld h,LIST0 >> 8
        or a
        jr z,.z
        ld h,LIST1 >> 8
.z:     ld l,0
        ret

; one record at IX -> 8 bytes at IY: on, picture, x (2, as a sprite's), top line + 64, mirror bit, its kind, the same
record: ld (iy+0),0
        ld a,(ix+0)
        cp 0xFF                                 ; not-address: none
        ret z
        ld b,a
        ld a,(ix+0x17)
        or a
        jr z,.on
        rlca                                    ; the drawer turned it: bit 7 = the bit it looked at
        ret nc
.on:    ld a,(ix+2)
        cp 0xC0                                 ; not-address: below the view
        ret nc
        ld e,a
        ld a,(ix+1)
        add a,0x20
        ld d,a                                  ; D = place, in 2 dots
        ld a,b
        cp 0x18                                 ; not-address: the hero's own pictures are not shifted
        jr c,.pose
        ld a,(ix+0x16)
        or a
        ld a,b
        jr nz,.pose
        ld c,b
        cp 0x28                                 ; not-address: a picture number
        jr c,.shift
        cp 0x51                                 ; not-address: a picture number
        jr nc,.shift
        ld a,(ix+5)
        srl a
        add a,a
        add a,a
        add a,b
        ld c,a
.shift: ld a,d
        bit 7,(ix+6)
        jr z,.right
!neg_turn: cpl
.right: and 3
        add a,c
.pose:  ld (iy+1),a
        ld l,a
        ld h,0
        add hl,hl
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a                                  ; the picture's list: width in dots, lines, side, ...
        ld a,d
        and 0xFC
        ld d,0
        add a,a
        rl d
        sub 32
        jr nc,.nb
        dec d
.nb:    ld (iy+2),a
        ld (iy+3),d
        inc hl
        ld a,e
        sub (hl)
        add a,65                                ; not-address: + 1, and 64 so that no top is negative
        ld (iy+4),a
        inc hl
        ld a,(ix+6)
        cp (hl)
        ld a,0
        jr z,.same
        ld a,8
.same:  ld (iy+5),a
        ld h,KINDS >> 8
        ld l,b
        ld a,(hl)
        ld (iy+6),a
        ld (iy+7),a
        ld (iy+0),1
        ret

; legs take the kind of the body in the record before them, or the last one it had
kinds:  ld iy,VIS
        ld hl,v_legs
        ld b,22                                 ; not-address: records
.k:     ld a,(iy+0)
        or a
        jr z,.n
        ld a,(iy+7)
        cp LEGS
        jr nz,.own
        ld a,(hl)
        ld (iy+7),a
        dec a                                   ; its lists are 16 a kind from picture 256 on, in the order of 56-71
        swapnib
        add a,(iy+1)
        sub 56                                  ; not-address: a picture number
        ld (iy+1),a
        inc (iy+0)
        ld a,(hl)
.own:   inc hl
!neg_legs: ld (hl),a                            ; for the record after this one
        dec hl
.n:     inc hl
        ld de,8
        add iy,de
        djnz .k
        ret

; the tiles of a picture that go behind (its outline alone) / the rest. IY = its VIS entry; C kept
under:  call plist
        ld a,(hl)
        inc hl
        or a
        ret z
        jr tiles
over:   call plist
        ld a,(hl)
        inc hl
        or a
        jr z,.first
        ld e,a
        ld d,0
        add hl,de
        add hl,de
        add hl,de
        add hl,de
.first: ld a,(hl)
        inc hl
        or a
        ret z
tiles:  ld b,a
.t:     push bc
        ld a,(hl)                               ; dots from the picture's left edge, signed
        inc hl
        ld e,a
        rlca
        sbc a,a
        ld d,a
        push hl
        ld a,(iy+5)
        or a
        jr nz,.turned
        ld l,(iy+2)
        ld h,(iy+3)
        add hl,de
        jr .x
.turned: ld a,(v_wide)                          ; mirrored: x + width - 16 - dots
        sub 16
        ld l,a
        sbc a,a
        ld h,a
        or a
        sbc hl,de
        ld e,(iy+2)
        ld d,(iy+3)
        add hl,de
.x:     ex de,hl
        pop hl
        ld a,(hl)
        inc hl
        add a,(iy+4)
        ld c,a                                  ; C = line + 64
        ; outside the view: no sprite
        cp 49
        jr c,.skip
        cp 192
        jr nc,.skip
        ld a,d
        or a
        jr nz,.far
        ld a,e
        cp 33
        jr c,.skip
        jr .in
.far:   dec a
        jr nz,.skip
        ld a,e
        cp 8                                    ; x 264 as a sprite's = 232 on the screen
        jr nc,.skip
.in:    ld a,(v_n)
        cp NCOVER
        jr nc,.skip
        inc a
        ld (v_n),a
        push hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                                  ; HL = tile
        ld (v_tile),hl
        ld hl,(v_at)
        ld (hl),e
        inc hl
        ld a,c
!neg_y: sub 32
        ld (hl),a
        inc hl
        ld a,(iy+7)
        swapnib
        or d
!neg_mirror: or (iy+5)
        ld (hl),a
        inc hl
        push hl
        ld hl,(v_tile)
        ex de,hl
        ld hl,(v_tiles)
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (v_tiles),hl
        ex de,hl
        call slotof
        pop hl
        jr c,.none
        ld c,a
        srl a
        or 0xC0                                 ; on, with a fifth byte
        ld (hl),a
        inc hl
        ld a,c
        and 1
        rrca
        rrca
        or 0x80                                 ; 4 bits a dot, half of a pattern
        ld (hl),a
        inc hl
        ld (v_at),hl
        pop hl
        jr .on
.none:  dec hl                                  ; no pattern left: no sprite (the verifier counts it)
        dec hl
        dec hl
        ld a,(v_n)
        dec a
        ld (v_n),a
        ld hl,(v_tiles)
        dec hl
        dec hl
        ld (v_tiles),hl
        pop hl
.on:
.skip:  inc hl
        inc hl
        pop bc
        dec b
        jp nz,.t
        ret

; IY = VIS entry -> HL = the picture's list behind its three first bytes; v_wide
plist:  ld l,(iy+1)
        ld h,(iy+0)
        dec h
        add hl,hl
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        ld a,(hl)
        ld (v_wide),a
        inc hl
        inc hl
        inc hl
        ret

; HL = tile -> A = its pattern (0-127) in the half in hand, a new one if need be; carry: none left
slotof: ld de,SLOTS
        add hl,de
        ld a,(hl)
        cp 0xFF                                 ; not-address: none
        jr nz,.have
        ld a,(v_used)
        cp FIGSLOTS
        ccf
        ret c
        inc a
        ld (v_used),a
        dec a
        ld (hl),a
        push hl
        ld e,a
        ld d,0
        ld hl,USED
        add hl,de
        add hl,de
        ld de,(v_tile)
        ld (hl),e
        inc hl
        ld (hl),d
        pop hl
.have:  ld e,a
        ld a,(v_to)
        rrca
        rrca                                    ; 64 a half
        or e                                    ; carry off
        ret

; the tiles of the last list lose their slots
unslot: ld a,(v_used)
        or a
        ret z
        ld b,a
        ld hl,USED
.u:     ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ld hl,SLOTS
        add hl,de
        ld (hl),0xFF                            ; not-address: none
        pop hl
        djnz .u
        xor a
        ld (v_used),a
        ret

; the new patterns of the list in hand into sprite memory. All but IX, IY lost
upload_used:
        ld a,(v_used)
        or a
        ret z
        ld b,a
        ld c,0
.u:     push bc
        ld a,c
        call .one
        pop bc
        call poll
        inc c
        djnz .u
        ret
.one:   ld l,a
        ld h,0
        ld de,USED
        add hl,hl
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld c,a
        ld a,(v_to)
        rrca
        rrca
        or c
        push af
        call libpage
        pop af
; HL = 128 bytes -> pattern A
send:   rrca                                    ; bit 7 = the odd half
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld bc,0x5B
        ld a,8
.r:
        DUP 16
        outi
        EDUP
        dec a
        jp nz,.r
        ret

; DE = tile -> HL = its bytes, page in slot 3
libpage: ld a,e
        ld l,e
        ld h,d
        add hl,hl
        add hl,hl
        ld a,h
        add a,PG_LIB
        nextreg 0x53,a
        ld a,e
; A = number (its page is in) -> HL = its 128 bytes in slot 3
place3: and 63
        ld h,a
        ld l,0
        srl h
        rr l
        ld a,h
        or LIBAT >> 8
        ld h,a
        ret

; =============================== the copy ===============================
; CALL 0xA92D -> CALL e_copy: scenery and sprites change below the view, the original's time, sound, R and registers
h_copy: ENTER
        call rline
        ld (v_line),hl
        call times
        call covers
        ld a,(v_late)
        or a
        call z,upload_covers
.soon:  call poll                               ; the copy follows the beam down the view: 128 lines in the time of 52
        call rline
        ld de,84
        or a
        sbc hl,de
        jr c,.soon
        ld de,161                               ; line 245
        or a
        sbc hl,de
        jr c,.copy
        ld a,(v_late)
        or a
        jr nz,.soon
        ld de,55                                ; from line 245 to 300: the sprites first, the copy runs before the beam
        or a
        sbc hl,de
        jr nc,.soon
        call .new
        call copy
        jr .rest
.copy:  call copy
.wait:  call poll                               ; until the beam has left the view
        call rline
!neg_beam: ld de,128
        or a
        sbc hl,de
        jr c,.wait
        ld a,(v_late)
        or a
        jr z,.now
        ld de,134                               ; line 262: too late for this frame
        or a
        sbc hl,de
        jr nc,.wait
        call upload_used
        call upload_covers
        xor a
        ld (v_late),a
.now:   call .new
        jr .rest
.new:   ld a,(v_to)
        ld (v_half),a
        call listof
        call attrs
        ld a,1
        ld (v_show),a
        ret
.rest:  call poll                               ; the original's time
        call rline
        ld de,(v_line)
        call since
        ld de,(v_total)
        or a
        sbc hl,de
!neg_time: jr c,.rest
        ld hl,(v_next)                          ; a turn in the last pass falls behind the wait
.turn:  ld a,(hl)
        inc hl
        inc a
        call nz,flip
        jr nz,.turn
        nextreg 0x50,0xFF
        nextreg 0x53,PG_3
        xor a
        ld (SITE_LOCAL_VAR_PITCH),a
        ld a,(v_flips)                          ; R: 9 a flip
        ld c,a
        add a,a
        add a,a
        add a,a
        add a,c
        add a,R_COPY
        call hlib_r_set
        ; the registers as the copier's last line leaves them
        HLIB_SPEED_OUT_A v_speed
        ld a,(v_iyh)
        ld iyh,a
        ld a,(SITE_LOCAL_VAR_SPEAKER)
        ld iyl,a
        ld hl,(SITE_LOCAL_VAR_LASTLINE+8)
        push hl
        pop af
        ex af,af'
        exx
        ld bc,(SITE_LOCAL_VAR_LASTLINE+2)
        ld de,(SITE_LOCAL_VAR_LASTLINE+4)
        ld hl,SITE_LOCAL_VAR_BUFFER + 0x102   ; not-address: how far on
        exx
        ld bc,(SITE_LOCAL_VAR_LASTLINE+10)
        ld de,(SITE_LOCAL_VAR_LASTLINE+12)
        ld ix,(SITE_LOCAL_VAR_LASTLINE+6)
        ld hl,0x4810                            ; not-address: what the copier's own HL ends with
        ld a,(HLIB_V_R+1)
        ld r,a
        xor a
        ld a,iyl
        ld sp,(v_sp)
        jp x_ret

; the view: 128 lines of 27 bytes
copy:   ld b,0                                  ; line
.line:  ld a,b
        and 3
        call z,poll
        push bc
        ld a,b
        and 15
        or SITE_LOCAL_VAR_BUFFER >> 8
        ld h,a
        ld a,b
        and 0x70
        add a,a
        add a,2
        ld l,a
        ld a,b
        rlca
        rlca
        and 0xE0
        add a,2
        ld e,a
        ld a,b
        and 7
        ld d,a
        ld a,b
        rrca
        rrca
        rrca
        and 0x18
        or d
        or HW_SCREEN >> 8
        ld d,a
        DUP 27
        ldi
        EDUP
        pop bc
        inc b
        bit 7,b
        jr z,.line
        ret

; the attributes at HL into all 128 sprites
attrs:  ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld d,5
.a:     ld bc,0x8057                            ; not-address: 128 bytes, port
        otir
        call poll
        dec d
        jr nz,.a
        ret

; the copier's 32 passes: when the speaker turns (lines from the start), how long it all takes, IYh behind it
times:  ld hl,(v_line)
        ld de,63                                ; lines from the interrupt to the view
        add hl,de
        ld de,311                               ; not-address: lines of a 128K frame
        or a
        sbc hl,de
        jr nc,.w
        add hl,de
.w:     srl h
        rr l
        ld a,l
        rrca
        rrca
        rrca
        and 31
        ld e,a
        ld d,0
        ld hl,lasts
        add hl,de
        ld l,(hl)
        ld h,0
        inc h                                   ; half lines, over 256
        ld (v_whole),hl
        ld ix,sched
        xor a
        ld (v_flips),a
        ld a,(SITE_LOCAL_VAR_PITCH)
        ld b,a
        ld e,a                                  ; E = the reload value
        ld c,1
        ld hl,(v_whole)
.pass:  dec b
        jr nz,.no
        ld b,e
        ld a,h                                  ; HL = pass x half lines of the whole: / 64 = lines
        push hl
        add hl,hl
        add hl,hl
!neg_pitch: ld a,h
        pop hl
        ld (ix+0),a
        inc ix
        ld a,(v_flips)
        inc a
        ld (v_flips),a
.no:    ld a,c
        cp 16
        jr nz,.half
        ld e,0                                  ; the game clears it after the first half
.half:  push de
        ld de,(v_whole)
        add hl,de
        pop de
        inc c
        ld a,c
        cp 33                                   ; not-address: passes + 1
        jr c,.pass
        ld (ix+0),0xFF
        ld a,b
        ld (v_iyh),a
        ld hl,sched
        ld (v_next),hl
        ld hl,(v_whole)
        srl h
        rr l
        ld a,(v_flips)                          ; 52 T each
        srl a
        srl a
        ld e,a
        ld d,0
        add hl,de
        ld de,-SPENT
        add hl,de
        ld (v_total),hl
        ld a,(v_flips)
        ld (v_sound),a
        ret

; is a turn of the speaker due? Keeps all registers
poll:   push af
        ld a,(v_sound)
        or a
        jr z,.idle
        push bc
        push de
        push hl
        call rline
        ld de,(v_line)
        call since
        ld a,h
        or a
        jr nz,.all
        ld de,(v_next)
        ld a,(de)
        cp 0xFF                                 ; not-address: no more
        jr z,.last
        ld b,a
        ld a,l
        cp b
        jr c,.all
        inc de
        ld (v_next),de
        call flip
.all:   pop hl
        pop de
        pop bc
.idle:  pop af
        ret
.last:  xor a
        ld (v_sound),a
        jr .all

; the speaker turns. AF lost, NZ
flip:   ld a,(SITE_LOCAL_VAR_SPEAKER)
!neg_sound: xor 0x18
        ld (SITE_LOCAL_VAR_SPEAKER),a
        and 0x18
        out (HW_PORT_ULA),a
        ld a,1
        or a
        ret

; =============================== the sign and the energy box ===============================
; they stand in front of the figures: 8 sprites with their own dots and colours, taken from the buffer
covers: nextreg 0x50,PG_META
        ld a,(v_to)
        call listof
        ld de,NCOVER * 5 + 3
        add hl,de
        ld a,(SITE_LOCAL_VAR_SIGNSTEP)          ; every time the sign is drawn its ends take a step (its flags may be younger)
        ld b,a
        ld a,(v_ends)
        sub b
        ld (v_sign),a
        ld a,b
        ld (v_ends),a
        ld a,(v_sign)
        ld de,5
        ld b,5
.sg:    res 7,(hl)
        or a
        jr z,.dark
!neg_sign: set 7,(hl)
.dark:  add hl,de
        djnz .sg
        ld b,3
.bx:
!neg_box: set 7,(hl)
        add hl,de
        djnz .bx
        ld a,(v_sign)
        or a
        call nz,sign
        ld ix,opaque + 5 * 32
        ld de,0x0016                            ; not-address: row 0, column 22
        ld hl,COVER + 5 * 128
        ld b,3
        jr cov
sign:   call signmask
        ld ix,opaque
        ld de,0x0003                            ; not-address: row 0, column 3
        ld hl,COVER
        ld b,5
; B patterns at HL from column E on, 16 lines from line 4; IX = which dots
cov:    push bc
        push de
        ld a,4
.line:  call .byte
        inc e
        call .byte
        dec e
        bit 0,a
        call nz,poll
        inc a
        cp 20
        jr c,.line
        pop de
        inc e
        inc e
        pop bc
        djnz cov
        ret
; the 8 dots of line A, column E -> 4 bytes at HL
.byte:  push af
        push de
        ld c,(ix+0)
        inc ix
        inc c
        dec c
        jr nz,.some
        xor a
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        pop de
        pop af
        ret
.some:  push hl
        ld d,a
        and 0x18                                ; the colour cell
        add a,a
        add a,a
        or e
        ld l,a
        ld h,HW_ATTR >> 8
        ld a,(v_cell)
        cp (hl)
        ld h,(hl)
        call nz,.cell
        ld a,d
        and 15
        or SITE_LOCAL_VAR_BUFFER >> 8
        ld h,a
        ld a,d
        and 0x10
        add a,a
        or e
        ld l,a
        ld a,(hl)
        ld b,a
        and c
        ld d,a                                  ; the dots with ink
        ld a,b
        cpl
        and c
        ld e,a                                  ; those without
        exx
        pop hl
        exx
        ld bc,(v_inks)                          ; two colours, for the right dot and for the left
        ld h,b
        ld l,c
        ld a,b
        swapnib
        ld h,a
        ld a,c
        swapnib
        ld l,a
        DUP 4
        xor a
        sla d
        jr nc,$+3
        ld a,h
        sla e
        jr nc,$+3
        ld a,l
        sla d
        jr nc,$+3
        or b
        sla e
        jr nc,$+3
        or c
        exx
        ld (hl),a
        inc hl
        exx
        EDUP
        exx
        push hl
        exx
        pop hl
        pop de
        pop af
        ret
; H = the colours of a cell -> v_inks
.cell:  ld a,h
        ld (v_cell),a
        call .entry
        ld (v_inks+1),a
        ld a,h
        rrca
        rrca
        rrca
        and 7
        ld l,a
        ld a,h
        and 0x40
        or l
        call .entry
        ld (v_inks),a
        ret
; A = ink bits and bright (bit 6) -> its entry of the last palette row (8 = black)
.entry: ld l,a
        and 7
        jr z,.black
        bit 6,l
        ret z
        or 8
        ret
.black: ld a,8
        ret

; the dots of the sign: what its own masks clear or set
signmask:
        ld hl,opaque
        ld de,opaque + 1
        ld bc,5 * 32 - 1
        ld (hl),0
        ldir
        ld a,(SITE_LOCAL_VAR_SIGNFLASH)         ; the game turned it: bit 7: no letters this time
        rlca
        jr c,.ends
        ld hl,SITE_LOCAL_VAR_SIGNTEXT
        ld a,(v_text)
        or a
        jr nz,.text
        ld hl,SITE_LOCAL_VAR_SIGNTEXT2
.text:  ld c,14                                 ; lines 14 to 7
.tl:    ld b,6
        ld e,5                                  ; column
.tw:    call .word
        inc hl
        inc hl
        inc e
        djnz .tw
        call poll
        dec c
        ld a,c
        cp 6
        jr nz,.tl
.ends:  ld a,(SITE_LOCAL_VAR_SIGNSTEP)
        srl a
        swapnib
        ld e,a
        ld d,0
        ld hl,SITE_LOCAL_VAR_SIGNENDS
        add hl,de
        ld c,14
.el:    ld e,12                                 ; both columns
        call .word
        ld e,3
        call .word
        inc hl
        inc hl
        dec c
        ld a,c
        cp 6
        jr nz,.el
        ret
; HL = mask, dots; line C, column E: its dots into the table. Keeps all but A
.word:  push hl
        push de
        ld a,(hl)
        cpl
        inc hl
        or (hl)
        push af
        ld a,e
        sub 3
        ld e,a
        and 0x0E                                ; 32 bytes a pattern of two columns, two a line
        swapnib
        ld l,a
        ld a,e
        and 1
        add a,l
        ld l,a
        ld a,c
        sub 4
        add a,a
        add a,l
        ld l,a
        ld h,0
        ld de,opaque
        add hl,de
        pop af
        ld (hl),a
        pop de
        pop hl
        ret

upload_covers:
        ld hl,COVER
        ld b,8
        ld a,(v_to)
        rrca
        rrca
        or FIGSLOTS
.c:     push bc
        push af
        call send                               ; HL goes on
        pop af
        inc a
        pop bc
        call poll
        djnz .c
        ret

; =============================== the view melts or wipes ===============================
; a pattern of its own for every sprite; v_fx: 1 the figures go, 2 they come. A = v_fx
prepare: ld (v_fx),a
        xor a
        ld (v_sound),a
        ld (v_pend),a
        ld (v_ndirty),a
        ld a,1
        ld (v_late),a                           ; both halves of the patterns are in use from now on
        ld (v_show),a
        ld hl,DIRTY
        ld de,DIRTY+1
        ld bc,127
        ld (hl),0
        ldir
        call empty
        ld a,(v_fx)
        dec a
        jr z,.shown
        ld a,(v_to)                             ; the list just made
        ld (v_half),a
.shown: ld a,(v_half)
        call listof
        ld (v_at),hl
        push hl
        pop ix
        ld c,0
.s:     push bc
        call tick
        pop bc
        bit 7,(ix+3)
        jp z,.next
        push bc
        ld a,c
        cp NCOVER
        jr c,.fig
        sub NCOVER                              ; a cover
        ld h,a
        ld l,0
        srl h
        rr l
        ld de,COVER | LIBAT
        add hl,de
        nextreg 0x53,PG_META
        jr .src
.fig:   ld hl,(v_at)
        ld de,TILES
        add hl,de
        ld e,c
        ld d,0
        add hl,de
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        call libpage
.src:   push hl                                 ; into FULL, slot 0
        ld a,c
        rlca
        rlca
        and 1
        add a,PG_FULL
        nextreg 0x50,a
        ld a,c
        call place3
        res 6,h                                 ; the same place in slot 0
        res 5,h
        ld d,h
        ld e,l
        pop hl
        push de
        ld bc,128
        ldir
        pop hl                                  ; FULL -> CUR, or nothing
        pop bc
        push bc
        ld a,c
        rlca
        rlca
        and 1
        add a,PG_CUR
        nextreg 0x53,a
        ld a,h
        or LIBAT >> 8
        ld d,a
        ld e,l
        ld a,(v_fx)
        dec a
        jr z,.whole
        ld h,d
        ld l,e
        inc de
        ld (hl),0
        ld bc,127
        ldir
        jr .rows
.whole: ld bc,128
        ldir
.rows:  pop bc                                  ; the rows of 8 lines it reaches into
        ld a,(ix+2)                             ; minus half its left dot, for the melt's pieces
        rrca
        ld a,(ix+0)
        rra
        neg
        ld l,c
        ld h,SX >> 8
        ld (hl),a
        ld a,(ix+1)
        sub 32
        ld b,a                                  ; its top line, negative above the view
        sra a
        sra a
        sra a
        ld e,a
        ld a,b
        add a,15
        bit 7,b
        jr z,.in
        or a
        jp m,.next
.in:    rrca
        rrca
        rrca
        and 15
        sub e
        inc a
        ld b,a
.row:   bit 7,e
        jr nz,.above
        ld a,e
        cp 16
        jr nc,.next
        push de
        rrca
        rrca
        ld d,a
        and 0xC0
        ld l,a
        ld a,d
        and 3
        add a,BUCKET >> 8
        ld h,a
        ld a,(hl)
        cp 63
        jr nc,.full
        inc (hl)
        ld e,(hl)
        ld d,0
        add hl,de
        ld (hl),c
.full:  pop de
.above: inc e
        djnz .row
.next:  ld de,5
        add ix,de
        inc c
        bit 7,c
        jp z,.s
        ; into sprite memory below the view, then all attributes
.beam:  call tick
        ld hl,(v_last)
        ld de,128
        or a
        sbc hl,de
        jr c,.beam
        ld de,12
        or a
        sbc hl,de
        jr nc,.beam
        ld ix,(v_at)
        ld c,0
.up:    bit 7,(ix+3)
        jr z,.nu
        push bc
        ld a,c
        call curof
        call send
        pop bc
.nu:    ld de,5
        add ix,de
        inc c
        bit 7,c
        jr z,.up
        ld hl,(v_at)
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld c,0x57
        ld e,0
.at:    outi
        outi
        outi
        ld a,(hl)
        and 0x80
        ld d,a
        ld a,e
        srl a
        or 0x40
        or d
        out (c),a
        inc hl
        inc hl
        ld a,e
        and 1
        rrca
        rrca
        or 0x80
        out (c),a
        inc e
        bit 7,e
        jr z,.at
        ret

; no sprite in any row of 8 lines
empty:  ld hl,BUCKET
        ld de,64
        ld b,16
.b:     ld (hl),0
        add hl,de
        djnz .b
        ret

; A = sprite -> HL = its bytes in CUR (slot 3), A kept
curof:  push af
        rlca
        rlca
        and 1
        add a,PG_CUR
        nextreg 0x53,a
        pop af
        push af
        call place3
        pop af
        ret

; all sprites off
off:    xor a
        ld (v_show),a
        ld (v_fx),a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ret

; the changed patterns into sprite memory. AF, BC, DE, HL lost
flush:  ld a,(v_ndirty)
        or a
        ret z
        ld b,a
        ld hl,dirties
.d:     ld a,(hl)
        inc hl
        push hl
        push bc
        ld h,DIRTY >> 8
        ld l,a
        set 7,l
        ld (hl),0
        call curof
        call send
        pop bc
        pop hl
        djnz .d
        xor a
        ld (v_ndirty),a
        ret

; sprite A has changed; HL kept
mark:   push hl
        ld h,DIRTY >> 8
        ld l,a
        set 7,l
        inc (hl)
        dec (hl)
        jr nz,.was
        inc (hl)
        ld hl,v_ndirty
        ld e,(hl)
        inc (hl)
        ld d,0
        ld hl,dirties
        add hl,de
        ld (hl),a
.was:   pop hl
        ret

; line A: HL = its bucket
bucket: rrca
        rrca
        rrca
        and 15
        rrca
        rrca
        ld h,a
        and 0xC0
        ld l,a
        ld a,h
        and 3
        add a,BUCKET >> 8
        ld h,a
        ret

; A = sprite -> IX = its attributes
attrof: ld l,a
        ld h,0
        ld e,l
        ld d,h
        add hl,hl
        add hl,hl
        add hl,de
        ld de,(v_at)
        add hl,de
        push hl
        pop ix
        ret

; the line v_y of the view: its 8 bytes in every sprite there go or come
line:   ld a,(v_y)
        call bucket
        ld b,(hl)
        inc b
        dec b
        ret z
.n:     inc hl
        push hl
        push bc
        ld a,(hl)
        ld (v_s),a
        call attrof
        ld a,(v_y)
        add a,32
        sub (ix+1)
        cp 16
        jr nc,.skip
        add a,a
        add a,a
        add a,a
        ld e,a
        ld a,(v_s)
        call pair3
        ld a,(v_fx)
        dec a
        jr z,.go
        ld bc,8
        ex de,hl
        ldir
        jr .done
.go:    ld b,8
.z:     ld (hl),a
        inc hl
        djnz .z
.done:  ld a,(v_s)
        call mark
.skip:  pop bc
        pop hl
        djnz .n
        ret

; A = sprite, E = byte of its pattern -> HL = in CUR (slot 3), DE = the same in FULL (slot 0)
pair3:  ld c,a
        rlca
        rlca
        and 1
        ld b,a
        add a,PG_CUR
        nextreg 0x53,a
        ld a,b
        add a,PG_FULL
        nextreg 0x50,a
        ld a,c
        call place3
        ld a,l
        or e
        ld l,a
        ld e,a
        ld a,h
        and 0x1F
        ld d,a
        ret

; the piece at HL (screen), B = its 4 dots of the byte: in every sprite there. Keeps all registers
piece:  push af
        push bc
        push de
        push hl
        push ix
        ld a,l                                  ; its line
        rrca
        rrca
        and 0x38
        ld c,a
        ld a,h
        and 7
        or c
        ld c,a
        ld a,h
        and 0x18
        add a,a
        add a,a
        add a,a
        or c
        ld (v_y),a
        ld a,l                                  ; its left dot as a sprite's
        and 31
        add a,4
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        bit 0,b
        jr z,.left
        ld a,l
        or 4
        ld l,a
.left:  srl h                                   ; half of it and one more
        rr l
        ld c,l
        inc c
        ld a,(v_y)
        call bucket
        ld a,(hl)
        or a
        jr z,.none
        ld b,a
        ld d,SX >> 8
.n:     inc l
        ld e,(hl)                               ; a sprite of these 8 lines: does it reach across the 4 dots?
        ld a,(de)
        add a,c
        cp 9
        call c,.hit
        djnz .n
        jr .none
.hit:   push hl
        push de
        push bc
        dec a
        ld (v_x),a
        ld a,e
        ld (v_s),a
        call attrof
        ld a,(v_y)
        add a,32
        sub (ix+1)
        cp 16
        jr nc,.skip
        add a,a
        add a,a
        add a,a
        ld c,a                                  ; the row in the pattern
        ld a,(v_x)                              ; bytes -1 to 7
        ld b,a
        bit 3,(ix+2)
        jr z,.plain
        ld a,6                                  ; mirrored: this byte and the next are 7 - b and 6 - b
        sub b
        ld b,a
.plain: call .byte
        inc b
        call .byte
.skip:  pop bc
        pop de
        pop hl
        ret
.none:  pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret
; byte B (0-7, else nothing) of the row C
.byte:  ld a,b
        cp 8
        ret nc
        push bc
        or c
        ld e,a
        ld a,(v_s)
        call pair3
        ld a,(v_fx)
        dec a
        jr z,.gone
        ld a,(de)
.gone:  ld (hl),a
        ld a,(v_s)
        call mark
        pop bc
        ret

; CALL 0x9E0A in the doors: the view goes / comes line by line
h_out:  ENTER
        call rline
        ld (v_last),hl
        ld a,1
        ld hl,v_show
        bit 0,(hl)
        call nz,prepare
        jr wiped
h_in:   ENTER
        call rline
        ld (v_last),hl
        ld a,(v_to)
        ld (v_half),a
        call covers
        ld a,2
        call prepare
wiped:  ld a,128
        ld (v_left),a
        nextreg 0x50,0xFF
        nextreg 0x53,PG_3
        ld a,R_WIPE
        call hlib_r_set
        LEAVE
        jp x_wipe

; CALL 0x9E62: HL = a line of the buffer
h_line: ENTER
        ld a,(v_fx)
        or a
        jr z,.out
        ld hl,(HSTACK-8)                        ; HL as the game had it: ENTER's fourth push
        ld a,l
        and 0xE0
        rrca
        ld c,a
        ld a,h
        and 15
        or c
        ld (v_y),a
!neg_line: call line
        call flush
        ld hl,v_left
        dec (hl)
        jr nz,.out
        ld a,(v_fx)
        dec a
        call z,off
        xor a
        ld (v_fx),a
.out:   nextreg 0x50,0xFF
        nextreg 0x53,PG_3
        ld a,R_LINE
        call hlib_r_set
        LEAVE
        jp x_line

; 0xA02D, before the melt's 8,192 pieces: the loop runs here, in the game's time, and takes the figures along
h_melt: ENTER
        call rline
        ld (v_last),hl
        ld hl,MELT_LEAD
        ld (v_debt),hl
        ld a,(v_pend)
        or a
        ld a,1
        jr z,.go
        call nocover                            ; the first copy puts the energy box up, not the melt
        ld a,2
        jr .fig
.go:    ld a,(v_show)
        or a
        ld a,1
        jr nz,.fig
        ld (v_fx),a                             ; no figures: the loop alone
        call empty
        jr .set
.fig:   call prepare
.set:   nextreg 0x50,0xFF
        nextreg 0x53,PG_3
        ld a,iyl
        or a
        ld a,STEP_ALL
        ld c,R_MELT_ALL
        jr nz,.view
        ld a,iyh
        cp 0x16
        ld a,STEP_ALL
        jr nz,.all
        ld a,STEP_LEFT
        jr .all
.view:  ld a,STEP_VIEW
        ld c,R_MELT_VIEW
.all:   ld (v_step),a
        ld a,c
        call hlib_r_set
        exx                                     ; the game's registers for its own way through the pieces
        pop hl
        pop de
        pop bc
        exx
        pop af
        ex af,af'
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
.loop:  ld h,0x20                               ; not-address: 0x2000 pieces, a byte of it each time round as in the game
        exx
.piece: ld hl,(SITE_LOCAL_VAR_SEED)             ; 0xA030-0xA05C: the next place
        inc hl
        ld e,l
        ld d,h
        DUP 5
        add hl,hl
        add hl,hl
        add hl,de
        EDUP
        ld e,l
        ld d,h
        DUP 5
        add hl,hl
        add hl,hl
        add hl,de
        EDUP
        ld a,h
        and 0x1F
        ld h,a
        ld (SITE_LOCAL_VAR_SEED),hl
        ld a,l
        rra
        ex af,af'
        rr h
        rr l
        ex de,hl
        ld a,e
        and 0x1F
        cp iyl
        jr c,.not
        cp iyh
        jr nc,.not
        set 7,d
        ex de,hl
        ld d,0x40                               ; not-address: high byte of the screen
        ld a,l
        and 0x1F
        ld e,a
        ld a,l
        and 0xE0
        rla
        jr nc,.up
        set 3,d
.up:    add a,e
        ld e,a
        ld a,h
        and 7
        add a,d
        ld d,a
        bit 3,h
        jr z,.top
        ld a,e
        add a,0x20
        ld e,a
.top:   ex de,hl
        ex af,af'
        ld a,0x0F
        jr nc,.odd
        cpl
.odd:   ld b,a
        cpl
        and (hl)
        ld c,a
        ld a,(de)
        and b
        or c
        ld (hl),a
!neg_piece: call piece
.not:   call pace
        exx
        dec hl
        ld a,h
        or l
        jr z,.done
        exx
        jp .piece
.done:  exx
        push hl
        push de
        push bc
        push af
        ld a,(v_fx)
        dec a
        push af
        call nz,flush_all
        pop af
        call z,off
        xor a
        ld (v_fx),a
        nextreg 0x50,0xFF
        nextreg 0x53,PG_3
        pop af
        pop bc
        pop de
        pop hl
        exx
        push af
        HLIB_SPEED_OUT_A v_speed
        ld a,(HLIB_V_R+1)
        ld r,a
        pop af
        ld sp,(v_sp)
        jp x_ret

; after a piece: the time the game's loop takes, and below the view the patterns that changed. Keeps all but AF
pace:   push af
        push bc
        push de
        push hl
        ld a,(v_step)                           ; lines a piece: 2 and v_step / 256
        ld hl,v_frac
        add a,(hl)
        ld (hl),a
        ld hl,(v_debt)
        ld de,2
        adc hl,de
        ld (v_debt),hl
pace_w: call tick
        ld hl,(v_last)
        ld de,128
        or a
        sbc hl,de
        ld a,h
        rlca
        jr c,pace_up
        ld a,(v_sent)
        or a
        jr nz,pace_on
        inc a
        ld (v_sent),a
        call flush
v_look: jr pace_on                                ; (the verifier looks here: every changed pattern is out)
pace_up: xor a
        ld (v_sent),a
pace_on: ld hl,(v_debt)
        ld a,h
        or a
        jp m,pace_out
        or l
!neg_pace: jr nz,pace_w
pace_out: pop hl
        pop de
        pop bc
        pop af
        ret

; the lines since the last look are paid off v_debt. AF, BC, DE, HL lost
tick:   call rline
        ld de,(v_last)
        ld (v_last),hl
        call since
        ex de,hl
        ld hl,(v_debt)
        or a
        sbc hl,de
        ld (v_debt),hl
        ret

; the last patterns that changed, below the view as all others
flush_all:
        ld a,(v_ndirty)
        or a
        ret z
.b:     call rline
        ld de,128
        or a
        sbc hl,de
        jr c,.b
        ld de,140                               ; line 268: too late for this frame
        or a
        sbc hl,de
        jr nc,.b
        push ix
        call flush
        pop ix
        ret

; the covers of the list in hand off
nocover: ld a,(v_to)
        call listof
        ld de,NCOVER * 5 + 3
        add hl,de
        ld de,5
        ld b,8
.o:     res 7,(hl)
        add hl,de
        djnz .o
        ret

enter:  ld (v_sp),sp
        ld sp,HSTACK
        push af
        ld a,r
        ld (HLIB_V_R),a
        push bc
        push de
        push hl
        push ix
        push iy
        ex af,af'
        push af
        ex af,af'
        exx
        push bc
        push de
        push hl
        exx
        HLIB_SPEED_IN_ABC v_speed
        ld hl,(v_sp)
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (v_sp),hl
        ex de,hl
        jp (hl)
leave:  pop hl
        ld (.go+1),hl
        HLIB_SPEED_OUT_A v_speed
        exx
        pop hl
        pop de
        pop bc
        exx
        pop af
        ex af,af'
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        ld a,(HLIB_V_R+1)
        ld r,a
        pop af
        ld sp,(v_sp)
.go:    jp 0

rline:  ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        and 1
        ld h,a
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in l,(c)
        dec b
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        and 1
        cp h
        jr nz,rline
        ret

; HL = the line now, DE = an earlier line -> HL = the lines between them
since:  or a
        sbc hl,de
        ret nc
        ld de,311                               ; not-address: lines of a 128K frame
        add hl,de
        ret

        INCLUDE "lib/hlib_r.asm"

; how long the game's copy takes by the line it starts at (steps of 8, line 0 = 63 lines above the view): half lines over 256
lasts:  db 244,244,244,243,240,238,234,232,229,227,227,227,230,232,236,240,244,248,252,255,255,255,255,255,255,255,255,255,255,255,255,255

r_hl:   dw 0
r_ret:  dw 0
r_line: dw 0                                    ; the raster line the drawer began at
r_r:    db 0
r_own:  db 0                                    ; the speed the player runs at
v_sp:   dw 0
HLIB_V_R: db 0, 0, 0
v_speed: db 0
v_line: dw 0
v_last: dw 0
v_debt: dw 0
v_whole: dw 0
v_total: dw 0
v_next: dw 0
v_at:   dw 0
v_tiles: dw 0
v_tile: dw 0
v_x:    db 0
v_y:    db 0
v_s:    db 0
v_wide: db 0
v_n:    db 0
v_used: db 0                                    ; tiles that have a slot
v_half: db 0                                    ; the list on show
v_to:   db 1                                    ; the list in hand
v_count: db 0, 0
v_late: db 0                                    ; both halves of the patterns are in use: the next ones wait for the border
v_pend: db 0                                    ; a list waits for the view to come
v_show: db 0                                    ; sprites are on show
v_fx:   db 0
v_ndirty: db 0
v_left: db 0
v_sound: db 0
v_flips: db 0
v_iyh:  db 0
v_sign: db 0
v_ends: db 0
v_text: db 0
v_cell: db 0
v_inks: dw 0x0808
v_step: db 0
v_frac: db 0
v_sent: db 0
v_legs: ds 23,GUNMAN
code_end:
        ASSERT code_end <= SX

; =============================== the loader stub's own setup ===============================
        ORG 0xD000                              ; not-address: the loader stub's own setup origin
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x4B,0
        nextreg 0x40,0
        ld hl,pal
        ld b,0
.p:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .p
        nextreg 0x43,0x00
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2
        nextreg 0x19,16                         ; the view: columns 2-28, lines 0-127
        nextreg 0x19,231
        nextreg 0x19,0
        nextreg 0x19,127
        nextreg 0x15,0x01
        ret
pal:    ds 512
setup_end:

        SAVEBIN "robocop2_stub.bin",STUBS,stubs_end-STUBS
        SAVEBIN "robocop2_code.bin",code,code_end-code
        SAVEBIN "robocop2_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above
