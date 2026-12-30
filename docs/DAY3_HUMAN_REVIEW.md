# Day 3 — human review checklist

## Purpose
Provide a consistent review aid for the areas automation cannot reliably certify before any publication decision.

## Checklist
- Visual relevance and story continuity
- Mobile text legibility
- Audio and narration clarity
- Audience dignity and sensitivity
- Factual and product-claim accuracy
- Practical value and payoff
- Source rights and attribution
- Brand consistency

## Data behavior
A fresh checklist is added to each generated package with all items pending and decision pending. This is metadata for the reviewer, not a completed review. It does not grant approval, block generation, or change the existing publishing gate.

## Decisions
- pending
- approved
- needs_revision
- rejected

## Review and regeneration workflow
`review_workflow.py` applies a human submission to `latest_post.json` and, for
`needs_revision` or `rejected` decisions, writes a bounded regeneration request
with the human-authored reason, failed role checks and affected areas. The new
run must regenerate every asset as a fresh private package under the same
strict-AI, rulebook and independent-critique gates; approved media is never
reused as a shortcut. Approval records founder review only and leaves
`publication_status: "not_published"`.

## Results and learning
`results_ledger.py` stores append-only, operator-entered publication outcomes in
`results_ledger.jsonl` and prints a descriptive advisory summary. No platform
analytics API is connected and no metrics are invented. Pillar shares do not
change automatically; insufficient data always returns `insufficient_data`.

## Safeguards
Review must be completed by a human. Review metadata is not an automated legal clearance, fact check, audio inspection, or approval.


### Metric aggregation note
Pillar averages are calculated per metric using only confirmed publication
entries that actually recorded that metric. Missing values are not treated as
zero and do not dilute an observed average.


### Campaign validation hardening
The campaign validator requires an explicit start date, derives each of the 30
calendar dates, and rejects conflicting supplied dates. Copy maps must contain
text values; malformed pillar and platform types are rejected as validation
errors rather than leaking Python type errors.
