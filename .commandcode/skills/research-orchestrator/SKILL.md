---
name: research-orchestrator
description: Coordinate a researchOS review/alignment/defense pipeline: affected-section detection, context loading, deterministic validation, independent reviewers, consolidation, and researcher approval.
---

# Research Orchestrator

Activate when running a review, alignment, defense, or any multi-step research
workflow that needs coordinated subagents.

## When to activate
- `research review <section> --mode {fast|standard|defense}`
- `research alignment`, `research methodology`, `research defense *`

## Required inputs
- The affected manuscript section (or `all`)
- Evaluation mode (fast/standard/defense)
- Current research stage (from `config/project.yaml`)

## Procedure
1. Identify the affected section(s); load only relevant `context/` and `evidence/`.
2. Run Layer A deterministic validation first (cheap, local).
3. Retrieve relevant evidence and approved decisions.
4. Assign specialist reviewers; run independent reviews in parallel (round 1 shows no
   reviewer another's conclusions).
5. Validate structured output; compare findings; flag disagreements.
6. Consolidate prioritized recommendations WITHOUT overwriting approved content.
7. Request researcher approval before applying; then revalidate affected sections.
8. Save a versioned review report.

## Quality criteria
- Reviewers receive the same relevant baseline context.
- A writing model is never the sole reviewer of its own output.
- Findings are not accepted just because most models agree.
- Disagreements resolve by evidence, institutional requirements, constraints, judgment.

## Failure conditions / escalation
- Any Critical finding or fabricated citation → stop and escalate to the researcher.
- Budget would be exceeded or cannot be estimated → request approval.

## Common mistakes
- Running expensive DEFENSE mode after every small edit.
- Letting multiple agents modify the same manuscript simultaneously.
- Treating an AI finding as an approved decision.

See also: `context/session-handoff.md`, `config/evaluation.yaml`.