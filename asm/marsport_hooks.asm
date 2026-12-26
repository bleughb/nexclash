; Marsport (48K): the figures as hardware sprites, each in one fixed colour, over the game's own screen.
;
; The game composes a picture in a back buffer (buffer.base: 80 pixel lines of 34 bytes, 32 shown) and the show routine
; (local.show) copies it to the screen. The drawers run unchanged, so every buffer and screen byte stays the original's.
;   object   local.object.place, the one place every object draw passes with its buffer address known: a figure (its graphic is
;            in the table v_ft) is recorded; an opaque block (mode 1, or a graphic that is its own mask) drawn after a figure
;            is recorded as a cover: the part of the figure's sprites under it is cut out (whole 4-pixel columns)
;   player   local.player.draw: the player's pose is recorded
;   restore  local.player.restore: the start of every erase, so the records are dropped
;   show     local.show, called through a wrapper: the recorded figures' patterns go into the hidden half of the sprite pattern
;            memory, the beam leaves the play area, the sprites change over, then the game's own copy runs at 28 MHz ahead of the
;            beam: figures and scenery change in the same frame. After it the time the original takes is waited out
;   menu     local.menu.clear: every sprite hidden where the game clears the screen
; The show routine's shutter (flag bit 4: the picture rolled in or out by whole rows) moves the sprites with the picture; the sprite
; clip window keeps them inside the play area.
; The patterns are made from the game's own graphics when the build is made (nexclash/marsport.py): pixel 1 the figure's colour,
; pixel 2 the room's (the holes inside its mask and the outline). Colours: the table PAL below, by the kind of figure.
; Each site jumps to a 3-byte entry in the stub block (scratch.area, RAM the game never uses); the common stub maps HPAGE at slot 1
; and runs the body with the caller's interrupts as they are: the IM 1 routine lies in slot 0 and, in Sinclair's ROM (which the
; build brings), calls nothing in slot 1.
        DEVICE ZXSPECTRUMNEXT
HPAGE   EQU 24                  ; not-address: the hook page (8K page 24), slot 1
DSLOT   EQU 7                   ; not-address: the slot the pattern pages are read through
DBASE   EQU 0xE000              ; not-address: that slot's start
GPAGE   EQU 1                   ; not-address: the game's own page there
NREC    EQU 24                  ; not-address: most records a picture
RSIZE   EQU 8                   ; not-address: bytes a record
COVER   EQU 255                 ; not-address: a record's first byte when it is an opaque block; a graphic that is no figure
MAXSPR  EQU 64                  ; not-address: most sprites a picture (half the 4-bit patterns)
PLINES  EQU 80                  ; not-address: pixel lines of the play area
SAFEEND EQU 300                 ; not-address: the last video line the change-over may start on (the copy stays ahead of the beam)
NLINES  EQU 312                 ; not-address: video lines a 48K frame
NGFX    EQU 144                 ; not-address: graphics in the game's table
SPRPORT EQU 0x57                ; not-address: sprite attribute port (low byte)
PATPORT EQU 0x5B                ; not-address: sprite pattern port (low byte)

        INCLUDE "lib/hlib_speed.asm"

; ---------------------------------------------------------------- the stub block (RAM)
        ORG SITE_SCRATCH_AREA
stubs:
e_ob:   call hk                 ; 0 local.object.place
e_pl:   call hk                 ; 1 local.player.draw
e_pr:   call hk                 ; 2 local.player.restore
e_mn:   call hk                 ; 3 local.menu.clear
e_sh:   call hk                 ; 4 local.show: the sprites change over, the CPU stays at 28 MHz
        call SITE_LOCAL_SHOW+3  ; the show routine itself
e_en:   call hk                 ; 6 the rest of its time waited out, the game's speed back
        ret
hk:     ex (sp),hl              ; HL = the entry's return address (its id), the game's HL on the stack
        push af
        push bc
        push de
        push ix
        nextreg HW_NR_MMU0+1,HPAGE
        call body
        nextreg HW_NR_MMU0+1,255
        pop ix
        pop de
        pop bc
        pop af
        ld hl,(v_res)
        ex (sp),hl              ; the game's HL back, the resume address on the stack
        ret
v_res:  dw 0
stubs_end:
        ASSERT stubs_end - stubs <= 68

