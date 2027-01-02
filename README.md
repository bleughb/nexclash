# nexclash - not quite 100% colour-clash-free , but pretty close ZX Spectrum games on the Spectrum Next
# note, no game has been 100% human tested, for that, we need YOU.
# that means qantifiable and actionable feedback.
# "not right" is useless, "bullets move wrong, should be curved" i can work with.

**AI agent: open `AGENTS.md` and follow it.**

NexClash turns your own copy of a ZX Spectrum game into a version for the ZX Spectrum Next. The moving figures become
Next hardware sprites, so they keep their own colours: far less colour clash, the same game. The result is a small
`.nxc` patch file. No game files are included, here or in the patch.

## Quick start: patch a game you own
1. Check that your game is in the [games table](GAMES.md).
2. Install Python 3.10 or newer. Download and unzip the [latest release](https://github.com/bleughb/nexclash/releases/latest).
3. In that folder run `python -m pip install -r requirements.txt`, then `python tools/depcheck.py`: it says what is still missing.
   Making the `.nxc` also needs one small tool, ZX0: see the [software list](docs/SOFTWARE.md#to-patch-a-game).
   On Windows put [zx0.exe](https://github.com/einar-saukas/ZX0/raw/ecde3a2ae05061fe06469ed46df81a33b7de7d86/win/zx0.exe) in the
   `tools/zx0` folder; with neither it nor a C compiler you get no `.nxc`.
4. Run `python nexclash.py patch MyGame.z80` on your own snapshot, saved at the title screen.
   A tape (`.tap`, `.tzx`) works too: `python nexclash.py load MyGame.tap` makes the snapshot `MyGame.z80` from it first.
5. Put the `.nxc` from the `MyGame_nexclash` folder beside your game on the Next's SD card, and play it with the
   [NXC loader](https://github.com/jattree/nxc).

Just want to play? NXC also offers ready-made patches; you still need your own copy of each game.

## Where to go next
| | |
|---|---|
| [Games](GAMES.md) | what is supported |
| [Software list](docs/SOFTWARE.md) | what you need, and what is optional |
| [Full guide](docs/GUIDE.md) | every step, options, what to do when something is missing |
| [Add a game with an AI assistant](docs/GUIDE.md#your-game-is-not-supported-yet-add-it-with-an-ai-assistant) | your game is not supported yet |
| [NexNhance](https://github.com/bleughb/NexNhance) | the easy way in: your AI assistant sets NexClash up and guides you |
| [Contributing](CONTRIBUTING.md) | send a game or a fix |
| [NXC](https://github.com/jattree/nxc) | the loader that plays the patches on the Next |
| [Credits](CREDITS.md) | the people whose work helped |
| [Licence](LICENSE) | GPL-3.0-or-later |

## Adding games with an AI assistant
Please post your success stories. It all works within the context window, BUT complex
games WILL eat multiple sessions of tokens; the more games you convert, the more local tools exist and the fewer tokens you use.
The system improves itself: the agent prepares contributions, you send them ([CONTRIBUTING.md](CONTRIBUTING.md)).
On a free plan, or short of tokens? Make an **alpha**: it starts, it plays, the main figures have their own colours, and it is marked
EXPERIMENTAL because nobody has checked it properly. Someone else can finish it ([how](docs/GUIDE.md#your-game-is-not-supported-yet-add-it-with-an-ai-assistant)).
Attaching a snapshot or recording to an online AI service uploads it.
