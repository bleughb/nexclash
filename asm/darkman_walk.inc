        IFDEF TAPE_WAREHOUSE
ROOM_ORIGIN EQU $3650
ATLAS_PAGE EQU 108
work_page EQU 122
        ELSE
        IFDEF TAPE_ROAD
ROOM_ORIGIN EQU $2600
ATLAS_PAGE EQU 162
work_page EQU 158
        ELSE
ROOM_ORIGIN EQU $2600
        IFDEF TAPE_LATER6
ATLAS_PAGE EQU 184              ; chapter 6 poses; the batch adds LATER6_DELTA
        ELSE
ATLAS_PAGE EQU 96
        ENDIF
work_page EQU 26
        ENDIF
        ENDIF
LATER6_DELTA EQU 184-96
LATER6_SOURCE EQU 196           ; bank 0 with chapter 6's graphics swapped in
LATER6_SETUP EQU 198            ; the chapter 6 pose decoder (darkman_tape_later6.asm)
        IFDEF TAPE_LATER6
SOURCE_PAGE EQU LATER6_SOURCE
        ELSE
SOURCE_PAGE EQU 0
        ENDIF
        ORG ROOM_ORIGIN
room_rom:
saved_sp EQU $400
speed EQU $402
refresh EQU $403
current_page EQU $404           ; 0 = screen 5, 8 = screen 7
pending EQU $405                ; set by the first figure on the hidden page
slot EQU $406                   ; cursor within the current half of pattern RAM
sprite_x EQU $407
world_y EQU $408                ; native Y in groups of four lines
src EQU $409
rows_left EQU $40b
wide EQU $40c
short_pose EQU $40d
source_page EQU $40f
cache EQU $a00                 ; two key bytes per physical pattern pair
pattern EQU $40e
list_p EQU $410
page5_count EQU $412
page7_count EQU $413
HLIB_V_DB EQU $414
HLIB_DB_HALF EQU 0
HLIB_DB_SPR0 EQU 0
HLIB_V_PACE EQU $420
page5_attrs EQU $600
page7_attrs EQU $800
        IFNDEF TAPE_WAREHOUSE
        IFNDEF TAPE_ROAD
        INCLUDE "darkman_cpu.inc"

        IF FAMILY == 4
        INCLUDE "darkman_later_batch.inc"
        ELSEIF FAMILY != 3
room_big:
        enter_draw
        ld a,2
        ld (wide),a
        ld a,(BIG+49)
        cp 5
        ld a,0
        jr nz,.tall
        inc a
.tall:  ld (short_pose),a
        ld a,(ix+2)
        ld b,a
        and 7
        add a,a
        add a,a
        add a,$60
        ld h,a
        ld l,0
        ld a,b
        rrca
        rrca
        rrca
        and 31
        add a,ATLAS_PAGE
        ld b,a
        ld a,(short_pose)
        xor 1
        add a,2
        call prepare
        leave_draw 22
        bit 0,(ix+1)
        jr nz,.odd
        and a                   ; restore flags from Ocean's Y test
        ld l,a
        ld h,0
        jp BIG+$19
.odd:   and a
        ld l,a
        ld h,0
        jp BIG+$e9

room_small:
        enter_draw
        ld a,1
        ld (wide),a
        xor a
        ld (short_pose),a
        ld a,(ix+2)
        ld b,ATLAS_PAGE+10
        bit 5,a
        jr z,.page
        inc b
.page:  and 31
        add a,$60
        ld h,a
        ld l,0
        ld a,1
        call prepare
        leave_draw 22
        bit 0,(ix+1)
        jr nz,.odd
        and a                   ; restore flags from Ocean's Y test
        ld l,a
        ld h,0
        jp SMALL+$19
.odd:   and a
        ld l,a
        ld h,0
        jp SMALL+$ac

        ELSE
; Ocean clears the physical ULA pages in order during a restart.
        MACRO clear_screen page_number, stack_top, resume
        enter_draw
        xor a
        ld (pending),a
        IF page_number == 5
        ld (page5_count),a
        ELSE
        ld (page7_count),a
        ENDIF
        ld a,(current_page)
        or a
        IF page_number == 5
        jr nz,.hidden
        ELSE
        jr z,.hidden
        ENDIF
        xor a
        call hlib_commit
.hidden:
        leave_draw 18
        ld sp,stack_top
        jp resume
        ENDM
road_clear5: clear_screen 5,$5b00,$5d33
road_clear7: clear_screen 7,$db00,$5d54

; The road uses native Y in two-line table offsets (screen Y + 32).
road_car:
        enter_draw
        ld a,($8e9c)
        push af
        rrca
        rrca
        rrca
        and 3
        add a,ATLAS_PAGE
        ld b,a
        pop af
        and 7
        add a,a
        add a,a
        add a,$60
        ld h,a
        ld a,($8eb6)
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,($8e92)
        call road_wide
        leave_draw 18
        ld ($8f1b),sp
        jp $8e88

road_blast:
        enter_draw
        ld hl,($8e28)
        ld de,$a59e
        or a
        sbc hl,de
        ld b,ATLAS_PAGE+4
        ld c,0
        ld de,132
.phase: ld a,h
        or l
        jr z,.found
        sbc hl,de
        jr c,.skip
        inc c
        jr .phase
.found: ld a,c
        add a,a
        add a,a
        add a,$60
        ld h,a
        ld a,($8e1a)
        and $f8
        ld c,a
        ld a,($8e12)
        call road_wide
.skip:  leave_draw 18
        ld ($8e81),sp
        jp $8e11

road_projectile:
        enter_draw
        ld hl,($8c3d)
        ld de,$a513
        or a
        sbc hl,de
        ld a,l
        rlca
        rlca
        rlca
        and 7
        add a,$60
        ld h,a
        ld l,0
        ld b,ATLAS_PAGE+5
        ld a,($8c1a)
        ld (sprite_x),a
        ld a,($8c12)
        ld (world_y),a
        ld a,1
        ld (wide),a
        call prepare
        leave_draw 18
        ld ($8cb6),sp
        jp $8c11
road_wide:
        ld (world_y),a
        ld a,c
        ld (sprite_x),a
        ld l,0
        ld a,2
        ld (wide),a
        inc a
        jp prepare
        ENDIF

; B = atlas MMU page, HL = pose, A = number of tile rows.
        IF FAMILY != 4
prepare:
        ld (src),hl
        ld (rows_left),a
        IF FAMILY != 3
        ld a,(ix+0)
        or a
        ret z
        cp 48
        ret nc
        ld (world_y),a
        ld a,(ix+1)
        add a,a
        add a,a
        ld (sprite_x),a
        ENDIF
        ld a,b
        ld (source_page),a
        nextreg $53,a
.row:   ld a,(world_y)
        IF FAMILY == 3
        cp 176
        jp nc,.done
        cp 17
        jp c,.advance
        ELSE
        cp 48
        jr nc,.done
        cp 9
        jr c,.advance
        ENDIF
        call begin_page
        ld a,(slot)
        ld (pattern),a
        ld l,a
        ld h,HIGH cache
        IF FAMILY == 3
        ; Ocean paints the 40 x 24 dashboard over the figures at $AA25.
        ld a,(sprite_x)
        sub 153
        cp 71
        jr nc,.regular
        ld a,(world_y)
        sub 129
        cp 39
        jr nc,.regular
        ld a,($8e9c)
        cp 27                    ; last driving animation omits the dashboard
        jr nc,.regular
        ld (hl),0                ; this slot will contain a clipped pose
        ld hl,(src)
        ld de,$c00
        ld bc,256
        ldir
        ld hl,$c00
        ld a,(sprite_x)
        call clip_column
        ld a,(sprite_x)
        add a,16
        call clip_column
        ld hl,$c00
        jr .upload
.regular:
        ENDIF
        ld a,(source_page)
        cp (hl)
        ld (hl),a
        inc hl
        ld a,(src+1)
        jr nz,.miss
        cp (hl)
        jr z,.cached
.miss:  ld (hl),a
        IF FAMILY == 3
        ld hl,(src)
.upload:
        ENDIF
        ld a,(pattern)
        srl a                   ; all uploads start at an even 4-bit slot
        ld bc,$303b
        out (c),a
        IF FAMILY != 3
        ld hl,(src)
        ENDIF
        call hlib_dma_sprite
.cached:
        ld a,(sprite_x)
        ld c,a
        call attributes
        ld a,(wide)
        cp 2
        jr nz,.next
        ld hl,pattern
        inc (hl)
        ld a,(sprite_x)
        add a,16
        ld c,a
        call attributes
.next:  ld hl,slot
        inc (hl)
        inc (hl)
