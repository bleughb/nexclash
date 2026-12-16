; Green Beret: "Painted scenery", the owner's painted stages and stage intros on Layer 2 (a menu toggle).
; Built by nexclash/green_beret_painted.py over either colour build of 1.3 (the bytes it changes are the same in
; both and none that Enhanced changes): trampolines in the alt ROM's free bytes 0x3CB0-0x3CFF, the code and its
; tables in page 39, the packed pictures in pages 40-45; all of them zero / 0xFF in 1.3. The trampolines go into
; Sinclair's ROM copy (bank 47 page 95): the stub copies each build's own hook page only to its register block.
; While a hook runs, page 39 is at slot 0 (the alt ROM's lower half). Run-time memory (not in the .nex):
; Layer 2 in 16K bank 26 (pages 52-57), the intro's blocks and map in pages 58-60, the stage's in 61-70.
;
; Layer 2 (256 x 192, above the ULA, under the sprites: NR 0x15 = 0x01 from 1.3) holds the painting:
;   play  : the stage, world x at Layer 2 column (world x AND 255), X scroll = 2*(FFB1-112) - 16, clipped to the
;           play window x 16-239, y 32-175. World x = 2*(FFB1-112) + screen x - 16 (the game's scroll).
;   intro : the stage intro screen, 256 x 192, no scroll, revealed with the game's own column reveal. Its first
;           column unpacks and draws it (by whole blocks); each later column unpacks one page of the stage's store.
; What the game draws in the window over its scenery shows through: Layer 2 pixels set to index 0 (the global
; transparent colour 0xE3) let the ULA show, in the game's own colours:
;   - AB60 (the weapon shot, the stage-end truck): the screen around it is copied before and compared after; the
;     pixels it changed are opened for one update (each pixel's painted value kept in UNDO) and put back at the next.
;   - text printed in the window during play (GAME OVER): its cells opened until the next full redraw.
;   - the truck parked in the scenery at stage 1's end (AF12 copies it into the buffer): the pixels of the
;     buffer that differ from the original stage there are opened.
; The rocket noses on stage 1 are part of the painted picture (they move exactly with the scroll).
; Sites (green_beret_painted.SITES): A38C CALL t_pre; AEC6/B061/B404 CALL t_shot; AC8A/AD03 JP t_shend;
; 6416/6425 CALL t_txt; 64EF JP t_wipe; 6644 CALL t_col.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_iff.asm"      ; macros only

PG      EQU 39                  ; this code's page (at slot 0 in a hook)
L2BANK  EQU 26                  ; Layer 2: pages 52-57
L2PG    EQU 52
ULASLOT3 EQU 11                 ; the 48K machine's pages, put back at exit
G4      EQU 4
G5      EQU 5
G6      EQU 0
G7      EQU 1
FFB1    EQU 0xFFB1
FFDF    EQU 0xFFDF
A13C    EQU 0xA13C
COLPTR  EQU 0x6DF7              ; the reveal's attribute pointer (6652 adds 1 first)
TRANSP  EQU 0xE3

DIR     EQU 0x1A00              ; 8 pictures x 16 bytes (green_beret_painted.directory)
PAL     EQU 0x1C00              ; count, then 9-bit pairs
PARKREF EQU 0x1E00              ; 40 lines x 3 bytes: stage 1's ground at x 216-239 when FFB1 = 960
SNAP    EQU 0x1600              ; the screen around an AB60 plot, before it (at most 512 bytes)
UNDO    EQU 0x8000              ; AB60's opened pixels (page, address, painted value), put back at the next update:
UNDO_END EQU 0xC000             ; pages UNDOPG, UNDOPG+1 at slots 4-5 (zero in 1.3; the stage-end truck alone opens
UNDOPG  EQU 46                  ; about 2,200 pixels)
VARS    EQU 0x1E80
STACK   EQU 0x1FFE

v_sp    EQU VARS+0              ; the game's SP at entry
v_init  EQU VARS+2
v_stage EQU VARS+3              ; stage unpacked into the stage store (0xFF none)
v_last  EQU VARS+4              ; FFB1 Layer 2 holds (0xFFFF: none)
v_mode  EQU VARS+6              ; 0 off, 1 intro, 2 play-start reveal, 3 play
v_nr7   EQU VARS+7
v_rec   EQU VARS+8              ; 1: open_bits keeps the painted values in UNDO (AB60), 0: opened for good
v_snap  EQU VARS+9              ; 1: SNAP holds a pending AB60 rectangle
v_c0    EQU VARS+10             ; rectangle: columns c0..c1, lines y0..y1
v_c1    EQU VARS+11
v_y0    EQU VARS+12
v_y1    EQU VARS+13
v_scr   EQU VARS+14             ; X scroll (2*(FFB1-112) - 16) AND 255
v_wx0   EQU VARS+15             ; world x of screen x 0: 2*(FFB1-112) - 16 (16-bit)
v_ipic  EQU VARS+17             ; intro picture unpacked (0xFF none)
; the current picture (copied from its directory entry)
r_rows  EQU VARS+18
r_ybase EQU VARS+19
r_cols  EQU VARS+20             ; 2 bytes
r_cpp   EQU VARS+22             ; columns per map page (2 bytes)
r_blk   EQU VARS+24
r_map   EQU VARS+25
r_rb    EQU VARS+26             ; map bytes per column (rows * 2)
r_r0    EQU VARS+27             ; block rows to draw: r0 .. r1
r_r1    EQU VARS+28
c_px    EQU VARS+29
c_x     EQU VARS+30
c_n     EQU VARS+31
c_pg    EQU VARS+32
t_a     EQU VARS+33             ; scratch
t_b     EQU VARS+34
v_undo  EQU VARS+36             ; 2 bytes: the next free UNDO entry
v_upic  EQU VARS+38             ; the picture being unpacked a chunk at a time (0xFF none)
v_uptr  EQU VARS+39             ; 2 bytes: its next chunk
v_icol  EQU VARS+41             ; the intro's block columns drawn so far
; the picture pack (the .nxb beside the patch): what its buffers hold, what it could not give
v_buf   EQU VARS+42             ; the picture (0-7) whose entry the buffer holds (0xFF none, or the palette's)
v_fail  EQU VARS+44             ; a bit a picture (0-7): the pack has none for it, or it failed: never asked again
v_pal   EQU VARS+45             ; the palette: 0 not read yet, 1 in Layer 2's palette, 2 none (no pictures at all)
g_pic   EQU VARS+46             ; fetch: the picture being fetched
g_len   EQU VARS+47             ; 2 bytes: its entry's length as read
g_at    EQU VARS+49             ; 2 bytes: the next stream's place in the buffer (from the buffer's start)
g_cnt   EQU VARS+51             ; streams left
g_dst   EQU VARS+52             ; the next stream's store page
g_nblk  EQU VARS+53             ; block pages in the entry
v_bare  EQU VARS+54             ; 1: this intro has no picture (the game's own shows), its stage's store still made

; the pack: the reader in a page the build lists (zero in 1.3); every entry read to one buffer, pages 72-79, memory
; every Next has that no build of the game loads or uses (lib/nxb_reader.asm's NXB_BUF: 64K it may use)
READER  EQU 40                  ; the reader, its path and state (bank 20's lower page), at slot 7 while it runs
BUF     EQU 72
CL_ST   EQU 0x1A80              ; the chunk lists made from the entry in the buffer (green_beret_painted.CL_STAGE)
CL_IN   EQU 0x1AB0
EHEAD   EQU 5                   ; an entry: rows, columns (2), block pages, map pages; a u16 length a stream; streams

; ============================================================================================================
; Alt ROM trampolines (0x3CB0-0x3CFF: free in both colour builds)
        ORG 0x3CB0
rom_start:
t_pre:  nextreg 0x50,PG
        jp p_pre
x_pre:  nextreg 0x50,0xFF
        jp 0xA9B9
t_shot: nextreg 0x50,PG
        jp p_shot
x_shot: nextreg 0x50,0xFF
        jp 0xAB60
t_shend: nextreg 0x50,PG
        jp p_shend
x_ret:  nextreg 0x50,0xFF
        ret
t_txt:  nextreg 0x50,PG
        jp p_txt
x_txt:  nextreg 0x50,0xFF
        jp 0x6436
t_wipe: nextreg 0x50,PG
        jp p_wipe
t_col:  nextreg 0x50,PG
        jp p_col
x_col:  nextreg 0x50,0xFF
        jp 0x6652
rom_end:
        ASSERT rom_end <= 0x3D00

; ============================================================================================================
; Page 39 at slot 0
        ORG 0x0000
page_start:

; ---- entry and exit: own stack, every register kept, 28 MHz while here --------------------------------------
; HOOK_IN: SP must be the game's; afterwards SP = own stack with AF..IY and the shadow set pushed.
        MACRO HOOK_IN
        ld (v_sp),sp
        ld sp,STACK
        push af
        HLIB_IFF_DI                 ; read twice (card patch.iff-safe-read); was LD A,I / DI
                                ; P/V = IFF2: EI again at exit if it was on
        ld a,0xFB
        jp pe,1F
        xor a
1:      ld (ei_op),a
        push bc
        push de
        push hl
        push ix
        push iy
        exx
        ex af,af'
        push af
        push bc
        push de
        push hl
        exx                     ; the main set current again: BC, DE, HL are the game's at the hook
        ex af,af'
        call spd_in
        call init
        ENDM
; exit: HL = where to go (an alt ROM exit, or w_tail); every register and slot back, the game's SP
hook_exit:
        ld (jp_op+1),hl
        call spd_out
        nextreg 0x53,ULASLOT3
        nextreg 0x54,G4
        nextreg 0x55,G5
        nextreg 0x56,G6
        nextreg 0x57,G7
        exx
        ex af,af'
        pop hl
        pop de
        pop bc
        pop af
        ex af,af'
        exx
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(v_sp)
ei_op:  nop
jp_op:  jp 0

spd_in: ld bc,0x243B            ; the game's clock (NR 7) kept, 28 MHz meanwhile
        ld a,7
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (v_nr7),a
        nextreg 7,3
        ret
spd_out:
        ld a,(v_nr7)
        nextreg 7,a
        ret

; ---- first hook: the Layer 2 palette and registers ---------------------------------------------------------
init:   ld a,(v_init)
        or a
        ret nz
        inc a
        ld (v_init),a
        ld a,0xFF
        ld (v_stage),a
        ld (v_ipic),a
        ld (v_last),a
        ld (v_last+1),a
        ld (v_upic),a
        ld (v_buf),a
        xor a
        ld (v_mode),a
        ld (v_snap),a
        ld (v_fail),a
        ld (v_pal),a
        ld (v_bare),a
        call undo_clear
        nextreg 0x12,L2BANK
        nextreg 0x70,0
        nextreg 0x71,0
        nextreg 0x17,0
        ret

; ---- Layer 2 on/off and its clip ---------------------------------------------------------------------------
l2_off: nextreg 0x69,0
        ret
; clip x B..C, y D..E
l2_clip:
        nextreg 0x1C,1
        ld a,b
        nextreg 0x18,a
        ld a,c
        nextreg 0x18,a
        ld a,d
        nextreg 0x18,a
        ld a,e
        nextreg 0x18,a
        ret

; ---- A picture current: A = 0-3 stage, 4-7 intro. Its directory entry into r_* ---------------------------------
pic_use:
        add a,a
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,DIR >> 8
        ld de,r_rows
        ld bc,9
        ldir                    ; rows, ybase, cols (2), cpp (2), blk, map, rb
        ret

; ---- unpacking a picture (0-7) into its store pages, a chunk (dest page, source page, source address) at a time
; ustart: picture A next; ustep: up to B chunks of it -> Z when the picture is complete (a stage then in v_stage)
ustart: ld (v_upic),a
        cp 4
        jr nc,.i
        ld hl,v_stage           ; a stage's store being remade: it holds no whole stage until this one is done
        ld (hl),0xFF
.i:     add a,a
        add a,a
        add a,a
        add a,a
        add a,9
        ld l,a
        ld h,DIR >> 8
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (v_uptr),de
        ret
ustep:  ld hl,(v_uptr)
.c:     ld a,(hl)
        or a
        jr z,.done
        nextreg 0x53,a          ; destination at slot 3
        inc hl
        ld a,(hl)
        nextreg 0x56,a          ; source (packed) at slots 6-7
        inc a
        nextreg 0x57,a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        push bc
        ex de,hl
        ld de,0x6000
        call dzx0
        pop bc
        pop hl
        ld (v_uptr),hl
        djnz .c
        ld a,(hl)               ; B chunks done: complete if the list ends here
        or a
        jr z,.done
        call slots_back
        or 1                    ; NZ: more to come
        ret
.done:  call slots_back
        ld a,(v_upic)
        cp 4
        jr nc,.z
        ld (v_stage),a          ; a stage's store complete
.z:     xor a
        ret
; the game's pages back at slots 3, 6, 7: FFB1 and FFDF are read after an unpack
slots_back:
        nextreg 0x53,ULASLOT3
        nextreg 0x56,G6
        nextreg 0x57,G7
        ret

; ---- the picture pack -------------------------------------------------------------------------------------------
; fetch: picture A (0-3 a stage, 4-7 its intro) -> NC: its entry in the buffer and its chunk list made (CL_ST or
; CL_IN, as its directory entry names); carry: no picture for it (no pack, the pack has none, or the entry fails a
; check), and it is not asked for again this session. The palette is read first, once; without it, no pictures.
; The buffer holds one entry: a picture still being unpacked from it when another is read starts again later.
fetch:  ld (g_pic),a
        call bitof
        ld hl,v_fail
        and (hl)
        scf
        ret nz
        ld a,(g_pic)
        ld hl,v_buf
        cp (hl)
        ret z                   ; already in the buffer (NC)
        ld (hl),0xFF            ; the buffer is about to change: it holds no picture until this one passes
        ld a,0xFF
        ld (v_upic),a
        ld a,(v_pal)
        cp 1
        jr z,.read
        or a
        jr nz,.no               ; the palette failed: no pictures this session
        ld de,0x0200            ; kind 2, number 0: the palette
        call get
        ld a,2
        jr c,.pn
        call pal_load
        ld a,2
        jr c,.pn
        ld a,1
.pn:    ld (v_pal),a
        cp 1
        jr nz,.no
.read:  ld a,(g_pic)
        ld d,0                  ; kind 0: a stage, numbered 1-4
        cp 4
        jr c,.k
        sub 4
        inc d                   ; kind 1: its intro, the same number
.k:     inc a
        ld e,a
        call get
        jr c,.bad
        call chunks
        jr c,.bad
        ld a,(g_pic)
        ld (v_buf),a
        or a
        ret
.bad:   ld a,(g_pic)
        call bitof
        ld hl,v_fail
        or (hl)
        ld (hl),a
.no:    scf
        ret

; get: the entry of kind D, number E read from the pack into the buffer (pages BUF on), its CRC-32 checked the first
; time this session (the reader in page READER at slot 7, lib/nxb_reader.asm) -> NC: its length in g_len; carry: no
; such entry, or it failed. The reader keeps every register, slots 4-6 and the speed; slot 7 back to the game's.
get:    nextreg 0x57,READER
        call nxb_run
        ld hl,(gb_len)
        ld a,(gb_ok)
        nextreg 0x57,G7
        ld (g_len),hl
        rra                     ; carry: bit 0, 1 = not read
        ret

; bitof: A = 0-7 -> A = its bit
bitof:  ld b,a
        inc b
        xor a
        scf
.l:     rla
        djnz .l
        ret

; chunks: the entry g_pic in the buffer (g_len bytes) -> its chunk list, as ustart reads one: a stream at a
; time (store page, buffer page, address at slot 6). Its head checked against the picture's directory entry first:
; rows, columns, block pages within its store, map pages, every stream 1 to 8,192 bytes, the lengths adding up to
; the entry. Carry if it does not fit (the store untouched).
chunks: nextreg 0x56,BUF        ; the entry's first page at slot 6 (0xC000)
        ld a,(g_pic)
        call pic_use            ; r_rows, r_cols, r_blk, r_map
        ld ix,0xC000
        ld a,(r_rows)
        cp (ix+0)
        jp nz,.bad
        ld hl,(r_cols)
        ld a,l
        cp (ix+1)
        jp nz,.bad
        ld a,h
        cp (ix+2)
        jp nz,.bad
        ld a,(r_map)            ; block pages: 1 up to the store's (a stage 7, an intro 2)
        ld hl,r_blk
        sub (hl)
        ld c,a
        ld a,(ix+3)
        or a
        jp z,.bad
        cp c
        jr z,.bk
        jp nc,.bad
.bk:    ld (g_nblk),a
        ld b,(ix+4)             ; map pages: 1 up to 3 for a stage, 1 for an intro
        ld a,b
        or a
        jp z,.bad
        ld a,(g_pic)
        cp 4
        ld a,3
        jr c,.mx
        ld a,1
.mx:    cp b
        jp c,.bad
        ld a,(g_nblk)
        add a,b
        ld (g_cnt),a            ; streams
        add a,a
        add a,EHEAD
        ld l,a
        ld h,0
        ld (g_at),hl            ; the first stream's place
        ld a,(r_blk)
        ld (g_dst),a
        ld a,(g_pic)
        cp 4
        ld hl,CL_IN
        jr nc,.cl
        ld hl,CL_ST
.cl:    ld ix,0xC000 + EHEAD    ; the lengths
.s:     ld c,(ix+0)
        ld b,(ix+1)             ; BC = this stream's length: 1 to 8192
        inc ix
        inc ix
        ld a,b
        or c
        jr z,.bad
        ld a,b
        cp 0x20
        jr c,.ln
        jr nz,.bad
        ld a,c
        or a
        jr nz,.bad
.ln:    ld a,(g_dst)            ; the chunk: store page, buffer page, address at slot 6
        ld (hl),a
        inc hl
        ld de,(g_at)
        ld a,d
        rlca
        rlca
        rlca
        and 7
        add a,BUF
        ld (hl),a
        inc hl
        ld (hl),e
        inc hl
        ld a,d
        and 0x1F
        or 0xC0
        ld (hl),a
        inc hl
        ex de,hl
        add hl,bc
        ld (g_at),hl            ; the next stream's place
        ex de,hl
        ld a,(g_dst)            ; the next store page: the block pages, then the map's
        inc a
        ld (g_dst),a
        push hl
        ld hl,r_blk
        sub (hl)
        ld hl,g_nblk
        cp (hl)
        pop hl
        jr nz,.nd
        ld a,(r_map)
        ld (g_dst),a
.nd:    ld a,(g_cnt)
        dec a
        ld (g_cnt),a
        jr nz,.s
        ld (hl),0               ; the list's end
        ld hl,(g_at)            ; the lengths add up to the entry
        ld de,(g_len)
        or a
        sbc hl,de
        jr nz,.bad
        or a
        jp slots_back
.bad:   call slots_back
        scf
        ret

; pal_load: the palette's entry in the buffer (g_len bytes): a count, then two bytes a colour, into Layer 2's first
; palette from index 0 (NR 0x43 kept). Carry, the palette untouched, if the count does not match the entry.
pal_load:
        nextreg 0x56,BUF
        ld hl,0xC000
        ld a,(hl)               ; colours: 1-255, or 0 for 256
        ld c,a
        ld b,0
        or a
        jr nz,.n
        inc b
.n:     push bc
        ex de,hl
        ld h,b
        ld l,c
        add hl,hl
        inc hl                  ; the entry: 1 + 2 a colour
        ld bc,(g_len)
        or a
        sbc hl,bc
        pop bc
        ex de,hl
        jr nz,.bad
        inc hl
        push hl
        push bc
        ld bc,0x243B            ; NR 0x43 kept (1.3 selects palettes there)
        ld a,0x43
        out (c),a
        inc b
        in a,(c)
        ld (t_a),a
        and 0x0F
        or 0x10                 ; Layer 2 first palette, auto-increment
        nextreg 0x43,a
        nextreg 0x40,0
        pop bc
        pop hl
        ld a,b                  ; B:C colours -> B loops of C (256: B 1, C 0)
        or a
        jr z,.p
        ld c,0
.p:     ld b,c
.l:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .l
        ld a,(t_a)
        nextreg 0x43,a
        or a
        jp slots_back
.bad:   call slots_back
        scf
        ret

; ---- render one pixel column: HL = its column in the picture (picture x), C = Layer 2 x;
;      block rows r_r0..r_r1. Uses slots 3 (Layer 2), 4 (blocks), 5 (map).
col:    ld a,c
        ld (c_x),a
        ld a,l
        and 7
        ld (c_px),a
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l                    ; HL = picture column k
        ld de,(r_cols)
        or a
        sbc hl,de
        ret nc                  ; past the picture's end: nothing
        add hl,de
        ld a,(r_map)
        ld b,a
        ld de,(r_cpp)
.dv:    or a
        sbc hl,de
        jr c,.dd
        inc b
        jr .dv
.dd:    add hl,de               ; HL = k mod cpp (< 256)
        ld a,b
        nextreg 0x55,a          ; its map page at slot 5
        ld d,l
        ld a,(r_rb)
        ld e,a
        mul d,e                 ; DE = (k mod cpp) * rows * 2
        ld a,(r_r0)
        add a,a
        add a,e
        ld e,a
        adc a,d
        sub e
        ld d,a                  ; + r0 * 2
        ld ix,0xA000
        add ix,de               ; IX = the map entry of block row r0
        ld a,(r_r1)
        ld b,a
        ld a,(r_r0)
        ld c,a
        ld a,b
        sub c
        inc a
        ld (c_n),a              ; rows to draw
        ld a,c                  ; first line y = ybase + r0 * 8
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,(r_ybase)
        add a,b
        ld b,a                  ; B = y
        rlca
        rlca
        rlca
        and 7
        add a,L2PG
        ld (c_pg),a
        nextreg 0x53,a
        ld a,b
        and 31
        or 0x60
        ld h,a
        ld a,(c_x)
        ld l,a                  ; HL = Layer 2 byte at (x, y)
.row:   ld e,(ix+0)
        ld d,(ix+1)
        inc ix
        inc ix
        ld a,e                  ; page = r_blk + id >> 7
        rlca
        and 1
        ld c,a
        ld a,d
        add a,a
        or c
        ld c,a
        ld a,(r_blk)
        add a,c
        nextreg 0x54,a
        ld a,e                  ; address = 0x8000 + (id AND 127) * 64 + px
        and 0x7C
        rrca
        rrca
        or 0x80
        ld d,a
        ld a,e
        rrca
        rrca
        and 0xC0
        ld e,a
        ld a,(c_px)
        or e
        ld e,a
        REPT 7
        ld a,(de)
        ld (hl),a
        inc h
        ld a,e
        add a,8
        ld e,a
        ENDR
        ld a,(de)
        ld (hl),a
        inc h
        ld a,h
        cp 0x80
        jr nz,.same
        ld h,0x60
        ld a,(c_pg)
        inc a
        ld (c_pg),a
        nextreg 0x53,a
.same:  ld a,(c_n)
        dec a
        ld (c_n),a
        jr nz,.row
        ret

; all block rows of the current picture
rows_all:
        xor a
        ld (r_r0),a
        ld a,(r_rows)
        dec a
        ld (r_r1),a
        ret

; ---- the stage view at FFB1 = DE into Layer 2: world x wx0+16 .. wx0+239 (screen x 16-239) -------------------
view:   call undo_clear
        call rows_all
        ld hl,(v_wx0)
        ld bc,16
        add hl,bc
        ld a,l                  ; world x of screen x 16 on a block's edge (the stage's start): whole blocks
        and 7
        jr nz,.cols
        ld a,(v_scr)
        add a,16
        ld c,a
        ld b,28
        jp blocks
.cols:  ld b,224
.v:     push bc
        push hl
        ld a,(v_scr)            ; Layer 2 x = (screen x + scroll) AND 255
        add a,16
        add a,224
        sub b
        ld c,a
        call col
        pop hl
        pop bc
        inc hl
        djnz .v
        ret

; ---- B map columns of the current picture from picture x HL (a multiple of 8) to Layer 2 x C (a multiple of 8),
;      all block rows, a block at a time (LDI): about 1.2K T a block against 3.3K by columns
blocks: push bc
        push hl
        call blkcol
        pop hl
        ld bc,8
        add hl,bc
        pop bc
        ld a,c
        add a,8
        ld c,a
        djnz blocks
        ret
blkcol: ld a,c
        ld (c_x),a
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l                    ; HL = picture column k
        ld de,(r_cols)
        or a
        sbc hl,de
        ret nc
        add hl,de
        ld a,(r_map)
        ld b,a
        ld de,(r_cpp)
.dv:    or a
        sbc hl,de
        jr c,.dd
        inc b
        jr .dv
.dd:    add hl,de
        ld a,b
        nextreg 0x55,a
        ld d,l
        ld a,(r_rb)
        ld e,a
        mul d,e
        ld ix,0xA000
        add ix,de               ; IX = the column's first map entry
        ld a,(r_rows)
        ld (c_n),a
        ld a,(r_ybase)
        ld b,a                  ; B = y
        rlca
        rlca
        rlca
        and 7
        add a,L2PG
        ld (c_pg),a
        nextreg 0x53,a
        ld a,b
        and 31
        or 0x60
        ld d,a
        ld a,(c_x)
        ld e,a                  ; DE = Layer 2 byte at (x, y)
.row:   ld l,(ix+0)
        ld h,(ix+1)
        inc ix
        inc ix
        ld a,l                  ; page = r_blk + id >> 7
        rlca
        and 1
        ld c,a
        ld a,h
        add a,a
        or c
        ld c,a
        ld a,(r_blk)
        add a,c
        nextreg 0x54,a
        ld a,l                  ; address = 0x8000 + (id AND 127) * 64
        and 0x7C
        rrca
        rrca
        or 0x80
        ld h,a
        ld a,l
        rrca
        rrca
        and 0xC0
        ld l,a
        ld bc,64
        REPT 8
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ldi
        ld a,e                  ; back to the block's left edge, one line down (LDI carried into D at x 248)
        sub 8
        ld e,a
        cp 0xF8
        jr z,$+3
        inc d
        ENDR
        ld a,d
        cp 0x80
        jr nz,.same
        ld d,0x60
        ld a,(c_pg)
        inc a
        ld (c_pg),a
        nextreg 0x53,a
.same:  ld a,(c_n)
        dec a
        ld (c_n),a
        jp nz,.row
        ret

; the intro's block columns v_icol .. the column revealed now (t_b; all 32 from column 29), its picture current
icols:  ld a,(v_ipic)
        call pic_use
        ld a,(t_b)
        cp 29
        jr c,.t
        ld a,31
.t:     inc a                   ; A = the first column not to draw
        ld hl,v_icol
        sub (hl)
        ret c
        ret z
        ld b,a
        ld a,(hl)
        add a,b
        ld (hl),a               ; drawn up to here after this
        sub b                   ; the first column to draw
        add a,a
        add a,a
        add a,a
        ld c,a                  ; its Layer 2 x
        ld l,a
        ld h,0                  ; its picture x
        jp blocks

undo_clear:
        ld hl,UNDO
        ld (v_undo),hl
        ret
undo_map:
        nextreg 0x54,UNDOPG
        nextreg 0x55,UNDOPG + 1
        ret

; v_wx0 and v_scr from FFB1
scroll_of:
        ld hl,(FFB1)
        ld bc,112
        or a
        sbc hl,bc
        add hl,hl
        ld bc,-16
        add hl,bc
        ld (v_wx0),hl
        ld a,l
        ld (v_scr),a
        ret

; ---- A38C: before the blit ----------------------------------------------------------------------------------
p_pre:  HOOK_IN
        call play
        ld hl,x_pre
        jp hook_exit

play:   ld hl,(FFB1)
        ld bc,112
        or a
        sbc hl,bc
        jp c,l2_off             ; not play (FFB1 below 112)
        call stage_in
        jp c,l2_off             ; no picture for this stage: the game's own scenery
        call scroll_of
        xor a                   ; an AB60 rectangle left from an update before is stale
        ld (v_snap),a
        ld a,(v_mode)
        cp 2
        jr c,.full
        ld hl,(FFB1)
        ld de,(v_last)
        or a
        sbc hl,de
        jr z,.same
        dec hl
        ld a,h
        or l
        jr nz,.full
        call restore            ; one step on: the opened pixels back, then the two new columns
        ld hl,(v_wx0)
        ld bc,238
        add hl,bc
        push hl
        ld a,(v_scr)
        add a,238
        ld c,a
        call rows_all
        call col
        pop hl
        inc hl
        ld a,(v_scr)
        add a,239
        ld c,a
        call col
        jr .shown
.same:  call restore
        jr .shown
.full:  call view
.shown: ld hl,(FFB1)
        ld (v_last),hl
        call park
        ld a,3
        ld (v_mode),a
        ld a,(v_scr)
        nextreg 0x16,a
        ld bc,16 * 256 + 239
        ld de,32 * 256 + 175
        call l2_clip
        nextreg 0x69,0x80
        ret

; the stage's store complete (any chunks left unpacked now), the stage picture current -> NC; carry: the stage has
; no picture (no pack, or the pack cannot give it), Layer 2 to stay off
stage_in:
        ld a,(FFDF)
        and 3
        ld c,a
        ld a,(v_stage)
        cp c
        jr z,.u
        ld a,(v_upic)
        cp c
        jr z,.f
        ld a,c
        push bc
        call fetch
        pop bc
        ret c
        ld a,c
        call ustart
.f:     ld b,255
        call ustep
        ld hl,0xFFFF            ; a new store: the next view is drawn whole
        ld (v_last),hl
.u:     ld a,(FFDF)
        and 3
        call pic_use
        or a
        ret

; ---- AB60's opened pixels put back (UNDO, last first) ------------------------------------------------------------
restore:
        call undo_map
        ld hl,(v_undo)
.r:     ld a,l
        cp UNDO & 255
        jr nz,.e
        ld a,h
        cp UNDO >> 8
        jr z,.d
.e:     dec hl
        ld b,(hl)               ; the painted value
        dec hl
        ld e,(hl)
        dec hl
        ld d,(hl)               ; its Layer 2 address
        dec hl
        ld a,(hl)               ; its page
        nextreg 0x53,a
        ld a,b
        ld (de),a
        jr .r
.d:     ld (v_undo),hl
        ret

; screen address of line E, column D -> HL
scr_at: ld a,e
        and 7
        or 0x40
        ld h,a
        ld a,e
        rrca
        rrca
        rrca
        and 0x18
        or h
        ld h,a
        ld a,e
        rlca
        rlca
        and 0xE0
        or d
        ld l,a
        ret

; ---- AEC6 / B061 / B404 CALL AB60 (HL = the object: x, y new; x, y old): the screen around it kept ------------
p_shot: HOOK_IN
        ld a,(v_mode)
        cp 3
        jr nz,.x
        ld e,(hl)               ; x new
        inc hl
        ld d,(hl)               ; y new
        inc hl
        ld c,(hl)               ; x old
        inc hl
        ld b,(hl)               ; y old
        ld a,e                  ; columns min(x) / 8 - 1 .. max(x) / 8 + 5
        cp c
        jr c,.a
        ld a,c
.a:     rrca
        rrca
        rrca
        and 31
        dec a
        jp p,.a1
        xor a
.a1:    ld (v_c0),a
        ld a,e
        cp c
        jr nc,.b
        ld a,c
.b:     rrca
        rrca
        rrca
        and 31
        add a,8                 ; AB60 draws up to 7 bytes wide (the stage-end truck: 56 px)
        cp 32
        jr c,.b1
        ld a,31
.b1:    ld (v_c1),a
        ld a,d                  ; lines min(y) .. max(y) + 33
        cp b
        jr c,.y
        ld a,b
.y:     ld (v_y0),a
        ld a,d
        cp b
        jr nc,.z
        ld a,b
.z:     ld c,a                  ; + 2 x the line pairs AB60 draws (its counts at AC0C / AC90, set by the callers)
        ld a,(0xAC0C)
        ld b,a
        ld a,(0xAC90)
        cp b
        jr nc,.z2
        ld a,b
.z2:    add a,a
        jr c,.z0
        inc a
        add a,c
        jr c,.z0
        cp 192
        jr c,.z1
.z0:    ld a,191
.z1:    ld (v_y1),a
        ld a,(v_y0)
        cp 192
        jr nc,.x
        call rect_size
        jr c,.x                 ; too big for SNAP: nothing kept
        ld de,SNAP
        call rect_copy
        ld a,1
        ld (v_snap),a
.x:     ld hl,x_shot
        jp hook_exit

; bytes in the rectangle -> carry set if more than 512
rect_size:
        ld a,(v_c0)
        ld b,a
        ld a,(v_c1)
        sub b
        inc a
        ld d,a
        ld a,(v_y0)
        ld b,a
        ld a,(v_y1)
        sub b
        inc a
        ld e,a
        mul d,e
        ld hl,512
        or a
        sbc hl,de
        ret


; the rectangle's screen bytes, line by line, to DE
rect_copy:
        ld a,(v_y0)
        ld (t_a),a
.l:     push de
        ld a,(t_a)
        ld e,a
        ld a,(v_c0)
        ld d,a
        call scr_at
        pop de
        ld a,(v_c0)
        ld b,a
        ld a,(v_c1)
        sub b
        inc a
        ld c,a
        ld b,0
        ldir
        ld a,(t_a)
        ld hl,v_y1
        cp (hl)
        ret z
        inc a
        ld (t_a),a
        jr .l

; open (Layer 2 index 0) the set bits of A: screen byte column t_b, line t_a, inside the play window; with v_rec
; each pixel's painted value goes to UNDO first (no room: the pixel stays painted)
open_bits:
        push hl
        push bc
        push de
        ld c,a
        ld a,(t_a)
        cp 32
        jr c,.x
        cp 176
        jr nc,.x
        ld e,a
        rlca
        rlca
        rlca
        and 7
        add a,L2PG
        ld d,a                  ; D = the line's Layer 2 page
        nextreg 0x53,a
        ld a,e
        and 31
        or 0x60
        ld h,a
        ld a,(t_b)
        add a,a
        add a,a
        add a,a
        ld b,a                  ; B = screen x
        ld e,8
.b:     sla c
        jr nc,.n
        ld a,b
        cp 16
        jr c,.n
        cp 240
        jr nc,.n
        ld a,(v_scr)
        add a,b
        ld l,a
        ld a,(v_rec)
        or a
        jr nz,.rec
        ld (hl),0
.n:     inc b
        dec e
        jr nz,.b
.x:     pop de
        pop bc
        pop hl
        ret
.rec:   push bc
        push de
        ld b,(hl)               ; the painted value
        ld c,d                  ; its page
        ex de,hl                ; DE = its address
        ld hl,(v_undo)
        ld a,h
        cp UNDO_END >> 8
        jr nc,.full
        ld (hl),c
        inc hl
        ld (hl),d
        inc hl
        ld (hl),e
        inc hl
        ld (hl),b
        inc hl
        ld (v_undo),hl
        ex de,hl
        ld (hl),0
        jr .r
.full:  ex de,hl
.r:     pop de
        pop bc
        jr .n

; ---- AC8A / AD03 (AB60's exits: LD SP,(A13C) / RET): what the plot changed opened --------------------------
p_shend:
        ld sp,(A13C)
        HOOK_IN
        ld a,(v_snap)
        or a
        jr z,.x
        xor a
        ld (v_snap),a
        inc a
        ld (v_rec),a
        call undo_map
        ld a,(v_y0)
        ld (t_a),a
        ld ix,SNAP
.l:     ld a,(t_a)
        ld e,a
        ld a,(v_c0)
        ld d,a
        ld (t_b),a
        call scr_at
.c:     ld a,(ix+0)
        xor (hl)
        call nz,open_bits
        inc hl
        inc ix
        ld a,(t_b)
        ld b,a
        ld a,(v_c1)
        cp b
        jr z,.ln
        inc b
        ld a,b
        ld (t_b),a
        jr .c
.ln:    ld a,(t_a)
        ld b,a
        ld a,(v_y1)
        cp b
        jr z,.d
        inc b
        ld a,b
        ld (t_a),a
        jr .l
.d:
.x:     ld hl,x_ret
        jp hook_exit

; ---- 6416 / 6425 CALL 6436 (the printer's attribute, HL = the cell): a cell printed in the window during play
;      is opened until the next full redraw (GAME OVER)
p_txt:  HOOK_IN
        ld a,(v_mode)
        cp 3
        jr nz,.x
        ld a,h                  ; the printer also prints into RAM (0x67E1..): the screen's bitmap only
        cp 0x40
        jr c,.x
        cp 0x58
        jr nc,.x
        ld a,l
        and 31
        cp 2
        jr c,.x
        cp 30
        jr nc,.x
        ld (t_b),a
        ld a,l
        rlca
        rlca
        rlca
        and 7
        ld c,a
        ld a,h
        and 0x18
        or c
        cp 4
        jr c,.x
        cp 22
        jr nc,.x
        add a,a
        add a,a
        add a,a
        ld (t_a),a
        xor a
        ld (v_rec),a
        ld b,8
.y:     ld a,0xFF
        call open_bits
        ld hl,t_a
        inc (hl)
        djnz .y
.x:     ld hl,x_txt
        jp hook_exit

; ---- 64EF (both screen wipes: LD (HL),L / LDIR / EXX / RET): Layer 2 off, then the wipe itself ------------------
p_wipe: HOOK_IN
        call l2_off
        xor a
        ld (v_mode),a
        ld (v_snap),a
        call undo_clear
        ld hl,w_tail
        jp hook_exit
w_tail: ld (hl),l               ; the game's own wipe, its registers back
        ldir
        exx
        jp x_ret

; ---- 6644 CALL 6652 (the column reveal: the intro's wall with FFB1 = 0, the stage's first view with 112) ---------
p_col:  HOOK_IN
        ld hl,(COLPTR)
        inc hl
        ld a,l
        and 31
        ld (t_b),a              ; the column 6652 reveals now
        ld hl,(FFB1)
        ld a,h
        or l
        jp nz,.play
        ld a,(v_mode)
        cp 1
        jr z,.more
        ld a,(FFDF)             ; the intro: its picture unpacked (kept for a restart), drawn by whole block columns
        and 3                   ; as the game reveals its own, revealed by the clip
        add a,4
        ld hl,v_ipic
        cp (hl)
        jr z,.have
        push af
        call fetch              ; its entry from the pack
        jr nc,.got
        pop af
        call l2_off             ; none: the game's own intro; its stage's store still made a column at a time
        ld a,1
        ld (v_bare),a
        ld (v_mode),a
        jp .x
.got:   pop af
        ld (v_ipic),a
        call ustart
        ld b,255
        call ustep
.have:  ld a,(v_ipic)
        call pic_use
        call undo_clear
        xor a
        ld (v_icol),a
        nextreg 0x16,0
        xor a
        ld (v_bare),a
        inc a
        ld (v_mode),a
        call icols
        jr .ic                  ; the stage's store from the next column on
.more:  ld a,(v_bare)
        or a
        jr z,.pic
        call col_stage          ; the game's own intro: only the stage's store, Layer 2 stays off
        jr .x
.pic:   call icols
        call col_stage
.ic:    ld a,(t_b)
        cp 29                   ; the reveal ends at column 29: the painted frame's right edge shows with it
        ld c,255
        jr nc,.ie
        add a,a
        add a,a
        add a,a
        add a,7
        ld c,a
.ie:
        ld b,0
        ld de,0 * 256 + 191
        call l2_clip
        nextreg 0x69,0x80
        jr .x
.play:  ld a,(v_mode)
        cp 2
        jr z,.pc
        call stage_in
        jr c,.off               ; no picture for this stage: the game's own scenery
        call scroll_of
        call view
        ld hl,(FFB1)
        ld (v_last),hl
        ld a,2
        ld (v_mode),a
        ld a,(v_scr)
        nextreg 0x16,a
.pc:    ld a,(t_b)
        add a,a
        add a,a
        add a,a
        add a,7
        ld c,a
        ld b,16
        ld de,32 * 256 + 175
        call l2_clip
        nextreg 0x69,0x80
        jr .x
.off:   call l2_off
.x:     ld hl,x_col
        jp hook_exit

; col_stage: an intro column's share of its stage's store: the stage's entry read from the pack at the first, then
; a page of it unpacked a column (none for the stage: it plays with the game's own scenery)
col_stage:
        ld a,(FFDF)
        and 3
        ld c,a
        ld a,(v_stage)
        cp c
        ret z
        ld a,(v_upic)
        cp c
        jr z,.one
        ld a,c
        push bc
        call fetch
        pop bc
        ret c
        ld a,c
        call ustart
.one:   ld b,1
        jp ustep

; ---- stage 1's end (FFB1 960): the truck AF12 parks in the buffer (0x831B, 40 lines x 3 bytes) opened where it
;      differs from the original ground (PARKREF)
park:   ld a,(FFDF)
        and 3
        ret nz
        ld hl,(FFB1)
        ld bc,960
        or a
        sbc hl,bc
        ret nz
        nextreg 0x54,G4
        xor a
        ld (v_rec),a
        ld hl,0x831B
        ld ix,PARKREF
        ld a,128
        ld (t_a),a
        ld b,40
.l:     push bc
        push hl
        ld a,27
        ld (t_b),a
        ld b,3
.c:     ld a,(ix+0)
        xor (hl)
        call nz,open_bits
        inc hl
        inc ix
        push hl
        ld hl,t_b
        inc (hl)
        pop hl
        djnz .c
        pop hl
        ld bc,32
        add hl,bc
        ld a,(t_a)
        inc a
        ld (t_a),a
        pop bc
        djnz .l
        ret

; ZX0 "standard" decoder, v2 format, by Einar Saukas and Urusergi (BSD-3-Clause,
; https://github.com/einar-saukas/ZX0). HL = packed data, DE = where to unpack it.
dzx0:   ld bc,0xFFFF
        push bc
        inc bc
        ld a,0x80
.lit:   call .elias
        ldir
        add a,a
        jr c,.new
        call .elias
.copy:  ex (sp),hl
        push hl
        add hl,de
        ldir
        pop hl
        ex (sp),hl
        add a,a
        jr nc,.lit
.new:   pop bc
        ld c,0xFE
        call .loop
        inc c
        ret z
        ld b,c
        ld c,(hl)
        inc hl
        rr b
        rr c
        push bc
        ld bc,1
        call nc,.back
        inc bc
        jr .copy
.elias: inc c
.loop:  add a,a
        jr nz,.skip
        ld a,(hl)
        inc hl
        rla
.skip:  ret c
.back:  add a,a
        rl c
        rl b
        jr .loop

page_code_end:
        ASSERT page_code_end <= SNAP

; ============================================================================================================
; Page 40 (READER) at slot 7: the picture pack's reader (lib/nxb_reader.asm), its path at offset 1024 (INF1
; pack_path=20:1024), and this game's job for it.
        ORG 0xE000
reader_start:
NXB_MAXE  EQU 16
NXB_BUF   EQU BUF
NXB_STACK EQU 0x0000           ; the top of this page: the stack grows down from 0xFFFF
        INCLUDE "lib/nxb_reader.asm"
gb_ok:  db 1                    ; the job's result: 0 read and passed, 1 not
gb_len: dw 0                    ; the entry's length
; nxb_job (nxb_run calls it): D = the entry's kind, E = its number -> the entry in the buffer, gb_ok and gb_len
nxb_job:
        ld a,1
        ld (gb_ok),a
        ld c,e
        ld b,0
        ld l,d
        ld h,0
        call nxb_find
        ret c
        ld de,1
        call nxb_load
        ret c
        ld hl,(nxb_ent+8)
        ld (gb_len),hl
        xor a
        ld (gb_ok),a
        ret
reader_code_end:
        ASSERT reader_code_end <= 0xFE00     ; 512 bytes at the top for the reader's stack

        SAVEBIN "gbp_rom.bin",rom_start,rom_end-rom_start
        SAVEBIN "gbp_page.bin",page_start,page_code_end-page_start
        SAVEBIN "gbp_reader.bin",reader_start,reader_code_end-reader_start
