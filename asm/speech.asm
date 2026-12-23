; Speech engine (milestone M1): SP0256 allophone speech for the Next from an SPB1 PCM bank, plus the Currah uSpeech
; direct front-end (docs/SPEECH.md). Assembled by tools/asm2profile.py speech into docs/profiles/speech.json; built
; into a .nex by nexclash/speech.py. Opt-in per build: no existing build changes.
;
; Where it runs:
; - stubs: alt ROM image 1 (the build's copy of the 48K ROM) at 0x3B00-0x3C7F (all 0xFF in the 48K ROM; below the
;   start-up tail 0x3C80 and register block 0x3CE0; above SD save's stubs 0x3880-0x3AFF). A patched game site
;   (LD (1000),A / LD A,(1000) / LD (3000),A / LD (3001),A / LD (0038),A / LD A,(0038) / LD A,(0039), or a CALL in
;   the game's interrupt routine) becomes CALL <stub>. The stub keeps every register and flag of the game (a read
;   returns its byte in A, flags kept), turns interrupts off, maps the module page at slot 0 (0x0000), calls it,
;   puts the ROM back and turns interrupts on again if they were on.
; - the module: page MODP at slot 0 while it runs, with its own stack; 28 MHz while it runs, the game's speed after.
;   The bank: SPB1 file in consecutive pages from BANKP; each entry's page is mapped at slot 1 (0x2000) while its
;   samples are read, then slot 1 is the ROM again.
; - sound: the copper writes NextReg 0x2D (DAC A+D) once per raster line (slot k: WAIT line k, MOVE 0x2D,sample;
;   k = 0..310, restart each frame: 311 samples a frame, ~15.6 kHz). The copper list is a ring: each call writes the
;   slots the beam has passed since the last call (they play one frame later), so it needs a call at least once a
;   frame: the game's own speech calls, its busy polls, or a tick site in its interrupt routine. The zxnDMA is not
;   used: its source must be in the 64K map, where the bank cannot stay while the game runs.
; - pitch: the 7% higher oscillator (0x3001 / bit 6) = a faster step through the samples (STEP_HI vs STEP_LO, 8.8).
; Chip model: one-deep latch (a write while one waits overwrites it), busy (status bit 0) = speaking or latch full,
; the last allophone's final frame repeats until another code (SPB1 loop), a pause ends in silence.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_iff.asm"  ; macros only: HLIB_IFF_DI / HLIB_IFF_EI

MODP    EQU 84                  ; the module's page (bank 42, first 8K); bank pages from BANKP (config)
SLOTS   EQU 311                 ; copper ring slots: lines 0..310 (311-line 128K frames too)
SILBUF  EQU 0x1000              ; 2048 x 0x80: pauses read here (longest PA5 = 1929 samples)
FN_W    EQU 0
FN_W6   EQU 1
FN_R    EQU 2
FN_P0   EQU 3
FN_P1   EQU 4
FN_TOGW EQU 5
FN_TOGR EQU 6
FN_R39  EQU 7
FN_TICK EQU 8
FN_IRQ  EQU 9                   ; the Currah ROM path: from the 48K ROM's IM 1 routine (alt ROM 0x004A CALL)
WS_HEAD EQU 0xFF51              ; Currah workspace (manual chapter 6): FIFO head (next allophone), filled downward
WS_PTR  EQU 0xFF54              ; buffer pointer: next free byte, one below the last item (0xFF51 = empty)
WS_FLAG EQU 0xFF57              ; flag byte: bit 1 key voice on; bits 7 and 2 cleared every interrupt
SV_RAMTOP EQU 23730
SV_VARS EQU 23627
SV_ELINE EQU 23641
SV_ERRNR EQU 23610
SV_FLAGS EQU 23611
ST_IDLE EQU 0
ST_PLAY EQU 1
ST_SUS  EQU 2

; ---------------------------------------------------------------------------------------------- stubs (alt ROM)
        ORG 0x3B00
st_w:   push af
        push bc
        ld b,FN_W
        jr st_common
st_w6:  push af
        push bc
        ld b,FN_W6
        jr st_common
st_r:   push af
        push bc
        ld b,FN_R
        jr st_common
st_p0:  push af
        push bc
        ld b,FN_P0
        jr st_common
st_p1:  push af
        push bc
        ld b,FN_P1
        jr st_common
st_togw:
        push af
        push bc
        ld b,FN_TOGW
        jr st_common
st_togr:
        push af
        push bc
        ld b,FN_TOGR
        jr st_common
st_r39: push af
        push bc
        ld b,FN_R39
        jr st_common
st_irq: push af
        push bc
        ld b,FN_IRQ
        jr st_common
st_tick:
        push af
        push bc
        ld b,FN_TICK
st_common:
        ld c,a                  ; C = the game's A
        HLIB_IFF_DI             ; P/V = the game's IFF, read twice: an interrupt can fake one "off"
        push af
        ld a,MODP
        nextreg 0x50,a          ; the module at slot 0
        call m_entry            ; may put a result into the A pushed first (read functions)
        ld a,0xFF
        nextreg 0x50,a          ; ROM at slot 0 again
        pop af
        HLIB_IFF_EI
        pop bc
        pop af
        ret
st_end:
        SAVEBIN "speech_stubs.bin",0x3B00,st_end-0x3B00

; ---------------------------------------------------------------------------------------------- module (slot 0)
        ORG 0x0000
m_entry:
        jr m_main
        ; config, written by nexclash/speech.py (offsets fixed by these labels)
cfg_magic:
        db "SPK1"
cfg_enabled:
        db 1                    ; 0 = engine off: as if no unit were fitted (reads give the ROM's bytes)
cfg_bankp:
        db 64                   ; first page of the SPB1 bank
cfg_rom1000:
        db 0x6D                 ; Sinclair ROM bytes the game reads when the uSpeech is not paged in
cfg_rom38:
        db 0xF5
cfg_rom39:
        db 0xE5
cfg_steplo:
        db 160                  ; 8.8 step per output sample, normal pitch (bank rate / line rate)
cfg_stephi:
        db 171                  ; high pitch (x1.07)
cfg_tag:
        ds 14                   ; the bank's voice tag: a bank whose header differs disables the engine (wrong bank)
cfg_rp: db 0                    ; Currah ROM path (FN_IRQ): bit 0 on, bit 1 BASIC s$ / keys

m_main:
        ld (v_gsp),sp
        ld sp,m_stack
        push hl
        push de
        push ix
        push iy
        ex af,af'
        push af
        ex af,af'
        exx
        push bc
        push de
        push hl
        exx
        ld a,b
        ld (v_fn),a
        ld a,c
        ld (v_arg),a
        ld bc,0x243B            ; the game's CPU speed, then 28 MHz
        ld a,0x07
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (v_speed),a
        nextreg 0x07,3
        ld a,(v_inited)
        or a
        call z,init
        ld a,(cfg_enabled)
        or a
        jp z,fn_off
        call service
        ld a,(v_fn)
        cp FN_W
        jr z,fn_w
        cp FN_W6
        jr z,fn_w6
        cp FN_R
        jr z,fn_r
        cp FN_P0
        jr z,fn_p0
        cp FN_P1
        jr z,fn_p1
        cp FN_TOGW
        jr z,fn_togw
        cp FN_TOGR
        jr z,fn_togr
        cp FN_R39
        jr z,fn_r39
        cp FN_IRQ
        jp z,fn_irq
        jp m_exit               ; FN_TICK: the service was all

fn_w:   ld a,(v_paged)
        or a
        jp z,m_exit
        ld a,(v_arg)
        call say
        jp m_exit
fn_w6:  ld a,(v_paged)
        or a
        jp z,m_exit
        ld a,(v_arg)
        rlca
        rlca
        and 1
        ld (v_pitch),a
        ld a,(v_arg)
        call say
        jp m_exit
fn_r:   ld a,(v_paged)
        or a
        ld a,(cfg_rom1000)
        jr z,fn_res
        ld a,(v_latchf)
        or a
        ld a,1
        jr nz,fn_res
        ld a,(v_state)
        cp ST_PLAY
        ld a,1
        jr z,fn_res
        xor a
        jr fn_res
fn_p0:  xor a
        jr fn_p
fn_p1:  ld a,1
fn_p:   ld b,a
        ld a,(v_paged)
        or a
        jp z,m_exit
        ld a,b
        ld (v_pitch),a
        jp m_exit
fn_togw:
        ld a,(v_paged)
        xor 1
        ld (v_paged),a
        jp m_exit
fn_togr:
        ld a,(v_paged)
        xor 1
        ld (v_paged),a
        ld a,(cfg_rom38)
        jr fn_res
fn_r39: ld a,(v_paged)
        or a
        ld a,(cfg_rom39)
        jr z,fn_res
        ld a,0xF1               ; the uSpeech ROM's byte at 0x0039 (maziac's detection value): unit paged in
fn_res: ld hl,(v_gsp)           ; the game's saved A: return address, IFF AF, BC, then AF (F, A)
        ld de,7
        add hl,de
        ld (hl),a
        jp m_exit

fn_off: ld a,(v_fn)             ; engine off: reads give the ROM's bytes, nothing else happens
        cp FN_R
        ld a,(cfg_rom1000)
        jr z,fn_res
        ld a,(v_fn)
        cp FN_TOGR
        ld a,(cfg_rom38)
        jr z,fn_res
        ld a,(v_fn)
        cp FN_R39
        ld a,(cfg_rom39)
        jr z,fn_res

m_exit: nextreg 0x51,0xFF       ; ROM at slot 1 (the stub runs there)
        ld a,(v_speed)
        nextreg 0x07,a
        exx
        pop hl
        pop de
        pop bc
        exx
        ex af,af'
        pop af
        ex af,af'
        pop iy
        pop ix
        pop de
        pop hl
        ld sp,(v_gsp)
        ret

; ---------------------------------------------------------------------------------------------- init
; Once: the silence buffer, the bank check (header 'SPB1', 64 codes, 1 pitch, 8 bits, the voice tag) and a copy of
; its entry table. A bank that fails the check turns the engine off (silent, reads as no unit).
init:   ld a,1
        ld (v_inited),a
        ld a,0xFF
        ld (v_lpitch),a
        ld hl,SILBUF
        ld de,SILBUF+1
        ld bc,2047
        ld (hl),0x80
        ldir
        ld a,(cfg_bankp)
        nextreg 0x51,a
        ld hl,0x2000
        ld de,cfg_magic_spb
        ld b,4
init_m: ld a,(de)
        cp (hl)
        jr nz,init_bad
        inc hl
        inc de
        djnz init_m
        ld a,(0x2000+10)        ; count
        cp 64
        jr nz,init_bad
        ld a,(0x2000+11)        ; pitches
        cp 1
        jr nz,init_bad
        ld a,(0x2000+13)        ; bits
        cp 8
        jr nz,init_bad
        ld hl,0x2000+18
        ld de,cfg_tag
        ld b,14
init_t: ld a,(de)
        cp (hl)
        jr nz,init_bad
        inc hl
        inc de
        djnz init_t
        ld hl,(0x2000+14)       ; table offset
        ld de,0x2000
        add hl,de
        ld de,v_table
        ld bc,64*12
        ldir
        nextreg 0x51,0xFF
        ret
init_bad:
        xor a
        ld (cfg_enabled),a
        nextreg 0x51,0xFF
        ret
cfg_magic_spb:
        db "SPB1"

; ---------------------------------------------------------------------------------------------- copper start
; First speech: the copper ring of 311 x (WAIT line k / MOVE 0x2D,0x80) + HALT, the DACs on, the copper running
; (mode 11: from the top each frame). The ring's write slot starts at the beam.
copper_on:
        ld a,1
        ld (v_copper),a
        nextreg 0x62,0x00       ; stopped, index 0
        nextreg 0x61,0x00
        ld bc,0x243B
        ld a,0x60
        out (c),a
        inc b                   ; BC = 0x253B
        ld hl,0
co_l:   ld a,h
        or 0x80
        out (c),a               ; WAIT hi: 1 HHHHHH V(8) with H = 0
        out (c),l               ; WAIT lo: line
        ld a,0x2D
        out (c),a               ; MOVE 0x2D,
        ld a,0x80
        out (c),a               ; silence
        inc hl
        ld a,h
        or a
        jr z,co_l
        ld a,l
        cp SLOTS-256
        jr c,co_l
        ld a,0xFF
        out (c),a               ; HALT
        out (c),a
        ld bc,0x243B            ; DACs on (NextReg 0x08 bit 3; bit 7 written 0 = no paging unlock)
        ld a,0x08
        out (c),a
        inc b
        in a,(c)
        and 0x7F
        or 0x08
        out (c),a
        nextreg 0x2D,0x80
        nextreg 0x62,0xC0       ; run, restart each frame
        call beam
        ld (v_wline),hl
        ret

; HL = the beam's line, as a ring slot (0..310; line 311 = slot 0, the next to play)
beam:   ld bc,0x243B
bm_r:   ld a,0x1F
        out (c),a
        inc b
        in e,(c)                ; LSB
        dec b
        ld a,0x1E
        out (c),a
        inc b
        in d,(c)                ; MSB (bit 0)
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        dec b
        cp e
        jr c,bm_r               ; LSB wrapped between the reads: read again
        ld a,d
        and 1
        ld h,a
        ld l,e
        ld de,SLOTS
        or a
        sbc hl,de
        jr nc,bm_z
        add hl,de
        ret
bm_z:   ld hl,0
        ret

; ---------------------------------------------------------------------------------------------- say
; A = the game's byte; code = bits 0-5. Idle or sustaining: starts now; speaking: latched (a waiting one is
; overwritten).
say:    and 0x3F
        ld b,a
        ld a,(v_copper)
        or a
        push bc
        call z,copper_on
        pop bc
        ld a,(v_state)
        cp ST_PLAY
        jr z,say_l
        ld a,b
        jp start
