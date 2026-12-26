; Smooth scrolling, shared: the view of a game that scrolls in coarse steps glides one frame at a time between them. How to use it:
; docs/ENGINE_TEMPLATES.md; checked by nexclash/glidecheck.py; smallest user: glide_selftest.asm.
; At a step the new picture is put back by its pixels (and what was left of the step before) with the ULA scroll register, Layer 2's
; (DEFINE GL_LAYER2) and the sprites' places, and runs to its place in the frames of a step. The Copper keeps the time, interrupts on or
; off: one list holds the sprites and every frame of the glide. A frame: line GL_BANDB, behind the view: scroll 0 (a panel stands
; still) and the sprites' places for the next frame; line GL_BANDT, before the view: the scroll. Its last move there is a number in
; NextReg 0x7F: how many frames have been shown. The list on show runs on while the next one is made, and stops only for the upload.
; The hero has an offset of his own: what he moved on the screen. All runs at 28 MHz with the state page in slot 0.
;
; Options, assembled only if the game defines them:
;   GL_HALF     the offsets run in half pixels (NextReg 0x68 bit 2; GL_NR68: its other bits, the game's): for steps that do not divide into
;               whole pixels, as 4 in 5 frames. The game still counts in pixels. Sprites and Layer 2 have whole pixels: the half rounds down
;   GL_OWN      1-31: so many figures glide by their own way over the scenery, each with a number from 1 (gl_own). GL_OWS: 192 bytes at the
;               start of a page; GL_FAR: a longer way over the scenery is a jump, he goes with the view. A figure that moves while the
;               view stands glides too if the game calls gl_step with C = 0 then
;
; First glide_setup.asm (the macros), then the game sets, then includes this file where the code goes:
;   GL_STATE    25 bytes of state (GL_OWN: 27), page offset; GL_CBUF 2K, the list being made; GL_RXL 512, page-aligned: the list's sprites
;   GL_N, GL_NSHOW, GL_PEND, GL_NPEND: bytes: sprites in the list being made; on show; 1: a list waits; sprites in that one
;   GL_MARK     128 bytes in one page, a pattern slot each: bit 0 on show, bit 1 in the list that waits, bit 2 in the one being made
;   GL_BANDT, GL_BANDB: the line before the view, its last line; GL_NMIN: frames of a glide, 2-11 (more if the last step took more)
;   GL_EDGE     the most pixels the view may stand beside its place: what the edge hides
;   GL_HERO_MAX, GL_HERO_SWING: pixels: a longer move of his is a jump of another kind (he goes with the view), one as short is none
;   GL_LINE     a routine: the beam's line in A, bit 8 in bit 0 of D; BC lost. GL_AGAIN: where the game lays its sprites, after gl_begin
; and the macros (each may be empty unless it says so):
;   GL_HERO_AT  code of a routine: HL = twice his place, CY = known; may lose A, B, DE; with no hero: or a, ret
;   GL_IS_HERO  HL = a figure: to gl_whose.w if it goes with the view (no hero: jr gl_whose.w); A lost
;   GL_GOES     the new list goes up now; GL_SHOWN: the one that waited is on show; GL_WAITS: the new one waits. A lost
;   GL_PAY, GL_COST: the time account, for the frames after the first and for the list; AF, B, HL lost
;   GL_STEP_IN  the state page into slot 0, C kept, A = Layer 2's scroll at rest; the leaving column kept (GL_KEEP); GL_STEP_OUT: back
; The game calls: gl_step at a step, behind the view, before its copy; gl_cut at a new place or a black view; for a list: push ix,
; gl_begin, its sprites (gl_whose or gl_own for a figure, gl_place and gl_note for a sprite, patterns by GL_MARK), jp gl_tail. gl_on: the option.
G_BASE  EQU GL_STATE + 0                        ; the first number of the list on show
G_KB    EQU GL_STATE + 1                        ; frames shown since the last step when it was made
G_FIRED EQU GL_STATE + 2                        ; 1: its sprites were written
G_K     EQU GL_STATE + 3                        ; frames shown since the last step, 0-GL_KMAX
G_NG    EQU GL_STATE + 4                        ; frames the glide takes
G_GR    EQU GL_STATE + 5                        ; the view's way at the step, pixels, signed (+: it is right of its place)
G_GP    EQU GL_STATE + 6                        ; the hero's
G_NEWP  EQU GL_STATE + 7                        ; 1: a step, the hero's way is not known yet
G_CP    EQU GL_STATE + 8                        ; what was left of the hero's
G_OSV   EQU GL_STATE + 9                        ; 1: G_OSUM holds
G_OSUM  EQU GL_STATE + 10                       ; twice the hero's place before the step (word)
G_OW    EQU GL_STATE + 12                       ; this frame's offset: the view's, the hero's
G_OP    EQU GL_STATE + 13                       ; the same, the hero's
G_OF    EQU GL_STATE + 14                       ; the one of the figure being made
G_L2B   EQU GL_STATE + 15                       ; Layer 2's scroll at rest
G_NB    EQU GL_STATE + 16                       ; the new list's first number
G_LEN   EQU GL_STATE + 17                       ; its length up to the HALT (word)
G_J     EQU GL_STATE + 19                       ; the frame being made
G_XF    EQU GL_STATE + 20                       ; a sprite's X at rest (word)
G_GRP   EQU GL_STATE + 22                       ; 0xFF: the hero
G_SW    EQU GL_STATE + 23                       ; the offsets the sprites have at that point of the list
G_SP    EQU GL_STATE + 24                       ; the same, the hero's
        IFDEF GL_OWN
G_CHG   EQU GL_STATE + 25                       ; 1: a figure's own offset is another one than in the frame before
G_ST    EQU GL_STATE + 26                       ; the view's step, pixels, till the figures' ways are known
        ASSERT GL_OWN >= 1 && GL_OWN < 32 && (GL_OWS & 255) == 0 && GL_EDGE + 2 * GL_FAR < 32
        ENDIF
        IFDEF GL_HALF
GL_U    EQU 2                                   ; units a pixel: every offset and way counts in them
        ELSE
GL_U    EQU 1
        ENDIF
GL_KMAX EQU 12                                  ; not-address: frames counted after a step (the rows of gl_share)
GL_COPH EQU 0x80 | (40 << 1)                    ; WAIT, behind the picture's right edge
        ASSERT GL_NMIN >= 2 && GL_NMIN < GL_KMAX && (GL_RXL & 255) == 0

; The view at rest
        MACRO GL_REST
        COP 0x26
        COP 0
        IFDEF GL_HALF
        COP 0x68
        COP GL_NR68
        ENDIF
        ENDM

; -> A = frames shown since the last step (G_K), G_FIRED. BC lost
gl_k:   ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x7F
        out (c),a
        inc b
        in a,(c)
        ld b,a
        ld a,(G_BASE)
        neg
        add a,b                                 ; the list's frames
        ld b,1
        cp 64
        jr c,.f
        xor a                                   ; an older number: not begun yet
        ld b,a
.f:     ld c,a
        ld a,b
        ld (G_FIRED),a
        ld a,(G_KB)
        add a,c
        cp GL_KMAX
        jr c,.k
        ld a,GL_KMAX
.k:     ld (G_K),a
        ret

; A = the way, C = the frame -> A = what is left of it, signed. B, DE, HL lost
gl_rem: or a
        ret z
        ld b,a
        ld a,c
        or a
        ld a,b
        ret z
        or a
        jp p,.p
        neg
.p:     ld d,a
        ld a,(G_NG)
        sub GL_NMIN
        ld e,a
        add a,a
        add a,e
        add a,a
        add a,a                                 ; 12 a row
        add a,c
        ld hl,gl_share
        add hl,a
        ld e,(hl)
        mul d,e
        ld a,e
        add a,a
        ld a,d
        adc a,0
        bit 7,b
        ret z
        neg
        ret
; 256 (N - k) / N, rounded, for k = 0-11 (0: not used), N = GL_NMIN to 11, 12 a row; k = 12: nothing left (gl_offs)
gl_share:
GL_N_   = GL_NMIN
        DUP GL_KMAX - GL_NMIN
        DB 0
GL_K_   = 1
        DUP GL_KMAX - 1
        IF GL_K_ < GL_N_
        DB (512 * (GL_N_ - GL_K_) + GL_N_) / (2 * GL_N_)
        ELSE
        DB 0
        ENDIF
GL_K_   = GL_K_ + 1
        EDUP
GL_N_   = GL_N_ + 1
        EDUP

; The player's option (data only): 0, so no way is ever set and all stands at rest: the game's own steps
gl_on:  DB 0xFF

; C = a frame -> G_OW, G_OP. AF, B, DE, HL lost
        IFDEF GL_OWN
gl_offs: call gl_offv
        jp gl_ownf
gl_offv: xor a
        ELSE
gl_offs: xor a
        ENDIF
        ld (G_OW),a
        ld (G_OP),a
        ld a,c
        cp GL_KMAX
        ret nc
        ld a,(G_GR)
        call gl_rem
        ld (G_OW),a
        ld a,(G_GP)
        call gl_rem
        ld (G_OP),a
        ret

; HL = twice the hero's place on the screen, CY = it is known (the game's). A, B, DE lost
gl_hero:
        GL_HERO_AT

