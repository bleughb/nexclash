; Amaurote (Mastertronic 1987, 128K): figures and sparks as hardware sprites over the game's own clean view.
; Engine nexclash/amaurote.py, facts games/amaurote.md, places docs/sites/amaurote.json (SITE_* names).
;
; The game plots each figure into a buffer of the view, plots the scenery that stands in front over it, copies rectangles of the
; buffer to the screen and then puts the kept background back. The build leaves out only the plotter's stores (the table of LD
; (HL),A / NOP it switches its columns with says NOP): the background is still kept and put back, so the buffer and the screen hold
; the bare scenery. The hooks:
;   plot_in   a figure's rows begin: SP points into the picture, so no stack; its loop runs at 28 MHz
;   front_in  the lines of a piece of scenery begin: the same
;   plot_out  its rows are done: figure noted; front_out: a piece of scenery drawn over the figures noted so far
;   copy      a pass copies its rectangles now: pictures made, sprites set; the time won is waited out here
;   full1/2   the whole view is copied: pictures made before the HALT, sprites set behind it
;   dissolve, clear, fill, erase: which figures the buffer holds
;   s_draw, s_end: a spark's byte, a spark's end
;
; Every place but plot_in is a CALL com: the hook page comes into slot 1, and the return address says which place it is. Slot 0
; holds pictures while the page works. Interrupts stay on: the game's handler gets the ROM in both slots and the game's own speed
; first (isr_in: its music pages banks, which takes our pages out), and our pages come back at its end (isr_out). Those two stand
; where the start-up code ran, so the first hook puts them there (`install`); until then interrupts are off in the hooks.
; R: every place leaves R as the original's instructions do (RDELTA). Time: v_bal, units of 32 T at 3.5 MHz.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 24                  ; not-address: Next page of this code
PG_FRAME EQU 25                 ; not-address: what the view's frame of hexagons and its edges hide
PG_PIC  EQU 26                  ; not-address: 26, 27: patterns
FCOLS   EQU 40                  ; bytes a line in PG_FRAME, 4 of them left of the view; 32 lines above it
PORT_PATTERN EQU 0x005B         ; not-address: the pattern port, B = 0
NFIG    EQU 15                  ; the game's own number of things
NFRONT  EQU 96
PAL_SPARK EQU 5
SPR_SPARK EQU 64
ROWB    EQU 6                   ; bytes a line of the work masks: 4 and a clear one on both sides
FIGLEN  EQU 20                  ; attribute bytes of a figure
FULL_WAIT EQU 215               ; rounds of 13 T: the full copy's first delay less the hook
DEBT    EQU 4430                ; two frames, in units of 32 T: more is not made good

        ORG SITE_LOCAL_FREE_CODE
com:    push af
com_di: di                      ; a NOP once `install` has run
        ld a,PG_HOOK
        ld (v_s1),a
        nextreg 0x51,a
        jp entry
out:    ld a,0xFF
        ld (v_s1),a
        nextreg 0x51,a
        pop af
        ei
        ret
; no stack here: SP reads the picture. A, F and DE are loaded anew behind both places; BC behind the plotter's, but not here
front_in: ld d,b                ; lines, never 0
        ld e,c
        jr fast_in
plot_in: ld d,0
fast_in: ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (v_spd),a
        ld a,3
        ld (v_fast),a
        nextreg 0x07,a
        ld a,d
        or a
        jr z,.plot
        ld b,d
        ld c,e
        dec hl
        dec hl
        dec hl
        dec hl
        jp SITE_LOCAL_FRONT_ENTRY + 4
.plot:  ld bc,0xBC00            ; not-address: B = the game's table page, C = 0, as the site's own instruction
        jp SITE_LOCAL_PLOT_ENTRY + 3
plot_out: ld sp,(SITE_LOCAL_SP_KEPT)
        call com
ret_plot: ret
front_out: ld sp,(SITE_LOCAL_SP_KEPT)
        call com
ret_front: ret
v_spd:  db 0                    ; the caller's speed
v_fast: db 0xFF                 ; the speed the hooks run at now; 0xFF: the game's own
v_s0:   db 0xFF                 ; the pages in slots 0 and 1; 0xFF: the ROM
v_s1:   db 0xFF
com_end:
        ASSERT com_end <= SITE_LOCAL_FREE_CODE + 98

        ORG 0x2000              ; not-address: the MMU slot 1 window
page:
; page-aligned work and tables first
FB:     ds 256,0                ; what hides it, the same places
KB:     ds 256,0                ; the dots of the figure's box that nothing hides
EXPAND: ds 1024,0               ; 4 x 256: which nibbles of a pair of dots stay (the engine fills it)
REV:    ds 256,0                ; a byte's dots the other way round (the engine fills it)
PIDX:   ds 88,0                 ; place in the game's two tables of pictures -> picture (the engine fills it)
PALS:   ds 16,0                 ; the game's number of a thing -> its palette (the engine fills it; 0: the player's)
COSTS:                          ; units of 32 T at 3.5 MHz
c_fig:  db 0                    ; a figure with nothing in front, a row of tiles
c_hid:  db 0                    ; half a figure with something in front, on top
c_blk:  db 0                    ; a piece in front that touches it
c_pass: db 0                    ; the rest of a pass
c_spk:  db 0                    ; a spark drawn
c_un:   db 0                    ; a line of a figure plotted, what is won in eighths: as drawn
c_mir:  db 0                    ; ... turned round
c_front: db 0                   ; a piece in front noted
c_line: db 0                    ; a line of a piece drawn, what is won in eighths
        ds 7,0
