; Throne of Fire (48K) - the persons as hardware sprites over the game's own room. Facts: games/throne_of_fire.md; sites:
; docs/sites/throne_of_fire.json; engine nexclash/throne_of_fire.py.
;
; The game composes each person into its room buffer (0xE000, laid out like the screen) and copies the buffer to the screen. The
; build lets the game's own composer run, at its own speed and with its own registers, but sends its buffer writes to a spare
; page at 0x2000 (the base byte of the address routine is changed for that one call): the buffer and the screen then hold the
; bare room. Each composed part is noted; after the screen copy its ready-made pictures are put up as sprites.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

SPAGE   EQU 25                  ; not-address: Next page of the state (bank 12's upper half)
SCRPG   EQU 26                  ; not-address: the spare page the composer writes into (slot 1 while it runs)
PICPG   EQU 32                  ; not-address: the first page of the ready-made patterns
PHOME   EQU 11                  ; not-address: the game's own page of slot 3
ST      EQU 6*0x2000            ; not-address: slot 6, the state page while a hook works
PIC     EQU 3*0x2000            ; not-address: slot 3 while a pattern is uploaded
BUFHI   EQU 0x20                ; not-address: the composer's buffer base byte while it writes into the spare page
MAXP    EQU 12                  ; not-address: parts a view holds
MAXF    EQU 12                  ; not-address: front pictures a view holds
NSPR    EQU 128
VARX    EQU 0xE220              ; not-address: the part's column, two bytes added (a variable in the buffer's unshown lines)
VARPIC  EQU 0xE120              ; not-address: the part's picture number and man (the same)
VARREC  EQU 0xDFC0              ; not-address: the two views' records, 32 bytes each
CROWN5  EQU 0xD62A              ; not-address: the two bytes of head 1 the game ORs its crown dot into
CROWN12 EQU 0xD638              ; not-address: the second of them
BUFTOP  EQU 0xE040              ; not-address: the first buffer line that goes to the screen
BUFMID  EQU 0xE800              ; not-address: the buffer's second third
; R: what each place adds to R's value at save so that R is the original's where it goes on (measured by the verify)
K_COMP  EQU 79
K_REAL  EQU 84
K_FRONT EQU 84
K_VIEW  EQU 84
K_COPY  EQU 84
K_AFTER EQU 84
K_DEATH EQU 84
K_END   EQU 84
K_PRINCE EQU 85
K_SHOW  EQU 84
K_CLEAR EQU 84
K_OUT   EQU 14
V_CUR   EQU ST+0                ; not-address: the view being listed (0, 1; 2 = the three princes)
V_END   EQU ST+1                ; not-address: 1 = the ending runs: the composer writes the real buffer
V_ROOM  EQU ST+2                ; not-address: two bytes, the rooms on screen
V_PG    EQU ST+4                ; not-address: the game's page of slot 6
V_SPR   EQU ST+5                ; not-address: the next sprite
V_SHOWN EQU ST+6                ; not-address: sprites on show
V_YOFF  EQU ST+7                ; not-address: added to every sprite line (64 on the prince screen)
V_PAL   EQU ST+8                ; not-address: attribute byte 2 without the x bit: palette and mirror
V_LEFT  EQU ST+9                ; not-address: the picture's left dot (word)
V_TOP   EQU ST+11               ; not-address: its top line (word)
V_W     EQU ST+13               ; not-address: its width in dots
V_D     EQU ST+14               ; not-address: the part's record: row, column, number, man, item, place, crown dots
V_X     EQU ST+15               ; not-address:
V_P     EQU ST+16               ; not-address:
V_R     EQU ST+17               ; not-address:
V_K     EQU ST+18               ; not-address:
V_Q     EQU ST+19               ; not-address:
V_HV    EQU ST+20               ; not-address:
V_V     EQU ST+21               ; not-address: the view being drawn
V_MIR   EQU ST+22               ; not-address: 8 = mirrored
V_OVF   EQU ST+23               ; not-address: parts or sprites that found no room (a count)
CACHE   EQU ST+0x80             ; not-address: 128 words, the pattern each sprite slot holds
LISTS   EQU ST+0x200            ; not-address: three views of 128 bytes: parts, fronts, then MAXP x 7 and MAXF x 3
POFF1   EQU ST+0x380            ; not-address: copy of the head places 0x9E2F (by picture number)
POFF2   EQU ST+0x480            ; not-address: copy of the held item places 0xDABF
PCODE   EQU ST+0x600            ; not-address: the page's code
PTAB    EQU ST+0xC00            ; not-address: 128 words: each picture's record (0 none)

        ORG 0x3903              ; not-address: behind 0x3901 and 0x3902, which the game reads (0xFFC2, 0xFFC8) and must find as FF
