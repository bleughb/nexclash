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
        INCLUDE "lib/hlib_speed.asm"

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

        MACRO SP_ON
        nextreg MMU4,SHPAGE     ; the sprite code and its tables: the shadow page's first 6K, seen at 0x8000
        ENDM
        MACRO SP_OFF
        nextreg MMU4,LOPAGE
        ENDM
        MACRO DRAWHOOK col, target, pay
        push hl
        push de
        push bc
        push af
        SP_ON
        HLIB_SPEED_IN_ABC V_SPD ; the sprite work (pay: and the game's plotter) runs at 28 MHz (A, F, B, C lost: reloaded from the stack)
        ld hl,2
        add hl,sp
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld a,col
        call spr_draw
        IF !pay
        HLIB_SPEED_OUT_A V_SPD
        ENDIF
        SP_OFF
        pop af
        pop bc
        pop de
        pop hl
        IF pay                  ; the plotter's own time at 28 MHz pays for the sprite work of every draw
        call target
        push af
        SP_ON
        HLIB_SPEED_OUT_A V_SPD
        SP_OFF
        pop af
        ret
        ELSE
        jp target
        ENDIF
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
        HLIB_SPEED_IN_SP
        SP_ON                   ; a new room: every figure sprite off (they are redrawn by the game's own draws)
        call spr_hideall
        SP_OFF
        HLIB_SPEED_OUT_SP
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

; ---- figure sprites: a figure draw also builds its 16 x 16 tiles as hardware sprites (graphic g exactly) ------------
; Entered by a CALL replacing the plotter CALL; the hook ends with a JP into the plotter, which returns to the caller.
e_dm:   DRAWHOOK 1,SITE_LOCAL_ROUTINE_MASKED,1 ; masked draws (the hero, once a game loop): colour offset 1
e_do:   DRAWHOOK 2,SITE_LOCAL_ROUTINE_OR,0     ; OR draws: colour offset 2
e_dx:   DRAWHOOK 3,SITE_LOCAL_ROUTINE_XOR,0    ; XOR draws (call NZ at the site): colour offset 3
e_er:   push af                 ; local.fig.erase: the displaced PUSH AF / PUSH BC / PUSH DE, then PUSH HL
        push bc
        push de
        push hl
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        SP_ON
        call spr_erase
        SP_OFF
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        jp SITE_LOCAL_FIG_ERASE+4
e_ka:   push af                 ; local.fig.killall: the displaced PUSH AF / PUSH BC / PUSH HL
        push bc
        push hl
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        SP_ON
        call spr_hideall
        SP_OFF
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        jp SITE_LOCAL_FIG_KILLALL+3
; ---- pause wait: the figure sprites are switched off (NextReg 0x15) while the game waits; the next figure draw switches them
; on again (the screen then still shows every figure, as the original does). The key-wait loops at 0xDCD2 / 0xDCE1 run all
; through play (5,000 calls in 600 frames), so they are NOT hooked: a menu hide is not covered. -------------------------
e_pz:   nextreg 0x15,0          ; local.fig.pause: LD A,253 / IN A,(254) (the pause loop: waiting for the resume key)
        ld a,253
        in a,(254)
        jp SITE_LOCAL_FIG_PAUSE+4
rom_end:


; ---- the sprite code and tables: the shadow page's first 6K (page offset = address - 0x8000) -------------------------
OWN     EQU 0x8000              ; not-address: 128 bytes: the group that owns each sprite (0xFF free)
KEYS    EQU 0x8080              ; not-address: 32 x (IX low, IX high): the record each group number stands for
V_NK    EQU 0x80C0              ; not-address: variables of the sprite code
V_COL   EQU 0x80C1  ; not-address: sprite-code variable in the shadow page
V_ID    EQU 0x80C2  ; not-address: sprite-code variable in the shadow page
V_B     EQU 0x80C3  ; not-address: sprite-code variable in the shadow page
V_C     EQU 0x80C4  ; not-address: sprite-code variable in the shadow page
V_DE    EQU 0x80C5  ; not-address: sprite-code variable in the shadow page
V_X0    EQU 0x80C7  ; not-address: sprite-code variable in the shadow page
V_Y0    EQU 0x80C9  ; not-address: sprite-code variable in the shadow page
V_TC    EQU 0x80CB  ; not-address: sprite-code variable in the shadow page
V_TR    EQU 0x80CC  ; not-address: sprite-code variable in the shadow page
V_TCOLS EQU 0x80CD  ; not-address: sprite-code variable in the shadow page
V_TROWS EQU 0x80CE  ; not-address: sprite-code variable in the shadow page
V_SPR   EQU 0x80CF  ; not-address: sprite-code variable in the shadow page
V_OFF   EQU 0x80D0  ; not-address: sprite-code variable in the shadow page
V_SROW  EQU 0x80D1  ; not-address: sprite-code variable in the shadow page
V_M1    EQU 0x80D3  ; not-address: sprite-code variable in the shadow page
V_OVF   EQU 0x80D4              ; tiles that found no free sprite ; not-address: sprite-code variable in the shadow page
V_TILES EQU 0x80D6              ; tiles built (2 bytes, a count for the notes) ; not-address: sprite-code variable in the shadow page
V_SPD   EQU 0x80D9              ; the caller's speed during a figure draw ; not-address: sprite-code variable in the shadow page
V_HI    EQU 0x80D8              ; one above the highest sprite ever used: the owner scans stop there ; not-address: sprite-code variable in the shadow page
TABLE   EQU 0x8800              ; not-address: 256 x 4 bytes: a source byte as eight 1-bit pixels = four 4-bit pattern bytes

        ORG 0x8100              ; not-address: the sprite code origin in the shadow page
; spr_draw: A = colour offset, IX = the record, HL = screen address, DE = graphic g, B = bytes a row, C = rows
spr_draw:
        nextreg 0x15,1          ; sprites on (a pause or menu wait switched them off)
        ld (V_COL),a
        ld (V_DE),de
        ld a,b
        ld (V_B),a
        ld a,c
        ld (V_C),a
        ld a,h                  ; pixel row y from the screen address
        and 0x18
        rlca
        rlca
        rlca
        ld d,a
        ld a,l
        and 0xE0
        rrca
        rrca
        or d
        ld d,a
        ld a,h
        and 7
        or d
        add a,32                ; sprite space starts 32 above the picture
        ld e,a
        ld d,0
        ld (V_Y0),de
        ld a,l                  ; x = 32 + 8 * column
        and 31
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,32
        add hl,de
        ld (V_X0),hl
        call grp_find
        call grp_free
        ld a,(V_B)              ; a figure larger than a byte offset reaches: left to the ULA alone
        ld e,a
        ld a,(V_C)
        ld d,a
        mul d,e
        ld a,d
        or a
        jr z,.ok
        ld hl,V_OVF
        inc (hl)
        ret
.ok:    ld a,(V_B)
        inc a
        srl a
        ld (V_TCOLS),a
        ld a,(V_C)
        add a,15
        srl a
        srl a
        srl a
        srl a
        ld (V_TROWS),a
        xor a
        ld (V_TR),a
.tr:    xor a
        ld (V_TC),a
.tc:    call tile
        ld a,(V_TC)
        inc a
        ld (V_TC),a
        ld hl,V_TCOLS
        cp (hl)
        jr c,.tc
        ld a,(V_TR)
        inc a
        ld (V_TR),a
        ld hl,V_TROWS
        cp (hl)
        jr c,.tr
        ret

        MACRO PAT4              ; four pattern bytes from (HL)
        outi
        outi
        outi
        outi
        ENDM
        MACRO PATBYTE           ; the source byte at (DE) -> its four pattern bytes (two pixels each)
        ld a,(de)
        ld l,a
        ld h,TABLE / 1024       ; not-address: HL * 4 = TABLE + 4 * byte
        add hl,hl
        add hl,hl
        PAT4
        ENDM

; tile: one 16 x 16 tile (V_TC, V_TR) into a free sprite and its pattern
tile:   ld hl,OWN
        ld b,128
.a:     ld a,(hl)
        inc a
        jr z,.got
        inc l
        djnz .a
        ld hl,V_OVF
        inc (hl)
        ret
.got:   ld a,(V_ID)
        ld (hl),a
        ld a,l
        ld (V_SPR),a
        inc a
        ld hl,V_HI
        cp (hl)
        jr c,.hi
        ld (hl),a
.hi:
        ld hl,(V_TILES)
        inc hl
        ld (V_TILES),hl
        ld a,(V_SPR)            ; pattern select: slot = n / 2, bit 7 = the odd half
        ld e,a
        srl a
        ld d,a
        ld a,e
        and 1
        rrca
        or d
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(V_TR)             ; first source row and its offset in g
        add a,a
        add a,a
        add a,a
        add a,a
        ld (V_SROW),a
        ld d,a
        ld a,(V_B)
        ld e,a
        mul d,e
        ld a,(V_TC)
        add a,a
        ld d,a
        add a,e
        ld (V_OFF),a
        inc d                   ; does the row's second source byte exist (the first always does)
        ld a,(V_B)
        cp d
        ld e,0
        jr z,.m1
        jr c,.m1
        dec e
.m1:    ld a,e
        ld (V_M1),a
        push ix                 ; the rows: DE = source (its low byte wraps alone, as the plotter's offset does)
        ld a,(V_SROW)           ; IXL = source rows in this tile, IXH = bytes to the next row, V_SROW = blank rows left
        ld b,a
        ld a,(V_C)
        sub b
        cp 16
        jr c,.n
        ld a,16
.n:     ld ixl,a
        ld b,a
        ld a,16
        sub b
        ld (V_SROW),a
        ld de,(V_DE)
        ld a,(V_OFF)
        add a,e
        ld e,a
        ld c,0x5B               ; the pattern port
        ld a,(V_B)
        ld ixh,a
        ld a,(V_M1)
        or a
        jr z,.one
        dec ixh
.two:   PATBYTE                 ; both source bytes of the row exist
        inc e
        PATBYTE
        ld a,e
        add a,ixh
        ld e,a
        dec ixl
        jp nz,.two
        jr .rest
.one:   PATBYTE                 ; the figure's odd last column: its right half is empty
        ld hl,TABLE
        PAT4
        ld a,e
        add a,ixh
        ld e,a
        dec ixl
        jp nz,.one
.rest:  ld a,(V_SROW)
        or a
        jr z,.done
.blank: ld hl,TABLE
        PAT4
        ld hl,TABLE
        PAT4
        dec a
        jr nz,.blank
.done:  pop ix
        ld a,(V_TC)             ; X = X0 + 16 TC, Y = Y0 + 16 TR (9 bits each)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,(V_X0)
        add hl,de
        push hl
        ld a,(V_TR)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,(V_Y0)
        add hl,de
        ld a,(V_SPR)
        nextreg 0x34,a
        ld a,l
        nextreg 0x36,a
        ld a,h
        and 1
        ld b,a                  ; Y bit 8
        pop hl
        ld a,l
        nextreg 0x35,a
        ld a,h
        and 1
        ld h,a
        ld a,(V_COL)
        swapnib
        or h
        nextreg 0x37,a
        ld a,(V_SPR)
        and 1
        rrca
        rrca
        or 0x80                 ; a 4-bit pattern, which half
        or b
        nextreg 0x39,a
        ld a,(V_SPR)
        srl a
        or 0xC0                 ; visible, with attribute 4
        nextreg 0x38,a
        ret

; grp_find: IX -> V_ID (a group number for the record; new records are appended, 32 at most)
grp_find:
        push ix
        pop de
        ld a,(V_NK)
        ld b,a
        ld c,0
        ld hl,KEYS
        or a
        jr z,.new
.l:     ld a,(hl)
        inc hl
        cp e
        jr nz,.nx
        ld a,(hl)
        cp d
        jr z,.hit
.nx:    inc hl
        inc c
        djnz .l
.new:   ld a,(V_NK)
        cp 32
        jr nc,.full
        ld (hl),e
        inc hl
        ld (hl),d
        inc a
        ld (V_NK),a
        ld a,c
.hit:   ld a,c
        ld (V_ID),a
        ret
.full:  ld a,31
        ld (V_ID),a
        ret

; grp_free: every sprite of group V_ID off
grp_free:
        ld hl,OWN
        ld a,(V_ID)
        ld e,a
        ld a,(V_HI)
        or a
        ret z
        ld b,a
.l:     ld a,(hl)
        cp e
        jr nz,.n
        ld (hl),0xFF
        ld a,l
        nextreg 0x34,a
        nextreg 0x38,0
.n:     inc l
        djnz .l
        ret

spr_erase:
        call grp_find
        jp grp_free

spr_hideall:
        ld hl,OWN
        ld a,(V_HI)
        or a
        ret z
        ld b,a
.l:     ld a,(hl)
        inc a
        jr z,.n
        ld (hl),0xFF
        ld a,l
        nextreg 0x34,a
        nextreg 0x38,0
.n:     inc l
        djnz .l
        ret
spr_end:

; ---- start-up, called once by the stub (the shadow's first contents come with the page) ------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment off
        ld hl,colours           ; offset n, index 1 = the colour of the figures of that kind
        ld d,0
.c:     ld a,d
        add a,a
        add a,a
        add a,a
        add a,a
        inc a
        nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        inc d
        ld a,d
        cp 16
        jr nz,.c
        nextreg 0x4B,0
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,0x02       ; reset the sprite clip index
        nextreg 0x19,0          ; the whole picture: x 0-255, y 0-191
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01       ; sprites visible, over the picture
        ret
colours:
        db 0x00,0x1F,0xFC,0xFF,0xFF,0xFF,0xFF,0xFF      ; 1 masked draws: bright cyan; 2 OR draws: yellow; 3 XOR draws: white
        db 0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF
setup_end:

        SAVEBIN "sa_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "sa_spr.bin",0x8100,spr_end-0x8100   ; not-address: the sprite code origin
        SAVEBIN "sa_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin
