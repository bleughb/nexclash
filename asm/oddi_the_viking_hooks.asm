; Oddi the Viking (Digital Brains 2010, 128K): the viking, the skeletons and the smoke as hardware sprites over the game's own
; clean rooms. Engine nexclash/oddi_the_viking.py, facts games/oddi_the_viking.md, sites docs/sites/oddi_the_viking.json.
; The game composes one box of 32 x 48 pixels (clean room, low walls, figures) and copies it to the screen. The hooks take the
; figures out of the box: they are composed, in the game's own order and with its own masks, into a second box here, and at
; the copy that box becomes sprite pixels on a fixed grid of 16 x 16 tiles.
; Stubs: alt ROM image 1 (STUBS). All other code, tables and variables: one RAM page that the stubs put into slot 1
; (0x2000-0x3FFF) for as long as a hook runs; the same stub bytes lie in it. Interrupts stay on: the game's handler (bank 0
; at 0xC000) and the ROM's (0x0038) touch neither slot 1 nor slot 5.
; The work runs at 28 MHz and stands in for work of the game that is left out; the rest of that time is waited out (h_box).
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks
PG_POOL EQU 27                                  ; not-address: 8K page of the tiles, 64 x 128 bytes
STUBS   EQU 0x2100                              ; not-address: the hooks' place in alt ROM image 1
MAP     EQU 0x3C00                              ; not-address: 12 rows of 16 tiles: tile number or 0xFF
FREE    EQU 0x3CC0                              ; not-address: stack of the free tile numbers
BOXP    EQU 0x2D00                              ; not-address: four pages, 192 bytes each: part bit 0, part bit 1, kind bit 0, kind bit 1
PAIRS    EQU 0x3100                              ; not-address: two dots (4 bits each: P0 P0 P1 P1 K0 K0 K1 K1) -> a pattern byte
TAB     EQU 0x3200                              ; not-address: per kind 1-3 two pages: four dots (P0 x 16 + P1) -> two pattern bytes
SBUF    EQU 0x3800                              ; not-address: 50 rows of 8: a picture's solid dots, 4 bytes and 4 zeros
TMP     EQU 0x3A00                              ; not-address: one tile
HSTACK  EQU 0x3C00                              ; not-address: top of the hooks' own stack
POOL    EQU 0xA000                              ; not-address: where the tiles' page is mapped
NTILE   EQU 64                                  ; not-address: tiles, sprites, patterns
NONE    EQU 0xFF                                ; not-address: no tile
VIKING  EQU 1
SKELETON EQU 2
SMOKE   EQU 3
; the game's time that is left out or runs fast, in eighths of a raster line
OWE_FETCH EQU 415                               ; not-address: the clean room into the box
OWE_SHOW EQU 398                                ; not-address: the box to the screen, less its time at 28 MHz
OWE_BLIT EQU 520                                ; not-address: one whole picture through its mask
OWE_ROW EQU 7                                   ; not-address: a piece: a row ...
OWE_BYTE EQU 11                                 ; not-address: ... and 8 times what a byte drawn takes more than one skipped
MAXDEBT EQU 60                                  ; not-address: lines the next boxes make good for at most
MAXWAIT EQU 300                                 ; not-address: lines one wait may take (under a frame)
PASSPAY EQU 137                                 ; not-address: lines a pass of the dissolve wins at 7 MHz, without the memory waits it has at 3.5
PASSFAST EQU 95                                 ; not-address: lines it takes then; more is the interrupt's, which won as much again
        INCLUDE "lib/hlib_speed.asm"

        MACRO HOOKIN
        nextreg 0x51,PG_HOOK
        ENDM
        MACRO HOOKOUT
        nextreg 0x51,0xFF
        ENDM
        MACRO ENTER
        ld (v_sp),sp
        ld sp,HSTACK
        push af
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN_SP
        call rline
        ld (v_line),hl
        ld a,(HSTACK-1)
        ld bc,(HSTACK-4)
        ld hl,(HSTACK-8)
        ENDM
        MACRO LEAVE
        call spend
        HLIB_SPEED_OUT_SP
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ENDM

; =============================== stubs: in the alt ROM and, the same bytes, in the hooks' page ===============================
        ORG STUBS
e_fetch: HOOKIN
        jp h_fetch
e_fig:  HOOKIN
        jp h_fig
e_piece: HOOKIN
        jp h_piece
e_box:  HOOKIN
        jp h_box
e_room: HOOKIN
        jp h_room
e_diss: HOOKIN
        jp h_diss
e_pause: HOOKIN
        jp h_pause
e_back: HOOKIN
        jp h_back
x_ret:  HOOKOUT
        ret
x_gate: HOOKOUT
        ld de,SITE_LOCAL_VAR_BOX
        jp SITE_LOCAL_FIGURE_BLIT + 3
x_fig:  HOOKOUT
        jp SITE_LOCAL_FIGURE_END
x_wall: HOOKOUT
        add ix,de
        add hl,de
        jp SITE_LOCAL_PIECE_BLIT + 3