say_l:  ld a,b
        ld (v_latch),a
        ld a,1
        ld (v_latchf),a
        ret

; A = code: the generator's state for it (v_ptr, v_rem, v_page, loop), state PLAY
start:  push af                  ; the code that starts and its pitch, for a watch on v_dbgf / v_dbgc (tests)
        ld a,(v_pitch)
        ld (v_dbgf),a
        pop af
        ld (v_dbgc),a
        ld l,a
        ld h,0
        add hl,hl               ; x12
        add hl,hl
        ld d,h
        ld e,l
        add hl,hl
        add hl,de
        ld de,v_table
        add hl,de               ; HL = entry: page, eflags, offset, length, loop_start, loop_len
        ld a,ST_PLAY
        ld (v_state),a
        xor a
        ld (v_idle),a
        ld (v_idle+1),a
        ld a,(hl)
        inc hl
        ld b,(hl)               ; eflags
        inc hl
        bit 0,b
        jr nz,start_sil
        ld c,a
        ld a,(cfg_bankp)
        add a,c
        ld (v_page),a
        ld e,(hl)
        inc hl
        ld a,(hl)
        inc hl
        add a,0x20
        ld d,a                  ; DE = 0x2000 + offset
        ld (v_ptr),de
        ld c,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld (v_rem),bc
        ld (v_rem+1),a
        ld c,(hl)               ; loop_start
        inc hl
        ld a,(hl)
        inc hl
        push hl
        ld h,a
        ld l,c
        add hl,de
        ld (v_lptr),hl
        pop hl
        ld c,(hl)
        inc hl
        ld a,(hl)
        ld (v_llen),bc
        ld (v_llen+1),a
        ld a,b
        and 2
        ld (v_hasl),a
        ret
