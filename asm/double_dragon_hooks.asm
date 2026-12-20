; Double Dragon. The post-HALT pass asks the game's own sorted plotter for
; opacity. The lit bit comes from the completed, still intact linear buffer.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"
        ORG $2000
begin:
HLIB_V_DB EQU $3500
HLIB_DB_HALF EQU 64
HLIB_DB_SPR0 EQU 0
flags   EQU $3600             ; one byte per screen tile
attrs   EQU $3700
backup  EQU $3800             ; composer, SMC fields, sort table and private save headers
opaque  EQU $0c00             ; slot 0, bitmap address minus $e000
rowtab  EQU $3000
coltab  EQU $3100
first   EQU $3200             ; two packed sprite bytes per four mask / pixel bits
second  EQU $3300
xpos    EQU $3502
ypos    EQU $3503
sped    EQU $3504
nslots  EQU $3505
tileptr EQU $3506
attrptr EQU $3508
entry_r EQU $350e
loop_sp EQU $3510
saved_sp EQU $350c
spill   EQU $350a

; Entry is a JP over LD BC,300. EI/HALT/DI have already run.
render:
        ld (saved_sp),sp
        ld sp,$34fe
        push af
        push bc
        push de
        push hl
        ld a,r
        ld (entry_r),a
        push af
        HLIB_SPEED_IN sped
        nextreg $50,24
        call hlib_pace_open
        ; Scrolling changes the scenery attributes before the old bitmap
        ; has left the screen. Publish those colours in the first field.
        ld hl,$e980
        ld de,$5840
        ld bc,640
        ldir
        ld hl,(saved_sp)
        ld e,(hl)
        inc hl
        ld d,(hl)
caller: ld hl,0
        or a
        sbc hl,de
        jr nz,clear
        push ix
        push iy
        exx
        push bc
        push de
        push hl
        exx
        ex af,af'
        push af
        ex af,af'
        call collect
        call hlib_pace_tick
        call publish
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
        jr finished
clear:  call wait_for_blank
        xor a
        ld hl,attrs
        call hlib_commit
finished:
        nextreg $50,$ff
        pop af
        ; LD A,R at entry included the JP, four pushes and LD A,R.
        ld b,a
        sub 17
        and $7f
        bit 7,b
        jr z,.low
        or $80
.low:
        ld r,a
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(saved_sp)
        ld bc,300
        jp $e618

; Temporarily replay the figure pass. Its 4-byte save headers go to the
; original save area, so back up the largest table and ten private headers.
collect:
        ld hl,($e865)
        push hl
cfrom:  ld hl,0
        ld de,backup
        ld bc,64
        ldir
        ld de,backup+64
        ld hl,(skipsite+1)
        call save_site
        ld hl,(row_site+1)
        call save_site
        ld a,$c3
skipsite: ld (0),a
        ld hl,skip_save
skiptgt: ld (0),hl
row_site: ld (0),a
        ld hl,mask_row
row_target: ld (0),hl
compose: call 0
        ld hl,backup
cto:    ld de,0
        ld bc,64
        ldir
        ld hl,backup+64
        ld de,(skipsite+1)
        call save_site
        ld de,(row_site+1)
        call save_site
        pop hl
        ld ($e865),hl
        ret
save_site:
        ldi
        ldi
        ldi
        ret
skip_save:
        ; With both players the mask pass can span a whole TV field.
        ; Sample the raster between figures so the elapsed-line counter
        ; observes that wrap before the publication wait.
        push af
        push bc
        push de
        push hl
        call hlib_pace_tick
        pop hl
        pop de
        pop bc
        pop af
        ld iy,(row_site+1)
        pop hl
        pop hl
        push de
entry:  jp 0
 ; Reuse the two-part vertical clipper. For each visible row the game's
 ; source has mask/ink pairs. Combine them before shifting or mirroring.
 ; Both transformations preserve opacity. Vacated nibble bits are transparent.
mask_row:
        push de
        ld b,(iy+5)
        ld de,$3540
        bit 3,(ix+0)
        jr nz,.negative
.positive:
        ld a,(hl)
        cpl
        inc hl
        or (hl)
        inc hl
        ld (de),a
        inc de
        djnz .positive
        jr .orient