x_piece: HOOKOUT
        jp SITE_LOCAL_PIECE_END
x_room: HOOKOUT
        jp SITE_LOCAL_ROOM_DONE
x_diss: HOOKOUT
        exx
        ld a,d
        cp 0
        jp SITE_LOCAL_DISSOLVE_STEP + 4
stubs_end:

; =============================== the hooks' page ===============================
; 0x93C9 CALL 0x805C (the clean room into the box) -> CALL e_fetch: a new box begins. The game's own routine, at 28 MHz
h_fetch:
        ENTER
        ld a,(v_used)
        or a
        jr z,.clean
        xor a
        ld (v_used),a
        ld hl,BOXP
        ld de,BOXP+1
        ld bc,191                               ; not-address: bytes of a plane
        ld (hl),a
!neg_clear: ldir
        ld hl,BOXP+0x100
        ld de,BOXP+0x101
        ld bc,191                               ; not-address: bytes of a plane
        ld (hl),a
        ldir
.clean: ld hl,0
        ld (v_spent),hl
!neg_owe: ld hl,OWE_FETCH
        ld (v_owed),hl
        ld ix,SITE_LOCAL_VAR_BOX
        ld bc,0x3004                            ; not-address: 48 rows of 4 bytes, the game's own arguments
        call SITE_LOCAL_ROUTINE_FETCH
        ld (r_hl),hl
        ld (r_de),de
        ld (r_bc),bc
        ld (r_ix),ix
        push af
        pop hl
        ld (r_af),hl
        call spend
        HLIB_SPEED_OUT_SP
        ld hl,(r_af)
        push hl
        pop af
        ld ix,(r_ix)
        ld bc,(r_bc)
        ld de,(r_de)
        ld hl,(r_hl)
        ld sp,(v_sp)
        jp x_ret

; 0x93EC: a whole picture, HL = ink, IX = mask, under the stacked word the caller of the routine
h_fig:  ENTER
        ld (v_ink),hl
        ld (v_mask),ix
        ld hl,(v_sp)
        inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,(v_ink)
        ld a,e
        cp SITE_LOCAL_CALLER_SINGLE & 255
        jr nz,.other
        ld a,d
        cp SITE_LOCAL_CALLER_SINGLE >> 8
        jr nz,.other
        ld hl,(SITE_LOCAL_VAR_SINGLEPIC)        ; the picture is in the caller's own operand
        ld a,h
        cp SITE_LOCAL_VAR_WORK >> 8
        ld c,SMOKE
        jr z,.kind
        call bypic
        jr .kind
.other: ld a,h
        cp SITE_LOCAL_VAR_WORK >> 8
        jr nz,.pic
        ld a,e
        cp SITE_LOCAL_CALLER_GATE & 255
        jr nz,.who
        ld a,d
        cp SITE_LOCAL_CALLER_GATE >> 8
        jr z,.gate
.who:   ld a,(SITE_LOCAL_VAR_WHO)
!neg_who: cp 0xC0                               ; not-address: bits 6-7: the viking moves
        ld c,VIKING
        jr nc,.kind
        ld c,SKELETON
        jr .kind
.pic:   call bypic
.kind:  ld a,c
        ld hl,0
        ld (v_src),hl                           ; source and box offset 0
        ld hl,0x0430                            ; not-address: 48 rows, 4 bytes
        ld (v_rows),hl
        call compose
        ld hl,(v_owed)
        ld de,OWE_BLIT
        add hl,de
        ld (v_owed),hl
        LEAVE
        push bc                                 ; registers as the game's loop leaves them
        ld bc,192                               ; not-address: bytes of a picture
        add hl,bc
        add ix,bc
        pop bc
!neg_b:  ld b,0
        ld de,SITE_LOCAL_VAR_BOX + 192
        ld sp,(v_sp)
        jp x_fig
.gate:  ld hl,0                                 ; a gate that comes or goes: the game draws it, the second box loses what it covers
        ld (v_src),hl
        ld hl,0x0430                            ; not-address: 48 rows, 4 bytes
        ld (v_rows),hl
!neg_gate: call cover
        LEAVE
        ld sp,(v_sp)
        jp x_gate

; HL = a picture -> C = kind. The mirrored copy at SITE_LOCAL_VAR_MIRROR: one bit of its mask tells
bypic:  ld a,h
        cp SITE_LOCAL_VAR_MIRROR >> 8
        jr nz,.own
        ld a,(SITE_LOCAL_VAR_TELL)
!neg_tell: and 0x10                             ; not-address: a bit
        ld c,VIKING
        ret nz
        ld c,SKELETON
        ret
.own:   ld de,SITE_LOCAL_VAR_VIKINGPICS
        or a
        sbc hl,de
        ld c,VIKING
        ret nc
        ld c,SKELETON
        ret

