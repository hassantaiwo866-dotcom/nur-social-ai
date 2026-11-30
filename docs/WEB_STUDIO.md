# Nūr Studio web application

## Status

The first web application slice is implemented under `web/` on the `development` branch. It is an additional creative workspace, not a replacement for the Python production media engine.

## Architecture

- Next.js 16, React 19, TypeScript, Tailwind CSS 4 and Lucide.
- Text generation uses the existing Nūr provider choices: Google Gemini primary, Groq backup. Model selection is discovered from each account's live catalogue; optional preferences are used only when listed.
- Image generation uses Cloudflare Workers AI FLUX.2 Klein 4B through the existing account credentials and free-plan confirmation gate.
- No OpenAI SDK, API key or paid OpenAI route is used by the Studio.
- Provider credentials remain server-side. The browser receives generated text and image data, never provider keys.
- `POST /api/content`: platform-native Instagram, LinkedIn and X drafts, validated with Zod.
- `POST /api/director`: validated four-scene production blueprint.
- `POST /api/image`: original image generation; text is added separately in the browser export canvas.
- Browser export creates exact PNG dimensions: 1080×1080, 1080×1920 or 1920×1080.
- `proxy.ts` requires HTTP Basic authentication in production and fails closed if access credentials are missing or weak.
- API routes apply process-local request throttles. This is a single-instance safeguard, not a distributed rate limiter.

## Setup

From the repository root:

```bash
cd web
cp .env.example .env.local
npm install
npm run dev
```

Set `GEMINI_API_KEY` and/or `GROQ_API_KEY` for AI text. Gemini is primary and Groq is backup. Cloudflare image generation remains disabled unless the operator confirms a Workers Free account and deliberately sets both `CLOUDFLARE_FREE_PLAN_CONFIRMED=yes` and `ENABLE_CLOUDFLARE_IMAGE_GENERATION=true`, with the account ID and API token configured. Cloudflare's free allocation is shared across the account and can be exhausted. Never enable on Workers Paid. GitHub Actions secrets are not automatically available to local development or a separate hosting provider; configure server environment variables securely in each environment. Never commit credentials.

For production, also set `NUR_APP_ACCESS_USER` and a random `NUR_APP_ACCESS_PASSWORD` of at least 20 characters.

## Implemented

- Responsive dark creative workspace.
- Campaign brief and platform-specific social copy generation.
- AI Creative Director with four-scene storyboard, narrative beats, camera, movement, lighting, sound and continuity directions.
- Cloudflare FLUX.2 Klein image generation with explicit free-plan opt-in and no paid/local image fallback in the Studio route.
- Editable headline and supporting line overlay.
- Exact-dimension PNG export for square, portrait and landscape formats.
- Input/output validation, bounded prompts, server-side credentials and production access gate.

## Private production workflow

- The existing `.github/workflows/nur_schedule.yml` (already present on the default branch) accepts either a reviewed four-scene Studio storyboard or a campaign brief through a manual workflow dispatch against `development`; a brief is expanded by Gemini/Groq on the Actions runner.
- `studio_story_adapter.py` validates and converts the Studio schema to the existing Python renderer schema.
- The Studio production API dispatches and polls the workflow using a repository-scoped `NUR_GITHUB_TOKEN`; it proxies the private ZIP artifact back to the browser.
- The runner uses existing GitHub Actions secrets for Gemini, Groq and Cloudflare. Provider keys are not sent to the browser or copied into local `.env.local`.
- `NUR_STRICT_AI_MEDIA=true` requires Cloudflare AI character-reference and all four scene images. It fails rather than silently using local illustration or stock imagery.
- The first scene image is reused for the campaign poster so the job stays within the five-image Cloudflare per-run cap.
- The workflow uses FFmpeg for motion/assembly. Agnes AI video motion is disabled pending separate pricing/access verification; this is not yet an all-scenes AI-video model workflow.
- A private artifact is retained for seven days. It is a review package, not a published post.
- The local Studio needs a fine-grained `NUR_GITHUB_TOKEN` with Actions read/write permission for this repository to dispatch the workflow and read the artifact. When the user chooses **Generate & produce with connected AI**, no local Gemini/Groq/Cloudflare credentials are needed. The separate instant storyboard/copy/image endpoints still use local server environment credentials.

## Not yet integrated

- The Creative Director storyboard can now be submitted to the Python renderer through the private GitHub Actions workflow.
- The Studio displays production status and links to the GitHub run, then downloads the private review package as a ZIP. Inline scene/video preview, project history and asset-by-asset inspection remain outstanding.
- No persistent project library, user accounts, database, multi-tenant permissions or cloud asset storage.
- No public social publishing or scheduling.
- The process-local rate limiter must be replaced by a shared store before horizontal scaling.
- Provider API calls have not been live-tested as part of CI. Provider availability, model eligibility, free allowances and generated quality require deliberate smoke tests.

## Quality and operational rules

A successful API response means a provider returned an asset; it does not mean that asset is approved for publication. Human review remains mandatory. If an AI provider is unavailable, the Studio must show an explicit error rather than silently substitute local illustrations or an unapproved paid provider. Do not represent local artwork as AI-generated. Keep Python provider safeguards, source provenance, output QA and publishing approval gates intact.

## Validation

The GitHub Actions workflow `.github/workflows/web-ci.yml` installs dependencies, runs TypeScript checking and performs a production build. These checks do not call live providers or certify generated-media quality.
