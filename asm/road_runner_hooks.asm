; Road Runner (Hi-Tec, full 128K tape). Leave the logical display and every
; original plot intact. Stage sprite attributes in game draw order.
        DEVICE ZXSPECTRUMNEXT
PAGE    EQU 26
SP_SAVE EQU 0x10
R_SAVE  EQU 0x12
HLIB_V_R EQU R_SAVE
COUNT   EQU 0x18
HLIB_V_DB EQU 0x19
HLIB_DB_HALF EQU 64
HLIB_DB_SPR0 EQU 0
HLIB_V_PACE EQU 0x20
HLIB_PACE_NL EQU 311
ATTRS   EQU 0x100
SOURCE  EQU 0x40
W       EQU 0x42
HEIGHT  EQU 0x43
FLIPPED EQU 0x44
DIRECT  EQU 0x45
XBYTE   EQU 0x46
YPIX    EQU 0x47
ANCHOR  EQU 0x48
PALBANK EQU 0x49
COL     EQU 0x4a
ROW     EQU 0x4b
OUTX    EQU 0x4c
OUTY    EQU 0x4d
FIRST   EQU 0x4e
PATNUM  EQU 0x50
LIMITX  EQU 0x51
LIVE    EQU 0x52
LINE    EQU 0x53
PIXBUF  EQU 0x600
BLITSPEED EQU 0x56
HAS_MAIN EQU 0x57
HAS_END EQU 0x58
MIRROR_PAGE EQU 28
CLEAN_PAGE EQU 29
PALCOUNT EQU 0x5a
PAPERS  EQU 0x70
CACHE   EQU 0x400
INDEX   EQU 0x800               ; 256 heads, entries sorted on the source high byte
        ORG 0x2400
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_r.asm"
        INCLUDE "lib/hlib_iff.asm"
        DEFINE HLIB_PACE_LEAN
        INCLUDE "lib/hlib_pace.asm"
        INCLUDE "lib/hlib_commit.asm"

        MACRO ENTER_HOOK
        nextreg 0x50,PAGE
        ld (SP_SAVE),sp
        ld sp,0x1ff0
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        ld (0x54),bc
        HLIB_SPEED_IN_SP
        ld bc,(0x54)
        ENDM

        MACRO LEAVE_HOOK delta
        ld a,delta
        call hlib_r_set
        HLIB_SPEED_OUT_SP
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ld sp,(SP_SAVE)
        nextreg 0x50,0xff
        ENDM

; The original plot prologues all save SP into their own last LD SP,nn.
        MACRO FIGURE label_,width_,flip_,direct_,save_,resume_
label_: ENTER_HOOK
        ld (SOURCE),hl
        ld a,b
        ld (HEIGHT),a
        ld a,e
        and 0xf8
        rrca
        rrca
        rrca
        ld (XBYTE),a
        ld a,d
        ld (YPIX),a
        ld a,width_
        ld (W),a
        ld a,flip_
        ld (FLIPPED),a
        ld a,direct_
        ld (DIRECT),a
        call draw
        LEAVE_HOOK -15
        ld (save_),sp
        jp resume_
        ENDM

        FIGURE e_three,3,0,0,0xe5dd,0xe5a2
        FIGURE e_five,5,0,0,0xe685,0xe632
        FIGURE e_two,2,0,0,0xe6bb,0xe68c
        FIGURE e_mfive,5,1,0,0xe731,0xe6c2
        FIGURE e_mtwo,2,1,0,0xe777,0xe738
        FIGURE e_mthree,3,1,0,0xe7cd,0xe77e
        FIGURE e_screen,3,0,1,0xe62b,0xe5e4
        FIGURE e_mscreen,3,1,1,0xe82f,0xe7d4

; Clip to the 28-column playfield. On scrolling stages the rightmost
; column is a black border even when the logical bitmap contains old ink.
e_begin:
        ENTER_HOOK
        xor a
        ld (COUNT),a
        ld (PALCOUNT),a
        ld a,(0x5b13)
        and 1
        ld a,29
        jr z,.width
        dec a
.width: ld (LIMITX),a
        LEAVE_HOOK -15
        ld (0xe02d),sp
        jp 0xdf84

e_end_begin:
        ENTER_HOOK
        xor a
        ld (COUNT),a
        ld (PALCOUNT),a
        ld a,31
        ld (LIMITX),a
        nextreg 0x53,MIRROR_PAGE
        ld a,(HAS_END)
        or a
        ld hl,0x4000
        ld de,0x6000
        ld bc,0x2000
        jr z,.seed
        ld hl,0x5800           ; prior composite pixels persist in the logical mirror
        ld de,0x7800
        ld bc,0x0800
