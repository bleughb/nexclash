; Barbarian: the names the parts of the hooks have in common (barbarian_the_ultimate_warrior_hooks.asm and the files it names).
; ---- 8K pages; all below 94, for a 1MB Next (bank 47 is the G+H menu's) ----
PAGE1   EQU 24                  ; not-address: at slot 1 for the whole game
PAGE0   EQU 25                  ; not-address: at slot 0 while a hook of the figures runs
PACKPG  EQU 26                  ; not-address: "Painted scenery": the pack's reader, at slot 7 while it runs
PAINTPG EQU 27                  ; not-address: "Painted scenery": its hooks' page, at slot 0 while they run
MUSPG   EQU 22                  ; not-address: "Atari ST music": the player, at slot 0 while it runs, and tunes; 23: tunes
RINGPG  EQU 20                  ; not-address: "Atari ST music": the streams' last bytes, two pages: the start-up stub's, free behind it
FIGPACK EQU 28                  ; not-address: "Enhanced colours": the painted figures as they are packed, to 35
PACKBUF EQU 36                  ; not-address: the pack reader's buffer, eight, free behind the start
PARTS   EQU 44                  ; not-address: "Painted scenery": lettering, marks, serpents, two
TILES   EQU 48                  ; not-address: the figures' tiles, 64 of 128 bytes a page, sixteen
LSHOW   EQU 64                  ; not-address: Layer 2 on show, 256 x 192, six
SCENES  EQU 70                  ; not-address: four scenes, six each, to 93: menu, throne room, arena, arena with empty windows
STUBPG  EQU 21                  ; not-address: the start-up stub's own upper page, at slot 7 while it calls setup
; ---- PAGE1: places and state ----
NIBTAB  EQU 0x3D00              ; not-address: nibble -> two pattern bytes
V_LATCH EQU 0x3D20              ; not-address: the caller's speed
OWNER   EQU 0x3D40              ; not-address: NOWNER bytes: 0 = no figure, else the figure type + 1
HLIB_V_PACE EQU 0x3DA0          ; not-address: 26 bytes, lib/hlib_pace.asm
V_SLOT0 EQU 0x3DBA              ; not-address: slot 0 as a hook found it
V_DE    EQU 0x3DBC              ; word: where the copy ended
V_CLIP  EQU 0x3DBE              ; not-address: the last line of a wipe of the figures; 0: none
F_FIG   EQU 0x3DFD              ; not-address: 1: "Enhanced colours" is on
F_PNT   EQU 0x3DFE              ; not-address: 1: "Painted scenery" is on
F_MUS   EQU 0x3DFF              ; not-address: 1: "Atari ST music" is on
; ---- entries of the pages ----
CLIPTOP EQU 96                  ; not-address: the first line the copier writes
FIGCODE EQU 0x0400              ; not-address: PAGE0: the start of "Enhanced colours", its code behind it
Y_WIPE  EQU 0x3400              ; not-address: PAGE1: "Painted scenery": line A of the game's screen has been cleared
Y_ROW   EQU 0x3403              ; not-address: the eight lines from A on have the new scenery
Z_LAST  EQU 0x3C88              ; not-address: PAGE1: "Atari ST music": its hooks, behind the base's code
Z_WAYS  EQU 0x3E60              ; not-address: PAGE1: behind the start-up's tail
Z_MORE  EQU 0x3F20              ; not-address: PAGE1: behind the start-up's registers
REGBLOCK EQU 0x3F00             ; not-address: PAGE1: those
PACKRUN EQU 0xFFFD              ; not-address: PACKPG at slot 7: the reader's way in
; ---- the pace: 1/16 lines at 3.5 MHz ----
COPYTIME EQU 3479               ; not-address: the original's copier from its first instruction to its RET: 48,700 T, 224 T a line
PLOTK   EQU 61                  ; not-address: the plotter's one run at 3.5 MHz against its two runs here, sixteenths
DRAWK   EQU 126                 ; not-address: "Enhanced colours": the drawing of an actor at 3.5 MHz against 28 MHz, sixteenths
HOOKPART EQU 24                 ; not-address: what a hook takes at the caller's speed on its way in and out, about 330 T
YPART   EQU 42                  ; not-address: the same for a hook of "Painted scenery"
ZPART   EQU 107                 ; not-address: what "Atari ST music" costs a picture outside the waits, about 1,500 T: the copier's wait is shorter by it
HLIB_PACE_NL EQU 312            ; not-address: lines a frame, 48K
