; Thrust (Firebird 1986, 48K) - ship, pod, shield and shots as hardware sprites over the unchanged screen.
; Engine nexclash/thrust.py, facts games/thrust.md, places docs/sites/thrust.json (SITE_* names).
;
; The game draws everything as line art on the shown screen and finds crashes and hits by reading those pixels, so every
; write and every test stays. Where each figure is, its angle and whether it is shown are in memory at a few moments; the
; hooks read that and set 49 sprites that cover the line art exactly (solid inside, 1-pixel outline). They write nothing in
; the game's memory and give back every register, the flags and R.
;   t_pass    after the frame's wait, before the beam reaches the play area: all sprites
;   t_copy    the land is about to move by a cell (two frames of copying at any beam place, the line ship moving with it): waits
;             until the beam has left the play area, then the game copies, erases and draws at 28 MHz
;   t_copied  the land has moved: ship, pod and shield at their new places (the shots' own records move later)
;   t_drawn   everything is drawn again: the caller's speed back, and the time the original took is waited out
;   t_own, t_enemy  one shot has been moved and drawn, at any beam place: its sprite follows at once
;   t_shots   both kinds of shot have moved: all sprites
;   t_clear   the play area is wiped: every sprite off
; Trampolines in a hole of the game's code (zeros nothing uses); the hooks in one Next page, seen at slot 1 only inside a hook
; (the ROM's interrupt handler needs slot 0 and the system variables only). The ROM the game sees is Sinclair's, whole, as the
; alternative ROM with no byte of the build in it: the game takes random numbers from all of it, and the Next's own ROM has
; other bytes and an interrupt handler that may leave slot 0.

        DEVICE ZXSPECTRUMNEXT

HPAGE   EQU 32          ; not-address: Next page of the hooks and their variables (bank 16)
PATPAGE EQU 34          ; not-address: Next pages 34-35: the 106 patterns (bank 17)
NLINES  EQU 312         ; not-address: lines a frame, 48K timing at 50 Hz
GO_LO   EQU 176         ; not-address: first line under the play area
GO_HI   EQU 208         ; not-address: later than this the work would not be over before the beam is back
BASE    EQU 175         ; not-address: screen y = BASE - the game's y
YMAX    EQU 192         ; not-address: screen lines
P_POD   EQU 96          ; not-address: pattern numbers (4-bit, 128 bytes each); the ship's are 4 an angle from 0
P_RING  EQU 100         ; not-address
P_OWN   EQU 104         ; not-address
P_CROSS EQU 105         ; not-address
C_SHIP  EQU 0x00        ; not-address: palette offsets << 4
C_POD   EQU 0x10        ; not-address
C_RING  EQU 0x20        ; not-address
C_OWN   EQU 0x30        ; not-address
C_CROSS EQU 0x40        ; not-address
S_SHOTS EQU 12          ; not-address: 0-3 shield, 4-7 pod, 8-11 ship, then one sprite a gun's shot
NGUNS   EQU 33          ; not-address: guns of the largest level
S_OWN   EQU S_SHOTS + NGUNS
NSPR    EQU S_OWN + 4   ; not-address

; ==== trampolines, in the game's memory =============================================================================
        ORG SITE_LOCAL_FREE
        MACRO TRAMP hook
        push af
        nextreg 0x51,HPAGE
        call hook
        nextreg 0x51,0xFF
        pop af
        ENDM
; a CALL whose routine still runs, with the hook behind it: the return address is changed, so the routine meets its own stack
; (a shot that hits drops that address and goes back one level up: its sprite waits for the next pass). The routine loads A and
; the flags itself; HL and R are as after the plain CALL
        MACRO BEHIND after, routine
        ex (sp),hl
        call r_before
        ld hl,after
        ex (sp),hl
        jp routine
        ENDM
t_pass: TRAMP h_pass
        ld a,(SITE_LOCAL_LOST)
        ret
t_copy: TRAMP h_copy
        jp SITE_LOCAL_COPY
t_enemy: BEHIND e_back, SITE_LOCAL_ENEMY_PLOTTER
        ds SITE_LOCAL_FREE + 0x2E - $,0         ; 0xC8C8 and 0xC8C9 stay zero: 0xB77E reads a random byte at an address n * 257
t_copied: TRAMP h_copied
        jp SITE_LOCAL_GUNS
t_drawn: TRAMP h_drawn
        jp SITE_LOCAL_OWN_MOVE
t_shots: TRAMP h_shots
        jp SITE_LOCAL_COUNTDOWN
t_clear: TRAMP h_clear
        push ix
        ld ix,SITE_LOCAL_LINES
        jp SITE_LOCAL_WIPE + 6
t_own:  BEHIND .back, SITE_LOCAL_START_ONE_SHOT
.back:  TRAMP h_own
        jp SITE_LOCAL_OWN_DRAWN + 3
e_back: TRAMP h_enemy
        jp SITE_LOCAL_ENEMY_DRAWN + 3
; R less the eight instructions BEHIND adds up to its LD R,A and after it. A, F, H lost
r_before: ld a,r
        ld h,a
        sub 8
        xor h
        and 0x7F
        xor h
        ld r,a
        ret
tramp_end:

; ==== the hook page, slot 1 =========================================================================================
        ORG 0x2000              ; not-address: slot 1
; Each hook: R read at its seventh M1 after the site (CALL or JP, PUSH AF, NEXTREG 2, CALL, LD A,R 2)
        MACRO ENTER
        ld a,r
        push af
        push bc
        push de
        push hl
        ENDM
; the R the original leaves: delta = its own M1s - 7 - those after LD R,A (mod 128)
        MACRO LEAVE delta
        pop hl
        pop de
        pop bc
        pop af
        push bc
        ld b,a
        and 0x80
        ld c,a
        ld a,b
        add a,delta
        and 0x7F
        or c
        pop bc
        ld r,a
        ret
        ENDM

h_pass: ENTER
        call speed_in
        push ix
        call figures
        call shots
        pop ix
        call speed_out
neg_r:  LEAVE 0x74              ; not-address: 1 - 7 - 6
h_shots: ENTER
        call speed_in
        push ix
        call figures
        call shots
        pop ix
        call speed_out
        LEAVE 0x75              ; not-address: 1 - 7 - 5
h_clear: ENTER
        call speed_in
        ld a,(V_WAITS)
        or a
        call z,measure
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld b,NSPR
neg_cl: call hide
        call speed_out
        LEAVE 0x74              ; not-address: 4 - 7 - 9
h_own:  ENTER
        call speed_in
        push ix
        ld ix,(SITE_LOCAL_OWN_RECORD)
        ld hl,(SITE_LOCAL_OWN_RECORD)
        ld bc,SITE_LOCAL_SHOT_RECORDS
        ld de,14                ; not-address: a record's length
        ld a,S_OWN
        call number
        call own
        pop ix
        call speed_out
        LEAVE 0x75              ; not-address: - 6 - 5: no CALL to here
h_enemy: ENTER
        call speed_in
        push ix
        pop hl
        ld bc,SITE_LOCAL_ENEMY_RECORDS
        ld de,18                ; not-address: a record's length
        ld a,S_SHOTS
        call number
        call enemy
        call speed_out
        LEAVE 0x75              ; not-address: as h_own
; HL = a record, BC = the first, DE = their length, A = the first one's sprite: that record's sprite is written next
number: or a
        sbc hl,bc
        ld bc,HW_PORT_SPRITE_SLOT
.n:     or a
        sbc hl,de
        jr c,.out
        inc a
        jr .n
.out:   out (c),a
        ret

h_copied: ENTER                 ; at 28 MHz since h_copy
        push ix
        call figures
        pop ix
        LEAVE 0x75              ; not-address: 1 - 7 - 5

; ---- the scroll: when the copy may start, and its own time ----
h_copy: ENTER
        di                      ; interrupts are always on here; the original's copy runs with them off too
        call speed_in
        call line
        ld (V_LAST),hl
        ld hl,0
        ld (V_EL),hl
        ld (V_TRY),hl
        ld a,(SITE_LOCAL_LAND_WAY + 1)
        or a
        jr z,.go                ; nothing will be copied
.w:     ld hl,(V_LAST)
        ld a,h
        or a
        jr nz,.poll
        ld a,l
        cp GO_LO
        jr c,.poll
        cp GO_HI
        jr c,.go
.poll:  call tick
        jr nz,.w                ; Z: no line counter
.go:    ei
        LEAVE 0x75              ; not-address: 1 - 7 - 5

h_drawn: ENTER
        di                      ; interrupts are always on here; the original's copy runs with them off too
        ld a,(SITE_LOCAL_LAND_WAY + 1)
        or a
        jr z,.done
        ld a,(SITE_LOCAL_LAND_WAY)
        and 0x1E
        ld hl,times
        ld d,0
        ld e,a
        add hl,de
        ld a,(V_WAITS)
        dec a
        jr z,.table
        ld e,times_free - times
        add hl,de
.table:
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl                ; HL = lines the original takes from the copy to here
        ld de,T_POD
        ld a,(SITE_LOCAL_POD_HELD)
        or a
        jr z,.free
        add hl,de               ; pod and tether erased and drawn too
.free:  ld de,T_RING
        ld a,(SITE_LOCAL_SHIELD_KEY)
        or a
        jr nz,.open
        add hl,de               ; and the shield
.open:  ld a,(V_SPD)            ; the original at a faster clock is faster
        or a
        jr z,.clock
        ld b,a
.half:  srl h
        rr l
        djnz .half
.clock: ld (V_WANT),hl
        ld hl,0
        ld (V_TRY),hl
.w:     call tick
        jr z,.done
        ld hl,(V_EL)
        ld de,(V_WANT)
        or a
        sbc hl,de
.negpad: jr c,.w
.done:  call speed_out
        ei
        LEAVE 0x75              ; not-address: 1 - 7 - 5

; the lines since the last call added to V_EL. Z: 65536 calls in this wait, no line counter. AF, BC, DE, HL lost
tick:   call line
        ld de,(V_LAST)
        ld (V_LAST),hl
        or a
        sbc hl,de
        jr nc,.p
        ld de,NLINES
        add hl,de
.p:     ld de,(V_EL)
        add hl,de
        ld (V_EL),hl
        ld hl,(V_TRY)
        dec hl
        ld (V_TRY),hl
        ld a,h
        or l
        ret

; Once, before play (the first wipe): does the screen's memory make the CPU wait here, as on a 48K? 1,536 bytes of the screen
; copied onto themselves at 3.5 MHz from the picture's first line: 144 lines without waits, more with. V_WAITS = 1 or 2 (no
; waits: a machine with contention off, or a faster clock). Interrupts are off for it. AF, BC, DE, HL lost
measure: ld a,2
        ld (V_WAITS),a
        ld a,(V_SPD)
        or a
        ret nz                  ; a faster clock never waits
        ld (V_TRY),a
        ld (V_TRY + 1),a
        di
.top:   call line
        ld a,h
        or l
        jr z,.go
        ld hl,(V_TRY)
        dec hl
        ld (V_TRY),hl
        ld a,h
        or l
        jr nz,.top
        ei                      ; no line counter
        ret
.go:    ld a,(V_SPD)            ; 3.5 MHz
        nextreg 0x07,a
        ld hl,HW_SCREEN
        ld d,h
        ld e,l
        ld bc,1536              ; not-address: bytes
        ldir
        nextreg 0x07,3
        call line
        ei
        ld a,h
        or a
        ret nz                  ; no line counter that counts
        ld a,l
        cp 152                  ; not-address: lines
        ret c
        ld a,1
        ld (V_WAITS),a
        ret

; HL = the video line, read until its high bit holds still. AF, BC lost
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

; the caller's speed kept, 28 MHz; and back. AF, BC lost
speed_in: ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (V_SPD),a
        nextreg 0x07,3
        ret
speed_out: ld a,(V_SPD)
        nextreg 0x07,a
        ret

; lines from the copy's CALL to the end of the redraw in the original, by the way the land moves (the word at the way's
; own number, 2-24), with the ship alone; pod and shield above. As the recording has them on a 48K, whose screen memory makes
; the CPU wait, and the same code without waits
times:  dw 0,654,665,677,659,689,677,677,653,653,677,677,683,683,683,683        ; not-address
times_free: dw 0,560,561,579,560,581,580,580,558,558,580,580,587,587,587,587    ; not-address: ten lines less: the hooks of a scroll take them
T_POD   EQU 130                 ; not-address
T_RING  EQU 60                  ; not-address