.advance:
        ld hl,(src)
        inc h
        ld a,(rows_left)
        cp 2
        jr nz,.source
        ld a,(short_pose)
        or a
        jr z,.source
        inc h
        inc h                  ; 4-line tail for the 20-line shape
.source:
        ld (src),hl
        ld a,(world_y)
        IF FAMILY == 3
        add a,16
        ELSE
        add a,4
        ENDIF
        ld (world_y),a
        ld hl,rows_left
        dec (hl)
        IF FAMILY == 3
        jp nz,.row
        ELSE
        jr nz,.row
        ENDIF
.done:  nextreg $53,11
        ret

        ENDIF

        IF FAMILY == 3
clip_column:
        ld e,a
        ld a,(world_y)
        ld c,a
        ld b,16
.row:   ld a,c
        sub 144
        cp 24
        jr c,.clip
        push de
        ld de,8
        add hl,de
        pop de
        jr .next
.clip:  push bc
        ld b,8
        ld d,e
.pair:  ld a,d
        sub 184
        cp 40
        jr nc,.lower
        ld a,(hl)
        and $0f
        ld (hl),a
.lower: inc d
        ld a,d
        sub 184
        cp 40
        jr nc,.advance
        ld a,(hl)
        and $f0
        ld (hl),a
.advance:
        inc d
        inc hl
        djnz .pair
        pop bc
.next:  inc c
        djnz .row
        ret
        ENDIF

begin_page:
        ld a,(pending)
        or a
        ret nz
        inc a
        ld (pending),a
        ; Ocean's row-table operand distinguishes the actual destination even
        ; when a damage routine has selected a screen outside the normal flip.
        IF FAMILY == 3
        ld a,($8e95)
        cp $d5
        ELSE
        ld a,(BIG+26)
        cp LOW SHADOW_ROWS
        ENDIF
        ld a,0
        ld hl,page5_count
        ld de,page5_attrs
        jr nz,.init
        ld a,64
        inc hl
        ld de,page7_attrs
.init:  ld (slot),a
        ld (hl),0
        IF FAMILY == 4
        ld (page_count_ptr),hl
        ENDIF
        ld (list_p),de
        IF FAMILY == 4
        ; Drop just the references held by the physical page being rebuilt.
        rrca
        rrca
        rrca
        rrca
        rrca
        rrca
        add a,HIGH used5
        ld (mark_page),a
        ld h,a
        ld l,0
        ld d,h
        ld e,1
        ld bc,63
        ld (hl),0
        ldir
        ENDIF
        ret

attributes:
        ld hl,(list_p)
        ld a,c
        add a,32
        ld (hl),a
        inc hl
        ld a,0
        rla
        ld b,a
        ld a,(world_y)
        IF FAMILY != 3
        add a,a
        add a,a
        sub 16
        ENDIF
        ld (hl),a
        inc hl
        ld (hl),b
        inc hl
        ld a,(pattern)
        srl a
        or $c0
        ld (hl),a
        inc hl
        ld a,(pattern)
        and 1
        rrca
        rrca
        or $80
        ld (hl),a
        inc hl
        ld (list_p),hl
        IF FAMILY == 3
        ld a,($8e95)
        cp $d5
        ELSE
        ld a,(BIG+26)
        cp LOW SHADOW_ROWS
        ENDIF
        ld hl,page5_count
        jr nz,.count
        inc hl
.count: inc (hl)
        ret

; All three sites execute the native OUT with intact registers. 7FFD maps
; ROM into the low slots, so map the workspace only after that write.
        MACRO flip adjustment, paging_site
        out (c),a
        enter_draw
        ; Original A lives on the private stack and enter_draw saved it first.
        ld a,($1fef)
        and 8
        ld hl,current_page
        cp (hl)
        jr z,.unchanged
        ld (hl),a
        or a
        ld a,(page5_count)
        ld hl,page5_attrs
        jr z,.publish
        ld a,(page7_count)
        ld hl,page7_attrs
.publish:
        call hlib_commit
        xor a
        ld (pending),a
.unchanged:
        IF FAMILY == 4
        IF paging_site == 1
        ld hl,(saved_sp)
        inc hl                   ; above the BC saved at $8303
        inc hl
        ld a,(hl)
        cp LOW $942c
        jr nz,.arm
        inc hl
        ld a,(hl)
        cp HIGH $942c
        jr z,.ordinary
.arm:   ld a,$c3
        ld hl,room_damage
        jr .site
