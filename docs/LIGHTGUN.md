# Light guns and light pens: aim with the mouse or a joystick

A light gun or pen looks at the picture tube. No Next screen shows it the beam, and the Next has no socket for it. `nexclash/lightgun.py` gives
the program its answers from a sight on the screen, moved by the Next's mouse or a joystick. The player gets four ticks, all off:

| Tick | Does |
|---|---|
| Aim with mouse | the mouse moves the sight, the left button fires |
| Faster mouse | twice the distance |
| Aim with joystick | joystick 1 moves the sight, fire shoots |
| Faster joystick | a higher top speed; it still starts at one pixel a frame |

Both aims may be on: both move the one sight. With both off, every read of the gun is the program's own.

**No real mouse or board has checked any of this yet.** Checked: each read beside the program's own code in a simulator (`prove`), a made-up
program for each kind of gun (`selfcheck`), and play in an emulator with a Next mouse and joystick, four of them started from the real NextZXOS.

## Commands

    python -m nexclash.lightgun look GAME.z80                 the places that may read a gun: leads to read, no more
    python -m nexclash.lightgun prove GAME.z80 "LINE"         aims off: each read against the original code
    python -m nexclash.lightgun nxc GAME.z80 OUT.nxc "LINE" [TITLE]       the patch with its four ticks
    python -m nexclash.lightgun build GAME.z80 OUT.nex "LINE" mouse[=slow|normal|fast] joystick[=slow|normal|fast]
    python -m nexclash.lightgun selfcheck                     made-up programs, and faults put in on purpose (one to two minutes)

48K and 128K snapshots; not the +3's all-RAM paging. The slow speeds are for `build`: a patch holds four ticks at most.

## The keys the player is told

`nxc` writes the controls into the patch's notes: which button fires, and the key it presses too, if the line has `key`. Every other key the
player needs goes into the line as `say` parts, one sentence each, without `;`: the keys of the program's menu, above all those that choose
the gun. **Only keys seen working in an emulator.** `say` changes no byte of a build.

    ...; say 7 and 6 move up and down in the menu, fire chooses

## How it answers

