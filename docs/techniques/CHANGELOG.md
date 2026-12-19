# Nexclash technique standard - changelog

Kept apart from the standard so agents reading it do not load the history (index-first, token
budget). Maintainers read this; agents read the standard.

## v2 -> v3 (Claude review against the repo + GPT-6's re-read of the games)

| v2 | v3 | Why |
|---|---|---|
| A patch contract described the state at routine return | Three checks: **State, Time, Display**, during execution as well as at return | Fireman round 2 (interrupt inside a non-re-entrant plot) and round 1 (half-done plot visible) both passed state-at-return checks |
| Investigation procedure built on Spectrum Analyser (GUI) | Built on nexclash's own commands; external tools optional | survey / scan / preview / cost / isr already do this headless; v2 ran none of its procedure |
| Worked examples: Great Escape + a detection card | Fireman (patch, with rejected fixes) and Atic Atac (detection to design) | The project's own recorded failures show what the standard must prevent; Great Escape kept as an appendix |
| Six initial cards, mostly detection | Eight cards ranked by hardware rounds already lost | Pixel-writer / copy-source detection is largely done by the survey today |
| Each card names its own `requires` predicates | One predicate registry, names shared with survey.json | Otherwise names drift and no matcher can use them |
| New structure checker | Extend tools/doccheck.py | It already checks references and size budgets |
| Silent on re-verification | Records list technique applications | So a shared technique change finds every dependent application |
| - | Tracked unit, visibility timing, approved visual changes, workload-specific performance, failure lookup | GPT-6's re-read: Atic Atac, Commando, Cyclone, Midnight Resistance, Fireman |

## v3 -> v3.1 -> v3.2 (Grok's two reviews)

| Change | Where |
|---|---|
| Index-first retrieval is a hard CLAUDE.md rule | §12, §13 step 4 |
| Optimise cards need a doccheck-checked `Measurements` subsection | §6 |
| `owns` has a fixed, checkable shape | §6 |
| Verify cards state what must hold; engine harnesses still run the checks | §4 |
| Matcher sets predicates only from existing survey.json fields | §5 |
| Two mandatory Display-proof forms | §2 |
| Card lifecycle with `superseded_by` | §6 |
| Smaller first slice; shared code only after a trial | §13 |
| v3.2: stack room is a Time contract item, not an `owns` range | §6 |
| v3.2: the record JSON is the one authoritative place for a game's concrete recipe | §3, §6 |
| v3.2: index.json entry schema | §12 |
| v3.2: `detect.tracked-unit` gets a stated probe and stop rule before it can become `active` | §11 |

## v3.2 -> v3.3 (GPT-6's review of v3.2)

| Change | Where |
|---|---|
| Predicates state `evaluation` (auto / manual / proposed); composition is manual: survey has no composition field and `scan --writers` does not classify XOR | §5, §7 |
| Cards hold verification requirements; records hold results (`not_run` / `pass` / `fail` / `partial`, build, scope, evidence) | §2 |
| Recipe entries are applications with id, card revision, target scope and phase; list order is not run-time order | §3 |
| Resource overlap is a review trigger needing a recorded reason; ranges carry bank / page | §6 |
| Re-verification by every dependent application and coverage, not one representative; doc-only card edits rebuild nothing | §13 |
| Fireman example: "not re-entrant"; eligibility is not selection | §9 |
| Appendix A: Commando already removes sprite pixels behind solid scenery | App. A |
| "One full engine module per session" softened to targeted reads by default, justified exceptions | §12, §13 |

## v3.3 -> v3.4 (consistency pass from Grok and GPT-6; frozen for the pilot)

| Change | Where |
|---|---|
| A recipe is a list of applications with explicit run-time constraints, not an "ordered list of cards" | §8 |
| An application may span several phases (`phases`); `order` is keyed by phase plus `cross` constraints between phases (entry before exit, ISR deferred to the outermost exit) | §3, §6 |
| `owns` example uses the qualified schema: memory as page/bank + offset, alt ROM image identity; overlap compared by physical page + offset | §6 |
| Eligibility rule: every `requires` true, every `rejects` false; unknown or conflicted defers and names the probe | §5 |
| Storage table repaired (two rows had fallen outside it) | §3 |
| "interrupts off: n/a" applies only to interrupt stack headroom; hooks always need room for their own calls and pushes | §6 |
| 100-200 words per candidate is a ceiling; usually ID, fit, blocker, next probe | §12 |
| Pilot runs against a baseline: a comparable existing-workflow game, same measures | §13 |
| Whole-module reading exceptions go in the session's Stage log line, not the game's technical notes | §12 |
| `detect.tracked-unit` stays `candidate` until a second game exercises the row-mask path | §11 |
| Changelog moved out of the standard into this file | - |

