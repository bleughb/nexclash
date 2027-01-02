# Maintainer differences

Everything in RULES.md, B1, B2 and B3 applies. Only these differ for a maintainer's session.

- Reference files: set `NEXCLASH_REFERENCE` to the reference folder; a game whose files are missing there is skipped
  and reported, not hunted for. The stamp needs the Next's ROM (`NEXCLASH_NEXT_ROM`: docs/MAINTAIN.md "Repos and setup").
  Recordings and snapshots resolve through the record's `inputs` paths there.
- B3 ends with the stamp, after the finish proof (`check` runs both): `python selftest.py --game <slug> --verify --stamp --recording`.
- One pull request per game: opened at the beta (docs/MARKS.md), updated at B3. An update: branch `add-<slug>-<what>`.
- Never merge your own work, and never close or approve a pull request. Never push to main or to another person's branch.
- Integration is the maintainer's: merging, `python selftest.py --affected` and canary runs are not part of a builder
  session. A builder never runs `--affected --verify`.
- After the pull request opens, watch its check (`gh pr checks N --watch`) and report the exit code.