start_sil:
        xor a
        ld (v_page),a
        ld (v_hasl),a
        ld de,SILBUF
        ld (v_ptr),de
        inc hl
        inc hl                  ; offset
        ld c,(hl)
        inc hl
        ld a,(hl)
        ld (v_rem),bc
        ld (v_rem+1),a
        ret

; ---------------------------------------------------------------------------------------------- service
; Write the ring slots the beam has passed since the last call with the next samples.
; Registers in the sample loop: BC = 0x253B (NextReg 0x60 selected), HL = sample pointer, D = step fraction,
; E = step, IXH/IXL = WAIT high byte / line, IYL = slots left in the run; alt HL' = samples left in the entry.
service:
        ld a,(v_copper)
        or a
        ret z
        call beam               ; HL = slot B
        ld de,(v_wline)
        or a
        sbc hl,de               ; n = B - wline (mod SLOTS)
        jr nz,sv_nz
        ld a,(v_fn)             ; the IM 1 call comes at the same line each frame: n = 0 there is a whole frame
        cp FN_IRQ
        ret nz
        ld hl,SLOTS
        jr sv_n
sv_nz:  jr nc,sv_n
        ld de,SLOTS
        add hl,de
sv_n:   ld (v_n),hl
        ld a,(v_state)
        or a
        jr nz,sv_go
        ld a,(v_idle+1)         ; idle: once the ring holds only silence (768 slots written since), only move on
        cp 3
        jr c,sv_go
        call beam
        ld (v_wline),hl
        ret
