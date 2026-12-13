; The Sacred Armour of Antiriad (48K) - attribute shadow (patch.attribute-shadow, paged form).
; The game's logic reads the colour cells its figure painter writes, and no CPU memory is free for a copy, so the
; original colour map (the shadow) lives at offset 0x1800 of a Next page (SHPAGE). A hook maps it at slot 2 for the
; instructions that must see it, so every address stays 0x58xx (the ULA always shows bank 5, whatever slot 2 holds):
; readers read the shadow, the painter runs whole on the shadow, the scenery writers store to both maps, the colour
; convert and the colour animation run on the shadow and then on the visible map. The visible map (bank 5) gets the
; scenery colours only. NEXTREG changes no register and no flag, so each reader keeps the original's exit state.
; The room copy reads its source at 0x5B00 (slot 2), so its shadow copy goes through slot 4 instead.
; The ISR touches slots 0, 5, 6 and 7 only (survey), so interrupts stay on.
; All hooks live in the alt ROM image (no RAM but the stack).

        DEVICE ZXSPECTRUMNEXT

SHPAGE  EQU 26          ; not-address: Next page of the shadow (its offset 0x1800 = the colour map)
ULAPAGE EQU 10          ; not-address: slot 2's own page in a 48K game (bank 5, first half)
LOPAGE  EQU 4           ; not-address: slot 4's own page in a 48K game (bank 2, first half)
MMU2    EQU HW_NR_MMU0+2
MMU4    EQU HW_NR_MMU0+4
S4DIFF  EQU 0x4000      ; not-address: the colour map seen through slot 4 is the visible address + this
MAPLEN  EQU 0x200       ; not-address: the room copy's length (LD BC,512)

        MACRO SH_ON
        nextreg MMU2,SHPAGE
        ENDM
        MACRO SH_OFF
        nextreg MMU2,ULAPAGE
        ENDM

        ORG 0x386E
; ---- readers: the read sees the shadow -------------------------------------------------------------------------
e_bgt:  SH_ON                   ; local.attr.rd_bgtest: LD A,(bg) / CP (HL)
        ld a,(SITE_LOCAL_VAR_BG)
        cp (hl)
        SH_OFF
        jp SITE_LOCAL_ATTR_RD_BGTEST+4
e_r1a:  SH_ON                   ; local.attr.rd_c31a: LD A,(HL) / EX AF,AF' / LD BC,table
        ld a,(hl)
        SH_OFF
        ex af,af'
        ld bc,SITE_LOCAL_TAB_C31A
        jp SITE_LOCAL_ATTR_RD_C31A+5
e_ra9:  SH_ON                   ; local.attr.rd_c3a9: LD A,(HL) / PUSH AF / LD A,(IX+0)
        ld a,(hl)
        SH_OFF
        push af
        ld a,(ix+0)
        jp SITE_LOCAL_ATTR_RD_C3A9+5
e_rb3:  SH_ON                   ; local.attr.rd_c3b3: CP (HL) / JP Z,hit
        cp (hl)
        SH_OFF
        jp z,SITE_LOCAL_ATTR_HIT_C3B3
        jp SITE_LOCAL_ATTR_RD_C3B3+4
e_r0f:  SH_ON                   ; local.attr.rd_c60f: LD D,(HL) / POP HL / AND A
        ld d,(hl)
        SH_OFF
        pop hl
        and a
        jp SITE_LOCAL_ATTR_RD_C60F+3
e_r1b:  SH_ON                   ; local.attr.rd_c61a: LD A,(HL) / CP D / JR Z,+1
        ld a,(hl)
        SH_OFF
        cp d
        jp z,SITE_LOCAL_ATTR_RD_C61A+5
        jp SITE_LOCAL_ATTR_RD_C61A+4
e_r24:  SH_ON                   ; local.attr.rd_c624: LD A,(HL) / AND 7 / BIT 6,(HL)
        ld a,(hl)
        and 7
        bit 6,(hl)
        SH_OFF
        jp SITE_LOCAL_ATTR_RD_C624+5

; ---- the figure painter and its restore: whole, on the shadow only, through slot 4 ------------------------------
; Their per-cell flag buffer (IX) lies in 0x5B00-0x5FFF (slot 2), so slot 2 stays; the cell pointer moves up by
; S4DIFF for the loop and back at the end (A and flags kept). Copies of the game's two loops, instruction for
; instruction.
e_pnt:  nextreg MMU4,SHPAGE     ; local.attr.paint: cells equal to the background get colour D, flag 1 / 0 at (IX)
        ld a,h
        add a,S4DIFF>>8
        ld h,a
        ld a,(SITE_LOCAL_VAR_BG)
        ld e,a
.r:     push bc
        ld c,l
.c:     ld a,(hl)
        cp e
        ld a,0
        jr nz,.f
        ld (hl),d
        inc a
.f:     ld (ix+0),a
        inc ix
        inc l
        djnz .c
        ld l,c
        ld c,32                 ; not-address: one row of cells
        add hl,bc
        pop bc
        dec c
        jr nz,.r
pt_end: push af
        ld a,h
        sub S4DIFF>>8
        ld h,a
        pop af
        nextreg MMU4,LOPAGE
        ret
