# Provider orchestration — Lane A audit (30 December 2026)

Status: initial source review; implementation acceptance not granted.
Reviewed implementation ref: `build/full-system-readiness-2026-12-31`
Reviewed commit: `bfdf3164c5b81c324b9d90b27b38bd780be9bd95`
Reviewed CI run: `52793894844` — `python-checks` succeeded (compile all Python sources + complete unit test suite). This is not a live production run.

## 1. What is present

- `provider_orchestrator.py` registers provider adapters, capability-specific fallback chains, configuration audit, sanitised traces, bounded retry logic and live smoke-probe entry points.
- Registered adapters include Gemini/Groq text; Cloudflare FLUX.2 Klein and legacy FLUX.1 Schnell; Gemini image (explicitly excluded from free-only chain); Pixabay and Wikimedia stock sources; deterministic local illustration; Agnes video; FFmpeg motion/audio; Edge TTS; Telegram review and Telegram publishing.
- Fallback declarations are capability-scoped: text Gemini → Groq; image Cloudflare Klein → Cloudflare Schnell; motion Agnes Flash → FFmpeg still-motion; voice Edge TTS; audio assembly FFmpeg.
- The Studio production workflow adds a provider smoke step and attaches its report to the private production artifact.
- The latest CI run passed compilation and unit tests. Tests for the provider module use mocks for fallback/error scenarios.

## 2. Blocking findings — do not mark provider orchestration complete

### P0 — The smoke step does not prove real AI inference
- `_probe_gemini_text` and `_probe_groq_text` call model-catalogue endpoints and discover a model. They do not submit an actual prompt for generation or critique.
- The workflow step therefore proves authenticated catalogue access, not that the model can generate Nūr content under the account's current free allowance.
- Required: one minimal real inference call per configured free text provider, with output discarded or safely redacted, model recorded, no secret logging, and explicit free-tier/account-billing confirmation left as an operator-side dependency.

### P0 — Cloudflare image is explicitly skipped in the new smoke workflow
- The workflow invokes `provider_orchestrator.py --no-image-generation`.
- The report records Cloudflare Klein as skipped, so this run cannot establish live image-generation availability or a real quota response.
- Required: a separately bounded one-image Cloudflare smoke call only when the Workers Free account confirmation and credentials are configured. Keep the five-image process cap and no paid fallback. Record exact model and artifact validation. If not configured, say skipped rather than passed.

### P0 — Agnes probe is not implemented
- In `live_smoke_probes`, the Agnes branch passes `call=None` when the adapter is available. `bounded_call` then attempts to call a missing operation and reports a failure.
- Required: either implement a genuine safe, one-video live probe behind explicit account-side $0 confirmation and a one-video cap, or mark Agnes as intentionally excluded/unsupported in this delivery. Never infer a free promotion from the confirmation variable alone.
- If Agnes cannot be independently confirmed at $0 in the authenticated account, keep it disabled and rely on FFmpeg still-motion. Do not describe that as full AI video.

### P0 — Live fallback orchestration is not demonstrated
- `run_with_fallback` has unit tests for simulated Cloudflare failure and fallback success, but the live smoke routine probes providers independently and does not invoke the fallback chains.
- No live test currently demonstrates Gemini quota exhaustion → Groq generation, Cloudflare failure → eligible free alternative, or motion provider unavailable → FFmpeg still-motion.
- Required: controlled integration tests with injectable provider operations and a live happy-path for each provider. Never deliberately exhaust a real account quota. Simulate quota/outage responses for fallback-path tests and label them simulated; use actual provider calls only for the healthy path.

### P1 — Orchestrator is not yet connected to the production generator
- `nur_generator.py` imports the provider adapters directly and does not import or call `provider_orchestrator.py`.
- The new module currently acts as a registry/audit/smoke tool, not as the actual runtime fallback controller for the full production pipeline.
- Required: integrate its provider-selection/fallback/telemetry contract into the real author, critique, image and motion calls, or document a narrower role and provide equivalent integrated runtime telemetry from the existing generator. Avoid a second competing provider-selection system.