sv_go:  ld a,(v_page)
        or a
        jr z,sv_np
        nextreg 0x51,a
sv_np:  call step_of
        ld e,a
        ld a,(v_frac)
        ld d,a
        exx
        ld hl,(v_rem)
        exx
sv_run: ld hl,(v_n)
        ld a,h
        or l
        jp z,sv_done
        ld bc,(v_wline)         ; run = min(n, slots to the end of this 256-line half / the ring)
        push hl
        ld hl,256
        ld a,b
        or a
        jr z,sv_h1
        ld hl,SLOTS
sv_h1:  or a
        sbc hl,bc
        pop bc                  ; BC = n
        push hl
        or a
        sbc hl,bc
        pop hl
        jr c,sv_r1
        ld h,b
        ld l,c
sv_r1:  ld b,h
        ld c,l                  ; BC = run (1..256)
        ld (v_run),bc
        ld hl,(v_n)
        or a
        sbc hl,bc
        ld (v_n),hl
        ld hl,(v_wline)
        push hl
        add hl,bc
        ld (v_wline_next),hl
        pop hl
        ld a,h
        or 0x80
        ld ixh,a                ; WAIT high byte: 1, H = 0, line bit 8
        ld a,l
        ld ixl,a
        add hl,hl
        add hl,hl               ; copper byte index = slot x 4
        ld a,l
        nextreg 0x61,a
        ld a,h
        or 0xC0
        nextreg 0x62,a          ; same mode (11): index only
        ld a,c
        ld iyl,a                ; 256 -> 0: 256 passes
        ld bc,0x243B
        ld a,0x60
        out (c),a
        inc b                   ; BC = 0x253B
        ld hl,(v_ptr)