; The hero's way at a step: what he moved on the screen, and what was left; a jump of another kind goes with the view.
gl_way:
        xor a
        ld (G_NEWP),a
        call gl_hero
        jr nc,.w
        ld a,(G_OSV)
        or a
        jr z,.w
        ex de,hl
        ld hl,(G_OSUM)
        or a
        sbc hl,de
        ld a,h                                  ; twice the way
        or a
        ld a,l
        jr z,.pos
        inc h
        jr nz,.w
        neg
.pos:   cp 2 * GL_HERO_MAX + 1
        jr nc,.w
        IFNDEF GL_HALF
        sra l
        ENDIF
        ld a,l
        add a,GL_U * GL_HERO_SWING
        cp 2 * GL_U * GL_HERO_SWING + 1                ; so little: he keeps his place, this is his drawing's own swing
        ld a,l
        jr nc,.c
        xor a
.c:     ld hl,G_CP
        add a,(hl)
        jr .s
.w:     ld a,(G_GR)
.s:     ld hl,gl_on
        and (hl)
        ld (G_GP),a
        ret

; Before a list: the offsets of its first frame, the buffer. A = 0 on return
gl_begin:
        ld a,(G_NEWP)
        or a
        IFDEF GL_OWN
        push af
        call z,gl_ownl
        pop af
        ENDIF
        call nz,gl_way
