; Shared keyboard menu. Call with interrupts disabled and a private stack.
menu:
    xor a
    ld (exit_action),a
    ld hl,video_regs
    ld de,saved_regs
    ld b,video_count
.save:
    push bc
    ld bc,$243b
    ld a,(hl)
    out (c),a
    inc b
    in a,(c)
    ld (de),a
    pop bc
    inc hl
    inc de
    djnz .save
    nextreg $56,BACKUP_PAGE
    nextreg $52,10              ; page 10 contains all 6912 bytes of the primary ULA screen
    ld hl,$4000
    ld de,$c000
    ld bc,6912
    ldir
    pause_sound
    nextreg $68,$80             ; hide the ULA until the menu has been drawn
    call install_palette
    call open_clip
    nextreg $69,0
    nextreg $6b,0
    nextreg $15,0
    call draw_home
    nextreg $68,0
    call release
home:
    ld a,(controller_page)
    or a
    call nz,session_keys
    ld a,(exit_action)
    or a
    jr nz,resume
    ld a,$bf                    ; Enter (also supported on the options page)
    in a,($fe)
    rra
    jr nc,resume
    ld a,$f7                    ; 2: show options
    in a,($fe)
    bit 1,a
    jr nz,home
show_options:
    ld hl,options_art
    call draw
    draw_settings
    call release
options:
    handle_settings
    ld a,$bf
    in a,($fe)
    rra
    jr nc,resume
    ld a,$f7                    ; 1: back
    in a,($fe)
    rra
    jr c,options
    call draw_home
    call release
    jr home
resume:
    call release                ; consume the key before the game scans the keyboard
    nextreg $68,$80
    ld hl,$c000
    ld de,$4000
    ld bc,6912
    ldir
    call restore_clip
    call restore_palette
    ld hl,video_regs
    ld de,saved_regs
    ld b,video_count
.restore:
    push bc
    ld bc,$243b
    ld a,(hl)
    out (c),a
    inc b
    ld a,(de)
    out (c),a
    pop bc
    inc hl
    inc de
    djnz .restore
    resume_sound
    ld a,(exit_action)
    or a
    ret z
    ld b,a
    ld a,(controller_page)
    nextreg $53,a
    jp $6003                    ; controller owns its stack and restores the launch image

draw_home:
    ld hl,home_art
    call draw
    ld a,(controller_page)
    or a
    ret z
    ld hl,session_choices
session_line:
    ld de,$5800+32*19+1
    ld c,6
    jp print_line

session_keys:
    ld a,$f7
    in a,($fe)
    bit 3,a
    ld b,1
    ld hl,confirm_restart
    jr z,.ask
    bit 4,a
    ret nz
    inc b
    ld hl,confirm_return
.ask:
    push bc
    call session_line
.wait_release:
    ld a,$f7
    in a,($fe)
    and $18
    cp $18
    jr nz,.wait_release
.wait:
    ld a,$bf
    in a,($fe)
    rra
    jr nc,.yes
    ld a,$f7
    in a,($fe)
    rra
    jr c,.wait
    pop bc
    call draw_home
    jp release
.yes:
    pop bc
    ld a,b
    ld (exit_action),a
    ret
controller_page equ $bef0        ; set only by the self-contained restartable NEX writer
exit_action: db 0
session_choices: db "4 RESTART    5 NXC MENU       ",0
confirm_restart: db "ENTER RESTART GAME    1 CANCEL",0
confirm_return:  db "ENTER NXC MENU        1 CANCEL",0

open_clip:
    ld bc,$243b
    ld a,$1c
    out (c),a
    inc b
    in a,(c)
    swapnib
    and 3
    ld (clip_index),a
    nextreg $1c,4
    ld b,$24
    ld a,$1a
    out (c),a
    inc b
    ld hl,clip_values
    ld d,4