; 0x94BB: a piece from the list of cells: HL = ink, IX = mask, DE = offset, C bytes wide, A rows, B - 1 the box's first byte
h_piece:
        ENTER
        ld (v_ink),hl
        ld (v_mask),ix
        ld (v_rows),a
        ld a,c
        ld (v_wide),a
        ld a,e
        ld (v_src),a
        ld a,b
        dec a
        ld (v_dst),a
        push hl
        ld de,SITE_LOCAL_VAR_WALLPICS
        or a
        sbc hl,de
        ld a,h
        pop hl
        cp 3                                    ; not-address: walls and gates: 0x300 bytes
        jr c,.wall
        call bypic
        ld a,c
!neg_piece: call compose
        ; the loop left out: rows x (OWE_ROW + bytes x OWE_BYTE / 8), then half a unit a step of the game's walk to the
        ; first byte (0x94C8, 19 T a step)
        ld a,(v_wide)
        ld b,a
        xor a
.mul:   add a,OWE_BYTE
        djnz .mul
        rrca
        rrca
        rrca
        and 31
        add a,OWE_ROW
        ld e,a
        ld d,0
        ld a,(v_rows)
        ld b,a
        ld hl,(v_owed)
.sum:   add hl,de
        djnz .sum
        ld a,(v_dst)
        srl a
        ld e,a
        add hl,de
        ld (v_owed),hl
        LEAVE
        ; registers as the game's loops leave them
        ld (v_a),a
        ex af,af'
        ld a,4                                  ; not-address: bytes of a row
        sub c
        cp 0
        ex af,af'
        push de
        exx
        pop bc
        ld b,0
        exx
        push bc
        ld a,(v_a)
        add a,a
        add a,a                                 ; at most 192
        ld c,a
        ld b,0
        add ix,de
        add ix,bc
        add hl,de
        add hl,bc
        ex de,hl
        ld hl,SITE_LOCAL_VAR_BOX - 1
        add hl,bc
        pop bc
        push bc
        ld c,b
        ld b,0
        add hl,bc
        ex de,hl
        pop bc
        ld b,0
        ld sp,(v_sp)
        jp x_piece
.wall:
!neg_wall: call cover
        LEAVE
        ld sp,(v_sp)
        jp x_wall

; a piece of scenery drawn by the game: the second box loses its solid dots. v_ink, v_mask, v_src, v_dst, v_rows, v_wide
cover:  ld a,(v_used)
        or a
        ret z
        call sources
        ld a,(v_wide)
        ld b,a
        ld a,4
        sub b
        ld (.skip1+1),a
        ld (.skip2+1),a
        ld a,(v_dst)
        ld ixl,a
        ld a,(v_rows)
        ld ixh,a
.row:   ld a,(v_wide)
        ld b,a
.b:     ld a,(de)                               ; mask 1 and ink 0: a dot not covered
        cpl
        or (hl)
        cpl
        ld c,a
        push hl
        ld h,BOXP >> 8
        ld a,ixl
        ld l,a
        ld a,(hl)
        and c
        ld (hl),a
        inc h
        ld a,(hl)
        and c
        ld (hl),a
        pop hl
        inc hl
        inc de
        inc ixl
        djnz .b
        ld b,0
.skip1: ld c,0
        add hl,bc
        ex de,hl
        add hl,bc
        ex de,hl
        ld a,ixl
.skip2: add a,0
        ld ixl,a
        dec ixh
        jr nz,.row
        ret

; -> HL = ink + v_src, DE = mask + v_src
sources: ld a,(v_src)
        ld c,a
        ld b,0
        ld hl,(v_mask)
        add hl,bc
        ex de,hl
        ld hl,(v_ink)
        add hl,bc
        ret

; a piece of a figure of kind A into the second box: body = ink, inside = solid without ink, outline = those of them at the
; picture's rim (up, down, left, right)
compose:
        ld b,a
        ld c,a
        cp SMOKE
        jr nz,.bit
        inc a                                   ; kinds 1, 2, 3 are bits 1, 2, 4
.bit:   ld hl,v_used
        or (hl)
        ld (hl),a
        ld a,b
        rrca
        sbc a,a
        ld (c_k0+1),a
        ld (c_k0b+1),a
        ld a,b
        rrca
        rrca
        sbc a,a
        ld (c_k1+1),a
        ld (c_k1b+1),a
        ; the solid dots of the rows needed, and of a row above and below
        ld a,(v_src)
        ld b,a
        and 3
        ld (v_col),a
        srl b
        srl b                                   ; B = first row
        ld a,(v_rows)
        add a,b
        inc a
        cp 49                                   ; not-address: rows + 1
        jr c,.end
        ld a,48                                 ; not-address: rows
.end:   ld c,a                                  ; C = the row behind the last
        ld a,b
        or a
        jr z,.first
        dec a
.first: ld l,a                                  ; the first row built
        ld h,0
        ld b,a
        ld a,c
        sub b
        ld ixl,a
        add hl,hl
        add hl,hl
        ld b,h
        ld c,l
        ld hl,(v_ink)
        add hl,bc
        push hl
        ld hl,(v_mask)
        add hl,bc
        ex de,hl                                ; DE = mask
        ld h,b
        ld l,c
        add hl,hl
        ld bc,SBUF+8
        add hl,bc
        ld b,h
        ld c,l                                  ; BC = the row in SBUF
        pop hl                                  ; HL = ink