.negative:
        ld a,(hl)
        cpl
        inc hl
        inc hl
        ld (de),a
        inc de
        djnz .negative
.orient:
        ex (sp),hl              ; next source on stack, original destination in HL
        ld a,h
        and $1f
        ld h,a
        ex de,hl                ; DE = opacity bitmap, HL = one past the temporary row
        dec hl
        bit 1,(ix+0)
        jr z,.oriented
        push hl
        xor a
        ld b,(iy+5)
.shift: rld
        dec hl
        djnz .shift
        pop hl
.oriented:
        ld b,(iy+5)
        ld c,(iy+4)
        bit 0,(ix+0)
        jr nz,.back
        ld hl,$3540
.forward:
        ld a,c
        cp 32
        jr nc,.next_f
        ld a,(hl)
        call putmask
        inc de
.next_f:
        inc hl
        inc c
        djnz .forward
        jr .done
.back:  ld a,c
        cp 32
        jr nc,.next_b
        ld a,(hl)
        mirror a
        call putmask
        inc de
.next_b:
        dec hl
        inc c
        djnz .back
.done:  pop hl
row_return: jp 0                    ; original row epilogue (EX DE,HL and POP HL)
putmask:
        or a
        ret z
        push hl
        ld h,d
        ld l,e
        or (hl)
        ld (hl),a
        ld h,high rowtab
        ld a,d
        or $e0
        ld l,a
        ld a,(hl)
        inc h
        ld l,e
        or (hl)
        ld l,a
        ld h,high flags
        ld (hl),1
        pop hl
        ret

publish:
        xor a
        ld (nslots),a
        ld (ypos),a
        ld hl,attrs
        ld (attrptr),hl
        ld hl,flags
        ld de,opaque
.row:   push hl
        push de
        call hlib_pace_tick
        pop de
        pop hl
        xor a
        ld (xpos),a
.col:   ld a,(hl)
        or a
        jr z,.next
        ld (hl),0
        push hl
        push de
        call tile
        pop de
        pop hl
.next:  inc hl
        inc de
        inc de
        ld a,(xpos)
        inc a
        ld (xpos),a
        cp 16
        jr nz,.col
        push hl
        ld hl,480
        add hl,de
        ex de,hl
        pop hl
        ld a,(ypos)
        inc a
        ld (ypos),a
        cp 10
        jr nz,.row
        call wait_for_blank
        ld hl,attrs
        ld a,(nslots)
        jp hlib_commit

; Keep the old fighters on the previous field, including the field before
; the game's first mission-complete or game-over dissolve.
wait_for_blank:
.blank: call hlib_pace_tick
        ld de,241
        or a
        sbc hl,de
        jr c,.blank
        ret

tile:   ld (tileptr),de
        ld a,(nslots)
        cp 64
        jr c,.room
        ld a,1
        ld (spill),a
        ret
.room:  ld hl,HLIB_V_DB
        add a,(hl)
        ld d,a
        rrca
        ld bc,$303b
        out (c),a
        ld hl,(attrptr)
        ld a,(xpos)
        swapnib
        add a,32
        ld (hl),a
        inc hl
        ld e,0
        rl e
        ld a,(ypos)
        swapnib
        add a,48
        ld (hl),a
        inc hl
        ld (hl),e
        inc hl
        ld a,d
        srl a
        or $c0
        ld (hl),a
        inc hl
        ld a,d
        and 1
        rrca
        rrca
        or $80
        ld (hl),a
        inc hl
        ld (attrptr),hl
        ld de,(tileptr)
        ld a,16
.line:  push af
        MACRO raster_byte
        ld a,(de)
        or a
        jr nz,1f
        out ($5b),a
        out ($5b),a
        out ($5b),a
        out ($5b),a
        jr 2f
1       inc a
        jr nz,3f
        xor a
        ld (de),a
        ld a,d
        or $e0
        ld d,a
        ld a,(de)
        ld l,a
        ld h,$28
        DUP 4
        ld a,(hl)
        out ($5b),a
        inc h
        EDUP
        ld a,d
        and $1f
        ld d,a
        jr 2f