; ---- the sprites: written in the order of their numbers through port 0x57, five bytes each ----
        MACRO SPR
        out (0x57),a            ; not-address: the sprite attribute port
        ENDM
; shield, pod, ship: sprites 0-11
figures: ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld de,(SITE_LOCAL_MID)  ; E = y up, D = x
        ld a,(SITE_LOCAL_POD_HELD)
        cp 1
        jr nz,.alone
        ld hl,(SITE_LOCAL_SHIP_SWING)
        call swing
.alone: ld (V_SHIP),de
        ld a,(SITE_LOCAL_LOST)
        or a
        jr nz,.noring
        ld a,(SITE_LOCAL_SHIELD_KEY)
        or a
        jr nz,.noring
        ld a,(SITE_LOCAL_ANGLE)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld bc,SITE_LOCAL_SHIELD_TABLE
        add hl,bc
        call signed
        add a,e
        ld e,a
        call signed
        add a,d
        ld b,a
        ld a,BASE + 9           ; the ring's middle is 9 lines under its first pixel
        sub e
        ld c,a
        ld de,P_RING*256 + C_RING
        call quad
        jr .pod
.noring: ld b,4
        call hide
.pod:   ld a,(SITE_LOCAL_POD_HELD)
        or a
        jr z,.nopod
        ld a,(SITE_LOCAL_POD_LOST)
        or a
        jr nz,.nopod
        ld de,(SITE_LOCAL_MID)
        ld hl,(SITE_LOCAL_POD_SWING)
        call swing
        ld b,d
        ld a,BASE
        sub e
        ld c,a
        ld de,P_POD*256 + C_POD
        call quad
        jr .ship