No beam is timed. A program uses a gun in one of these ways, and the line says which read does which (the module's head has the grammar):

- `trigger`: it asks for the trigger alone.
- `lit`: it blacks the screen, lights one target after the other and asks each time if the gun sees light. The answer is the brightness under
  the sight in the Spectrum's own screen memory: white, yellow, cyan or green is light.
- `row`, `col`: it lights a strip and counts until the beam reaches the gun. The answer is light once the count has passed the sight.
- `count`: the same, with the count kept in memory. The sight's line is written there.
- `cell`: it lights the colour squares one after the other and asks after each. The answer is light when the square's address is the one under the
  sight, with the N squares the program itself takes off.
- `pen`: as `row`, and only while the very pixel under the sight is lit.
- `beam`: it counts from the frame interrupt until the pen or gun sees light. The hook sets the counter to the sight's line and answers light.
  The line says which registers count, which way, their value at the first line and the counts in 32 lines (7168 T / the loop's T).
- `spot`: a routine of the program's own gives the pen's place. The whole routine is answered with the sight's.
- `px`, `py`: the pen's own interface gives finished positions. The answer is the sight's, and the button is the pen's tip. These programs keep
  interrupts off and ask many times a frame, so `px` also moves the sight, once each time the screen's line counter starts again.

`key` makes the button press ENTER, SPACE or 1 too, for the pens ("point the pen, press a key"). A program that reads that key itself, without the
ROM, needs the address of its read: `key enter D07B`.

The hooks and their values are in the build's own copy of the ROM, so no memory of the game is used. The sight
is one hardware sprite.

## 128K programs

An address of C000 or more is written with its bank, `3:C123`, and only that bank is changed. Banks 2 and 5 are always in: write 8000 to BFFF
and 4000 to 7FFF. `look` lists every bank. `prove` runs each read in its bank with ROM 0 and with ROM 1.

Each page change by the program brings the ROM back, so the hooks cannot stay in RAM there. They are at the same addresses in both of the
build's ROM copies, 3888 to 3A6C, and the sight's place is in three Next registers (16, 17 and 30, hex). Two things of the 128K's ROMs make room: the editor's
Renumber does nothing, and the number pad is never pressed. PLAY, BASIC and the rest work. 479 bytes are there; a line that needs more is refused.

Also refused: an address of C000 or more without its bank, a place in the last bytes of a bank, all-RAM paging, and a snapshot stopped in the
ROM part that changes or inside a read.


## Finding a game's line

1. Take the snapshot in play, with the gun chosen in the menu. `look` lists the reads.
2. Read the code round each: which bit is tested, is there a counter in the loop, what is lit just before. `gun` is the kind of port.
3. A read that checks "no light yet" before the target is lit, or looks if a gun is there, is a `trigger`: it must not see light.
4. `prove`, then `build` with `mouse joystick` and play it: a hit must score **and a miss must not**.

What cost time:

- **The sight does not move**: the interrupt was not found, or play runs with interrupts off. Name `tick` places in the main loop, or `via` words.
- **Clicks are missed**: a slow loop looks at the trigger a few times a second. A click is held for 8 frames.
- **No second game**: play on past GAME OVER and start again before a line is done. A title or a waiting page may have an interrupt routine of
  its own, or a trigger read of its own with interrupts off: the sight stands still and the click is not seen. Name that routine or a place in
  the loop as a further `tick`, and its read as a `trigger`. Six of these lines had the fault.
- **The machine restarts at a page with music**: a tune's interrupt may have its stack right above its own notes, and the hook's few bytes spoil
  them. Name that routine's trigger and tick in `bare`: then the trigger's hook puts nothing on the stack and the tick uses a stack of its own.
- **The light read works, then stops**: the program writes the port and the bit into the read itself, each time a gun is chosen, over the hook
  (Target Plus, Cosmic Sheriff). Search for stores to the read's bytes, and turn them to the ROM with `set` (the high byte of the address to 00),
  where they change nothing. The gun then stays the one of the line: on a Next that is what the program finds there.
- **Every target counts as hit**: `lit` was put on the read before the target is drawn. Or `row` was used where single targets are lit and the
  count tells only how far down: a place beside them must stay dark, so use `pen`, with the count at the line that parts the targets
  (American Turbo King: `L down 28 /8`, arrows above line 64). Always shoot beside the targets too, and each target by itself.
- **A 128K game restarts at the first shot**: its interrupt routine lets interrupts in again (EI) after its music, and with the hooks a shot takes longer than
  a frame, so they pile up on the stack. `set` that EI to 00 (Billy the Kid, 601B).
- **A read in an unrolled loop**: name them all; equal ones share a hook.
- **The program loses its way at once, with the aims off too**: the snapshot had stopped inside the bytes that a hook replaces. The build now
  refuses that; in the ROM's key scan it starts the read again.

## Guns

| Game | Line | Seen in an emulator |
|---|---|---|
| Rookie | `gun aux; trigger 82BE; row 842D E up 6; lit 845C; tick 8080,83B4; say Fire starts a game and leaves the GAME OVER page. Any key, for example SPACE, leaves the TOP TEN page.` | three targets hit, score up |
| Solar Invasion | `gun aux; trigger BF61; row BF89 E up 6; lit BFBC; via B040,B012,B156,B28F,8081; tick B05D,B06C,B072,B078,B07B; say Fire starts a game.` | shots at the sight; a hit not seen for certain |
| Robot Attack | `gun aux; trigger 8586; row 85AA E up 6; lit 85D9; say Shoot at UP, STOP and DOWN to enter your name after a game. No key is needed.` | 500 to 900 |
| Operation Wolf (gun version) | `gun aux; trigger 9BC8; row 9B01 E up 4; lit 9BAA; via A925,AA93,5D5E; tick A090` | the test strip at the sight |
| The Living Daylights | `gun aux; trigger A59F; row BFC8 E up 4; lit C017; say Fire starts a game.` | the test strip at the sight |
| Q's Armoury | `gun aux; trigger 8D22; row 8CAF E up 4; lit 8CF2; say Fire starts a game.` | score 5 |
| Lord Bromley's Estate | `gun aux; trigger 88B0; row 883D E up 4; lit 8880; say Fire leaves each page and starts a game.` | a shot starts the level; a hit not tried (the code is as Q's Armoury) |
| Bullseye | `gun aux; trigger 9A35; row 9BB7,9BCC E up 6; lit 9B0A; say Press ENTER when the subject you want is shown, then fire throws the dart. Type the answer to a question and press ENTER.` | a dart in the centre, bonus 200; then a question, answered with the keys |
| Missile Ground Zero | `gun aux; trigger 96A6,A424; row F8EC E down A0; col F9ED,FA05 E down 5 /32; fine FA22; tick F83D,F91B; say Fire starts a game. Type your name after a high score and press ENTER.` | explosions on the sight |
| Billy the Kid | `gun aux; trigger 9B54,9949; lit 9A54,9A5C,9A64,9A6C,9A74,9A8E; set 991F:02>01; say Fire starts a game.` | 200 for a hit, 50 off for a miss |
| American Turbo King | `gun aux; trigger 72B4,8DCB,AFC4; lit AE9C; pen B3FE,B407,B410,B419,B422,B42B,B434,B43D,B446,B44F,B458,B461,B4BD L down 28 /8; via 7427,AE0B,AF56,FDFE; set 7349:00>01,734B:01>00; say Fire starts a game. Shoot the arrows to steer.` | an arrow shot steers its way, beside them nothing |
| Jungle Warfare | `gun aux; trigger 96D3,980B; lit 9BEA,9BF3,9BFC,9C05,9C0E,9C17,9C20,9C29,9C32,9C3B,9C44,9C4D,9C81,9C8A,9C93,9C9C,9CA5,9CAE,9CB7,9CC0,9CC9,9CD2,9CDB,9CE4; tick 981C,F945; bare 980B,F945; set 978B:00>01,978D:01>00; say Fire starts a game. H shows the high scores for a while.` | 125 a hit |
| F-16 Fighting Falcon | `gun aux; trigger 7573,8771,A2EC; lit B0D1,B0DA,B0E3,B0EC,B0F5,B0FE,B107,B110,B119,B122,B12B,B134,B15D,B165,B16D,B175,B17D,B185,B18D,B195,B19D,B1A5,B1AD,B1B5; tick ABB2,803F; set 7608:00>01,760A:01>00; say Fire starts a game.` | 50 a hit |
| Bronx Street Cop | `gun aux; trigger 6AE4,8DFD; lit A4A0,A96B,A974,A97D,A986,A98F,A998,A9A1,A9AA,A9B3,A9BC,A9C5,A9CE,A9EF; via A408,A55A,A5A1,FDFE; set 6B79:00>01,6B7B:01>00; say Fire starts a game.` | 10 a hit, BAD SHOT for a bystander |
| Mike Gunner | `gun gunstick; trigger DD84,6370,91B2; lit DD8E; say Shoot the round target beside 1 JUGADOR (one player) to start. SPACE leaves the page with the points.` | 220 a hit |
| Space Smugglers | `gun gunstick; trigger 7860,5BDC,6284; lit 786A; say In the menu press 1 for one player, then 3 to play.` | a hit on the wrong target is told off |
| Cosmic Sheriff | `gun gunstick; tick B7B7,96FD; trigger 779F,77B7,77C1,788C,78A4,78B1,9703; lit 96EA; set 9638:96>00,963C:96>00,9708:03>FD; say In the menu press 2 (KEMPSTON), then fire starts each level. Not 1 (SINCLAIR): the aim works with 2 only.` | 15 a hit, in a second game started from its menu |
| Target Plus | `gun gunstick; trigger 6388; lit CBAA; set CAEF:CB>00,CAF3:CB>00; say In the menu shoot POLLO (chicken) or PLATO (clay pigeon) to start.` | both games chosen by shooting; 231 points for a shot at the top of the chicken |
| Solo | `gun sinclair; trigger B934; lit B964; say Shoot the round target beside the number of players to start.` | 500 a hit |
| Guillermo Tell | `gun sinclair; trigger 782F; lit 785C; say Shoot the apple to start.` | 250 a hit |
| Trigger | `gun sinclair; trigger 9AB6; lit 9AA5; say After a game ENTER closes the name in the table, then SPACE starts a new game.` | 250 a hit |
| High Noon | `gun stack; trigger CAF8,D1C0,D87F,E07A,E9E7; count CFEB EDA4 6; say Fire starts a game.` | 100 a hit |
| Shooting Gallery | `gun stack; trigger DCAC,E2C2,E323,E905; count DFC7 EDA4 6; say Fire starts a game.` | shots count; the moving ball was not hit yet |
| Grouse Shoot | `gun stack; trigger DC4A,E255,E487,E614; count DEED EDA4 C; say Shoot the square beside SLOW GAME or FAST GAME to start.` | the menu chosen by shooting |
| Shooting Range (128K) | `gun gunstick; trigger A33D; cell 9B3C,9B4F,9B60,9B71,9B82,9B93,9BA9,9BBA,9BCB,9BDC,9BED,9BFE,9C12,9C28,9C41,9C55,9C91,9CA2,9CB3,9CC4,9CD5,9CE6,9CFF,9D10,9D21,9D32,9D45,9D55,9D66,9D77,9D8D,9DA3 HL up 1; tick 90F2,9DBD,A622; say 7 and 6 move up and down in the menu, fire chooses; say Fire once more after the PANTALLA picture; say One of the two aims must be on: without a gun the menu chooses by itself` | 1000 a hit, none for a miss, mouse and joystick |
| Gun Test (on Utils 2, 128K) | `gun aux; trigger B502; row B4AB E up 2; lit B4D3; say Point at a line of the menu and fire` | the line number follows the sight; OPTION 2 and 3 chosen by shooting them, a shot below the menu chooses none; its PLAY sound runs |
| Invasion Force | `gun stack; trigger 74B1,7AEA,7E15; beam 7E06 BC up A9 4B; say Fire starts a game.` | five shots at aliens, five hits; two beside them, none |
| Robot Attack (128K) | `gun aux; trigger 8586; row 85AA E up 6; lit 85D9; say Shoot at UP, STOP and DOWN to enter your name after a game. No key is needed.` | 400 a hit, a miss nothing, mouse and joystick |
| Billy the Kid (128K) | `gun aux; trigger 9B54,9949; lit 9A54,9A5C,9A64,9A6C,9A74,9A8E; set 991F:00>01,601B:FB>00; say Fire starts a game.` | 200 a hit, a miss nothing, mouse and joystick |
| American Turbo King (128K) | `gun aux; trigger 72B4,8DCB,AFC4; lit AE9C; pen B3FE,B407,B410,B419,B422,B42B,B434,B43D,B446,B44F,B458,B461,B4BD L down 28 /8; via 7427,AE0B,AF56,0:FDFE; set 7349:00>01,734A:01>00; say Fire starts a game. Shoot the arrows to steer.` | an arrow shot steers its way, beside them nothing, mouse and joystick |
| F-16 Fighting Falcon (128K) | `gun aux; trigger 7573,8771,A2EC; lit B0D1,B0DA,B0E3,B0EC,B0F5,B0FE,B107,B110,B119,B122,B12B,B134,B15D,B165,B16D,B175,B17D,B185,B18D,B195,B19D,B1A5,B1AD,B1B5; tick ABB2,803F; set 7608:00>01,7609:01>00; say Fire starts a game.` | 50 a hit, a miss nothing, mouse and joystick |
| Bronx Street Cop (128K) | `gun aux; trigger 6AE4,8DFD; lit A4A0,A96B,A974,A97D,A986,A98F,A998,A9A1,A9AA,A9B3,A9BC,A9C5,A9CE,A9EF; via A408,A55A,A5A1,0:FDFE; set 6B79:00>01,6B7A:01>00; say Fire starts a game.` | 50 a hit, a miss nothing, mouse and joystick |

Shooting Range: the snapshot is its main menu, with the Gunstick chosen. A shot blacks the screen for about 14 frames. The two rightmost columns
of squares cannot be hit: the program never counts a hit there. With both aims off its menu runs by itself on a Next, in a plain
conversion too: it reads port DF, where the Next's mouse answers.

The (128K) lines are for a snapshot of the same tape on a 128K. There Billy the Kid, American Turbo King, F-16 and Bronx Street Cop play music
on the sound chip (a 48K has the beeper only), and Robot Attack keeps four background pictures in memory (a 48K two; its chip music plays on
both). They look for the 128K once, at the start, so a 48K snapshot never gets it. Take the snapshot after PLEASE PLUG YOUR LIGHTGUN IN: with no
gun, hold joystick 1 up there until the page goes on. The line then changes the choice to the gun. Bullseye, Cosmic Sheriff and Target Plus also touch the
128K's paging port, and do nothing more on a 128K.

Other names: Super Car Trans Am is American Turbo King, Glorious 12th is Grouse Shoot. All six games of the Magnum's own pack are here, and five
of the Defender's six.

## Pens

| Program | Line | Seen in an emulator |
|---|---|---|
| DK'Tronics Light Pen v4.1 | `gun pen; pen F649 L up 0; key enter; say Fire takes the place under the sight, then point at the white square below a letter and fire: D draws a line to that place. SPACE leaves the program.` | the cross follows, a line drawn |
| DK'Tronics Light Pen v4.0 | `gun pen; pen F649 L up 0; key enter; say Fire takes the place under the sight, then point at the white square below a letter and fire: D draws a line to that place. SPACE leaves the program.` | the code is v4.1's |
| Light Pen (Apina) | `gun pen; pen F649 L up 0; key enter; say Fire takes the place under the sight, then point at the white square below a letter and fire: D draws a line to that place. SPACE leaves the program.` | the code is v4.1's |
| Light Pen (Ventamatic) | `gun pen; pen F649 L up 0; key enter; say Fire takes the place under the sight, then point at the white square below a letter and fire: D draws a line to that place. SPACE leaves the program.` | the code is v4.1's |
| Light Pen (JG Componentes) | `gun pen; pen 7649 L up 0; key enter; say Fire takes the place under the sight, then point at the white square below a letter and fire: D draws a line to that place. SPACE leaves the program.` | the cross follows |
| DK'Tronics Light Pen | `gun pen-ear; pen 7698 L up 0; key enter; say Fire takes the place under the sight, then point at the white square below a letter and fire: D draws a line to that place. SPACE leaves the program.` | the cross follows |
| DK'Tronics Light Pen MK2/3 | `gun pen-ear; pen FA57 L up 0; key enter; say Point at a letter of the list and fire to read about it, fire goes on from a page. SPACE goes on from the list.` | commands chosen |
| Tenkolek Light Pen | `gun pen-ear3; pen F8B6 L up 0; key enter; say Point at a colour of the bar and fire, for the border, the ink and the paper in turn.` | colours chosen |
| CAD-Master (+2 and +3 version, joystick port) | `gun pen-key; pen A333 E up 0; key space; say Point at the white square beside a word of the menu and fire, for example LINE, then fire at both ends of the line. ENTER brings the menu back.` | lines drawn between clicks |
| CAD-Master (48K version, EAR socket) | `gun pen-ear; trigger A31E; pen A325 C up 0; key space; say Point at the white square beside a word of the menu and fire, for example LINE, then fire at both ends of the line. ENTER brings the menu back.` | lines drawn between clicks |
| Trojan Light Pen | `gun pen-ear; trigger D172,E819; lit D190; beam E823; key 1; say Point at the white square and fire, then point at the square beside the option you want and fire.` | both calibrations, the menu, D (draw) chosen, a mark at the sight |
| Spectrum Doodler | `gun pen-place; px 843F 684E 1E; py 8461 684F 0; say Point at the box below a tool and fire, then fire at a place of the page.` | dots at the sight, the line and colour menus opened |
| Light Pen Turbo | `gun pen-place; px 843F 684E 1E; py 8461 684F 0; say Fire at one place and then at another: a line joins them.` | a line drawn, the tool menu opened, the screen cleared |
| PIN Lapiz Optico | `gun pen-ear3; beam DB0D HL down 184 40; key enter D07B; tick 0038,DF24; say Point at DIBUJAR (draw) and fire. CAPS SHIFT + C clears the page.` | dots and a line drawn at the sight |
| Investronica Lapiz Optico | `gun pen-spot; trigger D766,A59C,A5A4; spot A580 up; say Point at a word of the menu line and fire.` | the menus, dots at the sight |
| Pioro (Polish) | as Trojan: only the messages differ | as Trojan |
| Datel Lightwriter | `gun pen; pen F649 L up 0; key enter; say Fire goes on from the first two pages. Fire takes the place under the sight, then point at the white square below a letter and fire: B draws a line to that place. SPACE leaves the program.` | the cross follows |
| 3-D Graphics (option 1, pen) | `gun pen-ear; pen FA57 L up 0; key enter; say Press N (next vertex), then point at its place and fire. Any key but C goes on to the next.` | three corners placed at the sight, joined by lines |

3-D Graphics: take the snapshot after the number of corners is typed. PIN: a white screen first (CAPS SHIFT and 7, 0, CAPS SHIFT and C).

Trojan: take the snapshot at its white square, or its rows are wrong. At the black line, point just under it: the pen must see light. Its
instructions tell owners to copy its 200 bytes at 59400 into programs of their own; a program that has them needs the same `trigger` (+17)
and `beam` (+27) reads.

Most search the screen for the pen themselves, a row and a pixel at a time, and stay as slow as they were.

## Not done

| Title | Why |
|---|---|
| Bestial Warrior | it reads the gun's port for buttons only (bits 0, 3 and 4) and never asks for light: nothing to aim |
| Advanced Pinball Simulator | sold with the Defender gun; the six snapshots looked at read keys and a joystick, no gun |
| Make My Day, Industria 14, Hunting Mix, Acid Killer, Pim Pam Pum, Pistol Darts | on lists of gun games; the games database has them as never released |
| Apple Jam | its tape also holds the DK'Tronics MK2/3 pen program (above); the game itself has no pen code |
| Gunfighter, Sootland, Phaser | listed with a gun or pen somewhere, no gun code found or not looked at |