sv_l:   ld a,ixh
        out (c),a               ; WAIT
        ld a,ixl
        out (c),a
        inc ixl
        ld a,0x2D
        out (c),a               ; MOVE 0x2D,sample
        ld a,(hl)
        out (c),a
        ld a,d
        add a,e
        ld d,a
        jr nc,sv_nx
        inc hl
        exx
        dec hl
        ld a,h
        or l
        exx
        call z,entry_end
sv_nx:  dec iyl
        jr nz,sv_l
        ld (v_ptr),hl
        ld hl,(v_wline_next)
        ld bc,SLOTS
        or a
        sbc hl,bc
        jr nc,sv_wz
        add hl,bc
sv_wz:  ld (v_wline),hl
        ld a,(v_state)
        or a
        jp nz,sv_run
        ld hl,(v_idle)
        ld bc,(v_run)
        add hl,bc
        ld (v_idle),hl
        jp sv_run
sv_done:
        ld a,d
        ld (v_frac),a
        exx
        ld (v_rem),hl
        exx
        ret

step_of:                        ; A = the step now: 0 when idle, else by pitch
        ld a,(v_state)
        or a
        ret z
        ld a,(v_pitch)
        or a
        ld a,(cfg_steplo)
        ret z
        ld a,(cfg_stephi)
        ret

; In the sample loop when an entry's samples are used up (main: HL ptr, D frac, E step; alt HL' = 0). Keeps BC,
; D, IX, IY; sets HL, HL', E and the slot 1 page; selects NextReg 0x60 again.
entry_end:
        push bc
        push de                 ; D = the step fraction
        ld a,(v_latchf)
        or a
        jr z,ee_nol
        xor a
        ld (v_latchf),a
        ld a,(v_lpitch)         ; a ROM-path code brings its own pitch (0xFF: none, the pitch line stays)
        inc a
        jr z,ee_lp
        dec a
        ld (v_pitch),a
        ld a,0xFF
        ld (v_lpitch),a
ee_lp:  ld a,(v_latch)
        call start
        jr ee_load
ee_nol: ld a,(v_state)
        cp ST_SUS
        jr z,ee_sus             ; the final frame again
        cp ST_PLAY
        jr nz,ee_idle
        ld a,(v_hasl)
        or a
        jr z,ee_idle            ; a pause (or no loop): silence
ee_sus: ld a,ST_SUS
        ld (v_state),a
        ld hl,(v_lptr)
        ld (v_ptr),hl
        ld hl,(v_llen)
        ld (v_rem),hl
        jr ee_load
ee_idle:
        ld a,ST_IDLE
        ld (v_state),a
        xor a
        ld (v_page),a
        ld (v_idle),a
        ld (v_idle+1),a
        ld hl,SILBUF
        ld (v_ptr),hl
        ld hl,0xFFFF
        ld (v_rem),hl
ee_load:
        ld a,(v_page)
        or a
        jr z,ee_np
        nextreg 0x51,a
        jr ee_pg
ee_np:  nextreg 0x51,0xFF
ee_pg:  call step_of
        pop de
        ld e,a
        exx
        ld hl,(v_rem)
        exx
        ld hl,(v_ptr)
        ld bc,0x243B
        ld a,0x60
        out (c),a
        pop bc
        ld a,1                  ; NZ for the caller's flags (not used)
        or a
        ret