.srow:
        DUP 4
        ld a,(de)
        cpl
        or (hl)
        ld (bc),a
        inc hl
        inc de
        inc c
        EDUP
        ld a,c
        add a,4
        ld c,a
        jr nc,.nc
        inc b
.nc:    dec ixl
        jr nz,.srow
        ; the dots
        call sources
        ex de,hl                                ; DE = ink
        ld a,(v_src)
        and 0xFC                                ; not-address: a mask
        ld l,a
        ld h,0
        add hl,hl
        ld bc,SBUF+8
        add hl,bc
        ld a,(v_col)
        ld c,a
        ld b,0
        add hl,bc
        push hl
        pop ix                                  ; IX = solid dots
        ld a,(v_wide)
        ld c,a
        ld a,(v_col)
        add a,c
        ld (c_last+1),a
        ld a,4
        sub c
        ld (c_skip+1),a
        add a,4
        ld (c_skip2+1),a
        ld a,(v_dst)
        ld l,a
        ld h,BOXP >> 8
        ld a,(v_rows)
        ld (v_cnt),a
c_byte: ld a,(ix+0)
        or a
        jr z,c_next
        ld c,a                                  ; C = solid
        ld a,(de)
        ld (c_ink+1),a
        cpl
        and c
        ld (c_gap+1),a
        ld (c_g1+1),a
        ld (c_g2+1),a
        jr z,c_nogap
        ld a,(ix-1)
        rra
        ld a,c
        rra
        ld b,a
        ld a,(ix+1)
        rla
        ld a,c
        rla
        and b
        and (ix-8)
!neg_rim: and (ix+8)
        cpl
c_gap:  and 0                                   ; the rim: outline
c_nogap2:
c_ink:  or 0
        ld b,a
        ld a,(hl)
        inc h
        or (hl)
        dec h
        jr nz,c_merge
        ld (hl),b
        inc h
c_g1:   ld (hl),0
        inc h
c_k0:   ld (hl),0
        inc h
c_k1:   ld (hl),0
        ld h,BOXP >> 8
c_next: inc l
        inc de
        inc ixl
        ld a,ixl
        and 7
c_last: cp 0
        jr nz,c_byte
        ld a,l
c_skip: add a,0
        ld l,a
        ld a,(c_skip+1)
        add a,e
        ld e,a
        jr nc,.nc
        inc d
.nc:    ld b,0
c_skip2: ld c,0
        add ix,bc
        ld a,(v_cnt)
        dec a
        ld (v_cnt),a
        jr nz,c_byte
        ret
c_nogap: xor a
        jr c_nogap2
c_merge: ld a,c
        cpl
        ld c,a                                  ; C = dots that stay
        ld a,(hl)
!neg_mask: and c
        or b
        ld (hl),a
        inc h
        ld a,(hl)
        and c
c_g2:   or 0
        ld (hl),a
        inc h
        ld a,c
        cpl
c_k0b:  and 0
        ld b,a
        ld a,(hl)
        and c
        or b
        ld (hl),a
        inc h
        ld a,c
        cpl
c_k1b:  and 0
        ld b,a
        ld a,(hl)
        and c
        or b
        ld (hl),a
        ld h,BOXP >> 8
        jr c_next

; 0x9415 CALL 0x803B (the box to the screen, at DE = row, column) -> CALL e_box: the second box into fresh tiles first, the wait,
; then the game's own copy at its own speed; at its end the new tiles show and the old ones go, in one go
h_box:  ENTER
        ld (v_at),de
        ld hl,v_new
        ld (v_newp),hl
        ld hl,v_old
        ld (v_oldp),hl
        nextreg 0x55,PG_POOL
        ld a,(v_used)                           ; one kind only: its pair of tables; more: dot by dot
        ld b,0
        cp 1
        jr z,.one
        inc b
        cp 2
        jr z,.one
        inc b
        cp 4
        jr z,.one
        ld b,NONE
.one:   ld a,b
        cp NONE
        jr z,.set
        add a,a
        add a,TAB >> 8
.set:   ld (v_table),a
        ld a,(v_at+1)
        srl a
        ld (v_tr),a
        ld a,(v_at+1)
        add a,5                                 ; not-address: the box's last row of cells
        srl a
        ld (v_lastr),a
.rows:  ld a,(v_at)
        srl a
        ld (v_tc),a
        ld a,(v_at)
        add a,3
        srl a
        ld (v_lastc),a
.cols:  call tile
        ld hl,v_tc
        inc (hl)
        ld a,(v_lastc)
        cp (hl)
        jr nc,.cols
        ld hl,v_tr
        inc (hl)
        ld a,(v_lastr)
        cp (hl)
        jr nc,.rows
        nextreg 0x55,5                          ; not-address: the game's own page
        ; wait until the time of what was left out, and of the copy that now runs fast, has gone by
        ld hl,(v_owed)
        ld de,OWE_SHOW
        add hl,de
        DUP 3
        srl h
        rr l
        EDUP
        ld de,(v_spent)
        or a
        sbc hl,de
        jr c,.late
        ld de,(v_debt)
        sbc hl,de
        jr nc,.even
