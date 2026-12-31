# Nūr Social AI — Full-system readiness plan (31 December 2026)

Status: active delivery contract. This document is the source of truth for the two-lane build split until the deadline.
Deadline: 31 December 2026, night (Nigeria time).
Product goal: one coherent, private, free-only production system for the 30-day Nūr campaign. A passing unit suite is not production proof.

## 1. Ownership and conflict prevention

Two independent work lanes are authorised. Do not edit the same files or push to the same branch.

### Lane A — ChatGPT: architecture, audit, coordination, documentation and acceptance

Branch: `coordination/full-system-readiness-2026-12-31`

Responsibilities:
- Own this delivery contract and all delivery-status documentation under `docs/`.
- Audit the current GitHub source, branches, PRs, CI, provider policies, platform requirements and documented architecture.
- Define interfaces, acceptance criteria, privacy/safety constraints and integration order for Lane B.
- Review Lane B diffs and real run evidence; identify gaps and request targeted fixes.
- Maintain the requirement matrix, dependency register, provider/account checklist, risk log and final readiness report.
- Research platform approval requirements and prepare application/manual-upload instructions. Never claim an application was submitted unless the account owner actually submits it.
- Do not change production Python, TypeScript, workflow, configuration or test files in this lane.

### Lane B — OpenCode: implementation, tests, integration and real production runs

Working branch: `build/full-system-readiness-2026-12-31`
Base/integration target: `marathon/production-activation`, with PR #49 remediation reviewed before integration. Do not merge PR #49 blindly; resolve its latest CI state first.

Responsibilities:
- Own all application code, tests, workflows, schemas, configuration and executable scripts.
- Implement and fix the system in the sequence in section 3.
- Run the complete test suite and real provider smoke tests where account secrets are configured.
- Run the end-to-end workflow with the actual 30-day plan and produce redacted run manifests and artifact evidence.
- Report exact changed files, commit SHA, commands, run IDs, outputs and unresolved failures.
- Do not edit this coordination document or other `docs/` files. Send documentation facts, proposed changes and evidence to Lane A; Lane A will update docs.
- Do not merge, force-push, reset, rebase destructively, overwrite unrelated dirty worktrees, publish publicly or alter secrets without explicit approval.

### Shared integration rule
Only Lane A owns delivery documentation. Only Lane B owns implementation files. If a change genuinely requires both, Lane B pauses at the interface and sends a short change request; Lane A updates the contract/docs, then Lane B implements against the revised contract. No simultaneous edits to one path.

## 2. Product and operational invariants

- Free-only: no paid API, paid model, paid fallback, trial that silently converts to paid, or billing-triggering fallback.
- Every provider adapter must report provider/model, whether the call was live or mocked, free-tier eligibility/confirmation, quota/rate-limit state, retry count, latency and sanitised failure. Never log secret values.
- Fallbacks must be explicit, bounded, observable and remain free. If no eligible free provider remains, stop safely and preserve work; never silently use a paid provider.
- Keep Nūr privacy-first and user-controlled. No shame, guilt, fear-based copy, coercive streaks or unsupported product claims.
- Human approval is required before any public publishing. A review approval is not itself a publish command. Publishing must have a separate explicit user-authorised action.
- Reddit is manual only.
- No social-account passwords or API secrets in source, artifacts, logs, prompts, screenshots or chat.
- Preserve source provenance and AI disclosure information in generated packages.
- Keep stock off by default and preserve the original-character story mode.
- Do not describe FFmpeg motion on still images as full AI-generated video.
- Platform API access and approval are external dependencies, not software features we can manufacture.

## 3. Required delivery scope and implementation order

### Workstream 0 — Stabilise existing branch and integration
- Inspect PR #49 latest head and all associated CI. Do not assume prior green runs cover later commits.
- Fix every failing check and run complete suite on the exact head.
- Confirm branch ancestry and preserve unrelated branches/worktrees.
- Integrate only after review and green CI.