; ---------------------------------------------------------------------------------------------- Currah ROM path
; Our own clean-room model of the Currah uSpeech's interrupt work (docs/SPEECH.md "The Currah ROM path"), written
; from the unit's manual and black-box behaviour, never from its ROM. Each interrupt (the 48K ROM's IM 1 routine
; calls st_irq before its keyboard scan):
; - workspace (0xFF51-0xFF57): set up in the snapshot by nexclash/speech.py at build time; a buffer pointer above 0xFF51 or at / below RAMTOP is reset to empty;
; - flag byte: bits 7 and 2 cleared; with cfg_rp bit 1, bit 1 follows the BASIC variable keys (non-zero = on);
; - an error report (ERR_NR not 0xFF) empties the buffer;
; - with cfg_rp bit 1, at run time (FLAGS bit 7): a new s$ (first character not '*' / '?') is parsed by our own
;   parser; accepted: its codes go into the buffer (only when they all fit: pointer - n >= RAMTOP + 2) and s$(1)
;   becomes '*'; an error: s$(1) and the character after the faulty one become '?';
; - the buffer's head (0xFF51) goes to the engine when its latch is free (bit 6 = high pitch, applied when the code
;   starts); the rest moves up one and the pointer goes up one. An empty buffer ends a sustained sound with PA1.
fn_irq: ld a,(cfg_rp)            ; (the workspace is set up in the snapshot at build time: a game may run with
        bit 0,a                 ; interrupts off until its first feed, so a first-interrupt set-up came too late)
        jp z,m_exit
        ld hl,(WS_PTR)          ; pointer sane? (WS_HEAD >= ptr > RAMTOP)
        ld de,WS_HEAD+1
        or a
        sbc hl,de
        jr nc,fi_reset
        ld hl,(SV_RAMTOP)
        ld de,(WS_PTR)
        or a
        sbc hl,de
        jr c,fi_flags           ; RAMTOP < ptr: fine
fi_reset:
        ld hl,WS_HEAD
        ld (WS_PTR),hl
fi_flags:
        ld a,(WS_FLAG)
        and 0x7B
        ld (WS_FLAG),a
        ld a,(SV_ERRNR)
        inc a
        jr z,fi_noerr
        ld hl,WS_HEAD           ; a report other than OK: the buffer is emptied
        ld (WS_PTR),hl
fi_noerr:
        ld a,(cfg_rp)
        bit 1,a
        jr z,fi_feed
        call keys_var
        ld a,(SV_FLAGS)
        bit 7,a
        call nz,s_var
fi_feed:
        ld a,(v_latchf)
        or a
        jp nz,m_exit            ; the latch is taken: next interrupt
        ld hl,(WS_PTR)
        ld de,WS_HEAD
        or a
        sbc hl,de
        jr z,fi_empty
        ld a,(WS_HEAD)          ; the head
        ld c,a
        ld hl,WS_HEAD-1         ; move the rest up one: FF50..ptr+1 -> FF51..ptr+2
        ld de,WS_HEAD
        ld a,l
        push bc
        ld bc,(WS_PTR)
        sub c                   ; count = FF50 - ptr (0..), high byte: pointer is within 0xFE58..0xFF50 or lower
        ld c,a
        ld a,h
        ld hl,(WS_PTR)
        sbc a,h
        ld b,a                  ; BC = 0xFF50 - ptr
        ld hl,WS_HEAD-1
        ld a,b
        or c
        jr z,fi_nomove
        lddr
fi_nomove:
        pop bc
        ld hl,(WS_PTR)
        inc hl
        ld (WS_PTR),hl
        ld a,c
        rlca
        rlca
        and 1                   ; pitch from bit 6
        ld b,a
        ld a,(v_copper)
        or a
        push bc
        call z,copper_on
        pop bc
        ld a,(v_state)
        cp ST_PLAY
        jr z,fi_latch
        ld a,b
        ld (v_pitch),a
        ld a,c
        and 0x3F
        call start
        jp m_exit
fi_latch:
        ld a,b
        ld (v_lpitch),a
        ld a,c
        and 0x3F
        ld (v_latch),a
        ld a,1
        ld (v_latchf),a
        jp m_exit
fi_empty:
        ld a,(v_state)          ; the unit writes PA1 when its buffer is empty: it ends a sustained final frame
        cp ST_SUS
        jp nz,m_exit
        xor a
        call start
        jp m_exit

; HL -> the next BASIC variable after the one at HL (A = its first byte); CY set when past E_LINE or unknown.
var_next:
        ld a,(hl)
        and 0xE0
        cp 0x60
        jr z,vn_num1
        cp 0xA0
        jr z,vn_long
        cp 0xE0
        jr z,vn_for
        inc hl                  ; 0x40 string, 0x80 array, 0xC0 string array: 3 + length
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        add hl,bc
        jr vn_chk
vn_num1:
        ld bc,6
        add hl,bc
        jr vn_chk
vn_for: ld bc,19
        add hl,bc
        jr vn_chk
vn_long:
        inc hl
vn_l:   bit 7,(hl)
        inc hl
        jr z,vn_l
        ld bc,5
        add hl,bc
vn_chk: push hl                 ; CY = HL >= E_LINE (or wrapped)
        jr c,vn_bad
        ld de,(SV_ELINE)
        or a
        sbc hl,de
        ccf
        pop hl
        ret
vn_bad: pop hl
        scf
        ret