3       dec a               ; opacity
        ld b,a
        xor a
        ld (de),a               ; clear for next update
        ld a,d
        or $e0
        ld d,a
        ld a,(de)               ; composed image in the original buffer
        ld c,a
        ld a,d
        and $1f
        ld d,a
        ld a,c
        swapnib
        and $0f
        ld l,a
        ld a,b
        and $f0
        or l
        ld l,a
        ld h,high first
        ld a,(hl)
        out ($5b),a
        inc h
        ld a,(hl)
        out ($5b),a
        ld a,b
        swapnib
        and $f0
        ld l,a
        ld a,c
        and $0f
        or l
        ld l,a
        dec h
        ld a,(hl)
        out ($5b),a
        inc h
        ld a,(hl)
        out ($5b),a
2   inc de
        ENDM
        raster_byte
        raster_byte
        ld hl,30
        add hl,de
        ex de,hl
        pop af
        dec a
        jp nz,.line
        ld hl,nslots
        inc (hl)
        ret
HLIB_V_PACE EQU $3520
HLIB_PACE_NL EQU 311
        INCLUDE "lib/hlib_pace.asm"
        INCLUDE "lib/hlib_commit.asm"

 ; Called by the copier's JP NZ. Leave its address-table stack intact.
copy_exit:
        ld (loop_sp),sp
        ld sp,$34fe
        push af
        cp 1
        jr z,last_band
        pop af
        ld sp,(loop_sp)
        jp $e634
last_band:
        push bc
        push de
        push hl
.coarse:
        call hlib_pace_tick
        ld de,478
        or a
        sbc hl,de
        jr c,.coarse
        ld bc,$243b
        ld a,$1f
        out (c),a
        inc b
.edge:  in a,(c)
        cp 123
        jr nz,.edge
pad:    ld b,100
.delay: djnz .delay
        ld a,(entry_r)
        ld b,a
        sub 13
        and $7f
        bit 7,b
        jr z,.low
        or $80
.low:   ld r,a
        HLIB_SPEED_OUT sped
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(loop_sp)
        jp $e634
code_end:
        ASSERT $ < $2800
        ORG $2c00
; Tape images use four 8K pages per later level. Each level's stub still
; sets its mission variables and runs the ending relocations itself.
loader:
        di
        ld (load_sp),sp
        ld sp,$34fe
        push bc
        push hl
        push af
        HLIB_SPEED_IN sped
        xor a
        ld hl,attrs
        call hlib_commit
        call latch_options
        ld a,($5b13)
        dec a
        add a,a
        add a,a
        add a,32
        ld (base_page),a
        add a,2
        nextreg $50,a
        ld hl,$1800
        ld de,$ea60
        ld bc,150
        ldir
        jp load_done

block_load:
        di
        ld (load_sp),sp
        ld sp,$34fe
        push bc
        push hl
        push af
        HLIB_SPEED_IN sped
        ld a,ixh
        cp $ee
        jr z,ending_load
        ld a,(base_page)
        ld de,$9056
        ld b,2
.pages: push bc
        nextreg $50,a
        ld hl,0
        ld bc,8192
        ldir
        inc a
        pop bc
        djnz .pages
        nextreg $50,a
        ld hl,0
        ld bc,4342
        ldir
        push de
        ld a,($5b13)
        call install_level
        pop de
        jr load_done
ending_load:
        ld a,(base_page)
        add a,3
        nextreg $50,a
        ld hl,0
        ld de,$ee48
        ld bc,1360
        ldir
load_done:
        nextreg $50,$ff
        HLIB_SPEED_OUT sped
        push de
        pop ix
        pop af
        ex af,af'
        pop hl
        pop bc
        ld de,0
        xor a
        scf
        ld sp,(load_sp)
        ret
latch_options:
        ld hl,(lives_site)
        ld a,(hl)
        ld (options),a
        ld hl,(credit_site)
        ld a,(hl)
        ld (options+1),a
        ld hl,(timer_site)
        ld a,(hl)
        ld (options+2),a
        ret
install_level:
        ld d,a
        ld e,32
        mul d,e
        ld hl,level_config
        add hl,de
        ld ix,relocations
        ld b,13