.seed:  ldir
        nextreg 0x53,11
        ld a,1
        ld (HAS_END),a
        LEAVE_HOOK -17
        nextreg 0x52,MIRROR_PAGE
        ld a,(0x60e0)
        jp 0xe0c6

; E1BB still has the end animation's source in HL, ULA address in DE,
; width B and two-row count C. SP currently points into backdrop data.
e_effect:
        ENTER_HOOK
        ld (SOURCE),hl
        ld a,d
        cp 0x40
        jr c,.done
        cp 0x58
        jr nc,.done
        ld a,b
        ld (W),a
        ld a,c
        add a,a
        ld (HEIGHT),a
        ld a,e
        and 31
        ld (XBYTE),a
        ld a,d
        and 0x18
        rlca
        rlca
        rlca
        ld b,a
        ld a,e
        and 0xe0
        rrca
        rrca
        or b
        ld b,a
        ld a,d
        and 7
        or b
        ld (YPIX),a
        xor a
        ld (FLIPPED),a
        inc a
        ld (DIRECT),a
        call draw
.done:  LEAVE_HOOK -15
        ld sp,hl
        ld ixl,b
        jp 0xe1be

; Save the freshly reconstructed scenery before the first actor writes it.
e_background:
        ENTER_HOOK
        nextreg 0x53,CLEAN_PAGE
        ld hl,0xf000
        ld de,0x6000
        ld bc,4096
        ldir
        nextreg 0x53,11
        LEAVE_HOOK -14
        jp 0xebd3

; All the original POPs and PUSHes run with DI. Only their destination
; changes. Until presentation the ULA and its old sprites stay together.
e_copy:
        ENTER_HOOK
        pop af
        push af
        ld (BLITSPEED),a
        LEAVE_HOOK -19
        ld (0xe4e0),sp
        nextreg 0x52,MIRROR_PAGE
        nextreg 0x07,1
        jp 0xe3d6

; Conditional JP from the last completed row, before the original restores SP.
e_present:
        nextreg 0x52,10
        ENTER_HOOK
        pop af
        ld a,(BLITSPEED)
        push af
        call safe_line
        nextreg 0x53,CLEAN_PAGE
        call clean_playfield
        nextreg 0x53,11
        ld a,(LIMITX)
        nextreg 0x1c,2
        nextreg 0x19,16
        inc a
        add a,a
        add a,a
        add a,a
        dec a
        nextreg 0x19,a
        nextreg 0x19,8
        nextreg 0x19,135
        call publish
        ld a,1
        ld (HAS_MAIN),a
        LEAVE_HOOK -16
        jp 0xe4df

; 28 bytes on each of 128 lines. Both the scrolling and fixed layouts
; have the same transfer order. Each table row names a physical ULA line.
clean_playfield:
        ld ix,screen_rows
        ld a,128
.line:  ld l,(ix+0)
        ld h,(ix+1)
        ld e,(ix+2)
        ld d,(ix+3)
        call copy28
        ld bc,4
        add ix,bc
        dec a
        jr nz,.line
        ret
copy28:
        DUP 28
        ldi
        EDUP
        ret
screen_rows:
        DUP 128,y
        dw 0x6002+(y&15)*256+(y/16)*32
        dw 0x4002+((y+8)/64)*2048+((y+8)&7)*256+(((y+8)&63)/8)*32
        EDUP

; At a gameplay exit, put back the composite before the original fade can
; read it. These three callers are under DI, before the sound/fade paths.
e_restore:
        ENTER_HOOK
        ld a,(HAS_MAIN)
        or a
        jr z,.done
        nextreg 0x53,MIRROR_PAGE
        ld ix,screen_rows
        ld a,128
.row:   ld e,(ix+2)
        ld d,(ix+3)
        ld h,d
        set 5,h
        ld l,e
        call copy28
        ld bc,4
        add ix,bc
        dec a
        jr nz,.row
        nextreg 0x53,11
        xor a
        ld (HAS_MAIN),a
.done:  LEAVE_HOOK -14
        jp 0xecac

; The film has two separate backdrop producers. Both finish before the
; actors. Take just the 80x80 panel from the private logical screen.
e_panel_tiles:
        ENTER_HOOK
        ld a,(0x60e0)
        or a
        call nz,save_panel
        LEAVE_HOOK -14
        jp 0xda04