; HL -> the variable whose first byte is A (and, for a long name, whose next bytes match DE..0x80 end), or CY.
; var_find: A = first byte, DE = rest of the name (0 = none).
var_find:
        ld (v_gst),de
        ld b,a
        ld hl,(SV_VARS)
vf_l:   ld a,(hl)
        cp 0x80
        jr z,vf_no
        cp b
        jr nz,vf_skip
        ld de,(v_gst)
        ld a,d
        or e
        ret z                   ; one-letter name: found
        push hl
        inc hl
vf_c:   ld a,(de)
        cp (hl)
        jr nz,vf_cn
        inc hl
        inc de
        bit 7,a
        jr z,vf_c
        pop hl
        or a
        ret
vf_cn:  pop hl
vf_skip:
        push bc
        call var_next
        pop bc
        jr nc,vf_l
vf_no:  scf
        ret

keys_var:                       ; flag bit 1 = (keys <> 0), when a variable keys exists
        ld a,0xAB               ; long-name number, 'k'
        ld de,kv_name
        call var_find
        ret c
        ld de,4                 ; "eys" then the 5-byte number
        add hl,de
        ld b,5
        xor a
kv_or:  or (hl)
        inc hl
        djnz kv_or
        ld b,a
        ld a,(WS_FLAG)
        and 0xFD
        inc b
        dec b
        jr z,kv_set
        or 0x02
kv_set: ld (WS_FLAG),a
        ret
kv_name:
        db "ey","s"|0x80

s_var:  ld a,0x53               ; s$: one-letter string
        ld de,0
        call var_find
        ret c
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl                  ; HL = text, BC = length
        ld a,b
        or c
        ret z
        ld a,(hl)
        cp '*'
        ret z
        cp '?'
        ret z
        ld (v_ts),hl
        ld (v_tl),bc
        xor a                   ; pass 1: check and count
        ld (v_mode),a
        call parse
        jr c,sv_err
        ld hl,(WS_PTR)          ; fits? ptr - n >= RAMTOP + 2
        ld de,(v_cnt)
        or a
        sbc hl,de
        jr c,sv_full
        ld de,(SV_RAMTOP)
        inc de
        inc de
        or a
        sbc hl,de
        ret c                   ; no room: s$ stays as it is (taken later)
        ld hl,(WS_PTR)
        ld (v_out),hl
        ld a,1                  ; pass 2: write the codes
        ld (v_mode),a
        call parse
        ld hl,(v_out)
        ld (WS_PTR),hl
        ld hl,(v_ts)
        ld (hl),'*'
sv_full:
        ret
sv_err: ld hl,(v_tl)            ; the error index is v_tp - v_ts; mark index+1, or the last one
        dec hl                  ; HL = length - 1
        push hl
        ld hl,(v_tp)
        ld de,(v_ts)
        or a
        sbc hl,de
        inc hl                  ; index + 1
        pop de                  ; DE = length - 1
        push hl
        or a
        sbc hl,de
        pop hl
        jr c,se_m
        ex de,hl
se_m:   ld de,(v_ts)
        add hl,de
        ld (hl),'?'
        ex de,hl
        ld (hl),'?'
        ret

; The s$ parser (nexclash/currah_text.py has the same rules). In: v_ts text, v_tl length, v_mode (1 = write at
; v_out, downward). Out: v_cnt codes; CY = error, v_tp = the faulty character.
parse:  ld hl,0
        ld (v_cnt),hl
        ld hl,(v_ts)
        ld (v_tp),hl
pa_l:   call pa_left            ; BC = characters left from v_tp
        ld a,b
        or c
        ret z                   ; NC: done
        ld hl,(v_tp)
        ld a,(hl)
        call letter             ; A = lower case, C' style: CY = not a letter; E = 0x40 if upper case
        jr c,pa_nl
        call single
        jr c,pa_errh
        or e
        call emit
        jr pa_next1
pa_nl:  ld a,(hl)
        ld e,0x43
        cp ' '
        jr z,pa_p
        ld e,0x41
        cp "'"
        jr z,pa_p
        ld e,0x44
        cp ','
        jr z,pa_p
        cp '.'
        jr nz,pa_nd
        ld a,4
        call emit
pa_p:   ld a,e
        call emit
pa_next1:
        ld hl,(v_tp)
        inc hl
        ld (v_tp),hl
        jr pa_l
pa_nd:  cp '('
        jr nz,pa_errh
        inc hl                  ; scan the letters of the group
        ld (v_gst),hl
        ld d,0                  ; D = group length
pa_g:   ld (v_tp),hl
        call pa_left
        ld a,b
        or c
        jr z,pa_end             ; no ')': the error is the last character
        ld a,(hl)
        cp ')'
        jr z,pa_close
        call letter
        jr c,pa_err             ; not a letter: the error is here
        inc d
        inc hl
        jr pa_g