.late:  xor a                                   ; too long already: the next boxes make good for it
        sub l
        ld l,a
        sbc a,a
        sub h
        ld h,a
        ld de,MAXDEBT
        sbc hl,de
        add hl,de
        jr c,.owes
        ex de,hl
.owes:  ld (v_debt),hl
        jr .go
.even:  ld de,0
        ld (v_debt),de
        ld de,MAXWAIT
        push hl
        sbc hl,de
        pop hl
        jr c,.need
        ex de,hl
.need:  ld (v_need),hl
.wait:  call rline
        ld de,(v_line)
        call since
        ld de,(v_need)
        or a
        sbc hl,de
!neg_wait: jr c,.wait
.go:    ld de,(v_at)
        ld hl,SITE_LOCAL_VAR_BOX - 2
        ld bc,(HSTACK-4)
        call SITE_LOCAL_ROUTINE_SHOW
        ld (r_hl),hl
        ld (r_de),de
        ld (r_bc),bc
        push af
        pop hl
        ld (r_af),hl
        ld bc,(v_newp)
        ld hl,v_new
.on:    ld a,l
        cp c
        jr z,.offs
        ld a,(hl)
        inc hl
        nextreg 0x34,a
        srl a
        or 0xC0
        nextreg 0x38,a
        jr .on
.offs:  ld bc,(v_oldp)
        ld hl,v_old
.off:   ld a,l
        cp c
        jr z,.done
        ld a,(hl)
        inc hl
        nextreg 0x34,a
!neg_off: nextreg 0x38,0
        push hl
        ld hl,(v_freep)                         ; free again
        ld (hl),a
        inc hl
        ld (v_freep),hl
        pop hl
        jr .off
.done:  HLIB_SPEED_OUT_SP
        ld hl,(r_af)
        push hl
        pop af
        ld bc,(r_bc)
        ld de,(r_de)
        ld hl,(r_hl)
        ld ix,(HSTACK-10)
        ld sp,(v_sp)
        jp x_ret

; the tile v_tr, v_tc: what the box now shows in it, and what it held outside the box
tile:   xor a
        ld (v_any),a
        call mapat
        ld a,(hl)
        ld (v_was),a
        ld hl,(v_freep)
        dec hl
        ld a,l
        cp (FREE & 255) - 1
        ret z                                   ; no tile left: cannot be with three figures
        ld a,(hl)
        ld (v_id),a
        call poolat
        ld (v_to),hl
        ld a,(v_was)
        call poolat
        ld (v_from),hl
        xor a
.q:     ld (v_q),a
        ; the cell's column in the box
        ld b,a
        and 1
        ld c,a
        ld a,(v_tc)
        add a,a
        add a,c
        ld c,a
        ld a,(v_at)
        neg
        add a,c
        ld e,a                                  ; E = column in the box
        ld a,b
        srl a
        ld c,a
        ld a,(v_tr)
        add a,a
        add a,c
        ld c,a
        ld a,(v_at+1)
        neg
        add a,c
        ld d,a                                  ; D = row in the box
        ; the cell's place in a tile: 0, 4, 64, 68
        ld a,b
        and 1
        add a,a
        add a,a
        bit 1,b
        jr z,.pl
        add a,64                                ; not-address: half a tile
.pl:    ld c,a
        ld b,0
        ld a,e
        cp 4
        jr nc,.outside
        ld a,d
        cp 6
        jr nc,.outside
        ld hl,(v_to)
        add hl,bc
        ex de,hl
        ; box offset = row x 32 + column
        ld a,h
        rrca
        rrca
        rrca
        add a,l
        ld ixl,a
        call cell
        jr .nq
.outside:
        ld hl,(v_to)
        add hl,bc
        ex de,hl
        ld a,(v_was)
        inc a
        jr z,.empty
        ld hl,(v_from)
        add hl,bc
        ld a,8
.cp:
        DUP 4
        ldi
        EDUP
        ld bc,4
        add hl,bc
        ex de,hl
        add hl,bc
        ex de,hl
        dec a
        jr nz,.cp
        ld bc,-64                               ; not-address: back over the cell's 8 rows
        add hl,bc
        ld de,5
        ld b,8
        xor a
.any:
        DUP 3
        or (hl)
        inc l
        EDUP
        or (hl)
        jr nz,.some
        add hl,de
        djnz .any
.some:  ld c,a
!neg_keep: ld a,(v_any)
        or c
        ld (v_any),a
        jr .nq
.empty: ld b,8
.z:     xor a
        DUP 4
        ld (de),a
        inc e
        EDUP
        ld a,e
        add a,4
        ld e,a
        djnz .z