e_panel_art:
        ENTER_HOOK
        call save_panel
        LEAVE_HOOK -15
        ld a,(0x5b3b)
        jp 0xe194
save_panel:
        nextreg 0x53,CLEAN_PAGE
        ld ix,panel_rows
        ld a,80
.line:  ld l,(ix+0)
        ld h,(ix+1)
        ld d,h
        set 5,d
        ld e,l
        call copy10
        inc ix
        inc ix
        dec a
        jr nz,.line
        nextreg 0x53,11
        ret
copy10:
        DUP 10
        ldi
        EDUP
        ret
panel_rows:
        DUP 80,y
        dw 0x400b+((y+48)/64)*2048+((y+48)&7)*256+(((y+48)&63)/8)*32
        EDUP

; Copy game variables, attributes and the live game stack back to their
; normal page. Publish only the clean panel, alongside the new sprite list.
panel_present:
        nextreg 0x53,MIRROR_PAGE
        ld hl,0x7800
        ld de,0x5800
        ld bc,0x800
        ldir
        call safe_line
        nextreg 0x53,CLEAN_PAGE
        ld ix,panel_rows
        ld a,80
.line:  ld e,(ix+0)
        ld d,(ix+1)
        ld h,d
        set 5,h
        ld l,e
        call copy10
        inc ix
        inc ix
        dec a
        jr nz,.line
        nextreg 0x53,11
        nextreg 0x1c,2
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        jp publish
safe_line:
        ld de,0xffff
.wait:  call hlib_line
        ld a,h
        or a
        jr nz,.again
        ld a,l
        cp 136
        ret nc                 ; line 136..255: enough room for all rows and slots
.again: dec de
        ld a,d
        or e
        jr nz,.wait
        ret

; The one-time setup moves here to free a nearby JP for the final JR.
e_end_init:
        defs 126,0              ; match the original two M1s modulo 128
        ld hl,0x58cd
        ld bc,0x060a
        jp 0xd6d1

e_end_present:
        nextreg 0x52,10
        ENTER_HOOK
        call panel_present
        LEAVE_HOOK -17
        jp 0xd6d6

; The final animation iteration jumps around the usual commit and its RET.
e_panel_exit:
        nextreg 0x52,10
        ENTER_HOOK
        call panel_present
        xor a
        ld (HAS_END),a
        LEAVE_HOOK -16
        jp 0xd6e3

; Select the complete ink/paper pair sampled on the figure. Some scenery
; uses blue ink on black paper. Both original colours remain visible there.
select_palette:
        and 0x7f
        ld c,a
        ld hl,PAPERS
        ld a,(PALCOUNT)
        ld b,a
        or a
        jr z,.add
.find:  ld a,(hl)
        cp c
        jr z,.bank
        inc hl
        djnz .find
.add:   ld a,(PALCOUNT)
        cp 16
        jr nc,.overflow
        inc a
        ld (PALCOUNT),a
        ld (hl),c
.bank:  ld a,l
        sub low PAPERS
        rlca
        rlca
        rlca
        rlca
        ret
.overflow:
        xor a
        ret

; Rewrite just the pairs used by the coming presentation, during blanking.
install_palettes:
        ld a,(PALCOUNT)
        or a
        ret z
        ld b,a
        nextreg 0x43,0x20
        ld ix,PAPERS
        ld c,1
.loop:  ld a,c
        nextreg 0x40,a
        ld a,(ix+0)
        and 7
        ld e,a
        bit 6,(ix+0)
        jr z,.ink
        set 3,e
.ink:   call upload_colour
        ld a,(ix+0)
        rrca
        rrca
        rrca
        and 15
        ld e,a
        call upload_colour
        ld a,c
        add a,16
        ld c,a
        inc ix
        djnz .loop
        ret
upload_colour:
        ld d,0
        ld hl,colours
        add hl,de
        ld a,(hl)
        nextreg 0x41,a
        ret
colours: db 0,2,0xa0,0xa2,0x14,0x16,0xb4,0xb6,0,3,0xe0,0xe3,0x1c,0x1f,0xfc,0xff

publish:
        call install_palettes
        nextreg 0x15,1
        ld hl,ATTRS
        ld a,(COUNT)
        jp hlib_commit

 ; Match the refresh counter even if an interrupt lands inside this fade hook.
e_fade: nextreg 0x15,0
        defs 124,0
        ld hl,0x5800
        jp 0xe8f2

