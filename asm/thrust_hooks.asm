; Thrust (Firebird 1986, 48K) - ship, pod, shield and shots as hardware sprites over the unchanged screen.
; Engine nexclash/thrust.py, facts games/thrust.md, places docs/sites/thrust.json (SITE_* names).
;
; The game draws everything as line art on the shown screen and finds crashes and hits by reading those pixels, so every
; write and every test stays. Where each figure is, its angle and whether it is shown are in memory at a few moments; the
; hooks read that and set 49 sprites that cover the line art exactly (solid inside, 1-pixel outline). They write nothing in
; the game's memory and give back every register, the flags and R. The Kempston part (h_keys, h_poll, h_start) is apart from that.
;   t_pass    after the frame's wait, before the beam reaches the play area: all sprites
;   t_copy    the land is about to move by a cell (two frames of copying at any beam place, the line ship moving with it): waits
;             until the beam has left the play area, then the game copies, erases and draws at 28 MHz
;   t_copied  the land has moved: ship, pod and shield at their new places (the shots' own records move later)
;   t_drawn   everything is drawn again: the caller's speed back, and the time the original took is waited out
;   t_own, t_enemy, t_pod  the game is about to erase, move and draw a shot or the pod, at any beam place: waits until the beam is
;             clear of its lines, then that runs at 28 MHz; the hook behind it (t_owned, t_enemied, t_podded) sets the sprite
;             before the beam can be there. t_hit: a shot that hits has been taken off the screen: its sprite too
;   t_clear   the play area is to be wiped: waits as t_copy, every sprite off, the wipe at 28 MHz; t_wiped gives its time back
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
P_ABOVE EQU 106         ; not-address: only the arm above the middle: an enemy shot just under the play area
P_BELOW EQU 107         ; not-address: only the arm below: one just over it
C_SHIP  EQU 0x00        ; not-address: palette offsets << 4
C_POD   EQU 0x10        ; not-address
C_RING  EQU 0x20        ; not-address
C_OWN   EQU 0x30        ; not-address
C_CROSS EQU 0x40        ; not-address
S_POD   EQU 4           ; not-address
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
; A hook in front of a routine (t_own, t_enemy, t_clear) writes the address of the hook behind it over the return address on the
; stack: the routine meets its own stack depth
t_pass: TRAMP h_pass
        ld a,(SITE_LOCAL_LOST)
        ret
t_copy: TRAMP h_copy
        jp SITE_LOCAL_COPY
        ds SITE_LOCAL_FREE + 0x2E - $,0         ; 0xC8C8 and 0xC8C9 stay zero: 0xB77E reads a random byte at an address n * 257
t_copied: TRAMP h_copied
        jp SITE_LOCAL_GUNS
t_drawn: TRAMP h_drawn
        jp SITE_LOCAL_OWN_MOVE
t_own:  TRAMP h_own
        jp SITE_LOCAL_OWN_ONE
t_owned: TRAMP h_owned
        jp SITE_LOCAL_OWN_DRAWN + 3
t_enemy: TRAMP h_enemy
        jp SITE_LOCAL_ENEMY_PLOTTER
t_enemied: TRAMP h_enemied
        jp SITE_LOCAL_ENEMY_DRAWN + 3
t_pod:  TRAMP h_pod
        jp SITE_LOCAL_POD_PLOTTER
tramp_end:
; the rest in the printer buffer, behind the start-up tail and 0x5B5B (n * 257 again)
        ORG SITE_LOCAL_LOW_FREE
t_podded: TRAMP h_podded
        ld a,(SITE_LOCAL_FRAMES_LOW)
        ret
t_clear: TRAMP h_clear
        push ix
        ld ix,SITE_LOCAL_LINES
        jp SITE_LOCAL_WIPE + 6
t_wiped: push hl                ; the wipe's caller goes here
        TRAMP h_wiped
        ret
t_hit:  ld (ix+0),0
        TRAMP h_hit
        ret
; Kempston, our addition. t_keys: in place of the game's key read, called there only while K has chosen it (`choose`)
t_keys: call SITE_LOCAL_KEY_READ
        TRAMP h_keys
        ret
t_poll: TRAMP h_poll            ; A = the last key, as the displaced load, or what h_poll makes of it
        ret
t_start: TRAMP h_start
        ret
t_menu: call SITE_LOCAL_PRINT   ; the key screen's last line, then ours, by the game's own printer
        ld hl,menu_line
        jp SITE_LOCAL_PRINT
menu_line: db 0x16,18,10,"K...KEMPSTON",0xFF       ; not-address: AT line, column
low_end:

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
        call ended
        pop ix
        call speed_out
neg_r:  LEAVE 0x74              ; not-address: 1 - 7 - 6

; the return address the caller of the hooked routine pushed lies 12 bytes up (AF, the hook's own return, four pushes)
        MACRO COMEBACK address
        ld hl,12                ; not-address
        add hl,sp
        ld (hl),low address
        inc hl
        ld (hl),high address
        ENDM

; ---- the small figures: in front of the game's erase, move and draw ----
h_own:  ENTER
        push ix
        ld ix,(SITE_LOCAL_OWN_RECORD)
        ld a,(ix+0)
        or a
        jr z,.idle              ; no shot: nothing is drawn, no hook behind
        call speed_in
        ld a,(ix+13)
        cp 19
        jr nc,.go               ; outside the play area
        call middle
        ld a,c
        ld e,a
        call clear
.go:    pop ix
        COMEBACK t_owned
        jr .out
.idle:  pop ix
.out:   LEAVE 0x75              ; not-address: 1 - 7 - 5
h_owned: ENTER
        push ix
        call own_now
        pop ix
        call speed_out
        LEAVE 0x75              ; not-address: - 6 - 5: no CALL to here
h_hit:  ENTER                   ; IX = the record, just ended; inside the shot's 28 MHz
        push ix
        call own_now
        pop ix
        LEAVE 0x73              ; not-address: 2 - 9 - 6: the NOP left at the site counts too
h_enemy: ENTER
        call speed_in
        xor a
        ld (V_SEEN),a
        ld a,(ix+1)
        or (ix+3)
        jr nz,.go               ; outside the play area: moved and not drawn in this pass
        ld a,(ix+2)
        sub 3
        cp 0x95
        jr nc,.go
        ld a,1
        ld (V_SEEN),a
        ld a,BASE + 2
        sub (ix+2)
        ld e,a
        call clear
.go:    COMEBACK t_enemied
        LEAVE 0x75              ; not-address: 1 - 7 - 5
h_enemied: ENTER
        push ix
        pop hl
        ld bc,SITE_LOCAL_ENEMY_RECORDS
        ld de,18                ; not-address: a record's length
        ld a,S_SHOTS
        call number
        ld a,(V_SEEN)
        or a
        jr z,.away
        call enemy
        jr .set
.away:  ld a,(ix+4)             ; outside the play area the game erases nothing: an arm left on the edge stays, and its sprite
        or a
        call z,none
.set:   call speed_out
        LEAVE 0x75              ; not-address: - 6 - 5
h_pod:  ENTER                   ; two routines, erase and draw; h_podded is behind both
        ld a,(SITE_LOCAL_POD_HELD)
        or a
        jr z,.out
        call speed_in
        call pod_place
        ld a,(V_PODY)           ; the lines of the old place and the new
        ld e,c
        cp c
        jr c,.new
        ld e,a
        ld a,c
.new:   sub 6 + 9               ; the ring's half and what the work may take
        ld d,a
        ld a,e
        add a,7
        ld e,a
        call clear.between
        ld a,1
        ld (V_ON),a
.out:   LEAVE 0x75              ; not-address: 1 - 7 - 5
h_podded: ENTER
        ld a,(V_ON)
        or a
        jr z,.out
        xor a
        ld (V_ON),a
        push ix
        ld bc,HW_PORT_SPRITE_SLOT
        ld a,S_POD
        out (c),a
        ld a,1
        ld (V_PODON),a
        call pod_place          ; also a pod lost in this very draw: the game takes it off in its next pass
        call pod_show
        pop ix
        call speed_out
.out:   LEAVE 0x74              ; not-address: 1 - 7 - 6

; ==== Kempston: our addition, the game has none =====================================================================
; Chosen by K on the key screen and turned on and off by K on the high score page. Only then does the game's key read (one
; CALL) go through t_keys: for a keyboard player that code is the game's own, and port 0x1F is never read.

; behind the game's key read: a direction or button held clears the game's own flag of that key, as the key does
h_keys: ENTER
        ld a,1
        ld (V_FIRE),a           ; fire held at the game's end does not start the next one
        call stick
        ld hl,SITE_LOCAL_KEYS_NOW       ; thrust, left, right, shield, fire: 0 = held
        ld c,a
        and 0x28                ; up, button 2
neg_up: call nz,held
        inc hl
        bit 1,c
neg_left: call nz,held
        inc hl
        bit 0,c
        call nz,held
        inc hl
        bit 2,c
        call nz,held
        inc hl
        bit 4,c
        call nz,held
        LEAVE 0x74              ; not-address: - 7 - 5: the trampoline's own CALL is one more
held:   ld (hl),0
        ret

; A = the joystick: right, left, down, up, fire, button 2 in bits 0-5. Left and right at once is no joystick: nothing held
stick:  in a,(0x1F)             ; not-address: the Kempston port
        ld c,a
        and 3
        cp 3
        ld a,c
.negboth: ret nz
        xor a
        ret

; the key screen waits for a key: K chooses the joystick and goes on as N does, N the keys alone
h_poll: ENTER
        ld hl,11                ; not-address: the A the trampoline gives back
        add hl,sp
        ld a,(SITE_LOCAL_LAST_KEY)
        ld (hl),a
        cp 'n'
        jr z,.keys
        or 0x20                 ; K with CAPS too
        cp 'k'
        jr nz,.out
        ld (hl),'n'
        ld a,1
        call choose
        jr .out
.keys:  xor a
        call choose
.out:   LEAVE 0x75              ; not-address: 1 - 7 - 5

; the high score page waits for a key, once a frame: K turns the joystick on and off and says so, any other key starts as
; before, and so does the joystick's fire, pressed there anew
h_start: ENTER
        ld hl,SITE_LOCAL_LAST_KEY
        ld a,(hl)
        or 0x20                 ; K with CAPS too
        cp 'k'
        jr nz,.other
        ld (hl),0
        ld a,(V_KDOWN)          ; the same press still, repeated
        or a
        jr nz,.other
        ld a,(V_KEMP)
        xor 1
        call choose
.other: ld a,0xBF               ; not-address: the half row H to ENTER, bit 2 = K
        in a,(0xFE)
        cpl
        and 4
        ld (V_KDOWN),a
        ld a,(V_KEMP)
        or a
.negport: jr z,.nofire
        call stick
        and 0x10
        ld hl,V_FIRE
        ld b,(hl)
        ld (hl),a
        jr z,.nofire
        inc b
        djnz .nofire            ; held since before
        ld a,' '
        ld (SITE_LOCAL_LAST_KEY),a
.nofire: ld hl,11               ; not-address: as h_poll
        add hl,sp
        ld a,(SITE_LOCAL_LAST_KEY)
        ld (hl),a
        or a
        call z,page_line
        LEAVE 0x75              ; not-address: 1 - 7 - 5

; the line on the high score page, in the page's own letters and colour, straight on the screen: the ROM's print variables stay
page_line: ld b,PAGE_LEN
        ld hl,PAGE_CELLS
.a:     ld (hl),0x46            ; not-address: bright yellow, as the page
        inc l
        djnz .a
        ld a,(V_KEMP)
        or a
        ld de,page_off
        jr z,.d
        ld de,page_on
.d:     ld hl,PAGE_AT
        ld b,PAGE_LEN
.c:     push bc
        push hl
        ld a,(de)
        inc de
        push de
        ex de,hl
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld bc,SITE_LOCAL_LETTERS
        add hl,bc
        ld b,8
.r:     ld a,(hl)
        ld (de),a
        inc hl
        inc d
        djnz .r
        pop de
        pop hl
        pop bc
        inc l
        djnz .c
        ret
page_off: db "k`kempston`off"
PAGE_LEN EQU $ - page_off
page_on: db "k`kempston`on`"
PAGE_AT EQU HW_SCREEN + 0x1000 + 3*32 + 10      ; not-address: line 19, column 10
PAGE_CELLS EQU HW_ATTR + 19*32 + 10             ; not-address

; A = 1: Kempston on, 0: off. The connectors' mode (NR 0x05) goes with it, 60 Hz and scandoubler as they are: both to the mode
; that answers on port 0x1F, so a joystick set to other keys (the option `Joystick: keys` too) presses none meanwhile, and
; a Mega Drive pad stays one. AF, BC, HL lost
choose: ld hl,V_KEMP
        cp (hl)
        ret z
        ld (hl),a
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,5                  ; not-address: NR 0x05, joystick modes
        out (c),a
        inc b
        in a,(c)
        ld l,a
        and 0x05                ; not-address: 60 Hz, scandoubler
        ld h,a
        ld a,(V_KEMP)
        or a
        jr z,.off
        ld a,l
        ld (V_MODES),a
        ld a,h
        or 0x50                 ; not-address: 001 and 001
        ld h,a
        ld a,l                  ; 101 and 110, a pad: 101
        and 0xC8
        cp 0x48
        jr z,.pad1
        cp 0x88
        jr nz,.two
.pad1:  set 3,h
.two:   ld a,l
        and 0x32
        cp 0x12
        jr z,.pad2
        cp 0x22
        jr nz,.on
.pad2:  set 1,h
.on:    out (c),h
        ld hl,t_keys
        jr .site
.off:   ld a,(V_MODES)
        and 0xFA                ; not-address: both connectors' bits
        or h
        out (c),a
        ld hl,SITE_LOCAL_KEY_READ
.site:  ld (SITE_LOCAL_KEY_CALL + 1),hl
        ld a,1
        ld (V_FIRE),a
        ld (V_KDOWN),a
        ret

; the sprite of the ship's shot in work
own_now: ld ix,(SITE_LOCAL_OWN_RECORD)
        ld hl,(SITE_LOCAL_OWN_RECORD)
        ld bc,SITE_LOCAL_SHOT_RECORDS
        ld de,14                ; not-address: a record's length
        ld a,S_OWN
        call number
        jp own

; waits while the beam is on the lines round E, a shot's middle: 7 above and below for its arms and its next step, 5 before
; for the work; clear.between: lines D to E. AF, BC, DE, HL lost
clear:  ld a,e
        sub 7 + 5
        ld d,a
        ld a,e
        add a,8
        ld e,a
.between: ld hl,0
        ld (V_TRY),hl
.w:     push de
        call line
        pop de
        ld a,h
        or a
        ret nz                  ; under the picture
        ld a,l
        cp d
        ret c
        cp e
        ret nc
        ld hl,(V_TRY)
        dec hl
        ld (V_TRY),hl
        ld a,h
        or l
        jr nz,.w                ; Z: no line counter
        ret

; ---- the wipe ----
h_clear: ENTER
        di
        call speed_in
        ld a,(V_WAITS)
        or a
        call z,measure
        di
        call off_view
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld b,NSPR
neg_cl: call hide
        xor a
        ld (V_PODON),a
        ld hl,V_SHOWN + S_SHOTS
        ld b,NGUNS + 4
.off:   ld (hl),0
        inc hl
        djnz .off
        ld hl,12                ; not-address: as COMEBACK, the caller kept
        add hl,sp
        ld e,(hl)
        ld (hl),low t_wiped
        inc hl
        ld d,(hl)
        ld (hl),high t_wiped
        ld (V_RET),de
        ei
        LEAVE 0x74              ; not-address: 4 - 7 - 9
h_wiped: ENTER
        di
        ld hl,12                ; not-address: the place t_wiped left for it
        add hl,sp
        ld de,(V_RET)
        ld (hl),e
        inc hl
        ld (hl),d
        ld hl,T_WIPE
        ld a,(V_WAITS)
        dec a
        jr z,.w
        ld hl,T_WIPE_FREE
.w:     call wait_out
        call speed_out
        ei
        LEAVE 0x74              ; not-address: - 7 - 5

; HL = a record, BC = the first, DE = their length, A = the first one's sprite: that record's sprite is written next
number: or a
        sbc hl,bc
        ld bc,HW_PORT_SPRITE_SLOT
.n:     or a
        sbc hl,de
        jr c,.out
        inc a
        jr .n
.out:   ld (V_SLOT),a
        out (c),a
        ret

h_copied: ENTER                 ; at 28 MHz since h_copy
        push ix
        ld a,(SITE_LOCAL_POD_HELD)
        ld (V_PODON),a          ; drawn before the beam is back
        call figures
        ld a,(SITE_LOCAL_LAND_WAY + 1)
        or a
        jr z,.still
        ld a,(SITE_LOCAL_LAND_WAY)      ; the shots on the screen have moved with the land, their records follow later
        ld hl,0
        bit 1,a
        jr z,.a
        ld l,8
.a:     bit 4,a
        jr z,.b
        ld l,-8
.b:     bit 2,a
        jr z,.c
        ld h,8
.c:     bit 3,a
        jr z,.d
        ld h,-8
.d:     ld (V_DX),hl
.still: call shots
        ld hl,0
        ld (V_DX),hl
        pop ix
        LEAVE 0x75              ; not-address: 1 - 7 - 5

; ---- the scroll: when the copy may start, and its own time ----
h_copy: ENTER
        di                      ; interrupts are always on here; the original's copy runs with them off too
        call speed_in
        ld a,(SITE_LOCAL_LAND_WAY + 1)
        or a
        call nz,off_view        ; else nothing will be copied
        ei
        LEAVE 0x75              ; not-address: 1 - 7 - 5

; starts the count of lines, and waits until the beam is under the play area and will not be back for a while
off_view: call line
        ld (V_LAST),hl
        ld hl,0
        ld (V_EL),hl
        ld (V_TRY),hl
.w:     ld hl,(V_LAST)
        ld a,h
        or a
        jr nz,.poll
        ld a,l
        cp GO_LO
        jr c,.poll
        cp GO_HI
        ret c
.poll:  call tick
        jr nz,.w                ; Z: no line counter
        ret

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
.open:  call wait_out
.done:  call speed_out
        ei
        LEAVE 0x75              ; not-address: 1 - 7 - 5

; waits until HL lines have passed since off_view
wait_out: ld a,(V_SPD)          ; the original at a faster clock is faster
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
        ret z
        ld hl,(V_EL)
        ld de,(V_WANT)
        or a
        sbc hl,de
.negpad: jr c,.w
        ret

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
T_WIPE  EQU 658                 ; not-address: the wipe, with and without waits
T_WIPE_FREE EQU 524             ; not-address

; ---- the sprites: written in the order of their numbers through port 0x57, five bytes each ----
        MACRO SPR
        out (0x57),a            ; not-address: the sprite attribute port
        ENDM
; shield, pod, ship: sprites 0-11
figures: call ink
        ld bc,HW_PORT_SPRITE_SLOT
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
        ld a,(SITE_LOCAL_SHIELD_TURN)   ; the game draws it every second pass: 1, this is the one
        or a
.negturn: jr z,.noring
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
.pod:   ld a,(V_PODON)          ; shown only since the game drew it: a life can begin with it in tow, drawn after the ship
        or a
        jr z,.nopod
        ld a,(SITE_LOCAL_POD_HELD)
        or a
        jr z,.lostpod
        ld a,(SITE_LOCAL_POD_LOST)
        or a
        jr nz,.lostpod
        call pod_place
        call pod_show
        jr .ship
.lostpod: xor a
        ld (V_PODON),a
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

        jr quad

; the lines of ship, pod, shield and own shots have the colour of this level's sky cells, as the original draws them: from the
; game's own byte, written when it changes. AF, BC, DE, HL lost
ink:    ld a,(SITE_LOCAL_SKY_COLOUR)
        and 7
        ld hl,V_INK
        cp (hl)
        ret z
        ld (hl),a
        ld e,a
        ld d,0
        ld hl,inks
        add hl,de
        ld c,(hl)
        ld a,1                  ; not-address: entry 1 of the first four figure types
        ld b,4
.k:     nextreg 0x40,a
        ld l,a
        ld a,c
        nextreg 0x41,a
        ld a,l
        add a,16
        djnz .k
        ret
inks:   db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6     ; the Spectrum's colours, not bright

; B, C = the pod's middle. AF, DE, HL lost
pod_place: ld de,(SITE_LOCAL_MID)
        ld hl,(SITE_LOCAL_POD_SWING)
        call swing
        ld b,d
        ld a,BASE
        sub e
        ld c,a
        ret
pod_show: ld a,c
        ld (V_PODY),a
        ld de,P_POD*256 + C_POD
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
; A shot is shown by its own hook only, when the game has drawn it: V_SHOWN has a byte a sprite. The others go through all of
; them: `ended` takes off the ones whose record has ended elsewhere, `shots` moves the shown ones with the land
ended:  ld hl,ended_one
        jr walk
shots:  ld hl,shots_one
walk:   ld (V_DO + 1),hl
        ld a,0xC3               ; JP
        ld (V_DO),a
        ld a,S_SHOTS
        ld (V_SLOT),a
        ld ix,SITE_LOCAL_ENEMY_RECORDS
        ld b,NGUNS
.n:     push bc
        ld a,(ix+4)
        ld hl,enemy
        call V_DO
        ld de,18                ; not-address: a record's length
        add ix,de
        pop bc
        djnz .n
        ld ix,SITE_LOCAL_SHOT_RECORDS
        ld b,4
.own:   push bc
        ld a,(ix+0)
        ld hl,own
        call V_DO
        ld de,14                ; not-address: a record's length
        add ix,de
        pop bc
        djnz .own
        ret
; A = the record's mark (0: ended), HL = its routine, V_SLOT = its sprite; V_SLOT + 1
ended_one: ld c,a
        call is_shown
        jr z,next
        ld a,c
        or a
        jr nz,next
        call slot
        call none
        jr next
shots_one: call is_shown
        jr z,next
        dec a
        jr z,.whole
        call slot               ; an arm on the edge: it goes, or stays behind as the land's
        call none
        jr next
.whole:
        push hl
        call slot
        pop hl
        ld de,next
        push de
        jp (hl)
next:   ld hl,V_SLOT
        inc (hl)
        ret
; A = the byte of sprite V_SLOT, DE = its place, Z: not shown. HL, BC kept
is_shown: ld a,(V_SLOT)
        ld e,a
        ld d,V_SHOWN >> 8
        ld a,(de)
        or a
        ret
slot:   ld bc,HW_PORT_SPRITE_SLOT
        ld a,(V_SLOT)
        out (c),a
        ret

; the sprite of V_SLOT not shown. AF, B, DE lost
none:   call is_shown
        xor a
        ld (de),a
        ld b,1
        jp hide

; IX = an enemy shot's record: its sprite. AF, BC, DE, HL lost
enemy:  ld a,(ix+4)
        or a
        jr z,none
        ld a,(ix+1)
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
        call middle
        ld de,P_OWN*256 + C_OWN

        jr single

; IX = the record of one of the ship's shots: B, C = its middle. AF, DE, HL lost
middle: ld l,(ix+6)             ; the picture: a cross of 3 x 3 somewhere in one cell, cut at the cell's edges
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
        ret

; one small sprite: B, C = its middle, D, E as quad. AF, BC, HL lost
single: ld a,1
        ld (V_EDGE),a
        ld hl,(V_DX)            ; not 0 only while the land has moved and the records have not
        ld a,h
        or l
        jr z,.there
        ld a,l
        add a,b
        ld b,a
        sbc a,a
        xor l
        rla
        jr c,.side
        ld a,h
        add a,c
        ld c,a
        cp GO_LO
        jr z,.under
        jp nc,none
        cp 23                   ; not-address: the line over the play area
        jr z,.over
        jp c,none
.there: ld h,c
        ld l,b
.ask:   call lit
        jp z,none
        ld a,(V_EDGE)
        call .mark
        ld a,b
        add a,30                ; border 32, less the picture's 2 pixels left of its middle
        SPR
        ld l,0
        rl l
.down:  ld a,c
        add a,30
        SPR
        jp rest
; the land took an enemy shot's middle over an edge and left one arm on the last line (the ship's shots end at their cell)
.under: ld h,c
        dec h
        ld a,P_ABOVE
        jr .arm