gl_again:
        call gl_k
        inc a
        ld (G_J),a
        ld c,a
        call gl_offs
        ld ix,GL_CBUF
        COP GL_COPH
        COP GL_BANDB
        GL_REST
        COP 0x34
        COP 0
        xor a
        ld (GL_N),a
        ret

; -> A = the most sprites that can be on show when the new list comes. HL lost
gl_most: ld a,(GL_PEND)
        or a
        ld a,(GL_NSHOW)
        ret z
        ld hl,GL_NPEND
        cp (hl)
        ret nc
        ld a,(hl)
        ret

; HL = a figure in the game's own form: whose offset its sprites get. A lost
gl_whose:
        push bc
        ld bc,(G_OW)                            ; C the view's, B the hero's
        GL_IS_HERO                              ; jumps to gl_whose.w if it is not the hero's (or to gl_whose.p, or runs on)
.p:     ld c,b
        ld a,0xFF
        jr .s
.w:     xor a
.s:     ld (G_GRP),a
        ld a,c
        ld (G_OF),a
        pop bc
        ret

; HL = a sprite's X - 0 (sprite places) -> CY = it can be seen in this glide: C = X low, A = X bit 8, of the list's first frame. HL lost
gl_place:
        IFDEF GL_OWN
        ld (G_XF),hl                            ; seen at rest or in the list's first frame; what lies between needs no look
        push bc
        push hl
        ld a,(G_OF)
        IFDEF GL_HALF
        sra a
        ENDIF
        ld c,a
        rla
        sbc a,a
        ld b,a
        add hl,bc
        call .in
        jr c,.y
        ex (sp),hl
        call .in
        ex (sp),hl
.y:     pop bc
        pop bc
        ret nc
        ld c,l
        ld a,h
        and 1
        scf
        ret