draw:   xor a
        ld (LIVE),a
        ld hl,(SOURCE)
        ld a,h
        add a,a
        ld e,a
        ld a,0
        adc a,high INDEX
        ld d,a
        ld a,(de)
        inc de
        ld h,a
        ld a,(de)
        or a
        jr z,.live
        ld l,h
        ld h,a
.search:
        ld a,(hl)
        inc hl
        or a
        jr z,.live              ; new pose reached in natural play
        ld b,a                  ; width
        ld a,(SOURCE)
        cp (hl)
        jr nz,.next
        ld a,(W)
        cp b
        jr nz,.next
        inc hl
        ld a,(HEIGHT)
        cp (hl)
        jr z,.found
        dec hl
.next:  ld de,4
        add hl,de
        jr .search
.live:  ld a,1
        ld (LIVE),a
        ld de,0
        jr .first
.found: inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
.first: ld (FIRST),de           ; first 8x16 column pattern of this pose
        ld a,(XBYTE)
        ld b,a
        ld a,(FLIPPED)
        or a
        jr z,.anchor
        ld a,(W)
        dec a
        add a,b
        and 31
        ld b,a
.anchor:
        ld a,b
        ld (ANCHOR),a
        ; The body uses the game's paper at its centre. Black strokes are opaque.
        ld a,(W)
        srl a
        ld b,a
        ld a,(XBYTE)
        add a,b
        and 31
        cp 2
        jr nc,.min
        ld a,2
.min:   ld b,a
        ld a,(LIMITX)
        cp b
        jr c,.max
        ld a,b
.max:   ld c,a
        ld a,(YPIX)
        and 0x7f
        ld b,a
        ld a,(HEIGHT)
        srl a
        add a,b
        ld b,a
        ld a,(DIRECT)
        or a
        jr nz,.colour_y
        ld a,b
        add a,8
        cp 136
        jr c,.colour_row
        ld a,135
        jr .colour_row
.colour_y: ld a,b
.colour_row:
        and 0xf8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld b,0x58
        add hl,bc
        ld a,(hl)
        call select_palette
        ld (PALBANK),a
.paint_rows:
        xor a
        ld (ROW),a
.row:   xor a
        ld (COL),a
.col:   call column
        ld hl,FIRST
        inc (hl)
        jr nz,.inc
        inc hl
        inc (hl)
.inc:   ld hl,COL
        inc (hl)
        ld a,(W)
        cp (hl)
        jr nz,.col
        ld a,(ROW)
        add a,16
        ld (ROW),a
        ld b,a
        ld a,(HEIGHT)
        cp b
        jr z,.done
        jr nc,.row
.done:  ret

column: ld a,(ANCHOR)
        ld b,a
        ld a,(FLIPPED)
        or a
        ld a,(COL)
        jr z,.plus
        neg
.plus:  add a,b
        ld c,a                  ; signed byte-column, may cross a 32-byte boundary
        and 31
        ld b,a
        ld a,(DIRECT)
        or a
        jr nz,.xok
        ld a,b
        cp 2
        ret c
        ld a,(LIMITX)
        cp b
        ret c
.xok:   ld a,b
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,(FLIPPED)
        or a
        ld a,b
        jr z,.xm
        sub 8                   ; X reflection puts the occupied half on the right
.xm:    add a,32                ; 9-bit carry derived from cell below
        ld (OUTX),a
        ld a,(YPIX)
        ld b,a
        ld a,(ROW)
        add a,b
        ld b,a
        ld a,(DIRECT)
        or a
        jr nz,.vertical
        ld a,b
        cp 128
        ret nc
        bit 7,c
        jr nz,.left
        bit 5,c
        jr z,.wrapped
        add a,16
        jr .wrapped
.left:  sub 16
.wrapped:
        and 127
        add a,8
        ld b,a
.vertical:
        ld a,b
        add a,32
        ld (OUTY),a
        ld a,(COUNT)
        cp 64
        ret nc
        ld b,a
        ld a,(HLIB_V_DB)
        add a,b
        ld (PATNUM),a
        ; Each source tile is immutable. Cache its one-based ID per physical half-slot.
        ld l,a
        ld h,0
        add hl,hl
        ld de,CACHE
        add hl,de
        ld a,(LIVE)
        or a
        jr z,.cached
        ld (hl),0               ; a generated tile invalidates this half-slot
        inc hl
        ld (hl),0
.paint_live_call:
        call live_tile
        ld hl,PIXBUF
        jr .upload
