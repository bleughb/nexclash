# Making a recording (Fuse)

A recording is welcome and the strongest evidence, but not required to start: without one stage A0 lets the machine
play the snapshot (`python -m nexclash.discover record`; labelled played_by machine, graded below a person's), and when
the survey finds CALL sites no recording reached, `python -m nexclash.discover aim` searches for them first. A person's
recording is still what proves a person-played path.

Before recording: Options -> RZX -> turn OFF "autosave". Load the SAME .z80 you
will give the agent (title screen or in game, keyboard controls) and use "Record from snapshot".
Agent: an RZX alone is enough - `nexclash.py rzx extract R -o GAME.z80` gives its snapshot.

Record one session of 3-5 minutes. Cover what the game has - every figure the build will
turn into a sprite, in every situation it can be in:
1. Start the game from the title screen with the keyboard.
2. Move through as much of the game as you can: several rooms / screens / scrolling sections.
3. Every enemy or figure type you can reach, including ones entering from the screen edges.
4. Figures walking in front of AND behind scenery (trees, walls, buildings) if the game has depth.
5. Lose a life and continue; if you can, game over and a new game.
6. Anything that covers or interacts with figures: boxes, dialogue, inventory, explosions,
   bullets, pickups, lifts, water, conveyor belts.
7. Return to a place you already visited.
8. Later levels matter: a trainer / infinite-lives option makes them reachable (say which you used).
9. Every menu the game has: options, define keys (redefine, then play with the new keys), pause and
   resume, high-score entry; game over back to the title and a second game (docs/CHECKS.md "Coverage").

No recording reaches game over (an archive recording seldom does): from the build's start, play to the
first level and search, per life, the hold that loses it soonest, then the title and a second game
(Rick Dangerous 2: rick2-gates.rzx, 5,321 frames, machine-played with the shared Machine).

Name files consistently: `<game>.z80` and `<game>.rzx`. Fuse may still autosave: `nexclash.py`
strips autosave snapshots itself (`nexclash.py rzx info` shows how many there were).