.nopod: ld b,4
        call hide
.ship:  ld b,4
        ld a,(SITE_LOCAL_LOST)
        or a
        jp nz,hide
        ld de,(V_SHIP)
        ld b,d
        ld a,BASE
        sub e
        ld c,a
        ld a,(SITE_LOCAL_ANGLE)
        add a,a
        add a,a
        ld d,a
        ld e,C_SHIP

; B, C = a figure's middle on the screen, D = its first pattern, E = palette << 4: four sprites round the middle. A part whose
; cell shows no ink in the original either (ink and paper the same colour: the unlit land of the later levels) is not shown
quad:   ld ix,parts
.n:     ld a,b
        add a,(ix+2)
        ld l,a
        sbc a,a
        xor (ix+2)
        rla
        jr c,.off               ; past the left or right edge
        ld a,c
        add a,(ix+3)
        ld h,a
        sbc a,a
        xor (ix+3)
        rla
        jr c,.off
        call lit
        jr z,.off
        ld a,b
        add a,(ix+0)
        SPR
        ld l,0
        rl l
        ld a,c
        add a,(ix+1)
        SPR
        call rest
        jr .nx
.off:   push bc
        ld b,1
        call hide
        pop bc
.nx:    inc d
        ld a,ixl
        add a,4
        ld ixl,a
        cp low parts_end
        jr nz,.n
        ret
