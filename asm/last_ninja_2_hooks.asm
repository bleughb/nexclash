; Last Ninja 2 (System 3 1988, 128K snapshot, 48K memory in play): ninja, guards and weapons as solid hardware sprites.
; Engine nexclash/last_ninja_2.py, facts games/last_ninja_2.md. One set of hooks for all levels: every address of the game
; comes from the level's own table (page PG_TAB), copied to `lv` when the level is loaded; no game address stands here.
; The game restores a clean buffer, draws figure parts and scenery pieces into it in depth order and copies it to the screen.
; Its two figure plotters run as they did, but 36 one-bit changes make them leave the buffer alone; the hooks note the parts and
; the pieces drawn after them. At the copy the parts of a figure are put together from ready-made 4-bit pictures, what the
; pieces cover is cut out (the game's own piece plotter runs over zeros and over ones, in pages of its own), the figure goes
; into the hidden half of the pattern memory, and sprites and screen change together below the window. The copy runs at 28 MHz;
; what all this takes, in video lines, is taken off the game's own wait.
; Entries: free bytes of the 128K's ROM 1 (alt ROM image). The rest: a page at slot 0 with its own stack. The game never has
; interrupts on. The tape: ROM 0x0556 leads to the level blocks in Next pages.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks, at slot 0
PG_IDX  EQU 27                                  ; not-address: picture lists of levels 1-4, 2K each; 5, 6 in the next page
PG_TAB  EQU 28                                  ; not-address: behind them: level tables (0x1000)
PG_CANV EQU 29                                  ; not-address: the canvas, at slot 6
PG_SHAD EQU 30                                  ; not-address: a copy of slot 4 for the piece plotter's own writes
PG_ZERO EQU 31                                  ; not-address: slot 7 with the buffer drawn over zeros
PG_ONES EQU 32                                  ; not-address: the same over ones
PG_TAPE EQU 34                                  ; not-address: level blocks, five pages each
ROM_ORG EQU 0x3C5F                              ; not-address: the end of the 128K ROM 1's keypad code: a 48K game never has it; the start-up's tail behind
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin
SLOT1   EQU 0x2000                              ; not-address: where a page of slot 1 stands
HSTACK  EQU 0x2000                              ; not-address: the hooks' stack
CANVAS  EQU 0xC000                              ; not-address: canvas at slot 6: 32 bytes (64 dots) a line, 256 lines
BUF     EQU 0xEA20                              ; not-address: the game's buffer, 28 bytes a line, line 64 = window line 0
LOADTO  EQU 0x5E00                              ; not-address: where a level block goes
LOADLEN EQU 37778                               ; not-address: its length
TOP     EQU 64                                  ; not-address: buffer line of the window's first line
BOTTOM  EQU 200                                 ; not-address: behind its last
MOSTREC EQU 10                                  ; not-address: figures a pass
MOSTENT EQU 160                                 ; not-address: notes a pass
ENT     EQU 12                                  ; not-address: bytes of a note
NSPR    EQU 64                                  ; not-address: sprites, and patterns of one half
LATE    EQU 110                                 ; not-address: window line from which the copy stays behind the beam
EARLY   EQU 10                                  ; not-address: lines before the window's first: the sprites are changed, the copy runs ahead of the beam
FASTT   EQU 192                                 ; not-address: the same for the hooks that come many times a pass
HOOKT   EQU 350                                 ; not-address: T a hook takes outside its marks (the check measures the pace)
; a note: +0 kind of note (1 part, 2 piece, 3 text cell)
; part: +1 index entry, +3 turned, +4 rows left out, +5 rows, +6 half columns (4 dots), +7 line
; piece: +1 number, +2 column, +3 line, +4 bytes wide, +5 lines. text cell: +2 column, +3 line, +4 1, +5 8
; a figure: +0 record, +2 kind, +3 first cell, +4 half column from, +5 to, +6 line from, +7 to, +8 first note, +10 behind the last part
F_LEN   EQU 12                                  ; not-address: bytes a figure
        INCLUDE "lib/hlib_speed.asm"

; what the original's R gets from a site to where the game goes on, less the hook's fetches (measured by the verify)
D_OR    EQU 0x6D ; not-address: R
D_MASK  EQU 0x6D ; not-address: R
D_PIECE EQU 0x6D ; not-address: R
D_TAIL  EQU 0x6F ; not-address: R
D_CLEAR EQU 0x6F ; not-address: R
D_COPY  EQU 0x53 ; not-address: R
D_WAIT  EQU 0x71 ; not-address: R
D_DIS   EQU 0x70 ; not-address: R
D_LIVE2 EQU 0x6F ; not-address: R

        ORG ROM_ORG
; a site CALLs its line; the line's own return address says which one it was
t_or:   call fast
t_mask: call fast
t_piece: call fast
t_begin: call enter
t_clear: call enter
t_text: call enter
t_copy: call enter
t_wait: call enter
t_dis:  call enter
t_lives: call enter
t_live2: call enter
enter:  nextreg 0x50,PG_HOOK
        jp slow
fast:   nextreg 0x07,3                          ; many a pass: the speed to go back to was latched by the pass's other hooks
        nextreg 0x50,PG_HOOK
        jp disp
leave:  nextreg 0x50,0xFF
        ret
rom_end:
        ASSERT rom_end <= 0x3C98                ; not-address: the start-up's tail and registers

        ORG 0x0000                              ; not-address: slot 0
HLIB_V_R EQU v_r
code:
        db 0xF3,0xAF,0x11,0xFF                  ; the ROM's first bytes: the copy's last POPs reach them
; R: interrupts off: the game never enables interrupts, so none comes inside a hook; the verify compares R at every patched place.
        INCLUDE "lib/hlib_r.asm"

slow:   HLIB_R_IN
        HLIB_SPEED_IN v_speed
        ld (v_sp),sp
        ld sp,HSTACK
        push af
        ld a,HOOKT >> 1
        jr disp.in
disp:   HLIB_R_IN
        ld (v_sp),sp
        ld sp,HSTACK
        push af
        ld a,FASTT >> 1
.in:    ld (v_took),a
        pop af
        push af
        push bc
        push de
        push hl
        push ix
        push iy
r_af    EQU HSTACK - 2                          ; not-address
r_bc    EQU HSTACK - 4                          ; not-address
r_de    EQU HSTACK - 6                          ; not-address
r_hl    EQU HSTACK - 8                          ; not-address
        call getline
        ld (v_line),hl
        ld a,(v_ready)
        or a
        call z,ready
        ld hl,(v_sp)
        ld a,(hl)
        sub (t_or + 3) & 255
        ld e,a
        ld d,0
        ld hl,jumps
        add hl,de
        jp (hl)
jumps:  jp h_or
        jp h_mask
        jp h_piece
        jp h_begin
        jp h_clear
        jp h_text
        jp h_copy
        jp h_wait
        jp h_dis
        jp h_lives
        jp h_live2

; A = R's delta; the game goes on behind its CALL
back:   ld hl,(v_sp)
        inc hl
        inc hl
        ld (v_sp),hl
        jr fin
; A = R's delta, DE = the routine the site called: it runs now and returns to the game
tail:   ld hl,(v_sp)
        ld (hl),e
        inc hl
        ld (hl),d
fin:    call hlib_r_set
        call mark
        ld a,(v_took)
        ld l,a
        ld h,0
        add hl,hl
        ex de,hl
        ld hl,(v_part)                          ; what a hook takes outside its two marks, at the game's speed, in T
        add hl,de
        ld de,228                               ; not-address: T of a line
.whole: or a
        sbc hl,de
        jr c,.less
        ld bc,(v_debt)                          ; a line and more
        inc bc
        ld (v_debt),bc
        jr .whole
.less:  add hl,de
        ld (v_part),hl
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(v_sp)
        HLIB_R_OUT
        HLIB_SPEED_OUT v_speed
        jp leave

; HL = the video line
getline: ld bc,0x243B                           ; not-address: port number
.l:     ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        and 1
        ld h,a
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        ld l,a
        dec b
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        dec b
        and 1
        cp h
        jr nz,.l
        ret
; v_debt += the lines since the last mark
mark:   call getline
        ld de,(v_line)
        ld (v_line),hl
        or a
        sbc hl,de
        jr nc,.p
        ld de,(v_lines)
        add hl,de
.p:     ld de,(v_debt)
        add hl,de
        ld (v_debt),hl
        ret
; wait HL lines; the mark goes along
waitl:  ld a,h
        or l
        ret z
        ex de,hl
        call getline
.n:     ld a,l
.s:     push af
        call getline
        pop af
        cp l
        jr z,.s
        dec de
        ld a,d
        or e
        jr nz,.n
        ld (v_line),hl
        ret

; ---------------------------------------------------------------- once a level: the copies of slots 4 and 7
ready:  ld a,1
        ld (v_ready),a
        ld hl,0
        ld (v_debt),hl
        ld a,(v_level)
        call setlevel
        nextreg 0x55,PG_SHAD
        ld hl,0x8000                            ; not-address: start of slot 4
        call page5
        nextreg 0x55,PG_ZERO
        ld hl,0xE000                            ; not-address: start of slot 7
        call page5
        nextreg 0x55,PG_ONES
        ld hl,0xE000                            ; not-address: start of slot 7
        call page5
        nextreg 0x55,5
        call getline
        ld (v_line),hl
        ret
page5:  ld de,0xA000                            ; not-address: start of slot 5
        ld bc,0x2000                            ; not-address: a page
        ldir
        ret
; A = level: its table -> lv, its picture list -> v_idx; C = 1: the level has a table (0: the original's look)
setlevel: ld (v_level),a
        dec a
        ld c,a
        rrca
        rrca
        and 0x3F
        add a,PG_IDX
        ld (v_ipage),a
        ld a,c
        and 3
        add a,a
        add a,a
        add a,a
        add a,SLOT1 >> 8
        ld h,a
        ld l,0
        ld (v_idx),hl
        nextreg 0x51,PG_TAB
        ld a,c
        add a,(SLOT1 + 0x1000) >> 8
        ld h,a
        ld l,0
        ld de,lv
        ld bc,LVLEN
        ldir
        nextreg 0x51,0xFF
        ld a,(lv_has)
        ld c,a
        ret
; the level's table, as in the page: a byte, then words
lv:
lv_has: db 0
lv_npic: db 0                                   ; pictures in its list
lv_or:  dw 0                                    ; where each site's CALL led
lv_piece: dw 0
lv_begin: dw 0
lv_text: dw 0
lv_copy: dw 0
lv_lives: dw 0
lv_sps: dw 0                                    ; where the game keeps SP
lv_cell: dw 0                                   ; column and line of a piece
lv_ptab: dw 0                                   ; table of the pieces
lv_ink: dw 0                                    ; the sites the 36 changes are counted from
lv_msk: dw 0
lv_fade: dw 0                                   ; the dissolve's operand: its table
lv_kind: ds 16                                  ; the record's kind -> the colours it takes
LVLEN   EQU $ - lv                              ; not-address
; the 36 places: distances from the two sites
off_ink: ds 40
off_msk: ds 40

; every one of the 36 bytes changes its bit 3: OR <-> CP
toggle: ld de,(lv_ink)
        ld hl,off_ink
        call .t
        ld de,(lv_msk)
        ld hl,off_msk
.t:     ld a,(hl)
        inc hl
        or a
        ret z
        push hl
        ex de,hl
        add hl,a
        ld a,(hl)
        xor 8
        ld (hl),a
        ex de,hl
        pop hl
        jr .t

; ---------------------------------------------------------------- the notes
h_or:   ld a,1
        ld (v_planes),a
        call note
        ld hl,(v_sp)                            ; the site was a JP: no return address stays
        inc hl
        inc hl
        ld (v_sp),hl
.p_r:    ld a,D_OR
        ld de,(lv_or)
        jp tail
h_mask: ld hl,(v_sp)                            ; the game's SP: behind the two return addresses
        ld a,4
        add hl,a
        ex de,hl
        ld hl,(lv_sps)
        ld (hl),e
        inc hl
        ld (hl),d
        ld a,2                                  ; ink and mask
        ld (v_planes),a
        call note
        ld a,D_MASK
        jp back
; the end of the list -> IX, Z: the list is full
newent: ld a,(v_nent)
        cp MOSTENT
        jr nc,.full
        inc a
        ld (v_nent),a
        ld ix,(v_end)
        ld de,ENT
        push ix
        add ix,de
        ld (v_end),ix
        pop ix
        ret
.full:  ld a,1
        ld (v_over),a
        xor a
        ret
note:   call newent
        ret z
        ld hl,(r_hl)
        call lookup                             ; HL = its entry in the list of pictures, A = its lines left out above
        jr nc,.ok
        ld a,1
        ld (v_miss),a
.drop:  ld (v_end),ix
        ld hl,v_nent
        dec (hl)
        ret
.ok:    ld (ix+0),1
        ld (ix+1),l
        ld (ix+2),h
        ld (ix+4),a
        inc hl
        inc hl
        ld a,(hl)                               ; bytes wide
        ld (v_w),a
        ld hl,(v_hdr)
        ld a,(hl)                               ; the game's own mark: turned
        rlca
        and 1
        ld (ix+3),a
        ld a,(r_af + 1)
        ld (ix+5),a
        nextreg 0x51,0xFF
        ld hl,(r_bc)                            ; place in the buffer -> line, column
        ld de,0 - BUF
        add hl,de
        ld a,0
        ld de,28 * 128                          ; not-address: 28 bytes a line
        ld b,8
.q:     or a
        sbc hl,de
        jr nc,.q1
        add hl,de
.q1:    ccf
        rla
        srl d
        rr e
        djnz .q
        ld (ix+7),a
        ld a,l
        add a,a
        ld l,a
        ld iy,(HSTACK - 10)                     ; not-address: the game's IX, the record
        ld a,(iy+4)
        rrca
        rrca
        and 1
        add a,l
        ld (ix+6),a
; the figure it belongs to: the last one, if it is the same record and near
        ld b,a                                  ; B = from, C = to
        ld a,(v_w)
        add a,a
        add a,b
        ld c,a
        ld hl,(HSTACK - 10)                     ; not-address: the record
        ld a,(v_nrec)
        or a
        jr z,.new
        ld iy,(v_rec)
        ld a,(v_segr)                           ; noted before the last copy: a figure drawn again is a new one
        cp iyl
        jr z,.new
        ld a,(iy+0)
        cp l
        jr nz,.new
        ld a,(iy+1)
        cp h
        jr nz,.new
        ld a,(iy+4)
        cp b
        jr c,.m1
        ld a,b
.m1:    ld d,a                                  ; the smaller left end
        ld a,(iy+5)
        cp c
        jr nc,.m2
        ld a,c
.m2:    ld e,a
        sub d
        cp 11                                   ; not-address: half columns: what the canvas holds
        jr nc,.new
        ld (iy+4),d
        ld (iy+5),e
        ld a,(ix+7)
        cp (iy+6)
        jr nc,.m3
        ld (iy+6),a
.m3:    add a,(ix+5)
        cp (iy+7)
        jr c,.m4
        ld (iy+7),a
        jr .m4
.new:   ld a,(v_nrec)
        cp MOSTREC
        jr nc,.many
        inc a
        ld (v_nrec),a
        ld iy,(v_rec)
        ld de,F_LEN
        add iy,de
        ld (v_rec),iy
        ld (iy+0),l
        ld (iy+1),h
        ld (iy+4),b
        ld (iy+5),c
        ld a,(ix+7)
        ld (iy+6),a
        add a,(ix+5)
        ld (iy+7),a
        ld de,6
        add hl,de
        ld a,(hl)
        and 15
        ld hl,lv_kind
        add hl,a
        ld a,(hl)
        ld (iy+2),a
        push ix
        pop hl
        ld (iy+8),l
        ld (iy+9),h
.m4:    ld a,(iy+4)
        srl a
        dec a
        ld (iy+3),a
        ld hl,(v_end)
        ld (iy+10),l
        ld (iy+11),h
        ret
.many:  ld a,1
        ld (v_over),a
        jp .drop

; HL = the picture address the plotter got -> HL = its entry (slot 1 shows the list), A = lines left out above, v_hdr; C = none.
; Pictures lie inside others: the last one that begins before the address counts only if the planes fit and the address begins a line of
; it, else the one before it
lookup: ld (v_want),hl
        ld a,(v_ipage)
        nextreg 0x51,a
        ld bc,(lv_npic - 1)                     ; B = behind the last, C = first
        ld c,0
.l:     ld a,b
        sub c
        cp 2
        jr c,.f
        srl a
        add a,c
        push bc
        call entry
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,(v_want)
        or a
        sbc hl,de
        ld d,a
        pop bc
        jr c,.lo
        ld c,d
        jr .l
.lo:    ld b,d
        jr .l
.f:     ld b,4                                  ; tries
.t:     push bc
        ld a,c
        call entry
        ld (.ent+1),hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ex de,hl
        ld bc,(v_want)
        ld a,c
        sub l
        ld c,a
        ld a,b
        sbc a,h
        ld b,a                                  ; BC = bytes into it
        jr c,.bad
        dec hl
        dec hl
        ld (v_hdr),hl
        ex de,hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(v_planes)
        cp (hl)
        jr nz,.bad
        dec a
        jr z,.one
        sla e
.one:   ld h,b
        ld l,c
        ld b,d
        ld d,0
        ld c,d
.div:   ld a,h
        or l
        jr z,.ok
        sbc hl,de                               ; C = 0
        jr c,.bad
        inc c
        djnz .div
.bad:   pop bc
        ld a,c
        dec c
        or a
        jr z,.no
        djnz .t
.no:    scf
        ret
.ok:    ld a,c
        pop bc
.ent:   ld hl,0
        or a
        ret
; A = number -> HL = entry; A kept, BC lost
entry:  ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld bc,(v_idx)
        add hl,bc
        ret

h_piece: ld a,(v_nrec)
        or a
        jr z,.x
        call newent
        jr z,.x
        ld (ix+0),2
        ld a,(r_af + 1)
        ld (ix+1),a
        add a,a                                 ; (A and 127) * 2
        ld l,a
        ld h,0
        ld de,(lv_ptab)
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,(de)
        and 0x3F
        ld (ix+4),a
        inc de
        ld a,(de)
        add a,a
        add a,a
        add a,a
        ld (ix+5),a
        ld hl,(lv_cell)
        ld a,(hl)
        ld (ix+2),a
        inc hl
        ld a,(hl)
        ld (ix+3),a
.x:     ld a,D_PIECE
        ld de,(lv_piece)
        jp tail
h_text: ld a,(v_nrec)
        or a
        jr z,.x
        call newent
        jr z,.x
        ld (ix+0),3
        ld hl,(r_bc)
        ld (ix+2),l
        ld (ix+3),h
        ld (ix+4),1
        ld (ix+5),8
.x:     ld a,D_TAIL
        ld de,(lv_text)
        jp tail
h_begin: call empty
        ld a,D_TAIL
        ld de,(lv_begin)
        jp tail
h_clear: call empty
        ld hl,0
        ld (r_de),hl
        ld a,D_CLEAR
        jp back
empty:  xor a
        ld (v_nrec),a
        ld (v_nent),a
        ld hl,notes
        ld (v_end),hl
        ld hl,figs - F_LEN
        ld (v_rec),hl
; what is noted from here on belongs to the next copy
segment: ld hl,(v_end)
        ld (v_seg),hl
        ld hl,(v_rec)
        ld (v_segr),hl
        ld hl,(v_nrec)                          ; and v_nent
        ld (v_segn),hl
        ret
; the page with the lives left draws its men with the same plotters: they get their own bytes back for it
h_lives: call empty
.p_tog:  call toggle
        ld hl,(v_sp)                            ; the drawing returns to t_live2, that one to the game
        ld de,t_live2
        ld (hl),e
        inc hl
        ld (hl),d
        dec hl
        dec hl
        dec hl
        ld (v_sp),hl
        ld a,D_TAIL
        ld de,(lv_lives)
        jp tail
h_live2: call toggle
        call empty
        ld a,D_LIVE2
        jp back

; the ROM's tape routine pages this page in at its own address: here it goes on
        ASSERT $ <= 0x055A                      ; not-address
        DS 0x055A - $                           ; not-address
        jp tape
; ---------------------------------------------------------------- the wait, the copy, the dissolve
; C = turns of the game's wait: 4107 T each, about 5200 with the ULA's waits
h_wait: ld a,(v_lines)
        rrca
        ld hl,budget                            ; 228 T a line
        jr c,.l
        ld hl,budget + 4                        ; 224 T a line
.l:     ld a,(r_bc)
        ld c,a
        ld e,a
        ld b,(hl)
        inc hl
        ld d,(hl)
        mul d,e                                 ; turns * whole lines a turn
        push de
        ld d,b
        ld e,c
        mul d,e                                 ; and turns * the fraction
        ld a,d
        pop hl
        add hl,a
        push hl
        call mark
        pop hl
        ld de,(v_debt)
        or a
        sbc hl,de
        jr c,.owe
.p_wait: call waitl
        ld hl,0
        jr .set
.owe:   ex de,hl
        ld hl,0
        or a
        sbc hl,de
.set:   ld (v_debt),hl
        ld a,(r_bc)
        ld c,a
        xor a
        ld (r_bc),a
        ld hl,0x0042                            ; not-address: A = 0, F = Z and N
        ld (r_af),hl
        ld a,c
        add a,a
        add a,D_WAIT
        jp back

h_copy: call again
        xor a
        ld (v_mask),a
        call compose
        call mark
; the copy goes from the top down, faster than the beam. Begun before the beam reaches the window it stays in front of it: sprites first.
; Begun when the beam is far down the window it stays behind it and ends below it: sprites after it. Both change between the same two frames
.b:     call getline
        ld de,LATE
        or a
        sbc hl,de
        jr c,.b
        ld a,h
        or a
        jr nz,.hi
        ld a,l
        cp BOTTOM - TOP - LATE
        ld a,1
        jr c,.go
.hi:    ld de,LATE + EARLY
        add hl,de
        ld de,(v_lines)
        or a
        sbc hl,de
        jr nc,.b
        xor a
.go:    ld (v_late),a
        or a
.p_show: call z,commit
        call mark
        ld hl,(v_sp)
        inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (v_ret),de
        ld de,(lv_copy)
        ld (.c+1),de
        ld (.s1+1),sp
        ld bc,(r_bc)
        ld de,(r_de)
        ld sp,hl
        ld hl,(r_hl)
.c:     call 0
        ld (r_hl),hl
        ld (r_de),de
        ld (r_bc),bc
        ld hl,(v_ret)
        push hl
.s1:    ld sp,0
        push af
        pop hl
        ld (r_af),hl
        ld a,(v_late)
        or a
        call nz,commit
        call mark
        ld a,(v_lines)
        rrca
        ld de,(budget + 2)                      ; minus the lines of the game's copy, at 228 T a line
        jr c,.w
        ld de,(budget + 6)                      ; at 224
.w:     ld hl,(v_debt)
        add hl,de
        bit 7,h
        jr z,.st
        ex de,hl
        ld hl,0
        or a
        sbc hl,de
.p_pad:  call waitl
        ld hl,0
.st:    ld a,h                                  ; never more than 512 lines: a count without an end turns negative after some minutes,
        cp 2                                    ; and the copy then waits 32,768 lines
        jr c,.cap
        ld hl,0x0200                            ; not-address: lines
.cap:   ld (v_debt),hl
        ld a,D_COPY
        jp back

; LD A,8 / SUB B, then the game puts the buffer on the screen through a mask: the figures of the list go through the same
h_dis:  call again
        ld a,(r_bc + 1)
        ld c,a
        ld a,8
        sub c
        push af
        pop hl
        ld (r_af),hl
        ld hl,(lv_fade)
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        add hl,a
        ld a,(hl)
.p_dis:  ld (v_mask),a
        ld c,a                                  ; the mask of each of a character row's eight lines
        ld hl,masks
        ld b,8
.m:     ld a,c
        cpl
        ld (hl),a
        inc l
        bit 0,b
        jr nz,.o
        rrc c
        rrc c
        rrc c
        jr .n
.o:     rlc c
        rlc c
.n:     djnz .m
        ld a,1
        ld (v_mask),a
        call compose
        call commit
        ld a,D_DIS
        jp back

; A scene that draws its list again without the game's clean ground (level 6: the lock) draws over what stands in the buffer. Are the
; figures' parts all the same as before, every dot of the old ones is written anew: the old notes go. Else they stay, as in the buffer
again:  ld iy,(v_seg)
        ld ix,notes
.o:     push ix                                 ; the next old part
        pop hl
        ld de,(v_seg)
        or a
        sbc hl,de
        jr z,.end
        ld de,ENT
        ld a,(ix+0)
        dec a
        jr z,.n
        add ix,de
        jr .o
.n:     call .part                              ; the next new one
        jp z,segment
        push ix
        pop hl
        push iy
        pop de
        ld b,7                                  ; not-address: bytes +1 to +7
.c:     inc hl
        inc de
        ld a,(de)
        cp (hl)
        jp nz,segment
        djnz .c
        ld de,ENT
        add ix,de
        add iy,de
        jr .o
.part:  push iy                                 ; Z = none
        pop hl
        ld de,(v_end)
        or a
        sbc hl,de
        ret z
        ld a,(iy+0)
        dec a
        jr z,.is
        ld de,ENT
        add iy,de
        jr .part
.is:    inc a
        ret
.end:   call .part
        jp nz,segment                           ; a new figure more
        ld hl,(v_seg)
        ld de,notes
        or a
        sbc hl,de
        jp z,segment                            ; nothing was noted before this copy's
        push hl
        add hl,de
        ex de,hl
        ld hl,(v_end)
        or a
        sbc hl,de
        ld b,h
        ld c,l
        ex de,hl
        ld de,notes
.p_move: ldir
        ld (v_end),de
        ld hl,(v_segn)                          ; L = old figures, H = old notes
        ld a,(v_nent)
        sub h
        ld (v_nent),a
        ld a,(v_nrec)
        sub l
        ld (v_nrec),a
        ld hl,(v_segr)
        ld bc,F_LEN
        add hl,bc
        ld de,figs
        pop bc                                  ; how far the notes went
.f:     push af
        push bc
        ld bc,8                                 ; not-address: a figure's bytes before its two pointers
        ldir
        pop bc
        call .ptr
        call .ptr
        pop af
        dec a
        jr nz,.f
        ex de,hl
        ld de,0 - F_LEN
        add hl,de
        ld (v_rec),hl
        jp segment
.ptr:   ld a,(hl)
        sub c
        ld (de),a
        inc hl
        inc de
        ld a,(hl)
        sbc a,b
        ld (de),a
        inc hl
        inc de
        ret

; the finished list into the sprites; the other half of the patterns is the hidden one now
commit: ld bc,0x303B                            ; not-address: port number
        xor a
        out (c),a
        ld hl,attrs
        ld bc,0x0057                            ; not-address: the sprite attribute port, 256 bytes
        otir
        ld b,NSPR * 5 - 256
        otir
        ld a,(v_half)
        xor NSPR
        ld (v_half),a
        ret

; ---------------------------------------------------------------- the figures of the list -> patterns and attributes
compose: ex af,af'
        push af
        ex af,af'
        ld hl,hidden
        ld de,attrs
        ld bc,NSPR * 5                          ; all hidden, each with its fifth byte (attribute 3 bit 6)
        ldir
        ld hl,attrs + NSPR * 5
        ld (v_at),hl
        ld a,(v_half)
        ld (v_pat),a
        ld a,NSPR
        ld (v_free),a
        xor a
        ld (v_fill),a
        ld hl,(v_end)
        ld (v_cur),hl
        ld a,(v_nrec)
        or a
        jr z,.none
        ld a,(v_mask)
        or a
        call nz,fill
        ld iy,(v_rec)
.f:     call pieces                             ; what covers it: every piece noted after its first part
        call figure
        ld de,0 - F_LEN
        add iy,de
        ld a,iyl
        cp (figs - F_LEN) & 255
        jr nz,.f
        nextreg 0x51,0xFF
        nextreg 0x54,4
        nextreg 0x55,5
        nextreg 0x56,0
        nextreg 0x57,1
.none:  ex af,af'
        pop af
        ex af,af'
        ret

; run the pieces between v_cur and the figure's first note that touch this figure or one drawn before it
pieces: ld l,(iy+8)
        ld h,(iy+9)
        ld (v_first),hl
.l:     ld hl,(v_cur)
        ld de,(v_first)
        or a
        sbc hl,de
        ret z
        ret c
        ld hl,(v_cur)
        ld de,0 - ENT
        add hl,de
        ld (v_cur),hl
        push hl
        pop ix
        ld a,(ix+0)
        dec a
        jr z,.l
        push iy
        ld de,0 - F_LEN
.r:     call touch
        jr nz,.hit
        add iy,de
        ld a,iyl
        cp (figs - F_LEN) & 255
        jr nz,.r
        pop iy
        jr .l
.hit:   pop iy
.p_cut:  call runpiece
        jr .l
; IX = piece, IY = figure: NZ = their boxes meet (an outline's dot round the figure)
touch:  ld a,(ix+2)                             ; column, 128 and more: left of the buffer
        ld b,a
        add a,(ix+4)
        add a,a
        jp m,.no
        ld c,a                                  ; behind it, half columns
        ld a,(iy+4)
        dec a
        cp c
        jr nc,.no
        ld a,b
        add a,a
        bit 7,b
        jr nz,.x
        cp (iy+5)
        jr z,.x
        jr nc,.no
.x:     ld a,(ix+3)
        dec a
        cp (iy+7)
        jr z,.y
        jr nc,.no
.y:     ld a,(ix+3)
        add a,(ix+5)
        jr c,.yes
        cp (iy+6)
        jr nc,.yes
.no:    xor a
        ret
.yes:   or 1
        ret

runpiece: ld a,(v_fill)
        or a
        call z,fill
        nextreg 0x54,PG_SHAD
        nextreg 0x55,5
        nextreg 0x56,0
        nextreg 0x57,PG_ZERO
        call .one
        nextreg 0x57,PG_ONES
.one:   ld a,(ix+0)
        cp 3
        jr z,.text
        ld hl,(lv_cell)
        ld a,(ix+2)
        ld (hl),a
        inc hl
        ld a,(ix+3)
        ld (hl),a
        ld hl,(lv_piece)
        ld (.c+1),hl
        push ix
        push iy
        ld a,(ix+1)
.c:     call 0
        pop iy
        pop ix
        ret
.text:  ld a,(ix+3)
        call bufline
        ld a,(ix+2)
        add hl,a
        ld de,28                                ; not-address: a buffer line
        ld b,8
.t:     ld (hl),0
        add hl,de
        djnz .t
        ret
; A = line -> HL = the buffer's address of it
bufline: ld d,a
        ld e,28                                 ; not-address: a buffer line
        mul d,e
        ld hl,BUF
        add hl,de
        ret
; the two pages: the figures' lines over zeros, over ones
fill:   ld a,1
        ld (v_fill),a
        push iy
        ld iy,figs
        ld a,(v_nrec)
        ld b,a
        ld de,BOTTOM << 8                       ; D = first line of the figures, E = behind the last
.m:     ld a,(iy+6)
        cp d
        jr nc,.m1
        ld d,a
.m1:    ld a,(iy+7)
        cp e
        jr c,.m2
        ld e,a
.m2:    push de
        ld de,F_LEN
        add iy,de
        pop de
        djnz .m
        pop iy
        dec d                                   ; the outline's lines
        inc e
        ld a,d
        cp TOP
        jr nc,.m3
        ld d,TOP
.m3:    ld a,e
        cp BOTTOM
        jr c,.m4
        ld e,BOTTOM
.m4:    ld a,e
        sub d
        ret c
        ret z
        ld (.n+1),a
        ld a,e
        call bufline
        ld (.e+1),hl
        nextreg 0x57,PG_ZERO
        ld de,0
        call .p
        nextreg 0x57,PG_ONES
        ld de,0xFFFF                            ; not-address: ones
.p:     ld (.s+1),sp
.e:     ld sp,0
.n:     ld b,0
.l:
        DUP 14                                  ; not-address: half a buffer line
        push de
        EDUP
        djnz .l
.s:     ld sp,0
        ret

; one figure: IY
figure: nextreg 0x56,PG_CANV
        ld a,(iy+7)                             ; lines with the outline's two and a tile's rest
        sub (iy+6)
        add a,18                                ; not-address: lines
        ld b,a
        ld l,0
        ld h,a
        srl h                                   ; lines * 32
        rr l
        srl h
        rr l
        srl h
        rr l
        ld de,CANVAS
        add hl,de
        ld (.s+1),sp
        ld sp,hl
        ld de,0
.z:
        DUP 16
        push de
        EDUP
        djnz .z
.s:     ld sp,0
        ld l,(iy+8)
        ld h,(iy+9)
.p:     push hl
        pop ix
        ld a,(ix+0)
        dec a
        call z,part
        ld bc,ENT
        push ix
        pop hl
        add hl,bc
        ld e,(iy+10)
        ld d,(iy+11)
        push hl
        or a
        sbc hl,de
        pop hl
        jr c,.p
        ld a,(v_nrec)
        dec a
.p_seam: call nz,seams
        ld a,(v_fill)
        or a
.p_cov:  call nz,cover
        jp upload

; A = a buffer line -> HL = the canvas's line for it
canline: sub (iy+6)
        inc a
        ld l,0
        ld h,a
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        ld a,h
        add a,CANVAS >> 8
        ld h,a
        ret
; A = half column -> A = the canvas byte of its first dot
canbyte: sub (iy+3)
        sub (iy+3)
        add a,a
        ret

; IX = a part -> its picture: slot 1, v_src, v_w, v_strip; B = its lines
picof:  ld a,(v_ipage)
        nextreg 0x51,a
        ld l,(ix+1)
        ld h,(ix+2)
        inc hl
        inc hl
        ld a,(hl)
        inc hl
        ld (v_w),a
        ld b,(hl)                               ; B = lines
        inc hl
        inc hl
        ld a,(hl)
        inc hl
        ld (v_page),a
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (v_src),de
        ld a,(v_page)
        nextreg 0x51,a
        ld a,b                                  ; a strip: 8 bytes a line, lines in sixteens
        add a,17                                ; not-address: two for the outline, rounded up
        and 0xF0
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld (v_strip),hl
        ret
; IX = a part: its picture onto the canvas
part:   call picof
        ld a,(ix+4)                             ; first line of the picture: its upper outline only when nothing is left out
        or a
        jr z,.top
        inc a
.top:   ld c,a
        ld a,(ix+4)
        add a,(ix+5)
        cp b
        jr c,.cut                               ; lines left out below: no lower outline
        inc a
.cut:   inc a
        sub c
        ld (v_rows),a
        ld a,(ix+7)                             ; the canvas line of it
        sub (ix+4)
        add a,c
        dec a
        call canline
        ld a,(ix+6)
        call canbyte
        dec a                                   ; the outline's two dots
        add a,l
        ld l,a
        ld (v_dst),hl
        ld hl,(v_src)
        ld a,c
        add a,a
        add a,a
        add hl,a
        add hl,a
        ld (v_src),hl
        ld a,(v_w)
        add a,a
        add a,a
        add a,2
        ld (v_left),a                           ; bytes a line: 4 a column and the margin's two
        push ix                                 ; the first part falls on a clean canvas: copied as it is
        pop hl
        ld a,l
        sub (iy+8)
        ld l,a
        ld a,h
        sbc a,(iy+9)
        or l
        ld (v_over1),a
        bit 0,(ix+3)
.p_turn: jp nz,.turned
.strip: ld a,(v_left)
        cp 8
        jr c,.n
        ld a,8
.n:     ld (.w+1),a
        ld b,a
        ld a,8
        sub b
        ld (.a1+2),a
        add a,24                                ; not-address: 32 less 8
        ld (.a2+2),a
        ld (.f2+2),a
        ld a,b
        add a,a                                 ; 8 less b of the LDIs are left out
        neg
        add a,16                                ; not-address: two bytes each
        ld (.f+1),a
        ld a,8
        sub b
        ld (.f1+2),a
        ld hl,(v_src)
        ld de,(v_dst)
        ld a,(v_over1)
        or a
        jr nz,.old
        ld a,(v_rows)
.f:     jr $+2
        DUP 8
        ldi
        EDUP
.f1:    add hl,0
.f2:    add de,0
        dec a
        jr nz,.f
        jr .done
.old:   ld a,(v_rows)
        ld c,a
.w:     ld b,0
.b:     ld a,(de)
        or a
        jr nz,.slow
        ld a,(hl)
        ld (de),a
.x:     inc hl
        inc e
        djnz .b
.a1:    add hl,0
.a2:    add de,0
        dec c
        jr nz,.w
.done:  ld hl,(v_dst)
        ld a,8
        add hl,a
        ld (v_dst),hl
        call next
        jp nz,.strip
        ret
.slow:  ld a,(hl)
        or a
        jr z,.x
        call merge
        jr .x
; the same from right to left
.turned: ld a,(v_left)
        dec a
        ld hl,(v_dst)
        add hl,a
        ld (v_dst),hl
.tstrip: ld a,(v_left)
        cp 8
        jr c,.tn
        ld a,8
.tn:    ld (.tw+1),a
        ld b,a
        ld a,8
        sub b
        ld (.t1+2),a
        ld a,b
        add a,32                                ; not-address: a canvas line
        ld (.t2+2),a
        ld (.g2+2),a
        ld a,8
        sub b
        ld (.g1+2),a
        ld h,a                                  ; six bytes each: 8 less b of them are left out
        add a,a
        add a,h
        add a,a
        ld (.g+1),a
        ld hl,(v_src)
        ld de,(v_dst)
        ld a,(v_rows)
        ld c,a
        ld a,(v_over1)
        or a
        jr nz,.tw
.g:     jr $+2
        DUP 8
        ld a,(hl)
        swapnib
        ld (de),a
        inc hl
        dec e
        EDUP
.g1:    add hl,0
.g2:    add de,0
        dec c
        jr nz,.g
        jr .tdone
.tw:    ld b,0
.tb:    ld a,(de)
        or a
        jr nz,.tslow
        ld a,(hl)
        swapnib
        ld (de),a
.tx:    inc hl
        dec e
        djnz .tb
.t1:    add hl,0
.t2:    add de,0
        dec c
        jr nz,.tw
.tdone: ld a,(v_dst)
        sub 8
        ld (v_dst),a
        call next
        jp nz,.tstrip
        ret
.tslow: ld a,(hl)
        or a
        jr z,.tx
        swapnib
        call merge
        jr .tx
; the next strip; Z = none
next:   ld hl,(v_src)
        ld de,(v_strip)
        add hl,de
        ld (v_src),hl
        ld a,(v_left)
        sub 8
        jr nc,.m
        xor a
.m:     ld (v_left),a
        or a
        ret
; A = two dots of the picture on the two at (DE): a solid dot wins, the outline only where nothing is
merge:  push hl
        push bc
        ld b,a
        ld h,solid >> 8
        ld l,a
        ld a,(hl)
        ld (.m+1),a
        ld a,(de)
        ld c,a
        xor b
.m:     and 0
        xor c                                   ; the picture's solid dots, else what was there
        ld c,a
        ld a,(hl)
        cpl
        and b                                   ; its outline dots
        jr z,.e
        ld h,some >> 8
        ld l,c
        ld b,a
        ld a,(hl)
        cpl
        and b
        or c
        ld c,a
.e:     ld a,c
        ld (de),a
        pop bc
        pop hl
        ret

; a record wider than the canvas is several figures: the outline of one goes where a part of its neighbour is solid
seams:  push iy
        pop hl
        ld de,0 - F_LEN
        add hl,de
        ld a,l
        cp (figs - F_LEN) & 255
        call nz,.one
        ld a,iyl
        ld hl,v_rec
        cp (hl)
        ret z                                   ; the last one
        push iy
        pop hl
        ld de,F_LEN
        add hl,de
.one:   ld a,(hl)
        cp (iy+0)
        ret nz
        inc hl
        ld a,(hl)
        cp (iy+1)
        ret nz
        ld de,7                                 ; not-address: to +8
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push de
        pop ix                                  ; its first note
        ld e,(hl)
        inc hl
        ld d,(hl)                               ; behind its last part
.n:     push de
        ld a,(ix+0)
        dec a
        call z,seam
        pop de
        ld bc,ENT
        add ix,bc
        push ix
        pop hl
        or a
        sbc hl,de
        jr c,.n
        ret
; IX = a part of the neighbour
seam:   ld a,(iy+7)                             ; lines both have, the outline's with them: C = first, B = count
        inc a
        sub (ix+7)
        ret c
        ret z
        cp (ix+5)
        jr c,.b
        ld a,(ix+5)
.b:     ld b,a
        ld a,(iy+6)
        dec a
        sub (ix+7)
        jr nc,.c
        xor a
.c:     ld c,a
        ld a,b
        sub c
        ret c
        ret z
        ld b,a
        push bc
        call picof
        ld a,(ix+6)                             ; canvas bytes both have, 128 more: E = first, D = behind the last
        call canbyte
        add a,0x80                              ; not-address: signed
        ld (.q+1),a
        ld c,a
        ld a,(v_w)
        add a,a
        add a,a
        ld (.w+1),a
        add a,c
        ld d,a
        ld a,(iy+4)
        call canbyte
        add a,0x7F                              ; not-address: signed, less 1
        cp c
        jr nc,.e
        ld a,c
.e:     ld e,a
        ld a,(iy+5)
        call canbyte
        add a,0x81                              ; not-address: signed, and 1
        cp d
        jr nc,.d
        ld d,a
.d:     pop bc
.col:   ld a,e
        cp d
        ret nc
        push de
        push bc
.q:     sub 0                                   ; the byte in its line ...
        bit 0,(ix+3)
        ld hl,0                                 ; two NOPs
        jr z,.up
        ld l,a
.w:     ld a,0
        sub l
        ld hl,0x23ED                            ; not-address: swapnib
        dec a
.up:    inc a                                   ; ... behind the margin's; from the other end when turned
        ld (.sw),hl
        ld c,a
        and 7
        ld l,a
        ld h,0
        ld de,(v_src)
        add hl,de
        ld de,(v_strip)
        srl c
        srl c
        srl c
        jr z,.s1
.s:     add hl,de
        dec c
        jr nz,.s
.s1:    pop bc
        push bc
        ld a,(ix+4)                             ; its first line there, behind the outline's
        inc a
        add a,c
        ld e,a
        ld d,0
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,de
        ex de,hl                                ; DE = the picture's byte
        ld a,(ix+7)
        add a,c
        call canline
        pop bc
        ex (sp),hl
        ld a,l
        ex (sp),hl
        sub 0x80                                ; not-address: signed
        add a,l
        ld l,a
        push bc
.r:     push bc
        ld a,(de)
.sw:    nop
        nop
        ld c,a
        ld b,solid >> 8
        ld a,(bc)
        or a
        jr z,.k
        push de
        ld e,a
        ld a,(hl)
        ld c,a
        ld a,(bc)
        cpl
        and e
        cpl
        and c
        ld (hl),a
        pop de
.k:     ld a,32                                 ; not-address: a canvas line
        add hl,a
        ld a,8
        add de,a
        pop bc
        djnz .r
        pop bc
        pop de
        inc e
        jr .col

; what the pieces cover, and what the dissolve leaves out, off the canvas
cover:  nextreg 0x57,PG_ZERO
        nextreg 0x55,PG_ONES
        ld a,(iy+6)
        cp TOP + 1
        jr nc,.t
        ld a,TOP + 1
.t:     dec a
        ld b,a                                  ; B = line
        ld a,(iy+7)
        inc a
        cp BOTTOM
        jr c,.u
        ld a,BOTTOM
.u:     sub b
        ret z
        ret c
        ld c,a                                  ; C = lines
        ld a,b
        call canline
        ld a,(iy+3)
        ld (.cx+1),a
        bit 7,a
        jr z,.v
        xor a
        ld (.cx+1),a
        ld a,l
        add a,4
        ld l,a
.v:     ld (v_dst),hl
        ld a,(iy+5)
        inc a
        srl a
        inc a
        ld hl,.cx+1
        sub (hl)                                ; cells
        cp 9
        jr c,.c8
        ld a,8
.c8:    neg
        add a,8
        ld e,a
        ld d,(.c1 - .c0) / 8
        mul d,e
        ld a,e
        ld (.cn+1),a
.line:  push bc
        ld a,(v_mask)
        or a
        ld a,0xFF                               ; not-address: nothing is left out
        jr z,.nm
        ld a,b
        and 7
        or masks & 255
        ld l,a
        ld h,masks >> 8
        ld a,(hl)
        cpl
.nm:    ld ixl,a
        ld a,b
        call bufline
.cx:    ld a,0
        add hl,a
        ld b,h
        ld c,l
        res 6,b                                 ; the same place at slot 5
        ld de,(v_dst)
.cn:    jr $+2
.c0:
        DUP 8                                   ; not-address: cells, the first ones left out
        ld a,(bc)
        xor (hl)
        and ixl
        inc a
        call nz,.some
        add de,4                                ; not-address: canvas bytes a cell
        inc hl
        inc bc
        EDUP
.c1:
        ld hl,(v_dst)
        ld a,32                                 ; not-address: a canvas line
        add hl,a
        ld (v_dst),hl
        pop bc
        inc b
        dec c
        jp nz,.line
        ret
; -A = the covered dots
.some:  neg
        push hl
        push bc
        push de
        ld c,a
        swapnib
        and 15
        add a,a
        ld l,a
        ld h,wide >> 8
        call .two
        ld a,c
        and 15
        add a,a
        ld l,a
        call .two
        pop de
        pop bc
        pop hl
        ret
.two:   ld a,(de)
        and (hl)
        ld (de),a
        inc e
        inc l
        ld a,(de)
        and (hl)
        ld (de),a
        inc e
        ret

; the canvas -> patterns of the hidden half, attributes; clipped to the window
upload: ld a,(iy+6)
        cp TOP + 1
        jr nc,.a
        ld a,TOP + 1
.a:     dec a
        ld (v_y),a
        ld a,(iy+7)
        inc a
        cp BOTTOM + 1
        jr c,.b
        ld a,BOTTOM                             ; lines below the window: off
        call canline
        ld b,l
        ld c,0
        ld de,32 * 16                           ; not-address: a tile's lines
.zb:    ld (hl),c
        inc hl
        dec de
        ld a,d
        or e
        jr nz,.zb
        ld a,BOTTOM
.b:     ld (v_yend),a
        ld a,(iy+5)                             ; right end
        call canbyte
        inc a
        ld (v_xend),a
        ld a,56                                 ; not-address: half columns: the window's right edge
        call canbyte
        ld b,a
        ld a,(iy+5)
        cp 56                                   ; not-address
        jr c,.c
        ld a,b
        ld (v_xend),a
        or a
        ret m
        call trim
.c:     ld a,(iy+4)
        call canbyte
        dec a
        ld (v_x),a
        ld a,(iy+4)
        cp 9                                    ; not-address: half columns: the window's left edge and the outline
        jr nc,.d
        ld a,8                                  ; not-address
        call canbyte
        ld (v_x),a
.d:     ld a,(v_y)
        ld hl,v_yend
        cp (hl)
        ret nc
.row:   ld a,(v_x)
.col:   ld (v_cx),a
        ld hl,v_xend
        cp (hl)
        jr nc,.nr
        call tile
        ld a,(v_cx)
        add a,8
        jr .col
.nr:    ld a,(v_y)
        add a,16
        ld (v_y),a
        ld hl,v_yend
        cp (hl)
        jr c,.row
        ret
; B = first canvas byte right of the window: off, on every line
trim:   ld a,(iy+6)
        dec a
        call canline
        ld a,(iy+7)
        sub (iy+6)
        add a,2
        ld c,a
        ld a,b                                  ; two bytes a canvas byte: B of them are left out
        add a,a
        ld (.j+1),a
        ld a,l
        and 0xE0                                ; not-address: a canvas line's low bits
        or b
        ld l,a
        ld de,32                                ; not-address: a canvas line
        ld a,c
        ld c,0
.l:     push hl
.j:     jr $+2
        DUP 31                                  ; not-address: a canvas line less one
        ld (hl),c
        inc l
        EDUP
        ld (hl),c
        pop hl
        add hl,de
        dec a
        jr nz,.l
        ret

tile:   ld a,(v_y)
        call canline
        ld a,(v_cx)
        add a,l
        ld l,a
        ld (v_src),hl
        ld de,25                                ; not-address: 32 less 7
        ld c,16
.e:     xor a
        DUP 7
        or (hl)
        inc l
        EDUP
        or (hl)
        jr nz,.some
        add hl,de
        dec c
        jr nz,.e
        ret                                     ; nothing in it
.some:  ld a,(v_free)
        or a
        jr z,.full
        dec a
        ld (v_free),a
        ld a,(v_pat)
        ld e,a
        inc a
        ld (v_pat),a
        ld a,e
        srl a
        jr nc,.lo
        or 0x80
.lo:    ld bc,0x303B                            ; not-address: port number
        out (c),a
        ld a,e
        ld (v_num),a
        ld hl,(v_src)
        ld de,24                                ; not-address: 32 less 8
        ld a,16
        ld c,0x5B
.o:
        DUP 8
        outi
        EDUP
        add hl,de
        dec a
        jr nz,.o
        ld hl,(v_at)
        ld a,(v_num)
        ld c,a
        and 1
        rrca
        rrca
        or 0x80
        dec hl
        ld (hl),a
        ld a,c
        srl a
        or 0xC0
        dec hl
        ld (hl),a
        ld a,(iy+2)
        swapnib
        dec hl
        ld (hl),a
        ld a,(v_y)
.p_y:    sub TOP - 32
        dec hl
        ld (hl),a
        ld a,(iy+3)
        add a,a
        add a,a
        ld b,a
        ld a,(v_cx)
        add a,b
        add a,a
        dec hl
        ld (hl),a
        ld (v_at),hl
        ret
.full:  ld a,1
        ld (v_over),a
        ret

; ---------------------------------------------------------------- the tape: ROM 0x0556 (load: A flag, IX place, DE length)
tape:   HLIB_SPEED_IN v_speed
        ld (v_sp),sp
        ld sp,HSTACK
        push de
        or a
        jr nz,.data
        ld a,(t_head)                           ; a header asked for again: that block was not wanted
        or a
        call nz,.nextb
        ld a,1
        ld (t_head),a
        ld a,(t_next)
        dec a
        ld e,a
        ld d,17
        mul d,e
        ld hl,headers
        add hl,de
        push ix
        pop de
        ld bc,17
        ldir
        jr .end
.data:  ld a,(t_next)
        ld c,a
        dec a
        ld b,a
        add a,a
        add a,a
        add a,b
        add a,PG_TAPE
        ld de,LOADTO
        ld b,4
.pg:    nextreg 0x51,a
        push af
        push bc
        ld hl,SLOT1
        ld bc,0x2000                            ; not-address: a page
        ldir
        pop bc
        pop af
        inc a
        djnz .pg
        nextreg 0x51,a
        ld hl,SLOT1
        ld bc,LOADLEN - 0x8000                  ; not-address: four pages
        ldir
        xor a
        ld (t_head),a
        ld (v_ready),a
        call empty
        ld a,(t_next)
        call setlevel
        dec c
        call z,patch
        xor a
        ld (v_mask),a
        call compose                            ; an empty list: no sprite stays
        call commit
        call .nextb
.end:   pop de
        add ix,de
        nextreg 0x51,0xFF
        ld sp,(v_sp)
        HLIB_SPEED_OUT v_speed
        ld bc,0
        ld de,0
        ld hl,0
        xor a
        scf
        jp leave
.nextb: ld a,(t_next)
        inc a
.p_last: cp 7                                   ; the build puts the number of levels + 1 here
        jr c,.k
        ld a,1
.k:     ld (t_next),a
        ret
; the level's sites: address, count, bytes; then the 36 changes
patch:  nextreg 0x51,PG_TAB
        ld a,(v_level)
        add a,((SLOT1 + 0x1000) >> 8) - 1
        ld h,a
        ld l,LVLEN
.s:     ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,d
        or a
        jr z,.d
        ld c,(hl)
        inc hl
        ld b,0
        ldir
        jr .s
.d:     nextreg 0x51,0xFF
        jp toggle

headers: ds 17 * 6                              ; the tape's own
t_head: db 0
t_next: db 2                                    ; the block the tape stands at: level 1 is loaded

v_ready: db 0
v_level: db 1
v_ipage: db 0
v_idx:  dw 0
v_sp:   dw 0
v_r:    ds 3
v_speed: db 0
v_line: dw 0
v_lines: dw 0                                   ; lines a frame, measured by the set-up
v_debt: dw 0
; the game's own time, which the hooks give back, for 228 and for 224 T a line: lines a turn of its wait (in 256ths), minus the lines of a copy.
; Both with the ULA's waits, which the original has there; the values are the game's own (the engine's Game), put in by the build
budget: ds 8
v_took: db 0                                    ; half the T this hook takes outside its marks
v_part: dw 0                                    ; T of less than a line
v_ret:  dw 0
v_nrec: db 0
v_nent: db 0
v_end:  dw notes
v_rec:  dw figs - F_LEN
v_over: db 0                                    ; 1: a list was full; 1: a picture not in the list
v_miss: db 0
v_late: db 0                                    ; 1: the sprites change behind the copy
v_seg:  dw notes                                ; the first note, the last figure, how many before the last copy
v_segr: dw figs - F_LEN
v_segn: dw 0
v_want: dw 0
v_hdr:  dw 0
v_w:    db 0
v_planes: db 0
v_page: db 0
v_rows: db 0
v_left: db 0
v_over1: db 0                                   ; 0: the figure's first part
v_src:  dw 0
v_dst:  dw 0
v_strip: dw 0
v_mask: db 0
v_fill: db 0
v_cur:  dw 0
v_first: dw 0
v_half: db 0
v_pat:  db 0
v_num:  db 0
v_free: db 0
v_at:   dw 0
v_y:    db 0
v_yend: db 0
v_x:    db 0
v_xend: db 0
v_cx:   db 0
        ds 1
figs    EQU $                                   ; not-address
        ds MOSTREC * F_LEN
        ALIGN 256
solid:  ds 256                                  ; filled by the build: F where a dot is solid
some:   ds 256                                  ; F where there is one
wide:   ds 32                                   ; four covered dots -> two bytes that keep the others
masks:  ds 32
notes:  ds MOSTENT * ENT
hidden: db 0,0,0,0x40,0                         ; right before the table: the fill starts here
attrs:  ds NSPR * 5
code_end:
        ASSERT $ <= HSTACK - 0x100              ; not-address

        ORG SETUP_ORG
setup:  nextreg 0x15,0x00
        nextreg 0x4B,0                          ; entry 0 of each sixteen: see-through
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,colours
        ld b,0                                  ; 256 entries
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x43,0x00
        xor a
        ld b,128                                ; not-address: sprites
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
        nextreg 0x1C,2
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01                       ; sprites on, the higher number in front
; lines a frame: the highest line's number and 1
        ld de,0
.f:     call .line
        ld a,h
        or a
        jr z,.f                                 ; into the second half
.g:     ex de,hl
        call .line
        ld a,h
        or a
        jr nz,.g                                ; DE = the last line before the first
        inc de
        nextreg 0x51,PG_HOOK
        ld (v_lines + SLOT1),de
        nextreg 0x51,0xFF
        ret
.line:  ld bc,0x243B                            ; not-address: port number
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
        ld a,l
        cp 2
        jr c,.line                              ; at a change of the high half: again
        ret
colours: ds 256                                 ; stored by the build
setup_end:

        SAVEBIN "ln2_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "ln2_code.bin",code,code_end-code
        SAVEBIN "ln2_setup.bin",SETUP_ORG,setup_end-SETUP_ORG