.copy:
    in a,(c)
    ld (hl),a
    inc hl
    out (c),a                   ; reading leaves the clip index in place, writing advances it
    dec d
    jr nz,.copy
    nextreg $1a,0
    nextreg $1a,255
    nextreg $1a,0
    nextreg $1a,191
    ret
restore_clip:
    ld hl,clip_values
    ld d,4
    call write_clip
    ld a,(clip_index)
    or a
    ret z
    ld d,a
    ld hl,clip_values
write_clip:
    ld a,(hl)
    nextreg $1a,a
    inc hl
    dec d
    jr nz,write_clip
    ret
clip_values: ds 4
clip_index: db 0

; Wait only on the keys used by this menu. Other held controls stay available on resume.
release:
    ld a,$bf
    in a,($fe)
    and $11
    cp $11
    jr nz,release
    ld a,$fd
    in a,($fe)
    bit 4,a
    jr z,release
    ld a,$f7
    in a,($fe)
    and MENU_KEY_MASK
    cp MENU_KEY_MASK
    jr nz,release
    ret

state:
    or a
    ld hl,off_text
    ld c,2*8+7
    jr z,.print
    ld hl,on_text
    ld c,6*8
.print:
    jp print_line

; Expand a 6912-byte Spectrum screen from literal and repeated-byte packets.
draw:
    ld de,$4000
.packet:
    ld a,(hl)
    inc hl
    ld c,a
    res 7,c
    inc c
    ld b,0
    bit 7,a
    jr nz,.repeat
    ldir
    jr .next
.repeat:
    ld a,(hl)
    inc hl
    push hl
    ld h,d
    ld l,e
    ld (de),a
    inc de
    dec c
    jr z,.single
    ldir
.single:
    pop hl
.next:
    ld a,d
    cp $5b
    jr nz,.packet
    ret

; Use the second ULA palette. Save both halves of every RGB333 entry we touch.
install_palette:
    nextreg $43,$c2
    ld hl,saved_palette
    ld d,0
    call read_eight
    ld d,16
    call read_eight
    ld hl,menu_palette
    ld d,0
    call write_eight
    ld hl,menu_palette
    ld d,16
    jp write_eight
restore_palette:
    ld hl,saved_palette
    ld d,0
    call write_eight
    ld d,16
    jp write_eight
read_eight:
    ld e,8
.loop:
    ld a,d
    nextreg $40,a
    ld bc,$243b
    ld a,$41
    out (c),a
    inc b
    in a,(c)
    ld (hl),a
    inc hl
    dec b
    ld a,$44
    out (c),a
    inc b
    in a,(c)
    ld (hl),a
    inc hl
    inc d
    dec e
    jr nz,.loop
    ret
write_eight:
    ld e,8
.loop:
    ld a,d
    nextreg $40,a
    ld a,(hl)
    inc hl
    nextreg $44,a
    ld a,(hl)
    inc hl
    nextreg $44,a
    inc d
    dec e
    jr nz,.loop
    ret
saved_palette: ds 32

; DE = attribute address. Use the corresponding bitmap cell and the eight-row status glyph.
print_line:
    ld a,(hl)
    inc hl
    or a
    ret z
    push af
    ld a,c
    ld (de),a
    pop af
    push hl
    push de
    sub 32
    ld l,a
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    push bc
    ld bc,status_glyphs
    add hl,bc
    ld a,d
    sub $58
    rlca
    rlca
    rlca
    or $40
    ld d,a
    ld b,8
.g: ld a,(hl)
    ld (de),a
    inc hl
    inc d
    djnz .g
    pop bc
    pop de
    pop hl
    inc de
    jr print_line

on_text: db " ON ",0
off_text: db " OFF",0
status_glyphs: INCBIN "art/menu-font.bin"
video_regs: db $56,$52,$15,$6b,$69,$43,$40,$68
video_count EQU $-video_regs
saved_regs: ds video_count
saved_sp: dw 0