; attributes 2 to 4: L = the 9th bit of x, D = pattern, E = palette << 4
rest:   ld a,e
        or l
        SPR
        ld a,d
        srl a
        set 7,a                 ; SET keeps the carry: the pattern's lowest bit
        set 6,a
        SPR
        ld a,0x80
        jr nc,.e
        ld a,0xC0
.e:     SPR
        ret

; B sprites not shown. AF, B lost
hide:   xor a
        SPR
        SPR
        SPR
        ld a,0x40
        SPR
        ld a,0x80
        SPR
        djnz hide
        ret

; DE = a place (E up, D across) + the pair at HL (across, up; bit 7 the sign). AF, HL lost
swing:  ld a,(hl)
        call .sign
        add a,d
        ld d,a
        inc hl
        ld a,(hl)
        call .sign
        add a,e
        ld e,a
        ret
.sign:  bit 7,a
        ret z
        and 0x7F
        neg
        ret
; A = the number at HL + 1 with the sign at HL (0xFF: minus); HL + 2. BC, DE kept
signed: ld a,(hl)
        inc hl
        inc a
        ld a,(hl)
        inc hl
        ret nz
        neg
        ret

; L = x, H = y on the screen: NZ when the cell there shows ink. AF, HL lost
lit:    ld a,(original)
        or a
        jr nz,.no
        ld a,h
        cp YMAX
        jr nc,.no
        push de
        ld a,l
        rrca
        rrca
        rrca
        and 31
        ld e,a
        ld a,h
        and 0xF8
        ld l,a
        ld h,HW_ATTR >> 10
        add hl,hl
        add hl,hl
        ld a,l
        or e
        ld l,a
        pop de
        ld a,(hl)
        ld l,a
        rrca
        rrca
        rrca
        xor l