; ---- the composer 0x9D48: LD HL,($E220) -> JP e_comp ------------------------------------------------------------
e_comp: call save
        ld a,(CROWN5)            ; the crown dots the game ORs into head 1 (slot 6: read before the state page)
        and 4
        ld c,a
        ld a,(CROWN12)
        and 4
        add a,a
        or c
        rrca
        rrca
        ld c,a
        call map
        ld a,(V_END)
        or a
        jr nz,cm_real
        call record
        call boost
        ld hl,20
        add hl,sp               ; the composer's caller
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (tr_ret+1),de
        ld de,tr_out
        ld (hl),d
        dec hl
        ld (hl),e
        ld a,BUFHI
        ld (SITE_LOCAL_BUF_BASE+1),a
        call unmap
        ld a,K_COMP
        call rest
        jp tr_in
cm_real:
        call unmap
        ld a,K_REAL
        call rest
call_comp:
        ld hl,(VARX)
        jp SITE_LOCAL_COMPOSER_BODY
; ---- the front picture: CALL $777A -> CALL e_front ---------------------------------------------------------------
e_front:
        call SITE_LOCAL_FRONT_PLACE
        call save
        call map
        call front
        call unmap
        ld a,K_FRONT
        call rest
        ret
; ---- a view's turn: LD A,(IY+0) -> CALL e_view --------------------------------------------------------------------
e_view: call save
        call map
        ld hl,2
        add hl,sp               ; saved IY
        ld a,(hl)
        rlca
        rlca
        rlca
        and 1
        ld (V_CUR),a
neg_view:
        call empty
        call unmap
        ld a,K_VIEW
        call rest
        ld a,(iy+0)             ; the displaced instruction
        ret
; ---- the copy of the composed views to the screen 0x9862: LD HL,$E040 -> JP e_copy ---------------------------------
e_copy: call save
        ld a,(VARREC+1)
        and 0x7F
        ld b,a
        ld a,(VARREC+33)
        and 0x7F
        ld c,a
        call map
        call rooms
        ld hl,20
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (tr_copy+1),de
        ld de,e_after
        ld (hl),d
        dec hl
        ld (hl),e
        call unmap
        ld a,K_COPY
        call rest
        ld hl,BUFTOP             ; the displaced instruction
        jp SITE_LOCAL_COPY_BODY
e_after:
        call save
        call map
        call show_play
        call owe
        call unmap
        ld a,K_AFTER
        call rest
        jp tr_copy
; ---- a man dies, 0x7B39: LD A,(IX+4) -> JP e_death -----------------------------------------------------------------
e_death:
        call save
        ld a,(ix+4)
        cp 6
        jr z,de_no
        call death
de_no:  ld a,K_DEATH
        call rest
        ld a,(ix+4)             ; the displaced instruction
        jp SITE_LOCAL_DEATH_BODY
; ---- the ending 0x71AE: PUSH IX / LD C,(IX+5) -> JP e_end ----------------------------------------------------------
e_end:  call save
        call map
