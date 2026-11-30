; Ocean can reselect ROM when it exchanges screens. Keep matching gateways
; in alternate ROM and in the upper road page.
        DEVICE ZXSPECTRUMNEXT
        ORG $2400
start:
        nextreg $56,160
        nextreg $57,161
        ld sp,$ff00
        call $d000
        nextreg $56,6
        ld a,$cd
        ld ($c0d5),a
        ld hl,road_enter
        ld ($c0d6),hl
        nextreg $56,14
        nextreg $57,15
        nextreg $50,26
        ld sp,($452)
        ld de,46835
.delay: dec de
        ld a,e
        or d
        jp nz,.delay
        ld a,0
        ld a,0
        ld a,0
        ld b,1
        ld de,0
        jp $34a5
road_enter:
        nextreg $51,159
        jp install
        MACRO gate name,target
name:
        nextreg $51,159
        jp target
        ENDM
        gate car,cap_car
        gate blast,cap_blast
        gate projectile,cap_projectile
wipe_row:
        nextreg $51,159
        jp wipe
        gate scroll0,run_scroll0
        gate scroll1,run_scroll1
        gate scroll2,run_scroll2

gate_end:
        SAVEBIN "road_gates.bin",start,gate_end-start
        ORG $3000
install:
        push af
        ld a,r
        ld (entry_refresh),a
        push hl
        push bc
        push de
        nextreg 7,2
        ld hl,sites
        ld b,(sites_end-sites)/5
        call copy_sites
        ld hl,$8b74
        ld ($86d6),hl
        nextreg $50,158
        xor a
        ld hl,$400
        ld de,$401
        ld bc,$bff
        ld (hl),a
        ldir
        ld a,1
        ld (dma_ready),a
        nextreg $50,255
        nextreg $43,$20
        nextreg $40,0
        nextreg $44,0
        nextreg $44,0
        nextreg $44,0
        nextreg $44,0
        nextreg $44,$16
        nextreg $44,1
        xor a
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.hide
        nextreg $4b,0
        nextreg $1c,2
        nextreg $19,24
        nextreg $19,231
        nextreg $19,0
        nextreg $19,143
        nextreg $15,1
        ld a,0
        DUP 3
        nop
        EDUP
        jp $+3
        nop
        ld a,(entry_refresh)
        ld b,a
        add a,27
        xor b
        and 127
        xor b
        ld r,a
        nextreg 7,0
        pop de
        pop bc
        pop hl
        pop af
        jp $8b74
copy_sites:
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push bc
        ldi
        ldi
        ldi
        pop bc
        djnz copy_sites
        ret
sites:
        MACRO site pc,op,target
        dw pc
        db op
        dw target
        ENDM
        site $8e84,$c3,car
        site $8e0d,$c3,blast
        site $8c0d,$c3,projectile
        site $8eae,$c3,car_end
        site $8e2c,$c3,blast_end
        site $8c41,$c3,projectile_end
        site $8ab4,$c3,scroll0
        site $8ad0,$c3,scroll1
        site $8b29,$c3,scroll2

sites_end:
; Ocean clears one more eight-pixel cell on each successive row of the
; diagonal wipe. B is its remaining turn count. Each list sets the horizontal
; sprite clip for the 18 playfield rows before their first figure pixel.
wipe:
; Invoked after Ocean has finished the preceding fade step. Use the following
; HALT to absorb the upload, retaining the interrupt tick and the live R value.
fade_start:
        nextreg 7,2
        ld (fade_sp),sp
        ld sp,$2ff0
        push af
        ld a,r
        ld (fade_refresh),a
        push hl
        push bc
        ld a,53
        sub b
        ld h,a
        sbc a,a
        cpl
        and h
        ld h,a
        ld l,0
        srl h
        rr l
        nextreg $50,161
        nextreg $62,0
        nextreg $61,0
        ld bc,$243b
        ld a,$60
        out (c),a
        inc b
        DUP 110
        ld a,(hl)
        out (c),a
        inc hl
        EDUP
        pop bc
        ld a,b
        dec a
        sub 1
        sbc a,a
        cpl
        ld h,a
        ; $AD34 is the game-over jump after Ocean's fade. Use it as the
        ; nearby DJNZ target until the final turn, then restore JP $5CDE.
        and (LOW wipe_row) ^ $de
        xor $de
        ld ($ad35),a
        ld a,h
        and (HIGH wipe_row) ^ $5c
        xor $5c
        ld ($ad36),a
        ld a,h
        and 1
        nextreg $15,a
        nextreg $1c,2
        nextreg $19,24
        nextreg $19,231
        ld a,h
        and $c0
        nextreg $62,a
        nextreg $50,255
        xor a
        ld ($2d07),a
        ld ($2d0b),a
        pop hl
        ld a,3
        ld (r_mode),a
        DUP 4
        jp $+3
        EDUP
        ld a,(fade_refresh)
        rlca
        add a,2*84 & 255
        rrca
        ld r,a
        pop af
        ld sp,(fade_sp)
        nextreg 7,0
        jp $acf7
fade_sp EQU $2d80
fade_refresh EQU $2d82

        ASSERT $ <= $33ff
dma_ready EQU $1001 ; preserve the measured install/store interval
entry_refresh EQU $33ff
        SAVEBIN "road_install.bin",install,$-install
        DEFINE TAPE_ATLAS
        DEFINE TAPE_ROAD
        DEFINE WAREHOUSE
FAMILY EQU 3
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "darkman_walk.inc"
        SAVEBIN "road_hook.bin",room_rom,room_size
        SAVEBIN "road_setup.bin",setup,setup_size
        INCLUDE "darkman_road_scroll.inc"
        SAVEBIN "road_draw.bin",draw_start,draw_end-draw_start