.install:
        ld e,(ix+0)
        ld d,(ix+1)
        inc ix
        inc ix
        ld a,(hl)
        ld (de),a
        inc de
        inc hl
        ld a,(hl)
        ld (de),a
        inc hl
        djnz .install
        ld hl,(lives_site)
        ld a,(options)
        ld (hl),a
        ld hl,(credit_site)
        ld a,(options+1)
        ld (hl),a
        ld hl,(timer_site)
        ld a,(options+2)
        ld (hl),a
        ret
 ; Later game-over and ending paths ask to reload the opening tape.
 ; Restore only the three game banks. Fetch the stub from its own bank
 ; after the copy, so it can restore the opening CPU state itself.
restart:
        di
        ld sp,$34fe
        call latch_options
        nextreg $07,3
        nextreg $15,0
        ld a,56
        ld de,$4000
        ld b,6
.copy:  push bc
        nextreg $50,a
        ld hl,0
        ld bc,8192
        ldir
        inc a
        pop bc
        djnz .copy
        nextreg $50,$ff
        xor a
        call install_level
        nextreg $56,20
        nextreg $57,21
        jp $c000
relocations:
        dw caller+1,cfrom+1,cto+1,compose+1,entry+1,skipsite+1,skiptgt+1
        dw row_site+1,row_target+1,row_return+1,lives_site,credit_site,timer_site
lives_site: dw 0
credit_site: dw 0
timer_site: dw 0
load_sp: dw 0
base_page: db 0
options: ds 3
level_config EQU $3b00
loader_end:
        ASSERT $ < rowtab
        SAVEBIN "dd_code.bin",begin,code_end-begin
        SAVEBIN "dd_loader.bin",loader,loader_end-loader

        ORG $d000
setup:  nextreg $50,56
        ld hl,$1b00
        ld de,$5b00
        ld bc,256
        ldir
        nextreg $50,24
        ld hl,opaque
        ld de,opaque+1
        ld bc,5119
        ld (hl),0
        ldir
        nextreg $50,$ff
        xor a
        ld ($f500),a            ; page 21 at $e000 inside the startup bank
        ld ($f501),a
        nextreg $43,$20
        nextreg $40,1
        nextreg $41,0           ; opaque black
        nextreg $44,$16
        nextreg $44,1         ; normal cyan, RGB332
        nextreg $4b,0
        xor a
.hide:  nextreg $34,a
        nextreg $38,0
        inc a
        cp 128
        jr nz,.hide
        nextreg $1c,2
        nextreg $19,0
        nextreg $19,255
        nextreg $19,16
        nextreg $19,175
        nextreg $15,1
        ret
        SAVEBIN "dd_setup.bin",setup,$-setup

; Original 128K tape path. NXC's colour-off output is a .z80. Only a
; selected trainer installs this one-shot IM 2 entry. The native NEX
; restores these printer-buffer bytes before entering the game.
        ORG $5b5b
plain_arm:
        push af
        push bc
        ld a,$11
        ld bc,$7ffd
        out (c),a
        jp plain_first
plain_arm_end:
        SAVEBIN "dd_arm.bin",plain_arm,plain_arm_end-plain_arm

; Seven bytes immediately above the game's empty stack. The other
; eight are the gap between the graphics block and the main overlay.
        ORG $5b54
plain_gate:
        push af
        push bc
        ld a,$11
        jp plain_page
        ASSERT $ == $5b5b
        SAVEBIN "dd_gate.bin",plain_gate,$-plain_gate
        ORG $904e
plain_page:
        ld bc,$7ffd
        out (c),a
        jp plain_enter
        ASSERT $ == $9056
        SAVEBIN "dd_portal.bin",plain_page,$-plain_page

; Executed from spare 128K bank 1. Keep the game's graphics intact:
; lend the worker a small piece of bank 2 only while the game is
; stopped, restore it before returning. No code runs per frame.
        ORG $c000
plain_enter:
        ld a,r                   ; eight gate fetches and this two-fetch LD
        ld bc,10+9               ; B = 0, C = the fetches
        jp feed_check            ; a tape load (the feeder) or the trainer
        ASSERT $ == $c008
plain_first:
        ld a,r                   ; seven instead of eight on the first IRQ
        ld b,1
        ld c,9+9