### Workstream 1 — Free-provider orchestration
- Enumerate every provider adapter actually present in the repository; do not invent providers.
- For each, verify free-tier terms/limits from provider documentation and account configuration.
- Make a real authenticated call for each provider retained in the free-only system, where keys are configured.
- Test primary success, quota/rate-limit, timeout, invalid credential, provider outage, fallback success and exhaustion.
- Fallback order must be explicit per capability: text, image, motion, voice. Do not substitute across capabilities.
- Keep Edge TTS and FFmpeg/local deterministic paths where they are genuinely free and suitable.
- Agnes is optional until a live zero-cost model/quota is confirmed. No paid fallback.
- Cloudflare Workers AI must remain on Workers Free with explicit opt-in and its documented five-image per-run ceiling. No Gemini paid image-generation path.

### Workstream 2 — One coherent production pipeline
Idea → campaign/day selection → script/storyboard → independent critique → image assets → motion/assembly → voice → captions → deterministic/technical QA → private review package → final output.
- One operator workflow, not disconnected scripts requiring undocumented manual stitching.
- Persist run ID, inputs, provider trace, asset manifest, QA report, review state and output paths.
- Resume/retry must not duplicate already completed paid-free work or corrupt artifacts.
- Every stage must fail clearly and leave recoverable state.

### Workstream 3 — 30-day plan import and orchestration
- Import the user's actual 30-day plan, not only a template.
- Validate all 30 records, date range, day number, platform, format, pillar, copy, required assets and production capability.
- Produce a report identifying unsupported or incomplete records before dispatch.
- Import must not silently rewrite the user's plan.
- Scheduling is local/private orchestration unless platform publishing access is separately authorised.

### Workstream 4 — Human review and regeneration
- Review actions: approve, request changes, reject.
- Request changes must capture a bounded reason/instruction and regenerate only the relevant stage/assets where possible.
- Reject must stop that item and preserve audit history; it must not trigger automatic regeneration unless the user explicitly requests it.
- Approve records an approval snapshot/version but does not publish.
- Verify all three decisions through real workflow runs, not only unit tests.

### Workstream 5 — Format and platform packaging
- Platform copy and export handoffs: TikTok, Instagram, YouTube Shorts, Facebook, LinkedIn and Reddit.
- Video outputs must declare dimensions, frame rate, duration, codec, audio and caption status.
- Carousel and poster generation must produce actual usable files, not only copy/specifications.
- Do not claim unsupported native formats. Use documented, quality-checked export profiles.
- Reddit is text-first/manual; never schedule or auto-publish it.

### Workstream 6 — Scheduling, retry and publishing gates
- Schedule queue stores planned time, timezone, item/version, target platform and approval state.
- Retry transient failures with bounded exponential backoff, idempotency and visible terminal failure.
- Never retry validation, policy, rejected-review or permission errors as if transient.
- All public publishing remains disabled unless the user explicitly authorises a destination and item.
- Where API approval is unavailable, create a complete manual upload handoff with media, copy, disclosure notes and status tracking.
- Do not represent manual handoff as automated publishing.

### Workstream 7 — Results and learning loop
- Record only real available metrics, source, collection time, platform, content ID and measurement window.
- Missing values remain missing; never infer or fabricate.
- Calculate per-platform and per-format observations only with adequate sample size.
- Learning output is advisory: recommend hypotheses/experiments, not automatic content changes or claims of causal proof.
- Verify with mixed, sparse and zero-data examples.

## 4. Acceptance evidence — what “working” means

For each requirement, Lane B must provide:
1. Exact branch and commit SHA.
2. Command/workflow dispatch and run ID.
3. Live provider identity/model and confirmation that the call was real, or a clearly labelled mock.
4. Redacted input/output manifest and artifact paths.
5. QA results and human review outcome where relevant.
6. Failure-path evidence, including rate-limit/fallback/exhaustion where testable.
7. Any external account/approval dependency.
8. Known limitations.

A test pass alone is not sufficient. No fabricated or reconstructed run output. Do not expose secrets in logs or evidence.

## 5. Deadline feasibility and external dependencies

Internal code can be implemented and exercised by the team, but live quota, account eligibility, provider availability, app review and social platform approvals are not controlled by this repository.

Likely manual routes if APIs are not approved:
- TikTok: download MP4 and paste copy into TikTok app/web uploader.
- Instagram: upload Reel/carousel/post in Instagram or Meta Business Suite.
- Facebook: publish through Meta Business Suite/Page.
- YouTube Shorts: upload through YouTube Studio.
- LinkedIn: upload media and copy through LinkedIn directly.
- Reddit: manual text-first submission after checking subreddit rules.

Applications are separate founder/account-owner actions. Do not claim applications have started or been submitted without confirmation and account-side evidence. Prioritise Meta and YouTube configuration for owned accounts. TikTok public posting audit is unlikely to complete by deadline and has intended-use constraints for private-only tools. LinkedIn API access requires an eligible registered organisation and review; defer unless eligibility is already met.

## 6. Current verified baseline (do not overstate)

- A real Day 1 strict-AI production run previously succeeded: GitHub Actions run `52759316058`; Groq critique 30/30, Cloudflare FLUX.2 Klein reference plus four conditioned scenes within five-image cap, Edge TTS, FFmpeg 29.5s 1080×1920 export and poster, ten QA checks plus four scene technical checks. Artifact was private. Technical inspection did not certify visual quality, pronunciation, caption sync or phone legibility; human phone review remains required.
- Offline rehearsals previously exercised Days 1, 4 and 6 and generated six platform manual handoff drafts. They did not prove live production for Days 4/6.
- Campaign import/validation, review decision logic, platform copy packaging and operator-entered results ledger exist in code. They are not equivalent to scheduled jobs, complete Studio review, real carousel/poster renderers, live publishing or analytics integration.
- The rulebook currently says short-video rendering is supported; carousel/poster/story formats are specifications, not complete renderers. FFmpeg motion is still-image motion, not full AI video.
- PR #49 is a draft remediation PR. It must be checked at its latest head and latest CI before merge.

## 7. Immediate coordination checklist

### Lane A — ChatGPT
- [ ] Maintain this document and evidence matrix.
- [ ] Audit actual provider adapters and free-tier constraints.
- [ ] Audit platform approval dependencies and manual routes.
- [ ] Review Lane B branch diffs and run evidence.
- [ ] Update status with exact evidence, not assumptions.
- [ ] Escalate deadline misses immediately.

### Lane B — OpenCode
- [ ] Read this document and current docs before editing.
- [ ] Confirm working branch and base SHA; report dirty state.
- [ ] Stabilise PR #49 and report exact CI result.
- [ ] Implement in section 3 order; no broad rewrite.
- [ ] Add/adjust tests with each code change.
- [ ] Run real providers and full end-to-end workflow; label mocks.
- [ ] Send Lane A exact run evidence and file list.
- [ ] Do not edit docs or publish.

## 8. Change control

Any scope reduction, new provider, paid dependency, publishing permission, change to privacy defaults or deadline change requires explicit founder approval. If the deadline becomes impossible, report it immediately with the blocked requirement, evidence, remaining work and safest reduced scope. Never conceal a miss by relabelling a partial implementation as complete.


## 9. Evidence refresh — 31 December 2026

This section supersedes earlier checklist assumptions where newer exact-head evidence is listed. It does not change the acceptance scope.