neg_end:
        ld a,1
        ld (V_END),a
        call empty_all
        call show_play
        call unmap
        ld a,K_END
        call rest
        push ix                 ; the displaced instructions
        ld c,(ix+5)
        jp SITE_LOCAL_END_BODY
; ---- the game starts again: CALL $9B03 at 0x602A -> CALL e_prince ---------------------------------------------------
e_prince:
        call save
        call map
        xor a
        ld (V_END),a
        call empty_all
        ld a,2
        ld (V_CUR),a
        call unmap
        ld a,K_PRINCE
        call rest
        jp SITE_LOCAL_PRINCE_BODY
; ---- the prince screen is on: LD HL,$0900 at 0x671A -> CALL e_show --------------------------------------------------
e_show: call save
        call map
        call show_prince
        call unmap
        ld a,K_SHOW
        call rest
        ld hl,$0900             ; the displaced instruction
        ret
; ---- the screen is cleared: LD HL,$5800 at 0x60A0 -> CALL e_clear ----------------------------------------------------
e_clear:
        call save
        call map
        call cleared
        call unmap
        ld a,K_CLEAR
        call rest
        ld hl,HW_ATTR            ; the displaced instruction
        ret

save:   ex (sp),hl
        push af
        push bc
        push de
        exx
        push hl
        push de
        push bc
        exx
        push ix
        push iy
        HLIB_SPEED_IN_SP
        pop bc
        ld a,r
        ld c,a
        push bc                 ; B = the caller's speed, C = R
        jp (hl)
; rest: A = what R has to move on from its value at save; returns to the hook's tail with every register as at entry
rest:   ld e,a
        pop hl
        pop bc
        ld a,c
        add a,e
        xor c
        and 0x7F
        xor c
        ld d,a
        ld a,b
neg_spd:
        nextreg 0x07,a
        ld a,d
neg_r:  ld r,a
neg_ix: pop iy
        pop ix
        exx
        pop bc
        pop de
        pop hl
        exx
        pop de
        pop bc
        pop af
        ex (sp),hl
        ret
; map / unmap: the state page at slot 6, the game's page kept. A lost, BC kept.
map:    push bc
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x56
        out (c),a
        inc b
        in a,(c)
        nextreg 0x56,SPAGE
        ld (V_PG),a
        pop bc
        ret
unmap:  ld a,(V_PG)
        nextreg 0x56,a
        ret
; death: IX = the view's record. Its men are composed into the real buffer, the front pictures drawn over them again and the view
; copied to the screen, so that the game's own dissolve eats them; its sprites go.
death:  call map
        ld a,(V_END)
        or a
        jp nz,unmap
        ex af,af'
        push af
        ex af,af'
        push ix
        pop hl
        ld a,l
        rlca
        rlca
        rlca
        and 1
        ld (V_V),a
        call lbase              ; HL = the view's list
        ld a,(hl)
        or a
        ld b,a
        call unmap
        ld a,b
        or a
        jp z,dt_out
        ld hl,(VARX)
        push hl
        ld hl,(VARPIC)
        push hl
        ld a,(SITE_LOCAL_ITEM_KIND+1)
        ld h,a
        ld a,(SITE_LOCAL_ITEM_PLACE+1)
        ld l,a
        push hl
        ld c,0                  ; C = the part
dt_p:   push bc
        call map
        ld a,c
        call rec_at             ; HL = part C of view V_V
        ld d,(hl)
        inc hl
        ld e,(hl)               ; column
        inc hl
        ld c,(hl)               ; number
        inc hl
        ld b,(hl)               ; man
        inc hl
        ld a,(hl)
        ld (SITE_LOCAL_ITEM_KIND+1),a
        inc hl
        ld a,(hl)
        ld (SITE_LOCAL_ITEM_PLACE+1),a
        call unmap
        ld a,e
        ld (VARX),a
        xor a
        ld (VARX+1),a
        ld (VARPIC),bc