plain_save:
        ; Restore the game's refresh seed on leaving the callback. The game
        ; reads R for enemies and sound. Bit 7 does not count M1 fetches.
        bit 7,a
        jr nz,.high_r
        sub c
        and $7f
        jr .keep_r
.high_r:
        sub c
        or $80
.keep_r:
        ld (plain_return_r),a
        ld a,b
        push hl
        push de
        push ix
        ld (plain_sp),sp
        ld sp,$ff00
        ld (plain_initial),a
        or a
        jr z,.copy
        ld a,($933d)
        ld (plain_image+plain_choices-plain_work),a
        ld a,($9356)
        ld (plain_image+plain_choices-plain_work+1),a
        ld a,($b923)
        ld (plain_image+plain_choices-plain_work+2),a
.copy:  ld hl,plain_work
        ld de,$d000
        ld bc,plain_size
        ldir
        ld hl,plain_image
        ld de,plain_work
        ld bc,plain_size
        ldir
        ld hl,(plain_sp)
        ld (plain_stack),hl
        ld a,(plain_initial)
        ld (plain_boot),a
        jp plain_work
plain_back:
        ld sp,$ff00
        ld hl,$d000
        ld de,plain_work
        ld bc,plain_size
        ldir
        ld sp,(plain_sp)
        pop ix
        pop de
        pop hl
        pop bc
        ld a,(plain_initial)
        or a
        jr z,.normal
        pop af
        ld (plain_hl),hl
        ld hl,plain_arm
        push hl
        jr .return
.normal:
        pop af
        ld (plain_hl),hl
        ; The ROM's normal OUT (C),A / RET changes back to bank 0.
        ; Its POP BC / RET and POP AF / RET tails restore both registers
        ; on the original stack before the selected continuation.
.return: push af
        ld hl,$0554
        push hl
        push bc
        ld hl,$0cf6
        push hl
        ld hl,(plain_hl)
        ld bc,$7ffd
        ld a,(plain_return_r)
        ld r,a                   ; nine more fetches through the ROM tails
        ld a,$10
        jp $1e7d
plain_return_r: db 0
plain_initial: db 0
plain_sp: dw 0
plain_hl: dw 0

plain_image:
        DISP $8000
plain_work:
        ld sp,(plain_stack)       ; original stack, with saved registers
        ld ix,0
        add ix,sp
        ld sp,plain_work_end
        ld a,$10
        ld bc,$7ffd
        out (c),a
        ld a,(plain_boot)
        or a
        jr z,.dispatch
        ; Restore the original IM 2 handler and following graphics.
        ld hl,plain_original
        ld de,plain_arm
        ld bc,plain_arm_end-plain_arm
        ldir
        ld hl,plain_gates
        ld de,plain_gate
        ld bc,7
        ldir
        ld de,plain_page
        ld bc,8
        ldir
        ld a,1
        jr .install
.dispatch:
        ld l,(ix+10)              ; return address of replacement CALL
        ld h,(ix+11)
        ld a,h
        cp $ea
        jr z,.loaded
        cp $c0
        ld hl,$ead7               ; rewind: opening loader's final JP
        ld de,$ea60
        jr nc,.arm_stub
        ld hl,$eaa0               ; next stage's actual relocation stub
        ld a,($5b13)
        cp 6
        jr nz,.forward
        ld hl,$eac6               ; last stub loads and relocates the ending
.forward:
        ld de,$ea61
.arm_stub:
        ld (hl),$cd
        inc hl
        ld (hl),LOW plain_gate
        inc hl
        ld (hl),HIGH plain_gate
        jr .resume
.loaded:
        ; Put back the stub's own JP after it has executed our CALL.
        dec hl
        ld (hl),$90
        dec hl
        ld (hl),$56
        dec hl
        ld (hl),$c3
        ld de,$9056
        ld (ix+10),e
        ld (ix+11),d
        ld a,($5b13)
.install:
        dec a
        add a,a
        ld e,a
        add a,a
        add a,e
        add a,a                   ; twelve bytes per mission
        ld e,a
        ld d,0
        ld hl,plain_levels
        add hl,de
        ld de,plain_choices
        ld b,3
