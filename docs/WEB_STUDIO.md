# Nūr Studio web application

## Status
The first web application slice is implemented under `web/` on the `development` branch. It is an additional creative workspace, not a replacement for the Python production media engine.

## Architecture
- Next.js 16, React 19, TypeScript, Tailwind CSS 4 and Lucide.
- Local instant text generation uses Gemini primary and Groq backup. These API routes require provider credentials in the local server environment.
- Local instant image generation uses Cloudflare Workers AI FLUX.2 Klein 4B behind the existing Workers Free confirmation and opt-in gates.
- No OpenAI SDK, API key or paid OpenAI route is used by the Studio.
- Provider credentials remain server-side; never expose them to browser code.
- `POST /api/content`: platform-native Instagram, LinkedIn and X drafts.
- `POST /api/director`: validated four-scene production blueprint.
- `POST /api/image`: original image generation; text is added separately in the browser export canvas.
- Browser export creates PNGs at 1080×1080, 1080×1920 or 1920×1080.
- `proxy.ts` requires HTTP Basic authentication in production and fails closed if access credentials are missing or weak.
- API routes apply process-local request throttles. This is a single-instance safeguard, not a distributed rate limiter.

## Local setup
From `web/`:

```powershell
Copy-Item .env.example .env.local
npm.cmd install
npm.cmd run dev
```

For **connected private production**, configure only `NUR_GITHUB_TOKEN` in `.env.local`; Gemini, Groq and Cloudflare keys stay in GitHub Actions Secrets. Create a fine-grained token scoped to this repository with **Actions: read and write** permission. Do not paste it into chat or commit it.

The separate instant copy/storyboard/image buttons call the local server routes and therefore still require their respective local server credentials (`GEMINI_API_KEY`, `GROQ_API_KEY`, and Cloudflare credentials plus the Workers Free confirmation flags). GitHub Actions secrets are not automatically injected into a local process. These instant routes are not yet proxied through GitHub Actions.

For a deployed Studio, set `NUR_APP_ACCESS_USER` and a random `NUR_APP_ACCESS_PASSWORD` of at least 20 characters. Configure all server credentials in the hosting provider's secret manager, never in client code.

## Implemented
- Responsive dark creative workspace.
- Campaign brief and platform-specific social copy generation using Gemini/Groq when local credentials are configured.
- AI Creative Director with four-scene storyboard, narrative beats, camera, movement, lighting, sound and continuity directions.
- Cloudflare FLUX.2 Klein image generation with explicit Workers Free opt-in and no paid/local image fallback in the Studio route.
- Editable headline and supporting line overlay.
- Exact-dimension PNG export for square, portrait and landscape formats.
- Input/output validation, bounded prompts, server-side credentials and production access gate.

## Connected private production
- The dedicated `.github/workflows/studio-production.yml` workflow is the default-branch dispatch entry point. It checks out the `development` media engine and accepts either a reviewed storyboard or a campaign brief.
- The Studio now exposes a dedicated private-production panel: it submits a campaign brief and audience to `POST /api/production`, polls `GET /api/production?requestId=…`, links to the GitHub run, and downloads the private ZIP through `/api/production/artifact`. The browser never receives the GitHub token or provider credentials.
- The workflow uses existing GitHub Actions Secrets for Gemini, Groq and Cloudflare. Provider keys are not sent to the browser or copied into local `.env.local`.
- `studio_story_adapter.py` validates and converts the Studio schema to the Python renderer schema.
- `NUR_STRICT_AI_MEDIA=true` requires Cloudflare AI character-reference and all four scene images. It fails rather than silently substituting local illustration or stock imagery.
- The first AI scene image is reused for the campaign poster so the job stays within the five-image Cloudflare per-run cap.
- FFmpeg assembles AI-generated still scenes with motion, voiceover, overlays and transitions. Agnes AI video motion remains disabled pending separate current-price and access verification; this is not yet an all-scenes AI-video model workflow.
- A private review artifact is retained for seven days. It is not a published post.
- The workflow-dispatch entry point is present on the default branch. The Studio production controls are implemented in follow-up PR #40; do not treat the integration as release-ready until CI and a real provider-backed review run pass.

## Not yet integrated
- Instant storyboard, copy and image endpoints still need local provider credentials; GitHub-Secrets-backed instant generation is follow-up work.
- The Studio can download a private ZIP review package after a successful run. Inline MP4 preview, scene-by-scene asset inspection, project history and persistent asset storage remain outstanding.
- No persistent project library, user accounts, database, multi-tenant permissions or cloud asset storage.
- No public social publishing or scheduling.
- The process-local rate limiter must be replaced by a shared store before horizontal scaling.
- Provider API calls have not been live-tested as part of CI. Provider availability, model eligibility, free allowances and generated quality require deliberate smoke tests.

