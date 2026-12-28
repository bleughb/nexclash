; Teenage Mutant Hero Turtles (Image Works 1990, 48K): every figure as hardware sprites over the scenery, from ready-made pictures.
; Engine nexclash/teenage_mutant_hero_turtles.py, facts games/teenage_mutant_hero_turtles.md; every game address is a SITE_* name
; (docs/sites/teenage_mutant_hero_turtles.json).
; The game builds each pass's view in a buffer (scenery, then the figures), then copies it to the screen. Here the figure routines only
; note the sprite (and put a picture's patterns into the pattern memory when it is not there: least recently used, never one on show),
; then wait the time the drawing took; the copy's hook puts the pass's sprites on show in one go.
; The game runs with interrupts off and has no free memory: the entries are free bytes of the 48K ROM (alt ROM image), the rest a page
; of RAM at slot 0 with its own stack and the patterns at slot 1; both are back to ROM outside a hook.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks, at slot 0
PG_PAT  EQU 28                                  ; not-address: the patterns, 64 a page, at slot 1
ROM_ORG EQU 0x386E                              ; not-address: free bytes (0xFF) of the 48K ROM, alt ROM image
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin
SLOT1   EQU 0x2000                              ; not-address: where a page of slot 1 stands
PICS    EQU 72                                  ; not-address: pictures: 64 big ones, the street turtle's 8
SMALL   EQU 64                                  ; not-address: the first of the street turtle's
PIECES  EQU 6                                   ; not-address: most sprites a picture
MOST    EQU 128                                 ; not-address: sprites
SLOTS   EQU 128                                 ; not-address: patterns of 4 bits
LEVELS  EQU 48                                  ; not-address: levels with colours in the table
GROUPS  EQU 16                                  ; not-address: sixteens of the sprite palette
        INCLUDE "lib/hlib_speed.asm"

; =============================== entries, in the alt ROM image ===============================
        MACRO ENTER
        nextreg 0x50,PG_HOOK
        ld (v_sp),sp
        ld sp,HSTACK
        ENDM
        MACRO LEAVE
        ld sp,(v_sp)
        nextreg 0x50,0xFF
        ENDM
        ORG ROM_ORG
; the plotters: the original's early return (column, line), then the sprite instead of the drawing
t_plain:  ld a,c
          cp 28                                 ; not-address: columns
          ret nc
          ld a,b
          cp 144                                ; not-address: lines
          ret nc
          ENTER
          xor a
          call h_draw
          LEAVE
          ret
t_mirror: ld a,c
          cp 28                                 ; not-address: columns
          ret nc
          ld a,b
          cp 144                                ; not-address: lines
          ret nc
          ENTER
          ld a,8                                ; attribute 2's mirror bit
          call h_draw
          LEAVE
          ret
; the street turtle: the routine whole, its two cells' colour writes with it
t_small:  ENTER
          call h_small
          LEAVE
          ret
t_show:   ENTER
          call h_show
          LEAVE
          ld (SITE_LOCAL_COPY_SAVE),sp
          jp SITE_LOCAL_COPY_ON
t_new:    ENTER
          call h_new
          LEAVE
          ld (SITE_LOCAL_PASS_SAVE),sp
          jp SITE_LOCAL_PASS_ON
t_clear:  ENTER
          call h_clear
          LEAVE
          xor a
          out (0xFE),a
          jp SITE_LOCAL_CLEAR_ON
t_msg:    ENTER
          call h_msg
          LEAVE
          jp SITE_LOCAL_MESSAGE_PRINT
t_end:    ENTER
          call h_end
          LEAVE
          jp SITE_LOCAL_END_PRINT
rom_end:

; =============================== the hooks' page ===============================
        ORG 0x0000                              ; not-address: slot 0
code:
        MACRO HOOK
        HLIB_SPEED_IN v_speed
        push af
        push bc
        push de
        push hl
        push ix
        ENDM
        MACRO UNHOOK
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        HLIB_SPEED_OUT v_speed
        ENDM

; ---- a figure. A = mirror bit, L = picture, C = column, B = line ---------------------------------------------
h_draw: ld (v_mir),a
        ld a,l
        and 63                                  ; not-address: pictures
        ld (v_pic),a
        ld a,c
        ld (v_col),a
        ld a,b
        ld (v_line),a
        HLIB_SPEED_IN v_speed
        ld a,(v_col)
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld de,32 + 24                           ; not-address: a sprite's x of dot 24
        add hl,de
        ld (v_x),hl
        ld a,(v_line)
        ld (v_y),a
        call drawn
        HLIB_SPEED_OUT v_speed
        ; the drawing's time, less the hook's: by column, mirrored or not
        ld a,(v_col)
        ld l,a
        ld a,(v_mir)
        or a
        ld a,l
        jr z,.p
        add a,28                                ; not-address: columns
.p:     add a,a
        ld l,a
        ld h,0
        ld de,padtab
        add hl,de
wait:   ld c,(hl)
        inc hl
        ld b,(hl)
!neg_pad:

.l:     dec bc
        ld a,b
        or c
        jr nz,.l
        ret

; ---- the street turtle. L = pose 3..10, at dot 144, 80 ----------------------------------------------------------
h_small: ld a,l
        add a,SMALL - 3
        ld (v_pic),a
        xor a
        ld (v_mir),a
        HLIB_SPEED_IN v_speed
        ld hl,32 + 144                          ; not-address: a sprite's x
        ld (v_x),hl
        ld a,80                                 ; not-address: its line
        ld (v_y),a
        call drawn
        HLIB_SPEED_OUT v_speed
        ld hl,padsmall
        jr wait

; ---- the game's IX stays: its object loop (0xCCFE) keeps its place in IX across the drawing --------------------- # not-address: the game's loop, in words
drawn:  push ix
        call figure
!neg_ix:
        pop ix
        ret

; ---- v_pic at v_x, v_y: its sprites join the list ------------------------------------------------------------------
figure: ld a,(v_pic)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,pictab
        add hl,de
        push hl
        pop ix                                  ; IX = the picture: pieces, first pattern, colours, places
        ld a,(v_pic)
        ld l,a
        ld h,0
        add hl,hl
        ld e,l
        ld d,h
        add hl,hl
        add hl,de                               ; 6 a picture
        ld de,where
        add hl,de
        ld (v_where),hl                         ; the slots that hold it
        ld a,(ix+0)
        or a
        ret z
        ld b,a                                  ; first: what is there is not for taking
.m:     ld a,(hl)
        inc hl
        cp 0xFF                                 ; not-address: not loaded
        jr z,.n
        ld e,a
        ld d,high used
        ld a,(v_pass)
        ld (de),a
.n:     djnz .m
        ld a,(ix+3)                             ; the sixteen: 0xFF = the chosen turtle's
        cp 0xFF                                 ; not-address: the turtle's mark
        jr nz,.g
        ld a,(SITE_LOCAL_VAR_TURTLE)
        and 3
.g:     add a,a
        add a,a
        add a,a
        add a,a
        ld (v_group),a
        ld a,(ix+0)
        ld (v_left),a
        xor a
        ld (v_piece),a
        ld de,4
        add ix,de
.p:     ld a,(v_piece)
        ld e,a
        ld d,0
        ld hl,(v_where)
        add hl,de
        ld a,(hl)
        cp 0xFF                                 ; not-address: not loaded
        jr nz,.have
        push hl
        call load                               ; -> A = the slot, 0xFF = none
        pop hl
        cp 0xFF                                 ; not-address: none
        jr z,.next
        ld (hl),a
.have:  ld c,a                                  ; C = the slot
        ld a,(v_n)
        cp MOST
        jr nc,.next
        ld l,a
        ld h,high lslot
        ld (hl),c
        ld h,high lline
        ld a,(v_y)
        ld (hl),a
        ld a,(v_n)
        ld l,a
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de
        ld de,list
        add hl,de                               ; HL = the list's end
        ld a,(v_mir)
        or a
        ld a,(ix+0)                             ; the piece's x in the picture, -1 up
        jr z,.x
        neg
        add a,8                                 ; mirrored: 8 - x
.x:     ld e,a
        add a,a
        sbc a,a
        ld d,a                                  ; DE = it, signed
        push hl
        ld hl,(v_x)
        add hl,de
        ex de,hl
        pop hl
        ld (hl),e
        inc hl
        ld a,(v_y)
        add a,32                                ; not-address: a sprite's y of line 0
        add a,(ix+1)
!neg_y:
        ld (hl),a
        inc hl
        ld a,d
        and 1
        ld e,a
        ld a,(v_mir)
        or e
        ld e,a
        ld a,(v_group)
        or e
        ld (hl),a
        inc hl
        ld a,c
        srl a
        or 0xC0                                 ; on show, five bytes
        ld (hl),a
        inc hl
        ld a,c
        and 1
        rrca
        rrca
        or 0x80                                 ; four bits a dot, the half
        ld (hl),a
        ld hl,v_n
        inc (hl)
.next:  inc ix
        inc ix
        ld hl,v_piece
        inc (hl)
        ld hl,v_left
        dec (hl)
        jp nz,.p
        ret

; ---- a slot for piece v_piece of v_pic: the one unused longest that is neither of this pass nor on show ----------------
load:   ld hl,used
        ld b,SLOTS
        ld c,0                                  ; C = the best age
        ld a,0xFF                               ; not-address: none yet
        ld (v_best),a
.s:     ld e,l                                  ; E = the slot
        ld d,high ownp
        ld a,(de)
        cp 0xFF                                 ; not-address: empty: the oldest there is
        jr nz,.busy
        ld a,l
        ld (v_best),a
        jr .found
.busy:  ld a,(v_pass)
        cp (hl)
        jr z,.n                                 ; in this pass's list
        sub (hl)
        ld e,a                                  ; E = its age
        push hl
        ld h,high shown
        ld a,(v_serial)
        cp (hl)
        pop hl
!neg_held:
        jr z,.n                               ; on show
        ld a,e
        cp c
        jr c,.n
        ld c,a
        ld a,l
        ld (v_best),a
.n:     inc l
        djnz .s
        ld a,(v_best)
        cp 0xFF                                 ; not-address: none
        ret z
.found: ld a,(v_best)
        ld l,a                                  ; L = the slot
        ld h,high ownp
        ld a,(hl)
        cp 0xFF                                 ; not-address: empty
        jr z,.free
        push hl                                 ; its picture loses it
        ld e,a
        ld d,0
        ld l,a
        ld h,0
        add hl,hl
        add hl,de
        add hl,hl                               ; 6 a picture
        ex de,hl
        pop hl
        ld h,high owni
        ld a,(hl)
        add a,e
        ld e,a
        adc a,d
        sub e
        ld d,a
        ld hl,where
        add hl,de
        ld (hl),0xFF                            ; not-address: not loaded
        ld a,(v_best)
        ld l,a
.free:  ld h,high ownp
        ld a,(v_pic)
        ld (hl),a
        ld h,high owni
        ld a,(v_piece)
        ld (hl),a
        ld h,high used
        ld a,(v_pass)
        ld (hl),a
        ; the pattern first + piece into slot L
        ld a,l
        rrca                                    ; the slot's number, its half in bit 7
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(v_pic)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,pictab + 1
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        ld a,(v_piece)
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a                                  ; HL = the pattern's number
!neg_pat:

        ld a,l
        and 0xC0                                ; its page: 64 a page
        rlca
        rlca
        ld e,a
        ld a,h
        add a,a
        add a,a
        or e
        add a,PG_PAT
        nextreg 0x51,a
        ld a,l
        and 63                                  ; not-address: 64 a page
        ld h,a
        ld l,0
        srl h
        rr l
        ld a,h
        add a,high SLOT1
        ld h,a
        ld (dma_src),hl
        ld hl,dma
        ld bc,(dma_end - dma) * 256 + 0x6B      ; not-address: the DMA's port
        otir
        nextreg 0x51,0xFF
        ld a,(v_best)
        ret
; memory -> the pattern port, 128 bytes
dma:    db 0x83,0xC3,0x7D
dma_src: dw 0
        dw 128                                  ; not-address: a pattern's bytes
        db 0x14,0x28,0xAD
        dw 0x005B                               ; not-address: the pattern port
        db 0x82,0xCF,0x87
dma_end:

; ---- a pass begins: a new list; a new level's colours ------------------------------------------------------------
h_new:  HOOK
        xor a
!neg_new:
        ld (v_n),a
        ld hl,v_pass
        inc (hl)
        ld a,(SITE_LOCAL_VAR_LEVEL)
        ld hl,v_level
        cp (hl)
        jr z,.x
        ld (hl),a
        call colours
.x:     UNHOOK
        ret

; A = the level: inside and outline of every sixteen, the walker's two cells
colours: cp LEVELS
        jr c,.l
        xor a
.l:     ld c,a
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld de,levtab
        add hl,de                               ; inside, outline, the walker's ink, its paper
        nextreg 0x43,0x20                       ; the sprites' first palette
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld c,2
        ld b,GROUPS
.g:     ld a,c
        nextreg 0x40,a
        ld a,e
        nextreg 0x41,a
        ld a,d
!neg_colour:
        nextreg 0x41,a
        ld a,c
        add a,16
        ld c,a
        djnz .g
        ld a,(walkers)
        add a,5
        nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        ld a,(hl)
        nextreg 0x41,a
        nextreg 0x43,0x00
        ret

; ---- the view goes to the screen: the pass's sprites go on show, the others off ------------------------------------
h_show: HOOK
        call show
        UNHOOK
        ret
show:   xor a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,v_serial
        inc (hl)
        ld a,(v_n)
        or a
        jr z,.off
        ld e,a
        ld hl,list
        ld bc,0x0057                            ; not-address: the attribute port
.a:     outinb
        outinb
        outinb
        outinb
        outinb
        dec e
        jr nz,.a
        ld a,(v_n)
        ld b,a
        ld hl,lslot
        ld a,(v_serial)
        ld d,high shown
.u:     ld e,(hl)
        inc l
        ld (de),a
        djnz .u
.off:   ld a,(v_n)
        ld c,a
        ld a,(v_was)                            ; the sprites the pass before had more
        sub c
        jr c,.done
        jr z,.done
        ld b,a
        ld a,c
!neg_off:

.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
.done:  ld a,c
        ld (v_was),a
        ret

; ---- the play window is cleared: no sprite -----------------------------------------------------------------------
h_clear: HOOK
        xor a
        ld (v_n),a
!neg_clear:
        call show
        UNHOOK
        ret

; ---- text goes over the middle of the window (lines 72-87): the figures there are off until the next copy --------------
h_msg:  HOOK
        ld a,(v_was)
        or a
        jr z,.x
        ld b,a
        ld c,0
        ld hl,lline
.m:     ld a,(hl)                               ; the figure's top line
        inc l
        cp 72 + 16                              ; not-address: below the text
        jr nc,.n
        cp 72 - 31                              ; not-address: above it
        jr c,.n
        ld a,c
        nextreg 0x34,a
!neg_msg:
        nextreg 0x38,0
.n:     inc c
        djnz .m
.x:     UNHOOK
        ret
; ---- the end's text takes the whole window ------------------------------------------------------------------
h_end:  HOOK
        xor a
        ld (v_n),a
!neg_end:
        call show
        UNHOOK
        ret

v_sp:   dw 0
v_speed: db 0
v_mir:  db 0
v_pic:  db 0
v_col:  db 0
v_line: db 0
v_x:    dw 0
v_y:    db 0
v_group: db 0
v_left: db 0
v_piece: db 0
v_where: dw 0
v_best: db 0
v_n:    db 0
v_was:  db 0
v_pass: db 16
v_serial: db 16
v_level: db 0xFF                                ; not-address: no level yet
walkers: db 0                                   ; the walkers' sixteen * 16: stored by the build
padsmall: dw 1                                  ; stored by the build
padtab: ds 2 * 56                               ; stored by the build
levtab: ds 4 * LEVELS                           ; stored by the build
pictab: ds 16 * PICS                            ; stored by the build
where:  ds PIECES * PICS, 0xFF                  ; not-address: not loaded
list:   ds 5 * MOST
        ds 64                                   ; not-address: the stack
HSTACK:
        ALIGN 256
used:   ds SLOTS
        ALIGN 256
shown:  ds SLOTS
        ALIGN 256
ownp:   ds SLOTS, 0xFF                          ; not-address: empty
        ALIGN 256
owni:   ds SLOTS
        ALIGN 256
lslot:  ds MOST
        ALIGN 256
lline:  ds MOST
code_end:

; =============================== the start-up, called once by the loader stub ===============================
        ORG SETUP_ORG
setup:  nextreg 0x15,0x00
        nextreg 0x4B,0                          ; entry 0 of each sixteen: see-through
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,palette
        ld b,0
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x43,0x00
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp MOST
        jr nz,.h
        nextreg 0x1C,2
        nextreg 0x19,40                         ; not-address: the play window's first dot
        nextreg 0x19,247                        ; not-address: its last
        nextreg 0x19,24                         ; not-address: its first line
        nextreg 0x19,143                        ; not-address: its last
        nextreg 0x15,0x01                       ; sprites on, the later one in front
        ret
palette: ds 256                                 ; stored by the build
setup_end:

        SAVEBIN "tmht_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "tmht_code.bin",code,code_end-code
        SAVEBIN "tmht_setup.bin",SETUP_ORG,setup_end-SETUP_ORG
