# Maintainers: prompts for an AI agent chat (contributors: AGENTS.md)
Maintainers put this two line prompt into an AI agent chat (tested with OPUS 5.5 and GPT-6 Astra):
```
Add GAME NAME to nexclash. Snapshot and my RZX are attached.
Clone bleughb/nexclash and bleughb/specnext side by side and follow nexclash/AGENTS.md
```
(No reference files (bleughb/specnext, currently public)? The runner of AGENTS.md needs none.) Recommended OPUS 5.5 on MEDIUM; Sonnet 5.5 used MORE tokens, was verbose and less accurate; lower models untried.
Optional: a developer directory the AI app can use saves tokens (`python tools/depcheck.py`
lists tools with licence and source; install only what you agree to).

## Continue a game (handoff at meaningful boundaries)
Preserve a handoff at each stage. When context is large or the environment changes, start a new chat with:
```
Continue GAME NAME in nexclash. Clone bleughb/nexclash and bleughb/specnext side by side,
check out the working branch and commit from the previous handoff, then follow nexclash/AGENTS.md
"Converting a game" and run `python tools/runner.py -d FOLDER next` (FOLDER: the game's runner folder).
```
The design question (stage 1) lists the defaults: reply "defaults", or the numbers to change.

Hardware round (stage 4): test the whole game in one pass first, then send everything at once:
```
Continue GAME NAME in nexclash (as above). Hardware round: here is my whole list from one pass
(painted sheet attached if any). Fix all of it, then ONE build to check - no confirmations in between.
<list>
```