; ---------------------------------------------------------------- the hook page (slot 1 while a hook runs)
; Frame at the body's entry: SP+0 return, +2 IX, +4 DE, +6 BC, +8 AF (+9 A), +10 HL, +12 the game's stack.
F_IX    EQU 2
F_DE    EQU 4
F_A     EQU 9
F_HL    EQU 10
        ORG 0x2000
page:
body:   HLIB_SPEED_IN v_spd
        push hl
        ld hl,v_calls
        inc (hl)
        pop hl
        ld ix,0
        add ix,sp               ; IX = the frame
        ld (v_res),hl           ; the wrapper's entries go on where they were called
        ld de,stubs+3
        or a
        sbc hl,de               ; HL = 3 x id
        ld de,jt
        add hl,de
        jp (hl)
jt:     jp do_ob
        jp do_pl
        jp do_pr
        jp do_mn
        jp do_sh
        jp out
        jp do_en
out:    HLIB_SPEED_OUT v_spd
        ret

; ---- an object draw: HL = its buffer address, E bit 0 = half a cell to the right, IX = the object (the displaced LD A,(mode))
do_ob:  ld hl,SITE_LOCAL_OBJECT_PLACE+3
        ld (v_res),hl
        ld a,(SITE_LOCAL_VAR_MODE)
        ld (ix+F_A),a
        cp 3
        jp z,out                ; mode 3 draws nothing
        ld (v_mode),a
        ld l,(ix+F_IX)
        ld h,(ix+F_IX+1)
        ld de,9                 ; not-address: the object's line
        add hl,de
        ld c,(hl)
        inc hl
        inc hl
        ld b,(hl)               ; its graphic
        inc hl
        ld a,(hl)
        ld (v_mask),a           ; its mask graphic
        ld a,c
        ld (v_y),a
        add a,a                 ; the column: address - buffer - 34 x line (below 34, so 8 bits do)
        ld e,a
        add a,a
        add a,a
        add a,a
        add a,a
        add a,e
        add a,low SITE_BUFFER_BASE
        ld e,a
        ld a,(ix+F_HL)
        sub e
        add a,a
        ld e,a
        ld a,(ix+F_DE)
        and 1
        add a,e
        ld e,a                  ; E = x in 4-pixel steps
        ld a,(SITE_LOCAL_VAR_STRIDE)
        ld d,a
        ld a,(SITE_LOCAL_VAR_CLIP)
        rrca
        jr nc,.nc
        ld a,(SITE_LOCAL_VAR_SIZE+1)    ; cut at the left edge: the bytes left out lie before column 0
        sub d
        add a,a
        add a,e
        ld e,a
.nc:    ld a,(v_mode)
        dec a
        jr z,cover
        ld l,b
        ld h,high v_ft
        ld a,(hl)
        inc a
        jr nz,fig0
        ld a,(v_mask)           ; no figure: a graphic that is its own mask is an opaque block
        cp b
        jp nz,out
; an opaque block: kept only when a figure was drawn before it. D = bytes a row
cover:  ld a,(v_nfig)
        or a
        jp z,out
        call newrec
        jp c,out
.neg:   ld (hl),COVER
        inc hl
        ld (hl),e
        inc hl
        ld a,(v_y)
        ld (hl),a
        inc hl
        ld a,d
        add a,a
        ld (hl),a               ; +3 width in 4-pixel steps
        inc hl
        ld a,(SITE_LOCAL_VAR_SIZE)
        ld (hl),a               ; +4 rows
        jp out

; ---- the player: HL = the buffer address (a pose of 2 bytes stands one byte further in), the displaced LD IX,(data)
do_pl:  ld hl,SITE_LOCAL_PLAYER_DRAW+4
        ld (v_res),hl
        ld hl,(SITE_LOCAL_VAR_DATA)
        ld (ix+F_IX),l
        ld (ix+F_IX+1),h
        ld a,(SITE_LOCAL_VAR_POSE)
        ld b,a
        ld l,a
        ld h,high v_ft
        ld a,(hl)
        inc a
        jp z,out                ; a pose with no picture
        ld a,18                 ; not-address: his line
        ld (v_y),a
        ld a,(ix+F_HL)
        sub low (SITE_BUFFER_BASE+18*34)
        add a,a
        ld e,a
        ld d,0                  ; D = 0: palette 0, always
        jr figd
