; Fairlight II, main part (The Edge 1986, 128K): figures on Layer 2 over the game's own clean room.
; Engine nexclash/fairlight_ii.py, facts games/fairlight_ii.md, places docs/sites/fairlight_ii.json (SITE_* names).
;
; The game redraws one figure's window at a time: it lists the things behind and in front of the figure in pages of masks and
; then puts the window to the screen, a line at a time. The clean room stands at 0xA100 and is never drawn into, so the screen
; keeps the bare room once that last loop does not run. The hooks draw the window on Layer 2 instead.
;   h_own     a window begins: whose it is
;   h_behind  a thing behind it, from far to near
;   h_front   a thing in front of it
;   h_rows    the loop over the lines: every line is put together in a buffer (things behind, the figure, the outline of the
;             things in front) and goes to Layer 2 where page 0xB9, the game's own mask of what stands in front, lets it
;   h_room    a row of cells of the clean room has been copied to the screen: the same lines of Layer 2 are emptied
;   h_int     an interrupt that falls into the fast part: the handler's bank switching takes the ROM back into slots 0 and 1
;
; Memory: the code stands in the alternate ROM (0x2300 on; the game calls the ROM below it and writes to ROM addresses, which
; must stay without effect) and once more, with its variables, in a RAM page that is in slot 1 in the fast part only. Slot 0
; holds a page of pictures or of Layer 2 there. The two lists stand in the game's own free bytes of bank 1 (LIST).
; Time and R: the loop's T states and opcode fetches are worked out from the same values the loop uses; R is set to what the
; loop leaves (it turns the monsters) and the time the fast part won is waited out at the caller's speed.
        DEVICE ZXSPECTRUMNEXT
ORGP    EQU 0x2000              ; not-address: the MMU slot 1 window
CODE    EQU 0x2300              ; not-address: behind the ROM routine the game calls
PG_HOOK EQU 24                  ; not-address: Next page of this code with its variables
PG_L2   EQU 32                  ; not-address: 32-37, the Layer 2 picture
MAXL    EQU 15                  ; things kept in each list
NREC    EQU 64                  ; records whose last place is kept
LIST    EQU SITE_LOCAL_FREE_LIST
L_OWN   EQU LIST                ; the window's record
L_NB    EQU LIST + 2            ; things behind
L_NF    EQU LIST + 3            ; things in front
L_BACK  EQU LIST + 4
L_FRONT EQU L_BACK + 2 * MAXL
LIST_LEN EQU 4 + 4 * MAXL
        ASSERT high LIST == high (LIST + LIST_LEN)
R_X     EQU 0                   ; a record: left, line from below, width, height, picture, type, state
R_Y     EQU 1
R_PIC   EQU 4
R_TYPE  EQU 12
R_STATE EQU 16
VIEW_CELLS EQU 28               ; cells the room's view is wide
KINDS   EQU 11                  ; kinds of figures, 16 palette entries each
FIRST   EQU 7                   ; the number the game gives record 0
; the hooks' own time in units of 4 T at 3.5 MHz
SLOW_ROWS EQU 170               ; h_rows' parts at the caller's speed, with h_own and an interrupt's look where it is
SLOW_LIST EQU 58                ; a thing noted
SLOW_ROOM EQU 100
FAST_BASE EQU 119
FAST_THING EQU 185              ; a thing's place worked out
FAST_ROW EQU 24                 ; a line; and for each byte of it
FAST_BYTE EQU 13
FAST_LAYER EQU 9                ; a thing's line; its dots are added at 13/16

        ORG ORGP
buf:    ds 64,0                 ; a line of the window
layers: ds 256,0                ; delay, lines, page, width, source, place in the line, dots
L_SIZE  EQU 8
rects:  ds NREC * 5,0           ; where each record's dots were left: x, first line, columns, lines, kind
dirty:  ds 24,0                 ; rows of cells with dots on Layer 2
v_sl0:  db 0xFF                 ; what slot 0 holds in the fast part
v_spd:  db 0
v_r:    db 0
v_scr:  dw 0                    ; the window's first screen address
v_c:    db 0                    ; its place in the pages of masks
v_e:    db 0                    ; dots left of the figure, in the first byte
v_d:    db 0                    ; ... right of it, in the last
v_debt: dw 0                    ; time still to be made good
v_l:    db 0                    ; the game's bytes a line
v_skip: db 0                    ; ... of them left of the view
v_tail: db 0                    ; 1: the byte behind them is in the view
v_nw:   db 0                    ; bytes drawn
v_dots: db 0                    ; v_nw x 8
v_step: db 0                    ; the pages' step from line to line
v_x0:   db 0                    ; first dot of the first byte drawn
v_y0:   db 0
v_h:    db 0
v_nl:   db 0                    ; layers
v_lay:  dw 0
v_cost: dw 0                    ; the fast part's time
v_mode: db 0                    ; 1: a thing in front
v_kind: db 0                    ; the figure's kind, also when it is hidden
v_same: db 0                    ; 1: one of its kind stands in front of it
v_box:  ds 4,0                  ; the figure's own dots now: x, line, end x, end line (0,0,0,0: none)
v_win:  ds 4,0                  ; the game's window: x, line, end x, end line
v_old:  ds 5,0
v_rp:   dw 0
v_want: ds 3,0
v_rrow: db 0
v_paper: db 0xFF                ; not-address: the room colour the outline entries have now (none yet)
        ASSERT $ <= CODE
        ds CODE - $,0