.nq:    ld a,(v_q)
        inc a
        cp 4
        jp nz,.q
        ; anything in it?
        ld a,(v_any)
        or a
        ld a,NONE
        jr z,.store
        ld hl,(v_freep)
        dec hl
        ld (v_freep),hl
        ld a,(v_id)
        ld hl,(v_newp)
        ld (hl),a
        inc hl
        ld (v_newp),hl
        nextreg 0x34,a
        ld b,a
        srl a
        or 0x40                                 ; not yet on show
        nextreg 0x38,a
        ld a,b
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a
        ld a,(v_tc)
        add a,2
        ld l,a
        ld h,0
        DUP 4
        add hl,hl
        EDUP
        ld a,l
        nextreg 0x35,a
        ld a,h
        nextreg 0x37,a
        ld a,(v_tr)
        add a,2
        swapnib
!neg_y:  nextreg 0x36,a
        ld a,(v_id)
        ld hl,(v_to)
        call upload
        ld a,(v_id)
.store: push af
        call mapat
        pop af
        ld (hl),a
        ld a,(v_was)
        cp NONE
        ret z
        ld hl,(v_oldp)
        ld (hl),a
        inc hl
        ld (v_oldp),hl
        ret

; -> HL = the map's entry of v_tr, v_tc
mapat:  ld a,(v_tr)
        swapnib
        ld l,a
        ld a,(v_tc)
        add a,l
        ld l,a
        ld h,MAP >> 8
        ret

; A = tile -> HL = its bytes
poolat: ld h,a
        ld l,0
        srl h
        rr l
        ld a,h
        add a,POOL >> 8
        ld h,a
        ret

; A = tile, HL = 128 bytes: to the sprite pattern of the same number. AF, BC, HL lost
upload: rrca
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld bc,0x805B                            ; not-address: 128 bytes to port 0x5B
        otir
        ret

; one cell of the box (IXL = its first byte) as 8 rows of 4 pattern bytes at DE, 8 apart
cell:   ld b,8
.row:   push bc
        ld a,ixl
        ld l,a
        ld h,BOXP >> 8
        ld b,(hl)
        inc h
        ld c,(hl)
        ld a,b
        or c
        jp z,.none
        ld (v_any),a
        ld a,(v_table)
        cp NONE
        jr z,.mixed
.table: ld h,a
        ld a,c
        rrca
        rrca
        rrca
        rrca
        and 15
        ld l,a
        ld a,b
        and 0xF0
        or l
        ld l,a
        ld a,(hl)
        ld (de),a
        inc e
        inc h
        ld a,(hl)
        ld (de),a
        inc e
        dec h
        ld a,b
        rlca
        rlca
        rlca
        rlca
        and 0xF0
        ld l,a
        ld a,c
        and 15
        or l
        ld l,a
        ld a,(hl)
        ld (de),a
        inc e
        inc h
        ld a,(hl)
        ld (de),a
        inc e
        jp .next
.mixed: inc h
        ld a,(hl)
        inc h
        ld l,(hl)
        cp 1                                    ; a byte of one kind only: its pair of tables again
        jr c,.uni
        cp 0xFF
        jr nz,.dots
.uni:   ld h,a
        ld a,l
        cp 1
        jr c,.uni2
        cp 0xFF
        jr nz,.dots2
.uni2:  and 2
        sub h                                   ; kind = 1 with bit 0 (0xFF = -1) + 2 with bit 1
        dec a
        add a,a
        add a,TAB >> 8
        jr .table
.dots2: ld a,h
.dots:
        ld h,a                                  ; H, L = the kinds' bits
        DUP 4
        xor a
        sla b
        rla
        sla b
        rla
        sla c
        rla
        sla c
        rla
        sla h
        rla
        sla h
        rla
        sla l
        rla
        sla l
        rla
        push hl
        ld l,a
        ld h,PAIRS >> 8
        ld a,(hl)
        pop hl
        ld (de),a
        inc e
        EDUP
        jr .next
.none:
        DUP 4
        ld (de),a
        inc e
        EDUP
.next:  ld a,e
        add a,4
        ld e,a
        ld a,ixl
        add a,4
        ld ixl,a
        pop bc
        dec b
        jp nz,.row
        ret

; 0x9061: a new room is copied over the old one, 6,144 bytes; the old figures go third by third with it
h_room: ld hl,SITE_LOCAL_VAR_ROOM
        ld de,HW_SCREEN
        ld bc,0x800                             ; not-address: a third
        ldir
!neg_third: nextreg 0x1C,2
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,64
        nextreg 0x19,191
        ld bc,0x800                             ; not-address: a third
        ldir
        nextreg 0x1C,2
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,128
        nextreg 0x19,191
        ld bc,0x800                             ; not-address: a third
        ldir
        ld (v_sp),sp
        ld sp,HSTACK
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP
        ld b,NTILE
        xor a
!neg_hide:
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
        ld hl,MAP
        ld de,MAP+1
        ld bc,191                               ; not-address: entries of the map less one
        ld (hl),NONE
        ldir
        ld hl,FREE
        ld b,NTILE
        xor a
        ld (v_cut),a