; B = the graphic, E = x in 4-pixel steps, v_y = its line
fig0:   ld d,1
figd:   call newrec
        jp c,out
        ld a,(v_nfig)
        inc a
        ld (v_nfig),a
        push hl
        ld l,b
        ld h,high v_ft
        ld a,(hl)               ; the picture's number
        pop hl
        ld (hl),a
        inc hl
        ld (hl),e
        inc hl
        ld a,(v_y)
        ld (hl),a
        inc hl
        push hl
        ld l,b                  ; its colour and whether the game holds the graphic mirrored now
        ld h,0
        add hl,hl
        add hl,hl
        ld a,l
        add a,low (SITE_LOCAL_GFX_TABLE+3)
        ld l,a
        ld a,h
        adc a,high (SITE_LOCAL_GFX_TABLE+3)
        ld h,a
        ld a,(hl)
        rlca
        and 1
        rlca
        rlca
        rlca
        ld c,a                  ; the sprite's X mirror bit
        ld l,b
        ld h,high v_pal
        ld a,d
        or a
        jr z,.p0
        ld a,(hl)
.p0:    or c
.neg:   pop hl
        ld (hl),a               ; +3 attribute 2: palette offset, mirror
        jp out

; HL = a new record (carry: the table is full). A, F lost
newrec: ld a,(v_n)
        cp NREC
        jr nc,.full
        inc a
        ld (v_n),a
        dec a
        add a,a
        add a,a
        add a,a
        add a,low v_rec
        ld l,a
        ld a,high v_rec
        adc a,0
        ld h,a
        or a
        ret
.full:  ld hl,v_lost
        inc (hl)
        scf
        ret

; ---- the erase begins: nothing drawn yet (the displaced LD A,(flag))
do_pr:  ld hl,SITE_LOCAL_PLAYER_RESTORE+3
        ld (v_res),hl
        ld a,(SITE_LOCAL_VAR_PLAYER)
        ld (ix+F_A),a
        xor a
.neg:   ld (v_n),a
        ld (v_nfig),a
        jp out

; ---- the menu: every sprite hidden, the records dropped (the displaced LD HL,screen)
do_mn:  ld hl,SITE_LOCAL_MENU_CLEAR+3
        ld (v_res),hl
        ld hl,HW_SCREEN
        ld (ix+F_HL),l
        ld (ix+F_HL+1),h
        xor a
        ld (v_n),a
        ld (v_nfig),a
        ld (v_cnt),a
.neg:   call hide
        jp out

; ---- the show routine (the displaced LD HL,flags)
do_sh:  ld hl,SITE_LOCAL_VAR_SHOW
        ld (ix+F_HL),l
        ld (ix+F_HL+1),h
        call line
        ld (v_last),hl
        ld hl,0
        ld (v_el),hl
        ld a,(v_spd)
        ld (v_wspd),a
        xor a                   ; the shutter: A = its step, 0 or 22 the whole picture
        ld (v_dy),a
        ld (v_cnt),a
        ld hl,SITE_LOCAL_VAR_SHOW
        bit 4,(hl)
        ld a,23                 ; not-address: the time table's entry of a whole picture with its colours
        jr z,.t
        inc hl
        inc hl
        ld a,(hl)
.t:     ld c,a
        ld l,a                  ; the original's time for this step, in video lines
        ld h,0
        add hl,hl
        ld de,v_time
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        ld a,(v_calls)          ; the hooks since the last show took two lines each: given back here too
.neg:   neg
        add a,a
        jr z,.nb
        ld e,a
        ld d,255
        add hl,de
.nb:    ld (v_wt),hl
        xor a
        ld (v_calls),a
        ld a,c
        or a
        jr z,.go
        cp 22
        jr nc,.go
        cp 12
        jr z,.show              ; every row blank: no figure
        jr c,.dn
        sub 22                  ; the picture rolled up by 22 - A rows
.dn:    add a,a                 ; ... or down by A rows
        add a,a
        add a,a
.negd:  ld (v_dy),a
.go:    call build
.show:  call beam
        call room
        call flip
        ld a,3
        ld (v_spd),a            ; the stub leaves the CPU at 28 MHz: the game's own copy runs fast
        jp out

; ---- after the show routine: wait until the original's time has passed since it began, then the game's speed again
do_en:  ld a,(v_wspd)
        ld (v_spd),a
        xor a
        ld (v_calls),a
        ld bc,8192              ; not-address: polls, more than a frame of them: a machine with no line counter goes on
.neg:   nop
.w:     push bc
        call line
        pop bc
        ld de,(v_last)
        ld (v_last),hl
        or a
        sbc hl,de
        jr nc,.p
        ld de,NLINES
        add hl,de