figs:   ds NFIG * 8,0           ; picture, palette, column, line, lines, mirrored, IY
fronts: ds NFRONT * 8,0         ; figures before it, column, line, lines, address of its lowest line shown, its columns stored (bits 7-4), -
atts:   ds NFIG * FIGLEN,0
v_n:    db 0                    ; figures in the buffer
v_nf:   db 0
v_dirty: db 0                   ; 1: the buffer's figures are not those of the sprites
v_ready: db 0                   ; 1: pictures made, sprites not set yet
v_on:   db 0                    ; figures the sprites show
v_new:  db 0
v_part: db 0                    ; 1: the pictures are for a pass's rectangles, not for the whole view
v_miss: db 0                    ; 1: a figure was cut for lack of a rectangle: the next look at the buffer makes the pictures anew
v_half: db 0                    ; 0 / 64: the patterns not on show
v_spks: db 0                    ; 1: sparks may be on show
v_lost: db 0                    ; figures or pieces the lists had no room for
v_r:    db 0
v_dr:   db 0
v_sp:   dw 0
v_bal:  dw 0
v_max:  db 0                    ; most pieces in front so far
v_k:    db 0
v_pic:  db 0
v_pal:  db 0
v_x:    db 0
v_y:    db 0
v_h:    db 0
v_mir:  db 0
v_any:  db 0
v_tile: db 0
CV:     ds 32,0                 ; which columns of a figure's lines a rectangle covers, bits 7-4
        ds 192,0                ; the hooks' own stack, with room for the game's handler on top of the deepest of them
stack:

        MACRO COST adr          ; v_bal -= the cost at adr. A, DE, HL lost
        ld a,(adr)
        ld e,a
        ld d,0
        ld hl,(v_bal)
        and a
        sbc hl,de
        ld (v_bal),hl
        ENDM

        MACRO STORED n          ; C: a bit more, 1 if the game's loop stores column n of a piece (LD (HL),A, else NOP)
        ld a,(SITE_LOCAL_FRONT_ENTRY + 11 + 6 * n)
        rra
        rl c
        ENDM

isr_block:
        DISP SITE_START_TAIL
isr_in: ld a,(v_fast)
        inc a
        jr z,.own
        ld a,(v_spd)
        nextreg 0x07,a
.own:   nextreg 0x50,0xFF       ; always: the interrupt can fall between a page's note in v_s0, v_s1 and its NEXTREG
        nextreg 0x51,0xFF
        jp SITE_LOCAL_ISR_REPAIR
isr_out: call SITE_LOCAL_ISR_LAST
        ld a,(v_fast)
        cp 4
        jr nc,.own
        nextreg 0x07,a
.own:   ld a,(v_s0)
        nextreg 0x50,a
        ld a,(v_s1)
.neg_slot: nextreg 0x51,a
        ld a,r                  ; R as the handler leaves it (from a place outside the hooks)
        ld l,a
        sub 20
        xor l
        and 0x7F
        xor l
        ld r,a
        ret
isr_end:
        ENT
neg_slot EQU isr_block + isr_out.neg_slot - isr_in
ISRLEN  EQU isr_end - isr_in
        ASSERT ISRLEN <= 101
v_inst: db 0
install: ld a,1
        ld (v_inst),a
        ld hl,isr_block
        ld de,SITE_START_TAIL
        ld bc,ISRLEN
        ldir
        ld hl,isr_in
        ld (SITE_LOCAL_ISR_FIRST + 1),hl
        ld hl,isr_out
        ld (SITE_LOCAL_ISR_END + 1),hl
        xor a
        ld (com_di),a
        ei
        jp entered

        MACRO SLOT0             ; page A into slot 0
        ld (v_s0),a
        nextreg 0x50,a
        ENDM

entry:  ld a,r                  ; 10 fetches behind the place
        ld (v_sp),sp
        ld sp,stack
        push bc
        push de
        push hl
        ld (v_r),a
        ld a,(v_fast)
        cp 3
        jr z,.fast              ; the plotter's loop ran at 28 MHz: v_spd is latched
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (v_spd),a
        ld a,3
        ld (v_fast),a
        nextreg 0x07,a
.fast:  ld a,(v_inst)
        and a
        jp z,install
entered: ld hl,(v_sp)
        inc hl
        inc hl
        ld a,(hl)
        cp low (SITE_LOCAL_SPARK_DRAW + 3)
        jp z,s_draw
        cp low ret_front
        jp z,h_front
        cp low ret_plot
        jp z,h_plot
        cp low (SITE_LOCAL_ERASE_FIGURE + 3)
        jp z,h_erase
        cp low (SITE_LOCAL_PASS_COPY + 3)
        jp z,h_copy
        cp low (SITE_LOCAL_SPARK_LOW + 3)
        jp z,s_end
        cp low (SITE_LOCAL_SPARK_SIDE + 3)
        jp z,s_end
        cp low (SITE_LOCAL_FULL_BEGIN + 3)
        jp z,h_full1
        cp low (SITE_LOCAL_FULL_COPY + 3)
        jp z,h_full2
        cp low (SITE_LOCAL_VIEW_DISSOLVE + 3)
        jp z,h_dissolve
        cp low (SITE_LOCAL_VIEW_CLEAR + 3)
        jp z,h_clear