### P1 — Provider eligibility is not the same as free-tier verification
- Gemini and Groq are labelled `free_tier_expected_unverified`; API calls cannot prove whether the account is on a paid/billing-enabled tier.
- Cloudflare's `CLOUDFLARE_FREE_PLAN_CONFIRMED=yes` is an operator attestation; the API does not prove account plan or remaining shared Neurons.
- Agnes's free-price flag is also an operator attestation and temporary promotional access is not guaranteed.
- Required: preserve explicit account-side checks in the operator checklist. Reports must not say "free confirmed" for Gemini/Groq solely because a key works. For Cloudflare and Agnes, distinguish operator attestation from provider-verifiable billing state.

### P1 — Review transport is not probed
- Telegram review is explicitly skipped by the smoke routine. That is acceptable only if private review delivery has a separate real send/receive verification before the complete system is certified.
- Public publishing must remain disabled. Review approval must not imply publishing authorisation.

## 3. Current CI evidence

Run `52793894844` on commit `bfdf3164c5b81c324b9d90b27b38bd780be9bd95` completed successfully:
- Job: `python-checks`
- Compile every Python source file: passed
- Complete unit test suite: passed

No provider smoke report or production media artifact was attached to this CI run. The run must not be cited as real-provider evidence.

## 4. Required next evidence from Lane B

1. Exact latest commit and branch; confirm no uncommitted changes were lost.
2. Full unit suite and web typecheck/build if Studio files change.
3. Real Gemini text-generation call and real Groq text-generation call, each separately identified.
4. Real Cloudflare FLUX.2 Klein one-image call under verified Workers Free configuration, or explicit skipped/unconfigured result.
5. Edge TTS live synthesis and local FFmpeg render evidence.
6. Agnes either real zero-cost video evidence under verified account terms, or explicitly excluded with no failure disguised as success.
7. Fallback-path tests for transient outage, quota exhaustion, invalid credential, and all-provider exhaustion; simulated paths must be labelled simulated.
8. Evidence that the production generator itself uses the selected fallback/telemetry path, not merely a standalone audit utility.
9. Redacted run report and private artifact paths. Do not publish publicly.

## 5. Acceptance decision

**Not accepted yet.** The provider registry is a useful foundation and the CI result is positive, but real inference, live image proof, fallback integration, and production-path telemetry remain unproven.

This is a targeted audit, not a request to rewrite the system. Lane B should address the P0 findings first, then P1 integration and reporting. Preserve free-only operation, no paid fallback, human review and founder-controlled publishing.


## 6. Follow-up review — resumability and voice retries (30 December 2026)

Implementation branch advanced to `72b1c42d5389cf20a5b901b2cda2891f4c36ee7b`. CI run `52795104397` completed successfully; job `python-checks` passed compilation and the complete unit suite.

New implementation reviewed:
- Persistent workspace can be configured with `NUR_WORKDIR`; otherwise temporary workspace is used.
- Image and voice artifacts have SHA-256/input-digest checkpoint records and can be reused when both match.
- Edge TTS now has bounded retry for rate-limit/outage errors and sanitised trace records.
- Diagnostic sanitisation covers the Edge TTS subscription-key header/query form.
- New tests cover checkpoint tampering/corruption, retry and exhaustion, and key redaction.

Additional acceptance notes:
- This is a useful resilience improvement, but the latest CI is still unit/compile evidence only; no live Edge TTS call or resumed real production run is attached.
- The checkpoint input digest currently hashes the editorial plan only. It should also account for relevant generation configuration/model selection and stage/prompt version, otherwise changing provider/model/settings while retaining the same plan may reuse old assets.
- `provider_trace` is assembled near successful pipeline completion. Failure manifests should preserve the provider trace collected before the failure, rather than losing useful diagnostic evidence.
- Resume currently demonstrates image/voice artifact reuse in code; a real interrupted-run/resume test is still required. Verify the workspace path and checkpoint survive the chosen execution environment and that output manifest identifies reused artifacts.
- The provider orchestrator remains imported only for error classification in the generator. The production generator still does not route text/image/motion calls through its fallback registry. The earlier P0/P1 findings remain open.
- No evidence yet that the actual 30-day plan is imported and run end-to-end, or that the Studio review actions and platform output formats are integrated.

Acceptance remains **not granted**. Current positive evidence: successful CI run `52795104397` and the newly added unit coverage. Current missing evidence: real free-provider calls, integrated runtime fallback, real resume, full campaign run and human-review lifecycle.


## 7. Follow-up review — 21:50 Nigeria time, 30 December 2026

Lane B branch head was independently read from GitHub:
- Branch: `build/full-system-readiness-2026-12-31`
- Head: `a360fd4c768a4fca36093eb309ba9342aa9d7171`
- Commit: `feat(resume): real interrupted-run proof, integrated critique fallback and exact model traces`
- Push CI run: `52834936281` — completed successfully.
- No pull-request event run was returned for this head; no implementation PR is currently listed for this branch.

New changes visible in the commit:
- Added a workflow job intended to interrupt a strict-AI run after Cloudflare checkpoints and resume it in the same persistent workspace.
- Added `resume_proof.py` and unit tests for checkpoint verification and report validation.
- Routed the independent editorial critique through the capability fallback helper and preserved a valid critic rejection as authoritative.
- Added model extraction to provider traces and preserves early editorial-plan provider traces on failure.

Acceptance status:
- The workflow and proof harness exist, but CI run `52834936281` is the ordinary Python checks workflow. It is not evidence that the `resume-proof` workflow_dispatch job was actually dispatched or that a real interrupted run completed. The new resume proof requires configured Gemini/Groq/Cloudflare credentials and a strict-AI storyboard; no artifact/run evidence was found in this review.
- The commit diff integrates fallback for independent critique, but does not establish that all authoring, critique, image and motion stages use one orchestrator/fallback contract. Review exact generator call sites before accepting provider integration.
- The new proof tests use mocked subprocesses; those are useful unit tests, not the live resume proof.
- The media rulebook on Lane B still explicitly says carousel/poster renderers, in-Studio review, scheduling, publishing and analytics are not implemented. Those remain material scope gaps against the founder's full-system requirement.

Immediate Lane B priorities:
1. Dispatch the actual resume-proof workflow with the configured strict-AI credentials and attach its artifact; do not cite ordinary CI as proof.
2. Run separate real Gemini text, Groq text and Cloudflare one-image generation calls, with operator-side free-plan confirmation and redacted reports.
3. Demonstrate integrated author + critique fallback in the actual generator; then complete the remaining capability paths or explicitly document exclusions.
4. Prioritise real 30-day plan import, approve/request-changes/reject/regeneration lifecycle, actual poster/carousel outputs, private schedule/retry queue and results-ledger learning integration.
5. Open an implementation PR against the documented base when the branch is ready for review; do not merge PR #49 or #50 blindly.

Deadline assessment at this review: a fully integrated system with all requested format renderers, real provider proofs, review lifecycle, schedule/retry and learning loop by tomorrow night is at high risk. A complete private production workflow with validated campaign import, review/regeneration, video and manual handoff is the safer fallback target. Platform API approvals remain outside the deadline guarantee.


## 8. Follow-up review — 17:52 Nigeria time, 31 December 2026

Lane B reports and GitHub confirms the final telemetry correction at commit `57bab0130cf50e54d4c1551224e99e47c6b9ece6`:
- Change: image usage counts only Cloudflare `ai_generated_image` attributions and excludes the derived character-reference thumbnail.
- Added regression test: `test_image_usage_excludes_derived_character_reference_thumbnail`.
- CI run `52995807096`: completed successfully. Job `python-checks` passed both compile-all and complete unit test suite. Lane B reports 312 tests locally; the GitHub job confirms the suite passed but the job summary does not expose the count.

Live resume evidence independently confirmed:
- Workflow run `52995829702`: `resume-proof` job completed successfully.
- Artifact `nur-resume-proof-82`, ID `18343106407`, 10,595,058 bytes, SHA-256 `306da531c7eadf45e0c815a3817d74bb9deed25406a353f83cc5b8605a2edcdf`.
- Artifact was generated from exact source commit `57bab0130cf50e54d4c1551224e99e47c6b9ece6`.
- The job ran the real strict-AI interrupt/checkpoint/resume verification and completed the proof upload step.
- In this workflow dispatch, `generate-media`, `provider-smoke`, `studio-production`, `review-lifecycle`, `learning-evidence` and `integration-evidence` jobs were skipped. Therefore this is valid evidence for the resume proof only, not full-system acceptance or separate provider-smoke acceptance.

Lane A acceptance update:
- Real interrupted-run/resume proof: **accepted for this narrow capability**.
- Telemetry accounting regression fix: **CI-verified**.
- Full provider orchestration and fallback across all required capabilities: **still not accepted** without the separate live provider-smoke and integrated runtime evidence.
- Full system requirements (campaign import, review/regeneration, all platform formats, scheduling/retry, publishing gate and learning loop): **not accepted** on this evidence.

Next handoff to Lane B:
1. Attach or summarise the redacted contents of artifact `18343106407` and report exact provider/model, reused artifact count and QA outcome.
2. Run the dedicated provider-smoke workflow; report real inference calls and Cloudflare 429 as rate-limited, not as a successful generation. Do not immediately retry or increase image quota; respect the free limit and use the approved fallback policy.
3. Prioritise the end-to-end Studio production/review lifecycle and campaign import, then actual poster/carousel output, scheduling/retry and learning evidence. Each needs its own run evidence; skipped jobs do not count as passed.
4. Preserve no-paid-services, approval-before-publishing and manual Reddit constraints.

Deadline status at 17:52 on 31 December: the live resume capability is now proven, but the requested whole-system delivery remains unproven. Report the remaining scope plainly and do not equate successful resume proof plus unit tests with completion.


## 9. Evidence refresh — 31 December 2026

This refresh supersedes the earlier statement in Section 8 that the real resume workflow had not yet been run. The new evidence is narrow and does not close the remaining provider gaps.

- Exact Lane B commit: `57bab0130cf50e54d4c1551224e99e47c6b9ece6`.
- Python checks run `52995807096`: success (compile-all and complete unit-test suite).
- Resume workflow run `52995829702`: `resume-proof` passed the real strict-AI interrupt/checkpoint/resume step and uploaded artifact `nur-resume-proof-82`, ID `18343106407`, SHA-256 `306da531c7eadf45e0c815a3817d74bb9deed25406a353f83cc5b8605a2edcdf`.
- In that same workflow run, `provider-smoke`, `studio-production`, `review-lifecycle`, `learning-evidence`, `integration-evidence` and `generate-media` were skipped. No acceptance is inferred for skipped jobs.
- The telemetry fix now counts only Cloudflare `ai_generated_image` attributions and excludes derived reference thumbnails. Regression test and CI passed.
- A separate Cloudflare smoke attempt returned HTTP 429. Treat this as a rate-limit event, not a successful image-generation proof. Do not issue rapid retries or raise the five-image ceiling.

### Revised provider acceptance

| Capability/provider | Current evidence | Acceptance |
|---|---|---|
| Gemini text | Adapter and catalogue discovery exist; catalogue discovery is not inference | Real prompt/inference proof still required |
| Groq text | Prior real critique was recorded in the Day 1 production artifact; latest provider matrix not run | Narrow historical evidence only; current dedicated smoke still required |
| Cloudflare FLUX.2 Klein | Historical Day 1 strict-AI generation succeeded; later smoke returned 429 | Historical success does not establish current quota; latest smoke not accepted |
| Cloudflare FLUX.1 Schnell | Adapter exists as legacy callable route; not automatic fallback in the current declared capability order | Not accepted as exercised fallback |
| Agnes Video 2.5 Flash | Optional adapter exists; current $0 access/account quota not independently confirmed; excluded from free-only chain | Excluded pending verified zero-cost access |
| Edge TTS | Used in historical Day 1 run; bounded retry and sanitisation are unit-tested | Historical live use; current dedicated provider smoke still required |
| FFmpeg motion/audio | Used in historical production; deterministic local path | Accepted only as still-image motion/audio assembly, not AI video |
| Telegram review | Adapter exists; transport not independently smoke-tested in current run | Not accepted as live review delivery |
| Telegram publishing | Explicitly gated transport exists | Not authorised/connected as public social publishing |

### Runtime integration caution

The presence of `provider_orchestrator.py` and mocked fallback tests must not be read as proof that every production generator stage routes through the orchestrator. Inspect the exact author, critic, image and motion call sites in `nur_generator.py` before accepting unified runtime fallback. Fallback must remain capability-scoped, bounded and free-only; no image provider may be substituted for text, no paid Gemini image route may enter the strict chain, and no unverified Agnes promotion may be treated as free.

For the current full requirement matrix and ordered next actions, see `docs/FULL_SYSTEM_READINESS_2026-12-31.md` Section 9.
