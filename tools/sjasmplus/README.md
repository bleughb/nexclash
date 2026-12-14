# sjasmplus - the pinned assembler

Hook sources (asm/*.asm) are assembled with exactly one sjasmplus version, pinned in
`pin.json` (now 1.24.0, tag v1.24.0, commit d379eeac). Builds never need it: the profiles in
docs/profiles keep the assembled hex. You need it only to change or add hook code.

## Use
    python tools/asm2profile.py <engine>          reassemble asm/<engine>_hooks.asm -> profile hex
    python tools/asm2profile.py --check --all     every profile = what the pinned version makes
    python tools/sjasmplus/sjasm.py               path of the pinned sjasmplus

`sjasm.py` uses `sjasmplus-1.24.0-linux-x86_64` here (static, checked by SHA-256 and
--version). Elsewhere (macOS, Windows, ARM) or if it will not run, it takes a copy on PATH or in
NEXCLASH_SJASMPLUS that reports exactly the pinned version, or a cached build. It never fetches or builds
by itself: with none of these it prints what is missing, where it comes from and its licence, and an AI agent
asks the user first; after a yes `sjasm.py --build` (or NEXCLASH_SJASMPLUS_BUILD=1) builds the pinned tag
into ~/.cache/nexclash/ (~15 s; needs git, make, a C++ compiler), or on Windows `sjasm.py --fetch` (or
NEXCLASH_SJASMPLUS_FETCH=1) downloads the sjasmplus project's own release zip of the same tag and keeps only the
program, and only if the zip and the program match the size and SHA-256 in pin.json `windows`. Any other version is
refused. All three give byte-identical output (`asm2profile.py --check --all`).

Dizzy V (`asm/dizzy5_hooks.asm`) has no hooks section: dizzy5.py emits the bytes itself and
selftest (the Dizzy V record's `dizzy5_asm` check, run with every Dizzy V rebuild) checks the
pinned assembler's output equals them.

## New engine convention
- `SAVEBIN "<prefix>_<key>.bin",...` for each block: the tool stores it as hooks[<key>].
- The profile's hooks section names the source: `"source": "asm/<engine>_hooks.asm"`.
- hooks.syms lists the symbols the engine reads. It keeps its own key set: a new label is NOT exported until you
  add it once with `python tools/asm2profile.py <engine> --add-sym NAME` (repeatable; refreshed by itself afterwards).
  A module (`MODULE show`) exports as `show.lk`.
- Local labels: `.name` belongs to the last NON-local label above it. A plain label in the middle of a routine (a
  shared exit, a data byte, an entry point for another hook) starts a new scope, and a `.loop` after it is another
  label - "label not found", or a jump into the wrong routine. Give each routine one plain label and keep everything
  inside it local, or use distinct plain names.
- Alt-ROM space is tight: the image's code must END BELOW 0x3D00 (nothing is fetched at 0x3D00-0x3DFF: the DivMMC
  trap, PLAYBOOK 4), and the register block needs 20 bytes there too. Share code between hooks as subroutines in the
  same image (one ORG, plain labels, `CALL`; the asm/lib `hlib_*` files are INCLUDEd once, not once per hook) rather
  than one copy per SAVEBIN block; put tables and state in RAM the scan proves untouched, not in the image.
- Self-modified sites: a game may rewrite the operand of a routine's first instruction (its `LD A,n` or `JP nn` is a
  variable). A hook placed over it is overwritten, or runs with a stale value: hook the CALL sites to the routine
  instead, or move the site off the rewritten bytes and read them at run time (PLAYBOOK 3 lists the writes to check).

## Upgrading sjasmplus (maintainers, on a branch)
1. Build the new tag: `git clone --depth 1 --branch vX.Y.Z https://github.com/z00m128/sjasmplus`
   then `make USE_LUA=0 LDFLAGS="-static -s"`.
2. Point a copy of pin.json at it (version, tag, commit, binary name, sha256) and run
   `python tools/asm2profile.py --check --all`.
   Windows: download the project's release zip of that tag, record its size and SHA-256 and the program's in
   pin.json `windows`, and run the same check with NEXCLASH_SJASMPLUS pointing at that program.
3. IDENTICAL for every engine: commit the new binary + pin.json, delete the old binary, and
   `python tools/asm2profile.py --all` (updates assembled_with). Note it in the PR.
4. Any DIFFERS: the assembler changed meaning. Keep the old pin, or regenerate the affected
   profiles - that changes those games' .nex MD5s: re-verify them (`selftest.py --game G --verify`),
   update their records, hardware retest.

Licence: sjasmplus is BSD-3-Clause (LICENSE-sjasmplus.md); redistributed unmodified.