.trainer:
        ld a,(de)
        inc de
        ld c,(hl)
        inc hl
        push hl
        ld h,(hl)
        ld l,c
        ld (hl),a
        pop hl
        inc hl
        djnz .trainer
        ld b,3                    ; forward, rewind, optional second rewind
        ld a,$cc                  ; CALL Z
.hook:
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ex de,hl
        ld e,a
        ld a,h
        or l
        jr z,.skip
        ld (hl),e
        inc hl
        ld (hl),LOW plain_gate
        inc hl
        ld (hl),HIGH plain_gate
.skip:
        pop hl
        ld a,$cd
        djnz .hook
        jr .done
.resume:
        ld (ix+10),e
        ld (ix+11),d
.done:
        ld a,$11
        ld bc,$7ffd
        out (c),a
        jp plain_back
plain_stack: dw 0
plain_boot: db 0
plain_choices: db $3d,$35,$3d
plain_original: ds plain_arm_end-plain_arm
plain_gates: ds 15
plain_levels: ds 7*12
        ; Private stack for the worker, also backed up and restored.
        ds 32
plain_work_end:
        ENT
plain_size EQU plain_work_end-plain_work
        SAVEBIN "dd_plain.bin",$c000,$-$c000

; The fix off's tape delivery (the owner's three layers, 2026-12-01): the
; start serves every later tape block from the tape banks TAP1 fills, so
; the plain NEX plays through all seven missions with no tape. Every ROM
; LD-BYTES call in a served overlay or stage stub, and the opening
; loader's three calls to its own $F02A reader, become CALL plain_gate as
; the block arrives (mission 1's in the start). The gate's return address
; tells a load (f_armed) from a trainer callback. Bank 1's upper page runs
; the copy at 0000-1FFF, the block's page at 2000-3FFF.
        ORG $e310
feed_at:
feed_check:                     ; bank 1 at C000: A = R, BC = the trainer's counts
        ld (f_r+$e000),a
        ld (f_hl+$e000),hl
        ld (f_de+$e000),de
        ld hl,4
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = the gate CALL's return address
        ld hl,f_armed+$e000
        ld b,8
.look:  ld a,(hl)
        inc hl
        cp e
        ld a,(hl)
        inc hl
        jr nz,.next
        cp d
        jr z,.feed
.next:  djnz .look
        ld hl,(f_hl+$e000)
        ld de,(f_de+$e000)
        ld a,(f_r+$e000)
        ld bc,10+9
        jp plain_save
.feed:  di
        nextreg $50,3           ; this page at 0000 as well
        jp feed
feed_image:
        DISP feed_image-$e000
feed:   nextreg $56,0           ; bank 0 back at C000 (7FFD stays $11 until the ROM tail)
        nextreg $57,1
        push iy                 ; the game's stack, as the ROM's LD-BYTES uses it
        push ix                 ; IX = the destination throughout
        ld de,(f_de)            ; the length asked for
        ld a,(f_pos)
        ld c,a
        ld a,(f_count)
        ld b,a
.find:  ld a,c                  ; the next block on the tape of that length
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        push de
        ld de,f_blocks
        add hl,de
        pop de
        push hl
        pop iy
        ld a,(iy+0)
        cp e
        jr nz,.no
        ld a,(iy+1)
        cp d
        jr z,.found
.no:    call .step
        djnz .find
        pop ix                  ; none: the ROM's failed load (NC), nothing written
        pop iy
        pop bc
        pop af
        or a
        jp .back
.step:  inc c
        ld a,(f_count)
        cp c
        ret nz
        ld c,0
        ret
.found: call .step
        push bc                 ; C = the next f_pos, written at the end
        ld l,(iy+2)             ; its chunks: page, offset in the page, length
        ld h,0
        ld e,l
        ld d,h
        add hl,hl
        add hl,hl
        add hl,de
        ld de,f_chunks
        add hl,de
        ld b,(iy+3)
        push ix
        pop de
.chunk: push bc
        ld a,(hl)
        inc hl
        nextreg $51,a
        ld c,(hl)
        inc hl
        ld a,(hl)
        inc hl
        or $20
        ld b,a                  ; BC = the source at 2000-3FFF
        push hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        push hl
        ld l,c
        ld h,b
        pop bc
        ldir
        pop hl
        inc hl
        inc hl
        pop bc
        djnz .chunk
        nextreg $51,$ff
        ld a,(iy+5)             ; its tape calls: point them at the gate
        or a
        jr z,.sited
        ld b,a
        ld e,(iy+6)
        ld d,(iy+7)
.site:  push bc
        ld a,(de)
        inc de
        ld c,a
        ld a,(de)
        inc de
        ld b,a
        push ix
        pop hl
        add hl,bc
        ld (hl),LOW plain_gate
        inc hl
        ld (hl),HIGH plain_gate
        pop bc
        djnz .site
.sited: nextreg $57,3           ; this page at E000 too: the feeder's state is written there
        pop bc
        ld a,c
        ld (f_pos+$e000),a
        ld a,(iy+5)             ; arm the calls' returns
        or a
        jr z,.done
        ld b,a
        ld hl,f_armed+$e000
        ld a,(iy+4)
        or a
        jr z,.list
        ld hl,f_armed+$e000+8
.list:  push hl
        ld c,8
.clr:   ld (hl),0
        inc hl
        dec c
        jr nz,.clr
        pop hl
        ld e,(iy+6)
        ld d,(iy+7)
.arm:   push bc
        ld a,(de)
        inc de
        ld c,a
        ld a,(de)
        inc de
        ld b,a
        push hl
        push ix
        pop hl
        add hl,bc
        inc hl
        inc hl
        ld b,h
        ld c,l
        pop hl
        ld (hl),c
        inc hl
        ld (hl),b
        inc hl
        pop bc
        djnz .arm
.done:  ld e,(iy+0)             ; IX past the block and DE 0, as the ROM leaves them
        ld d,(iy+1)
        add ix,de
        pop hl
        pop iy
        pop bc                  ; the game's BC
        pop af
        xor a
        scf                     ; A 0 and carry: loaded (as the native loader)
.back:  push af                 ; the 7FFD write in the ROM tail puts bank 0 back at C000-FFFF
        ld hl,$0554             ; the ROM's POP AF / RET
        push hl
        push bc
        ld hl,$0cf6             ; POP BC / RET
        push hl
        ld hl,(f_hl)
        ld de,0
        ld bc,$7ffd
        ld a,$10
        jp f_tail
f_r:    db 0
f_hl:   dw 0
f_de:   dw 0
f_pos:  db 0                    ; the table index of the next block on the tape
f_count: db 0
f_armed: ds 16                  ; returns of armed calls: 4 in the overlay, 4 at the stub / loader
f_header: ds 16                 ; tape block 3's first 16 bytes (TAP1), the rewind's header
f_blocks: ds 20*8               ; length, first chunk, chunks, list, calls, call offsets
f_chunks: ds 48*5
f_sites: ds 64
feed_end:
        ENT
        ASSERT feed_end < $1e00
        SAVEBIN "dd_feed.bin",feed_at,feed_end+$e000-feed_at
        ORG $fe79
        DISP $1e79
f_tail: nextreg $50,$ff         ; the next fetch is the ROM's OUT (C),A / RET at 1E7D
        ASSERT $ == $1e7d
        ENT
        SAVEBIN "dd_tail.bin",$fe79,4

; The tape start's PC (7FFD $11: bank 1 at C000). The plain .nex builds
; its start-up tail in the 88 bytes at $5B00, so the start keeps them
; zero and this writes the gate at $5B54 instead. Then the start state
; exactly: tape_start() fills the registers' operands from the start's
; header and lowers its R by INIT_FETCHES; the ROM's OUT (C),A / RET,
; POP BC / RET and POP AF / RET put bank 0 back and enter $EA9C.
        ORG $e700
tape_init:
        ld hl,init_gate
        ld de,plain_gate
        ld bc,7
        ldir
        ld hl,$ea9c
        push hl
init_af: ld hl,0
        push hl
        ld hl,$0554
        push hl
init_bc: ld hl,0
        push hl
        ld hl,$0cf6
        push hl
init_hl: ld hl,0
init_de: ld de,0
        ld bc,$7ffd
        ld a,$10
        jp $1e7d
init_gate: ds 7                 ; the gate's bytes (tape_start)
init_end:
        ASSERT init_end <= $e800
        SAVEBIN "dd_init.bin",tape_init,init_end-tape_init
