; Rod-Land, "Painted scenery": the four bosses on Layer 2 (page PAINTPG). Two pictures take turns, a third, LM, keeps the scene without them. The
; hidden one gets, line by line, what stands between the boss's dots from LM and the boss's dots from its picture, over the columns of the box
; that stands there and of the new one: nothing is drawn twice, and nothing where a box has not changed.

; the pictures a boss's lines are drawn from take slots 2 (the hidden picture), 3 (LM) and 5 (the boss's own)
p_boss: ld ix,SITE_LOCAL_REC_BOSS
        ld a,(ix+3)                             ; pairs of lines the game shows of it
        inc a
        add a,a
        ld (B_LIM),a
        ld b,(ix+2)
        ld c,(ix+0)
        ld e,(ix+1)
        call p_new
        call p_hidden
        call p_box
.done:  ld a,1
        ld (V_DREW),a
        ret

p_crocs: ld ix,SITE_LOCAL_REC_CROCS
        ld hl,B_REC
        ld b,6
.r:     ld a,(ix+2)
        ld (hl),a
        inc hl
        ld a,(ix+0)
        ld (hl),a
        inc hl
        ld a,(ix+1)
        ld (hl),a
        inc hl
        ld de,12
        add ix,de
        djnz .r
        ld a,255
        ld (B_LIM),a
        call p_hidden
        ld b,6
        ld de,B_REC
.c:     push bc
        push hl
        push de
        ex de,hl
        ld b,(hl)
        inc hl
        ld c,(hl)
        inc hl
        ld e,(hl)
        call p_new
        pop de
        add de,3
        pop hl
        push hl
        push de
        call p_box
        pop de
        pop hl
        add hl,6
        pop bc
        djnz .c
        jr p_boss.done

; no boss this time: what stands on the hidden picture goes
p_none: ld a,(SITE_LOCAL_DATA_SCENE_NUMBER)
        cp 3
        ret z
        call p_new.none
        call p_hidden
        ld a,(hl)
        inc a
        ret z
        call p_box
        jr p_boss.done

; -> HL = the hidden picture's boxes, B_HID = its first page
p_hidden: ld a,(V_BUF)
        or a
        ld a,LB
        ld hl,B_STATE + 36
        jr z,.h
        ld a,LA
        ld hl,B_STATE
.h:     ld (B_HID),a
        ret

; B = a picture, C = its line + 32, E = its column / 2 -> B_NEW. Slot 3: TAB
p_new:  ld a,b
        ld (B_NEW),a
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,T_BOSS + 2
        ld a,(hl)
        ld (B_NEW + 2),a
        inc hl
        ld d,(hl)
        inc hl
        ld a,e
        and 0xFC
        add a,a
        add a,(hl)
        ld (B_NEW + 1),a
        ld a,(B_LIM)
        cp d
        jr nc,.l
        ld d,a
.l:     inc hl
        ld a,c
        add a,(hl)
        ld e,0
        sub 32
        jr nc,.in
        neg                                     ; so many lines above the screen
        cp d
        jr nc,.none
        ld e,a
        ld a,d
        sub e
        ld d,a
        xor a
.in:    cp LINES
        jr nc,.none
        ld (B_NEW + 3),a
        add a,d
        jr c,.c
        cp LINES + 1
        jr c,.k
.c:     ld a,LINES
.k:     ld (B_NEW + 4),a
        ld a,e
        ld (B_NEW + 5),a
        ret
.none:  ld hl,p_nobox
        ld de,B_NEW
        ld bc,6
        ldir
        ret
p_nobox: DB 255, 0, 0, 255, 0, 0

B_O:    DS 6                                    ; the box that stands there
B_COLS: DS 8                                    ; first and last column: -, of the new box's lines, of the old one's, of both's
B_Y:    DB 0
B_END:  DB 0
B_PG:   DB 0
B_D:    DB 0
B_LAST: DB 0

; HL = the state of a box on the hidden picture: B_NEW in its place
p_box:  ld (B_OLD),hl
        ld de,B_NEW
        ld b,6
.s:     ld a,(de)
        cp (hl)
        jr nz,.diff
        inc hl
        inc de
        djnz .s
        ret
.diff:  ld hl,(B_OLD)
        push hl
        ld de,B_O
        ld bc,6
        ldir
        pop de
        ld hl,B_NEW
        ld bc,6
        ldir
        ld a,(B_NEW + 3)
        ld hl,B_O + 3
        cp (hl)
        jr c,.v0
        ld a,(hl)
.v0:    ld (B_Y),a
        inc hl
        ld a,(B_NEW + 4)
        cp (hl)
        jr nc,.v1
        ld a,(hl)
.v1:    ld (B_END),a
        ; the columns
        ld a,(B_NEW + 1)
        ld d,a
        ld hl,B_NEW + 2
        add a,(hl)
        dec a
        ld e,a
        ld (B_COLS + 2),de                      ; E the last one: at + 2
        ld a,(B_O + 1)
        ld b,a
        ld hl,B_O + 2
        add a,(hl)
        dec a
        ld c,a
        ld (B_COLS + 4),bc
        ld a,b
        cp d
        jr c,.a
        ld a,d
.a:     ld b,a
        ld a,c
        cp e
        jr nc,.z
        ld a,e
.z:     ld c,a
        ld (B_COLS + 6),bc
        ; the new one's lines
        ld a,(B_NEW)
        inc a
        jr z,.line
        dec a
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,T_BOSS
        ld a,(hl)
        ld (B_PG),a
        nextreg 0x55,a
        inc hl
        ld a,(hl)
        or 0xA0                                 ; not-address: where slot 5 stands
        exx
        ld h,a
        ld l,0
        exx
        ld a,(B_NEW + 5)
        or a
        jr z,.line
        ld b,a
.skip:  exx
.sk:    ld a,(hl)
        inc hl
        inc a
        jr nz,.sn
        call .page
        jr .sk
.sn:    dec a
        jr z,.s0
        ld b,a
.sr:    inc hl
        ld a,(hl)
        inc hl
        add hl,a
        djnz .sr
.s0:    exx
        djnz .skip

.line:  ld a,(B_Y)
        ld c,a
        ld hl,B_END
        cp (hl)
        jp nc,.end
        ld b,0
        ld hl,B_NEW + 3
        cp (hl)
        jr c,.n0
        inc hl
        cp (hl)
        jr nc,.n0
        inc b
.n0:    ld hl,B_O + 3
        cp (hl)
        jr c,.o0
        inc hl
        cp (hl)
        jr nc,.o0
        set 1,b
.o0:    ld a,b
        add a,a
        jr z,.next
        ld hl,B_COLS
        add hl,a
        ld a,(hl)
        ld (B_LAST),a
        inc hl
        ld e,(hl)
        ld a,c
        and 0xE0
        rlca
        rlca
        rlca
        ld l,a
        ld a,(B_HID)
        add a,l
        nextreg 0x52,a
        ld a,LM
        add a,l
        nextreg 0x53,a
        ld a,c
        and 0x1F
        or 0x40                                 ; not-address: slot 2
        ld d,a
        ld (B_D),a
        xor a
        bit 0,b
        jr z,.r0
.cnt:   exx
        ld a,(hl)
        inc hl
        inc a
        call z,.page
        jr z,.cnt2
        exx
        dec a
.r0:    ld ixl,a
        or a
        jr z,.tail
.run:   exx
        ld a,(hl)                               ; its first column in the box
        inc hl
        exx
        ld hl,B_NEW + 1
        add a,(hl)
        sub e                                   ; what stands before it comes from LM
        jr z,.nogap
        ld h,d
        set 5,h                                 ; slot 3
        ld l,e
        call p_copy
.nogap: exx
        ld a,(hl)
        inc hl
        push hl
        exx
        pop hl
        call p_copy
        push hl
        exx
        pop hl
        exx
        dec ixl
        jr nz,.run
.tail:  ld a,(B_D)
        cp d
        jr nz,.next                             ; it went to the screen's last column
        ld a,(B_LAST)
        sub e
        jr c,.next
        inc a
        ld h,d
        set 5,h
        ld l,e
        call p_copy
.next:  ld hl,B_Y
        inc (hl)
        jp .line
.cnt2:  exx
        jr .cnt
.end:   nextreg 0x52,WORK
        nextreg 0x53,TAB
        nextreg 0x55,5                          ; not-address: bank 2's upper page
        ret
; the alternate HL to the next page of the picture. Z
.page:  ld a,(B_PG)
        inc a
        ld (B_PG),a
        nextreg 0x55,a
        ld hl,0xA000                            ; not-address: where slot 5 stands
        xor a
        ret

; A dots (0: 256) from HL to DE. AF, BC lost
p_copy: ld c,a
        ld b,0
        or a
        jr nz,.k
        inc b
.k:     push hl
        ld hl,.end
        or a
        sbc hl,bc
        sbc hl,bc
        ex (sp),hl
        ret
        DUP 256
        ldi
        EDUP
.end:   ret
