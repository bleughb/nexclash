STEP 4 state: committed locally on branch knowledge-bundles (2 commits, rebased on origin/main 6ab2867a), NOT pushed, NO PR.
Done: nexclash/knowledge_page.py, userflow.cmd_contribute (page, refusal, --knowledge-only), tools/merge_knowledge.py,
merge_contribution hook, tools/knowledge_checks.py (wired in workflow_check), fixtures updated, CONTRIBUTING.md.
workflow_check: 55 tests OK. BLOCKER: plan shows 1 rebuild (batman lists userflow in its own modules) -> stop rule.
doccheck FAIL: --knowledge-only is parsed in nexclash.py (not buildcore) so doccheck cli_flags does not know it.
Next: coordinator decides (A) accept restamps via buildcore/userflow, or (B) move cmd_contribute to a new module + launcher intercept + doccheck cli_flags reads nexclash.py.
