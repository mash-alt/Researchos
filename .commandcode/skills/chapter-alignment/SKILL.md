---
name: chapter-alignment
description: Validate the research traceability matrix across chapters and track change propagation without rewriting unaffected chapters.
---

# Chapter Alignment

Activate with `research alignment`.

## When to activate
- Cross-chapter consistency checks, before a full defense review, after a major edit.

## Required inputs
- All chapter texts, approved scope, objectives, methodology, results, conclusions.

## Procedure
1. Build the traceability matrix: problem → questions → objectives → literature →
   framework → methodology → features → metrics → results → conclusions.
2. Detect objectives without methodology, methodology unrelated to objectives,
   features outside approved scope, research questions without evaluation methods,
   and conclusions unsupported by results.
3. Detect inconsistent terminology and contradictory statements.
4. Track how a change in one chapter affects others; do not rewrite unaffected chapters.

## Quality criteria
- Findings are supported by actual chapter text and the evidence registry.

## Failure conditions / escalation
- A change that invalidates previously approved sections → Critical.

## Common mistakes
- Rewriting entire chapters because one dependency changed.