.p:     ld de,(v_el)
        add hl,de
        ld (v_el),hl
        ld de,(v_wt)
        or a
        sbc hl,de
        jp nc,out
        dec bc
        ld a,b
        or c
        jr nz,.w
        jp out

; HL = the video line (NR 0x1E / 0x1F, read until the MSB holds still). AF, BC lost
line:   ld bc,HW_PORT_NEXT_REG_SELECT
.r:     ld a,0x1E
        out (c),a
        inc b
        in h,(c)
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
        dec b
        xor h
        and 1
        jr nz,.r
        ld a,h
        and 1
        ld h,a
        ret

; wait until the beam is below the play area and the copy can stay ahead of it
beam:   ld de,8192              ; not-address: polls, as above
.neg:   nop
.w:     call line
        push hl
        ld bc,PLINES
        or a
        sbc hl,bc
        pop hl
        jr c,.no
        ld bc,SAFEEND
        or a
        sbc hl,bc
        ret c
.no:    dec de
        ld a,d
        or e
        jr nz,.w
        ret

; ---- the recorded figures' patterns into the hidden half, their attributes into v_atb (v_cnt sprites)
build:  ld a,(v_half)
        xor MAXSPR
        ld (v_half),a
        ld (v_pn),a             ; the next pattern (4-bit: 0-127)
        ld hl,v_atb
        ld (v_ap),hl
        ld a,(v_n)
        or a
        ret z
        ld b,a
        ld hl,v_rec
.r:     push bc
        push hl
        ld a,b
        dec a
        ld (v_left),a           ; records after this one
        ld a,(hl)
        cp COVER
        call nz,fig
        pop hl
        ld de,RSIZE
        add hl,de
        pop bc
        djnz .r
        nextreg HW_NR_MMU0+DSLOT,GPAGE
        ret

; one figure: A = its picture, HL = its record
fig:    ld (v_rp),hl
        inc hl
        ld e,(hl)
        ld d,0
        bit 7,e
        jr z,.xp
        dec d
.xp:    ld (v_x),de             ; x in 4-pixel steps, signed
        inc hl
        ld c,(hl)
        ld a,c
        ld (v_y),a
        inc hl
        ld b,(hl)
        ld a,b
        ld (v_a2),a
        ld hl,(v_rp)
        ld l,(hl)
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,v_fr
        add hl,de               ; the picture: +0 page, +1 address, +3 tiles, +4 width in 4-pixel steps, +5 tile places
        ld a,(hl)
        nextreg HW_NR_MMU0+DSLOT,a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (v_sa),de
        inc hl
        ld a,(hl)
        ld (v_nt),a
        ld c,a
        inc hl
        ld a,(hl)
        ld (v_w),a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (v_tl),de
        ld a,(v_cnt)
        add a,c
        cp MAXSPR+1
        jr c,.fits
        ld hl,v_lost
        inc (hl)
        ret
.fits:  ld a,(v_pn)             ; the pattern port at the first pattern
        call patsel
        call covered
.negc:  jr nz,.cut
        ld hl,(v_sa)            ; nothing over it: the tiles as they are, one run
        ld a,(v_nt)
        ld c,PATPORT
.run:   ld b,128
        otir
        dec a
        jr nz,.run
        ld b,0
        jr .att
.cut:   ld b,1
.att:   ld a,(v_nt)
.tile:  push af
        push bc
        ld hl,(v_tl)            ; the tile's place in the figure; mirrored: from the right
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (v_tl),hl
        ld a,(v_a2)
        and 8
        ld a,e
        jr z,.nm
        ld a,(v_w)
        sub e
        sub 4
.nm:    ld l,a
        rlca
        sbc a,a
        ld h,a
        ld bc,(v_x)
        add hl,bc               ; x of the tile, 4-pixel steps
        ld a,l
        ld (v_tx),a
        ld a,(v_y)
        add a,d
        ld (v_ty),a
        push hl
        pop bc
        ld h,b
        ld l,c
        pop bc
        push bc
        djnz .nocut
        push hl
        call cuttile
        pop hl
.nocut: add hl,hl
        add hl,hl
