; Bomb Jack, "Painted scenery": the names that asm/bomb_jack_paint.asm (the page PAINTPG, slot 0) and asm/bomb_jack_pack.asm (the picture
; pack's reader, slot 7) have in common. The page numbers are 8K pages; all are below 94, for a 1MB Next (bank 47 is the G+H menu's).
V_ON    EQU 0x0000      ; not-address: 1: the painted panel is on Layer 2, 0: no painting this session
V_WIN   EQU 0x0001      ; not-address: the window: 0 black or see-through, 1 a painted place, 2 + n the painted page n
V_MUTE  EQU 0x0002      ; not-address: 1: the game's texts are on a plate already
V_SAVED EQU 0x0003      ; not-address: 1: the painting under PLAYER n START! is kept (A_SAVE)
V_LAB   EQU 0x0005      ; not-address: 1: the score labels have patterns
V_SP    EQU 0x0006      ; not-address: 2 bytes
V_BEAT  EQU 0x0008      ; not-address: calls of the game's colour cycle
V_OPEN  EQU 0x0009      ; not-address: 1: the painted opening picture is on show, with Layer 2's second palette
V_SPD   EQU 0x000A      ; not-address: the speed a routine here was called at (NextReg 7), given back at its end
V_LABS  EQU 0x0010      ; not-address: 4 score labels x 4: left pattern, column, right pattern, palette offset * 16
A_CELLS EQU 0x1A00      ; not-address: the colour cells of the game's own opening picture, 768: bomb_jack.py puts them there; the build has it black
V_FIX   EQU 0x1D00      ; not-address: colours NFIXAT to NFIXAT + NFIX - 1, two bytes each
V_STACK EQU 0x2000      ; not-address: the top of the page's own stack
; ---- Layer 2's palette ----
NPLACE  EQU 80          ; not-address: 0 to 79: the place's or the page's own
NFIXAT  EQU 80          ; not-address: plate, platforms (from the picture), letters, a player's name lit, the cursor
NFIX    EQU 66          ; not-address
NTILE   EQU 112         ; not-address: the platforms' four, with the picture's
NLETTER EQU 116         ; not-address
NLIT    EQU 132         ; not-address: eight: the name of the player whose turn it is
NCURSOR EQU 140         ; not-address
NCURSORS EQU 6          ; not-address
NPANEL  EQU 190         ; not-address
NPANELS EQU 33          ; not-address
CLEAR   EQU 255         ; not-address: see-through
KEYCOL  EQU 0xE3        ; not-address: and its colour
; ---- pages ----
LSHOW   EQU 48          ; not-address: Layer 2, 256 x 192, six pages
LPLACE  EQU 54          ; not-address: the picture on show without texts, platforms, plate, six; before the first one the opening picture
PACKBUF EQU 60          ; not-address: the reader's buffer, eight
PARTS   EQU 68          ; not-address: four: letters of 64 bytes for the characters 32 to 127, yellow, ice blue, pink; the plate
STORE   EQU 72          ; not-address: the pack's nine pictures as they are packed, two pages each: to 89
NPLACES EQU 5           ; not-address: the places, then the menu, the high scores, name entry, the bonus
NPICS   EQU 9           ; not-address
; ---- behind the letters of the three pages ----
A_DIGIT EQU 0x1800      ; not-address: PARTS: the panel's digits, 10 of 64 for each player
A_DGRND EQU 0x1D00      ; not-address: PARTS: the panel without digits: 48 x 8 for each player
A_LIFE  EQU 0x1800      ; not-address: PARTS+1: a life of each player, 16 x 16
A_LGRND EQU 0x1A00      ; not-address: PARTS+1: the panel without lives: 48 x 16 for each
A_SAVE  EQU 0x1800      ; not-address: PARTS+2: 64 x 16, what is under PLAYER n START!
; ---- PARTS + 3 ----
A_PLATE EQU 0x0000      ; not-address: GAME OVER, 128 x 40
A_TILE  EQU 0x1400      ; not-address: 15 platform tiles of 8 x 6
A_NAME  EQU 0x16D0      ; not-address: 46 x 8: PLAYER 1, the same lit, PLAYER 2, the same lit