neg_death:
        call call_comp
        pop bc
        inc c
        djnz dt_p
        pop hl
        ld a,h
        ld (SITE_LOCAL_ITEM_KIND+1),a
        ld a,l
        ld (SITE_LOCAL_ITEM_PLACE+1),a
        pop hl
        ld (VARPIC),hl
        pop hl
        ld (VARX),hl
        ld c,0                  ; the front pictures of the view again, over the men
dt_f:   push bc
        call map
        call lbase
        inc hl
        ld a,c
        cp (hl)
        jr nc,dt_fx
        call front_at
        push hl
        pop ix
        call unmap
        call draw_front
        pop bc
        inc c
        jr dt_f
dt_fx:  pop bc
        call unmap
dt_out: call map
        ld a,(V_V)
        push af
        call lbase
        ld (hl),0
        inc hl
        ld (hl),0
        call show_play
        call unmap
        pop af
        call copy_view
        ex af,af'
        pop af
        ex af,af'
        ret
; draw_front: IX = the picture, DE = the buffer address: the game's own loop
draw_front:
        ld hl,df_ret
        push hl
        push hl
        ld b,8
        jp SITE_LOCAL_FRONT_LOOP
df_ret: ret
; copy_view: A = the view: its half of the buffer's lines 16-103 to the screen (what 0x9862 does for both)
copy_view:
        and 1
        add a,a
        add a,a
        add a,a
        add a,a
        ld c,a                  ; the column it starts at
        ld hl,BUFTOP
        ld b,6
        call cv_th
        ld hl,BUFMID
        ld b,5
cv_th:  push bc
        push hl
        ld a,l
        add a,c
        ld l,a
        ld b,8
cv_l:   push bc
        push hl
        ld d,h
        ld e,l
        ld a,d
        sub 0xA0
        ld d,a
        ld bc,16
        ldir
        pop hl
        inc h
        pop bc
        djnz cv_l
        pop hl
        ld a,l
        add a,32
        ld l,a
        pop bc
        djnz cv_th
        ret
rom_end:
        SAVEBIN "tf_rom.bin",e_comp,rom_end-e_comp

; ---- the trampoline in the game's free bytes: slot 1 is the spare page only between its two halves -------------------
        ORG SITE_SCRATCH_AREA
tr_in:  nextreg 0x51,SCRPG
tr_fast: nextreg 0x07,0      ; speed: inside the hook: tr_fast+3 = 7 MHz or the caller's speed (boost), given back at tr_back
        ld hl,(VARX)        ; the displaced instruction
        jp SITE_LOCAL_COMPOSER_BODY
tr_out: nextreg 0x51,0xFF
        push af
tr_back: ld a,0             ; operand set by boost: the caller's speed
neg_7:  nextreg 0x07,a
        push bc
        ld a,r
        ld c,a
        sub K_OUT
        xor c
        and 0x7F
        xor c
neg_rout:
        ld r,a
        ld a,0xE0
        ld (SITE_LOCAL_BUF_BASE+1),a
        pop bc
        pop af
tr_ret: jp 0
tr_copy:
        jp 0
area_end:
        SAVEBIN "tf_area.bin",tr_in,area_end-tr_in

; ---- the state page's own code ----------------------------------------------------------------------------------------
        ORG PCODE
; boost: the part's composer at 7 MHz when the hooks' time is owed (the composer writes a page the screen does not show), so
; that a pass takes what the original's takes. The part after next pays, over the passes the two balance. Called from
; e_comp with save's words on the stack: the caller's speed is the byte at SP+3.
boost:  ld hl,3
        add hl,sp
        ld a,(hl)
        and 3
        ld c,a                  ; the caller's speed
        ld (tr_back+1),a
        ld a,(VARPIC)
        and 0x7F
        cp 59
        jr nc,bo_set            ; draws nothing
        ld hl,GAIN
        add hl,a
        ld e,(hl)
        ld a,e
        srl a
        add a,128
        ld d,a
        ld a,(V_DEBT)
        cp d
        jr c,bo_set             ; less than half the gain owed: not this part
        sub e
        ld (V_DEBT),a
        ld a,c
        or a
        jr nz,bo_set            ; the caller is fast already
        ld c,1