### PR #49 remediation
- PR #49 head: `e3dba83ec094ccdab45b028fafb1d50a6668b9b8`.
- PR event CI run `52791611543`: completed successfully. The `python-checks` job passed source compilation and the complete unit-test suite.
- The reviewed patch hardens the 30-day calendar/date validation, platform caption limits (including Reddit's zero-hashtag rule), strict-environment readiness reporting, publication ledger validation, and bounded voice tempo. Regression tests and related documentation were included.
- PR #49 remains open and draft. Its latest reported CI is green; merge/integration still requires the founder's explicit decision and a branch-ancestry check. Do not assume this PR's green run validates Lane B's separate implementation branch.

### Coordination documentation
- PR #50 head: `4999db5eecfdfa131eca5428c80589a9f3935aba`.
- PR event CI run `53003419604`: completed successfully; compile and complete unit-test steps passed. PR #50 remains open and draft and contains coordination documentation only.

### Lane B resume and telemetry evidence
- Implementation commit reviewed: `57bab0130cf50e54d4c1551224e99e47c6b9ece6`.
- Python checks run `52995807096`: successful compile-all and complete unit-test suite.
- Resume workflow run `52995829702`: the `resume-proof` job passed its real strict-AI interrupt/checkpoint/resume step and uploaded private artifact `nur-resume-proof-82` (artifact ID `18343106407`, SHA-256 `306da531c7eadf45e0c815a3817d74bb9deed25406a353f83cc5b8605a2edcdf`).
- The same run skipped `generate-media`, `provider-smoke`, `studio-production`, `review-lifecycle`, `learning-evidence` and `integration-evidence`. None of those skipped jobs is accepted as passed.
- The commit's telemetry correction counts only actual Cloudflare `ai_generated_image` attributions and excludes derived character-reference thumbnails; its regression test is CI-verified.

### Current acceptance matrix

| Requirement | Status | Evidence / remaining gate |
|---|---|---|
| PR #49 remediation | CI passed; draft | Exact PR-head CI passed; integration/merge not authorised. |
| PR #50 coordination docs | CI passed; draft | Docs-only PR; merge decision outstanding. |
| Persistent checkpoint/resume | Accepted narrowly | Real interrupt/resume proof above. |
| Python compile/unit suite | Passed on cited commits | Does not prove live provider or full-system operation. |
| Provider live calls and fallback | Not accepted as a complete matrix | Dedicated provider-smoke job skipped in latest resume run; Cloudflare previously returned HTTP 429 in a separate smoke attempt. |
| One integrated end-to-end production run | Not accepted | Latest resume run skipped Studio production and integration evidence. |
| Actual 30-day campaign import and production | Not accepted end-to-end | Validator exists; actual user plan must be imported and run with a coverage report. |
| Approve / request changes / reject / regeneration | Not accepted end-to-end | CLI review validation exists; real lifecycle job skipped; embedded Studio review is not documented as complete. |
| Six platform packages | Partial/manual handoff | Copy packaging exists; platform-native publishing is not connected. |
| Carousel and poster renderers | Not accepted as complete renderers | Rulebook states these are specifications; the video poster reuses an existing scene image. |
| Scheduling and retry queue | Not implemented as a connected scheduler | Planned calendar is offline; no connected scheduling/publishing queue. |
| Results and learning | Partial, operator-entered | Ledger and advisory summary exist; no analytics API integration; learning evidence job skipped. |
| Public publishing | Disabled / manual handoff | Human approval and separate explicit publish action required; Reddit always manual. |

### Next implementation sequence
1. Resolve PR #49 integration only after founder approval; confirm the implementation branch ancestry and preserve all worktrees.
2. Run the dedicated live provider smoke for the providers retained in the free-only configuration. Record live inference, model IDs, free-account confirmation and failure/fallback behaviour. Treat Cloudflare 429 as rate-limited; do not retry aggressively or increase quotas. Agnes remains excluded until $0 access is confirmed in the authenticated account.
3. Run one coherent Studio production from the actual 30-day plan, with strict free-only settings, and inspect the private artifact on a phone.
4. Complete and prove approve, request-changes with targeted regeneration, and reject without automatic regeneration.
5. Produce actual poster and carousel files plus all six manual platform handoffs; preserve Reddit manual-only.
6. Verify the private schedule/retry queue and results-learning loop with real or clearly labelled synthetic test data. Keep public publishing disabled unless separately authorised.

The 31 December target date is now the evidence cut-off, not a claim that the whole system shipped. Report remaining work honestly; do not relabel partial completion as full-system readiness.