.in:    push hl
        push de
        add hl,-17
        ld de,271                               ; not-address: 17 to 287: a part of 16 pixels is in the picture
        or a
        sbc hl,de
        pop de
        pop hl
        ret
        ELSE
        add hl,-8
        ld a,h
        or a
        jr z,.v
        dec a
        ret nz                                  ; (NC: from the OR)
        ld a,l
        cp 32
        ret nc
.v:     add hl,8
        ld (G_XF),hl
        push bc
        ld a,(G_OF)
        IFDEF GL_HALF
        sra a
        ENDIF
        ld c,a
        rla
        sbc a,a
        ld b,a
        add hl,bc
        pop bc
        ld c,l
        ld a,h
        and 1
        scf
        ret
        ENDIF

        IFDEF GL_OWN
; A figure's numbers in the page GL_OWS, his own number added: his offset over the scenery now; his way; what was left of it at the step;
; his place in the last list (low, high); 1: he is in the list being made, 4: in the last one, 2: a step since then, his way is not known yet
GO_WAY  EQU 32
GO_LEFT EQU 64
GO_X    EQU 96
GO_IS   EQU 160

; Instead of gl_whose: A = the figure's number, HL = his place at rest (as for gl_place, the same point of him in every picture): his
; sprites get the view's offset and his own. Once a list. AF lost
gl_own: push bc
        push de
        push hl
        ex de,hl
        ld (G_GRP),a
        ld c,a
        ld h,high GL_OWS
        add a,GO_IS
        ld l,a
        ld a,(hl)
        or a
        jr z,.set                               ; he is new: no way of his own
        and 2
        jr z,.keep
        ld a,c
        add a,GO_X
        ld l,a
        ld b,(hl)
        add a,32
        ld l,a
        ld h,(hl)
        ld l,b
        or a
        sbc hl,de                               ; his way on the screen
        ld a,(G_ST)
        ld e,a
        rla
        sbc a,a
        ld d,a
        or a
        sbc hl,de                               ; less the view's: his way over the scenery
        add hl,GL_FAR
        ld a,h
        or a
        ld a,0
        jr nz,.set
        ld a,l
        cp 2 * GL_FAR + 1
        ld a,0
        jr nc,.set
        ld a,l
        sub GL_FAR
        IFDEF GL_HALF
        add a,a
        ENDIF
        ld b,a
        ld h,high GL_OWS
        ld a,c
        add a,GO_LEFT
        ld l,a
        ld a,b
        add a,(hl)
        jp m,.neg
        cp GL_OWM + 1
        jr c,.on
        ld a,GL_OWM
        jr .on
.neg:   cp -GL_OWM
        jr nc,.on
        ld a,-GL_OWM
.on:    ld hl,gl_on
        and (hl)
.set:   ld b,a
        ld h,high GL_OWS
        ld a,c
        add a,GO_WAY
        ld l,a
        ld (hl),b
        push bc
        ld a,(G_J)
        ld c,a
        ld a,b
        call gl_owna
        pop bc
        ld h,high GL_OWS
        ld l,c
        ld (hl),a
.keep:  pop de
        push de
        ld h,high GL_OWS
        ld a,c
        add a,GO_X
        ld l,a
        ld (hl),e
        add a,32
        ld l,a
        ld (hl),d
        add a,32
        ld l,a
        ld (hl),1
        ld l,c
        ld a,(G_OW)
        add a,(hl)
        ld (G_OF),a
        pop hl
        pop de
        pop bc
        ret
GL_OWM  EQU 2 * GL_U * GL_FAR

; A = a way, C = a frame -> A = what is left. B, DE, HL lost
gl_owna: ld b,a
        ld a,c
        cp GL_KMAX
        ld a,b
        jp c,gl_rem
        xor a
        ret

; C = a frame: every figure's own offset in it; G_CHG. AF, B, DE, HL lost
gl_ownf: xor a
        ld (G_CHG),a
        ld hl,GL_OWS + 1
        ld b,GL_OWN
.f:     push bc
        push hl
        set 5,l                                 ; GO_WAY
        ld a,(hl)
        or a
        call nz,gl_owna
        pop hl
        cp (hl)
        jr z,.s
        ld (hl),a
        ld a,1
        ld (G_CHG),a