bo_set: ld a,c
        ld (tr_fast+3),a
        ret
; owe: a screen copy's hooks have been paid for: 9 and 1.75 a sprite, in 256 T (measured: about 2300 T and 440 T a sprite)
owe:    ld a,(V_SPR)
        ld e,a
        srl a
        ld d,a
        srl a
        add a,d
        add a,e
        add a,9
        ld d,a
        ld a,(V_DEBT)
        add a,d
        jr nc,ow_set
        ld a,255
ow_set: ld (V_DEBT),a
        ret
; lbase: HL = view V_V's list
lbase:  ld a,(V_V)
lbase_a:
        ld h,a
        ld l,0
        srl h
        rr l                    ; view * 128
        push de
        ld de,LISTS
        add hl,de
        pop de
        ret
; rec_at: A = part -> HL (view V_V)
rec_at: ld e,a
        ld d,7
        mul d,e
        call lbase
        inc hl
        inc hl
        add hl,de
        ret
; front_at: A = front -> HL = picture, DE = buffer address (view V_V)
front_at:
        ld e,a
        ld d,3
        mul d,e
        call lbase
        add hl,90
        add hl,de
        ld a,(hl)
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld l,a
        ld h,$C0                ; not-address: the front pictures' page byte
        ret
; empty: the current view's list
empty:  ld a,(V_CUR)
        call lbase_a
        ld (hl),0
        inc hl
        ld (hl),0
        ret
empty_all:
        xor a
        ld (LISTS),a
        ld (LISTS+1),a
        ld (LISTS+128),a
        ld (LISTS+129),a
        ld (LISTS+256),a
        ld (LISTS+257),a
        ret
; record: the part the composer is about to make. C = crown dots; the game's registers are on the stack above our return
record: ld a,(VARPIC)
        and 0x7F
        cp 8
        ret z                   ; no such picture
        cp 59
neg_59: ret nc                  ; 59 and up draw nothing
        ld a,(V_CUR)
        call lbase_a
        ld a,(hl)
        cp MAXP
        jr nc,full
        inc (hl)
        inc hl
        inc hl
        ld e,a
        ld d,7
        mul d,e
        add hl,de
        ex de,hl
        ld hl,2+13
        add hl,sp               ; saved D
        ld a,(hl)
        ld (de),a
        inc de
        ld hl,(VARX)
        ld a,l
        add a,h
        ld (de),a
        inc de
        ld hl,(VARPIC)
        ld a,l
        ld (de),a
        inc de
        ld a,h
        ld (de),a
        inc de
        ld a,(SITE_LOCAL_ITEM_KIND+1)
        ld (de),a
        inc de
        ld a,(SITE_LOCAL_ITEM_PLACE+1)
        ld (de),a
        inc de
        ld a,c
        ld (de),a
        ret
full:   ld hl,V_OVF
        inc (hl)
        ret
; front: a picture drawn in front: IX = it, DE = its buffer address (both saved above our return)
front:  ld a,(V_CUR)
        cp 2
        ret nc
        call lbase_a
        inc hl
        ld a,(hl)
        cp MAXF
        jr nc,full
        inc (hl)
        ld e,a
        ld d,3
        mul d,e
        add hl,89
        add hl,de
        ex de,hl
        ld hl,2+4
        add hl,sp
        ld a,(hl)               ; IX low
        ld (de),a
        inc de
        ld hl,2+12
        add hl,sp
        ld a,(hl)
        ld (de),a
        inc de
        inc hl
        ld a,(hl)
        ld (de),a
        ret
