; Private workspace in MMU page 122. Page 5 and 7 retain separate
; descriptions and physical pattern slots between native display changes.
old_sp EQU $450
r_start EQU $452
dirty EQU $454
first_pair EQU $455
cache_misses EQU $456
new_anchor EQU $457
right_visible EQU $200
pattern_cache EQU $300
figures EQU $500
saved5 EQU $600
saved7 EQU $700
caller_slots EQU $800
visibility EQU $900
short_tail EQU $a00
tall_visible EQU $b00
attrs EQU $c00

        ORG $1000
dma_code:
draw_page:
        ld a,($b92c)           ; 0 displays screen 5 on the coming flip
        and 1
        ld d,a
        rrca
        rrca
        rrca
        ld (first_pair),a      ; half of the 64 pattern pairs
        add a,a
        ld (new_anchor),a
        ld a,d
        add a,HIGH saved5
        ld d,a
        ld e,0
        ld a,(dirty)
        neg
        sbc a,a                ; FF for a freshly painted page
        ld h,a
        ld a,d
        xor HIGH figures
        and h
        xor d                  ; figures if dirty, else the saved page itself
        ld h,a
        ld l,e
        ld bc,64
        ldir
        ld e,0
        push de
        pop ix                 ; fixed descriptors, four bytes per actor
        ld hl,figures
        ld de,figures+1
        ld bc,63
        xor a
        ld (hl),a
        ld (dirty),a
        ld (cache_misses),a
        ldir
        ld de,attrs
        MACRO tile actor, row, kind
            ld a,(ix+(actor)*4+2)
            ld l,a
            IF kind == 0       ; small
            and 31
            add a,$60
            ld h,a
            ld a,118
            ELSE
            and 7
            add a,a
            add a,a
            add a,$60
            IF row == 1 && actor == 0
            ld b,a
            ld l,(ix+3)
            ld h,HIGH short_tail
            ld a,(hl)
            add a,b
            ld l,(ix+2)
            ELSEIF row == 1
            add a,3
            ELSEIF row == 2
            add a,2
            ENDIF
            ld h,a
            ld a,l
            rrca
            rrca
            rrca
            and 15
            add a,108
            ENDIF
            call upload_pair
            ld a,(ix+(actor)*4+1)
            add a,a
            add a,a
            ld c,a
            sub 128
            ld (de),a
            inc de
            ld a,(ix+(actor)*4)
            IF row
            add a,row*4
            ENDIF
            ld l,a
            add a,a
            add a,a
            sub 144
            ld (de),a
            inc de
            xor a
            ld (de),a
            inc de
            ld h,HIGH visibility
            ld a,(hl)
            IF row == 2
            ld l,(ix+3)
            ld h,HIGH tall_visible
            and (hl)
            ENDIF
            ld h,a
            ld a,(first_pair)
            or $40
            or h
            ld (de),a
            inc de
            ld a,$40
            ld (de),a
            inc de
            ld a,c
            sub 112
            ld (de),a
            inc de
            ld a,(ix+(actor)*4)
            IF row
            add a,row*4
            ENDIF
            add a,a
            add a,a
            sub 144
            ld (de),a
            inc de
            xor a
            ld (de),a
            inc de
            ld a,(first_pair)
            or $40
            IF kind
            ld b,a
            ld l,c             ; X before the anchor offset
            ld a,h
            ld h,HIGH right_visible
            and (hl)
            or b
            ENDIF
            ld (de),a
            inc de
            inc a
            and $3f
            ld (first_pair),a
            ld a,$60
            ld (de),a
            inc de
        ENDM
        tile 0,0,1
        tile 0,1,1
        tile 0,2,1
        DUP 9,i
        tile i+1,0,1
        tile i+1,1,1
        EDUP
        DUP 6,i
        tile i+10,0,0
        EDUP
        nextreg $53,11
        ld bc,$303b
        ld a,(new_anchor)
        inc a                   ; relatives immediately follow their anchor
        out (c),a
        ld hl,attribute_dma
        ld bc,(attribute_end-attribute_dma)*256+$6b
        otir
        ld hl,pattern_dma
        ld bc,(pattern_end-pattern_dma)*256+$6b
        otir
        ld a,(new_anchor)
        rlca
        rlca                   ; 0 or 1
        add a,a
        ld l,a
        ld h,HIGH damage_targets
        ld e,(hl)
        inc l
        ld d,(hl)
        ld ($a184),de
        ld ($a1b6),de
        ld a,(new_anchor)
        xor 64                 ; select the previous anchor for the native flip
        nextreg $34,a
        ret
upload_pair:
        nextreg $53,a
        ld b,a         ; (MMU page, address high byte) for this pair
        ld c,h
        ld a,(first_pair)
        add a,a
        ld l,a
        ld h,HIGH pattern_cache
        ld a,(hl)
        xor b
        ld (hl),b
        inc l
        ld b,a
        ld a,(hl)
        xor c
        ld (hl),c
        or b
        ret z
        ld h,c
        ld a,(first_pair)
        ld bc,$303b
        out (c),a
        ld a,$1d           ; ordinary DMA WR0, port A start address
        out ($6b),a
        xor a
        out ($6b),a
        ld a,h
        out ($6b),a
        ld a,$cf
        out ($6b),a
        ld a,$87           ; synchronous 256-byte block into sprite RAM
        out ($6b),a
        ld hl,cache_misses
        inc (hl)
        ld a,0
        ret

; Keep the same ordinary-DMA timing and fixed I/O destination mode.
; Set the command parameters back for the next pattern upload.
attribute_dma:
        db $7d
        dw attrs,270
        db $ad,$57,0,$cf,$87
attribute_end:
pattern_dma:
        db $7d
        dw $6000,256
        db $ad,$5b,0
pattern_end:
dma_size EQU $-dma_code
        ASSERT $ < $1fb0
