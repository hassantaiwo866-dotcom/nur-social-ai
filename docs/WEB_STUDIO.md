# Nūr Studio web application

## Status

The first web application slice is implemented under `web/` on the `development` branch. It adds a Next.js App Router workspace for platform-specific social copy and high-quality generated campaign images. It is not a replacement for the Python production media engine.

## Architecture

- Next.js 16, React 19, TypeScript, Tailwind CSS 4 and Lucide.
- Server-only OpenAI SDK access. The browser never receives the API key.
- `POST /api/content`: asks the configured text model for platform-native Instagram, LinkedIn and X drafts; validates the JSON response with Zod.
- `POST /api/image`: generates an original image using the configured GPT Image model. Text is deliberately excluded from the generated image and added separately in the browser export canvas.
- Browser export crops the generated image and renders exact PNG dimensions: 1080×1080, 1080×1920 or 1920×1080.
- `proxy.ts` requires HTTP Basic authentication in production. Production startup fails closed with HTTP 503 when credentials are missing or the password is shorter than 20 characters.
- API routes apply process-local request throttles. This is a basic single-instance safeguard, not a distributed rate limiter.

## Setup

From the repository root:

```bash
cd web
cp .env.example .env.local
npm install
npm run dev
```

Set `OPENAI_API_KEY` in `.env.local`. Never commit real credentials. Optional model overrides are `OPENAI_TEXT_MODEL` and `OPENAI_IMAGE_MODEL`. Set `NUR_APP_ACCESS_USER` and a long random `NUR_APP_ACCESS_PASSWORD` before production deployment.

## Current capability boundaries

Implemented:
- Responsive dark agency-style workspace.
- Campaign brief with platform selection and AI-generated copy.
- Original GPT Image visual generation at high quality.
- Editable headline and supporting line overlay.
- Exact-dimension PNG export for square, portrait and landscape formats.
- Input validation, output validation, bounded prompts, safe server-side error messages and production access gate.

Not yet integrated:
- The existing Python video/story production pipeline is not yet exposed as a web job API.
- No persistent project library, user accounts, database, multi-tenant permissions or cloud asset storage.
- No public social publishing or scheduling.
- The process-local rate limiter must be replaced by a shared store (for example Redis/Upstash) before horizontal scaling.
- No live OpenAI request, provider billing check or deployment has been performed by CI.

## Quality and operational rules

A successful API response means the provider returned a result; it does not mean the creative asset is approved for publication. Human review remains mandatory. Never represent a local fallback image as AI-generated. Never enable paid image generation without an operator-approved provider key and billing configuration. Keep the Python engine's existing provider safeguards and publishing approval boundary intact.

## Validation

The GitHub Actions workflow `.github/workflows/web-ci.yml` installs dependencies, runs TypeScript checking and performs a production build. These checks do not call OpenAI and do not certify generated-media quality.
