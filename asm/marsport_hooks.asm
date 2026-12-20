; Marsport (48K): the figures as hardware sprites over the game's own screen (overlay; the drawers run unchanged).
;
; The game composes each frame in a back buffer (buffer.base: 80 pixel lines of 34 bytes, 32 shown) and copies it to
; the screen (copier.entry, called twice by the show routine local.show). The object drawer (plotter.entry) saves the
; buffer under a figure in the save list (local.save.list) and draws it masked, byte-aligned (local.object.aligned) or
; shifted half a cell (local.object.half); the erase (local.object.erase) puts the saved bytes back. The player is
; drawn masked by its own loop (local.player.draw) and its block is restored from a copy (local.player.restore).
; Hooks (every buffer and screen byte stays the original's):
;   record  the three masked loops: the figure's buffer address, data and mask pointers, size, stride, clip flags and
;           its sequence number (the draw order) are kept (objects only in mode 0, the mode whose figures sit in the
;           save list)
;   drop    the erase drops the recorded objects, the player restore the recorded player
;   commit  after the copier's second call (local.copy.commit): every recorded figure shown as 16x16 4-bit sprites in
;           draw order (later draws get higher sprite numbers, in front). Solid inside the outline (owner rule
;           2026-12-21): every pixel inside the mask (mask 0 or data 1) that the buffer still holds as the figure drew it
;           is shown, ink pixels in the cell's ink, paper pixels in the cell's paper (with BRIGHT; black is pixel 8),
;           so the colour is what the original shows there; only pixels outside the mask are transparent. Each tile is
;           written into its sprite's entry of a pattern cache; an unchanged entry keeps its pattern (no upload)
;   show    the show routine on its wipe path (flag bit 4): every sprite hidden
; Each site jumps (or calls) to a 3-byte entry in the stub block (scratch.area, RAM the game never uses); the common
; stub keeps the registers, the incoming IFF, then DI, maps HPAGE at slot 0, runs the body at 28 MHz and maps the ROM
; back (lesson mmu-slot-0-with-interrupts: the IM 1 vector is under slot 0, so interrupts stay off while it is mapped).
        DEVICE ZXSPECTRUMNEXT
HPAGE   EQU 24                  ; not-address: the hook page (8K page 24, bank 12's first half)
CPAGE   EQU 25                  ; not-address: the second hook page (tables, pattern cache), slot 1 in the commit
NFIG    EQU 20                  ; not-address: most figures recorded at one time
ESIZE   EQU 16                  ; not-address: bytes an entry
E_SEQ   EQU 10                  ; not-address: an entry's sequence number
MAXSPR  EQU 64                  ; not-address: most sprites a commit
WLINES  EQU 210                 ; not-address: video lines of the original from the show routine to its copy's end
NLINES  EQU 312                 ; not-address: video lines a 48K frame
LINEB   EQU 34                  ; not-address: buffer bytes a pixel line
PW      EQU 12                  ; not-address: plane row bytes
PLO     EQU 0x1480              ; not-address: the owned plane (hook page, past the variables)
PLI     EQU PLO+0x400           ; not-address: the ink plane (a whole number of pages on)
PLL     EQU PLI+0x400           ; not-address: the owned plane with the outline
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
F_IFF   EQU 2
F_IX    EQU 4
F_DE    EQU 6
F_BC    EQU 8
F_A     EQU 11
F_HL    EQU 12
F_TOP   EQU 14
        ORG 0x0000
page:
        ds 0x38,0               ; not-address: page start kept clear (the RST places under slot 0)
        jp im1tr                ; IM 1 while the commit runs with interrupts on (slot 1 is page CPAGE then)
        ds 0x100-0x3B,0         ; not-address: the rest of the page start kept clear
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
; Every record call (any mode, table full or not) takes the next sequence number: the draw order, so a figure drawn
; later gets a higher sprite number and stays in front.
do_oa:  xor a
        ld hl,SITE_LOCAL_OBJECT_ALIGNED+4
        jr obj
do_oh:  ld a,1
        ld hl,SITE_LOCAL_OBJECT_HALF+4
obj:    ld (v_res),hl
        ld hl,(v_seq)
        inc hl
        ld (v_seq),hl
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
        ld a,(SITE_LOCAL_VAR_CLIP)
        and 3
        rlca
        rlca
        rlca
        rlca
        or c
        ld (hl),a               ; +0 kind | clip flags << 4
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
        ld (hl),a               ; +7 source stride (data and mask)
        inc hl
        ld de,(SITE_LOCAL_VAR_DATA)
        ld (hl),e               ; +8 mask pointer (the drawers' mask pointer word)
        inc hl
        ld (hl),d
        inc hl
        ld de,(v_seq)
        ld (hl),e               ; +10 sequence number
        inc hl
        ld (hl),d
        jp out
.full:  ld hl,v_lost
        inc (hl)
        jp out

; ---- record the player (kind 2: contiguous rows); the displaced LD IX,(data); DE = its mask
do_pl:  ld hl,SITE_LOCAL_PLAYER_DRAW+4
        ld (v_res),hl
        ld hl,(v_seq)
        inc hl
        ld (v_seq),hl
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
        inc hl
        ld a,(ix+FX+F_DE)
        ld (hl),a               ; +8 mask pointer (DE)
        inc hl
        ld a,(ix+FX+F_DE+1)
        ld (hl),a
        inc hl
        ld de,(v_seq)
        ld (hl),e
        inc hl
        ld (hl),d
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
        jr nz,.neg
        ld a,(v_win)            ; the full copy: a pace window from here to the commit's end (lesson window)
        or a
        jp nz,out               ; already open
        ld a,(v_spd)
        ld (v_wspd),a
        call line
        ld (v_wl0),hl
        ld a,1
        ld (v_win),a
        ld a,3
        ld (v_spd),a            ; the stub leaves the CPU at 28 MHz: the game's own copy runs fast in the window
        jp out
.neg:   xor a
        ld (v_nspr),a
        call hide_sprites
        jp out

; ---- the commit: every recorded figure out as sprites in draw order (the player and object tables merged by
; sequence number: later draws get higher sprite numbers, in front), the rest hidden. Page CPAGE (tables, pattern
; cache) at slot 1 while it runs.
do_cm:  ld hl,e_cm+3
        ld (v_res),hl
        nextreg HW_NR_MMU0+1,CPAGE
        ld a,(ix+FX+F_IFF)      ; the caller's IFF (P/V): interrupts on while the commit runs, through the slot 1
        and 4                   ; not-address: the P/V flag; trampoline (im1tr) that maps the ROM for the IM 1 handler
        ld (v_ie),a
        jr z,.di
        ei
.di:        xor a
        ld (v_nspr),a
        ld a,(v_npl)
        ld (v_pi),a
        ld a,(v_nobj)
        ld (v_oi),a
        ld hl,v_pl
        ld (v_pp),hl
        ld hl,v_obj
        ld (v_op),hl
.m:     ld a,(v_pi)
        or a
        jr z,.obj               ; no player entry left: the next object
        ld a,(v_oi)
        or a
        jr z,.ply
        ld hl,(v_pp)            ; both: the lower sequence number first
        ld de,E_SEQ
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,(v_op)
        ld bc,E_SEQ
        add hl,bc
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        or a
        sbc hl,de               ; object - player
.neg_o: jp m,.obj               ; the object was drawn first
.ply:   ld hl,(v_pp)
        push hl
        ld de,ESIZE
        add hl,de
        ld (v_pp),hl
        ld hl,v_pi
        dec (hl)
        pop hl
        call fig
        jr .m
.obj:   ld a,(v_oi)
        or a
        jr z,.done
        ld hl,(v_op)
        push hl
        ld de,ESIZE
        add hl,de
        ld (v_op),hl
        ld hl,v_oi
        dec (hl)
        pop hl
        call fig
        jr .m
.done:  call hide_sprites
        ld a,(v_win)
        or a
        call nz,wait
        di
        nextreg HW_NR_MMU0+1,255
        jp out

; the window's end: wait until the original's time from the show routine to the end of its copy has passed since the
; window opened (WLINES video lines at 3.5 MHz, shorter at a faster incoming clock), then the game's speed back
wait:   xor a
        ld (v_win),a
        ld a,(v_wspd)
        ld (v_spd),a            ; the stub's exit sets the game's own speed again
        ld b,a
.neg:   ld hl,WLINES
        inc b
        jr .s1
.sh:    srl h
        rr l
.s1:    djnz .sh
        ld (v_wt),hl
        ld hl,0
        ld (v_wn),hl
.w:     call line_i
        ld de,(v_wl0)
        or a
        sbc hl,de
        jr nc,.p
        ld de,NLINES
        add hl,de
.p:     ld de,(v_wt)
        or a
        sbc hl,de
        ret nc                  ; the time has passed (or more: the work took longer, no wait)
        ld hl,(v_wn)
        dec hl
        ld (v_wn),hl
        ld a,h
        or l
        ret z                   ; 65536 polls: no line counter (an emulator without NR 0x1E), give up
        jr .w

; HL = the video line with interrupts off for the reading only, then on again when the commit runs with them on
line_i: di
        call line
        ld a,(v_ie)
        or a
        ret z
        ei
        ret

; HL = the video line (NR 0x1E / 0x1F, read until the MSB holds still). AF, BC lost
line:   ld bc,HW_PORT_NEXT_REG_SELECT
.r:     ld a,0x1E
        out (c),a
        inc b
        in h,(c)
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
        dec b
        xor h
        and 1
        jr nz,.r
        ld a,h
        and 1
        ld h,a
        ret

; HL = one entry: its fields, its place on the screen, then its tiles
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
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (v_msk),de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (v_tag),de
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
        ret nc                  ; wider than 8 bytes: not shown
        ld (v_cw),a
        ld a,(v_rows)
        or a
        ret z
        cp 65
        jr c,tiles
        ld hl,v_lost
        inc (hl)
        ret

; the figure's planes (lesson mask-not-ink): per pixel byte its owned pixels (PLO), owned ink (PLI) and, with the
; outline option on, the outline (PLL): the pixels next to an owned one (4 neighbours) that are not owned, drawn in the
; cell's paper so the figure stands clear of the scenery. Plane row p, byte q hold figure row p-2, canvas byte q-2 (two
; zero rows and bytes round it). Then the tiles: the canvas grows by a byte and a row each side with the outline on.
tiles:  call build
        call outl
        ld hl,PLO+2*PW+2        ; the canvas origin: the figure (outline off)
        ld a,(v_outl)
        or a
        jr z,.o0
        ld hl,PLO+PW+1          ; one byte and one row out (outline on)
        ld a,(v_c0)
        dec a
        ld (v_c0),a
        ld a,(v_y0)
        dec a
        ld (v_y0),a
        ld a,(v_cw)
        add a,2
        ld (v_cw),a
        ld a,(v_rows)
        add a,2
        ld (v_rows),a
.o0:    ld (v_pb),hl
        xor a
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

; the owned and ink planes, rows 0 to rows+3, bytes 0 to cw+3 (the figure's shown bytes kmin to kmax-1 through pos,
; the rest zero)
build:  ld a,(v_c0)             ; kmin = max(0, -c0), kmax = min(cw, 32 - c0), kmax >= kmin
        neg
        bit 7,a
        jr z,.km
        xor a
.km:    ld hl,v_cw
        cp (hl)
        jr c,.km1
        ld a,(hl)
.km1:   ld (v_kmin),a
        ld a,(v_c0)
        ld b,a
        ld a,32                 ; not-address: shown columns
        sub b
        cp (hl)
        jr c,.kx
        ld a,(hl)
.kx:    ld hl,v_kmin
        cp (hl)
        jr nc,.ko
        ld a,(hl)
.ko:    ld (v_kmax),a
        ld hl,PLO
        ld (v_bb),hl
        ld hl,(v_src)
        ld (v_trd),hl
        ld hl,(v_msk)
        ld (v_trm),hl
        ld hl,(v_dst)
        ld (v_trb),hl
        ld a,(v_y0)
        sub 2
        ld (v_ly),a
        xor a
        ld (v_r),a
.row:   ld hl,(v_bb)
        ld (v_bo),hl
        ld a,(v_r)
        sub 2
        jp c,.zrow              ; the two rows above
        ld hl,v_rows
        cp (hl)
        jp nc,.zrow             ; the two rows below
        ld a,(v_ly)
        cp LINES
        jp nc,.zr1              ; a figure row off the play area (also negative lines)
        ld a,(v_kmin)
        add a,2
        call zfill
        ld a,(v_kmin)
        ld (v_k2),a
        ld hl,v_kmax
        cp (hl)
        jp z,.ke                ; no shown byte
        ld c,a
        ld b,0
        ld hl,(v_trm)
        add hl,bc
        ex de,hl
        ld hl,(v_trb)
        add hl,bc
        push hl
        ld hl,(v_trd)
        add hl,bc
        pop bc                  ; HL = data, DE = mask, BC = buffer
        ld a,(v_kind)
        and 3
        cp 1
        jr z,.k                 ; half-cell: through pos
        push ix                 ; aligned and player: data and mask bytes as they are, in registers (alternate set: the
        ld ix,(v_bo)            ; count, the ink plane pointer; the game's own kept on the stack)
        exx
        push bc
        push de
        push hl
        ld hl,(v_bo)
        ld a,h
        add a,high (PLI-PLO)
        ld h,a
        ld a,(v_kmax)
        ld b,a
        ld a,(v_kmin)
        neg
        add a,b
        ld b,a
.f:     exx
        ld a,(de)
        cpl
        or (hl)                 ; inside: mask 0 or data 1
        exx
        ld c,a
        exx
.fb:    ld a,(bc)
        xor (hl)
        cpl                     ; the buffer still holds the figure's bit
        exx
        and c                   ; owned
        ld (ix+0),a
        ld c,a
        exx
        ld a,(hl)
        inc hl
        inc de
        inc bc
        exx
        and c                   ; owned ink
        ld (hl),a
        inc hl
        inc ix
        djnz .f
        pop hl
        pop de
        pop bc
        exx
        ld (v_bo),ix
        pop ix
        jr .ke
.k:     push hl
        push de
        push bc
        ld a,(v_k2)
        call pos                ; B owned, C ink
        ld hl,(v_bo)
        ld (hl),b
        ld a,h
        add a,high (PLI-PLO)
        ld h,a
        ld (hl),c
        sub high (PLI-PLO)
        ld h,a
        inc hl
        ld (v_bo),hl
        pop bc
        pop de
        pop hl
        inc hl
        inc de
        inc bc
        ld a,(v_kmax)
        push hl
        ld hl,v_k2
        inc (hl)
        cp (hl)
        pop hl
        jr nz,.k
.ke:    ld a,(v_cw)
        ld hl,v_kmax
        sub (hl)
        add a,2
        call zfill
        jr .adv
.zr1:   call zrw
.adv:   ld hl,(v_trd)           ; the figure's row pointers one row on
        ld a,(v_str)
        ld e,a
        ld d,0
        add hl,de
        ld (v_trd),hl
        ld hl,(v_trm)
        add hl,de
        ld (v_trm),hl
        ld hl,(v_trb)
        ld de,LINEB
        add hl,de
        ld (v_trb),hl
        jr .nx
.zrow:  call zrw
.nx:    ld hl,(v_bb)
        ld de,PW
        add hl,de
        ld (v_bb),hl
        ld hl,v_ly
        inc (hl)
        ld hl,v_r
        inc (hl)
        ld a,(v_rows)
        add a,4
        cp (hl)
        jp nz,.row
        ret

; a zero plane row (cw+4 bytes) at v_bo
zrw:    ld a,(v_cw)
        add a,4
; A zero bytes at v_bo in the owned and ink planes, v_bo on
zfill:  or a
        ret z
        ld hl,(v_bo)
        ld b,a
.z:     ld (hl),0
        ld a,h
        add a,high (PLI-PLO)
        ld h,a
        ld (hl),0
        sub high (PLI-PLO)
        ld h,a
        inc hl
        djnz .z
        ld (v_bo),hl
        ret

; the outline (option on), rows 1 to rows+2, bytes 1 to cw+2, into PLL: the owned pixels and their 4 neighbours
outl:   ld a,(v_outl)
        or a
        ret z
        push ix
        ld ix,PLO+PW+1
        ld a,(v_rows)
        add a,2
.r:     ld (v_cnt2),a
        push ix
        push ix
        pop hl
        ld a,h
        add a,high (PLL-PLO)
        ld h,a
        ld a,(v_cw)
        add a,2
        ld e,a
.q:     ld c,(ix+0)             ; o
        ld a,(ix-1)             ; the byte on the left: its last pixel
        rrca
        and 0x80                ; not-address: a pixel mask
        ld b,a
        ld a,(ix+1)             ; the byte on the right: its first pixel
        rlca
        and 1
        or b
        ld b,a
        ld a,c
        add a,a
        or b
        ld b,a
        ld a,c
        srl a
        or b
        or (ix-PW)              ; the row above
        or (ix+PW)              ; the row below
        or c
        ld (hl),a
        inc hl
        inc ix
        dec e
        jr nz,.q
        pop ix
        ld de,PW
        add ix,de
        ld a,(v_cnt2)
        dec a
        jr nz,.r
        pop ix
        ret

; one tile (canvas bytes v_tx, v_tx+1; rows v_ty to v_ty+15) from the planes, written straight into the pattern cache
; entry of sprite v_nspr: per pixel byte its owned pixels (with the outline), its ink and its colour pair. Unchanged
; entry: the pattern already in the sprite RAM is kept (no upload).
tile:   ld a,(v_nspr)
        cp MAXSPR
        jr c,.room
        ld hl,v_lost
        inc (hl)
        ret
.room:  ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl               ; 32 n
        ld d,h
        ld e,l
        add hl,hl
        add hl,de               ; 96 n
        ld de,CACHE
        add hl,de
        ld (v_cp),hl
        xor a
        ld (v_any),a
        ld (v_chg),a
        ld a,(v_tx)             ; the two columns: in the canvas and on the shown columns?
        call colok
        ld (v_k0ok),a
        ld a,(v_tx)
        inc a
        call colok
        ld (v_k1ok),a
        ld a,(v_ty)             ; the plane byte of the tile's top left: v_pb + ty x PW + tx
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld d,h
        ld e,l
        add hl,hl
        add hl,de               ; 12 ty
        ld de,(v_pb)
        add hl,de
        ld a,(v_tx)
        ld e,a
        ld d,0
        add hl,de
        ld (v_tp),hl
        ld a,(v_ty)
        ld (v_r),a
        ld hl,v_y0
        add a,(hl)
        ld (v_ly),a
        ld a,16
.row:   ld (v_cnt),a
        ld a,(v_r)
        ld hl,v_rows
        cp (hl)
        jr nc,.zr               ; past the canvas's last row
        ld a,(v_ly)
        cp LINES
        jr nc,.zr               ; off the play area (also negative lines)
        and 7
        jr z,.ipr               ; a new colour cell row
        ld a,(v_cnt)
        cp 16
        jr nz,.ipk
.ipr:   call pairs
.ipk:   ld a,(v_k0ok)
        or a
        jr z,.z0
        ld a,(v_ip0)
        ld hl,(v_tp)
        call pix
        jr .b1
.z0:    call zero
.b1:    ld a,(v_k1ok)
        or a
        jr z,.z1
        ld a,(v_ip1)
        ld hl,(v_tp)
        inc hl
        call pix
        jr .nx
.zr:    call zero
.z1:    call zero
.nx:    ld hl,(v_tp)
        ld de,PW
        add hl,de
        ld (v_tp),hl
        ld hl,v_ly
        inc (hl)
        ld hl,v_r
        inc (hl)
        ld a,(v_cnt)
        dec a
        jr nz,.row
        ld a,(v_any)
        or a
        ret z                   ; no pixel: no sprite (the entry now reads empty, so its next use uploads)
        ld a,(v_chg)
        or a
        call nz,upload
        jp spr

; A = canvas byte k -> A = 1 when it is in the figure (k < v_cw) and on a shown column (0 <= c0 + k < 32), else 0
colok:  ld c,a
        ld hl,v_cw
        cp (hl)
        jr nc,.no
        ld a,(v_c0)
        add a,c
        cp 32
        jr nc,.no               ; also negative columns
        ld a,1
        ret
.no:    xor a
        ret

; the colour pairs of the tile's two columns on line v_ly (v_ip0, v_ip1): attributes + (line / 8) x 32 + column
pairs:  ld a,(v_ly)
        and 0xF8
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,(v_c0)
        ld c,a
        ld a,(v_tx)
        add a,c                 ; the column (31 at most when used: colok)
        and 31
        or l
        ld l,a
        ld a,h
        add a,high HW_ATTR
        ld h,a
        ld d,high v_ipt
        ld e,(hl)
        ld a,(de)
        ld (v_ip0),a
        ld a,l
        inc a
        and 31
        ld c,a
        ld a,l
        and 0xE0
        or c
        ld l,a
        ld e,(hl)
        ld a,(de)
        ld (v_ip1),a
        ret

; three zero bytes for this pixel byte
zero:   ld bc,0
        ld e,b
        jr st3

; A = canvas byte k, HL = its data byte (row pointer), DE = its mask byte, BC = its buffer byte -> B its owned pixels,
; C its owned ink
pos:    ld (v_k),a
        ld a,(v_kind)
        and 3
        cp 1
        jr z,.half
        ld a,(de)
        ld e,a
        ld d,(hl)
        jr .bb
.half:  push bc                 ; half-cell: byte k = low nibble of byte k-1, high nibble of byte k
        ld a,(v_k)
        ld c,a
        ld a,(v_w)
        cp c
        jr nz,.h1
        ld a,(v_kind)
        bit 5,a                 ; clip bit 1: no last nibble, so byte W is not drawn
        jr z,.h1
        pop bc
        jr .z
.h1:    push de
        ld b,0
        call hb
        ld d,a
        pop hl
        ld b,0x0F
        call hb
        ld e,a
        pop bc
.bb:    ld a,(bc)               ; the buffer byte
        xor d
        cpl
        ld b,a                  ; the pixels where the buffer holds the figure's bit
.ins:   ld a,d
        cpl
        and e
        cpl                     ; inside: mask 0 or data 1
        and b
        ld b,a                  ; owned
        and d
        ld c,a                  ; owned ink
        ret
.z:     ld bc,0
        ret

; A = the colour pair, HL = the pixel byte in the owned plane -> its owned pixels (with the outline), ink and pair into
; the cache (st3), or zeros
pix:    ld (v_ipc),a
        ld b,(hl)               ; owned
        ld a,h
        add a,high (PLI-PLO)
        ld h,a
        ld c,(hl)               ; ink
        ld a,(v_outl)
        or a
        jr z,.no
        ld a,h
        add a,high (PLL-PLI)
        ld h,a
.neg:   ld b,(hl)               ; owned with the outline (paper: not ink)
.no:    ld a,b
        or a
        jr z,zero
        ld a,(v_ipc)
.ipn:   ld e,a                  ; the pair: ink << 4 | paper (4-bit pixels, black 8)
        ld a,1
        ld (v_any),a
st3:    ld hl,(v_cp)            ; B, C, E into the cache entry (v_chg set when one differs)
        ld a,(hl)
        cp b
        jr nz,.d1
        inc hl
        ld a,(hl)
        cp c
        jr nz,.d2
        inc hl
        ld a,(hl)
        cp e
        jr nz,.d3
        inc hl
        ld (v_cp),hl
        ret
.d1:    ld (hl),b
        inc hl
.d2:    ld (hl),c
        inc hl
.d3:    ld (hl),e
        inc hl
        ld (v_cp),hl
        ld a,1
        ld (v_chg),a
        ret

; HL = &row[k], C = k, B = the fill nibble (data 0, mask 0x0F) -> A = (low nibble of row[k-1]) << 4 | high nibble of
; row[k]; k = W: the low half is the fill; k = 0: the high half is the fill, or with clip bit 0 row[-1]'s low nibble.
; D, C kept
hb:     ld a,(v_w)
        cp c
        ld a,b
        jr z,.lo
        ld a,(hl)
        rrca
        rrca
        rrca
        rrca
        and 0x0F
.lo:    ld e,a
        ld a,c
        or a
        jr nz,.pv
        ld a,(v_kind)
        bit 4,a
        ld a,b
        jr z,.hi
.pv:    dec hl
        ld a,(hl)
.hi:    rlca
        rlca
        rlca
        rlca
        and 0xF0
        or e
        ret

; the cache entry just written (v_cp - 96) out as pattern v_nspr: each 2-pixel byte is
; (E_ink & (paper ^ ink) ^ paper) & E_owned, E the nibble masks of the pixel byte (tables ETAB), the pair's two
; colours from PTAB / XTAB
upload: ld a,(v_nspr)
        ld e,a
        srl a
        bit 0,e
        jr z,.h
        or 0x80
.h:     ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,(v_cp)
        ld de,-96
        add hl,de
        ld a,32
.p:     ld (v_cnt2),a
        ld d,(hl)               ; owned
        inc hl
        ld e,(hl)               ; owned ink
        inc hl
        ld a,(hl)               ; colour pair
        inc hl
        push hl
        ld l,a
        ld h,high PTAB
        ld c,(hl)               ; paper x 0x11
        inc h
        ld b,(hl)               ; (ink ^ paper) x 0x11
        ld h,high ETAB
        DUP 4
        ld l,e
        ld a,(hl)
        and b
        xor c
        ld l,d
        and (hl)
        out (PATPORT),a
        inc h
        EDUP
        pop hl
        ld a,(v_cnt2)
        dec a
        jr nz,.p
        ret

; the tile's sprite v_nspr: position, visible, 4-bit, pattern n (= sprite n); its figure's sequence number kept
spr:    ld a,(v_nspr)
        ld e,a
        ld l,a
        ld h,0
        add hl,hl
        ld bc,v_sfig
        add hl,bc
        ld bc,(v_tag)
        ld (hl),c
        inc hl
        ld (hl),b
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
hide_sprites: ld a,(v_shown)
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
        ld e,a
        ld d,0
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl               ; 16 A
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
v_msk:  dw 0
v_tag:  dw 0
v_seq:  dw 0
v_rd:   dw 0
v_rm:   dw 0
v_rb:   dw 0
v_cp:   dw 0
v_pp:   dw 0
v_op:   dw 0
v_pi:   db 0
v_oi:   db 0
v_rows: db 0
v_w:    db 0
v_cw:   db 0
v_str:  db 0
v_c0:   db 0
v_y0:   db 0
v_ly:   db 0
v_tx:   db 0
v_ty:   db 0
v_r:    db 0
v_k:    db 0
v_col:  db 0
v_any:  db 0
v_chg:  db 0
v_cnt:  db 0
v_cnt2: db 0
v_win:  db 0
v_wspd: db 0
v_ie:   db 0
v_wl0:  dw 0
v_wt:   dw 0
v_wn:   dw 0
v_trd:  dw 0
v_trm:  dw 0
v_trb:  dw 0
v_k0ok: db 0
v_k1ok: db 0
v_ip0:  db 0
v_ip1:  db 0
v_ipc:  db 0
v_outl: db 1                    ; the outline option (NXC toggle "Outline off" sets 0)
v_pb:   dw 0
v_tp:   dw 0
v_bb:   dw 0
v_bo:   dw 0
v_k2:   db 0
v_kmin: db 0
v_kmax: db 0
v_pl:   ds 2*ESIZE,0
        ASSERT $ <= 0x1100
        ASSERT PW*68 <= 0x400 && PLL+PW*68 <= 0x2000      ; not-address: the planes inside the hook page
        ORG 0x1100              ; not-address: the colour pair of each attribute byte (page aligned)
v_ipt:
t_x = 0
        DUP 256
t_i = (t_x & 7) | ((t_x >> 3) & 8)
t_p = ((t_x >> 3) & 7) | ((t_x >> 3) & 8)
        db ((t_i + 8 * (1 - ((t_i + 15) >> 4))) << 4) | (t_p + 8 * (1 - ((t_p + 15) >> 4)))
t_x = t_x + 1
        EDUP
v_sfig: ds 2*128,0              ; not-address: each shown sprite's figure sequence number
v_obj:  ds NFIG*ESIZE,0
vars_end:
        ASSERT vars_end <= PLO

; ---------------------------------------------------------------- page CPAGE (slot 1 while the commit runs)
        ORG 0x2000              ; not-address: the second hook page at slot 1
page2:
ETAB:                           ; 4 x 256: the nibble masks of pixel pair q of a byte
t_q = 0
        DUP 4
t_x = 0
        DUP 256
        db ((((t_x >> (7 - 2 * t_q)) & 1) * 0xF0) | (((t_x >> (6 - 2 * t_q)) & 1) * 0x0F))
t_x = t_x + 1
        EDUP
t_q = t_q + 1
        EDUP
PTAB:                           ; the colour pair's paper twice
t_x = 0
        DUP 256
        db (t_x & 15) * 0x11
t_x = t_x + 1
        EDUP
XTAB:                           ; the colour pair's ink XOR paper twice
t_x = 0
        DUP 256
        db (((t_x >> 4) ^ (t_x & 15)) & 15) * 0x11
t_x = t_x + 1
        EDUP
; the IM 1 trampoline (slot 1): the ROM at slot 0 for the game's own handler, then the hook page again
im1tr:  nextreg HW_NR_MMU0,255
        call 0x0038             ; not-address: the IM 1 handler in the ROM
        nextreg HW_NR_MMU0,HPAGE
        ret
page2_end:
CACHE   EQU page2_end           ; MAXSPR entries of 96 bytes: the pattern cache (zero at start)
        ASSERT CACHE + MAXSPR * 96 <= 0x4000    ; not-address: the end of slot 1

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
        SAVEBIN "marsport_page.bin",page,vars_end-page
        SAVEBIN "marsport_page2.bin",page2,page2_end-page2
        SAVEBIN "marsport_setup.bin",setup,setup_end-setup