; ---------------------------------------------------------------- the view is filled with a pattern: ADD A,A / LD HL,nn
h_fill: call none
        ld hl,(v_sp)
        inc hl
        ld a,(hl)
        add a,a
        push af
        pop de
        ld (hl),d
        dec hl
        ld (hl),e
        ld hl,SITE_LOCAL_FILL_TABLE
        ld (stack - 6),hl
        ld a,-17
        jp leave
h_clear: call none
        ld hl,SITE_LOCAL_VIEW_BASE
        ld (stack - 6),hl
        ld a,-17
        jp leave
none:   xor a
        ld (v_n),a
        ld (v_nf),a
        inc a
        ld (v_dirty),a
        ret

; A = what R is short of. The registers, the speed and R back; interrupts on
leave:  ld c,a
        call slow
        ld a,(v_r)
        ld b,a
        add a,c
        xor b
        and 0x7F
        xor b
        pop hl
        pop de
        pop bc
        ld sp,(v_sp)
        ld r,a
        jp out

; the game's own speed again. A lost
slow:   ld a,(v_spd)
        ld (v_fast),a           ; an interrupt between the two goes back at this speed
        nextreg 0x07,a
        ld a,0xFF
        ld (v_fast),a
        ret

; ---------------------------------------------------------------- a figure's rows are done
h_plot:
        ld a,(v_n)
        ld hl,(v_sp)            ; AF, back to plot_out, back to the caller, the thing's record
        ld de,4
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ld hl,SITE_LOCAL_PLOT_CALL + 3
        and a
        sbc hl,de
        pop hl
        ld c,0                  ; the player's palette row
        jr z,.play
        xor a                   ; the title: a picture of its own
        ld (v_nf),a
        jr .kind
.play:  cp NFIG
        jr c,.room
        ld a,1
        ld (v_lost),a
        jp .end
.room:  push af
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,(de)
        cp 16
        jr nc,.pl               ; 0xFF: the player
        ld c,a
.pl:    pop af
.kind:  ld l,a
        inc a
        ld (v_n),a
        ld a,1
        ld (v_dirty),a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,figs
        add hl,de
        push hl
        ld a,ixl                ; picture
        sub low SITE_LOCAL_PICTURES
        ld e,a
        ld d,0
        ld hl,PIDX
        add hl,de
        ld a,(hl)
        ld b,0
        ld hl,PALS
        add hl,bc
        ld c,(hl)
        pop hl
        ld (hl),a
        inc hl
        ld (hl),c
        inc hl
        ld a,(SITE_LOCAL_PLOT_COLUMN)
        sub 4
        ld (hl),a
        inc hl
        ld a,(SITE_LOCAL_PLOT_SKIP)
        ld b,a
        ld a,(SITE_LOCAL_PLOT_LINE)
        add a,b
        inc a
        sub (ix+2)
        ld (hl),a               ; its top line in the view
        inc hl
        ld a,(ix+2)
        ld (hl),a
        inc hl
        ld a,(SITE_LOCAL_PLOT_WAY)
        cp low SITE_LOCAL_PLOT_TURNED
        ld a,0
        ld de,(c_un)            ; E: as drawn, D: turned round
        jr nz,.way
        inc a
        ld e,d
.way:   ld (hl),a
        inc hl
        push hl
        ld a,(SITE_LOCAL_PLOT_BELOW)     ; the lines the loop ran: all less those cut off
        ld d,a
        ld a,(ix+2)
        sub b
        sub d
        ld d,a
        mul d,e
        srl d
        rr e
        srl d
        rr e
        srl d
        rr e
        ld hl,(v_bal)
        add hl,de
        ld (v_bal),hl
        pop hl
        push iy                 ; IY has gone on by 4 a line: back to its start
        ex (sp),hl
        ld e,a
        ld d,0
        ex de,hl
        add hl,hl
        add hl,hl
        ex de,hl
        and a
        sbc hl,de
        ex de,hl
        pop hl
        ld (hl),e
        inc hl
        ld (hl),d
.end:   ld a,-38
        jp leave

; ---------------------------------------------------------------- scenery drawn over the figures: IX its entry
h_front: ld a,(SITE_LOCAL_FRONT_BELOW)
        ld c,a
        ld a,(SITE_LOCAL_FRONT_ABOVE)
        add a,c
        neg
        add a,(ix+2)            ; rows of eight lines drawn
        ld e,a
        ld a,(c_line)
        ld d,a
        mul d,e
        ld hl,(v_bal)
        add hl,de
        ld a,(c_front)
        ld e,a
        ld d,0
        sbc hl,de
        ld (v_bal),hl
        bit 7,h
        jr nz,.bal
        ld a,h
        cp 0x40                 ; not-address: much won while a view is built: waited out here
        call nc,settle
.bal:   ld a,(v_n)
        and a
        jr z,.end
        ld c,a
        ld a,(v_nf)
        cp NFRONT
        jr c,.room
        ld a,1
        ld (v_lost),a
        jr .end