; rooms: B, C = the two views' rooms: a view whose room changed loses its sprites before the copy; the other's stay
rooms:  ld a,(V_ROOM)
        cp b
        jr z,ro_one
        ld a,b
        ld (V_ROOM),a
        ld d,0
        ld a,(V_MID)
        ld e,a
        push bc
        call blank
        pop bc
ro_one: ld a,(V_ROOM+1)
        cp c
        ret z
        ld a,c
        ld (V_ROOM+1),a
        ld a,(V_MID)
        ld d,a
        ld a,(V_SHOWN)
        ld e,a
; blank: the sprites D up to E off the screen (the count on show stays: the next draw writes or hides them)
blank:  ld a,e
neg_room:
        sub d
        ret z
        ret c
        ld e,a
        ld a,d
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld c,0x57
        xor a
bk_l:
        out (c),a
        out (c),a
        out (c),a
        out (c),a
        dec e
        jr nz,bk_l
        ret
; cleared: the screen is cleared: the two views' lists empty, no sprite on show
cleared:
        xor a
        ld (LISTS),a
        ld (LISTS+1),a
        ld (LISTS+128),a
        ld (LISTS+129),a
        ld (V_SPR),a
neg_clr:
        jp hide_sprites
show_prince:
        ld a,64
neg_prince:
        ld (V_YOFF),a
        xor a
        ld (V_SPR),a
        ld e,191
        ld d,0
        call clip
        ld a,2
        call view
        jp hide_sprites
show_play:
        xor a
        ld (V_YOFF),a
        ld (V_SPR),a
        ld e,103
        ld d,16
        call clip
        xor a
        call view
        ld a,(V_SPR)
        ld (V_MID),a            ; where the second view's sprites begin
        ld a,1
        call view
        jp hide_sprites
clip:   nextreg 0x1C,2
        nextreg 0x19,0
        nextreg 0x19,255
        ld a,d
        nextreg 0x19,a
        ld a,e
        nextreg 0x19,a
        ret
; view: A = view: its parts in the game's order, then the front pictures over them
view:   ld (V_V),a
        call lbase
        ld a,(hl)
        or a
        ret z                   ; nobody in it: the front pictures are on the screen already
        ld b,a
        ld c,0
vw_p:   push bc
        ld a,c
        call rec_at
        ld de,V_D
        ld bc,7
        ldir
        call part
        pop bc
        inc c
        djnz vw_p
        ld c,0
vw_f:   call lbase
        inc hl
        ld a,c
        cp (hl)
        ret nc
        push bc
        call front_at           ; HL = picture, DE = buffer address
        push hl
        ld a,e
        and 31
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld (V_LEFT),hl
        ld a,d
        and 0x18
        ld c,a
        ld a,e
        rlca
        rlca
        rlca
        and 7
        or c
        add a,a
        add a,a
        add a,a
        ld l,a
        ld (V_TOP),hl
        ld a,(V_V)              ; the view's ink: its one attribute
        add a,a
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld de,HW_ATTR+5*32
        add hl,de
        ld a,(hl)
        and 7
        or 8
        swapnib
        ld (V_PAL),a
        xor a
        ld (V_MIR),a
        pop hl
        ld a,l                  ; 0x08, 0x10 ... 0x70 -> picture 112 + 0, 1 ... 13
        cp 0x80                 ; 0xA8 and 0xB0 (the pictures 0xBFE8 + 0xC0 gives) take the free places of
        jr c,vw_near            ; 0x18 and 0x20: past 127 the picture table is over
neg_far:
        sub 0x90
vw_near:
        rrca
        rrca
        rrca
        and 31
        add a,112-1
neg_front:
        call emit
        pop bc
        inc c
        jr vw_f
; part: V_D.. = one record: the body, then the head or the held item, placed as 0x9D48 places them
part:   ld a,(V_P)
        and 0x80
        rrca
        rrca
        rrca
        rrca
        ld (V_MIR),a            ; 8 = mirrored
        ld a,(V_P)
        and 0x7F
        ld c,a                  ; C = the picture number
        sub 9
        cp 4
        jr nc,pt_x
        ld a,(V_X)
        and 0xFE
        ld (V_X),a
