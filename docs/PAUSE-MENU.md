# Adding the G+H in-game menu

A game adapter can call the shared Spectrum Next pause UI from a verified gameplay hook. The runtime is guest Z80N code. An engine opts into it when building the game.

## Try the example

Run `python tools/check_pause_runtime.py` to assemble the example with the repository's pinned sjasmplus. With an OverSpec executable, run `python tools/check_pause_runtime.py --overspec /path/to/overspec` for the headless test. It checks that G alone keeps playing, G+H opens the menu, 2 opens Options, 3 changes a live setting, 1 goes back, and Enter resumes once with all 6,912 ULA bytes restored.

The complete synthetic adapter is in `asm/pause/example.asm`. Its two plain screens keep the fixture small. A production adapter supplies the game's labels, palette and artwork.

## Integrate a game

1. Trace a reachable input poll in each supported build. Check the original instructions and the effective MMU pages at the hook. Account for interrupts, screen swaps, music and the game's stack. Install a hook only when its expected bytes match.
2. At the poll, save AF before invoking `pause_chord continue_label` from `shortcut.inc` (the label must not contain "miss", the macro's parameter name: sjasmplus substitutes it inside the label and stops). The chord reads both keyboard half-rows. On a miss, restore AF and run the displaced instructions. On a hit, save the caller's registers and selected NextReg, keep the ISR accessible until interrupts are disabled, and switch to a private stack in memory that remains mapped. Restore paging before re-enabling a caller's interrupts. A game already running with interrupts disabled must keep that state.
3. Include `runtime.inc` with sjasmplus in Next mode. Reserve an unused 8K page as `BACKUP_PAGE`. During the menu, MMU2 at $4000 maps page 10, and MMU6 at $C000 maps the backup. Keep code, artwork and the stack outside those two slots. The runtime uses the primary ULA bitmap for the menu, even for games that normally display another layer. In the standalone adapter, reserve a readable zero at $BEF0 for the optional controller pointer. The example gets that zero from its initialized bank.
4. Supply `home_art` and `options_art` as packet streams expanding to exactly 6,912 screen bytes. A control byte below 128 introduces the next control+1 literal bytes. A byte of 128 or greater repeats its following byte (control AND 127)+1 times. Supply `menu_palette` as eight RGB333 register pairs and make `art/menu-font.bin` available to the assembler. The menu saves and restores the ULA screen, the touched palette entries, ULA clip and the listed display registers. Check any additional layers or Copper activity specific to the game.
5. Define `pause_sound`, `resume_sound`, `draw_settings` and `handle_settings` macros. Silence latched AY output while paused and restore the game's audio and timing on exit. Update a live trainer at its verified gameplay site and read back its state when drawing Options. `MENU_KEY_MASK` is the bitmask of the 1–5 keys used by this adapter. The shared release loop also waits for Enter, G and H.
6. Exercise entry while moving, scrolling and changing rooms. Compare screen, palette, MMU and sound before and after resume. Test held keys, every live trainer and every declared language/graphics view. Record which cases ran in an emulator or on physical hardware. For paired export, declare the menu in the engine's NXCR features, including its hotkey and supported views, and verify the resulting NEX for each accepted combination.
