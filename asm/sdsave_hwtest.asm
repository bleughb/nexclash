; SD save hardware test (docs/SDSAVE.md "Hardware test"): a made-up 48K program that saves and loads through the
; ROM, built by `python -m nexclash.sdsave hwtest DIR` into a .nex with the SD save module. On screen, one row per
; step: RUN while it runs (a row left on RUN is where it stopped), then PASS / FAIL; border green = all passed,
; red = a step failed. Don't press keys while it runs (BREAK = SPACE is checked after each ROM call).
;
; Steps (the file is SDTEST.TAP in the folder the .nex was started from; a second run adds to it and still passes):
;   1 SAVE header 1                     4 LOAD header search: header 2 (newest)
;   2 SAVE data 1, 0xD000-0xEFFF (8K,   5 LOAD header search again: header 1
;     crosses slot 7)                   6 LOAD data 1 back after header 1, into cleared memory
;   3 SAVE header 2 + data 2 (0x5B00,   7 VERIFY data 2 (headerless): equal
;     256 bytes: the swapped area)      8 VERIFY data 2 with one byte changed: must fail
;   9 IM 2 on: SAVE 0x8C00 (768 bytes), clear it, LOAD it back
;  10 PRINT through stream 3 (CHAN-OPEN 3, RST 16: keywords, pound, block graphics) -> SDTEST.TXT
;  11 COPY (this screen, with colour bars in rows 18-20 from 2026-12-12) -> SDTEST.PBM, the BMP, the network printer.
;     Steps 10 / 11 pass by returning: the files are compared on the PC.
; RES (0x8B00): 1 / 0 per step; RES + 15 = 0xA5 when the test has finished.

        DEVICE ZXSPECTRUMNEXT

RES     EQU 0x8B00
DONE    EQU RES + 15
HBUF    EQU 0x9800
IMT     EQU 0x9000
SA      EQU 0x04C2
LD      EQU 0x0556

        ORG 0x8000
main:   call test
        jr $

test:   di
        im 1
        xor a
        ld (DONE),a
        ld (fails),a
        call cls
        ld hl,s_title
        ld bc,0x0000
        call print
        ld hl,s_keys
        ld bc,0x1600
        call print
        ld hl,0xD000
        ld bc,0x2000
        ld d,0x5A
        call fill
        ld hl,0x5B00
        ld bc,0x0100
        ld d,0xA5
        call fill
        ld hl,0x8C00
        ld bc,0x0300
        ld d,0x3C
        call fill

        ld a,1                  ; 1 SAVE header 1
        ld hl,s1
        call begin
        ld ix,hdr1
        ld de,17
        xor a
        call SA
        call result

        ld a,2                  ; 2 SAVE data 1
        ld hl,s2
        call begin
        ld ix,0xD000
        ld de,0x2000
        ld a,0xFF
        call SA
        call result

        ld a,3                  ; 3 SAVE header 2 + data 2
        ld hl,s3
        call begin
        ld ix,hdr2
        ld de,17
        xor a
        call SA
        jr nc,.f3
        ld ix,0x5B00
        ld de,0x0100
        ld a,0xFF
        call SA
.f3:    call result

        ld a,4                  ; 4 LOAD header: newest
        ld hl,s4
        call begin
        ld de,hdr2
        call ldhdr
        call result

        ld a,5                  ; 5 LOAD header: the next older
        ld hl,s5
        call begin
        ld de,hdr1
        call ldhdr
        call result

        ld a,6                  ; 6 LOAD data 1 after header 1
        ld hl,s6
        call begin
        ld hl,0xD000
        ld bc,0x2000
        call zero
        ld ix,0xD000
        ld de,0x2000
        ld a,0xFF
        scf
        call LD
        jr nc,.f6
        ld hl,0xD000
        ld bc,0x2000
        ld d,0x5A
        call check
        call z2c
