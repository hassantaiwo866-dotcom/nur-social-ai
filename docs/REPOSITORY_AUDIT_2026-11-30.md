# Nūr Social AI — repository audit

Audit date: 2026-11-30  
Repository: `hassantaiwo866-dotcom/nur-social-ai`  
Integration branch: `stabilise/day-1-provider-media-resilience`

## Scope reviewed

- Branch inventory and open pull requests.
- Day 1 stabilisation, Day 2 visual-quality and production reliability documentation.
- Generator orchestration, visual prompt/continuity modules, media rendering, brand configuration, output validation, provider adapters, Telegram review/publishing and GitHub Actions workflows.
- Existing unit-test inventory and recent workflow results.

This is a source and workflow review. It is not a penetration test, a live-provider certification, or a human review of generated media.

## Integration completed

- PR #35 fixed malformed JSON in `brand_config.json`, added regression coverage and was merged into `day9/output-validation`.
- PR #33 consolidated the Day 2–10 development line into `stabilise/day-1-provider-media-resilience`.
- The consolidation includes visual continuity, canonical brand tokens, transitions, voiceover duration guards, optional visual providers, output validation, QA integration and documentation.
- The Day 2 closeout explicitly keeps human review separate from automated test results.

## Findings and controls

### Diagnostic data

Provider exceptions can contain request URLs, bearer credentials or provider response details. Production manifests must not persist raw exception text. The audit hardening change sanitises stage details and failure messages and adds regression tests for common credential formats.

### Optional providers and cost control

Agnes, Cloudflare and Gemini image generation remain opt-in. Their enablement flags and explicit price/plan confirmation gates must remain disabled unless an operator has verified the current account pricing and intentionally enabled the service. Unit tests with mocked requests do not prove current provider pricing or live API behavior.

### Publishing boundary

Telegram review and Telegram publishing are separate paths. Review requires configured credentials and QA-passed media. Public social publishing is not enabled by this consolidation. Keep manual approval and destination controls intact.

### Media sourcing

Pixabay and Wikimedia Commons can return unsuitable or unavailable results. Licence metadata and attribution must be retained; an original illustration fallback must not be described as a photograph. Automated checks cannot guarantee licence validity or semantic suitability.

### Output validation

The output gate checks image integrity/dimensions, video metadata, portrait dimensions, frame rate, duration and audio-stream presence. It does not establish that the video plays correctly on every device, that audio is intelligible, or that the story is visually coherent.

### Workflow and dependencies

CI uses Python 3.11 and installs pinned top-level requirements before unittest discovery. Scheduled production uses repository secrets for provider credentials and writes topic history. That write permission is required by the current history-update step; do not remove it without replacing that behavior. Continue to keep preview/review workflows separate from public publishing.

## Remaining verification

- Run a fresh full CI cycle after the audit-hardening commit.
- Perform a real private production run and inspect the poster, video, audio and source attribution.
- Confirm optional provider pricing in the provider console before enabling any generation flag.
- Review repository Actions secrets and variables in GitHub settings; this audit cannot read or validate secret values.
- Review generated artifacts for credential leakage after a failed provider request.
- Confirm the current Telegram review chat and approval process with the operator.

## Completion rule

A green CI run means the automated checks passed. Day 2 and production readiness remain open until a fresh output has passed human visual, audio, factual and rights review.
