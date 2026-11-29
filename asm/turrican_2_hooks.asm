; Turrican II: the tape block service and the hook installer (stage 2, step 1).
; The hook page is page 21 (the stub bank's upper half), mapped in slot 1 (0x2000-0x3FFF) during play; slot 0 is
; the alt ROM: the 128K machine's 48K BASIC ROM with LD-BYTES (0x0556) sent to ld_bytes.
; Every tape block is packed and unpacks itself; ld_bytes serves a block by its flag from NEX pages filled from the
; player's TZX and points the block's handover JP (its unpacker's last instruction, at 0x4074) at the installer;
; the installer applies that block's poke list (sites, trampolines, trainer bytes) and jumps to the block's own start.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

HOOK_PAGE EQU 21                ; this page (z80tonex.STUB_PAGE_HI); the alt ROM's 0x2000-0x3FFF hold its boot copy
POKE_PAGE EQU 19                ; 8K page of poke lists (bank 9, upper half): a word per flag, then the lists
BORDCR  EQU $5C48
SCREEN_JP EQU $4075             ; the unpacker's copy of its handover JP target, in screen memory

        ORG $2000
begin:
; ROM LD-BYTES replaced. In: A = flag, IX = destination, DE = length asked for (the game asks 0xBFFF, more than
; any block), carry set. Copies the block's data and then its checksum byte, as LD-BYTES stores them when DE runs
; past the block, and redirects the block's handover. Out as LD-BYTES after such a load: IX and DE past the
; checksum byte, Z set and carry clear (the stub retries on NZ), border from BORDCR, interrupts on.
; A flag with no block returns NZ: the stub asks again, as a tape without that block would leave it waiting.
ld_bytes:
        di
        nextreg $51,HOOK_PAGE   ; a 7FFD write (the main block's 128K test) maps ROM back into slot 1
        ld (svc_sp),sp
        ld sp,svc_stack
        HLIB_SPEED_IN svc_speed
        ld (svc_de),de
        cp 13
        jr nc,.none
        ld (svc_flag),a
        ld l,a
        ld h,0
        ld e,l
        ld d,h
        add hl,hl
        add hl,de
        ld de,block_table
        add hl,de               ; HL = block_table + 3 x flag: first page, length
        ld a,(hl)
        or a
        jr z,.none
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)
        ld (svc_len),bc
        push ix
        pop de
.page:  nextreg $50,a           ; the block's next 8K page at 0x0000
        push af
        ld hl,0
        ld a,b
        cp $20
        jr c,.last
        jr nz,.full
        ld a,c
        or a
        jr z,.last
.full:  push bc
        ld bc,$2000
        ldir
        pop bc
        ld a,b
        sub $20
        ld b,a
        pop af
        inc a
        jr .page
.last:  ldir
        pop af
        nextreg $50,$ff
        push ix
        pop hl
        ld bc,$83
        add hl,bc               ; the loaded block's handover JP target (0x5E43)
        ld c,(hl)
        inc hl
        ld b,(hl)
        ld (orig_target),bc
        ld bc,installer
        ld (hl),b
        dec hl
        ld (hl),c
        ld a,(svc_flag)
        ld (cur_flag),a
        push de
        pop ix                  ; IX past the checksum byte
        ld hl,(svc_de)
        ld bc,(svc_len)
        or a
        sbc hl,bc
        ex de,hl                ; DE = length asked for - bytes stored
        call border
        HLIB_SPEED_OUT svc_speed
        ld sp,(svc_sp)
        xor a                   ; Z, NC
        ei
        ret
.none:  call border
        HLIB_SPEED_OUT svc_speed
        ld sp,(svc_sp)
        or 1                    ; NZ, NC
        ei
        ret

border: ld a,(BORDCR)           ; SA/LD-RET: the border from BORDCR
        and $38
        rrca
        rrca
        rrca
        out ($fe),a
        ret

; Entered from the unpacker's handover JP at 0x4074 with the unpacker's registers (interrupts off). Puts the
; unpacker's JP target back where the original leaves it, applies the flag's poke list and jumps to the block's
; start with every register as the unpacker left it.
; List entries: n (1-127), address, n bytes; or 0x80 + n, an option mask, address, n bytes (applied only when
; options AND mask is not zero: the trainers); 0 ends the list.
installer:
        nextreg $51,HOOK_PAGE
        ld (svc_sp),sp
        ld sp,svc_stack
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN svc_speed
        ld hl,(orig_target)
        ld (jump+1),hl
        ld (SCREEN_JP),hl
        ld a,(cur_flag)
        add a,a
        ld l,a
        ld h,0
        nextreg $50,POKE_PAGE
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
.next:  ld a,(hl)
        inc hl
        or a
        jr z,.done
        bit 7,a
        jr z,.always
        and $7f
        ld c,a
        ld a,(options)
        and (hl)
        inc hl
        jr nz,.apply
        ld b,0
        inc hl
        inc hl
        add hl,bc
        jr .next
.always: ld c,a
.apply: ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld b,0
        ldir
        jr .next
.done:  nextreg $50,$ff
        HLIB_SPEED_OUT svc_speed
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(svc_sp)
jump:   jp 0

options:     db 0               ; trainer bits, set by the patch's trainer choices (bit 0: lives, time, specials)
cur_flag:    db 1               ; the block last served (the start snapshot holds the main block, flag 1)
orig_target: dw 0               ; that block's handover target
svc_flag:    db 0
svc_speed:   db 0
svc_sp:      dw 0
svc_de:      dw 0
svc_len:     dw 0
block_table: ds 3 * 13          ; per flag 1-12: first 8K page, length (data and checksum byte)
code_end:
        ASSERT code_end <= tramp
        SAVEBIN "t2_code.bin",begin,code_end-begin

; The page starts as the ROM's own 0x2000-0x3FFF: the game reads ROM bytes in 0x3800-0x3FFF (the font, and two
; table walks in 1.2 and 3.2), so nothing of the hooks may go above 0x37FF.
tramp   EQU $2800               ; per-level trampolines, written by the installer from the poke list
tramp_end EQU $3400
svc_stack EQU $37E0             ; top of the service stack (grows down towards tramp_end)
regblock EQU $37E0              ; the stub's 20-byte register block (written at boot only)
        ASSERT regblock + 20 <= $3800