; ---------------------------------------------------------------- lists (at the caller's speed)
; R back to what the original has here: K fetches too many. A, F, L lost. 44 T, 9 fetches of its own (in K)
        MACRO FIXR k
        ld a,r
        ld l,a
        sub k
        xor l
        and 0x7F
        xor l
        ld r,a
        ENDM
h_own:  ld (L_OWN),ix
        ld hl,0
        ld (L_NB),hl
        FIXR 8
        ld hl,SITE_LOCAL_PAGE_OWN
        jp SITE_LOCAL_WINDOW_OWN + 3
h_behind:
        ld hl,L_NB
        ld a,(hl)
        cp MAXL
        jr nc,.full
        inc (hl)
        add a,a
        add a,low L_BACK
        ld l,a
        ld a,ixl
        ld (hl),a
        inc l
        ld a,ixh
        ld (hl),a
        FIXR 20
        jr .on
.full:  FIXR 8
.on:    ld a,4
        call SITE_LOCAL_MASK_WRITER
        jp SITE_LOCAL_WINDOW_BEHIND + 5
h_front:
        jr z,.no
        ld hl,L_NF
        ld a,(hl)
        cp MAXL
        jr nc,.full
        inc (hl)
        add a,a
        add a,low L_FRONT
        ld l,a
        ld a,ixl
        ld (hl),a
        inc l
        ld a,ixh
        ld (hl),a
        FIXR 20
        xor a
        jp SITE_LOCAL_MASK_WRITER
.full:  FIXR 9
        xor a
        jp SITE_LOCAL_MASK_WRITER
.no:    FIXR 4
        jp SITE_LOCAL_WINDOW_FRONT + 3

; the caller's speed -> A. B, C lost
        MACRO SPEEDOF
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ENDM

; ---------------------------------------------------------------- the 128K's paging
; The game pages with OUT (0xFD),A at A = 0x1n: port 0x1nFD. A 128K takes that as 0x7FFD; a Next (and a +3) takes address lines
; 15-12 = 0001 as port 0x1FFD, so the bank never changes there and the first interrupt runs off into a bank that is not the
; music's. Every such write goes to 0x7FFD itself instead, in both builds.
        MACRO PGOUT             ; A -> 0x7FFD; A and the flags kept. 5 fetches (the original's OUT: 1)
        push bc
        ld bc,0x7FFD            ; not-address: the 128K's paging port
        out (c),a
        pop bc
        ENDM
; R back with A, F and HL kept: k = the hook's fetches in all (13 of this macro, this macro's own included) less the original's
        MACRO FIXR_KEEP k
        push af
        push hl
        FIXR k
        pop hl
        pop af
        ENDM
; ---------------------------------------------------------------- an interrupt
h_int:  push af
        push hl
        ld hl,5
        add hl,sp
        ld a,(hl)               ; high byte of the interrupted address
        sub high f_lo
        cp high f_hi - high f_lo
        jr c,.fast
        FIXR 16
        pop hl
        ld a,0x13
        PGOUT
        jp SITE_LOCAL_INTERRUPT_REST + 2
.fast:  nextreg 0x51,PG_HOOK
        ld a,(v_spd)
        nextreg 0x07,a
        pop hl
        call .run
.neg_int: nextreg 0x51,PG_HOOK
        ld a,(v_sl0)
        nextreg 0x50,a
        nextreg 0x07,3
        pop af
        ret
.run:   push af
        ld a,0x13
        PGOUT
        jp SITE_LOCAL_INTERRUPT_REST + 2
; The other writes. Each: the original's load or store, the write, R, and on behind the site. The counts: JP there, the load,
; 5 for PGOUT, 13 for FIXR_KEEP, JP back, less the original's fetches.
h_pg_isr:                       ; the handler's second write: the game's own bank again
        ld a,(SITE_LOCAL_PAGING_KEPT)
        PGOUT
        FIXR_KEEP 19            ; 1 + 1 + 5 + 13 + 1 - 2
        jp SITE_LOCAL_PAGING_ISR + 5
h_pg_music:
        ld a,0x13
        PGOUT
        FIXR_KEEP 19
        jp SITE_LOCAL_PAGING_MUSIC + 4
h_pg_play:
        ld (SITE_LOCAL_PAGING_KEPT),a
        PGOUT
        FIXR_KEEP 19
        jp SITE_LOCAL_PAGING_PLAY + 5
h_pg_bank:
        ld (SITE_LOCAL_PAGING_KEPT),a
        PGOUT
        FIXR_KEEP 19
        jp SITE_LOCAL_PAGING_BANK + 5
h_pg_load:
        PGOUT
        ld ix,0x4000            ; not-address: the screen, as the original
        FIXR_KEEP 19            ; JP, 5 for PGOUT, 2 for LD IX, 13, JP, less 3
        jp SITE_LOCAL_PAGING_LOAD + 6

; ---------------------------------------------------------------- the window's lines
h_rows: pop hl
        ld a,r                  ; 4 fetches behind the place
        push af
        push bc
        SPEEDOF
        pop bc
        jp f_rows
; back from the fast part: A the speed, HL rounds of 32 T, D what is left in 4 T, E = R
o_rows: nextreg 0x07,a
        nextreg 0x50,0xFF
        nextreg 0x51,0xFF
        ld a,e
        ld r,a
        ld a,h
        or l
        jr z,.done
.w:     dec hl
        ld a,h
        or l
        inc de
        jr nz,.w
.done:  ret

; ---------------------------------------------------------------- a row of cells of the clean room is on the screen
h_room: push af
        ld a,r                  ; 4 fetches behind the place
        push hl
        push de
        push bc
        ld h,a
        SPEEDOF
        ld l,a
        jp f_room
o_room: nextreg 0x07,a
        nextreg 0x50,0xFF
        nextreg 0x51,0xFF
        ld a,e
        ld r,a
        pop bc
        pop de
        pop hl
        pop af
        pop bc
        dec b
        jp nz,SITE_LOCAL_ROOM_ROW
        jp SITE_LOCAL_ROOM_ROWEND + 5

        ALIGN 256
f_lo:
; ================================================================ the fast part: slot 1 holds the RAM page
f_room: nextreg 0x51,PG_HOOK
        ld a,l
        ld (v_spd),a
        nextreg 0x07,3
        ld a,h
        ld (v_r),a
        call shades
        ld a,(SITE_LOCAL_ROOM_WIDE)
        cp VIEW_CELLS           ; the room's view copied from the clean room's buffer: its colour is the room's
        jr nz,.kept
        ld a,(SITE_LOCAL_VAR_COPY)
        rrca
        call c,rim
.kept:  ld a,d                  ; DE: the next row of cells on the screen
        sub high HW_SCREEN
        cp 0x19                 ; not-address: a third more than the screen has: behind its last row
        jr nc,.none
        and 0x18
        ld l,a
        ld a,e
        rlca
        rlca
        rlca
        and 7
        or l
        dec a
        jp m,.none
.neg_wipe:
        ld c,a
        ld b,0
        ld hl,dirty
        add hl,bc
        ld a,(hl)
        or a
        jr z,.none
        ld (hl),b
        ld a,c                  ; line = row x 8
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,e
        and 0x1F
        add a,a
        add a,a
        add a,a
        ld e,a                  ; first dot
        ld a,(SITE_LOCAL_ROOM_WIDE)
        ld b,a                  ; cells
        ld a,c
        rlca
        rlca
        rlca
        and 7
        add a,PG_L2
        ld (v_sl0),a
        nextreg 0x50,a
        ld a,c
        and 0x1F
        ld h,a
        ld d,8
        xor a
.line:  ld l,e
        ld c,b
.cell:  DUP 8
        ld (hl),a
        inc l
        EDUP
        dec c
        jr nz,.cell
        inc h
        dec d
        jr nz,.line
        ld hl,rects + 3         ; no record has dots any more
        ld de,5
        ld b,NREC
.rec:   ld (hl),a
        add hl,de
        djnz .rec
        ld a,(SITE_LOCAL_ROOM_WIDE)
        ld e,a
        ld d,27                 ; 8 lines of 8 dots of 11 T, in units of 4 T at 3.5 MHz
        mul d,e
        ld hl,90
        add hl,de
        jr .debt
.none:  ld hl,30
.debt:  ld de,SLOW_ROOM
        add hl,de
        ld de,(v_debt)
        add hl,de
        ld (v_debt),hl
        ld a,0xFF
        ld (v_sl0),a
        ld hl,9                 ; the game's B on the stack, below the hook's four words
        add hl,sp
        ld d,4 + 7 - 3          ; 4 fetches on the way in, 7 on the way out, 3 in the original
        ld a,(hl)
        dec a
        jr nz,.more
        inc d                   ; the last row: a jump more
.more:  ld a,(v_r)
        ld e,a
        sub d
        xor e
        and 0x7F
        xor e
        ld e,a
        ld a,(v_spd)
        jp o_room

; figures are gone while the room's ink is its paper: Layer 2 off. A, F, BC lost
shades:         ld a,(HW_ATTR + 12 * 32 + 16)
        ld b,a
        rrca
        rrca
        rrca
        xor b
        and 7
        ld a,0
.neg_ink: jr z,.o
        ld a,2
.o:     ld bc,HW_PORT_LAYER2
        out (c),a
        ret

; the line round the figures has the room's own paper: from the number the game fills the room's colour cells with, on a change
; only (at a room's copy; the buffer holds masks at other times), for the kinds whose byte in follow is 1 (a paint file clears it). A, F, BC lost
rim:    push hl
        ld a,(SITE_LOCAL_VAR_COLOUR)
        rrca
        rrca
        rrca
        and 15                  ; not-address: paper and bright
        ld hl,v_paper
        cp (hl)
.neg_rim: jr z,.same
        ld (hl),a
        push de
        ld hl,paper
        add hl,a
        ld d,(hl)
        nextreg 0x43,0x10
        ld hl,follow
        ld e,16 + 3             ; not-address: the first kind's outline entry
        ld b,KINDS
.k:     ld a,(hl)
        inc hl
        or a
        jr z,.next
        ld a,e
        nextreg 0x40,a
        ld a,d
        nextreg 0x41,a
.next:  ld a,e
        add a,16
        ld e,a
        djnz .k
        pop de
.same:  pop hl
        ret

f_rows: nextreg 0x51,PG_HOOK
        ld (v_spd),a
        nextreg 0x07,3
        pop af
        ld (v_r),a
        ld (v_scr),hl
        ld a,c
        ld (v_c),a
        exx
        ld (v_e),de             ; E, D
        exx
        call shades
        ; ---- the window in Layer 2's terms, and the loop's time
        ld hl,(SITE_LOCAL_VAR_WIDE)
        ld a,l
        ld (v_l),a
        ld e,a
        xor a
        ld (v_skip),a
        ld (v_nl),a
        ld a,(SITE_LOCAL_SMC_LEFT)
        or a
        jr nz,.whole
        ld a,(SITE_LOCAL_VAR_SKIP)
        dec a
        cp e
        jr c,.sk
        ld a,e
.sk:    ld (v_skip),a
.whole: ld bc,0                 ; what the right end costs: BC time, D fetches, A the pages' step
        ld a,(SITE_LOCAL_SMC_RIGHT)
        or a
        jr nz,.tail
        ld a,(SITE_LOCAL_VAR_OVER)
        ld (v_step),a
        dec a
        ld d,a
        ld e,37
        push de
        mul d,e
        ld hl,29
        add hl,de
        pop de
        ld a,d
        add a,a
        ld d,a
        add a,a
        add a,d
        add a,3
        ld (v_rrow),a
        xor a
        ld (v_tail),a
        jr .end
.tail:  ld a,1
        ld (v_step),a
        ld (v_tail),a
        ld hl,162
        ld a,30
        ld (v_rrow),a
        ld a,(SITE_LOCAL_SMC_BEHIND)
        or a
        jr nz,.end
        ld hl,162 + 58
        ld a,30 + 13
        ld (v_rrow),a
.end:   ld de,171
        add hl,de               ; HL: a line's time
        ld a,(v_rrow)
        add a,23
        ld (v_rrow),a
        ld a,(SITE_LOCAL_SMC_SHIFT)
        neg
        add a,7
        ld c,a                  ; dots the picture is shifted
        ld b,0
        ld a,44
        add a,c
        ld b,a                  ; B: a byte's fetches
        ld a,c
        add a,a
        add a,a
        ld e,a
        ld d,1                  ; DE: a byte's time, 256 + 4 x shift
        ld a,(SITE_LOCAL_SMC_BEHIND)
        or a
        jr nz,.nob
        add de,58
        ld a,b
        add a,13
        ld b,a
.nob:   ld a,(v_l)
        ld c,a
.sum:   add hl,de
        ld a,(v_rrow)
        add a,b
        ld (v_rrow),a
        dec c
        jr nz,.sum
        ld a,(SITE_LOCAL_SMC_LEFT)
        or a
        jr nz,.nol
        ld a,(v_skip)
        ld b,a
        ld a,(v_l)
        sub b
        ld c,a                  ; bytes in the view, B: bytes left of it
        ld d,a
        ld e,53
        mul d,e
        add hl,de
        ld a,(v_rrow)
        add a,c
        add a,c
        add a,c
        add a,c
        add a,c
.ls:    sub 7
        add hl,-14
        djnz .ls
        ld (v_rrow),a
.nol:   ld a,(SITE_LOCAL_VAR_LINES)
        ld (v_h),a
        ld d,a
        ld e,l
        ld l,d
        mul d,e                 ; low half
        push de
        ld d,l
        ld e,h
        mul d,e                 ; high half
        pop hl
        ld a,h
        add a,e
        ld h,a
        ld a,d
        adc a,0
        ld (v_want),hl
        ld (v_want + 2),a
        ld a,(v_rrow)
        ld e,a
        ld a,(v_h)
        ld d,a
        mul d,e
        ld a,e
        dec a
        ld (v_rrow),a           ; 2 + H x a line's - 3
        ld a,(SITE_LOCAL_VAR_TOP)
        neg
        add a,191
        ld (v_y0),a
        ld c,a                  ; first line
        ld a,(v_h)
        dec a
        add a,c
        ld b,a                  ; last line
        srl a
        srl a
        srl a
        ld d,a
        ld a,c
        srl a
        srl a
        srl a
        ld e,a
        ld a,d
        sub e
        ld d,a                  ; rows of cells begun on the way
        ld a,b
        rlca
        rlca
        and 3
        ld e,a
        ld a,c
        rlca
        rlca
        and 3
        sub e
        add a,d
        ld e,a                  ; ... inside a third of the screen
        ld a,(v_rrow)
        add a,e
        add a,e
        add a,e
        add a,d
        add a,d
        add a,d
        add a,d
        add a,d
        ld (v_rrow),a
        push de
        ld d,21
        mul d,e
        ex de,hl
        pop de
        ld e,29
        mul d,e
        add hl,de
        add hl,2 + 2            ; 17 - 15, and half a unit
        ld de,(v_want)
        add hl,de
        ld a,(v_want + 2)
        adc a,0
        srl a
        rr h
        rr l
        srl a
        rr h
        rr l
        ld (v_want),hl          ; units of 4 T
        ; ---- bytes drawn
        ld a,(v_skip)
        ld c,a
        ld a,(v_l)
        ld b,a
        ld a,(v_step)
        add a,b
        ld (v_step),a
        ld a,(v_tail)
        add a,b
        sub c
        ld (v_nw),a
        add a,a
        add a,a
        add a,a
        ld (v_dots),a
        ld a,(v_scr)
        and 0x1F
        add a,a
        add a,a
        add a,a
        ld (v_x0),a
        ld hl,FAST_BASE
        ld (v_cost),hl
        ld hl,layers
        ld (v_lay),hl
        ld hl,0
        ld (v_box),hl
        ld (v_box + 2),hl
        xor a
        ld (v_mode),a
        ld (v_kind),a
        ld (v_same),a
        ; ---- things behind, the figure, things in front
        ld hl,L_NB
        ld a,(hl)
        ld hl,L_BACK
        call things
        ld ix,(L_OWN)
        call entry
        jr z,.gone
        add hl,E_KIND
        ld a,(hl)
        ld (v_kind),a
.neg_hidden: bit 5,(ix + R_STATE)
        jr nz,.gone
        call thing
        call place
.gone:  ld a,1
        ld (v_mode),a
        ld a,(L_NF)
        ld hl,L_FRONT
        call things
        ; ---- the lines
        ld a,(v_y0)
        ld c,a
        ld a,(v_h)
        ld b,a
        push bc
        ld a,(v_kind)
        ld ixl,a
        call rows
        pop bc
        ; ---- rows of cells that have dots now
        ld a,c
        add a,b
        dec a
        srl a
        srl a
        srl a
        ld b,a
        ld a,c
        srl a
        srl a
        srl a
        ld c,a
        ld a,b
        sub c
        inc a
        ld b,a
        ld a,c
        ld hl,dirty
        add hl,a
.dirty: ld (hl),1
        inc hl
        djnz .dirty
        call rests
        ; ---- what the loop leaves in the game's variables
        ld a,(SITE_LOCAL_VAR_SKIP)
        ld b,a
        ld a,(SITE_LOCAL_SMC_LEFT)
        or a
        ld a,b
        jr nz,.count
        ld a,(v_l)
        ld c,a
        ld a,b
        sub c
        jr c,.one
        jr nz,.count
.one:   ld a,1
.count: ld (SITE_LOCAL_VAR_LEFT),a
        xor a
        ld (SITE_LOCAL_VAR_LINES),a
        ; ---- time and R
        ld a,(L_NB)
        ld e,a
        ld a,(L_NF)
        add a,e
        ld e,a
        ld d,SLOW_LIST
        mul d,e
        ld hl,(v_cost)
        add hl,de
        ld de,SLOW_ROWS
        add hl,de
        ld de,(v_debt)
        add hl,de               ; spent
        ex de,hl
        ld hl,(v_want)
        or a
        sbc hl,de
        jr nc,.rest
        ex de,hl                ; more than there is: the next windows make it good
        or a
        sbc hl,hl
        sbc hl,de
        ld (v_debt),hl
        ld hl,0
        jr .out
.rest:  ld a,l                  ; whole rounds; the few T over stand to the good
        and 7
        neg
        ld e,a
        ld d,0
        jr z,.zero
        dec d
.zero:  ld (v_debt),de
        ex de,hl
        ld b,3
        bsrl de,b
        ex de,hl
.out:   ld a,0xFF
        ld (v_sl0),a
        ld a,l                  ; HL: rounds of 32 T and 5 fetches
        add a,a
        add a,a
        add a,l
        ld e,a
        ld a,(v_rrow)
        sub e
        ld e,a
        ld a,(v_r)              ; 4 fetches on the way in, 4 on the way out
        ld d,a
        add a,e
        sub 8
        xor d
        and 0x7F
        xor d
        ld e,a
        ld a,(v_spd)
        jp o_rows

; ---------------------------------------------------------------- things into layers
things: or a
        ret z
        ld b,a
.t:     push bc
        ld a,(hl)
        ld ixl,a
        inc l
        ld a,(hl)
        ld ixh,a
        inc l
        push hl
        call thing
        pop hl
        pop bc
        djnz .t
        ret

; the record's picture -> HL: its entry, zero set: none
entry:  ld e,(ix + R_PIC)
        ld d,(ix + R_PIC + 1)
        ld a,d
        or e
        ret z
        push de
        ld a,e
hashk:  ld e,1                  ; the build finds the factor
        mul d,e
        xor e
        pop de
        ld l,a
        ld h,high hash
.next:  ld a,(hl)
        or a
        ret z
        inc l                   ; two pictures on one place: the later one stands behind it
        push hl
        push de
        ld d,a
        ld e,E_SIZE
        mul d,e
        ld hl,entries - E_SIZE
        add hl,de
        pop de
        ld a,(hl)
        cp e
        jr nz,.no
        inc hl
        ld a,(hl)
        dec hl
        cp d
        jr z,.yes
.no:    pop hl
        jr .next
.yes:   pop de
        or 1
        ret

; one record: a layer more, when a dot of it is in the window
thing:  call entry
        ret z
        ld de,(v_cost)
        add de,FAST_THING
        ld (v_cost),de
        push hl
        pop bc                  ; BC: the entry
        ld a,(ix + R_TYPE)      ; what cannot move is part of the clean room: it only covers
        and 0x0F
        dec a
        jr z,.still
        ld a,(ix + R_STATE)
        and 0x1F
        jr nz,.moves
.still: ld a,(v_mode)
        or a
        ret nz
        inc a
        jr .form
.moves: xor a
.form:  ld e,a                  ; 0 its picture, 1 the holes it leaves
        add hl,E_TEST + 1
        ld a,(hl)
        cp 0xFF
        ld a,e
        jr z,.have
        ld d,(hl)               ; turned round? one byte of the picture tells
        dec hl
        ld e,(hl)
        dec hl
        push hl
        ld l,(ix + R_PIC)
        ld h,(ix + R_PIC + 1)
        add hl,de
        ld a,(hl)
        pop hl
        cp (hl)
.neg_turn: ld a,0
        jr z,.have
        inc a
.have:  ld (v_form),a
        ld e,a
        add a,a
        add a,e
        add a,E_PAGE
        ld h,b
        ld l,c
        add hl,a
        ld a,(hl)
        ld (v_pg),a
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (v_src),hl
        ld h,b
        ld l,c
        inc hl
        inc hl
        ld a,(hl)
        ld (v_pw),a
        inc hl
        ld a,(hl)
        ld (v_ph),a
        inc hl
        ld a,(hl)
        ld (v_k),a
        ld l,a
        ld a,(v_mode)
        or a
        jr z,.across
        ld a,(v_kind)
        cp l
        jr nz,.across
        ld (v_same),a
.across:
        ld l,(ix + R_X)
        ld h,0
        ld a,(v_x0)
        ld e,a
        inc e
        ld d,h
        or a
        sbc hl,de
        ld de,0                 ; D: first dot of the picture, E: place in the line
        jr c,.left
        ld e,l
        jr .wide
.left:  ld a,l
        neg
        ret z                   ; 256 dots off
        ld d,a
.wide:  ld a,(v_pw)
        sub d
        ret c
        ret z
        ld b,a
        ld a,(v_dots)
        sub e
        ret c
        ret z
        cp b
        jr c,.narrow
        ld a,b
.narrow: ld c,a                 ; dots a line
        push bc
        push de
        ; down
        ld a,(v_y0)
        ld l,a
        ld h,0
        ld e,(ix + R_Y)
        ld d,h
        add hl,de
        ld de,190
        or a
        sbc hl,de
        pop de
        pop bc
        ld b,0                  ; lines to wait
        jr nc,.from
        ld a,l
        neg
        ld b,a
        ld l,0
.from:  ld a,(v_ph)
        sub l
        ret c
        ret z
        ld h,a                  ; lines
        ld a,(v_h)
        sub b
        ret c
        ret z
        cp h
        jr c,.few
        ld a,h
.few:   push af                 ; lines that show
        push hl
        push de
        ld h,l
        ld a,(v_pw)
        ld l,a
        ex de,hl
        mul d,e
        ld hl,(v_src)
        add hl,de
        pop de
        ld a,d
        add hl,a
        ld (v_src),hl
        ld d,b                  ; D: wait, E: place, C: dots
        pop hl
        ld a,h
        ld hl,(v_lay)
        ld (hl),d
        inc l
        ld (hl),a
        inc l
        ld a,(v_pg)
        ld (hl),a
        inc l
        ld a,(v_pw)
        ld (hl),a
        inc l
        ld a,(v_src)
        ld (hl),a
        inc l
        ld a,(v_src + 1)
        ld (hl),a
        inc l
        ld (hl),e
        inc l
        ld (hl),c
        inc hl
        ld (v_lay),hl
        ld hl,v_nl
        inc (hl)
        ld d,c
        ld e,13
        mul d,e
        ld b,4
        bsrl de,b
        ld a,e
        add a,FAST_LAYER
        ld e,a
        pop af
        ld d,a
        mul d,e
        ld hl,(v_cost)
        add hl,de
        ld (v_cost),hl
        ret

; the figure's own dots in this window -> v_box, v_kind
place:  call entry
        ret z
        push hl
        call window
        pop hl
        add hl,E_BOX
        ld a,(v_form)
        or a
        ld b,(hl)               ; first dot of the outline, end; as the picture stands
        inc hl
        ld c,(hl)
        inc hl
        ld d,(hl)               ; first line, end
        inc hl
        ld e,(hl)
        inc hl
        jr z,.as
        ld b,(hl)
        inc hl
        ld c,(hl)
.as:    ld a,(ix + R_X)
        add a,b
        jr z,.zero
        dec a
.zero:  ld hl,v_win
        cp (hl)
        jr nc,.l
        ld a,(hl)
.l:     ld (v_box),a
        ld a,(ix + R_X)
        add a,c
        ld hl,v_win + 2
        jr c,.cut
        dec a
        cp (hl)
        jr c,.r
.cut:   ld a,(hl)
.r:     ld (v_box + 2),a
        ld a,190
        sub (ix + R_Y)
        ld b,a                  ; the margin's line
        add a,d
        ld hl,v_win + 1
        cp (hl)
        jr nc,.t
        ld a,(hl)
.t:     ld (v_box + 1),a
        ld a,b
        add a,e
        ld hl,v_win + 3
        cp (hl)
        jr c,.b
        ld a,(hl)
.b:     ld (v_box + 3),a
        ret

; the game's own window -> v_win
window: ld hl,v_win
        ld a,(ix + R_X)
        cp VIEW_L
        jr nc,.l
        ld a,VIEW_L
.l:     ld (hl),a
        inc hl
        ld a,(v_y0)
        ld (hl),a
        inc hl
        ld a,(ix + R_X)
        add a,(ix + 2)
        jr c,.cut
        cp VIEW_R
        jr c,.r
.cut:   ld a,VIEW_R
.r:     ld (hl),a
        inc hl
        ld a,(v_h)
        ld c,a
        ld a,(v_y0)
        add a,c
        ld (hl),a
        ret
VIEW_L  EQU 16                  ; not-address: the view's first dot
VIEW_R  EQU 240                 ; not-address: behind its last one

; ---------------------------------------------------------------- the lines: C the first, B how many
rows:   push bc
        ld a,(v_same)
        or a
        ld a,(L_NF)
        jr z,.w
        xor a
.w:     ld (v_clean),a
        or a
        jr z,.t
        ld a,(v_nw)             ; dots under a thing in front take a look each
        add a,a
        add a,a
        add a,a
        ld e,a
        ld d,b
        mul d,e
        ld hl,(v_cost)
        add hl,de
        ld (v_cost),hl
.t:     pop bc
        ld a,(v_c)
        ld e,a
        ld d,high SITE_LOCAL_PAGE_FRONT      ; DE: the line's bytes in the mask of what stands in front
.line:  push bc
        push de
        ld a,(v_nw)             ; an empty line
        ld b,a
        ld hl,buf
        xor a
.e:     DUP 8
        ld (hl),a
        inc l
        EDUP
        djnz .e
        ld a,(v_nl)
        or a
        jr z,.put
        ld b,a
        ld hl,layers
.lay:   ld a,(hl)
        or a
        jr z,.now
        dec (hl)
        jr .skip
.now:   inc hl
        ld a,(hl)
        dec hl
        or a
        jr nz,.draw
.skip:  add hl,L_SIZE
        djnz .lay
        jr .put
.draw:  inc hl
        dec (hl)
        inc hl
        ld a,(hl)
        ld (v_sl0),a
        nextreg 0x50,a
        inc hl
        ld a,(hl)               ; dots from line to line
        inc hl
        ld e,(hl)
        add a,e
        ld (hl),a
        inc hl
        ld d,(hl)
        ld a,d
        adc a,0
        ld (hl),a
        inc hl
        ld a,(hl)
        inc hl
        ld c,(hl)
        inc hl
        push hl
        push bc
        ex de,hl
        ld d,high buf
        ld e,a
        ld b,0
        xor a
        ldirx                   ; entry 0 is nothing: what is below stays
        pop bc
        pop hl
        djnz .lay
.put:   pop de
        pop bc
        push bc
        push de
        ld a,c                  ; to Layer 2
        rlca
        rlca
        rlca
        and 7
        add a,PG_L2
        ld (v_sl0),a
        nextreg 0x50,a
        ld a,(v_e)              ; the game writes the left end's dots into the page too
        ex de,hl
        or (hl)
        ld (hl),a
        ld a,(v_skip)
        add a,l
        ld l,a
        push hl
        exx
        pop hl                  ; HL': the masks
        exx
        ld a,c
        and 0x1F
        ld d,a
        ld a,(v_x0)
        ld e,a
        ld hl,buf
        ld a,(v_tail)
        ld b,a
        ld a,(v_nw)
        sub b
        jr z,.last
.byte:  exx
        ld b,a
        ld a,(hl)
        inc l
        exx
        call eight
        exx
        ld a,b
        exx
        dec a
        jr nz,.byte
.last:  ld a,(v_tail)
        or a
        jr z,.next
        ld a,(v_d)
        exx
        or (hl)
        exx
        call eight
.next:  pop de
        pop bc
        ld a,(v_step)
        add a,e
        ld e,a
        inc c
        dec b
        jp nz,.line
        ld a,(v_cost)           ; the lines' time
        ld l,a
        ld a,(v_cost + 1)
        ld h,a
        ld a,(v_nw)
        ld d,a
        ld e,FAST_BYTE
        mul d,e
        ld a,e
        add a,FAST_ROW
        ld e,a
        ld a,(v_h)
        ld d,a
        mul d,e
        add hl,de
        ld (v_cost),hl
        ret

; eight dots HL -> DE where the bits of A are 0
eight:
.neg_front: or a
        jr z,.all
        ld c,a
        ld a,(v_clean)
        or a
        ld a,c
        jr nz,.clean
        inc a
        jr z,.none
        dec a
        ld c,a
        DUP 8
        sla c
        jr c,$ + 4
        ld a,(hl)
        ld (de),a
        inc l
        inc e
        EDUP
        ret
; ... and where they are 1 the figure's own old dots go: it stood there before the thing in front came before it
.clean: ld b,8
.dot:   sla c
        jr c,.under
        ld a,(hl)
.set:   ld (de),a
.on:    inc l
        inc e
        djnz .dot
        ret
.under: ld a,(de)
        and 0xF0
        cp ixl
.neg_under: jr nz,.on
        xor a
        jr .set
.all:   DUP 8
        ldi
        EDUP
        ret
.none:  add hl,8
        ld a,e
        add a,8
        ld e,a
        ret

; ---------------------------------------------------------------- dots left outside the window by a longer step
; the record's old dots that the new window did not reach are taken away; then its new place is kept
rests:  ld ix,(L_OWN)
        call window
        ld a,(SITE_LOCAL_VAR_NUMBER)
        sub FIRST
        cp NREC
        ret nc
        ld e,a
        ld d,20
        mul d,e
        ld hl,SITE_LOCAL_RECORDS
        add hl,de
        ld de,(L_OWN)
        or a
        sbc hl,de
        ret nz                  ; a record outside the table
        ld e,a
        ld d,5
        mul d,e
        ld hl,rects
        add hl,de
        ld (v_rp),hl
        ld de,v_old
        ld bc,5
        ldir
        ld a,(v_old + 3)
        or a
.neg_rest: jr z,.keep
        ld hl,(v_old)           ; above: L x, H line
        ld b,l
        ld a,(v_old + 2)
        ld c,a
        ld d,h
        ld a,(v_old + 3)
        ld e,a
        ld a,(v_win + 1)
        cp e
        jr nc,.a
        ld e,a
.a:     call wipe
        ld a,(v_old)            ; below
        ld b,a
        ld a,(v_old + 2)
        ld c,a
        ld a,(v_old + 3)
        ld e,a
        ld a,(v_old + 1)
        ld d,a
        ld a,(v_win + 3)
        cp d
        jr c,.b
        ld d,a
.b:     call wipe
        ld a,(v_old + 1)        ; the lines both have
        ld d,a
        ld a,(v_win + 1)
        cp d
        jr c,.c
        ld d,a
.c:     ld a,(v_old + 3)
        ld e,a
        ld a,(v_win + 3)
        cp e
        jr nc,.d
        ld e,a
.d:     push de
        ld a,(v_old)            ; left of it
        ld b,a
        ld a,(v_old + 2)
        ld c,a
        ld a,(v_win)
        cp c
        jr nc,.l
        ld c,a
.l:     call wipe
        pop de
        ld a,(v_old + 2)        ; right of it
        ld c,a
        ld a,(v_old)
        ld b,a
        ld a,(v_win + 2)
        cp b
        jr c,.r
        ld b,a
.r:     call wipe
.keep:  ld hl,v_box
        ld de,(v_rp)
        ld bc,4
        ldir
        ld a,(v_kind)
        ld (de),a
        ret

; dots of the kind v_old + 4: columns B to C - 1, lines D to E - 1
wipe:   ld a,b
        cp c
        ret nc
        ld a,d
        cp e
        ret nc
        push de
        ld a,e
        sub d
        ld e,a
        ld a,c
        sub b
        ld c,a                  ; columns
        ld d,a
        mul d,e
        ld hl,(v_cost)
        add hl,de
        add hl,de
        ld (v_cost),hl
        pop de
.y:     ld a,d
        rlca
        rlca
        rlca
        and 7
        add a,PG_L2
        ld (v_sl0),a
        nextreg 0x50,a
        ld a,d
        and 0x1F
        ld h,a
        ld l,b
        push bc
        ld b,c
        ld a,(v_old + 4)
        ld c,a
.x:     ld a,(hl)
        and 0xF0
        cp c
        jr nz,.n
        ld (hl),0
.n:     inc l
        djnz .x
        pop bc
        inc d
        ld a,d
        cp e
        jr nz,.y
        ret
v_form: db 0
v_clean: db 0                   ; not 0: own dots under things in front are taken away
v_pg:   db 0
v_src:  dw 0
v_pw:   db 0
v_ph:   db 0
v_k:    db 0
        ALIGN 256
f_hi:

; ================================================================ tables (the build writes them)
E_KIND  EQU 4
E_PAGE  EQU 5                   ; an entry: picture, width, lines, kind, page and place of the picture and of its other form,
E_TEST  EQU 12                  ; a byte that tells whether the set is turned round (its value at 11, its place at 12; 0xFFFF: never),
E_BOX   EQU 14                  ; the dots it covers: first column, end, first line, end; turned round: first column, end
E_SIZE  EQU 20
hash:   ds 256,0
entries: ds 80 * E_SIZE,0
pal:    ds 256,0xE3             ; not-address: Layer 2 colours by entry
paper:  ds 16,0                 ; the Layer 2 colour of each paper, without and with bright
follow: ds KINDS,0              ; a kind: 1 = its outline takes the room's paper
regs:   ds 20,0                 ; the start-up tail's register block
code_end:
        ASSERT code_end <= HW_SCREEN

; ================================================================ start-up, called by the loader's stub
        ORG 0xD000              ; not-address: the origin of the stub's setup
SETUP_WINDOW EQU 0xA000         ; not-address: the window of slot 5
setup:  nextreg 0x07,3          ; speed: start-up
        ld a,PG_L2
        ld b,6
.p:     nextreg 0x55,a
        push af
        push bc
        ld hl,SETUP_WINDOW
        ld de,SETUP_WINDOW + 1
        ld bc,0x1FFF
        ld (hl),0
        ldir
        pop bc
        pop af
        inc a
        djnz .p
        nextreg 0x43,0x10       ; Layer 2 palette 1 for writes
        nextreg 0x40,0
        nextreg 0x55,PG_HOOK
        ld hl,SETUP_WINDOW + pal - ORGP
        ld b,0
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x55,5          ; the game's own page back at slot 5
        nextreg 0x07,0          ; speed: start-up
        nextreg 0x70,0          ; Layer 2 256 x 192, 8 bits a dot
        nextreg 0x12,PG_L2 / 2
        nextreg 0x14,0xE3       ; not-address: the transparent colour
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x71,0
        nextreg 0x1C,1          ; the Layer 2 clip window: the game's view
        nextreg 0x18,16
        nextreg 0x18,239
        nextreg 0x18,24
        nextreg 0x18,175
        nextreg 0x15,0          ; sprites off, Layer 2 over the ULA
        ld bc,HW_PORT_LAYER2
        ld a,2
        out (c),a               ; shown: it is empty until the game draws a figure
        ret
setup_end:

        SAVEBIN "fairlight2_code.bin",ORGP,code_end-ORGP
        SAVEBIN "fairlight2_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin
