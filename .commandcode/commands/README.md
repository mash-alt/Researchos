# Custom commands

Command Code custom slash commands can be defined here (see Command Code docs on
custom commands). Add YAML/JSON command files to surface common ResearchOS actions as
slash commands (e.g. `/review-fast`, `/review-defense`, `/alignment`).

Examples you may add (check the installed CLI's custom-command format first):
```yaml
# /review-fast.yaml (adjust to the documented schema)
# name: review-fast
# description: Run FAST evaluation on changed sections.
# command: python -m harness.cli review all --mode fast --dry-run
```