.f:     ld (hl),a
        inc hl
        inc a
        djnz .f
        ld (v_freep),hl
        nextreg 0x1C,2
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(v_sp)
        jp x_room

; 0x7EF9: the picture dissolves: one line of every row of cells, HL's, has just gone one dot to the right inside its cells.
; A step of the dissolve is 1 to 8 passes and one HALT; D' = passes still to come. The game has no time to spare here, so its
; next pass gets 7 MHz (v_lent) and what that wins, less this hook's own lines, is waited out before it; the last wait but none
; pays for the hook after it too, and with D' = 0 the game has its own speed again, before the HALT. The wait counts lines at
; 3.5 MHz, so an interrupt in it takes its full time on top, as in the original. Only for a game at 3.5 MHz.
h_diss: ld (v_sp),sp
        ld sp,HSTACK
        push af
        ld a,(v_freep)
        cp (FREE + NTILE) & 255
        jp z,.none                              ; no figure on show
        push bc
        push de
        push hl
        push ix
        ld a,h
        and 7
        add a,a
        add a,a
        add a,a
        ld (.line+1),a                          ; the line's first byte in a tile
        HLIB_SPEED_IN_SP
        call rline
        ld (v_line),hl
        nextreg 0x55,PG_POOL
        ld hl,MAP
.m:     ld a,(hl)
        cp NONE
        jr z,.next
        push hl
        push af
        ld a,(v_cut)
        or a
        jr z,.whole
        pop af                                  ; the pause box took dots away and the game never put them back
        push af
        push hl
        call place
        pop hl
        pop af
        push af
        call poolat
        call cut
.whole: pop af
        push af
        call poolat
        ld d,h
        ld e,l
.line:  ld a,0
        add a,l
        ld l,a
        call right
        ld a,l
        add a,56                                ; not-address: to the same line of the next cell
        ld l,a
        call right
        ex de,hl
        pop af
        call upload
        pop hl
.next:  inc l
        ld a,l
        cp 192                                  ; not-address: entries of the map
        jr nz,.m
        xor a
        ld (v_cut),a
        nextreg 0x55,5                          ; not-address: the game's own page
        pop af                                  ; the speed the last pass had
        ld b,a
        or a
        jr z,.pay
        dec a
        jr nz,.same
        ld a,(v_lent)
        or a
        jr nz,.pay
.same:  xor a                                   ; the player's own speed: as it is
        ld (v_lent),a
        ld a,b
        jr .speed
.pay:   ld a,(v_lent)                           ; how much longer than alone the pass at 7 MHz took: half an interrupt
        or a
        ld l,0
        jr z,.first
        ld hl,(v_line)
        ld de,(v_out)
        call since
        ld a,l
        sub PASSFAST
        jr nc,.more
        xor a
.more:  ld l,a
.first: ld a,l
        ld (v_late),a
        exx
        ld a,d
        exx
        or a
        jr z,.last
        push af
        call .lines
        ld c,l
        ld a,(v_late)
        add a,PASSPAY
        sub c
        ld c,l
        ld b,a
        pop af
        dec a
        ld a,b
        jr nz,.all
        sub c                                   ; the hook after the last pass: as long as this one
.all:   call .count
        call rline
        ld (v_out),hl
        ld a,1
        jr .lend
.last:  ld a,(v_late)
        call .count
!neg_slow: ld a,0
.lend:  ld (v_lent),a
.speed: nextreg 0x07,a
        pop ix
        pop hl
        pop de
        pop bc
.none:  pop af
        ld sp,(v_sp)
        jp x_diss
.lines: call rline                              ; -> HL = lines since this hook began
        ld de,(v_line)
        jp since
.count: nextreg 0x07,0                          ; speed: inside the hook: A lines go by at 3.5 MHz; the way out writes the speed due
        or a
        ret z
        ld e,a
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1F
        out (c),a
        inc b
        in d,(c)
.same_line: in a,(c)
        cp d
        jr z,.same_line
        ld d,a
        dec e
!neg_pad: jr nz,.same_line
        ret

; a line of a tile at HL: each half (8 dots) one dot to the right. HL + 8
right:  ld c,2

.half:
!neg_drop: xor a
        ld b,4
.b:     rrd
        inc l
        djnz .b
        dec c
        jr nz,.half
        ret

; L = a map entry's number -> v_tr, v_tc
place:  ld a,l
        and 15
        ld (v_tc),a
        ld a,l
        swapnib
        and 15
        ld (v_tr),a
        ret

; HL = 128 bytes of the tile v_tr, v_tc: the cells under the pause box (columns 9-22, rows 10-16) lose their dots
cut:    xor a
.q:     ld (v_q),a
        ld b,a
        and 1
        ld c,a
        ld a,(v_tc)
        add a,a
        add a,c
        sub 9                                   ; not-address: the box's first column
        cp 14                                   ; not-address: columns
        jr nc,.not
        ld a,b
        srl a
        ld c,a
        ld a,(v_tr)
        add a,a
        add a,c
