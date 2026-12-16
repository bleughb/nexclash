; Shared hook library: the .nxb codec nxc.layer2-320x256-zx0@1 (docs/formats/NXB.md), for nxb_reader.asm.
; An entry is one Layer 2 picture at 320 x 256: its palette (512 bytes, as NEXTREG 0x44 takes them), the ten streams'
; lengths (u16 each), then ten ZX0 streams, one for each 8K page of Layer 2. INCLUDE it after lib/nxb_reader.asm, in
; the same page. The game defines NXB_L2BANK, Layer 2's first 16K bank (its ten pages from 2 * NXB_L2BANK).
; After nxb_load with DE = NXB_L2HEAD, the entry is in the buffer (NXB_BUF on):
;   nxb_l2_check  its streams' lengths: each 1 or more, each ending within the page after the one it starts in (the two
;                 pages it is read through), adding up to the entry. Carry if not (the caller then calls nxb_fail);
;                 Layer 2 untouched.
;   nxb_l2_show   Layer 2 off (NR 0x69 = 0), its palette (Layer 2's first, NR 0x43 = 0x10), the ten streams unpacked
;                 into its pages (slot 4 = Layer 2's page, slots 5 and 6 = the stream's two pages). The caller turns
;                 Layer 2 on. Needs nxb_l2_check first.
; Uses lib/dzx0.inc (INCLUDEd here).

NXB_L2HEAD EQU 532              ; an entry's palette and streams' lengths, before its streams

nxb_l2lens: ds 20               ; the ten streams' lengths
nxb_l2at:   dw 0                ; the next stream's place in the entry

nxb_l2_check:
        nextreg 0x55,NXB_BUF
        nextreg 0x56,NXB_BUF+1
        ld hl,0xA200
        ld de,nxb_l2lens
        ld bc,20
        ldir
        ld hl,NXB_L2HEAD
        ld ix,nxb_l2lens
        ld b,10
.v:     ld e,(ix+0)
        ld d,(ix+1)
        ld a,d
        or e
        scf
        ret z                   ; an empty stream
        push hl
        ld a,h
        and 0x1F
        ld h,a
        add hl,de
        jp c,.no
        push bc
        ld bc,0x4001
        or a
        sbc hl,bc
        pop bc
        jp nc,.no               ; past the second page
        pop hl
        add hl,de
        ret c                   ; past 64K: refused (the lengths wrap; the check would pass them)
        inc ix
        inc ix
        djnz .v
        ld de,(nxb_ent+8)
        or a
        sbc hl,de
        scf
        ret nz                  ; they do not add up to the entry
        or a
        ret
.no:    pop hl
        scf
        ret

nxb_l2_show:
        nextreg 0x69,0          ; off while it is unpacked
        nextreg 0x55,NXB_BUF
        nextreg 0x56,NXB_BUF+1
        nextreg 0x43,0x10       ; its palette: 256 colours, two bytes each
        nextreg 0x40,0
        ld hl,0xA000
        ld b,0
.pa:    ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .pa
.pb:    ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .pb
        ld hl,NXB_L2HEAD
        ld (nxb_l2at),hl
        ld ix,nxb_l2lens
        ld a,2*NXB_L2BANK       ; the ten pages of Layer 2
.s:     push af
        nextreg 0x54,a
        ld hl,(nxb_l2at)
        ld a,h
        rlca
        rlca
        rlca
        and 7
        add a,NXB_BUF
        nextreg 0x55,a          ; the stream's page and the next
        inc a
        nextreg 0x56,a
        ld a,h
        and 0x1F
        or 0xA0
        ld h,a
        ld de,0x8000
        call dzx0
        ld hl,(nxb_l2at)
        ld e,(ix+0)
        ld d,(ix+1)
        add hl,de
        ld (nxb_l2at),hl
        inc ix
        inc ix
        pop af
        inc a
        cp 2*NXB_L2BANK+10
        jr nz,.s
        ret

        INCLUDE "dzx0.inc"
