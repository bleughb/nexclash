; The .nxb reader's unit-test harness (nexclash/nxbreader.py, selftest.py --tools): lib/nxb_reader.asm in a page at
; 0xE000 with a job that runs one operation the test asks for. Never in a build.
        DEVICE ZXSPECTRUMNEXT
        ORG 0xE000
NXB_MAXE  EQU 16
NXB_BUF   EQU 64                ; pages 64 to 71
NXB_STACK EQU 0x0000
        INCLUDE "nxb_reader.asm"

t_op:    db 0                   ; 0: find, load; 1: find, verify; 2: find, range; 3: nothing (the wrapper alone)
t_kind:  dw 0
t_num:   dw 0
t_least: dw 0                   ; load: the least length
t_dest:  dw 0                   ; range: where
t_len:   dw 0                   ; range: how many bytes
t_res:   db 0                   ; 0: NC, 1: carry
t_bad:   db 0                   ; 1: the job's own registers were not as the wrapper handed them

; nxb_job: DE as handed to nxb_run must reach here; the job then scrambles every register the wrapper keeps.
nxb_job:
        ld a,d
        cp 0x5A
        jr nz,.wrong
        ld a,e
        cp 0xA5
        jr z,.go
.wrong: ld a,1
        ld (t_bad),a
.go:    ld a,(t_op)
        cp 3
        jr z,.scram
        ld bc,(t_num)
        ld hl,(t_kind)
        call nxb_find
        jr c,.out
        ld a,(t_op)
        or a
        jr nz,.v
        ld de,(t_least)
        call nxb_load
        jr .out
.v:     cp 1
        jr nz,.r
        call nxb_verify
        jr .out
.r:     ld ix,(t_dest)
        ld bc,(t_len)
        call nxb_range
.out:   ld a,0
        rla
        ld (t_res),a
.scram: ld bc,0x1234            ; what a job may leave: the wrapper puts back the caller's
        ld de,0x2345
        ld hl,0x3456
        ld ix,0x4567
        ld iy,0x5678
        exx
        ld bc,0x6789
        ld de,0x789A
        ld hl,0x89AB
        exx
        ex af,af'
        ld a,0x9A
        ex af,af'
        nextreg 0x54,0x11
        nextreg 0x55,0x12
        nextreg 0x56,0x13
        ld a,0xBC
        ret
t_end:
        SAVEBIN "nxbt.bin",0xE000,t_end-0xE000