pt_x:   ld a,(V_R)
        rlca
        rlca
        rlca
        and 3                   ; the man's side
        swapnib
        ld b,a
        ld a,(V_MIR)
        or b
        ld (V_PAL),a
        ld a,(V_X)
        ld e,a
        ld d,8
        mul d,e
        ld (V_LEFT),de
        ld a,(V_D)
        ld e,a
        ld d,8
        mul d,e
        ld (V_TOP),de
        ld a,c
        push bc
        call emit
        pop bc
        ld a,(V_W)              ; the body's width in dots, 0 = no picture
        or a
        ret z
        rrca
        rrca
        rrca
        and 31
        ld b,a                  ; B = width in cells
        ld a,(V_R)
        rla
        jr c,pt_item
        ld l,c
        ld h,0
        add hl,hl
        ld de,POFF1
        jr pt_off
pt_item:
        ld a,(V_Q)
        add a,a
        ld l,a
        ld h,0
        ld de,POFF2
pt_off: add hl,de
        ld a,(hl)               ; lines and rows
        inc hl
        ld c,(hl)               ; dots and columns
        ld e,a
        rrca
        rrca
        rrca
        and 31
        ld d,a
        ld a,(V_D)
        add a,d
        sub 2
        and 31
        cp 29
        jr c,pt_r
        sub 32
pt_r:   ld l,a
        rla
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,e
        and 7
        add hl,a
        ld (V_TOP),hl
        ld a,c
        rrca
        rrca
        rrca
        and 31
        ld d,a                  ; D = columns
        ld a,c
        and 7
        ld e,a                  ; E = dots
        ld a,(V_MIR)
        or a
        ld a,(V_X)
        jr nz,pt_m
        add a,d
        jr pt_c
pt_m:   add a,b
        inc a
        sub d
        ld d,a
        ld a,8
        sub e
        ld e,a
        ld a,d
pt_c:   sub 2                   ; the window starts two columns left
        ld l,a
        rla
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,e
        add hl,a
        ld (V_LEFT),hl
        ld a,(V_R)
        rla
        jr c,pt_i2
        ld a,(V_R)
        and 0xE0
        rlca
        rlca
        rlca
        ld c,a                  ; head j
        ld a,(V_R)
        cp 0x20
        jr c,pt_h
        and 0x1F
        jr nz,pt_h
        ld a,c
        add a,3
        ld c,a
pt_h:   ld a,c
        cp 1
        jr nz,pt_h2
        ld a,(V_HV)
        or a
        jr z,pt_h2
        add a,6
        ld c,a
pt_h2:  ld a,c
        add a,64
        jp emit
pt_i2:  ld a,(V_MIR)
        or 4*16                 ; weapons: their own palette
        ld (V_PAL),a
        ld a,(V_K)
        add a,80
; emit: A = picture: its tiles as sprites at V_LEFT, V_TOP, palette and mirror V_PAL
emit:   ld l,a
        ld h,0
        add hl,hl
        ld de,PTAB
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        or h
        ld (V_W),a
        ret z
        ld a,(hl)
        ld (V_W),a
        inc hl
        ld b,(hl)
        inc hl
        ld a,b
        or a
        ret z
em_l:   push bc
        ld a,(V_SPR)
        cp NSPR
        jr nc,em_full
        ld c,a                  ; C = the sprite
        ld a,(hl)               ; dx
        inc hl
        ld e,a
        rla
        sbc a,a
        ld d,a
        ld a,(V_PAL)
        and 8
        jr z,em_x
        push hl                 ; mirrored: width - 16 - dx
        ld a,(V_W)
        sub 16
        ld l,a
        ld h,0
        or a
        sbc hl,de
        ex de,hl
        pop hl
