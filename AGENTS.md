# Agent instructions - nexclash

NexClash works with any AI assistant that can read files and run commands. The instructions are in one file,
[CLAUDE.md](CLAUDE.md) (named for the first assistant used; nothing in it is specific to one). Read it first and
follow it; `python tools/depcheck.py` lists what is installed and where each tool comes from (docs/DEPENDENCIES.md).

## First run in a checkout
Run `python tools/depcheck.py --for convert` (or `build`, `maintain`). If items are missing, show the user each with name,
licence, source and the exact command it prints, and ask: "shall I install these, or will you?" Install only after an explicit
yes, only the listed items at the listed versions from the listed sources, never anything else, never with administrator
rights unless the user says so. If the user installs them, wait and rerun the check. Record nothing about the user.
On a managed system Python, pip needs `--break-system-packages` added (or use a venv).
Offer the optional items separately, each with what it buys.
