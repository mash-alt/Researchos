---
name: citation-verification
description: Verify citations and references deterministically: DOI validity, citation-reference matching, duplicates, unused and missing bibliography entries.
---

# Citation Verification

Activate with `research citations verify`.

## When to activate
- Checking a chapter's in-text citations against its bibliography.

## Required inputs
- The manuscript section text and its reference list (or the references.bib).

## Procedure
1. Extract in-text citations and reference entries.
2. Validate DOI identifiers structurally (a valid DOI proves a record exists, not that
   the claim is supported).
3. Match each in-text citation to a reference; flag unmatched and unused references.
4. Detect duplicate references and missing bibliography entries.

## Quality criteria
- Findings carry locating passages and severities; no fabricated verification results.

## Failure conditions / escalation
- Any fabricated or retracted reference is Critical → escalate.

## Common mistakes
- Confusing metadata verification with evidence verification.