.room:  ld l,a
        inc a
        ld (v_nf),a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,fronts
        add hl,de
        ld (hl),c
        inc hl
        ld a,(SITE_LOCAL_FRONT_COLUMN)
        sub 4
        ld (hl),a
        inc hl
        ld a,(SITE_LOCAL_FRONT_BELOW)   ; rows of cells: B = cut off below the view, C = cut off above it
        ld b,a
        ld a,(SITE_LOCAL_FRONT_ABOVE)
        ld c,a
        ld a,(ix+2)
        sub b
        sub c
        ld c,a                  ; shown
        ld a,(SITE_LOCAL_FRONT_ROW)
        sub c
        add a,a
        add a,a
        add a,a
        inc a
        ld (hl),a               ; its top line shown
        inc hl
        ld a,c
        add a,a
        add a,a
        add a,a
        ld (hl),a
        inc hl
        ld d,b
        ld e,64
        mul d,e
        push hl
        ld l,(ix+0)
        ld h,(ix+1)
        add hl,de
        ex de,hl
        pop hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld c,0                  ; the columns the game stores: it leaves out those the figure of the moment does not touch
        STORED 0
        STORED 1
        STORED 2
        STORED 3
        ld a,c
        swapnib
        ld (hl),a
.end:   ld a,-42
        jp leave

; ---------------------------------------------------------------- a figure is taken out of the buffer: EXX / LD B,A / EXX
h_erase: ld hl,(v_sp)
        inc hl
        ld a,(hl)
        exx
        ld b,a
        exx
        ld a,(v_n)
        and a
        jr z,.end
        ld b,a
        ld c,a
        ld hl,figs + 6
        push iy
        pop de
.l:     ld a,(hl)
        cp e
        jr nz,.no
        inc hl
        ld a,(hl)
        dec hl
        cp d
        jr z,.yes
.no:    ld a,8
        add hl,a
        djnz .l
        jr .end
.yes:   ld a,1
        ld (v_dirty),a
        ld a,c                  ; the last one: the list is shorter (the game takes them out from the last to the first)
        dec b
        jr nz,.mid
        dec a
        ld (v_n),a
        jr nz,.end
        ld (v_nf),a
        jr .end
.mid:   ld de,-6                ; not-address: one in the middle: no picture any more
        add hl,de
        ld (hl),0xFF
.end:
.neg_r:  ld a,-15
        jp leave

; ---------------------------------------------------------------- copies
h_copy: ld a,(v_dirty)
        and a
        jr z,.made
        ld (v_part),a           ; 1: this pass copies only the things' rectangles
        call make
        xor a
        ld (v_part),a
.made:
        call flip
        COST c_pass
        call settle
        ; the site's CALL: back to it by way of the routine
        ld hl,(v_sp)
        ld e,(hl)
        inc hl
        ld d,(hl)               ; AF
        ld (hl),high SITE_LOCAL_FRAME_DRAW
        dec hl
        ld (hl),low SITE_LOCAL_FRAME_DRAW
        dec hl
        ld (hl),d
        dec hl
        ld (hl),e
        ld (v_sp),hl
        ld a,-17
        jp leave
h_full1: ld a,(v_dirty)
        and a
        call nz,make
        call settle
        ld hl,HW_SCREEN + 0x42  ; the view's first byte
        ld (stack - 4),hl
        ld a,-17
        jp leave
h_full2: call flip
        call s_none
        xor a                   ; B = 0 as the site leaves it
        ld (stack - 1),a
        call slow
        ld b,FULL_WAIT          ; the rest of the site's own delay
.w:     djnz .w
        ld a,-18                ; 257 - 19, mod 128
        jp leave
h_dissolve:
        ld a,(v_dirty)
        and a
        call nz,make
        call flip
        call s_none
        ld hl,SITE_LOCAL_VIEW_BASE
        ld (stack - 4),hl
        ld a,-17
        jp leave

; the time won waited out, at the game's own clock and with interrupts on
settle: ld hl,(v_bal)
        bit 7,h
        jr nz,.debt
        ld b,h
        ld c,l
        srl b                   ; 32 / 26 = 1 + 1/4 less a little
        rr c
        srl b
        rr c
        add hl,bc
        ld a,h
        or l
        ret z
        ld b,h
        ld c,l
        ld hl,0
        ld (v_bal),hl
        call slow
.w:     dec bc
        ld a,b
        or c
        jr nz,.w
        ret
.debt:  ld de,DEBT
        add hl,de
        ret c
        ld hl,-DEBT
        ld (v_bal),hl
        ret

; ---------------------------------------------------------------- the sprites set
flip:   ld a,(v_ready)
        and a
        ret z
        xor a
        ld (v_ready),a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(v_new)
        ld e,a
        and a
        jr z,.rest
        ld d,a
        ld hl,atts
        ld c,0x57               ; not-address: port of the attributes
.l:     ld b,FIGLEN
        otir
        dec d
        jr nz,.l
.rest:  ld a,(v_on)
        sub e
        jr c,hide_sprites.done
        jr z,hide_sprites.done
        add a,a                 ; four sprites a figure
        add a,a
        ld b,a
        ld a,e
        add a,a
        add a,a
hide_sprites:                   ; those the last pass showed and this one does not
        nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz hide_sprites
.done:  ld a,e
        ld (v_on),a
        ld a,(v_half)