e_unp:  nextreg MMU4,SHPAGE     ; local.attr.unpaint: flagged cells get the background colour
        ld a,h
        add a,S4DIFF>>8
        ld h,a
        ld a,(SITE_LOCAL_VAR_BG)
        ld d,a
.r:     push bc
        ld c,l
.c:     ld a,(ix+0)
        and a
        jr z,.n
        ld (hl),d
.n:     inc l
        inc ix
        djnz .c
        ld l,c
        ld c,32                 ; not-address: one row of cells
        add hl,bc
        pop bc
        dec c
        jr nz,.r
        jr pt_end

; ---- colour convert (CPIR for A, store E): shadow pass, then the original on the visible map -------------------
e_cpir: push af
        push bc
        push hl
        SH_ON
        call cp_body
        SH_OFF
        pop hl
        pop bc
        pop af
cp_body:
        cpir
        ret nz
        dec hl
        ld (hl),e
        inc hl
        jp pe,cp_body
        ret

; ---- colour animation: shadow pass, then the original (it pushes and pops every register it uses) --------------
e_anim: SH_ON
        ld a,(SITE_LOCAL_VAR_ANIM)
        call SITE_LOCAL_ATTR_ANIM+3
        SH_OFF
        ld a,(SITE_LOCAL_VAR_ANIM)
        jp SITE_LOCAL_ATTR_ANIM+3

; ---- scenery writers: both maps ----------------------------------------------------------------------------------
e_tile: ld a,(SITE_LOCAL_VAR_TILECOL)   ; local.attr.tile: LD A,(tile colour) / LD (HL),A
        ld (hl),a
        SH_ON
        ld (hl),a
        SH_OFF
        jp SITE_LOCAL_ATTR_TILE+4
e_room: ld bc,MAPLEN            ; local.attr.roomcopy + 6: LD BC,512 / LDIR, then the same 512 bytes into the shadow
        ldir
        push af
        push bc
        push de
        push hl
        nextreg MMU4,SHPAGE
        ld bc,MAPLEN
        and a
        sbc hl,bc
        ex de,hl
        sbc hl,bc
        ld bc,S4DIFF
        add hl,bc
        ex de,hl
        ld bc,MAPLEN
        ldir
        nextreg MMU4,LOPAGE
        pop hl
        pop de
        pop bc
        pop af
        jp SITE_LOCAL_ATTR_ROOMCOPY+11
e_hd1:  ld (hl),c               ; local.attr.hud1: LD (HL),C / LD E,(IX+0)
        SH_ON
        ld (hl),c
        SH_OFF
        ld e,(ix+0)
        jp SITE_LOCAL_ATTR_HUD1+4
e_hd2:  ld (hl),a               ; local.attr.hud2: LD (HL),A / PUSH DE / LD E,(IX+0)
        SH_ON
        ld (hl),a
        SH_OFF
        push de
        ld e,(ix+0)
        jp SITE_LOCAL_ATTR_HUD2+5
e_hd3:  ld (SITE_LOCAL_CELL_HUD3),a
        SH_ON
        ld (SITE_LOCAL_CELL_HUD3),a
        SH_OFF
        jp SITE_LOCAL_ATTR_HUD3+3
e_hd4:  ld (SITE_LOCAL_CELL_HUD4),a
        SH_ON
        ld (SITE_LOCAL_CELL_HUD4),a
        SH_OFF
        jp SITE_LOCAL_ATTR_HUD4+3
e_hd5:  push bc                 ; local.attr.hud5: LDIR / POP HL (source outside slot 2)
        push de
        push hl
        SH_ON
        ldir
        SH_OFF
        pop hl
        pop de
        pop bc
        ldir
        pop hl
        jp SITE_LOCAL_ATTR_HUD5+3
e_hd6:  push bc                 ; local.attr.hud6: the same
        push de
        push hl
        SH_ON
        ldir
        SH_OFF
        pop hl
        pop de
        pop bc
        ldir
        pop hl
        jp SITE_LOCAL_ATTR_HUD6+3
e_rect: ld (hl),a               ; local.attr.rect: LD (HL),A / INC L / DJNZ (its own loop)
        SH_ON
        ld (hl),a
        SH_OFF
        inc l
        djnz e_rect
        jp SITE_LOCAL_ATTR_RECT+4
e_fill: push bc                 ; local.attr.fill: LD (HL),A / LDIR (a fill is the same value again outside slot 2)
        push de
        push hl
        SH_ON
        ld (hl),a
        ldir
        SH_OFF
        pop hl
        pop de
        pop bc
        ld (hl),a
        ldir
        jp SITE_LOCAL_ATTR_FILL+3
e_plane:
        push bc                 ; local.attr.plane: the same
        push de
        push hl
        SH_ON
        ld (hl),a
        ldir
        SH_OFF
        pop hl
        pop de
        pop bc
        ld (hl),a
        ldir
        jp SITE_LOCAL_ATTR_PLANE+3
e_tab:  ld (de),a               ; local.attr.table + 3: LD (DE),A / INC HL / DJNZ table
        SH_ON
        ld (de),a
        SH_OFF
        inc hl
        djnz .l
        jp SITE_LOCAL_ATTR_TABLE+7
.l:     jp SITE_LOCAL_ATTR_TABLE
rom_end:

; ---- start-up, called once by the stub (the shadow's first contents come with the page) ------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  ret
setup_end:

        SAVEBIN "sa_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "sa_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin
