; Rampage (Activision 1987, 48K): monsters, people, vehicles, helicopters and shots as hardware sprites over the game's own screen.
; Engine nexclash/rampage.py, facts games/rampage.md; every game address is a SITE_* name (docs/sites/rampage.json).
; The game draws every figure with one plotter (two ways in: as it is, turned) into a back buffer and copies the buffer to the screen.
; Here the plotter runs as it did, but its 48 stores LD (BC),A are LD A,(BC): the same time, the buffer holds the scenery alone.
; The two ways in note picture, turned, column and row; the places that empty the buffer empty the list; the copy puts the list up.
; A monster is up to three pictures in one pass. Its one outline goes round all of them, so the joins are pictures of their own
; ("groups"): consecutive entries that match a group are shown as that one picture.
; The start of each way in stands in free bytes of the 48K ROM (the build's alt ROM image, slot 1 all the time). The copy's hook runs in a
; page of its own at slot 7, the pictures' lists and the patterns at slot 6. Interrupts stay on: the ROM's routine (IM 1) touches
; neither slot, and the hook's stack lies in its own page. R is not kept: the game has no LD A,R.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the copy's hook, at slot 7
PG_LIST EQU 27                                  ; not-address: the pictures' lists, at slot 6
PG_PAT  EQU 32                                  ; not-address: the patterns, 64 a page, at slot 6
GAME_P6 EQU 0                                   ; not-address: the game's own pages there
GAME_P7 EQU 1                                   ; not-address: and there
ROM_ORG EQU 0x386E                              ; not-address: free bytes (0xFF) of the 48K ROM
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin
CODE_ORG EQU 0xE000                             ; not-address: start of slot 7
LISTS   EQU 0xC000                              ; not-address: slot 6: 256 words, a picture number's entry (0 = no figure)
RECPTR  EQU SITE_LOCAL_SCRATCH_LIST             ; the next free entry (its low byte counts); the build stores its first value
REC0    EQU RECPTR + 2                          ; entries: picture, turned, column, row
RECFULL EQU 0xFE                                ; not-address: low byte: 63 entries are in
KEYS    EQU 1024                                ; not-address: patterns there can be
NONE    EQU 0xFF                                ; not-address: a pattern that is in no place
        INCLUDE "lib/hlib_speed.asm"

; =============================== entries, in the alt ROM ===============================
        ORG ROM_ORG
t_plot: push af                                 ; A picture, B row, C column; turned when the game's flag says so
        push hl
        ld hl,(RECPTR)
        ld (hl),a
        ld a,l
        cp RECFULL
        jr z,plot_full
        inc l
        ld a,(SITE_LOCAL_VAR_TURN)
        and 1
neg_turn: ld (hl),a
        inc l
        add a,c                                 ; turned, this way in draws one column further right
        ld (hl),a
        inc l
        ld (hl),b
        inc l
        ld (RECPTR),hl
plot_full: pop hl
        pop af
        ld (SITE_LOCAL_VAR_PICTURE),a           ; the site's own
        jp SITE_LOCAL_PLOT_ENTRY + 3
t_flip: push af                                 ; the same, always turned
        push hl
        ld hl,(RECPTR)
        ld (hl),a
        ld a,l
        cp RECFULL
        jr z,flip_full
        inc l
        ld (hl),1
        inc l
neg_flip: ld (hl),c
        inc l
        ld (hl),b
        inc l
        ld (RECPTR),hl
flip_full: pop hl
        pop af
        ld (SITE_LOCAL_VAR_PICTURE),a           ; the site's own
        jp SITE_LOCAL_PLOT_FLIP + 3
t_restore:                                      ; the buffer gets its scenery back: no figure is in it
        ld bc,REC0
neg_restore: ld (RECPTR),bc
        ld bc,0                                 ; the site's own
        jp SITE_LOCAL_BUFFER_RESTORE + 3
t_story: ld bc,REC0                             ; the buffer is cleared for a page of text
neg_story: ld (RECPTR),bc
        ld bc,0x0804                            ; not-address: the site's own, a row and a column
        jp SITE_LOCAL_BUFFER_STORY + 3
t_copy: push af
        nextreg 0x57,PG_HOOK
        call work
        nextreg 0x57,GAME_P7
        pop af
        ld hl,SITE_LOCAL_BACK                 ; the site's own
        jp SITE_LOCAL_COPY_ENTRY + 3
t_start: ld (SITE_LOCAL_VAR_BORDER),a           ; the site's own: the program starts afresh
        push af
        push hl
        ld hl,REC0
        ld (RECPTR),hl
        pop hl
        nextreg 0x57,PG_HOOK
neg_start: call work
        nextreg 0x57,GAME_P7
        pop af
        ret
rom_end:

; =============================== the copy's hook, slot 7 ===============================
        ORG CODE_ORG
work:   ld (v_sp),sp
        ld sp,HSTACK
        push bc
        push de
        push hl
neg_ix: push ix
        push iy
        HLIB_SPEED_IN v_speed
        nextreg 0x56,PG_LIST
        ld hl,v_pass
        inc (hl)
        xor a
        ld (v_n),a
        ld a,(RECPTR)
        ld (v_end),a
        ld ix,REC0
        ld de,ATTR                              ; DE = where the next sprite's five bytes go, all through
rec:    ld a,ixl
        ld hl,v_end
        cp (hl)
        jp nc,done
        ld l,(ix+0)
        ld h,LISTS / 512                        ; not-address: words
        add hl,hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        or h
        jp z,next                               ; no figure of ours
        ld a,(hl)
        ld (v_pal),a
        inc hl
        ld a,(hl)
        ld (v_wide),a
        inc hl
        ld a,(ix+1)
        add a,a
        add a,a
        add a,a
        ld (v_mir),a
        push hl
        ld a,(ix+2)
        call cell
        ld (v_x),hl
        ld a,(ix+3)
        call cell
        ld (v_y),hl
        pop hl
        ld c,(hl)                               ; the lists by column, for a figure in front of the energy bars
        inc hl
        ld b,(hl)
        inc hl
        ld a,b
        or a
        jr z,nobar
        ld a,(ix+3)
        dec a
        jr nz,nobar
        ld a,(ix+2)
        inc a                                   ; column -1: its right cell is on show
        cp 33                                   ; not-address: columns
        jr nc,nobar
        add a,a
        ld l,a
        ld h,0
        bit 0,(ix+1)
        jr z,.n
        ld a,66                                 ; not-address: the turned ones behind
        add hl,a
.n:     add hl,bc
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        jr tiles
nobar:  ld c,(hl)                               ; the groups this picture begins, longest first
        inc hl
        ld b,(hl)
        inc hl
        ld a,b
        or a
neg_group: jr z,tiles
        push hl
        push de
        ld h,b
        ld l,c
        ld b,(hl)
        inc hl
.g:     push bc
        push hl
        ld c,(hl)                               ; so many pictures more
        inc hl
        inc hl
        inc hl
        push ix
        pop iy
.m:     ld a,iyl
        add a,4
        ld iyl,a
        ld de,v_end
        ex de,hl
        cp (hl)
        ex de,hl
        jr nc,.no
        ld a,(iy+0)
        cp (hl)
        jr nz,.no
        inc hl
        ld a,(iy+1)
        cp (ix+1)
        jr nz,.no
        ld a,(iy+3)
        sub (ix+3)
        cp (hl)
        jr nz,.no
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        bit 0,(ix+1)
        jr z,.n
        ld e,d                                  ; turned: from the other side
.n:     ld a,(iy+2)
        sub (ix+2)
        cp e
        jr nz,.no
        dec c
        jr nz,.m
        pop hl                                  ; a group: its list, and the entry behind its last
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        pop bc
        pop de
        pop bc
        push iy
        pop ix
        jr tiles
.no:    pop hl
        ld a,11                                 ; not-address: bytes of a group's line
        add hl,a
        pop bc
        djnz .g
        pop de
        pop hl
; HL = the list: how many, then each sprite's dx, dy, pattern
tiles:  ld b,h
        ld c,l
        ld a,(bc)
        inc bc
        or a
        jp z,next
        ld iyl,a
tile:   ld a,(bc)
        inc bc
        ld l,a
        ld a,(v_mir)
        or a
        ld a,l
        jr z,.s
        ld a,(v_wide)
        sub l
.s:     ld l,a
        add a,a
        sbc a,a
        ld h,a
        push bc
        ld bc,(v_x)
        add hl,bc                               ; with the sprites' 32 dots: 17 to 287 are on the screen
        pop bc
        ld a,h
        or a
        jr nz,.high
        ld a,l
        cp 17
        jr c,skip3
        jr .x
.high:  dec a
        jr nz,skip3
        ld a,l
        cp 32
        jr nc,skip3
.x:     ld a,l
        ld (de),a
        ld a,(v_mir)
        or h
        ld hl,v_pal
        or (hl)
        ld (v_a2),a
        ld a,(bc)
        inc bc
        ld l,a
        add a,a
        sbc a,a
        ld h,a
        push bc
        ld bc,(v_y)
        add hl,bc
        pop bc
        ld a,h
        or a
        jr nz,skip2
        ld a,l
        cp 17
        jr c,skip2
        cp 224                                  ; not-address: below the picture
        jr nc,skip2
        ld a,(v_n)
        cp 128                                  ; not-address: all sprites
        jr z,skip2
        inc a
        ld (v_n),a
        ld a,l
        inc de
        ld (de),a
        inc de
        ld a,(v_a2)
        ld (de),a
        inc de
        ld a,(bc)
        inc bc
        ld l,a
        ld a,(bc)
        inc bc
        add a,high KEYSLOT
        ld h,a                                  ; the pattern's place
        ld a,(hl)
        cp NONE
        jr z,miss
        ld l,a
        ld h,high AGE
        ld a,(v_pass)
        ld (hl),a
        ld a,l
emit:   srl a                                   ; A = place: attribute 3 (on show, five bytes), 4 (4 bits a dot, which half)
        ld h,a
        ld a,0x80
        jr nc,.h
        ld a,0xC0                               ; not-address
.h:     ld l,a
        ld a,h
        or 0xC0
        ld (de),a
        inc de
        ld a,l
        ld (de),a
        inc de
        dec iyl
        jp nz,tile
next:   ld a,ixl
        add a,4
        ld ixl,a
        jp rec
skip3:  inc bc
skip2:  inc bc
        inc bc
        dec iyl
        jp nz,tile
        jr next

; A = signed cell -> HL = its dot + 32
cell:   ld l,a
        add a,a
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,32
        add hl,a
        ret

; the pattern of the KEYSLOT byte at HL is in no place: one that neither this pass nor the screen shows gets it
miss:   push bc
        push de
        ex de,hl                                ; DE = its KEYSLOT byte
        ld a,(v_pass)
        ld c,a
        ld a,(v_hand)
        ld l,a
        ld h,high AGE
        ld b,128                                ; not-address: places
.find:  inc l
        res 7,l
        ld a,c
        sub (hl)
        cp 2
        jr nc,.got
        djnz .find
.next:  inc l                                   ; none: one that only the screen shows
        res 7,l
        ld a,c
        cp (hl)
        jr z,.next
.got:   ld (hl),c
        ld a,l
        ld (v_hand),a
        ld c,a
        add a,a                                 ; whose it was
        ld l,a
        ld h,high SLOTKEY
        push hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        or h
        jr z,.none
        ld (hl),NONE
.none:  pop hl
        ld (hl),e
        inc hl
        ld (hl),d
        ld a,c
        ld (de),a
        ld a,d                                  ; the pattern's number: 64 a page
        sub high KEYSLOT
        ld h,a
        ld l,e
        add hl,hl
        add hl,hl
        ld a,h
        add a,PG_PAT
        nextreg 0x56,a
        ld a,e
        and 63
        ld h,a
        ld l,0
        srl h
        rr l
        ld a,h
        or high LISTS
        ld h,a
        ld (dma_src),hl
        ld a,c                                  ; place -> port: pattern, half in bit 7
        rrca
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,dma_pat
        ld bc,(dma_patl << 8) | 0x6B            ; not-address: length, the DMA's port
        otir
        nextreg 0x56,PG_LIST
        ld a,(v_hand)
        pop de
        pop bc
        jp emit

; what the last list had more is hidden, then all go out at once
done:   ld a,(v_n)
        ld c,a
        ld a,(v_was)
        sub c
        jr c,out_all
        jr z,out_all
        ld b,a
        ex de,hl
        xor a
neg_hide:
.h:     ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),a
        inc hl
        ld (hl),0x40                            ; not-address: off, five bytes all the same
        inc hl
        ld (hl),a
        inc hl
        djnz .h
        ex de,hl
out_all: ld a,c
        ld (v_was),a
        ld hl,-ATTR
        add hl,de
        ld a,h
        or l
        jr z,.x
        ld (dma_len),hl
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld hl,dma_att
        ld bc,(dma_attl << 8) | 0x6B            ; not-address: length, the DMA's port
        otir
.x:     nextreg 0x56,GAME_P6
        HLIB_SPEED_OUT v_speed
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        ld sp,(v_sp)
        ret

dma_pat: db 0x83,0xC3,0x7D
dma_src: dw 0,128
        db 0x14,0x28,0xAD          ; memory upwards -> fixed port, continuous
        dw 0x005B
        db 0x82,0xCF,0x87
dma_patl EQU $ - dma_pat
dma_att: db 0x83,0xC3,0x7D
        dw ATTR
dma_len: dw 0
        db 0x14,0x28,0xAD          ; memory upwards -> fixed port, continuous
        dw 0x0057
        db 0x82,0xCF,0x87
dma_attl EQU $ - dma_att

v_speed: db 0
v_sp:   dw 0
v_pass: db 0
v_n:    db 0
v_was:  db 0
v_end:  db 0
v_hand: db 0
v_pal:  db 0
v_wide: db 0
v_mir:  db 0
v_a2:   db 0
v_x:    dw 0
v_y:    dw 0
        ds 96                                   ; not-address: the hook's stack: its own and an interrupt's
HSTACK:
        ALIGN 256
KEYSLOT: ds KEYS,NONE                           ; a pattern's place
SLOTKEY: ds 256                                 ; not-address: a place's KEYSLOT byte
AGE:    ds 128,0x80                             ; not-address: the pass that used a place last
ATTR:   ds 128 * 5                              ; not-address: the sprites
code_end:

; =============================== the loader stub's setup ===============================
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
        MACRO GREY n                            ; the dark shade of the white figures: nine bits, else it turns blue
        nextreg 0x40,n
        nextreg 0x44,0x49
        nextreg 0x44,0
        ENDM
        GREY 0x22                               ; ralph
        GREY 0x72                               ; truss
        GREY 0x82                               ; heli
        nextreg 0x43,0x00
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128                                  ; not-address: sprites
        jr nz,.h
        nextreg 0x1C,2
        nextreg 0x19,0                          ; the picture, no border
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01                       ; sprites on, the later one in front
        ret
setup_end:
entries EQU setup_end                           ; 256 bytes behind the code: stored by the build

        SAVEBIN "ramp_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "ramp_code.bin",CODE_ORG,code_end-CODE_ORG
        SAVEBIN "ramp_setup.bin",SETUP_ORG,setup_end-SETUP_ORG