.neg_half: xor 64
        ld (v_half),a
        ret

; ---------------------------------------------------------------- the pictures of the figures in the buffer
make:   push ix
        push iy
        exx
        push bc
        push de
        push hl
        exx
        ex af,af'
        push af
        ex af,af'
        ld a,(v_nf)
        ld hl,v_max
        cp (hl)
        jr c,.m
        ld (hl),a
.m:     ld iy,figs
        ld ix,atts
        xor a
        ld (v_k),a
        ld (v_miss),a
.next:  ld a,(v_k)
        ld hl,v_n
        cp (hl)
        jr nc,.all
        call one
        ld de,8
        add iy,de
        ld de,FIGLEN
        add ix,de
        ld hl,v_k
        inc (hl)
        jr .next
.all:   ld (v_new),a
        ld a,(v_miss)
        ld (v_dirty),a
        inc a
        ld (v_ready),a
        ld a,0xFF
        SLOT0
        ex af,af'
        pop af
        ex af,af'
        exx
        pop hl
        pop de
        pop bc
        exx
        pop iy
        pop ix
        ret

; one figure: IY its entry, IX its attributes
one:    ld (ix+3),0
        ld (ix+8),0
        ld (ix+13),0
        ld (ix+18),0
        ld a,(iy+0)
        cp 0xFF
        jr nz,.is
.gone:  xor a                   ; taken out again: four sprites with nothing on show, written whole
        ld (ix+3),0x40
        ld (ix+8),0x40
        ld (ix+13),0x40
        ld (ix+18),0x40
        ret
.is:    ld (v_pic),a
        push iy                 ; the entry's first six bytes: palette, column, line, lines, mirrored
        pop hl
        inc hl
        ld de,v_pal
        ld bc,5
        ldir
.neg_hidden: call hidden
        ld a,(v_part)
        and a
.neg_part: call nz,copied
        call attrs
        ld a,(v_any)
        and a
        jr z,.plain
        call shape
        COST c_hid
        COST c_hid
.plain: call port               ; the first pattern
        ld hl,v_pic
        ld a,(hl)
        rrca                    ; 512 bytes a picture
        rrca
        rrca
        rrca
        and 0x0F
        add a,PG_PIC
        SLOT0
        ld a,(hl)
        and 0x0F
        add a,a
        ld h,a
        ld l,0
        ld a,(v_h)
        cp 17
        ld b,2
        jr c,.two
        ld b,4
.two:   ld a,b
        push af
.cost:  push hl
        push bc
        COST c_fig
        pop bc
        pop hl
        dec b
        djnz .cost
        pop af
        ld b,a
        ld a,(v_any)
        and a
        jp nz,masked
        srl b
.up:    push bc
        ld bc,PORT_PATTERN
        otir
        pop bc
        djnz .up
        ret

port:   ld a,(v_k)
        add a,a
        add a,a
        ld hl,v_half
        add a,(hl)
        rrca                    ; pattern 0-127: N5-N0, then the half (N6)
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a               ; (four at a time: even)
        ret

; the sprites' places, 5 bytes each: x, y, palette + mirror + x's top bit, on + N5-N0, 0x80 + N6
attrs:  ld a,(v_k)
        add a,a
        add a,a
        ld hl,v_half
        add a,(hl)
        ld c,a                  ; pattern
        ld a,(v_mir)
        ld b,a
        ld a,(v_h)
        cp 17
        ld a,4
        jr nc,.n
        ld a,2
.n:     ld (v_tile),a
        push ix
        ld e,0                  ; tile
.l:     ld a,(v_x)              ; 48 + 8 x column + 16 for the right one
        add a,6
        ld l,a
        ld h,0
        ld a,e
        xor b                   ; turned round: the columns change places
        and 1
        add a,a
        add a,l
        ld l,a                  ; column + 6 (+ 2)
        add hl,hl
        add hl,hl
        add hl,hl
        ld (ix+0),l
        ld a,(v_pal)
        add a,a
        add a,a
        add a,a
        add a,a
        or h
        bit 0,b
        jr z,.nm
        or 8
.nm:    ld (ix+2),a
        ld a,e
        and 2
        add a,a
        add a,a
        add a,a
        ld d,a
        ld a,(v_y)
.neg_line: add a,48
        add a,d
        ld (ix+1),a
        ld a,c
        srl a
        ld d,0x80
        jr nc,.even
        ld d,0xC0
.even:  or 0xC0
        ld (ix+3),a
        ld (ix+4),d
        inc c
        ld a,5
        add a,ixl
        ld ixl,a
        jr nc,.nc
        inc ixh
.nc:    inc e
        ld a,(v_tile)
        cp e
        jr nz,.l
        ld a,4                  ; a low figure: the lower two are off
        sub e
        jr z,.done
        ld (ix+3),0x40
        ld (ix+8),0x40
.done:  pop ix
        ret

; a pass copies only its things' rectangles, and the screen shows the dots of a figure only in the cells one of them covers: the others are
; hidden (FB, v_any). Mostly a figure's own rectangle holds it whole. One of a thing that has just appeared is made from where the last
; thing in its record stood: too small, empty or elsewhere; then all the rectangles count. IY the figure's entry
copied: push ix
        ld e,(iy+6)
        ld d,(iy+7)
        ld hl,(SITE_LOCAL_THING_FIND + 0x10)
        ld b,15
