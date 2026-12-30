; Manic Miner (Bug-Byte, 1983, 48K) - every moving figure, the items and the portal as hardware
; sprites. Back-buffer composer: the game plots into 0x6000 and paints 0x5C00, then LDIRs them to
; the ULA. Logic (pixel collisions, attribute reads) only reads the buffers, so they stay exactly as
; the original leaves them; only the two LDIRs' SOURCES change: pixels from the clean buffer 0x7000,
; attributes from the clean buffer 0x5E00. The LDIRs keep their length, so the game's speed (no frame
; sync, interrupts off the whole game) does not change.
;
; Patch sites (original bytes checked by manic_miner.py):
;   0x86AD CD 75 8A  CALL 0x8A75 (cavern load)  -> CALL e_cav   hide all, upload patterns + palette
;   0x8DEB CD F4 8F  horizontal guardian plot   -> CALL e_hg
;   0x8E39 CD F4 8F  Eugene plot                -> CALL e_eug
;   0x8EC9 CD F4 8F  Skylab plot                -> CALL e_sky
;   0x8F3B CD F4 8F  vertical guardian plot     -> CALL e_sky
;   0x91D7 CD F4 8F  Kong falling (solid)       -> CALL e_kfl
;   0x9206 CD F4 8F  Kong standing              -> CALL e_kst
;   0x8FAB CD D5 92  item plot (8 rows)         -> CALL e_item
;   0x8FEF 2A B2 80  LD HL,(0x80B2) (portal)    -> CALL e_port
;   0x927F 3A 68 80  LD A,(0x8068) (Willy)      -> CALL e_wil
;   0x87A2 21 00 60  LD HL,0x6000 (pixel blit)  -> CALL e_blit  hide unused slots, HL = 0x7000
;   0x87C8 21 00 5C  LD HL,0x5C00 (attr blit)   -> CALL e_attr  HL = 0x5E00 (exceptions below)
;   0x85E6 21 00 40  LD HL,0x4000 (title)       -> CALL e_hl40  hide all
;   0x8963 21 00 40  LD HL,0x4000 (game over)   -> CALL e_hl40  hide all
;   0x9040 11 60 82  LD DE,0x8260 (swordfish)   -> CALL e_de82  hide all
;
; Sprites: slots in plot order (higher slot on top = the game's own overwrite order), counter CNT in
; the printer buffer (scan: untouched). Patterns, 4-bit, rebuilt at every cavern load:
;  0-7 Willy (0x8200), 8-15 guardian frames (0x8100), 16-17 Kong falling frames solid (0x8140),
;  18 item solid (0x80B4), 19 portal solid (0x8090), 20 portal inverted (FLASH), 21 Eugene (0x80E0).
; Nibbles: 1 = ink (palette offset = the figure's ink + 8 * BRIGHT), 2 = item paper, 3 = portal paper,
;  4 = cavern background paper; the last three set in the sprite palette at each cavern load.

; SMOOTH (the profile's smooth_hooks: the same source with this name defined; idea and first version, for a 48K Spectrum:
; Jason Godwin's manic-miner-smooth, MIT): the plots only note their figures; the picture copy hands them to the
; copper, which moves every sprite at one line below the play area, by a pixel at a time from the last step's place to this one's.
; A step is 4.3 to 4.8 frames; the game never waits for a frame, so the list starts from the line the beam is on.
; Without SMOOTH the bytes are those of the published build: the menu's Enhanced movement line changes one into the other.

        DEVICE ZXSPECTRUMNEXT

CNT      EQU 0x5BFF
NSPR     EQU 16
PLOT     EQU 0x8FF4
ITEMPLOT EQU 0x92D5
CAVLOAD  EQU 0x8A75
BGATTR   EQU 0x8020
PAT_G    EQU 8
PAT_K    EQU 16
PAT_I    EQU 18
PAT_P    EQU 19
PAT_E    EQU 21

        IFDEF SMOOTH
; the hooks' memory, in the printer buffer behind the start-up tail (the game never touches 0x5B00-0x5BFF)
TAB      EQU 0x5B40             ; 16 x 5: NextREG 0x35-0x39 of each slot at its new place
DLT      EQU 0x5B90             ; 16 x 2: the way it came, x and y: 0 none, 1-4 pixels, 5 = one pixel behind the whole step; bit 7: left / up
OLD      EQU 0x5BB0             ; step, x, y of each figure as last noted: guardian k at 7k, vertical guardian or Skylab k at 7k + 3
OLDW     EQU OLD + 28           ; Willy
OLDK     EQU OLD + 31           ; Kong
OLDLEN   EQU 34
RJ       EQU 0x5BE0             ; pixels still to go at this frame, by the way's number 0-5
RP       EQU RJ + 8             ; and at the frame before
STEP     EQU 0x5BF0
CURF     EQU 0x5BF1             ; the figure being noted: low byte of its OLD entry, 0 = never moves
WLINE    EQU 250                ; the copper's line: below the play area (0-127), in every display mode's frame
MARGIN   EQU 22                 ; lines the making of a list may take (16 at the most measured, in the caverns with the most figures)
FRAME8   EQU 39                 ; a frame of 312 lines, in units of 8
PACE     EQU 128                ; bytes of the picture copy done here at 28 MHz: the time the hooks take, given back
GAMELDIR EQU 0x87AB
F_SHIFT  EQU 0x20               ; attribute flags for note: the picture is shifted 2 pixels a frame
        ENDIF

        IFDEF SMOOTH
        ORG 0x3700              ; more than the ROM's unused bytes hold: from here on the calculator, which the game never calls
        ELSE
        ORG 0x386E
        ENDIF
rom_org:
; ---- plot hooks: registers as the plot call expects them, all kept; each ends in the plot itself ----
e_hg:   nextreg 0x07,3
        push af
        push bc
        ld a,(iy+0)
        IFDEF SMOOTH
        and 0xC7                ; bit 7: a slow one, moves every other step
        or F_SHIFT
        ENDIF
        ld b,a
        ld a,e
        call frame
        IFDEF SMOOTH
        ld a,iyl
        add a,(OLD & 0xFF) - 0xBE
        ENDIF
        jr plot1

e_sky:  nextreg 0x07,3
        push af
        push bc
        ld a,(BGATTR)
        and 0x40
        or (iy+0)
        IFDEF SMOOTH
        and 0x47
        ENDIF
        ld b,a
        ld a,e
        call frame
        IFDEF SMOOTH
        ld a,iyl
        add a,(OLD & 0xFF) + 3 - 0xDD
        ENDIF
        jr plot1

e_kst:  nextreg 0x07,3
        push af
        push bc
        ld b,0x44
        ld a,e
        call frame
        IFDEF SMOOTH
        ld a,OLDK & 0xFF
        ENDIF
        jr plot1

e_kfl:  nextreg 0x07,3
        push af
        push bc
        ld a,(BGATTR)
        and 0x40
        or 6
        ld b,a
        ld a,e
        rlca
        rlca
        rlca
        and 1                   ; E = 0x40 or 0x60
        add a,PAT_K
        ld c,a
        IFDEF SMOOTH
        ld a,OLDK & 0xFF
        ENDIF
        jr plot1

e_eug:  nextreg 0x07,3
        push af
        push bc
        ld a,(0x8074)           ; items left: white, else the game's cycling ink (0x8E50)
        or a
        ld a,7
        jr nz,.k
        ld a,(0x80BD)
        rrca
        rrca
        and 7
.k:     ld b,a
        ld a,(BGATTR)
        and 0x40
        or b
        ld b,a
        ld c,PAT_E
        IFDEF SMOOTH
        xor a                   ; Eugene moves one pixel a step
        ENDIF
plot1:  push de
        push hl
        call put
        pop hl
        pop de
        pop bc
        pop af
        nextreg 0x07,0
        jp PLOT

; A = E of the plot call = frame * 32 -> C = guardian pattern
frame:  rlca
        rlca
        rlca
        and 7
        add a,PAT_G
        ld c,a
        ret

e_item: nextreg 0x07,3
        push af
        push bc
        push de
        push hl
        ld a,(iy+0)
        ld b,a
        ld c,PAT_I
        ex de,hl                ; DE = where the item is plotted
        IFDEF SMOOTH
        xor a
        ENDIF
        call put
        pop hl
        pop de
        pop bc
        pop af
        nextreg 0x07,0
        jp ITEMPLOT

e_port: nextreg 0x07,3
        push af
        push bc
        push de
        ld hl,(0x80B2)
        push hl
        ld a,(0x808F)
        ld b,a
        ld c,PAT_P
        rlca
        jr nc,.n                ; no FLASH
        ld a,(0x80BD)           ; down 4 per game loop: about the ULA's flash rate
        and 0x10
        jr z,.n
        inc c
.n:
        IFDEF SMOOTH
        xor a
        ENDIF
        call put
        pop hl
        pop de
        pop bc
        pop af
        nextreg 0x07,0
        ret

e_wil:  nextreg 0x07,3
        push af
        push bc
        push de
        push hl
        ld a,(BGATTR)
        and 0x40
        IFDEF SMOOTH
        or 7 + F_SHIFT
        ELSE
        or 7
        ENDIF
        ld b,a
        ld a,(0x806A)
        and 1
        add a,a
        add a,a
        ld c,a
        ld a,(0x8069)
        and 3
        or c
        ld c,a                  ; pattern 0-7 = the frame the plot below selects (0x928E)
        ld a,(0x806C)
        and 31
        ld d,a
        ld a,(0x8068)
        rrca
        and 0x7F
        ld e,a
        IFDEF SMOOTH
        ld a,OLDW & 0xFF
        ENDIF
        call putxy
        pop hl
        pop de
        pop bc
        pop af
        ld a,(0x8068)
        nextreg 0x07,0
        ret

; ---- blits ----
        IFDEF SMOOTH
; The figures of this step are noted. Make the copper's list of the next frames, start it, do the first bytes of the game's
; picture copy at 28 MHz and leave the rest to the game's own LDIR.
        MACRO WORD hi,lo
        ld a,hi
        out (c),a
        ld a,lo
        out (c),a
        ENDM

e_blit: nextreg 0x07,3
        pop hl                  ; not back to the site: on at the LDIR
        push af
        push ix
.line:  ld bc,0x243B
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        rra                     ; carry: line 256 or later
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        ld l,a
        jr c,.high
        sub WLINE - MARGIN      ; the list before may be at work, or this one not ready in time: let the line go by
        cp MARGIN + 2
        jr c,.line
        ld a,WLINE
        sub l
        jr nc,.eighth
        ld a,307 - 256          ; lines 252 to 255
        or a
.high:  jr nc,.past
        ld a,50                 ; WLINE + 312 - 256 = 306 less L
        sub l
        jr c,.p31
.past:  srl a
        srl a
        srl a
        add a,32
        jr .phase
.p31:   ld a,31
        jr .phase
.eighth: srl a
        srl a
        srl a
.phase: ld e,a                  ; E = time from now to the copper's line, in eights of lines
        nextreg 0x62,0          ; stop the list before, write from its start
        nextreg 0x61,0
        ld bc,0x243B
        ld a,0x60
        out (c),a
        inc b                   ; BC = the list's data port from here on
        call rems
        WORD 0x80,WLINE
        WORD 0x34,0
        ld ix,TAB
        ld hl,DLT
        ld a,(CNT)
        ld d,a
        or a
        jr z,.rest
.slot:  call xat
        inc l
        call yat
        inc l
        ld a,0x38
        out (c),a
        ld a,(ix+3)
        out (c),a
        ld a,0x79               ; the last attribute, and on to the next sprite
        out (c),a
        ld a,(ix+4)
        out (c),a
        call next
        jr nz,.slot
        ld a,(CNT)
.rest:  cp NSPR                 ; the slots this step has no figure for
        jr nc,.frame
        ld d,a
        WORD 0x78,0
        ld a,d
        inc a
        jr .rest

.frame: ld a,e
        cp 128
        jr nc,.done             ; every figure is at its new place
        add a,FRAME8
        ld e,a
        ld hl,(RJ+2)
        ld (RP+2),hl
        ld a,(RJ+4)
        ld (RP+4),a
        call rems
        WORD 0x80,100           ; past the line, so that the next wait is the next frame's
        WORD 0x80,WLINE
        ld a,(CNT)
        or a
        jr z,.frame
        ld d,a
        ld ix,TAB
        ld hl,DLT
.fig:   ld a,(hl)
        inc l
        or (hl)
        jr z,.still
        ld a,0x34
        out (c),a
        ld a,(CNT)
        sub d
        out (c),a
        dec l
        call moved
        call nz,xat
        inc l
        call moved
        call nz,yat
.still: inc l
        call next
        jr nz,.fig
        jr .frame

.done:  WORD 0xFF,0xFF          ; halt
        nextreg 0x62,0x40       ; from the start, once
        xor a
        ld (CNT),a
        ld hl,STEP
        inc (hl)
        pop ix
        ld hl,0x7000
        ld de,0x4000
        ld bc,PACE
        ldir
        ld bc,0x1000 - PACE
        pop af
        ELSE
e_blit: nextreg 0x07,3
        push af
        push bc
        ld a,(CNT)
        ld b,a
.h:     ld a,b
        cp NSPR
        jr nc,.e
        nextreg 0x34,a
        nextreg 0x38,0
        inc b
        jr .h
.e:     xor a
        ld (CNT),a
        pop bc
        pop af
        ld hl,0x7000
        ENDIF
        nextreg 0x07,0          ; either form of the hook ends here
        IFDEF SMOOTH
        jp GAMELDIR

; IX to the next slot's attributes; D = slots left, Z when none
next:   push de
        ld de,5
        add ix,de
        pop de
        dec d
        ret

; HL -> a way (DLT): A = pixels still to go now
rem:    ld a,(hl)
        and 7
        push hl
        ld h,RJ >> 8
        add a,RJ & 0xFF
        ld l,a
        ld a,(hl)
        pop hl
        ret

; HL -> a way: NZ when there is less to go than a frame ago
moved:  ld a,(hl)
        and 7
        ret z
        push hl
        ld h,RJ >> 8
        add a,RJ & 0xFF
        ld l,a
        ld a,(hl)
        set 3,l
        cp (hl)
        pop hl
        ret

; into the list: the x (or y) to show, the new one less what is still to go
xat:    push de
        call rem
        ld e,a
        bit 7,(hl)
        ld a,(ix+0)
        jr nz,.left
        sub e
        ld e,a
        ld a,(ix+2)
        sbc a,0
        jr .out
.left:  add a,e
        ld e,a
        ld a,(ix+2)
        adc a,0
.out:   ld d,a
        ld a,0x35
        out (c),a
        out (c),e
        ld a,0x37
        out (c),a
        out (c),d
        pop de
        ret

yat:    push de
        call rem
        ld e,a
        bit 7,(hl)
        ld a,(ix+1)
        jr nz,.up
        sub e
        jr .out
.up:    add a,e
.out:   ld e,a
        ld a,0x36
        out (c),a
        out (c),e
        pop de
        ret

; E = time since the step's picture, in eights of lines -> RJ: pixels still to go of a way of 0-4, and 5 (one behind).
; The way is spread over 4.38 frames, about the shortest step, so that it is done before the next one.
rems:   push hl
        ld hl,RJ
        xor a
        ld (hl),a
        inc l
        ld (hl),a
        inc l
        ld a,e
        cp 85
        ld a,0
        adc a,a
        ld (hl),a
        inc l
        push de
        ld a,e
        cp 57
        sbc a,a
        ld d,a
        ld a,e
        cp 114
        sbc a,a
        add a,d
        neg
        ld (hl),a
        inc l
        ld a,e
        cp 43
        sbc a,a
        ld d,a
        ld a,e
        cp 85
        ld a,d
        sbc a,0
        ld d,a
        ld a,e
        cp 128
        ld a,d
        sbc a,0
        neg
        ld (hl),a
        inc l
        ld (hl),1
        pop de
        pop hl
        ret
        ELSE
        ret

        ENDIF

; HL on arrival: 0x8000 after the pixel LDIR; 0x5DFF after the extra-life fill of 0x5C00 (0x87C6).
e_attr: nextreg 0x07,3
        push af
        ld a,h
        cp 0x5D
        jr z,.fill
        ld a,(0x8407)
        cp 18
        jr z,.beam
        ld hl,0x5E00
        jr .out
.fill:  ld hl,0x5C00            ; the whole play area is the effect's colour
        jr .out
.beam:  push de                 ; Solar Power Generator: the light beam only exists in 0x5C00.
        push bc                 ; 0x5C00 is dead after this copy (rewritten at 0x8748): clean it
        ld hl,0x5C00            ; of the figures' paint, keep the beam
        ld de,0x5E00
        ld bc,0x0200
.b:     ld a,(hl)
        cp 0x77
        jr z,.k
        ld a,(de)
        ld (hl),a
.k:     inc hl
        inc de
        dec bc
        ld a,b
        or c
        jr nz,.b
        pop bc
        pop de
        ld hl,0x5C00
.out:   pop af
        nextreg 0x07,0
        ret

; ---- screens without figures ----
e_hl40: nextreg 0x07,3
        call hide
        ld hl,0x4000
        nextreg 0x07,0
        ret
e_de82: nextreg 0x07,3
        call hide
        ld de,0x8260
        nextreg 0x07,0
        ret

hide:   push af
        IFDEF SMOOTH
        nextreg 0x62,0          ; no list may move a sprite after this
        push bc
        push hl
        ld a,(STEP)             ; and no figure has a last place
        ld hl,OLD
        ld b,OLDLEN
.f:     ld (hl),a
        inc l
        djnz .f
        pop hl
        pop bc
        ENDIF
        xor a
        ld (CNT),a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp NSPR
        jr nz,.h
        pop af
        ret

        IFDEF SMOOTH
; ---- note one figure. A = its OLD entry (0: never moves), HL = buffer address, B = attribute (ink + BRIGHT, bit 7 slow, F_SHIFT),
; C = pattern ----
put:    ld (CURF),a
        ld a,l
        and 31
        ld d,a                  ; column
        ld a,l
        and 0xE0
        rrca
        rrca
        ld e,a
        ld a,h
        and 7
        or e
        ld e,a
        ld a,h
        and 0x18
        rlca
        rlca
        rlca
        or e
        ld e,a                  ; pixel row
        jr note
putxy:  ld (CURF),a
; D = column, E = pixel row, B = attribute, C = pattern
note:   ld a,(CNT)
        cp NSPR
        ret nc
        ld l,a
        inc a
        ld (CNT),a
        ld a,l
        add a,a
        ld h,a                  ; 2 x slot
        add a,a
        add a,l
        add a,TAB & 0xFF
        ld l,a
        ld a,h
        ld h,TAB >> 8
        push af
        ld a,d
        add a,a
        add a,a
        add a,a
        ld d,a                  ; D = x of its cell
        add a,32
        ld (hl),a
        ld a,0
        adc a,a
        inc l
        inc l
        ld (hl),a               ; X8
        dec l
        ld a,e
        add a,32
        ld (hl),a
        inc l
        ld a,b
        and 7
        bit 6,b
        jr z,.dim
        or 8
.dim:   swapnib                 ; palette offset << 4
        or (hl)
        ld (hl),a
        inc l
        ld a,c
        rrca
        and 0x3F
        or 0xC0
        ld (hl),a
        inc l
        ld a,c
        and 1
        rrca
        rrca
        or 0x80
        ld (hl),a
        pop af
        add a,DLT & 0xFF
        ld l,a                  ; HL = its way
        ld a,(CURF)
        or a
        jr z,.none
        bit 5,b
        jr z,.x
        ld a,c                  ; frames 0-3 stand 0, 2, 4, 6 pixels into the cell
        and 3
        add a,a
        add a,d
        ld d,a
.x:     push hl
        ld a,(CURF)
        ld l,a                  ; OLD is in the same page
        ld a,(STEP)
        ld c,(hl)
        ld (hl),a
        inc c
        sub c
        ld c,a                  ; 0: it was there a step ago
        inc l
        ld a,d
        sub (hl)
        ld (hl),d
        ld d,a
        inc l
        ld a,e
        sub (hl)
        ld (hl),e
        ld e,a
        pop hl
        ld a,c
        or a
        jr nz,.none
        ld a,d
        add a,2
        cp 5
        jr nc,.none             ; further than a step goes: it was put there
        ld a,e
        add a,4
        cp 9
        jr nc,.none
        ld a,d
        call .way
        bit 7,b
        jr z,.fast
        ld a,(hl)
        or a
        jr z,.fast
        and 0x80
        or 5                    ; two pixels every other step: one now, one with the next
        ld (hl),a
.fast:  inc l
        ld a,e
.way:   bit 7,a
        jr z,.pos
        neg
        or 0x80
.pos:   ld (hl),a
        ret
.none:  ld (hl),0
        inc l
        ld (hl),0
        ret
        ELSE
; ---- one sprite. HL = buffer address, B = attribute (ink + BRIGHT), C = pattern ----
put:    ld a,l
        and 31
        ld d,a                  ; column
        ld a,l
        and 0xE0
        rrca
        rrca
        ld e,a
        ld a,h
        and 7
        or e
        ld e,a
        ld a,h
        and 0x18
        rlca
        rlca
        rlca
        or e
        ld e,a                  ; pixel row
; D = column, E = pixel row, B = attribute, C = pattern
putxy:  ld a,(CNT)
        cp NSPR
        ret nc
        nextreg 0x34,a
        inc a
        ld (CNT),a
        ld a,e
        add a,32
        nextreg 0x36,a
        ld a,b
        and 0x40
        rrca
        rrca
        rrca
        ld e,a
        ld a,b
        and 7
        or e
        swapnib
        ld e,a                  ; palette offset << 4
        ld a,d
        add a,a
        add a,a
        add a,a
        add a,32
        nextreg 0x35,a
        ld a,e
        adc a,0                 ; X8
        nextreg 0x37,a
        ld a,c
        rrca
        and 0x3F
        or 0xC0
        nextreg 0x38,a
        ld a,c
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a
        ret
        ENDIF

; ---- cavern load: hide everything, build this cavern's patterns and palette, then load as before ----
e_cav:  nextreg 0x07,3
        push af
        push bc
        push de
        push hl
        call hide
        ld bc,0x303B
        xor a
        out (c),a
        ld de,0x0100            ; D = ink nibble, E = paper nibble
        ld hl,0x8200            ; Willy
        ld a,8
        call pats
        ld hl,0x8100            ; guardians
        ld a,8
        call pats
        ld e,4
        ld hl,0x8140            ; Kong falling: overwrites what is behind him
        ld a,2
        call pats
        ld e,2
        ld hl,0x80B4            ; item: 8 x 8, rest transparent
        ld b,8
.i:     push bc
        ld a,(hl)
        inc hl
        call px8
        xor a
        ld b,4
.z:     out (0x5B),a
        djnz .z
        pop bc
        djnz .i
        xor a
        ld b,64
.y:     out (0x5B),a
        djnz .y
        ld e,3
        ld hl,0x8090            ; portal
        ld a,1
        call pats
        ld de,0x0301
        ld hl,0x8090            ; portal, FLASH phase
        ld a,1
        call pats
        ld de,0x0100
        ld hl,0x80E0            ; Eugene
        ld a,1
        call pats
        ld a,(0x8075)           ; palette: item paper
        ld b,2
        call papers
        ld a,(0x808F)           ; portal paper
        ld b,3
        call papers
        ld a,(BGATTR)           ; background paper
        ld b,4
        call papers
        pop hl
        pop de
        pop bc
        pop af
        nextreg 0x07,0
        jp CAVLOAD

; A patterns from HL
pats:   push af
        ld b,32
.r:     ld a,(hl)
        inc hl
        push bc
        call px8
        pop bc
        djnz .r
        pop af
        dec a
        jr nz,pats
        ret

; A = 8 pixels -> 4 pattern bytes, D = ink nibble, E = paper nibble. Destroys A, B, C.
px8:    ld c,a
        ld b,4
.a:     sla c
        ld a,e
        jr nc,.p0
        ld a,d
.p0:    swapnib
        sla c
        jr nc,.p1
        or d
        jr .w
.p1:    or e
.w:     out (0x5B),a
        djnz .a
        ret

; A = attribute: sprite palette index (o << 4) + B = its paper colour, every offset o
papers: push hl
        ld c,a
        rrca
        rrca
        rrca
        and 7
        ld l,a
        ld a,c
        and 0x40
        rrca
        rrca
        rrca
        or l
        ld l,a
        ld h,0
        push de
        ld de,cols
        add hl,de
        pop de
        ld c,(hl)               ; colour
        ld a,b
.l:     nextreg 0x40,a
        ld h,a
        ld a,c
        nextreg 0x41,a
        ld a,h
        add a,16
        cp b
        jr nz,.l
        pop hl
        ret

cols:   db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
rom_end:

; --- setup routine (stub bank, 0xD000): palette (index o << 4 + 1 = Spectrum colour o), hide, on ---
        ORG 0xD000
setup:
        IFDEF SMOOTH
        nextreg 0x62,0              ; the copper stopped, its lines counted from the picture's first
        nextreg 0x64,0
        ENDIF
        nextreg 0x43,0x20           ; sprite palette 0
        ld hl,tab
        ld b,16
        ld a,1
.p:     nextreg 0x40,a
        ld c,a
        ld a,(hl)
        inc hl
        nextreg 0x41,a
        ld a,c
        add a,16
        djnz .p
        nextreg 0x4B,0
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x01
        ret
tab:    db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "mm_rom.bin",rom_org,rom_end-rom_org
        SAVEBIN "mm_setup.bin",0xD000,setup_end-0xD000
