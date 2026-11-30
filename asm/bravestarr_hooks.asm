; BraveStarr Go! 128K. Diagnostic handoff from the packed snapshot.
; Bank 10 upper half is visible in slot 1. Do not use the game's stack.
    DEVICE ZXSPECTRUMNEXT
    ORG $2000
install:
    di
    ld a,r                    ; three fetches since the original entry
    sub 10                    ; remove those three and the seven exit fetches
    and $7f
    or $80                    ; the packed snapshot sets R bit 7
    ld (resume_r+1),a
    ld sp,$3f80
    push bc
    push de
    push hl
    ; Startup tail used this zero-filled area while paging bank 0 back in.
    ld hl,$5dc0
    ld de,$5dc1
    ld bc,52
    ld (hl),0
    ldir
    ; Restore the original high byte of JP Z,$C800. The final RET below
    ; reuses the unpacker's saved return address and the game's own branch.
    ld a,$c8
    ld ($5dad),a
    ld a,(projectiles)
    or a
    call nz,install_projectiles
    ; The setup stub copied the trainer selections here before unpacking.
    ld a,(enemies)
    or a
    jr z,.days
    ld a,$c9
    ld ($d65f),a
    ld ($d68a),a
.days:
    ld a,(days)
    or a
    jr z,.gun
    ld a,$b7
    ld ($e7cd),a
.gun:
    ld a,(gun)
    or a
    jr z,.return
    ld a,4
    ld ($c9ec),a
.return:
    pop hl
    pop de
    pop bc
    ld sp,$6131
    ; 7 fetches after LD R,A: EI, NEXTREG (2), RET, LD A,(nn), AND A, JP Z.
resume_r:
    ld a,0
    jp finish
enemies: db 0
days:    db 0
gun:     db 0
    ORG $21d9
finish:
    ld r,a
    ei
    nextreg $51,$ff
    ASSERT $ == $21e0       ; RET in the supplied NextZXOS ROM 3
    ORG $2200
; Feasibility switch. The post-unpack entry comparison also exercises it off.
projectiles: db 0
install_projectiles:
    push ix
    nextreg 7,3
    nextreg $4b,0
    nextreg $43,$20          ; first sprite palette, incrementing
    nextreg $40,1
    nextreg $41,0            ; all four original projectile shapes use black ink
    ld bc,$303b
    xor a
    out (c),a                ; select pattern 0, then upload four 256-byte patterns
    ld ix,$c788
    ld h,4
.pattern:
    ld l,8
.row:
    ld d,(ix)
    inc ix
    ld e,8
.pixel:
    xor a
    sla d
    adc a,0
    out ($5b),a
    dec e
    jr nz,.pixel
    xor a
    ld e,8
.pad:
    out ($5b),a
    dec e
    jr nz,.pad
    dec l
    jr nz,.row
    ld e,128
.bottom:
    out ($5b),a
    dec e
    jr nz,.bottom
    ld de,8                  ; next source at 16-byte stride
    add ix,de
    dec h
    jr nz,.pattern
    ld b,128
    xor a
.hide:
    nextreg $34,a
    nextreg $38,0
    inc a
    djnz .hide
    nextreg $1c,2
    nextreg $19,0
    nextreg $19,255
    nextreg $19,64
    nextreg $19,175
    ld hl,gate_source
    ld de,gate
    ld bc,gate_end-gate_source
    ldir
    ld hl,gate
    ld ($ca0b),hl            ; original CALL to the display copy after HALT
    nextreg 7,0
    pop ix
    ret

gate equ $5b80
gate_source:
    di
    nextreg $51,21
    jp draw_projectiles
gate_exit:
    nextreg $51,$ff
    ei                       ; this caller just resumed from HALT
    jp $f7d8
gate_end:

draw_projectiles:
    ld (saved_sp+1),sp
    ld sp,$3f80
    push af
    push bc
    ld a,r                   ; 11 fetches since the original CALL returned control
    ld b,a
    sub 18                   ; those 11 plus the seven exit fetches
    and $7f
    bit 7,b
    jr z,.low
    or $80
.low:
    ld (saved_r+1),a
    push de
    push ix
    nextreg 7,3
    ld ix,$eeee
    ld b,0
.slot:
    ld a,b
    nextreg $34,a
    bit 7,(ix)
    jr z,.off
    ld a,(ix+2)
    and $fc                  ; the plotter floors X to a byte before doubling
    cp 16
    jr c,.off
    cp 144
    jr nc,.off
    add a,a
    nextreg $35,a
    ld a,0
    rla
    nextreg $37,a
    ld a,(ix+3)
    cp 112
    jr nc,.off
    add a,96
    nextreg $36,a
    ld a,b
    and 3
    or $80
    jr .visibility
.off:
    xor a
.visibility:
    nextreg $38,a
    ld de,9
    add ix,de
    inc b
    ld a,b
    cp 16
    jr nz,.slot
    nextreg $15,1
    nextreg 7,0
    pop ix
    pop de
    pop bc
saved_r:
    ld a,0
    ld r,a
    pop af
saved_sp:
    ld sp,0
    jp gate+(gate_exit-gate_source)
    SAVEBIN "bravestarr_page.bin",install,$-install

    ORG $d000
setup:
    ; Selection bytes in banks 5 and 0 are common to both NXC outputs:
    ; the fix-off snapshot consumes them itself. For the NEX, return them
    ; to their packed values and apply their effects only at game entry.
    nextreg $54,0
    nextreg $55,1
    ld a,($965f)
    cp $c9
    jr nz,.no_enemies
    ld a,1
    ld (enemies+$c000),a      ; page 21 is also mapped at $E000
    ld a,$dd
    ld ($965f),a
    ld ($968a),a
.no_enemies:
    ld a,($5bea)
    ld (days+$c000),a
    ld a,($5bed)
    ld (gun+$c000),a
    xor a
    ld hl,$5be8
    ld b,6
.clear:
    ld (hl),a
    inc hl
    djnz .clear
    nextreg $54,4
    nextreg $55,5
    ret
    SAVEBIN "bravestarr_setup.bin",setup,$-setup

; Standalone NEX experiment. NEXLOAD supplies its open handle at $daff
; before control reaches this code. Bank 5 is first after the ULA screen.
; Keep the bytes in the entry bank until the final operating-system call.
    ORG $d400
read_printer:
    di
    ld sp,$dffe
    ld a,($daff)
    ld bc,0
    ld de,512+6912+$1b00
    ld hl,0
    ld ix,0
    rst 8
    db $9f                   ; F_SEEK, absolute
    jr c,.error
    ld a,($daff)
    ld hl,$db00
    ld ix,$db00
    ld bc,256
    rst 8
    db $9d                   ; F_READ: check carry and exact count
    jr c,.error
    ld hl,256
    or a
    sbc hl,bc
    jr nz,.error
    ld a,($daff)
    rst 8
    db $9b                   ; F_CLOSE
    jr c,.error
    di
    ld hl,$db00
    ld de,$5b00
    ld bc,256
    ldir
    jp $de00                 ; toolkit automap-off preamble
.error:
    ld a,2
    out ($fe),a
    di
    halt
    jr .error
    SAVEBIN "bravestarr_recover.bin",read_printer,$-read_printer