pa_end: ld hl,(v_tp)
        dec hl
        ld (v_tp),hl
pa_err: scf
        ret
pa_errh:
        ld (v_tp),hl
        scf
        ret
pa_close:                       ; v_tp at ')', D letters from v_gst
        ld a,d
        or a
        jr nz,pa_c1
        ld a,0x43               ; () = a word pause
        call emit
        jr pa_next1
pa_c1:  ld a,d
        ld (v_glen),a
        dec a
        jr nz,pa_grp
        ld hl,(v_gst)           ; one letter: as the letter alone
        ld a,(hl)
        call letter
        call single
        jr c,pa_err
        or e
        call emit
        jr pa_next1
pa_grp: ld ix,ct_groups
pg_l:   ld a,(ix+0)
        or a
        jr z,pa_err             ; not in the table: the error is the ')'
        ld hl,(v_gst)
        ld a,(v_glen)
        ld b,a
        push ix
pg_c:   ld a,(hl)
        call letter
        cp (ix+0)
        jr nz,pg_no
        inc hl
        inc ix
        djnz pg_c
        ld a,(ix+0)
        or a
        jr nz,pg_no             ; the entry is longer
        ld a,(ix+1)             ; code | 0x80 = the middle letter gives the pitch
        pop ix
        ld c,a
        ld hl,(v_tp)
        dec hl                  ; the last letter
        bit 7,c
        jr z,pg_p
        ld hl,(v_gst)
        inc hl                  ; the middle letter
pg_p:   ld a,(hl)
        call letter
        ld a,c
        and 0x3F
        or e
        call emit
        jp pa_next1
pg_no:  pop ix
pg_s:   ld a,(ix+0)             ; to the entry's 0, then past its code
        inc ix
        or a
        jr nz,pg_s
        inc ix
        jr pg_l

pa_left:                        ; BC = v_ts + v_tl - v_tp
        push hl
        push de
        ld hl,(v_ts)
        ld de,(v_tl)
        add hl,de
        ld de,(v_tp)
        or a
        sbc hl,de
        ld b,h
        ld c,l
        pop de
        pop hl
        ret

letter: ; A -> lower case letter and E = 0x40 for upper case; CY = not a letter (A kept)
        ld e,0
        cp 'A'
        ret c
        cp 'Z'+1
        jr c,lt_up
        cp 'a'
        ret c
        cp 'z'+1
        ccf
        ret
lt_up:  or 0x20
        ld e,0x40
        or a
        ret

single: ; A = a..z -> A = code; CY = not a speech letter (q, x)
        push hl
        push de
        sub 'a'
        ld e,a
        ld d,0
        ld hl,ct_single
        add hl,de
        ld a,(hl)
        pop de
        pop hl
        cp 0xFF
        ccf
        ret

emit:   ; A = code: counted; written at v_out (downward) in mode 1
        push hl
        ld hl,(v_cnt)
        inc hl
        ld (v_cnt),hl
        ld hl,v_mode
        bit 0,(hl)
        jr z,em_x
        ld hl,(v_out)
        ld (hl),a
        dec hl
        ld (v_out),hl
em_x:   pop hl
        ret

        INCLUDE "speech_text.inc"

m_code_end:

; ---------------------------------------------------------------------------------------------- variables
        ORG 0x0C00
v_gsp:  dw 0
v_fn:   db 0
v_arg:  db 0
v_speed:
        db 0
v_inited:
        db 0
v_copper:
        db 0
v_paged:
        db 0
v_pitch:
        db 0
v_state:
        db 0
v_latch:
        db 0
v_latchf:
        db 0
v_page: db 0
v_hasl: db 0
v_frac: db 0
v_run:  dw 0
v_ptr:  dw 0
v_rem:  dw 0
v_lptr: dw 0
v_llen: dw 0
v_wline:
        dw 0
v_wline_next:
        dw 0
v_n:    dw 0
v_idle: dw 0
v_dbgf: db 0                    ; written by start: the pitch (0 / 1), then the code (a watch sees each start)
v_dbgc: db 0
v_lpitch:
        db 0                    ; set to 0xFF by init
v_tp:   dw 0                    ; s$ parser: text pointer, characters left, start, codes counted, output pointer
v_tl:   dw 0
v_ts:   dw 0
v_cnt:  dw 0
v_out:  dw 0
v_mode: db 0
v_glen: db 0
v_gst:  dw 0
v_table:
        ds 64*12
m_vars_end:
m_stack EQU 0x1FFE

        SAVEBIN "speech_module.bin",0x0000,m_code_end