.f6:    call result

        ld a,7                  ; 7 VERIFY data 2
        ld hl,s7
        call begin
        call vfy2
        call result

        ld a,8                  ; 8 VERIFY a changed data 2: must fail
        ld hl,s8
        call begin
        ld hl,0x5B10
        ld a,(hl)
        xor 1
        ld (hl),a
        call vfy2
        ccf
        push af
        ld hl,0x5B10
        ld a,(hl)
        xor 1
        ld (hl),a
        pop af
        call result

        ld a,9                  ; 9 IM 2: SAVE, clear, LOAD
        ld hl,s9
        call begin
        ld hl,IMT
        ld (hl),0x91            ; vectors to 0x9191
        ld de,IMT + 1
        ld bc,256
        ldir
        ld hl,0x9191
        ld (hl),0xFB            ; EI
        inc hl
        ld (hl),0xED            ; RETI
        inc hl
        ld (hl),0x4D
        ld a,high IMT
        ld i,a
        im 2
        ld ix,0x8C00
        ld de,0x0300
        ld a,0xFF
        call SA
        jr nc,.f9
        ld hl,0x8C00
        ld bc,0x0300
        call zero
        ld ix,0x8C00
        ld de,0x0300
        ld a,0xFF
        scf
        call LD
        jr nc,.f9
        ld hl,0x8C00
        ld bc,0x0300
        ld d,0x3C
        call check
        call z2c
