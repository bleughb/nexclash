# Maintainer differences

Everything in RULES.md, B1, B2 and B3 applies. Only these differ for a maintainer's session.

- Reference files: set `NEXCLASH_REFERENCE` to the reference folder; a game whose files are missing there is skipped
  and reported, not hunted for. Set `NEXCLASH_NEXT_ROM` only for a single `--game` run whose output says it needs the
  system ROM. Recordings and snapshots resolve through the record's `inputs` paths under that folder.
- B3 ends with the stamp, after the finish proof: `python selftest.py --game <slug> --verify --stamp --recording`.
- One pull request per game: bulk opens it at the beta (docs/BULK.md); else a draft from B1, updated at B3.
- Never merge your own work, and never close or approve a pull request. Never push to main or to another person's branch.
- Integration is the maintainer's: merging, `python selftest.py --affected` and canary runs are not part of a builder
  session. A builder never runs `--affected --verify`.
- After the pull request opens, watch its check (`gh pr checks N --watch`) and report the exit code.