## 2026-10-27 - optional external investigation examples

User-requested catalogue additions; the v3.4 schema and pilot workflow stay frozen.
- Three candidate detection cards: drawing parameters, graphics record layout, buffer layout/producer.
- Tracked-unit revision 2 adds Quazatron's composite draw-list example and the parameter probe.
- External Lua sources are pinned and source-reviewed only; addresses/formats remain game-specific.
- No scripts imported, runtime code changed, game applications added or verification results claimed.

## v3.4 -> schema 4 cards + the learning loop (2026-10-27, Cauldron; GPT-6's proposal, Claude's checks)

| Before | After | Why |
|---|---|---|
| Lesson candidates in games/<game>.md, promoted later by a consolidation pass | Every lesson dispositioned in its stage (card / doc / tool / backlog / probe / local / deferred), checked by tools/learncheck.py inside doccheck (docs/LEARNING.md) | Cauldron's lessons, a scratch script and a card warning waited for a pass that does not come |
| Candidate cards with examples only | Schema 4: candidates state Assumptions + Validation gap + a source; `active` needs a record `pass` result | Candidates stay useful before validation; promotion needs local evidence |
| No record of whether a card helped | games/<game>.md "## Technique use"; `learncheck --usage` totals | The catalogue should improve through use, not only grow |
| Investigation scripts in scratch folders | tools/probes/ with invocation, limits, a smoke test in `selftest --tools` | Reproducible, promotable to a shared command |
| New: patch.attribute-shadow (candidate); revised: patch.xor-overlay-keep-ula r2, detect.gameplay-screen-readers r2 | | Cauldron Q8; the overlay's other-writers failure; compiled-BASIC readers, `scan --writers` lists readers |
| New: patch.layer2-half-pixel-scroll, patch.scenery-edge-masks, patch.figure-glide, patch.copper-palette-bands, optimise.flash-palette-offset (candidates) | | R-Type hybrid display (specnext PRs #97-#99, 2026-11-17); glide generalises Quazatron's |
| New: detect.behind-scenery, patch.mosaic-transition, verify.scripted-event-reach (candidates); revised: patch.hybrid-display-replacement r2 (R-Type route, 28 MHz in play), patch.copper-palette-bands (showpiece capture) | | R-Type lessons pass (2026-11-22): these were only in specnext or local lesson lines |

## 2026-11-22 - Castle Master renderer cards (candidates)

Five candidates from the Castle Master conversion (a Next-native renderer beside the game's own redraw):
patch.native-renderer-own-pages, patch.inbetween-views, verify.staged-port-gates,
optimise.layer2-renderer-speed, patch.loader-screen-from-game-file. One game each; the lessons were
`[local]` bullets in games/castle_master.md, now tagged to the cards. The implementation and harness
scripts are in specnext reference/castle_master/build (not shared code). No runtime code changed.

## Cisco Heat v1.2 (2026-11-22)

| Before | After | Why |
|---|---|---|
| - | New: patch.ink-rectangle-sprites (candidate) | The car coloured by an ink rectangle, as sprites clipped to it (Cisco Heat v1.2, on a Next) |
| verify.update-locked-pace r1 | r2: builds under a percent apart compared each with the original per update, two seeds | One seed's spread hid a 1.2% loss from line-clock reads in JNext |

## Cisco Heat v1.3 (2026-11-27)

| Before | After | Why |
|---|---|---|
| patch.ink-rectangle-sprites r1 | r2: the figure's outline cleared on the shown screen after the copy; its test and negative | The owner's KS3 play test: the car see-through (no mask: road lines and other cars showed in its holes) |

## Comando Tracer 1.1 (2026-11-29)

| Before | After | Why |
|---|---|---|
| patch.pixel-ownership r1 | r2: the presentation goes off at every exit from the draw loop; failure row and a verification line for it | 1.0 kept the last playfield and its sprites over the GAME OVER box, the score table and the end-of-planet screens: the hooks hid them only at full-screen clears, and no recording reached game over |

## Dizzy games, every graphic in colour (2026-11-30)

| Before | After | Why |
|---|---|---|
| patch.isr-deferral r1 | r2: a failure row: a hook under DI reads the interrupt latch (NR 0xC8) just before its EI | the first Layer 2 colour hooks read it before restoring the registers and the speed; JNext's interrupt pulse is 32 T at the current clock, so pulses that began after the read were lost (Prince of the Yolkfolk: AY 688 of 700 writes a second, quiet scenes +2 %; after: 700 of 700, +0.00 %) |

## Cauldron 1.4 (2026-11-30)

| Before | After | Why |
|---|---|---|
| patch.runtime-colour-map r1 | r2: failure row for a painted build slower than the original; the fix bakes the map into a build-time image cache | Cauldron v1.1's cache served only builds with no map: the 27 November painting took the canvas path on every draw and ran 18-23% slower than the original in JNext; baked, the pace is 1.3's |

## Kosmos 1.2 (2026-11-30)

| Before | After | Why |
|---|---|---|
| patch.pixel-ownership r4 | r5: a failure row: owned pixels in a cell whose ink and paper match stay hidden, in the build and in the check | Kosmos 1.1 showed aliens over and beyond the blue frame and a killed alien left in the margin, which the original hides by attribute; the verifier modelled the same ownership and passed (a player's KS2, jattree/nxc#16) |

## Pyjamarama 1.3 (2026-12-01)

| Before | After | Why |
|---|---|---|
| detect.pacing-structure r3 | r4: a Recognise line: a second update loop with a delay of its own must reach the commit too | Pyjamarama 1.2's video games room was dark until Wally lost a life: its loop 62635 ends in its own delay 62893, not 44092, so the sprite list was never shown; three bot recordings had played the room and passed (jattree/nxc#37) |

## Card status review (2026-12-06)

Lifecycle was never applied: all 46 cards were `candidate` although records hold scoped `pass` results. Rule applied (docs/LEARNING.md 4, STANDARD 3): `active` needs a record `pass` result for an application of the card; each promoted card names one in its Evidence. Promotion is not claimed for the 21 cards left `candidate`: 20 have no `pass` result for any of their applications (15 have no application in any record), and `detect.tracked-unit` stays `candidate` by its own rule (STANDARD 11: a second game must exercise the row-mask path).

| Before | After | Why |
|---|---|---|
| 25 cards `candidate` | `active`: detect.drawing-parameters, gameplay-screen-readers, graphics-record-layout, pacing-structure, routine-removal; optimise.pattern-cache; patch.attribute-shadow, display-atomic-switch, hybrid-display-replacement, iff-safe-read, inbetween-views, isr-deferral, loader-screen-from-game-file, pace-limiter, pixel-ownership, preserve-r, restore-speed, runtime-colour-map, scratch-redirect, substep-updates, whole-altrom-image, xor-overlay-keep-ula, xor-shadow; verify.frame-layer-capture, update-locked-pace | a record `pass` result for an application of each (named in its Evidence) |
| patch.isr-deferral r2 | r3: a "Check first" line and the not-applicable games | 7 games consulted it, 0 helped, 4 no help (Scooby-Doo, Head over Heels: the handler must run on time; Castle Master: handler already safe; Rainbow Islands: a pacing question), 3 corrections (the latch row, already in r2); only Fireman applied it |
| patch.scratch-redirect r1 | r2: a "Check first" line: when not to use it | 8 games, 5 no help: Altered Beast and Solomon's Key (blit reads the clean copy instead), Heartbroken (destination is the live ULA), Inferno (tile writes carry collision ownership), Rick Dangerous (stores become loads, no scratch gained) |
| patch.xor-shadow r1 | r2: not for figures that are already sprites; Cauldron as the worked rejection | 4 games, 2 no help: That Sinking Feeling (sprite figures need no shadow), Cauldron (POINT reads the ULA; the gate rejected the card as it predicts) |