.neglit: and 7
        ret
.no:    xor a
        ret

; ---- shots: sprites 12-48, one a record ----
shots:  ld bc,HW_PORT_SPRITE_SLOT
        ld a,S_SHOTS
        out (c),a
        ld ix,SITE_LOCAL_ENEMY_RECORDS
        ld a,(SITE_LOCAL_ENEMY_COUNT)
        ld b,a
        ld a,NGUNS
        sub b
        ld c,a                  ; sprites without a gun
        inc b
        jr .in
.n:     push bc
        call enemy
        ld de,18                ; not-address: a record's length
        add ix,de
        pop bc
.in:    djnz .n
        ld b,c
        ld a,b
        or a
        call nz,hide
        ld ix,SITE_LOCAL_SHOT_RECORDS
        ld b,4
.own:   push bc
        call own
        ld de,14                ; not-address: a record's length
        add ix,de
        pop bc
        djnz .own
        ret

none:   ld b,1
        jp hide

; IX = an enemy shot's record: its sprite. AF, BC, DE, HL lost
enemy:  ld a,(ix+4)
        or a
        jr z,none
        ld a,(ix+0)
        cp (ix+14)
        jr nz,.on
        ld a,(ix+2)
        cp (ix+16)
        jr z,none               ; still at the gun: made in this pass, not drawn yet
.on:    ld a,(ix+1)
        or (ix+3)
        jr nz,none
        ld a,(ix+0)
        dec a
        cp 0xFD
        jr nc,none              ; the original draws x 1-253
        ld a,(ix+2)
        sub 3
        cp 0x92
        jr nc,none              ; and y 3-148
        ld b,(ix+0)
        ld a,BASE + 2
        sub (ix+2)
        ld c,a
        ld de,P_CROSS*256 + C_CROSS
        jr single

; IX = the record of one of the ship's shots: its sprite. AF, BC, DE, HL lost
own:    ld a,(ix+0)
        or a
        jp z,none
        ld a,(ix+1)
        or a
        jp z,none               ; made in this pass, not drawn yet
        ld a,(ix+12)
        cp 32
        jp nc,none
        ld a,(ix+13)
        cp 19
        jp nc,none
        ld l,(ix+6)             ; the picture: a cross of 3 x 3 somewhere in one cell, cut at the cell's edges
        ld h,(ix+7)
        ld bc,8*256
.f:     ld a,(hl)
        or a
        jr z,.no
        dec a
        and (hl)
        jr z,.one
        ld e,c                  ; two or three pixels: the middle row
        jr .no
