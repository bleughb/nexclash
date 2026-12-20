; Marsport (48K): the figures as hardware sprites over the game's own screen (overlay; the drawers run unchanged).
;
; The game composes each frame in a back buffer (buffer.base: 80 pixel lines of 34 bytes, 32 shown) and copies it to
; the screen (copier.entry, called twice by the show routine local.show). The object drawer (plotter.entry) saves the
; buffer under a figure in the save list (local.save.list) and draws it masked, byte-aligned (local.object.aligned) or
; shifted half a cell (local.object.half); the erase (local.object.erase) puts the saved bytes back. The player is
; drawn masked by its own loop (local.player.draw) and its block is restored from a copy (local.player.restore).
; Hooks (every buffer and screen byte stays the original's):
;   record  the three masked loops: the figure's buffer address, data pointer, size, stride and clip flags are kept
;           (objects only in mode 0, the mode whose figures sit in the save list)
;   drop    the erase drops the recorded objects, the player restore the recorded player
;   commit  after the copier's second call (local.copy.commit): every recorded figure shown as 16x16 4-bit sprites,
;           the data pixels only (the mask's holes stay the ULA's), each pixel in the ink (with BRIGHT) of the screen
;           cell it is on, so the colour is what the original shows there
;   show    the show routine on its wipe path (flag bit 4): every sprite hidden
; Each site jumps (or calls) to a 3-byte entry in the stub block (scratch.area, RAM the game never uses); the common
; stub keeps the registers, the incoming IFF, then DI, maps HPAGE at slot 0, runs the body at 28 MHz and maps the ROM
; back (lesson mmu-slot-0-with-interrupts: the IM 1 vector is under slot 0, so interrupts stay off while it is mapped).
        DEVICE ZXSPECTRUMNEXT
HPAGE   EQU 24                  ; not-address: the hook page (8K page 24, bank 12's first half)
NFIG    EQU 20                  ; not-address: most figures recorded at one time
ESIZE   EQU 8                   ; not-address: bytes an entry
MAXSPR  EQU 96                  ; not-address: most sprites a commit
LINEB   EQU 34                  ; not-address: buffer bytes a pixel line
LINES   EQU 80                  ; not-address: pixel lines in the buffer (the play area)
SPRPORT EQU 0x57                ; not-address: sprite attribute port (low byte)
PATPORT EQU 0x5B                ; not-address: sprite pattern port (low byte)

        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"

; ---------------------------------------------------------------- the stub block (RAM)
        ORG SITE_SCRATCH_AREA
stubs:
e_oa:   call hk                 ; 0 local.object.aligned
e_oh:   call hk                 ; 1 local.object.half
e_pl:   call hk                 ; 2 local.player.draw
e_er:   call hk                 ; 3 local.object.erase
e_pr:   call hk                 ; 4 local.player.restore
e_sh:   call hk                 ; 5 local.show
e_cp:   call SITE_COPIER_ENTRY  ; the displaced CALL (local.copy.commit): the copy runs as the game's, then
e_cm:   call hk                 ; 7 the commit
        ret
hk:     ex (sp),hl              ; HL = the entry's return address (its id), the game's HL on the stack
        push af
        push bc
        push de
        push ix
        HLIB_IFF_DI             ; P/V = the caller's IFF (read twice when off: lesson iff-safe-read), then DI
        push af
        nextreg HW_NR_MMU0,HPAGE
        call body
        nextreg HW_NR_MMU0,255
        pop af
        HLIB_IFF_EI
        pop ix
        pop de
        pop bc
        pop af
        ld hl,(v_res)
        ex (sp),hl              ; the game's HL back, the resume address on the stack
        ret
v_res:  dw 0
stubs_end:
        ASSERT stubs_end - stubs <= 72

; ---------------------------------------------------------------- the hook page (slot 0 while a hook runs)
; Frame at the body's entry: SP+0 return, +2 IFF, +4 IX, +6 DE, +8 BC, +10 AF (+11 A), +12 HL, +14 the game's stack.
F_IX    EQU 4
F_BC    EQU 8
F_A     EQU 11
F_HL    EQU 12
F_TOP   EQU 14
        ORG 0x0000
page:
        ds 0x100,0              ; not-address: page start kept clear (the RST and IM 1 places under slot 0)
body:   HLIB_SPEED_IN v_spd
        ld ix,0
        add ix,sp               ; IX = the frame
        ld de,stubs+3
        or a
        sbc hl,de               ; HL = 3 x id
        ld a,l
        ld hl,jt
        add a,l
        ld l,a
        jr nc,.j
        inc h
.j:     jp (hl)
jt:     jp do_oa
        jp do_oh
        jp do_pl
        jp do_er
        jp do_pr
        jp do_sh
        jp out                  ; 6: e_cp's CALL is the copier's, never this
        jp do_cm
out:    HLIB_SPEED_OUT v_spd
        ret

; the frame through IX (the speed macro leaves SP as it found it)
FX      EQU 0

; ---- record an object: aligned (kind 0) and half-cell (kind 1); the displaced LD BC,(size)
do_oa:  xor a
        ld hl,SITE_LOCAL_OBJECT_ALIGNED+4
        jr obj
do_oh:  ld a,1
        ld hl,SITE_LOCAL_OBJECT_HALF+4
obj:    ld (v_res),hl
        ld bc,(SITE_LOCAL_VAR_SIZE)
        ld (ix+FX+F_BC),c
        ld (ix+FX+F_BC+1),b
        ld c,a
        ld a,(SITE_LOCAL_VAR_MODE)
        or a
        jp nz,out               ; only mode 0: the figures the save list holds and the erase removes
        ld a,(v_nobj)
        cp NFIG
        jr nc,.full
        inc a
        ld (v_nobj),a
        dec a
        ld hl,v_obj
        call slot               ; HL = entry A of the table at HL
        ld (hl),c               ; +0 kind
        inc hl
        ld a,(ix+FX+F_HL)
        ld (hl),a               ; +1 buffer address
        inc hl
        ld a,(ix+FX+F_HL+1)
        ld (hl),a
        inc hl
        ld a,(ix+FX+F_TOP)
        ld (hl),a               ; +3 data pointer (the drawer's top of stack)
        inc hl
        ld a,(ix+FX+F_TOP+1)
        ld (hl),a
        inc hl
        ld bc,(SITE_LOCAL_VAR_SIZE)
        ld (hl),c               ; +5 rows
        inc hl
        ld (hl),b               ; +6 bytes a row
        inc hl
        ld a,(SITE_LOCAL_VAR_STRIDE)
        ld (hl),a               ; +7 source stride
        ld hl,v_obj
        ld a,(v_nobj)
        dec a
        call slot
        ld a,(SITE_LOCAL_VAR_CLIP)
        and 3
        rlca
        rlca
        rlca
        rlca
        or (hl)
        ld (hl),a               ; kind | clip flags << 4
        jp out
.full:  ld hl,v_lost
        inc (hl)
        jp out

; ---- record the player (kind 2: contiguous rows); the displaced LD IX,(data)
do_pl:  ld hl,SITE_LOCAL_PLAYER_DRAW+4
        ld (v_res),hl
        ld hl,(SITE_LOCAL_VAR_DATA)
        ld (ix+FX+F_IX),l
        ld (ix+FX+F_IX+1),h
        ld a,(v_npl)
        cp 2
        jr nc,.full
        inc a
        ld (v_npl),a
        dec a
        ld hl,v_pl
        call slot
        ld (hl),2
        inc hl
        ld a,(ix+FX+F_HL)
        ld (hl),a
        inc hl
        ld a,(ix+FX+F_HL+1)
        ld (hl),a
        inc hl
        ld de,(SITE_LOCAL_VAR_DATA)
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld bc,(SITE_LOCAL_VAR_SIZE)
        ld (hl),c
        inc hl
        ld (hl),b
        inc hl
        ld (hl),b               ; stride = bytes a row
        jp out
.full:  ld hl,v_lost
        inc (hl)
        jp out

; ---- drops: the erase (the displaced LD HL,save list) and the player restore (the displaced LD A,(flag))
do_er:  ld hl,SITE_LOCAL_OBJECT_ERASE+3
        ld (v_res),hl
        ld hl,SITE_LOCAL_SAVE_LIST
        ld (ix+FX+F_HL),l
        ld (ix+FX+F_HL+1),h
.neg:   xor a
        ld (v_nobj),a
        jp out
do_pr:  ld hl,SITE_LOCAL_PLAYER_RESTORE+3
        ld (v_res),hl
        ld a,(SITE_LOCAL_VAR_PLAYER)
        ld (ix+FX+F_A),a
        xor a
        ld (v_npl),a
        jp out

; ---- the show routine: the displaced LD HL,flags; on the wipe path every sprite hidden
do_sh:  ld hl,SITE_LOCAL_SHOW+3
        ld (v_res),hl
        ld hl,SITE_LOCAL_VAR_SHOW
        ld (ix+FX+F_HL),l
        ld (ix+FX+F_HL+1),h
        bit 4,(hl)
        jp z,out
.neg:   xor a
        ld (v_nspr),a
        call hide
        jp out

; ---- the commit: every recorded figure out as sprites, the rest hidden
do_cm:  ld hl,e_cm+3
        ld (v_res),hl
        xor a
        ld (v_nspr),a
        ld a,(v_npl)
        ld b,a
        ld hl,v_pl
        call figs
        ld a,(v_nobj)
        ld b,a
        ld hl,v_obj
        call figs
        call hide
        jp out

; HL = table, B = entries: each figure's tiles out
figs:   ld a,b
        or a
        ret z
.f:     push bc
        push hl
        call fig
        pop hl
        ld de,ESIZE
        add hl,de
        pop bc
        djnz .f
        ret

; HL = one entry: canvas (v_cv, 1-bit, screen-aligned) and its colours (v_cc), then the tiles
fig:    ld a,(hl)
        ld (v_kind),a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (v_dst),de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (v_src),de
        ld a,(hl)
        ld (v_rows),a
        inc hl
        ld a,(hl)
        ld (v_w),a
        inc hl
        ld a,(hl)
        ld (v_str),a
        ; line and column of the buffer address: off = dst - buffer.base (signed), y = floor(off / 34), c = off mod 34
        ld hl,(v_dst)
        ld de,SITE_BUFFER_BASE
        or a
        sbc hl,de
        ld b,0                  ; y (signed byte, starts at 0)
        bit 7,h
        jr z,.pos
.neg:   ld de,LINEB
        add hl,de
        dec b
        bit 7,h
        jr nz,.neg
.pos:   ld de,LINEB
.dv:    or a
        sbc hl,de
        jr c,.dd
        inc b
        jr .dv
.dd:    add hl,de
        ld a,l                  ; c 0..33
        cp 32
        jr c,.cok
        sub LINEB               ; 32, 33: the left edge of the next line
        inc b
.cok:   ld (v_c0),a
        ld a,b
        ld (v_y0),a
        ; the canvas width: aligned and player W bytes, half-cell W+1
        ld a,(v_w)
        ld c,a
        ld a,(v_kind)
        and 3
        cp 1
        jr nz,.w
        inc c
.w:     ld a,c
        or a
        ret z
        cp 9
        ret nc                  ; wider than the canvas: not shown (counted)
        ld (v_cw),a
        ld a,(v_rows)
        or a
        ret z
        cp 65
        jr c,.rk
        ld hl,v_lost
        inc (hl)
        ret
.rk:    call canvas
        call tiles
        ret

; build v_cv (rows x v_cw bytes, row stride 8) and v_cc (the 4-bit colour of each byte, 0 = not shown)
canvas: ld hl,(v_src)
        ld (v_rp),hl
        ld a,(v_y0)
        ld (v_ly),a
        ld de,v_cv
        ld a,(v_rows)
        ld b,a
.row:   push bc
        push de
        ld b,0                  ; byte k
.byte:  push bc
        call cbyte              ; A = canvas byte k of this row
        pop bc
        ld c,a
        call bufb
        and c                   ; only the pixels the buffer still shows as ink: what is drawn later stays in front
        push af
        call colour             ; A' : the colour of byte k on line v_ly (0 when not shown)
        ld c,a
        pop af
        push hl
        ld l,b
        ld h,0
        add hl,de
        ld (hl),a
        push de
        ld de,v_cc-v_cv
        add hl,de
        pop de
        ld (hl),c
        pop hl
        inc b
        ld a,(v_cw)
        cp b
        jr nz,.byte
        pop de
        ld hl,8
        add hl,de
        ex de,hl
        ld hl,(v_rp)
        ld a,(v_str)
        add a,l
        ld l,a
        jr nc,.nc
        inc h
.nc:    ld (v_rp),hl
        ld hl,v_ly
        inc (hl)
        pop bc
        djnz .row
        ret

; A = canvas byte B of the row at v_rp (B, DE kept)
cbyte:  ld hl,(v_rp)
        ld a,(v_kind)
        and 3
        cp 1
        jr z,.half
        ld a,l
        add a,b
        ld l,a
        jr nc,.a
        inc h
.a:     ld a,(hl)
        ret
.half:  ld a,l                  ; byte k = (low nibble of d[k-1]) << 4 | high nibble of d[k]
        add a,b
        ld l,a
        jr nc,.b
        inc h
.b:     ld c,0
        ld a,(v_w)
        cp b
        jr z,.last              ; k = W: no d[k]
        ld a,(hl)
        rrca
        rrca
        rrca
        rrca
        and 0x0F
        ld c,a
.last:  ld a,b
        or a
        jr nz,.prev
        ld a,(v_kind)
        bit 4,a                 ; clip bit 0: the nibble of the byte before
        jr z,.done
        jr .pv
.prev:  ld a,(v_w)
        cp b
        jr nz,.pv
        ld a,(v_kind)
        bit 5,a                 ; clip bit 1: no last nibble
        jr nz,.done
.pv:    dec hl
        ld a,(hl)
        rlca
        rlca
        rlca
        rlca
        and 0xF0
        or c
        ret
.done:  ld a,c
        ret

; A = the buffer byte under canvas byte B on line v_ly (0 off screen); BC, DE, HL kept
bufb:   ld a,(v_ly)
        cp LINES
        jr nc,.off
        ld a,(v_c0)
        add a,b
        cp 32
        jr nc,.off
        push bc
        push de
        push hl
        ld c,a
        ld a,(v_ly)
        ld l,a
        ld h,0
        add hl,hl
        ld d,h
        ld e,l                  ; 2 x line
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl               ; 32 x line
        add hl,de
        ld e,c
        ld d,0
        add hl,de
        ld de,SITE_BUFFER_BASE
        add hl,de
        ld a,(hl)
        pop hl
        pop de
        pop bc
        ret
.off:   xor a
        ret

; A = the 4-bit colour of canvas byte B on line v_ly: ink + 8 x BRIGHT of its screen cell (black: 8), 0 off screen
colour: ld a,(v_ly)
        cp LINES
        jr nc,.off              ; also negative lines
        ld a,(v_c0)
        add a,b
        cp 32
        jr nc,.off              ; also negative columns
        ld c,a
        push hl
        ld a,(v_ly)
        and 0xF8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl               ; (line / 8) x 32
        ld a,l
        or c
        ld l,a
        ld a,h
        add a,high HW_ATTR
        ld h,a
        ld a,(hl)
        pop hl
        ld c,a
        and 7
        bit 6,c
        jr z,.nb
        or 8
.nb:    or a
        ret nz
        ld a,8
        ret
.off:   xor a
        ret

; the canvas out as 16x16 tiles: each tile with a shown pixel becomes the next sprite
tiles:  ld a,0
        ld (v_ty),a
.ty:    xor a
        ld (v_tx),a
.tx:    call tile
        ld a,(v_tx)
        add a,2
        ld (v_tx),a
        ld hl,v_cw
        cp (hl)
        jr c,.tx
        ld a,(v_ty)
        add a,16
        ld (v_ty),a
        ld hl,v_rows
        cp (hl)
        jr c,.ty
        ret

; one tile at canvas byte v_tx, row v_ty -> v_pat (128 bytes); out when any pixel is set
tile:   ld a,(v_nspr)
        cp MAXSPR
        jr c,.room
        ld hl,v_lost
        inc (hl)
        ret
.room:  xor a
        ld (v_any),a
        ld hl,v_pat
        ld b,0                  ; row j
.r:     push bc
        ld a,(v_ty)
        add a,b
        ld e,a                  ; canvas row
        ld a,(v_rows)
        dec a
        cp e
        jr c,.blank             ; past the figure: 8 transparent bytes
        ld d,0
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,hl               ; row x 8
        ld a,(v_tx)
        ld c,a
        ld b,0
        add hl,bc
        push hl                 ; canvas offset
        ld bc,v_cv
        add hl,bc
        ld a,(hl)               ; byte k
        ld bc,v_cc-v_cv
        add hl,bc
        ld b,(hl)               ; its colour
        ex de,hl
        call px4                ; 4 pattern bytes from A in colour B
        pop de
        inc de                  ; byte k+1
        ld a,(v_tx)
        inc a
        push hl
        ld hl,v_cw
        cp (hl)
        pop hl
        jr nc,.one
        push hl
        ld hl,v_cv
        add hl,de
        ld a,(hl)
        ld de,v_cc-v_cv
        add hl,de
        ld b,(hl)
        pop hl
        call px4
        jr .nx
.one:   xor a
        ld b,a
        call px4
        jr .nx
.blank: xor a
        ld b,8
.bl:    ld (hl),a
        inc hl
        djnz .bl
.nx:    pop bc
        inc b
        ld a,b
        cp 16
        jr nz,.r
        ld a,(v_any)
        or a
        ret z
        jp spr

; A = 8 pixels, B = their colour: 4 bytes of two 4-bit pixels at HL (HL moves on); v_any set when a pixel shows
px4:    ld e,a
        ld a,b
        or a
        jr nz,.c
        ld e,0
.c:     ld a,e
        or a
        jr z,.z
        ld a,1
        ld (v_any),a
.z:     ld d,4
.p:     xor a
        sla e
        jr nc,.h0
        ld a,b
        rlca
        rlca
        rlca
        rlca
.h0:    sla e
        jr nc,.l0
        or b
.l0:    ld (hl),a
        inc hl
        dec d
        jr nz,.p
        ret

; the tile out as sprite v_nspr: its pattern (4-bit, pattern n = sprite n), then its attributes
spr:    ld a,(v_nspr)
        ld e,a
        srl a
        bit 0,e
        jr z,.h
        or 0x80
.h:     ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,v_pat
        ld bc,128*256+PATPORT
        otir
        ld a,e
        nextreg 0x34,a
        ld a,(v_c0)             ; x = (c0 + tx) x 8 + 32 (9 bits)
        ld hl,v_tx
        add a,(hl)
        ld l,a
        ld h,0
        bit 7,a
        jr z,.xp
        dec h
.xp:    add hl,hl
        add hl,hl
        add hl,hl
.neg_x: ld bc,32
        add hl,bc
        ld a,l
        nextreg 0x35,a
        ld a,h
        and 1
        nextreg 0x37,a          ; palette offset 0, X8
        ld a,(v_y0)             ; y = y0 + ty + 32
        ld hl,v_ty
        add a,(hl)
        add a,32
        nextreg 0x36,a
        ld a,e
        srl a
        or 0xC0
        nextreg 0x38,a          ; visible, fifth byte, pattern n / 2
        ld a,e
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a          ; 4-bit, N6 = n odd
        inc e
        ld a,e
        ld (v_nspr),a
        ret

; every sprite from v_nspr to the last shown hidden; v_shown = v_nspr
hide:   ld a,(v_shown)
        ld b,a
        ld a,(v_nspr)
        ld (v_shown),a
.h:     cp b
        ret nc
        nextreg 0x34,a
        nextreg 0x38,0
        inc a
        jr .h

; HL = entry A of a table of ESIZE-byte entries (A < 32)
slot:   push de
        add a,a
        add a,a
        add a,a
        ld e,a
        ld d,0
        add hl,de
        pop de
        ret
code_end:
        ASSERT code_end <= 0x1000

        ORG 0x1000              ; not-address: hook page variables
v_spd:  db 0
v_nobj: db 0
v_npl:  db 0
v_nspr: db 0
v_shown: db 0
v_lost: db 0
v_kind: db 0
v_dst:  dw 0
v_src:  dw 0
v_rp:   dw 0
v_rows: db 0
v_w:    db 0
v_cw:   db 0
v_str:  db 0
v_c0:   db 0
v_y0:   db 0
v_ly:   db 0
v_tx:   db 0
v_ty:   db 0
v_any:  db 0
v_pl:   ds 2*ESIZE,0
v_obj:  ds NFIG*ESIZE,0
v_pat:  ds 128,0
        ORG 0x1400              ; not-address: hook page canvas, 64 rows x 8 bytes, and its colours
v_cv:   ds 512,0
v_cc:   ds 512,0
vars_end:
        ASSERT vars_end <= 0x2000

; ---- setup (stub bank): the sprite palette (colour k at index k, black also at 8), every sprite hidden, sprites on
        ORG 0xD000              ; not-address: the loader stub's own setup origin
setup:  nextreg 0x4B,0          ; 4-bit pixel 0 is transparent
        nextreg 0x43,0x20
        ld hl,pal
        ld b,16
        ld c,0
.c:     ld a,c
        nextreg 0x40,a
        ld a,(hl)
        inc hl
        nextreg 0x41,a
        inc c
        djnz .c
        xor a
.hide:  nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.hide
        nextreg 0x15,0x01       ; sprites on, in front of the screen, clipped to it
        ret
pal:    db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6     ; the Spectrum's eight colours (RRRGGGBB)
        db 0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF     ; and BRIGHT
setup_end:

        SAVEBIN "marsport_stubs.bin",stubs,stubs_end-stubs
        SAVEBIN "marsport_page.bin",page,code_end-page
        SAVEBIN "marsport_setup.bin",setup,setup_end-setup
