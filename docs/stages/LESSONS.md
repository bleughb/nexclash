# Stage page lessons

The stage pages (A0, A1, B1, B2, B3) keep to their size budgets and have no lesson section. A game's
`[doc docs/stages/<page>.md §<heading>]` lesson is added here instead, one bullet naming the page and heading, in the
game's own PR (learncheck sends a game here: docs/LEARNING.md 3). Maintainers fold lessons into the pages when they condense them.

## Lessons
- B1 §Steps, games/mikie.md: `asm2profile -D` names substitute inside longer names; give a -D name no other name starts with.
- A0 §Steps, games/thrust.md: before hooking each plotter, read the main loop: when every figure's place, picture and on / off flag
  is in memory at one moment, one hook there does for all of them.
- A1 §Steps, games/thrust.md: "untouched in the recording" is not free: zeros right behind a table with a count byte are its last
  levels' records; read who loads the count.
