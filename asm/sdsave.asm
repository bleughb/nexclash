; SD save: the shared module that sends a program's tape SAVE / LOAD to a .TAP file on the SD card (docs/SDSAVE.md).
; Assembled by tools/asm2profile.py sdsave into docs/profiles/sdsave.json; built into a .nex by nexclash/sdsave.py.
;
; The card is a tape. SA-BYTES appends the block to <name>.TAP (in the program's folder) exactly as a tape image
; holds it (length, flag, data, checksum), so the file opens in any emulator. LD-BYTES offers the program the
; file's blocks newest first: a header search gets the newest header of the asked length, then the next older one
; each time the program asks again (its own name test decides, as with a real tape), and the data load after a
; header gets the block after it. A load the file cannot answer goes on to the real tape routine (the Next's EAR
; input), as if the card were not there.
;
; Where it runs (48K and 128K builds; a 128K program reaches it with its 48K ROM paged in, as nearly all do to save):
; - alt ROM image 1 (the build's copy of the 48K ROM): 0x04C6 (SA-BYTES after its push of SA/LD-RET) and 0x0562
;   (LD-BYTES after its push) jump to small stubs in SA-BYTES's own body, which the card makes unused. Callers of
;   0x04C2 / 0x0556 / 0x04C6 / 0x0562 all arrive there; a call into the middle of either routine does not (the
;   detection reports one: nexclash/sdsave.py scan).
; - the module: page MP, mapped at slot 7 (0xE000) by the stubs while it runs, with its own stack and variables;
;   every printing routine is in the print page PP (bank 44), mapped at slot 6 (0xC000) by far for a call; page MP2
;   (bank 45's second 8K) and page 89 are kept free, one for each side to grow into (docs/SDSAVE.md "Pages").
; - the call cell: for each disk call the module puts the system's own 0x5B00-0x5CFF back (copied at boot, before
;   the game, and kept as the system leaves it after each call), and its cell, IM 2 table, stack and buffer at
;   0x5D00-0x5FFF, after keeping the game's 0x5B00-0x5FFF in its page. The cell makes the call in the layout that
;   NextZXOS needs, proven on hardware by R-Type's loader (games/r_type.md "CSpect fakes RST 08"), and puts the
;   game's 7FFD back after it (its bank, the screen it shows, the lock; C_7F, made by swap_in): 48K BASIC ROM
;   (1FFD = 04, 7FFD = 10, also in BANK678 0x5B67 / BANKM 0x5B5C), MMU 2-7 = 10, 11, 4, 5, 0, 1, alt ROM off, ROM in
;   slots 0 / 1, stack and buffers in 0x4000-0xBFDF, IY = 0x5C3A, DivMMC automap on for the call only.
;   Interrupts during the call: IM 1 / IM 0 go to 0x0038 as under NextZXOS; IM 2 meets an EI / RETI through the
;   cell's table (I = 0x5E). The game's interrupt mode is never changed.
; Hardware: the hardware test (asm/sdsave_hwtest.asm, all 9 steps) passed on the owner's N-Go, 2026-12-10. The module
; test (nexclash/sdsave.py selfcheck) runs it on a model that checks every disk call against those conditions.

        DEVICE ZXSPECTRUMNEXT
MP      EQU 90                  ; the module's page (bank 45, first 8K)
MP2     EQU 91                  ; its second page (bank 45, second 8K): kept free for the save / load side to grow into
PP      EQU 88                  ; the print page (bank 44, first 8K): at slot 6 while a print routine runs (far); page 89
                                ; (bank 44, second 8K) is kept free for printing to grow into
SWAP    EQU 0x5B00              ; 0x5B00-0x5FFF: the game's, kept in GCOPY during a call
OSLEN   EQU 0x0200              ; 0x5B00-0x5CFF: the system's (NEXLOAD's paging routines, BANKM, ...; system variables)
SWAPLEN EQU 0x0500
CELL    EQU 0x5D00
IMTAB   EQU 0x5E00              ; 257 x 0x5F
CSTACK  EQU 0x5F5F              ; down to 0x5F01
ISR     EQU 0x5F5F              ; EI / RETI
BOUNCE  EQU 0x5F62              ; 0x5F62-0x5FE1: every byte to or from the card passes here
BUFLEN  EQU 128
FNAME   EQU 0x5FE2              ; 13 bytes
C_7F    EQU 0x5FEF              ; the game's 7FFD: put back after each call
C_A     EQU 0x5FF0              ; the cell's variables
C_BC    EQU 0x5FF1
C_DE    EQU 0x5FF3
C_IX    EQU 0x5FF5
C_FN    EQU 0x5FF7
C_CF    EQU 0x5FF8              ; 0xFF: the call failed
C_SP    EQU 0x5FF9
C_0A    EQU 0x5FFB              ; NextReg 0x0A, 0x8C, MMU 0 / 1 as the game had them
C_8C    EQU 0x5FFC
C_M0    EQU 0x5FFD
C_M1    EQU 0x5FFE

; the module page as seen at 0xE000
V_SP    EQU 0xF200              ; the game's SP
V_IX    EQU 0xF202
V_DE    EQU 0xF204
V_HL    EQU 0xF206              ; L = the game's slot 7 page, H = flag (in) / result (out)
V_FLAG  EQU 0xF207
V_C     EQU 0xF208              ; 0xFF LOAD, 0x00 VERIFY
V_IY    EQU 0xF209
V_M6    EQU 0xF20B
V_I     EQU 0xF20C
V_OP    EQU 0xF20D              ; 0 save, 1 load
V_LAST  EQU 0xF20E              ; 0: nothing shown yet, 1: a header shown, 2: a data block
V_HEAD  EQU 0xF20F              ; the entry of the header shown
V_N     EQU 0xF210              ; entries in INDEX
V_K     EQU 0xF211              ; the entry in use
V_HDL   EQU 0xF212
V_SUM   EQU 0xF213
V_OK    EQU 0xF214
V_POS   EQU 0xF215              ; the game address of the next byte
V_LEFT  EQU 0xF217
V_REQ   EQU 0xF219
V_OFF   EQU 0xF21B              ; 4 bytes: the file offset (scan) / the file length after it
V_SEEK  EQU 0xF21F              ; 4 bytes
V_NAMED EQU 0xF223              ; 1: a named header went into V_NAME's file, its data block goes there next
V_NAME  EQU 0xF224              ; 13 bytes: NAME.TAP and a 0, from the header the program saved
V_RAW   EQU 0xF231              ; 10 bytes: that header's name as the program wrote it
V_NEND  EQU 0xF23B              ; 2 bytes: that file's length after its header
V_PCOL  EQU 0xF23D              ; printing: the column of the text line
V_PST   EQU 0xF23E              ; 0, or the bytes a control code still takes (1 skip, 2 AT line, 3 AT column, 4 TAB)
V_TLEN  EQU 0xF23F              ; bytes in TBUF
V_PREV  EQU 0xF240              ; the last byte put in TBUF
V_Y     EQU 0xF241              ; COPY: the screen line
V_LINES EQU 0xF242              ; 2 bytes: the PBM's height after this COPY
V_LFILE EQU 0xF244              ; 1: loads read V_NAME's file (the ROM's LOAD "name" found NAME.TAP), 0: the program's
V_DH    EQU 0xF245              ; LOAD "": the folder's handle
V_PN    EQU 0xF246              ; entries in PLIST (slot 0: the program's file)
V_PK    EQU 0xF247              ; the entry shown
V_P0    EQU 0xF248              ; the first entry shown (1: the program's file is not on the card)
V_OWN   EQU 0xF249              ; 1: the program's file is on the card
V_PKEY  EQU 0xF24A              ; the key down at the last look
V_PATR  EQU 0xF250              ; 32: line 23's attributes, kept
V_LINE  EQU 0xF270              ; 32: the line's text
V_NET   EQU 0xF290              ; the network printer: 0 not looked for, 1 none, 2 named, 3 the chip ready, 4 connected
V_NL    EQU 0xF291              ; the raster line at the last look
V_NTN   EQU 0xF292              ; bytes in V_NTAIL
V_NF    EQU 0xF293              ; 2 bytes: frames still to wait
V_NWL   EQU 0xF295              ; 2 bytes: the texts waited for
V_NTAIL EQU 0xF297              ; 18: the last bytes from the ESP
V_PORT  EQU 0xF2A9              ; 6: the printer's port, as text
V_HOST  EQU 0xF2AF              ; 48: its name or address (to 0xF2DF)
V_BT    EQU 0xF2E0              ; 4: COPY's BMP, the byte for each two pixels of one attribute
V_PCS   EQU 0xF2E4              ; the network printer's characters (PRINTER.CFG): 0 PC-8, 1 UTF-8, 2 ASCII
V_PCOPY EQU 0xF2E5              ; COPY to the network printer (PRINTER.CFG COPY=): bit 0 PostScript, bit 1 mono; 4 ESC/P; 5 off
V_NB    EQU 0xF2E6              ; 2: bytes in NBUF (COPY's picture on its way to the printer)
V_NERR  EQU 0xF2E8              ; 1: a part of the picture was not sent (the rest is dropped)
V_RN    EQU 0xF2E9              ; COPY's PCL row: its bytes in BOUNCE
V_PKN   EQU 0xF2EA              ; and their count once packed
V_SRC   EQU 0xF2EB              ; 1: the block saved is in this page (G+DOS's header at G_HB), not the game's memory
V_GA    EQU 0xF2EC              ; G+DOS hook: A back to the program
V_GCF   EQU 0xF2ED              ; and its F (carry: failed)
V_GBC   EQU 0xF2EE              ; 2: BC in and out
V_GHL   EQU 0xF2F0              ; 2: HL out
V_GOK   EQU 0xF2F2              ; 1: HGFLE found the file (V_NAME), LBYT / HLDBK read it
G_UF    EQU PSAVE               ; 24: the program's UFIA (PSAVE is free outside the LOAD "" picker)
G_HB    EQU PSAVE + 24          ; 17: the tape header made from it
G_9     EQU PSAVE + 41          ; 9: the +D file header HGFLE serves first (type, length, start, BASIC length, autostart)
G_POS   EQU PSAVE + 50          ; 2: bytes LBYT / HLDBK served since HGFLE
G_EOF   EQU 6                   ; A after a failed hook (with carry): the programs found test the carry only
PSAVE   EQU 0xF700              ; 256: line 23's pixels, kept
PLIST   EQU INDEX               ; NPICK x 13 (+ 1 being read), before any scan
NPICK   EQU 38
PROW    EQU 0x50E0              ; screen line 23
PATTR   EQU 0x5AE0
PCOLOUR EQU 0x4F                ; bright white on blue
TBUF    EQU 0xF600             ; 256: text on its way to NAME.TXT (INDEX ends here)
MSTACK  EQU 0xF400              ; down to 0xF300
INDEX   EQU 0xF400              ; 64 x 8: offset (4), block length (2), flag, 0 - the newest 64 blocks
NINDEX  EQU 64
OSCOPY  EQU 0xF800              ; the system's 0x5B00-0x5CFF (the boot copy, then as each call leaves it)
GCOPY   EQU 0xFA00              ; the game's 0x5B00-0x5FFF during a call

; ------------------------------------------------------------------------------------------- alt ROM image 1
        ORG 0x04C6
rom_sa: jp sa_stub              ; was LD HL,0x1F80
sa_stub:                        ; A = flag, IX = start, DE = length (interrupts may still be on: SA-BYTES's DI is later)
        di
        ld h,a
        ld bc,0x243B
        ld a,0x57
        out (c),a
        inc b
        in a,(c)
        ld l,a                  ; L = the game's slot 7 page
        nextreg 0x57,MP
        jp mod_sa
sa_back:                        ; from the module, the game's SP back: L = slot 7 page, H = 1 saved, 0 not
        ld a,l
        nextreg 0x57,a
        ld a,h
        rra                     ; carry = saved; NC (as BREAK on a tape) when the card refused the block
        ret
ld_stub:                        ; from 0x0562: A' = flag, F' carry = LOAD (NC: VERIFY), IX = start, DE = length
        di
        ex af,af'
        push af                 ; on the game's stack, while slot 7 is still the game's
        ex af,af'
        ld bc,0x243B
        ld a,0x57
        out (c),a
        inc b
        in a,(c)
        ld l,a
        pop af
        push af
        ld h,a                  ; H = flag
        sbc a,a
        ld c,a                  ; C = 0xFF LOAD, 0x00 VERIFY
        nextreg 0x57,MP
        jp mod_ld
ld_back:                        ; L = slot 7 page, H = 0 failed, 1 loaded, 2 not on the card
        ld a,l
        nextreg 0x57,a
        pop af
        ex af,af'               ; A' / F' as the program set them (the tape needs them)
        ld a,h
        cp 2
        jr z,.tape
        rra                     ; carry = loaded
        ret
.tape:  in a,(0xFE)             ; the two instructions under the JP at 0x0562
        rra
        jp 0x0565
rom_end:
        ASSERT rom_end <= 0x053F        ; SA/LD-RET stays
        SAVEBIN "sdsave_romsa.bin", rom_sa, rom_end - rom_sa

        ORG 0x0562
rom_ld: jp ld_stub              ; was IN A,(0xFE) / RRA
        SAVEBIN "sdsave_romld.bin", rom_ld, 3

        ORG 0x09F4
rom_po: jp po_stub              ; PRINT-OUT, was CALL PO-FETCH
        SAVEBIN "sdsave_rompo.bin", rom_po, 3

        ORG 0x0EAC
rom_cp: jp cp_stub              ; COPY, was DI / LD B,0xB0
        SAVEBIN "sdsave_romcp.bin", rom_cp, 3

        ORG 0x15F2
rom_pa: jp pa_stub              ; PRINT-A-2 (RST 16), was EXX / PUSH HL / LD HL,(CURCHL)
        SAVEBIN "sdsave_rompa.bin", rom_pa, 3

        ORG 0x3880              ; the 48K ROM's spare 0xFF bytes (0x386E-0x3CFF), below the register block at 0x3CE0
po_stub:                        ; PRINT-OUT, A = the character: to the printer (FLAGS bit 1) it goes to the card
        bit 1,(iy+1)
        jr nz,po_prn
        call 0x0B03             ; the two instructions under the JP at 0x09F4
        jp 0x09F7
po_prn: push hl
        push de
        push bc
        ld h,a                  ; H = the character
        ld a,i                  ; IFF2 into P/V, read twice (an interrupt during the first can read as off)
        jp pe,.on
        ld a,i
.on:    di
        push af                 ; P/V: interrupts were on
        ld bc,0x243B
        ld a,0x57
        out (c),a
        inc b
        in a,(c)
        ld l,a                  ; L = the program's slot 7 page
        nextreg 0x57,MP
        jp mod_pr
po_back:                        ; from the module, SP back: L = slot 7 page
        ld a,l
        nextreg 0x57,a
        pop af
        pop bc
        pop de
        pop hl
        ret po                  ; interrupts were off
        ei
        ret
cp_stub:                        ; COPY: the top 22 lines of the screen to the card
        di
        ld bc,0x243B
        ld a,0x57
        out (c),a
        inc b
        in a,(c)
        ld l,a
        nextreg 0x57,MP
        jp mod_cp
cp_back:
        ld a,l
        nextreg 0x57,a
        ei                      ; as COPY-END
        ret
pa_stub:                        ; RST 16, A = the character: a channel P with its own driver (a Centronics or RS232
        exx                     ; interface's, installed by the program) goes to the card as well; all else as ROM
        push hl
        ld hl,(0x5C51)          ; CURCHL
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = the channel's output routine
        push hl
        push af
        inc hl
        inc hl
        inc hl
        ld a,(hl)
        cp 'P'
        jr nz,.rom
        ld a,d
        cp 0x09
        jr nz,.card
        ld a,e
        cp 0xF4
        jr nz,.card             ; 0x09F4: PRINT-OUT, which po_stub catches
.rom:   pop af
        pop hl
        ex de,hl                ; as the ROM: HL = the routine, DE = CURCHL + 1
        jp 0x15FB
.card:  pop af
        pop hl
        pop hl
        exx
        jr po_prn
romhi_end:
        ASSERT romhi_end <= 0x3CE0
        SAVEBIN "sdsave_romhi.bin", po_stub, romhi_end - po_stub

; +D / DISCiPLE (G+DOS) hooks, written only into builds whose program calls them (nexclash/sdsave.py gdos_sites):
; RST 8 at 0x0008 jumps to g_stub. A code 0x21 or 0x33-0x47 after the RST goes to the module (sd_gd); any other
; code runs the ROM's three instructions there and goes on to its error report, as before.
        ORG 0x0008
rom_r8: jp g_stub               ; was LD HL,(CH_ADD)
        SAVEBIN "sdsave_rom08.bin", rom_r8, 3

        ORG 0x3910              ; inside 0x3901-0x39FE: no byte at xxFF / xx00, which an IM 2 vector may read
g_stub: ex (sp),hl              ; HL = the code's address, the program's HL on the stack
        push af
        ld a,(hl)
        cp 0x21                 ; select drive (PAW +D)
        jr z,.us
        cp 0x33
        jr c,.rom
        cp 0x48
        jr c,.us
.rom:   pop af
        ex (sp),hl
        ld hl,(0x5C5D)          ; the instruction under the JP at 0x0008, then the ROM's error report
        jp 0x000B
.us:    inc hl
        push hl                 ; the return, past the code
        push bc                 ; frame: BC, return, F, A, HL (the module reads and writes them)
        ld h,a                  ; H = the code, bit 7: interrupts were on
        ld a,i
        jp pe,.on
        ld a,i
.on:    di
        ld a,h
        jp po,.off
        or 0x80
.off:
g_code: ld h,a
        ld bc,0x243B
        ld a,0x57
        out (c),a
        inc b
        in a,(c)
        ld l,a                  ; L = the game's slot 7 page
        nextreg 0x57,MP
        jp mod_gd
g_back:                         ; from the module: L = slot 7 page, H bit 7 = interrupts on; the frame holds the results
        ld a,l
        nextreg 0x57,a
        ld a,h
        pop bc
        pop hl                  ; the return
        rla
        jr nc,.di
        pop af
        ex (sp),hl
        ei
        ret
.di:    pop af
        ex (sp),hl
        ret
; TR-DOS (Beta 128): each CALL / JP 3D13 of a program that saves through it (nexclash/sdsave.py trdos_sites) is made
; CALL / JP t_stub. The function in C goes to the module as code 0x60 + C, with the same frame as a G+DOS hook.
t_stub: ex (sp),hl              ; HL = the return, the program's HL on the stack
        push af
        push hl
        push bc
        ld a,c
        add a,0x60
        ld h,a                  ; as g_stub from here (H = code; interrupts)
        ld a,i
        jp pe,.on
        ld a,i
.on:    di
        ld a,h
        jp po,g_code
        or 0x80
        jp g_code
romgd_end:
        ASSERT romgd_end <= 0x39FF
        SAVEBIN "sdsave_romgd.bin", g_stub, romgd_end - g_stub

; The PAW +3 disk runtime (+3DOS OPEN / WRITE / READ on "A:NAME.X"), written only into builds whose program has it
; (nexclash/sdsave.py p3paw_sites): its save / load entry calls p3_tape instead of its name builder and +3DOS routine,
; so the position is a tape SAVE / LOAD "NAME" CODE, which the hooked SA-BYTES / LD-BYTES take to <NAME>.TAP on the
; card. IX = PAW's header (name at +1, length at +0x0B, start at +0x0D); T_ADDR (0x5C74) 0 = save, else load.
; The save is SA-CONTR without its "Start tape, then press any key" wait and its pause; the load is the ROM's own
; LOAD ... CODE (0x0708: the header search by name, then the data).
        ORG 0x3A10              ; inside 0x3A01-0x3AFE: no byte at xxFF / xx00
p3_tape:
        push ix
        ld c,(ix+0x0D)
        ld b,(ix+0x0E)          ; BC = start
        ld a,(0x5C74)
        and a
        jr z,.save
        call 0x0708             ; LOAD "name" CODE start (IX+0x0D / 0x0E = BC, type 3, SA-ALL)
        pop ix
        ret
.save:  ld (ix+0),3             ; CODE
        push bc
        push ix
        ld de,17
        xor a
        call 0x04C2             ; the header
        pop ix
        ld e,(ix+0x0B)
        ld d,(ix+0x0C)
        ld a,0xFF
        pop ix                  ; IX = start
        call 0x04C2             ; the data
        pop ix
        ret
romp3_end:
        ASSERT romp3_end <= 0x3AFF
        SAVEBIN "sdsave_romp3.bin", p3_tape, romp3_end - p3_tape

; ------------------------------------------------------------------------------------------- the module (slot 7)
        ORG 0xE000
mod_start:
mod_pr: jp sd_pr                ; E000
mod_sa: jp sd_sa                ; E003
mod_ld: jp sd_ld                ; E006
cfg_name:                       ; E009: the file, 8.3 and a 0 (nexclash/sdsave.py writes it)
        db "SAVES.TAP",0
        ds cfg_name + 13 - $
mod_cp: jp sd_cp                ; E016
cfg_7f: db 0x30                 ; E019: the game's 7FFD bits 4-5 (ROM 1, lock); nexclash/sdsave.py writes it (128K)
mod_gd: jp sd_gd                ; E01A: G+DOS hooks (RST 8), from g_stub

; ---------------------------------------------------------------- PRINT: the entries (the print page does the rest)
; The ROM's print and COPY stubs come here (page MP at slot 7); the work is in the print page PP, called through far
; (PP at slot 6 for the call, the program's page put back after it). docs/SDSAVE.md "Pages".
sd_pr:                          ; H = the character, L = slot 7 page; most characters only go into TBUF
        ld (V_SP),sp
        ld sp,MSTACK
        ld (V_HL),hl
        ld hl,p_char
        call far
        ld hl,(V_HL)
        ld sp,(V_SP)
        jp po_back

sd_cp:  ld (V_SP),sp
        ld sp,MSTACK
        ld (V_HL),hl
        call ctx_in
        ld hl,p_copy
        call far
        call ctx_out
        ld hl,(V_HL)
        ld sp,(V_SP)
        jp cp_back


ctx_in:                         ; as sd_go: I, IY, slot 6 kept; the system's area and the cell in
        ld (V_IY),iy
        ld a,i                  ; I as a value (the program's I, put back by ctx_out)
        ld (V_I),a
        ld a,0x56
        call nr_get
        ld (V_M6),a
        jp swap_in
ctx_out:
        call swap_out
        ld a,(V_I)
        ld i,a
        ld a,(V_M6)
        nextreg 0x56,a
        ld iy,(V_IY)
        ret


sd_sa:  ld (V_SP),sp
        ld sp,MSTACK
        xor a
        jr sd_go
sd_ld:  ld (V_SP),sp
        ld sp,MSTACK
        ld a,1
sd_go:  ld (V_OP),a
        ld (V_IX),ix
        ld (V_DE),de
        ld (V_HL),hl
        ld a,c
        ld (V_C),a
        ld (V_IY),iy
        ld a,i                  ; I as a value (the game's I, put back on the way out)
        ld (V_I),a
        ld a,0x56
        call nr_get
        ld (V_M6),a
        call swap_in
        ld a,(V_OP)
        or a
        jr nz,.ld
        call do_save
        ld (V_FLAG),a           ; H = the result
        ld hl,(V_IX)            ; IX past the block, DE = FFFF (as SA-BYTES leaves them: code after a copy taken
        ld de,(V_DE)            ; over by CALL 04C6 sees what the copy would have left)
        add hl,de
        ld (V_IX),hl
        ld hl,0xFFFF
        ld (V_DE),hl
        jr .out
.ld:    call do_load
        ld (V_FLAG),a           ; H = the result
        ld hl,(V_IX)            ; loaded: IX past the block, DE = 0 (as LD-BYTES leaves them)
        dec a
        jr nz,.out
        ld de,(V_DE)
        add hl,de
        ld (V_IX),hl
        ld hl,0
        ld (V_DE),hl
.out:   call swap_out
        ld a,(V_I)
        ld i,a
        ld a,(V_M6)
        nextreg 0x56,a
        ld iy,(V_IY)
        ld ix,(V_IX)
        ld de,(V_DE)
        ld hl,(V_HL)
        ld sp,(V_SP)
        ld a,(V_OP)
        or a
        jp z,sa_back
        jp ld_back

; ---------------------------------------------------------------- +D / DISCiPLE (G+DOS) file hooks (docs/SDSAVE.md)
; A save is a tape save: HOFLE makes a 17-byte tape header from the UFIA (IX) and HSVBK the data block, both through
; do_save, so the card gets <program>.TAP and <NAME>.TAP exactly as a ROM SAVE "NAME" makes them. HGFLE opens
; <NAME>.TAP; LBYT gives the 9-byte +D file header first, then the data; HLDBK loads the data block.
sd_gd:  ld (V_SP),sp            ; H = the code (bit 7: interrupts on), L = slot 7 page; DE, IX as the program set them
        ld sp,MSTACK
        ld (V_HL),hl
        ld (V_IX),ix
        ld (V_DE),de
        call ctx_in
        ld a,0xFF
        ld (V_C),a              ; mem_put loads
        ld hl,(V_SP)            ; the frame: BC, the return, F, A, HL
        ld de,V_GBC
        call g_peek2
        inc hl
        inc hl
        inc hl
        call peek
        ld (V_GA),a
        inc hl
        ld de,V_GHL
        call g_peek2
        xor a
        ld (V_GCF),a
        ld a,(V_HL + 1)
        and 0x7F
        ld b,a
        ld hl,g_tab
.f:     ld a,(hl)
        or a
        jr z,.none
        cp b
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        jr nz,.f
        ex de,hl
        call .go
        jr .done
.none:  call g_fail
.done:  ld hl,(V_SP)
        ld a,(V_GBC)
        call poke
        inc hl
        ld a,(V_GBC + 1)
        call poke
        inc hl
        inc hl
        inc hl
        ld a,(V_GCF)
        call poke
        inc hl
        ld a,(V_GA)
        call poke
        inc hl
        ld a,(V_GHL)
        call poke
        inc hl
        ld a,(V_GHL + 1)
        call poke
        call ctx_out
        ld ix,(V_IX)
        ld de,(V_DE)
        ld hl,(V_HL)
        ld sp,(V_SP)
        jp g_back
.go:    jp (hl)

g_tab:  db 0x21
        dw g_ok                 ; select drive
        db 0x35
        dw g_hofle
        db 0x37
        dw g_hsvbk
        db 0x38
        dw g_ok                 ; CFSM: each block is on the card already
        db 0x3B
        dw g_hgfle
        db 0x3C
        dw g_lbyt
        db 0x3D
        dw g_hldbk
        db 0x40
        dw g_ok                 ; REST
        db 0x41
        dw g_heraz
        db 0x47
        dw g_patch
        db 0x60                 ; TR-DOS (0x60 + C): 00 restart, 01 select drive, 07 catalogue, 18 disk type: done
        dw g_ok
        db 0x61
        dw g_ok
        db 0x67
        dw g_ok
        db 0x78
        dw g_ok
        db 0x65
        dw t_rd                 ; 05 read sectors
        db 0x66
        dw t_wr                 ; 06 write sectors
        db 0x68
        dw t_desc               ; 08 read descriptor
        db 0x6A
        dw t_find               ; 0A find
        db 0x6B
        dw t_save               ; 0B save CODE
        db 0x72
        dw t_del                ; 12 delete
        db 0x73
        dw t_13                 ; 13 16 bytes HL -> 0x5CDD
        db 0x74
        dw t_14                 ; 14 16 bytes 0x5CDD -> HL
        db 0x7E                 ; a game's own +3DOS save / load, patched (nexclash/sdsave.py OWN_P3): C = 1E / 1F
        dw o_save
        db 0x7F
        dw o_load
        db 0

g_peek2:                        ; HL = a game address -> 2 bytes at DE, HL past them
        push de
        call peek
        pop de
        ld (de),a
        inc de
        inc hl
        push de
        call peek
        pop de
        ld (de),a
        inc hl
        ret

g_patch:
        ld hl,1                 ; PATCH: HL = 1, a +D
        ld (V_GHL),hl
g_ok:   xor a
        ld (V_GA),a
        ld a,0x40               ; Z, NC
        ld (V_GCF),a
        ret
g_res:  or a                    ; A = 1 done, 0 not
        jp nz,g_ok
g_fail: ld a,G_EOF
        ld (V_GA),a
        ld a,0x01               ; carry
        ld (V_GCF),a
        ret

g_name:                         ; the UFIA's name (IX + 5) -> V_NAME = NAME.TAP, FNAME too; Z: no usable name
        ld hl,(V_IX)
        push hl
        ld de,4
        add hl,de
        ld (V_IX),hl
        call get_name
        pop hl
        ld (V_IX),hl
        ret z
        ld hl,V_NAME
        ld de,FNAME
        ld bc,13
        ldir
        or 1
        ret

g_hofle:                        ; HOFLE: the UFIA as a tape header, saved as one
        ld hl,(V_IX)
        ld de,G_UF
        ld b,24
.c:     push de
        call peek
        pop de
        ld (de),a
        inc de
        inc hl
        djnz .c
        ld hl,G_UF + 5
        ld de,G_HB + 1
        ld bc,10
        ldir
        ld hl,(G_UF + 16)       ; length
        ld (G_HB + 11),hl
        ld hl,(G_UF + 20)       ; BASIC length (param 2)
        ld (G_HB + 15),hl
        ld a,(G_UF + 15)        ; type
        ld (G_HB),a
        or a
        ld hl,(G_UF + 18)       ; start (param 1)
        jr nz,.p
        ld hl,(G_UF + 22)       ; BASIC: the autostart line
.p:     ld (G_HB + 13),hl
        ld hl,G_HB
        ld de,17
        xor a
        inc a
        ld (V_SRC),a
        xor a
        call g_save
        xor a
        ld (V_SRC),a
        ld a,b
        jp g_res

g_hsvbk:                        ; HSVBK: DE = start, BC = length, saved as the data block
        ld hl,(V_DE)
        ld de,(V_GBC)
        ld a,0xFF
        call g_save
        ld a,b
        jp g_res

g_save:                         ; HL = start, DE = length, A = flag -> B = 1 saved, 0 not (V_IX, V_DE kept)
        ld (V_FLAG),a
        ld bc,(V_IX)
        push bc
        ld bc,(V_DE)
        push bc
        ld (V_IX),hl
        ld (V_DE),de
        call do_save
        ld b,a
        pop hl
        ld (V_DE),hl
        pop hl
        ld (V_IX),hl
        ret

g_hgfle:                        ; HGFLE: <NAME>.TAP, a header block and a data block
        call g_name
        jp z,g_fail
g_open:                         ; V_NAME = FNAME: the file opened for LBYT / HLDBK (V_GOK = 1), else g_fail
        xor a
        ld (V_GOK),a
        ld h,a
        ld l,a
        ld (G_POS),hl
        ld (V_SEEK),hl
        ld (V_SEEK + 2),hl
        ld bc,24
        call g_read
        jp c,g_fail
        ld hl,(BOUNCE)
        ld de,19
        or a
        sbc hl,de
        jp nz,g_fail            ; not a header block
        ld a,(BOUNCE + 2)
        or a
        jp nz,g_fail
        ld a,(BOUNCE + 23)
        inc a
        jp nz,g_fail            ; no data block after it
        ld a,(BOUNCE + 3)
        ld (G_9),a              ; type
        ld hl,(BOUNCE + 14)
        ld (G_9 + 1),hl         ; length
        ld hl,(BOUNCE + 18)
        ld (G_9 + 5),hl         ; BASIC length
        ld hl,(BOUNCE + 16)
        ld de,0
        or a
        jr nz,.code
        ex de,hl                ; BASIC: the autostart line, the program at PROG's usual place
        ld hl,0x5CCB
.code:  ld (G_9 + 3),hl         ; start
        ld (G_9 + 7),de
        ld a,1
        ld (V_GOK),a
        jp g_ok

g_lbyt:                         ; LBYT: A = the next byte (the 9-byte header, then the data)
        ld a,(V_GOK)
        or a
        jp z,g_fail
        ld hl,(G_POS)
        ld de,9
        or a
        sbc hl,de
        jr nc,.file
        add hl,de
        ld de,G_9
        add hl,de
        ld a,(hl)
        jr .got
.file:  call g_at
        ld bc,1
        call g_read
        jp c,g_fail
        ld a,(BOUNCE)
.got:   ld (V_GA),a
        ld hl,(G_POS)
        inc hl
        ld (G_POS),hl
        xor a                   ; NC
        ld (V_GCF),a
        ret

g_at:                           ; V_SEEK = the data's offset in the file (24) + G_POS - 9 (0 at least); FNAME = V_NAME
        ld hl,(G_POS)
        ld de,9
        or a
        sbc hl,de
        jr nc,.k
        ld hl,0
.k:     ld de,24
        add hl,de
        ld (V_SEEK),hl
        ld hl,0
        ld (V_SEEK + 2),hl
        ld hl,V_NAME
        ld de,FNAME
        ld bc,13
        ldir
        ret

g_read:                         ; FNAME from V_SEEK: BC bytes -> BOUNCE; carry: failed or short
        push bc
        ld b,0x01               ; FA_READ
        call f_open
        pop bc
        ret c
        push bc
        call f_seek
        pop bc
        jr c,.e
        call f_rd
.e:     push af
        call f_close
        pop af
        ret

g_hldbk:                        ; HLDBK: DE = start, BC = length, from the data
        ld a,(V_GOK)
        or a
        jp z,g_fail
        call g_at
        ld b,0x01
        call f_open
        jp c,g_fail
        call f_seek
        jr c,.err
        ld hl,(V_DE)
        ld (V_POS),hl
        ld hl,(V_GBC)
        ld (V_LEFT),hl
.loop:  ld hl,(V_LEFT)
        ld a,h
        or l
        jr z,.done
        call chunk
        push bc
        call f_rd
        pop bc
        jr c,.err
        push bc
        call mem_put
        pop bc
        call advance
        jr .loop
.done:  call f_close
        ld hl,(G_POS)
        ld bc,(V_GBC)
        add hl,bc
        ld (G_POS),hl
        jp g_ok
.err:   call f_close
        jp g_fail

g_heraz:                        ; HERAZ: <NAME>.TAP deleted (none there: done, as on a +D)
        call g_name
        jp z,g_ok
.u:     ld ix,FNAME
        ld a,'*'
        ld e,0xAD               ; F_UNLINK
        call esx
        jp g_ok

;  TR-DOS functions (C) on <NAME>.TAP, the name at 0x5CDD (8 characters). A file is one CODE header and its data, as
; a ROM SAVE makes it. Find gives entry 0 (or C = 0xFF); its descriptor says start, length, sectors, first sector 0
; on track T_TRK, so sectors are 256-byte pieces of the data. A save is whole sectors (the length rounded up to 256,
; as TR-DOS writes them from memory). A sector write must cover the whole file from its start (the program rewriting
; a file in place): the file is saved again.
T_TRK   EQU 1
t_name:                         ; 0x5CDD's 8 characters -> V_NAME = NAME.TAP, FNAME too; Z: no usable name
        ld hl,0x5CDD
        ld de,G_UF + 1
        ld b,8
.c:     push de
        call peek
        pop de
        ld (de),a
        inc de
        inc hl
        djnz .c
        ld a,' '
        ld (de),a
        inc de
        ld (de),a
t_nm2:  ld hl,(V_IX)            ; G_UF + 1 = 10 characters -> as t_name
        push hl
        ld hl,G_UF
        ld (V_IX),hl
        ld a,1
        ld (V_SRC),a
        call get_name
        push af
        xor a
        ld (V_SRC),a
        pop af
        pop hl
        ld (V_IX),hl
        ret z
        ld hl,V_NAME
        ld de,FNAME
        ld bc,13
        ldir
        or 1
        ret

t_13:   ld hl,(V_GHL)
        ld de,0x5CDD
        jr t_cp
t_14:   ld hl,0x5CDD
        ld de,(V_GHL)
t_cp:   ld b,16
.l:     push de
        call peek
        pop de
        ex de,hl
        push de
        call poke
        pop de
        ex de,hl
        inc hl
        inc de
        djnz .l
        jp g_ok

t_find: call t_name             ; 0A: C = 0 found, 0xFF not
        ld a,0xFF
        jr z,.c
        call g_open
        ld a,(V_GOK)
        dec a                   ; 1 -> 0, 0 -> 0xFF
.c:     ld (V_GBC),a
        jp g_ok

t_desc: ld a,(V_GOK)            ; 08: the found file's descriptor at 0x5CE5
        or a
        jp z,g_fail
        ld hl,0x5CE5
        ld a,'C'
        call poke
        inc hl
        ld de,(G_9 + 3)         ; start
        call t_pw
        ld de,(G_9 + 1)         ; length
        call t_pw
        ld a,e
        or a
        ld a,d
        jr z,.s
        inc a
.s:     call poke               ; sectors
        inc hl
        xor a
        call poke               ; first sector
        inc hl
        ld a,T_TRK
        call poke               ; its track
        jp g_ok
t_pw:   push de                 ; DE -> the game's HL, HL past it (poke does not keep DE)
        ld a,e
        call poke
        inc hl
        pop de
        ld a,d
        push de
        call poke
        inc hl
        pop de
        ret

t_off:                          ; DE = track / sector -> A = the sector's number in the file; carry: not this file
        ld a,(V_GOK)
        sub 1
        ret c
        ld a,(V_DE + 1)
        sub T_TRK
        ret c
        add a,a
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,(V_DE)
        add a,b
        ret

t_rd:   call t_off              ; 05: B sectors from D / E -> HL (the part of them the file has)
        jp c,g_fail
        ld d,a
        ld e,0
        ld hl,(G_9 + 1)
        or a
        sbc hl,de
        jp c,g_ok               ; past the end: nothing
        jp z,g_ok
        ld a,(V_GBC + 1)
        ld b,a
        ld c,0
        push hl
        sbc hl,bc
        pop hl
        jr c,.n
        ld h,b
        ld l,c
.n:     ex de,hl
        ld bc,9
        add hl,bc
        ld (G_POS),hl
        ld hl,(V_DE)
        push hl
        ld hl,(V_GBC)
        push hl
        ld (V_GBC),de
        ld hl,(V_GHL)
        ld (V_DE),hl
        call g_hldbk
        pop hl
        ld (V_GBC),hl
        pop hl
        ld (V_DE),hl
        ret

t_wr:   call t_off              ; 06: only a write of the whole file from its first sector: saved again
        jp c,g_fail
        or a
        jp nz,g_fail
        ld hl,(G_9 + 1)
        dec hl
        ld a,(V_GBC + 1)
        cp h
        jp c,g_fail
        jp z,g_fail
        ld hl,(V_DE)
        push hl
        ld hl,(G_9 + 1)
        ld (V_DE),hl
        call t_save
        pop hl
        ld (V_DE),hl
        ret

t_save: call t_name             ; 0B: HL = start, DE = length, in whole sectors as TR-DOS writes them
        jp z,g_fail
        ld hl,(V_DE)
        ld a,l
        or a
        jr z,.r
        inc h
        jr z,.r                 ; over 0xFF00: as asked
        ld l,0
        ld (V_DE),hl
.r:
t_sv:   ld hl,G_UF + 1
        ld de,G_HB + 1
        ld bc,10
        ldir
        ld a,3
        ld (G_HB),a
        ld hl,(V_DE)
        ld (G_HB + 11),hl
        ld hl,(V_GHL)
        ld (G_HB + 13),hl
        ld hl,0x8000
        ld (G_HB + 15),hl
        ld hl,G_HB
        ld de,17
        ld a,1
        ld (V_SRC),a
        xor a
        call g_save
        xor a
        ld (V_SRC),a
        ld a,b
        or a
        jp z,g_fail
        ld hl,(V_GHL)
        ld de,(V_DE)
        ld a,0xFF
        call g_save
        ld a,b
        jp g_res

o_blk:                          ; HL = the patch's block (8 characters, start) -> G_UF + 1, V_GHL = start; as t_name
        ld hl,(V_GHL)
        ld de,G_UF + 1
        ld b,8
.c:     push de
        call peek
        pop de
        ld (de),a
        inc de
        inc hl
        djnz .c
        ld a,' '
        ld (de),a
        inc de
        ld (de),a
        ld de,V_GHL
        call g_peek2
        jp t_nm2

o_save: call o_blk              ; 1E: HL = block, DE = length -> <NAME>.TAP (header and data)
        jp z,g_fail
        jp t_sv

o_load: call o_blk              ; 1F: HL = block, DE = most bytes -> loaded at the block's start
        jp z,g_fail
        call g_open
        ld a,(V_GOK)
        or a
        jp z,g_fail
        ld hl,(V_DE)
        ld a,l
        or a
        jr z,.s
        inc h
.s:     ld a,h
        ld (V_GBC + 1),a        ; sectors
        ld hl,T_TRK * 256
        ld (V_DE),hl
        jp t_rd

t_del:  call t_name             ; 12: <NAME>.TAP deleted (none there: done)
        jp z,g_ok
        jp g_heraz.u

nr_get:                         ; A = NextReg -> A = its value (BC kept)
        push bc
        ld bc,0x243B
        out (c),a
        inc b
        in a,(c)
        pop bc
        ret

swap_in:                        ; the game's 0x5B00-0x5FFF kept, the system's + the cell put there
        ld hl,SWAP
        ld de,GCOPY
        ld bc,SWAPLEN
        ldir
        ld hl,OSCOPY
        ld de,SWAP
        ld bc,OSLEN
        ldir
        ld hl,cell_img
        ld de,CELL
        ld bc,cell_len
        ldir
        ld hl,IMTAB
        ld (hl),0x5F
        ld de,IMTAB + 1
        ld bc,256
        ldir
        ld hl,ISR
        ld (hl),0xFB            ; EI
        inc hl
        ld (hl),0xED            ; RETI
        inc hl
        ld (hl),0x4D
        ld hl,cfg_name
        ld de,FNAME
        ld bc,13
        ldir
        ld a,0x0A
        call nr_get
        ld (C_0A),a
        ld a,0x8C
        call nr_get
        ld (C_8C),a
        ld a,0x50
        call nr_get
        ld (C_M0),a
        ld a,0x51
        call nr_get
        ld (C_M1),a
        ld a,0x69               ; the game's 7FFD, to put back: the screen (NextReg 0x69 bit 6 = 7FFD bit 3),
        call nr_get
        and 0x40
        rrca
        rrca
        rrca
        ld b,a
        ld a,(V_HL)             ; the bank (slot 7 holds page 2 x bank + 1),
        rra
        and 7
        or b
        ld hl,cfg_7f            ; ROM 1 (the module runs only from it) and the lock as the snapshot had it
        or (hl)
        ld (C_7F),a
        ret

swap_out:                       ; the system's area kept as it is now, the game's put back
        ld hl,SWAP
        ld de,OSCOPY
        ld bc,OSLEN
        ldir
        ld hl,GCOPY
        ld de,SWAP
        ld bc,SWAPLEN
        ldir
        ret

; ---------------------------------------------------------------- disk calls
far:                            ; HL = a routine in the print page (0xC000-0xDBFF): called with PP at slot 6, slot 6 put back
        ld a,0x56
        call nr_get
        push af
        nextreg 0x56,PP
        call .hl
        pop af
        nextreg 0x56,a
        ret
.hl:    jp (hl)

c_call:                         ; the cell's call; slot 6 put back after it (the cell's 7FFD write pages a bank there)
        ld a,0x56
        call nr_get
        push af
        call c_esx
        pop af
        nextreg 0x56,a
        ret

esx:                            ; E = function, A, BC, DE, IX -> A, BC, carry = failed
        ld (C_A),a
        ld (C_BC),bc
        ld (C_DE),de
        ld (C_IX),ix
        ld a,e
        ld (C_FN),a
        call c_call
        ld a,(C_CF)
        rra
        ld bc,(C_BC)
        ld a,(C_A)
        ret

f_open:                         ; B = mode -> carry: failed; V_HDL
        ld ix,FNAME
        ld a,'*'                ; the current drive (the program's)
        ld e,0x9A               ; F_OPEN
        call esx
        ret c
        ld (V_HDL),a
        ret

f_close:
        ld a,(V_HDL)
        ld e,0x9B               ; F_CLOSE
        jp esx

f_seek:                         ; to V_SEEK (BCDE) from the start -> carry: failed
        ld a,0x9F               ; F_SEEK
        ld (C_FN),a
        ld a,(V_HDL)
        ld (C_A),a
        ld hl,(V_SEEK)
        ld (C_DE),hl
        ld hl,(V_SEEK + 2)
        ld (C_BC),hl
        ld hl,BOUNCE & 0xFF00   ; L = IXL = 0: from the start (the cell sets HL = IX)
        ld (C_IX),hl
        call c_call
        ld a,(C_CF)
        rra
        ret

f_wr:   ld e,0x9E               ; F_WRITE BC bytes from BOUNCE -> carry: failed or short
        jr f_io
f_rd:   ld e,0x9D               ; F_READ BC bytes into BOUNCE -> BC read, carry: failed or short
f_io:   ld (V_REQ),bc
        ld ix,BOUNCE
        ld a,(V_HDL)
        call esx
        ret c
        ld hl,(V_REQ)
        or a
        sbc hl,bc
        ret z
        scf
        ret

; ---------------------------------------------------------------- the file's blocks
scan:                           ; INDEX = the newest 64 blocks, V_N; V_OFF = the file's length (0: no file)
        xor a
        ld (V_N),a
        ld hl,0
        ld (V_OFF),hl
        ld (V_OFF + 2),hl
        ld b,0x01               ; FA_READ
        call f_open
        ret c
.next:  ld bc,3
        call f_rd
        jr c,.end
        ld hl,(BOUNCE)
        ld a,h
        or l
        jr z,.end               ; a block of length 0: the file ends here
        push hl
        ld a,(V_N)
        cp NINDEX
        jr c,.room
        ld hl,INDEX + 8         ; full: the oldest goes
        ld de,INDEX
        ld bc,(NINDEX - 1) * 8
        ldir
        ld a,NINDEX - 1
.room:  ld l,a
        inc a
        ld (V_N),a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,INDEX
        add hl,de
        ex de,hl                ; DE = the entry
        ld hl,V_OFF
        ld bc,4
        ldir
        pop hl                  ; the block's length
        ex de,hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld a,(BOUNCE + 2)
        ld (hl),a               ; flag
        inc hl
        ld (hl),0
        ld hl,(V_OFF)           ; the next block: + 2 + length
        inc de
        inc de
        add hl,de
        ld (V_OFF),hl
        ld (V_SEEK),hl
        ld hl,(V_OFF + 2)
        ld de,0
        adc hl,de
        ld (V_OFF + 2),hl
        ld (V_SEEK + 2),hl
        call f_seek
        jr nc,.next
.end:   jp f_close

entry:                          ; V_K -> HL = its INDEX entry, Z: its flag is V_FLAG and its length V_DE + 2
        ld a,(V_K)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,INDEX
        add hl,de
        push hl
        ld de,6
        add hl,de
        ld a,(V_FLAG)
        cp (hl)
        jr nz,.no
        dec hl
        ld d,(hl)
        dec hl
        ld e,(hl)               ; DE = the block's length
        ld hl,(V_DE)
        inc hl
        inc hl
        or a
        sbc hl,de
.no:    pop hl
        ret

; ---------------------------------------------------------------- memory, a piece at a time
chunk:                          ; -> BC = the next piece at V_POS: at most BUFLEN, V_LEFT, and inside one area
        ld hl,(V_POS)
        ld de,0x4000
        call .lt
        jr c,.e
        ld de,0x5B00
        call .lt
        jr c,.e
        ld de,0x6000
        call .lt
        jr c,.e
        ld de,0xE000
        call .lt
        jr c,.e
        ld de,0                 ; 0x10000
.e:     ex de,hl
        or a
        sbc hl,de               ; HL = to the area's end
        ld a,h
        or a
        jr nz,.big
        ld a,l
        cp BUFLEN + 1
        jr c,.s
.big:   ld hl,BUFLEN
.s:     ld de,(V_LEFT)
        push hl
        or a
        sbc hl,de
        pop hl
        jr c,.ok
        ex de,hl
.ok:    ld b,h
        ld c,l
        ret
.lt:    push hl                 ; carry: HL < DE
        or a
        sbc hl,de
        pop hl
        ret

mem_at:                         ; -> HL = where the game's V_POS is now (call mem_end after)
        ld hl,(V_POS)
        ld a,(V_SRC)
        or a
        ret nz                  ; a block in this page (G+DOS's header)
        ld a,h
        cp 0xE0
        jr nc,.top
        cp 0x5B
        ret c
        cp 0x60
        ret nc
        ld de,GCOPY - SWAP      ; the game's 0x5B00-0x5FFF, kept in this page
        add hl,de
        ret
.top:   ld a,(V_HL)             ; the game's slot 7 page, through slot 6
        nextreg 0x56,a
        ld de,0xC000 - 0xE000
        add hl,de
        ret
mem_end:
        ld a,(V_M6)
        nextreg 0x56,a
        ret

mem_get:                        ; BC bytes from V_POS -> BOUNCE, into V_SUM
        push bc
        call mem_at
        pop bc
        push bc
        ld de,BOUNCE
        ldir
        call mem_end
        pop bc
sum:                            ; V_SUM ^= BOUNCE[0..BC-1] (BC kept)
        push bc
        ld hl,BOUNCE
        ld a,(V_SUM)
        ld d,a
.x:     ld a,d
        xor (hl)
        ld d,a
        inc hl
        dec bc
        ld a,b
        or c
        jr nz,.x
        ld a,d
        ld (V_SUM),a
        pop bc
        ret

mem_put:                        ; BOUNCE -> BC bytes at V_POS (LOAD), or compared (VERIFY: V_OK = 0 on a difference)
        ld hl,(V_POS)
        ld a,h
        cp 0x40
        ret c                   ; the ROM
        push bc
        call mem_at
        pop bc
        ld a,(V_C)
        or a
        jr z,.cmp
        ex de,hl
        ld hl,BOUNCE
        ldir
        jp mem_end
.cmp:   ld de,BOUNCE
.c:     ld a,(de)
        cp (hl)
        jr z,.same
        xor a
        ld (V_OK),a
.same:  inc hl
        inc de
        dec bc
        ld a,b
        or c
        jr nz,.c
        jp mem_end

advance:                        ; V_POS += BC, V_LEFT -= BC
        ld hl,(V_POS)
        add hl,bc
        ld (V_POS),hl
        ld hl,(V_LEFT)
        or a
        sbc hl,bc
        ld (V_LEFT),hl
        ret

; ---------------------------------------------------------------- SAVE
do_save:                        ; one tape block: V_FLAG, V_IX, V_DE -> appended to the file; A = 1 saved, 0 not
        call scan
        ld b,0x0A               ; FA_WRITE + FA_OPEN_AL: opened, or made
        call put_block
        or a
        ret z                   ; the program's file refused it: not saved
        call named              ; and a copy under the name the program gave (loads use the program's file)
        ld a,1
        ret

named:                          ; a header with a usable name starts NAME.TAP (made new); the next block finishes it
        ld a,(V_FLAG)
        or a
        jr nz,.data
        ld (V_NAMED),a
        ld hl,(V_DE)            ; a header: 17 bytes from the ROM, up to 32 from a program's own (19 in Castle Master)
        ld de,17
        sbc hl,de               ; carry is clear (OR A)
        ret c
        ld de,32 - 17 + 1
        sbc hl,de
        ret nc
        call get_name
        ret z
        ld hl,(V_DE)
        ld de,4                 ; length (2), flag, data, checksum
        add hl,de
        ld (V_NEND),hl
        ld hl,0
        ld (V_OFF),hl
        ld (V_OFF + 2),hl
        ld b,0x0E               ; FA_WRITE + FA_CREATE_AL: made new, an older one replaced
        call put_named
        ld (V_NAMED),a          ; 1 when the header went in
        ret
.data:  ld a,(V_NAMED)
        or a
        ret z
        xor a
        ld (V_NAMED),a          ; one data block only: header + data, a whole SAVE
        ld hl,(V_NEND)          ; after the header
        ld (V_OFF),hl
        ld hl,0
        ld (V_OFF + 2),hl
        ld b,0x0A
put_named:                      ; B = mode, V_OFF: the block into V_NAME's file -> A = 1 / 0
        push bc
        ld hl,V_NAME
        ld de,FNAME
        ld bc,13
        ldir
        pop bc
        call put_block
        push af
        ld hl,cfg_name          ; the program's file again
        ld de,FNAME
        ld bc,13
        ldir
        pop af
        ret

get_name:                       ; the header at V_IX -> V_NAME = NAME.TAP; Z: no usable name
        ld hl,(V_IX)
        inc hl
        ld (V_POS),hl
        ld de,V_RAW
        ld b,10
.g:     push bc
        push de
        call mem_at
        ld a,(hl)
        push af
        call mem_end
        pop af
        pop de
        cp 0x20
        jr c,.no                ; not a name: a block of data with flag 0
        cp 0x7F
        jr nc,.no
        ld (de),a
        inc de
        ld hl,(V_POS)
        inc hl
        ld (V_POS),hl
        pop bc
        djnz .g
        jr .trim
.no:    pop bc
        xor a
        ret
.trim:  ld hl,V_RAW + 9         ; trailing spaces off
        ld b,10
.t:     ld a,(hl)
        cp ' '
        jr nz,.len
        dec hl
        djnz .t
        xor a                   ; all spaces
        ret
.len:   ld a,b
        cp 9
        jr c,.k
        ld b,8                  ; 8.3: the first 8
.k:     ld hl,V_RAW
        ld de,V_NAME
.c:     ld a,(hl)
        cp 'a'
        jr c,.u
        cp 'z' + 1
        jr nc,.bad
        sub 0x20                ; upper case
.u:     cp '0'
        jr c,.bad
        cp '9' + 1
        jr c,.put
        cp 'A'
        jr c,.bad
        cp 'Z' + 1
        jr c,.put
.bad:   ld a,'_'                ; spaces, symbols, tokens
.put:   ld (de),a
        inc hl
        inc de
        djnz .c
        ex de,hl
        ld (hl),'.'
        inc hl
        ld (hl),'T'
        inc hl
        ld (hl),'A'
        inc hl
        ld (hl),'P'
        inc hl
        ld (hl),0
        ld hl,V_NAME            ; never the program's own file
        ld de,cfg_name
.s:     ld a,(de)
        cp (hl)
        jr nz,.diff
        inc hl
        inc de
        or a
        jr nz,.s
        ret                     ; the same: Z
.diff:  or 1
        ret

put_block:                      ; B = mode, FNAME, V_OFF: the block V_FLAG, V_IX, V_DE written there -> A = 1 / 0
        call f_open
        ld a,0
        ret c
        ld hl,(V_OFF)
        ld (V_SEEK),hl
        ld hl,(V_OFF + 2)
        ld (V_SEEK + 2),hl
        call f_seek
        jr c,.err
        ld hl,(V_DE)
        inc hl
        inc hl
        ld (BOUNCE),hl          ; the block's length
        ld a,(V_FLAG)
        ld (BOUNCE + 2),a
        ld (V_SUM),a
        ld bc,3
        call f_wr
        jr c,.err
        ld hl,(V_IX)
        ld (V_POS),hl
        ld hl,(V_DE)
        ld (V_LEFT),hl
.loop:  ld hl,(V_LEFT)
        ld a,h
        or l
        jr z,.sum
        call chunk
        push bc
        call mem_get
        pop bc
        push bc
        call f_wr
        pop bc
        jr c,.err
        call advance
        jr .loop
.sum:   ld a,(V_SUM)
        ld (BOUNCE),a
        ld bc,1
        call f_wr
        ld a,1
        jr nc,.end
.err:   xor a
.end:   push af
        xor a
        ld (V_LAST),a           ; the next header search starts from the newest
        call f_close
        pop af
        ret

; ---------------------------------------------------------------- LOAD / VERIFY
do_load:                        ; -> A = 0 failed, 1 loaded (or verified), 2 not on the card
        call lfile
.own:   call scan
        ld a,(V_N)
        or a
        jr z,.miss
        ld a,(V_FLAG)
        or a
        jr nz,.data
        ld a,(V_LAST)           ; a header: the newest, or the next older than the one shown
        cp 1
        ld a,(V_N)
        jr nz,.h
        ld a,(V_HEAD)
.h:     or a
        jr z,.miss
        dec a
        ld (V_K),a
        call entry
        jr z,.hdr
        ld a,(V_K)
        jr .h
.hdr:   ld a,(V_K)
        ld (V_HEAD),a
        ld a,1
        ld (V_LAST),a
        call present
        or a
        ret z
        push af
        call ncase
        pop af
        ret
.data:  ld a,(V_LAST)
        cp 1
        jr nz,.any
        ld a,2
        ld (V_LAST),a
        ld a,(V_HEAD)           ; the block after the header shown
        inc a
        ld b,a
        ld a,(V_N)
        cp b
        jr z,.fail
        jr c,.fail
        ld a,b
        ld (V_K),a
        call entry
        jp z,present
.fail:  xor a
        ret
.any:   ld a,2                  ; no header: the newest block of this flag and length
        ld (V_LAST),a
        ld a,(V_N)
.d:     or a
        jr z,.miss
        dec a
        ld (V_K),a
        call entry
        jp z,present
        ld a,(V_K)
        jr .d
.miss:  xor a
        ld (V_LAST),a
        ld a,(V_LFILE)
        or a
        jr z,.tape
        xor a                   ; NAME.TAP has none (or no more): the program's file, from its newest
        ld (V_LFILE),a
        ld hl,cfg_name
        ld de,FNAME
        ld bc,13
        ldir
        jp .own
.tape:  ld a,2
        ret

lfile:                          ; which file this load reads: FNAME = NAME.TAP when the ROM's LOAD "name" (its header
        ld a,(V_LAST)           ; search, CALL LD-BYTES at 0x076E) asks for a name with a NAME.TAP; the search and
        cp 1                    ; the data block after a header stay in the file they started in
        jr z,.keep
        xor a
        ld (V_LFILE),a
        ld a,(V_FLAG)
        or a
        ret nz                  ; a data block on its own: the program's file
        ld hl,(V_SP)            ; the game's stack: ld_stub's AF, SA/LD-RET, then the caller
        ld de,4
        add hl,de
        call peek
        cp 0x71
        ret nz
        inc hl
        call peek
        cp 0x07
        ret nz
        ld hl,(V_IX)            ; the wanted header is 17 bytes below the one being loaded
        ld de,-16
        add hl,de
        call peek
        inc a
        jr nz,.name
        call pick               ; LOAD "" (a name of 0xFF): the files on one line
        jr .got
.name:  ld hl,(V_IX)
        push hl
        ld de,-17
        add hl,de
        ld (V_IX),hl
        call get_name           ; Z: no usable name, or the program's own
        pop hl
        ld (V_IX),hl
.got:   ret z
        ld a,1
        ld (V_LFILE),a
.keep:  ld a,(V_LFILE)
        or a
        ret z
        ld hl,V_NAME
        ld de,FNAME
        ld bc,13
        ldir
        ret

ncase:                          ; the ROM's LOAD "name" (CALL LD-BYTES at 0x076E) got a header whose name is the one
        ld a,(V_C)              ; wanted but for upper / lower case: the wanted name is written over it, so the ROM's
        or a                    ; own name test passes (names are file names on the card, where case does not count)
        ret z                   ; VERIFY: as it is
        ld hl,(V_SP)
        ld de,4
        add hl,de
        call peek
        cp 0x71
        ret nz
        inc hl
        call peek
        cp 0x07
        ret nz
        ld hl,(V_IX)
        ld de,-16
        add hl,de               ; HL = the wanted name; the loaded one is 17 bytes on
        call peek
        inc a
        ret z                   ; LOAD "": any name
        push hl
        ld b,10
.cmp:   call peek
        call fold
        ld c,a
        ld de,17
        add hl,de
        call peek
        call fold
        ld de,17                ; (peek and poke may change DE)
        and a
        sbc hl,de
        cp c
        jr nz,.no
        inc hl
        djnz .cmp
        pop hl
        ld b,10
.cpy:   call peek
        ld de,17
        add hl,de
        call poke
        ld de,17
        and a
        sbc hl,de
        inc hl
        djnz .cpy
        ret
.no:    pop hl
        ret

fold:                           ; A: a-z -> A-Z
        cp 'a'
        ret c
        cp 'z' + 1
        ret nc
        sub 0x20
        ret

poke:                           ; HL = a game address, A = its new byte (HL, BC kept)
        ld (V_POS),hl
        push bc
        push hl
        push af
        call mem_at
        pop af
        ld (hl),a
        call mem_end
        pop hl
        pop bc
        ret

peek:                           ; HL = a game address -> A = its byte (HL kept)
        ld (V_POS),hl
        push hl
        call mem_at
        ld a,(hl)
        push af
        call mem_end
        pop af
        pop hl
        ret

; ---------------------------------------------------------------- LOAD "": the files, one at a time on line 23
pick:                           ; the program's file first, then the other .TAP files in the folder; 7 / Q / cursor up
        call plist              ; and 6 / A / cursor down step (round), ENTER loads the one shown, SPACE the program's
        ld a,(V_PN)             ; -> Z: the program's file; NZ: V_NAME = the one picked. No other file: no line
        dec a
        ret z
        ld a,(V_OWN)
        xor 1
        ld (V_P0),a
        ld (V_PK),a
        call lsave
        call keys               ; a key still down (the ENTER that started the LOAD) does nothing until let go
        ld (V_PKEY),a
.show:  call pdraw
.wait:  call frame
        call keys
        ld hl,V_PKEY
        cp (hl)
        jr z,.wait
        ld (hl),a
        dec a
        jr z,.up
        dec a
        jr z,.down
        dec a
        jr z,.go
        dec a
        jr nz,.wait
        ld (V_PK),a             ; SPACE: the program's file (entry 0)
.go:    call lrest
.let:   call frame              ; every key let go first: a SPACE still down would be BREAK in SA/LD-RET, an ENTER
        call keys               ; would reach the program
        or a
        jr nz,.let
        ld a,(V_PK)
        or a
        ret z
        call slot_a
        ld de,V_NAME
        ld bc,13
        ldir
        ld a,1
        or a
        ret
.up:    ld a,(V_P0)
        ld hl,V_PK
        cp (hl)
        jr nz,.u
        ld a,(V_PN)
        ld (hl),a
.u:     dec (hl)
        jr .show
.down:  ld hl,V_PK
        inc (hl)
        ld a,(V_PN)
        cp (hl)
        jr nz,.show
        ld a,(V_P0)
        ld (hl),a
        jr .show

plist:                          ; PLIST = the program's file (slot 0), then up to NPICK - 1 other 8.3 .TAP files; V_PN
        ld a,1
        ld (V_PN),a
        xor a
        ld (V_OWN),a
        ld hl,cfg_name
        ld de,PLIST
        ld bc,13
        ldir
        ld hl,BOUNCE
        ld (hl),'.'
        inc hl
        ld (hl),0
        ld ix,BOUNCE
        ld a,'*'
        ld bc,0                 ; 8.3 names
        ld e,0xA3               ; F_OPENDIR
        call esx
        ret c
        ld (V_DH),a
.next:  ld a,(V_DH)
        ld ix,BOUNCE
        ld e,0xA4               ; F_READDIR: attributes, the name and a 0, time and date, length
        call esx
        jr c,.shut
        or a
        jr z,.shut
        ld a,(BOUNCE)
        and 0x18                ; a folder, or the volume's label
        jr nz,.next
        call slot
        ex de,hl
        ld hl,BOUNCE + 1
        ld b,13
.c:     ld a,(hl)
        cp 'a'
        jr c,.u
        cp 'z' + 1
        jr nc,.u
        sub 0x20
.u:     ld (de),a
        or a
        jr z,.end
        inc hl
        inc de
        djnz .c
        jr .next                ; not 8.3
.end:   ld a,b
        cp 9
        jr nc,.next             ; under 5 characters: no "X.TAP"
        ex de,hl
        ld de,tap_dot + 3
        ld b,4
.x:     dec hl
        ld a,(de)
        cp (hl)
        jr nz,.next
        dec de
        djnz .x
        call slot
        ld de,cfg_name
.s:     ld a,(de)
        cp (hl)
        jr nz,.other
        inc hl
        inc de
        or a
        jr nz,.s
        ld a,1
        ld (V_OWN),a
        jr .next
.other: ld a,(V_PN)
        cp NPICK
        jr nc,.next             ; full: the rest are not shown
        inc a
        ld (V_PN),a
        jr .next
.shut:  ld a,(V_DH)
        ld e,0x9B               ; F_CLOSE
        jp esx
tap_dot: db ".TAP"

slot:   ld a,(V_PN)             ; HL = PLIST entry V_PN (slot_a: entry A)
slot_a: ld hl,PLIST
        ld de,13
        or a
        ret z
.m:     add hl,de
        dec a
        jr nz,.m
        ret

keys:                           ; -> A = 0 none, 1 up (7, Q), 2 down (6, A), 3 ENTER, 4 SPACE
        ld a,0xEF
        in a,(0xFE)
        bit 3,a
        jr z,.up
        bit 4,a
        jr z,.dn
        ld a,0xFB
        in a,(0xFE)
        rra
        jr nc,.up
        ld a,0xFD
        in a,(0xFE)
        rra
        jr nc,.dn
        ld a,0xBF
        in a,(0xFE)
        rra
        ld a,3
        ret nc
        ld a,0x7F
        in a,(0xFE)
        rra
        ld a,4
        ret nc
        xor a
        ret
.up:    ld a,1
        ret
.dn:    ld a,2
        ret

frame:                          ; to the next frame's raster line 192 (NextReg 0x1F: the line, low 8 bits)
        ld bc,0x243B
        ld a,0x1F
        out (c),a
        inc b
.a:     in a,(c)
        cp 192
        jr z,.a
.b:     in a,(c)
        cp 192
        jr nz,.b
        ret

lsave:                         ; line 23 (pixels, attributes) kept
        ld hl,PROW
        ld de,PSAVE
        ld b,8
.l:     push bc
        push hl
        ld bc,32
        ldir
        pop hl
        inc h
        pop bc
        djnz .l
        ld hl,PATTR
        ld de,V_PATR
        ld bc,32
        ldir
        ret

lrest:                          ; line 23 put back
        ld hl,PSAVE
        ld de,PROW
        ld b,8
.l:     push bc
        push de
        ld bc,32
        ldir
        pop de
        inc d
        pop bc
        djnz .l
        ld hl,V_PATR
        ld de,PATTR
        ld bc,32
        ldir
        ret

pdraw:                          ; line 23: " LOAD NAME.TAP" and the keys, in the ROM's characters
        ld hl,V_LINE
        ld de,V_LINE + 1
        ld (hl),' '
        ld bc,31
        ldir
        ld hl,ptxt_l
        ld de,V_LINE + 1
        ld bc,4
        ldir
        ld a,(V_PK)
        call slot_a
        ld de,V_LINE + 6
.n:     ld a,(hl)
        or a
        jr z,.k
        ld (de),a
        inc hl
        inc de
        jr .n
.k:     ld hl,ptxt_k
        ld de,V_LINE + 20
        ld bc,11
        ldir
        ld hl,V_LINE
        ld de,PROW
        ld b,32
.c:     push bc
        push hl
        ld l,(hl)
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld bc,0x3C00            ; the ROM's characters: 0x3D00 for the space
        add hl,bc
        push de
        ld b,8
.p:     ld a,(hl)
        ld (de),a
        inc hl
        inc d
        djnz .p
        pop de
        inc e
        pop hl
        inc hl
        pop bc
        djnz .c
        ld hl,PATTR
        ld de,PATTR + 1
        ld (hl),PCOLOUR
        ld bc,31
        ldir
        ret
ptxt_l: db "LOAD"
ptxt_k: db 0x5E, "7 v6 ENTER"     ; 0x5E: the up arrow

present:                      ; HL = the entry: its data into (or compared with) V_IX..+V_DE -> A = 0 / 1
        ld de,V_SEEK            ; its offset + 3 (length, flag)
        ld bc,4
        ldir
        ld hl,(V_SEEK)
        ld de,3
        add hl,de
        ld (V_SEEK),hl
        ld hl,(V_SEEK + 2)
        ld de,0
        adc hl,de
        ld (V_SEEK + 2),hl
        ld b,0x01
        call f_open
        jr c,.no
        call f_seek
        jr c,.err
        ld a,(V_FLAG)
        ld (V_SUM),a
        ld a,1
        ld (V_OK),a
        ld hl,(V_IX)
        ld (V_POS),hl
        ld hl,(V_DE)
        ld (V_LEFT),hl
.loop:  ld hl,(V_LEFT)
        ld a,h
        or l
        jr z,.sum
        call chunk
        push bc
        call f_rd
        pop bc
        jr c,.err
        call sum
        push bc
        call mem_put            ; (its LDIR leaves BC = 0)
        pop bc
        call advance
        jr .loop
.sum:   ld bc,1
        call f_rd
        jr c,.err
        ld a,(V_SUM)
        ld hl,BOUNCE
        cp (hl)
        jr nz,.err
        call f_close
        ld a,(V_OK)
        ret
.err:   call f_close
.no:    xor a
        ret

; ---------------------------------------------------------------- the cell (0x5D00, copied there for each call)
cell_img:
        DISP CELL
c_esx:                          ; C_FN with C_A, C_BC, C_DE, C_IX (HL = IX) -> C_A, C_BC, C_CF; alternate set kept
        ld (C_SP),sp
        ld sp,CSTACK
        exx
        push bc
        push de
        push hl
        exx
        ex af,af'
        push af
        ex af,af'
        nextreg 0x8C,0          ; the system's ROM 3, not the build's copy
        nextreg 0x50,0xFF
        nextreg 0x51,0xFF
        ld bc,0x243B
        ld a,0x08
        out (c),a
        inc b
        in a,(c)
        or 0x80                 ; 7FFD paging unlocked
        out (c),a
        ld bc,0x1FFD
        ld a,0x04
        out (c),a
        ld bc,0x7FFD
        ld a,(C_7F)
        and 0x08                ; the screen shown stays
        or 0x10                 ; 48K BASIC ROM, bank 0 at the top (slots 6 / 7 = pages 0 / 1: the module is out)
        out (c),a
        ld (0x5B5C),a           ; BANKM
        ld a,0x04
        ld (0x5B67),a           ; BANK678
        ld a,(C_0A)
        or 0x10
        nextreg 0x0A,a          ; DivMMC automap on
        ld a,high IMTAB
        ld i,a
        ld iy,0x5C3A
        ld a,(C_FN)
        ld (.fn),a
        ld bc,(C_BC)
        ld de,(C_DE)
        ld ix,(C_IX)
        ld hl,(C_IX)
        ld a,(C_A)
        rst 8
.fn:    db 0
        di
        ld (C_A),a
        ld (C_BC),bc
        sbc a,a
        ld (C_CF),a
        ld a,(C_0A)
        nextreg 0x0A,a          ; automap as the game had it
        ld bc,0x7FFD
        ld a,(C_7F)             ; the game's bank, screen, ROM 3 and lock (48K: 0x30, locked again)
        out (c),a
        nextreg 0x57,MP
        ld a,(C_8C)
        nextreg 0x8C,a
        ld a,(C_M0)
        nextreg 0x50,a
        ld a,(C_M1)
        nextreg 0x51,a
        ex af,af'
        pop af
        ex af,af'
        exx
        pop hl
        pop de
        pop bc
        exx
        ld sp,(C_SP)
        ret
cell_end:
        ENT
cell_len EQU cell_end - CELL
        ASSERT CELL + cell_len <= IMTAB
mod_end:
        ASSERT mod_end <= V_SP
        SAVEBIN "sdsave_module.bin", mod_start, mod_end - mod_start

; The way back from a tape call when the key that answered the game's prompt is still down (2027-01-02): a card is quicker than a
; finger, and the ROM's SA/LD-RET (0x053F) takes a SPACE still down for BREAK, an error report or a reset after a good save. Behind
; the module, for the builds whose ROM tape calls come here (nexclash/sdsave.py module_page(space=True): its two jumps back to the
; ROM lead here; a page without those calls, asm/diskcard.asm, has other code at this place).
; - SPACE is waited for, SP_MAX frames (2 s) at most, so the game's next question does not get the same press. Interrupts stay
;   off, as during a tape; the border is the module's.
; - Then a return address 0x053F becomes 0x0051 (EI, RET in the ROM's interrupt routine; checked by the build) and the border is
;   set from BORDCR here: SA/LD-RET's work without its look at SPACE. The carry is the card's answer. Not on the way to the tape.
; - BC comes back as the ROM's tape routines leave it.
SP_MAX  EQU 100
SP_EIRET EQU 0x0051
sp_start:
sp_sa:  ld sp,MSTACK            ; in place of sa_back: HL = the result and the game's slot 7 page, the game's SP in V_SP
        push de
        push hl
        call sp_up
        ld hl,(V_SP)
        call sp_ret
        ld bc,0x000E
        pop hl
        pop de
        ld sp,(V_SP)
        jp sa_back
sp_ld:  ld sp,MSTACK            ; in place of ld_back
        push de
        push hl
        call sp_up
        bit 1,h                 ; not on the card: the ROM's tape loader, and its own way back
        jr nz,.tape
        ld hl,(V_SP)
        inc hl                  ; over ld_stub's AF
        inc hl
        call sp_ret
.tape:  ld bc,0xB001
        pop hl
        pop de
        ld sp,(V_SP)
        jp ld_back

sp_up:                          ; until SPACE is up, SP_MAX frames at most (NextReg 0x1F: the raster line)
        ld bc,0x243B
        ld a,0x1F
        out (c),a
        inc b
        ld e,SP_MAX
.dn:    ld a,0x7F
        in a,(0xFE)
        rra
        ret c
        in a,(c)
        cp 192
        jr nz,.dn
.ln:    in a,(c)
        cp 192
        jr z,.ln
        dec e
        jr nz,.dn
        ret

sp_ret:                         ; HL = where the game's return address lies
        push hl
        call sp_at
        ld a,(hl)
        pop hl
        cp 0x3F
        jr nz,sp_off
        inc hl
        push hl
        call sp_at
        ld a,(hl)
        cp 0x05
        ld (hl),high SP_EIRET
        jr z,.ours
        ld (hl),a
.ours:  pop hl
        jr nz,sp_off
        dec hl
        call sp_at
        ld (hl),low SP_EIRET
        ld a,(0x5C48)           ; BORDCR: the game's own again
        and 0x38
        rrca
        rrca
        rrca
        out (0xFE),a
sp_off: ld a,(V_M6)
        nextreg 0x56,a
        ret
sp_at:                          ; HL = an address of the game's -> where it can be read now: its slot 7 page shown at slot 6
        call sp_off
        ld a,h
        cp 0xE0
        ret c
        ld a,(V_HL)
        nextreg 0x56,a
        res 5,h
        ret
sp_end:
        ASSERT sp_end <= V_SP
        SAVEBIN "sdsave_space.bin", sp_start, sp_end - sp_start

; ------------------------------------------------------------------------------------------- the print page (PP, slot 6)
; Every printing routine (LPRINT / LLIST text, COPY in every format, PRINTER.CFG, the network printer). Reached only
; through far from the entries sd_pr / sd_cp in page MP (PP mapped at 0xC000 for the call); they call the module's
; own routines and use its variables at 0xE000-0xFFFF, which stay mapped. A card call puts slot 6 back after it
; (c_call). Nothing here reads or writes the program's memory above 0xBFFF (peek / poke / mem_at map the program's
; slot 7 page at slot 6, which is this page while it runs); the screen is read at 0x4000 as it is.
        ORG 0xC000
prn_start:
; ---------------------------------------------------------------- PRINT: text to NAME.TXT, COPY to NAME.PBM
p_char:                         ; from sd_pr: V_HL + 1 = the character
        ld a,(V_HL + 1)
        cp 13
        push af
        call pr_char
        pop af
        jp z,pr_flush           ; each line is on the card when it ends
        ret

p_copy:                         ; from sd_cp (ctx_in done): NAME.PBM, a new NAMEnnn.BMP, the network printer
        call pbm_copy
        call bmp_copy           ; the whole screen in colour to a new NAMEnnn.BMP
        jp net_copy             ; and to the network printer (PRINTER.CFG), if there is one and COPY is not off


pr_flush:                       ; TBUF onto the end of NAME.TXT (dropped if the card refuses it)
        ld a,(V_TLEN)
        or a
        ret z
        call ctx_in
        call net_pr             ; the line to the network printer too (PRINTER.CFG), if there is one
        ld hl,ext_txt
        call set_ext
        ld b,0x0A
        call f_open
        jr c,.done
        call f_end
        jr c,.shut
        ld hl,TBUF
.wr:    ld a,(V_TLEN)
        or a
        jr z,.shut
        ld c,a
        cp BUFLEN + 1
        jr c,.n
        ld c,BUFLEN
.n:     sub c
        ld (V_TLEN),a
        ld b,0
        push bc
        ld de,BOUNCE
        ldir
        pop bc
        push hl
        call f_wr
        pop hl
        jr nc,.wr
.shut:  call f_close
.done:  xor a
        ld (V_TLEN),a
        jp ctx_out

set_ext:                        ; HL = 3 letters: FNAME = the program's name with that extension
        ex de,hl
        ld hl,FNAME
.f:     ld a,(hl)
        inc hl
        or a
        jr z,.add               ; no dot: add one
        cp '.'
        jr nz,.f
        jr .x
.add:   dec hl
        ld (hl),'.'
        inc hl
.x:     ex de,hl
        ld bc,3
        ldir
        xor a
        ld (de),a
        ret
ext_txt: db "TXT"
ext_pbm: db "PBM"

f_end:                          ; the open file's length -> V_SEEK, then a seek there -> carry: failed
        ld ix,BOUNCE
        ld a,(V_HDL)
        ld e,0xA1               ; F_FSTAT: 11 bytes, the length at +7
        call esx
        ret c
        ld hl,(BOUNCE + 7)
        ld (V_SEEK),hl
        ld hl,(BOUNCE + 9)
        ld (V_SEEK + 2),hl
        jp f_seek

; one character as text: printable ones, 0x60 as a pound sign, 0x7F as (c), the block graphics, keywords spelt
; out with the ROM's spaces (PO-TOKENS), ENTER as CR LF, comma / AT / TAB as spaces; colour codes dropped
pr_char:                        ; A = the character
        ld c,a
        ld a,(V_PST)
        or a
        jr nz,.param
        ld a,c
        cp 13
        jr z,.cr
        cp 6
        jr z,.comma
        cp 16
        ret c
        cp 22
        jr c,.one               ; INK ... OVER: one byte follows
        jr z,.at
        cp 23
        jr z,.tab
        cp 32
        ret c
        cp 0x60
        jr z,.pound
        cp 0x7F
        jr z,.copy
        jp c,put_ch
        cp 0x90
        jr c,.block
        cp 0xA5
        jr c,.udg
        jp pr_token
.one:   ld a,1
        jr .st
.at:    ld a,2
        jr .st
.tab:   ld a,4
.st:    ld (V_PST),a
        ret
.param: dec a
        jr z,.st                ; 1: the byte skipped (A = 0)
        dec a
        jr nz,.p3
        ld a,3                  ; 2: AT's line, its column next
        jr .st
.p3:    dec a
        ld a,0
        jr z,.col               ; 3: AT's column
        inc a                   ; 4: TAB's column, one more byte to skip
.col:   ld (V_PST),a
        ld a,c
        jr pad_to
.cr:    call put_raw
        ld a,10
        call put_raw
        xor a
        ld (V_PCOL),a
        ret
.comma: ld a,(V_PCOL)
        add a,16
        and 0xF0
        jr pad_to
.pound: ld de,0xA3C2
        jr .two
.copy:  ld de,0xA9C2
.two:   ld a,e
        call put_raw
        ld a,d
        jr put_ch
.udg:   ld a,'?'
        jr put_ch
.block: sub 0x80                ; U+2580 ... : E2 96 xx (0x80, no quadrant: a space)
        ld a,' '
        jr z,put_ch
        ld a,c
        sub 0x80
        ld e,a
        ld d,0
        ld hl,blocks
        add hl,de
        ld a,0xE2
        call put_raw
        ld a,0x96
        call put_raw
        ld a,(hl)
        jr put_ch

pad_to:                         ; A = a column: spaces to it, on a new line when it is to the left
        ld hl,V_PCOL
        cp (hl)
        jr nc,.sp
        push af
        ld a,13
        call put_raw
        ld a,10
        call put_raw
        xor a
        ld (V_PCOL),a
        pop af
.sp:    ld hl,V_PCOL
        cp (hl)
        ret z
        push af
        ld a,' '
        call put_ch
        pop af
        jr .sp

put_ch: call put_raw            ; one character that takes a column
        ld hl,V_PCOL
        inc (hl)
        ret
put_raw:                        ; A into TBUF (the line so far goes to the card when TBUF is full); BC, DE, HL kept
        ld (V_PREV),a
        push hl
        push de
        push bc
        ld hl,V_TLEN
        ld e,(hl)
        inc (hl)
        ld d,high TBUF
        ld (de),a
        ld a,(hl)
        inc a
        call z,pr_flush         ; 255 bytes waiting
        pop bc
        pop de
        pop hl
        ret

pr_token:                       ; A = 0xA5 ... 0xFF: the keyword from the ROM's table, spaced as PO-TOKENS does
        sub 0xA5
        ld b,a                  ; B = its number
        ld hl,0x0095            ; TKN-TABLE: the first entry is "?"
        inc a
        ld c,a
.f:     bit 7,(hl)
        inc hl
        jr z,.f
        dec c
        jr nz,.f
        ld a,b
        cp 32
        jr c,.word              ; functions: no space before
        ld a,(hl)
        cp 'A'
        jr c,.word
        ld a,(V_PCOL)
        or a
        jr z,.word
        ld a,(V_PREV)
        cp ' '
        jr z,.word
        ld a,' '
        push hl
        push bc
        call put_ch
        pop bc
        pop hl
.word:  ld a,(hl)
        and 0x7F
        push hl
        push bc
        call put_ch
        pop bc
        pop hl
        ld a,(hl)
        inc hl
        add a,a
        jr nc,.word
        cp 0x48                 ; the last letter '$'
        jr z,.trail
        cp 0x82                 ; below 'A': no space after
        ret c
.trail: ld a,b
        cp 3                    ; RND, INKEY$, PI: none
        ret c
        ld a,' '
        jr put_ch

blocks:                         ; 0x80-0x8F as the Unicode quadrants (third byte after E2 96)
        db 0x20, 0x9D, 0x98, 0x80, 0x97, 0x90, 0x9A, 0x9C
        db 0x96, 0x9E, 0x8C, 0x9B, 0x84, 0x9F, 0x99, 0x88

pbm_copy:                       ; the screen's top 176 lines onto the end of NAME.PBM ("P4", 256 wide, the height kept)
        ld hl,ext_pbm
        call set_ext
        ld b,0x0A
        call f_open
        ret c
        call f_end
        jp c,.shut
        ld hl,(V_SEEK)          ; the lines so far: (length - 13) / 32 (a new file: 0, and the header first)
        ld a,(V_SEEK + 2)
        ld e,a
        ld a,h
        or l
        or e
        jr nz,.old
        call pbm_head
        jr c,.shut
        ld hl,13
        ld e,0
.old:   ld bc,-13
        add hl,bc
        ld a,e
        adc a,0xFF
        ld b,5
.div:   srl a
        rr h
        rr l
        djnz .div
        ld bc,176
        add hl,bc
        ld (V_LINES),hl
        xor a                   ; the 176 lines, 4 to a write
        ld (V_Y),a
.line:  ld a,(V_Y)
        call scr_at
        ld a,c
        and 3                   ; its place in BOUNCE: 32 x (y and 3)
        rrca
        rrca
        rrca
        ld e,a
        ld d,0
        ex de,hl
        ld bc,BOUNCE
        add hl,bc
        ex de,hl
        ld bc,32
        ldir
        ld a,(V_Y)
        inc a
        ld (V_Y),a
        and 3
        jr nz,.more
        ld bc,BUFLEN
        call f_wr
        jr c,.shut
.more:  ld a,(V_Y)
        cp 176
        jr nz,.line
        ld hl,0                 ; the height
        ld (V_SEEK),hl
        ld (V_SEEK + 2),hl
        call f_seek
        call nc,pbm_head
.shut:  jp f_close

scr_at:                         ; A = a screen line -> HL = its address (010 y7 y6 y2 y1 y0 / y5 y4 y3 x4 ... x0), C = A
        ld c,a
        and 7
        or 0x40
        ld h,a
        ld a,c
        rra
        rra
        rra
        and 0x18
        or h
        ld h,a
        ld a,c
        rla
        rla
        and 0xE0
        ld l,a
        ret

pbm_head:                       ; at the file's start: "P4", LF, "256 ", V_LINES as 5 digits, LF
        ld hl,pbm_txt
        ld de,BOUNCE
        ld bc,7
        ldir
        ld hl,(V_LINES)
        ld bc,-10000
        call .dig
        ld bc,-1000
        call .dig
        ld bc,-100
        call .dig
        ld bc,-10
        call .dig
        ld a,l
        add a,'0'
        ld (de),a
        inc de
        ld a,10
        ld (de),a
        ld bc,13
        jp f_wr
.dig:   ld a,'0' - 1
.d:     inc a
        add hl,bc
        jr c,.d
        sbc hl,bc
        ld (de),a
        inc de
        ret
pbm_txt: db "P4", 10, "256 "
; ---------------------------------------------------------------- PRINT: the network printer (Wi-Fi)
; PRINTER.CFG (the program's folder, else the card's root), its first line that is not blank or a comment (#, ;
; or /), within the first 127 bytes: "HOST [PORT] [PC8|UTF8|ASCII] [COPY=PCL|PS|PCLMONO|PSMONO|OFF]" (or HOST:PORT; 9100 if no port;
; xxx in HOST, as in the template the build writes, means no printer): each text line that goes to NAME.TXT goes as
; well to that raw TCP printer, and each COPY as a picture (net_copy, below), through the Next's ESP (AT
; firmware, UART at 115200, joined to the network by NextZXOS). The connection stays open from line to line (the
; printer ends the job when it has been idle); one the printer closed is made again once. No file, no chip, or no
; connection: nothing more is tried in this run, and NAME.TXT is still written. Timing by the raster (NextReg 0x1F
; at line 192), as interrupts are off here.
T_AT    EQU 50                  ; frames to wait: an AT command,
T_CONN  EQU 300                 ; a connection,
T_PROMPT EQU 100                ; CIPSEND's >,
T_SENT  EQU 250                 ; SEND OK
net_pr:                         ; TBUF (V_TLEN bytes) to the network printer, if there is one (ctx_in done)
        di
        ld a,(V_NET)
        or a
        call z,n_cfg
        di                      ; (as the card left it)
        ld a,(V_NET)
        cp 2
        ret c                   ; 1: no printer, or given up
        jr nz,.up
        call n_hello
        jr c,n_off
        ld a,3
        ld (V_NET),a
.up:    ld a,(V_NET)
        cp 4
        call nz,n_conn
        jr c,n_off
        call n_send
        ret nc
        call n_conn             ; the printer hung up (it ended its job): once more
        jr c,n_off
        call n_send
        ret nc
n_off:  ld a,1
        ld (V_NET),a
        ret

n_cfg:                          ; PRINTER.CFG -> V_HOST, V_PORT, V_NET = 2 (1: none)
        ld a,1
        ld (V_NET),a
        ld hl,s_pcfg + 1        ; PRINTER.CFG in the program's folder
        call n_open
        jr nc,.got
        ld hl,s_pcfg            ; /PRINTER.CFG
        call n_open
        jr c,fn_reset
.got:   ld hl,BOUNCE
        ld (hl),0
        ld de,BOUNCE + 1
        ld bc,BUFLEN - 1
        ldir
        ld bc,BUFLEN - 1        ; the last byte stays 0
        call f_rd
        call f_close
        call n_parse
fn_reset:                       ; FNAME the program's again
        ld hl,cfg_name
        ld de,FNAME
        ld bc,13
        ldir
        ret
n_open: ld de,FNAME
        ld bc,13
        ldir
        ld b,0x01
        jp f_open
n_parse:                        ; blank lines and lines starting #, ; or / are skipped; xxx in the name: no printer
        ld hl,BOUNCE
.sp:    ld a,(hl)
        or a
        ret z                   ; nothing but comments: no printer
        cp ' ' + 1
        jr nc,.cm
        inc hl
        jr .sp
.cm:    cp '#'
        jr z,.skip
        cp ';'
        jr z,.skip
        cp '/'
        jr nz,.h
.skip:  ld a,(hl)               ; to the next line
        or a
        ret z
        inc hl
        cp 10
        jr nz,.skip
        jr .sp
.h:     ld de,V_HOST
        ld b,47
.hc:    ld a,(hl)
        cp ' ' + 1              ; a space, CR, LF, tab or the end ends the name, as does a colon
        jr c,.he
        cp ':'
        jr z,.he
        ld (de),a
        inc de
        inc hl
        djnz .hc
        ret                     ; too long: no printer
.he:    xor a
        ld (de),a
        ld a,e
        cp low V_HOST
        ret z                   ; no name: no printer
        push hl
        ld hl,V_HOST            ; xxx anywhere (the template's address, not filled in): no printer
.xx:    ld b,3
.x1:    ld a,(hl)
        or a
        jr z,.xn
        inc hl
        or 0x20
        cp 'x'
        jr nz,.xx
        djnz .x1
        pop hl
        ret
.xn:    pop hl
        ld de,V_PORT
        ld b,5
.ps:    ld a,(hl)
        cp ' '
        jr z,.pn
        cp ':'
        jr nz,.pd
.pn:    inc hl
        jr .ps
.pd:    ld a,(hl)
        sub '0'
        cp 10
        jr nc,.pe
        ld a,(hl)
        ld (de),a
        inc de
        inc hl
        djnz .pd
.pe:    xor a
        ld (de),a
        push hl
        ld a,e
        cp low V_PORT
        jr nz,.ok
        ld hl,s_9100
        ld bc,5
        ldir
.ok:    pop hl
        xor a                   ; then words: the characters the printer takes (the first word that is not COPY=;
        ld (V_PCS),a            ; UTF8, ASCII or PC8, the default, by its first letter in either case) and COPY=PCL
        ld (V_PCOPY),a          ; (the default), PS, PCLMONO, PSMONO, ESCP or OFF (anything else after COPY= is off)
        ld c,a                  ; C = 1: the characters word seen
.w:     ld a,(hl)
        cp ' '
        jr z,.wn
        cp 9
        jr nz,.wd
.wn:    inc hl
        jr .w
.wd:    cp ' ' + 1              ; CR, LF or the end: the line is done
        jr c,.done
        call n_copyw
        jr z,.copy
        ld a,c
        or a
        jr nz,.skipw            ; a word after the characters: ignored
        inc c
        ld a,(hl)
        or 0x20
        ld b,1
        cp 'u'
        jr z,.cset
        inc b
        cp 'a'
        jr z,.cset
        ld b,0
.cset:  ld a,b
        ld (V_PCS),a
.skipw: ld a,(hl)               ; to the word's end
        cp ' ' + 1
        jr c,.w
        inc hl
        jr .skipw
.copy:  ld de,t_copy            ; HL after COPY=: a word of t_copy (either case) gives its type; any other word off
.ce:    ld a,(de)
        or a
        ld b,5
        jr z,.cpset             ; the table's end: off
        push hl
.cc:    ld a,(de)
        inc de
        or a
        jr z,.cend
        ld b,a
        ld a,(hl)
        inc hl
        or 0x20
        cp b
        jr z,.cc
.cn:    ld a,(de)               ; not this one: to the next entry
        inc de
        or a
        jr nz,.cn
.cv:    inc de                  ; past the type
        pop hl
        jr .ce
.cend:  ld a,(hl)               ; the entry is done: so must the word be
        cp ' ' + 1
        jr nc,.cv
        ld a,(de)
        ld b,a
        pop hl
.cpset: ld a,b
        ld (V_PCOPY),a
        jr .skipw
.done:  ld a,2
        ld (V_NET),a
        ret
n_copyw:                        ; HL = a word -> Z and HL past it if it starts COPY= (either case); NZ and HL kept if not
        push bc
        push hl
        ld de,s_copyw
        ld b,5
.c:     ld a,(hl)
        or 0x20
        ex de,hl
        cp (hl)
        ex de,hl
        jr nz,.no
        inc hl
        inc de
        djnz .c
        pop bc
        pop bc
        ret
.no:    pop hl
        pop bc
        ret

n_hello:                        ; the chip: AT (twice if need be), echo off, no connection left open, one at a time
        call u_init             ; -> carry: no chip
        ld hl,s_at
        call n_cmd
        jr nc,.ok
        ld hl,s_at
        call n_cmd
        ret c
.ok:    ld hl,s_ate0
        call n_cmd
        ld hl,s_close
        call n_cmd
        ld hl,s_mux
        call n_cmd
        or a
        ret

n_conn:                         ; AT+CIPSTART="TCP","HOST",PORT -> carry: no connection; V_NET = 4
        call u_drain
        ld hl,s_start
        call u_text
        ld hl,V_HOST
        call u_text
        ld hl,s_start2
        call u_text
        ld hl,V_PORT
        call u_text
        ld hl,s_crlf
        call u_text
        ld hl,w_conn
        ld bc,T_CONN
        call n_wait
        cp 1
        jr z,.ok
        cp 4                    ; ALREADY CONNECTED: as good
        scf
        ret nz
.ok:    ld a,4
        ld (V_NET),a
        or a
        ret

n_send:                         ; AT+CIPSEND=n, then TBUF as V_PCS says (n bytes) -> carry: not sent
        call u_drain                ; (NAME.TXT keeps UTF-8; most printers given raw text read PC-8, code page 437)
        ld hl,TBUF                  ; n: the PC-8 bytes TBUF makes
        ld a,(V_TLEN)
        ld b,a
        ld c,0
.n:     call pc8_next
        inc c
        inc b
        djnz .n
        push bc
        ld hl,s_send
        call u_text
        pop bc
        ld a,c
        call n_dec
        ld hl,s_crlf
        call u_text
        ld hl,w_prompt
        ld bc,T_PROMPT
        call n_want
        ret c
        ld hl,TBUF
        ld a,(V_TLEN)
        ld b,a
.b:     call pc8_next
        call u_out
        inc b
        djnz .b
        ld hl,w_sent
        ld bc,T_SENT
        jp n_want

pc8_next:                       ; HL = TBUF's next byte, B = bytes left (> 0) -> A = one byte for the printer; HL, B
        ld a,(V_PCS)            ; past the bytes used. UTF-8 (V_PCS 1): as it is. PC-8: TBUF holds ASCII and the UTF-8
        dec a                   ; that print_ch writes: C2 A3 (pound), C2 A9 (copyright, none in PC-8: c) and E2 96 xx
        jr nz,.conv             ; (block graphics); a sequence cut by a full TBUF, and its rest in the next, give '?'.
        ld a,(hl)               ; ASCII: as PC-8, then every byte above 0x7F a '#'
        inc hl
        dec b
        ret
.conv:  ld a,(hl)
        inc hl
        dec b
        cp 0x80
        ret c
        cp 0xC2
        jr z,.c2
        cp 0xE2
        jr nz,.q
        ld a,b
        cp 2
        jr c,.q
        ld a,(hl)
        cp 0x96
        jr nz,.q
        inc hl
        ld a,(hl)
        inc hl
        dec b
        dec b
        sub 0x80
        cp 0x20
        jr nc,.q
        push hl
        push de
        ld e,a
        ld d,0
        ld hl,pc8_blocks
        add hl,de
        ld a,(hl)
        pop de
        pop hl
        jr .out
.c2:    ld a,b
        or a
        jr z,.q
        ld a,(hl)
        inc hl
        dec b
        cp 0xA3
        ld a,0x9C               ; pound
        jr z,.out
        ld a,'c'
        ret
.q:     ld a,'?'
        ret
.out:   cp 0x80
        ret c
        push af
        ld a,(V_PCS)
        cp 2
        jr z,.asc
        pop af
        ret
.asc:   pop af
        ld a,'#'
        ret

pc8_blocks:                     ; U+2580-259F -> PC-8: halves and full as they are; one quadrant a light shade, two
        db 0xDF, '?', '?', '?', 0xDC, '?', '?', '?'         ; diagonal ones a medium shade, three a dark shade
        db 0xDB, '?', '?', '?', 0xDD, '?', '?', '?'
        db 0xDE, '?', '?', '?', '?', '?', 0xB0, 0xB0
        db 0xB0, 0xB2, 0xB1, 0xB2, 0xB2, 0xB0, 0xB1, 0xB2

n_cmd:                          ; HL = an AT command with its CR LF -> carry unless OK
        push hl
        call u_drain
        pop hl
        call u_text
        ld hl,w_ok
        ld bc,T_AT
n_want: call n_wait             ; -> carry unless the first text came
        cp 1
        ret z
        scf
        ret

n_wait:                         ; HL = texts to wait for (each ended by 0, a 0 after the last), BC = frames at most
        ld (V_NWL),hl           ; -> A = which came (1 the first), 0: none in time
        ld (V_NF),bc
        xor a
        ld (V_NTN),a
.poll:  call u_get
        jr c,.byte
        ld a,0x1F
        call nr_get
        ld hl,V_NL
        cp (hl)
        ld (hl),a
        jr z,.poll              ; the same line as at the last look
        cp 192
        jr nz,.poll
        ld hl,(V_NF)            ; a frame
        dec hl
        ld (V_NF),hl
        ld a,h
        or l
        jr nz,.poll
        ret
.byte:  call n_tadd
        cp 10                   ; (every text ends in LF, '>' or 'D')
        jr z,.check
        cp '>'
        jr z,.check
        cp 'D'
        jr nz,.poll
.check: ld hl,(V_NWL)
        ld c,1
.tok:   ld a,(hl)
        or a
        jr z,.poll
        push hl
        push bc
        call n_tends
        pop bc
        pop hl
        ld a,c
        ret z
        push bc
        xor a
        ld b,a
        ld c,a
        cpir                    ; on to the next text
        pop bc
        inc c
        jr .tok

n_tadd:                         ; A onto the last 18 bytes received (A kept)
        push af
        ld a,(V_NTN)
        cp 18
        jr c,.room
        ld hl,V_NTAIL + 1
        ld de,V_NTAIL
        ld bc,17
        ldir
        ld a,17
.room:  ld e,a
        inc a
        ld (V_NTN),a
        ld d,0
        ld hl,V_NTAIL
        add hl,de
        pop af
        ld (hl),a
        ret

n_tends:                        ; HL = a text -> Z: the bytes received end with it
        push hl
        ld c,0
.len:   ld a,(hl)
        or a
        jr z,.n
        inc hl
        inc c
        jr .len
.n:     pop de
        ld a,(V_NTN)
        sub c
        jr c,.no
        ld l,a
        ld h,0
        push de
        ld de,V_NTAIL
        add hl,de
        pop de
        ld b,c
.c:     ld a,(de)
        cp (hl)
        ret nz
        inc hl
        inc de
        djnz .c
        ret
.no:    or 1
        ret

n_dec:                          ; A = 1 ... 255: its digits to the ESP
        ld e,0
        ld b,100
        call .d
        ld b,10
        call .d
        add a,'0'
        jr u_out
.d:     ld c,0
.l:     sub b
        jr c,.x
        inc c
        jr .l
.x:     add a,b
        push af
        ld a,c
        or e
        jr z,.z                 ; a leading 0: none
        ld a,c
        add a,'0'
        call u_out
        ld e,1
.z:     pop af
        ret

u_init:                         ; the ESP's UART at 115200 for this video timing (NextReg 0x11), as nxc's NET does
        ld a,0x11
        call nr_get
        and 7
        add a,a
        ld e,a
        ld d,0
        ld hl,u_pre
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld bc,0x153B            ; the ESP's UART, its prescaler's top bits 0
        ld a,0x10
        out (c),a
        ld b,0x14               ; 0x143B
        ld a,e
        and 0x7F
        out (c),a
        ld a,e                  ; bits 13 to 7
        rla
        ld a,d
        rla
        or 0x80
        out (c),a
u_drain:
        call u_get
        jr c,u_drain
        ret
u_pre:  dw 243, 248, 256, 260, 269, 278, 286, 234

u_get:                          ; -> carry and A: a byte, if one waits
        ld bc,0x133B
        in a,(c)
        rra
        ret nc
        ld b,0x14
        in a,(c)
        scf
        ret

u_text: ld a,(hl)               ; HL = a text to the ESP, to its 0
        or a
        ret z
        call u_out
        inc hl
        jr u_text
u_out:  push bc                 ; A to the ESP (BC, A kept)
        push af
        ld bc,0x133B
.w:     in a,(c)
        and 2
        jr nz,.w
        pop af
        out (c),a
        pop bc
        ret

s_pcfg: db "/PRINTER.CFG", 0
s_copyw: db "copy="
t_copy: db "pcl", 0, 0, "ps", 0, 1, "pclmono", 0, 2, "psmono", 0, 3, "escp", 0, 4, 0     ; COPY=: V_PCOPY (5: off)
s_9100: db "9100", 0
s_at:   db "AT", 13, 10, 0
s_ate0: db "ATE0", 13, 10, 0
s_close: db "AT+CIPCLOSE", 13, 10, 0
s_mux:  db "AT+CIPMUX=0", 13, 10, 0
s_start: db "AT+CIPSTART=", 34, "TCP", 34, ",", 34, 0
s_start2: db 34, ",", 0
s_send: db "AT+CIPSEND=", 0
s_crlf: db 13, 10, 0
w_ok:   db "OK", 13, 10, 0, "ERROR", 13, 10, 0, "FAIL", 13, 10, 0, 0
w_conn: db "OK", 13, 10, 0, "ERROR", 13, 10, 0, "FAIL", 13, 10, 0, "ALREADY CONNECTED", 0, 0
w_prompt: db ">", 0, "ERROR", 13, 10, 0, 0
w_sent: db "SEND OK", 13, 10, 0, "ERROR", 13, 10, 0, "FAIL", 13, 10, 0, 0

; ---------------------------------------------------------------- COPY: the network printer
; COPY also goes to the network printer of PRINTER.CFG, as a job of its own (a text job still open is ended first,
; and the connection is closed after the picture, which ends the picture's job), all 192 lines, one printer dot (or
; 0.96 point) a pixel: 256 x 192 at 75 dpi, 3.4 x 2.6 inches (8.7 x 6.5 cm), half an inch in from the top left.
; COPY=PCL (the default): PCL 5c raster in colour, 4 bits a pixel indexed by pixel (Configure Image Data), the
; palette the BMP's (the Spectrum's 16 colours at 0xD7 and 0xFF, ink / paper / BRIGHT from the attributes, FLASH
; not swapped) but for plain white (7), printed as the page's white (0xFF) as BRIGHT white is, the same 128 bytes a
; line as the BMP's. COPY=PCLMONO: PCL 5 raster in black and white (the pixels
; as they are, ink black, paper white, as the ZX Printer's COPY). Both pack each row (TIFF PackBits, mode 2).
; COPY=PS: PostScript in colour: the pixels and the attributes in hex, then a short program that paints each cell's
; paper and its pixels in ink (PostScript level 1), the same colours as COPY=PCL (plain white as the page's white). COPY=PSMONO: one imagemask in black.
; COPY=ESCP: Epson ESC/P 8-dot bit image in black (dot-matrix printers; never the default): 24 bands of 8 lines, each
; ESC * 0 (60 dpi across) and 256 column bytes, top dot the high bit, line spacing ESC 3 24 (8 dots on 9-pin and
; 24-pin printers alike), then a form feed and ESC @. COPY=OFF: nothing. The
; picture goes in chunks of up to NBLEN bytes (one AT+CIPSEND each). A chunk that fails drops the rest; the text
; goes on.
NBUF    EQU 0xDC00              ; NBLEN: the picture's chunk (the print page, so only while it is mapped)
NBLEN   EQU 0x0400
net_copy:
        di
        ld a,(V_NET)
        or a
        call z,n_cfg
        di
        ld a,(V_NET)
        cp 2
        ret c                   ; no printer, or given up
        ld a,(V_PCOPY)
        cp 5
        ret nc                  ; COPY=OFF
        ld a,(V_NET)
        cp 2
        jr nz,.up
        call n_hello
        jp c,n_off
        ld a,3
        ld (V_NET),a
.up:    cp 4                    ; a text job open: ended first, so the picture is a job of its own
        jr nz,.conn
        ld hl,s_close
        call n_cmd
.conn:  call n_conn
        jp c,n_off
        xor a
        ld (V_NERR),a
        ld h,a
        ld l,a
        ld (V_NB),hl
        ld a,(V_PCOPY)
        cp 4
        jr z,.esc
        rra
        jr c,.ps
        call cp_pcl
        jr .end
.ps:    call cp_ps
        jr .end
.esc:   call cp_escp
.end:   call cp_flush
        ld hl,s_close           ; the connection closed: the printer ends the picture's job
        call n_cmd
        ld a,3
        ld (V_NET),a
        ret

cp_pcl:                         ; PCL raster, 75 dpi, a dot a pixel, rows packed; colour from the attributes unless mono
        ld hl,s_pcl_head
        call cp_text
        ld a,(V_PCOPY)
        or a
        jr nz,.go
        ld hl,s_pcl_cid         ; colour: 4 bits a pixel, indexed by pixel, and the BMP's 16 colours
        ld b,11
        call cp_bytes
        ld c,0                  ; C = the index: BRIGHT, green, red, blue
.pal:   ld hl,s_pcl_v
        call cp_text
        ld b,0xFF               ; the level: 0xFF if BRIGHT, and for plain white (7) too, so white paper prints as
        ld a,c                  ; the page's white (only the printer's palette: the BMP keeps 0xD7)
        cp 7
        jr z,.lv
        bit 3,c
        jr nz,.lv
        ld b,0xD7
.lv:    ld a,c                  ; red: bit 1
        rra
        rra
        ld e,'a'
        call .comp
        ld a,c                  ; green: bit 2
        rra
        rra
        rra
        ld e,'b'
        call .comp
        ld a,c                  ; blue: bit 0
        rra
        ld e,'c'
        call .comp
        ld a,c
        call cp_dec
        ld a,'I'
        call cp_out
        inc c
        bit 4,c
        jr z,.pal
.go:    ld hl,s_pcl_go
        call cp_text
        xor a
.line:  push af
        ld b,a
        ld a,(V_PCOPY)
        or a
        ld a,b
        jr nz,.mono
        call bmp_row            ; colour: the BMP's line, 128 bytes in BOUNCE
        ld b,128
        jr .row
.mono:  call scr_at             ; black and white: the screen's 32 bytes
        ld de,BOUNCE
        ld bc,32
        ldir
        ld b,32
.row:   call cp_row
        pop af
        inc a
        cp 192
        jr c,.line
        ld hl,s_pcl_end
        jp cp_text
.comp:  sbc a,a                 ; carry: the level B, else 0; then the letter E
        and b
        call cp_dec
        ld a,e
        jp cp_out

cp_escp:                        ; ESC/P: reset, one direction, 24/216 (24/180) inch a line; 24 bands of 256 columns
        ld hl,s_esc_head
        ld b,8
        call cp_bytes
        xor a
.band:  push af
        ld hl,s_esc_img         ; ESC * 0, 256 columns
        ld b,5
        call cp_bytes
        pop af
        push af
        call scr_at             ; HL = the band's top line; its 8 lines are 256 bytes apart
        ld c,0x80               ; C = the column's bit
.col:   push hl
        ld b,8
        ld e,0
.bit:   ld a,(hl)               ; the line's dot into E, the top line ending as the high bit
        and c
        add a,0xFF
        rl e
        inc h
        djnz .bit
        ld a,e
        call cp_out
        pop hl
        rrc c
        jr nc,.col
        inc l                   ; the next byte across; 32 make the band
        ld a,l
        and 31
        jr nz,.col
        ld hl,s_crlf
        ld b,2
        call cp_bytes
        pop af
        add a,8
        cp 192
        jr c,.band
        ld hl,s_esc_end         ; form feed (the page comes out), reset
        ld b,3
        jp cp_bytes

cp_row:                         ; BOUNCE (B bytes) as one PCL row: ESC*b<n>W and the n bytes, packed
        ld a,b
        ld (V_RN),a
        xor a
        ld (V_PKN),a
        ld e,a
        call cp_pack
        ld hl,s_pcl_row
        call cp_text
        ld a,(V_PKN)
        call cp_dec
        ld a,'W'
        call cp_out
        ld e,1
cp_pack:                        ; BOUNCE (V_RN bytes, 128 at most) as TIFF PackBits: E = 0 counted in V_PKN, 1 sent.
        ld hl,BOUNCE            ; A run of 3 or more equal bytes: 1 - n, the byte; else up to 128 bytes as they are
        ld a,(V_RN)             ; (n - 1, the bytes), ended by a run of 3 or more
        ld c,a                  ; C = bytes left
.next:  ld a,c
        or a
        ret z
        call pk_run
        ld a,b
        cp 3
        jr c,.lit
        neg                     ; a run of B (3 ... 128): 1 - B, then the byte
        inc a
        call pk_out
        ld a,(hl)
        call pk_out
        ld a,c
        sub b
        ld c,a
        ld a,l
        add a,b
        ld l,a
        jr nc,.next
        inc h
        jr .next
.lit:   push hl                 ; bytes as they are, D of them
        ld d,0
.l2:    inc d
        inc hl
        dec c
        jr z,.lend
        ld a,d
        cp 128
        jr z,.lend
        call pk_run
        ld a,b
        cp 3
        jr c,.l2
.lend:  ex (sp),hl
        ld a,d
        dec a
        call pk_out
.l3:    ld a,(hl)
        call pk_out
        inc hl
        dec d
        jr nz,.l3
        pop hl
        jr .next
pk_run:                         ; HL, C bytes left -> B = how many from HL equal (HL), C at most (A changed)
        push hl
        push de
        ld e,(hl)
        ld b,1
.r:     ld a,b
        cp c
        jr z,.e
        inc hl
        ld a,(hl)
        cp e
        jr nz,.e
        inc b
        jr .r
.e:     pop de
        pop hl
        ret
pk_out: bit 0,e                 ; A packed: sent (E = 1) or counted
        jp nz,cp_out
        push hl
        ld hl,V_PKN
        inc (hl)
        pop hl
        ret
cp_dec:                         ; A = 0 ... 255: its digits to the printer, no leading 0 (BC, DE, HL kept)
        push bc
        push de
        ld b,100
        ld e,0                  ; E = 1: a digit sent
        call .d
        ld b,10
        call .d
        add a,'0'
        call cp_out
        pop de
        pop bc
        ret
.d:     ld c,'0'
.l:     cp b
        jr c,.o
        sub b
        inc c
        jr .l
.o:     ld d,a
        ld a,c
        cp '0'
        jr nz,.s
        bit 0,e
        jr z,.n
.s:     ld e,1
        call cp_out
.n:     ld a,d
        ret
cp_bytes:                       ; HL = B bytes, to the printer
        ld a,(hl)
        call cp_out
        inc hl
        djnz cp_bytes
        ret

cp_ps:                          ; PostScript: a hex line of 32 bytes for each screen line; colour: then the attributes
        ld hl,s_ps_head
        call cp_text
        ld a,(V_PCOPY)
        cp 1
        ld hl,s_ps_col
        jr z,.h
        ld hl,s_ps_mono
.h:     call cp_text
        xor a
.line:  ld (V_Y),a
        call scr_at
        call cp_hex32
        ld a,(V_Y)
        inc a
        cp 192
        jr c,.line
        ld a,(V_PCOPY)
        cp 1
        ld hl,s_ps_end
        jr nz,cp_text
        ld hl,s_ps_attr
        call cp_text
        ld hl,0x5800
.at:    call cp_hex32
        ld a,h
        cp 0x5B
        jr c,.at
        ld hl,s_ps_draw         ; (s_ps_end follows it)
        jr cp_text
cp_hex32:                       ; HL = 32 bytes, in hex and a line feed, to the printer; HL past them
        ld b,32
.b:     ld a,(hl)
        rrca
        rrca
        rrca
        rrca
        call cp_hex
        ld a,(hl)
        call cp_hex
        inc hl
        djnz .b
        ld a,10
        jr cp_out
cp_text:                        ; HL = a text, to its 0, to the printer
        ld a,(hl)
        or a
        ret z
        call cp_out
        inc hl
        jr cp_text
cp_hex: and 15                  ; A's low 4 bits as a hex digit (0-9, A-F) to the printer
        add a,'0'
        cp '9' + 1
        jr c,cp_out
        add a,7
cp_out:                         ; A onto the chunk; a full chunk goes to the printer (BC, DE, HL kept)
        push hl
        push de
        push bc
        ld hl,(V_NB)
        ld de,NBUF
        add hl,de
        ld (hl),a
        ld hl,(V_NB)
        inc hl
        ld (V_NB),hl
        ld a,h
        cp high NBLEN
        call nc,cp_flush
        pop bc
        pop de
        pop hl
        ret
cp_flush:                       ; NBUF (V_NB bytes) to the printer: AT+CIPSEND=n, the bytes, SEND OK -> V_NERR = 1 if not
        ld hl,(V_NB)
        ld a,h
        or l
        ret z
        ld a,(V_NERR)
        or a
        jr nz,.done             ; a chunk already lost: the rest dropped
        call u_drain
        ld hl,s_send
        call u_text
        ld hl,(V_NB)
        call n_dec16
        ld hl,s_crlf
        call u_text
        ld hl,w_prompt
        ld bc,T_PROMPT
        call n_want
        jr c,.bad
        ld hl,NBUF
        ld bc,(V_NB)
.b:     ld a,(hl)
        call u_out
        inc hl
        dec bc
        ld a,b
        or c
        jr nz,.b
        ld hl,w_sent
        ld bc,T_SENT
        call n_want
        jr nc,.done
.bad:   ld a,1
        ld (V_NERR),a
.done:  ld hl,0
        ld (V_NB),hl
        ret
n_dec16:                        ; HL = 1 ... 65535: its digits to the ESP, no leading 0
        ld e,0
        ld bc,-10000
        call .d
        ld bc,-1000
        call .d
        ld bc,-100
        call .d
        ld bc,-10
        call .d
        ld a,l
        add a,'0'
        jp u_out
.d:     ld a,'0' - 1
.l:     inc a
        add hl,bc
        jr c,.l
        sbc hl,bc               ; (carry clear) the last step taken back
        cp '0'
        jr nz,.out
        bit 0,e
        ret z                   ; a leading 0: none
.out:   ld e,1
        jp u_out

s_pcl_head:                     ; PJL's universal exit, reset, 75 dpi, the cursor 150 x 150 (300ths of an inch)
        db 27, "%-12345X", 27, "E", 27, "*t75R", 27, "*p150x150Y", 0
s_pcl_cid:                      ; Configure Image Data: RGB, indexed by pixel, 4 bits an index, 8 bits a primary
        db 27, "*v6W", 0, 1, 4, 8, 8, 8
s_pcl_v:                        ; a palette entry: ESC*v<red>a<green>b<blue>c<index>I
        db 27, "*v", 0
s_pcl_go:                       ; 256 pixels a row, raster at the cursor, rows packed (mode 2)
        db 27, "*r256s1A", 27, "*b2M", 0
s_pcl_row:
        db 27, "*b", 0
s_pcl_end:                      ; raster done, reset (the page comes out), universal exit
        db 27, "*rB", 27, "E", 27, "%-12345X", 0
s_esc_head:                     ; ESC @ reset, ESC U 1 one direction (columns line up), ESC 3 24 the band's height
        db 27, "@", 27, "U", 1, 27, "3", 24
s_esc_img:                      ; ESC * 0: 8-dot single density (60 dpi), 256 columns (low, high)
        db 27, "*", 0, 0, 1
s_esc_end:
        db 12, 27, "@"
s_ps_head:
        db "%!PS", 10
        db "% ZX Spectrum screen, COPY from a NexClash SD build", 10, 0
s_ps_mono:                      ; one imagemask, 0.96 point a pixel, its top left corner at 40, 744
        db "/r 32 string def gsave 40 559.68 translate 245.76 184.32 scale", 10
        db "256 192 true [256 0 0 -192 0 192] {currentfile r readhexstring pop} imagemask", 10, 0
s_ps_col:                       ; the pixels into p, the attributes into a, then each cell drawn
        db "/p 6144 string def /a 768 string def currentfile p readhexstring", 10, 0
s_ps_attr:
        db "pop pop currentfile a readhexstring", 10, 0
s_ps_draw:
        db "pop pop", 10
        db "/k 215 255 div def /c 8 string def /v {and 0 ne {L} {0} ifelse} def", 10
        db "/col {dup 7 and 7 eq {pop 1 1 1} {dup 2 v exch dup 4 v exch 1 v} ifelse setrgbcolor} def", 10
        db "gsave 40 744 translate 0.96 -0.96 scale", 10
        db "0 1 23 {/y exch def 0 1 31 {/x exch def /t a y 32 mul x add get def", 10
        db "/L t 64 and 0 ne {1} {k} ifelse def", 10
        db "t -3 bitshift col x 8 mul y 8 mul moveto 8 0 rlineto 0 8 rlineto -8 0 rlineto closepath fill", 10
        db "t col 0 1 7 {/r exch def c r p y 8 mul r add 32 mul x add get put} for", 10
        db "8 8 true [1 0 0 1 x -8 mul y -8 mul] {c} imagemask} for} for", 10
s_ps_end:
        db "grestore showpage", 10, 0

; COPY also writes the whole screen in colour to a new NAMEnnn.BMP (the program's name cut to 5, nnn from 001; a
; file already there is left alone and the next number taken): 4 bits a pixel, 256 x 192, ink / paper / BRIGHT from
; the attributes (FLASH as not swapped), the Spectrum's 16 colours at 0xD7 and 0xFF. 24,694 bytes.
bmp_copy:
.try:   call fn_reset
        ld hl,bmp_n + 2         ; the next number
.inc:   inc (hl)
        ld a,(hl)
        cp '9' + 1
        jr c,.name
        ld (hl),'0'
        dec hl
        jr .inc
.name:  ld a,(bmp_n - 1)        ; past 999: none
        or a
        ret nz
        ld hl,FNAME
        ld b,5
.f:     ld a,(hl)
        cp '.'
        jr z,.d
        or a
        jr z,.d
        inc hl
        djnz .f
.d:     ex de,hl
        ld hl,bmp_n
        ld bc,8
        ldir
        ld b,0x06               ; write, a new file only
        call f_open
        jr c,.try
        ld hl,bmp_head
        ld de,BOUNCE
        ld bc,54
        ldir
        xor a                   ; the palette: B, G, R, 0 for each of the 16
.pal:   ld c,a
        ld b,0xD7
        bit 3,c
        jr z,.lv
        ld b,0xFF
.lv:    rra                     ; blue: bit 0
        sbc a,a
        and b
        ld (de),a
        inc de
        ld a,c                  ; green: bit 2
        rra
        rra
        rra
        sbc a,a
        and b
        ld (de),a
        inc de
        ld a,c                  ; red: bit 1
        rra
        rra
        sbc a,a
        and b
        ld (de),a
        inc de
        xor a
        ld (de),a
        inc de
        ld a,c
        inc a
        cp 16
        jr c,.pal
        ld bc,118
        call f_wr
        jr c,.shut
        ld a,191                ; the lines from the bottom, 128 bytes each
.row:   call bmp_row
        ld bc,BUFLEN
        call f_wr
        jr c,.shut
        ld a,(V_Y)
        sub 1
        jr nc,.row
.shut:  jp f_close
bmp_row:                        ; A = a screen line -> V_Y = A, its 256 pixels at 4 bits (BRIGHT, green, red, blue:
        ld (V_Y),a              ; the colour's index) in BOUNCE, two to a byte, the left one high (COPY's PCL too)
        call scr_at
        ld a,c
        and 0xF8
        ld e,a
        ld d,0x16
        ex de,hl
        add hl,hl
        add hl,hl
        ex de,hl                ; DE = the line's attributes: 0x5800 + 32 x (y / 8)
        ld ix,BOUNCE
        ld b,32
.byte:  push bc
        ld a,(de)
        inc de
        push de
        push hl
        ld c,a
        and 0x40                ; BRIGHT: colours 8 ... 15
        rra
        rra
        rra
        ld b,a
        ld a,c
        and 7
        or b
        ld d,a                  ; D = ink
        ld a,c
        rra
        rra
        rra
        and 7
        or b
        ld e,a                  ; E = paper
        ld hl,V_BT              ; two pixels to a byte: paper paper, paper ink, ink paper, ink ink
        ld a,e
        call .two
        ld a,e
        call .two
        ld a,d
        call .two
        ld a,d
        call .two
        pop hl
        ld c,(hl)
        inc hl
        ld b,4
.pr:    ld a,c
        rlca
        rlca
        ld c,a
        and 3
        add a,low V_BT
        push hl
        ld l,a
        ld h,high V_BT
        ld a,(hl)
        pop hl
        ld (ix+0),a
        inc ix
        djnz .pr
        pop de
        pop bc
        djnz .byte
        ret
.two:   rlca                    ; (HL) = A high, then E or D low (in the order paper, ink, paper, ink)
        rlca
        rlca
        rlca
        bit 0,l
        jr nz,.ink
        or e
        jr .put
.ink:   or d
.put:   ld (hl),a
        inc hl
        ret
bmp_head:
        db "BM"
        dd 118 + 24576, 0, 118, 40, 256, 192
        dw 1, 4
        dd 0, 24576, 2835, 2835, 16, 0
        db 0                    ; past 999
bmp_n:  db "000.BMP", 0

prn_end:
        ASSERT prn_end <= NBUF
        SAVEBIN "sdsave_print.bin", prn_start, prn_end - prn_start