.cached:
        ld de,(FIRST)
        ld a,(hl)
        cp e
        jr nz,.miss
        inc hl
        ld a,(hl)
        cp d
        jr z,.attributes
        dec hl
.miss:  ld (hl),e
        inc hl
        ld (hl),d
        dec de
        ld a,e
        and 63
        ld h,a
        ld l,0
        srl h
        rr l
        ld a,h
        or 0x60
        ld h,a
        ld a,e
        rlca
        rlca
        and 3
        ld b,a
        ld a,d
        add a,a
        add a,a
        or b
        add a,32
        nextreg 0x53,a
.upload:
        ld a,(PATNUM)
        rrca                    ; low bit selects the upper 128-byte half
        ld bc,0x303b
        out (c),a
        ld bc,0x805b
        otir
        nextreg 0x53,11
.attributes:
        ld a,(COUNT)
        ld e,a
        inc a
        ld (COUNT),a
        ld d,0
        ld h,d
        ld l,e
        add hl,hl
        add hl,hl
        add hl,de
        ld de,ATTRS
        add hl,de
        ld a,(OUTX)
        ld (hl),a
        inc hl
        ld a,(OUTY)
        ld (hl),a
        inc hl
        ld a,(OUTX)
        cp 32
        ld a,(PALBANK)
        adc a,0
        ld b,a
        ld a,(FLIPPED)
        rlca
        rlca
        rlca
        or b
        ld (hl),a
        inc hl
        ld a,(PATNUM)
        srl a
        or 0xc0
        ld (hl),a
        inc hl
        ld a,(PATNUM)
        and 1
        rrca
        rrca
        or 0x80
        ld (hl),a
        ret
; Expand a previously unseen source from the player's memory. All opaque
; ink wins over the mask. Leave the unoccupied half and short last rows clear.
live_tile:
        ld hl,PIXBUF
        ld de,PIXBUF+1
        ld bc,127
        ld (hl),0
        ldir
        xor a
        ld (LINE),a
.line:  ld a,(LINE)
        ld hl,ROW
        add a,(hl)
        ld hl,HEIGHT
        cp (hl)
        ret nc
        ld d,a
        ld a,(W)
        ld e,a
        ld a,(COL)
        bit 0,d
        jr z,.col
        ld b,a
        ld a,e
        dec a
        sub b
.col:   push af
        ld b,e
        xor a
.mul:   add a,d
        djnz .mul
        ld e,a
        ld d,0
        pop af
        ld l,a
        ld h,0
        add hl,de
        add hl,hl
        ld de,(SOURCE)
        add hl,de
        ld d,(hl)
        inc hl
        ld e,(hl)
        ld a,(LINE)
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,high PIXBUF
        ld b,4
.byte:  call .pixel
        rlca
        rlca
        rlca
        rlca
        ld c,a
        call .pixel
        or c
        ld (hl),a
        inc hl
        djnz .byte
        ld hl,LINE
        inc (hl)
        ld a,(hl)
        cp 16
        jr nz,.line
        ret
.pixel: xor a
        sla d
        jr c,.pass
        ld a,2
.pass:  sla e
        ret nc
        ld a,1
        ret
; The boot stub maps this code into slot 1 before entering. The source
; descriptors refer to the player's game in banks 2 and 0.
init_atlas:
        nextreg 0x50,PAGE
        ld (SP_SAVE),sp
        ld sp,0x1ff0          ; NEX stub stack is in slot 6, which now holds game code
        nextreg 0x56,0
        nextreg 0x07,3
        ld ix,0x1000
        ld iy,0x6000
        ld a,32
        ld (0x59),a
        nextreg 0x53,a
.pose:  ld l,(ix+0)
        ld h,(ix+1)
        ld a,h
        or l
        jr z,.done
        ld (SOURCE),hl
        ld a,(ix+2)
        ld (W),a
        ld a,(ix+3)
        ld (HEIGHT),a
        ld bc,4
        add ix,bc
        xor a
        ld (ROW),a
.row:   xor a
        ld (COL),a
.tile:  call live_tile
        push iy
        pop de
        ld hl,PIXBUF
        ld bc,128
        ldir
        bit 7,d
        jr z,.same
        ld a,(0x59)
        inc a
        ld (0x59),a
        nextreg 0x53,a
        ld de,0x6000