.f9:    push af
        di
        im 1
        ld a,0x3F
        ld i,a
        pop af
        call result

        ld a,10                 ; 10 PRINT to stream 3 (LPRINT's way): text to SDTEST.TXT
        ld hl,s10
        call begin
        exx
        push de                 ; RST 16 (PRINT-A-2) leaves DE' at the channel record: kept for BASIC
        exx
        ld a,3
        call 0x1601             ; CHAN-OPEN: channel P, FLAGS bit 1
        ld hl,ptext
.pr:    ld a,(hl)
        cp 0xFF
        jr z,.prd
        push hl
        rst 16
        pop hl
        inc hl
        jr .pr
.prd:   ld a,2
        call 0x1601             ; back to the screen channel
        exx
        pop de
        exx
        di
        scf
        call result

        ld a,11                 ; 11 COPY: this screen to SDTEST.PBM (and the BMP, and the network printer)
        ld hl,s11
        call begin
        call bars
        call 0x0EAC
        di
        scf
        call result

        ld a,(fails)
        or a
        ld hl,s_pass
        ld a,0x60               ; green
        ld e,4
        jr z,.sum
        ld hl,s_fail
        ld a,0x50               ; red
        ld e,2
.sum:   push de
        push hl
        ld b,15
        call attr
        pop hl
        ld bc,0x0F00
        call print
        pop de
        ld a,e
        out (0xFE),a
        rlca
        rlca
        rlca
        ld (0x5C48),a           ; BORDCR
        ld a,0xA5
        ld (DONE),a
        ei
        ret

ldhdr:  ; header search into HBUF -> carry: loaded and equal to (DE)
        push de
        ld hl,HBUF
        ld bc,17
        call zero
        ld ix,HBUF
        ld de,17
        xor a
        scf
        call LD
        pop de
        ret nc
        ld hl,HBUF
        ld b,17
.c:     ld a,(de)
        cp (hl)
        jr nz,.no
        inc hl
        inc de
        djnz .c
        scf
        ret
.no:    or a
        ret

vfy2:   ld ix,0x5B00
        ld de,0x0100
        ld a,0xFF
        or a                    ; NC: VERIFY
        jp LD

z2c:    scf                     ; Z -> carry
        ret z
        or a
        ret

fill:   ; HL, BC, D: (HL) = L ^ H ^ D
        ld a,l
        xor h
        xor d
        ld (hl),a
        inc hl
        dec bc
        ld a,b
        or c
        jr nz,fill
        ret

check:  ; HL, BC, D -> Z: every byte is L ^ H ^ D
        ld a,l
        xor h
        xor d
        cp (hl)
        ret nz
        inc hl
        dec bc
        ld a,b
        or c
        jr nz,check
        ret

zero:   ld (hl),0
        inc hl
        dec bc
        ld a,b
        or c
        jr nz,zero
        ret

begin:  ; A = step, HL = title
        ld (cur),a
        add a,2
        ld b,a
        ld c,0
        push bc
        call print
        pop bc
        push bc
        ld c,27
        ld hl,s_run
        call print
        pop bc
        ld a,0x70               ; yellow
        jp attr

result: ; carry = passed
        ld e,0
        rl e
        ld a,(cur)
        dec a
        ld hl,RES
        add a,l
        ld l,a
        ld (hl),e
        ld a,(cur)
        add a,2
        ld b,a
        ld c,27
        ld hl,s_pass4
        ld a,0x60
        bit 0,e
        jr nz,.p
        ld hl,fails
        inc (hl)
        ld hl,s_fail4
        ld a,0x50
.p:     push bc
        push af
        call print
        pop af
        pop bc
        jp attr

attr:   ; A = attribute for row B
        push af
        ld l,b
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,0x5800
        add hl,de
        pop af
        ld (hl),a
        ld d,h
        ld e,l
        inc de
        ld bc,31
        ldir
        ret

bars:   ; rows 18-20 in colour for COPY: a title; the 8 papers twice each, then BRIGHT (ink the paper's opposite);
        ; the 8 inks on white paper, BRIGHT from column 8, then on black paper, BRIGHT from column 24
        ld hl,s_bars
        ld bc,0x1200
        call print
        ld c,0
.b:     push bc
        ld a,c                  ; row 19: the paper colour (C / 2) and 7 - it as the ink, a digit
        rra
        and 7
        ld d,a
        add a,'0'
        ld b,19
        push de
        call putc
        pop de
        pop bc
        push bc
        ld a,d
        rlca
        rlca
        rlca
        ld e,a
        ld a,d
        xor 7
        or e
        ld e,a
        ld a,c
        and 16                  ; BRIGHT from column 16
        rlca
        rlca
        or e
        ld hl,0x5A60
        ld b,0
        add hl,bc
        ld (hl),a
        ld a,c                  ; row 20: the ink colour (C and 7), a digit
        and 7
        add a,'0'
        ld b,20
        call putc
        pop bc
        push bc
        ld a,c
        and 8                   ; BRIGHT in columns 8-15 and 24-31
        rlca
        rlca
        rlca
        ld e,a
        ld a,c
        and 7
        or e
        bit 4,c
        jr nz,.k
        or 0x38                 ; white paper in columns 0-15, black after
.k:     ld hl,0x5A80
        ld b,0
        add hl,bc
        ld (hl),a
        pop bc
        inc c
        bit 5,c
        jr z,.b
        ret

cls:    ld hl,0x4000
        ld bc,0x1800
        call zero
        ld hl,0x5800
        ld (hl),0x38
        ld de,0x5801
        ld bc,0x02FF
        ldir
        ld a,7
        out (0xFE),a
        ld a,0x38
        ld (0x5C48),a
        ret

print:  ; HL = text (0 at the end), B = row, C = column
        ld a,(hl)
        or a
        ret z
        push hl
        push bc
        call putc
        pop bc
        pop hl
        inc hl
        inc c
        jr print

putc:   ; A = character, B = row, C = column (the ROM's font at 0x3D00)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,0x3C00
        add hl,de
        ex de,hl
        ld a,b
        and 0x18
        or 0x40
        ld h,a
        ld a,b
        and 7
        rrca
        rrca
        rrca
        or c
        ld l,a
        ld b,8
.l:     ld a,(de)
        ld (hl),a
        inc de
        inc h
        djnz .l
        ret

cur:    db 0
fails:  db 0
hdr1:   db 3, "SDTEST1   "
        dw 0x2000, 0xD000, 0x8000
hdr2:   db 3, "SDTEST2   "
        dw 0x0100, 0x5B00, 0x8000
s_title: db "NEXCLASH SD SAVE HARDWARE TEST",0
s_keys: db "DON'T PRESS KEYS WHILE IT RUNS",0
s1:     db "1 SAVE HEADER 1",0
s2:     db "2 SAVE DATA 1 (D000, 8K)",0
s3:     db "3 SAVE HEADER 2 + DATA 2",0
s4:     db "4 LOAD HEADER: NEWEST",0
s5:     db "5 LOAD HEADER: OLDER",0
s6:     db "6 LOAD DATA 1 BACK",0
s7:     db "7 VERIFY DATA 2",0
s8:     db "8 VERIFY CHANGED: FAILS",0
s9:     db "9 IM 2 SAVE + LOAD",0
s10:    db "10 PRINT TEXT (STREAM 3)",0
s11:    db "11 COPY THE SCREEN",0
s_bars: db "COLOUR: PAPER, BRIGHT; INK",0
ptext:  db "10", 0xF5, 34, "Hi", 0x60, 0x7F, 34, ";", 13      ; 10 PRINT "Hi(pound)(c)";
        db "SD PRINT TEST", 6, "A", 0x80, 0x83, 0x8F, 0x8A, 0x85, 13
        db "x=", 0xA5, 0xC5, 0xBE, "1", 0xCB, 0xFA, 13          ; x=RND OR PEEK 1 THEN IF
        db 0xFF
s_run:  db "RUN ",0
s_pass4: db "PASS",0
s_fail4: db "FAIL",0
s_pass: db "ALL 11 PASSED: TAP, TXT, PBM",0
s_fail: db "A STEP FAILED: SEE ABOVE",0
code_end:
        ASSERT code_end <= RES
        SAVEBIN "sdsave_hwtest_code.bin", main, code_end - main