.s:     inc l
        pop bc
        djnz .f
        ret

; A new list, no step before it: who was in the last one. AF, B, HL lost
gl_ownl: ld hl,GL_OWS + GO_IS + 1
        ld b,GL_OWN
.f:     ld a,(hl)
        and 1
        add a,a
        add a,a
        ld (hl),a
        inc l
        djnz .f
        ret

; A step: what is left of the figures' own ways; who was not in the last list is forgotten. AF, BC, HL lost
gl_owns: ld a,(G_NEWP)                           ; two steps and no list between them: the ways count from the first
        or a
        ret nz
        ld hl,GL_OWS + 1
        ld b,GL_OWN
.f:     ld c,(hl)
        ld a,l
        add a,GO_WAY
        ld l,a
        ld (hl),0
        add a,GO_LEFT - GO_WAY
        ld l,a
        ld (hl),c
        add a,GO_IS - GO_LEFT
        ld l,a
        ld a,(hl)
        and 1
        add a,a
        ld (hl),a
        ld a,l
        sub GO_IS - 1
        ld l,a
        djnz .f
        ret
        ENDIF

; the sprite just counted in GL_N, D = its attribute 3 without X bit 8: noted for the frames to come. AF, HL lost
gl_note: push de
        ld a,(GL_N)
        dec a
        ld l,a
        ld h,high GL_RXL
        ld de,(G_XF)
        ld (hl),e
        set 7,l
        ld (hl),d
        inc h
        ld a,(G_GRP)
        ld (hl),a
        res 7,l
        pop de
        ld (hl),d
        ret

; The list's first part is made (G_J: its frame). Its number, that frame's scroll; up with it; then the frames after it, while the
; Copper runs. Ends the
; game's own routine that made the list (IX and the return address on the stack).
gl_tail:
        ld hl,(G_OW)
        ld (G_SW),hl
        ld a,(G_FIRED)
        ld b,a
        ld a,(G_BASE)
        inc b
        djnz .nb
        jr .sb
.nb:    add a,32
.sb:    ld (G_NB),a
        COP 0x7F
        COPA
        ld a,(G_J)
        cp GL_KMAX + 1
        jr nc,.last
        call gl_band
        call gl_len                             ; the first part ends with the words the second begins with: the Copper waits there for
        COP GL_COPH                                ; line GL_BANDB, not at a HALT, should the second come after GL_BANDT
        COP GL_BANDB
        GL_REST
        COP 0xFF
        COP 0xFF
        jr .g
.last:  call gl_close
.g:     call GL_LINE                               ; not while an event of the list on show is near: the upload takes up to 5 lines
        bit 0,d
        jr nz,.go
        cp GL_BANDT - 7
        jr c,.go
        cp GL_BANDT + 1
        jr c,.g
        cp GL_BANDB - 1
        jr c,.go
        cp GL_BANDB + 3
        jr c,.g
.go:    ld hl,(G_K)                             ; a frame has gone by, or its sprites have come: once more
        ld h,0
        ld a,(G_FIRED)
        ld h,a
        push hl
        call gl_k
        pop hl
        cp l
        jr nz,.no
        ld a,(G_FIRED)
        cp h
        jr z,.up
.no:    ld hl,GL_MARK                              ; nothing is in the new list yet
        ld b,128
.m:     res 2,(hl)
        inc l
        djnz .m
        call gl_again
        jp GL_AGAIN
.up:    GL_GOES
        nextreg 0x62,0
        nextreg 0x61,0
        call gl_upload
        call gl_start
        ld a,(G_FIRED)                          ; the slots: bit 0 on show, bit 1 in this list
        ld c,a
        ld a,(GL_PEND)
        and c
        ld c,a
        ld hl,GL_MARK
        ld b,128
.s:     ld a,(hl)
        bit 0,c
        jr z,.o
        rra                                     ; what waited is on show now
        jr .n
.o:     and 5
        ld e,a
        rra
        and 2
        ld d,a
        ld a,e
        and 1
        or d
        jr .p