.f:     ld c,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld ixh,a
        ld ixl,c
        ld a,(ix+4)
        cp e
        jr nz,.n
        ld a,(ix+5)
        cp d
        jr z,.found
.n:     djnz .f
        pop ix                  ; no thing's figure: shown
        ret
.found: call rect
        jr c,.cells
        ld a,(v_x)              ; its columns in the view
        ld l,a
        cp 28
        jr c,.left
        xor a
.left:  add a,4
        sub e
        jr c,.cells
        ld a,l
        add a,3
        cp 28
        jr c,.right
        ld a,27
.right: add a,4
        sub e
        cp c
        jr nc,.cells
        ld a,(v_y)              ; its lines there
        ld l,a
        bit 7,a
        jr z,.top
        xor a
.top:   rrca
        rrca
        rrca
        and 0x1F
        cp h
        jr c,.cells
        ld a,(v_h)
        dec a
        add a,l
        bit 7,a
        jr z,.low
        ld a,127
.low:   rrca
        rrca
        rrca
        and 0x1F
        sub h
        cp b
        jr nc,.cells
        pop ix
        ret
.cells: ld a,1
        ld (v_miss),a
        ld (v_any),a
        ld hl,CV
        ld de,CV + 1
        ld bc,31
        ld (hl),0
        ldir
        ld hl,(SITE_LOCAL_THING_FIND + 0x10)
        ld b,15
.t:     push bc
        ld a,(hl)
        ld ixl,a
        inc hl
        ld a,(hl)
        ld ixh,a
        inc hl
        push hl
        call rect
        jr c,.next
        ld a,(v_x)
        add a,4
        sub e                   ; the figure's columns from its left one
        ld e,a
        call meet
        ld d,a
        ld a,c
        cp 5
        jr nz,.four
        ld a,e                  ; a rectangle of five columns: two of four
        dec a
        call meet
        or d
        ld d,a
.four:  ld a,d
        and a
        jr z,.next
        ld e,h
        ld c,b
        ld hl,CV
        ld a,(v_h)
        ld b,a
        ld a,(v_y)
.line:  push af
        rrca                    ; lines outside the view come out as cells below it
        rrca
        rrca
        and 0x1F
        sub e
        cp c
        jr nc,.out
        ld a,(hl)
        or d
        ld (hl),a
.out:   pop af
        inc a
        inc hl
        djnz .line
.next:  pop hl
        pop bc
        djnz .t
        ld hl,FB + ROWB + 1
        ld de,CV
        ld a,(v_h)
        ld b,a
.r:     ld a,(de)
        inc de
        ld c,4
.c:     add a,a
        jr c,.on
        ld (hl),0xFF
.on:    inc l
        dec c
        jr nz,.c
        inc l
        inc l
        djnz .r
        pop ix
        ret

; which of the figure's four columns a rectangle of four covers, its left one A columns left of the figure's -> A, bits 7-4
meet:   add a,3
        cp 7
        jr nc,.none
        push hl
        ld hl,MEET
        add hl,a
        ld a,(hl)
        pop hl
        ret
.none:  xor a
        ret

; the rectangle a pass copies for a thing, by the game's own sums (0xA8D7, 0x98CA, 0x99B0, 0x99EF). IX its record -> C: columns, E: the left
; one + 4, H: first line / 8, B: lines / 8; carry: none
rect:   ld a,(ix+0x0B)
        and a
        jr nz,.on
        or (ix+0x12)
        scf
        ret z
        ld c,4                  ; it is gone: where it stood
        ld e,(ix+0x11)
        ld h,(ix+0x13)
        ld l,0
        jr .size
.on:    ld c,4
        ld e,(ix+0x0C)
        ld h,(ix+0x0D)          ; H: its line / 8
        ld l,0                  ; L: lines / 8 more for the way it came
        ld a,(ix+0x12)
        and a
        jr z,.size
        ld a,e
        cp (ix+0x11)
        jr z,.row
        inc c                   ; it moved sideways too: a column more, from the further left
        jr c,.row
        ld e,(ix+0x11)
.row:   ld a,h
        sub (ix+0x13)
        jr z,.size
        jp m,.up
        ld h,(ix+0x13)
        jr .way
.up:    neg
.way:   add a,a
        add a,a
        add a,a
        ld l,a
.size:  ld a,(ix+0x1A)
        add a,l
        srl a
        add a,4
        and 0x1F
        or 1
        srl a
        srl a
        ld b,a
        ld a,e
        cp 0x80
        jr nc,.left
        cp 4
        jr nc,.right
.left:  ld e,4
.right: add a,4                 ; far to the left comes out at the right edge
        cp 0x20
        jr c,.low
        ld e,0x1C
.low:   ld a,h
        add a,b
        sub 16
        jr c,.top
        neg
        add a,b
        ld b,a
.top:   bit 7,h
        jr z,.count
        ld h,0
.count: ld a,b
        dec a
        add a,a                 ; no line or less: carry
        ret

; FB = what hides the figure: the frame and the view's edges, then every piece drawn over it; v_any: anything
hidden: ld hl,FB
        ld de,FB + 1
        ld bc,34 * ROWB - 1
        ld (hl),0
        ldir
        xor a
        ld (v_any),a
        ld a,(v_x)              ; inside the frame: columns 1-26, lines 16-111
        dec a
        cp 23
        jr nc,.edge
        ld a,(v_h)
        ld c,a
        ld a,(v_y)
        sub 16
        jp m,.edge
        add a,c
        cp 97
        jr c,.pieces
.edge:  ld a,PG_FRAME
        SLOT0
        ld a,(v_y)
        add a,32
        ld d,a
        ld e,FCOLS
        mul d,e
        ld a,(v_x)
        add a,4
        add de,a
        ex de,hl
        ld de,FB + ROWB + 1
        ld a,(v_h)
        ld b,a
        ld c,0
.r:     push bc
        ld b,4
.c:     ld a,(hl)
        ld (de),a
        or c
        ld c,a
        inc hl
        inc e
        djnz .c
        ld a,c
        pop bc
        or c
        ld c,a
        inc e
        inc e
        ld a,FCOLS - 4
        add hl,a
        djnz .r
        ld a,c
        ld (v_any),a
        COST c_blk
.pieces: ld a,(v_nf)
        and a
        ret z
        ld b,a
        ld hl,fronts
.p:     push bc
        push hl
        call piece
        pop hl
        ld de,8
        add hl,de
        pop bc
        djnz .p
        ret

; HL: a piece of scenery: figures before it, column, line, lines, address
piece:  ld a,(v_k)
        cp (hl)
.neg_piece: ret nc               ; drawn before this figure
        inc hl
        ld a,(v_x)
        neg
        add a,(hl)              ; its column from the figure's, -3 to 3 where they meet
        cp 4
        jr c,.ok
        cp -3
        ret c
.ok:    ld (.dx + 1),a
        inc hl
        ld a,(v_y)              ; both lines + 64: no sign (-31 to 128)
        add a,64
        ld c,a                  ; C: the figure's first line
        ld a,(v_h)
        add a,c
        ld b,a                  ; B: behind its last
        ld a,(hl)
        add a,64
        ld d,a                  ; D: the piece's first line
        inc hl
        add a,(hl)              ; behind its last
        ld e,a
        cp b
        jr nc,.e
        ld b,a                  ; B: behind the last common line
.e:     inc hl
        push hl
        ld a,e
        sub b                   ; lines of the piece below the last common one: its data goes from the lowest up
        ld l,a
        ld a,d
        cp c
        jr c,.top
        ld c,d                  ; C: the first common line
.top:   ld a,b
        sub c
        ld b,a                  ; common lines
        jr z,.none
        jr c,.none
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ex de,hl                ; DE: bytes to skip
        ld a,(v_y)
        add a,64
        neg
        add a,c
        add a,b                 ; the last common line in the figure, + 1 = + the clear line above
        ld c,a
        pop hl
        inc hl
        inc hl
        ld a,(hl)
        ld (.on + 1),a
        dec hl
        ld a,(hl)
        dec hl
        ld l,(hl)
        ld h,a
        add hl,de               ; its lowest common line
        push bc
        push hl
        COST c_blk
        pop hl
        pop bc
        ld a,c
        add a,a
        add a,c
        add a,a                 ; x ROWB
        inc a
.dx:    add a,0                 ; column of its first byte (may be left of the figure)
        ld e,a
        ld d,high FB
        push hl
        ld a,(.dx + 1)
        add a,3
        ld hl,MEET
        add hl,a
.on:    ld a,0
.neg_on: and (hl)
        pop hl
        ld c,a                  ; C: the columns that hide, the left one in bit 7
.row:   push bc
        push de
        ld b,4
.col:   sla c
        jr nc,.skip
        ld a,(hl)               ; ink
        inc hl
        push hl
        ld l,(hl)               ; mask
        push af
        ld a,l
        cpl
        ld l,a
        pop af
        or l
        ex de,hl
        or (hl)
        ld (hl),a
        ex de,hl
        ld hl,v_any
        or (hl)
        ld (hl),a
        pop hl
        jr .n
.skip:  inc hl
.n:     inc hl
        inc e
        djnz .col
        pop de
        pop bc
        ld a,e
        sub ROWB
        ld e,a
        djnz .row
        ret
.none:  pop hl
        ret

MEET:   db 0x10,0x30,0x70,0xF0,0xE0,0xC0,0x80    ; -3 to 3 columns from the figure's: which of a piece's four stand in its box

; KB = the dots of the figure's box that nothing hides, as the picture is drawn: the pattern itself says which are its dots. The original's
; mask clears every one of them, so a dot of the outline shows also where the dot beside it is hidden
shape:  ld a,(v_mir)
        and a
.neg_turn: call nz,turn
        ld hl,FB + ROWB + 1
        ld a,(v_h)
        ld b,a
.r:     push bc
        ld d,high KB
        ld e,l
        ld b,4
.k:     ld a,(hl)
.neg_cover: cpl
.neg_beside: ds 3,0             ; NOPs: the unit cases put a fault here
        ld (de),a
        inc l
        inc e
        djnz .k
        inc l
        inc l
        pop bc
        djnz .r
        ret

; FB the other way round
turn:   ld a,(v_h)
        ld b,a
        ld hl,FB + ROWB + 1
        ld d,high REV
.r:     ld c,2
.two:   ld e,(hl)               ; the outer pair, then the inner one
        ld a,(de)
        push af
        push hl
        ld a,c
        add a,a
        dec a                   ; 3, 1
        add a,l
        ld l,a
        ld e,(hl)
        ld a,(de)
        ex af,af'
        pop de
        pop af
        ld (hl),a
        ex de,hl
        ex af,af'
        ld (hl),a
        ld d,high REV
        inc l
        dec c
        jr nz,.two
        ld a,ROWB - 2
        add a,l
        ld l,a
        djnz .r
        ret

; the patterns of a figure with something in front: HL the picture's, B tiles; only the dots of KB
masked: ld de,KB + ROWB + 1
        push bc
        call .tile
        ld de,KB + ROWB + 3
        call .tile
        pop bc
        bit 2,b
        ret z
        ld a,(v_h)              ; the lines behind a figure of 24: the pattern is clear there
        ld de,KB + ROWB * 17 + 1
        call .tile
        ld de,KB + ROWB * 17 + 3
.tile:  ld a,e
        exx
        ld l,a
        ld h,high KB
        ld b,16
        exx
        ld bc,PORT_PATTERN
.line:  call .byte
        call .byte
        exx
        ld a,ROWB - 2
        add a,l
        ld l,a
        dec b
        exx
        jr nz,.line
        ret
.byte:  exx
        ld a,(hl)
        inc l
        exx
        inc a
        jr z,.whole
        dec a
        jr z,.empty
        ld e,a
        ld d,high EXPAND
        DUP 3
        ld a,(de)
        and (hl)
        out (c),a
        inc hl
        inc d
        EDUP
        ld a,(de)
        and (hl)
        out (c),a
        inc hl
        ret
.whole: outi
        outi
        outi
        outi
        ret
.empty: xor a
        DUP 4
        out (c),a
        inc hl
        EDUP
        ret

; ---------------------------------------------------------------- sparks: LD (HL),A / LD A,(IX+0)
s_draw: ld a,1
        ld (v_spks),a
        ld l,(ix+0)             ; the game's A behind the place
        ld a,e                  ; its dots: one of eight bytes
        sub low SITE_LOCAL_SPARK_DOTS
        cp 4
        jr c,.lo
        add a,60                ; patterns 60-63 and 124-127
.lo:    add a,60
        ld h,a
        ex de,hl
        ld hl,(v_sp)
        inc hl
        ld (hl),e
        ld bc,4                 ; the game's count of sparks to come: 50 to 1
        add hl,bc
        ld a,SPR_SPARK + 50
        sub (hl)
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld c,0x57               ; not-address: port of the attributes
        ld a,(ix+1)
        ld b,a
        and 0xF8
        add a,48
        out (c),a
        ld l,PAL_SPARK * 16
        jr nc,.x
        inc l
.x:     bit 3,b
        ld a,l
        jr nz,.lit
        add a,16
.lit:   ld l,a
        ld a,(ix+5)
        add a,48
        out (c),a
        out (c),l
        ld a,d
        srl a
        ld h,0x80
        jr nc,.ev
        ld h,0xC0
.ev:    or 0xC0
        out (c),a
        out (c),h
        COST c_spk
        ld a,-16
        jp leave
; LD (IX+8),0: the spark is over
s_end:  ld (ix+8),0
        ld hl,(v_sp)
        ld de,5
        add hl,de
        ld a,SPR_SPARK + 50
        sub (hl)
        nextreg 0x34,a
.neg_spark: nextreg 0x38,0
        ld a,-17
        jp leave
s_none: ld a,(v_spks)
        and a
        ret z
        xor a
        ld (v_spks),a
        ld a,SPR_SPARK
        ld b,50
.l:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .l
        ret
page_end:
        ASSERT page_end <= 0x4000                                   ; not-address: end of slot 1
        ; the places are told apart by the low byte of the return address (nexclash/amaurote.py checks they differ)

        ORG 0xD000              ; not-address: the origin of the stub's setup
setup:  nextreg 0x15,0x01       ; sprites on and over everything, not over the border
        nextreg 0x4B,0          ; entry 0 of each row: see-through
        nextreg 0x43,0x20       ; the sprites' first palette
        nextreg 0x40,0
        ld hl,colours
        ld bc,PALBYTES
.c:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        dec bc
        ld a,b
        or c
        jr nz,.c
        nextreg 0x43,0x00
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2          ; the sprites' window: the view
        nextreg 0x19,16
        nextreg 0x19,239
        nextreg 0x19,16
        nextreg 0x19,143
        ld de,sparks            ; eight patterns of one line
        ld a,30                 ; pattern 60
        call .four
        ld a,62                 ; not-address: pattern 124
        call .four
        ret
.four:  ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld l,4
.p:     ld b,4
.b:     ld a,(de)
        inc de
        out (0x5B),a
        djnz .b
        ld b,124
        xor a
.z:     out (0x5B),a
        djnz .z
        dec l
        jr nz,.p
        ret
PALBYTES EQU 224                ; not-address: 7 rows of 16 colours, two bytes each
colours: ds PALBYTES,0          ; the engine fills these two
sparks: ds 32,0
setup_end:

        SAVEBIN "amaurote_com.bin",com,com_end-com
        SAVEBIN "amaurote_page.bin",page,page_end-page
        SAVEBIN "amaurote_setup.bin",setup,setup_end-setup