em_x:   push hl
        ld hl,(V_LEFT)
        add hl,de
        add hl,32
        ex (sp),hl              ; HL = record, (SP) = sprite x
        ld a,(hl)               ; dy
        inc hl
        ld e,a
        rla
        sbc a,a
        ld d,a
        push hl
        ld hl,(V_TOP)
        add hl,de
        add hl,32
        ld a,(V_YOFF)
        add hl,a
        ld a,l
        pop hl
        ld b,a                  ; B = sprite y
        ld e,(hl)               ; pattern
        inc hl
        ld d,(hl)
        inc hl
        ex (sp),hl              ; HL = x, (SP) = next tile
        push hl
        call upload
        ld a,c
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        pop hl
        ld c,0x57
        out (c),l
        ld d,a
        ld a,(V_EMY)
        out (c),a
        ld a,(V_PAL)
        ld e,a
        ld a,h
        and 1
        or e
        out (c),a
        ld a,d
        srl a
        or 0xC0
        out (c),a
        ld a,d
        rrca
        rrca
        and 0x40
        or 0x80
        out (c),a
        ld hl,V_SPR
        inc (hl)
        pop hl
        pop bc
        dec b
        jp nz,em_l
        ret
em_full:
        ld hl,V_OVF
        inc (hl)
        pop bc
        ret
; upload: C = sprite slot, DE = pattern, B = sprite y (kept in V_EMY)
upload: ld a,b
        ld (V_EMY),a
        ld l,c
        ld h,0
        add hl,hl
        ld a,l
        add a,0x80              ; not-address: CACHE's low byte
        ld l,a
        ld a,h
        adc a,CACHE>>8
        ld h,a
        ld a,(hl)
        cp e
        jr nz,up_do
        inc hl
        ld a,(hl)
        cp d
        ret z
        dec hl
up_do:
neg_up: ld (hl),e
        inc hl
        ld (hl),d
        push bc
        ld a,c
        srl a
        ld h,a
        ld a,c
        rrca
        and 0x80
        or h
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,e                  ; page = first + pattern / 64
        rlca
        rlca
        and 3
        ld h,a
        ld a,d
        add a,a
        add a,a
        or h
        add a,PICPG
        nextreg 0x53,a
        ld a,e
        and 63
        ld d,a
        ld e,128
        mul d,e
        ld hl,PIC
        add hl,de
        ld bc,0x5B
        DUP 128
        outinb
        EDUP
        nextreg 0x53,PHOME
        pop bc
        ret
; hide: the sprites from V_SPR to the ones on show
hide_sprites:   ld a,(V_SPR)
        ld e,a
        ld a,(V_SHOWN)
        ld d,a
        ld a,e
        ld (V_SHOWN),a
        ld a,d
        sub e
        ret z
        ret c
        ld d,a
        ld a,e
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld c,0x57
        xor a
hd_l:
neg_hide:
        out (c),a
        out (c),a
        out (c),a
        out (c),a
        dec d
        jr nz,hd_l
        ret
page_end:
        SAVEBIN "tf_page.bin",PCODE,page_end-PCODE

V_EMY   EQU ST+24               ; not-address: the sprite line of the tile in hand
V_DEBT  EQU ST+26               ; not-address: time the hooks have cost and not yet given back, 128 = none, in 256 T
GAIN    EQU ST+0x580            ; not-address: by picture number: the time 7 MHz saves on that part, in 256 T
V_MID   EQU ST+25               ; not-address: the first sprite of the second view

; ---- the loader stub's part: palettes, sprites on, every sprite hidden --------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,colours
        ld b,0
st_o:   ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz st_o
        nextreg 0x4B,0
        xor a
st_h:   nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,st_h
        nextreg 0x1C,2
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,16
        nextreg 0x19,103
        nextreg 0x15,0x01       ; sprites on, sprite 127 in front
        ret
colours:
setup_end:
        SAVEBIN "tf_setup.bin",setup,setup_end-setup
