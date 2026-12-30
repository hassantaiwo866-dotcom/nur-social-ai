# Rehearsals, scheduling and retry policy

`rehearsal.py` provides deterministic offline rehearsals for campaign Days 1, 4
and 6. It checks handoff metadata, gates and ledger behavior; it does not call
paid services, create scheduled jobs, publish, or certify visual quality.

## Day 1 — environment, calendar and manual packaging
- `strict_environment_checklist` reports presence of provider credential names
  and expected free-only/strict settings without exposing any values. Day 1 is
  marked `attention_required` unless all four credential names are present and
  every expected strict/free setting matches; placeholder values only exercise
  the offline harness and do not prove that credentials work.
- `campaign_plan.py` requires a valid start date and derives all 30 calendar
  dates from that date. Supplied per-day dates must match the derived day offset;
  gaps, shifted dates and non-text copy-map values are rejected.
- `planned_schedule` renders the validated 30-day calendar with human review
  required on every day and `scheduling_connected: False`. The existing cron
  expression in `nur_schedule.yml` (`0 9 * * 1,3,5`) is not changed.
- Manual packaging drafts are produced for all six platforms with
  `publish_action: "manual_only"`.

## Day 4 — visual continuity metadata
- `continuity_metadata_check` verifies recorded story-mode metadata only:
  original-character mode, original-only sourcing, Cloudflare Klein reference
  ready, reference-conditioned scenes and no stock attributions.
- `visual_quality_certified` is always `False`. Actual anatomy, continuity,
  lighting and watermark checks require human phone review.

## Day 6 — review, regeneration and results
- A human review submission is validated through `human_review.py`.
- Non-approved verdicts produce a bounded regeneration request with a
  human-authored reason; approved packages still have
  `publication_status: "not_published"`.
- Manual platform packages and an operator-entered `not_published` ledger row
  exercise the handoff. `summarize_learning` keeps `insufficient_data` until at
  least four human-confirmed publishes with operator-entered metrics exist.

## Scheduling and retries
- Existing workflow concurrency uses `cancel-in-progress: false` so a run is
  not cancelled by a later trigger.
- Provider HTTP 429/5xx and transient timeouts use bounded retries with
  exponential backoff in `nur_generator.py`. Quota exhaustion or a valid
  critique rejection stops the private run and uploads a sanitised manifest.
- There is no automatic replay queue, no publishing gate bypass, and no silent
  fallback to paid providers. Reddit is always manual.
