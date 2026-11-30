# Nūr Studio

## Run locally

```bash
cp .env.example .env.local
npm install
npm run dev
```

Open http://localhost:3000.

## Existing AI providers

- Text: Google Gemini is primary; Groq is the configured backup. Set `GEMINI_API_KEY` and/or `GROQ_API_KEY`. Optional model preferences are checked against each account's live model catalogue.
- Images: Cloudflare Workers AI FLUX.2 Klein 4B. This is disabled by default and requires `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_FREE_PLAN_CONFIRMED=yes` and `ENABLE_CLOUDFLARE_IMAGE_GENERATION=true`. Confirm the account is on Workers Free and check its remaining daily allowance before enabling. Do not enable this on Workers Paid.
- There is no OpenAI dependency, no paid image fallback and no local image substitution in the Studio image endpoint. If the selected provider is unavailable, generation fails with an explicit error.

GitHub Actions secrets are not automatically copied to a local computer. Add provider credentials to your local `.env.local` only if you want to run the corresponding provider locally. Never commit real credentials or paste them into chat.

Production deployments must also set `NUR_APP_ACCESS_USER` and a random `NUR_APP_ACCESS_PASSWORD` of at least 20 characters. The app fails closed when production authentication is not configured.

See [the repository web studio guide](../docs/WEB_STUDIO.md) for architecture, validation and current limitations.
