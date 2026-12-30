# Stage briefs for building one game

A fresh session per stage. Read in order:

1. `docs/stages/RULES.md` - the rules that bind every stage (files you may touch, reading budget, lessons).
2. Your stage: `A0.md` (survey, suitability), `A1.md` (design: the user's answer), `B1.md` (hooks and a booting build),
   `B2.md` (full verifier), `B3.md` (prove and hand in).
3. Maintainers also read `MAINTAINER.md` (reference folder, draft PR, integration).
`init --grade alpha`: one page, `ALPHA.md`.
A third party has no reference files: the path ends at `python nexclash.py contribute <slug>`, not at a stamp.
Each stage names its EXIT line; stop there; never start the next stage in the same session.
`selftest.py --tools-ci` keeps these pages within budget and free of local paths.
Drive one game with `python tools/runner.py -d FOLDER init [<slug>] --snapshot S --rzx R [--path maintainer] [--start B1]`, then `next`
and `check` (PASS, FAIL, parked after two failed commands; exit 0-3; 6 uncounted; 7 not started; 124 running). `next` names the
stage's capability tier: Operator (A0, B3), Analyst (A1), Builder (B1, B2). FOLDER keeps `RUN.json`,
`journal.jsonl` (scrubbed run journal, packed by B3's `contribute --journal`) and RESUME.md; outside the repo.