.ordinary:
        ENDIF
        ; Both regular flips set $8848 to their own screen after returning.
        ; Damage's OUT can run verbatim until some other paging caller
        ; intervenes. Its first OUT then publishes and disarms itself.
        ld a,$ed
        ld hl,$c979
.site:  ld ($ad9a),a
        ld ($ad9b),hl
        ENDIF
        leave_draw adjustment
        ENDM
room_flip5:
        flip 18,0
        IF FAMILY == 1
        ld a,16
        jp $9043
        ELSEIF FAMILY == 3
        ld a,16
        jp $8ba4
        ELSE
        ld hl,$aa88
        jp $b940
        ENDIF
room_flip7:
        flip 18,0
        IF FAMILY == 1
        ld a,24
        jp $9077
        ELSEIF FAMILY == 3
        ld a,24
        jp $8bea
        ELSEIF FAMILY == 4
        ld hl,$8488
        jp $944d
        ELSE
        ld hl,$a988
        jp $b95e
        ENDIF
room_bank:
        flip 17,1
        pop bc
        ret
        IF FAMILY == 4
room_damage:
        flip 17,0
        ret
        ENDIF
        ENDIF
        INCLUDE "lib/hlib_commit.asm"
hlib_line: ret
room_size EQU $-room_rom

        ORG $1000
dma_code:
        DEFINE HLIB_PC_OTIR
        INCLUDE "lib/hlib_dma.asm"
dma_size EQU $-dma_code

        ELSE
        INCLUDE "darkman_tape_capture.inc"
        INCLUDE "darkman_tape_publish.inc"
        ENDIF

        ORG $d000
setup:
        IFNDEF TAPE_ATLAS
        HLIB_SPEED_IN_ABC setup_speed
        ENDIF
        ; Decode the two warehouse shape tables from game RAM. All graphic
        ; addresses in those tables point into bank 0.
        IFDEF TAPE_ROAD
        nextreg $54,6
        nextreg $55,7
        ENDIF
        nextreg $50,SOURCE_PAGE
        nextreg $51,SOURCE_PAGE+1
        IF FAMILY == 3
        IFDEF TAPE_ROAD
        ; Each car uses a pose already expanded from BN0 by the warehouse.
        ; The builder binds both source operands from the two tape tables.
road_copies:
        DUP 31,pose
        nextreg $53,0
        nextreg $52,ATLAS_PAGE+pose/8
        ld hl,$6000
        ld de,$4000+1024*(pose&7)
        ld bc,1024
        ldir
        EDUP
        nextreg $53,11
        nextreg $50,6
        nextreg $51,7
        ELSE
        ld hl,$92a7
        ld ix,large_geometry
        ld a,ATLAS_PAGE
.car_page:
        nextreg $52,a
        push hl
        call clear_page
        pop hl
        ld de,$4000
        ld b,8
        cp 99
        jr nz,.cars
        dec b
.cars:  push af
        call poses
        pop af
        inc a
        cp 100
        jr c,.car_page
        nextreg $50,4
        nextreg $51,5
        ENDIF
        nextreg $52,ATLAS_PAGE+4
        call clear_page
        ld de,$4000
        ld hl,blast_frames
        ld ix,blast_geometry
        ld b,7
        call poses
        nextreg $52,ATLAS_PAGE+5
        call clear_page
        ld de,$4000
        ld hl,projectile_frames
        ld ix,projectile_geometry
        ld b,3
        call poses
        ELSE
        ld hl,BIG_TABLE
        ld a,ATLAS_PAGE
        ld ix,large_geometry
.large_page:
        nextreg $52,a
        push af
        push hl
        call clear_page
        pop hl
        ld de,$4000
        ld b,8
        cp ATLAS_PAGE+9
        jr nz,.large
        ld b,BIG_COUNT-72
.large:
        IF FAMILY == 1
        cp 100
        jr nz,.same_bank
        ld b,2
        call poses
        nextreg $50,2
        nextreg $51,3
        ld b,6
