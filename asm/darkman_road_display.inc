render_lists:
        ld a,$c3
        ld ($ad34),a
        ld hl,wipe_row
        ld ($ad35),hl
        ld a,10
        ld ($ad29),a
        call dashboard
        nextreg $50,158
        ld a,($8e95)
        cp $d5
        ld a,0
        ld hl,$600
        jr z,.page
        ld a,64
        ld hl,$800
.page:  ld (r_half),a
        ld (r_cursor),hl
        ; Projectile was painted first. Zero in the pointer's high byte means
        ; its masked painter did not run on this draw.
        ld a,($2d07)
        or a
        jr z,.car
        ld a,($2d06)
        sub $13
        rrca
        rrca
        rrca
        rrca
        rrca
        and 7
        add a,$60
        ld h,a
        nextreg $53,167
        ld a,(r_half)
        add a,12
        ld de,256
        call upload_pose
        ld hl,($2d04)
        ld (r_yx),hl
        ld a,l
        sub 17
        cp 159
        jr nc,.car
        ld a,h
        call one_tile
.car:   ld a,($2d02)
        ld c,a
        rrca
        rrca
        rrca
        and 3
        add a,162
        nextreg $53,a
        ld a,c
        and 7
        add a,a
        add a,a
        add a,$60
        ld h,a
        ld a,(r_half)
        ld de,768
        call upload_pose
        ld a,($2d01)
        add a,a
        add a,a
        add a,a
        ld h,a
        ld a,($2d00)
        ld l,a
        call large_actor
        ld a,($2d0b)
        or a
        jp z,.publish
        ld hl,($2d0a)
        ld de,$a59e
        or a
        sbc hl,de
        ld de,132
        ld c,$60
.phase: ld a,h
        or l
        jr z,.blast
        sbc hl,de
        jp c,.publish
        inc c
        inc c
        inc c
        inc c
        jr .phase
.blast: ld h,c
        nextreg $53,166
        ld de,768
        ld a,(r_half)
        add a,6
        call upload_pose
        ld a,($8d8d)
        and $f8
        ld ($2d09),a
        MACRO part dx,dy
        ld a,($2d09)
        add a,dx & 255
        ld h,a
        ld a,($8d8b)
        add a,dy & 255
        ld l,a
        call large_actor
        ENDM
        part 16,16
        part 8,-8
        part -16,16
        part -8,-8
        part 0,24
.publish:
        nextreg $53,11
        xor a
        ld ($2d07),a
        ld ($2d0b),a
        ld a,(r_half)
        or a
        ld de,$600
        ld bc,$412
        jr z,.count
        ld de,$800
        inc bc
.count: ld hl,(r_cursor)
        or a
        sbc hl,de
        ; 5*n, at most 185. Multiplication by 205 modulo 256 divides by five.
        ld a,l
        push de
        ld e,205
        ld d,a
        mul d,e
        ld a,e
        pop hl
        ld (bc),a
        call r_commit
        nextreg $50,255
        ret
r_half EQU $2d30
r_cursor EQU $2d31
r_yx EQU $2d33
r_pat EQU $2d35
r_first EQU $2d36
upload_pose:
        ld (r_first),a
        ld (r_pat),a
        ; Pattern halves have independent contents on the two display pages.
        ; Address high byte and atlas page together identify each source.
        push af
        push de
        ld e,a
        ld d,0
        ld bc,$2e00
        ex de,hl
        add hl,bc
        ld bc,$243b
        ld a,$53
        out (c),a
        inc b
        in a,(c)
        cp (hl)
        ld (hl),a
        inc hl
        ld a,d
        jr nz,.miss
        cp (hl)
        jr nz,.miss
        pop de
        pop af
        ret
.miss:  ld (hl),a
        ex de,hl
        pop de
        pop af
        srl a
        ld bc,$303b
        out (c),a
        ld l,0
        ld (dma_src),hl
        ld (dma_len),de
        ld hl,pose_dma
        ld bc,(pose_dma_end-pose_dma)*256+$6b
        otir
        ret
pose_dma:
        db $83,$c3,$7d
dma_src: dw 0
dma_len: dw 0
        db $54,2,$68,2,$ad,$5b,0,$82,$cf,$87
pose_dma_end:
large_actor:
        ld (r_yx),hl
        ld a,(r_first)
        ld (r_pat),a
        ld b,3
.row:   ld a,(r_yx)
        cp 176
        ret nc
        cp 17
        jr c,.skip
        ld a,(r_yx+1)
        call one_tile
        ld a,(r_yx+1)
        add a,16
        call one_tile
        jr .advance
.skip:  ld a,(r_pat)
        add a,2
        ld (r_pat),a
.advance:
        ld a,(r_yx)
        add a,16
        ld (r_yx),a
        djnz .row
        ret
one_tile:
        ld hl,(r_cursor)
        add a,32
        ld (hl),a
        inc hl
        ld a,(r_yx)
        ld (hl),a
        inc hl
        ld a,0
        rla
        ld (hl),a
        inc hl
        ld a,(r_pat)
        srl a
        or $c0
        ld (hl),a
        inc hl
        ld a,(r_pat)
        and 1
        rrca
        rrca
        or $80
        ld (hl),a
        inc hl
        ld (r_cursor),hl
        ld hl,r_pat
        inc (hl)
        ret

; Standard road layouts keep the dashboard above the actors. Switch the
; horizontal clip inside the dashboard, where no figure pixel is visible.
r_mode EQU $2d83
dashboard:
        ld a,($2d02)
        cp 27
        ld a,1
        jr c,.mode
        inc a
.mode:  ld hl,r_mode
        cp (hl)
        ret z
        ld (hl),a
        nextreg $62,0
        nextreg $1c,2
        nextreg $19,24
        nextreg $19,231
        nextreg $15,1
        cp 2
        ret z
        nextreg $61,0
        ld bc,$243b
        ld a,$60
        out (c),a
        ld hl,dash_data
        ld bc,$253b
        ld e,(dash_end-dash_data)/8
.loop:  DUP 8
        ld a,(hl)
        out (c),a
        inc hl
        EDUP
        dec e
        jr nz,.loop
        DUP 2
        ld a,(hl)
        out (c),a
        inc hl
        EDUP
        nextreg $62,$c0
        ret
r_commit:
        ld e,a
        ld bc,$303b
        xor a
        out (c),a
        ld a,e
        or a
        jp z,hlib_commit.nb
        ld d,a
        ld c,$57
.list:  DUP 5
        outi
        EDUP
        dec d
        jr nz,.list
        jp hlib_commit.nb
