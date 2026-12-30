; Outcast (CRL 1987, 48K): the player, the enemies, their bursts and the shots as hardware sprites over the game's own screen.
; Engine nexclash/outcast.py, facts games/outcast.md; every game address is a SITE_* name (docs/sites/outcast.json).
; The game draws its figures from its interrupt, straight onto the screen, and waits by the lines drawn. Here the three draws are noted and
; shown as sprites at the end of the pass; the time of the left-out drawing is burnt there, so that the main program gets what it got.
; The entries stand in unused zeros of bank 5 (121 bytes); the code page lies at slot 0 and the ready patterns at slot 1 while a hook runs.
; Interrupts are off at every site (inside the game's interrupt, or behind its own DI): no DI, no EI here. The caller's speed comes back.
; R: interrupts off: R is left as the original's code would leave it (the game takes random numbers from it): fetches are counted.
        DEVICE NOSLOT64K
        OPT --zxnext

CODEPG  EQU 26                  ; not-address: 8K page of the code, at slot 0
PATPG   EQU 28                  ; not-address: 16 pictures of 512 bytes a page (4 patterns, 2 x 2, 4 bit), at slot 1
SHOTPG  EQU PATPG + 3           ; the 10 shots, 128 bytes each
SETUP_ORG EQU 0xD000            ; not-address: the loader stub's setup origin
SHOTS   EQU 48                  ; not-address: the first shot
WALL    EQU 58                  ; not-address: the first number that is no picture
MOST    EQU 60                  ; not-address: sprites a pass can hold with a figure more
ENTRIES EQU 29                  ; cache entries of 4 patterns (0..115)
SHOTPAT EQU 116                 ; 10 resident shot patterns 116..125
CUTPAT  EQU 126                 ; 2 patterns for a shot cut by the marker
COST_PUT  EQU 795               ; the hooks' own time in 3.5 MHz T, measured over every pass of the recording
COST_SHOT EQU 425
COST_UP   EQU 450               ; one picture uploaded (512 bytes by DMA)
COST_COMMIT EQU 360
COST_SPR  EQU 11                ; one sprite of the shadow list
LATE      EQU 12000             ; original T into the interrupt after which the screen is contended

        INCLUDE "lib/hlib_speed.asm"

; ---- stubs (bank 5, the free range) -----------------------------------------------------------------------------------------
        ORG SITE_LOCAL_SCRATCH_STUB
st_player:                      ; the site of the same name
        push af
        ld a,r
        ld (sv_r),a
        ld a,j_player&255
        jr common
st_enemy:                       ; the site of the same name
        push af
        ld a,r
        ld (sv_r),a
        ld a,j_enemy&255
        jr common
st_shot:                        ; the site of the same name
        push af
        ld a,r
        ld (sv_r),a
        ld a,j_shot&255
        jr common
st_commit:                      ; the site of the same name
        push af
        ld a,r
        ld (sv_r),a
        ld a,j_commit&255
common:
        ld (target),a
        nextreg 0x50,CODEPG
        db 0xC3                 ; JP hk_xxx (all entries in one page of 256 bytes)
target: db 0, j_player>>8
out_pair:                       ; back from the figure hooks: drop the CALL and the pushed DE, DE as the original's POP DE
        call restore
        pop af
        inc sp
        inc sp
        pop de
        ret
out_shot:
        call restore
        pop af
        inc sp
        inc sp
        jp SITE_LOCAL_SHOT_DRAWN
out_commit:
        call restore
        pop af
        ld a,(SITE_LOCAL_VAR_LINES)
        ret
restore:
        nextreg 0x50,0xFF
        nextreg 0x51,0xFF
neg_speed:
        HLIB_SPEED_OUT_A speed
        ld a,(sv_r)
        ld r,a
        ret
sv_r:   db 0
speed:  db 0
; the other commit sites and the six hide sites share one stub (every one is a 3-byte instruction turned into CALL)
st_map:                         ; the site of the same name
        call SITE_LOCAL_PLAYER_ENTRY
st_gen:                         ; the other places (sites)
        push af                 ; interrupts are off at all of these (measured; DI in the code before each): no DI, no EI
        ld a,r
        ld (sv_r),a
        ld a,j_gen&255
        jr common
out_gen:
        call restore
        pop af
g_slot: ds 3                    ; patched: the displaced instruction
        ret
stub_end:
        ASSERT stub_end <= SITE_LOCAL_SCRATCH_STUB + 121

; ---- code page --------------------------------------------------------------------------------------------------------------
        ORG 0x0000
picidx: EQU 0x0000              ; 4096 bytes: picture address >> 4 -> picture number
        ORG 0x1000
        ALIGN 256
j_player: jp hk_player
j_enemy:  jp hk_enemy
j_shot:   jp hk_shot
j_commit: jp hk_commit
j_gen:    jp hk_gen
hk_gen:
        ld (sv_sp),sp
        ld sp,hstack
        push bc
        HLIB_SPEED_IN_ABC speed
        push de
        push hl
        ld hl,(sv_sp)
        inc hl
        inc hl                  ; past the pushed AF
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = the site + 3
        ld hl,sites
.f:     ld a,(hl)
        inc hl
        ld b,(hl)
        inc hl
        cp e
        jr nz,.n
        ld a,b
        cp d
        jr z,.got
.n:     add hl,5
        jr .f
.got:   ld a,(hl)               ; 1 = hide all
        inc hl
        ld de,g_slot
        ld bc,3
        ldir
        ld c,(hl)               ; R: what to add to the entry value
        push af
        push bc
        or a
        jr z,.com
        cp 2
        jr z,.sky
        xor a
        ld (nspr),a
.com:   call commit
        jr .shown
.sky:   call hide_sky
.shown:
        pop bc
        pop af
        push af
        push bc
        or a
        push af
        call z,burn_owed
        pop af
        jr z,.paid
        ld hl,0                 ; a clear stands for no drawing: nothing is owed behind it
        ld (credit),hl
.paid:
        pop bc
        ld a,c
        call setr
        pop af
        pop hl
        pop de
        pop bc
        ld sp,(sv_sp)
        jp out_gen
; the text of the game's end is printed into the sky: figures that fly there go, or they would cover its letters
hide_sky:
        ld a,(prev)
        or a
        ret z
        ld b,a
        ld c,0
        ld hl,shadow + 1
.l:     inc hl                  ; a shot is one sprite, a body four
        ld a,(hl)
        dec hl
        and 0xF0
        cp 0x60
        ld d,1
        jr z,.k
        ld d,4
.k:     ld a,(hl)
        cp 32 + 48              ; the first line below the text: the whole figure goes by its top
        sbc a,a
        ld e,a
.s:     ld a,e
        or a
        jr z,.n
        ld a,c
        nextreg 0x34,a
.neg_sky: nextreg 0x38,0
.n:     inc c
        add hl,5
        dec b
        dec d
        jr nz,.s
        ld a,b
        or a
        jr nz,.l
        ret
; the return address, 1 = hide all, 2 = hide those in the sky, the displaced bytes, what to add to the entry value for R
        MACRO ROW at,hide,b0,b1,b2,adj
        dw at + 3
        db hide,b0,b1,b2,adj
        ENDM
sites:
        ROW SITE_LOCAL_PAUSE_DRAWN,0,0x21,0x20,0x80,-7&0xFF
        ROW SITE_LOCAL_ENDING_DRAWN,0,0xCD,0x31,0xE0,-7&0xFF
        ROW SITE_LOCAL_ENDING_WINDOW,1,0xCD,0x33,0xC3,-7&0xFF
        ROW SITE_LOCAL_ENDING_SHOWN,0,0x21,0x00,0x0A,-7&0xFF
        ROW SITE_LOCAL_SINKING_DRAWN,0,0x21,0x04,0x06,-7&0xFF
        ROW SITE_LOCAL_MAP_DRAWN,0,0x00,0x00,0x00,-10&0xFF
        ROW SITE_LOCAL_OVER_TEXT,2,0xCD,0x8E,0xC5,-7&0xFF
        ROW SITE_LOCAL_SCREEN_CLEAR,1,0x21,0x00,0x40,-7&0xFF
        ROW SITE_LOCAL_WINDOW_OPEN,1,0x21,0x00,0x58,-7&0xFF
        ROW SITE_LOCAL_COLOURS_CLEAR,1,0x21,0x00,0x58,-7&0xFF
        ROW SITE_LOCAL_TITLE_PANEL,1,0x21,0x00,0x58,-7&0xFF
        ROW SITE_LOCAL_CHANGE_RIGHT,1,0x32,0x07,0xDC,-7&0xFF
        ROW SITE_LOCAL_CHANGE_LEFT,1,0x32,0x07,0xDC,-7&0xFF
hk_player:
        ld (sv_sp),sp
        ld sp,hstack
        push bc
        HLIB_SPEED_IN_ABC speed
        push de
        push hl
        push ix
        ; ---- picture, lines, place
        call find               ; A = picture number from HL
        ld (p_pic),a
        ld a,(hstack - 2)       ; the caller's C: lines
        ld (p_c),a
        ld a,(SITE_LOCAL_VAR_PLAYER_X)
        and 248
        ld (p_x),a
        ld a,(SITE_LOCAL_VAR_PLAYER_Y)
        ld (p_y),a
        xor a
        ld (p_pal),a
        ld (p_mir),a
        ld a,(p_pic)
        cp 8
        jr nc,.nomir
        ld hl,SITE_LOCAL_VAR_FACING            ; the finished facing of the pictures the game turns in place
        add hl,a
        ld de,loadface
        add de,a
        ld a,(de)
        xor (hl)
        and 0x80
        rlca
        rlca
        rlca
        rlca                    ; bit 7 -> bit 3 (mirror)
.neg_mirror: ld (p_mir),a
.nomir:
        ; ---- fetches and time of what is left out
        call c620               ; DE = fetches (+3), HL = T
        add de,5
        add hl,43
        ld a,(SITE_LOCAL_VAR_PLAYER_STATE)
        and 8
        jp nz,.done
        add hl,249-43
        add de,13
        ld b,2                  ; B = cells a row
        ld a,(SITE_LOCAL_VAR_PLAYER_SIDE)
        ld c,a
        or a
        jr z,.two
        ld b,1
        add de,2
        add hl,11
.two:   add de,5
        ld a,(SITE_LOCAL_VAR_PLAYER_FLAGS)
        or c
        and 0x80
        jr z,.s1
        inc de
.s1:    add de,8
        ld a,(SITE_LOCAL_VAR_PLAYER_LINES)
        rrca
        rrca
        rrca
        and 0x1F
        jr z,.done
        ld c,a                  ; C = attribute rows
        add de,6
        ld a,(SITE_LOCAL_VAR_PLAYER_FLAGS)
        and 0x40
        jr z,.rows
        add de,2
        dec c
        jr z,.done
        add de,4
.rows:  inc de                  ; the RET
        ld a,b
        cp 1
        jr z,.one
.r2:    add de,16
        add hl,34+80
        dec c
        jr nz,.r2
        jr .done
.one:   add de,11
        add hl,34+40
        dec c
        jr nz,.one
.done:
        ld (p_n),de
        ld (p_t),hl
        call put_body
        ld hl,(p_n)
        ld a,l
.neg_r:  sub 10
        call setr
        pop ix
        pop hl
        pop de
        pop bc
        ld sp,(sv_sp)
        jp out_pair

hk_enemy:
        ld (sv_sp),sp
        ld sp,hstack
        push bc
        HLIB_SPEED_IN_ABC speed
        push de
        push hl
.neg_ix: push ix
        call find
        ld (p_pic),a
        ld a,(hstack - 2)       ; the caller's C: lines
        ld (p_c),a
        ld a,(ix+2)
        and 248
        ld (p_x),a
        ld a,(ix+3)
        ld (p_y),a
        ld a,(ix+0)             ; the kind, 1..5: its palette
.neg_kind: swapnib
        and 0xF0
        ld (p_pal),a
        xor a
        ld (p_mir),a
        call c620
        add de,4
        ld a,(ix+1)
        cp 2
        jr nz,.n2
        inc de
        add hl,47
        jp .done
.n2:    add de,2
        cp 3
        jr nz,.n3
        inc de
        add hl,59
        jp .done
.n3:    add de,24
        ld b,2
        ld a,(ix+0)
        cp 3
        jr nc,.big
        add hl,304
        jr .side
.big:   add de,10
        ld a,(ix+2)
        rrca
        rrca
        xor (ix+13)
        and 1
        jr z,.bigside
        ld b,1
        add de,3
        add hl,363
        jr .t
.bigside:
        add hl,382
.side:  add de,4
        ld a,(ix+13)
        or a
        jr z,.t
        add de,2
        add hl,11
.t:     add de,9
        ld a,(ix+11)
        rrca
        rrca
        rrca
        and 0x1F
        jr z,.done
        ld c,a
        inc de                  ; the RET
        ld a,b
        cp 1
        jr z,.one
.r2:    add de,18
        add hl,34+94
        dec c
        jr nz,.r2
        jr .done
.one:   add de,12
        add hl,34+47
        dec c
        jr nz,.one
.done:
        ld (p_n),de
        ld (p_t),hl
        call put_body
        ld hl,(p_n)
        ld a,l
        sub 10
        call setr
        pop ix
        pop hl
        pop de
        pop bc
        ld sp,(sv_sp)
        jp out_pair

hk_shot:
        ld (sv_sp),sp
        ld sp,hstack
        push bc
        HLIB_SPEED_IN_ABC speed
        push de
        push hl
        push ix
        call find               ; A = 48..57
        cp WALL
        jr c,.known
        ld a,48                 ; never seen: the first shot
.known: sub 48
        add a,SHOTPAT
        ld (p_c),a              ; pattern
        ld a,(ix+2)
        ld (p_y),a
        and 7
        ld a,91
        ld hl,579
        jr z,.n
        ld a,100
        ld hl,611
.n:     ld (p_n),a
        ld (p_t),hl
        ld a,(ix+1)
        and 248
        ld (p_x),a
.neg_marker: call marker             ; cut by the marker cell: may change p_c
        ld a,(nspr)
        cp MOST
        jr nc,.shown
        ; one sprite, its picture a dot in from the pattern's edge
        ld hl,(shptr)
        ld a,(p_x)
        add a,31
        ld (hl),a
        sbc a,a
        and 1
        or 0x60                 ; the shots' palette
        ld d,a                  ; x bit 8
        inc hl
        ld a,(p_y)
        add a,31
        ld (hl),a
        inc hl
        ld (hl),d
        inc hl
        ld a,(p_c)
        ld b,a
        srl a
        or 0xC0
        ld (hl),a
        inc hl
        ld a,b
        rrca
        rrca
        and 0x40
        or 0x80
        ld (hl),a
        inc hl
        ld (shptr),hl
        ld hl,nspr
        inc (hl)
.shown: ld hl,(p_t)
        add hl,-COST_SHOT
        call earn
        ld a,(p_n)
        sub 9
        call setr
        pop ix
        pop hl
        pop de
        pop bc
        ld sp,(sv_sp)
        jp out_shot

hk_commit:
        ld (sv_sp),sp
        ld sp,hstack
        push bc
        HLIB_SPEED_IN_ABC speed
        push de
        push hl
        call commit
        call burn_owed
        ld a,(sv_r)             ; V = entry value + 1 (the one fetch of the displaced LD) - 7
        ld l,a
        ld a,-7&0xFF
        ld h,a
        ld a,l
        call setr_h
        pop hl
        pop de
        pop bc
        ld sp,(sv_sp)
        jp out_commit

; the time owed for skipped drawing: at the interrupt's commit and at every other commit site (the travel map walk draws with no interrupt)
burn_owed:
.neg_burn: ld hl,(credit)
        bit 7,h
        ret nz
        ld de,0
        ld (credit),de
        ; loop count = T * 8 / 31 = T/4 + T/128
        ld d,h
        ld e,l
        srl h
        rr l
        srl h
        rr l
        ld b,7
        bsrl de,b
        add hl,de
        ld a,h
        or l
        ret z
.burn:  dec hl
        ld a,h
        or l
        jr nz,.burn
        ret

; sv_r := bit 7 of the entry value, bits 0..6 = entry value + A
setr:
        ld h,a
        ld a,(sv_r)
        ld l,a
setr_h: ld a,l
        add a,h
        and 0x7F
        ld h,a
        ld a,l
        and 0x80
        or h
        ld (sv_r),a
        ret

find:   ; HL = picture address -> A = picture number
        ld b,4
        ex de,hl
        bsrl de,b
        ld hl,picidx
        add hl,de
        ld a,(hl)
        ret

c620:   ; C = lines -> DE = fetches of CALL 0xC620, HL = its T
        ld a,(p_c)
        ld d,a
        ld e,27
        mul d,e
        add de,3
        push de
        ld a,(p_c)
        add a,a
        ld hl,linet
        add hl,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl                ; HL = 26 + 170 C
        ld a,(p_y)
        and 7
        ld d,a
        ld a,(p_c)
        add a,d
        rrca
        rrca
        rrca
        and 0x1F                ; crossings k
        pop de
        ret z
        ld b,a
.k:     add de,8
        add hl,33
        djnz .k
        ret

; earn HL (3.5 MHz T of the original code this hook stands for, less the hook's own)
earn:
        ld de,(credit)
        add hl,de
        ld (credit),hl
        ret

; the figure's T: contention once the interrupt is late, then less our own cost
pay:
        ld hl,(p_t)
        ld de,(t_acc)
        push hl
        add hl,de
        ld (t_acc),hl
        ld a,d
        cp LATE>>8
        pop hl
        jr c,.early
        ld d,h                  ; + T * 45/1024 = T/32 + T/128 + T/256
        ld e,l
        ld b,5
        bsrl de,b
        add hl,de
        ld b,2
        bsrl de,b
        add hl,de
        srl d
        rr e
        add hl,de
.early: add hl,-COST_PUT
        jp earn

put_body:
        call pay
        ld a,(p_pic)
        cp SHOTS                ; no picture of a body: nothing to show
        ret nc
        ld a,(nspr)
        cp MOST
        ret nc
        ; ---- the pattern cache
        ld b,0
        ld a,(p_pic)
        cp 8
        jr c,.edge
        inc b
.edge:  ld hl,p_in
        ld (hl),b
        ld hl,entry_of
        add hl,a
        ld a,(hl)
        inc a
        jr z,.alloc
        dec a
        ld e,a
        ld d,4
        mul d,e
        ld hl,ents
        add hl,de               ; +0 picture, +1 lines, +2 stamp
        ld a,(p_pic)
        cp (hl)
        jr nz,.alloc
        inc hl
        ld a,(p_c)
        cp (hl)
        jr nz,.alloc
        inc hl
        ld a,(now)
        ld (hl),a
        ld a,e
        srl a
        srl a
        ld (p_ent),a
        jr .show
.alloc:
        ld a,(next)
.try:   ld e,a
        ld d,4
        mul d,e
        ld hl,ents+2
        add hl,de
        ld a,(now)
        sub (hl)
        cp 2
        jr nc,.free             ; not on the screen now and not put in this pass
        ld a,e
        srl a
        srl a
        inc a
        cp ENTRIES
        jr c,.try
        xor a
        jr .try
.free:  ld a,(now)
        ld (hl),a
        dec hl
        ld a,(p_c)
        ld (hl),a
        dec hl
        ld a,(p_pic)
        ld (hl),a
        ld a,e
        srl a
        srl a
        ld (p_ent),a
        inc a
        cp ENTRIES
        jr c,.n1
        xor a
.n1:    ld (next),a
        ld a,(p_pic)
        ld hl,entry_of
        add hl,a
        ld a,(p_ent)
        ld (hl),a
.neg_upload: call upload
        ld hl,-COST_UP
        call earn
.show:  ; ---- four sprites, two by two
        ld a,(p_ent)
        add a,a
        add a,a
        ld c,a                  ; C = pattern
        ld a,(p_x)
        ld e,a
        ld d,0
        add de,32               ; DE = x of the left column
        ld a,(p_in)
        ld b,a                  ; 1: the picture stands a dot in from the patterns' edge (all but the player's)
        neg
        add de,a
        ld a,b
        or a
        jr z,.x
        dec d                   ; DE + 0xFFFF
.x:
        ld a,(p_mir)
        or a
        ld ixl,16               ; step to the second column
        jr z,.go
        add de,8                ; mirrored: the picture's 24 dots are the right 24 of the 32
        ld ixl,-16
.go:    ld hl,(shptr)
        ld a,(p_in)
        ld b,a
        ld a,(p_y)
        add a,32
        sub b
        ld ixh,a                ; y
        call .two
        ld a,ixh
        add a,16
        ld ixh,a
        call .two
        ld (shptr),hl
        ld hl,nspr
        ld a,(hl)
        add a,4
        ld (hl),a
        ret
.two:   push de
        call .one
        ld a,ixl
        cp 16
        jr nz,.left
        add de,16
        jr .second
.left:  add de,-16
.second:
        call .one
        pop de
        ret
.one:   ld (hl),e
        inc hl
        ld a,ixh
        ld (hl),a
        inc hl
        ld a,(p_pal)
        ld b,a
        ld a,(p_mir)
        or b
        or d
        ld (hl),a
        inc hl
        ld a,c
        srl a
        or 0xC0
        ld (hl),a
        inc hl
        ld a,c
        rrca
        rrca
        and 0x40
        or 0x80
        ld (hl),a
        inc hl
        inc c
        ret

upload: ; picture p_pic cut to p_c lines into entry p_ent
        ld a,(p_pic)
        ld b,a
        swapnib
        and 0x0F
        add a,PATPG
        nextreg 0x51,a
        ld a,b
        and 15
        add a,a
        add a,0x20
        ld h,a
        ld l,0                  ; HL = source
        ld a,(p_ent)
        add a,a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(p_in)
        ld c,a
        ld b,32                 ; the player pictures are 32 lines, the rest 24 behind an empty one
        or a
        jr z,.full
        ld b,25
.full:  ld a,(p_c)
        add a,c
        ld (p_rows),a
        cp b
.neg_cut: jr c,.cut
        ld de,512
        jp dma_copy
.cut:   ld b,4
        ld c,0                  ; C = pattern of the four
.pat:   push bc
        ld a,c
        and 2
        add a,a
        add a,a
        add a,a                 ; 0 or 16: the first line of this pattern
        ld d,a
        ld a,(p_rows)
        sub d
        jr nc,.p1
        xor a
.p1:    cp 16
        jr c,.p2
        ld a,16
.p2:    add a,a
        add a,a
        add a,a                 ; bytes from the picture, 0..128
        ld c,a
        push hl
        or a
        jr z,.fill
        ld e,a
        ld d,0
        call dma_copy
.fill:  ld a,128
        sub c
        jr z,.p3
        ld e,a
        ld d,0
        call dma_fill
.p3:    pop hl
        add hl,128
        pop bc
        inc c
        djnz .pat
        ret

dma_copy:                       ; HL source, DE length -> port 0x5B
        ld (d_src),hl
        ld (d_len),de
        ld a,0x14
        jr dma_go
dma_fill:                       ; DE transparent bytes
        ld hl,clearb
        ld (d_src),hl
        ld (d_len),de
        ld a,0x24
dma_go: ld (d_wr1),a
        push bc
        ld hl,dprog
        ld bc,(dlen<<8)|0x6B
        otir
        pop bc
        ret
dprog:  db 0x83,0x7D
d_src:  dw 0
d_len:  dw 0
d_wr1:  db 0x14,0x28,0xAD
        dw 0x005B
        db 0x82,0xCF,0x87
dlen    EQU $-dprog
clearb: db 0                    ; the see-through entry

marker: ; the 8x8 marker cell covers part of a shot: the covered lines are not in its pattern
        ld a,(SITE_LOCAL_VAR_MARKER_ON)
        or a
        ret z
        ld a,(SITE_LOCAL_VAR_MARKER_X)
        and 248
        ld hl,p_x
        cp (hl)
        ret nz
        ld a,(SITE_LOCAL_VAR_MARKER_Y)
        and 248
        ld d,a                  ; D = top of the cell
        ld a,(p_y)
        ld e,a                  ; E = top of the shot
        add a,7
        cp d
        ret c                   ; above the cell
        ld a,d
        add a,7
        cp e
        ret c                   ; below it
        ; lines kept: before the cell (d - e) or after it (d + 8 - e ..)
        ld a,d
        sub e
        jr c,.tail
        jr z,.gone
        inc a                   ; the empty line on top
        add a,a
        add a,a
        add a,a
        ld (m_head),a           ; head bytes copied
        xor a
        ld (m_skip),a
        jr .up
.tail:  neg                     ; e - d lines of the shot are in the cell: 8 - that from its top
        ld d,a
        ld a,8
        sub d
        ld d,a                  ; D = covered lines at the top
        inc a
        add a,a
        add a,a
        add a,a
        ld (m_skip),a
        ld a,8
        sub d
        add a,a
        add a,a
        add a,a
        ld (m_head),a
        jr .up
.gone:  xor a
        ld (m_head),a
        ld (m_skip),a
.up:    ld a,SHOTPG
        nextreg 0x51,a
        ld a,(cutn)             ; the two in turn: the one on show is not written
        xor 1
        ld (cutn),a
        add a,CUTPAT
        rrca
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(p_c)
        sub SHOTPAT
        ld e,a
        ld d,128
        mul d,e
        add de,0x2000
        ex de,hl
        ld a,(m_skip)
        ld c,a
        or a
        jr z,.h
        add hl,a
        ld e,a
        ld d,0
        push hl
        call dma_fill
        pop hl
.h:     ld a,(m_head)
        or a
        jr z,.r
        ld e,a
        ld d,0
        call dma_copy
.r:     ld a,(m_head)
        add a,c
        neg                     ; 256 - used: rows of 128 left
        add a,128
        ld e,a
        ld d,0
        or a
        call nz,dma_fill
        ld a,(cutn)
        add a,CUTPAT
        ld (p_c),a
        ld hl,-60
        jp earn

commit:
        ld a,(nspr)
        ld c,a
        ld hl,prev
        ld b,(hl)
        ld (hl),a
        push bc
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        pop bc
        ld a,c
        or a
        jr z,.hide
        ld e,a
        ld d,5
        mul d,e
        ld hl,shadow
        ld (a_src),hl
        ld (a_len),de
        push bc
        ld hl,aprog
        ld bc,(alen<<8)|0x6B
        otir
        pop bc
.hide:
.neg_hide: ld a,b                  ; sprites shown last time and not now: invisible
        sub c
        jr c,.done
        jr z,.done
        ld b,a
        xor a
.h1:    out (0x57),a
        out (0x57),a
        out (0x57),a
        out (0x57),a            ; attribute 3 = 0: not visible
        djnz .h1
.done:  xor a
        ld (nspr),a
        ld hl,shadow
        ld (shptr),hl
        ld hl,0
        ld (t_acc),hl
        ld hl,3000
        ld (t_acc),hl
        ld hl,now
        inc (hl)
        ; our own cost
        ld a,c
        ld d,a
        ld e,COST_SPR
        mul d,e
        add de,COST_COMMIT
        ld hl,0
        or a
        sbc hl,de
        add hl,13               ; the displaced LD A,(SITE_LOCAL_VAR_LINES)
        jp earn
aprog:  db 0x83,0x7D
a_src:  dw 0
a_len:  dw 0
        db 0x14,0x28,0xAD
        dw 0x0057
        db 0x82,0xCF,0x87
alen    EQU $-aprog

linet:
        DUP 33
.i      = $-linet
        dw 26+170*(.i/2)
        EDUP
p_pic:  db 0
p_c:    db 0
p_x:    db 0
p_y:    db 0
p_pal:  db 0
p_mir:  db 0
p_in:   db 0
p_rows: db 0
cutn:   db 0
p_n:    dw 0
p_t:    dw 0
p_ent:  db 0
m_head: db 0
m_skip: db 0
credit: dw 0
t_acc:  dw 3000
now:    db 2
next:   db 0
nspr:   db 0
prev:   db 0
shptr:  dw shadow
sv_sp:  dw 0
loadface: ds 8                  ; the facing bytes of the state the patterns are made from (stored by the build)
entry_of: ds SHOTS,0xFF
ents:   ds ENTRIES*4,0          ; picture, lines, stamp, -
shadow: ds 64*5
        ds 64
hstack:
code_end:
        ASSERT code_end <= 0x2000

; =============================== start-up, once ===============================
        ORG SETUP_ORG
setup:  nextreg 0x15,0x00
        nextreg 0x4B,0                          ; entry 0 of each sixteen: see-through
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,entries
        ld b,0                                  ; all 256
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x43,0x00
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128                                  ; not-address: sprites
        jr nz,.h
        nextreg 0x51,SHOTPG                     ; the shots' patterns stay in their places
        ld bc,HW_PORT_SPRITE_SLOT
        ld a,SHOTPAT / 2
        out (c),a
        ld hl,0x2000
        ld de,10 * 128
.p:     ld a,(hl)
        inc hl
        out (0x5B),a
        dec de
        ld a,d
        or e
        jr nz,.p
        nextreg 0x51,0xFF
        nextreg 0x1C,2
        nextreg 0x19,0                          ; the picture, no border
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01                       ; sprites on, the later one in front
        ret
setup_end:
entries EQU setup_end                           ; 256 bytes behind the code: stored by the build

        SAVEBIN "outc_code.bin",0x0000,code_end
        SAVEBIN "outc_stub.bin",SITE_LOCAL_SCRATCH_STUB,stub_end-SITE_LOCAL_SCRATCH_STUB
        SAVEBIN "outc_setup.bin",SETUP_ORG,setup_end-SETUP_ORG