.over:  ld h,c
        inc h
        ld a,P_BELOW
.arm:   ld l,a
        ld a,2
        ld (V_EDGE),a
        ld a,d
        cp P_CROSS
        jp nz,none
        ld d,l
        ld l,b
        jr .ask
; past the left edge (the middle at -1) or the right (at 256)
.side:  ld a,d
        cp P_CROSS
        jp nz,none
        ld a,h
        add a,c
        ld c,a
        ld a,b
        inc a
        jr z,.left
        dec a
        jp nz,none
        ld l,255
        ld h,c
        call lit
        jp z,none
        ld a,2
        call .mark
        ld a,30                 ; 256 + 30
        SPR
        ld l,1
        jr .down
.left:  ld l,a
        ld h,c
        call lit
        jp z,none
        ld a,2
        call .mark
        ld a,29                 ; - 1 + 30
        SPR
        ld l,0
        jr .down
; V_SHOWN of this sprite = A: 1 the whole shot, 2 an arm on the edge
.mark:  push de
        push af
        call is_shown
        pop af
        ld (de),a
        pop de
        ret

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
V_DX    EQU 0x3F0E              ; not-address: how far the land has moved ahead of the shots' records: across, down
V_PODY  EQU 0x3F10              ; not-address: the pod's middle line at its last sprite
V_ON    EQU 0x3F11              ; not-address: h_pod has begun
V_SEEN  EQU 0x3F14              ; not-address: the enemy shot in work was in the play area before its move
V_SLOT  EQU 0x3F15              ; not-address: the sprite being written
V_PODON EQU 0x3F1A              ; not-address: the pod is on the screen
V_EDGE  EQU 0x3F19              ; not-address: what V_SHOWN gets: 1, or 2 for an arm on the edge
V_KEMP  EQU 0x3F1C              ; not-address: Kempston is chosen
V_FIRE  EQU 0x3F1D              ; not-address: its fire was held at the last look
V_KDOWN EQU 0x3F1E              ; not-address: the K key was held at the last look
V_MODES EQU 0x3F1F              ; not-address: NR 0x05 before it was chosen
V_INK   EQU 0x3F1B              ; not-address: the colour the figures have now, 0-7
V_DO    EQU 0x3F16              ; not-address: JP to what `walk` does with each record
V_SHOWN EQU 0x3E00              ; not-address: a byte a sprite number: the shot is shown
V_RET   EQU 0x3F12              ; not-address: the wipe's caller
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
        ld a,22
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
        nextreg 0x1C,0x02       ; the clip window: the play area, nothing over panel or border
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,24
        nextreg 0x19,GO_LO - 1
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
        TYPE 0xB4               ; ship (the player): the first level's yellow; `ink` gives these four each level's colour
        TYPE 0xB4               ; pod
        TYPE 0xB4               ; shield
        TYPE 0xB4               ; own shots
        TYPE 0xE0               ; enemy shots: bright red
setup_end:

        SAVEBIN "thrust_tramp.bin",SITE_LOCAL_FREE,tramp_end-SITE_LOCAL_FREE
        SAVEBIN "thrust_low.bin",SITE_LOCAL_LOW_FREE,low_end-SITE_LOCAL_LOW_FREE
        SAVEBIN "thrust_page.bin",0x2000,page_end-0x2000      ; not-address: slot 1
        SAVEBIN "thrust_setup.bin",0xD000,setup_end-0xD000    ; not-address: the stub's setup origin
