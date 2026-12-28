; Hyper Sports (Imagine, 1985, 48K) - every moving figure as hardware sprites from ready-made pictures.
; Facts and decisions: games/hyper_sports.md; sites: docs/sites/hyper_sports.json; engine: nexclash/hyper_sports.py.
;
; Each hook stands at the CALL (or JP) that draws one figure, shows that figure's picture and goes on to the game's own
; draw, so the screen memory stays the original's. The pictures (16 x 16 4-bit tiles, the 1-pixel margin included) lie in
; pages of the .nex; a figure's new picture goes to the half of its patterns that is not on show.
; Hooks: alt ROM image 1; interrupts on; IX, IY and the alternate registers untouched (the IM 2 handler reads the
; interrupted IX / IY); 28 MHz inside, the caller's speed back; R left as the original leaves it (card patch.preserve-r).
; Slot 0 shows the engine's pages while a hook runs (the handler never reads below 0x2000), the ROM otherwise.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

TAB     EQU 40                  ; not-address: Next page of the tables and variables (the engine's TAB_PAGE)
PARTPG  EQU 41                  ; not-address: Next page of the weightlifter's parts (PART_PAGE)
SPRP    EQU 0x57                ; not-address: sprite attribute port
PATP    EQU 0x5B                ; not-address: sprite pattern port
SLOTP   EQU 0x303B              ; not-address: sprite / pattern select port
R_J     EQU 123                 ; not-address: R's correction at a CALL / JP site
R_D     EQU 122                 ; not-address: the same where the hook runs the displaced instruction
; figures (slots): 0-3 swimmers by lane, 4-10 skeet objects, then:
S_SKEET EQU 4                   ; not-address: engine constant
S_BOARD EQU 11                  ; not-address: engine constant
S_HORSE EQU 12                  ; not-address: engine constant
S_VAULT EQU 13                  ; not-address: engine constant
S_JUDGE EQU 14                  ; not-address: engine constant
S_CRAWL EQU 15                  ; not-address: engine constant
S_JUMP  EQU 16                  ; not-address: engine constant
S_TARG  EQU 17                  ; not-address: engine constant
S_ARROW EQU 18                  ; not-address: engine constant
S_WALK  EQU 19                  ; not-address: engine constant
S_HOUSE EQU 20                  ; not-address: the two trap houses, in front of the clays
NSLOT   EQU 22                  ; not-address: engine constant
; the table page, seen at 0x0000
T_SLOT  EQU 0                   ; not-address: 8 bytes a slot: first sprite, most sprites, first pattern, palette, picture, half, shown, 0
V       EQU 0xB0                ; not-address: variables of the engine
v_x     EQU V                   ; not-address: engine constant
v_y     EQU V+2                 ; not-address: engine constant
v_pic   EQU V+3                 ; not-address: engine constant
v_sl    EQU V+4                 ; not-address: engine constant
v_n     EQU V+6                 ; not-address: engine constant
v_p     EQU V+7                 ; not-address: engine constant
v_pal   EQU V+8                 ; not-address: engine constant
v_lift  EQU V+9                 ; not-address: the parts are in pattern memory
v_cnt   EQU V+10                ; not-address: engine constant
v_was   EQU V+11                ; not-address: engine constant
v_i     EQU V+12                ; not-address: engine constant
v_r     EQU V+14                ; not-address: engine constant
TP      EQU 0xC0                ; not-address: pointers to the lists of graphics (first picture number, then addresses)
TP_SK   EQU TP                  ; not-address: engine constant
TP_ATH  EQU TP+2                ; not-address: engine constant
TP_HORSE EQU TP+4               ; not-address: engine constant
TP_BOARD EQU TP+6               ; not-address: engine constant
TP_JUDGE EQU TP+8               ; not-address: engine constant
TP_CRAWL EQU TP+10              ; not-address: engine constant
TP_ARROW EQU TP+12              ; not-address: engine constant
TP_WALK EQU TP+14               ; not-address: engine constant
C_TARG  EQU TP+16               ; not-address: number of the whole target's picture
C_TOP   EQU TP+17               ; not-address: of the target without its first row, less 1
C_HOUSE EQU TP+22               ; not-address: number of the left trap house's picture
C_LIFT  EQU TP+18               ; not-address: first sprite, first pattern, patterns, palette of the weightlifter
v_dark  EQU TP+24               ; not-address: the play area is dark: sprites off until the new screen
T_PICL  EQU 0x100               ; not-address: engine constant
T_PART  EQU 0x300               ; not-address: 16 bytes a part: tiles, first pattern, then x, y of each

        MACRO R_KEEP k
        push af
        ld a,r
        push bc
        ld b,a
        add a,k
        and 0x7F
        ld c,a
        ld a,b
        and 0x80
        or c
        pop bc
        push af
        ENDM
; in the hook: SP+0 speed, +2 HL, +4 DE, +6 BC, +8 R, +10 F, +11 A; HL and DE as the caller had them
        MACRO ENTER k
        R_KEEP k
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        nextreg 0x50,TAB
        ENDM
        MACRO LEAVE
        nextreg 0x50,0xFF
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        ld r,a
        pop af
        ENDM

        ORG 0x2E00              ; not-address: ROM calculator bytes the game never runs or reads (whole recording)
; ---- swimming: CALL local.jp.block, A = frame, D = lane line, E = x ----
h_swim: ENTER R_J
        ld hl,11
        add hl,sp
        ld a,(hl)
        cp 3                    ; frames 3-6 are signs
        jr c,.a
        cp 7
        jr c,sw_no
        sub 4
.a:     ld b,a
        ld a,d
        sub 64
        jr c,sw_no
        rlca
        rlca
        rlca
        ld c,a                  ; the lane
        cp 4
        ld a,b
neg_sw: call c,show
sw_no:    LEAVE
        jp SITE_LOCAL_JP_SWIM

; ---- skeet: RES 5,(IX+2) after an object's erase and draw ----
h_skeet: ENTER R_D
        nextreg 0x15,1          ; the first sights show one frame before their range
        ld a,(v_dark)
        ld b,a
        ld a,(T_SLOT+8*S_HOUSE+6)
        or b
neg_ho: call z,houses
        push ix
        pop hl
        ld a,l
        ld hl,sktab
        ld bc,0x0700+S_SKEET    ; not-address: 7 objects
.s:     cp (hl)
        jr z,.f
        inc hl
        inc c
        djnz .s
        jr sk_no
.f:     bit 5,(ix+2)            ; not drawn this time
        jr z,sk_d
neg_skh: call hide
        jr sk_no
sk_d:     push bc
        ld bc,(TP_SK)
        ld hl,(SITE_LOCAL_SKEET_GRAPHIC+1)
        call find
        pop bc
        jr c,sk_no
        ld de,(SITE_LOCAL_SKEET_SCREEN+1)
        call scrxy
neg_sk: call show
sk_no:    LEAVE
        res 5,(ix+2)
        jp SITE_LOCAL_SKEET_DONE+4
houses: ld de,0x7800            ; not-address: place of a trap house
        ld a,(C_HOUSE)
        ld c,S_HOUSE
        push af
        call show
        pop af
        inc a
        ld de,0x78E8            ; not-address: place of a trap house
        ld c,S_HOUSE+1
        jp show
sktab:  db 0x30,0x3D,0x4A,0x57,0x14,0x22,0x29

; ---- vault and triple jump: CALL local.jp.or, HL graphic, DE screen address ----
h_vault: ENTER R_J
        ld bc,(TP_ATH)
        call find
        ld c,S_VAULT
        call scrxy
neg_at: call nc,show
        LEAVE
        jp SITE_LOCAL_JP_OR
h_jump: ENTER R_J
        ld bc,(TP_ATH)
        call find
        ld c,S_JUMP
        call scrxy
        call nc,show
        LEAVE
        jp SITE_LOCAL_JP_OR
h_horse: ENTER R_J
        ld bc,(TP_HORSE)
        call find
        ld bc,0x8400+S_HORSE    ; not-address: B = its line
        call nc,wrap
        LEAVE
        jp SITE_LOCAL_JP_OR
h_board: ENTER R_J
        ld bc,(TP_BOARD)
        call find
        ld bc,0x9800+S_BOARD    ; not-address: engine constant
        call nc,wrap
        LEAVE
        jp SITE_LOCAL_JP_OR
; a figure that leaves on the left: the game starts its row on the right edge, 8 lines up
wrap:   call scrxy
        call coord
        ld a,d
        cp b
        jr nc,wr_r
        ld hl,(v_x)
neg_wr: dec h                   ; 256 to the left
        ld (v_x),hl
        ld a,(v_y)
        add a,8
        ld (v_y),a
wr_r:     ld a,(v_pic)
        jp showx

; ---- figures copied with their left or right part left out: A = bytes shown, HL screen, the graphic in the copy's operand ----
h_horse2: ENTER R_J
        ld de,(SITE_LOCAL_SECOND_HORSE_COPY+1)
        ld bc,(TP_HORSE)
        ld a,6                  ; not-address: bytes a row
        call clip
        ld c,S_HORSE
        call c,hide
        call nc,showx
        LEAVE
        jp SITE_LOCAL_SECOND_HORSE_COPY
h_judge: ENTER R_J
        ld de,(SITE_LOCAL_JUDGE_COPY+1)
        ld bc,(TP_JUDGE)
        ld a,4                  ; not-address: bytes a row
        call clip
        ld c,S_JUDGE
neg_ju: call c,hide
        call nc,showx
        LEAVE
        jp SITE_LOCAL_JUDGE_COPY
; A = bytes a row, BC list, DE graphic (with the bytes left out), HL screen -> the place, A picture; carry: nothing to show
clip:   push hl
        ld hl,15                ; not-address: the caller's A above this routine's two words
        add hl,sp
        sub (hl)
        ld (v_cnt),a            ; bytes left out
        ld a,(hl)
        ld (v_i),a              ; bytes shown
        ld a,(bc)
        ld (v_n),a              ; the list's first picture
        pop hl
        ld a,l
        and 31
        ld a,(v_cnt)
        jr z,.left
        xor a                   ; the right edge cuts it: the graphic is whole
.left:  ex de,hl                ; HL graphic, DE screen
        push de
        ld e,a
        ld d,0
        or a
        sbc hl,de
        pop de
        ld (v_cnt),a
        call find
        ret c
        call scrxy
        call coord
        ld a,(v_cnt)
        add a,a
        add a,a
        add a,a
        ld e,a
        ld d,0
        ld hl,(v_x)
        or a
        sbc hl,de
        ld (v_x),hl
        ld a,(v_i)
        dec a
        jr nz,.in
        ld a,(v_cnt)
        or a
        jr z,.in                ; coming in on the right
        ld a,(v_pic)            ; one column left: in the first picture it is empty
        ld hl,v_n
        cp (hl)
        scf
        ret z
.in:    ld a,(v_pic)
        or a
        ret

; ---- the sand measurer: JP local.jp.copy, HL graphic, D line, E x ----
h_crawl: ENTER R_J
        ld bc,(TP_CRAWL)
        call find
        ld c,S_CRAWL
neg_cr: call nc,show
        LEAVE
        jp SITE_LOCAL_JP_COPY

; ---- athletes that stand: CALL local.jp.copy (HL graphic, D line, E x), and the triple jump's set-up list ----
h_stand: ENTER R_J
        ld bc,(TP_ATH)
        call find
        ld c,S_VAULT
neg_st: call nc,show
        LEAVE
        jp SITE_LOCAL_JP_COPY
h_setup: ENTER R_J
        push de
        ld de,SITE_LOCAL_SETUP_TABLE
        or a
        sbc hl,de
        pop de
        jr nz,.no
        ld hl,11
        add hl,sp
        ld a,(hl)
        cp 4                    ; not-address: the standing athlete's number
        jr nz,.no
        ld hl,SITE_LOCAL_GFX_READY
        ld bc,(TP_ATH)
        call find
        ld c,S_JUMP
        call show
.no:    LEAVE
        jp SITE_LOCAL_SWIM_DRAW

; ---- archery ----
h_arrow: ENTER R_J
        ld bc,(TP_ARROW)
        call find
        ld c,S_ARROW
neg_show: call nc,show
        LEAVE
        jp SITE_LOCAL_JP_BLOCK_OR
h_arrow_e: ENTER R_J
        ld c,S_ARROW
neg_hide: call hide
        LEAVE
        jp SITE_LOCAL_JP_BLOCK_ERASE
h_targ_e: ENTER R_J
        ld c,S_TARG
        call hide
        LEAVE
        jp SITE_LOCAL_JP_BLOCK_ERASE
h_targ: ENTER R_J
        ld a,l
        sub SITE_LOCAL_TARGET_GRAPHIC & 0xFF
        jr z,.b
        srl a                   ; its first rows cut off
        ld hl,C_TOP
        add a,(hl)
        jr .s
.b:     ld hl,6
        add hl,sp
        ld a,40                 ; not-address: its rows
        sub (hl)                ; its last rows cut off
        ld hl,C_TARG
        add a,(hl)
.s:     ld c,S_TARG
        call show
        LEAVE
        jp SITE_LOCAL_JP_BLOCK_OR

; ---- the jumping athlete between events: drawn inside the IM 2 handler. Slot 0 not on the ROM: another hook was
; interrupted (never seen): the picture waits for the next frame
h_walk: R_KEEP R_J
        push bc
        push de
        push hl
        ld bc,HW_PORT_NEXT_REG_SELECT
        in a,(c)
        push af                 ; the interrupted code's selection
        HLIB_SPEED_IN_SP
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x50
        out (c),a
        inc b
        in a,(c)
        inc a
        jr nz,wa_no
        nextreg 0x50,TAB
        ld bc,(TP_WALK)
        call find
        ld c,S_WALK
neg_wa: call nc,show
        nextreg 0x50,0xFF
wa_no:    HLIB_SPEED_OUT_SP
        pop af
        ld bc,HW_PORT_NEXT_REG_SELECT
        out (c),a
        pop hl
        pop de
        pop bc
        pop af
neg_r:  ld r,a
        pop af
        jp SITE_LOCAL_WALKER_DRAW

; ---- a new screen: every sprite hidden, the pictures in pattern memory forgotten ----
h_new:  ENTER R_D
        ld a,(v_dark)
        or a                    ; dark: the figures were taken away then, the ones there now belong to the new screen
neg_ha: call z,hideall
        xor a
        ld (v_dark),a
neg_on: nextreg 0x15,1
        LEAVE
        res 0,(iy+51)
        jp SITE_LOCAL_ATTR_SHOWN+4
; the play area or the whole screen about to be taken away: the figures go with it
h_clear: ENTER R_J
neg_cl: call dark
        LEAVE
        jp SITE_LOCAL_BOX_WIPE
h_box:  ENTER R_J
        call dark
        LEAVE
        jp SITE_LOCAL_JP_WIPE
dark:   ld a,1
        ld (v_dark),a
        nextreg 0x15,0          ; what the game draws from here on shows with its colours (h_new)
        jp hideall
; archery: the jumping athlete's place is painted green with black ink, then his dots go: his sprite covers them until then
h_wipe: call SITE_LOCAL_JP_WIPE
        ENTER R_D
        call hideall
        LEAVE
        ret
; the standing athlete wiped: the jumping one takes his place
h_gone_v: ENTER R_J
        ld c,S_VAULT
neg_go: call hide
        LEAVE
        jp SITE_LOCAL_JP_WIPE
h_gone_j: ENTER R_J
        ld c,S_JUMP
        call hide
        LEAVE
        jp SITE_LOCAL_JP_WIPE
hideall: ld bc,SLOTP
        xor a
        out (c),a
        ld b,128                ; not-address: sprites of the engine
        call none
        ld hl,T_SLOT+4
        ld de,6
        ld b,NSLOT
.s:     ld (hl),0xFF
        inc l
        inc l
        ld (hl),a
        add hl,de
        djnz .s
        ld (v_lift),a
        ld (v_was),a
        ret
; B sprites from the selected one on: hidden. A = 0 after
none:   xor a
.n:     out (SPRP),a
        out (SPRP),a
        out (SPRP),a
        out (SPRP),a
        djnz .n
        ret

; ---- the weightlifter: 13 parts (x, y, part) in their drawing order, each a sprite group at its own place ----
h_lift: ENTER R_D
neg_lf: call lift
        LEAVE
        ld de,SITE_LOCAL_LIFT_SCREEN
        jp SITE_LOCAL_LIFT_COPY+3
lift:   ld a,(v_lift)
        or a
        jr nz,.have
        inc a
        ld (v_lift),a
        ld a,(C_LIFT+2)
        add a,a
        add a,a
        ld d,a
        ld a,(C_LIFT+1)
        ld e,PARTPG
        ld hl,0                 ; not-address: the first byte of the parts' page
        call upload
.have:  ld a,(C_LIFT+3)
        ld (v_pal),a
        ld a,(C_LIFT)
        ld bc,SLOTP
        out (c),a
        xor a
        ld (v_cnt),a
        ld a,13                 ; not-address: parts of the engine
        ld (v_i),a
        ld hl,SITE_LOCAL_LIFT_RECORDS
.p:     ld a,(hl)
        inc hl
        add a,128               ; not-address: x 96 + 32
        ld (v_x),a
        ld a,0
        adc a,a
        ld (v_x+1),a
        ld a,(hl)
        inc hl
        cp 96                   ; below the picture
        jr nc,.skip
        add a,104               ; not-address: line 72 + 32
        ld (v_y),a
        ld a,(hl)
        cp 17*8                 ; not-address: parts there are
        jr nc,.skip
        inc hl
        ld (v_r),hl
        and 0xF8
        ld l,a
        ld h,0
        add hl,hl
        ld de,T_PART
        add hl,de
        ld b,(hl)
        ld a,(v_cnt)
        add a,b
        ld (v_cnt),a
        inc hl
        ld a,(hl)
        ld (v_p),a
        inc hl
        call tiles
        ld hl,(v_r)
        jr .n
.skip:  inc hl
.n:     ld a,(v_i)
        dec a
        ld (v_i),a
        jr nz,.p
        ld hl,v_was
        ld a,(v_cnt)
        ld b,(hl)
        ld (hl),a
        ld c,a
        ld a,b
        sub c
        ret z
        ret c
        ld b,a
        jp none

; ---- shared ----
; DE = a screen address -> D = line, E = x; carry and A kept
scrxy:  push af
        push bc
        ld a,e
        and 0xE0
        rrca
        rrca
        ld b,a
        ld a,e
        add a,a
        add a,a
        add a,a
        ld e,a
        ld a,d
        and 7
        or b
        ld b,a
        ld a,d
        and 0x18
        add a,a
        add a,a
        add a,a
        or b
        ld d,a
        pop bc
        pop af
        ret
; HL = a graphic, BC = its list -> A = picture, or carry; DE and HL kept, BC lost
find:   push de
        ld a,(bc)
        ld d,a
        inc bc
.l:     ld a,(bc)
        ld e,a
        inc bc
        ld a,(bc)
        inc bc
        or a
        jr z,.no
        cp h
        jr nz,.n
        ld a,e
        cp l
        jr z,.f
.n:     inc d
        jr .l
.f:     ld a,d
        pop de
        or a
        ret
.no:    pop de
        scf
        ret
; D line, E x, A picture -> v_x, v_y, v_pic
coord:  ld (v_pic),a
        ld a,d
neg_y:  add a,32
        ld (v_y),a
        ld a,e
        and 0xF8                ; the game's draws start at a byte
        ld l,a
        ld h,0
        push de
        ld de,32
        add hl,de
        pop de
        ld (v_x),hl
        ret

; C = slot, A = picture, D line, E x: shown
show:   call coord
        ld a,(v_pic)
; the place already in v_x, v_y
showx:  ld l,a
        ld (v_pic),a
        ld h,T_PICL >> 8
        ld e,(hl)
        inc h
        ld d,(hl)               ; DE = the picture's record: tiles, page, address, x and y of each
        ld a,(de)
        or a
        jp z,hide               ; nothing drawn in it
        ld a,c
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,T_SLOT >> 8
        ld (v_sl),hl
        inc l
        ld b,(hl)               ; most sprites
        inc l
        ld c,(hl)               ; first pattern
        inc l
        ld a,(hl)
        ld (v_pal),a
        inc l
        ld a,(v_pic)
        cp (hl)
        ld (hl),a
        inc hl                  ; no flags
        ld a,(hl)
        jr z,sh_same
        xor b                   ; the other half
        ld (hl),a
        add a,c
        ld (v_p),a
        push de
        ex de,hl
        ld a,(hl)               ; tiles
        add a,a
        add a,a
        ld d,a
        inc hl
        ld e,(hl)               ; page
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld a,(v_p)
neg_up: call upload
        pop de
        jr sh_at
sh_same:  add a,c
        ld (v_p),a
sh_at:    ld hl,(v_sl)
        ld a,(hl)
        ld bc,SLOTP
        out (c),a
        ex de,hl
        ld a,(hl)
        ld (v_n),a
        ld b,a
        inc hl
        inc hl
        inc hl
        inc hl
        call tiles
        ld hl,(v_sl)
        ld de,6
        add hl,de
        ld a,(v_n)
        ld b,(hl)               ; sprites shown before
        ld (hl),a
        ld c,a
        ld a,b
        sub c
        ret z
        ret c
        ld b,a
        jp none
; C = slot: hidden; carry kept
hide:   push af
        ld a,c
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,T_SLOT >> 8
        ld a,(hl)
        ld de,6
        add hl,de
        ld b,(hl)
        ld (hl),0
        inc b
        dec b
        jr z,.r
        push bc
        ld bc,SLOTP
        out (c),a
        pop bc
        call none
.r:     pop af
        ret
; HL = x, y of each tile, B tiles: written to the selected sprites from pattern v_p on
tiles:  ld c,SPRP
.t:     ld a,(hl)
        inc hl
        push hl
        ld e,a
        rla
        sbc a,a
        ld d,a
        ld hl,(v_x)
        add hl,de
        ex de,hl
        pop hl
        ld a,d
        or a
        jr z,.in
        dec a
        jr nz,.out              ; left of the border
        ld a,e
        cp 32
        jr nc,.out              ; right of the screen
.in:    out (c),e
        ld a,(v_y)
        add a,(hl)
        out (c),a
        ld a,(v_pal)
        or d
        out (c),a
        ld a,(v_p)
        srl a
        ld e,0x80
        jr nc,.e
        ld e,0xC0
.e:     or 0xC0
        out (c),a
        out (c),e
        jr .nx
.out:   xor a
        out (c),a
        out (c),a
        out (c),a
        out (c),a
.nx:    inc hl
        ld a,(v_p)
        inc a
        ld (v_p),a
        djnz .t
        ret
; A = pattern, D = quarters of a tile, E = page, HL = address in it: sent to pattern memory
upload: rrca
        ld bc,SLOTP
        out (c),a
        ld a,e
        nextreg 0x50,a
        ld c,PATP
.u:     DUP 32
        outi
        EDUP
        dec d
        jp nz,.u
        nextreg 0x50,TAB
        ret
rom_end:

        ORG 0xD000              ; not-address: the loader stub's setup origin (outside game memory, run once)
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,colours
        ld b,0
.c:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .c
        nextreg 0x4B,0          ; sprite transparency index 0
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x01       ; sprites shown, over the ULA
        ret
colours: DS 256                 ; the engine's palette(), 16 entries a kind
setup_end:

        SAVEBIN "hs_rom.bin",0x2E00,rom_end-0x2E00
        SAVEBIN "hs_setup.bin",0xD000,setup_end-0xD000   ; not-address: the setup origin above