.n:     and 3
.p:     ld (hl),a
        inc l
        djnz .s
        bit 0,c
        jr z,.k
        ld a,(GL_NPEND)
        ld (GL_NSHOW),a
        GL_SHOWN
.k:     GL_WAITS
        ld a,(GL_N)
        ld (GL_NPEND),a
        ld a,1
        ld (GL_PEND),a
        ld a,(G_NB)
        ld (G_BASE),a
        ld a,(G_K)
        ld (G_KB),a
; the frames after the first
        ld a,(G_J)
        cp GL_KMAX
        jr nc,.done
        ld hl,(G_LEN)
        push hl
        ld ix,GL_CBUF
.f:     COP GL_COPH
        COP GL_BANDB
        GL_REST
        ld a,(G_J)
        inc a
        ld (G_J),a
        ld c,a
        call gl_offs
        call gl_sprites
        call gl_band
        ld a,(G_J)
        cp GL_KMAX
        jr c,.f
        call gl_close
        pop hl                                  ; over the HALT of the first part, in bytes
        ld a,l
        nextreg 0x61,a
        ld a,h
        or 0x40
        nextreg 0x62,a
        call gl_upload
        GL_PAY
.done:  GL_COST
        pop ix
        ret

; frame G_J: before the view, the scroll with G_OW, the number. AF, HL lost
gl_band: COP GL_COPH
        COP GL_BANDT
        ld a,(G_OW)
        neg
        ld h,a
        IFDEF GL_HALF
        sra a
        ENDIF
        COP 0x26
        COPA
        IFDEF GL_HALF
        COP 0x68
        ld a,h
        and 1
        add a,a
        add a,a
        or GL_NR68
        COPA
        ENDIF
        IFDEF GL_LAYER2
        IFDEF GL_HALF
        ld a,(G_OW)                             ; as the sprites
        sra a
        neg
        ld h,a
        ENDIF
        ld a,(G_L2B)
        add a,h
        COP 0x16
        COPA
        ENDIF
        ld a,(G_K)
        ld h,a
        ld a,(G_J)
        sub h
        ld h,a
        ld a,(G_NB)
        add a,h
        COP 0x7F
        COPA
        ret

; HALT; G_LEN = the bytes before it
gl_close: call gl_len
        COP 0xFF
        COP 0xFF
        ret
; G_LEN = the bytes so far
gl_len: push ix
        pop hl
        ld a,h
        sub high GL_CBUF
        ld h,a
        ld (G_LEN),hl
        ret

; the buffer's G_LEN bytes, up to 6 more (GL_HALF: 8) with the HALT, and what fills the last 8, to the Copper. AF, BC, DE, HL lost
gl_upload:
        ld hl,(G_LEN)
        add hl,4 + 2 * GL_U + 7
        ld b,3
.h:     srl h
        rr l
        djnz .h
        ld e,l                                  ; pieces of 8 bytes, under 256
        ld hl,GL_CBUF
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x63
        out (c),a
        inc b
.l:     outinb
        outinb
        outinb
        outinb
        outinb
        outinb
        outinb
        outinb
        dec e
        jr nz,.l
        ret

; The Copper starts with the list: at once if the beam is below the view, else at line GL_BANDB
gl_start:
        call GL_LINE
        bit 0,d
        jr nz,.now
        cp GL_BANDB + 1
        jr nc,.now
        cp GL_BANDT
        jr nc,.arm
.now:   nextreg 0x61,0
        nextreg 0x62,0
        nextreg 0x63,0                          ; no wait
        nextreg 0x63,0
.arm:   nextreg 0x62,0x40
        ret

; the sprites' places in the next frame, if they change. AF, BC, DE, HL lost
gl_sprites:
        ld hl,(G_OW)
        ld de,(G_SW)
        ld (G_SW),hl
        or a
        sbc hl,de
        IFDEF GL_OWN
        jr nz,.go
        ld a,(G_CHG)
        or a
.go:
        ENDIF
        ret z
        ld a,(GL_N)
        or a
        ret z
        COP 0x34
        COP 0
        ld c,0
