# Stage briefs for building one game

One fresh session per stage, each under the same short text. Read in this order:

1. `docs/stages/RULES.md` - the rules that bind every stage (files you may touch, reading budget, lessons).
2. Your stage: `B1.md` (hooks and a booting build), `B2.md` (full verifier), `B3.md` (prove and hand in).
3. Maintainers also read `MAINTAINER.md` (reference folder, draft pull request, integration).
A third party has no reference files, so the path ends at `python nexclash.py contribute <slug>`, not at a stamp.
Each stage names its EXIT line; stop there. Never start the next stage in the same session.
`python selftest.py --tools-ci` keeps these pages within their size budgets and free of local paths.
