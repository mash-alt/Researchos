---
name: claim-verification
description: Map manuscript claims to evidence with conservative status, flagging unsupported statistics, misrepresented findings, retractions, and overgeneralization.
---

# Claim Verification

Activate with `research claims verify`.

## When to activate
- Verifying that each material factual claim is supported by verifiable evidence.

## Required inputs
- The claims list and the evidence registry (sources + excerpts).

## Procedure
1. For each claim, identify its related sources and supporting excerpts.
2. Determine status: Supported, Partially supported, Contradicted, Unverified, N/A.
3. Distinguish metadata verification (record exists) from evidence verification (source
   actually supports the claim). Do not mark a claim fully supported when only the
   title/abstract was reviewed and the required evidence is unavailable.
4. Detect fabricated citations, unsupported statistics, misrepresented findings,
   retracted publications, and overgeneralization.

## Quality criteria
- Never invent evidence to pass a claim; flag unavailable evidence.

## Failure conditions / escalation
- Fabricated citation or unsupported central claim → Critical.

## Common mistakes
- Assuming a valid DOI means the claim is true.