.one:   ld d,(hl)               ; one pixel: above or below the middle
.no:    inc hl
        inc c
        djnz .f
        ld c,e
        ld a,d
        ld b,0xFF
.b:     inc b
        rla
        jr nc,.b
        ld a,(ix+8)
        ld e,a
        and 31
        add a,a
        add a,a
        add a,a
        add a,b
        ld b,a
        ld a,e
        rrca
        rrca
        and 0x38
        add a,c
        ld c,a
        ld a,(ix+9)
        and 0x18
        add a,a
        add a,a
        add a,a
        add a,c
        ld c,a
        ld de,P_OWN*256 + C_OWN

; one small sprite: B, C = its middle, D, E as quad. AF, BC, HL lost
single: ld h,c
        ld l,b
        call lit
        jp z,none
        ld h,30                 ; border 32, less the picture's 2 pixels left of its middle
        ld a,b
        add a,h
        SPR
        ld l,0
        rl l
        ld a,c
        add a,h
        SPR
        jp rest

; the four parts: added to the middle for the sprite's place (border 32, less 16), and the point whose cell is asked
original: db 0                  ; the option `Original see-through` has 1 here: no sprite is shown, the game's own lines stand
        ALIGN 32
parts:  db 16,16,-4,-4, 32,16,3,-4, 16,32,-4,3, 32,32,3,3
parts_end:
page_end:
V_SHIP  EQU 0x3F00              ; not-address: the hooks' variables, in their own page: the ship's place
V_SPD   EQU 0x3F02              ; not-address: the caller's speed
V_LAST  EQU 0x3F04              ; not-address: the video line at the last look
V_EL    EQU 0x3F06              ; not-address: lines since the scroll began
V_TRY   EQU 0x3F08              ; not-address: looks left
V_WANT  EQU 0x3F0A              ; not-address: lines the original takes
V_WAITS EQU 0x3F0C              ; not-address: 1: the screen's memory makes the CPU wait, 2: not, 0: not measured yet

; ==== start-up, called once by the stub =============================================================================
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x15,0          ; sprites off while they are set up
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        nextreg 0x53,PATPAGE    ; slot 3 for a moment
        ld a,32
        call up
        nextreg 0x53,PATPAGE+1
        ld a,21
        call up
        nextreg 0x53,11         ; the game's own page back
        nextreg 0x43,0x20       ; sprite palette 1 for writes, auto-increment off
        ld hl,palette
        ld d,0
.c:     ld a,d
        nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        inc d
        ld a,d
        cp 80
        jr nz,.c
        nextreg 0x4B,0
        nextreg 0x1C,0x02       ; the clip window: the whole screen
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01       ; sprites on, the higher number in front
        ret
; A times 256 pattern bytes from memory slot 3
up:     ld hl,0x6000            ; not-address: memory slot 3, setup only
        ld bc,0x005B            ; not-address: the sprite pattern port, 256 bytes
.b:     otir
        dec a
        jr nz,.b
        ret
; 5 types x 16 colours, RRRGGGBB: 0 clear, 1 the figure's colour, 2 its inside, 3 the outline's, 4-15 the Spectrum's for painting
        MACRO TYPE body
        db 0,body,0x00,0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0xE0,0x1C,0x1F,0xFC,0xFF
        ENDM
palette:
        TYPE 0xB6               ; ship (the player): dark white
        TYPE 0xFC               ; pod: bright yellow
        TYPE 0x1F               ; shield: bright cyan
        TYPE 0xFF               ; own shots: bright white
        TYPE 0xE0               ; enemy shots: bright red
setup_end:

        SAVEBIN "thrust_tramp.bin",SITE_LOCAL_FREE,tramp_end-SITE_LOCAL_FREE
        SAVEBIN "thrust_page.bin",0x2000,page_end-0x2000      ; not-address: slot 1
        SAVEBIN "thrust_setup.bin",0xD000,setup_end-0xD000    ; not-address: the stub's setup origin
