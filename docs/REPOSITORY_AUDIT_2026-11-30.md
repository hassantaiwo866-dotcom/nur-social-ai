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


## Follow-up hardening — production activation review

- Sanitisation is now applied to subprocess failures, provider fallback diagnostics and the top-level production exception before it reaches GitHub Actions output.
- Telegram private-review request failures are converted to bounded, sanitised diagnostics so an authenticated Telegram API URL is not emitted in a raw traceback.
- Added regression coverage for API-key headers and URL/query credential forms.
- A scan of four accessible Actions job logs (latest CI plus three older failed production jobs) found no matches for common Google API keys, GitHub PATs, bearer tokens, Telegram bot-token URLs, Cloudflare token forms or generic credential assignments. This is a pattern scan, not proof that no credential was ever exposed.
- The default branch still points to the older generator and workflow. The stabilisation branch must be reviewed and merged into the default branch before scheduled production uses the hardened pipeline.
- GitHub Actions secret values cannot be read through this audit. The operator must verify that all required credentials are configured as repository Actions secrets, not variables or committed files.