.s:     ld l,c
        ld h,high GL_RXL
        ld e,(hl)
        set 7,l
        ld d,(hl)
        inc h
        ld a,(hl)
        res 7,l                                 ; HL = attribute 3
        IFDEF GL_OWN
        cp 0xFF
        jr z,.hero
        push hl
        ld h,high GL_OWS
        ld l,a
        ld a,(G_OW)
        add a,(hl)                              ; (number 0, the view: always 0)
        pop hl
        jr .w
.hero:  ld a,(G_OP)
        ELSE
        or a
        ld a,(G_OW)
        jr z,.w
        ld a,(G_OP)
        ENDIF
.w:
        IFDEF GL_HALF
        sra a
        ENDIF
        push hl
        ld l,a
        rla
        sbc a,a
        ld h,a
        add hl,de
        ex de,hl                                ; DE = the place, HL = at rest
        ld a,h
        or a
        jr nz,.e
        ld a,l
        add a,32
        cp 64
        jr nc,.n
.e:     pop hl                                  ; near an edge of 256: bit 8 too
        COP 0x37
        ld a,d
        and 1
        or (hl)
        COPA
        jr .x
.n:     pop hl
.x:     COP 0x75
        ld a,e
        COPA
        inc c
        ld a,(GL_N)
        cp c
        jr nz,.s
        ret

; No glide: a new place, a black view. AF lost (GL_OWN: B, HL too)
gl_cut: xor a
        ld (G_GR),a
        ld (G_GP),a
        ld (G_NEWP),a
        ld (G_OSV),a
        ld a,GL_KMAX
        ld (G_KB),a
        IFDEF GL_OWN
        ld hl,GL_OWS
        ld b,GO_IS + 32
.o:     ld (hl),0
        inc l
        djnz .o
        ENDIF
        ret

; A step, behind the view, before its copy: C = its pixels (+: the picture goes left). GL_STEP_IN / _OUT: slot 0. AF, BC, DE, HL lost
gl_step:
        GL_STEP_IN
        IFDEF GL_LAYER2
        ld (G_L2B),a
        ENDIF
        push ix
        IFDEF GL_OWN
        ld a,(G_NEWP)
        or a
        jr z,.st
        ld a,(G_ST)
.st:    add a,c
        ld (G_ST),a
        ENDIF
        IFDEF GL_HALF
        sla c
        ENDIF
        push bc
        call gl_k
        pop bc
        push bc
        ld a,(G_K)
        ld c,a
        call gl_offs                            ; what is left now
        pop bc
        ld a,(G_OW)
        add a,c
        or a                                    ; no more than the edge can hide
        jp m,.neg
        cp GL_U * GL_EDGE + 1
        jr c,.w
        ld a,GL_U * GL_EDGE
        jr .w
.neg:   cp -GL_U * GL_EDGE
        jr nc,.w
        ld a,-GL_U * GL_EDGE
.w:     ld hl,gl_on
        and (hl)
        ld (G_GR),a
        ld a,(G_OP)
        ld (G_CP),a
        ld a,(G_K)                              ; the next glide takes as long as the last step
        sub GL_NMIN
        jr c,.n8
        cp GL_KMAX - GL_NMIN
        jr c,.n
.n8:    xor a
.n:     add a,GL_NMIN
        ld (G_NG),a
        IFDEF GL_OWN
        call gl_owns
        ENDIF
        ld a,1
        ld (G_NEWP),a
        call gl_hero
        ld (G_OSUM),hl
        sbc a,a
        ld (G_OSV),a
; a short list for the first frame, should the figures come too late for it
        ld a,(G_FIRED)
        ld b,a
        ld a,(G_BASE)
        inc b
        djnz .nb
        jr .sb
.nb:    add a,32
.sb:    ld (G_NB),a
        xor a
        ld (G_K),a
        ld (G_KB),a
        inc a
        ld (G_J),a
        ld c,a
        call gl_offs
        ld ix,GL_CBUF
        COP 0x7F
        ld a,(G_NB)
        COPA
        call gl_band
        COP GL_COPH
        COP GL_BANDB
        GL_REST
        call gl_close
        nextreg 0x62,0
        nextreg 0x61,0
        call gl_upload
        nextreg 0x62,0x40
        ld a,(G_NB)
        ld (G_BASE),a
        pop ix
        GL_STEP_OUT
        ret
