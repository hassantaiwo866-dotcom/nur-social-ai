# Production run manifest and failure tracking

## Purpose
Persist a lightweight stage ledger so a failed production run leaves diagnostic information in its output directory.

## Implemented
- Manifest records run ID, overall status, current stage, timestamps, stage history, output references, and a bounded error message.
- Writes use a temporary file followed by replacement to reduce partial-write risk.
- Failures are recorded as structured data.
- The manifest explicitly retains a human-review-required flag.

## Limitations
This is observability, not automatic recovery. It does not retry provider calls, resume interrupted runs, guarantee outputs survive disk or process failure, or prevent sensitive provider details from appearing in exception text. Review error messages before sharing logs. Existing temporary media remains subject to the pipeline's temporary-directory cleanup.

## Tests
Deterministic tests cover stage updates, failure recording, and atomic file replacement behavior.


## Day 9 — rendered output validation

- Added `output_validation.py` to inspect poster image integrity and dimensions, rendered video metadata via ffprobe, portrait dimensions, frame rate, duration, and presence of an audio stream.
- QA now records validated media metadata in the package report. Failed validation stops packaging and publishing eligibility.
- Added mocked ffprobe and temporary-image tests for valid output and malformed/missing/incorrect media cases.
- Tests do not call external generation providers or create billable requests. A real render remains necessary for visual/audio human review.


## Day 10 — final production integration review

- Added integration tests for the QA gate: validated metadata is included, invalid media blocks QA, and basic shaming-language checks block review readiness.
- Added regression cases for invalid frame rate and FFprobe non-zero exit.
- Corrected validation error messages to render line breaks rather than literal escape sequences.
- Tests remain local/mock-based and do not trigger AI generation or provider charges.
- Final real-world production run, visual/audio inspection, and phone review remain outstanding.


## Day 10 fix — test syntax

- Corrected malformed test context-manager closures and moved test methods into the test class before the `unittest.main()` guard.
- This ensures the validation regression tests compile and are discoverable by unittest.


## Provider failure handling — 2026-12-01

- Retry transient Gemini service/rate-limit responses a bounded number of times before provider failover.
- Exclude undersized or specialised Groq models from editorial JSON generation; fail clearly when the account exposes no suitable general-purpose model.
- Derive the mechanical topic slug from existing validated creative text when omitted. Do not synthesize missing scenes, captions or other substantive editorial content to conceal provider failures.
- Strict AI media mode continues to fail closed when providers cannot produce a valid plan or required AI imagery.


## Provider identifier and transport retry correction — 2026-12-01

- Preserve the complete Groq model ID returned by the models endpoint, including its organisation prefix. Stripping the prefix can turn a valid discovered model into a `model_not_found` request.
- Retry Gemini transient HTTP failures and transport-level timeouts/connection errors, bounded to three total attempts before failover.
- Regression tests mock the provider responses and verify exact model-ID preservation, timeout retry, and the retry ceiling. They do not make live provider calls.
- Strict AI mode remains fail-closed when no provider returns a valid editorial plan.

## Caption and render timeline correction — 2026-12-13

- Removed the unused per-scene SRT write calls from the production loop. The pipeline now writes one UTF-8 combined SRT for all four scene narrations and the closing-card narration.
- Added a production caption-track builder that validates scene/audio counts, narration text, finite positive durations, end-card duration, and the available post-transition padding.
- Centralised the 0.35-second visual transition duration. Four story scenes plus one end card now receive exactly four visual joins; no unused fifth transition is passed.
- Video transitions shorten the picture by one transition per join. The audio join now trims only the equivalent trailing padded silence from the four preceding scene segments and preserves the full closing-card segment. Caption offsets use those same post-transition audio segment durations.
- Added regression tests for combined SRT writing, the complete five-track story, invalid timing inputs, production-path usage, four transitions, and audio/video duration alignment.
- Automated tests and CI verify mechanics only. A fresh private render and human inspection remain required before claiming end-to-end production readiness.