.neg_x: ld de,32
        add hl,de               ; X, 9 bits
        ld de,(v_ap)
        ld a,l
        ld (de),a
        inc de
        ld a,(v_dy)
        ld c,a
        ld a,(v_ty)
        add a,c
        add a,32
        ld (de),a               ; Y (a tile wholly off the play area is outside the clip window whatever its top bit)
        inc de
        ld a,h
        and 1
        ld c,a
        ld a,(v_a2)
        or c
        ld (de),a
        inc de
        ld a,(v_pn)
        ld c,a
        srl a
        or 0xC0
        ld (de),a               ; visible, fifth byte, pattern
        inc de
        ld a,c
        inc a
        ld (v_pn),a
        ld a,c
        and 1
        rrca
        rrca
        or 0x80
        ld (de),a               ; 4-bit, the pattern's half
        inc de
        ld (v_ap),de
        ld hl,v_cnt
        inc (hl)
        pop bc
        pop af
        dec a
        jp nz,.tile
        ret

; the pattern port at 4-bit pattern A
patsel: ld c,a
        srl a
        bit 0,c
        jr z,.e
        or 0x80
.e:     ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ret

; NZ when a cover drawn after this figure reaches its columns
covered: ld a,(v_left)
        or a
        ret z
        ld b,a
        ld hl,(v_rp)
.n:     ld de,RSIZE
        add hl,de
        ld a,(hl)
        cp COVER
        jr nz,.nx
        push hl
        inc hl
        ld e,(hl)               ; its x
        inc hl
        inc hl
        ld d,(hl)               ; its width
        pop hl
        ld a,(v_x)
        add a,-4                ; not-address: a tile may begin a step outside the figure
        ld c,a
        ld a,e
        add a,d
        sub c
        jp m,.nx                ; wholly to the left
        jr z,.nx
        ld a,(v_w)
        add a,8
        add a,c
        sub e
        jp m,.nx                ; wholly to the right
        jr z,.nx
        or 1
        ret
.nx:    djnz .n
        xor a
        ret

; the next tile (v_sa) out with the parts under later covers cut out. v_tx, v_ty = its place
cuttile: ld hl,(v_sa)
        ld de,v_tmp
        ld bc,128
        ldir
        ld (v_sa),hl
        ld a,(v_left)
        ld b,a
        ld hl,(v_rp)
.n:     ld de,RSIZE
        add hl,de
        ld a,(hl)
        cp COVER
        jr nz,.nx
        push hl
        push bc
        call cut1
        pop bc
        pop hl
.nx:    djnz .n
        ld hl,v_tmp
        ld bc,128 << 8 | PATPORT
        otir
        ret

; HL = a cover: its columns and rows inside the tile set to 0
cut1:   inc hl
        ld a,(v_tx)
        ld c,a
        ld a,(hl)
        sub c                   ; first column (may be negative)
        ld d,a
        inc hl
        ld b,(hl)               ; its line
        inc hl
        add a,(hl)              ; past the last column
        cp 4
        jp m,.c1
        ld a,4
.c1:    ld e,a
        ld a,d
        or a
        jp p,.c0
        xor a
.c0:    ld d,a                  ; columns D to E - 1
        ld a,e
        sub d
        ret z
        ret m
        ld a,(v_a2)
        and 8
        jr z,.nm
        ld a,4                  ; mirrored: counted from the other side
        sub e
        ld c,a
        ld a,4
        sub d
        ld e,a
        ld d,c
.nm:    inc hl
        ld a,(v_ty)
        ld c,a
        ld a,b
        sub c                   ; first row
        ld b,a
        add a,(hl)              ; past the last row
        cp 16
        jr c,.r1                ; 0-15
        jp m,.rn
        ld a,16
        jr .r1
.rn:    ret                     ; it ends above the tile
.r1:    ld c,a
        ld a,b
        or a
        jp p,.r0
        xor a
.r0:    ld b,a
        ld a,c
        sub b
        ret z
        ret c
        ld c,a                  ; C rows from row B
        ld a,b
        add a,a
        add a,a
        add a,a
        add a,d
        add a,d                 ; two bytes a column
        ld l,a
        ld h,high v_tmp         ; v_tmp stands at a page's start
        ld a,e
        sub d
        add a,a
        ld d,a                  ; D bytes a row
.row:   push hl
        ld b,d
.b:     ld (hl),0
        inc l
        djnz .b
        pop hl
        ld a,l
        add a,8
        ld l,a
        dec c
        jr nz,.row
        ret

; ---- the sprites change over: v_cnt attributes from v_atb, the rest of the last picture's hidden
; the outline and the gaps inside the figures have the colour of the room, as the original shows them: the paper of the game's own
; colours for the next picture; written when it changes, with the picture
room:   ld a,(SITE_LOCAL_ROOM_COLOUR)
        and 0x78                ; its paper and bright
        ld hl,v_room
        cp (hl)
        ret z
        ld (hl),a
        rrca
        rrca
        rrca
        ld e,a
        ld d,0
        ld hl,papers
        add hl,de
        ld c,(hl)
        ld a,2                  ; not-address: pixel 2 of each palette
        ld b,NPAL