.same:  push de
        pop iy
        ld hl,COL
        inc (hl)
        ld a,(W)
        cp (hl)
        jr nz,.tile
        ld a,(ROW)
        add a,16
        ld (ROW),a
        ld hl,HEIGHT
        cp (hl)
        jr c,.row
        jr .pose
.done:  nextreg 0x53,11
        nextreg 0x56,20
        ld sp,(SP_SAVE)
        nextreg 0x50,0xff
        nextreg 0x07,0
        ret
rom_end:
        ASSERT rom_end < 0x3d00

        ORG 0xd000
setup:  nextreg 0x51,24
        call init_atlas
        nextreg 0x51,0xff
        nextreg 0x4b,0
        xor a
.hide:  nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.hide
        ret
setup_end:
        SAVEBIN "rr_rom.bin",0x2400,rom_end-0x2400
        SAVEBIN "rr_setup.bin",0xd000,setup_end-0xd000

; Optional ROM overlay. Keep the original entry points, setup and register
; tail identical so the 1.0 NEX remains the empty-map build.
        ORG draw.first
        call paint_first
        ORG draw.anchor+4      ; after LD A,B / LD (ANCHOR),A
        jp draw.paint_rows
        ORG column.paint_live_call
        call paint_tile
        ORG init_atlas.tile
        call paint_boot_tile
        ORG install_palettes
        jp paint_palettes
        SAVEBIN "rr_painted.bin",0x2400,rom_end-0x2400

; This extension runs in the private state page under DI. Each atlas tile
; has a pointer to its paper pens in page 25 or 27. Ink and holes always
; come from the player's tape. Padded pixels consume no paint.
TILEPAL EQU 0x1300
TILEPTR EQU 0x1500
PALDATA EQU 0x1900
POSEIDS EQU 0x1c00
        ORG 0x1a00
paint_first:
        ld a,d
        or e
        jr nz,.known
        ; The fast directory missed. Look up the complete geometry before
        ; decoding live, including the two heights of the impact effects.
        ld ix,0x1000
        ld iy,POSEIDS
.find:  ld hl,(SOURCE)
        ld a,(ix+1)
        or a
        jr z,.unknown
        cp h
        jr nz,.next
        ld a,(ix+0)
        cp l
        jr nz,.next
        ld hl,(W)
        ld a,(ix+2)
        cp l
        jr nz,.next
        ld a,(ix+3)
        cp h
        jr z,.match
.next:  inc iy
        inc iy
        ld bc,4
        add ix,bc
        jr .find
.match: ld e,(iy+0)
        ld d,(iy+1)
.known: ld hl,TILEPAL-1
        add hl,de
        ld a,(hl)
        jr .set
.unknown:
        ld de,0x8000             ; live source outside the painted sheet
        ld a,0xf0
.set:   ld (PALBANK),a
        ld (FIRST),de
        ret

paint_palettes:
        ld a,(0x5b)
        or a
        ret nz
        inc a
        ld (0x5b),a
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,PALDATA
        ld b,0
.loop:  ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .loop
        ret

paint_boot_tile:
        call paint_tile
        ld hl,(FIRST)
        inc hl
        ld (FIRST),hl
        ret
paint_tile:
        call live_tile
        ld hl,(FIRST)
        bit 7,h
        ret nz
        add hl,hl
        ld de,TILEPTR-2
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,25
        bit 5,d
        jr z,.map
        ld a,27
.map:   set 5,d
        set 6,d
        nextreg 0x53,a
        ld hl,PIXBUF
        ld b,16
        ld c,0                   ; zero for next high nibble, one for low
.row:   push bc
        ld b,4
.byte:  ld a,(hl)
        rlca
        rlca
        rlca
        rlca
        and 15
        call .pen
        rlca
        rlca
        rlca
        rlca
        push af
        ld a,(hl)
        and 15
        call .pen
        ld (hl),a
        pop af
        or (hl)
        ld (hl),a
        inc hl
        djnz .byte
        inc hl
        inc hl
        inc hl
        inc hl
        ld a,c
        pop bc
        ld c,a
        djnz .row
        ld a,(0x59)             ; boot atlas destination, or live slot 3
        nextreg 0x53,a
        ret
.pen:   cp 2
        ret nz
        ld a,c
        xor 1
        ld c,a
        ld a,(de)
        jr z,.low
        rlca
        rlca
        rlca
        rlca
        and 15
        ret
.low:   inc de
        and 15
        ret
paint_end:
        ASSERT paint_end <= POSEIDS
        SAVEBIN "rr_extension.bin",0x1a00,paint_end-0x1a00