## Quality and operational rules
A successful API response means a provider returned an asset; it does not mean that asset is approved for publication. Human review remains mandatory. In strict AI media mode, if an AI provider is unavailable, the job must fail rather than silently substitute local illustrations or an unapproved paid provider. Do not represent local artwork as AI-generated. Keep Python provider safeguards, source provenance, output QA and publishing approval gates intact.

## Validation
The GitHub Actions web CI installs dependencies, runs TypeScript checking and performs a production build. These checks do not call live providers or certify generated-media quality.


## Provider resilience follow-up — 2026-12-01

- Gemini editorial generation retries transient HTTP 429/500/502/503/504 responses and request timeouts/connection failures, with a maximum of three total attempts before provider failover.
- Groq model discovery preserves the exact model ID returned by the provider, including required organisation prefixes such as `openai/`. It excludes the configured ALLaM/7B/8B small-model class for multi-field editorial JSON, prefers suitable general-purpose models, and fails clearly if none are available.
- Editorial validation derives the non-creative `topic_slug` from the video title or graphic headline when a provider omits it. All substantive editorial fields and the four-scene story schema remain validated; this is not a local content fallback.
- Strict AI media mode remains enabled. Provider unavailability or invalid substantive content still stops production.
- Mocked unit tests cover model selection and deterministic slug derivation. These tests do not certify live provider availability or generated quality.


## Media Rulebook v1 — 2026-12-11

- Added `media_rulebook.py` as the central deterministic editorial-policy module.
- Weighted editorial pillar selection follows the rulebook's starting shares: Recognition 30%, Practical tools 30%, Starting again 20%, Purpose and growth 10%, Building Nūr 10%.
- The current production renderer selects only short video. Other registered post formats are specifications, not end-to-end supported outputs.
- Generated plans and reviewed Studio storyboards pass the rulebook hard gates before media production: selected shaming, manipulative urgency, medical/guarantee language, religious-content source/approval gate, and verified-feature allowlist.
- The verified-feature allowlist is empty by default. Do not add protection or other product claims until the relevant feature has been verified on a real device and explicitly approved.
- Rulebook metadata is carried into generated/reviewed plans. Human approval remains required; AI disclosure is a review requirement because public publishing is not integrated.
- The five-image Cloudflare Workers Free limit, character reference, four generated scene images, poster reuse and strict AI-media fail-closed behavior are unchanged.
- The rulebook integration now includes a different-provider editorial critique, a 24/30 human review gate with CLI verdict persistence, and proportional 3–7-word timed SRT captions burned into the MP4. These are not speech-recognition word timings; the review UI is not embedded in Studio; semantic visual defect detection remains human review; platform AI labelling is not connected. Six independent generated shots remain outside the current five-image ceiling. See `docs/MEDIA_RULEBOOK_V1.md`.

## Provider identifier and transport retry correction — 2026-12-01

- Groq model discovery now retains the full API model ID. Do not strip the organisation prefix from IDs such as `openai/gpt-oss-120b`; Groq requires the exact identifier in chat-completion requests.
- Gemini retries transient HTTP responses and transport exceptions (timeouts and connection errors) within a strict three-attempt limit before moving to Groq.
- These changes improve provider failover only. They do not guarantee either provider is available, and strict AI media mode still stops if all configured providers fail.


## Rulebook diagnostics and independent-critic availability — 2026-12-11

- Rulebook rejections now identify the affected content field and policy category without printing the matched copy into CI logs.
- The shame-language gate distinguishes degrading statements about a person's worth from neutral/supportive discussion of setbacks, failure and vulnerability. Direct insults and coercive phrases remain blocked.
- The independent critic must still be a different configured provider from the author. Transient Gemini failures receive the existing bounded retry policy; if no eligible independent provider returns a valid critique, strict production fails closed with sanitized provider diagnostics. The author is never allowed to self-approve.
- Regression tests cover supportive language, direct shaming and field-path diagnostics. These changes do not guarantee provider uptime or semantic moderation.


## Editorial critique rejection diagnostics — 2026-12-11

- When a valid independent critic rejects a plan, the production error now identifies the critic provider and model, total score, minimum criterion score, and all six criterion scores (hook, message, script, visuals, sound/captions and payoff).
- Safe, bounded blocking issues and non-blocking suggestions are included to make the next editorial revision actionable. The full campaign plan and voiceover are not dumped into the error.
- The 24/30 threshold, minimum 3/5 per criterion, different-provider requirement and authoritative critic rejection behavior are unchanged. Diagnostics do not automatically rewrite, resubmit or approve a rejected plan.
- Regression tests cover low-score breakdowns, hard-rule rejection details and omission of campaign copy from error messages.
