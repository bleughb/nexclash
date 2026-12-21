# Stage page lessons

The stage pages (A0, A1, B1, B2, B3) keep to their size budgets and have no lesson section. A game's
`[doc docs/stages/<page>.md §<heading>]` lesson is added here instead, one bullet naming the page and heading, in the
game's own PR (learncheck sends a game here: docs/LEARNING.md 3). Maintainers fold lessons into the pages when they condense them.

## Lessons
- [none: a game adds the first row: `- B1 §Steps, games/<slug>.md: <the lesson>`]
- B1 §Steps, games/mikie.md: `asm2profile -D` names substitute inside longer names (a short constant broke a longer one that starts with it); give a -D name no other name starts with, or use a local constant.
- B2 §Steps, games/mikie.md: a free-run pace well under the minimum with an equal pass rate until one game event is a game-flow divergence, not slow hooks (a random routine stirred in the frame-wait loop is enough); read the divergence check's strict-window pace before rewriting hooks, and count passes per frame to find where the runs part.
- B2 §Steps, games/mikie.md: ask before adding a figure outline: black figures on coloured paper already contrast (owner 2026-12-21), so the outline is an off NXC option there; when one is built for a game with no figure mask, leave pattern room at the left and top (shift the graphic in the pattern and the sprite back) or the surround is cut at the box edge, and one paper colour per sprite cannot match differing cell papers.
- B2 §Steps, games/mikie.md: the bulk look's 'sprite where the original shows no figure' compares the build's layer with the original's screen at a moment matched by pass count; after a game-flow divergence, check the same figure against the build's own screen before calling it a left-over sprite.