.same_bank:
        ENDIF
        call poses
        pop af
        inc a
        cp ATLAS_PAGE+10
        jr c,.large_page
        IF FAMILY == 1
        nextreg $50,10
        nextreg $51,11
        ; NEXLOAD uses the printer buffer. Decode these street poses from the
        ; same saved bytes the boot stub will restore before the game resumes.
        IFNDEF TAPE_ATLAS
        ld hl,(printer_source)
        ld de,$1b00
        ld bc,256
        ldir
        ENDIF
        ENDIF
        nextreg $52,ATLAS_PAGE+10
        call clear_page
        ld de,$4000
        ld hl,SMALL_TABLE
        ld ix,small_geometry
        ld b,MIN_SMALL_COUNT
        call poses
        IF SMALL_COUNT > 32
        nextreg $52,ATLAS_PAGE+11
        push hl
        call clear_page
        pop hl
        ld de,$4000
        ld b,SMALL_COUNT-32
        call poses
        ENDIF
        ENDIF
        IFDEF TAPE_ROAD
        nextreg $54,4
        nextreg $55,5
        nextreg $52,10
        nextreg $50,255
        nextreg $51,255
        ret
        ELSE
        nextreg $52,10
        nextreg $51,255
        IFNDEF TAPE_ATLAS
        nextreg $50,work_page
        ld a,1
        call hlib_dma_init
        ENDIF
        nextreg $50,255
        IFDEF TAPE_ATLAS
        IF FAMILY == 2
        ret                     ; palette and sprites belong to the street first
        ENDIF
        ENDIF
        IFDEF TAPE_LATER6
        ret                     ; chapter 6 poses only: the palette is set at the chapter entry
        ENDIF
        IFDEF TAPE_LATER
later_palette:
        ENDIF
        nextreg $43,$20
        nextreg $40,0
        nextreg $44,0
        nextreg $44,0
        nextreg $44,0
        nextreg $44,0
        IF FAMILY == 1
        nextreg $44,$b6         ; normal street white
        nextreg $44,1
        ELSEIF FAMILY == 3
        nextreg $44,$16
        nextreg $44,1
        ELSEIF FAMILY == 4
        ld a,($5823)            ; level 4 yellow, level 6 cyan
        and 7
        cp 5
        IFDEF TAPE_LATER
        ; Both chapters take this path at Ocean's cost (the entry repay counts it);
        ; the render writes chapter 6's cyan before its first figure.
        jr .yellow
        ELSE
        jr nz,.yellow
        nextreg $44,$1f
        nextreg $44,1
        jr .palette_done
        ENDIF
.yellow:
        nextreg $44,$fc
        nextreg $44,0
.palette_done:
        ELSE
        nextreg $44,$fc
        nextreg $44,0
        ENDIF
        nextreg $4b,0
        xor a
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.hide
        nextreg $1c,2
        nextreg $19,24
        nextreg $19,231
        nextreg $19,0
        nextreg $19,143
        nextreg $15,1
        IFNDEF TAPE_ATLAS
        IFDEF TAPE_LATER
        ld a,(setup_speed)
        jp later_clock
        nop                     ; keep the geometry and setup data addresses
        ELSE
        HLIB_SPEED_OUT_A setup_speed
        ENDIF
        ENDIF
        ret
        ENDIF
clear_page:
        ld hl,$4000
        ld de,$4001
        ld bc,8191
        ld (hl),0
        ldir
        ret
        INCLUDE "darkman_pose.inc"
        MACRO large_row source_y,dst
        DUP 3,xx
        dw (dst)+(xx/2)*128+(xx&1)*4,(source_y)*6+xx
        db 3
        EDUP
        ENDM
large_geometry:
        DUP 40,yy
        large_row yy,(yy/16)*256+(yy&15)*8
        EDUP
        DUP 4,yy
        large_row yy+16,768+yy*8
        EDUP
        dw $8400
small_geometry:
        DUP 16,yy
        DUP 2,xx
        dw yy*8+xx*4,yy*4+2+xx
        db -2
        EDUP
        EDUP
        dw $8100
        IF FAMILY == 3
        IFDEF TAPE_ROAD
; BN6 resides at offset zero before the game exchanges its image into $8600.
ROAD_SOURCE_DELTA EQU $600
        ELSE
ROAD_SOURCE_DELTA EQU 0
        ENDIF
blast_frames:
        DUP 7,frame
        dw $a59e-ROAD_SOURCE_DELTA+132*frame
        EDUP
projectile_frames:
        dw $a513-ROAD_SOURCE_DELTA,$a533-ROAD_SOURCE_DELTA,$a553-ROAD_SOURCE_DELTA
blast_geometry:
        DUP 44,yy
        large_row yy/2,(yy/16)*256+(yy&15)*8
        EDUP
        dw $8400
projectile_geometry:
        DUP 16,yy
        dw yy*8,yy*2
        db 1
        EDUP
        dw $8100
        ENDIF
printer_source: dw 0
setup_speed: db 0
setup_size EQU $-setup