.k:     nextreg 0x40,a
        ld e,a
        ld a,c
        nextreg 0x41,a
        ld a,e
        add a,16
        djnz .k
        ret
papers: db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6      ; the Spectrum's papers, RRRGGGBB, then the bright ones
        db 0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF

flip:   ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,(v_cnt)
        or a
        jr z,hide
        ld hl,v_atb
        ld c,SPRPORT
.s:     ld b,5
        otir
        dec a
        jr nz,.s
hide:   ld a,(v_shown)
        ld b,a
        ld a,(v_cnt)
        ld (v_shown),a
.h:     cp b
        ret nc
        nextreg 0x34,a
        nextreg 0x38,0
        inc a
        jr .h
code_end:
        ASSERT code_end <= 0x2600

        ORG 0x2600              ; not-address: the page's variables
v_spd:  db 0
v_wspd: db 0
v_n:    db 0
v_nfig: db 0
v_lost: db 0
v_mode: db 0
v_mask: db 0
v_y:    db 0
v_x:    dw 0
v_a2:   db 0
v_w:    db 0
v_nt:   db 0
v_tx:   db 0
v_ty:   db 0
v_dy:   db 0
v_cnt:  db 0
v_shown: db 0
v_half: db 0
v_pn:   db 0
v_left: db 0
v_rp:   dw 0
v_sa:   dw 0
v_tl:   dw 0
v_ap:   dw 0
v_last: dw 0
v_el:   dw 0
v_wt:   dw 0
v_calls: db 0
v_room: db 0                    ; the room's colour the outline has now
; the original's time of the show routine in video lines, by the shutter's step; 23: the whole picture with its colours
v_time: dw 203,222,236,251,266,280,295,309,324,339,353,353,353,339,324,310,295,281,266,252,237,223,203,209
        ASSERT $ <= 0x2700
        ORG 0x2700              ; not-address: the tile being cut (a page's start)
v_tmp:  ds 128,0
        ORG 0x2800              ; not-address: the attributes of the next picture
v_atb:  ds MAXSPR*5,0
v_rec:  ds NREC*RSIZE,0
        ASSERT $ <= 0x2A00
        ORG 0x2A00              ; not-address: by graphic: its picture (COVER: no figure); filled when the build is made
v_ft:   ds NGFX,COVER
        ORG 0x2B00              ; not-address: by graphic: palette offset x 16
v_pal:  ds NGFX,0
        ORG 0x2C00              ; not-address: by picture: page, address, tiles, width, tile places; filled when the build is made
v_fr:   ds 64*8,0
v_tiles: ds 0x400,0             ; not-address: the tile places (x in 4-pixel steps, y)
vars_end:
        ASSERT vars_end <= HW_SCREEN

; ---- setup (stub bank): the sprite palettes, the clip window on the play area, every sprite hidden, sprites on
        ORG 0xD000              ; not-address: the loader stub's own setup origin
setup:  nextreg 0x4B,0          ; 4-bit pixel 0 is transparent
        nextreg 0x43,0x20       ; the sprites' first palette, writes go on by themselves
        ld hl,pal
        ld b,NPAL
        ld c,1
.c:     ld a,c
        nextreg 0x40,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        xor a
        nextreg 0x44,a          ; pixel 2: black until the first picture (room)
        nextreg 0x44,a
        ld a,c
        add a,16
        ld c,a
        djnz .c
        xor a
.hide:  nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.hide
        nextreg 0x1C,0x02       ; the sprites' clip window: 0-255, 0-79
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,PLINES-1
        nextreg 0x15,0x01       ; sprites on, in front of the screen, clipped to it
        ret
; the figures' colours, 9 bits each (RRRGGGBB, the last blue bit): the player, the walking creature, the ball, the bell, shot and
; hit: all black, as in the original
pal:    db 0,0
        db 0,0
        db 0,0
        db 0,0
        db 0,0
NPAL    EQU ($-pal)/2
setup_end:

        SAVEBIN "marsport_stubs.bin",stubs,stubs_end-stubs
        SAVEBIN "marsport_page.bin",page,vars_end-page
        SAVEBIN "marsport_setup.bin",setup,setup_end-setup