!neg_cut: sub 10                                ; not-address: the box's first row
        cp 7                                    ; not-address: rows
        jr nc,.not
        push hl
        ld a,b
        and 1
        add a,a
        add a,a
        bit 1,b
        jr z,.pl
        add a,64                                ; not-address: half a tile
.pl:    ld c,a
        ld b,0
        add hl,bc
        ld b,8
        ld de,5
        xor a
.z:
        DUP 3
        ld (hl),a
        inc hl
        EDUP
        ld (hl),a
        add hl,de
        djnz .z
        pop hl
.not:   ld a,(v_q)
        inc a
        cp 4
        jr nz,.q
        ret

; 0x8776 CALL 0x7FA7 (the pause box's place is saved) -> CALL e_pause: the box covers the figures too
h_pause:
        call SITE_LOCAL_ROUTINE_KEEP
        ENTER
        ld a,1
        ld (v_cut),a
!neg_pause: call resend
        LEAVE
        ld sp,(v_sp)
        jp x_ret

; 0x87BA CALL 0x7FD6 (what stood there comes back) -> CALL e_back
h_back: call SITE_LOCAL_ROUTINE_BACK
        ENTER
        xor a
        ld (v_cut),a
!neg_back: call resend
        LEAVE
        ld sp,(v_sp)
        jp x_ret

; every tile the pause box touches (rows 5-8, columns 4-11) to its pattern again, cut when v_cut is set
resend: nextreg 0x55,PG_POOL
        ld hl,MAP + 5 * 16
.m:     ld a,l
        and 15
        cp 4
        jr c,.next
        cp 12
        jr nc,.next
        ld a,(hl)
        cp NONE
        jr z,.next
        push hl
        ld (v_id),a
        call place
        ld a,(v_id)
        call poolat
        ld de,TMP
        ld bc,128                               ; not-address: bytes of a tile
        ldir
        ld hl,TMP
        ld a,(v_cut)
        or a
        call nz,cut
        ld a,(v_id)
        nextreg 0x34,a
        nextreg 0x38,0                          ; off while its pattern is written
        ld hl,TMP
        call upload
        ld a,(v_id)
        nextreg 0x34,a                          ; the pattern port may have moved it
        srl a
        or 0xC0
        nextreg 0x38,a
        pop hl
.next:  inc l
        ld a,l
        cp 9 * 16
        jr nz,.m
        nextreg 0x55,5                          ; not-address: the game's own page
        ret

; HL = the raster line. A, BC lost
rline:  ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        and 1
        ld h,a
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
        and 1
        cp h
        jr nz,rline
        ret

; HL = the line now, DE = an earlier line -> HL = the lines between them
since:  or a
        sbc hl,de
        ret nc
        ld de,311                               ; not-address: lines of a 128K frame
        add hl,de
        ret

; the hook's own lines are added to v_spent. AF, BC, DE, HL lost
spend:  call rline
        ld de,(v_line)
        call since
        ld de,(v_spent)
        add hl,de
        inc hl                                  ; the way in and out, outside the two readings
        inc hl
        ld (v_spent),hl
        ret

v_sp:   dw 0
v_line: dw 0
v_spent: dw 0
v_owed: dw 0
v_need: dw 0
v_debt: dw 0
v_ink:  dw 0
v_mask: dw 0
v_src:  db 0                                    ; v_src, v_dst and v_rows, v_wide are written as words
v_dst:  db 0
v_rows: db 0
v_wide: db 0
v_col:  db 0
v_cnt:  db 0
v_a:    db 0
v_used: db 0                                    ; the kinds in the box: bits 0-2
v_table: db 0
v_cut:  db 0                                    ; the pause box is on show
v_at:   dw 0
v_tr:   db 0
v_tc:   db 0
v_lastr: db 0
v_lastc: db 0
v_was:  db 0
v_id:   db 0
v_q:    db 0
v_any:  db 0
v_to:   dw 0
v_from: dw 0
v_newp: dw 0
v_oldp: dw 0
v_freep: dw FREE + NTILE
code_end:
        ASSERT code_end <= BOXP
        ORG 0x3D00                              ; not-address: behind the tables, zeros in the build
v_new:  ds 16
v_old:  ds 16
r_af:   dw 0
r_bc:   dw 0
r_de:   dw 0
r_hl:   dw 0
r_ix:   dw 0
v_out:  dw 0                                    ; the line the pass at 7 MHz began in
v_late: db 0
v_lent: db 0                                    ; 1: the dissolve's next pass runs at 7 MHz by this hook's doing

; =============================== start-up, called once by the loader stub ===============================
        ORG 0xD000                              ; not-address: the loader stub's own setup origin
setup:  nextreg 0x43,0x20                       ; sprite palette 0, auto-increment
        nextreg 0x4B,0
        nextreg 0x40,0
        ld hl,pal
        ld b,16
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01
        ret
pal:    ds 16                                   ; the build writes the palette here
setup_end:

        SAVEBIN "oddi_stub.bin",STUBS,stubs_end-STUBS
        SAVEBIN "oddi_code.bin",STUBS,code_end-STUBS
        SAVEBIN "oddi_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above
